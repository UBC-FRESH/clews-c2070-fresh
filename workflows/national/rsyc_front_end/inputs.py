"""Parsed inputs and exact BC/QC reuse maps for the national front end."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .front_end import AGES

LIBRARY_KEYS = ("model_id", "tile_id", "province", "species")
CELL_COLUMNS = frozenset(
    {
        "cell_key",
        "model_id",
        "tile_id",
        "province",
        "species",
        "species_kind",
        "model_group",
        "evidence_tier",
        "b1",
        "b2",
        "b3",
        "b4",
    }
)
METADATA_COLUMNS = frozenset(
    {
        "model_id",
        "tile_id",
        "province",
        "species",
        "species_group",
        "tile_ecozone",
        "tile_ecoprovince",
        "cmai_raw",
        "cmai_age_raw",
        "cmai_age_transformed",
    }
)
EXPECTED_NATIONAL_CELLS = 3_948
EXPECTED_BC_CURVES = 485
EXPECTED_QC_CURVES = 674
FINAL_LAYER_IDENTITY_TOL = 1e-6


class InputError(ValueError):
    """Raised when an input artifact violates its expected contract."""


@dataclass(frozen=True)
class Cell:
    """One parsed national tile x province x species cell."""

    cell_key: str
    model_id: str
    tile_id: str
    province: str
    species: str
    species_kind: str
    model_group: str
    evidence_tier: str
    b1: float
    b2: float
    b3: float
    b4: float
    species_group: str
    tile_ecozone: str
    tile_ecoprovince: str
    prior_cmai_age_transformed: float
    prior_cmai_age_raw: float
    prior_cmai_value: float

    @property
    def mapping_key(self) -> tuple[str, str]:
        return (self.tile_id, self.species)


@dataclass(frozen=True)
class AcceptedCurve:
    """A retained BC or QC front-ended curve."""

    source: str
    uid: str
    tile_id: str
    species: str
    raw: tuple[float, ...]
    chosen: tuple[float, ...]
    target_age: int
    p: float | None
    s: float
    J: int
    q: float
    construction: str
    c2_gap_at_J: float
    inflections: int
    raw_backend_exact: bool
    accepted_valid: bool
    accepted_status: str


@dataclass(frozen=True)
class AcceptedMap:
    """Exact (tile, species) reuse map and its coverage accounting."""

    source: str
    by_key: dict[tuple[str, str], AcceptedCurve]
    total: int
    duplicate_keys: tuple[str, ...]
    missing_uid_in_curves: tuple[str, ...]
    also_in_final_layer: int
    not_in_final_layer: int
    final_layer_mismatches: tuple[str, ...]


@dataclass(frozen=True)
class Target:
    """Resolved CMAI-age target for one cell."""

    age: float
    source: str
    detail: str
    prior_age: float
    fallback_reason: str | None


def _require_columns(frame: pd.DataFrame, required: frozenset[str], label: str) -> None:
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise InputError(f"{label} missing columns: {', '.join(missing)}")


def _text(value: Any, label: str) -> str:
    text = "" if pd.isna(value) else str(value).strip()
    if not text:
        raise InputError(f"{label} contains an empty value")
    return text


def _clean_geo(value: Any, tile_id: str) -> str:
    """Repair a few source metadata cells that contain a pandas Series repr."""
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if "\n" not in text:
        return text
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line or line.startswith("Name:"):
            continue
        parts = line.split()
        if parts and parts[0] == tile_id and len(parts) > 1:
            return " ".join(parts[1:])
        return line
    return text


def _require_complete_map(
    source: str,
    by_key: dict[tuple[str, str], AcceptedCurve],
    total: int,
    expected: int,
    missing: list[str],
) -> None:
    """Fail loudly unless every accepted UID produced one reuse row."""
    if missing:
        raise InputError(
            f"{source.upper()} accepted curves missing {len(missing)} UIDs: "
            f"{missing[:10]}"
        )
    if len(by_key) != total or len(by_key) != expected:
        raise InputError(
            f"{source.upper()} accepted map covers {len(by_key)} of {total} "
            f"curves; expected an exact {expected}/{expected} mapping"
        )


def _require_final_layer_identity(
    source: str,
    chosen_by_uid: dict[str, tuple[float, ...]],
    final_curves: dict[str, Any],
) -> int:
    """Compare every overlapping final-layer chosen array; return the count."""
    identical = 0
    mismatches: list[str] = []
    for uid, chosen in chosen_by_uid.items():
        final_record = final_curves.get(uid)
        if final_record is None:
            continue
        final_chosen = np.asarray(final_record.get("chosen"), dtype=float)
        if final_chosen.shape != AGES.shape:
            raise InputError(
                f"{source} final layer uid {uid}: chosen is not a 200-point curve"
            )
        if not np.allclose(
            final_chosen,
            np.asarray(chosen),
            rtol=0.0,
            atol=FINAL_LAYER_IDENTITY_TOL,
        ):
            mismatches.append(uid)
        else:
            identical += 1
    if mismatches:
        raise InputError(
            f"{source} final layer chosen arrays differ for accepted UIDs: "
            f"{mismatches[:10]}"
        )
    return identical


def load_cells(library_path: Path, metadata_path: Path) -> list[Cell]:
    """Load the national library and its transform prior, keeping every row."""
    library = pd.read_csv(
        library_path,
        dtype={
            "cell_key": str,
            "model_id": str,
            "tile_id": str,
            "province": str,
            "species": str,
            "species_kind": str,
            "model_group": str,
            "evidence_tier": str,
        },
        low_memory=False,
    )
    _require_columns(library, CELL_COLUMNS, "national library")
    if len(library) != EXPECTED_NATIONAL_CELLS:
        raise InputError(
            f"national library has {len(library)} rows, "
            f"expected {EXPECTED_NATIONAL_CELLS}"
        )
    if library["cell_key"].duplicated().any():
        raise InputError("national library cell_key is not unique")
    if library[["b1", "b2", "b3", "b4"]].isna().any().any():
        raise InputError("national library contains missing RSYC coefficients")
    coefficients = library[["b1", "b2", "b3", "b4"]].to_numpy(dtype=float)
    if not np.isfinite(coefficients).all():
        raise InputError("national library contains non-finite coefficients")
    if (library[["b1", "b2", "b3"]].to_numpy(dtype=float) <= 0.0).any():
        raise InputError("national library contains non-positive b1/b2/b3")

    metadata = pd.read_csv(
        metadata_path,
        dtype={
            "model_id": str,
            "tile_id": str,
            "province": str,
            "species": str,
            "species_group": str,
        },
        low_memory=False,
    )
    _require_columns(metadata, METADATA_COLUMNS, "national transform metadata")
    if metadata.duplicated(list(LIBRARY_KEYS)).any():
        raise InputError("national transform metadata key is not unique")

    merged = library.merge(
        metadata[
            [
                *LIBRARY_KEYS,
                "species_group",
                "tile_ecozone",
                "tile_ecoprovince",
                "cmai_raw",
                "cmai_age_raw",
                "cmai_age_transformed",
            ]
        ],
        on=list(LIBRARY_KEYS),
        how="outer",
        indicator=True,
    )
    unmatched = merged.loc[merged["_merge"] != "both"]
    if not unmatched.empty:
        raise InputError(
            "library/metadata keys do not match: "
            f"{int((unmatched['_merge'] == 'left_only').sum())} library-only, "
            f"{int((unmatched['_merge'] == 'right_only').sum())} metadata-only"
        )
    if merged["cmai_age_transformed"].isna().any():
        raise InputError("national transform metadata contains missing CMAI targets")

    cells: list[Cell] = []
    for row in merged.to_dict("records"):
        tile_id = _text(row["tile_id"], "tile_id")
        group = "" if pd.isna(row["species_group"]) else str(row["species_group"]).strip()
        if not group:
            raise InputError(f"missing species_group for {row['cell_key']}")
        ecozone = _clean_geo(row["tile_ecozone"], tile_id)
        ecoprovince = _clean_geo(row["tile_ecoprovince"], tile_id)
        cells.append(
            Cell(
                cell_key=_text(row["cell_key"], "cell_key"),
                model_id=_text(row["model_id"], "model_id"),
                tile_id=tile_id,
                province=_text(row["province"], "province"),
                species=_text(row["species"], "species"),
                species_kind=_text(row["species_kind"], "species_kind"),
                model_group=_text(row["model_group"], "model_group"),
                evidence_tier=_text(row["evidence_tier"], "evidence_tier"),
                b1=float(row["b1"]),
                b2=float(row["b2"]),
                b3=float(row["b3"]),
                b4=float(row["b4"]),
                species_group=group,
                tile_ecozone=ecozone,
                tile_ecoprovince=ecoprovince,
                prior_cmai_age_transformed=float(row["cmai_age_transformed"]),
                prior_cmai_age_raw=float(row["cmai_age_raw"]),
                prior_cmai_value=float(row["cmai_raw"]),
            )
        )
    return sorted(cells, key=lambda cell: cell.cell_key)


def _dated_curve(record: dict[str, Any], label: str) -> tuple[np.ndarray, np.ndarray]:
    raw = np.asarray(record.get("raw"), dtype=float)
    chosen = np.asarray(record.get("chosen"), dtype=float)
    if raw.shape != AGES.shape or chosen.shape != AGES.shape:
        raise InputError(f"{label}: raw/chosen is not a 200-point curve")
    if not np.isfinite(raw).all() or not np.isfinite(chosen).all():
        raise InputError(f"{label}: non-finite curve values")
    if (raw < 0.0).any() or (chosen < 0.0).any():
        raise InputError(f"{label}: negative curve values")
    return raw, chosen


def load_bc_accepted(
    map_path: Path,
    curves_path: Path,
    checks_path: Path,
    final_layer_path: Path,
) -> AcceptedMap:
    """Load the frozen 485-curve BC delivery and its exact tile/species map."""
    mapping = pd.read_csv(map_path, dtype={"uid": str, "tile": str, "species": str})
    required = {"uid", "tile", "species"}
    if not required.issubset(mapping.columns):
        raise InputError(f"BC map missing columns: {sorted(required - set(mapping.columns))}")
    if len(mapping) != EXPECTED_BC_CURVES:
        raise InputError(
            f"BC map has {len(mapping)} rows, expected {EXPECTED_BC_CURVES}"
        )
    if mapping["uid"].duplicated().any():
        raise InputError("BC map uid is not unique")
    if mapping.duplicated(["tile", "species"]).any():
        duplicates = mapping.loc[
            mapping.duplicated(["tile", "species"]), ["tile", "species"]
        ]
        raise InputError(
            "BC map tile/species is ambiguous: "
            f"{duplicates.head(5).to_dict('records')}"
        )

    curve_payload = json.loads(curves_path.read_text())
    curves = curve_payload.get("curves")
    if not isinstance(curves, dict):
        raise InputError("BC curves payload has no curves object")
    if len(curves) != EXPECTED_BC_CURVES:
        raise InputError(
            f"BC curves payload has {len(curves)} curves, expected {EXPECTED_BC_CURVES}"
        )
    checks_payload = json.loads(checks_path.read_text())
    checks = checks_payload.get("curves")
    if not isinstance(checks, dict):
        raise InputError("BC checks payload has no curves object")
    if set(checks) != set(curves):
        raise InputError("BC checks and curve UIDs do not match")

    final_layer: Any = json.loads(final_layer_path.read_text())
    final_curves = final_layer.get("curves")
    if not isinstance(final_curves, dict):
        raise InputError("BC final layer has no curves object")

    by_key: dict[tuple[str, str], AcceptedCurve] = {}
    missing_uids: list[str] = []
    for row in mapping.to_dict("records"):
        uid = _text(row["uid"], "BC uid")
        tile = _text(row["tile"], "BC tile")
        species = _text(row["species"], "BC species")
        record = curves.get(uid)
        if record is None:
            missing_uids.append(uid)
            continue
        raw, chosen = _dated_curve(record, f"BC uid {uid}")
        stored_age = int(record["CMAI_age"])
        recomputed_age = int(np.argmax(chosen / AGES)) + 1
        if stored_age != recomputed_age:
            raise InputError(
                f"BC uid {uid}: stored CMAI age {stored_age} != {recomputed_age}"
            )
        check = checks[uid]
        by_key[(tile, species)] = AcceptedCurve(
            source="bc",
            uid=uid,
            tile_id=tile,
            species=species,
            raw=tuple(float(value) for value in raw),
            chosen=tuple(float(value) for value in chosen),
            target_age=recomputed_age,
            p=1.0,
            s=float(check["s"]),
            J=int(check["J"]),
            q=1.0,
            construction="accepted_bc_smoothstep_p1",
            c2_gap_at_J=float(check["c2_gap_at_j"]),
            inflections=int(check["total_infl"]),
            raw_backend_exact=bool(check["raw_backend_exact"]),
            accepted_valid=check.get("status") in {"geometry_valid", "valid", "pass"},
            accepted_status=str(check.get("status")),
        )

    _require_complete_map(
        "bc", by_key, len(mapping), EXPECTED_BC_CURVES, missing_uids
    )
    final_layer_identical = _require_final_layer_identity(
        "BC",
        {curve.uid: curve.chosen for curve in by_key.values()},
        final_curves,
    )

    return AcceptedMap(
        source="bc",
        by_key=by_key,
        total=len(mapping),
        duplicate_keys=(),
        missing_uid_in_curves=tuple(missing_uids),
        also_in_final_layer=final_layer_identical,
        not_in_final_layer=len(by_key) - final_layer_identical,
        final_layer_mismatches=(),
    )


def load_qc_accepted(
    crosswalk_path: Path,
    curves_path: Path,
    metrics_path: Path,
) -> AcceptedMap:
    """Load the accepted 674-curve QC tail closure and its exact tile/species map."""
    crosswalk = pd.read_csv(
        crosswalk_path, dtype={"uid": str, "tile_id": str, "species": str}
    )
    required = {"uid", "tile_id", "species"}
    if not required.issubset(crosswalk.columns):
        raise InputError(
            "QC crosswalk missing columns: "
            f"{sorted(required - set(crosswalk.columns))}"
        )
    if len(crosswalk) != EXPECTED_QC_CURVES:
        raise InputError(
            f"QC crosswalk has {len(crosswalk)} rows, expected {EXPECTED_QC_CURVES}"
        )
    if crosswalk["uid"].duplicated().any():
        raise InputError("QC crosswalk uid is not unique")
    if crosswalk.duplicated(["tile_id", "species"]).any():
        duplicates = crosswalk.loc[
            crosswalk.duplicated(["tile_id", "species"]), ["tile_id", "species"]
        ]
        raise InputError(
            "QC crosswalk tile/species is ambiguous: "
            f"{duplicates.head(5).to_dict('records')}"
        )

    curves_payload = json.loads(curves_path.read_text())
    curves = curves_payload.get("curves")
    if not isinstance(curves, dict):
        raise InputError("QC curves payload has no curves object")
    if len(curves) != EXPECTED_QC_CURVES:
        raise InputError(
            f"QC curves payload has {len(curves)} curves, expected {EXPECTED_QC_CURVES}"
        )
    metrics = pd.read_csv(metrics_path, dtype={"uid": str})
    if len(metrics) != EXPECTED_QC_CURVES or metrics["uid"].nunique() != EXPECTED_QC_CURVES:
        raise InputError("QC metrics is not 674 unique UIDs")
    metrics_by_uid = metrics.set_index("uid").to_dict(orient="index")

    by_key: dict[tuple[str, str], AcceptedCurve] = {}
    missing_uids: list[str] = []
    for row in crosswalk.to_dict("records"):
        uid = _text(row["uid"], "QC uid")
        tile = _text(row["tile_id"], "QC tile")
        species = _text(row["species"], "QC species")
        record = curves.get(uid)
        if record is None:
            missing_uids.append(uid)
            continue
        metric = metrics_by_uid.get(uid)
        if metric is None:
            raise InputError(f"QC uid {uid} has no metrics row")
        raw = np.asarray(record["raw_volume"], dtype=float)
        chosen = np.asarray(record["chosen_volume"], dtype=float)
        if raw.shape != AGES.shape or chosen.shape != AGES.shape:
            raise InputError(f"QC uid {uid}: raw/chosen is not a 200-point curve")
        if not np.isfinite(raw).all() or not np.isfinite(chosen).all():
            raise InputError(f"QC uid {uid}: non-finite curve values")
        stored_age = int(metric["cmai_age_years"])
        recomputed_age = int(np.argmax(chosen / AGES)) + 1
        if stored_age != recomputed_age:
            raise InputError(
                f"QC uid {uid}: stored CMAI age {stored_age} != {recomputed_age}"
            )
        by_key[(tile, species)] = AcceptedCurve(
            source="qc",
            uid=uid,
            tile_id=tile,
            species=species,
            raw=tuple(float(value) for value in raw),
            chosen=tuple(float(value) for value in chosen),
            target_age=recomputed_age,
            p=float(metric["p"]),
            s=float(metric["s"]),
            J=int(metric["J"]),
            q=float(metric["q"]),
            construction=str(metric["construction"]),
            c2_gap_at_J=float(metric["c2_gap_at_J"]),
            inflections=int(metric["inflections"]),
            raw_backend_exact=bool(metric["raw_exact"]),
            accepted_valid=bool(metric["valid"]),
            accepted_status=str(metric["status"]),
        )

    _require_complete_map(
        "qc", by_key, len(crosswalk), EXPECTED_QC_CURVES, missing_uids
    )

    return AcceptedMap(
        source="qc",
        by_key=by_key,
        total=len(crosswalk),
        duplicate_keys=(),
        missing_uid_in_curves=tuple(missing_uids),
        also_in_final_layer=0,
        not_in_final_layer=0,
        final_layer_mismatches=(),
    )


def median_target(values: list[float]) -> float:
    """Finite median, failing loudly on an empty pool."""
    finite = [float(value) for value in values if np.isfinite(float(value))]
    if not finite:
        raise InputError("fallback target pool is empty")
    return float(np.median(finite))


def valid_target(age: float) -> bool:
    """Return whether an age is inside the national target contract."""
    value = float(age)
    return (
        np.isfinite(value)
        and 20.0 <= value <= 200.0
        and value not in {2.0, 20.0, 24.0}
    )


def reject_reason(age: float) -> str:
    """Describe the first target rejection rule that applies."""
    value = float(age)
    if not np.isfinite(value):
        return "non_finite"
    if value < 20.0 or value > 200.0:
        return "outside_20_200"
    if value in {2.0, 20.0, 24.0}:
        return "excluded_age_2_20_24"
    return ""


def compute_fallback_pools(
    cells: list[Cell],
) -> tuple[float, dict[str, float], dict[tuple[str, str], float]]:
    """Median prior targets globally, by species group, and by group x ecozone."""
    global_values: list[float] = []
    group_values: dict[str, list[float]] = {}
    group_eco_values: dict[tuple[str, str], list[float]] = {}
    for cell in cells:
        if not valid_target(cell.prior_cmai_age_transformed):
            continue
        value = cell.prior_cmai_age_transformed
        global_values.append(value)
        group_values.setdefault(cell.species_group, []).append(value)
        if cell.tile_ecozone:
            group_eco_values.setdefault(
                (cell.species_group, cell.tile_ecozone), []
            ).append(value)
    global_median = median_target(global_values)
    group_medians = {
        group: median_target(values) for group, values in group_values.items()
    }
    group_eco_medians = {
        key: median_target(values) for key, values in group_eco_values.items()
    }
    return global_median, group_medians, group_eco_medians
