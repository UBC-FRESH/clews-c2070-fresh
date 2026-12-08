"""Parsed inputs for the national tile x species control reconciliation.

Every input is parsed into frozen, trusted records here so the reconciliation
never re-checks raw strings.  A malformed artifact raises ``InputError`` at
this boundary instead of degrading quietly downstream.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

FIRST_AGE = 1
LAST_AGE = 200
CURVE_LENGTH = LAST_AGE - FIRST_AGE + 1
RECONCILIATION_AGES: tuple[int, ...] = (50, 100, 150)
CONTROL_AGE = 100

AREA_FRAME_COLUMNS = frozenset(
    {
        "level",
        "unit_id",
        "ecodistrict_id",
        "province",
        "rsyc_species",
        "area_ha",
        "area_fraction_of_forest",
        "basis",
        "confidence",
        "scanfi_class",
    }
)
OVERLAY_COLUMNS = frozenset(
    {
        "tile_id",
        "ecodistrict_id",
        "province",
        "intersection_area_ha",
        "fraction_of_district_province",
        "fraction_of_tile",
    }
)
PRODUCTION_LIBRARY_COLUMNS = frozenset(
    {
        "tile_id",
        "province",
        "species",
        "area_ha",
        "allocation_basis",
        "no_province_intersection_area_ha",
    }
)

# Backbone 3.3 weight vocabulary.  The SCANFI frame publishes one area basis per
# species; a species-area layer (including a documented proxy or composite
# split) is `species_area`, and an aggregate class is `group`.  The raw basis
# and the frame's own confidence label travel with every cell.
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


class InputError(ValueError):
    """Raised when an input artifact violates its expected contract."""


@dataclass(frozen=True)
class AreaCell:
    """One SCANFI ecodistrict x province x species area-frame row."""

    unit_id: str
    ecodistrict_id: str
    province: str
    species: str
    area_ha: float
    area_fraction_of_forest: float
    area_basis: str
    area_confidence: str
    scanfi_class: str
    weight_source: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.ecodistrict_id, self.province, self.species)


@dataclass(frozen=True)
class OverlayCell:
    """One tile x ecodistrict x province intersection row."""

    tile_id: str
    ecodistrict_id: str
    province: str
    intersection_area_ha: float
    fraction_of_district_province: float
    fraction_of_tile: float

    @property
    def unit_key(self) -> tuple[str, str]:
        return (self.ecodistrict_id, self.province)


@dataclass(frozen=True)
class ControlCurve:
    """One published tile front-end curve at the reconciliation ages."""

    cell_key: str
    model_id: str
    tile_id: str
    province: str
    species: str
    species_kind: str
    species_group: str
    model_group: str
    evidence_tier: str
    status: str
    checks_all_pass: bool
    values: tuple[float, ...]

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.tile_id, self.province, self.species)


@dataclass(frozen=True)
class CompositionCurve:
    """One published ecodistrict composition curve at the reconciliation ages."""

    cell_key: str
    curve_key: str
    unit_id: str
    ecodistrict_id: str
    province: str
    species: str
    species_kind: str
    species_group: str
    selected_level: str
    evidence_tier: str
    backbone_evidence_tier: str
    status: str
    area_ha: float
    values: tuple[float, ...]

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.ecodistrict_id, self.province, self.species)


@dataclass(frozen=True)
class ProductionCell:
    """One upstream tile x province x species production-library row."""

    tile_id: str
    province: str
    species: str
    area_ha: float
    allocation_basis: str
    no_province_intersection_area_ha: float

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.tile_id, self.province, self.species)


def age_value(values: tuple[float, ...], age: int) -> float:
    """Return the stored curve value for one reconciliation age."""
    if age not in RECONCILIATION_AGES:
        raise InputError(
            f"age {age} is not a reconciliation age {list(RECONCILIATION_AGES)}"
        )
    return values[RECONCILIATION_AGES.index(age)]


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_csv(path: Path, required: frozenset[str]) -> list[dict[str, str]]:
    if not Path(path).is_file():
        raise InputError(f"missing input file: {path}")
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or ())
        missing = sorted(required - columns)
        if missing:
            raise InputError(f"{path}: missing required columns {missing}")
        return list(reader)


def _finite(value: str, *, field: str, source: str) -> float:
    number = float(value)
    if not isfinite(number):
        raise InputError(f"{source}: {field} is not finite ({value!r})")
    return number


def load_area_frame(path: Path) -> tuple[AreaCell, ...]:
    """Parse the SCANFI ecodistrict area frame into trusted area cells."""
    cells: list[AreaCell] = []
    seen: set[tuple[str, str, str]] = set()
    for row in _read_csv(path, AREA_FRAME_COLUMNS):
        if row["level"] != "ecodistrict":
            raise InputError(f"{path}: unexpected level {row['level']!r}")
        basis = row["basis"]
        if basis not in WEIGHT_SOURCE_BY_AREA_BASIS:
            raise InputError(f"{path}: unknown area basis {basis!r}")
        area_ha = _finite(row["area_ha"], field="area_ha", source=str(path))
        if area_ha < 0.0:
            raise InputError(f"{path}: negative area_ha {area_ha!r}")
        cell = AreaCell(
            unit_id=row["unit_id"],
            ecodistrict_id=row["ecodistrict_id"],
            province=row["province"],
            species=row["rsyc_species"],
            area_ha=area_ha,
            area_fraction_of_forest=_finite(
                row["area_fraction_of_forest"],
                field="area_fraction_of_forest",
                source=str(path),
            ),
            area_basis=basis,
            area_confidence=row["confidence"],
            scanfi_class=row["scanfi_class"],
            weight_source=WEIGHT_SOURCE_BY_AREA_BASIS[basis],
        )
        if cell.key in seen:
            raise InputError(f"{path}: duplicate area cell {cell.key}")
        seen.add(cell.key)
        cells.append(cell)
    if not cells:
        raise InputError(f"{path}: no area rows")
    return tuple(cells)


def load_overlay(path: Path) -> tuple[OverlayCell, ...]:
    """Parse the tile x ecodistrict x province overlay into trusted fractions."""
    cells: list[OverlayCell] = []
    seen: set[tuple[str, str, str]] = set()
    for row in _read_csv(path, OVERLAY_COLUMNS):
        fraction = _finite(
            row["fraction_of_district_province"],
            field="fraction_of_district_province",
            source=str(path),
        )
        if not 0.0 <= fraction <= 1.0:
            raise InputError(
                f"{path}: fraction_of_district_province outside [0, 1] ({fraction!r})"
            )
        cell = OverlayCell(
            tile_id=row["tile_id"],
            ecodistrict_id=row["ecodistrict_id"],
            province=row["province"],
            intersection_area_ha=_finite(
                row["intersection_area_ha"],
                field="intersection_area_ha",
                source=str(path),
            ),
            fraction_of_district_province=fraction,
            fraction_of_tile=_finite(
                row["fraction_of_tile"], field="fraction_of_tile", source=str(path)
            ),
        )
        key = (cell.tile_id, cell.ecodistrict_id, cell.province)
        if key in seen:
            raise InputError(f"{path}: duplicate overlay row {key}")
        seen.add(key)
        cells.append(cell)
    if not cells:
        raise InputError(f"{path}: no overlay rows")
    return tuple(cells)


def _curve_values(
    chosen_volume: object, ages: object, *, key: str
) -> tuple[float, ...]:
    if ages != [FIRST_AGE, LAST_AGE]:
        raise InputError(f"{key}: unsupported age axis {ages!r}")
    if not isinstance(chosen_volume, list) or len(chosen_volume) != CURVE_LENGTH:
        raise InputError(f"{key}: chosen_volume must hold {CURVE_LENGTH} ages")
    values: list[float] = []
    for age in RECONCILIATION_AGES:
        value = float(chosen_volume[age - FIRST_AGE])
        if not isfinite(value) or value <= 0.0:
            raise InputError(
                f"{key}: chosen volume at age {age} is not positive and finite "
                f"({value!r})"
            )
        values.append(value)
    return tuple(values)


def _load_curve_payload(path: Path) -> tuple[object, dict[str, dict]]:
    if not Path(path).is_file():
        raise InputError(f"missing input file: {path}")
    with Path(path).open(encoding="utf-8") as handle:
        payload = json.load(handle)
    curves = payload.get("curves")
    if not isinstance(curves, dict) or not curves:
        raise InputError(f"{path}: no curves object")
    return payload.get("ages"), curves


def load_control_curves(path: Path) -> dict[tuple[str, str, str], ControlCurve]:
    """Parse the tile front-end dataset into one curve per control cell."""
    ages, curves = _load_curve_payload(path)
    parsed: dict[tuple[str, str, str], ControlCurve] = {}
    for cell_key, entry in curves.items():
        curve = ControlCurve(
            cell_key=entry["cell_key"],
            model_id=entry["model_id"],
            tile_id=entry["tile_id"],
            province=entry["province"],
            species=entry["species"],
            species_kind=entry["species_kind"],
            species_group=entry["species_group"],
            model_group=entry["model_group"],
            evidence_tier=entry["evidence_tier"],
            status=entry["status"],
            checks_all_pass=bool(entry["checks"]["all_pass"]),
            values=_curve_values(entry.get("chosen_volume"), ages, key=cell_key),
        )
        if curve.cell_key != cell_key:
            raise InputError(f"{path}: cell key mismatch {cell_key!r}")
        if curve.key in parsed:
            raise InputError(f"{path}: duplicate control cell {curve.key}")
        parsed[curve.key] = curve
    return parsed


def load_composition_curves(
    path: Path,
) -> dict[tuple[str, str, str], CompositionCurve]:
    """Parse the ecodistrict composition dataset into one curve per area key."""
    ages, curves = _load_curve_payload(path)
    parsed: dict[tuple[str, str, str], CompositionCurve] = {}
    for cell_key, entry in curves.items():
        source = entry["source"]
        curve = CompositionCurve(
            cell_key=entry["cell_key"],
            curve_key=entry["curve_key"],
            unit_id=entry["unit_id"],
            ecodistrict_id=str(entry["ecodistrict_id"]),
            province=entry["province"],
            species=entry["target_species"],
            species_kind=entry["species_kind"],
            species_group=entry["species_group"],
            selected_level=source["selected_level"],
            evidence_tier=source["evidence_tier"],
            backbone_evidence_tier=source["backbone_evidence_tier"],
            status=entry["status"],
            area_ha=float(entry["area_ha"]),
            values=_curve_values(entry.get("chosen_volume"), ages, key=cell_key),
        )
        if curve.cell_key != cell_key:
            raise InputError(f"{path}: cell key mismatch {cell_key!r}")
        if curve.key in parsed:
            raise InputError(f"{path}: duplicate composition key {curve.key}")
        parsed[curve.key] = curve
    return parsed


def load_production_library(path: Path) -> dict[tuple[str, str, str], ProductionCell]:
    """Parse the upstream tile production library used only as a cross-check."""
    cells: dict[tuple[str, str, str], ProductionCell] = {}
    for row in _read_csv(path, PRODUCTION_LIBRARY_COLUMNS):
        cell = ProductionCell(
            tile_id=row["tile_id"],
            province=row["province"],
            species=row["species"],
            area_ha=_finite(row["area_ha"], field="area_ha", source=str(path)),
            allocation_basis=row["allocation_basis"],
            no_province_intersection_area_ha=_finite(
                row["no_province_intersection_area_ha"],
                field="no_province_intersection_area_ha",
                source=str(path),
            ),
        )
        if cell.key in cells:
            raise InputError(f"{path}: duplicate production cell {cell.key}")
        cells[cell.key] = cell
    if not cells:
        raise InputError(f"{path}: no production rows")
    return cells
