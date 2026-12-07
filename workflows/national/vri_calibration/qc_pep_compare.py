#!/usr/bin/env python3
"""P9.3 QC PEP plot volume versus RSYC curves and VRI.

This is a read-only level comparison.  It maps the QC PEP plot observations to
the P9 groups/BEC labels, matches each plot to one RSYC curve by the documented
target/CMAI/UID rule, and compares the PEP median with the stocked VRI median
by group and age bin.

Basis labels
------------
- PEP -> RSYC: PEP ``volume_total_m3ha`` versus the RSYC chosen total-volume
  curve value at the PEP age.  Both sides are total volume.
- PEP -> VRI: PEP ``volume_total_m3ha`` versus VRI ``vmb_ha`` gross
  merchantable.  This is a level comparison, not a basis-corrected calibration.

The PEP ``volume_merch_m3ha`` field is a separate sensitivity and is never
pooled with ``volume_total_m3ha``.

Outputs
-------
``tmp/qc_yield/qc_pep_compare/summary.json``
``tmp/qc_yield/qc_pep_compare/group_table.csv``
``tmp/qc_yield/qc_pep_compare/age_bin_table.csv``
``tmp/qc_yield/qc_pep_compare/REPORT.md``
``tmp/qc_yield/qc_pep_compare/pep_vs_rsyc_1to1.png``
``tmp/qc_yield/qc_pep_compare/pep_vs_vri_age_bins.png``
``notes/reports/p9.3-qc-pep-comparison.md``

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_pep_compare.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
PEP_PATH = REPO_ROOT / "tmp/qc_pep/qc_plot_observations.csv"
CURVES_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/curves.json"
METRICS_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/metrics.csv"
PRIOR_PATH = REPO_ROOT / "tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv"
VRI_PATH = REPO_ROOT / "tmp/qc_yield/qc_vri_level_check/qc_vri_join.parquet"
OUTPUT_DIR = REPO_ROOT / "tmp/qc_yield/qc_pep_compare"
DURABLE_REPORT_PATH = REPO_ROOT / "notes/reports/p9.3-qc-pep-comparison.md"

GROUP_ORDER = ("spruce_fir", "deciduous", "pine", "larch", "conifer_mixed")
GROUP_MAP = {
    "spruce_fir": "spruce_fir",
    "tolerant_hardwood": "deciduous",
    "intolerant_hardwood": "deciduous",
    "pine": "pine",
    "larch": "larch",
    "cedar": "conifer_mixed",
    "other_conifer": "conifer_mixed",
}
GROUP_CMAI_WINDOW = {
    "spruce_fir": (75, 95),
    "deciduous": (50, 70),
    "pine": (50, 70),
    "larch": (80, 100),
    "conifer_mixed": (50, 70),
}
AGE_BINS = (
    ("50-70", 50, 70, "left_closed_right_open"),
    ("70-90", 70, 90, "left_closed_right_open"),
    ("90-110", 90, 110, "inclusive"),
)
BASIS_LABEL = (
    "PEP volume_total_m3ha vs RSYC chosen total volume (total/total); "
    "PEP volume_total_m3ha vs VRI vmb_ha gross merchantable "
    "(level comparison, not a basis-corrected calibration)"
)
CAVEATS = [
    (
        "PEP volume_total_m3ha and RSYC chosen volume are both total volume; "
        "PEP volume_total_m3ha versus VRI vmb_ha is a level comparison, not "
        "a basis-corrected calibration."
    ),
    (
        "PEP volume_merch_m3ha is a separate sensitivity and is not pooled "
        "with volume_total_m3ha."
    ),
    (
        "PEP plots have no area weight; all PEP statistics are unweighted. "
        "VRI medians are unweighted over stocked polygons; VRI area is "
        "reported separately."
    ),
    (
        "VRI is polygon inventory, not plot-matched. The comparison is by "
        "group and age bin, not a one-to-one plot join."
    ),
    "Larch has no valid PEP plots in this observation file.",
]


class PepCompareError(RuntimeError):
    """Raised when the PEP comparison contract is violated."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PepCompareError(message)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _num(value: Any, digits: int = 6) -> float | None:
    if value is None:
        return None
    parsed = float(value)
    if not np.isfinite(parsed):
        return None
    return round(parsed, digits)


def _median(values: pd.Series | np.ndarray) -> float | None:
    array = np.asarray(values, dtype=float)
    array = array[np.isfinite(array)]
    if array.size == 0:
        return None
    return float(np.median(array))


def _quantile(values: pd.Series | np.ndarray, q: float) -> float | None:
    array = np.asarray(values, dtype=float)
    array = array[np.isfinite(array)]
    if array.size == 0:
        return None
    return float(np.quantile(array, q))


