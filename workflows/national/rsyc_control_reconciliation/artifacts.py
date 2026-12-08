"""Artifact writers for the national tile x species control reconciliation."""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .inputs import RECONCILIATION_AGES
from .reconcile import Allocation, ControlCell

FACTOR_COLUMNS: tuple[str, ...] = (
    "cell_id",
    "cell_grain",
    "tile_id",
    "provinces",
    "species",
    "area_ha",
    "weight_source",
    "area_basis",
    "area_confidence",
    "composition_key_count",
    "composition_ecodistrict_count",
    "composition_fallback_key_count",
    "composition_unreachable_key_count",
    "control_total_source",
    "selected_level",
    "control_total_missing",
    "control_cell_key",
    "control_model_id",
    "control_evidence_tier",
    "control_species_kind",
    "control_status",
    "control_checks_all_pass",
    "control_province",
    "control_area_share",
    "control_candidate_count",
    "control_candidate_ratio_100",
    *(f"control_{age}" for age in RECONCILIATION_AGES),
    *(f"composition_{age}" for age in RECONCILIATION_AGES),
    "control_factor",
    *(f"residual_{age}" for age in RECONCILIATION_AGES),
    "residual_rmse_50_150",
    "factor_flag",
)

ALLOCATION_COLUMNS: tuple[str, ...] = (
    "tile_id",
    "province",
    "ecodistrict_id",
    "species",
    "unit_id",
    "source_area_ha",
    "fraction_of_district_province",
    "allocated_area_ha",
    "weight_source",
    "area_basis",
    "area_confidence",
    "composition_cell_key",
    "composition_curve_key",
    "composition_status",
    "composition_selected_level",
    "composition_backbone_tier",
)


def _padded(values: Sequence[float] | None) -> tuple[Any, ...]:
    if values is None:
        return (None,) * len(RECONCILIATION_AGES)
    return tuple(values)


def _cell_row(cell: ControlCell) -> list[Any]:
    return [
        cell.cell_id,
        cell.cell_grain,
        cell.tile_id,
        cell.provinces,
        cell.species,
        cell.area_ha,
        cell.weight_source,
        cell.area_basis,
        cell.area_confidence,
        cell.composition_key_count,
        cell.composition_ecodistrict_count,
        cell.composition_fallback_key_count,
        cell.composition_unreachable_key_count,
        cell.control_total_source,
        cell.selected_level,
        cell.control_total_missing,
        cell.control_cell_key,
        cell.control_model_id,
        cell.control_evidence_tier,
        cell.control_species_kind,
        cell.control_status,
        cell.control_checks_all_pass,
        cell.control_province,
        cell.control_area_share,
        cell.control_candidate_count,
        cell.control_candidate_ratio_100,
        *_padded(cell.control_values),
        *cell.composition_values,
        cell.control_factor,
        *_padded(cell.residuals),
        cell.residual_rmse_50_150,
        cell.factor_flag,
    ]


def _allocation_row(allocation: Allocation) -> list[Any]:
    return [getattr(allocation, column) for column in ALLOCATION_COLUMNS]


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)


def write_factors_csv(path: Path, cells: Sequence[ControlCell]) -> None:
    """Write one row per reconciled control cell."""
    _write_csv(path, FACTOR_COLUMNS, [_cell_row(cell) for cell in cells])


def write_allocation_csv(path: Path, allocations: Sequence[Allocation]) -> None:
    """Write the recorded tile x ecodistrict x province x species allocation."""
    _write_csv(
        path, ALLOCATION_COLUMNS, [_allocation_row(item) for item in allocations]
    )


def write_summary_json(path: Path, summary: dict[str, Any]) -> None:
    """Write the machine-readable build summary."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=False)
        handle.write("\n")
