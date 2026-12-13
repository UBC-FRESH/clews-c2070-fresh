#!/usr/bin/env python3
"""Compute the verdict from the artifacts the lane actually wrote."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

SCRATCH = Path("/tmp/opencode/scanfi-tile-mf")
COMPILED = SCRATCH / "compiled"
RUN = SCRATCH / "run"

PERIOD_YEARS = 10
HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
NON_FINITE = {"nan", "inf", "-inf", "NaN", "Infinity", "-Infinity"}


def non_finite_columns(frames: dict[str, pd.DataFrame]) -> tuple[list[str], list[str]]:
    """Split non-finite hits into real values and all-empty (unset) columns.

    An all-NaN column is an unset bound, not a non-finite number: the targets
    YAML deliberately sets ``maximum: null``, i.e. no upper bound. A column that
    is only partly NaN, or that carries inf, is a real non-finite value.
    """
    real: list[str] = []
    unset: list[str] = []
    for name, frame in frames.items():
        for column in frame.columns:
            if frame[column].dtype.kind in "fc":
                values = frame[column].to_numpy(float)
                if np.all(np.isfinite(values)):
                    continue
                (unset if np.all(np.isnan(values)) else real).append(f"{name}:{column}")
            elif frame[column].dtype.kind == "O":
                if frame[column].astype(str).isin(NON_FINITE).any():
                    real.append(f"{name}:{column}")
    return real, unset


LANE_STEPS = ("build", "validate", "seed", "simulate", "report")


def lane_exit_codes() -> dict[str, str]:
    """Return the captured exit code of every lane step."""
    codes: dict[str, str] = {}
    for step in LANE_STEPS:
        path = SCRATCH / f"{step}.exit.txt"
        codes[step] = path.read_text().strip() if path.exists() else "not captured"
    return codes


def main() -> int:
    fragments = pd.read_parquet(SCRATCH / "fragments_proxy.parquet")
    compiled_fragments = pd.read_parquet(COMPILED / "fragments.parquet")
    tracks = pd.read_parquet(COMPILED / "tracks.parquet")
    blocks = pd.read_parquet(COMPILED / "blocks.parquet")
    treatments = pd.read_parquet(COMPILED / "treatments.parquet")
    products = pd.read_parquet(COMPILED / "products.parquet")
    seed_summary = json.loads((SCRATCH / "seed.summary.json").read_text())
    account_values = pd.read_csv(RUN / "account_values.csv")
    product_values = pd.read_csv(RUN / "product_values.csv")
    report_targets = pd.read_csv(RUN / "report_targets.csv")
    report_accounts = pd.read_csv(RUN / "report_accounts.csv")
    fragments_report = json.loads((SCRATCH / "fragments_report.json").read_text())

    aflb_ha = float(fragments["AREA_HA"].sum())
    managed_ha = float(fragments.loc[fragments["IFM"] == "managed", "AREA_HA"].sum())
    unmanaged_ha = float(fragments.loc[fragments["IFM"] == "unmanaged", "AREA_HA"].sum())

    managed_tracks = tracks[tracks["name"].str.contains("IFM(managed)", regex=False)]
    unmanaged_tracks = tracks[tracks["name"].str.contains("IFM(unmanaged)", regex=False)]

    periods = int(seed_summary["periods"])
    achieved = np.asarray(seed_summary["achieved_m3_per_year"], dtype=float)
    target = np.asarray(seed_summary["target_m3_per_year"], dtype=float)
    periods_met_seed = int(np.sum(achieved >= target * 0.99))

    # Realized harvest straight from the simulator's own product account, summed
    # into the same 10-year periods the targets use.
    harvest_rows = product_values[product_values["account"] == HARVEST_ACCOUNT]
    realized_by_period: dict[int, float] = {}
    if len(harvest_rows):
        offsets = harvest_rows["offset"].to_numpy(np.int64)
        values = harvest_rows["value"].to_numpy(float)
        for period in range(periods):
            low = period * PERIOD_YEARS
            realized_by_period[period + 1] = float(values[(offsets >= low) & (offsets < low + PERIOD_YEARS)].sum())

    # The report's own per-period target rows.
    target_rows = report_targets[report_targets["account"] == HARVEST_ACCOUNT].sort_values("period")
    realized_report = {
        int(row.period): float(row.value) for row in target_rows.itertuples(index=False)
    }
    minimum_report = {
        int(row.period): float(row.minimum) for row in target_rows.itertuples(index=False)
    }
    statuses = {
        int(row.period): str(row.status) for row in target_rows.itertuples(index=False)
    }
    periods_met_report = int((target_rows["status"] == "met").sum())

    seed_period_m3 = {period + 1: float(achieved[period] * PERIOD_YEARS) for period in range(periods)}
    seed_vs_realized = {
        period: {
            "seed_estimate_m3": round(seed_period_m3[period], 6),
            "simulator_realized_m3": round(realized_by_period.get(period, 0.0), 6),
            "difference_m3": round(
                realized_by_period.get(period, 0.0) - seed_period_m3[period], 6
            ),
        }
        for period in range(1, periods + 1)
    }

    hits, unset_columns = non_finite_columns(
        {
            "account_values.csv": account_values,
            "product_values.csv": product_values,
            "report_targets.csv": report_targets,
            "report_accounts.csv": report_accounts,
        }
    )

    verdict = {
        "node_id": fragments_report["tile"]["node_id"],
        "lane_exit_codes": lane_exit_codes(),
        "land_base": {
            "definition": fragments_report["land_base"]["definition"],
            "label": (
                "screening proxy: treed area outside CPCAD protected and conserved areas "
                "and outside Map of Forest Management in Canada classes 20/31/32/33/40/50"
            ),
            "is_screening_proxy": True,
            "is_legal_harvest_landbase": False,
            "overstates_harvestable_land": fragments_report["land_base"][
                "overstates_harvestable_land"
            ],
            "aflb_ha": round(aflb_ha, 6),
            "managed_ha": round(managed_ha, 6),
            "unmanaged_ha": round(unmanaged_ha, 6),
            "managed_to_aflb_ratio": round(managed_ha / aflb_ha, 12),
            "unmanaged_to_aflb_ratio": round(unmanaged_ha / aflb_ha, 12),
            "managed_to_unmanaged_ratio": round(managed_ha / unmanaged_ha, 12),
        },
        "mf_exclusion": fragments_report["mf_exclusion"],
        "delta_vs_cpcad_only_split": fragments_report["delta_vs_cpcad_only_split"],
        "fragments_table": {
            "rows": int(len(fragments)),
            "managed_rows": int((fragments["IFM"] == "managed").sum()),
            "unmanaged_rows": int((fragments["IFM"] == "unmanaged").sum()),
            "retention_managed_values": sorted(
                fragments.loc[fragments["IFM"] == "managed", "RETENTION"].unique().tolist()
            ),
            "retention_unmanaged_values": sorted(
                fragments.loc[fragments["IFM"] == "unmanaged", "RETENTION"].unique().tolist()
            ),
        },
        "compiled": {
            "fragments": int(len(compiled_fragments)),
            "fragment_area_ha": round(float(compiled_fragments["area_ha"].sum()), 6),
            "blocks": int(blocks["block_id"].nunique()),
            "block_rows": int(len(blocks)),
            "block_area_ha": round(float(blocks["area_ha"].sum()), 6),
            "tracks": int(len(tracks)),
            "managed_tracks": int(len(managed_tracks)),
            "unmanaged_tracks": int(len(unmanaged_tracks)),
            "managed_track_names": managed_tracks["name"].tolist(),
            "managed_block_area_ha": round(
                float(
                    blocks.loc[
                        blocks["track_id"].isin(managed_tracks["track_id"]), "area_ha"
                    ].sum()
                ),
                6,
            ),
            "unmanaged_block_area_ha": round(
                float(
                    blocks.loc[
                        blocks["track_id"].isin(unmanaged_tracks["track_id"]), "area_ha"
                    ].sum()
                ),
                6,
            ),
            "treatments_rows": int(len(treatments)),
            "products_rows": int(len(products)),
            "treatments": treatments[
                treatments["treatment"] == "CC"
            ][["track_id", "begin", "end", "new_track"]].to_dict(orient="records"),
        },
        "seed_summary": {
            "feasible": seed_summary["feasible"],
            "feasibility_rule": seed_summary.get("feasibility_rule"),
            "profile_total_m3": seed_summary["profile_total_m3"],
            "scheduled_total_m3": seed_summary["scheduled_total_m3"],
            "scheduled_blocks": seed_summary["scheduled_blocks"],
            "schedule_rows": seed_summary.get("schedule_rows"),
            "periods": periods,
            "periods_met_by_seed_rule": seed_summary.get("periods_met_by_seed_rule"),
            "periods_short": seed_summary.get("periods_short"),
            "min_age": seed_summary.get("min_age"),
            "initial_managed_standing_m3": seed_summary.get("initial_managed_standing_m3"),
            "min_managed_standing_m3": seed_summary["min_managed_standing_m3"],
            "final_managed_standing_m3": seed_summary["final_managed_standing_m3"],
            "standing_floor_ok": seed_summary.get("standing_floor_ok"),
        },
        "realized_harvest": {
            "product_value_rows": int(len(product_values)),
            "harvest_account_rows": int(len(harvest_rows)),
            "realized_m3_by_period": {k: round(v, 6) for k, v in realized_by_period.items()},
            "realized_total_m3": round(sum(realized_by_period.values()), 6),
            "report_target_value_m3_by_period": {
                k: round(v, 6) for k, v in realized_report.items()
            },
            "report_target_minimum_m3_by_period": {
                k: round(v, 6) for k, v in minimum_report.items()
            },
            "report_target_status_by_period": statuses,
            "seed_vs_realized_by_period": seed_vs_realized,
        },
        "periods_met": {
            "of": periods,
            "met_by_seed_rule_ge_99pct": periods_met_seed,
            "met_by_report_status": periods_met_report,
            "report_target_statuses": report_targets["status"].value_counts().to_dict(),
        },
        "non_finite": {
            "any_non_finite_value": bool(hits),
            "columns_with_non_finite_values": hits,
            "all_empty_columns_that_are_unset_bounds": unset_columns,
            "target_account_value_finite": bool(
                np.all(np.isfinite(target_rows["value"].to_numpy(float)))
            ),
            "target_account_minimum_finite": bool(
                np.all(np.isfinite(target_rows["minimum"].to_numpy(float)))
            ),
            "target_account_maximum_unset_by_design": bool(
                target_rows["maximum"].isna().all()
            ),
        },
        "recipe": fragments_report["recipe"],
    }
    print(json.dumps(verdict, indent=2))
    (SCRATCH / "verdict.json").write_text(json.dumps(verdict, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