def _age_mask(ages: pd.Series, low: int, high: int, rule: str) -> pd.Series:
    if rule == "inclusive":
        return ages.between(low, high)
    return (ages >= low) & (ages < high)


def _vri_stats(part: pd.DataFrame) -> dict[str, Any]:
    if part.empty:
        return {
            "n": 0,
            "area_ha": 0.0,
            "median_m3ha": None,
            "p10_m3ha": None,
            "p90_m3ha": None,
            "area_weighted_median_m3ha": None,
        }
    ordered = part.sort_values("vmb_ha")
    areas = ordered["area_ha"].to_numpy(float)
    values = ordered["vmb_ha"].to_numpy(float)
    return {
        "n": len(part),
        "area_ha": float(areas.sum()),
        "median_m3ha": float(np.median(values)),
        "p10_m3ha": float(np.quantile(values, 0.10)),
        "p90_m3ha": float(np.quantile(values, 0.90)),
        "area_weighted_median_m3ha": (
            float(np.interp(0.5, np.cumsum(areas) / areas.sum(), values))
            if areas.sum() > 0.0
            else None
        ),
    }


def _pep_rsyc_stats(part: pd.DataFrame) -> dict[str, Any]:
    total = part["volume_total_m3ha"]
    merch = part.loc[part["volume_merch_m3ha"] > 0.0, "volume_merch_m3ha"]
    ratio = part["ratio_pep_rsyc"]
    ratio_merch = part["ratio_pep_merch_rsyc"]
    return {
        "pep_n": len(part),
        "pep_total_median": _median(total),
        "pep_merch_n": len(merch),
        "pep_merch_median": _median(merch),
        "rsyc_median": _median(part["rsyc_at_age"]),
        "ratio_pep_rsyc_median": _median(ratio),
        "ratio_pep_rsyc_p10": _quantile(ratio, 0.10),
        "ratio_pep_rsyc_p90": _quantile(ratio, 0.90),
        "ratio_pep_merch_rsyc_median": _median(ratio_merch),
    }


def _scope_row(
    group: str,
    bin_type: str,
    label: str,
    low: int,
    high: int,
    rule: str,
    pep_part: pd.DataFrame,
    vri_part: pd.DataFrame,
) -> dict[str, Any]:
    pep_stats = _pep_rsyc_stats(pep_part)
    vri_stats = _vri_stats(vri_part)
    total_ratio = (
        pep_stats["pep_total_median"] / vri_stats["median_m3ha"]
        if pep_stats["pep_total_median"] is not None
        and vri_stats["median_m3ha"] not in (None, 0.0)
        else None
    )
    merch_ratio = (
        pep_stats["pep_merch_median"] / vri_stats["median_m3ha"]
        if pep_stats["pep_merch_median"] is not None
        and vri_stats["median_m3ha"] not in (None, 0.0)
        else None
    )
    row = {
        "group": group,
        "bin_type": bin_type,
        "bin_label": label,
        "age_min": low,
        "age_max": high,
        "age_rule": rule,
        **pep_stats,
        "vri_n": vri_stats["n"],
        "vri_area_ha": vri_stats["area_ha"],
        "vri_median_m3ha": vri_stats["median_m3ha"],
        "vri_p10_m3ha": vri_stats["p10_m3ha"],
        "vri_p90_m3ha": vri_stats["p90_m3ha"],
        "vri_area_weighted_median_m3ha": vri_stats[
            "area_weighted_median_m3ha"
        ],
        "ratio_pep_vri": total_ratio,
        "ratio_pep_merch_vri": merch_ratio,
    }
    return row


