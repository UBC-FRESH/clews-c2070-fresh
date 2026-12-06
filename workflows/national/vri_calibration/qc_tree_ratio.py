#!/usr/bin/env python3
"""Derive the QC 12.5 cm DBH-threshold basis ratio from the 21M IEQM trees.

The Quebec IEQM tree table ``dendro_pee_tiges_ori`` stores species-level rows
with an exact 0.1 cm DBH value (``dhpq``), stems per hectare (``tige_ha``), and
gross merchantable volume per tree/hectare (``vmb_tige`` / ``vmb_ha``).  The
``cat_co_cmp = 'ESS'`` rows decompose the ``TOT`` volume by species; summing
all categories would count the same volume several times.

The ratio is computed by species group and gross 9.1 cm volume class:

    ratio(group, class) = sum((vmb_ha | dhpq >= 12.5) * superficie)
                          / sum((vmb_ha | dhpq >= 9.1) * superficie)

Because ``vmb_ha`` is gross merchantable volume (live commercial stems,
DBH >= 9.1 cm, bark included, before defect), the result is a **gross
DBH-threshold share**, not a net 12.5 cm top-diameter conversion.  The IEQM
tree table has no defect/net volume field, so no defect deduction is applied.
The output records that limitation explicitly.

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_tree_ratio.py \
        --gpkg tmp/qc_yield/p9_qc_pilot/work/PRODUITS_IEQM_21M.gpkg
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.biomass.merchantable_12_5 import ratio_for_volume

DEFAULT_GPKG = (
    REPO_ROOT / "tmp/qc_yield/p9_qc_pilot/work/PRODUITS_IEQM_21M.gpkg"
)
DEFAULT_OUTPUT_DIR = REPO_ROOT / "tmp/qc_yield/p9_qc_pilot"
BC_RATIO_PATH = (
    REPO_ROOT
    / "workflows/national/biomass/parameters/psp_merchantable_12_5_ratio.csv"
)
OUTPUT_RATIO_NAME = "qc_derived_12_5_ratio.csv"
OUTPUT_VALIDATION_NAME = "qc_derived_12_5_validation.json"

DBH_9_1_CM = 9.1
DBH_12_5_CM = 12.5
MIN_CELL_POLYGONS = 30

GROUP_ORDER = (
    "spruce",
    "fir",
    "pine",
    "deciduous",
    "larch",
    "other_conifer",
)

#: Quebec PEP/IEQM species codes mapped to the six BC PSP ratio groups.
#: ``PED``, ``PEB``, and ``CET`` are conifers in the repository QC species
#: crosswalk (``workflows/national/plot_harmonization/species.py``) but the
#: genus is not resolved; they are assigned to ``other_conifer``.  Their
#: combined 21M volume is < 0.03% of the sampled gross volume.
QC_SPECIES_TO_RATIO_GROUP: dict[str, str] = {
    # spruce
    "EPB": "spruce",
    "EPN": "spruce",
    "EPO": "spruce",
    "EPR": "spruce",
    # fir
    "SAB": "fir",
    # pine
    "PIB": "pine",
    "PIG": "pine",
    "PIR": "pine",
    "PIS": "pine",
    # larch
    "MEL": "larch",
    # other conifer
    "CET": "other_conifer",
    "PED": "other_conifer",
    "PEB": "other_conifer",
    "PRU": "other_conifer",
    "THO": "other_conifer",
    # deciduous
    "AME": "deciduous",
    "AUR": "deciduous",
    "BOG": "deciduous",
    "BOJ": "deciduous",
    "BOP": "deciduous",
    "CHR": "deciduous",
    "ERA": "deciduous",
    "ERE": "deciduous",
    "ERP": "deciduous",
    "ERR": "deciduous",
    "ERS": "deciduous",
    "FRA": "deciduous",
    "FRN": "deciduous",
    "FRP": "deciduous",
    "HEG": "deciduous",
    "MAS": "deciduous",
    "ORA": "deciduous",
    "OSV": "deciduous",
    "PEG": "deciduous",
    "PET": "deciduous",
    "PRP": "deciduous",
    "PRV": "deciduous",
    "SAL": "deciduous",
    "SOA": "deciduous",
    "SOD": "deciduous",
    "TIL": "deciduous",
}

SOURCE_FIELDS = {
    "table": "dendro_pee_tiges_ori",
    "component_filter": "cat_co_cmp = 'ESS'",
    "dbh_cm": "dhpq",
    "species": "co_cmp",
    "stems_per_ha": "tige_ha",
    "volume_per_tree": "vmb_tige",
    "volume_per_ha": "vmb_ha",
    "area_ha": "pee_ori.superficie",
    "dbh_rule": "9.1 <= dhpq < 12.5 is the denominator-only class; "
    "dhpq >= 12.5 is the numerator",
    "volume_units": "vmb_ha is m3/ha; vmb_tige is retained as the compiled "
    "per-tree field. Cell ratios are area-weighted: sum(vmb_ha * superficie) "
    "in the numerator and denominator, which is equivalent to summing "
    "vmb_tige * tige_ha * superficie / 1000",
}

BASIS = "gross_merchantable_dbh_threshold_share"
LIMITATION = (
    "QC vmb_ha is gross merchantable volume (live commercial stems, "
    "DBH >= 9.1 cm, bark included, before defect). The derived ratio is the "
    "share of gross 9.1+ volume held by trees with DBH >= 12.5 cm; it is not "
    "a net 12.5 cm top-diameter conversion and does not deduct decay, waste, "
    "breakage, or bark. The IEQM tree table has no defect/net volume field, "
    "so no defect deduction was possible."
)


class QCRatioError(ValueError):
    """Raised when the QC tree table cannot support the ratio contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise QCRatioError(message)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


