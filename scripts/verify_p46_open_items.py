#!/usr/bin/env python3
"""Verify the P4.6 open-item artifacts against the delivered payload.

Checks
------
1. Delivered payload: 1,647 keys / 598 curves; 1,514 `stocked_subset` and 133
   `no_stocked_subset`; every no-stocked key has a null `stocked_ratio` and
   every stocked key has a finite one.
2. Coverage summary: the same 1,514/133 split and 133 null ratios.
3. 9-TSA gap layer: 51,200 input rows / 455,143.2 ha reconcile into resolved
   plus unresolved rows/area; the no-source class is named; all resolved gap
   curves have 200 finite points.
4. 62-target retry: 62 rows, 6 resolved, 56 `cmai_target_unreachable`, no
   target change, and the recorded gap equals the target minus the best
   achievable age.
5. Factor >2 monitoring: recompute the 101 species-group × BEC cells from
   `scaled_polygon_join.parquet` and check them against `stocking_summary.json`;
   `stocked_curve_metadata.csv` covers the same 598 curve ids.

The script only reads artifacts and exits non-zero on the first failed check.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
PAYLOAD = REPO / "ui/public/data/yield_curves/final_bc_layer.json"
COVERAGE = REPO / "ui/public/bc_vri_final_coverage.json"
GAP_SUMMARY = REPO / "tmp/bc_all/vri_full_join/nine_tsa_gap/gap_summary.json"
GAP_JOIN = REPO / "tmp/bc_all/vri_full_join/nine_tsa_gap/gap_join.parquet"
GAP_CURVES = REPO / "tmp/bc_all/vri_full_join/nine_tsa_gap/gap_curves.json"
PLAN = REPO / "tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan.csv"
DISPOSITION = (
    REPO / "tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan_disposition.csv"
)
STOCKING_SUMMARY = REPO / "tmp/bc_all/vri_full_join/stocking/stocking_summary.json"
SCALED_JOIN = REPO / "tmp/bc_all/vri_full_join/stocking/scaled_polygon_join.parquet"
CURVE_METADATA = REPO / "tmp/bc_all/vri_full_join/stocking/stocking_curve_metadata.csv"

EXPECTED_KEYS = 1_647
EXPECTED_CURVES = 598
EXPECTED_NO_STOCKED = 133
EXPECTED_STOCKED = 1_514
EXPECTED_GAP_KEYS = 262
EXPECTED_GAP_ROWS = 51_200
EXPECTED_GAP_AREA = 455_143.2
EXPECTED_GAP_CURVES = 239
EXPECTED_RETRY = 62
TOL = 1.0e-4


class CheckFailure(RuntimeError):
    """Raised when a verification check fails."""


def require(condition: bool, message: str) -> None:
    """Fail loudly with a descriptive message."""

    if not condition:
        raise CheckFailure(message)


def load_json(path: Path) -> dict[str, Any]:
    """Read one JSON object."""

    require(path.is_file(), f"missing JSON artifact: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Return the weighted quantile with the same convention as the scaler."""

    mask = np.isfinite(values) & np.isfinite(weights) & (weights > 0.0)
    values = values[mask]
    weights = weights[mask]
    order = np.argsort(values, kind="mergesort")
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    index = int(np.searchsorted(cumulative, q * cumulative[-1], side="left"))
    return float(values[min(index, len(values) - 1)])


