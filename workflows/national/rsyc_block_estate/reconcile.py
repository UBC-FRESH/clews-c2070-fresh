"""Tile control reconciliation on the national block frame (backbone 2.3).

The published tile front end is the absolute control total; the ecodistrict
composition is the relative pattern.  One scalar per control cell matches the
area-weighted composition total to the control at age 100.  The scalar is
recorded, never tuned, and a cell with no control publishes no tile total.

The composition is **composed on raw curves**, so the front end applies to the
control only::

    pattern_d(a)  = raw_ecodistrict_d(a) / raw_tile_control(a)
    composed_d(a) = tile_front_control(a) * pattern_d(a)

``raw_tile_control`` is the raw curve of the same model the reconciliation
selects as the control, so the factor becomes the backbone's validated
tile-vs-ecodistrict level relation and the residual at age ``a`` becomes the age
trajectory of the area-weighted relative pattern.

Area weights come from the block frame's own SCANFI species shares, so no
ecodistrict-to-tile overlay allocation is involved.  A block-frame cell with no
ecodistrict takes the tile control curve as its composition, carries
``composition_source = tile_fallback``, and is never nearest-filled.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Any

import numpy as np

from .contributions import (
    COMPOSITION_SOURCE_ECODISTRICT,
    COMPOSITION_SOURCE_HIERARCHY_FALLBACK,
    COMPOSITION_SOURCE_TILE_FALLBACK,
    COMPOSITION_SOURCE_TILE_GROUP,
    Contribution,
    ContributionSet,
)
from .inputs import (
    CONTROL_AGE,
    CURVE_LENGTH,
    FIRST_AGE,
    RECONCILIATION_AGES,
    BlockFrameCells,
    CurveSet,
)
from .species import MODEL_GROUP_BY_LABEL, SpeciesPlan, group_label
from .tile_group import is_tile_group_key

CELL_GRAINS: tuple[str, ...] = ("tile_species", "tile_province_species")
DEFAULT_CELL_GRAIN = "tile_species"

# Backbone 3.4 control-total scalar range from the 2026-11-18 tile
# disaggregation test.  It is a reporting reference, never a clip.
BACKBONE_TEST_RANGE: tuple[float, float] = (0.68, 1.23)
BACKBONE_TEST_P10 = 0.84
BACKBONE_TEST_MEDIAN = 1.00
BACKBONE_TEST_P90 = 1.08

# Documented floor for the raw control denominator of the composition pattern.
# It is applied only at an age where the raw control curve is not positive, so
# that no pattern is ever non-finite; the cell is flagged
# ``pattern_floor_applied`` and the floor never tunes or clips a factor.
PATTERN_DENOMINATOR_FLOOR_M3HA = 1e-6

SOURCE_EXACT_SPECIES = "tile_front_end_exact_species"
SOURCE_GROUP = "tile_front_end_group"
SOURCE_GROUP_FALLBACK = "tile_front_end_group_fallback"
SOURCE_GROUP_SUBSTITUTION = "tile_front_end_group_label_substitution"
SOURCE_MISSING = "control_total_missing"

TILE_LEVEL = "tile"
NO_LEVEL = "none"

FLAG_WITHIN = "within_backbone_test_range"
FLAG_BELOW = "below_backbone_test_range"
FLAG_ABOVE = "above_backbone_test_range"
FLAG_MISSING = "control_total_missing"
FLAG_NO_COMPOSITION = "no_ecodistrict_composition_area"

COMPOSITION_SOURCE_MIXED = "mixed"
COMPOSITION_SOURCE_NONE = "none"

AREA_BASIS = "block_frame_species_area"
SPECIES_KIND_SPECIES = "species"
SPECIES_KIND_GROUP = "group"

RESIDUAL_AGES: tuple[int, ...] = tuple(
    age for age in RECONCILIATION_AGES if age != CONTROL_AGE
)


class ReconcileError(ValueError):
    """Raised when the reconciliation cannot be completed as specified."""


@dataclass(frozen=True)
class ControlChoice:
    """The published control curve selected for one control cell."""

    curve_index: int
    source: str
    candidate_count: int
    candidate_ratio_100: float
    area_share: float
    province: str


@dataclass(frozen=True)
class ControlCell:
    """One reconciled control cell with its scalar and age-wise residuals."""

    cell_id: str
    cell_grain: str
    tile_id: str
    provinces: str
    species: str
    area_ha: float
    composition_area_ha: float
    tile_fallback_area_ha: float
    weight_source: str
    composition_weight_source: str
    area_basis: str
    composition_source: str
    composition_key_count: int
    composition_ecodistrict_count: int
    composition_fallback_key_count: int
    composition_unreachable_key_count: int
    composition_tile_group_source_count: int
    composition_tile_group_area_ha: float
    composition_hierarchy_fallback_area_ha: float
    composition_level_mix: str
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
    control_curve_index: int
    control_values: tuple[float, ...] | None
    composed_values: tuple[float, ...] | None
    pattern_floor_applied: bool
    control_factor: float | None
    residuals: tuple[float, ...] | None
    absolute_residuals: tuple[float, ...] | None
    residual_rmse_50_150: float | None
    factor_flag: str

    @property
    def carries_composition(self) -> bool:
        """Return whether any of this cell's area enters the composition pattern."""
        return self.composition_area_ha > 0.0