@dataclass(frozen=True, slots=True)
class VolumeBin:
    """One BC PSP volume class reused for the QC ratio table."""

    lower_m3ha: float
    upper_m3ha: float

    @property
    def midpoint_m3ha(self) -> float:
        return 0.5 * (self.lower_m3ha + self.upper_m3ha)

    @property
    def label(self) -> str:
        return f"{self.lower_m3ha:g}-{self.upper_m3ha:g}"


def load_bc_bins(path: Path = BC_RATIO_PATH) -> dict[str, tuple[VolumeBin, ...]]:
    """Read the BC volume classes and fail if a group is missing."""
    table = pd.read_csv(path)
    required = {"species_group", "volume_min_m3ha", "volume_max_m3ha"}
    missing = required - set(table.columns)
    _require(not missing, f"{path} lacks columns {sorted(missing)}")
    bins: dict[str, tuple[VolumeBin, ...]] = {}
    for group, part in table.groupby("species_group"):
        ordered = part.sort_values("volume_min_m3ha")
        values = tuple(
            VolumeBin(float(row.volume_min_m3ha), float(row.volume_max_m3ha))
            for row in ordered.itertuples(index=False)
        )
        _require(bool(values), f"{path} has no volume bins for {group!r}")
        _require(
            all(
                first.upper_m3ha == second.lower_m3ha
                for first, second in itertools.pairwise(values)
            ),
            f"{group} volume bins are not contiguous",
        )
        bins[str(group)] = values
    _require(set(bins) == set(GROUP_ORDER), "BC ratio table does not cover six groups")
    return bins


