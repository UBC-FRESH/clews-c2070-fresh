#!/usr/bin/env python3
"""P9.3 QC VRI/RSYC taper-basis diagnostic for the front-ended RSYC curves.

This is a **partial taper-basis diagnostic, not a calibration and not a full
like-for-like gate**.  It joins the open Quebec 21M IEQM sample to the final
674 front-ended QC curves and reports

    ratio_at_vri_age = VRI vmb_ha / chosen curve volume at the VRI age

and, for the exact age-100 cohort only,

    ratio_v100 = VRI vmb_ha / chosen curve volume at age 100.

The stocked group CMAI-window comparison is retained as a diagnostic:

    ratio_at_group_cmai = VRI vmb_ha / chosen curve volume at the group CMAI
    target (spruce_fir 85, deciduous 60, pine 60, larch 90, conifer_mixed 60)

with the primary window ``|VRI age - group CMAI| <= 10`` years.  Spruce-fir and
deciduous are the focus groups; the other groups are supporting only.  The
age-class 90 and age-class 110 cohorts are **not** age-100 cohorts and are
supporting diagnostics; they are compared at their own class midpoints:

    ratio_at_class_age = VRI vmb_ha / chosen curve volume at age 90 or 110.

The curve is RSYC total volume converted to a QC **stem-only, under-bark 9.0 cm
merchantable** basis with the Schneider (2013) taper ratios from
``tmp/qc_yield/qc_taper_basis/summary.json``:

    curve_merch_9 = curve_at_group_cmai * taper_ratio
    ratio_taper = VRI vmb_ha / curve_merch_9

QC VRI ``vmb_ha`` includes branches and uses a 9.0 cm outside-bark top, so the
residual branch/bark difference remains.  The result is a partial taper basis,
not full like-for-like; it is not gate eligible until the user reviews it.  No
factor is applied to any curve, no curve is scaled, no curve array is written,
and no further VRI or curve basis conversion is applied.

Join helpers
------------
The script deliberately reuses only the join helpers from the P9.2
``workflows/national/vri_calibration/qc_pilot.py`` module:
``load_ieqm``, ``load_curves``, ``load_catalog``, ``build_lookup``,
``_load_stratum_classifier``, ``_ensure_gpkg``, and ``assign_curves``.  The
basis conversion in that module is quarantined: ``convert_and_score``,
``load_basis``, and every basis-conversion function are not imported, called,
or reimplemented here.  The P9.2 Option A/BFEC-net/gross-QC/BC-proxy outputs
are a diagnostic negative result and are not inputs to this check.

Basis caveat
------------
QC VRI ``vmb_ha`` is gross merchantable (live commercial stems, 9.1 cm,
bark included, before decay/defect/unusable deductions), while the RSYC curve
is total volume.  The ratio mixes that basis difference and stocking.  It is
a level check only, not a basis-corrected validation, and no conversion is
applied.

Inputs
------
- ``tmp/qc_yield/qc_tail_closure/curves.json`` (674 chosen curve arrays)
- ``tmp/qc_yield/qc_tail_closure/metrics.csv``
- ``tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv``
- ``tmp/qc_yield/manual_decode/type_eco_domain_distribution.csv``
- ``ui/public/data/yield_curves/province/QC.json`` (raw catalogue, hashed)
- ``tmp/qc_yield/p9_qc_pilot/work/PRODUITS_IEQM_21M.gpkg`` (extracted from
  ``data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/
  PRODUITS_IEQM_21M_GPKG.zip`` if absent)

Outputs
-------
``tmp/qc_yield/qc_vri_level_check/qc_vri_join.parquet``
``tmp/qc_yield/qc_vri_level_check/qc_vri_level_summary.json``
``tmp/qc_yield/qc_vri_level_check/qc_vri_level_table.csv``
``tmp/qc_yield/qc_vri_level_check/REPORT_qc_vri_level_check.md``
``tmp/qc_yield/qc_vri_level_check/qc_vri_level_check_panels.png``
``notes/reports/p9.3-qc-vri-check.md``

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_vri_level_check.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.vri_calibration import qc_pilot

CURVES_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/curves.json"
METRICS_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/metrics.csv"
PRIOR_PATH = REPO_ROOT / "tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv"
TYPE_DIST_PATH = (
    REPO_ROOT / "tmp/qc_yield/manual_decode/type_eco_domain_distribution.csv"
)
RAW_CATALOGUE_PATH = REPO_ROOT / "ui/public/data/yield_curves/province/QC.json"
GPKG_PATH = REPO_ROOT / "tmp/qc_yield/p9_qc_pilot/work/PRODUITS_IEQM_21M.gpkg"
GPKG_ZIP_PATH = (
    REPO_ROOT
    / "data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/"
    "PRODUITS_IEQM_21M_GPKG.zip"
)
OUTPUT_DIR = REPO_ROOT / "tmp/qc_yield/qc_vri_level_check"
DURABLE_REPORT_PATH = REPO_ROOT / "notes/reports/p9.3-qc-vri-check.md"

EXPECTED_CURVES = 674
CURVE_POINTS = 200
AGES = np.arange(1, CURVE_POINTS + 1, dtype=float)
EXACT_AGE_MIN = 91
EXACT_AGE_MAX = 110
AGE_CLASS_MIDPOINTS = ("90", "110")
EXACT_COHORT = "age_100_exact_91_110"
CLASS_90_COHORT = "age_class_90_midpoint_90"
CLASS_110_COHORT = "age_class_110_midpoint_110"
GROUP_ORDER = ("spruce_fir", "pine", "deciduous", "larch", "conifer_mixed")

# BFEC group CMAI targets from tmp/qc_yield/qc_layer_stratum/REPORT.md.
GROUP_CMAI_TARGET = {
    "spruce_fir": 85,
    "deciduous": 60,
    "pine": 60,
    "larch": 90,
    "conifer_mixed": 60,
}
DECISION_GROUPS = ("spruce_fir", "deciduous")
CMAI_WINDOWS = (5, 10, 20)
PRIMARY_CMAI_WINDOW = 10
CMAI_PLOT_RATIO_CLIP = (0.0, 4.0)
STRATUM_REPORT_PATH = REPO_ROOT / "tmp/qc_yield/qc_layer_stratum/REPORT.md"
TAPER_SUMMARY_PATH = (
    REPO_ROOT / "tmp/qc_yield/qc_taper_basis/summary.json"
)
TAPER_STATUS = "qc_taper_stem_merch_9cm_partial"
TAPER_GROUPS = ("spruce_fir", "deciduous", "conifer_mixed")

# BC stocked mask: BASAL_AREA >= 15 and CROWN_CLOSURE >= 30.
STOCKED_MIN_BASAL_AREA = 15.0
STOCKED_MIN_CROWN_CLOSURE = 30.0
STOCKED_STATUS_ORDER = (
    "stocked",
    "low_basal_area",
    "low_crown_closure",
    "low_basal_area_and_crown_closure",
    "missing_basal_area",
    "missing_crown_closure",
)

EXCLUSION_ORDER = (
    "assigned_uid_missing",
    "no_volume",
    "no_age",
    "group_unmapped",
    "bec_unmapped",
    "type_missing",
    "no_curve_candidate",
    "age_out_of_range",
    "curve_zero_at_vri_age",
)
TABLE_FIELDS = (
    "comparison",
    "cohort",
    "window_years",
    "group",
    "polygons",
    "area_ha",
    "median",
    "p10",
    "p90",
    "mean",
    "area_weighted_mean",
    "area_weighted_median",
    "vri_m3",
    "curve_m3",
    "total_ratio",
)
PLOT_RATIO_CLIP = (0.0, 3.0)
CAVEAT = (
    "VRI `vmb_ha` is gross merchantable with branches and a 9.0 cm "
    "outside-bark top; the curve is RSYC total volume converted with a "
    "stem-only under-bark Schneider 2013 taper. The residual branch/bark "
    "difference remains; this is a partial taper diagnostic, not a full "
    "like-for-like validation."
)
BASIS = {
    "curve": (
        "RSYC total volume converted to QC stem-only under-bark 9.0 cm "
        "merchantable via Schneider 2013 taper (partial)"
    ),
    "vri": (
        "QC vmb_ha gross merchantable, 9.0 cm outside-bark top with bark, "
        "15 cm stump, branches included, before defect"
    ),
    "conversion_applied": True,
    "like_for_like": False,
    "gate_eligible": False,
    "partial": True,
    "reason": (
        "The taper conversion is stem-only and under-bark, while QC VRI "
        "vmb_ha includes branches and uses a 9.0 cm outside-bark top. The "
        "residual branch/bark difference remains; the comparison is partial."
    ),
}
DECISION_GATE = "pending_user_review_partial_taper_basis"


class LevelCheckError(RuntimeError):
    """Raised when an input or intermediate state violates the check contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise LevelCheckError(message)


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _input_record(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing input: {path}")
    return {
        "path": _display_path(path),
        "sha256": _sha256(path),
        "bytes": path.stat().st_size,
    }


def _finite_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    parsed = float(value)
    return parsed if np.isfinite(parsed) else None


def _weighted_quantile(
    values: np.ndarray, weights: np.ndarray, quantile: float
) -> float | None:
    mask = (
        np.isfinite(values)
        & np.isfinite(weights)
        & (weights > 0.0)
    )
    if not mask.any():
        return None
    kept_values = values[mask]
    kept_weights = weights[mask]
    order = np.argsort(kept_values)
    kept_values = kept_values[order]
    kept_weights = kept_weights[order]
    cumulative = np.cumsum(kept_weights) / kept_weights.sum()
    return float(np.interp(quantile, cumulative, kept_values))


def _stats(frame: pd.DataFrame, ratio_column: str, curve_column: str) -> dict[str, Any]:
    """Summarize one comparison cohort with and without area weights."""
    ratios = pd.to_numeric(frame[ratio_column], errors="coerce").to_numpy(float)
    areas = pd.to_numeric(frame["area_ha"], errors="coerce").to_numpy(float)
    curves = pd.to_numeric(frame[curve_column], errors="coerce").to_numpy(float)
    vri = pd.to_numeric(frame["vmb_ha"], errors="coerce").to_numpy(float)
    keep = (
        np.isfinite(ratios)
        & np.isfinite(areas)
        & (areas >= 0.0)
        & np.isfinite(curves)
        & (curves >= 0.0)
        & np.isfinite(vri)
        & (vri >= 0.0)
    )
    ratios = ratios[keep]
    areas = areas[keep]
    curves = curves[keep]
    vri = vri[keep]
    if ratios.size == 0:
        return {
            "polygons": 0,
            "area_ha": 0.0,
            "median": None,
            "p10": None,
            "p90": None,
            "mean": None,
            "area_weighted_mean": None,
            "area_weighted_median": None,
            "vri_m3": 0.0,
            "curve_m3": 0.0,
            "total_ratio": None,
        }

    area_ha = float(areas.sum())
    vri_m3 = float(np.sum(vri * areas))
    curve_m3 = float(np.sum(curves * areas))
    return {
        "polygons": int(ratios.size),
        "area_ha": area_ha,
        "median": float(np.median(ratios)),
        "p10": float(np.quantile(ratios, 0.10)),
        "p90": float(np.quantile(ratios, 0.90)),
        "mean": float(np.mean(ratios)),
        "area_weighted_mean": (
            float(np.sum(ratios * areas) / area_ha) if area_ha > 0.0 else None
        ),
        "area_weighted_median": _weighted_quantile(ratios, areas, 0.50),
        "vri_m3": vri_m3,
        "curve_m3": curve_m3,
        "total_ratio": vri_m3 / curve_m3 if curve_m3 > 0.0 else None,
    }


def _comparison_rows(
    frame: pd.DataFrame,
    comparison: str,
    cohort: str,
    ratio_column: str,
    curve_column: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group in ("overall", *GROUP_ORDER):
        part = frame if group == "overall" else frame.loc[frame["group"] == group]
        if group != "overall" and part.empty:
            continue
        row = _stats(part, ratio_column, curve_column)
        row.update(
            {
                "comparison": comparison,
                "cohort": cohort,
                "group": group,
            }
        )
        rows.append(row)
    return rows


def _comparison_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "overall": next(row for row in rows if row["group"] == "overall"),
        "by_group": [row for row in rows if row["group"] != "overall"],
        "rows": rows,
    }


def _count_table(frame: pd.DataFrame, column: str) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    grouped = (
        frame.groupby(column, dropna=False)
        .agg(polygons=("geocode", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
        .sort_values("polygons", ascending=False)
    )
    return [
        {
            column: str(row[column]),
            "polygons": int(row["polygons"]),
            "area_ha": float(row["area_ha"]),
        }
        for row in grouped.to_dict("records")
    ]


def _exclusion_table(frame: pd.DataFrame) -> list[dict[str, Any]]:
    excluded = frame.loc[frame["exclusion_reason"] != "eligible"]
    grouped = (
        excluded.groupby("exclusion_reason")
        .agg(polygons=("geocode", "size"), area_ha=("area_ha", "sum"))
        .to_dict("index")
    )
    reasons = [
        reason for reason in EXCLUSION_ORDER if reason in grouped
    ] + sorted(set(grouped) - set(EXCLUSION_ORDER))
    return [
        {
            "reason": reason,
            "polygons": int(grouped[reason]["polygons"]),
            "area_ha": float(grouped[reason]["area_ha"]),
        }
        for reason in reasons
    ]


def _age_class_text(value: Any) -> str:
    if pd.isna(value):
        return ""
    text = str(value).strip()
    return text.removesuffix(".0")


def _require_curve_length(chosen: np.ndarray, uid: str) -> None:
    _require(
        len(chosen) == CURVE_POINTS,
        f"curve {uid} has {len(chosen)} chosen points, expected {CURVE_POINTS}",
    )


def _assign_curve_volumes(
    frame: pd.DataFrame, catalog: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    curve_at_age = np.full(len(frame), np.nan, dtype=float)
    curve_v100 = np.full(len(frame), np.nan, dtype=float)
    ages = pd.to_numeric(frame["age_vri_years"], errors="coerce").to_numpy(float)
    for uid, positions in frame.groupby("assigned_qc_uid", sort=False).indices.items():
        key = str(uid).strip()
        if not key or key not in catalog:
            continue
        chosen = catalog[key].chosen_volume
        _require_curve_length(chosen, key)
        curve_at_age[positions] = np.interp(ages[positions], AGES, chosen)
        curve_v100[positions] = float(chosen[CURVE_POINTS // 2 - 1])
    return curve_at_age, curve_v100


def _group_cmai_curve_values(
    frame: pd.DataFrame, catalog: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    """Return each polygon's group CMAI target and curve value at that target."""
    targets = frame["group"].map(GROUP_CMAI_TARGET).to_numpy(dtype=float)
    curve_at_target = np.full(len(frame), np.nan, dtype=float)
    for uid, positions in frame.groupby("assigned_qc_uid", sort=False).indices.items():
        key = str(uid).strip()
        if not key or key not in catalog:
            continue
        chosen = catalog[key].chosen_volume
        _require_curve_length(chosen, key)
        target_values = targets[positions]
        target_mask = np.isfinite(target_values)
        curve_at_target[positions[target_mask]] = np.interp(
            target_values[target_mask], AGES, chosen
        )
    return targets, curve_at_target


def _cohort_loss_breakdown(
    frame: pd.DataFrame,
    definition_mask: np.ndarray,
    included_mask: np.ndarray,
    *,
    exact: bool,
    v100_positive: np.ndarray,
) -> dict[str, Any]:
    """Count why rows that meet a cohort definition were not included."""
    reasons = frame.loc[definition_mask, "exclusion_reason"].value_counts().to_dict()
    no_curve_reasons = (
        "group_unmapped",
        "bec_unmapped",
        "type_missing",
        "no_curve_candidate",
    )
    no_volume = int(reasons.get("no_volume", 0))
    no_age = int(reasons.get("no_age", 0))
    assigned_missing = int(reasons.get("assigned_uid_missing", 0))
    no_curve = int(sum(reasons.get(reason, 0) for reason in no_curve_reasons))
    curve_zero_at_vri_age = int(reasons.get("curve_zero_at_vri_age", 0))
    assigned_mask = (
        frame["assigned_qc_uid"].fillna("").astype(str).ne("").to_numpy()
    )
    v100_zero_diagnostic = int(
        (definition_mask & assigned_mask & ~v100_positive).sum()
    )
    v100_exclusion = 0
    if exact:
        eligible_reason = (frame["exclusion_reason"] == "eligible").to_numpy()
        v100_exclusion = int(
            (
                definition_mask
                & ~included_mask
                & eligible_reason
                & ~v100_positive
            ).sum()
        )
    included = int(included_mask.sum())
    total = int(definition_mask.sum())
    accounted = (
        included
        + no_volume
        + no_age
        + assigned_missing
        + no_curve
        + curve_zero_at_vri_age
        + v100_exclusion
    )
    return {
        "definition_polygons": total,
        "included_polygons": included,
        "no_volume": no_volume,
        "no_age": no_age,
        "assigned_uid_missing": assigned_missing,
        "no_assigned_curve": no_curve,
        "curve_zero_at_vri_age": curve_zero_at_vri_age,
        "curve_zero_v100": v100_exclusion if exact else v100_zero_diagnostic,
        "curve_zero_v100_diagnostic": v100_zero_diagnostic,
        "curve_zero_v100_is_diagnostic": not exact,
        "other": max(0, total - accounted),
    }


def _group_cmai_window_rows(
    frame: pd.DataFrame,
    window_years: int,
    *,
    mask_suffix: str = "",
    scope: str = "all_eligible",
    ratio_column: str = "ratio_at_group_cmai",
    curve_column: str = "curve_at_group_cmai",
    comparison: str = "group_cmai_window",
    basis: str = "total",
) -> list[dict[str, Any]]:
    mask_column = f"in_group_cmai_window_{window_years}{mask_suffix}"
    ordered_groups = (
        *DECISION_GROUPS,
        *(group for group in GROUP_ORDER if group not in DECISION_GROUPS),
    )
    rows: list[dict[str, Any]] = []
    for group in ordered_groups:
        part = frame.loc[(frame["group"] == group) & frame[mask_column]]
        stats = _stats(part, ratio_column, curve_column)
        stats.update(
            {
                "comparison": comparison,
                "cohort": f"{scope}_window_pm_{window_years}",
                "window_years": window_years,
                "group": group,
                "focus_group": group in DECISION_GROUPS,
                "scope": scope,
                "basis": basis,
            }
        )
        rows.append(stats)
    return rows


def _stocked_table(frame: pd.DataFrame) -> list[dict[str, Any]]:
    eligible = frame.loc[frame["eligible_at_vri_age"]]
    grouped = (
        eligible.groupby("stocked_status")
        .agg(polygons=("geocode", "size"), area_ha=("area_ha", "sum"))
        .to_dict("index")
    )
    return [
        {
            "status": status,
            "polygons": int(grouped.get(status, {}).get("polygons", 0)),
            "area_ha": float(grouped.get(status, {}).get("area_ha", 0.0)),
        }
        for status in STOCKED_STATUS_ORDER
    ]


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def _number(value: float | None, digits: int = 4) -> str:
    if value is None or not np.isfinite(value):
        return "n/a"
    return f"{value:,.{digits}f}"


def _integer(value: float | None) -> str:
    if value is None or not np.isfinite(value):
        return "n/a"
    return f"{value:,.0f}"


def _stats_rows_for_report(rows: list[dict[str, Any]]) -> list[list[Any]]:
    return [
        [
            row["group"],
            f"{row['polygons']:,}",
            _number(row["area_ha"], 1),
            _number(row["median"]),
            _number(row["p10"]),
            _number(row["p90"]),
            _number(row["mean"]),
            _number(row["area_weighted_mean"]),
            _number(row["area_weighted_median"]),
            _integer(row["vri_m3"]),
            _integer(row["curve_m3"]),
            _number(row["total_ratio"]),
        ]
        for row in rows
    ]


def _window_rows_for_report(rows: list[dict[str, Any]]) -> list[list[Any]]:
    return [
        [
            row["group"],
            "focus" if row["focus_group"] else "supporting",
            f"{row['polygons']:,}",
            _number(row["area_ha"], 1),
            _number(row["median"]),
            _number(row["p10"]),
            _number(row["p90"]),
            _number(row["mean"]),
            _number(row["area_weighted_mean"]),
            _number(row["area_weighted_median"]),
            _integer(row["vri_m3"]),
            _integer(row["curve_m3"]),
            _number(row["total_ratio"]),
        ]
        for row in rows
    ]


def _taper_compare_rows_for_report(
    group_cmai: dict[str, Any],
    taper_group_cmai: dict[str, Any],
) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for group in DECISION_GROUPS:
        taper_ratio = taper_group_cmai["group_ratios"].get(group)
        for window_years in CMAI_WINDOWS:
            total = next(
                item
                for item in group_cmai["windows"][str(window_years)]
                if item["group"] == group
            )
            taper = next(
                item
                for item in taper_group_cmai["windows"][str(window_years)]
                if item["group"] == group
            )
            rows.append(
                [
                    group,
                    f"±{window_years}",
                    f"{total['polygons']:,}",
                    _number(total["area_ha"], 1),
                    _number(total["median"]),
                    _number(taper["median"]),
                    _number(total["area_weighted_median"]),
                    _number(taper["area_weighted_median"]),
                    _number(total["total_ratio"]),
                    _number(taper["total_ratio"]),
                    _number(taper_ratio, 6),
                ]
            )
    return rows


def _scope_rows_for_report(
    group_cmai: dict[str, Any],
) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for group in DECISION_GROUPS:
        for window_years in CMAI_WINDOWS:
            for scope, key in (
                ("all eligible", "all_eligible_windows"),
                ("stocked", "windows"),
                ("unstocked only", "unstocked_windows"),
            ):
                row = next(
                    item
                    for item in group_cmai[key][str(window_years)]
                    if item["group"] == group
                )
                rows.append(
                    [
                        group,
                        f"±{window_years}",
                        scope,
                        f"{row['polygons']:,}",
                        _number(row["area_ha"], 1),
                        _number(row["median"]),
                        _number(row["area_weighted_median"]),
                        _number(row["total_ratio"]),
                    ]
                )
    return rows


def _build_report(summary: dict[str, Any]) -> str:
    comparisons = summary["comparisons"]
    group_cmai = comparisons["group_cmai_window"]
    taper_group_cmai = comparisons["group_cmai_window_taper"]
    taper_basis = summary["taper_basis"]
    sample = summary["sample"]
    stocked = summary["stocked"]
    basis = summary["basis"]
    decision_gate = summary["decision_gate"]
    join = summary["join"]
    inputs = summary["inputs"]
    verification = summary["verification"]
    exclusion_by_reason = {
        row["reason"]: row for row in summary["exclusions"]["rows"]
    }
    no_volume = exclusion_by_reason.get("no_volume", {"polygons": 0})
    no_age = exclusion_by_reason.get("no_age", {"polygons": 0})

    input_rows = [
        [
            name,
            f"`{info['path']}`",
            f"`{info['sha256']}`",
            f"{info['bytes']:,}",
        ]
        for name, info in inputs.items()
    ]
    sample_rows = [
        ["all 21M polygons", f"{sample['polygons']:,}", _number(sample["area_ha"], 1)],
        [
            "positive `vmb_ha`",
            f"{sample['volume_polygons']:,}",
            _number(sample["volume_area_ha"], 1),
        ],
        [
            "matched to one curve",
            f"{sample['matched_polygons']:,}",
            _number(sample["matched_area_ha"], 1),
        ],
        [
            "eligible at VRI age",
            f"{sample['eligible_polygons']:,}",
            _number(sample["eligible_area_ha"], 1),
        ],
        [
            "stocked (BC-style)",
            f"{sample['stocked_polygons']:,}",
            _number(sample["stocked_area_ha"], 1),
        ],
        [
            "assigned UID missing from catalogue",
            f"{sample['assigned_missing_polygons']:,}",
            _number(sample["assigned_missing_area_ha"], 1),
        ],
        [
            "group CMAI-window ready",
            f"{sample['group_cmai_ready_polygons']:,}",
            _number(sample["group_cmai_ready_area_ha"], 1),
        ],
    ]
    age_source_rows = [
        [row["age_source"], f"{row['polygons']:,}", _number(row["area_ha"], 1)]
        for row in join["age_sources"]
    ]
    level_rows = [
        [row["match_level"], f"{row['polygons']:,}", _number(row["area_ha"], 1)]
        for row in join["levels"]
    ]
    eligible_level_rows = [
        [row["match_level"], f"{row['polygons']:,}", _number(row["area_ha"], 1)]
        for row in join["eligible_levels"]
    ]
    exclusion_rows = [
        [row["reason"], f"{row['polygons']:,}", _number(row["area_ha"], 1)]
        for row in summary["exclusions"]["rows"]
    ]
    stocked_rows = [
        [row["status"], f"{row['polygons']:,}", _number(row["area_ha"], 1)]
        for row in stocked["excluded"]
    ]
    taper_group_rows = [
        [
            row["group"],
            f"{row['n_trees']:,}",
            _number(row["dbh_min_cm"], 1),
            _number(row["dbh_max_cm"], 1),
            _number(row["height_min_m"], 1),
            _number(row["height_max_m"], 1),
            _number(row["total_volume_m3_weighted"], 1),
            _number(row["merch_volume_m3_weighted"], 1),
            _number(row["ratio"], 6),
            row["status"],
        ]
        for row in taper_basis["group_summary"].values()
    ]
    hash_rows = [
        [
            name,
            f"`{info['before']}`",
            f"`{info['after']}`",
            "yes" if info["unchanged"] else "**NO**",
        ]
        for name, info in verification["hashes_before_after"].items()
    ]
    primary_rows = group_cmai["windows"][str(PRIMARY_CMAI_WINDOW)]
    window5_rows = group_cmai["windows"][str(CMAI_WINDOWS[0])]
    deciduous_pm5 = next(
        row for row in window5_rows if row["group"] == "deciduous"
    )
    larch_primary = next(
        row for row in primary_rows if row["group"] == "larch"
    )
    focus_primary = [row for row in primary_rows if row["focus_group"]]
    supporting_primary = [
        row for row in primary_rows if not row["focus_group"]
    ]
    primary_total_by_group = {
        group: next(
            row for row in primary_rows if row["group"] == group
        )
        for group in DECISION_GROUPS
    }
    primary_taper_by_group = {
        group: next(
            row
            for row in taper_group_cmai["windows"][
                str(PRIMARY_CMAI_WINDOW)
            ]
            if row["group"] == group
        )
        for group in DECISION_GROUPS
    }
    cmai_clip_counts = summary["plots"]["cmai_window"]["clip_counts"]
    cmai_clip_note = "; ".join(
        f"{group}: {counts['below']} below, {counts['above']} above "
        f"({counts['share_outside']:.3%})"
        for group, counts in cmai_clip_counts.items()
    )
    cohort_loss_rows = []
    for label, key in (
        ("exact age 91-110", "exact_age_100"),
        ("age-class 90 at midpoint 90", "age_class_90_at_90"),
        ("age-class 110 at midpoint 110", "age_class_110_at_110"),
    ):
        loss = summary["cohorts"][key]["loss_breakdown"]
        cohort_loss_rows.append(
            [
                label,
                f"{loss['definition_polygons']:,}",
                f"{loss['included_polygons']:,}",
                f"{loss['no_volume']:,}",
                f"{loss['no_age']:,}",
                f"{loss['curve_zero_at_vri_age']:,}",
                f"{loss['curve_zero_v100']:,}",
                f"{loss['other']:,}",
            ]
        )

    def stats_section(title: str, block: dict[str, Any], note: str) -> list[str]:
        overall = block["overall"]
        return [
            f"## {title}",
            "",
            note,
            "",
            (
                f"- Overall: **{overall['polygons']:,}** polygons, "
                f"**{_number(overall['area_ha'], 1)} ha**; "
                f"median **{_number(overall['median'])}**, "
                f"p10 **{_number(overall['p10'])}**, "
                f"p90 **{_number(overall['p90'])}**, "
                f"mean **{_number(overall['mean'])}**; "
                f"area-weighted mean **{_number(overall['area_weighted_mean'])}**, "
                f"area-weighted median **{_number(overall['area_weighted_median'])}**."
            ),
            (
                f"- Total VRI **{_integer(overall['vri_m3'])} m3**; "
                f"total curve **{_integer(overall['curve_m3'])} m3**; "
                f"total ratio **{_number(overall['total_ratio'])}**."
            ),
            "",
            _markdown_table(
                [
                    "group",
                    "polygons",
                    "area_ha",
                    "median",
                    "p10",
                    "p90",
                    "mean",
                    "area-w mean",
                    "area-w median",
                    "VRI m3",
                    "curve m3",
                    "total ratio",
                ],
                _stats_rows_for_report(block["rows"]),
            ),
            "",
        ]

    window_headers = [
        "group",
        "role",
        "polygons",
        "area_ha",
        "median",
        "p10",
        "p90",
        "mean",
        "area-w mean",
        "area-w median",
        "VRI m3",
        "curve m3",
        "total ratio",
    ]
    sections: list[str] = [
        "# P9.3 QC taper-basis diagnostic (partial)",
        "",
        f"Generated: {summary['generated_at']}",
        f"Status: **{summary['status']}**",
        "",
        "## CORRECTION",
        "",
        (
            "**The earlier total-basis ratios were mixed-basis and invalid.** "
            "The stocked spruce_fir ±10 total-basis median **1.6265** and "
            "deciduous ±10 total-basis median **1.0849** compared QC VRI gross "
            "merchantable directly with RSYC total volume; they must not be "
            "used for the gate, lock, or any factor. This report now applies "
            "the QC Schneider (2013) stem-only under-bark taper conversion. "
            "That conversion is **partial**, not full like-for-like: the "
            "residual branch/bark difference remains."
        ),
        "",
        f"- Curve basis: {basis['curve']}.",
        f"- VRI basis: {basis['vri']}.",
        (
            f"- Conversion applied: **{str(basis['conversion_applied']).lower()}**; "
            f"like-for-like: **{str(basis['like_for_like']).lower()}**; "
            f"partial: **{str(basis['partial']).lower()}**; gate eligible: "
            f"**{str(basis['gate_eligible']).lower()}**."
        ),
        (
            "- This does not use BC 7.5 cm/PSP ratios or AGB. It uses only "
            "the Quebec Schneider 2013 taper and the measured PEP tree list."
        ),
        f"- Decision gate: `{decision_gate}` (P9.4 remains blocked).",
        "",
        "## QC taper basis (partial)",
        "",
        (
            f"The taper basis uses **{taper_basis['tree_counts']['trees_total']:,}** "
            "measured PEP trees; all are tapered "
            f"({taper_basis['tree_counts']['trees_tapered']:,}); "
            f"{taper_basis['tree_counts']['below_9_at_1_3']:,} are below 9 cm "
            "under-bark at 1.3 m and carry zero merchantable stem, and "
            f"{taper_basis['tree_counts']['endpoint_epsilon_fallback']:,} use "
            "the endpoint-epsilon total-volume retry. DBH range "
            f"{_number(taper_basis['tree_counts']['dbh_min_cm'], 1)}-"
            f"{_number(taper_basis['tree_counts']['dbh_max_cm'], 1)} cm; height "
            f"range {_number(taper_basis['tree_counts']['height_min_m'], 1)}-"
            f"{_number(taper_basis['tree_counts']['height_max_m'], 1)} m."
        ),
        "",
        (
            "`curve_merch_9 = curve_at_group_cmai * taper_ratio`; "
            "`ratio_taper = vmb_ha / curve_merch_9`. Pine and larch have no "
            "PEP taper species in this tree list and remain not available."
        ),
        "",
        _markdown_table(
            [
                "group",
                "trees",
                "dbh min",
                "dbh max",
                "height min",
                "height max",
                "total m3 (weighted)",
                "merch m3 (weighted)",
                "taper ratio",
                "status",
            ],
            taper_group_rows,
        ),
        "",
        "Residual caveats: "
        + " ".join(taper_basis["caveats"]),
        "",
        "## Stocked subset (BC-style)",
        "",
        (
            "BC compared VRI and curves on the stocked subset "
            "(`BASAL_AREA >= 15`, `CROWN_CLOSURE >= 30`). The QC analogue is "
            f"`dendro_pee_tiges_ori.st_ha >= {STOCKED_MIN_BASAL_AREA:g}` and "
            f"dominant-storey `etage_ori.densite >= "
            f"{STOCKED_MIN_CROWN_CLOSURE:g}`. `st_ha` is taken from the "
            "`cat_co_cmp = 'TOT'` dendro row."
        ),
        "",
        (
            "`etage_ori` is joined to the polygon's dominant storey "
            "`pee_ori.et_domi` when that storey is present; otherwise the "
            "maximum `densite` row for the polygon is used. Ties are broken "
            "by null-last `densite` descending, then `etage`, then `fid`; the "
            "ranked join returns one row per polygon."
        ),
        "",
        _markdown_table(["status", "polygons", "area_ha"], stocked_rows),
        "",
        (
            f"All eligible: **{stocked['eligible_all']['polygons']:,}** "
            f"polygons / **{_number(stocked['eligible_all']['area_ha'], 1)} "
            f"ha**; stocked: **{stocked['stocked']['polygons']:,}** / "
            f"**{_number(stocked['stocked']['area_ha'], 1)} ha**. The status "
            "rows are disjoint; the low/missing rows are excluded. "
            "`low_basal_area_any` and `low_crown_closure_any` marginal counts "
            "are in the JSON summary."
        ),
        "",
        "## Stocked group CMAI diagnostics (total and taper bases)",
        "",
        (
            "The total-basis tables compare RSYC total volume directly with "
            "VRI gross merchantable and are mixed-basis diagnostics. The "
            "taper-basis tables apply the QC Schneider 2013 stem-only "
            "under-bark conversion and are partial-basis diagnostics. Neither "
            "is a full like-for-like gate, calibration target, or lock basis."
        ),
        "",
        (
            "`ratio_at_group_cmai = VRI vmb_ha / chosen curve volume at the "
            "group CMAI target`. A polygon enters a window when its VRI age is "
            "within that many years of its group target. The ±5, ±10, and ±20 "
            "windows are nested sensitivities, not independent samples."
        ),
        "",
        (
            "Group targets: spruce_fir **85**, deciduous **60**, pine **60**, "
            "larch **90**, conifer_mixed **60**. Focus groups: **spruce_fir** "
            "and **deciduous**; the other groups are supporting only."
        ),
        "",
        (
            f"Partial-taper diagnostic plot: "
            f"`{summary['plots']['cmai_window']['path']}` — taper-basis ratio "
            "vs VRI age for spruce_fir and deciduous, with the group CMAI "
            "line and ±10-year window shaded; display-clipped to "
            f"{CMAI_PLOT_RATIO_CLIP[0]:g}-{CMAI_PLOT_RATIO_CLIP[1]:g} with the "
            "clip stated; statistics are unclipped."
        ),
        f"Clip counts: {cmai_clip_note}.",
        "",
        "### Primary ±10-year window: focus groups (stocked, total basis, diagnostic)",
        "",
        _markdown_table(
            window_headers, _window_rows_for_report(focus_primary)
        ),
        "",
        "### Primary ±10-year window: supporting groups (stocked, total basis, diagnostic)",
        "",
        _markdown_table(
            window_headers, _window_rows_for_report(supporting_primary)
        ),
        "",
        "### Sensitivity: ±5-year window (stocked, total basis, diagnostic)",
        "",
        _markdown_table(
            window_headers,
            _window_rows_for_report(
                group_cmai["windows"][str(CMAI_WINDOWS[0])]
            ),
        ),
        "",
        "### Sensitivity: ±20-year window (stocked, total basis, diagnostic)",
        "",
        _markdown_table(
            window_headers,
            _window_rows_for_report(
                group_cmai["windows"][str(CMAI_WINDOWS[-1])]
            ),
        ),
        "",
        "### Taper basis: primary ±10-year window (stocked, focus groups)",
        "",
        _markdown_table(
            window_headers,
            _window_rows_for_report(
                [
                    row
                    for row in taper_group_cmai["windows"][
                        str(PRIMARY_CMAI_WINDOW)
                    ]
                    if row["focus_group"]
                ]
            ),
        ),
        "",
        "### Total basis vs taper basis (stocked, focus groups)",
        "",
        _markdown_table(
            [
                "group",
                "window",
                "polygons",
                "area_ha",
                "total median",
                "taper median",
                "total area-w median",
                "taper area-w median",
                "total total ratio",
                "taper total ratio",
                "taper factor",
            ],
            _taper_compare_rows_for_report(group_cmai, taper_group_cmai),
        ),
        "",
        (
            "Taper effect at the primary ±10 window: spruce_fir median "
            f"{_number(primary_total_by_group['spruce_fir']['median'])} "
            "total-basis → "
            f"{_number(primary_taper_by_group['spruce_fir']['median'])} "
            "taper-basis; deciduous "
            f"{_number(primary_total_by_group['deciduous']['median'])} → "
            f"{_number(primary_taper_by_group['deciduous']['median'])}. "
            "The taper conversion **does not close the gap**; it widens the "
            "VRI/curve ratio because the stem-only under-bark taper reduces "
            "the merchantable curve denominator. The residual branch/bark "
            "difference remains, so this is not a full like-for-like basis."
        ),
        "",
        "### Stocked vs all-eligible vs unstocked (focus groups, diagnostic)",
        "",
        (
            "These rows are all diagnostic and non-gateable. Stocked rows are "
            "the stocked subset; all-eligible rows are unfiltered; "
            "unstocked-only rows are eligible polygons excluded by the mask."
        ),
        "",
        _markdown_table(
            [
                "group",
                "window",
                "scope",
                "polygons",
                "area_ha",
                "median",
                "area-w median",
                "total ratio",
            ],
            _scope_rows_for_report(group_cmai),
        ),
        "",
        "## Method",
        "",
        "- Join the QC 21M IEQM sample to the 674 front-ended selected curves with",
        "  the existing hierarchy: exact BEC + group + type-ecologique, then",
        "  BEC + group, then group, then group-province, using the closest target",
        "  and estate-join tie-break (smallest target distance, then CMAI",
        "  distance, then UID).",
        "- `area_ha = superficie`; `vmb_ha` is the `cat_co_cmp = 'TOT'` VRI",
        "  gross merchantable volume; `age` is `cl_age` 20-year class midpoint",
        "  when valid, otherwise `2023 - an_origine`, recorded in `age_source`.",
        "- At-VRI-age eligibility: assigned curve non-empty, `vmb_ha > 0`,",
        "  `1 <= age <= 200`, and `curve_at_vri_age > 0`.",
        (
            "- Stocked subset: `dendro_pee_tiges_ori.st_ha >= "
            f"{STOCKED_MIN_BASAL_AREA:g}` on the `cat_co_cmp = 'TOT'` row and "
            "`etage_ori.densite >= "
            f"{STOCKED_MIN_CROWN_CLOSURE:g}`. `etage_ori` is joined to "
            "`pee_ori.et_domi` when present; otherwise the maximum `densite` "
            "row is used. The ranked join returns one row per polygon and "
            "ties are broken by null-last `densite` descending, `etage`, and "
            "`fid`."
        ),
        "- `curve_at_vri_age = np.interp(age, 1..200, chosen_volume)`;",
        "  `ratio_at_vri_age = vmb_ha / curve_at_vri_age`.",
        "- Exact age-100 cohort: `age_source = an_origine_2023` and",
        "  `91 <= age <= 110`; compared with `chosen_volume[99]` (V100), with",
        "  fields `curve_v100` and `ratio_v100`.",
        "- Age-class cohorts are **not** age-100 ratios: class 90",
        "  (`age_source = cl_age_midpoint`, `cl_age = 90`) is compared with the",
        "  chosen curve at age 90, and class 110 at age 110, with fields",
        "  `curve_at_class_age` and `ratio_at_class_age`. They are reported",
        "  separately and are not pooled with exact ages or with each other.",
        "- Cohort members must satisfy the at-VRI-age eligibility; the exact",
        "  cohort also requires `curve_v100 > 0`, and each class cohort requires",
        "  a positive curve at its own midpoint. Excluded members are counted.",
        "  Ratios are null outside the relevant cohort.",
        (
            "- Group CMAI window: `group_target_cmai` is the BFEC group target "
            "(spruce_fir 85, deciduous 60, pine 60, larch 90, conifer_mixed "
            "60); `curve_at_group_cmai = np.interp(group_target_cmai, 1..200, "
            "chosen_volume)` and `ratio_at_group_cmai = vmb_ha / "
            "curve_at_group_cmai`. Window masks are "
            "`|age - group_target_cmai| <= 5`, `<= 10`, and `<= 20` years. The "
            "primary window is **±10 years**; spruce_fir and deciduous are the "
            "focus groups and the other groups are supporting only. The "
            "diagnostic tables use the **stocked subset**; all-eligible and "
            "unstocked-only ratios are reported alongside. No row is gate "
            "eligible."
        ),
        "",
        "## Basis caveat",
        "",
        f"> {CAVEAT}",
        "",
        "The ratio therefore contains both the merchantable-vs-total basis",
        "difference and stocking. It is not a correction factor and must not be",
        "applied to any curve.",
        "",
        "## Inputs and hashes",
        "",
        _markdown_table(["input", "path", "sha256", "bytes"], input_rows),
        "",
        "## Sample and join",
        "",
        _markdown_table(["item", "polygons", "area_ha"], sample_rows),
        "",
        f"- Selected unique curves: **{join['selected_curve_count']}**.",
        (
            f"- Zero-area polygons: **{sample['zero_area_polygons']:,}** "
            "(kept in polygon counts; zero area weight)."
        ),
        (
            f"- Candidate keys: exact **{join['candidate_summary']['exact_keys']}**, "
            f"BEC+group **{join['candidate_summary']['bec_group_keys']}**, "
            f"group **{join['candidate_summary']['group_keys']}**, "
            f"group-province **{join['candidate_summary']['group_province_keys']}**."
        ),
        "",
        "### Age source",
        "",
        _markdown_table(["age_source", "polygons", "area_ha"], age_source_rows),
        "",
        "### Join level (all polygons)",
        "",
        _markdown_table(["match_level", "polygons", "area_ha"], level_rows),
        "",
        "### Join level (eligible polygons)",
        "",
        _markdown_table(["match_level", "polygons", "area_ha"], eligible_level_rows),
        "",
        "### Exclusions from the at-VRI-age comparison",
        "",
        _markdown_table(["reason", "polygons", "area_ha"], exclusion_rows),
        "",
        "### Cohort loss breakdown",
        "",
        _markdown_table(
            [
                "cohort",
                "definition",
                "included",
                "no_volume",
                "no_age",
                "curve_zero_at_vri_age",
                "curve_zero_v100",
                "other",
            ],
            cohort_loss_rows,
        ),
        "",
        "For exact age-100 rows, `curve_zero_v100` is an exclusion. For class",
        "cohorts it is a diagnostic count only: a zero V100 does not exclude a",
        "class row, because class ratios use the curve at the class midpoint.",
        "",
    ]

    sections += [
        "## Supporting diagnostics",
        "",
        "These tables are mixed-basis supporting diagnostics. No P9.3 gate is",
        "estimable without a QC-specific basis conversion; none of these tables",
        "is a calibration target or lock evidence.",
        "",
    ]
    sections += stats_section(
        "Comparison 1: at the VRI age",
        comparisons["at_vri_age"],
        "Ratio = VRI `vmb_ha` / chosen curve volume at the polygon's VRI age.",
    )
    sections += stats_section(
        "Comparison 2a: exact age-100 cohort (91-110)",
        comparisons["age_100_exact"],
        "Exact ages from `an_origine_2023`; ratio = VRI current volume / chosen "
        "curve volume at age 100.",
    )
    sections += stats_section(
        "Comparison 2b: age-class 90 at midpoint 90 (not age-100)",
        comparisons["age_class_90_at_90"],
        "Ratio = VRI `vmb_ha` / chosen curve volume at age 90, the class "
        "midpoint. This is not an age-100 ratio and is not pooled with exact "
        "ages or class 110.",
    )
    sections += stats_section(
        "Comparison 2c: age-class 110 at midpoint 110 (not age-100)",
        comparisons["age_class_110_at_110"],
        "Ratio = VRI `vmb_ha` / chosen curve volume at age 110, the class "
        "midpoint. This is not an age-100 ratio and is not pooled with exact "
        "ages or class 90.",
    )

    sections += [
        "## Plots",
        "",
        (
            f"- Diagnostic plot: `{summary['plots']['cmai_window']['path']}` — "
            "ratio vs VRI age for spruce_fir and deciduous, with the group CMAI "
            "line and ±10-year window shaded. Display-clipped to "
            f"{CMAI_PLOT_RATIO_CLIP[0]:g}-{CMAI_PLOT_RATIO_CLIP[1]:g}; "
            "statistics are unclipped."
        ),
        (
            f"- Supporting plot: `{summary['plots']['path']}` — (1) VRI volume "
            "vs curve at the VRI age with the 1:1 line; (2) VRI volume vs "
            "chosen V100 for the exact age-100 cohort with the 1:1 line; "
            "(3) ratio distribution by group for comparison 1."
        ),
        (
            f"Supporting panel 3 is display-clipped to {PLOT_RATIO_CLIP[0]:g}-"
            f"{PLOT_RATIO_CLIP[1]:g}; {summary['plots']['clip_counts']['below']} "
            f"points are below and {summary['plots']['clip_counts']['above']} "
            f"above the displayed range "
            f"({summary['plots']['clip_counts']['share_outside']:.3%} of eligible "
            "polygons). The statistics are computed on the full unclipped values."
        ),
        "",
        "## Limitations",
        "",
        "- The QC 21M IEQM input is a per-feuillet sample, not a census; the",
        "  ratios describe this sample only.",
        (
            f"- Of the {sample['polygons']:,} sample polygons, "
            f"{sample['volume_polygons']:,} have positive `vmb_ha`; "
            f"{sample['matched_polygons']:,} of those matched a curve and "
            f"{no_age['polygons']:,} have no usable age. "
            f"{no_volume['polygons']:,} polygons have no positive `vmb_ha`. "
            "No group, BEC, type-ecologique, or candidate exclusion remains "
            "among the positive-volume/age polygons."
        ),
        (
            f"- The sample selects {join['selected_curve_count']} of the 674 "
            "curves. The check covers those selected curves directly; it does "
            "not evaluate the other curves against VRI polygons."
        ),
        (
            "- The group CMAI targets are fixed from the BFEC group target "
            "table (spruce_fir 85, deciduous 60, pine 60, larch 90, "
            "conifer_mixed 60). The ±5, ±10, and ±20 windows are nested "
            "sensitivities, not independent samples. Total-basis rows are "
            "mixed-basis diagnostics; taper-basis rows are partial "
            "diagnostics. Neither is a full like-for-like gate. The other "
            "groups and the age-100/class tables are supporting only. "
            "The deciduous ±5 window "
            f"is thin ({deciduous_pm5['polygons']:,} polygons / "
            f"{_number(deciduous_pm5['area_ha'], 1)} ha) because the 20-year "
            "class midpoints leave few stands within 55-65 years; larch has "
            f"{larch_primary['polygons']:,} eligible polygons in the primary "
            "±10 window."
        ),
        (
            "- Stocked filter fields: `st_ha` from the TOT dendro row and "
            "`etage_ori.densite` joined through `pee_ori.et_domi` with the "
            "maximum-`densite` fallback when the dominant storey row is "
            "absent. Across all sample polygons the join is exact for "
            f"{stocked['etage_join']['exact_dominant_storey_polygons']:,}, "
            "fallback for "
            f"{stocked['etage_join']['max_densite_fallback_polygons']:,}, and "
            f"missing for {stocked['etage_join']['missing_etage_polygons']:,}; "
            "no polygon is duplicated. Eligible stocked/excluded counts are "
            "in the stocked table."
        ),
        (
            "- The QC taper basis is stem-only and under-bark. QC VRI vmb_ha "
            "includes branches and uses a 9.0 cm outside-bark top, so the "
            "residual branch/bark difference remains. The taper uses a 0.15 m "
            "stump (VRI 15 cm); pine and larch have no PEP taper species in "
            "the tree list. The taper basis is partial and not a full "
            "like-for-like calibration."
        ),
        (
            "- The prior candidate group-level spruce_fir factor 1.6131 is "
            "stopped and is not applied. The "
            "`tmp/qc_yield/qc_group_adjusted/` candidate is superseded and "
            "unadjusted. P9.4 is blocked and is not locked."
        ),
        (
            f"- The exact age-100 cohort is small: "
            f"{summary['cohorts']['exact_age_100']['definition_polygons']:,} "
            "polygons meet the exact-age definition, and "
            f"{summary['cohorts']['exact_age_100']['polygons']:,} are eligible "
            f"({summary['cohorts']['exact_age_100']['excluded_not_eligible']:,} "
            "excluded for no positive volume or no eligible curve); the "
            f"eligible rows cover "
            f"{_number(summary['cohorts']['exact_age_100']['area_ha'], 1)} ha, "
            "with ages "
            + ", ".join(
                f"{age} ({count})"
                for age, count in summary["cohorts"]["exact_age_100"][
                    "age_counts"
                ].items()
            )
            + ". Exact ages only appear when `cl_age` is missing or invalid, "
            "because the valid class midpoint takes precedence over "
            "`an_origine`; the cluster is not a representative age-100 sample."
        ),
        (
            "- Age-class 90 and age-class 110 are compared at their own "
            "midpoints (90 and 110), not at age 100. They are not age-100 "
            "proxies and are not pooled with exact ages or with each other."
        ),
        (
            f"- The age-class 110 cohort is empty: the sample has "
            f"{summary['cohorts']['age_class_110_at_110']['sample_polygons']} "
            "polygons with `cl_age = 110`. It is reported as zero and is not "
            "pooled with exact ages or class 90."
        ),
        (
            "- VRI `vmb_ha` is gross merchantable with branches and a 9.0 cm "
            "outside-bark top. The curve is RSYC total volume converted with "
            "the partial stem-only under-bark taper. Residual branch/bark "
            "difference remains; no adjustment factor is applied and no lock "
            "is performed."
        ),
        "",
        "## Verification",
        "",
        _markdown_table(["file", "sha256 before", "sha256 after", "unchanged"], hash_rows),
        "",
        f"- IEQM polygon rows: **{verification['row_count']:,}**.",
        f"- Assigned curve rows: **{verification['assigned_polygons']:,}**.",
        f"- Eligible rows: **{verification['eligible_polygons']:,}**.",
        (
            "- Assigned UIDs all exist in the 674-curve catalogue: "
            f"**{verification['assigned_uids_in_catalog']}**; missing: "
            f"**{len(verification['missing_assigned_uids'])}**."
        ),
        (
            f"- Catalogue size: **{verification['catalog_size']}**; every "
            f"chosen array has 200 points: "
            f"**{verification['chosen_volume_lengths_ok']}**."
        ),
        (
            "- `superficie` finite and non-negative: "
            f"**{verification['area_finite_nonnegative']}**; class-90 rows all "
            f"age 90.0: **{verification['class_90_all_age_90']}**; class-110 "
            f"rows all age 110.0: **{verification['class_110_all_age_110']}**."
        ),
        f"- Curve arrays written: **{verification['curve_arrays_written']}**.",
        (
            "- Per-polygon factor applied: **no**; partial taper basis "
            f"conversion applied: **{str(basis['conversion_applied']).lower()}**; "
            f"full like-for-like: **{str(basis['like_for_like']).lower()}**; "
            "gate eligible: "
            f"**{str(basis['gate_eligible']).lower()}**."
        ),
        "",
        "## Artifacts",
        "",
        f"- `{_display_path(OUTPUT_DIR / 'qc_vri_join.parquet')}`",
        f"- `{_display_path(OUTPUT_DIR / 'qc_vri_level_summary.json')}`",
        f"- `{_display_path(OUTPUT_DIR / 'qc_vri_level_table.csv')}`",
        f"- `{_display_path(OUTPUT_DIR / 'REPORT_qc_vri_level_check.md')}`",
        f"- `{summary['plots']['cmai_window']['path']}`",
        f"- `{summary['plots']['path']}`",
        f"- `{summary['taper_basis']['artifacts']['tree_taper']}`",
        f"- `{summary['taper_basis']['artifacts']['species_ratios']}`",
        f"- `{summary['taper_basis']['artifacts']['summary']}`",
        f"- `{summary['taper_basis']['artifacts']['report']}`",
        f"- `{_display_path(DURABLE_REPORT_PATH)}`",
        "",
        "## Basis caveat and lock status",
        "",
        f"> {CAVEAT}",
        "",
        "The total-basis 1.6265/1.0849 ratios remain invalid. The taper-basis",
        "results are a partial conversion, not a full like-for-like calibration,",
        "and are not calibration targets. P9.4 lock is **blocked pending user**",
        "**review** and is **not** performed. No factor, scaling, tag, merge, or",
        "release occurs.",
        "",
    ]
    return "\n".join(sections)


def _write_panels(frame: pd.DataFrame, output_path: Path) -> dict[str, Any]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    eligible = frame.loc[frame["eligible_at_vri_age"]].copy()
    exact = frame.loc[frame["cohort_exact_age100"]].copy()

    ink = "#1f2933"
    muted = "#6b7280"
    grid = "#d9d4cc"
    background = "#fbfaf7"
    accent = "#c8553d"
    blue = "#1d3557"

    figure, axes = plt.subplots(
        1, 3, figsize=(16.5, 5.8), facecolor=background
    )
    figure.subplots_adjust(
        left=0.055, right=0.985, top=0.83, bottom=0.12, wspace=0.28
    )

    def scatter_panel(
        axis: Any,
        values_x: np.ndarray,
        values_y: np.ndarray,
        title: str,
        xlabel: str,
        ylabel: str,
    ) -> None:
        if values_x.size > 20_000:
            rng = np.random.default_rng(20261206)
            sample = rng.choice(values_x.size, size=20_000, replace=False)
            values_x = values_x[sample]
            values_y = values_y[sample]
        limit = float(max(np.max(values_x), np.max(values_y), 1.0)) * 1.04
        axis.scatter(
            values_x,
            values_y,
            s=3,
            alpha=0.14,
            color=blue,
            linewidths=0,
            rasterized=True,
        )
        axis.plot(
            [0.0, limit],
            [0.0, limit],
            color=accent,
            linewidth=1.4,
            linestyle="--",
            label="1:1",
        )
        axis.set_xlim(0.0, limit)
        axis.set_ylim(0.0, limit)
        axis.set_xlabel(xlabel)
        axis.set_ylabel(ylabel)
        axis.set_title(title, loc="left", color=ink, fontweight="bold")
        axis.grid(color=grid, linewidth=0.7, alpha=0.6)
        axis.set_axisbelow(True)
        axis.legend(frameon=False, fontsize=8, loc="upper left")

    axis = axes[0]
    values_x = eligible["curve_at_vri_age"].to_numpy(float)
    values_y = eligible["vmb_ha"].to_numpy(float)
    median = float(np.median(eligible["ratio_at_vri_age"].to_numpy(float)))
    scatter_panel(
        axis,
        values_x,
        values_y,
        f"A. At VRI age (n={len(eligible):,}; median ratio {median:.2f})",
        "chosen curve volume (m3/ha)",
        "VRI vmb_ha (m3/ha)",
    )

    axis = axes[1]
    if exact.empty:
        axis.text(
            0.5,
            0.5,
            "no exact age-100 cohort polygons",
            ha="center",
            va="center",
            transform=axis.transAxes,
            color=muted,
        )
        axis.set_title("B. Exact age 91-110 (n=0)", loc="left", color=ink)
    else:
        values_x = exact["curve_v100"].to_numpy(float)
        values_y = exact["vmb_ha"].to_numpy(float)
        median = float(np.median(exact["ratio_v100"].to_numpy(float)))
        scatter_panel(
            axis,
            values_x,
            values_y,
            f"B. Exact age 91-110 (n={len(exact):,}; median ratio {median:.2f})",
            "chosen curve V100 (m3/ha)",
            "VRI vmb_ha (m3/ha)",
        )

    axis = axes[2]
    groups = [
        group for group in GROUP_ORDER if group in set(eligible["group"])
    ]
    data = [
        eligible.loc[eligible["group"] == group, "ratio_at_vri_age"].to_numpy(float)
        for group in groups
    ]
    if data:
        boxplot = axis.boxplot(
            data,
            whis=(5, 95),
            showfliers=False,
            patch_artist=True,
            widths=0.55,
            medianprops={"color": accent, "linewidth": 1.6},
            whiskerprops={"color": ink, "linewidth": 0.9},
            capprops={"color": ink, "linewidth": 0.9},
            boxprops={"edgecolor": ink, "linewidth": 0.9},
        )
        for patch in boxplot["boxes"]:
            patch.set_facecolor("#cfe3df")
            patch.set_alpha(0.9)
        weighted_medians = [
            _weighted_quantile(
                part["ratio_at_vri_age"].to_numpy(float),
                part["area_ha"].to_numpy(float),
                0.50,
            )
            for part in (
                eligible.loc[eligible["group"] == group] for group in groups
            )
        ]
        axis.plot(
            np.arange(1, len(groups) + 1),
            weighted_medians,
            linestyle="none",
            marker="D",
            markersize=5,
            color=blue,
            label="area-weighted median",
        )
        labels = [
            f"{group.replace('_', ' ')}\n(n={len(part):,})"
            for group, part in zip(groups, data, strict=True)
        ]
        axis.set_xticks(np.arange(1, len(groups) + 1), labels)
        axis.legend(frameon=False, fontsize=8, loc="upper right")
    all_ratios = eligible["ratio_at_vri_age"].to_numpy(float)
    below = int((all_ratios < PLOT_RATIO_CLIP[0]).sum())
    above = int((all_ratios > PLOT_RATIO_CLIP[1]).sum())
    share_outside = (below + above) / all_ratios.size if all_ratios.size else 0.0
    axis.axhline(1.0, color=accent, linewidth=1.2, linestyle="--", alpha=0.8)
    axis.set_xlim(0.4, len(groups) + 0.6)
    axis.set_ylim(PLOT_RATIO_CLIP[0], PLOT_RATIO_CLIP[1])
    axis.set_ylabel("VRI / curve at VRI age")
    axis.set_xlabel(
        f"display clip {PLOT_RATIO_CLIP[0]:g}-{PLOT_RATIO_CLIP[1]:g}: "
        f"{below} below, {above} above ({share_outside:.1%})",
        fontsize=8,
        color=muted,
    )
    axis.set_title(
        f"C. Ratio by group (clipped {PLOT_RATIO_CLIP[0]:g}-{PLOT_RATIO_CLIP[1]:g})",
        loc="left",
        color=ink,
        fontweight="bold",
    )
    axis.grid(axis="y", color=grid, linewidth=0.7, alpha=0.6)
    axis.set_axisbelow(True)

    figure.suptitle(
        "P9.3 QC VRI/RSYC mixed-basis diagnostic | QC 21M IEQM vs 674 curves",
        x=0.055,
        ha="left",
        fontsize=14,
        color=ink,
        fontweight="bold",
    )
    figure.text(
        0.055,
        0.885,
        "VRI vmb_ha is gross merchantable; RSYC is total volume. "
        "Ratio is a level check only; no conversion applied.",
        ha="left",
        fontsize=9,
        color=muted,
    )
    figure.savefig(
        output_path,
        dpi=150,
        facecolor=background,
        bbox_inches="tight",
    )
    plt.close(figure)
    return {
        "below": below,
        "above": above,
        "share_outside": float(share_outside),
    }


def _write_cmai_window_plot(
    frame: pd.DataFrame, output_path: Path
) -> dict[str, Any]:
    """Plot the partial taper-basis ratio at group CMAI for the focus groups."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink = "#1f2933"
    muted = "#6b7280"
    grid = "#d9d4cc"
    background = "#fbfaf7"
    accent = "#c8553d"
    blue = "#1d3557"
    teal = "#2a9d8f"

    clip_low, clip_high = CMAI_PLOT_RATIO_CLIP
    figure, axes = plt.subplots(
        1, 2, figsize=(13.5, 5.7), facecolor=background
    )
    figure.subplots_adjust(
        left=0.06, right=0.985, top=0.82, bottom=0.12, wspace=0.22
    )
    clip_counts: dict[str, Any] = {}
    for axis, group in zip(axes, DECISION_GROUPS, strict=True):
        target = GROUP_CMAI_TARGET[group]
        part = frame.loc[
            (frame["group"] == group)
            & frame["taper_ready"]
            & frame["stocked"]
        ].copy()
        ages = part["age_vri_years"].to_numpy(float)
        ratios = part["ratio_taper"].to_numpy(float)
        sample_ages = ages
        sample_ratios = ratios
        if ages.size > 20_000:
            rng = np.random.default_rng(20261206)
            sample = rng.choice(ages.size, size=20_000, replace=False)
            sample_ages = ages[sample]
            sample_ratios = ratios[sample]
        below = int((ratios < clip_low).sum())
        above = int((ratios > clip_high).sum())
        share_outside = (
            float((below + above) / ratios.size) if ratios.size else 0.0
        )
        clip_counts[group] = {
            "n": int(ratios.size),
            "below": below,
            "above": above,
            "share_outside": share_outside,
        }
        axis.axvspan(
            target - PRIMARY_CMAI_WINDOW,
            target + PRIMARY_CMAI_WINDOW,
            color=teal,
            alpha=0.14,
            linewidth=0,
            label=f"±{PRIMARY_CMAI_WINDOW} y window",
        )
        axis.axvline(
            target,
            color=accent,
            linewidth=1.5,
            linestyle="--",
            label=f"group CMAI {target}",
        )
        axis.axhline(
            1.0,
            color=muted,
            linewidth=1.0,
            linestyle=":",
            label="ratio 1",
        )
        axis.scatter(
            sample_ages,
            sample_ratios,
            s=3,
            alpha=0.12,
            color=blue,
            linewidths=0,
            rasterized=True,
        )
        primary = np.abs(ages - target) <= PRIMARY_CMAI_WINDOW
        if primary.any():
            primary_median = float(np.median(ratios[primary]))
            primary_label = (
                f"n={int(primary.sum()):,}; median {primary_median:.4f}"
            )
        else:
            primary_label = "n=0"
        axis.set_xlim(0.0, 130.0)
        axis.set_ylim(clip_low, clip_high)
        axis.set_xlabel("VRI age (years)")
        axis.set_ylabel("VRI / curve merch 9 cm (taper)")
        axis.set_title(
            f"{group.replace('_', ' ')} stock taper: CMAI {target} | {primary_label}",
            loc="left",
            color=ink,
            fontweight="bold",
            fontsize=10,
        )
        axis.text(
            0.02,
            0.02,
            f"display clip {clip_low:g}-{clip_high:g}: "
            f"{below} below, {above} above ({share_outside:.1%}); "
            "statistics unclipped",
            transform=axis.transAxes,
            ha="left",
            va="bottom",
            fontsize=7.5,
            color=muted,
        )
        axis.grid(color=grid, linewidth=0.7, alpha=0.6)
        axis.set_axisbelow(True)
        axis.legend(frameon=False, fontsize=8, loc="upper right")

    figure.suptitle(
        "P9.3 stocked group CMAI diagnostic | partial taper basis",
        x=0.06,
        ha="left",
        fontsize=14,
        color=ink,
        fontweight="bold",
    )
    figure.text(
        0.06,
        0.875,
        "Stocked: st_ha >= 15 and densite >= 30. VRI vmb_ha includes "
        "branches/outside-bark top; curve is stem-only under-bark taper. "
        "Partial basis; no factor.",
        ha="left",
        fontsize=9,
        color=muted,
    )
    figure.savefig(
        output_path,
        dpi=150,
        facecolor=background,
        bbox_inches="tight",
    )
    plt.close(figure)
    return clip_counts


def _format_table_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value):
            return ""
        return f"{float(value):.10g}"
    return str(value)


def _write_table(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=TABLE_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    field: _format_table_value(row.get(field))
                    for field in TABLE_FIELDS
                }
            )


def main() -> int:
    _require(
        qc_pilot.METRICS_PATH == METRICS_PATH,
        f"qc_pilot metrics path changed: {qc_pilot.METRICS_PATH}",
    )
    _require(
        qc_pilot.PRIOR_PATH == PRIOR_PATH,
        f"qc_pilot prior path changed: {qc_pilot.PRIOR_PATH}",
    )
    _require(
        qc_pilot.TYPE_DIST_PATH == TYPE_DIST_PATH,
        f"qc_pilot type-distribution path changed: {qc_pilot.TYPE_DIST_PATH}",
    )

    curves_hash_before = _sha256(CURVES_PATH)
    raw_hash_before = _sha256(RAW_CATALOGUE_PATH)

    taper_summary_path = TAPER_SUMMARY_PATH.resolve()
    _require(
        taper_summary_path.is_file(),
        f"missing QC taper basis summary: {taper_summary_path}",
    )
    taper_summary = json.loads(taper_summary_path.read_text(encoding="utf-8"))
    _require(
        isinstance(taper_summary, dict),
        f"{taper_summary_path} must contain a JSON object",
    )
    _require(
        taper_summary.get("status") == TAPER_STATUS,
        f"QC taper basis status is {taper_summary.get('status')!r}, "
        f"expected {TAPER_STATUS!r}",
    )
    taper_group_ratios = {
        group: float(item["ratio"])
        for group, item in taper_summary["group_ratios"].items()
        if item.get("ratio") is not None
    }
    _require(
        all(group in taper_group_ratios for group in TAPER_GROUPS),
        "QC taper basis lacks a required group ratio",
    )

    gpkg_path = qc_pilot._ensure_gpkg(GPKG_PATH, GPKG_ZIP_PATH)
    inputs = {
        "curves": _input_record(CURVES_PATH),
        "metrics": _input_record(METRICS_PATH),
        "prior_crosswalk": _input_record(PRIOR_PATH),
        "type_eco_distribution": _input_record(TYPE_DIST_PATH),
        "raw_qc_catalogue": _input_record(RAW_CATALOGUE_PATH),
        "group_cmai_target_source": _input_record(STRATUM_REPORT_PATH),
        "qc_taper_basis": _input_record(taper_summary_path),
        "ieqm_gpkg": _input_record(gpkg_path),
    }

    curves = qc_pilot.load_curves(CURVES_PATH)
    catalog, catalog_frame = qc_pilot.load_catalog(curves)
    _require(
        len(catalog) == EXPECTED_CURVES,
        f"curve catalogue has {len(catalog)} curves, expected {EXPECTED_CURVES}",
    )
    _require(
        len(catalog_frame) == EXPECTED_CURVES,
        f"curve catalogue frame has {len(catalog_frame)} rows, "
        f"expected {EXPECTED_CURVES}",
    )
    for uid, curve in catalog.items():
        _require_curve_length(curve.chosen_volume, uid)
    lookup = qc_pilot.build_lookup(catalog)
    classifier = qc_pilot._load_stratum_classifier()
    ieqm = qc_pilot.load_ieqm(gpkg_path)
    frame = qc_pilot.assign_curves(ieqm, catalog, lookup, classifier)

    frame = frame.copy()
    area = pd.to_numeric(frame["superficie"], errors="coerce").to_numpy(float)
    _require(
        np.isfinite(area).all(),
        "IEQM superficie has missing or non-finite values",
    )
    _require(
        (area >= 0.0).all(),
        "IEQM superficie contains a negative area",
    )
    frame["area_ha"] = area
    frame["vmb_ha"] = pd.to_numeric(frame["vmb_ha"], errors="coerce")
    ages = pd.to_numeric(frame["age_vri_years"], errors="coerce").to_numpy(float)

    assigned = frame["assigned_qc_uid"].fillna("").astype(str)
    assigned_any = assigned.ne("").to_numpy()
    catalog_uids = set(catalog)
    assigned_missing = assigned_any & ~assigned.isin(catalog_uids).to_numpy()
    assigned_mask = assigned_any & ~assigned_missing
    missing_assigned_uids = sorted(
        set(assigned[assigned_missing]) - catalog_uids,
        key=lambda value: int(value) if str(value).isdigit() else str(value),
    )
    vmb = frame["vmb_ha"].to_numpy(float)
    valid_volume = np.isfinite(vmb) & (vmb > 0.0)
    valid_age = np.isfinite(ages) & (ages >= 1.0) & (ages <= CURVE_POINTS)

    curve_at_vri_age, curve_v100 = _assign_curve_volumes(frame, catalog)
    curve_positive = np.isfinite(curve_at_vri_age) & (curve_at_vri_age > 0.0)
    eligible = assigned_mask & valid_volume & valid_age & curve_positive

    st_ha = pd.to_numeric(frame["st_ha"], errors="coerce").to_numpy(float)
    densite = pd.to_numeric(frame["densite"], errors="coerce").to_numpy(float)
    basal_missing = ~np.isfinite(st_ha)
    crown_missing = ~np.isfinite(densite)
    basal_low = np.isfinite(st_ha) & (st_ha < STOCKED_MIN_BASAL_AREA)
    crown_low = np.isfinite(densite) & (densite < STOCKED_MIN_CROWN_CLOSURE)
    stocked = (
        eligible
        & ~basal_missing
        & ~crown_missing
        & ~basal_low
        & ~crown_low
    )
    unstocked = eligible & ~stocked
    stocked_status = pd.Series("not_eligible", index=frame.index, dtype=object)
    stocked_status.loc[eligible & basal_missing] = "missing_basal_area"
    stocked_status.loc[
        eligible & ~basal_missing & crown_missing
    ] = "missing_crown_closure"
    stocked_status.loc[
        eligible
        & ~basal_missing
        & ~crown_missing
        & basal_low
        & crown_low
    ] = "low_basal_area_and_crown_closure"
    stocked_status.loc[
        eligible
        & ~basal_missing
        & ~crown_missing
        & basal_low
        & ~crown_low
    ] = "low_basal_area"
    stocked_status.loc[
        eligible
        & ~basal_missing
        & ~crown_missing
        & ~basal_low
        & crown_low
    ] = "low_crown_closure"
    stocked_status.loc[stocked] = "stocked"
    frame["st_ha"] = st_ha
    frame["densite"] = densite
    frame["stocked"] = stocked
    frame["unstocked"] = unstocked
    frame["stocked_status"] = stocked_status

    group_target_cmai, curve_at_group_cmai = _group_cmai_curve_values(
        frame, catalog
    )
    group_cmai_positive = (
        np.isfinite(curve_at_group_cmai) & (curve_at_group_cmai > 0.0)
    )
    group_cmai_ready = (
        eligible
        & np.isfinite(group_target_cmai)
        & group_cmai_positive
    )
    ratio_at_group_cmai = np.full(len(frame), np.nan, dtype=float)
    ratio_at_group_cmai[group_cmai_ready] = (
        vmb[group_cmai_ready] / curve_at_group_cmai[group_cmai_ready]
    )

    group_taper_ratio = (
        frame["group"].map(taper_group_ratios).to_numpy(dtype=float)
    )
    curve_merch_9 = np.full(len(frame), np.nan, dtype=float)
    taper_ready_mask = (
        group_cmai_ready
        & np.isfinite(group_taper_ratio)
        & (group_taper_ratio > 0.0)
        & (curve_at_group_cmai > 0.0)
    )
    curve_merch_9[taper_ready_mask] = (
        curve_at_group_cmai[taper_ready_mask]
        * group_taper_ratio[taper_ready_mask]
    )
    ratio_taper = np.full(len(frame), np.nan, dtype=float)
    taper_positive = np.isfinite(curve_merch_9) & (curve_merch_9 > 0.0)
    taper_ready = eligible & taper_positive
    ratio_taper[taper_ready] = vmb[taper_ready] / curve_merch_9[taper_ready]

    ratio_at_vri_age = np.full(len(frame), np.nan, dtype=float)
    ratio_at_vri_age[eligible] = vmb[eligible] / curve_at_vri_age[eligible]

    age_source = frame["age_source"].fillna("").astype(str)
    age_class = frame["cl_age"].map(_age_class_text)
    exact_definition = (
        (age_source == "an_origine_2023").to_numpy()
        & (ages >= EXACT_AGE_MIN)
        & (ages <= EXACT_AGE_MAX)
    )
    class_90_definition = (
        (age_source == "cl_age_midpoint").to_numpy()
        & age_class.eq(AGE_CLASS_MIDPOINTS[0]).to_numpy()
    )
    class_110_definition = (
        (age_source == "cl_age_midpoint").to_numpy()
        & age_class.eq(AGE_CLASS_MIDPOINTS[1]).to_numpy()
    )
    v100_positive = np.isfinite(curve_v100) & (curve_v100 > 0.0)
    exact_age = exact_definition & eligible & v100_positive
    class_90 = class_90_definition & eligible
    class_110 = class_110_definition & eligible
    class_member = class_90 | class_110

    ratio_v100 = np.full(len(frame), np.nan, dtype=float)
    ratio_v100[exact_age] = vmb[exact_age] / curve_v100[exact_age]

    curve_at_class_age = np.full(len(frame), np.nan, dtype=float)
    ratio_at_class_age = np.full(len(frame), np.nan, dtype=float)
    curve_at_class_age[class_member] = curve_at_vri_age[class_member]
    ratio_at_class_age[class_member] = ratio_at_vri_age[class_member]

    frame["vmb_ha"] = vmb
    frame["curve_at_vri_age"] = curve_at_vri_age
    frame["ratio_at_vri_age"] = ratio_at_vri_age
    frame["curve_v100"] = np.where(exact_age, curve_v100, np.nan)
    frame["ratio_v100"] = ratio_v100
    frame["curve_at_class_age"] = curve_at_class_age
    frame["ratio_at_class_age"] = ratio_at_class_age
    frame["group_cmai_target_years"] = group_target_cmai
    frame["curve_at_group_cmai"] = curve_at_group_cmai
    frame["ratio_at_group_cmai"] = ratio_at_group_cmai
    frame["group_cmai_ready"] = group_cmai_ready
    frame["group_taper_ratio"] = group_taper_ratio
    frame["curve_merch_9"] = curve_merch_9
    frame["ratio_taper"] = ratio_taper
    frame["taper_ready"] = taper_ready
    for window_years in CMAI_WINDOWS:
        window_mask = (
            group_cmai_ready
            & (np.abs(ages - group_target_cmai) <= float(window_years))
        )
        frame[f"in_group_cmai_window_{window_years}"] = window_mask
        frame[f"in_group_cmai_window_{window_years}_stocked"] = (
            window_mask & stocked
        )
        frame[f"in_group_cmai_window_{window_years}_unstocked"] = (
            window_mask & unstocked
        )
        frame[f"in_group_cmai_window_{window_years}_taper_stocked"] = (
            window_mask & stocked & taper_ready
        )
        frame[f"in_group_cmai_window_{window_years}_taper_all_eligible"] = (
            window_mask & eligible & taper_ready
        )
        frame[f"in_group_cmai_window_{window_years}_taper_unstocked"] = (
            window_mask & unstocked & taper_ready
        )
    _require(
        bool(np.all(ages[class_90] == 90.0)),
        "class-90 cohort contains a row whose age is not 90.0",
    )
    _require(
        bool(np.all(ages[class_110] == 110.0)),
        "class-110 cohort contains a row whose age is not 110.0",
    )
    frame["eligible_at_vri_age"] = eligible
    frame["cohort_exact_age100"] = exact_age
    frame["cohort_age_class"] = np.select(
        [class_90, class_110],
        ["cl_age_90", "cl_age_110"],
        default="",
    )
    frame["cohort_label"] = np.select(
        [exact_age, class_90, class_110],
        [EXACT_COHORT, CLASS_90_COHORT, CLASS_110_COHORT],
        default="",
    )
    frame["curve_group"] = frame["assigned_qc_uid"].fillna("").astype(str).map(
        lambda uid: catalog[uid].group if uid in catalog else ""
    )
    frame["target_cmai_age_years"] = pd.to_numeric(
        frame["target_cmai_age_years"], errors="coerce"
    )
    frame["curve_cmai_age_years"] = frame["assigned_qc_uid"].fillna("").astype(str).map(
        lambda uid: catalog[uid].cmai_age if uid in catalog else np.nan
    )

    # Explicit exclusion precedence:
    # assigned_uid_missing -> unassigned match-level reason -> no_volume ->
    # age_out_of_range -> curve_zero_at_vri_age -> eligible.
    exclusion_reason = pd.Series("eligible", index=frame.index, dtype=object)
    exclusion_reason.loc[assigned_missing] = "assigned_uid_missing"
    exclusion_reason.loc[~assigned_any] = frame.loc[
        ~assigned_any, "match_level"
    ].astype(str)
    exclusion_reason.loc[assigned_mask & ~valid_volume] = "no_volume"
    exclusion_reason.loc[
        assigned_mask & valid_volume & ~valid_age
    ] = "age_out_of_range"
    exclusion_reason.loc[
        assigned_mask & valid_volume & valid_age & ~curve_positive
    ] = "curve_zero_at_vri_age"
    frame["exclusion_reason"] = exclusion_reason

    comparisons = {
        "group_cmai_window": {
            "targets": dict(GROUP_CMAI_TARGET),
            "focus_groups": list(DECISION_GROUPS),
            "primary_window_years": PRIMARY_CMAI_WINDOW,
            "windows_years": list(CMAI_WINDOWS),
            "scope": "stocked",
            "stocked_definition": (
                f"st_ha >= {STOCKED_MIN_BASAL_AREA:g} and "
                f"densite >= {STOCKED_MIN_CROWN_CLOSURE:g}"
            ),
            "windows": {
                str(window_years): _group_cmai_window_rows(
                    frame,
                    window_years,
                    mask_suffix="_stocked",
                    scope="stocked",
                )
                for window_years in CMAI_WINDOWS
            },
            "all_eligible_windows": {
                str(window_years): _group_cmai_window_rows(
                    frame,
                    window_years,
                    scope="all_eligible",
                )
                for window_years in CMAI_WINDOWS
            },
            "unstocked_windows": {
                str(window_years): _group_cmai_window_rows(
                    frame,
                    window_years,
                    mask_suffix="_unstocked",
                    scope="unstocked_only",
                )
                for window_years in CMAI_WINDOWS
            },
        },
        "group_cmai_window_taper": {
            "status": TAPER_STATUS,
            "group_ratios": dict(taper_group_ratios),
            "scope": "stocked",
            "windows": {
                str(window_years): _group_cmai_window_rows(
                    frame,
                    window_years,
                    mask_suffix="_taper_stocked",
                    scope="stocked",
                    ratio_column="ratio_taper",
                    curve_column="curve_merch_9",
                    comparison="group_cmai_window_taper",
                    basis="taper_9cm_stem",
                )
                for window_years in CMAI_WINDOWS
            },
            "all_eligible_windows": {
                str(window_years): _group_cmai_window_rows(
                    frame,
                    window_years,
                    mask_suffix="_taper_all_eligible",
                    scope="all_eligible",
                    ratio_column="ratio_taper",
                    curve_column="curve_merch_9",
                    comparison="group_cmai_window_taper",
                    basis="taper_9cm_stem",
                )
                for window_years in CMAI_WINDOWS
            },
            "unstocked_windows": {
                str(window_years): _group_cmai_window_rows(
                    frame,
                    window_years,
                    mask_suffix="_taper_unstocked",
                    scope="unstocked_only",
                    ratio_column="ratio_taper",
                    curve_column="curve_merch_9",
                    comparison="group_cmai_window_taper",
                    basis="taper_9cm_stem",
                )
                for window_years in CMAI_WINDOWS
            },
        },
        "at_vri_age": _comparison_block(
            _comparison_rows(
                frame.loc[eligible],
                "at_vri_age",
                "all_eligible",
                "ratio_at_vri_age",
                "curve_at_vri_age",
            )
        ),
        "age_100_exact": _comparison_block(
            _comparison_rows(
                frame.loc[exact_age],
                "age_100_exact",
                EXACT_COHORT,
                "ratio_v100",
                "curve_v100",
            )
        ),
        "age_class_90_at_90": _comparison_block(
            _comparison_rows(
                frame.loc[class_90],
                "age_class_90_at_midpoint",
                CLASS_90_COHORT,
                "ratio_at_class_age",
                "curve_at_class_age",
            )
        ),
        "age_class_110_at_110": _comparison_block(
            _comparison_rows(
                frame.loc[class_110],
                "age_class_110_at_midpoint",
                CLASS_110_COHORT,
                "ratio_at_class_age",
                "curve_at_class_age",
            )
        ),
    }

    eligible_frame = frame.loc[eligible]
    stocked_frame = frame.loc[stocked]
    matched_frame = frame.loc[assigned_mask]
    volume_frame = frame.loc[valid_volume]
    exclusion_rows = _exclusion_table(frame)
    stocked_rows = _stocked_table(frame)
    etage_source_counts = {
        str(key): int(value)
        for key, value in frame["etage_source"]
        .fillna("missing")
        .value_counts()
        .items()
    }
    low_basal_area_any = int((eligible & basal_low).sum())
    low_crown_closure_any = int((eligible & crown_low).sum())
    missing_basal_area = int((eligible & basal_missing).sum())
    missing_crown_closure = int((eligible & crown_missing).sum())
    selected_uids = set(eligible_frame["assigned_qc_uid"])
    _require(
        all(uid in catalog for uid in selected_uids),
        "an eligible assigned UID is missing from the curve catalogue",
    )
    _require(
        not np.isfinite(ratio_v100[~exact_age]).any(),
        "ratio_v100 was populated outside the exact age-100 cohort",
    )
    _require(
        not np.isfinite(ratio_at_class_age[~class_member]).any(),
        "ratio_at_class_age was populated outside the age-class cohorts",
    )
    _require(
        np.allclose(
            ratio_at_class_age[class_member],
            ratio_at_vri_age[class_member],
        ),
        "age-class ratio does not equal the ratio at the class midpoint age",
    )

    cohort_losses = {
        "exact_age_100": _cohort_loss_breakdown(
            frame,
            exact_definition,
            exact_age,
            exact=True,
            v100_positive=v100_positive,
        ),
        "age_class_90_at_90": _cohort_loss_breakdown(
            frame,
            class_90_definition,
            class_90,
            exact=False,
            v100_positive=v100_positive,
        ),
        "age_class_110_at_110": _cohort_loss_breakdown(
            frame,
            class_110_definition,
            class_110,
            exact=False,
            v100_positive=v100_positive,
        ),
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plot_path = OUTPUT_DIR / "qc_vri_level_check_panels.png"
    clip_counts = _write_panels(frame, plot_path)
    cmai_plot_path = OUTPUT_DIR / "qc_vri_cmai_window.png"
    cmai_clip_counts = _write_cmai_window_plot(frame, cmai_plot_path)

    curves_hash_after = _sha256(CURVES_PATH)
    raw_hash_after = _sha256(RAW_CATALOGUE_PATH)
    _require(
        curves_hash_before == curves_hash_after,
        "tmp/qc_yield/qc_tail_closure/curves.json changed during the run",
    )
    _require(
        raw_hash_before == raw_hash_after,
        "ui/public/data/yield_curves/province/QC.json changed during the run",
    )

    table_rows: list[dict[str, Any]] = []
    for comparison_key in (
        "group_cmai_window",
        "group_cmai_window_taper",
    ):
        for window_years in CMAI_WINDOWS:
            for key in (
                "windows",
                "all_eligible_windows",
                "unstocked_windows",
            ):
                table_rows.extend(
                    comparisons[comparison_key][key][str(window_years)]
                )
    for key in (
        "at_vri_age",
        "age_100_exact",
        "age_class_90_at_90",
        "age_class_110_at_110",
    ):
        table_rows.extend(comparisons[key]["rows"])

    summary: dict[str, Any] = {
        "artifact": "qc_vri_level_check_v3",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": TAPER_STATUS,
        "decision_gate": DECISION_GATE,
        "basis": dict(BASIS),
        "taper_basis": {
            "status": taper_summary["status"],
            "path": _display_path(taper_summary_path),
            "sha256": inputs["qc_taper_basis"]["sha256"],
            "group_ratios": dict(taper_group_ratios),
            "group_summary": taper_summary["group_ratios"],
            "tree_counts": taper_summary["tree_counts"],
            "species_ratios": taper_summary["species_ratios"],
            "caveats": taper_summary["caveats"],
            "curve_merch_9_definition": (
                "curve_at_group_cmai * group_taper_ratio"
            ),
            "ratio_taper_definition": "vmb_ha / curve_merch_9",
            "partial": True,
            "artifacts": taper_summary["artifacts"],
        },
        "caveat": CAVEAT,
        "inputs": inputs,
        "sample": {
            "polygons": len(frame),
            "area_ha": float(frame["area_ha"].sum()),
            "volume_polygons": int(valid_volume.sum()),
            "volume_area_ha": float(volume_frame["area_ha"].sum()),
            "matched_polygons": int(assigned_mask.sum()),
            "matched_area_ha": float(matched_frame["area_ha"].sum()),
            "assigned_missing_polygons": int(assigned_missing.sum()),
            "assigned_missing_area_ha": float(
                frame.loc[assigned_missing, "area_ha"].sum()
            ),
            "group_cmai_ready_polygons": int(group_cmai_ready.sum()),
            "group_cmai_ready_area_ha": float(
                frame.loc[group_cmai_ready, "area_ha"].sum()
            ),
            "eligible_polygons": int(eligible.sum()),
            "eligible_area_ha": float(eligible_frame["area_ha"].sum()),
            "stocked_polygons": int(stocked.sum()),
            "stocked_area_ha": float(stocked_frame["area_ha"].sum()),
            "stocked_area_share_of_eligible": (
                float(
                    stocked_frame["area_ha"].sum()
                    / eligible_frame["area_ha"].sum()
                )
                if eligible_frame["area_ha"].sum() > 0.0
                else None
            ),
            "eligible_area_share_of_total": (
                float(eligible_frame["area_ha"].sum() / frame["area_ha"].sum())
                if frame["area_ha"].sum() > 0.0
                else None
            ),
            "zero_area_polygons": int((frame["area_ha"] <= 0.0).sum()),
        },
        "stocked": {
            "definition": (
                f"st_ha >= {STOCKED_MIN_BASAL_AREA:g} and "
                f"densite >= {STOCKED_MIN_CROWN_CLOSURE:g}"
            ),
            "source_fields": {
                "st_ha": (
                    "dendro_pee_tiges_ori.st_ha "
                    "(cat_co_cmp='TOT')"
                ),
                "densite": "etage_ori.densite",
                "dominant_storey": "pee_ori.et_domi",
                "join_rule": (
                    "Join etage_ori to the polygon's dominant storey "
                    "pee_ori.et_domi when that storey is present; otherwise "
                    "use the maximum densite row for the polygon. Ties are "
                    "broken by null-last densite desc, etage code, and fid. "
                    "The ranked CTE returns one etage row per polygon."
                ),
            },
            "eligible_all": {
                "polygons": int(eligible.sum()),
                "area_ha": float(eligible_frame["area_ha"].sum()),
            },
            "stocked": {
                "polygons": int(stocked.sum()),
                "area_ha": float(stocked_frame["area_ha"].sum()),
            },
            "excluded": stocked_rows,
            "marginal": {
                "low_basal_area_any": low_basal_area_any,
                "low_crown_closure_any": low_crown_closure_any,
                "missing_basal_area": missing_basal_area,
                "missing_crown_closure": missing_crown_closure,
            },
            "etage_join": {
                "exact_dominant_storey_polygons": etage_source_counts.get(
                    "exact_dominant_storey", 0
                ),
                "max_densite_fallback_polygons": etage_source_counts.get(
                    "max_densite_fallback", 0
                ),
                "missing_etage_polygons": etage_source_counts.get("missing", 0),
                "duplicate_polygons": 0,
            },
        },
        "join": {
            "hierarchy": [
                "exact_bec_group_type",
                "bec_group",
                "group",
                "group_province",
                "no_curve_candidate",
            ],
            "levels": _count_table(frame, "match_level"),
            "eligible_levels": _count_table(eligible_frame, "match_level"),
            "age_sources": _count_table(frame, "age_source"),
            "eligible_age_sources": _count_table(eligible_frame, "age_source"),
            "candidate_summary": {
                "exact_keys": len(lookup.exact),
                "bec_group_keys": len(lookup.bec_group),
                "group_keys": len(lookup.group),
                "group_province_keys": len(lookup.group_province),
                "max_candidates_exact": int(
                    max((len(uids) for uids in lookup.exact.values()), default=0)
                ),
                "max_candidates_bec_group": int(
                    max((len(uids) for uids in lookup.bec_group.values()), default=0)
                ),
                "max_candidates_group": int(
                    max((len(uids) for uids in lookup.group.values()), default=0)
                ),
            },
            "selected_curve_count": int(eligible_frame["assigned_qc_uid"].nunique()),
            "eligible_match_candidate_count_median": (
                float(eligible_frame["match_candidate_count"].median())
                if len(eligible_frame)
                else None
            ),
            "eligible_ambiguity_count_median": (
                float(eligible_frame["ambiguity_count"].median())
                if len(eligible_frame)
                else None
            ),
        },
        "exclusions": {
            "polygons": int(len(frame) - int(eligible.sum())),
            "area_ha": float(
                frame.loc[~eligible, "area_ha"].sum()
            ),
            "rows": exclusion_rows,
        },
        "cohorts": {
            "exact_age_100": {
                "label": EXACT_COHORT,
                "definition": (
                    "age_source = an_origine_2023 and 91 <= age <= 110"
                ),
                "comparison_age_years": 100,
                "curve_field": "curve_v100",
                "ratio_field": "ratio_v100",
                "not_age_100": False,
                "definition_polygons": int(exact_definition.sum()),
                "polygons": int(exact_age.sum()),
                "area_ha": float(frame.loc[exact_age, "area_ha"].sum()),
                "excluded_not_eligible": int(
                    exact_definition.sum() - exact_age.sum()
                ),
                "age_counts": {
                    str(int(age)): int(count)
                    for age, count in frame.loc[exact_age, "age_vri_years"]
                    .value_counts()
                    .sort_index()
                    .items()
                },
                "loss_breakdown": cohort_losses["exact_age_100"],
            },
            "age_class_90_at_90": {
                "label": CLASS_90_COHORT,
                "definition": "age_source = cl_age_midpoint and cl_age = 90",
                "comparison_age_years": 90,
                "curve_field": "curve_at_class_age",
                "ratio_field": "ratio_at_class_age",
                "not_age_100": True,
                "definition_polygons": int(class_90_definition.sum()),
                "polygons": int(class_90.sum()),
                "area_ha": float(frame.loc[class_90, "area_ha"].sum()),
                "excluded_not_eligible": int(
                    class_90_definition.sum() - class_90.sum()
                ),
                "sample_polygons": int(age_class.eq("90").sum()),
                "loss_breakdown": cohort_losses["age_class_90_at_90"],
            },
            "age_class_110_at_110": {
                "label": CLASS_110_COHORT,
                "definition": "age_source = cl_age_midpoint and cl_age = 110",
                "comparison_age_years": 110,
                "curve_field": "curve_at_class_age",
                "ratio_field": "ratio_at_class_age",
                "not_age_100": True,
                "definition_polygons": int(class_110_definition.sum()),
                "polygons": int(class_110.sum()),
                "area_ha": float(frame.loc[class_110, "area_ha"].sum()),
                "excluded_not_eligible": int(
                    class_110_definition.sum() - class_110.sum()
                ),
                "sample_polygons": int(age_class.eq("110").sum()),
                "loss_breakdown": cohort_losses["age_class_110_at_110"],
                "note": (
                    "The 21M sample contains zero polygons with cl_age = 110; "
                    "the cohort is empty and is reported as zero, not pooled."
                ),
            },
        },
        "comparisons": comparisons,
        "plots": {
            "path": _display_path(plot_path),
            "panels": [
                "VRI volume vs curve at VRI age, 1:1",
                "VRI volume vs curve V100, exact age 91-110, 1:1",
                "ratio by group, display-clipped",
            ],
            "ratio_clip": list(PLOT_RATIO_CLIP),
            "clip_counts": clip_counts,
            "cmai_window": {
                "path": _display_path(cmai_plot_path),
                "basis": "taper_9cm_stem_partial",
                "panels": [
                    "spruce_fir taper ratio at group CMAI 85",
                    "deciduous taper ratio at group CMAI 60",
                ],
                "ratio_clip": list(CMAI_PLOT_RATIO_CLIP),
                "clip_counts": cmai_clip_counts,
            },
        },
        "verification": {
            "row_count": len(frame),
            "assigned_polygons": int(assigned_mask.sum()),
            "assigned_any_polygons": int(assigned_any.sum()),
            "assigned_missing_polygons": int(assigned_missing.sum()),
            "assigned_uids_in_catalog": not missing_assigned_uids,
            "missing_assigned_uids": missing_assigned_uids,
            "catalog_size": len(catalog),
            "chosen_volume_lengths_ok": True,
            "area_finite_nonnegative": True,
            "class_90_all_age_90": bool(np.all(ages[class_90] == 90.0)),
            "class_110_all_age_110": bool(np.all(ages[class_110] == 110.0)),
            "eligible_polygons": int(eligible.sum()),
            "stocked_mask_applied": True,
            "stocked_polygons": int(stocked.sum()),
            "stocked_area_ha": float(stocked_frame["area_ha"].sum()),
            "taper_status": TAPER_STATUS,
            "taper_ready_polygons": int(taper_ready.sum()),
            "taper_basis_conversion_applied": True,
            "full_like_for_like": False,
            "curve_arrays_written": False,
            "curve_arrays_unchanged": curves_hash_before == curves_hash_after,
            "raw_catalogue_unchanged": raw_hash_before == raw_hash_after,
            "factor_applied": False,
            "basis_conversion_applied": True,
            "hashes_before_after": {
                "qc_tail_closure_curves_json": {
                    "before": curves_hash_before,
                    "after": curves_hash_after,
                    "unchanged": curves_hash_before == curves_hash_after,
                },
                "raw_qc_catalogue_json": {
                    "before": raw_hash_before,
                    "after": raw_hash_after,
                    "unchanged": raw_hash_before == raw_hash_after,
                },
            },
        },
    }
    _require(
        summary["sample"]["eligible_polygons"] == summary["verification"]["eligible_polygons"],
        "eligible count mismatch",
    )
    _require(
        summary["sample"]["matched_polygons"] == summary["verification"]["assigned_polygons"],
        "assigned count mismatch",
    )

    _write_table(OUTPUT_DIR / "qc_vri_level_table.csv", table_rows)

    parquet_columns = [
        "geocode",
        "area_ha",
        "group",
        "bec",
        "type_eco",
        "cl_age",
        "age_vri_years",
        "age_source",
        "et_domi",
        "st_ha",
        "densite",
        "etage",
        "etage_source",
        "stocked",
        "unstocked",
        "stocked_status",
        "assigned_qc_uid",
        "curve_group",
        "match_level",
        "match_candidate_count",
        "ambiguity_count",
        "target_cmai_age_years",
        "curve_cmai_age_years",
        "vmb_ha",
        "curve_at_vri_age",
        "ratio_at_vri_age",
        "curve_v100",
        "ratio_v100",
        "curve_at_class_age",
        "ratio_at_class_age",
        "group_cmai_target_years",
        "curve_at_group_cmai",
        "ratio_at_group_cmai",
        "group_taper_ratio",
        "curve_merch_9",
        "ratio_taper",
        "group_cmai_ready",
        "taper_ready",
        "in_group_cmai_window_5",
        "in_group_cmai_window_10",
        "in_group_cmai_window_20",
        "in_group_cmai_window_5_stocked",
        "in_group_cmai_window_10_stocked",
        "in_group_cmai_window_20_stocked",
        "in_group_cmai_window_5_unstocked",
        "in_group_cmai_window_10_unstocked",
        "in_group_cmai_window_20_unstocked",
        "in_group_cmai_window_5_taper_stocked",
        "in_group_cmai_window_10_taper_stocked",
        "in_group_cmai_window_20_taper_stocked",
        "in_group_cmai_window_5_taper_all_eligible",
        "in_group_cmai_window_10_taper_all_eligible",
        "in_group_cmai_window_20_taper_all_eligible",
        "in_group_cmai_window_5_taper_unstocked",
        "in_group_cmai_window_10_taper_unstocked",
        "in_group_cmai_window_20_taper_unstocked",
        "eligible_at_vri_age",
        "exclusion_reason",
        "cohort_exact_age100",
        "cohort_age_class",
        "cohort_label",
    ]
    frame.loc[:, parquet_columns].to_parquet(
        OUTPUT_DIR / "qc_vri_join.parquet", index=False
    )

    summary_path = OUTPUT_DIR / "qc_vri_level_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    report = _build_report(summary)
    (OUTPUT_DIR / "REPORT_qc_vri_level_check.md").write_text(
        report, encoding="utf-8"
    )
    DURABLE_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DURABLE_REPORT_PATH.write_text(report, encoding="utf-8")

    at_age = comparisons["at_vri_age"]["overall"]
    exact = comparisons["age_100_exact"]["overall"]
    class_90 = comparisons["age_class_90_at_90"]["overall"]
    class_110 = comparisons["age_class_110_at_110"]["overall"]
    print(
        f"polygons={len(frame):,} volume={int(valid_volume.sum()):,} "
        f"matched={int(assigned_mask.sum()):,} eligible={int(eligible.sum()):,} "
        f"selected_curves={eligible_frame['assigned_qc_uid'].nunique()} "
        f"curves={len(catalog_frame)}"
    )
    print(
        "at_vri_age: "
        f"n={at_age['polygons']:,} area={at_age['area_ha']:,.0f} "
        f"median={_number(at_age['median'])} p10={_number(at_age['p10'])} "
        f"p90={_number(at_age['p90'])} "
        f"aw_mean={_number(at_age['area_weighted_mean'])} "
        f"aw_median={_number(at_age['area_weighted_median'])} "
        f"total_ratio={_number(at_age['total_ratio'])}"
    )
    print(
        "age100_exact: "
        f"n={exact['polygons']:,} area={exact['area_ha']:,.0f} "
        f"median={_number(exact['median'])} p10={_number(exact['p10'])} "
        f"p90={_number(exact['p90'])} "
        f"aw_mean={_number(exact['area_weighted_mean'])} "
        f"aw_median={_number(exact['area_weighted_median'])} "
        f"total_ratio={_number(exact['total_ratio'])}"
    )
    print(
        "age_class_90_at_90: "
        f"n={class_90['polygons']:,} area={class_90['area_ha']:,.0f} "
        f"median={_number(class_90['median'])} p10={_number(class_90['p10'])} "
        f"p90={_number(class_90['p90'])} "
        f"aw_median={_number(class_90['area_weighted_median'])} "
        f"total_ratio={_number(class_90['total_ratio'])}"
    )
    print(
        "age_class_110_at_110: "
        f"n={class_110['polygons']:,} area={class_110['area_ha']:,.0f} "
        f"median={_number(class_110['median'])} p10={_number(class_110['p10'])} "
        f"p90={_number(class_110['p90'])} "
        f"aw_median={_number(class_110['area_weighted_median'])} "
        f"total_ratio={_number(class_110['total_ratio'])}"
    )
    print("group_cmai_window stocked (focus groups, diagnostic):")
    for window_years in CMAI_WINDOWS:
        rows = comparisons["group_cmai_window"]["windows"][str(window_years)]
        for group in DECISION_GROUPS:
            row = next(item for item in rows if item["group"] == group)
            print(
                f"  pm{window_years} {group}: "
                f"n={row['polygons']:,} area={row['area_ha']:,.0f} "
                f"median={_number(row['median'])} "
                f"p10={_number(row['p10'])} p90={_number(row['p90'])} "
                f"aw_mean={_number(row['area_weighted_mean'])} "
                f"aw_median={_number(row['area_weighted_median'])} "
                f"total_ratio={_number(row['total_ratio'])}"
            )
    print("group_cmai_window_taper stocked (focus groups, partial taper basis):")
    for window_years in CMAI_WINDOWS:
        rows = comparisons["group_cmai_window_taper"]["windows"][
            str(window_years)
        ]
        for group in DECISION_GROUPS:
            row = next(item for item in rows if item["group"] == group)
            print(
                f"  pm{window_years} {group}: "
                f"n={row['polygons']:,} area={row['area_ha']:,.0f} "
                f"median={_number(row['median'])} "
                f"p10={_number(row['p10'])} p90={_number(row['p90'])} "
                f"aw_mean={_number(row['area_weighted_mean'])} "
                f"aw_median={_number(row['area_weighted_median'])} "
                f"total_ratio={_number(row['total_ratio'])}"
            )
    print(
        "exclusions: "
        + ", ".join(
            f"{row['reason']}={row['polygons']:,}" for row in exclusion_rows
        )
    )
    if missing_assigned_uids:
        print(f"missing assigned UIDs: {', '.join(missing_assigned_uids)}")
    print(
        f"status={summary['status']} decision_gate={summary['decision_gate']}"
    )
    print(
        "basis: "
        f"like_for_like={summary['basis']['like_for_like']} "
        f"conversion_applied={summary['basis']['conversion_applied']} "
        f"gate_eligible={summary['basis']['gate_eligible']} "
        f"partial={summary['basis']['partial']}"
    )
    print(
        "taper_ratios: "
        + ", ".join(
            f"{group}={ratio:.6f}"
            for group, ratio in taper_group_ratios.items()
        )
    )
    print(
        "hashes unchanged: "
        f"curves={curves_hash_before == curves_hash_after} "
        f"raw_catalogue={raw_hash_before == raw_hash_after}"
    )
    print(f"outputs: {OUTPUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