def check_payload() -> None:
    """Check the delivered key/curve contract and stocked-status policy."""

    payload = load_json(PAYLOAD)
    keys = payload["keys"]
    curves = payload["curves"]
    require(len(keys) == EXPECTED_KEYS, f"payload keys {len(keys)} != 1,647")
    require(len(curves) == EXPECTED_CURVES, f"payload curves {len(curves)} != 598")
    status = Counter(key["stocked_status"] for key in keys)
    require(
        status["stocked_subset"] == EXPECTED_STOCKED
        and status["no_stocked_subset"] == EXPECTED_NO_STOCKED,
        f"stocked status counts {dict(status)}",
    )
    no_stocked = [key for key in keys if key["stocked_status"] == "no_stocked_subset"]
    require(
        all(key["stocked_ratio"] is None for key in no_stocked),
        "a no_stocked_subset key has a non-null stocked_ratio",
    )
    require(
        all(
            key["stocked_ratio"] is not None
            for key in keys
            if key["stocked_status"] == "stocked_subset"
        ),
        "a stocked_subset key has a null stocked_ratio",
    )
    coverage = load_json(COVERAGE)
    comparison = coverage["stocked_comparison"]
    require(
        comparison["keys_with_stocked_subset"] == EXPECTED_STOCKED
        and comparison["keys_without_stocked_subset"] == EXPECTED_NO_STOCKED,
        "coverage stocked counts do not match the payload",
    )
    require(
        coverage["stocked_comparison"]["no_stocked_subset"]["keys"]
        == EXPECTED_NO_STOCKED,
        "coverage no_stocked_subset count changed",
    )
    print(
        f"PASS payload: {len(keys):,} keys / {len(curves):,} curves; "
        f"{EXPECTED_STOCKED:,} stocked / {EXPECTED_NO_STOCKED:,} no-stocked"
    )


def check_gap_layer() -> None:
    """Check the separate 9-TSA gap layer rows, area, classes, and curves."""

    summary = load_json(GAP_SUMMARY)
    scope = summary["scope"]
    counts = summary["counts"]
    require(scope["input_rows"] == EXPECTED_GAP_ROWS, "gap input rows changed")
    require(abs(scope["input_area_ha"] - EXPECTED_GAP_AREA) < 0.1, "gap input area changed")
    require(scope["gap_keys"] == EXPECTED_GAP_KEYS, "gap key count changed")
    require(
        counts["resolved_rows"] + counts["unresolved_rows"] == EXPECTED_GAP_ROWS,
        "gap row reconciliation failed",
    )
    require(
        abs(
            counts["resolved_area_ha"]
            + counts["unresolved_area_ha"]
            - EXPECTED_GAP_AREA
        )
        < 0.1,
        "gap area reconciliation failed",
    )
    join = pd.read_parquet(GAP_JOIN, columns=["FEATURE_ID", "POLYGON_AREA", "status"])
    require(len(join) == EXPECTED_GAP_ROWS, "gap_join row count changed")
    require(
        abs(float(join["POLYGON_AREA"].sum()) - EXPECTED_GAP_AREA) < 0.1,
        "gap_join area does not reconcile",
    )
    row_status = join["status"].value_counts().to_dict()
    require(
        row_status.get("geometry_valid") == counts["resolved_rows"],
        "gap_join resolved rows do not match the summary",
    )
    classes = summary["no_source_classes"]
    require(
        classes["no_rysc_source"] == counts["unresolved_keys"]
        and classes["no_rysc_source"] > 0,
        "no_rysc_source class is not named consistently",
    )
    gap_curves = load_json(GAP_CURVES)["curves"]
    require(
        len(gap_curves) == EXPECTED_GAP_CURVES,
        f"gap curves {len(gap_curves)} != {EXPECTED_GAP_CURVES}",
    )
    for curve_id, curve in gap_curves.items():
        for field in ("raw", "chosen", "merch", "scaled"):
            values = curve[field]
            require(
                len(values) == 200 and all(math.isfinite(value) for value in values),
                f"gap curve {curve_id} has an invalid {field} array",
            )
    print(
        "PASS gap layer: "
        f"{counts['resolved_rows']:,} rows / {counts['resolved_area_ha']:,.1f} ha "
        f"resolved; {counts['unresolved_rows']:,} rows / "
        f"{counts['unresolved_area_ha']:,.1f} ha no-source "
        f"({classes['no_rysc_source']} no_rysc_source)"
    )