def load_tree_volume(gpkg: Path) -> pd.DataFrame:
    """Read the ESS tree rows and attach polygon area."""
    _require(gpkg.is_file(), f"missing 21M GeoPackage: {gpkg}")
    connection = sqlite3.connect(gpkg)
    try:
        tree_columns = {
            row[1]
            for row in connection.execute(
                'PRAGMA table_info("dendro_pee_tiges_ori")'
            )
        }
        required_tree = {
            "geocode",
            "cat_co_cmp",
            "co_cmp",
            "tige_ha",
            "vmb_ha",
            "vmb_tige",
            "dhpq",
        }
        missing_tree = required_tree - tree_columns
        _require(
            not missing_tree,
            f"dendro_pee_tiges_ori lacks columns {sorted(missing_tree)}",
        )

        polygon_columns = {
            row[1] for row in connection.execute('PRAGMA table_info("pee_ori")')
        }
        missing_polygon = {"geocode", "superficie"} - polygon_columns
        _require(
            not missing_polygon,
            f"pee_ori lacks columns {sorted(missing_polygon)}",
        )

        tree_count = connection.execute(
            "SELECT COUNT(*) FROM dendro_pee_tiges_ori WHERE cat_co_cmp = 'ESS'"
        ).fetchone()[0]
        polygons = pd.read_sql_query(
            "SELECT geocode, superficie FROM pee_ori", connection
        )
        trees = pd.read_sql_query(
            """
            SELECT geocode, co_cmp, dhpq, tige_ha, vmb_ha, vmb_tige
            FROM dendro_pee_tiges_ori
            WHERE cat_co_cmp = 'ESS' AND dhpq IS NOT NULL
            """,
            connection,
        )
    except sqlite3.Error as error:
        raise QCRatioError(f"cannot read {gpkg}: {error}") from error
    finally:
        connection.close()

    _require(len(trees) > 0, "dendro_pee_tiges_ori has no ESS DBH rows")
    _require(
        len(trees) <= tree_count,
        "ESS DBH rows exceed the ESS component row count",
    )
    _require(polygons["geocode"].is_unique, "pee_ori geocode is not unique")
    _require(polygons["superficie"].notna().all(), "pee_ori area is missing")
    _require((polygons["superficie"] >= 0.0).all(), "pee_ori area is negative")

    frame = trees.merge(
        polygons, on="geocode", how="left", validate="many_to_one"
    )
    _require(frame["superficie"].notna().all(), "tree rows lost polygon area")
    _require(frame["co_cmp"].notna().all(), "ESS tree row has no species code")
    _require(frame["dhpq"].notna().all(), "ESS tree row has no DBH")
    _require((frame["dhpq"] >= DBH_9_1_CM).all(), "ESS tree row is below 9.1 cm")

    for column in ("tige_ha", "vmb_ha", "vmb_tige"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0.0)
        _require((frame[column] >= 0.0).all(), f"{column} is negative")

    unmapped = sorted(
        set(frame["co_cmp"].astype(str)) - set(QC_SPECIES_TO_RATIO_GROUP)
    )
    _require(not unmapped, f"unmapped QC species codes: {unmapped}")
    frame["ratio_group"] = frame["co_cmp"].map(QC_SPECIES_TO_RATIO_GROUP)
    _require(frame["ratio_group"].notna().all(), "species group mapping failed")
    return frame


def aggregate_polygon_groups(frame: pd.DataFrame) -> pd.DataFrame:
    """Collapse ESS rows to one gross-volume pair per polygon/species group."""
    _require(len(frame) > 0, "tree frame is empty")
    frame = frame.copy()
    frame["gross_12_5_m3ha"] = np.where(
        frame["dhpq"] >= DBH_12_5_CM, frame["vmb_ha"], 0.0
    )
    grouped = (
        frame.groupby(["geocode", "ratio_group"], as_index=False)
        .agg(
            area_ha=("superficie", "first"),
            gross_9_1_m3ha=("vmb_ha", "sum"),
            gross_12_5_m3ha=("gross_12_5_m3ha", "sum"),
            n_tree_records=("vmb_ha", "size"),
            stems_ha_sum=("tige_ha", "sum"),
        )
        .reset_index(drop=True)
    )
    _require((grouped["gross_9_1_m3ha"] >= 0.0).all(), "negative gross volume")
    _require(
        (grouped["gross_12_5_m3ha"] <= grouped["gross_9_1_m3ha"] + 1e-9).all(),
        "12.5 cm volume exceeds 9.1 cm volume",
    )
    grouped = grouped.loc[grouped["gross_9_1_m3ha"] > 0.0].reset_index(drop=True)
    _require(len(grouped) > 0, "no positive-volume polygon groups")
    grouped["gross_9_1_m3"] = grouped["gross_9_1_m3ha"] * grouped["area_ha"]
    grouped["gross_12_5_m3"] = grouped["gross_12_5_m3ha"] * grouped["area_ha"]
    return grouped


