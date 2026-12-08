"""Parsed inputs for the national block-frame control reconciliation and estate.

Every artifact is parsed into trusted, immutable records here so the
reconciliation and the estate never re-check raw strings.  A malformed input
raises :class:`InputError` at this boundary instead of degrading quietly
downstream.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from ..rsyc_front_end.front_end import FrontEndError, raw_volume

FIRST_AGE = 1
LAST_AGE = 200
CURVE_LENGTH = LAST_AGE - FIRST_AGE + 1

# Backbone 2.3 reconciles at age 100 and reports the age-wise residual at the
# 2026-11-18 tile-disaggregation test ages.
RECONCILIATION_AGES: tuple[int, ...] = (50, 100, 150)
CONTROL_AGE = 100

# Backbone 2.2 rule 7: the RSYC operational range is 1-150 years.  Nothing is
# extrapolated past it; a block above the range is evaluated at the bound and
# flagged.
OPERATIONAL_MAX_AGE = 150

SCANFI_CLASSES: tuple[str, ...] = (
    "blackSpruce",
    "balsamFir",
    "jackPine",
    "lodgepolePine",
    "ponderosaPine",
    "douglasFir",
    "tamarack",
    "whiteRedPine",
    "broadleaf",
    "otherConiferous",
)

CELL_COLUMNS: tuple[str, ...] = (
    "block_id",
    "tile_id",
    "province",
    "ecodistrict_id",
    "ecodistrict_status",
    "age",
    "area_ha",
    "weight_source",
    *(f"species_share_{name}" for name in SCANFI_CLASSES),
)

BLOCK_COLUMNS: tuple[str, ...] = (
    "block_id",
    "province",
    "tile_id",
    "ecodistrict_id",
    "ecodistrict_area_share",
    "ecodistrict_mixed",
    "ecodistrict_unassigned_area_ha",
    "ecodistrict_boundary_cells",
    "age",
    "age_class",
    "area_ha",
    "cell_count",
    "forest_pixels",
    "weight_source",
    "weight_fallback",
    "landcover_group",
)

ECODISTRICT_STATUSES: tuple[str, ...] = ("assigned", "boundary", "unassigned")
UNASSIGNED_ECODISTRICT_ID = 0

OVERLAY_COLUMNS: tuple[str, ...] = (
    "tile_id",
    "ecodistrict_id",
    "province",
    "intersection_area_ha",
    "fraction_of_district_province",
    "fraction_of_tile",
)

TILE_PRODUCTION_LIBRARY_COLUMNS: tuple[str, ...] = (
    "model_id",
    "b1",
    "b2",
    "b3",
    "b4",
)


class InputError(ValueError):
    """Raised when an input artifact violates its expected contract."""


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_columns(present: set[str], required: tuple[str, ...], label: str) -> None:
    missing = sorted(set(required) - present)
    if missing:
        raise InputError(f"{label}: missing required columns {missing}")


def _dictionary(table: Any, name: str, *, label: str) -> tuple[np.ndarray, tuple[str, ...]]:
    """Return integer codes and the dictionary of one arrow dictionary column."""
    column = table.column(name).combine_chunks()
    if hasattr(column, "num_chunks"):
        if column.num_chunks == 0:
            raise InputError(f"{label}:{name} has no chunks")
        column = column.chunk(0)
    if not hasattr(column, "dictionary"):
        raise InputError(f"{label}:{name} is not dictionary-encoded")
    values = tuple(str(value) for value in column.dictionary.to_pylist())
    codes = column.indices.to_numpy(zero_copy_only=False).astype(np.int32, copy=False)
    return codes, values


@dataclass(frozen=True)
class BlockFrameCells:
    """The national block-frame cell table as trusted column arrays."""

    n_cells: int
    block_id: np.ndarray
    tile_codes: np.ndarray
    tiles: tuple[str, ...]
    province_codes: np.ndarray
    provinces: tuple[str, ...]
    ecodistrict_id: np.ndarray
    status_codes: np.ndarray
    statuses: tuple[str, ...]
    age: np.ndarray
    area_ha: np.ndarray
    weight_source_codes: np.ndarray
    weight_sources: tuple[str, ...]
    species_share: np.ndarray  # (n_cells, n_classes) float64

    @property
    def species_area(self) -> np.ndarray:
        """Return the per-cell SCANFI species area in hectares."""
        return self.species_share * self.area_ha[:, np.newaxis]

    def status_mask(self, status: str) -> np.ndarray:
        """Return a boolean mask for one ecodistrict assignment status."""
        if status not in self.statuses:
            raise InputError(f"unknown ecodistrict status {status!r}")
        return self.status_codes == self.statuses.index(status)


@dataclass(frozen=True)
class BlockFrameBlocks:
    """The national block-frame block table as trusted column arrays."""

    n_blocks: int
    block_id: np.ndarray
    tile_codes: np.ndarray
    tiles: tuple[str, ...]
    province_codes: np.ndarray
    provinces: tuple[str, ...]
    ecodistrict_id: np.ndarray
    ecodistrict_area_share: np.ndarray
    ecodistrict_mixed: np.ndarray
    ecodistrict_unassigned_area_ha: np.ndarray
    ecodistrict_boundary_cells: np.ndarray
    age: np.ndarray
    age_class: np.ndarray
    area_ha: np.ndarray
    cell_count: np.ndarray
    forest_pixels: np.ndarray
    weight_source_codes: np.ndarray
    weight_sources: tuple[str, ...]
    weight_fallback: np.ndarray
    landcover_group_codes: np.ndarray
    landcover_groups: tuple[str, ...]


@dataclass(frozen=True)
class CurveSet:
    """One published curve collection with its per-curve evidence attributes.

    ``values`` holds the layer's own curve per row: the front-end **chosen**
    curve for the tile control, and the **raw** RSYC curve for the ecodistrict
    composition, which is carried as a raw relative pattern and never
    front-ended.
    """

    keys: tuple[tuple[Any, ...], ...]
    lookup: dict[tuple[Any, ...], int]
    values: np.ndarray  # (n_curves, CURVE_LENGTH) float64
    cell_key: tuple[str, ...]
    model_id: tuple[str, ...]
    evidence_tier: tuple[str, ...]
    selected_level: tuple[str, ...]
    backbone_evidence_tier: tuple[str, ...]
    species: tuple[str, ...]
    species_kind: tuple[str, ...]
    species_group: tuple[str, ...]
    model_group: tuple[str, ...]
    status: tuple[str, ...]
    checks_all_pass: np.ndarray
    source_label: str

    def __len__(self) -> int:
        return len(self.keys)

    def index(self, key: tuple[Any, ...]) -> int:
        position = self.lookup.get(key)
        if position is None:
            raise InputError(f"{self.source_label}: no curve for key {key}")
        return position


@dataclass(frozen=True)
class TileProductionLibrary:
    """The raw RSYC curve of every published tile model, keyed by model id.

    The tile production library is the coefficient source of the tile layer, so
    a raw control curve is recovered from it by ``model_id`` and never from the
    front end, whose ``raw_volume`` is rounded to one decimal place for the
    ``accepted_1dp`` entries.
    """

    raw_by_model: dict[str, np.ndarray]  # model_id -> (CURVE_LENGTH,) float64

    def raw(self, model_id: str) -> np.ndarray:
        """Return the raw curve of one model evaluated at ages 1-200.

        A copy is returned so a caller can never mutate the parsed library.
        """
        curve = self.raw_by_model.get(model_id)
        if curve is None:
            raise InputError(f"tile production library has no model {model_id!r}")
        return curve.copy()


@dataclass(frozen=True)
class OverlayRow:
    """One tile x ecodistrict x province intersection row."""

    tile_id: str
    ecodistrict_id: int
    province: str
    intersection_area_ha: float
    fraction_of_district_province: float
    fraction_of_tile: float


def load_block_frame_cells(path: Path) -> BlockFrameCells:
    """Parse the national block-frame cell table."""
    if not Path(path).is_file():
        raise InputError(f"missing block-frame cell table: {path}")
    table = pq.read_table(path, columns=list(CELL_COLUMNS))
    _require_columns(set(table.schema.names), CELL_COLUMNS, str(path))
    if table.num_rows == 0:
        raise InputError(f"{path}: no cell rows")

    tile_codes, tiles = _dictionary(table, "tile_id", label=str(path))
    province_codes, provinces = _dictionary(table, "province", label=str(path))
    status_codes, statuses = _dictionary(
        table, "ecodistrict_status", label=str(path)
    )
    weight_codes, weight_sources = _dictionary(
        table, "weight_source", label=str(path)
    )
    unknown = sorted(set(statuses) - set(ECODISTRICT_STATUSES))
    if unknown:
        raise InputError(f"{path}: unknown ecodistrict status values {unknown}")

    area_ha = table.column("area_ha").to_numpy(zero_copy_only=False).astype(np.float64)
    if not np.all(np.isfinite(area_ha)) or np.any(area_ha < 0.0):
        raise InputError(f"{path}: area_ha must be finite and non-negative")
    age = table.column("age").to_numpy(zero_copy_only=False).astype(np.int64)
    if np.any(age < FIRST_AGE):
        raise InputError(f"{path}: age below {FIRST_AGE}")

    shares = np.empty((table.num_rows, len(SCANFI_CLASSES)), dtype=np.float64)
    for position, name in enumerate(SCANFI_CLASSES):
        column = table.column(f"species_share_{name}")
        shares[:, position] = column.to_numpy(zero_copy_only=False)
    if not np.all(np.isfinite(shares)) or np.any(shares < 0.0):
        raise InputError(f"{path}: species shares must be finite and non-negative")

    return BlockFrameCells(
        n_cells=table.num_rows,
        block_id=table.column("block_id").to_numpy(zero_copy_only=False).astype(np.int64),
        tile_codes=tile_codes,
        tiles=tiles,
        province_codes=province_codes,
        provinces=provinces,
        ecodistrict_id=table.column("ecodistrict_id")
        .to_numpy(zero_copy_only=False)
        .astype(np.int32),
        status_codes=status_codes,
        statuses=statuses,
        age=age,
        area_ha=area_ha,
        weight_source_codes=weight_codes,
        weight_sources=weight_sources,
        species_share=shares,
    )


def load_block_frame_blocks(path: Path) -> BlockFrameBlocks:
    """Parse the national block-frame block table."""
    if not Path(path).is_file():
        raise InputError(f"missing block-frame block table: {path}")
    table = pq.read_table(path, columns=list(BLOCK_COLUMNS))
    _require_columns(set(table.schema.names), BLOCK_COLUMNS, str(path))
    if table.num_rows == 0:
        raise InputError(f"{path}: no block rows")

    tile_codes, tiles = _dictionary(table, "tile_id", label=str(path))
    province_codes, provinces = _dictionary(table, "province", label=str(path))
    weight_codes, weight_sources = _dictionary(
        table, "weight_source", label=str(path)
    )
    group_codes, groups = _dictionary(
        table, "landcover_group", label=str(path)
    )

    def numeric(name: str, dtype: Any) -> np.ndarray:
        return table.column(name).to_numpy(zero_copy_only=False).astype(dtype)

    return BlockFrameBlocks(
        n_blocks=table.num_rows,
        block_id=numeric("block_id", np.int64),
        tile_codes=tile_codes,
        tiles=tiles,
        province_codes=province_codes,
        provinces=provinces,
        ecodistrict_id=numeric("ecodistrict_id", np.int32),
        ecodistrict_area_share=numeric("ecodistrict_area_share", np.float64),
        ecodistrict_mixed=numeric("ecodistrict_mixed", bool),
        ecodistrict_unassigned_area_ha=numeric(
            "ecodistrict_unassigned_area_ha", np.float64
        ),
        ecodistrict_boundary_cells=numeric("ecodistrict_boundary_cells", np.int32),
        age=numeric("age", np.float64),
        age_class=numeric("age_class", np.int32),
        area_ha=numeric("area_ha", np.float64),
        cell_count=numeric("cell_count", np.int32),
        forest_pixels=numeric("forest_pixels", np.int64),
        weight_source_codes=weight_codes,
        weight_sources=weight_sources,
        weight_fallback=numeric("weight_fallback", bool),
        landcover_group_codes=group_codes,
        landcover_groups=groups,
    )


def _load_curve_payload(path: Path) -> tuple[Any, dict[str, dict[str, Any]]]:
    if not Path(path).is_file():
        raise InputError(f"missing curve dataset: {path}")
    with Path(path).open(encoding="utf-8") as handle:
        payload = json.load(handle)
    curves = payload.get("curves")
    if not isinstance(curves, dict) or not curves:
        raise InputError(f"{path}: no curves object")
    return payload.get("ages"), curves


def _curve_matrix(
    curves: dict[str, dict[str, Any]], ages: Any, *, field: str, label: str
) -> np.ndarray:
    if ages != [FIRST_AGE, LAST_AGE]:
        raise InputError(f"{label}: unsupported age axis {ages!r}")
    matrix = np.empty((len(curves), CURVE_LENGTH), dtype=np.float64)
    for position, (cell_key, entry) in enumerate(curves.items()):
        values = entry.get(field)
        if not isinstance(values, list) or len(values) != CURVE_LENGTH:
            raise InputError(
                f"{label}: {cell_key} {field} must hold {CURVE_LENGTH} ages"
            )
        matrix[position, :] = np.asarray(values, dtype=np.float64)
    if not np.all(np.isfinite(matrix)):
        raise InputError(f"{label}: {field} holds a non-finite value")
    if np.any(matrix[:, RECONCILIATION_AGES[0] - FIRST_AGE :] <= 0.0):
        raise InputError(
            f"{label}: {field} must be positive at and after age "
            f"{RECONCILIATION_AGES[0]}"
        )
    return matrix


def load_control_curves(path: Path) -> CurveSet:
    """Parse the published tile front end into one curve per control cell."""
    ages, curves = _load_curve_payload(path)
    label = str(path)
    values = _curve_matrix(curves, ages, field="chosen_volume", label=label)
    keys: list[tuple[Any, ...]] = []
    lookup: dict[tuple[Any, ...], int] = {}
    cell_key: list[str] = []
    model_id: list[str] = []
    evidence_tier: list[str] = []
    species: list[str] = []
    species_kind: list[str] = []
    species_group: list[str] = []
    model_group: list[str] = []
    status: list[str] = []
    checks: list[bool] = []
    for position, (name, entry) in enumerate(curves.items()):
        if entry["cell_key"] != name:
            raise InputError(f"{label}: cell key mismatch for {name!r}")
        key = (str(entry["tile_id"]), str(entry["province"]), str(entry["species"]))
        if key in lookup:
            raise InputError(f"{label}: duplicate control cell {key}")
        lookup[key] = position
        keys.append(key)
        cell_key.append(str(entry["cell_key"]))
        model_id.append(str(entry["model_id"]))
        evidence_tier.append(str(entry["evidence_tier"]))
        species.append(str(entry["species"]))
        species_kind.append(str(entry["species_kind"]))
        species_group.append(str(entry["species_group"]))
        model_group.append(str(entry["model_group"]))
        status.append(str(entry["status"]))
        checks.append(bool(entry["checks"]["all_pass"]))
    return CurveSet(
        keys=tuple(keys),
        lookup=lookup,
        values=values,
        cell_key=tuple(cell_key),
        model_id=tuple(model_id),
        evidence_tier=tuple(evidence_tier),
        selected_level=tuple("tile" for _ in keys),
        backbone_evidence_tier=tuple(evidence_tier),
        species=tuple(species),
        species_kind=tuple(species_kind),
        species_group=tuple(species_group),
        model_group=tuple(model_group),
        status=tuple(status),
        checks_all_pass=np.asarray(checks, dtype=bool),
        source_label="tile_front_end",
    )


def load_composition_curves(path: Path) -> CurveSet:
    """Parse the published ecodistrict composition into its raw curves.

    The composition is carried as a **raw** relative pattern: the published
    front-ended curve of this layer is never used, so the composition inherits
    the tile front end's ``p``, ``s``, and ``J`` instead of carrying its own.
    """
    ages, curves = _load_curve_payload(path)
    label = str(path)
    values = _curve_matrix(curves, ages, field="raw_volume", label=label)
    keys: list[tuple[Any, ...]] = []
    lookup: dict[tuple[Any, ...], int] = {}
    cell_key: list[str] = []
    model_id: list[str] = []
    evidence_tier: list[str] = []
    selected_level: list[str] = []
    backbone_tier: list[str] = []
    species: list[str] = []
    species_kind: list[str] = []
    species_group: list[str] = []
    model_group: list[str] = []
    status: list[str] = []
    checks: list[bool] = []
    for position, (name, entry) in enumerate(curves.items()):
        if entry["cell_key"] != name:
            raise InputError(f"{label}: cell key mismatch for {name!r}")
        source = entry["source"]
        key = (
            int(entry["ecodistrict_id"]),
            str(entry["province"]),
            str(entry["target_species"]),
        )
        if key in lookup:
            raise InputError(f"{label}: duplicate composition key {key}")
        lookup[key] = position
        keys.append(key)
        cell_key.append(str(entry["cell_key"]))
        model_id.append(str(source["model_id"]))
        evidence_tier.append(str(source["evidence_tier"]))
        selected_level.append(str(source["selected_level"]))
        backbone_tier.append(str(source["backbone_evidence_tier"]))
        species.append(str(entry["target_species"]))
        species_kind.append(str(entry["species_kind"]))
        species_group.append(str(entry["species_group"]))
        model_group.append(str(source["source_kind"]))
        status.append(str(entry["status"]))
        checks.append(bool(entry["checks"]["all_pass"]))
    return CurveSet(
        keys=tuple(keys),
        lookup=lookup,
        values=values,
        cell_key=tuple(cell_key),
        model_id=tuple(model_id),
        evidence_tier=tuple(evidence_tier),
        selected_level=tuple(selected_level),
        backbone_evidence_tier=tuple(backbone_tier),
        species=tuple(species),
        species_kind=tuple(species_kind),
        species_group=tuple(species_group),
        model_group=tuple(model_group),
        status=tuple(status),
        checks_all_pass=np.asarray(checks, dtype=bool),
        source_label="ecodistrict_raw",
    )


def load_tile_production_library(path: Path) -> TileProductionLibrary:
    """Parse the published tile production library into raw curves by model id.

    One ``model_id`` may be published under many tile x province x species
    cells; every publication of one model must carry the same coefficients, or
    the raw control curve of that model would be ambiguous.
    """
    if not Path(path).is_file():
        raise InputError(f"missing tile production library: {path}")
    import csv

    coefficients: dict[str, tuple[float, float, float, float]] = {}
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = sorted(
            set(TILE_PRODUCTION_LIBRARY_COLUMNS) - set(reader.fieldnames or ())
        )
        if missing:
            raise InputError(f"{path}: missing required columns {missing}")
        for row in reader:
            model_id = str(row["model_id"])
            values = tuple(float(row[name]) for name in ("b1", "b2", "b3", "b4"))
            previous = coefficients.setdefault(model_id, values)
            if previous != values:
                raise InputError(
                    f"{path}: model {model_id!r} is published with two "
                    f"coefficient sets {previous} and {values}"
                )
    if not coefficients:
        raise InputError(f"{path}: no tile production library rows")

    raw_by_model: dict[str, np.ndarray] = {}
    for model_id, (b1, b2, b3, b4) in coefficients.items():
        try:
            raw_by_model[model_id] = raw_volume(b1, b2, b3, b4, model_id=model_id)
        except FrontEndError as error:
            raise InputError(f"{path}: {error}") from error
    return TileProductionLibrary(raw_by_model=raw_by_model)


def raw_control_matrix(library: TileProductionLibrary, control: CurveSet) -> np.ndarray:
    """Return the raw curve of every published control curve, aligned by row.

    The raw curve is recovered from the tile production library by the model id
    the control front end publishes, so the reconciliation divides by the raw
    curve of exactly the model it selected as the control.
    """
    matrix = np.empty((len(control), CURVE_LENGTH), dtype=np.float64)
    for position, model_id in enumerate(control.model_id):
        matrix[position, :] = library.raw(model_id)
    return matrix


def load_composition_metadata(path: Path) -> dict[tuple[int, str, str], dict[str, Any]]:
    """Parse the composition metadata into one record per composition cell key.

    The record carries the SCANFI class, the allocation fraction, and the
    documented area basis, which together define how a block-frame SCANFI class
    resolves to RSYC species inside one ecodistrict x province unit.
    """
    if not Path(path).is_file():
        raise InputError(f"missing composition metadata: {path}")
    import csv

    records: dict[tuple[int, str, str], dict[str, Any]] = {}
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {
            "cell_key",
            "ecodistrict_id",
            "province",
            "target_species",
            "scanfi_class",
            "allocation_fraction",
            "basis",
            "confidence",
            "selected_level",
            "evidence_tier",
            "backbone_evidence_tier",
            "model_id",
            "species_group",
        }
        missing = sorted(required - set(reader.fieldnames or ()))
        if missing:
            raise InputError(f"{path}: missing required columns {missing}")
        for row in reader:
            fraction = float(row["allocation_fraction"])
            if not isfinite(fraction) or not 0.0 < fraction <= 1.0:
                raise InputError(
                    f"{path}: allocation_fraction outside (0, 1] for "
                    f"{row['cell_key']!r}"
                )
            key = (
                int(row["ecodistrict_id"]),
                str(row["province"]),
                str(row["target_species"]),
            )
            if key in records:
                raise InputError(f"{path}: duplicate composition metadata key {key}")
            records[key] = {
                "cell_key": str(row["cell_key"]),
                "scanfi_class": str(row["scanfi_class"]),
                "allocation_fraction": fraction,
                "basis": str(row["basis"]),
                "confidence": str(row["confidence"]),
                "selected_level": str(row["selected_level"]),
                "evidence_tier": str(row["evidence_tier"]),
                "backbone_evidence_tier": str(row["backbone_evidence_tier"]),
                "model_id": str(row["model_id"]),
                "species_group": str(row["species_group"]),
            }
    if not records:
        raise InputError(f"{path}: no composition metadata rows")
    return records


def load_overlay(path: Path) -> tuple[OverlayRow, ...]:
    """Parse the published tile x ecodistrict x province overlay."""
    if not Path(path).is_file():
        raise InputError(f"missing tile overlay: {path}")
    import csv

    rows: list[OverlayRow] = []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = sorted(set(OVERLAY_COLUMNS) - set(reader.fieldnames or ()))
        if missing:
            raise InputError(f"{path}: missing required columns {missing}")
        for row in reader:
            fraction = float(row["fraction_of_district_province"])
            if not isfinite(fraction) or not 0.0 <= fraction <= 1.0:
                raise InputError(
                    f"{path}: fraction_of_district_province outside [0, 1] "
                    f"({row['fraction_of_district_province']!r})"
                )
            rows.append(
                OverlayRow(
                    tile_id=str(row["tile_id"]),
                    ecodistrict_id=int(row["ecodistrict_id"]),
                    province=str(row["province"]),
                    intersection_area_ha=float(row["intersection_area_ha"]),
                    fraction_of_district_province=fraction,
                    fraction_of_tile=float(row["fraction_of_tile"]),
                )
            )
    if not rows:
        raise InputError(f"{path}: no overlay rows")
    return tuple(rows)
