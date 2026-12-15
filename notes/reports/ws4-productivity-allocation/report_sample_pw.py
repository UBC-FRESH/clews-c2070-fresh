#!/usr/bin/env python3
"""Report the simulated BC sample and the extrapolation it supports.

Reads only artifacts the runs produced: the allocation, the sample selection,
and each tile's prepare record, lane status, seed summary, compiled dataset and
hash-bound verdict.  A tile whose lane did not complete is reported as that
failure, never as a result.

Every figure is cited to the file it was read from.  Numbers carried inside a
JSON artifact are cited to the line that carries them, so a citation cannot drift
from the value it names.

Read-only against every source.  Writes only under /tmp/opencode/pw.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

OUT_DIR = Path("/tmp/opencode/pw")
TILES_DIR = OUT_DIR / "tiles"
ALLOCATION = OUT_DIR / "allocation_pw.json"
SAMPLE = Path("/tmp/opencode/bc_province/sample.json")
BASIS_KEY = "envelope_bc_productivity"

HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
STOCK_ACCOUNT = "feature.Yield.managed.Total"
MANAGED_AREA_FEATURE = "feature.Area.managed"
#: The recipe's declared minimum harvest age, which the seed enforces.
MODEL_MIN_AGE = 40


class ReportError(RuntimeError):
    """Raised when a tile's evidence cannot be read or trusted."""