def _bin_index(volume_m3ha: float, bins: Sequence[VolumeBin]) -> int:
    for index, volume_bin in enumerate(bins):
        if volume_m3ha < volume_bin.upper_m3ha:
            return index
    return len(bins) - 1


def aggregate_cells(
    polygons: pd.DataFrame, bins: Mapping[str, tuple[VolumeBin, ...]]
) -> pd.DataFrame:
    """Aggregate gross volumes by species group and BC volume class."""
    _require(len(polygons) > 0, "polygon-group frame is empty")
    rows: list[pd.DataFrame] = []
    for group in GROUP_ORDER:
        part = polygons.loc[polygons["ratio_group"] == group].copy()
        group_bins = bins[group]
        part["bin_index"] = [
            _bin_index(float(value), group_bins)
            for value in part["gross_9_1_m3ha"]
        ]
        aggregated = (
            part.groupby("bin_index", as_index=False)
            .agg(
                n_polygons=("geocode", "size"),
                n_tree_records=("n_tree_records", "sum"),
                area_ha=("area_ha", "sum"),
                stems_ha_sum=("stems_ha_sum", "sum"),
                gross_9_1_m3=("gross_9_1_m3", "sum"),
                gross_12_5_m3=("gross_12_5_m3", "sum"),
            )
            .reset_index(drop=True)
        )
        grid = pd.DataFrame(
            {"bin_index": range(len(group_bins)), "ratio_group": group}
        )
        aggregated = grid.merge(aggregated, on="bin_index", how="left")
        for column in (
            "n_polygons",
            "n_tree_records",
            "area_ha",
            "stems_ha_sum",
            "gross_9_1_m3",
            "gross_12_5_m3",
        ):
            aggregated[column] = aggregated[column].fillna(0.0)
        aggregated["volume_min_m3ha"] = [
            group_bins[index].lower_m3ha for index in aggregated["bin_index"]
        ]
        aggregated["volume_max_m3ha"] = [
            group_bins[index].upper_m3ha for index in aggregated["bin_index"]
        ]
        aggregated["bin_mid_m3ha"] = [
            group_bins[index].midpoint_m3ha for index in aggregated["bin_index"]
        ]
        rows.append(aggregated)
    cells = pd.concat(rows, ignore_index=True)
    cells["n_polygons"] = cells["n_polygons"].astype(int)
    cells["n_tree_records"] = cells["n_tree_records"].astype(int)
    cells["ratio_observed"] = np.where(
        cells["gross_9_1_m3"] > 0.0,
        cells["gross_12_5_m3"] / cells["gross_9_1_m3"],
        np.nan,
    )
    return cells


