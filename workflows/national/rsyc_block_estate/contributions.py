"""Vectorised block-frame contributions to tile control cells.

Every SCANFI class area share in every block-frame cell becomes one or more
contributions, each carrying the RSYC species it resolves to, the curve that
supplies its trajectory, and whether that curve is the published ecodistrict
composition or the tile fallback used for a cell with no ecodistrict.

Contributions are sparse: only cells with positive area for the component are
materialised, so the whole national frame stays a few gigabytes at most.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .inputs import (
    SCANFI_CLASSES,
    UNASSIGNED_ECODISTRICT_ID,
    BlockFrameCells,
    CurveSet,
    InputError,
)
from .species import (
    RESOLUTION_EXACT,
    RESOLUTION_GROUP,
    RESOLUTION_GROUP_SUBSTITUTION,
    RESOLUTION_REDUCED_SPLIT,
    RESOLUTION_UNRESOLVED,
    Component,
    Resolution,
    SpeciesError,
    SpeciesPlan,
)

COMPOSITION_SOURCE_ECODISTRICT = "ecodistrict_composition"
COMPOSITION_SOURCE_TILE_FALLBACK = "tile_fallback"

RESOLUTION_ECODISTRICT = "ecodistrict_metadata"
RESOLUTION_LABELS: tuple[str, ...] = (
    RESOLUTION_ECODISTRICT,
    RESOLUTION_EXACT,
    RESOLUTION_REDUCED_SPLIT,
    RESOLUTION_GROUP,
    RESOLUTION_GROUP_SUBSTITUTION,
    RESOLUTION_UNRESOLVED,
)


@dataclass(frozen=True)
class Contribution:
    """One sparse set of block-frame cells sharing a species and a curve source."""

    scanfi_class: str
    composition_source: str
    cell_index: np.ndarray
    area_ha: np.ndarray
    species_code: np.ndarray
    curve_index: np.ndarray
    resolution_code: np.ndarray

    @property
    def size(self) -> int:
        return int(self.cell_index.size)

    @property
    def total_area_ha(self) -> float:
        return float(self.area_ha.sum())


@dataclass(frozen=True)
class ContributionSet:
    """Every contribution plus the vocabularies the reconciliation indexes by."""

    contributions: tuple[Contribution, ...]
    species_vocabulary: tuple[str, ...]
    species_code_of: dict[str, int]
    tiles: tuple[str, ...]
    provinces: tuple[str, ...]
    unit_ecodistrict_id: np.ndarray
    unit_province: tuple[str, ...]
    resolution_labels: tuple[str, ...]
    uncovered_area_ha: np.ndarray

    @property
    def n_species(self) -> int:
        return len(self.species_vocabulary)

    def resolution_label(self, code: int) -> str:
        return self.resolution_labels[int(code)]


def _species_vocabulary(
    composition: CurveSet, control: CurveSet
) -> tuple[tuple[str, ...], dict[str, int]]:
    names = set(composition.species) | set(control.species)
    vocabulary = tuple(sorted(names))
    return vocabulary, {name: position for position, name in enumerate(vocabulary)}


def _unit_codes(cells: BlockFrameCells) -> tuple[np.ndarray, np.ndarray, tuple[str, ...]]:
    """Return per-cell unit codes plus the unit ecodistrict and province tables."""
    composite = cells.ecodistrict_id.astype(np.int64) * 1000 + cells.province_codes
    unique, inverse = np.unique(composite, return_inverse=True)
    ecodistrict_id = (unique // 1000).astype(np.int32)
    province = tuple(cells.provinces[int(code)] for code in (unique % 1000))
    return inverse.astype(np.int32), ecodistrict_id, province


def _tile_publication(
    control: CurveSet,
) -> tuple[dict[str, frozenset[str]], dict[str, str], dict[str, frozenset[str]]]:
    """Return the per-tile labels, label kinds, and published model groups."""
    labels: dict[str, set[str]] = {}
    kinds: dict[str, str] = {}
    groups: dict[str, set[str]] = {}
    for position, (tile_id, _province, species) in enumerate(control.keys):
        labels.setdefault(tile_id, set()).add(species)
        groups.setdefault(tile_id, set()).add(control.model_group[position])
        previous = kinds.setdefault(species, control.species_kind[position])
        if previous != control.species_kind[position]:
            raise InputError(
                f"tile front end reports species {species!r} with kinds "
                f"{previous!r} and {control.species_kind[position]!r}"
            )
    return (
        {tile: frozenset(values) for tile, values in labels.items()},
        kinds,
        {tile: frozenset(values) for tile, values in groups.items()},
    )


def build_contributions(
    cells: BlockFrameCells,
    plan: SpeciesPlan,
    composition: CurveSet,
    control: CurveSet,
) -> ContributionSet:
    """Materialise every block-frame species contribution exactly once."""
    vocabulary, species_code_of = _species_vocabulary(composition, control)
    unit_code, unit_ecodistrict_id, unit_province = _unit_codes(cells)
    n_units = int(unit_code.max()) + 1
    species_area = cells.species_area
    unassigned = cells.status_mask("unassigned")

    contributions: list[Contribution] = []
    contributions.extend(
        _ecodistrict_contributions(
            cells=cells,
            plan=plan,
            composition=composition,
            unit_code=unit_code,
            unit_ecodistrict_id=unit_ecodistrict_id,
            unit_province=unit_province,
            n_units=n_units,
            species_area=species_area,
            species_code_of=species_code_of,
        )
    )
    contributions.extend(
        _tile_fallback_contributions(
            cells=cells,
            plan=plan,
            control=control,
            unassigned=unassigned,
            species_area=species_area,
            species_code_of=species_code_of,
        )
    )
    return ContributionSet(
        contributions=tuple(contributions),
        species_vocabulary=vocabulary,
        species_code_of=species_code_of,
        tiles=cells.tiles,
        provinces=cells.provinces,
        unit_ecodistrict_id=unit_ecodistrict_id,
        unit_province=unit_province,
        resolution_labels=RESOLUTION_LABELS,
        uncovered_area_ha=_uncovered_area(
            cells, species_area, tuple(contributions), unassigned
        ),
    )


UNCOVERED_TOLERANCE_HA = 1e-6
UNCOVERED_RELATIVE_TOLERANCE = 1e-9


def _uncovered_area(
    cells: BlockFrameCells,
    species_area: np.ndarray,
    contributions: tuple[Contribution, ...],
    unassigned: np.ndarray,
) -> np.ndarray:
    """Return the per-cell species area no contribution carries.

    An assigned cell that loses area would mean the published composition
    metadata is missing a key the block frame needs, so that case fails loudly.
    An unassigned cell that loses area means the tile front end publishes no
    curve for that class in that tile; that area is reported and flagged.

    Summing ten species shares and summing the same shares per contribution are
    different float reductions, so the difference is only trusted above a
    relative tolerance; anything smaller is rounding, not missing area.
    """
    covered = np.zeros(cells.n_cells, dtype=np.float64)
    for contribution in contributions:
        covered += np.bincount(
            contribution.cell_index,
            weights=contribution.area_ha,
            minlength=cells.n_cells,
        )
    raw = species_area.sum(axis=1) - covered
    tolerance = UNCOVERED_TOLERANCE_HA + UNCOVERED_RELATIVE_TOLERANCE * cells.area_ha
    uncovered = np.where(raw > tolerance, raw, 0.0)
    lost_assigned = float(np.abs(raw[~unassigned]).sum())
    assigned_area = float(cells.area_ha[~unassigned].sum())
    if lost_assigned > UNCOVERED_TOLERANCE_HA + UNCOVERED_RELATIVE_TOLERANCE * assigned_area:
        raise SpeciesError(
            f"assigned cells lose {lost_assigned!r} ha of species area; the "
            f"published composition metadata is missing a needed key"
        )
    return uncovered


def _class_component_species(
    plan: SpeciesPlan,
) -> dict[str, tuple[str, ...]]:
    """Return the distinct component species of every SCANFI class, sorted."""
    species_by_class: dict[str, set[str]] = {name: set() for name in SCANFI_CLASSES}
    for (_ecodistrict_id, _province, scanfi_class), components in (
        plan.unit_components.items()
    ):
        for component in components:
            species_by_class[scanfi_class].add(component.species)
    return {name: tuple(sorted(values)) for name, values in species_by_class.items()}


def _ecodistrict_contributions(
    *,
    cells: BlockFrameCells,
    plan: SpeciesPlan,
    composition: CurveSet,
    unit_code: np.ndarray,
    unit_ecodistrict_id: np.ndarray,
    unit_province: tuple[str, ...],
    n_units: int,
    species_area: np.ndarray,
    species_code_of: dict[str, int],
) -> list[Contribution]:
    """Build one contribution per SCANFI class component on assigned cells."""
    assigned = ~cells.status_mask("unassigned")
    contributions: list[Contribution] = []
    for class_position, scanfi_class in enumerate(SCANFI_CLASSES):
        for species in _class_component_species(plan)[scanfi_class]:
            curve_of_unit = np.full(n_units, -1, dtype=np.int32)
            fraction_of_unit = np.zeros(n_units, dtype=np.float64)
            for unit in range(n_units):
                components = plan.unit_components.get(
                    (
                        int(unit_ecodistrict_id[unit]),
                        unit_province[unit],
                        scanfi_class,
                    )
                )
                if components is None:
                    continue
                for component in components:
                    if component.species != species:
                        continue
                    curve_of_unit[unit] = composition.index(
                        (
                            int(unit_ecodistrict_id[unit]),
                            unit_province[unit],
                            species,
                        )
                    )
                    fraction_of_unit[unit] = component.fraction
            if not np.any(curve_of_unit >= 0):
                continue
            curve_index = curve_of_unit[unit_code]
            fraction = fraction_of_unit[unit_code]
            area = species_area[:, class_position] * fraction
            keep = assigned & (curve_index >= 0) & (area > 0.0)
            if not np.any(keep):
                continue
            positions = np.flatnonzero(keep).astype(np.int32)
            contributions.append(
                Contribution(
                    scanfi_class=scanfi_class,
                    composition_source=COMPOSITION_SOURCE_ECODISTRICT,
                    cell_index=positions,
                    area_ha=area[positions],
                    species_code=np.full(
                        positions.size, species_code_of[species], dtype=np.int32
                    ),
                    curve_index=curve_index[positions],
                    resolution_code=np.full(
                        positions.size,
                        RESOLUTION_LABELS.index(RESOLUTION_ECODISTRICT),
                        dtype=np.int8,
                    ),
                )
            )
    return contributions


def _tile_fallback_contributions(
    *,
    cells: BlockFrameCells,
    plan: SpeciesPlan,
    control: CurveSet,
    unassigned: np.ndarray,
    species_area: np.ndarray,
    species_code_of: dict[str, int],
) -> list[Contribution]:
    """Build one contribution per SCANFI class component on unassigned cells."""
    available, kinds, model_groups = _tile_publication(control)
    resolutions: dict[tuple[int, str], Resolution] = {}
    for tile_position, tile_id in enumerate(cells.tiles):
        published = available.get(tile_id, frozenset())
        groups = model_groups.get(tile_id, frozenset())
        for scanfi_class in SCANFI_CLASSES:
            resolutions[(tile_position, scanfi_class)] = plan.tile_fallback(
                scanfi_class, published, kinds, groups
            )
    slot_count = max(
        (len(resolution.components) for resolution in resolutions.values()), default=0
    )
    if slot_count == 0:
        return []

    contributions: list[Contribution] = []
    for class_position, scanfi_class in enumerate(SCANFI_CLASSES):
        for slot in range(slot_count):
            species_of_tile = np.full(len(cells.tiles), -1, dtype=np.int32)
            fraction_of_tile = np.zeros(len(cells.tiles), dtype=np.float64)
            label_of_tile = np.full(
                len(cells.tiles), RESOLUTION_LABELS.index(RESOLUTION_UNRESOLVED),
                dtype=np.int8,
            )
            for tile_position in range(len(cells.tiles)):
                resolution = resolutions[(tile_position, scanfi_class)]
                label_of_tile[tile_position] = RESOLUTION_LABELS.index(resolution.label)
                if slot >= len(resolution.components):
                    continue
                component: Component = resolution.components[slot]
                species_of_tile[tile_position] = species_code_of[component.species]
                fraction_of_tile[tile_position] = component.fraction
            area = species_area[:, class_position] * fraction_of_tile[cells.tile_codes]
            keep = unassigned & (species_of_tile[cells.tile_codes] >= 0) & (area > 0.0)
            if not np.any(keep):
                continue
            positions = np.flatnonzero(keep).astype(np.int32)
            contributions.append(
                Contribution(
                    scanfi_class=scanfi_class,
                    composition_source=COMPOSITION_SOURCE_TILE_FALLBACK,
                    cell_index=positions,
                    area_ha=area[positions],
                    species_code=species_of_tile[cells.tile_codes[positions]],
                    curve_index=np.full(positions.size, -1, dtype=np.int32),
                    resolution_code=label_of_tile[cells.tile_codes[positions]],
                )
            )
    return contributions


def unresolved_fallback_area(
    cells: BlockFrameCells,
    plan: SpeciesPlan,
    control: CurveSet,
) -> dict[str, float]:
    """Return unassigned species area whose class has no tile front-end curve."""
    available, kinds, model_groups = _tile_publication(control)
    species_area = cells.species_area
    unassigned = cells.status_mask("unassigned")
    area_by_class: dict[str, float] = {}
    for class_position, scanfi_class in enumerate(SCANFI_CLASSES):
        missing_of_tile = np.array(
            [
                not plan.tile_fallback(
                    scanfi_class,
                    available.get(tile_id, frozenset()),
                    kinds,
                    model_groups.get(tile_id, frozenset()),
                ).is_resolved
                for tile_id in cells.tiles
            ],
            dtype=bool,
        )
        mask = unassigned & missing_of_tile[cells.tile_codes]
        area_by_class[scanfi_class] = float(species_area[mask, class_position].sum())
    return area_by_class


def check_no_unassigned_ecodistrict_fill(cells: BlockFrameCells) -> None:
    """Fail when an unassigned cell carries an invented ecodistrict id."""
    unassigned = cells.status_mask("unassigned")
    if not np.any(unassigned):
        return
    invented = np.unique(cells.ecodistrict_id[unassigned])
    if not np.all(invented == UNASSIGNED_ECODISTRICT_ID):
        raise SpeciesError(
            f"unassigned cells carry ecodistrict ids {invented.tolist()}; the "
            f"block frame must never fill an unassigned ecodistrict"
        )