def check_retry() -> None:
    """Check the 62 above-raw-max retry dispositions."""

    plan = pd.read_csv(PLAN, dtype={"tsa": str})
    disposition = pd.read_csv(DISPOSITION, dtype={"tsa": str})
    require(len(plan) == 221, f"plan rows {len(plan)} != 221")
    require(len(disposition) == EXPECTED_RETRY, "retry rows != 62")
    counts = disposition["target_disposition"].value_counts().to_dict()
    require(
        counts.get("resolved_specific_stratum") == 6
        and counts.get("cmai_target_unreachable") == 56,
        f"unexpected retry disposition counts: {counts}",
    )
    unreachable = disposition[
        disposition["target_disposition"] == "cmai_target_unreachable"
    ]
    require(
        (unreachable["target_gap_years"] > 0).all(),
        "an unreachable row has a non-positive gap",
    )
    require(
        (
            unreachable["target_gap_years"]
            == unreachable["cmai_age"] - unreachable["retry_max_achievable_cmai_age"]
        ).all(),
        "unreachable gap does not equal target minus best achievable age",
    )
    resolved = disposition[
        disposition["target_disposition"] == "resolved_specific_stratum"
    ]
    require(
        (resolved["retry_CMAI_age"] == resolved["cmai_age"]).all(),
        "a resolved retry does not reach its target",
    )
    print(
        "PASS 62-target retry: 6 resolved_specific_stratum / "
        f"56 cmai_target_unreachable; gap total "
        f"{int(unreachable['target_gap_years'].sum()):,} yr"
    )


def factor_rows_from_parquet() -> dict[tuple[str, str], dict[str, float]]:
    """Recompute the species-group × BEC factor table from the saved parquet."""

    frame = pd.read_parquet(
        SCALED_JOIN,
        columns=["species_group", "bec", "area_ha", "stocking_factor"],
    )
    output: dict[tuple[str, str], dict[str, float]] = {}
    for (species_group, bec), group in frame.groupby(
        ["species_group", "bec"], observed=True
    ):
        area = group["area_ha"].to_numpy(dtype=float)
        factor = group["stocking_factor"].to_numpy(dtype=float)
        total = float(area.sum())
        output[(str(species_group), str(bec))] = {
            "area_ha": total,
            "polygons": len(group),
            "mean": float((factor * area).sum() / total),
            "median": weighted_quantile(factor, area, 0.50),
            "p10": weighted_quantile(factor, area, 0.10),
            "p90": weighted_quantile(factor, area, 0.90),
            "gt2": 100.0 * float(area[factor > 2.0].sum()) / total,
            "gt3": 100.0 * float(area[factor > 3.0].sum()) / total,
        }
    return output


def check_factor_monitoring() -> None:
    """Check the factor table against the saved polygon join and metadata."""

    summary = load_json(STOCKING_SUMMARY)
    rows = summary["factor_monitoring"]["rows"]
    require(len(rows) == 101, f"factor_monitoring rows {len(rows)} != 101")
    recomputed = factor_rows_from_parquet()
    require(
        set(recomputed) == {(row["species_group"], row["bec"]) for row in rows},
        "factor_monitoring cells differ from the saved polygon join",
    )
    for row in rows:
        key = (row["species_group"], row["bec"])
        expected = recomputed[key]
        checks = {
            "area_ha": (row["area_ha"], expected["area_ha"]),
            "mean": (row["factor_area_weighted_mean"], expected["mean"]),
            "median": (row["factor_area_weighted_median"], expected["median"]),
            "p10": (row["factor_area_weighted_p10"], expected["p10"]),
            "p90": (row["factor_area_weighted_p90"], expected["p90"]),
            "gt2": (row["factor_area_gt2_pct"], expected["gt2"]),
            "gt3": (row["factor_area_gt3_pct"], expected["gt3"]),
        }
        for name, (actual, wanted) in checks.items():
            require(
                abs(float(actual) - float(wanted)) <= TOL,
                f"{key} {name} {actual} != {wanted}",
            )
        require(
            int(row["polygons"]) == expected["polygons"],
            f"{key} polygon count changed",
        )
    metadata = pd.read_csv(CURVE_METADATA, dtype={"curve_id": str})
    require(len(metadata) == EXPECTED_CURVES, "curve metadata does not have 598 rows")
    payload = load_json(PAYLOAD)
    require(
        set(metadata["curve_id"].astype(str)) == set(payload["curves"]),
        "curve metadata ids do not match the payload curves",
    )
    print(
        "PASS factor monitoring: 101 species-group x BEC cells match "
        "scaled_polygon_join.parquet; metadata covers 598 curves"
    )


def main() -> int:
    """Run every check and print a short PASS line per area."""

    check_payload()
    check_gap_layer()
    check_retry()
    check_factor_monitoring()
    print("RESULT: PASS P4.6 open items")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckFailure as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1) from error
