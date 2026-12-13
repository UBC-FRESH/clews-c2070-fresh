#!/usr/bin/env python3
"""Compute the verdict for one derived-target lane run.

Reads only artifacts the lane run produced (``lane_status.json``,
``seed.summary.json`` and ``run/``), and refuses to describe a run whose steps
did not all succeed or whose artifacts do not hash to what the run recorded.

Realized shortfall is computed from the simulator: the report's per-period
minimum against the simulator's realized harvested volume. The seed's own
estimates are reported separately and compared against the simulator under an
explicit tolerance, never substituted for it.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
PERIOD_YEARS = 10
HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
STOCK_ACCOUNT = "feature.Yield.managed.Total"
NON_FINITE_TOKENS = {"nan", "inf", "-inf", "NaN", "Infinity", "-Infinity"}
LANE_STEPS = ("build", "validate", "seed", "simulate", "report")

# The only column that is allowed to be entirely null.
OPTIONAL_NULL_COLUMNS = {("report_targets.csv", "maximum")}

# The seed summary rounds to six decimals, so the comparison needs a floor above
# that rounding error while staying far below any real disagreement.
SEED_VS_SIMULATOR_ABS_TOLERANCE_M3 = 1e-3
TARGET_MINIMUM_ABS_TOLERANCE_M3 = 1e-6


class VerdictError(RuntimeError):
    """Raised when the lane artifacts cannot be trusted."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_file(path: Path) -> Path:
    if not path.is_file():
        raise VerdictError(f"missing artifact: {path}")
    return path


def load_lane_status(lane_dir: Path) -> dict:
    status = json.loads(require_file(lane_dir / "lane_status.json").read_text())
    statuses = status.get("statuses", {})
    missing = [step for step in LANE_STEPS if step not in statuses]
    if missing:
        raise VerdictError(f"{lane_dir}: lane_status.json has no status for {missing}")
    failed = {step: statuses[step] for step in LANE_STEPS if statuses[step] != "ok"}
    if failed:
        raise VerdictError(
            f"{lane_dir}: the lane did not complete; non-ok steps {failed}"
        )
    return status


def numeric_columns(frame: pd.DataFrame) -> list[str]:
    return [name for name in frame.columns if frame[name].dtype.kind in "fc"]


def check_finite(name: str, frame: pd.DataFrame) -> dict[str, object]:
    """Return the non-finite report for one frame, treating all-null as an error."""
    offenders: list[str] = []
    null_columns: list[str] = []
    for column in numeric_columns(frame):
        values = frame[column].to_numpy(float)
        if np.all(np.isnan(values)):
            null_columns.append(column)
            if (name, column) not in OPTIONAL_NULL_COLUMNS:
                offenders.append(f"{name}:{column} is entirely null and not optional")
            continue
        if not np.all(np.isfinite(values)):
            offenders.append(f"{name}:{column} carries a non-finite value")
    for column in frame.columns:
        if frame[column].dtype.kind == "O" and frame[column].astype(str).isin(
            NON_FINITE_TOKENS
        ).any():
            offenders.append(f"{name}:{column} carries a non-finite token")
    return {"offenders": offenders, "all_null_columns": null_columns}


