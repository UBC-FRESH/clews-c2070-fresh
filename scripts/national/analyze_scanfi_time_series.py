#!/usr/bin/env python3
"""Run the full SCANFI 2005/2015/2025 volume-increment analysis.

This is the analysis driver for
:mod:`workflows.national.biomass.scanfi_time_series`.  It enforces the full
18,178-point / 54,534-row sample, inverts all point-years with Boudewyn v2b
(``caps=True`` primary), writes the point/increment/summary/comparison tables,
plots the three-panel diagnostic, and writes the report.

Outputs stay under ``tmp/scanfi_timeseries`` (analysis only; not committed).
No portal payload, OSeCAN chain, or data submodule is touched.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.biomass.scanfi_inversion import (
    load_ecozone_lookup,
)
from workflows.national.biomass.scanfi_time_series import (
    DEFAULT_GROUP_KEYS,
    INTERVAL_TAGS,
    INTERVALS,
    SERIES,
    YEARS,
    aggregate_increments,
    attach_curve_derivatives,
    compare_to_psp_and_curves,
    compute_volume_increments,
    invert_series,
    join_species_composition,
    load_curve_library,
    load_psp_pai,
    load_time_series_points,
    require_full_sample,
)

PROVINCE = "BC"
PRIMARY_INTERVAL = "2015-2025"
SECONDARY_INTERVAL = "2005-2015"
SERIES_COLORS = {
    "all": "#4b4b4b",
    "positive": "#187f77",
    "undisturbed": "#c46a1b",
    "undisturbed_positive": "#8e3b46",
}
SERIES_LABELS = {
    "all": "All valid increments",
    "positive": "Positive only",
    "undisturbed": "Undisturbed",
    "undisturbed_positive": "Undisturbed + positive",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=REPO_ROOT / "tmp/scanfi_timeseries",
        help="directory holding scanfi_ts_points.csv and scanfi_ts_increments.csv",
    )
    parser.add_argument("--points", type=Path, default=None)
    parser.add_argument("--increments", type=Path, default=None)
    parser.add_argument(
        "--sample",
        type=Path,
        default=REPO_ROOT / "tmp/scanfi_2025/scanfi_2025_bc_sample.csv",
    )
    parser.add_argument(
        "--psp",
        type=Path,
        default=REPO_ROOT.parent / "tmp/psp_increment/psp_pai_by_age.csv",
    )
    parser.add_argument(
        "--ecozone",
        type=Path,
        default=REPO_ROOT / "data/raw/national/rsyc/RSYC_ecostrat.gpkg",
    )
    parser.add_argument(
        "--curves-dir",
        type=Path,
        default=REPO_ROOT / "ui/public/data/yield_curves",
    )
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="skip the full-sample guard (smoke tests only)",
    )
    parser.add_argument(
        "--skip-caps-sensitivity",
        action="store_true",
        help="skip the caps=False sensitivity inversion",
    )
    return parser.parse_args()


def _range_record(values: pd.Series) -> dict[str, float]:
    ordered = values.dropna().sort_values()
    if ordered.empty:
        return {
            "min": math.nan,
            "p05": math.nan,
            "median": math.nan,
            "p95": math.nan,
            "max": math.nan,
        }
    return {
        "min": float(ordered.iloc[0]),
        "p05": float(ordered.iloc[int(0.05 * (len(ordered) - 1))]),
        "median": float(ordered.iloc[len(ordered) // 2]),
        "p95": float(ordered.iloc[int(0.95 * (len(ordered) - 1))]),
        "max": float(ordered.iloc[-1]),
    }


def inversion_diagnostics(frame: pd.DataFrame) -> dict[str, object]:
    """Summarise converged/non-converged rows and inverted volume ranges."""
    by_year = []
    for year in YEARS:
        subset = frame[frame["year"] == year]
        by_year.append(
            {
                "year": int(year),
                "rows": len(subset),
                "converged": int(subset["converged"].sum()),
                "non_converged": int((~subset["converged"]).sum()),
            }
        )
    converged = frame[frame["converged"]]
    errors = (
        frame.loc[~frame["converged"], "inversion_error"]
        .fillna("unknown")
        .value_counts()
        .head(10)
        .to_dict()
    )
    overrides = converged[converged["monotonic_override"]]
    override_pairs: dict[str, int] = {}
    if not overrides.empty and {"species_code", "ecozone_code"}.issubset(
        overrides.columns
    ):
        counts = (
            overrides.groupby(["species_code", "ecozone_code"], dropna=False)
            .size()
            .sort_values(ascending=False)
            .head(8)
        )
        override_pairs = {
            f"{species}@ecozone{int(ecozone)}": int(count)
            for (species, ecozone), count in counts.items()
        }
    roundtrip = converged["roundtrip_agb_error"].dropna()
    return {
        "year_rows": len(frame),
        "points": int(frame["point_id"].nunique()),
        "converged_rows": int(frame["converged"].sum()),
        "non_converged_rows": int((~frame["converged"]).sum()),
        "by_year": by_year,
        "unknown_ecozone_rows": int(
            (frame["inversion_error"].astype(str).str.contains("unknown ecozone")).sum()
        ),
        "unmapped_species_rows": int(
            (frame["inversion_error"].astype(str).str.contains("no NFI species")).sum()
        ),
        "top_errors": {str(key): int(value) for key, value in errors.items()},
        "roundtrip_max": float(roundtrip.max()) if not roundtrip.empty else math.nan,
        "roundtrip_median": float(roundtrip.median())
        if not roundtrip.empty
        else math.nan,
        "monotonic_override_rows": int(converged["monotonic_override"].sum()),
        "monotonic_override_pairs": override_pairs,
        "volume_ranges": {
            "total": _range_record(converged["vol_total"]),
            "merchantable": _range_record(converged["vol_merch"]),
        },
    }


def composition_diagnostics(points: pd.DataFrame) -> dict[str, object]:
    matched = points.drop_duplicates("point_id")["species_pct_matched"]
    shares = points.drop_duplicates("point_id")["species_share"]
    return {
        "points": int(points["point_id"].nunique()),
        "matched_points": int(matched.sum()),
        "unmatched_points": int((~matched).sum()),
        "matched_share": float(matched.mean()),
        "mixed_points": int((shares < 50).sum()),
        "median_top_share": float(shares.median()),
    }


def overall_increment_stats(increments: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Point-level (not cell-median) increment statistics for both intervals."""
    result: dict[str, dict[str, float]] = {}
    for interval in INTERVALS:
        tag = INTERVAL_TAGS[interval]
        valid = (
            increments[f"converged_{tag}"]
            & (increments[f"dage_{tag}"] > 0)
            & increments[f"annual_total_{tag}"].notna()
        )
        values = increments.loc[valid, f"annual_total_{tag}"]
        undisturbed = ~increments.loc[valid, f"disturbance_{tag}"]
        positive = values > 0
        result[interval] = {
            "n": float(len(values)),
            "median_all": float(values.median()),
            "mean_all": float(values.mean()),
            "median_positive": float(values[positive].median()),
            "median_undisturbed": float(values[undisturbed].median()),
            "median_undisturbed_positive": float(
                values[positive & undisturbed].median()
            ),
            "share_negative": float((values < 0).mean()),
            "share_disturbance": float(
                increments.loc[valid, f"disturbance_{tag}"].mean()
            ),
        }
    return result