@dataclass(frozen=True)
class Reconciliation:
    """A complete reconciliation at one cell grain."""

    grain: str
    cells: tuple[ControlCell, ...]
    cell_keys: tuple[tuple[str, ...], ...]
    lookup: np.ndarray
    factor_of_cell: np.ndarray
    control_curve_of_cell: np.ndarray
    composition_scale_of_cell: np.ndarray
    pattern_floor_applied_of_cell: np.ndarray
    composition_source_code_of_cell: np.ndarray
    composition_source_vocabulary: tuple[str, ...]


def composite_key(
    contribution: Contribution,
    cells: BlockFrameCells,
    grain: str,
    n_species: int,
) -> np.ndarray:
    """Return the per-cell composite control-cell key for one contribution."""
    tile = cells.tile_codes[contribution.cell_index].astype(np.int64)
    species = contribution.species_code.astype(np.int64)
    if grain == "tile_species":
        return tile * n_species + species
    if grain == "tile_province_species":
        province = cells.province_codes[contribution.cell_index].astype(np.int64)
        return (tile * len(cells.provinces) + province) * n_species + species
    raise ReconcileError(f"unknown cell grain {grain!r}")


def _decode_key(
    key: int, grain: str, n_species: int, n_provinces: int
) -> tuple[str, ...]:
    species = key % n_species
    remainder = key // n_species
    if grain == "tile_species":
        return (str(remainder), str(species))
    return (str(remainder // n_provinces), str(remainder % n_provinces), str(species))


def _published_by_province(
    control: CurveSet, tile_id: str, label: str, provinces: Sequence[str]
) -> dict[str, int]:
    """Return the tile front-end curve published for one label per province."""
    published: dict[str, int] = {}
    for province in provinces:
        index = control.lookup.get((tile_id, province, label))
        if index is not None:
            published[province] = index
    return published


def _published_group_model(
    control: CurveSet, tile_id: str, model_group: str, provinces: Sequence[str]
) -> dict[str, int]:
    """Return the tile group model published under any species label.

    The tile front end publishes the tile ``coniferous`` and ``broadleaf``
    models under species labels, so a tile that never names the group label
    still carries the group curve.  Every label of one tile and province must
    resolve to the same group model, or the substitution would be ambiguous.
    """
    published: dict[str, int] = {}
    for province in provinces:
        models = {
            control.model_id[index]
            for (tile, prov, _species), index in control.lookup.items()
            if tile == tile_id
            and prov == province
            and control.model_group[index] == model_group
        }
        if len(models) > 1:
            raise ReconcileError(
                f"tile {tile_id} {province} publishes {len(models)} distinct "
                f"{model_group!r} models {sorted(models)}"
            )
        if not models:
            continue
        for (tile, prov, _species), index in control.lookup.items():
            if (
                tile == tile_id
                and prov == province
                and control.model_group[index] == model_group
            ):
                published[province] = index
                break
    return published


def _control_ladder(
    tile_id: str,
    species: str,
    species_group: str,
    provinces: Sequence[str],
    control: CurveSet,
) -> tuple[tuple[str, dict[str, int]], ...]:
    """Return the backbone 2.2 pass-1 control ladder for one cell.

    The exact-species label wins, then the group label published under the same
    species name, then the group label of the species' own group, and finally
    the tile group model published under another species label.
    """
    published = _published_by_province(control, tile_id, species, provinces)
    exact = {
        province: index
        for province, index in published.items()
        if control.species_kind[index] == SPECIES_KIND_SPECIES
    }
    group = {
        province: index
        for province, index in published.items()
        if control.species_kind[index] == SPECIES_KIND_GROUP
    }
    fallback_label = group_label(species_group)
    fallback = _published_by_province(control, tile_id, fallback_label, provinces)
    substitution = _published_group_model(
        control, tile_id, MODEL_GROUP_BY_LABEL[fallback_label], provinces
    )
    return (
        (SOURCE_EXACT_SPECIES, exact),
        (SOURCE_GROUP, group),
        (SOURCE_GROUP_FALLBACK, fallback),
        (SOURCE_GROUP_SUBSTITUTION, substitution),
    )


def select_control(
    tile_id: str,
    species: str,
    species_group: str,
    area_by_province: Mapping[str, float],
    cell_area_ha: float,
    control: CurveSet,
) -> ControlChoice | None:
    """Select one published control curve for a cell, or None when absent.

    Within a level the province carrying the largest area wins, with the
    province code as a deterministic tie-break; no curve is blended and no
    curve is built here.
    """
    provinces = sorted(area_by_province)
    for source, matches in _control_ladder(
        tile_id, species, species_group, provinces, control
    ):
        if not matches:
            continue
        province = min(
            matches, key=lambda code: (-area_by_province.get(code, 0.0), code)
        )
        control_100 = [
            float(control.values[index, CONTROL_AGE - FIRST_AGE])
            for index in matches.values()
        ]
        return ControlChoice(
            curve_index=matches[province],
            source=source,
            candidate_count=len(matches),
            candidate_ratio_100=max(control_100) / min(control_100),
            area_share=(
                area_by_province.get(province, 0.0) / cell_area_ha
                if cell_area_ha
                else 0.0
            ),
            province=province,
        )
    return None


def _joined(values: set[str]) -> str:
    return "+".join(sorted(values))


def _factor_flag(factor: float | None) -> str:
    if factor is None:
        return FLAG_MISSING
    low, high = BACKBONE_TEST_RANGE
    if factor < low:
        return FLAG_BELOW
    if factor > high:
        return FLAG_ABOVE
    return FLAG_WITHIN


@dataclass(frozen=True)
class _CellAccumulator:
    """Area and composition totals accumulated for every control cell."""

    n_cells: int
    area_ha: np.ndarray
    composition_area_ha: np.ndarray
    fallback_area_ha: np.ndarray
    ecodistrict_area_ha: np.ndarray
    tile_group_area_ha: np.ndarray
    hierarchy_area_ha: np.ndarray
    raw_composition_sum: np.ndarray  # (n_cells, n_reconciliation_ages)
    area_by_province: np.ndarray  # (n_cells, n_provinces)
    key_seen: np.ndarray  # (n_cells, n_composition_curves) bool
    tile_group_seen: np.ndarray  # (n_cells, n_composition_curves) bool
    weight_source_seen: np.ndarray
    composition_weight_source_seen: np.ndarray
    level_area: np.ndarray  # (n_cells, n_levels)


def _accumulate(
    contribution_set: ContributionSet,
    cells: BlockFrameCells,
    plan: SpeciesPlan,
    composition: CurveSet,
    lookup: np.ndarray,
    n_cells: int,
    grain: str,
) -> _CellAccumulator:
    """Accumulate every contribution into per-control-cell totals."""
    n_species = contribution_set.n_species
    n_provinces = len(cells.provinces)
    levels = tuple(sorted(set(composition.selected_level)))
    level_code = np.asarray(
        [levels.index(level) for level in composition.selected_level], dtype=np.int32
    )
    weight_vocabulary = cells.weight_sources
    composition_weight_vocabulary = tuple(
        sorted(
            set(plan.unit_weight_source.values())
            | {COMPOSITION_SOURCE_TILE_FALLBACK, COMPOSITION_SOURCE_TILE_GROUP}
        )
    )
    composition_weight_code_of = {
        label: position
        for position, label in enumerate(composition_weight_vocabulary)
    }

    area_ha = np.zeros(n_cells, dtype=np.float64)
    composition_area_ha = np.zeros(n_cells, dtype=np.float64)
    fallback_area_ha = np.zeros(n_cells, dtype=np.float64)
    ecodistrict_area_ha = np.zeros(n_cells, dtype=np.float64)
    tile_group_area_ha = np.zeros(n_cells, dtype=np.float64)
    hierarchy_area_ha = np.zeros(n_cells, dtype=np.float64)
    raw_composition_sum = np.zeros(
        (n_cells, len(RECONCILIATION_AGES)), dtype=np.float64
    )
    area_by_province = np.zeros((n_cells, n_provinces), dtype=np.float64)
    key_seen = np.zeros((n_cells, len(composition)), dtype=bool)
    tile_group_seen = np.zeros((n_cells, len(composition)), dtype=bool)
    weight_source_seen = np.zeros((n_cells, len(weight_vocabulary)), dtype=bool)
    composition_weight_seen = np.zeros(
        (n_cells, len(composition_weight_vocabulary)), dtype=bool
    )
    level_area = np.zeros((n_cells, len(levels)), dtype=np.float64)

    unit_code = np.full(cells.n_cells, -1, dtype=np.int32)
    composite_unit = (
        cells.ecodistrict_id.astype(np.int64) * 1000 + cells.province_codes
    )
    unique_units, inverse_units = np.unique(composite_unit, return_inverse=True)
    unit_code[:] = inverse_units
    unit_ecodistrict = (unique_units // 1000).astype(np.int32)
    unit_province = tuple(cells.provinces[int(code)] for code in (unique_units % 1000))
    unit_weight_by_class: dict[str, np.ndarray] = {}
    for scanfi_class in {key[2] for key in plan.unit_weight_source}:
        codes = np.full(unique_units.size, -1, dtype=np.int32)
        for unit in range(unique_units.size):
            label = plan.unit_weight_source.get(
                (int(unit_ecodistrict[unit]), unit_province[unit], scanfi_class)
            )
            if label is not None:
                codes[unit] = composition_weight_code_of[label]
        unit_weight_by_class[scanfi_class] = codes

    for contribution in contribution_set.contributions:
        key = composite_key(contribution, cells, grain, n_species)
        cell = lookup[key]
        area = contribution.area_ha
        area_ha += np.bincount(cell, weights=area, minlength=n_cells)
        province = cells.province_codes[contribution.cell_index]
        area_by_province += np.bincount(
            cell * n_provinces + province,
            weights=area,
            minlength=n_cells * n_provinces,
        ).reshape(n_cells, n_provinces)
        weight_source_seen[cell, cells.weight_source_codes[contribution.cell_index]] = (
            True
        )
        source = contribution.composition_source
        if source == COMPOSITION_SOURCE_TILE_FALLBACK:
            fallback_area_ha += np.bincount(cell, weights=area, minlength=n_cells)
            composition_weight_seen[
                cell,
                composition_weight_code_of[COMPOSITION_SOURCE_TILE_FALLBACK],
            ] = True
            continue
        composition_area_ha += np.bincount(cell, weights=area, minlength=n_cells)
        if source == COMPOSITION_SOURCE_TILE_GROUP:
            tile_group_area_ha += np.bincount(cell, weights=area, minlength=n_cells)
            tile_group_seen[cell, contribution.curve_index] = True
            composition_weight_seen[
                cell,
                composition_weight_code_of[COMPOSITION_SOURCE_TILE_GROUP],
            ] = True
        else:
            if source == COMPOSITION_SOURCE_HIERARCHY_FALLBACK:
                hierarchy_area_ha += np.bincount(
                    cell, weights=area, minlength=n_cells
                )
            else:
                ecodistrict_area_ha += np.bincount(
                    cell, weights=area, minlength=n_cells
                )
            key_seen[cell, contribution.curve_index] = True
            unit_codes = unit_code[contribution.cell_index]
            weight_codes = unit_weight_by_class[contribution.scanfi_class][unit_codes]
            composition_weight_seen[cell, weight_codes] = True
        level_area += np.bincount(
            cell * len(levels) + level_code[contribution.curve_index],
            weights=area,
            minlength=n_cells * len(levels),
        ).reshape(n_cells, len(levels))
        for age_position, age in enumerate(RECONCILIATION_AGES):
            values = composition.values[contribution.curve_index, age - FIRST_AGE]
            raw_composition_sum[:, age_position] += np.bincount(
                cell, weights=area * values, minlength=n_cells
            )

    return _CellAccumulator(
        n_cells=n_cells,
        area_ha=area_ha,
        composition_area_ha=composition_area_ha,
        fallback_area_ha=fallback_area_ha,
        ecodistrict_area_ha=ecodistrict_area_ha,
        tile_group_area_ha=tile_group_area_ha,
        hierarchy_area_ha=hierarchy_area_ha,
        raw_composition_sum=raw_composition_sum,
        area_by_province=area_by_province,
        key_seen=key_seen,
        tile_group_seen=tile_group_seen,
        weight_source_seen=weight_source_seen,
        composition_weight_source_seen=composition_weight_seen,
        level_area=level_area,
    )


def composition_scale(
    tile_front_control: np.ndarray, raw_tile_control: np.ndarray
) -> tuple[np.ndarray, bool]:
    """Return the age-wise scale that composes a raw ecodistrict curve.

    ``composed_d(a) = raw_ecodistrict_d(a) * scale(a)`` with
    ``scale(a) = tile_front_control(a) / raw_tile_control(a)``.  The raw control
    denominator is guarded to be positive; an age where it is not uses the
    documented floor, and the returned flag reports that the floor was applied.
    A non-finite pattern is never returned.
    """
    if tile_front_control.shape != raw_tile_control.shape:
        raise ReconcileError(
            f"tile front control {tile_front_control.shape} and raw tile control "
            f"{raw_tile_control.shape} shapes differ"
        )
    denominator = np.where(
        raw_tile_control > 0.0, raw_tile_control, PATTERN_DENOMINATOR_FLOOR_M3HA
    )
    scale = tile_front_control / denominator
    if not np.all(np.isfinite(scale)):
        raise ReconcileError("the composition pattern holds a non-finite value")
    return scale, bool(np.any(raw_tile_control <= 0.0))


def _composition_source_label(
    ecodistrict_area_ha: float,
    tile_group_area_ha: float,
    hierarchy_area_ha: float,
    fallback_area_ha: float,
) -> str:
    """Return the composition source label of one control cell.

    A cell carrying more than one source is ``mixed``; a cell carrying none is
    ``none``.  The three pattern sources are distinguished so a substituted
    cell is never reported as an ecodistrict composition.
    """
    present = [
        label
        for label, area in (
            (COMPOSITION_SOURCE_ECODISTRICT, ecodistrict_area_ha),
            (COMPOSITION_SOURCE_TILE_GROUP, tile_group_area_ha),
            (COMPOSITION_SOURCE_HIERARCHY_FALLBACK, hierarchy_area_ha),
            (COMPOSITION_SOURCE_TILE_FALLBACK, fallback_area_ha),
        )
        if area > 0.0
    ]
    if not present:
        return COMPOSITION_SOURCE_NONE
    if len(present) > 1:
        return COMPOSITION_SOURCE_MIXED
    return present[0]


def reconcile(
    contribution_set: ContributionSet,
    cells: BlockFrameCells,
    plan: SpeciesPlan,
    composition: CurveSet,
    control: CurveSet,
    raw_control: np.ndarray,
    grain: str = DEFAULT_CELL_GRAIN,
) -> Reconciliation:
    """Group contributions into control cells and reconcile each cell.

    ``raw_control`` holds the raw RSYC curve of every published control curve,
    aligned to ``control`` by row, so the pattern of a control cell divides by
    the raw curve of exactly the model selected as its control.
    """
    if grain not in CELL_GRAINS:
        raise ReconcileError(f"unknown cell grain {grain!r}")
    if raw_control.shape != (len(control), CURVE_LENGTH):
        raise ReconcileError(
            f"raw control matrix {raw_control.shape} does not match "
            f"{len(control)} control curves over {CURVE_LENGTH} ages"
        )
    n_species = contribution_set.n_species
    n_provinces = len(cells.provinces)

    used: set[int] = set()
    for contribution in contribution_set.contributions:
        contribution_key = composite_key(contribution, cells, grain, n_species)
        used.update(np.unique(contribution_key).tolist())
    if not used:
        raise ReconcileError("no contribution carries positive area")
    ordered = sorted(used)
    lookup = np.full(int(max(ordered)) + 1, -1, dtype=np.int32)
    lookup[np.asarray(ordered, dtype=np.int64)] = np.arange(
        len(ordered), dtype=np.int32
    )
    n_cells = len(ordered)
    cell_keys = tuple(
        _decode_key(key, grain, n_species, n_provinces) for key in ordered
    )

    accumulator = _accumulate(
        contribution_set, cells, plan, composition, lookup, n_cells, grain
    )
    species_group_of = {
        species: group
        for species, group in zip(
            composition.species, composition.species_group, strict=True
        )
    }
    for species, group in zip(control.species, control.species_group, strict=True):
        species_group_of.setdefault(species, group)

    levels = tuple(sorted(set(composition.selected_level)))
    key_is_composition = np.asarray(
        [not is_tile_group_key(key) for key in composition.keys], dtype=bool
    )
    key_ecodistrict = np.asarray(
        [key[0] for key in composition.keys], dtype=np.int32
    )
    key_level_is_ecodistrict = np.asarray(
        [level == "ecodistrict" for level in composition.selected_level], dtype=bool
    )
    key_status_ok = np.asarray(
        [status == "built" for status in composition.status], dtype=bool
    )
    weight_vocabulary = cells.weight_sources
    composition_weight_vocabulary = tuple(
        sorted(
            set(plan.unit_weight_source.values())
            | {COMPOSITION_SOURCE_TILE_FALLBACK, COMPOSITION_SOURCE_TILE_GROUP}
        )
    )

    records: list[ControlCell] = []
    factor_of_cell = np.full(n_cells, np.nan, dtype=np.float64)
    control_curve_of_cell = np.full(n_cells, -1, dtype=np.int32)
    composition_scale_of_cell = np.full(
        (n_cells, CURVE_LENGTH), np.nan, dtype=np.float64
    )
    pattern_floor_applied_of_cell = np.zeros(n_cells, dtype=bool)
    source_vocabulary = (
        COMPOSITION_SOURCE_ECODISTRICT,
        COMPOSITION_SOURCE_TILE_FALLBACK,
        COMPOSITION_SOURCE_MIXED,
        COMPOSITION_SOURCE_NONE,
        COMPOSITION_SOURCE_TILE_GROUP,
        COMPOSITION_SOURCE_HIERARCHY_FALLBACK,
    )
    composition_source_code_of_cell = np.zeros(n_cells, dtype=np.int8)

    for position, key in enumerate(cell_keys):
        tile_id = contribution_set.tiles[int(key[0])]
        species = contribution_set.species_vocabulary[int(key[-1])]
        if grain == "tile_species":
            provinces_present = [
                cells.provinces[code]
                for code in range(n_provinces)
                if accumulator.area_by_province[position, code] > 0.0
            ]
        else:
            provinces_present = [cells.provinces[int(key[1])]]
        cell_area = float(accumulator.area_ha[position])
        if cell_area <= 0.0:
            raise ReconcileError(f"control cell {key} carries no positive area")

        composition_area = float(accumulator.composition_area_ha[position])
        fallback_area = float(accumulator.fallback_area_ha[position])
        ecodistrict_area = float(accumulator.ecodistrict_area_ha[position])
        tile_group_area = float(accumulator.tile_group_area_ha[position])
        hierarchy_area = float(accumulator.hierarchy_area_ha[position])
        composition_source = _composition_source_label(
            ecodistrict_area, tile_group_area, hierarchy_area, fallback_area
        )
        composition_source_code_of_cell[position] = source_vocabulary.index(
            composition_source
        )

        seen_columns = np.flatnonzero(accumulator.key_seen[position])
        tile_group_columns = np.flatnonzero(accumulator.tile_group_seen[position])
        if seen_columns.size and not np.all(key_is_composition[seen_columns]):
            raise ReconcileError(
                "a tile-group substitution row was recorded as a composition key"
            )
        weight_source = _joined(
            {
                weight_vocabulary[code]
                for code in np.flatnonzero(accumulator.weight_source_seen[position])
            }
        )
        composition_weight_source = _joined(
            {
                composition_weight_vocabulary[code]
                for code in np.flatnonzero(
                    accumulator.composition_weight_source_seen[position]
                )
            }
        )
        level_mix = _joined(
            {
                f"{levels[code]}:{accumulator.level_area[position, code] / cell_area:.6f}"
                for code in np.flatnonzero(accumulator.level_area[position] > 0.0)
            }
        )

        area_by_province = {
            cells.provinces[code]: float(accumulator.area_by_province[position, code])
            for code in range(n_provinces)
            if accumulator.area_by_province[position, code] > 0.0
        }
        species_group = species_group_of.get(species)
        if species_group is None:
            raise ReconcileError(f"no published species group for {species!r}")
        choice = select_control(
            tile_id,
            species,
            species_group,
            area_by_province,
            cell_area,
            control,
        )

        cell_id = (
            f"{tile_id}|{species}"
            if grain == "tile_species"
            else f"{tile_id}|{provinces_present[0]}|{species}"
        )
        fields: dict[str, Any] = {
            "cell_id": cell_id,
            "cell_grain": grain,
            "tile_id": tile_id,
            "provinces": _joined(set(provinces_present)),
            "species": species,
            "area_ha": cell_area,
            "composition_area_ha": composition_area,
            "tile_fallback_area_ha": fallback_area,
            "weight_source": weight_source,
            "composition_weight_source": composition_weight_source,
            "area_basis": AREA_BASIS,
            "composition_source": composition_source,
            "composition_key_count": int(seen_columns.size),
            "composition_ecodistrict_count": int(
                np.unique(key_ecodistrict[seen_columns]).size
            ),
            "composition_fallback_key_count": int(
                np.count_nonzero(~key_level_is_ecodistrict[seen_columns])
            ),
            "composition_unreachable_key_count": int(
                np.count_nonzero(~key_status_ok[seen_columns])
            ),
            "composition_tile_group_source_count": int(tile_group_columns.size),
            "composition_tile_group_area_ha": tile_group_area,
            "composition_hierarchy_fallback_area_ha": hierarchy_area,
            "composition_level_mix": level_mix,
        }

        if choice is None:
            records.append(
                ControlCell(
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
                    control_curve_index=-1,
                    control_values=None,
                    composed_values=None,
                    pattern_floor_applied=False,
                    control_factor=None,
                    residuals=None,
                    absolute_residuals=None,
                    residual_rmse_50_150=None,
                    factor_flag=FLAG_MISSING,
                )
            )
            continue

        scale, floor_applied = composition_scale(
            control.values[choice.curve_index], raw_control[choice.curve_index]
        )
        composition_scale_of_cell[position] = scale
        pattern_floor_applied = floor_applied and composition_area > 0.0
        pattern_floor_applied_of_cell[position] = pattern_floor_applied

        control_values = tuple(
            float(control.values[choice.curve_index, age - FIRST_AGE])
            for age in RECONCILIATION_AGES
        )
        control_curve_of_cell[position] = choice.curve_index
        composed_values: tuple[float, ...] | None = None
        if composition_area > 0.0:
            composed_values = tuple(
                float(
                    scale[age - FIRST_AGE]
                    * accumulator.raw_composition_sum[position, age_position]
                    / composition_area
                )
                for age_position, age in enumerate(RECONCILIATION_AGES)
            )
        if composed_values is None:
            factor = 1.0
            residuals: tuple[float, ...] | None = tuple(
                0.0 for _ in RECONCILIATION_AGES
            )
            absolute_residuals: tuple[float, ...] | None = tuple(
                0.0 for _ in RECONCILIATION_AGES
            )
            rmse: float | None = 0.0
            flag = FLAG_NO_COMPOSITION
        else:
            control_100 = control_values[RECONCILIATION_AGES.index(CONTROL_AGE)]
            composed_100 = composed_values[RECONCILIATION_AGES.index(CONTROL_AGE)]
            if composed_100 <= 0.0:
                raise ReconcileError(
                    f"control cell {fields['cell_id']} has a non-positive "
                    f"composition total at age {CONTROL_AGE}"
                )
            factor = control_100 / composed_100
            absolute_residuals = tuple(
                factor * composed_values[age_position] - control_values[age_position]
                for age_position in range(len(RECONCILIATION_AGES))
            )
            residuals = tuple(
                absolute_residuals[age_position] / control_values[age_position]
                for age_position in range(len(RECONCILIATION_AGES))
            )
            off_control = [
                residuals[RECONCILIATION_AGES.index(age)] for age in RESIDUAL_AGES
            ]
            rmse = sqrt(sum(value**2 for value in off_control) / len(off_control))
            flag = _factor_flag(factor)
        factor_of_cell[position] = factor
        records.append(
            ControlCell(
                **fields,
                control_total_source=choice.source,
                selected_level=TILE_LEVEL,
                control_total_missing=False,
                control_cell_key=control.cell_key[choice.curve_index],
                control_model_id=control.model_id[choice.curve_index],
                control_evidence_tier=control.evidence_tier[choice.curve_index],
                control_species_kind=control.species_kind[choice.curve_index],
                control_status=control.status[choice.curve_index],
                control_checks_all_pass=bool(
                    control.checks_all_pass[choice.curve_index]
                ),
                control_province=choice.province,
                control_area_share=choice.area_share,
                control_candidate_count=choice.candidate_count,
                control_candidate_ratio_100=choice.candidate_ratio_100,
                control_curve_index=choice.curve_index,
                control_values=control_values,
                composed_values=composed_values,
                pattern_floor_applied=pattern_floor_applied,
                control_factor=factor,
                residuals=residuals,
                absolute_residuals=absolute_residuals,
                residual_rmse_50_150=rmse,
                factor_flag=flag,
            )
        )

    return Reconciliation(
        grain=grain,
        cells=tuple(records),
        cell_keys=cell_keys,
        lookup=lookup,
        factor_of_cell=factor_of_cell,
        control_curve_of_cell=control_curve_of_cell,
        composition_scale_of_cell=composition_scale_of_cell,
        pattern_floor_applied_of_cell=pattern_floor_applied_of_cell,
        composition_source_code_of_cell=composition_source_code_of_cell,
        composition_source_vocabulary=source_vocabulary,
    )


def distribution(values: Sequence[float]) -> dict[str, Any]:
    """Return n/min/p10/median/p90/max/mean for a sample."""
    if len(values) == 0:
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