def apply_support_rule(cells: pd.DataFrame) -> pd.DataFrame:
    """Carry forward the nearest supported lower volume class."""
    ratio_used: dict[tuple[str, int], float] = {}
    labels: dict[tuple[str, int], str] = {}
    for group in GROUP_ORDER:
        part = cells.loc[cells["ratio_group"] == group].sort_values("bin_index")
        _require(len(part) > 0, f"no cells for {group}")
        pooled = float(part["gross_12_5_m3"].sum() / part["gross_9_1_m3"].sum())
        _require(np.isfinite(pooled) and pooled > 0.0, f"bad pooled ratio for {group}")
        last_supported: float | None = None
        group_values: list[float] = []
        group_labels: list[str] = []
        for row in part.itertuples(index=False):
            observed_ratio = (
                float(row.ratio_observed) if np.isfinite(row.ratio_observed) else None
            )
            if row.n_polygons >= MIN_CELL_POLYGONS and observed_ratio is not None:
                value = observed_ratio
                label = "observed"
                last_supported = value
            elif last_supported is not None:
                value = last_supported
                label = (
                    "low_support_carried_forward"
                    if row.n_polygons > 0
                    else "empty_carried_forward"
                )
            else:
                value = pooled
                label = "pooled_fallback"
            group_values.append(value)
            group_labels.append(label)
        monotone = np.maximum.accumulate(np.asarray(group_values, dtype=float))
        for row, value, label in zip(part.itertuples(index=False), monotone, group_labels):
            key = (group, int(row.bin_index))
            ratio_used[key] = float(value)
            labels[key] = label

    work = cells.copy()
    work["ratio"] = [
        ratio_used[(str(group), int(index))]
        for group, index in zip(work["ratio_group"], work["bin_index"])
    ]
    work["support"] = [
        labels[(str(group), int(index))]
        for group, index in zip(work["ratio_group"], work["bin_index"])
    ]
    _require(
        (work["ratio"] >= 0.0).all() and (work["ratio"] <= 1.0).all(),
        "derived ratio is outside 0..1",
    )
    _require(
        work.groupby("ratio_group")["ratio"].apply(
            lambda values: bool((np.diff(values.to_numpy(float)) >= -1e-12).all())
        ).all(),
        "derived ratio is not monotone within a group",
    )
    return work


def add_bc_comparison(cells: pd.DataFrame) -> pd.DataFrame:
    """Attach the BC PSP proxy ratio at the same volume-class midpoint."""
    work = cells.copy()
    work["bc_proxy_ratio"] = [
        ratio_for_volume(float(mid), str(group))
        for mid, group in zip(work["bin_mid_m3ha"], work["ratio_group"])
    ]
    work["ratio_delta_vs_bc"] = work["ratio"] - work["bc_proxy_ratio"]
    work["basis"] = BASIS
    return work


def _weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    finite = np.isfinite(values) & np.isfinite(weights) & (weights > 0.0)
    if not finite.any():
        return 0.0
    values = values[finite]
    weights = weights[finite]
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights) / weights.sum()
    return float(np.interp(q, cumulative, values))