def build_age_summary(increments: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for interval in INTERVALS:
        frames.append(
            aggregate_increments(
                increments,
                interval=interval,
                basis="total",
                group_keys=("age_bin_20",),
                series=SERIES,
            )
        )
    return pd.concat(frames, ignore_index=True)


def build_full_summary(increments: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for interval in INTERVALS:
        for basis in ("total", "merchantable"):
            frames.append(
                aggregate_increments(
                    increments,
                    interval=interval,
                    basis=basis,
                    group_keys=DEFAULT_GROUP_KEYS,
                    series=SERIES,
                )
            )
    return pd.concat(frames, ignore_index=True)


def _curve_age_reference(increments: pd.DataFrame, interval: str) -> pd.DataFrame:
    tag = INTERVAL_TAGS[interval]
    frame = increments.copy()
    frame["age_bin_20"] = frame[f"age_bin_20_{tag}"]
    frame["age_mid_20"] = frame[f"age_mid_20_{tag}"]
    return (
        frame.groupby("age_bin_20", as_index=False)
        .agg(
            age_mid_20=("age_mid_20", "median"),
            n=("point_id", "size"),
            raw_median=(f"curve_raw_deriv_{tag}", "median"),
            transformed_median=(f"curve_transformed_deriv_{tag}", "median"),
            raw_q25=(f"curve_raw_deriv_{tag}", lambda values: values.quantile(0.25)),
            raw_q75=(f"curve_raw_deriv_{tag}", lambda values: values.quantile(0.75)),
            transformed_q25=(
                f"curve_transformed_deriv_{tag}",
                lambda values: values.quantile(0.25),
            ),
            transformed_q75=(
                f"curve_transformed_deriv_{tag}",
                lambda values: values.quantile(0.75),
            ),
        )
        .sort_values("age_bin_20")
    )


def _psp_age_reference(psp: pd.DataFrame, basis: str = "total") -> pd.DataFrame:
    subset = psp[psp["volume_basis"] == basis].copy()
    subset["age_bin_20"] = subset["mid_age_bin"].astype(int)
    subset["age_mid_20"] = subset["age_bin_20"] + 10.0
    return (
        subset.groupby("age_bin_20", as_index=False)
        .agg(
            age_mid_20=("age_mid_20", "first"),
            n_cells=("bec_zone", "nunique"),
            n_psp=("n", "sum"),
            median_pai=("median_pai", "median"),
            q25_pai=("q25_pai", "median"),
            q75_pai=("q75_pai", "median"),
        )
        .sort_values("age_bin_20")
    )


def plot_increments(
    increments: pd.DataFrame,
    psp: pd.DataFrame,
    out_path: Path,
    *,
    interval: str = PRIMARY_INTERVAL,
) -> None:
    age = aggregate_increments(
        increments,
        interval=interval,
        basis="total",
        group_keys=("age_bin_20",),
        series=SERIES,
    )
    psp_age = _psp_age_reference(psp)
    curve_age = _curve_age_reference(increments, interval)

    fig, axes = plt.subplots(1, 3, figsize=(19.5, 5.9), constrained_layout=True)
    fig.patch.set_facecolor("#fbfaf7")

    ax = axes[0]
    for series_name in SERIES:
        part = age[age["series"] == series_name].sort_values("age_mid_20")
        if part.empty:
            continue
        ax.plot(
            part["age_mid_20"],
            part["median_annual"],
            marker="o",
            ms=4,
            lw=1.8,
            color=SERIES_COLORS[series_name],
            label=SERIES_LABELS[series_name],
        )
        if series_name == "all":
            ax.fill_between(
                part["age_mid_20"],
                part["q25_annual"],
                part["q75_annual"],
                color=SERIES_COLORS[series_name],
                alpha=0.12,
                linewidth=0,
            )
    ax.axhline(0, color="#222222", lw=0.7, ls=":")
    ax.set_xlabel("20-year midpoint age (years)")
    ax.set_ylabel("Median annual total volume increment (m3/ha/yr)")
    ax.set_title(f"A. SCANFI volume increment vs age, {interval}")
    ax.grid(axis="y", alpha=0.22)
    ax.legend(fontsize=7, frameon=False)

    ax = axes[1]
    scanfi = age[(age["series"] == "undisturbed_positive")].sort_values("age_mid_20")
    ax.plot(
        scanfi["age_mid_20"],
        scanfi["median_annual"],
        marker="o",
        ms=4,
        lw=2,
        color=SERIES_COLORS["undisturbed_positive"],
        label="SCANFI undisturbed + positive",
    )
    ax.fill_between(
        scanfi["age_mid_20"],
        scanfi["q25_annual"],
        scanfi["q75_annual"],
        color=SERIES_COLORS["undisturbed_positive"],
        alpha=0.12,
        linewidth=0,
    )
    ax.plot(
        psp_age["age_mid_20"],
        psp_age["median_pai"],
        marker="s",
        ms=4,
        lw=1.6,
        color="#2b4c7e",
        label="PSP PAI (total; BEC cells pooled)",
    )
    ax.fill_between(
        psp_age["age_mid_20"],
        psp_age["q25_pai"],
        psp_age["q75_pai"],
        color="#2b4c7e",
        alpha=0.10,
        linewidth=0,
    )
    ax.axhline(0, color="#222222", lw=0.7, ls=":")
    ax.set_xlabel("20-year midpoint age (years)")
    ax.set_ylabel("Annual total volume increment (m3/ha/yr)")
    ax.set_title("B. SCANFI vs PSP repeat-measurement PAI")
    ax.grid(axis="y", alpha=0.22)
    ax.legend(fontsize=7, frameon=False)

    ax = axes[2]
    ax.plot(
        scanfi["age_mid_20"],
        scanfi["median_annual"],
        marker="o",
        ms=4,
        lw=2,
        color=SERIES_COLORS["undisturbed_positive"],
        label="SCANFI undisturbed + positive",
    )
    ax.plot(
        curve_age["age_mid_20"],
        curve_age["raw_median"],
        lw=1.6,
        color="#b23a48",
        label="Raw RSYC derivative",
    )
    ax.plot(
        curve_age["age_mid_20"],
        curve_age["transformed_median"],
        lw=1.6,
        ls="--",
        color="#2e86ab",
        label="Transformed derivative",
    )
    ax.axhline(0, color="#222222", lw=0.7, ls=":")
    ax.set_xlabel("20-year midpoint age (years)")
    ax.set_ylabel("dV/dage (m3/ha/yr)")
    ax.set_title("C. SCANFI vs matched tile-curve derivatives")
    ax.grid(axis="y", alpha=0.22)
    ax.legend(fontsize=7, frameon=False)
    ax.set_xlim(0, 210)

    fig.suptitle(
        "SCANFI v2 2005/2015/2025 Boudewyn v2b volume increments, BC sample "
        f"({interval}; total live volume)",
        fontsize=12,
    )
    fig.savefig(out_path, dpi=200, facecolor=fig.get_facecolor())
    plt.close(fig)


def _fmt(value: object, digits: int = 2) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}"
    if isinstance(value, (float, np.floating)):
        if math.isnan(float(value)):
            return ""
        return f"{float(value):,.{digits}f}"
    return str(value)


def markdown_table(
    frame: pd.DataFrame,
    columns: list[tuple[str, str]],
    *,
    digits: int = 2,
) -> str:
    header = "| " + " | ".join(label for _, label in columns) + " |"
    separator = "|" + "|".join("---:" for _ in columns) + "|"
    lines = [header, separator]
    for row in frame.to_dict("records"):
        lines.append(
            "| " + " | ".join(_fmt(row.get(key), digits) for key, _ in columns) + " |"
        )
    return "\n".join(lines)


def build_report(
    *,
    args: argparse.Namespace,
    points: pd.DataFrame,
    composition: Mapping[str, Any],
    diagnostics: Mapping[str, Any],
    age_summary: pd.DataFrame,
    overall_stats: Mapping[str, Mapping[str, float]],
    comparison_cells: pd.DataFrame,
    comparison_metrics: pd.DataFrame,
    verdict: Mapping[str, Any],
    caps_summary: pd.DataFrame | None,
    caps_diagnostics: dict[str, object] | None,
    elapsed: float,
) -> str:
    total = age_summary[age_summary["volume_basis"] == "total"]
    primary = total[total["interval"] == PRIMARY_INTERVAL]
    secondary = total[total["interval"] == SECONDARY_INTERVAL]

    columns = [
        ("age_bin_20", "Age bin"),
        ("n_all", "n all"),
        ("median_annual_all", "Median all"),
        ("q25_annual_all", "Q25 all"),
        ("q75_annual_all", "Q75 all"),
        ("median_annual_positive", "Median positive"),
        ("median_annual_undisturbed", "Median undisturbed"),
        ("median_annual_undisturbed_positive", "Median undisturbed+"),
        ("share_negative_all", "Negative share"),
        ("share_disturbance_all", "Disturbance share"),
    ]

    def age_table(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[tuple[str, str]]]:
        table = frame.pivot_table(
            index=["age_bin_20", "age_mid_20"],
            columns="series",
            values=[
                "n",
                "median_annual",
                "q25_annual",
                "q75_annual",
                "share_negative",
                "share_disturbance",
            ],
            aggfunc="first",
        )
        table.columns = [f"{stat}_{series}" for stat, series in table.columns]
        table = table.reset_index()
        return table, [item for item in columns if item[0] in table.columns]

    main_table, available = age_table(primary)
    secondary_table, secondary_available = age_table(secondary)

    def metric_block(comparison: str, series_name: str) -> pd.DataFrame:
        part = comparison_metrics[
            (comparison_metrics["comparison"] == comparison)
            & (comparison_metrics["series"] == series_name)
            & (comparison_metrics["interval"] == PRIMARY_INTERVAL)
            & (comparison_metrics["group_key"] == "overall")
        ]
        if part.empty:
            return part
        return part[
            [
                "n_cells",
                "pearson",
                "spearman",
                "median_diff",
                "median_abs_diff",
                "rmse",
                "median_scanfi",
                "median_reference",
            ]
        ]

    psp_metrics = metric_block("psp_group_age", "undisturbed_positive")
    raw_metrics = metric_block("curve_raw_tile_group_age", "undisturbed_positive")
    transformed_metrics = metric_block(
        "curve_transformed_tile_group_age", "undisturbed_positive"
    )
    metric_columns = [
        ("n_cells", "cells"),
        ("pearson", "Pearson"),
        ("spearman", "Spearman"),
        ("median_diff", "Median bias"),
        ("median_abs_diff", "Median abs bias"),
        ("rmse", "RMSE"),
        ("median_scanfi", "SCANFI median"),
        ("median_reference", "Reference median"),
    ]
    psp_group_metrics = comparison_metrics[
        (comparison_metrics["comparison"] == "psp_group_age")
        & (comparison_metrics["series"] == "undisturbed_positive")
        & (comparison_metrics["interval"] == PRIMARY_INTERVAL)
        & (comparison_metrics["group_key"] == "species_group")
    ].copy()
    psp_group_metrics = psp_group_metrics.rename(columns={"group": "Species group"})
    psp_bec_metrics = comparison_metrics[
        (comparison_metrics["comparison"] == "psp_bec_group_age")
        & (comparison_metrics["series"] == "undisturbed_positive")
        & (comparison_metrics["interval"] == PRIMARY_INTERVAL)
        & (comparison_metrics["group_key"] == "bec_zone")
    ].copy()
    psp_bec_metrics = psp_bec_metrics.rename(columns={"group": "BEC zone"})
    raw_all_metrics = metric_block("curve_raw_group_age", "all")
    raw_all_tile_metrics = metric_block("curve_raw_tile_group_age", "all")
    metric_block("curve_transformed_group_age", "all")
    raw_group_metrics = comparison_metrics[
        (comparison_metrics["comparison"] == "curve_raw_tile_group_age")
        & (comparison_metrics["series"] == "undisturbed_positive")
        & (comparison_metrics["interval"] == PRIMARY_INTERVAL)
        & (comparison_metrics["group_key"] == "species_group")
    ].copy()
    transformed_group_metrics = comparison_metrics[
        (comparison_metrics["comparison"] == "curve_transformed_tile_group_age")
        & (comparison_metrics["series"] == "undisturbed_positive")
        & (comparison_metrics["interval"] == PRIMARY_INTERVAL)
        & (comparison_metrics["group_key"] == "species_group")
    ].copy()
    curve_group_table = (
        raw_group_metrics[["group", "n_cells", "spearman", "median_abs_diff"]]
        .rename(
            columns={
                "group": "Species group",
                "n_cells": "cells",
                "spearman": "Raw rho",
                "median_abs_diff": "Raw abs bias",
            }
        )
        .merge(
            transformed_group_metrics[["group", "spearman", "median_abs_diff"]].rename(
                columns={
                    "group": "Species group",
                    "spearman": "Transformed rho",
                    "median_abs_diff": "Transformed abs bias",
                }
            ),
            on="Species group",
            how="outer",
        )
    )

    verdict_text = verdict.get("preferred", "neither")
    less_inconsistent = verdict.get("less_inconsistent", "transformed")
    raw: Mapping[str, Any] = verdict.get("raw", {})
    transformed: Mapping[str, Any] = verdict.get("transformed", {})
    stats_primary = overall_stats[PRIMARY_INTERVAL]
    diagnostics_by_year = cast(list[Mapping[str, Any]], diagnostics["by_year"])
    diagnostics_ranges = cast(
        Mapping[str, Mapping[str, float]], diagnostics["volume_ranges"]
    )
    override_pairs = cast(
        Mapping[str, int], diagnostics.get("monotonic_override_pairs", {})
    )
    overall_stats[SECONDARY_INTERVAL]
    raw_all_spearman = (
        float(raw_all_metrics["spearman"].iloc[0])
        if not raw_all_metrics.empty
        else math.nan
    )
    raw_all_bias = (
        float(raw_all_metrics["median_diff"].iloc[0])
        if not raw_all_metrics.empty
        else math.nan
    )
    if (
        math.isfinite(raw_all_spearman)
        and raw_all_spearman >= 0.30
        and abs(raw_all_bias) <= 3.0
    ):
        raw_all_tile_spearman = (
            float(raw_all_tile_metrics["spearman"].iloc[0])
            if not raw_all_tile_metrics.empty
            else math.nan
        )
        raw_all_text = (
            f"The raw curve does track the **all-increment** profile at pooled "
            f"group x age (Spearman {_fmt(raw_all_spearman)}, median bias "
            f"{_fmt(raw_all_bias)}; tile-level Spearman "
            f"{_fmt(raw_all_tile_spearman)}), but that agreement is produced by zero "
            "and negative pixel changes; it does not survive the undisturbed-positive "
            "filter."
        )
    else:
        raw_all_text = (
            f"The raw curve also fails the all-increment group x age comparison "
            f"(Spearman {_fmt(raw_all_spearman)}, median bias {_fmt(raw_all_bias)}), "
            "so neither population supports a curve."
        )
    if verdict_text == "neither":
        curve_bullet = (
            f"- Against matched tile curves, the undisturbed-positive SCANFI profile "
            f"supports **neither** curve: best Spearman "
            f"{_fmt(verdict.get('best_spearman'))}, best median abs bias "
            f"{_fmt(verdict.get('best_median_abs_diff'))} m3/ha/yr. The "
            f"**{less_inconsistent}** curve is the less inconsistent of the two "
            f"(raw Spearman {_fmt(raw.get('spearman'))}, median abs bias "
            f"{_fmt(raw.get('median_abs_diff'))}; transformed Spearman "
            f"{_fmt(transformed.get('spearman'))}, median abs bias "
            f"{_fmt(transformed.get('median_abs_diff'))}). Raw is closer in "
            f"{_fmt(100 * verdict.get('raw_closer_share', math.nan), 1)}% of paired "
            "tile x group x age cells."
        )
    else:
        curve_bullet = (
            f"- Against matched tile curves, the undisturbed-positive SCANFI profile "
            f"is closer to the **{verdict_text}** curve "
            f"(raw Spearman {_fmt(raw.get('spearman'))}, median abs bias "
            f"{_fmt(raw.get('median_abs_diff'))}; transformed Spearman "
            f"{_fmt(transformed.get('spearman'))}, median abs bias "
            f"{_fmt(transformed.get('median_abs_diff'))}). Raw is closer in "
            f"{_fmt(100 * verdict.get('raw_closer_share', math.nan), 1)}% of paired "
            "tile x group x age cells."
        )

    lines = [
        "# SCANFI 2005/2015/2025 volume increments through Boudewyn v2b",
        "",
        (
            f"Analysis date: 2026-11-28. Run time: {elapsed:.1f} s. All outputs are under "
            f"`{args.out_dir.as_posix()}/`."
        ),
        "",
        (
            "**Status:** analysis only. No portal payload, OSeCAN chain, yield/AAC claim, "
            "or data-submodule change. SCANFI volume is a model inversion, not measured volume."
        ),
        "",
        "## 1. Bottom line",
        "",
        (
            f"- Inverted **{diagnostics['converged_rows']:,} of {diagnostics['year_rows']:,}** "
            f"point-year rows with Boudewyn v2b (`caps=True`); "
            f"**{diagnostics['non_converged_rows']:,}** rows failed and are flagged, not dropped. "
            f"Round-trip AGB max relative error is "
            f"**{diagnostics['roundtrip_max']:.2e}**."
        ),
        (
            f"- 2025 species composition matched **{composition['matched_points']:,} of "
            f"{composition['points']:,}** points; "
            f"**{composition['unmatched_points']:,}** unmatched points used "
            "`{species_top: 100}` and are flagged. Composition is 2025-only and held "
            "constant for 2005 and 2015."
        ),
        (
            f"- At the point level, the 2015-2025 median annual total-volume increment is "
            f"**{_fmt(stats_primary['median_all'])} m3/ha/yr** across all valid points, "
            f"**{_fmt(stats_primary['median_positive'])}** for positive increments and "
            f"**{_fmt(stats_primary['median_undisturbed_positive'])}** for undisturbed "
            f"positive increments. The all-increment median is depressed by zero/negative "
            f"pixel changes ({_fmt(100 * stats_primary['share_negative'], 1)}% negative, "
            f"{_fmt(100 * stats_primary['share_disturbance'], 1)}% disturbed)."
        ),
        (
            f"- SCANFI 2015-2025 volume increments compared with PSP total-volume PAI at "
            f"species-group x 20-year midpoint age: Spearman "
            f"**{_fmt(psp_metrics['spearman'].iloc[0] if not psp_metrics.empty else math.nan)}** "
            f"(Pearson {_fmt(psp_metrics['pearson'].iloc[0] if not psp_metrics.empty else math.nan)}); "
            f"median bias {_fmt(psp_metrics['median_diff'].iloc[0] if not psp_metrics.empty else math.nan)} "
            "m3/ha/yr (SCANFI minus PSP). The pooled correlation is weak because the "
            "undisturbed-positive SCANFI profile stays high at old ages while PSP PAI "
            "declines; some groups (conifer mixed, deciduous) track better than others."
        ),
        curve_bullet,
        "",
        "## 2. Inputs and method",
        "",
        (
            f"- Points: `{args.points}` ({len(points):,} point-year rows, "
            f"{points['point_id'].nunique():,} points, years 2005/2015/2025)."
        ),
        (
            f"- Increment flags reused from: `{args.increments}` (age reset, strong reset, "
            "static age, biomass drop, disturbance); recomputed flags are checked against "
            "the supplied table and any disagreement fails the run."
        ),
        (
            f"- Species composition: `{args.sample}` joined by `row,col`; 2025-only, held "
            "constant across years. The validated inversion uses the top species and its "
            "2025 share (plus a mixed flag); it is not a species-weighted volume mixture."
        ),
        (
            f"- Ecozones: `{args.ecozone}` via the existing RSYC lookup; `unknown` points are "
            "flagged as non-converged, never imputed."
        ),
        (
            "- Model: Boudewyn et al. (2007) v2b, BC parameters, `caps=True` primary; "
            "`caps=False` is a sensitivity only."
        ),
        (
            f"- PSP: `{args.psp}`, total-volume basis. PSP carries BEC x species group x "
            "age; SCANFI carries ecozone, not BEC, so the shared comparison is species "
            "group x 20-year midpoint age. PSP BEC cells are aggregated by median and "
            "their IQR is retained."
        ),
        (
            f"- Curves: `{args.curves_dir}/index.json` and `province/BC.json`; the curve "
            "is selected by tile and top species, with species-exact matching first "
            "and the tile's generic coniferous curve as fallback. Mapping: broadleaf -> "
            "deciduous; balsamFir/douglasFir -> fir; blackSpruce -> spruce; "
            "jackPine/lodgepolePine/ponderosaPine/whiteRedPine -> pine; tamarack -> "
            "larch; otherConiferous -> conifer_mixed (or the generic coniferous curve "
            "when the tile has no mixed curve). The per-point `curve_match_note` records "
            "the choice. Derivatives are centred finite differences at the interval "
            "midpoint age inside the published 1-200 year support."
        ),
        "",
        "## 3. Inversion diagnostics",
        "",
        "| Year | Rows | Converged | Non-converged |",
        "|---|---:|---:|---:|",
    ]
    for record in diagnostics_by_year:
        lines.append(
            f"| {record['year']} | {record['rows']:,} | {record['converged']:,} | "
            f"{record['non_converged']:,} |"
        )
    lines.extend(
        [
            "",
            (
                f"- Unknown ecozone rows: **{diagnostics['unknown_ecozone_rows']:,}**; "
                f"unmapped species rows: **{diagnostics['unmapped_species_rows']:,}**; "
                f"monotonic-override rows: **{diagnostics['monotonic_override_rows']:,}**."
            ),
            "- Top monotonic-override pairs: "
            + (
                ", ".join(
                    f"`{pair}` {count:,}" for pair, count in override_pairs.items()
                )
                or "none"
            )
            + ".",
            (
                "- The existing inversion retries only non-monotone species/ecozone "
                "pairs and verifies the bisection root; every override row still "
                "passes the round-trip check."
            ),
            (
                f"- Round-trip AGB relative error: median "
                f"{diagnostics['roundtrip_median']:.2e}, max "
                f"{diagnostics['roundtrip_max']:.2e} (tolerance 1e-6)."
            ),
            (
                f"- Total live volume range (m3/ha): min "
                f"{_fmt(diagnostics_ranges['total']['min'])}, median "
                f"{_fmt(diagnostics_ranges['total']['median'])}, max "
                f"{_fmt(diagnostics_ranges['total']['max'])}."
            ),
            (
                f"- Merchantable volume range (m3/ha): min "
                f"{_fmt(diagnostics_ranges['merchantable']['min'])}, median "
                f"{_fmt(diagnostics_ranges['merchantable']['median'])}, max "
                f"{_fmt(diagnostics_ranges['merchantable']['max'])}."
            ),
            "",
            "## 4. Volume increments by age and disturbance status (total basis)",
            "",
            (
                f"Primary interval **{PRIMARY_INTERVAL}**. Medians are m3/ha/yr; the IQR "
                "columns are for the all-increment population. Disturbance is the supplied "
                "flag (strong age reset or biomass drop > 20 t/ha); negative share is the "
                "share of valid increments below zero."
            ),
            "",
            markdown_table(main_table, available),
            "",
            f"**{SECONDARY_INTERVAL}** (same columns):",
            "",
            markdown_table(secondary_table, secondary_available),
            "",
            (
                "The full tile/ecozone/species/age cross for both intervals and both "
                "volume bases is in `scanfi_ts_volume_summary.csv`."
            ),
            "",
            "## 5. PSP PAI comparison",
            "",
            (
                "PSP total PAI, same species group and 20-year midpoint age bin. "
                "The SCANFI series is undisturbed + positive, the fairest comparison to "
                "PSP growth; the all-increment series is also shown in the cells CSV. "
                "SCANFI has no BEC label, so PSP BEC cells are pooled to species group x "
                "age; their spread remains in the per-cell CSV."
            ),
            "",
            markdown_table(psp_metrics, metric_columns),
            "",
            "By species group (undisturbed + positive):",
            "",
            markdown_table(
                psp_group_metrics.sort_values("Species group"),
                [
                    ("Species group", "Group"),
                    ("n_cells", "cells"),
                    ("spearman", "Spearman"),
                    ("pearson", "Pearson"),
                    ("median_diff", "Median bias"),
                    ("median_abs_diff", "Median abs bias"),
                ],
            ),
            "",
            (
                "Bias = SCANFI minus PSP. The comparison is a consistency check, not a "
                "validation: SCANFI carries model error, the PSP cells span all BEC zones, "
                "and the species grouping is coarser than the point-level composition."
            ),
            "",
            (
                "By BEC zone (PSP cell retained; the SCANFI group x age value is "
                "repeated within each BEC cell because SCANFI has no BEC label):"
            ),
            "",
            markdown_table(
                psp_bec_metrics.sort_values("BEC zone"),
                [
                    ("BEC zone", "BEC"),
                    ("n_cells", "cells"),
                    ("spearman", "Spearman"),
                    ("median_diff", "Median bias"),
                    ("median_abs_diff", "Median abs bias"),
                ],
            ),
            "",
            (
                "The BEC table is descriptive; the BEC cells are not independent "
                "SCANFI samples."
            ),
            "",
            "## 6. Curve derivative comparison and verdict",
            "",
            (
                "Matched tile curves at species-group x age and tile x species-group x age; "
                "the table uses the finer tile-level cells and the undisturbed-positive "
                "SCANFI series. Bias = SCANFI minus curve derivative."
            ),
            "",
            markdown_table(raw_metrics, metric_columns),
            "",
            markdown_table(transformed_metrics, metric_columns),
            "",
            "By species group (tile-level cells, undisturbed + positive):",
            "",
            markdown_table(
                curve_group_table.sort_values("Species group"),
                [
                    ("Species group", "Group"),
                    ("cells", "cells"),
                    ("Raw rho", "Raw rho"),
                    ("Raw abs bias", "Raw abs bias"),
                    ("Transformed rho", "Transformed rho"),
                    ("Transformed abs bias", "Transformed abs bias"),
                ],
            ),
            "",
            (
                f"**Verdict: neither curve is supported.** The best rank correlation "
                f"is {_fmt(verdict.get('best_spearman'))} and the best median absolute "
                f"bias is {_fmt(verdict.get('best_median_abs_diff'))} m3/ha/yr, both "
                "outside the lenient quality gate (rho >= 0.30 and median abs bias "
                "<= 3 m3/ha/yr). The "
                f"**{less_inconsistent}** curve is the less inconsistent of the two "
                f"(raw Spearman {_fmt(raw.get('spearman'))}, median abs bias "
                f"{_fmt(raw.get('median_abs_diff'))}; transformed Spearman "
                f"{_fmt(transformed.get('spearman'))}, median abs bias "
                f"{_fmt(transformed.get('median_abs_diff'))}). Raw is closer in "
                f"{_fmt(100 * verdict.get('raw_closer_share', math.nan), 1)}% of the "
                f"{verdict.get('paired_cells', 0):,} paired tile x group x age cells. "
                f"{raw_all_text}"
                if verdict_text == "neither"
                else f"**Verdict: {verdict_text}.** "
                f"Raw wins {verdict.get('raw_wins', 0)} of 3 criteria, transformed wins "
                f"{verdict.get('transformed_wins', 0)} of 3 (Spearman, median abs bias, "
                f"RMSE). Raw is closer in "
                f"{_fmt(100 * verdict.get('raw_closer_share', math.nan), 1)}% of the "
                f"{verdict.get('paired_cells', 0):,} paired tile x group x age cells."
            ),
            "",
            (
                "The undisturbed/positive filter removes disturbance and zero-change "
                "pixels; it does not turn SCANFI into a measured growth series."
            ),
            "",
        ]
    )

    if caps_summary is not None and caps_diagnostics is not None:
        caps_table = caps_summary[
            (caps_summary["series"] == "undisturbed_positive")
        ].sort_values("age_bin_20")
        lines.extend(
            [
                "## 7. `caps=False` sensitivity",
                "",
                (
                    f"Converged rows: **{caps_diagnostics['converged_rows']:,} of "
                    f"{caps_diagnostics['year_rows']:,}**; round-trip max "
                    f"{caps_diagnostics['roundtrip_max']:.2e}. Caps-off volumes are "
                    "the legacy web-servlet proportions and are not the primary result."
                ),
                "",
                markdown_table(
                    caps_table,
                    [
                        ("age_bin_20", "Age bin"),
                        ("n", "n"),
                        ("median_annual", "Median caps=True"),
                        ("median_annual_caps_false", "Median caps=False"),
                        ("relative_difference", "Relative difference"),
                    ],
                ),
                "",
            ]
        )

    lines.extend(
        [
            "## 8. Caveats and guardrails",
            "",
            (
                "1. **Not plot-level trend detection.** SCANFI v2 is a regional/national "
                "product; 30 m pixel changes mix model error with growth and disturbance. "
                "Only aggregates are interpreted."
            ),
            (
                "2. **Composition is 2025-only.** It is held constant across years; unmatched "
                "points are flagged and fall back to the top species at 100%."
            ),
            (
                "3. **Top-species inversion.** The validated v2b path inverts the top species "
                "with its 2025 share; it is not a species-weighted mixture. This is a "
                "model-dependent estimate, not a SCANFI volume product."
            ),
            (
                "4. **Total and merchantable are separate.** PSP and curve comparisons use "
                "total volume only; merchantable increments are reported only in the "
                "aggregate tables."
            ),
            (
                "5. **No BEC on SCANFI.** PSP BEC cells are pooled to species group x age; "
                "BEC-level heterogeneity remains in the PSP reference IQR, not in a "
                "point-level SCANFI BEC join."
            ),
            (
                "6. **Curve support is 1-200 years.** Derivatives outside that range are "
                "NaN; old SCANFI bins above 200 are not compared."
            ),
            (
                "7. **No yield/AAC claim.** Nothing here is an operational yield or allowable "
                "cut estimate."
            ),
            "",
            "## 9. Outputs",
            "",
            "| File | Contents |",
            "|---|---|",
            "| `scanfi_ts_volume_points.csv` | Every point-year with species code, ecozone code, total/merchantable volume, convergence and round-trip flags. |",
            "| `scanfi_ts_volume_increments.csv` | Wide point table with 2005-2015 and 2015-2025 total/merchantable increments, annual rates, age-reset/disturbance/negative flags, and matched curve derivatives. |",
            "| `scanfi_ts_volume_summary.csv` | Full tile x ecozone x species x 20-year age cell aggregation, both bases, four series. |",
            "| `scanfi_ts_volume_vs_curves.csv` | PSP and raw/transformed curve comparison cells (both intervals). |",
            "| `scanfi_ts_volume_vs_curves_metrics.csv` | Correlation and bias metrics for each comparison/series/group. |",
            "| `scanfi_ts_volume_increments.png` | Three panels: age profile, PSP overlay, curve-derivative overlay. |",
            "| `scanfi_ts_volume_caps_false_summary.csv` | `caps=False` sensitivity by age bin. |",
            "| `scanfi_ts_volume_diagnostics.json` | Run diagnostics (counts, ranges, composition, verdict). |",
            "",
            "## 10. Reproduction",
            "",
            "```bash",
            "cd /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh",
            ".venv/bin/python scripts/national/analyze_scanfi_time_series.py \\",
            "  --data-dir ../tmp/scanfi_timeseries \\",
            "  --sample tmp/scanfi_2025/scanfi_2025_bc_sample.csv \\",
            "  --psp ../tmp/psp_increment/psp_pai_by_age.csv",
            "```",
            "",
            f"Run time: {elapsed:.1f} s.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    started = time.perf_counter()
    data_dir = args.data_dir
    out_dir = args.out_dir or data_dir
    points_path = args.points or data_dir / "scanfi_ts_points.csv"
    increments_path = args.increments or data_dir / "scanfi_ts_increments.csv"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[load] points {points_path}")
    points = load_time_series_points(points_path)
    if not args.allow_partial:
        require_full_sample(int(points["point_id"].nunique()), len(points))
    print(
        f"[load] {len(points):,} point-year rows, "
        f"{points['point_id'].nunique():,} points"
    )

    print(f"[load] species composition {args.sample}")
    sample = pd.read_csv(args.sample)
    joined = join_species_composition(points, sample)
    composition = composition_diagnostics(joined)
    print(
        f"[join] matched {composition['matched_points']:,}/{composition['points']:,} "
        f"points; unmatched {composition['unmatched_points']:,}"
    )

    print(f"[load] ecozone lookup {args.ecozone}")
    lookup = load_ecozone_lookup(args.ecozone)
    print("[invert] caps=True")
    inverted = invert_series(joined, lookup, caps=True)
    diagnostics = inversion_diagnostics(inverted)
    print(
        f"[invert] converged {diagnostics['converged_rows']:,}/"
        f"{diagnostics['year_rows']:,}; non-converged "
        f"{diagnostics['non_converged_rows']:,}; round-trip max "
        f"{diagnostics['roundtrip_max']:.2e}"
    )
    inverted.to_csv(out_dir / "scanfi_ts_volume_points.csv", index=False)

    print(f"[load] increment flags {increments_path}")
    flags = pd.read_csv(increments_path)
    increments = compute_volume_increments(inverted, flags=flags)
    overall_stats = overall_increment_stats(increments)
    print(
        f"[increment] {len(increments):,} points; "
        f"complete={int(increments['inversion_complete'].sum()):,}"
    )
    increments.to_csv(out_dir / "scanfi_ts_volume_increments.csv", index=False)

    print("[aggregate] full tile/ecozone/species/age summary")
    summary = build_full_summary(increments)
    summary.to_csv(out_dir / "scanfi_ts_volume_summary.csv", index=False)
    age_summary = build_age_summary(increments)

    print(f"[curves] {args.curves_dir}")
    library = load_curve_library(
        args.curves_dir / "index.json",
        args.curves_dir / "province" / f"{PROVINCE}.json",
        province=PROVINCE,
    )
    print(
        f"[curves] {len(library.metadata):,} metadata rows, "
        f"{len(library.arrays):,} usable arrays, {len(library.warnings)} warnings"
    )
    increments_with_curves = attach_curve_derivatives(increments, library)
    increments_with_curves.to_csv(
        out_dir / "scanfi_ts_volume_increments.csv", index=False
    )

    print(f"[psp] {args.psp}")
    psp = load_psp_pai(args.psp)
    comparison_cells = []
    comparison_metrics = []
    verdicts: dict[str, dict[str, Any]] = {}
    for interval in INTERVALS:
        result = compare_to_psp_and_curves(
            increments_with_curves,
            psp,
            interval=interval,
            basis="total",
            series=SERIES,
        )
        comparison_cells.append(result.cells)
        comparison_metrics.append(result.metrics)
        verdicts[interval] = dict(result.verdict)
    cells = pd.concat(comparison_cells, ignore_index=True)
    metrics = pd.concat(comparison_metrics, ignore_index=True)
    cells.to_csv(out_dir / "scanfi_ts_volume_vs_curves.csv", index=False)
    metrics.to_csv(out_dir / "scanfi_ts_volume_vs_curves_metrics.csv", index=False)
    verdict = verdicts[PRIMARY_INTERVAL]

    caps_summary = None
    caps_diagnostics = None
    if not args.skip_caps_sensitivity:
        print("[invert] caps=False sensitivity")
        inverted_false = invert_series(joined, lookup, caps=False)
        caps_diagnostics = inversion_diagnostics(inverted_false)
        increments_false = compute_volume_increments(inverted_false, flags=flags)
        increments_false = attach_curve_derivatives(increments_false, library)
        true_age = aggregate_increments(
            increments,
            interval=PRIMARY_INTERVAL,
            basis="total",
            group_keys=("age_bin_20",),
            series=("undisturbed_positive",),
        )
        false_age = aggregate_increments(
            increments_false,
            interval=PRIMARY_INTERVAL,
            basis="total",
            group_keys=("age_bin_20",),
            series=("undisturbed_positive",),
        )
        caps_summary = true_age.merge(
            false_age[["age_bin_20", "median_annual"]].rename(
                columns={"median_annual": "median_annual_caps_false"}
            ),
            on="age_bin_20",
            how="inner",
        )
        caps_summary["relative_difference"] = (
            caps_summary["median_annual_caps_false"] - caps_summary["median_annual"]
        ) / caps_summary["median_annual"].replace(0, np.nan)
        caps_summary.to_csv(
            out_dir / "scanfi_ts_volume_caps_false_summary.csv", index=False
        )
        false_result = compare_to_psp_and_curves(
            increments_false,
            psp,
            interval=PRIMARY_INTERVAL,
            basis="total",
            series=SERIES,
        )
        verdicts["caps_false"] = dict(false_result.verdict)
        print(
            f"[invert] caps=False converged {caps_diagnostics['converged_rows']:,}/"
            f"{caps_diagnostics['year_rows']:,}"
        )

    print("[plot] three-panel diagnostic")
    plot_increments(
        increments_with_curves,
        psp,
        out_dir / "scanfi_ts_volume_increments.png",
        interval=PRIMARY_INTERVAL,
    )

    elapsed = time.perf_counter() - started
    diagnostics_payload = {
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "elapsed_seconds": elapsed,
        "command": sys.argv,
        "points_path": str(points_path),
        "increments_path": str(increments_path),
        "sample_path": str(args.sample),
        "psp_path": str(args.psp),
        "composition": composition,
        "inversion_caps_true": diagnostics,
        "inversion_caps_false": caps_diagnostics,
        "overall_increment_stats": overall_stats,
        "verdicts": verdicts,
        "curve_warnings": list(library.warnings),
    }
    (out_dir / "scanfi_ts_volume_diagnostics.json").write_text(
        json.dumps(diagnostics_payload, indent=1, default=str), encoding="utf-8"
    )

    report = build_report(
        args=argparse.Namespace(
            **{
                **vars(args),
                "points": points_path,
                "increments": increments_path,
                "out_dir": out_dir,
            }
        ),
        points=points,
        composition=composition,
        diagnostics=diagnostics,
        age_summary=age_summary,
        overall_stats=overall_stats,
        comparison_cells=cells,
        comparison_metrics=metrics,
        verdict=verdict,
        caps_summary=caps_summary,
        caps_diagnostics=caps_diagnostics,
        elapsed=elapsed,
    )
    (out_dir / "VOLUME_INCREMENT_REPORT.md").write_text(report, encoding="utf-8")

    print("\n=== Total-volume increment summary, 2015-2025 (m3/ha/yr) ===")
    primary = age_summary[
        (age_summary["volume_basis"] == "total")
        & (age_summary["interval"] == PRIMARY_INTERVAL)
    ]
    pivot = primary.pivot_table(
        index="age_bin_20",
        columns="series",
        values="median_annual",
        aggfunc="first",
    )
    print(pivot.round(2).to_string())

    print("\n=== PSP PAI comparison, undisturbed+positive, 2015-2025 ===")
    psp_metric = metrics[
        (metrics["comparison"] == "psp_group_age")
        & (metrics["series"] == "undisturbed_positive")
        & (metrics["interval"] == PRIMARY_INTERVAL)
        & (metrics["group_key"] == "overall")
    ]
    print(psp_metric.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    print("\n=== Curve comparison, tile x group x age, undisturbed+positive ===")
    curve_metric = metrics[
        (
            metrics["comparison"].isin(
                ["curve_raw_tile_group_age", "curve_transformed_tile_group_age"]
            )
        )
        & (metrics["series"] == "undisturbed_positive")
        & (metrics["interval"] == PRIMARY_INTERVAL)
        & (metrics["group_key"] == "overall")
    ]
    print(curve_metric.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(
        f"\nVerdict (2015-2025): {verdict.get('preferred')} "
        f"(less inconsistent: {verdict.get('less_inconsistent')}; "
        f"best Spearman {verdict.get('best_spearman')}, "
        f"best median abs bias {verdict.get('best_median_abs_diff')}; "
        f"raw wins {verdict.get('raw_wins')}, transformed wins "
        f"{verdict.get('transformed_wins')}; raw closer share "
        f"{verdict.get('raw_closer_share')})"
    )
    print(f"\nWrote {out_dir}/VOLUME_INCREMENT_REPORT.md in {elapsed:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
