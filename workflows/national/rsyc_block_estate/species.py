"""SCANFI class to RSYC species resolution on the block frame.

Two resolutions exist and they are never mixed:

* an **ecodistrict resolution**, read from the published composition metadata,
  which fixes the species and allocation fraction for one
  ``ecodistrict x province`` unit; and
* a **tile fallback resolution**, used only for cells with no ecodistrict,
  which takes the tile front-end species for the same SCANFI class: the exact
  species when the tile publishes it, otherwise the tile group curve.

No ecodistrict is ever nearest-filled, and no ecological attribute is invented
for an unassigned cell.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .inputs import SCANFI_CLASSES

# Backbone 3.3 weight vocabulary, keyed by the documented SCANFI area basis.
WEIGHT_SOURCE_BY_AREA_BASIS: dict[str, str] = {
    "scanfi_balsamFir_crown_closure_normalised": "species_area",
    "scanfi_blackSpruce_crown_closure_normalised": "species_area",
    "scanfi_broadleaf_aggregate_to_BROADLEAF": "group",
    "scanfi_douglasFir_crown_closure_normalised": "species_area",
    "scanfi_jackPine_crown_closure_normalised": "species_area",
    "scanfi_lodgepolePine_crown_closure_normalised": "species_area",
    "scanfi_otherConiferous_boreal_proxy_to_PICE.GLA": "species_area",
    "scanfi_otherConiferous_generic_to_CONIFEROUS": "group",
    "scanfi_ponderosaPine_crown_closure_normalised": "species_area",
    "scanfi_tamarack_crown_closure_normalised": "species_area",
    "scanfi_whiteRedPine_composite_split_PINU.STR_PINU.RES": "species_area",
}

DECIDUOUS_GROUP = "deciduous"
BROADLEAF_LABEL = "BROADLEAF"
CONIFEROUS_LABEL = "CONIFEROUS"
MODEL_GROUP_BY_LABEL: dict[str, str] = {
    BROADLEAF_LABEL: "broadleaf",
    CONIFEROUS_LABEL: "coniferous",
}
SPECIES_KIND_SPECIES = "species"
SPECIES_KIND_GROUP = "group"

RESOLUTION_EXACT = "exact_species"
RESOLUTION_REDUCED_SPLIT = "exact_species_reduced_split"
RESOLUTION_GROUP = "group"
RESOLUTION_GROUP_SUBSTITUTION = "group_label_substitution"
RESOLUTION_UNRESOLVED = "unresolved"

FRACTION_TOLERANCE = 1e-9


class SpeciesError(ValueError):
    """Raised when a SCANFI class cannot be resolved to RSYC species."""


@dataclass(frozen=True)
class Component:
    """One RSYC species and the share of the SCANFI class area it carries."""

    species: str
    fraction: float


@dataclass(frozen=True)
class Resolution:
    """One resolved SCANFI class with its components and resolution label."""

    scanfi_class: str
    components: tuple[Component, ...]
    label: str

    @property
    def is_resolved(self) -> bool:
        return bool(self.components)


def group_label(species_group: str) -> str:
    """Return the RSYC group label that stands in for a species group."""
    if not species_group:
        raise SpeciesError("composition record carries no species group")
    return BROADLEAF_LABEL if species_group == DECIDUOUS_GROUP else CONIFEROUS_LABEL


def weight_source_for_basis(basis: str) -> str:
    """Return the backbone 3.3 weight source for one documented area basis."""
    source = WEIGHT_SOURCE_BY_AREA_BASIS.get(basis)
    if source is None:
        raise SpeciesError(f"unknown SCANFI area basis {basis!r}")
    return source


def _joined(values: set[str]) -> str:
    return "+".join(sorted(values))


@dataclass(frozen=True)
class SpeciesPlan:
    """Every species resolution the build needs, resolved once at the boundary."""

    unit_components: dict[tuple[int, str, str], tuple[Component, ...]]
    unit_weight_source: dict[tuple[int, str, str], str]
    class_options: dict[str, tuple[tuple[Component, ...], ...]]
    class_group_label: dict[str, str]

    def unit_resolution(
        self, ecodistrict_id: int, province: str, scanfi_class: str
    ) -> tuple[Component, ...]:
        """Return the ecodistrict components for one unit and class."""
        components = self.unit_components.get((ecodistrict_id, province, scanfi_class))
        if components is None:
            raise SpeciesError(
                f"no composition components for ecodistrict {ecodistrict_id} "
                f"{province} {scanfi_class}"
            )
        return components

    def tile_fallback(
        self,
        scanfi_class: str,
        available: frozenset[str],
        species_kinds: Mapping[str, str],
        model_groups: frozenset[str],
    ) -> Resolution:
        """Resolve one SCANFI class against the tile front-end publication.

        The exact species wins when the tile publishes it; a composite class
        whose split is only partly published keeps its published part and is
        flagged; the tile group label is next; the tile group model published
        under another species label is the last resort and is flagged as a label
        substitution; an unpublished class stays unresolved so the caller can
        flag ``control_total_missing``.
        """
        options = self.class_options[scanfi_class]
        partial: tuple[Component, ...] | None = None
        for option in options:
            present = [item for item in option if item.species in available]
            if len(present) == len(option):
                return Resolution(
                    scanfi_class, option, _label_for(option, species_kinds)
                )
            if present and partial is None:
                partial = tuple(present)
        if partial is not None:
            total = sum(item.fraction for item in partial)
            return Resolution(
                scanfi_class,
                tuple(
                    Component(item.species, item.fraction / total) for item in partial
                ),
                RESOLUTION_REDUCED_SPLIT,
            )
        label = self.class_group_label[scanfi_class]
        if label in available:
            return Resolution(scanfi_class, (Component(label, 1.0),), RESOLUTION_GROUP)
        if MODEL_GROUP_BY_LABEL[label] in model_groups:
            return Resolution(
                scanfi_class, options[0], RESOLUTION_GROUP_SUBSTITUTION
            )
        return Resolution(scanfi_class, (), RESOLUTION_UNRESOLVED)


def _label_for(
    components: tuple[Component, ...], species_kinds: Mapping[str, str]
) -> str:
    """Return ``exact_species`` only when every component is a species label."""
    kinds = {species_kinds.get(item.species, SPECIES_KIND_SPECIES) for item in components}
    return RESOLUTION_EXACT if kinds == {SPECIES_KIND_SPECIES} else RESOLUTION_GROUP


def build_species_plan(
    metadata: Mapping[tuple[int, str, str], Mapping[str, Any]],
) -> SpeciesPlan:
    """Derive the ecodistrict and tile-fallback species resolutions."""
    grouped: dict[tuple[int, str, str], list[Component]] = defaultdict(list)
    unit_sources: dict[tuple[int, str, str], set[str]] = defaultdict(set)
    unit_bases: dict[tuple[int, str, str], set[str]] = defaultdict(set)
    class_groups: dict[str, set[str]] = defaultdict(set)

    for (ecodistrict_id, province, species), record in metadata.items():
        scanfi_class = record["scanfi_class"]
        if scanfi_class not in SCANFI_CLASSES:
            raise SpeciesError(
                f"composition metadata carries unknown SCANFI class "
                f"{scanfi_class!r}"
            )
        unit_key = (ecodistrict_id, province, scanfi_class)
        grouped[unit_key].append(
            Component(species=species, fraction=float(record["allocation_fraction"]))
        )
        unit_sources[unit_key].add(weight_source_for_basis(record["basis"]))
        unit_bases[unit_key].add(str(record["basis"]))
        class_groups[scanfi_class].add(record["species_group"])

    option_bases: dict[str, dict[tuple[tuple[str, float], ...], dict[str, int]]] = (
        defaultdict(lambda: defaultdict(dict))
    )
    unit_components: dict[tuple[int, str, str], tuple[Component, ...]] = {}
    for key, components in grouped.items():
        components.sort(key=lambda item: item.species)
        total = sum(item.fraction for item in components)
        if abs(total - 1.0) > FRACTION_TOLERANCE:
            raise SpeciesError(
                f"composition allocation fractions for {key} sum to {total!r}, not 1"
            )
        unit_components[key] = tuple(components)
        option = tuple((item.species, item.fraction) for item in components)
        for basis in unit_bases[key]:
            option_bases[key[2]][option][basis] = (
                option_bases[key[2]][option].get(basis, 0) + 1
            )

    class_options: dict[str, tuple[tuple[Component, ...], ...]] = {}
    class_group_label: dict[str, str] = {}
    for scanfi_class in SCANFI_CLASSES:
        if scanfi_class not in option_bases:
            raise SpeciesError(
                f"composition metadata carries no row for SCANFI class "
                f"{scanfi_class!r}"
            )
        ranked = sorted(
            option_bases[scanfi_class].items(), key=lambda item: _option_rank(item)
        )
        class_options[scanfi_class] = tuple(
            tuple(Component(species, fraction) for species, fraction in option)
            for option, _ in ranked
        )
        groups = class_groups[scanfi_class]
        deciduous = DECIDUOUS_GROUP in groups
        if deciduous and len(groups) > 1:
            raise SpeciesError(
                f"SCANFI class {scanfi_class!r} mixes deciduous and non-deciduous "
                f"species groups {sorted(groups)}"
            )
        class_group_label[scanfi_class] = (
            BROADLEAF_LABEL if deciduous else CONIFEROUS_LABEL
        )

    return SpeciesPlan(
        unit_components=unit_components,
        unit_weight_source={
            key: _joined(values) for key, values in unit_sources.items()
        },
        class_options=class_options,
        class_group_label=class_group_label,
    )


def _option_rank(
    item: tuple[tuple[tuple[str, float], ...], dict[str, int]],
) -> tuple[int, int, tuple[tuple[str, float], ...]]:
    """Rank one option: species-area evidence first, then the larger support."""
    option, bases = item
    sources = {weight_source_for_basis(basis) for basis in bases}
    is_group_only = sources == {"group"}
    return (1 if is_group_only else 0, -sum(bases.values()), option)