def build_validation(
    polygons: pd.DataFrame, cells: pd.DataFrame, gpkg: Path
) -> dict[str, Any]:
    """Summarize cell support, ratio distribution, and BC-proxy comparison."""
    groups: dict[str, Any] = {}
    comparison_rows: list[dict[str, Any]] = []
    for group in GROUP_ORDER:
        part = polygons.loc[polygons["ratio_group"] == group].copy()
        cell_part = cells.loc[cells["ratio_group"] == group]
        _require(len(part) > 0, f"no polygon rows for {group}")
        part["polygon_ratio"] = part["gross_12_5_m3ha"] / part["gross_9_1_m3ha"]
        weights = part["area_ha"].to_numpy(float)
        values = part["polygon_ratio"].to_numpy(float)
        pooled = float(part["gross_12_5_m3"].sum() / part["gross_9_1_m3"].sum())
        bc_expected = float(
            (
                part["gross_9_1_m3"]
                * part["gross_9_1_m3ha"].map(
                    lambda value, group=group: ratio_for_volume(float(value), group)
                )
            ).sum()
            / part["gross_9_1_m3"].sum()
        )
        observed_cells = cell_part.loc[cell_part["support"] == "observed"]
        groups[group] = {
            "cells": len(cell_part),
            "cells_observed": len(observed_cells),
            "cells_low_support": int(
                (cell_part["support"] == "low_support_carried_forward").sum()
            ),
            "cells_empty": int(
                (cell_part["support"] == "empty_carried_forward").sum()
            ),
            "n_polygon_group_rows": len(part),
            "n_tree_records": int(part["n_tree_records"].sum()),
            "area_ha_sum_over_groups": float(part["area_ha"].sum()),
            "gross_9_1_m3": float(part["gross_9_1_m3"].sum()),
            "gross_12_5_m3": float(part["gross_12_5_m3"].sum()),
            "pooled_ratio": pooled,
            "bc_proxy_converted_ratio": bc_expected,
            "ratio_delta_vs_bc": pooled - bc_expected,
            "polygon_ratio_area_weighted": {
                "p10": _weighted_quantile(values, weights, 0.10),
                "median": _weighted_quantile(values, weights, 0.50),
                "p90": _weighted_quantile(values, weights, 0.90),
            },
            "cell_ratio_observed": {
                "min": float(observed_cells["ratio_observed"].min())
                if len(observed_cells)
                else 0.0,
                "median": float(observed_cells["ratio_observed"].median())
                if len(observed_cells)
                else 0.0,
                "max": float(observed_cells["ratio_observed"].max())
                if len(observed_cells)
                else 0.0,
            },
        }
        for row in cell_part.loc[cell_part["n_polygons"] > 0].itertuples(index=False):
            comparison_rows.append(
                {
                    "species_group": group,
                    "volume_min_m3ha": float(row.volume_min_m3ha),
                    "volume_max_m3ha": float(row.volume_max_m3ha),
                    "n_polygons": int(row.n_polygons),
                    "n_tree_records": int(row.n_tree_records),
                    "gross_9_1_m3": float(row.gross_9_1_m3),
                    "gross_12_5_m3": float(row.gross_12_5_m3),
                    "qc_ratio_observed": float(row.ratio_observed),
                    "qc_ratio_used": float(row.ratio),
                    "bc_proxy_ratio": float(row.bc_proxy_ratio),
                    "ratio_delta_vs_bc": float(row.ratio - row.bc_proxy_ratio),
                    "support": str(row.support),
                }
            )

    observed_comparison = [
        row for row in comparison_rows if row["support"] == "observed"
    ]
    deltas = np.asarray(
        [row["ratio_delta_vs_bc"] for row in observed_comparison], dtype=float
    )
    total_gross = float(polygons["gross_9_1_m3"].sum())
    total_12_5 = float(polygons["gross_12_5_m3"].sum())
    all_ratio = total_12_5 / total_gross if total_gross > 0.0 else 0.0
    all_bc_expected = float(
        sum(
            group_values["bc_proxy_converted_ratio"]
            * group_values["gross_9_1_m3"]
            for group_values in groups.values()
        )
        / total_gross
    )
    polygon_ratios = (
        polygons["gross_12_5_m3ha"] / polygons["gross_9_1_m3ha"]
    ).to_numpy(float)
    polygon_weights = polygons["area_ha"].to_numpy(float)

    return {
        "artifact": "p9_2_qc_derived_12_5_ratio_v1",
        "generated_utc": datetime.now(UTC).isoformat(),
        "source_gpkg": _display_path(gpkg),
        "source_gpkg_sha256": _sha256(gpkg),
        "basis": BASIS,
        "limitation": LIMITATION,
        "source_fields": SOURCE_FIELDS,
        "species_mapping": {
            "groups": {
                group: sorted(
                    code
                    for code, mapped in QC_SPECIES_TO_RATIO_GROUP.items()
                    if mapped == group
                )
                for group in GROUP_ORDER
            },
            "note": "PED, PEB, and CET are conifers in the repository QC "
            "species crosswalk but the genus is unresolved; they are assigned "
            "to other_conifer.",
        },
        "cell_rule": {
            "min_polygons": MIN_CELL_POLYGONS,
            "support_rule": "cells with fewer than 30 polygons carry forward "
            "the nearest lower supported volume class; empty high classes "
            "carry forward the last supported class; the group ratio is "
            "monotone non-decreasing by cumulative maximum",
            "area_note": "cell area_ha is the sum of polygon areas over "
            "polygon-group rows; a polygon with multiple species groups "
            "contributes its area to each group, so cell areas are not "
            "mutually exclusive",
            "zero_volume_note": "polygon-species groups with zero gross 9.1 "
            "volume are excluded because the ratio is undefined",
        },
        "cells": {
            "total": len(cells),
            "observed": int((cells["support"] == "observed").sum()),
            "low_support": int(
                (cells["support"] == "low_support_carried_forward").sum()
            ),
            "empty": int((cells["support"] == "empty_carried_forward").sum()),
            "n_polygon_group_rows": int(cells["n_polygons"].sum()),
            "n_tree_records": int(cells["n_tree_records"].sum()),
        },
        "groups": groups,
        "cell_comparison": comparison_rows,
        "comparison_to_bc_proxy": {
            "observed_cells": len(observed_comparison),
            "mean_ratio_delta": float(deltas.mean()) if deltas.size else 0.0,
            "median_ratio_delta": float(np.median(deltas)) if deltas.size else 0.0,
            "min_ratio_delta": float(deltas.min()) if deltas.size else 0.0,
            "max_ratio_delta": float(deltas.max()) if deltas.size else 0.0,
            "all_species_pooled_ratio": all_ratio,
            "all_species_bc_proxy_converted_ratio": all_bc_expected,
            "all_species_ratio_delta_vs_bc": all_ratio - all_bc_expected,
            "polygon_ratio_area_weighted": {
                "p10": _weighted_quantile(polygon_ratios, polygon_weights, 0.10),
                "median": _weighted_quantile(polygon_ratios, polygon_weights, 0.50),
                "p90": _weighted_quantile(polygon_ratios, polygon_weights, 0.90),
            },
        },
    }


