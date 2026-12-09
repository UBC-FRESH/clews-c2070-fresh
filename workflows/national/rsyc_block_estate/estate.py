"""National WS4 estate volumes on the block frame (diagnostic only).

Volume at a cell's own age is ``area_ha x control_factor x composed(age)``,
area-weighted across the SCANFI species shares the cell carries, where
``composed(a) = tile_front_control(a) * raw_ecodistrict(a) / raw_tile_control(a)``.
A cell with no ecodistrict takes the tile control curve as its composition and
therefore carries a factor of exactly one.

Nothing here is a supply estimate: no AAC, no annualization, no THLB, and no
operability filter is applied.  Every row is labelled ``model_estimate``,
``sensitivity_only``, ``national_claim = false`` and ``policy_grade = false``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .contributions import (
    COMPOSITION_SOURCE_ECODISTRICT,
    COMPOSITION_SOURCE_HIERARCHY_FALLBACK,
    COMPOSITION_SOURCE_TILE_FALLBACK,
    COMPOSITION_SOURCE_TILE_GROUP,
    ContributionSet,
)
from .inputs import (
    FIRST_AGE,
    OPERATIONAL_MAX_AGE,
    BlockFrameBlocks,
    BlockFrameCells,
    CurveSet,
)
from .reconcile import (
    AREA_BASIS,
    COMPOSITION_SOURCE_NONE,
    SOURCE_MISSING,
    Reconciliation,
    composite_key,
)

BENCHMARK_STATUS = "not_benchmarked"
VOLUME_BASIS = "standing_stock_at_cell_age_diagnostic"
VOLUME_BASIS_PARTIAL = "standing_stock_at_cell_age_partial_published_area"
COMPOSITION_SOURCE_MIXED = "mixed"

AGGREGATE_LEVELS: tuple[str, ...] = ("national", "province", "ecodistrict", "tile")
UNASSIGNED_ECODISTRICT_LABEL = "UNASSIGNED"
CELL_GROUP = "cell"
BLOCK_GROUP = "block"

MODEL_ESTIMATE = True
SENSITIVITY_ONLY = True
NATIONAL_CLAIM = False
POLICY_GRADE = False
SUPPLY_TOTAL_PUBLISHED = False


class EstateError(ValueError):
    """Raised when the diagnostic estate cannot be built as specified."""


class DominantTracker:
    """Track the largest-area curve and control cell of every group."""

    def __init__(self, n_groups: int) -> None:
        self.best_area = np.full(n_groups, -1.0, dtype=np.float64)
        self.best_curve = np.full(n_groups, -1, dtype=np.int32)
        self.best_control = np.full(n_groups, -1, dtype=np.int32)

    def update(
        self,
        group: np.ndarray,
        area: np.ndarray,
        curve_row: np.ndarray,
        control_cell: np.ndarray,
    ) -> None:
        """Record the largest-area curve and control cell of every group."""
        np.maximum.at(self.best_area, group, area)
        winners = area >= self.best_area[group]
        self.best_curve[group[winners]] = curve_row[winners]
        self.best_control[group[winners]] = control_cell[winners]


@dataclass(frozen=True)
class GroupSpec:
    """One grouping of the cell table with its human-readable labels."""

    name: str
    codes: np.ndarray
    labels: tuple[str, ...]
    n_groups: int


@dataclass(frozen=True)
class EstateVolumes:
    """Per-cell diagnostic volumes, per-group dominants, and qualifying flags."""

    volume_m3: np.ndarray
    published_area_ha: np.ndarray
    missing_control_area_ha: np.ndarray
    uncovered_area_ha: np.ndarray
    composition_area_ha: np.ndarray
    fallback_area_ha: np.ndarray
    ecodistrict_area_ha: np.ndarray
    tile_group_area_ha: np.ndarray
    hierarchy_area_ha: np.ndarray
    factor_area_sum: np.ndarray
    factor_min: np.ndarray
    factor_max: np.ndarray
    age_evaluated: np.ndarray
    age_above_operational_range: np.ndarray
    pattern_floor_applied: np.ndarray
    block_index: np.ndarray
    block_control_cell_count: np.ndarray
    block_composition_key_count: np.ndarray
    dominants: dict[str, DominantTracker]


def block_index_of(cells: BlockFrameCells, blocks: BlockFrameBlocks) -> np.ndarray:
    """Return the dense block row of every cell, aligned to the block table."""
    order = np.argsort(blocks.block_id, kind="stable")
    sorted_ids = blocks.block_id[order]
    position = np.searchsorted(sorted_ids, cells.block_id)
    if position.max() >= sorted_ids.size:
        raise EstateError("a cell references a block_id absent from the block table")
    if not np.array_equal(sorted_ids[position], cells.block_id):
        raise EstateError("cell block_id values do not align with the block table")
    return order[position].astype(np.int32)


def group_specs(
    cells: BlockFrameCells, blocks: BlockFrameBlocks
) -> dict[str, GroupSpec]:
    """Return every grouping the estate reports on, keyed by name."""
    specs = {level: _aggregate_spec(cells, level) for level in AGGREGATE_LEVELS}
    specs[CELL_GROUP] = GroupSpec(
        CELL_GROUP,
        np.arange(cells.n_cells, dtype=np.int32),
        ("",),
        cells.n_cells,
    )
    specs[BLOCK_GROUP] = GroupSpec(
        BLOCK_GROUP,
        block_index_of(cells, blocks),
        tuple(str(int(value)) for value in blocks.block_id),
        blocks.n_blocks,
    )
    return specs


def build_estate_volumes(
    contribution_set: ContributionSet,
    cells: BlockFrameCells,
    blocks: BlockFrameBlocks,
    composition: CurveSet,
    control: CurveSet,
    reconciliation: Reconciliation,
) -> EstateVolumes:
    """Evaluate every contribution at its cell age and accumulate per group."""
    control_offset = len(composition)
    age_evaluated = np.minimum(cells.age, OPERATIONAL_MAX_AGE)
    age_above = cells.age > OPERATIONAL_MAX_AGE
    age_index = (age_evaluated - FIRST_AGE).astype(np.int32)

    specs = group_specs(cells, blocks)
    block_index = specs[BLOCK_GROUP].codes
    dominants = {
        name: DominantTracker(spec.n_groups) for name, spec in specs.items()
    }
    n_cells = cells.n_cells
    volume = np.zeros(n_cells, dtype=np.float64)
    published_area = np.zeros(n_cells, dtype=np.float64)
    missing_area = np.zeros(n_cells, dtype=np.float64)
    composition_area = np.zeros(n_cells, dtype=np.float64)
    fallback_area = np.zeros(n_cells, dtype=np.float64)
    ecodistrict_area = np.zeros(n_cells, dtype=np.float64)
    tile_group_area = np.zeros(n_cells, dtype=np.float64)
    hierarchy_area = np.zeros(n_cells, dtype=np.float64)
    factor_area_sum = np.zeros(n_cells, dtype=np.float64)
    factor_min = np.full(n_cells, np.inf, dtype=np.float64)
    factor_max = np.full(n_cells, -np.inf, dtype=np.float64)
    pattern_floor = np.zeros(n_cells, dtype=bool)

    n_control_cells = len(reconciliation.cells)
    n_curves = control_offset + len(control)
    control_pair_parts: list[np.ndarray] = []
    curve_pair_parts: list[np.ndarray] = []

    for contribution in contribution_set.contributions:
        cell = contribution.cell_index
        area = contribution.area_ha
        key = composite_key(
            contribution, cells, reconciliation.grain, contribution_set.n_species
        )
        control_cell = reconciliation.lookup[key]
        factor = reconciliation.factor_of_cell[control_cell]
        has_control = np.isfinite(factor)
        source = contribution.composition_source
        is_fallback = source == COMPOSITION_SOURCE_TILE_FALLBACK
        if is_fallback:
            curve_row = np.where(
                has_control,
                control_offset + reconciliation.control_curve_of_cell[control_cell],
                -1,
            )
            applied_factor = np.ones(area.size, dtype=np.float64)
            fallback_area += np.bincount(cell, weights=area, minlength=n_cells)
        else:
            curve_row = contribution.curve_index
            applied_factor = factor
            composition_area += np.bincount(cell, weights=area, minlength=n_cells)
            if source == COMPOSITION_SOURCE_TILE_GROUP:
                tile_group_area += np.bincount(cell, weights=area, minlength=n_cells)
            elif source == COMPOSITION_SOURCE_HIERARCHY_FALLBACK:
                hierarchy_area += np.bincount(cell, weights=area, minlength=n_cells)
            else:
                ecodistrict_area += np.bincount(cell, weights=area, minlength=n_cells)

        controlled = has_control & (curve_row >= 0)
        missing = ~controlled
        if np.any(missing):
            missing_area += np.bincount(
                cell[missing], weights=area[missing], minlength=n_cells
            )
        if not np.any(controlled):
            continue

        cell_controlled = cell[controlled]
        area_controlled = area[controlled]
        row_controlled = curve_row[controlled]
        factor_controlled = applied_factor[controlled]
        control_controlled = control_cell[controlled]
        ages_controlled = age_index[cell_controlled]
        if is_fallback:
            value = control.values[row_controlled - control_offset, ages_controlled]
        else:
            value = composition.values[row_controlled, ages_controlled] * (
                reconciliation.composition_scale_of_cell[
                    control_controlled, ages_controlled
                ]
            )
        volume += np.bincount(
            cell_controlled,
            weights=area_controlled * factor_controlled * value,
            minlength=n_cells,
        )
        published_area += np.bincount(
            cell_controlled, weights=area_controlled, minlength=n_cells
        )
        factor_area_sum += np.bincount(
            cell_controlled,
            weights=area_controlled * factor_controlled,
            minlength=n_cells,
        )
        np.fmin.at(factor_min, cell_controlled, factor_controlled)
        np.fmax.at(factor_max, cell_controlled, factor_controlled)
        np.logical_or.at(
            pattern_floor,
            cell_controlled,
            reconciliation.pattern_floor_applied_of_cell[control_controlled],
        )
        for name, spec in specs.items():
            dominants[name].update(
                spec.codes[cell_controlled],
                area_controlled,
                row_controlled,
                control_controlled,
            )
        control_pair_parts.append(
            block_index[cell_controlled].astype(np.int64) * n_control_cells
            + control_controlled
        )
        curve_pair_parts.append(
            block_index[cell_controlled].astype(np.int64) * n_curves + row_controlled
        )

    return EstateVolumes(
        volume_m3=volume,
        published_area_ha=published_area,
        missing_control_area_ha=missing_area,
        uncovered_area_ha=contribution_set.uncovered_area_ha,
        composition_area_ha=composition_area,
        fallback_area_ha=fallback_area,
        ecodistrict_area_ha=ecodistrict_area,
        tile_group_area_ha=tile_group_area,
        hierarchy_area_ha=hierarchy_area,
        factor_area_sum=factor_area_sum,
        factor_min=np.where(np.isfinite(factor_min), factor_min, np.nan),
        factor_max=np.where(np.isfinite(factor_max), factor_max, np.nan),
        age_evaluated=age_evaluated,
        age_above_operational_range=age_above,
        pattern_floor_applied=pattern_floor,
        block_index=block_index,
        block_control_cell_count=_distinct_per_group(
            control_pair_parts, n_control_cells, blocks.n_blocks
        ),
        block_composition_key_count=_distinct_per_group(
            curve_pair_parts, n_curves, blocks.n_blocks
        ),
        dominants=dominants,
    )


def _distinct_per_group(
    parts: list[np.ndarray], width: int, n_groups: int
) -> np.ndarray:
    """Count distinct values per group from concatenated (group, value) pairs."""
    if not parts:
        return np.zeros(n_groups, dtype=np.int32)
    pairs = np.unique(np.concatenate(parts))
    group_of_pair = (pairs // width).astype(np.int64)
    return np.bincount(group_of_pair, minlength=n_groups).astype(np.int32)


def _curve_attributes(
    curve_row: int, composition: CurveSet, control: CurveSet
) -> tuple[str, str, str]:
    """Return (evidence tier, selected level, model id) for one curve row."""
    if curve_row < 0:
        return ("", "", "")
    if curve_row < len(composition):
        return (
            composition.evidence_tier[curve_row],
            composition.selected_level[curve_row],
            composition.model_id[curve_row],
        )
    position = curve_row - len(composition)
    return (
        control.evidence_tier[position],
        control.selected_level[position],
        control.model_id[position],
    )


def _control_attributes(
    control_cell: int, reconciliation: Reconciliation
) -> tuple[str, str, str]:
    """Return (control total source, evidence tier, model id) for one cell."""
    if control_cell < 0:
        return (SOURCE_MISSING, "", "")
    record = reconciliation.cells[control_cell]
    return (
        record.control_total_source,
        record.control_evidence_tier,
        record.control_model_id,
    )


def _composition_source(
    ecodistrict_area: float,
    tile_group_area: float,
    hierarchy_area: float,
    fallback_area: float,
) -> str:
    """Return the composition source label of one aggregated unit."""
    present = [
        label
        for label, area in (
            (COMPOSITION_SOURCE_ECODISTRICT, ecodistrict_area),
            (COMPOSITION_SOURCE_TILE_GROUP, tile_group_area),
            (COMPOSITION_SOURCE_HIERARCHY_FALLBACK, hierarchy_area),
            (COMPOSITION_SOURCE_TILE_FALLBACK, fallback_area),
        )
        if area > 0.0
    ]
    if not present:
        return COMPOSITION_SOURCE_NONE
    if len(present) > 1:
        return COMPOSITION_SOURCE_MIXED
    return present[0]


def build_block_frame(
    cells: BlockFrameCells,
    blocks: BlockFrameBlocks,
    volumes: EstateVolumes,
    composition: CurveSet,
    control: CurveSet,
    reconciliation: Reconciliation,
) -> pd.DataFrame:
    """Aggregate cell volumes and flags to the block grain."""
    n_blocks = blocks.n_blocks
    block_index = volumes.block_index
    volume = np.bincount(block_index, weights=volumes.volume_m3, minlength=n_blocks)
    published_area = np.bincount(
        block_index, weights=volumes.published_area_ha, minlength=n_blocks
    )
    missing_area = np.bincount(
        block_index, weights=volumes.missing_control_area_ha, minlength=n_blocks
    )
    uncovered_area = np.bincount(
        block_index, weights=volumes.uncovered_area_ha, minlength=n_blocks
    )
    no_control_area = missing_area + uncovered_area
    composition_area = np.bincount(
        block_index, weights=volumes.composition_area_ha, minlength=n_blocks
    )
    fallback_area = np.bincount(
        block_index, weights=volumes.fallback_area_ha, minlength=n_blocks
    )
    ecodistrict_area = np.bincount(
        block_index, weights=volumes.ecodistrict_area_ha, minlength=n_blocks
    )
    tile_group_area = np.bincount(
        block_index, weights=volumes.tile_group_area_ha, minlength=n_blocks
    )
    hierarchy_area = np.bincount(
        block_index, weights=volumes.hierarchy_area_ha, minlength=n_blocks
    )
    factor_area_sum = np.bincount(
        block_index, weights=volumes.factor_area_sum, minlength=n_blocks
    )
    factor_min = np.full(n_blocks, np.inf)
    factor_max = np.full(n_blocks, -np.inf)
    np.fmin.at(factor_min, block_index, volumes.factor_min)
    np.fmax.at(factor_max, block_index, volumes.factor_max)
    above_range_area = np.bincount(
        block_index,
        weights=volumes.age_above_operational_range * cells.area_ha,
        minlength=n_blocks,
    )
    pattern_floor = np.zeros(n_blocks, dtype=bool)
    np.logical_or.at(pattern_floor, block_index, volumes.pattern_floor_applied)
    age_evaluated = np.bincount(
        block_index,
        weights=volumes.age_evaluated * cells.area_ha,
        minlength=n_blocks,
    ) / np.maximum(blocks.area_ha, 1e-12)

    dominant = volumes.dominants[BLOCK_GROUP]
    curve_attributes = [
        _curve_attributes(int(row), composition, control)
        for row in dominant.best_curve
    ]
    control_attributes = [
        _control_attributes(int(row), reconciliation)
        for row in dominant.best_control
    ]
    row_emitted = no_control_area <= 0.0
    factor = np.where(
        published_area > 0.0,
        factor_area_sum / np.maximum(published_area, 1e-12),
        np.nan,
    )
    return pd.DataFrame(
        {
            "block_id": blocks.block_id,
            "tile_id": [blocks.tiles[code] for code in blocks.tile_codes],
            "province": [blocks.provinces[code] for code in blocks.province_codes],
            "ecodistrict_id": blocks.ecodistrict_id,
            "ecodistrict_area_share": blocks.ecodistrict_area_share,
            "ecodistrict_mixed": blocks.ecodistrict_mixed,
            "landcover_group": [
                blocks.landcover_groups[code] for code in blocks.landcover_group_codes
            ],
            "age": blocks.age,
            "age_class": blocks.age_class,
            "age_evaluated": age_evaluated,
            "age_above_operational_range": above_range_area > 0.0,
            "area_ha": blocks.area_ha,
            "cell_count": blocks.cell_count,
            "forest_pixels": blocks.forest_pixels,
            "published_area_ha": published_area,
            "missing_control_area_ha": missing_area,
            "uncovered_area_ha": uncovered_area,
            "composition_area_ha": composition_area,
            "tile_fallback_area_ha": fallback_area,
            "ecodistrict_composition_area_ha": ecodistrict_area,
            "tile_group_substitution_area_ha": tile_group_area,
            "hierarchy_fallback_area_ha": hierarchy_area,
            "diagnostic_volume_m3": np.where(row_emitted, volume, np.nan),
            "volume_m3_per_ha": np.where(
                row_emitted & (blocks.area_ha > 0.0),
                volume / np.maximum(blocks.area_ha, 1e-12),
                np.nan,
            ),
            "row_emitted": row_emitted,
            "volume_basis": np.where(row_emitted, VOLUME_BASIS, VOLUME_BASIS_PARTIAL),
            "control_total_missing": no_control_area > 0.0,
            "control_cell_count": volumes.block_control_cell_count,
            "composition_key_count": volumes.block_composition_key_count,
            "pattern_floor_applied": pattern_floor,
            "control_factor": factor,
            "control_factor_min": np.where(np.isfinite(factor_min), factor_min, np.nan),
            "control_factor_max": np.where(np.isfinite(factor_max), factor_max, np.nan),
            "composition_source": [
                _composition_source(
                    float(ecodistrict_area[position]),
                    float(tile_group_area[position]),
                    float(hierarchy_area[position]),
                    float(fallback_area[position]),
                )
                for position in range(n_blocks)
            ],
            "curve_evidence_tier": [item[0] for item in curve_attributes],
            "selected_level": [item[1] for item in curve_attributes],
            "selected_model_id": [item[2] for item in curve_attributes],
            "control_total_source": [item[0] for item in control_attributes],
            "control_evidence_tier": [item[1] for item in control_attributes],
            "control_model_id": [item[2] for item in control_attributes],
            "weight_source": [
                blocks.weight_sources[code] for code in blocks.weight_source_codes
            ],
            "weight_fallback": blocks.weight_fallback,
            "area_basis": AREA_BASIS,
            "benchmark_status": BENCHMARK_STATUS,
            "model_estimate": MODEL_ESTIMATE,
            "sensitivity_only": SENSITIVITY_ONLY,
            "national_claim": NATIONAL_CLAIM,
            "policy_grade": POLICY_GRADE,
            "supply_total_published": SUPPLY_TOTAL_PUBLISHED,
        }
    )


def _group_weight_source(cells: BlockFrameCells, seen: np.ndarray) -> str:
    """Return the weight sources of one group's own cells, joined and sorted."""
    return "+".join(
        sorted(cells.weight_sources[code] for code in np.flatnonzero(seen))
    )