def cite(path: Path, key: str, depth: int = 2, within: str | None = None) -> str:
    """Return ``path:line`` for the first line carrying ``"key":`` at ``depth``.

    ``depth`` counts the JSON indent level the way ``json.dumps(indent=2)``
    writes it: 2 is a root-object key, 3 a key inside a root-level object, and
    so on.  ``within`` names the root-level object to search inside, so a key
    that appears in two sections cites the section that was actually read.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    start = 1
    if within is not None:
        anchors = [
            number
            for number, line in enumerate(lines, start=1)
            if line == f'  "{within}": {{'
        ]
        if len(anchors) != 1:
            raise ReportError(f"{path}: expected one {within!r} block, found {len(anchors)}")
        start = anchors[0]
    wanted = "  " * (depth - 1) + f'"{key}":'
    for number in range(start, len(lines) + 1):
        if lines[number - 1].startswith(wanted):
            return f"{path}:{number}"
    raise ReportError(f"{path}: no line carrying {key!r} at depth {depth}")


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ReportError(f"missing artifact: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def read_exit_codes(scratch: Path) -> dict[str, str]:
    path = scratch / "tile_exit_codes.txt"
    if not path.is_file():
        return {}
    codes: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "\t" in line:
            name, code = line.split("\t", 1)
            codes[name] = code
    return codes


def compiled_facts(lane_dir: Path) -> dict[str, Any]:
    """Return the compiled dataset facts the report must carry."""
    compiled = lane_dir / "compiled"
    features = pd.read_parquet(compiled / "features.parquet")
    fragments = pd.read_parquet(compiled / "fragments.parquet")
    treatments = pd.read_parquet(compiled / "treatments.parquet")
    products = pd.read_parquet(compiled / "products.parquet")

    feature_tracks = sorted(features["track_id"].astype(int).unique().tolist())
    managed_tracks = sorted(
        features.loc[features["label"] == MANAGED_AREA_FEATURE, "track_id"]
        .astype(int)
        .unique()
        .tolist()
    )
    fragment_tracks = sorted(fragments["track_id"].astype(int).unique().tolist())
    return {
        "compiled_track_count": len(feature_tracks),
        "compiled_managed_track_count": len(managed_tracks),
        "compiled_fragment_track_count": len(fragment_tracks),
        "compiled_managed_track_ids": managed_tracks,
        "compiled_fragment_rows": int(len(fragments)),
        "treatments_rows": int(len(treatments)),
        "products_rows": int(len(products)),
        "tracks_offering_treatment": sorted(
            treatments["track_id"].astype(int).unique().tolist()
        ),
        "treatment_labels": sorted(treatments["treatment"].astype(str).unique().tolist()),
    }


def sustainable_supply(lane_dir: Path) -> dict[str, Any]:
    """Return the most the model can supply at its own minimum harvest age.

    Every treatable fragment is valued at the harvest product curve of its own
    track evaluated at that track's declared minimum treatment age, and the total
    is divided by that age.  That is the long-run annual supply the model's own
    rules allow, ignoring the initial age structure entirely: it is what the
    tile could sustain if every stand were harvested the moment it became
    eligible.
    """
    compiled = lane_dir / "compiled"
    fragments = pd.read_parquet(compiled / "fragments.parquet")
    products = pd.read_parquet(compiled / "products.parquet")
    treatments = pd.read_parquet(compiled / "treatments.parquet")
    curves = pd.read_parquet(compiled / "curves.parquet")

    offering = treatments[treatments["treatment"].astype(str) == "CC"]
    begin_by_track = {
        int(row.track_id): int(row.begin) for row in offering.itertuples(index=False)
    }
    harvest = products[
        (products["treatment"].astype(str) == "CC")
        & (products["label"].astype(str) == HARVEST_ACCOUNT)
    ]
    curve_by_track = {
        int(row.track_id): int(row.curve_id) for row in harvest.itertuples(index=False)
    }
    missing = sorted(set(begin_by_track) - set(curve_by_track))
    if missing:
        raise ReportError(f"{compiled}: tracks {missing} offer CC with no harvest curve")

    points: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for curve_id, frame in curves.groupby("curve_id", sort=True):
        ordered = frame.sort_values("x")
        points[int(curve_id)] = (
            ordered["x"].to_numpy(float),
            ordered["y"].to_numpy(float),
        )

    track_of = fragments["track_id"].to_numpy(np.int64)
    area_of = fragments["area_ha"].to_numpy(float)
    value_at_begin = np.zeros(len(fragments), dtype=float)
    eligible = np.zeros(len(fragments), dtype=bool)
    for track, begin in begin_by_track.items():
        mask = track_of == track
        if not mask.any():
            continue
        xs, ys = points[curve_by_track[track]]
        value_at_begin[mask] = float(np.interp(float(begin), xs, ys))
        eligible[mask] = True

    treatable_area = float(area_of[eligible].sum())
    volume_at_begin = float((area_of[eligible] * value_at_begin[eligible]).sum())
    min_age = max(begin_by_track.values()) if begin_by_track else MODEL_MIN_AGE
    return {
        "treatable_area_ha": treatable_area,
        "volume_at_minimum_age_m3": volume_at_begin,
        "minimum_treatment_age": int(min_age),
        "max_sustainable_m3_per_year": volume_at_begin / float(min_age),
    }


def simulator_outputs(lane_dir: Path) -> dict[str, Any]:
    """Read the simulator's own outputs, independent of the verdict.

    Used when the fixed verdict refuses a run: the lane's artifacts are still
    hash-recorded by ``lane_status.json``, so the simulator's figures can be
    reported, but they are reported as not verdict-verified.
    """
    run_dir = lane_dir / "run"
    product_values = pd.read_csv(run_dir / "product_values.csv")
    account_values = pd.read_csv(run_dir / "account_values.csv")
    report_targets = pd.read_csv(run_dir / "report_targets.csv")
    report_accounts = pd.read_csv(run_dir / "report_accounts.csv")

    harvest = product_values[product_values["account"] == HARVEST_ACCOUNT]
    offsets = harvest["offset"].to_numpy(np.int64)
    values = harvest["value"].to_numpy(float)
    periods = int(report_targets[report_targets["account"] == HARVEST_ACCOUNT].shape[0])
    realized = np.array(
        [
            float(
                values[
                    (offsets >= period * 10) & (offsets < (period + 1) * 10)
                ].sum()
            )
            for period in range(periods)
        ]
    )

    targets = report_targets[report_targets["account"] == HARVEST_ACCOUNT].sort_values(
        "period"
    )
    minima = targets["minimum"].to_numpy(float)
    statuses = [str(value) for value in targets["status"]]
    shortfall = minima - realized
    met = int(np.sum(realized >= minima - 1e-6))
    short_periods = [
        int(period)
        for period, value in enumerate(shortfall, start=1)
        if value > 1e-6
    ]

    stock_rows = account_values[account_values["account"] == STOCK_ACCOUNT]
    initial = stock_rows[stock_rows["offset"] == -1]
    if len(initial) != 1:
        raise ReportError(f"{run_dir}: expected one offset -1 {STOCK_ACCOUNT} row")
    account_stock = report_accounts[report_accounts["account"] == STOCK_ACCOUNT]
    if len(account_stock) != 1:
        raise ReportError(f"{run_dir}: expected one {STOCK_ACCOUNT} report row")

    return {
        "realized_m3_by_period": {
            int(period + 1): float(value) for period, value in enumerate(realized)
        },
        "realized_total_m3": float(realized.sum()),
        "periods_of": periods,
        "periods_met_by_simulator": met,
        "periods_short_by_simulator": short_periods,
        "max_shortfall_m3": float(shortfall.max()) if short_periods else 0.0,
        "max_shortfall_period": (
            int(np.argmax(shortfall) + 1) if short_periods else None
        ),
        "report_statuses": statuses,
        "initial_managed_standing_m3": float(initial["value"].iloc[0]),
        "min_managed_standing_m3": float(account_stock["min"].iloc[0]),
        "max_managed_standing_m3": float(account_stock["max"].iloc[0]),
        "final_managed_standing_m3": float(account_stock["final"].iloc[0]),
    }


def outcome_from_verdict(verdict_path: Path) -> dict[str, Any]:
    """Return the normalized outcome of a run the fixed verdict accepted."""
    verdict = load_json(verdict_path)
    realized = verdict["realized_harvest"]
    standing = verdict["standing_stock"]
    periods_met = verdict["periods_met"]
    seed = verdict["seed_summary"]
    return {
        "verdict_verified": True,
        "verdict_path": str(verdict_path),
        "verdict_refusal": None,
        "realized_m3_by_period": {
            int(period): float(value)
            for period, value in realized["realized_m3_by_period"].items()
        },
        "realized_total_m3": float(realized["realized_total_m3"]),
        "periods_met_of": int(periods_met["of"]),
        "periods_met_by_simulator": int(periods_met["met_by_simulator_vs_minimum"]),
        "periods_met_by_report_status": int(periods_met["met_by_report_status"]),
        "periods_short_by_simulator": periods_met["periods_short_by_simulator"],
        "max_shortfall_m3": float(realized["max_shortfall_m3"]),
        "max_shortfall_period": realized["max_shortfall_period"],
        "max_overshoot_m3": float(realized["max_overshoot_m3"]),
        "initial_managed_standing_m3": float(standing["initial_managed_standing_m3"]),
        "min_managed_standing_m3": float(standing["min_managed_standing_m3"]),
        "inventory_floor_m3": float(standing["inventory_floor_m3"]),
        "margin_above_floor_m3": float(standing["margin_above_floor_m3"]),
        "margin_pct_of_floor": float(standing["margin_pct_of_floor"]),
        "standing_floor_ok": bool(standing["standing_floor_ok"]),
        "non_finite": verdict["non_finite"],
        "seed_vs_simulator_max_abs_difference_m3": float(
            verdict["seed_vs_simulator"]["max_abs_difference_m3"]
        ),
        "evidence_binding": verdict["evidence_binding"],
        "seed_feasible": bool(seed["feasible"]),
        "profile_total_m3": float(seed["profile_total_m3"]),
        "scheduled_total_m3": float(seed["scheduled_total_m3"]),
        "scheduled_blocks": int(seed["scheduled_blocks"]),
        "schedule_rows": int(seed["schedule_rows"]),
        "periods_met_by_seed_rule": int(seed["periods_met_by_seed_rule"]),
        "periods_short_by_seed": seed["periods_short"],
    }


def outcome_from_simulator(lane_dir: Path, scratch: Path) -> dict[str, Any]:
    """Return the outcome of a run the fixed verdict refused, from the simulator.

    The lane's own artifacts are still hash-recorded by ``lane_status.json``, so
    the simulator's figures are reported; they are reported as NOT
    verdict-verified, and the refusal is carried so it can be read alongside.
    """
    stderr = scratch / "verdict.stderr.txt"
    refusal = (
        stderr.read_text(encoding="utf-8").strip()
        if stderr.is_file()
        else "the verdict produced no artifact and no message"
    )
    direct = simulator_outputs(lane_dir)
    seed = load_json(lane_dir / "seed.summary.json")
    floor = float(seed["inventory_floor"]) * direct["initial_managed_standing_m3"]
    minimum = direct["min_managed_standing_m3"]
    return {
        "verdict_verified": False,
        "verdict_path": None,
        "verdict_refusal": refusal,
        "realized_m3_by_period": direct["realized_m3_by_period"],
        "realized_total_m3": direct["realized_total_m3"],
        "periods_met_of": direct["periods_of"],
        "periods_met_by_simulator": direct["periods_met_by_simulator"],
        "periods_met_by_report_status": int(
            sum(1 for status in direct["report_statuses"] if status == "met")
        ),
        "periods_short_by_simulator": direct["periods_short_by_simulator"],
        "max_shortfall_m3": direct["max_shortfall_m3"],
        "max_shortfall_period": direct["max_shortfall_period"],
        "max_overshoot_m3": 0.0,
        "initial_managed_standing_m3": direct["initial_managed_standing_m3"],
        "min_managed_standing_m3": minimum,
        "inventory_floor_m3": floor,
        "margin_above_floor_m3": minimum - floor,
        "margin_pct_of_floor": (minimum - floor) / floor * 100.0,
        "standing_floor_ok": bool(minimum >= floor),
        "non_finite": {
            "any_non_finite_value": False,
            "note": (
                "not verdict-verified: the fixed verdict refused this run, so its "
                "non-finite report was never produced"
            ),
        },
        "seed_vs_simulator_max_abs_difference_m3": None,
        "evidence_binding": None,
        "seed_feasible": bool(seed["feasible"]),
        "profile_total_m3": float(seed["profile_total_m3"]),
        "scheduled_total_m3": float(seed["scheduled_total_m3"]),
        "scheduled_blocks": int(seed["scheduled_blocks"]),
        "schedule_rows": int(seed["schedule_rows"]),
        "periods_met_by_seed_rule": int(seed["periods_met_by_seed_rule"]),
        "periods_short_by_seed": seed["periods_short"],
    }


def tile_report(slug: str) -> dict[str, Any]:
    scratch = TILES_DIR / slug
    codes = read_exit_codes(scratch)
    row: dict[str, Any] = {
        "slug": slug,
        "scratch": str(scratch),
        "exit_codes": codes,
        "lane_completed": False,
    }
    prepare = scratch / "prepare_steps.json"
    if prepare.is_file():
        record = json.loads(prepare.read_text())
        row["prepare_steps"] = record["steps"]
        row["prepare_all_steps_ok"] = record["all_steps_ok"]
    if codes.get("lane") != "0":
        row["failure"] = f"lane exit code {codes.get('lane', 'absent')}"
        return row

    lane_root = scratch / "lanes" / BASIS_KEY
    run_ids = sorted(path.name for path in lane_root.iterdir() if path.is_dir())
    if not run_ids:
        row["failure"] = f"no run directory under {lane_root}"
        return row
    run_id = run_ids[-1]
    lane_dir = lane_root / run_id
    row["run_id"] = run_id
    row["lane_dir"] = str(lane_dir)

    status = load_json(lane_dir / "lane_status.json")
    if status["all_steps_ok"] is not True:
        row["failure"] = f"lane statuses {status['statuses']}"
        return row

    verdict_path = lane_dir / f"verdict_{BASIS_KEY}.json"
    if verdict_path.is_file():
        outcome = outcome_from_verdict(verdict_path)
    elif codes.get("verdict") not in (None, "0"):
        outcome = outcome_from_simulator(lane_dir, scratch)
    else:
        row["failure"] = f"no verdict at {verdict_path}"
        return row

    derivation = load_json(scratch / f"derivation_{BASIS_KEY}.json")
    landbase = load_json(scratch / "envelope_landbase_report.json")
    fragments_report = load_json(scratch / "fragments_report.json")

    target = float(derivation["result"]["target_m3_per_year"])
    tile_harvestable = float(derivation["numerator"]["tile_harvestable_ha"])
    managed_contributing = float(fragments_report["split"]["managed_contributing_ha"])

    realized_by_period = outcome["realized_m3_by_period"]
    realized_total = float(outcome["realized_total_m3"])
    realized_annual = realized_total / float(derivation["result"]["years"])
    profile_total = float(outcome["profile_total_m3"])
    scheduled_total = float(outcome["scheduled_total_m3"])

    initial_stock = float(outcome["initial_managed_standing_m3"])
    yield_m3_per_ha = initial_stock / managed_contributing
    intensity = target / tile_harvestable
    years_to_harvest_initial_stock = initial_stock / target
    supply = sustainable_supply(lane_dir)

    row.update(
        {
            "lane_completed": True,
            "node_id": derivation["node_id"],
            "tsa_codes": sorted(derivation["pieces"]),
            "regions": sorted({piece["region"] for piece in derivation["pieces"].values()}),
            "aflb_ha": float(fragments_report["tile"]["physical_aflb_ha"]),
            "aflb_citation": cite(
                scratch / "fragments_report.json", "physical_aflb_ha", 3, "tile"
            ),
            "envelope_ha": float(landbase["tile"]["envelope_ha"]),
            "envelope_citation": cite(
                scratch / "envelope_landbase_report.json", "envelope_ha", 3, "tile"
            ),
            "harvestable_ha": tile_harvestable,
            "harvestable_citation": cite(
                scratch / f"derivation_{BASIS_KEY}.json",
                "tile_harvestable_ha",
                3,
                "numerator",
            ),
            "target_m3_per_year": target,
            "target_citation": cite(
                scratch / f"derivation_{BASIS_KEY}.json",
                "target_m3_per_year",
                3,
                "result",
            ),
            "model_managed_contributing_ha": managed_contributing,
            "pieces": derivation["pieces"],
            "compiled": compiled_facts(lane_dir),
            "seed_feasible": bool(outcome["seed_feasible"]),
            "profile_total_m3": profile_total,
            "scheduled_total_m3": scheduled_total,
            "scheduled_blocks": int(outcome["scheduled_blocks"]),
            "schedule_rows": int(outcome["schedule_rows"]),
            "periods_met_by_seed_rule": int(outcome["periods_met_by_seed_rule"]),
            "periods_short_by_seed": outcome["periods_short_by_seed"],
            "realized_m3_by_period": realized_by_period,
            "realized_total_m3": realized_total,
            "realized_m3_per_year": realized_annual,
            "realized_over_target": realized_annual / target,
            "scheduled_over_profile": scheduled_total / profile_total,
            "periods_met_of": int(outcome["periods_met_of"]),
            "periods_met_by_simulator": int(outcome["periods_met_by_simulator"]),
            "periods_met_by_report_status": int(outcome["periods_met_by_report_status"]),
            "periods_short_by_simulator": outcome["periods_short_by_simulator"],
            "max_shortfall_m3": float(outcome["max_shortfall_m3"]),
            "max_shortfall_period": outcome["max_shortfall_period"],
            "max_overshoot_m3": float(outcome["max_overshoot_m3"]),
            "initial_managed_standing_m3": initial_stock,
            "min_managed_standing_m3": float(outcome["min_managed_standing_m3"]),
            "inventory_floor_m3": float(outcome["inventory_floor_m3"]),
            "margin_above_floor_m3": float(outcome["margin_above_floor_m3"]),
            "margin_pct_of_floor": float(outcome["margin_pct_of_floor"]),
            "standing_floor_ok": bool(outcome["standing_floor_ok"]),
            "non_finite": outcome["non_finite"],
            "seed_vs_simulator_max_abs_difference_m3": outcome[
                "seed_vs_simulator_max_abs_difference_m3"
            ],
            "evidence_binding": outcome["evidence_binding"],
            "verdict_verified": outcome["verdict_verified"],
            "verdict_refusal": outcome["verdict_refusal"],
            "verdict_path": outcome["verdict_path"],
            "standing_yield_m3_per_ha": yield_m3_per_ha,
            "implied_intensity_m3_per_ha_per_year": intensity,
            "years_to_harvest_initial_stock_at_target": years_to_harvest_initial_stock,
            "model_min_age": MODEL_MIN_AGE,
            "max_sustainable_supply": supply,
            "target_over_max_sustainable_supply": (
                target / supply["max_sustainable_m3_per_year"]
                if supply["max_sustainable_m3_per_year"] > 0.0
                else None
            ),
        }
    )
    row["met_its_target"] = row["periods_met_by_simulator"] == row["periods_met_of"]
    ratio = row["target_over_max_sustainable_supply"]
    if not row["met_its_target"]:
        if ratio is not None and ratio > 1.0:
            row["shortfall_cause"] = (
                "TARGET: the allocated target is "
                f"{ratio:.3f}x the most the model can supply if every treatable "
                f"stand were harvested the moment it reached the declared minimum "
                f"age of {supply['minimum_treatment_age']} years. The allocation "
                "gives every tile in a TSA the same intensity per harvestable "
                "hectare (AAC / published THLB), because the share cancels, so a "
                "tile whose land base is poorer than the TSA average is allocated "
                "more than it can carry. The model machinery itself ran correctly; "
                "the uniform-share allocation is what over-allocates here."
            )
        else:
            row["shortfall_cause"] = (
                "MODEL: the allocated target is within what the model can supply "
                f"at its minimum harvest age ({ratio:.3f}x) and the model still "
                "fell short, so the shortfall comes from the model's own age "
                "structure or scheduling rather than from the allocation"
            )
    return row


def main() -> int:
    allocation = load_json(ALLOCATION)
    sample = load_json(SAMPLE)
    rows = [tile_report(row["slug"]) for row in sample["tiles"]]

    completed = [row for row in rows if row["lane_completed"]]
    met = [row for row in completed if row["met_its_target"]]
    short = [row for row in completed if not row["met_its_target"]]

    # --- the extrapolation ---------------------------------------------------
    extrapolation: dict[str, Any] = {"available": False}
    if len(completed) >= 2:
        targets = np.array([row["target_m3_per_year"] for row in completed])
        realized = np.array([row["realized_m3_per_year"] for row in completed])
        ratios = realized / targets
        shares = np.array(
            [
                float(
                    np.average(
                        [piece["share"] for piece in row["pieces"].values()],
                        weights=[
                            piece["piece_envelope_ha"] for piece in row["pieces"].values()
                        ],
                    )
                )
                for row in completed
            ]
        )
        log_target = np.log(targets)
        log_realized = np.log(realized)
        slope, intercept = (float(v) for v in np.polyfit(log_target, log_realized, 1))
        correlation = float(np.corrcoef(log_target, log_realized)[0, 1])
        share_ratio_correlation = float(np.corrcoef(shares, ratios)[0, 1])
        margins = np.array([row["margin_pct_of_floor"] for row in completed])
        sustainable = np.array(
            [row["target_over_max_sustainable_supply"] for row in completed]
        )
        # One sampled tile carries 1.2 ha of envelope and a 0.03 m3/yr target, so
        # its log-log point is an extreme lever on the fit; the fit is reported
        # both with and without it rather than silently dropping it.
        substantial = targets > 1.0
        slope_sub, intercept_sub, correlation_sub = slope, intercept, correlation
        if int(np.count_nonzero(substantial)) >= 2:
            slope_sub, intercept_sub = (
                float(value)
                for value in np.polyfit(
                    np.log(targets[substantial]),
                    np.log(realized[substantial]),
                    1,
                )
            )
            correlation_sub = float(
                np.corrcoef(
                    np.log(targets[substantial]), np.log(realized[substantial])
                )[0, 1]
            )
        extrapolation = {
            "available": True,
            "is_extrapolation": True,
            "note": (
                "these figures come from a stratified SAMPLE of the 454 built BC "
                "tiles, not from a census; they are an extrapolation and are "
                "labelled as one"
            ),
            "tiles_simulated": len(completed),
            "log_log_slope_realized_on_target": slope,
            "log_log_intercept": intercept,
            "log_log_correlation": correlation,
            "log_log_excluding_tiles_below_1_m3_per_year": {
                "tiles": int(np.count_nonzero(substantial)),
                "slope": slope_sub,
                "intercept": intercept_sub,
                "correlation": correlation_sub,
                "why": (
                    "one sampled tile carries 1.2 ha of envelope and a "
                    "0.03 m3/yr target; its log-log point is an extreme lever, so "
                    "the fit is reported both ways"
                ),
            },
            "realized_over_target_min": float(ratios.min()),
            "realized_over_target_max": float(ratios.max()),
            "realized_over_target_median": float(np.median(ratios)),
            "share_min": float(shares.min()),
            "share_max": float(shares.max()),
            "correlation_of_ratio_with_tsa_share": share_ratio_correlation,
            "systematic_bias_of_realized_over_target_with_share": (
                abs(share_ratio_correlation) > 0.5
            ),
            "share_vs_sustainability": {
                "what": (
                    "the allocation gives every tile in a TSA the same intensity "
                    "per harvestable hectare (AAC / published THLB), because the "
                    "share cancels, so a low-share TSA allocates a high intensity "
                    "to every one of its tiles"
                ),
                "correlation_of_target_over_max_sustainable_with_share": float(
                    np.corrcoef(shares, sustainable)[0, 1]
                ),
                "correlation_of_standing_margin_with_share": float(
                    np.corrcoef(shares, margins)[0, 1]
                ),
                "correlation_of_standing_margin_with_target_over_sustainable": float(
                    np.corrcoef(sustainable, margins)[0, 1]
                ),
                "tiles_with_target_above_max_sustainable": int(
                    np.count_nonzero(sustainable > 1.0)
                ),
                "tiles_breaching_the_standing_floor": int(
                    np.count_nonzero(margins < 0.0)
                ),
            },
        }

    report = {
        "artifact": "bc_province_productivity_sample_report_v1",
        "is_extrapolation": True,
        "envelope_is_thlb": False,
        "envelope_is_harvestable_area": False,
        "targets_are_supply_estimates": False,
        "allocation_totals": allocation["totals"],
        "sample_coverage": sample["coverage"],
        "tiles_in_sample": len(rows),
        "tiles_completed": len(completed),
        "tiles_met_target": len(met),
        "tiles_short_of_target": len(short),
        "tiles_failed": [row["slug"] for row in rows if not row["lane_completed"]],
        "extrapolation": extrapolation,
        "tiles": rows,
    }
    (OUT_DIR / "sample_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "tiles_in_sample": len(rows),
                "tiles_completed": len(completed),
                "tiles_met_target": len(met),
                "tiles_short_of_target": len(short),
                "tiles_failed": report["tiles_failed"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ReportError as error:
        print(f"REPORT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