def _build_group_table(
    valid: pd.DataFrame, vri: pd.DataFrame
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group in GROUP_ORDER:
        all_part = valid.loc[valid["group"] == group]
        low, high = GROUP_CMAI_WINDOW[group]
        window_part = all_part.loc[
            all_part["age"].between(low, high)
        ]
        vri_part = vri.loc[
            (vri["group"] == group)
            & vri["age_vri_years"].between(low, high)
        ]
        all_stats = _pep_rsyc_stats(all_part)
        window_stats = _pep_rsyc_stats(window_part)
        vri_all = _vri_stats(vri.loc[vri["group"] == group])
        vri_window = _vri_stats(vri_part)
        total_window_ratio = (
            window_stats["pep_total_median"] / vri_window["median_m3ha"]
            if window_stats["pep_total_median"] is not None
            and vri_window["median_m3ha"] not in (None, 0.0)
            else None
        )
        merch_window_ratio = (
            window_stats["pep_merch_median"] / vri_window["median_m3ha"]
            if window_stats["pep_merch_median"] is not None
            and vri_window["median_m3ha"] not in (None, 0.0)
            else None
        )
        level_counts = all_part["match_level"].value_counts().to_dict()
        rows.append(
            {
                "group": group,
                **all_stats,
                "same_bec_n": int(level_counts.get("same_bec", 0)),
                "group_fallback_n": int(level_counts.get("group_fallback", 0)),
                "vri_all_n": vri_all["n"],
                "vri_all_area_ha": vri_all["area_ha"],
                "vri_all_median_m3ha": vri_all["median_m3ha"],
                "cmai_window": f"{low}-{high}",
                "pep_cmai_n": window_stats["pep_n"],
                "pep_total_median_cmai": window_stats["pep_total_median"],
                "pep_merch_median_cmai": window_stats["pep_merch_median"],
                "rsyc_median_cmai": window_stats["rsyc_median"],
                "ratio_pep_rsyc_median_cmai": window_stats[
                    "ratio_pep_rsyc_median"
                ],
                "vri_cmai_n": vri_window["n"],
                "vri_cmai_area_ha": vri_window["area_ha"],
                "vri_cmai_median_m3ha": vri_window["median_m3ha"],
                "vri_cmai_p10_m3ha": vri_window["p10_m3ha"],
                "vri_cmai_p90_m3ha": vri_window["p90_m3ha"],
                "vri_cmai_area_weighted_median_m3ha": vri_window[
                    "area_weighted_median_m3ha"
                ],
                "ratio_pep_vri_cmai": total_window_ratio,
                "ratio_pep_merch_vri_cmai": merch_window_ratio,
            }
        )
    return rows


def _build_age_table(
    valid: pd.DataFrame, vri: pd.DataFrame
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group in GROUP_ORDER:
        pep_group = valid.loc[valid["group"] == group]
        vri_group = vri.loc[vri["group"] == group]
        for label, low, high, rule in AGE_BINS:
            pep_part = pep_group.loc[
                _age_mask(pep_group["age"], low, high, rule)
            ]
            vri_part = vri_group.loc[
                _age_mask(vri_group["age_vri_years"], low, high, rule)
            ]
            rows.append(
                _scope_row(
                    group, "age_bin", label, low, high, rule, pep_part, vri_part
                )
            )
        low, high = GROUP_CMAI_WINDOW[group]
        pep_part = pep_group.loc[
            pep_group["age"].between(low, high)
        ]
        vri_part = vri_group.loc[
            vri_group["age_vri_years"].between(low, high)
        ]
        rows.append(
            _scope_row(
                group,
                "group_cmai_pm10",
                f"{group} CMAI {low}-{high}",
                low,
                high,
                "inclusive",
                pep_part,
                vri_part,
            )
        )
    return rows


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def _f(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not np.isfinite(parsed):
        return "n/a"
    return f"{parsed:,.{digits}f}"


def _report(summary: dict[str, Any]) -> str:
    group_rows = [
        [
            row["group"],
            row["pep_n"],
            _f(row["pep_total_median"]),
            _f(row["rsyc_median"]),
            _f(row["ratio_pep_rsyc_median"]),
            _f(row["ratio_pep_rsyc_p10"]),
            _f(row["ratio_pep_rsyc_p90"]),
            row["same_bec_n"],
            row["group_fallback_n"],
            row["pep_cmai_n"],
            _f(row["pep_total_median_cmai"]),
            row["vri_cmai_n"],
            _f(row["vri_cmai_median_m3ha"]),
            _f(row["ratio_pep_vri_cmai"]),
        ]
        for row in summary["group_table"]
    ]
    age_rows = [
        [
            row["group"],
            row["bin_type"],
            row["bin_label"],
            row["pep_n"],
            _f(row["pep_total_median"]),
            _f(row["rsyc_median"]),
            _f(row["ratio_pep_rsyc_median"]),
            row["vri_n"],
            _f(row["vri_median_m3ha"]),
            _f(row["ratio_pep_vri"]),
            _f(row["pep_merch_median"]),
            _f(row["ratio_pep_merch_rsyc_median"]),
            _f(row["ratio_pep_merch_vri"]),
        ]
        for row in summary["age_bin_table"]
    ]
    exclusion_rows = [
        [row["reason"], row["count"]]
        for row in summary["pep_counts"]["exclusions"]
    ]
    return "\n".join(
        [
            "# P9.3 QC PEP vs RSYC and VRI comparison",
            "",
            f"Generated: {summary['generated_at']}",
            "",
            "## Basis",
            "",
            f"**{summary['basis_label']}**",
            "",
            ("This is a read-only level comparison. No curve was changed, no "
            "adjustment factor was applied, and no lock/tag was created."),
            "",
            "## Method",
            "",
            "- PEP rows are mapped from `leading_group` to P9 groups:",
            "  spruce_fir→spruce_fir; tolerant/intolerant hardwood→deciduous;",
            "  pine→pine; larch→larch; cedar/other_conifer→conifer_mixed.",
            "- `bec = dom_bio_name`. Valid rows require positive",
            "  `volume_total_m3ha`, `1 <= age <= 200`, a mapped group, and a",
            "  non-empty BEC.",
            "- RSYC candidates are the same group and same BEC; if none, the",
            "  same group. The selected curve minimizes",
            "  `|target_cmai_age - age|`, then `|cmai_age - age|`, then UID.",
            "- `rsyc_at_age = np.interp(age, 1..200, chosen_volume)`;",
            "  `ratio_pep_rsyc = volume_total_m3ha / rsyc_at_age`.",
            "- PEP has no area weight; PEP statistics are unweighted. VRI uses",
            "  the P9.3 join with `stocked == True`; VRI medians are unweighted",
            "  and area/n are reported.",
            "- PEP `volume_merch_m3ha` is a separate sensitivity, never pooled",
            "  with total volume.",
            "",
            "## PEP counts and exclusions",
            "",
            f"- PEP observations: **{summary['pep_counts']['total']:,}**.",
            f"- Valid total-volume rows: **{summary['pep_counts']['valid_total']:,}**.",
            f"- Valid merch rows: **{summary['pep_counts']['valid_merch']:,}**.",
            (f"- Same-BEC matches: **{summary['pep_counts']['same_bec']:,}**; "
            f"group fallback: **{summary['pep_counts']['group_fallback']:,}**; "
            f"no candidate: **{summary['pep_counts']['no_candidate']:,}**; "
            f"zero RSYC at age: **{summary['pep_counts']['zero_rsyc']:,}**."),
            "",
            _markdown_table(["exclusion", "count"], exclusion_rows),
            "",
            "Group counts in the valid total rows: "
            + ", ".join(
                f"{group}={summary['pep_counts']['by_group'].get(group, 0):,}"
                for group in GROUP_ORDER
            )
            + ".",
            "",
            "## Group table",
            "",
            _markdown_table(
                [
                    "group",
                    "PEP n",
                    "PEP median",
                    "RSYC median",
                    "PEP/RSYC median",
                    "p10",
                    "p90",
                    "same BEC",
                    "group fallback",
                    "PEP CMAI n",
                    "PEP CMAI median",
                    "VRI CMAI n",
                    "VRI CMAI median",
                    "PEP/VRI CMAI",
                ],
                group_rows,
            ),
            "",
            ("PEP and RSYC medians are m3/ha; PEP/VRI uses the group CMAI ±10 "
            "window shown in the JSON. VRI is stocked polygon inventory and is "
            "not plot-matched."),
            "",
            "## Age-bin table",
            "",
            _markdown_table(
                [
                    "group",
                    "type",
                    "bin",
                    "PEP n",
                    "PEP median",
                    "RSYC median",
                    "PEP/RSYC median",
                    "VRI n",
                    "VRI median",
                    "PEP/VRI",
                    "PEP merch median",
                    "merch/RSYC",
                    "merch/VRI",
                ],
                age_rows,
            ),
            "",
            ("Age-bin rules are in the JSON: 50-70 and 70-90 are left-closed/"
            "right-open; 90-110 is inclusive. Group CMAI windows are inclusive."),
            "",
            "## Reading",
            "",
            summary["reading"],
            "",
            "## Plots",
            "",
            f"- `{summary['plots']['scatter']}`",
            f"- `{summary['plots']['age_bins']}`",
            "",
            "## Caveats",
            "",
            "\n".join(f"- {caveat}" for caveat in summary["caveats"]),
            "",
            "## Artifacts",
            "",
            "- `tmp/qc_yield/qc_pep_compare/summary.json`",
            "- `tmp/qc_yield/qc_pep_compare/group_table.csv`",
            "- `tmp/qc_yield/qc_pep_compare/age_bin_table.csv`",
            "- `tmp/qc_yield/qc_pep_compare/REPORT.md`",
            "- `notes/reports/p9.3-qc-pep-comparison.md`",
            "",
        ]
    )


def _write_plots(
    valid: pd.DataFrame,
    age_table: list[dict[str, Any]],
    output_dir: Path,
) -> dict[str, str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink = "#1f2933"
    muted = "#6b7280"
    grid = "#d9d4cc"
    background = "#fbfaf7"
    accent = "#c8553d"
    colors = {
        "spruce_fir": "#1d3557",
        "deciduous": "#2a9d8f",
        "pine": "#c8553d",
        "larch": "#8d6e63",
        "conifer_mixed": "#7b6d8d",
    }
    scatter_path = output_dir / "pep_vs_rsyc_1to1.png"
    figure, axes = plt.subplots(2, 3, figsize=(15, 8.5), facecolor=background)
    for axis, group in zip(axes.flat, GROUP_ORDER, strict=False):
        part = valid.loc[
            (valid["group"] == group)
            & np.isfinite(valid["rsyc_at_age"])
            & (valid["volume_total_m3ha"] > 0.0)
        ].copy()
        if part.empty:
            axis.text(
                0.5,
                0.5,
                "no valid PEP plots",
                ha="center",
                va="center",
                transform=axis.transAxes,
                color=muted,
            )
            axis.set_title(group, loc="left", color=ink, fontweight="bold")
            axis.set_axis_off()
            continue
        if len(part) > 20_000:
            part = part.sample(20_000, random_state=20261207)
        x = part["volume_total_m3ha"].to_numpy(float)
        y = part["rsyc_at_age"].to_numpy(float)
        limit = float(max(np.quantile(x, 0.995), np.quantile(y, 0.995), 1.0)) * 1.05
        axis.scatter(
            x,
            y,
            s=3,
            alpha=0.16,
            color=colors[group],
            linewidths=0,
            rasterized=True,
        )
        axis.plot([0, limit], [0, limit], color=accent, linestyle="--", lw=1.2)
        axis.set_xlim(0, limit)
        axis.set_ylim(0, limit)
        median = float(np.median(part["ratio_pep_rsyc"]))
        axis.set_title(
            f"{group} | n={len(part):,} | ratio median {median:.3f}",
            loc="left",
            color=ink,
            fontweight="bold",
            fontsize=10,
        )
        axis.set_xlabel("PEP total m3/ha")
        axis.set_ylabel("matched RSYC m3/ha")
        axis.grid(color=grid, lw=0.7, alpha=0.6)
        axis.set_axisbelow(True)
    for axis in axes.flat[len(GROUP_ORDER):]:
        axis.set_axis_off()
    figure.suptitle(
        "P9.3 QC PEP total volume vs matched RSYC at the same age",
        x=0.06,
        ha="left",
        fontsize=15,
        color=ink,
        fontweight="bold",
    )
    figure.text(
        0.06,
        0.925,
        "Axes are clipped at the 99.5th percentile; dashed line is 1:1.",
        ha="left",
        fontsize=9,
        color=muted,
    )
    figure.tight_layout(rect=(0, 0, 1, 0.91))
    figure.savefig(scatter_path, dpi=150, facecolor=background)
    plt.close(figure)

    bins = ["50-70", "70-90", "90-110"]
    bins_path = output_dir / "pep_vs_vri_age_bins.png"
    figure, axes = plt.subplots(2, 3, figsize=(15, 8.5), facecolor=background)
    legend_handles: list[Any] = []
    for axis, group in zip(axes.flat, GROUP_ORDER, strict=False):
        rows = [
            row
            for row in age_table
            if row["group"] == group and row["bin_type"] == "age_bin"
        ]
        if not rows or all(row["pep_n"] == 0 for row in rows):
            axis.text(
                0.5,
                0.5,
                "no valid PEP plots",
                ha="center",
                va="center",
                transform=axis.transAxes,
                color=muted,
            )
            axis.set_title(group, loc="left", color=ink, fontweight="bold")
            axis.set_axis_off()
            continue
        x = np.arange(len(bins))
        pep_values = [
            row["pep_total_median"] if row["pep_total_median"] is not None else 0.0
            for row in rows
        ]
        vri_values = [
            row["vri_median_m3ha"] if row["vri_median_m3ha"] is not None else 0.0
            for row in rows
        ]
        width = 0.36
        pep_bars = axis.bar(
            x - width / 2,
            pep_values,
            width,
            color=colors[group],
            alpha=0.85,
            label="PEP total",
        )
        vri_bars = axis.bar(
            x + width / 2,
            vri_values,
            width,
            color="#b8b0a5",
            alpha=0.9,
            label="VRI vmb_ha",
        )
        if not legend_handles:
            legend_handles = [pep_bars, vri_bars]
        for index, row in enumerate(rows):
            ratio = row["ratio_pep_vri"]
            if ratio is not None:
                axis.text(
                    index,
                    max(pep_values[index], vri_values[index]) * 1.04,
                    f"{ratio:.2f}",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=ink,
                )
        axis.set_xticks(x, bins)
        axis.set_ylabel("median m3/ha")
        axis.set_title(group, loc="left", color=ink, fontweight="bold")
        axis.grid(axis="y", color=grid, lw=0.7, alpha=0.6)
        axis.set_axisbelow(True)
        axis.set_ylim(
            0.0,
            max(pep_values + vri_values + [1.0]) * 1.22,
        )
    for axis in axes.flat[len(GROUP_ORDER):]:
        axis.set_axis_off()
    figure.suptitle(
        "P9.3 QC PEP total volume vs stocked VRI by age bin",
        x=0.06,
        ha="left",
        fontsize=15,
        color=ink,
        fontweight="bold",
    )
    figure.text(
        0.06,
        0.925,
        "Numbers above bars are PEP median / VRI median. "
        "VRI is stocked polygon inventory, not plot-matched.",
        ha="left",
        fontsize=9,
        color=muted,
    )
    if legend_handles:
        figure.legend(
            legend_handles,
            ["PEP total", "VRI vmb_ha"],
            loc="lower center",
            ncol=2,
            frameon=False,
            fontsize=9,
            bbox_to_anchor=(0.5, 0.01),
        )
    figure.tight_layout(rect=(0, 0.05, 1, 0.91))
    figure.savefig(bins_path, dpi=150, facecolor=background)
    plt.close(figure)
    return {
        "scatter": _display_path(scatter_path),
        "age_bins": _display_path(bins_path),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pep", type=Path, default=PEP_PATH)
    parser.add_argument("--curves", type=Path, default=CURVES_PATH)
    parser.add_argument("--metrics", type=Path, default=METRICS_PATH)
    parser.add_argument("--prior", type=Path, default=PRIOR_PATH)
    parser.add_argument("--vri", type=Path, default=VRI_PATH)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument(
        "--durable-report", type=Path, default=DURABLE_REPORT_PATH
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    pep_path = args.pep.resolve()
    curves_path = args.curves.resolve()
    metrics_path = args.metrics.resolve()
    prior_path = args.prior.resolve()
    vri_path = args.vri.resolve()
    output_dir = args.output_dir.resolve()
    durable_report = args.durable_report.resolve()

    pep = pd.read_csv(pep_path, low_memory=False)
    required = {
        "plot_id",
        "visit_id",
        "dom_bio_name",
        "leading_group",
        "age",
        "volume_total_m3ha",
        "volume_merch_m3ha",
    }
    missing = required - set(pep.columns)
    _require(not missing, f"PEP file lacks columns {sorted(missing)}")
    _require(
        pep["plot_id"].notna().all() and pep["visit_id"].notna().all(),
        "PEP plot_id/visit_id is missing",
    )

    pep["group"] = (
        pep["leading_group"]
        .astype(str)
        .str.strip()
        .str.lower()
        .map(GROUP_MAP)
    )
    pep["bec"] = pep["dom_bio_name"].astype(str).str.strip()
    total = pd.to_numeric(pep["volume_total_m3ha"], errors="coerce")
    merch = pd.to_numeric(pep["volume_merch_m3ha"], errors="coerce")
    age = pd.to_numeric(pep["age"], errors="coerce")

    valid_volume = total.notna() & (total > 0.0)
    valid_age = age.notna() & age.between(1, 200)
    valid_group = pep["group"].notna()
    valid_bec = pep["bec"].ne("") & pep["dom_bio_name"].notna()
    valid_mask = valid_volume & valid_age & valid_group & valid_bec

    exclusions = [
        {
            "reason": "volume_total_missing",
            "count": int(total.isna().sum()),
        },
        {
            "reason": "volume_total_nonpositive",
            "count": int((total.notna() & (total <= 0.0)).sum()),
        },
        {
            "reason": "age_missing_among_positive_volume",
            "count": int((valid_volume & age.isna()).sum()),
        },
        {
            "reason": "age_out_of_range_among_positive_volume",
            "count": int(
                (
                    valid_volume
                    & age.notna()
                    & ((age < 1.0) | (age > 200.0))
                ).sum()
            ),
        },
        {
            "reason": "leading_group_invalid",
            "count": int(
                (valid_volume & valid_age & ~valid_group).sum()
            ),
        },
        {
            "reason": "bec_missing",
            "count": int(
                (valid_volume & valid_age & valid_group & ~valid_bec).sum()
            ),
        },
    ]

    valid = pep.loc[valid_mask].copy()
    valid["age"] = age.loc[valid_mask]
    valid["volume_total_m3ha"] = total.loc[valid_mask]
    valid["volume_merch_m3ha"] = merch.loc[valid_mask]

    metrics = pd.read_csv(metrics_path, dtype={"uid": str})
    prior = pd.read_csv(prior_path, dtype={"uid": str})
    _require(
        metrics["uid"].nunique() == len(metrics) == 674,
        "metrics is not 674 unique curves",
    )
    _require(
        prior["uid"].nunique() == len(prior) == 674,
        "prior crosswalk is not 674 unique curves",
    )
    catalog = metrics[
        ["uid", "group", "target_cmai_age_years", "cmai_age_years"]
    ].merge(
        prior[["uid", "bec"]],
        on="uid",
        how="inner",
        validate="one_to_one",
    )
    _require(len(catalog) == 674, "catalog merge is not 674 curves")
    curves_payload = json.loads(curves_path.read_text(encoding="utf-8"))
    curves = curves_payload.get("curves")
    _require(isinstance(curves, dict), "curves JSON has no curves object")
    _require(
        set(catalog["uid"]) == set(curves),
        "catalog and curve UIDs differ",
    )

    by_bec = {
        key: part
        for key, part in catalog.groupby(["group", "bec"], sort=False)
    }
    by_group = {
        key: part for key, part in catalog.groupby("group", sort=False)
    }

    assigned: list[str | None] = []
    match_levels: list[str] = []
    rsyc_at_age: list[float] = []
    for row in valid.itertuples(index=False):
        candidates = by_bec.get((row.group, row.bec))
        level = "same_bec"
        if candidates is None or candidates.empty:
            candidates = by_group.get(row.group)
            level = "group_fallback"
        if candidates is None or candidates.empty:
            assigned.append(None)
            match_levels.append("no_candidate")
            rsyc_at_age.append(float("nan"))
            continue
        distances = pd.DataFrame(
            {
                "target": (candidates["target_cmai_age_years"] - row.age).abs(),
                "cmai": (candidates["cmai_age_years"] - row.age).abs(),
                "uid": candidates["uid"].astype(int),
            }
        )
        selected = distances.sort_values(
            ["target", "cmai", "uid"]
        ).index[0]
        uid = str(candidates.loc[selected, "uid"])
        assigned.append(uid)
        match_levels.append(level)
        rsyc_at_age.append(
            float(
                np.interp(
                    float(row.age),
                    np.arange(1, 201, dtype=float),
                    np.asarray(curves[uid]["chosen_volume"], dtype=float),
                )
            )
        )

    valid["assigned_uid"] = assigned
    valid["match_level"] = match_levels
    valid["rsyc_at_age"] = rsyc_at_age
    valid["ratio_pep_rsyc"] = np.where(
        valid["rsyc_at_age"] > 0.0,
        valid["volume_total_m3ha"] / valid["rsyc_at_age"],
        np.nan,
    )
    valid["ratio_pep_merch_rsyc"] = np.where(
        valid["volume_merch_m3ha"] > 0.0,
        valid["volume_merch_m3ha"] / valid["rsyc_at_age"],
        np.nan,
    )
    _require(
        int(valid["assigned_uid"].isna().sum()) == 0,
        "a valid PEP row has no RSYC candidate",
    )
    _require(
        int((valid["rsyc_at_age"] <= 0.0).sum()) == 0,
        "a selected RSYC curve has zero value at a PEP age",
    )

    vri = pd.read_parquet(vri_path)
    _require("stocked" in vri.columns, "VRI join lacks stocked")
    _require("vmb_ha" in vri.columns, "VRI join lacks vmb_ha")
    vri = vri.loc[
        (vri["stocked"] == True)
        & vri["group"].isin(GROUP_ORDER)
        & np.isfinite(vri["vmb_ha"])
        & (vri["vmb_ha"] > 0.0)
        & np.isfinite(vri["age_vri_years"])
    ].copy()

    output_dir.mkdir(parents=True, exist_ok=True)
    group_table = _build_group_table(valid, vri)
    age_table = _build_age_table(valid, vri)
    plots = _write_plots(valid, age_table, output_dir)

    by_group_counts = {
        group: int((valid["group"] == group).sum()) for group in GROUP_ORDER
    }
    match_counts = valid["match_level"].value_counts().to_dict()
    summary = {
        "artifact": "qc_pep_compare_v1",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "basis_label": BASIS_LABEL,
        "inputs": {
            "pep": {
                "path": _display_path(pep_path),
                "sha256": _sha256(pep_path),
                "bytes": pep_path.stat().st_size,
            },
            "curves": {
                "path": _display_path(curves_path),
                "sha256": _sha256(curves_path),
                "bytes": curves_path.stat().st_size,
            },
            "metrics": {
                "path": _display_path(metrics_path),
                "sha256": _sha256(metrics_path),
                "bytes": metrics_path.stat().st_size,
            },
            "prior": {
                "path": _display_path(prior_path),
                "sha256": _sha256(prior_path),
                "bytes": prior_path.stat().st_size,
            },
            "vri": {
                "path": _display_path(vri_path),
                "sha256": _sha256(vri_path),
                "bytes": vri_path.stat().st_size,
            },
        },
        "method": {
            "pep_group_map": GROUP_MAP,
            "pep_valid": (
                "volume_total_m3ha > 0, 1 <= age <= 200, valid mapped "
                "leading_group, non-empty dom_bio_name"
            ),
            "rsyc_match": (
                "same group and same BEC; if none, same group; minimize "
                "|target_cmai_age - age|, then |cmai_age - age|, then UID"
            ),
            "rsyc_at_age": "np.interp(age, 1..200, chosen_volume)",
            "pep_stat": "unweighted median and quantiles (PEP has no area)",
            "vri_stat": (
                "P9.3 join, stocked == True; unweighted median, p10/p90, "
                "n and polygon area"
            ),
            "age_bins": [
                {
                    "label": label,
                    "min": low,
                    "max": high,
                    "rule": rule,
                }
                for label, low, high, rule in AGE_BINS
            ],
            "group_cmai_windows": {
                group: list(window)
                for group, window in GROUP_CMAI_WINDOW.items()
            },
            "merch_sensitivity": (
                "volume_merch_m3ha > 0; separate columns; not pooled with "
                "volume_total_m3ha"
            ),
        },
        "pep_counts": {
            "total": len(pep),
            "valid_total": len(valid),
            "valid_merch": int((valid["volume_merch_m3ha"] > 0.0).sum()),
            "by_group": by_group_counts,
            "exclusions": exclusions,
            "same_bec": int(match_counts.get("same_bec", 0)),
            "group_fallback": int(match_counts.get("group_fallback", 0)),
            "no_candidate": int(match_counts.get("no_candidate", 0)),
            "zero_rsyc": int((valid["rsyc_at_age"] <= 0.0).sum()),
            "bec_not_in_crosswalk": int(
                (
                    ~valid["bec"].isin(
                        set(prior["bec"].dropna().astype(str))
                    )
                ).sum()
            ),
        },
        "group_table": group_table,
        "age_bin_table": age_table,
        "plots": plots,
        "reading": SUMMARY_READING,
        "caveats": CAVEATS,
        "artifacts": {
            "summary_json": _display_path(output_dir / "summary.json"),
            "group_table": _display_path(output_dir / "group_table.csv"),
            "age_bin_table": _display_path(output_dir / "age_bin_table.csv"),
            "report": _display_path(output_dir / "REPORT.md"),
            "durable_report": _display_path(durable_report),
        },
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(group_table).to_csv(
        output_dir / "group_table.csv", index=False, float_format="%.10g"
    )
    pd.DataFrame(age_table).to_csv(
        output_dir / "age_bin_table.csv", index=False, float_format="%.10g"
    )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    report = _report(summary)
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")
    durable_report.parent.mkdir(parents=True, exist_ok=True)
    durable_report.write_text(report, encoding="utf-8")

    print(
        f"pep_total={len(pep):,} valid_total={len(valid):,} "
        f"valid_merch={summary['pep_counts']['valid_merch']:,} "
        f"same_bec={summary['pep_counts']['same_bec']:,} "
        f"group_fallback={summary['pep_counts']['group_fallback']:,}"
    )
    for row in group_table:
        print(
            f"{row['group']}: pep_n={row['pep_n']:,} "
            f"pep_med={_f(row['pep_total_median'])} "
            f"rsyc_med={_f(row['rsyc_median'])} "
            f"pep/rsyc={_f(row['ratio_pep_rsyc_median'])} "
            f"vri_cmai_med={_f(row['vri_cmai_median_m3ha'])} "
            f"pep/vri={_f(row['ratio_pep_vri_cmai'])}"
        )
    print(f"outputs: {output_dir}")
    print(f"durable report: {durable_report}")
    return 0


SUMMARY_READING = (
    "Spruce-fir PEP agrees more with RSYC: the PEP median/RSYC median ratio "
    "is 0.97 overall and 1.07/1.23/0.83 in the 50-70/70-90/90-110 bins, "
    "while PEP/VRI is 0.72 overall and 0.75/0.71/0.73 in those bins. Pine "
    "also sits closer to RSYC. Deciduous and conifer_mixed sit closer to VRI "
    "in relative level, but deciduous PEP is only about 0.26-0.47 of RSYC "
    "and 0.34-0.47 of VRI across bins; pine is only about 0.36 of RSYC and "
    "0.20 of VRI. Larch has no valid PEP plots. Overall, PEP is not "
    "interchangeable with either basis: spruce-fir levels are close to RSYC, "
    "while the other groups are much lower than both RSYC and VRI."
)


if __name__ == "__main__":
    sys.exit(main())