def run(gpkg: Path, output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    bins = load_bc_bins()
    trees = load_tree_volume(gpkg)
    polygons = aggregate_polygon_groups(trees)
    cells = aggregate_cells(polygons, bins)
    cells = apply_support_rule(cells)
    cells = add_bc_comparison(cells)
    cells = cells.sort_values(["ratio_group", "bin_index"]).reset_index(drop=True)

    output_columns = [
        "species_group",
        "volume_min_m3ha",
        "volume_max_m3ha",
        "bin_mid_m3ha",
        "n_polygons",
        "n_tree_records",
        "area_ha",
        "stems_ha_sum",
        "gross_9_1_m3",
        "gross_12_5_m3",
        "ratio_observed",
        "ratio",
        "bc_proxy_ratio",
        "ratio_delta_vs_bc",
        "support",
        "basis",
    ]
    output = cells.rename(columns={"ratio_group": "species_group"})[output_columns]
    ratio_path = output_dir / OUTPUT_RATIO_NAME
    output.to_csv(ratio_path, index=False)

    validation = build_validation(polygons, cells, gpkg)
    validation["artifacts"] = {
        "ratio_table": _display_path(ratio_path),
        "validation": _display_path(output_dir / OUTPUT_VALIDATION_NAME),
    }
    (output_dir / OUTPUT_VALIDATION_NAME).write_text(
        json.dumps(validation, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return validation


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gpkg",
        type=Path,
        default=DEFAULT_GPKG,
        help="extracted 21M GeoPackage",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="output directory",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        validation = run(Path(args.gpkg), Path(args.output_dir))
    except QCRatioError as error:
        print(f"qc_tree_ratio: {error}", file=sys.stderr)
        return 2
    cells = validation["cells"]
    comparison = validation["comparison_to_bc_proxy"]
    print(
        "qc_tree_ratio: "
        f"{cells['total']} cells ({cells['observed']} observed, "
        f"{cells['low_support']} low support, {cells['empty']} empty); "
        f"{cells['n_polygon_group_rows']:,} polygon-group rows / "
        f"{cells['n_tree_records']:,} tree records; "
        f"pooled ratio {comparison['all_species_pooled_ratio']:.4f} vs "
        f"BC proxy {comparison['all_species_bc_proxy_converted_ratio']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