def main() -> int:
    if len(sys.argv) < 3:
        raise VerdictError("usage: verdict_derived.py <basis-key> <run-id>")
    key, run_id = sys.argv[1], sys.argv[2]
    lane_dir = SCRATCH / "lanes" / key / run_id

    status = load_lane_status(lane_dir)
    hashes = status["hashes"]

    derivation = json.loads(
        require_file(SCRATCH / "derivation_report.json").read_text()
    )
    entry = next((item for item in derivation["derivations"] if item["key"] == key), None)
    if entry is None:
        raise VerdictError(f"no derivation named {key!r}")

    profile_path = Path(entry["profile_path"])
    targets_path = Path(entry["targets_path"])
    if sha256(require_file(profile_path)) != hashes["profile_sha256"]:
        raise VerdictError(
            f"{profile_path}: the run used a different profile than the current "
            "derivation (hash mismatch)"
        )
    if sha256(require_file(targets_path)) != hashes["targets_sha256"]:
        raise VerdictError(
            f"{targets_path}: the run used different targets than the current "
            "derivation (hash mismatch)"
        )

    seed = json.loads(require_file(lane_dir / "seed.summary.json").read_text())
    schedule_path = require_file(lane_dir / "seed.csv")
    if sha256(schedule_path) != hashes["schedule_sha256"]:
        raise VerdictError(
            f"{schedule_path}: the seed schedule does not hash to what the lane "
            "recorded"
        )
    if abs(float(seed["profile_total_m3"]) - float(entry["profile_total_m3"])) > (
        TARGET_MINIMUM_ABS_TOLERANCE_M3 * 10
    ):
        raise VerdictError(
            "seed profile total "
            f"{seed['profile_total_m3']} does not match the derivation's "
            f"{entry['profile_total_m3']}"
        )

    run_dir = lane_dir / "run"
    product_values = pd.read_csv(require_file(run_dir / "product_values.csv"))
    report_targets = pd.read_csv(require_file(run_dir / "report_targets.csv"))
    report_accounts = pd.read_csv(require_file(run_dir / "report_accounts.csv"))
    account_values = pd.read_csv(require_file(run_dir / "account_values.csv"))

    periods = int(seed["periods"])
    harvest_rows = product_values[product_values["account"] == HARVEST_ACCOUNT]
    if harvest_rows.empty:
        raise VerdictError(f"{run_dir}: no {HARVEST_ACCOUNT} rows in product_values.csv")
    offsets = harvest_rows["offset"].to_numpy(np.int64)
    values = harvest_rows["value"].to_numpy(float)
    realized = np.array(
        [
            float(
                values[
                    (offsets >= period * PERIOD_YEARS)
                    & (offsets < (period + 1) * PERIOD_YEARS)
                ].sum()
            )
            for period in range(periods)
        ]
    )

    target_rows = report_targets[report_targets["account"] == HARVEST_ACCOUNT]
    if len(target_rows) != periods:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: expected exactly {periods} "
            f"{HARVEST_ACCOUNT} rows, found {len(target_rows)}"
        )
    if target_rows["period"].duplicated().any():
        duplicates = sorted(
            int(value) for value in target_rows.loc[target_rows["period"].duplicated(), "period"]
        )
        raise VerdictError(f"{run_dir}/report_targets.csv: duplicate periods {duplicates}")
    target_rows = target_rows.sort_values("period")
    expected_periods = list(range(1, periods + 1))
    actual_periods = [int(value) for value in target_rows["period"]]
    if actual_periods != expected_periods:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: periods {actual_periods} are not "
            f"{expected_periods}"
        )

    minima = target_rows["minimum"].to_numpy(float)
    expected_minimum = float(entry["period_total_m3"])
    stale = [
        int(period)
        for period, value in zip(actual_periods, minima)
        if abs(float(value) - expected_minimum) > TARGET_MINIMUM_ABS_TOLERANCE_M3
    ]
    if stale:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: periods {stale} carry target minima "
            f"that differ from the derivation's period total {expected_minimum}"
        )

    statuses = [str(value) for value in target_rows["status"]]
    realized_shortfall = minima - realized
    met_by_simulator = int(np.sum(realized >= minima - TARGET_MINIMUM_ABS_TOLERANCE_M3))
    met_by_report_status = int(sum(1 for value in statuses if value == "met"))
    short_periods = [
        int(period)
        for period, value in zip(actual_periods, realized_shortfall)
        if value > TARGET_MINIMUM_ABS_TOLERANCE_M3
    ]

    seed_achieved = np.asarray(seed["achieved_m3_per_period"], dtype=float)
    if seed_achieved.size != periods:
        raise VerdictError(
            f"{lane_dir}/seed.summary.json: {seed_achieved.size} achieved periods "
            f"against {periods} expected"
        )
    seed_minus_simulator = seed_achieved - realized
    worst_seed_gap = float(np.max(np.abs(seed_minus_simulator)))
    if worst_seed_gap > SEED_VS_SIMULATOR_ABS_TOLERANCE_M3:
        raise VerdictError(
            f"seed and simulator disagree by {worst_seed_gap} m3 in at least one "
            f"period, above the {SEED_VS_SIMULATOR_ABS_TOLERANCE_M3} m3 tolerance"
        )

    initial_rows = account_values[
        (account_values["account"] == STOCK_ACCOUNT) & (account_values["offset"] == -1)
    ]
    if len(initial_rows) != 1:
        raise VerdictError(
            f"{run_dir}/account_values.csv: expected exactly one offset -1 row for "
            f"{STOCK_ACCOUNT}, found {len(initial_rows)}"
        )
    initial_stock = float(initial_rows["value"].iloc[0])
    stock_rows = report_accounts[report_accounts["account"] == STOCK_ACCOUNT]
    if len(stock_rows) != 1:
        raise VerdictError(
            f"{run_dir}/report_accounts.csv: expected exactly one row for "
            f"{STOCK_ACCOUNT}, found {len(stock_rows)}"
        )
    min_stock = float(stock_rows["min"].iloc[0])
    floor = float(seed["inventory_floor"]) * initial_stock
    margin = min_stock - floor

    frames = {
        "account_values.csv": account_values,
        "product_values.csv": product_values,
        "report_targets.csv": report_targets,
        "report_accounts.csv": report_accounts,
    }
    finite = {name: check_finite(name, frame) for name, frame in frames.items()}
    offenders = [item for report in finite.values() for item in report["offenders"]]
    if offenders:
        raise VerdictError(f"non-finite or unexpected null values: {offenders}")

    verdict = {
        "key": key,
        "run_id": run_id,
        "lane_dir": str(lane_dir),
        "label": entry["label"],
        "basis": entry["basis"],
        "target_m3_per_year": entry["target_m3_per_year"],
        "profile_total_m3_expected": entry["profile_total_m3"],
        "area_turnover_years_assuming_bc_harvest_yield": entry[
            "area_turnover_years_assuming_bc_harvest_yield"
        ],
        "area_turnover_note": entry["area_turnover_note"],
        "ratio_to_placeholder": entry["ratio_to_placeholder"],
        "is_published_base_case": False,
        "is_aac": False,
        "faib_licence": derivation["faib_licence"],
        "lane_statuses": status["statuses"],
        "artifact_hashes": hashes,
        "seed_summary": {
            "feasible": seed["feasible"],
            "feasibility_rule": seed.get("feasibility_rule"),
            "profile_total_m3": seed["profile_total_m3"],
            "scheduled_total_m3": seed["scheduled_total_m3"],
            "scheduled_blocks": seed["scheduled_blocks"],
            "schedule_rows": seed.get("schedule_rows"),
            "periods": periods,
            "periods_met_by_seed_rule": seed.get("periods_met_by_seed_rule"),
            "periods_short": seed.get("periods_short"),
            "min_age": seed.get("min_age"),
            "initial_managed_standing_m3": seed.get("initial_managed_standing_m3"),
            "min_managed_standing_m3": seed["min_managed_standing_m3"],
            "final_managed_standing_m3": seed["final_managed_standing_m3"],
            "inventory_floor_m3": seed.get("inventory_floor_m3"),
            "standing_floor_ok": seed.get("standing_floor_ok"),
        },
        "realized_harvest": {
            "source": "simulator product_values.csv summed by period",
            "realized_m3_by_period": {
                str(period + 1): round(float(value), 6)
                for period, value in enumerate(realized)
            },
            "realized_total_m3": round(float(realized.sum()), 6),
            "target_minimum_m3_by_period": {
                str(period): round(float(value), 6)
                for period, value in zip(actual_periods, minima)
            },
            "report_status_by_period": {
                str(period): value for period, value in zip(actual_periods, statuses)
            },
            "shortfall_m3_by_period": {
                str(period): round(float(value), 6)
                for period, value in zip(actual_periods, realized_shortfall)
            },
            "shortfall_pct_by_period": {
                str(period): round(float(value / minimum) * 100.0, 6)
                for period, value, minimum in zip(
                    actual_periods, realized_shortfall, minima
                )
            },
            "periods_with_shortfall": short_periods,
            "max_shortfall_m3": (
                round(float(np.max(realized_shortfall)), 6) if short_periods else 0.0
            ),
            "max_shortfall_period": (
                int(actual_periods[int(np.argmax(realized_shortfall))])
                if short_periods
                else None
            ),
            "max_overshoot_m3": round(float(-np.min(realized_shortfall)), 6),
            "max_overshoot_period": int(
                actual_periods[int(np.argmin(realized_shortfall))]
            ),
            "min_overshoot_m3": round(float(-np.max(realized_shortfall)), 6),
            "note": (
                "shortfall is signed: a negative value means the period exceeded "
                "its minimum. max_shortfall_m3 is 0.0 when no period fell short, "
                "so it can never be read as the smallest overshoot."
            ),
        },
        "seed_vs_simulator": {
            "tolerance_m3": SEED_VS_SIMULATOR_ABS_TOLERANCE_M3,
            "max_abs_difference_m3": worst_seed_gap,
            "within_tolerance": worst_seed_gap <= SEED_VS_SIMULATOR_ABS_TOLERANCE_M3,
            "note": (
                "the seed's own estimates are reported for comparison only; the "
                "realized figures above come from the simulator"
            ),
        },
        "periods_met": {
            "of": periods,
            "met_by_simulator_vs_minimum": met_by_simulator,
            "met_by_report_status": met_by_report_status,
            "report_target_statuses": report_targets["status"].value_counts().to_dict(),
            "periods_short_by_simulator": short_periods,
        },
        "standing_stock": {
            "source": "simulator account_values.csv and report_accounts.csv",
            "initial_managed_standing_m3": round(initial_stock, 6),
            "min_managed_standing_m3": round(min_stock, 6),
            "inventory_floor_m3": round(floor, 6),
            "margin_above_floor_m3": round(margin, 6),
            "margin_pct_of_floor": round(margin / floor * 100.0, 6),
            "standing_floor_ok": bool(min_stock >= floor),
            "floor_is_ex_post_diagnostic": (
                "the floor is checked after the horizon, not optimized against"
            ),
        },
        "non_finite": {
            "any_non_finite_value": False,
            "columns_with_non_finite_values": [],
            "all_null_columns": {
                name: report["all_null_columns"] for name, report in finite.items()
            },
            "optional_null_columns_permitted": sorted(
                f"{name}:{column}" for name, column in OPTIONAL_NULL_COLUMNS
            ),
            "target_account_value_finite": bool(
                np.all(np.isfinite(target_rows["value"].to_numpy(float)))
            ),
            "target_account_minimum_finite": bool(np.all(np.isfinite(minima))),
        },
    }

    out = lane_dir / f"verdict_{key}.json"
    out.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    (SCRATCH / f"verdict_{key}.json").write_text(
        json.dumps(verdict, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(verdict, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerdictError as error:
        print(f"VERDICT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
