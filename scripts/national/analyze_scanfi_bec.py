#!/usr/bin/env python3
"""Re-aggregate the SCANFI volume increments by a true BEC zone join.

The existing SCANFI time-series analysis aggregates by RSYC ecozone because
SCANFI has no BEC label.  This driver attaches a BEC zone to every one of the
18,178 SCANFI sample points with a point-in-polygon join against the BC BEC
250K polygon layer, then reruns the BEC x species group x 20-year age
aggregation and the PSP/curve comparisons.

Outputs stay under ``../tmp/scanfi_timeseries`` (analysis only; not
committed).  The BEC polygon file and its metadata stay under ``../tmp/bec``
and are never committed.  No portal payload, OSeCAN chain, data submodule,
yield or AAC claim is touched.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.biomass.scanfi_time_series import (
    BEC_UNKNOWN,
    INTERVALS,
    SCANFI_POINT_CRS,
    SERIES,
    aggregate_by_bec,
    compare_to_psp_and_curves,
    compare_to_psp_and_curves_by_bec,
    join_bec,
    load_psp_pai,
    require_full_sample,
)

PROVINCE = "BC"
PRIMARY_INTERVAL = "2015-2025"
SECONDARY_INTERVAL = "2005-2015"
BEC_WFS_URL = (
    "https://openmaps.gov.bc.ca/geo/pub/"
    "WHSE_FOREST_VEGETATION.BEC_BIOGEOCLIMATIC_250K_SPG/ows"
)
BEC_LAYER = "WHSE_FOREST_VEGETATION.BEC_BIOGEOCLIMATIC_250K_SPG"
BEC_LICENCE = "Open Government Licence - British Columbia (OGL-BC)"
BEC_CRS = "EPSG:3005"
BEC_PAGE_LIMIT = 10_000
SERIES_COLORS = {
    "all": "#4b4b4b",
    "positive": "#187f77",
    "undisturbed": "#c46a1b",
    "undisturbed_positive": "#8e3b46",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=REPO_ROOT.parent / "tmp/scanfi_timeseries",
        help="directory holding scanfi_ts_volume_increments.csv and outputs",
    )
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
        "--bec",
        type=Path,
        default=REPO_ROOT.parent / "tmp/bec/bec_biogeoclimatic_250k.gpkg",
    )
    parser.add_argument(
        "--bec-metadata",
        type=Path,
        default=REPO_ROOT.parent / "tmp/bec/bec_metadata.json",
    )
    parser.add_argument(
        "--refresh-bec",
        action="store_true",
        help="re-download the BEC WFS layer even when the local file exists",
    )
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="VOLUME_INCREMENT_REPORT.md to append the BEC section to",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="skip the 18,178-point full-sample guard (smoke tests only)",
    )
    return parser.parse_args()


def _format(value: object, digits: int = 2) -> str:
    if value is None:
        return ""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return ""
    if abs(number) >= 10_000:
        return f"{number:,.0f}"
    return f"{number:,.{digits}f}"


def markdown_table(
    frame: pd.DataFrame,
    columns: Sequence[tuple[str, str]],
    *,
    digits: int = 2,
    integer_columns: Sequence[str] = (),
) -> str:
    """Render a compact Markdown table from selected columns."""
    header = "| " + " | ".join(label for _, label in columns) + " |"
    separator = "|" + "|".join(
        "---:" if name in integer_columns else "---" for name, _ in columns
    ) + "|"
    lines = [header, separator]
    for row in frame.itertuples(index=False):
        cells = []
        for name, _ in columns:
            value = getattr(row, name)
            cells.append(
                f"{int(value):,}" if name in integer_columns and pd.notna(value) else _format(value, digits)
            )
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def download_bec(destination: Path, metadata_path: Path) -> Any:
    """Download the BEC 250K WFS layer and cache it as a GeoPackage."""
    import requests

    destination.parent.mkdir(parents=True, exist_ok=True)
    features: list[dict[str, Any]] = []
    number_matched = 0
    start = 0
    while start == 0 or start < number_matched:
        params: dict[str, Any] = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": BEC_LAYER,
            "outputFormat": "application/json",
            "srsName": BEC_CRS,
            "count": BEC_PAGE_LIMIT,
            "startIndex": start,
            "sortBy": "OBJECTID",
        }
        response = requests.get(BEC_WFS_URL, params=params, timeout=240)
        response.raise_for_status()
        payload = response.json()
        number_matched = int(payload.get("numberMatched", 0))
        page = payload.get("features", [])
        if not page:
            break
        features.extend(page)
        start += len(page)
        print(
            f"[bec] downloaded {len(features):,} / {number_matched:,} features",
            flush=True,
        )
    if not features:
        raise RuntimeError("BEC WFS returned no features")
    if number_matched and len(features) != number_matched:
        raise RuntimeError(
            f"BEC WFS returned {len(features):,} of {number_matched:,} features"
        )

    import geopandas as gpd

    frame = gpd.GeoDataFrame.from_features(features, crs=BEC_CRS)
    frame = frame.drop_duplicates("OBJECTID")
    frame.to_file(destination, layer=destination.stem, driver="GPKG")
    metadata = {
        "dataset": "BEC Map - Biogeoclimatic Ecosystem Classification polygons",
        "catalogue_package": "bec-map",
        "catalogue_url": "https://catalogue.data.gov.bc.ca/dataset/bec-map",
        "licence": BEC_LICENCE,
        "licence_id": 2,
        "source_layer": BEC_LAYER,
        "wfs_endpoint": BEC_WFS_URL,
        "crs": BEC_CRS,
        "feature_count": len(frame),
        "downloaded_utc": pd.Timestamp.utcnow().isoformat(),
        "local_file": destination.name,
        "local_layer": destination.stem,
        "sort": "OBJECTID (stable WFS paging)",
        "note": "Do not commit the polygon file; analysis input only.",
    }
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return frame


def load_bec(path: Path, metadata_path: Path, *, refresh: bool) -> tuple[Any, dict[str, Any]]:
    import geopandas as gpd

    if refresh or not path.is_file():
        frame = download_bec(path, metadata_path)
    else:
        frame = gpd.read_file(path, layer=path.stem)
    metadata: dict[str, Any] = {}
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.setdefault("source_layer", BEC_LAYER)
    metadata.setdefault("licence", BEC_LICENCE)
    metadata.setdefault("crs", str(frame.crs))
    metadata.setdefault("feature_count", len(frame))
    return frame, metadata


def load_sample_points(path: Path) -> pd.DataFrame:
    sample = pd.read_csv(path)
    required = ("tile_id", "row", "col", "x", "y")
    missing = [column for column in required if column not in sample.columns]
    if missing:
        raise RuntimeError(f"SCANFI sample missing columns: {', '.join(missing)}")
    if sample.duplicated(["tile_id", "row", "col"]).any():
        raise RuntimeError("SCANFI sample has duplicate tile/row/col keys")
    sample = sample.copy()
    sample["point_id"] = np.arange(len(sample))
    return sample[["point_id", "tile_id", "row", "col", "x", "y"]]


def attach_bec_to_increments(
    increments: pd.DataFrame,
    points: pd.DataFrame,
    bec_polygons: Any,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    joined = join_bec(points, bec_polygons)
    bec_columns = [
        "point_id",
        "tile_id",
        "row",
        "col",
        "bec_zone",
        "bec_subzone",
        "bec_variant",
        "bec_label",
        "bec_match",
        "bec_candidate_count",
    ]
    merged = increments.merge(
        joined.points[bec_columns],
        on=["tile_id", "row", "col"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_bec"),
    )
    if "point_id_bec" in merged.columns:
        mismatched = int((merged["point_id"] != merged["point_id_bec"]).sum())
        if mismatched:
            raise RuntimeError(
                f"{mismatched} increment rows have a point_id that disagrees "
                "with the tile/row/col BEC join"
            )
        merged = merged.drop(columns="point_id_bec")
    if merged["bec_zone"].isna().any():
        missing = int(merged["bec_zone"].isna().sum())
        raise RuntimeError(f"{missing} increment rows did not receive a BEC label")
    coverage = dict(joined.coverage)
    coverage["increments_rows"] = len(merged)
    coverage["increments_with_bec"] = int(merged["bec_zone"].ne(BEC_UNKNOWN).sum())
    coverage["increments_unknown"] = int(merged["bec_zone"].eq(BEC_UNKNOWN).sum())
    return merged, coverage


def build_summary(increments: pd.DataFrame, *, basis: str) -> pd.DataFrame:
    frames = []
    for interval in INTERVALS:
        frames.append(
            aggregate_by_bec(
                increments,
                interval=interval,
                basis=basis,
                group_keys=("bec_zone", "species_group", "age_bin_20"),
                series=SERIES,
            )
        )
    return pd.concat(frames, ignore_index=True)


def build_tile_summary(increments: pd.DataFrame, *, basis: str) -> pd.DataFrame:
    frames = []
    for interval in INTERVALS:
        frames.append(
            aggregate_by_bec(
                increments,
                interval=interval,
                basis=basis,
                group_keys=("tile_id", "bec_zone", "species_group", "age_bin_20"),
                series=SERIES,
            )
        )
    return pd.concat(frames, ignore_index=True)


def build_comparison(
    increments: pd.DataFrame, psp: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    cells = []
    metrics = []
    pooled_metrics = []
    verdicts: dict[str, Any] = {}
    for interval in INTERVALS:
        result = compare_to_psp_and_curves_by_bec(
            increments,
            psp,
            interval=interval,
            basis="total",
            series=SERIES,
        )
        cells.append(result.cells)
        metrics.append(result.metrics)
        verdicts[interval] = dict(result.verdict)
        pooled = compare_to_psp_and_curves(
            increments,
            psp,
            interval=interval,
            basis="total",
            series=SERIES,
        )
        pooled_metrics.append(pooled.metrics)
    return (
        pd.concat(cells, ignore_index=True),
        pd.concat(metrics, ignore_index=True),
        pd.concat(pooled_metrics, ignore_index=True),
        verdicts,
    )


def _metric_row(metrics: pd.DataFrame, comparison: str, interval: str, series: str) -> pd.Series:
    part = metrics[
        (metrics["comparison"] == comparison)
        & (metrics["interval"] == interval)
        & (metrics["series"] == series)
        & (metrics["group_key"] == "overall")
    ]
    if part.empty:
        raise RuntimeError(f"missing metric row {comparison}/{interval}/{series}")
    return part.iloc[0]


def plot_bec(
    summary: pd.DataFrame,
    cells: pd.DataFrame,
    metrics: pd.DataFrame,
    coverage: dict[str, Any],
    out_path: Path,
) -> None:
    """Four-panel BEC diagnostic figure (total volume only)."""
    fig, axes = plt.subplots(2, 2, figsize=(16.5, 11.5), constrained_layout=True)
    fig.patch.set_facecolor("#fbfaf7")

    zones = (
        pd.Series(coverage["zone_counts"]).sort_values(ascending=False).head(16)
    )
    ax = axes[0, 0]
    y = np.arange(len(zones))
    ax.barh(y, zones.to_numpy(), color="#3f6b57", alpha=0.85, height=0.72)
    ax.set_yticks(y, zones.index)
    ax.invert_yaxis()
    ax.set_xlabel("SCANFI sample points")
    ax.set_title(
        f"A. BEC zone coverage: {coverage['n_matched']:,} matched, "
        f"{coverage['n_unknown']:,} unknown"
    )
    ax.grid(axis="x", alpha=0.22)

    primary = cells[
        (cells["interval"] == PRIMARY_INTERVAL)
        & (cells["series"] == "undisturbed_positive")
    ]
    psp = primary[primary["comparison"] == "psp_bec_group_age"].dropna(
        subset=["scanfi_value", "reference_value"]
    )
    ax = axes[0, 1]
    ax.scatter(
        psp["reference_value"],
        psp["scanfi_value"],
        s=26,
        alpha=0.72,
        color="#2f5d8a",
        edgecolor="white",
        linewidth=0.4,
    )
    limit = float(
        np.nanmax(
            np.concatenate(
                [psp["reference_value"].to_numpy(float), psp["scanfi_value"].to_numpy(float)]
            )
        )
    )
    ax.plot([0, limit], [0, limit], color="#222222", lw=0.9, ls=":")
    psp_metric = _metric_row(
        metrics, "psp_bec_group_age", PRIMARY_INTERVAL, "undisturbed_positive"
    )
    ax.set_xlabel("PSP total PAI (m3/ha/yr)")
    ax.set_ylabel("SCANFI total volume increment (m3/ha/yr)")
    ax.set_title(
        f"B. SCANFI vs PSP by BEC x group x age (n={int(psp_metric['n_cells'])} cells, "
        f"rho={_format(psp_metric['spearman'])})"
    )
    ax.grid(alpha=0.22)

    ax = axes[1, 0]
    for comparison, color, label in (
        ("curve_raw_bec_group_age", "#c46a1b", "Raw curve"),
        ("curve_transformed_bec_group_age", "#187f77", "Transformed curve"),
    ):
        part = primary[primary["comparison"] == comparison].dropna(
            subset=["scanfi_value", "reference_value"]
        )
        ax.scatter(
            part["reference_value"],
            part["scanfi_value"],
            s=22,
            alpha=0.68,
            color=color,
            label=label,
            edgecolor="white",
            linewidth=0.3,
        )
        metric = _metric_row(metrics, comparison, PRIMARY_INTERVAL, "undisturbed_positive")
        ax.scatter([], [], color=color, label=f"{label}: rho={_format(metric['spearman'])}")
    limit = float(
        np.nanmax(
            np.concatenate(
                [
                    primary["reference_value"].to_numpy(float),
                    primary["scanfi_value"].to_numpy(float),
                ]
            )
        )
    )
    ax.plot([0, limit], [0, limit], color="#222222", lw=0.9, ls=":")
    ax.set_xlabel("Matched curve derivative (m3/ha/yr)")
    ax.set_ylabel("SCANFI total volume increment (m3/ha/yr)")
    ax.set_title("C. SCANFI vs raw/transformed curves by BEC x group x age")
    ax.legend(fontsize=7, frameon=False)
    ax.grid(alpha=0.22)

    ax = axes[1, 1]
    zone_metrics = metrics[
        (metrics["group_key"] == "bec_zone")
        & (metrics["interval"] == PRIMARY_INTERVAL)
        & (metrics["series"] == "undisturbed_positive")
        & (metrics["comparison"].isin(
            ("psp_bec_group_age", "curve_raw_bec_group_age", "curve_transformed_bec_group_age")
        ))
    ]
    pivot = zone_metrics.pivot_table(
        index="group", columns="comparison", values="spearman", aggfunc="first"
    ).dropna(how="all")
    counts = zone_metrics.groupby("group")["n_cells"].max()
    pivot = pivot.loc[counts[counts >= 5].index.intersection(pivot.index)]
    if pivot.empty:
        ax.text(0.5, 0.5, "No BEC zone with >=5 matched cells", ha="center", va="center")
        ax.set_axis_off()
    else:
        x = np.arange(len(pivot))
        width = 0.26
        for offset, column, color, label in (
            (-width, "psp_bec_group_age", "#2f5d8a", "PSP"),
            (0.0, "curve_raw_bec_group_age", "#c46a1b", "Raw"),
            (width, "curve_transformed_bec_group_age", "#187f77", "Transformed"),
        ):
            values = pivot.get(column)
            if values is None:
                continue
            ax.bar(x + offset, values.fillna(0).to_numpy(float), width, color=color, label=label)
        ax.set_xticks(x, pivot.index, rotation=45, ha="right")
        ax.axhline(0, color="#222222", lw=0.7)
        ax.set_ylabel("Spearman rho")
        ax.set_title("D. Rank correlation by BEC zone (>=5 matched cells)")
        ax.legend(fontsize=7, frameon=False)
        ax.grid(axis="y", alpha=0.22)

    fig.suptitle(
        "SCANFI 2015-2025 total-volume increments with a true BC BEC zone join",
        fontsize=13,
        y=1.01,
    )
    fig.savefig(out_path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def _replace_once(text: str, old: str, new: str) -> str:
    if old in text:
        return text.replace(old, new, 1)
    return text


def build_report_section(
    coverage: dict[str, Any],
    bec_metadata: dict[str, Any],
    increments: pd.DataFrame,
    summary: pd.DataFrame,
    cells: pd.DataFrame,
    metrics: pd.DataFrame,
    pooled_metrics: pd.DataFrame,
    verdicts: dict[str, Any],
) -> str:
    total = summary[
        (summary["volume_basis"] == "total")
        & (summary["interval"] == PRIMARY_INTERVAL)
        & (summary["series"] == "undisturbed_positive")
    ]
    zone_total = aggregate_by_bec(
        increments,
        interval=PRIMARY_INTERVAL,
        basis="total",
        group_keys=("bec_zone", "species_group"),
        series=("all",),
    )
    zone_merch = aggregate_by_bec(
        increments,
        interval=PRIMARY_INTERVAL,
        basis="merchantable",
        group_keys=("bec_zone", "species_group"),
        series=("all",),
    )
    zone_group = zone_total.merge(
        zone_merch[
            ["bec_zone", "species_group", "median_annual", "n"]
        ].rename(columns={"median_annual": "median_merch", "n": "n_merch"}),
        on=["bec_zone", "species_group"],
        how="left",
    ).rename(
        columns={
            "median_annual": "median_total",
            "mean_annual": "mean_total",
            "se_mean": "se_total",
            "iqr_annual": "iqr_total",
            "share_negative": "negative_share",
            "share_disturbance": "disturbance_share",
            "mean_ci95_low": "ci_low",
            "mean_ci95_high": "ci_high",
        }
    )
    zone_group = zone_group[
        [
            "bec_zone",
            "species_group",
            "n",
            "median_total",
            "mean_total",
            "se_total",
            "ci_low",
            "ci_high",
            "iqr_total",
            "median_merch",
            "negative_share",
            "disturbance_share",
        ]
    ].sort_values(["n", "bec_zone"], ascending=[False, True]).head(24)

    age = (
        total[total["bec_zone"].isin(["CWH", "BWBS", "ESSF", "SBS"])]
        .groupby(["bec_zone", "age_bin_20"], as_index=False)
        .agg(n=("n", "sum"), median_total=("median_annual", "median"))
        .sort_values(["bec_zone", "age_bin_20"])
    )

    lines = [
        "",
        "## BEC aggregation",
        "",
        (f"Analysis date: {pd.Timestamp.now(tz='UTC'):%Y-%m-%d}. This section is appended by "
        "`scripts/national/analyze_scanfi_bec.py`; it does not replace the "
        "earlier ecozone aggregation."),
        "",
        "### BEC join and coverage",
        "",
        (f"- Polygon layer: `{bec_metadata.get('source_layer', BEC_LAYER)}` from "
        f"the BC Data Catalogue WFS (`{BEC_WFS_URL}`), "
        f"licence **{bec_metadata.get('licence', BEC_LICENCE)}**, CRS "
        f"**{bec_metadata.get('crs', BEC_CRS)}**, "
        f"**{int(bec_metadata.get('feature_count', coverage['polygon_features'])):,}** "
        "polygons. The 1:250,000 generalized layer was used for the join; the "
        "polygon file is not committed."),
        (f"- SCANFI points: **{coverage['n_points']:,}**. The CSV `x`/`y` are metres "
        "in the SCANFI custom NAD83 Lambert Conformal Conic "
        "(`+proj=lcc +lat_0=0 +lon_0=-95 +lat_1=49 +lat_2=77`), not EPSG:3978; "
        f"they were reprojected to {coverage['polygon_crs']} before the join."),
        (f"- Points inside a BEC polygon: **{coverage['n_matched']:,} "
        f"({100 * coverage['matched_share']:.2f}%)**; "
        f"explicit `{BEC_UNKNOWN}`: **{coverage['n_unknown']:,} "
        f"({100 * (1 - coverage['matched_share']):.2f}%)**."),
        (f"- Overlapping polygons: {coverage['overlap_points']:,} points fell in "
        "more than one polygon. Same-zone overlaps keep the zone and take the "
        "smallest polygon's subzone; "
        f"{coverage['ambiguous_bec_points']:,} cross-zone overlaps are labelled "
        f"`{BEC_UNKNOWN}` rather than guessed."),
        (f"- Increment rows joined: {coverage['increments_rows']:,}; "
        f"{coverage['increments_with_bec']:,} have a BEC zone and "
        f"{coverage['increments_unknown']:,} are `{BEC_UNKNOWN}`."),
        "",
        "| BEC zone | points | share of all points |",
        "|---|---:|---:|",
    ]
    for zone, count in sorted(
        coverage["zone_counts"].items(), key=lambda item: (-item[1], item[0])
    ):
        lines.append(
            f"| {zone} | {int(count):,} | {100 * count / coverage['n_points']:.2f}% |"
        )
    lines.append(
        f"| {BEC_UNKNOWN} | {coverage['n_unknown']:,} | "
        f"{100 * coverage['n_unknown'] / coverage['n_points']:.2f}% |"
    )
    lines.append(
        f"| **Total** | **{coverage['n_points']:,}** | **100.00%** |"
    )

    lines += [
        "",
        "### Volume increments by BEC zone, species group and age",
        "",
        ("Primary interval **2015-2025**, total basis, **all valid increments** "
        "so the negative and disturbance shares are meaningful. `n` is the "
        "number of point increments in the BEC x species-group cell; "
        "`median_total` and `mean_total` are m3/ha/yr at the point level; "
        "`se_total` is the standard error of the mean and the 95% CI is "
        "mean +/- 1.96 SE. Merchantable volume is kept separate and is shown "
        "as a median only. The 2025 species composition is the only composition "
        "available and is held constant across years. The PSP/curve comparisons "
        "use the undisturbed + positive series."),
        "",
        markdown_table(
            zone_group,
            [
                ("bec_zone", "BEC"),
                ("species_group", "Species group"),
                ("n", "n"),
                ("median_total", "Median total"),
                ("mean_total", "Mean total"),
                ("se_total", "SE"),
                ("ci_low", "95% CI low"),
                ("ci_high", "95% CI high"),
                ("iqr_total", "IQR total"),
                ("median_merch", "Median merch"),
                ("negative_share", "Negative share"),
                ("disturbance_share", "Disturbance share"),
            ],
            digits=2,
            integer_columns=("n",),
        ),
        "",
        ("Largest cells by n (top 24). The full BEC x species group x 20-year "
        "age table, both intervals and both bases, is in "
        "`scanfi_ts_volume_summary_by_bec.csv`; the tile x BEC cross is in "
        "`scanfi_ts_volume_summary_by_tile_bec.csv`."),
        "",
        ("Total-volume median increment by 20-year age bin for the four largest "
        "BEC zones (undisturbed + positive):"),
        "",
        markdown_table(
            age.assign(age_bin_20=age["age_bin_20"].astype("Int64")),
            [
                ("bec_zone", "BEC"),
                ("age_bin_20", "Age bin"),
                ("n", "n"),
                ("median_total", "Median total"),
            ],
            digits=2,
            integer_columns=("age_bin_20", "n"),
        ),
        "",
        "### PSP total PAI comparison by BEC",
        "",
        ("A SCANFI cell is matched only to the PSP cell with the same BEC zone, "
        "species group and 20-year midpoint age bin. Bias = SCANFI minus PSP. "
        "This is a consistency check against PSP PAI, not a validation: SCANFI "
        "carries model error and the PSP cells are plot aggregates."),
        "",
    ]

    psp_rows = []
    for interval in INTERVALS:
        row = _metric_row(metrics, "psp_bec_group_age", interval, "undisturbed_positive")
        psp_rows.append(
            {
                "interval": interval,
                "n_cells": int(row["n_cells"]),
                "pearson": row["pearson"],
                "spearman": row["spearman"],
                "median_bias": row["median_diff"],
                "mae": row["median_abs_diff"],
                "rmse": row["rmse"],
                "scanfi_median": row["median_scanfi"],
                "psp_median": row["median_reference"],
            }
        )
    lines.append(
        markdown_table(
            pd.DataFrame(psp_rows),
            [
                ("interval", "Interval"),
                ("n_cells", "Matched cells"),
                ("pearson", "Pearson"),
                ("spearman", "Spearman"),
                ("median_bias", "Median bias"),
                ("mae", "MAE"),
                ("rmse", "RMSE"),
                ("scanfi_median", "SCANFI median"),
                ("psp_median", "PSP median"),
            ],
            digits=2,
            integer_columns=("n_cells",),
        )
    )

    psp_by_bec = metrics[
        (metrics["comparison"] == "psp_bec_group_age")
        & (metrics["group_key"] == "bec_zone")
        & (metrics["interval"] == PRIMARY_INTERVAL)
        & (metrics["series"] == "undisturbed_positive")
        & (metrics["n_cells"] >= 3)
    ].sort_values("group")
    lines += [
        "",
        ("By BEC zone (2015-2025, undisturbed + positive, zones with at least "
        "three matched cells):"),
        "",
        markdown_table(
            psp_by_bec,
            [
                ("group", "BEC"),
                ("n_cells", "Cells"),
                ("pearson", "Pearson"),
                ("spearman", "Spearman"),
                ("median_diff", "Median bias"),
                ("median_abs_diff", "MAE"),
                ("rmse", "RMSE"),
            ],
            digits=2,
            integer_columns=("n_cells",),
        ),
        "",
        "### Raw and transformed curve derivatives by BEC",
        "",
        ("The curve reference is the median of the matched tile/species raw or "
        "transformed derivative at the same BEC x species-group x 20-year age "
        "cell. It is not a BEC-specific yield curve. Only total volume is "
        "compared."),
        "",
    ]

    curve_rows = []
    for interval in INTERVALS:
        for comparison, label in (
            ("curve_raw_bec_group_age", "raw"),
            ("curve_transformed_bec_group_age", "transformed"),
        ):
            row = _metric_row(metrics, comparison, interval, "undisturbed_positive")
            curve_rows.append(
                {
                    "interval": interval,
                    "curve": label,
                    "n_cells": int(row["n_cells"]),
                    "pearson": row["pearson"],
                    "spearman": row["spearman"],
                    "median_bias": row["median_diff"],
                    "mae": row["median_abs_diff"],
                    "rmse": row["rmse"],
                    "scanfi_median": row["median_scanfi"],
                    "curve_median": row["median_reference"],
                }
            )
    lines.append(
        markdown_table(
            pd.DataFrame(curve_rows),
            [
                ("interval", "Interval"),
                ("curve", "Curve"),
                ("n_cells", "Matched cells"),
                ("pearson", "Pearson"),
                ("spearman", "Spearman"),
                ("median_bias", "Median bias"),
                ("mae", "MAE"),
                ("rmse", "RMSE"),
                ("scanfi_median", "SCANFI median"),
                ("curve_median", "Curve median"),
            ],
            digits=2,
            integer_columns=("n_cells",),
        )
    )

    curve_by_bec = metrics[
        (metrics["group_key"] == "bec_zone")
        & (metrics["interval"] == PRIMARY_INTERVAL)
        & (metrics["series"] == "undisturbed_positive")
        & (metrics["comparison"].isin(
            ("curve_raw_bec_group_age", "curve_transformed_bec_group_age")
        ))
        & (metrics["n_cells"] >= 3)
    ]
    if not curve_by_bec.empty:
        pivot = curve_by_bec.pivot_table(
            index="group",
            columns="comparison",
            values=["spearman", "median_abs_diff"],
            aggfunc="first",
        )
        rows = []
        for zone in sorted(pivot.index):
            raw_rho = pivot.loc[zone].get(("spearman", "curve_raw_bec_group_age"), math.nan)
            trans_rho = pivot.loc[zone].get(
                ("spearman", "curve_transformed_bec_group_age"), math.nan
            )
            raw_mae = pivot.loc[zone].get(
                ("median_abs_diff", "curve_raw_bec_group_age"), math.nan
            )
            trans_mae = pivot.loc[zone].get(
                ("median_abs_diff", "curve_transformed_bec_group_age"), math.nan
            )
            rows.append(
                {
                    "bec_zone": zone,
                    "raw_rho": raw_rho,
                    "transformed_rho": trans_rho,
                    "raw_mae": raw_mae,
                    "transformed_mae": trans_mae,
                }
            )
        lines += [
            "",
            ("By BEC zone (2015-2025, undisturbed + positive, zones with at "
            "least three matched cells):"),
            "",
            markdown_table(
                pd.DataFrame(rows),
                [
                    ("bec_zone", "BEC"),
                    ("raw_rho", "Raw rho"),
                    ("transformed_rho", "Transformed rho"),
                    ("raw_mae", "Raw MAE"),
                    ("transformed_mae", "Transformed MAE"),
                ],
                digits=2,
            ),
        ]

    primary_verdict = verdicts[PRIMARY_INTERVAL]
    pooled = pooled_metrics[
        (pooled_metrics["comparison"] == "psp_group_age")
        & (pooled_metrics["group_key"] == "overall")
        & (pooled_metrics["interval"] == PRIMARY_INTERVAL)
        & (pooled_metrics["series"] == "undisturbed_positive")
    ]
    pooled_rho = float(pooled["spearman"].iloc[0]) if not pooled.empty else math.nan
    bec_rho = float(
        _metric_row(
            metrics, "psp_bec_group_age", PRIMARY_INTERVAL, "undisturbed_positive"
        )["spearman"]
    )
    raw = primary_verdict.get("raw", {})
    transformed = primary_verdict.get("transformed", {})
    raw_closer = primary_verdict.get("raw_closer_share", math.nan)

    lines += [
        "",
        "### BEC verdict",
        "",
        (f"- The point-level BEC join covers **{100 * coverage['matched_share']:.2f}%** "
        f"of points; **{coverage['n_unknown']:,}** points are explicit "
        f"`{BEC_UNKNOWN}`. BEC counts sum to {coverage['n_points']:,}."),
        f"- PSP comparison: BEC-conditioned Spearman **{_format(bec_rho)}** vs "
        f"pooled species-group x age Spearman **{_format(pooled_rho)}** in "
        f"{PRIMARY_INTERVAL}. "
        + (
            "BEC conditioning improves the rank agreement modestly."
            if math.isfinite(bec_rho)
            and math.isfinite(pooled_rho)
            and bec_rho > pooled_rho
            else "BEC conditioning does not improve the pooled rank agreement."
        ),
        (f"- Curve comparison (BEC cells, undisturbed + positive, "
        f"{PRIMARY_INTERVAL}): raw Spearman **{_format(raw.get('spearman'))}**, "
        f"median abs bias **{_format(raw.get('median_abs_diff'))}**; transformed "
        f"Spearman **{_format(transformed.get('spearman'))}**, median abs bias "
        f"**{_format(transformed.get('median_abs_diff'))}**."),
        (f"- Preferred curve: **{primary_verdict.get('preferred', 'neither')}** "
        f"(quality gate: {primary_verdict.get('quality_gate', 'missing')}). "
        f"Raw is closer in **{_format(None if pd.isna(raw_closer) else 100 * raw_closer, 1)}%** "
        f"of {primary_verdict.get('paired_cells', 0):,} paired BEC cells."),
        ("- The BEC join is a spatial assignment of 30 m SCANFI points to a "
        "1:250,000 polygon layer. It does not make SCANFI a plot-level BEC "
        "sample, and it does not turn the inversion into measured volume."),
        ("- Total and merchantable volumes remain separate. No yield or AAC "
        "claim is made."),
        "",
        "### BEC outputs",
        "",
        "| File | Contents |",
        "|---|---|",
        "| `scanfi_ts_volume_bec_points.csv` | Point-level BEC assignment, match flag, candidate count and coordinates. |",
        "| `scanfi_ts_volume_bec_join.json` | Join coverage, BEC zone counts, polygon metadata and CRS. |",
        "| `scanfi_ts_volume_summary_by_bec.csv` | BEC zone x species group x 20-year age, both intervals, both bases, four series, with SE and 95% CI. |",
        "| `scanfi_ts_volume_summary_by_tile_bec.csv` | Tile x BEC zone x species group x 20-year age, both intervals, both bases, four series. |",
        "| `scanfi_ts_volume_vs_curves_by_bec.csv` | BEC-matched PSP and raw/transformed curve comparison cells, both intervals. |",
        "| `scanfi_ts_volume_vs_curves_by_bec_metrics.csv` | Correlation, bias, MAE and RMSE metrics by comparison, series and BEC zone. |",
        "| `scanfi_ts_volume_bec.png` | BEC coverage, SCANFI vs PSP, SCANFI vs curves, and per-BEC rank correlation. |",
        "",
        "Reproduction:",
        "",
        "```bash",
        "cd /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh",
        ".venv/bin/python scripts/national/analyze_scanfi_bec.py",
        "```",
        "",
    ]
    return "\n".join(lines)


def update_report(report_path: Path, section: str) -> None:
    text = report_path.read_text(encoding="utf-8") if report_path.is_file() else ""
    if "## BEC aggregation" in text:
        text = text.split("## BEC aggregation", 1)[0].rstrip() + "\n"
    text = _replace_once(
        text,
        "SCANFI carries ecozone, not BEC, so the shared comparison is species "
        "group x 20-year midpoint age.",
        "SCANFI carries ecozone and a point-level BEC zone from the BC BEC "
        "polygon join; the pooled comparison in section 5 uses species group x "
        "20-year midpoint age, and the BEC-conditioned comparison is in the "
        "`BEC aggregation` section.",
    )
    text = _replace_once(
        text,
        "SCANFI has no BEC label, so PSP BEC cells are pooled to species group x "
        "age; their spread remains in the per-cell CSV.",
        "The pooled table below ignores the point-level BEC join; the true "
        "BEC-conditioned comparison is in the `BEC aggregation` section.",
    )
    text = _replace_once(
        text,
        "By BEC zone (PSP cell retained; the SCANFI group x age value is repeated "
        "within each BEC cell because SCANFI has no BEC label):",
        "By BEC zone (descriptive only: this pooled table repeats the SCANFI "
        "group x age value within each PSP BEC cell and is not a point-level "
        "BEC comparison; see the `BEC aggregation` section):",
    )
    text = _replace_once(
        text,
        "5. **No BEC on SCANFI.** PSP BEC cells are pooled to species group x "
        "age; BEC-level heterogeneity remains in the PSP reference IQR, not in a "
        "point-level SCANFI BEC join.",
        "5. **BEC join.** A point-level BEC zone was added by spatial join to "
        "the BC BEC 250K polygons in the `BEC aggregation` section; points "
        "outside every polygon are `unknown_bec`. The earlier pooled PSP table "
        "is retained only for comparison.",
    )
    report_path.write_text(text.rstrip() + "\n" + section, encoding="utf-8")


def main() -> int:
    args = parse_args()
    started = time.time()
    data_dir = args.data_dir
    out_dir = args.out_dir or data_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    increments_path = args.increments or data_dir / "scanfi_ts_volume_increments.csv"
    report_path = args.report or data_dir / "VOLUME_INCREMENT_REPORT.md"

    if not increments_path.is_file():
        raise SystemExit(f"missing increments: {increments_path}")
    increments = pd.read_csv(increments_path)
    sample = load_sample_points(args.sample)
    if not args.allow_partial:
        require_full_sample(len(sample), len(increments) * 3)
    if len(increments) != len(sample):
        raise SystemExit(
            f"increment rows ({len(increments):,}) do not match sample points "
            f"({len(sample):,})"
        )
    if increments["point_id"].nunique() != len(sample):
        raise SystemExit("increment point_id is not unique")
    print(f"[bec] loaded {len(increments):,} increment rows", flush=True)

    bec_polygons, bec_metadata = load_bec(
        args.bec, args.bec_metadata, refresh=args.refresh_bec
    )
    print(
        f"[bec] loaded {len(bec_polygons):,} BEC polygons "
        f"({bec_polygons.crs})",
        flush=True,
    )
    increments, coverage = attach_bec_to_increments(increments, sample, bec_polygons)
    print(
        f"[bec] matched {coverage['n_matched']:,}/{coverage['n_points']:,} points "
        f"({100 * coverage['matched_share']:.2f}%)",
        flush=True,
    )

    points_out = sample.merge(
        increments[
            [
                "point_id",
                "bec_zone",
                "bec_subzone",
                "bec_variant",
                "bec_label",
                "bec_match",
                "bec_candidate_count",
            ]
        ],
        on="point_id",
        how="left",
        validate="one_to_one",
    )
    points_out.to_csv(out_dir / "scanfi_ts_volume_bec_points.csv", index=False)

    metadata_out = dict(bec_metadata)
    metadata_out.update(
        {
            "analysis": "SCANFI volume increments by BEC zone",
            "bec_unknown_label": BEC_UNKNOWN,
            "scanfi_point_crs": SCANFI_POINT_CRS,
            "join": coverage,
        }
    )
    (out_dir / "scanfi_ts_volume_bec_join.json").write_text(
        json.dumps(metadata_out, indent=2) + "\n", encoding="utf-8"
    )

    summaries = []
    tile_summaries = []
    for basis in ("total", "merchantable"):
        summaries.append(build_summary(increments, basis=basis))
        tile_summaries.append(build_tile_summary(increments, basis=basis))
        print(f"[bec] aggregated {basis} by BEC", flush=True)
    summary = pd.concat(summaries, ignore_index=True)
    tile_summary = pd.concat(tile_summaries, ignore_index=True)
    summary.to_csv(out_dir / "scanfi_ts_volume_summary_by_bec.csv", index=False)
    tile_summary.to_csv(
        out_dir / "scanfi_ts_volume_summary_by_tile_bec.csv", index=False
    )

    psp = load_psp_pai(args.psp)
    cells, metrics, pooled_metrics, verdicts = build_comparison(increments, psp)
    cells.to_csv(out_dir / "scanfi_ts_volume_vs_curves_by_bec.csv", index=False)
    metrics.to_csv(
        out_dir / "scanfi_ts_volume_vs_curves_by_bec_metrics.csv", index=False
    )
    pooled_metrics.to_csv(
        out_dir / "scanfi_ts_volume_vs_psp_pooled_metrics.csv", index=False
    )

    plot_bec(
        summary,
        cells,
        metrics,
        coverage,
        out_dir / "scanfi_ts_volume_bec.png",
    )
    section = build_report_section(
        coverage,
        bec_metadata,
        increments,
        summary,
        cells,
        metrics,
        pooled_metrics,
        verdicts,
    )
    update_report(report_path, section)

    print(
        f"[bec] wrote outputs to {out_dir} in {time.time() - started:.1f}s",
        flush=True,
    )
    print(
        f"[bec] matched {coverage['n_matched']:,}/{coverage['n_points']:,}; "
        f"unknown {coverage['n_unknown']:,}; "
        f"preferred curve {verdicts[PRIMARY_INTERVAL].get('preferred')}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