def build_summary_frame(
    cells: BlockFrameCells,
    volumes: EstateVolumes,
    composition: CurveSet,
    control: CurveSet,
    reconciliation: Reconciliation,
) -> pd.DataFrame:
    """Aggregate cell volumes and flags to national, province, ecodistrict, tile."""
    rows: list[dict[str, Any]] = []
    for level in AGGREGATE_LEVELS:
        spec = _aggregate_spec(cells, level)
        n_groups = spec.n_groups
        dominant = volumes.dominants[level]
        volume = np.bincount(
            spec.codes, weights=volumes.volume_m3, minlength=n_groups
        )
        published_area = np.bincount(
            spec.codes, weights=volumes.published_area_ha, minlength=n_groups
        )
        missing_area = np.bincount(
            spec.codes, weights=volumes.missing_control_area_ha, minlength=n_groups
        )
        uncovered_area = np.bincount(
            spec.codes, weights=volumes.uncovered_area_ha, minlength=n_groups
        )
        no_control_area = missing_area + uncovered_area
        composition_area = np.bincount(
            spec.codes, weights=volumes.composition_area_ha, minlength=n_groups
        )
        fallback_area = np.bincount(
            spec.codes, weights=volumes.fallback_area_ha, minlength=n_groups
        )
        ecodistrict_area = np.bincount(
            spec.codes, weights=volumes.ecodistrict_area_ha, minlength=n_groups
        )
        tile_group_area = np.bincount(
            spec.codes, weights=volumes.tile_group_area_ha, minlength=n_groups
        )
        hierarchy_area = np.bincount(
            spec.codes, weights=volumes.hierarchy_area_ha, minlength=n_groups
        )
        factor_area_sum = np.bincount(
            spec.codes, weights=volumes.factor_area_sum, minlength=n_groups
        )
        area = np.bincount(spec.codes, weights=cells.area_ha, minlength=n_groups)
        cell_count = np.bincount(spec.codes, minlength=n_groups)
        above_range_area = np.bincount(
            spec.codes,
            weights=volumes.age_above_operational_range * cells.area_ha,
            minlength=n_groups,
        )
        weight_seen = np.zeros((n_groups, len(cells.weight_sources)), dtype=bool)
        np.logical_or.at(weight_seen, (spec.codes, cells.weight_source_codes), True)
        for group in range(n_groups):
            if area[group] <= 0.0:
                continue
            curve_attributes = _curve_attributes(
                int(dominant.best_curve[group]), composition, control
            )
            control_attributes = _control_attributes(
                int(dominant.best_control[group]), reconciliation
            )
            missing = float(no_control_area[group])
            row_emitted = missing <= 0.0
            suppress = not row_emitted and level == "tile"
            rows.append(
                {
                    "level": level,
                    "unit_id": spec.labels[group],
                    "area_ha": float(area[group]),
                    "cell_count": int(cell_count[group]),
                    "published_area_ha": float(published_area[group]),
                    "missing_control_area_ha": float(missing_area[group]),
                    "uncovered_area_ha": float(uncovered_area[group]),
                    "composition_area_ha": float(composition_area[group]),
                    "tile_fallback_area_ha": float(fallback_area[group]),
                    "ecodistrict_composition_area_ha": float(
                        ecodistrict_area[group]
                    ),
                    "tile_group_substitution_area_ha": float(tile_group_area[group]),
                    "hierarchy_fallback_area_ha": float(hierarchy_area[group]),
                    "age_above_operational_range_area_ha": float(
                        above_range_area[group]
                    ),
                    "diagnostic_volume_m3": (
                        None if suppress else float(volume[group])
                    ),
                    "volume_m3_per_ha": (
                        None
                        if suppress or area[group] <= 0.0
                        else float(volume[group] / area[group])
                    ),
                    "row_emitted": row_emitted,
                    "volume_basis": (
                        VOLUME_BASIS if row_emitted else VOLUME_BASIS_PARTIAL
                    ),
                    "control_total_missing": missing > 0.0,
                    "control_factor": (
                        float(factor_area_sum[group] / published_area[group])
                        if published_area[group] > 0.0
                        else None
                    ),
                    "curve_evidence_tier": curve_attributes[0],
                    "selected_level": curve_attributes[1],
                    "selected_model_id": curve_attributes[2],
                    "composition_source": _composition_source(
                        float(ecodistrict_area[group]),
                        float(tile_group_area[group]),
                        float(hierarchy_area[group]),
                        float(fallback_area[group]),
                    ),
                    "control_total_source": control_attributes[0],
                    "control_evidence_tier": control_attributes[1],
                    "control_model_id": control_attributes[2],
                    "weight_source": _group_weight_source(
                        cells, weight_seen[group]
                    ),
                    "area_basis": AREA_BASIS,
                    "benchmark_status": BENCHMARK_STATUS,
                    "model_estimate": MODEL_ESTIMATE,
                    "sensitivity_only": SENSITIVITY_ONLY,
                    "national_claim": NATIONAL_CLAIM,
                    "policy_grade": POLICY_GRADE,
                    "supply_total_published": SUPPLY_TOTAL_PUBLISHED,
                }
            )
    return pd.DataFrame(rows)


def _aggregate_spec(cells: BlockFrameCells, level: str) -> GroupSpec:
    """Return the cell grouping for one aggregate level."""
    if level == "national":
        return GroupSpec(
            level, np.zeros(cells.n_cells, dtype=np.int32), ("national",), 1
        )
    if level == "province":
        return GroupSpec(
            level,
            cells.province_codes.astype(np.int32),
            cells.provinces,
            len(cells.provinces),
        )
    if level == "tile":
        return GroupSpec(
            level, cells.tile_codes.astype(np.int32), cells.tiles, len(cells.tiles)
        )
    if level == "ecodistrict":
        unique, inverse = np.unique(cells.ecodistrict_id, return_inverse=True)
        labels = tuple(
            UNASSIGNED_ECODISTRICT_LABEL if value == 0 else str(int(value))
            for value in unique
        )
        return GroupSpec(level, inverse.astype(np.int32), labels, unique.size)
    raise EstateError(f"unknown aggregate level {level!r}")
