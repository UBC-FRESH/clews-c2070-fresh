"""Tile control reconciliation under the backbone 2.3 contract.

The published tile front end is the absolute control total; the published
ecodistrict composition layer is the relative pattern.  One scalar per control
cell matches the area-weighted composition total to the control at age 100.
The scalar is recorded, never tuned, and a cell with no control publishes no
tile total.

Area weights come from the ecodistrict area frame allocated through the
published tile x ecodistrict x province overlay.  A later block frame refines
those area weights; it does not change this method.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Any

import numpy as np

from .inputs import (
    CONTROL_AGE,
    RECONCILIATION_AGES,
    AreaCell,
    CompositionCurve,
    ControlCurve,
    OverlayCell,
    age_value,
)

CELL_GRAINS: tuple[str, ...] = ("tile_species", "tile_province_species")
DEFAULT_CELL_GRAIN = "tile_species"

# Backbone 3.4 control-total scalar range from the 2026-11-18 tile
# disaggregation test.  It is a reporting reference, never a clip.
BACKBONE_TEST_RANGE: tuple[float, float] = (0.68, 1.23)

SOURCE_EXACT_SPECIES = "tile_front_end_exact_species"
SOURCE_GROUP = "tile_front_end_group"
SOURCE_GROUP_FALLBACK = "tile_front_end_group_fallback"
SOURCE_MISSING = "control_total_missing"
TILE_LEVEL = "tile"
NO_LEVEL = "none"

FLAG_WITHIN = "within_backbone_test_range"
FLAG_BELOW = "below_backbone_test_range"
FLAG_ABOVE = "above_backbone_test_range"
FLAG_MISSING = "control_total_missing"

AREA_TOLERANCE_HA = 1e-6
AREA_RELATIVE_TOLERANCE = 1e-9
RESIDUAL_TOLERANCE = 1e-12
UNALLOCATED_REASON = "no_province_overlay_intersection"

RESIDUAL_AGES: tuple[int, ...] = tuple(
    age for age in RECONCILIATION_AGES if age != CONTROL_AGE
)


class ReconcileError(ValueError):
    """Raised when the reconciliation cannot be completed as specified."""


@dataclass(frozen=True)
class Allocation:
    """One tile x ecodistrict x province x species area allocation."""

    tile_id: str
    province: str
    ecodistrict_id: str
    species: str
    unit_id: str
    source_area_ha: float
    fraction_of_district_province: float
    allocated_area_ha: float
    weight_source: str
    area_basis: str
    area_confidence: str
    composition_cell_key: str
    composition_curve_key: str
    composition_status: str
    composition_selected_level: str
    composition_backbone_tier: str


@dataclass(frozen=True)
class UnallocatedArea:
    """One area-frame row the province overlay cannot place in any tile."""

    unit_id: str
    ecodistrict_id: str
    province: str
    species: str
    area_ha: float
    reason: str


@dataclass(frozen=True)
class ControlChoice:
    """The published control curve selected for one control cell."""

    curve: ControlCurve
    source: str
    candidate_count: int
    candidate_ratio_100: float
    area_share: float


@dataclass(frozen=True)
class ControlCell:
    """One reconciled control cell with its scalar and age-wise residuals."""

    cell_id: str
    cell_grain: str
    tile_id: str
    provinces: str
    species: str
    area_ha: float
    weight_source: str
    area_basis: str
    area_confidence: str
    composition_key_count: int
    composition_ecodistrict_count: int
    composition_fallback_key_count: int
    composition_unreachable_key_count: int
    control_total_source: str
    selected_level: str
    control_total_missing: bool
    control_cell_key: str
    control_model_id: str
    control_evidence_tier: str
    control_species_kind: str
    control_status: str
    control_checks_all_pass: bool
    control_province: str
    control_area_share: float
    control_candidate_count: int
    control_candidate_ratio_100: float
    control_values: tuple[float, ...] | None
    composition_values: tuple[float, ...]
    control_factor: float | None
    residuals: tuple[float, ...] | None
    residual_rmse_50_150: float | None
    factor_flag: str


@dataclass(frozen=True)
class Reconciliation:
    """A complete reconciliation at one cell grain."""

    grain: str
    allocations: tuple[Allocation, ...]
    unallocated: tuple[UnallocatedArea, ...]
    cells: tuple[ControlCell, ...]


def fallback_group_label(species_group: str) -> str:
    """Return the tile group label that stands in for a species group."""
    if not species_group:
        raise ReconcileError("composition record carries no species group")
    return "BROADLEAF" if species_group == "deciduous" else "CONIFEROUS"


def allocate(
    area_cells: Sequence[AreaCell],
    overlay_cells: Sequence[OverlayCell],
    composition: dict[tuple[str, str, str], CompositionCurve],
) -> tuple[tuple[Allocation, ...], tuple[UnallocatedArea, ...]]:
    """Allocate area-frame rows to tiles with the published overlay fractions.

    Fractions are used exactly as published; nothing is renormalised and no
    fraction is invented.  An area row whose ecodistrict x province unit has no
    overlay row is returned as explicitly unallocated area.
    """
    by_unit: dict[tuple[str, str], list[AreaCell]] = defaultdict(list)
    for cell in area_cells:
        by_unit[(cell.ecodistrict_id, cell.province)].append(cell)

    allocations: list[Allocation] = []
    covered: set[tuple[str, str, str]] = set()
    for overlay in overlay_cells:
        for cell in by_unit.get(overlay.unit_key, ()):
            curve = composition.get(cell.key)
            if curve is None:
                raise ReconcileError(
                    f"no composition curve for area cell {cell.key}"
                )
            if curve.unit_id != cell.unit_id:
                raise ReconcileError(
                    f"composition unit {curve.unit_id!r} does not match area "
                    f"unit {cell.unit_id!r} for {cell.key}"
                )
            allocated_area_ha = cell.area_ha * overlay.fraction_of_district_province
            if allocated_area_ha <= 0.0:
                continue
            covered.add(cell.key)
            allocations.append(
                Allocation(
                    tile_id=overlay.tile_id,
                    province=overlay.province,
                    ecodistrict_id=cell.ecodistrict_id,
                    species=cell.species,
                    unit_id=cell.unit_id,
                    source_area_ha=cell.area_ha,
                    fraction_of_district_province=overlay.fraction_of_district_province,
                    allocated_area_ha=allocated_area_ha,
                    weight_source=cell.weight_source,
                    area_basis=cell.area_basis,
                    area_confidence=cell.area_confidence,
                    composition_cell_key=curve.cell_key,
                    composition_curve_key=curve.curve_key,
                    composition_status=curve.status,
                    composition_selected_level=curve.selected_level,
                    composition_backbone_tier=curve.backbone_evidence_tier,
                )
            )

    unallocated = tuple(
        UnallocatedArea(
            unit_id=cell.unit_id,
            ecodistrict_id=cell.ecodistrict_id,
            province=cell.province,
            species=cell.species,
            area_ha=cell.area_ha,
            reason=UNALLOCATED_REASON,
        )
        for cell in area_cells
        if cell.key not in covered and cell.area_ha > 0.0
    )
    allocations.sort(
        key=lambda item: (
            item.tile_id,
            item.province,
            item.ecodistrict_id,
            item.species,
        )
    )
    return tuple(allocations), unallocated


def area_conservation(
    area_cells: Sequence[AreaCell],
    allocations: Sequence[Allocation],
    unallocated: Sequence[UnallocatedArea],
) -> dict[str, Any]:
    """Reconcile allocated and unallocated area against the source frame."""
    allocated_by_key: dict[tuple[str, str, str], float] = defaultdict(float)
    for item in allocations:
        allocated_by_key[(item.ecodistrict_id, item.province, item.species)] += (
            item.allocated_area_ha
        )
    unallocated_by_key = {
        (item.ecodistrict_id, item.province, item.species): item.area_ha
        for item in unallocated
    }

    max_residual = 0.0
    worst_key: tuple[str, str, str] | None = None
    for cell in area_cells:
        residual = abs(
            allocated_by_key.get(cell.key, 0.0)
            + unallocated_by_key.get(cell.key, 0.0)
            - cell.area_ha
        )
        tolerance = AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * cell.area_ha
        if residual > tolerance and residual > max_residual:
            max_residual = residual
            worst_key = cell.key

    source_total = sum(cell.area_ha for cell in area_cells)
    allocated_total = sum(item.allocated_area_ha for item in allocations)
    unallocated_total = sum(item.area_ha for item in unallocated)
    total_residual = abs(allocated_total + unallocated_total - source_total)
    return {
        "source_area_ha": source_total,
        "allocated_area_ha": allocated_total,
        "unallocated_area_ha": unallocated_total,
        "unallocated_share_of_source": (
            unallocated_total / source_total if source_total else 0.0
        ),
        "source_cells": len(area_cells),
        "allocated_source_cells": len(allocated_by_key),
        "unallocated_source_cells": len(unallocated),
        "unallocated_units": len({item.unit_id for item in unallocated}),
        "max_cell_residual_ha": max_residual,
        "max_cell_residual_key": list(worst_key) if worst_key else None,
        "total_residual_ha": total_residual,
        "tolerance_ha": AREA_TOLERANCE_HA,
        "relative_tolerance": AREA_RELATIVE_TOLERANCE,
        "conserved": max_residual == 0.0
        and total_residual
        <= AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * source_total,
    }


def _control_ladder(
    species: str,
    species_group: str,
    candidates: dict[str, ControlCurve],
) -> tuple[tuple[str, dict[str, ControlCurve]], ...]:
    """Return the backbone 2.2 pass-1 control ladder for one cell."""
    exact = {
        province: curve
        for province, curve in candidates.items()
        if curve.species == species and curve.species_kind == "species"
    }
    group = {
        province: curve
        for province, curve in candidates.items()
        if curve.species == species and curve.species_kind == "group"
    }
    fallback_label = fallback_group_label(species_group)
    fallback = {
        province: curve
        for province, curve in candidates.items()
        if curve.species == fallback_label and curve.species_kind == "group"
    }
    return (
        (SOURCE_EXACT_SPECIES, exact),
        (SOURCE_GROUP, group),
        (SOURCE_GROUP_FALLBACK, fallback),
    )


def select_control(
    species: str,
    species_group: str,
    candidates: dict[str, ControlCurve],
    area_by_province: dict[str, float],
    cell_area_ha: float,
) -> ControlChoice | None:
    """Select one published control curve for a cell, or None when absent.

    The ladder prefers the tile exact-species curve, then the tile group curve
    for the same label, then the tile group curve for the species' congeneric
    group.  Within a level the province carrying the largest allocated area
    wins, with the province code as a deterministic tie-break; no curve is
    blended and no curve is built here.
    """
    for source, matches in _control_ladder(species, species_group, candidates):
        if not matches:
            continue
        province = min(
            matches, key=lambda code: (-area_by_province.get(code, 0.0), code)
        )
        control_100 = [age_value(curve.values, CONTROL_AGE) for curve in matches.values()]
        return ControlChoice(
            curve=matches[province],
            source=source,
            candidate_count=len(matches),
            candidate_ratio_100=max(control_100) / min(control_100),
            area_share=(
                area_by_province.get(province, 0.0) / cell_area_ha
                if cell_area_ha
                else 0.0
            ),
        )
    return None


def _cell_key(allocation: Allocation, grain: str) -> tuple[str, ...]:
    if grain == "tile_species":
        return (allocation.tile_id, allocation.species)
    if grain == "tile_province_species":
        return (allocation.tile_id, allocation.province, allocation.species)
    raise ReconcileError(f"unknown cell grain {grain!r}")


def _joined(values: set[str]) -> str:
    return "+".join(sorted(values))


def _factor_flag(factor: float) -> str:
    low, high = BACKBONE_TEST_RANGE
    if factor < low:
        return FLAG_BELOW
    if factor > high:
        return FLAG_ABOVE
    return FLAG_WITHIN


def _curve_for(
    record: Allocation,
    composition: dict[tuple[str, str, str], CompositionCurve],
) -> CompositionCurve:
    curve = composition.get((record.ecodistrict_id, record.province, record.species))
    if curve is None:
        raise ReconcileError(f"no composition curve for allocation {record}")
    return curve


def _build_cell(
    key: tuple[str, ...],
    grain: str,
    records: Sequence[Allocation],
    controls: dict[tuple[str, str, str], ControlCurve],
    composition: dict[tuple[str, str, str], CompositionCurve],
) -> ControlCell:
    area_ha = sum(record.allocated_area_ha for record in records)
    if area_ha <= 0.0:
        raise ReconcileError(f"cell {key} carries no positive area")

    curves = [_curve_for(record, composition) for record in records]
    tile_id = records[0].tile_id
    species = records[0].species
    composition_values = tuple(
        sum(
            record.allocated_area_ha * age_value(curve.values, age)
            for record, curve in zip(records, curves, strict=True)
        )
        / area_ha
        for age in RECONCILIATION_AGES
    )
    area_by_province: dict[str, float] = defaultdict(float)
    for record in records:
        area_by_province[record.province] += record.allocated_area_ha

    candidates = {
        province: controls[(tile_id, province, species)]
        for province in area_by_province
        if (tile_id, province, species) in controls
    }
    choice = select_control(
        species, curves[0].species_group, candidates, area_by_province, area_ha
    )

    fields: dict[str, Any] = {
        "cell_id": "|".join(key),
        "cell_grain": grain,
        "tile_id": tile_id,
        "provinces": _joined({record.province for record in records}),
        "species": species,
        "area_ha": area_ha,
        "weight_source": _joined({record.weight_source for record in records}),
        "area_basis": _joined({record.area_basis for record in records}),
        "area_confidence": _joined({record.area_confidence for record in records}),
        "composition_key_count": len(records),
        "composition_ecodistrict_count": len(
            {record.ecodistrict_id for record in records}
        ),
        "composition_fallback_key_count": sum(
            1
            for record in records
            if record.composition_selected_level != "ecodistrict"
        ),
        "composition_unreachable_key_count": sum(
            1 for record in records if record.composition_status != "built"
        ),
        "composition_values": composition_values,
    }
    if choice is None:
        return ControlCell(
            **fields,
            control_total_source=SOURCE_MISSING,
            selected_level=NO_LEVEL,
            control_total_missing=True,
            control_cell_key="",
            control_model_id="",
            control_evidence_tier="",
            control_species_kind="",
            control_status="",
            control_checks_all_pass=False,
            control_province="",
            control_area_share=0.0,
            control_candidate_count=0,
            control_candidate_ratio_100=0.0,
            control_values=None,
            control_factor=None,
            residuals=None,
            residual_rmse_50_150=None,
            factor_flag=FLAG_MISSING,
        )

    control_values = choice.curve.values
    factor = age_value(control_values, CONTROL_AGE) / age_value(
        composition_values, CONTROL_AGE
    )
    residuals = tuple(
        (
            factor * age_value(composition_values, age)
            - age_value(control_values, age)
        )
        / age_value(control_values, age)
        for age in RECONCILIATION_AGES
    )
    residual_by_age = dict(zip(RECONCILIATION_AGES, residuals, strict=True))
    off_control_residuals = [residual_by_age[age] for age in RESIDUAL_AGES]
    return ControlCell(
        **fields,
        control_total_source=choice.source,
        selected_level=TILE_LEVEL,
        control_total_missing=False,
        control_cell_key=choice.curve.cell_key,
        control_model_id=choice.curve.model_id,
        control_evidence_tier=choice.curve.evidence_tier,
        control_species_kind=choice.curve.species_kind,
        control_status=choice.curve.status,
        control_checks_all_pass=choice.curve.checks_all_pass,
        control_province=choice.curve.province,
        control_area_share=choice.area_share,
        control_candidate_count=choice.candidate_count,
        control_candidate_ratio_100=choice.candidate_ratio_100,
        control_values=control_values,
        control_factor=factor,
        residuals=residuals,
        residual_rmse_50_150=sqrt(
            sum(value**2 for value in off_control_residuals)
            / len(off_control_residuals)
        ),
        factor_flag=_factor_flag(factor),
    )


def build_cells(
    allocations: Sequence[Allocation],
    controls: dict[tuple[str, str, str], ControlCurve],
    composition: dict[tuple[str, str, str], CompositionCurve],
    grain: str,
) -> tuple[ControlCell, ...]:
    """Group allocations into control cells and reconcile each one."""
    grouped: dict[tuple[str, ...], list[Allocation]] = defaultdict(list)
    for record in allocations:
        grouped[_cell_key(record, grain)].append(record)
    return tuple(
        _build_cell(key, grain, records, controls, composition)
        for key, records in sorted(grouped.items())
    )


def reconcile(
    area_cells: Sequence[AreaCell],
    overlay_cells: Sequence[OverlayCell],
    controls: dict[tuple[str, str, str], ControlCurve],
    composition: dict[tuple[str, str, str], CompositionCurve],
    grain: str = DEFAULT_CELL_GRAIN,
) -> Reconciliation:
    """Allocate area, group control cells, and reconcile each cell."""
    if grain not in CELL_GRAINS:
        raise ReconcileError(f"unknown cell grain {grain!r}")
    allocations, unallocated = allocate(area_cells, overlay_cells, composition)
    cells = build_cells(allocations, controls, composition, grain)
    return Reconciliation(
        grain=grain,
        allocations=allocations,
        unallocated=unallocated,
        cells=cells,
    )


def distribution(values: Sequence[float]) -> dict[str, Any]:
    """Return n/min/p10/median/p90/max/mean for a sample."""
    if not values:
        return {
            "n": 0,
            "min": None,
            "p10": None,
            "median": None,
            "p90": None,
            "max": None,
            "mean": None,
        }
    array = np.asarray(values, dtype=float)
    p10, median, p90 = np.quantile(array, [0.10, 0.50, 0.90], method="linear")
    return {
        "n": int(array.size),
        "min": float(array.min()),
        "p10": float(p10),
        "median": float(median),
        "p90": float(p90),
        "max": float(array.max()),
        "mean": float(array.mean()),
    }


def factor_bands(factors: Sequence[float]) -> dict[str, int]:
    """Count factors in descriptive magnitude bands around the test range."""
    low, high = BACKBONE_TEST_RANGE
    bands = {
        "below_0.5": 0,
        "0.5_to_backbone_low": 0,
        "backbone_test_range": 0,
        "backbone_high_to_2.0": 0,
        "above_2.0": 0,
    }
    for factor in factors:
        if factor < 0.5:
            bands["below_0.5"] += 1
        elif factor < low:
            bands["0.5_to_backbone_low"] += 1
        elif factor <= high:
            bands["backbone_test_range"] += 1
        elif factor <= 2.0:
            bands["backbone_high_to_2.0"] += 1
        else:
            bands["above_2.0"] += 1
    return bands
