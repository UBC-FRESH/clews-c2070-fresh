"""Export the read-only RSYC yield-curve explorer for the static portal.

The Yield curves view shows one RSYC tile x province x species curve at a time:
the raw Chapman-Richards volume equation from the national tile library and the
natural 5-parameter transform from ``national_rsyc_transform_natural_v1``.
Every point and every metadata value is read from committed artifacts at export
time; the UI receives only the exported JSON.  Managed-basis curves are not
published as managed curves: the natural transform rebuilds them with natural
donors, and each rebuilt curve carries its source basis for an explicit warning.

Usage:
    .venv/bin/python workflows/ui/export_yield_curves_ui.py
    .venv/bin/python workflows/ui/export_yield_curves_ui.py --check
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any

SCHEMA_VERSION = "yield-curves/1"
ARTIFACT = "ui_yield_curves_v1"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
INDEX_FILE = "index.json"
MANIFEST_FILE = "manifest.json"
PROVINCE_DIR = "province"
PSP_FILE = "psp_bc.json"
PSP_QC_FILE = "psp_qc.json"
NFI_FILE = "nfi_knn_bc.json"
NFI_QC_FILE = "nfi_knn_qc.json"
NFI_ARTIFACT = "ui_yield_curves_nfi_knn_bc_v1"
NFI_QC_ARTIFACT = "ui_yield_curves_nfi_knn_qc_v1"
SCANFI_FILE = "scanfi_2025_bc.json"
SCANFI_QC_FILE = "scanfi_2025_qc.json"
SCANFI_ARTIFACT = "ui_yield_curves_scanfi_2025_bc_v1"
SCANFI_QC_ARTIFACT = "ui_yield_curves_scanfi_2025_qc_v1"
V2_SCHEMA_VERSION = "yield-curves/v2/1"
V2_ARTIFACT = "ui_yield_curves_v2_bc_qc"
V2_FILES = {"BC": "v2_bc.json", "QC": "v2_qc.json"}
V2_CORE_COMMIT_PREFIX = "f7a1540"
V2_EXPECTED = {
    "BC": {"count": 485, "modelled": 311},
    "QC": {"count": 674, "modelled": 148},
}
SANE_SCHEMA_VERSION = "yield-curves/sane/1"
SANE_ARTIFACT = "ui_yield_curves_v_sane_bc_qc_v1"
SANE_FILES = {"BC": "sane_bc.json", "QC": "sane_qc.json"}
CLOUD_FIT_SCHEMA_VERSION = "yield-curves/cloud-fit/1"
CLOUD_FIT_ARTIFACT = "ui_yield_curves_cloud_fit_bc_v1"
CLOUD_FIT_FILE = "cloud_fit_bc.json"

RAW_LIBRARY = Path(
    "data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv"
)
TRANSFORM_DIR = Path("data/derived/national/rsyc_transform_natural_v1")
CURVE_METADATA = TRANSFORM_DIR / "curve_metadata.csv"
TRANSFORMED_CURVES = TRANSFORM_DIR / "transformed_curves.csv"
TRANSFORM_MANIFEST = TRANSFORM_DIR / "manifest.json"
PSP_OBSERVATIONS = Path("tmp/psp_plot_observations.csv")

AGES = tuple(range(1, 201))
EXPECTED_CURVES = 3948
EXPECTED_ROWS = 789600
EXPECTED_PROVINCES = 13
EXPECTED_SPECIES = 12
EXPECTED_RAW_AGE50_TOLERANCE = 0.01
EXPECTED_TRANSFORMED_TOLERANCE = 1e-4

PSP_PROVINCE = "BC"
PSP_SOURCE_ROWS = 23956
PSP_ELIGIBLE_ROWS = 20419
PSP_TILES = 50
PSP_AGE_MIN = 1
PSP_AGE_MAX = 250
PSP_MATURE_AGE_MIN = 120
PSP_MATURE_AGE_MAX = 200
PSP_FALLBACK_MIN_POINTS = 5
PSP_ENVELOPE_RATIO = 1.5
PSP_BASIS = "PSP whole-stem live total (7.5 cm+)"
PSP_BASIS_NOTE = (
    "PSP = whole-stem live total (7.5 cm+), not VDYP merchantable. "
    "Raw RSYC total is the comparable curve."
)
PSP_GROUPS = {"conifer_mixed", "deciduous", "fir", "larch", "pine", "spruce"}

PROVINCE_LABELS = {
    "BC": "British Columbia",
    "AB": "Alberta",
    "SK": "Saskatchewan",
    "MB": "Manitoba",
    "ON": "Ontario",
    "QC": "Quebec",
    "NB": "New Brunswick",
    "NS": "Nova Scotia",
    "PE": "Prince Edward Island",
    "NL": "Newfoundland and Labrador",
    "YT": "Yukon",
    "NT": "Northwest Territories",
    "NU": "Nunavut",
}

LABELS = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "natural_5param_only": True,
    "managed_basis_quarantined": True,
    "official_osecan_changed": False,
    "read_only": True,
}

CAVEATS = {
    "transform": (
        "Transformed curves use BC natural 5-parameter donors only. Managed-basis "
        "source cells are rebuilt with natural donors, not published as managed "
        "curves; curves rebuilt from a managed source carry an explicit warning. "
        "No managed AAC curve is presented as a normal natural curve."
    ),
    "grade": (
        "Model estimate only. Not observed, not policy grade, not a national "
        "claim, and not an official OSeCAN input or change."
    ),
    "raw_range": (
        "Raw RSYC is evaluated at integer ages 1-200 for display. The published "
        "RSYC catalogue operational range is 1-150; ages above 150 are an "
        "extrapolation of the same equation and are shown only for comparison."
    ),
}


class YieldCurveExportError(SystemExit):
    """Raised when a source artifact breaks the yield-curve export contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise YieldCurveExportError("export_yield_curves_ui: " + message)


def _read_csv(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing source CSV: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing source JSON: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise YieldCurveExportError(
            f"export_yield_curves_ui: invalid JSON in {path}: {error}"
        ) from error


def _number(value: str | None, field: str, context: str) -> float:
    if value is None or not str(value).strip():
        raise YieldCurveExportError(f"export_yield_curves_ui: missing {field} in {context}")
    try:
        number = float(value)
    except ValueError as error:
        raise YieldCurveExportError(
            f"export_yield_curves_ui: non-numeric {field} in {context}: {value!r}"
        ) from error
    _require(math.isfinite(number), f"non-finite {field} in {context}")
    return number


def _integer(value: str | None, field: str, context: str) -> int:
    number = _number(value, field, context)
    _require(number.is_integer(), f"non-integer {field} in {context}")
    return int(number)


def _boolean(value: str | None, field: str, context: str) -> bool:
    normalized = str(value or "").strip().lower()
    _require(normalized in {"true", "false"}, f"non-boolean {field} in {context}")
    return normalized == "true"


def _raw_volume(b1: float, b2: float, b3: float, b4: float, age: int) -> float:
    return b1 * math.exp(-b4 * age) * (1.0 - math.exp(-b2 * age)) ** b3


def _curve_summary(volumes: list[float], ages: tuple[int, ...]) -> dict[str, float]:
    cmai_values = [volume / age for volume, age in zip(volumes, ages, strict=True)]
    cmai_index = max(range(len(cmai_values)), key=lambda index: cmai_values[index])
    peak_index = max(range(len(volumes)), key=lambda index: volumes[index])
    return {
        "cmai": cmai_values[cmai_index],
        "cmai_age": float(ages[cmai_index]),
        "peak_age": float(ages[peak_index]),
    }


def _round_volume(value: float) -> float:
    rounded = round(value, 1)
    _require(math.isfinite(rounded) and rounded >= 0.0, f"invalid rounded volume {value}")
    return rounded


def _psp_source_path(root: Path, source: Path | None) -> tuple[Path, str]:
    candidate = Path(source) if source is not None else PSP_OBSERVATIONS
    path = (candidate if candidate.is_absolute() else root / candidate).resolve()
    _require(path.is_file(), f"missing PSP observation CSV: {path}")
    try:
        key = path.relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise YieldCurveExportError(
            "export_yield_curves_ui: the PSP observation CSV must live inside the repository root"
        ) from error
    return path, key


def _psp_bec(row: dict[str, str], context: str) -> str:
    zone = (row.get("bec_zone") or "").strip()
    subzone = (row.get("bec_sbz") or "").strip()
    _require(zone and subzone, f"missing BEC zone/subzone in {context}")
    variant = (row.get("bec_var") or "").strip()
    variant_text = f"{_number(variant, 'bec_var', context):.1f}" if variant else ""
    label = f"{zone}{subzone}{variant_text}"
    source_label = (row.get("bec_label") or "").strip()
    _require(label == source_label, f"BEC label mismatch in {context}: {label!r} != {source_label!r}")
    return label


def _psp_tsa(row: dict[str, str], context: str) -> str:
    value = _number(row.get("tsa"), "tsa", context)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def _psp_optional_volume(row: dict[str, str], field: str, context: str) -> float | None:
    raw = (row.get(field) or "").strip()
    if not raw:
        return None
    value = _number(raw, field, context)
    _require(value >= 0.0, f"negative {field} in {context}")
    return float(_round_volume(value))


def _build_psp_payload(
    root: Path, source: Path | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    path, source_key = _psp_source_path(root, source)
    rows = _read_csv(path)
    _require(len(rows) == PSP_SOURCE_ROWS, f"PSP source must carry {PSP_SOURCE_ROWS} visits")

    bc_tiles = {
        row["tile_id"]
        for row in _read_csv(root / CURVE_METADATA)
        if row["province"] == PSP_PROVINCE
    }
    _require(len(bc_tiles) > 0, "BC curve metadata is missing tile identifiers")

    points: list[dict[str, Any]] = []
    seen_visits: set[tuple[str, int]] = set()
    source_labels: set[str] = set()
    skipped = 0

    for line_number, row in enumerate(rows, start=2):
        context = f"PSP row {line_number}"
        if not _boolean(row.get("analysis_eligible"), "analysis_eligible", context):
            skipped += 1
            continue
        _require(
            _boolean(row.get("in_bc_tile"), "in_bc_tile", context),
            f"analysis-eligible {context} is not in a BC tile",
        )
        _require(
            _boolean(row.get("has_age"), "has_age", context)
            and _boolean(row.get("has_volume"), "has_volume", context),
            f"analysis-eligible {context} is missing age or volume",
        )
        basis_text = (row.get("volume_basis") or "").strip()
        _require(
            "VHA_WSV_LIV" in basis_text and "7.5 cm" in basis_text,
            f"unexpected volume basis in {context}: {basis_text!r}",
        )

        plot_id = (row.get("plot_id") or "").strip()
        _require(plot_id, f"missing plot_id in {context}")
        visit = _integer(row.get("visit"), "visit", context)
        _require(visit >= 1, f"invalid visit in {context}")
        visit_key = (plot_id, visit)
        _require(visit_key not in seen_visits, f"duplicate PSP visit {visit_key}")
        seen_visits.add(visit_key)

        tile_id = (row.get("tile_id") or "").strip()
        _require(tile_id in bc_tiles, f"PSP tile {tile_id!r} has no BC yield curve")
        age = _integer(row.get("age"), "age", context)
        _require(PSP_AGE_MIN <= age <= PSP_AGE_MAX, f"age outside {PSP_AGE_MIN}-{PSP_AGE_MAX} in {context}")

        volume = _number(row.get("volume_m3ha"), "volume_m3ha", context)
        _require(volume >= 0.0, f"negative volume_m3ha in {context}")
        whole_stem = _number(row.get("volume_wsv_liv"), "volume_wsv_liv", context)
        _require(
            abs(volume - whole_stem) <= 1e-6,
            f"volume_m3ha does not match VHA_WSV_LIV in {context}",
        )

        species = (row.get("leading_species") or "").strip()
        group = (row.get("species_group") or "").strip()
        _require(species, f"missing leading_species in {context}")
        _require(group in PSP_GROUPS, f"unexpected species_group in {context}: {group!r}")
        n_trees = _integer(row.get("n_trees"), "n_trees", context)
        _require(n_trees >= 0, f"negative n_trees in {context}")
        label = (row.get("source") or "").strip()
        _require(label, f"missing source label in {context}")
        source_labels.add(label)

        points.append(
            {
                "plot_id": plot_id,
                "visit": visit,
                "tile_id": tile_id,
                "tsa": _psp_tsa(row, context),
                "bec": _psp_bec(row, context),
                "species": species,
                "group": group,
                "age": age,
                "volume_wsV": float(_round_volume(volume)),
                "volume_mer": _psp_optional_volume(row, "volume_mer_liv", context),
                "volume_dwb": _psp_optional_volume(row, "volume_dwb_liv", context),
                "n_trees": n_trees,
            }
        )

    _require(len(points) == PSP_ELIGIBLE_ROWS, f"PSP eligible rows changed: {len(points)}")
    _require(skipped == PSP_SOURCE_ROWS - PSP_ELIGIBLE_ROWS, "PSP exclusion count changed")
    _require(len(source_labels) == 1, f"PSP source label is not unique: {sorted(source_labels)}")

    points_by_tile: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for point in points:
        points_by_tile[point["tile_id"]].append(point)
    _require(len(points_by_tile) == PSP_TILES, f"PSP tile count changed: {len(points_by_tile)}")

    tiles: list[dict[str, Any]] = []
    for tile_id in sorted(points_by_tile):
        tile_points = points_by_tile[tile_id]
        groups: dict[str, int] = defaultdict(int)
        for point in tile_points:
            groups[point["group"]] += 1
        mature_volumes = [
            point["volume_wsV"]
            for point in tile_points
            if PSP_MATURE_AGE_MIN <= point["age"] <= PSP_MATURE_AGE_MAX
        ]
        mature_median = round(float(median(mature_volumes)), 1) if mature_volumes else None
        if mature_median is not None:
            _require(math.isfinite(mature_median) and mature_median >= 0.0, f"invalid mature median for tile {tile_id}")
        tiles.append(
            {
                "tile_id": tile_id,
                "count": len(tile_points),
                "groups": dict(sorted(groups.items())),
                "mature_count": len(mature_volumes),
                "mature_median_m3ha": mature_median,
            }
        )

    points.sort(key=lambda point: (point["tile_id"], point["age"], point["plot_id"], point["visit"]))
    source_record = {
        "path": source_key,
        "sha256": _sha256_file(path),
        "bytes": path.stat().st_size,
    }
    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "province": PSP_PROVINCE,
        "province_label": PROVINCE_LABELS[PSP_PROVINCE],
        "labels": {
            "observed": True,
            "model_estimate": False,
            "policy_grade": False,
            "national_claim": False,
        },
        "basis": PSP_BASIS,
        "basis_note": PSP_BASIS_NOTE,
        "source": next(iter(source_labels)),
        "source_csv": source_key,
        "source_sha256": source_record["sha256"],
        "source_bytes": source_record["bytes"],
        "source_rows": len(rows),
        "eligible_rows": len(points),
        "excluded_rows": skipped,
        "count": len(points),
        "tile_count": len(tiles),
        "ages": [PSP_AGE_MIN, PSP_AGE_MAX],
        "mature_ages": [PSP_MATURE_AGE_MIN, PSP_MATURE_AGE_MAX],
        "fallback_min_points": PSP_FALLBACK_MIN_POINTS,
        "envelope_ratio": PSP_ENVELOPE_RATIO,
        "tiles": tiles,
        "points": points,
    }
    return payload, source_record


def _load_raw_rows(root: Path) -> dict[tuple[str, str, str], dict[str, str]]:
    rows = _read_csv(root / RAW_LIBRARY)
    _require(len(rows) == EXPECTED_CURVES, f"raw library must carry {EXPECTED_CURVES} rows")
    indexed: dict[tuple[str, str, str], dict[str, str]] = {}
    model_coefficients: dict[str, tuple[str, str, str, str]] = {}
    for row in rows:
        key = (row["tile_id"], row["province"], row["species"])
        _require(key not in indexed, f"duplicate raw library key {key}")
        indexed[key] = row
        coefficients = (row["b1"], row["b2"], row["b3"], row["b4"])
        previous = model_coefficients.get(row["model_id"])
        if previous is not None:
            _require(
                previous == coefficients,
                f"model_id {row['model_id']} carries inconsistent coefficients",
            )
        model_coefficients[row["model_id"]] = coefficients
    return indexed


def _load_metadata(root: Path) -> list[dict[str, str]]:
    rows = _read_csv(root / CURVE_METADATA)
    _require(len(rows) == EXPECTED_CURVES, f"curve metadata must carry {EXPECTED_CURVES} curves")
    seen_uids: set[int] = set()
    for row in rows:
        uid = _integer(row["curve_uid"], "curve_uid", row["model_id"])
        _require(uid not in seen_uids, f"duplicate curve_uid {uid}")
        seen_uids.add(uid)
        _require(row["transform_style"] == "natural_5param", f"curve {uid} is not natural_5param")
        _require(row["usable"] == "True", f"curve {uid} is not usable")
        _require(row["qc_status"] in {"pass", "flag"}, f"curve {uid} has unexpected qc_status")
        _require(
            row["source_transform_style"] in {"natural_5param", "managed_extended"},
            f"curve {uid} has unexpected source_transform_style",
        )
    _require(len({row["province"] for row in rows}) == EXPECTED_PROVINCES, "province count changed")
    _require(len({row["species"] for row in rows}) == EXPECTED_SPECIES, "species count changed")
    return rows


def _load_transformed_rows(root: Path) -> dict[int, list[float]]:
    path = root / TRANSFORMED_CURVES
    _require(path.is_file(), f"missing transformed curves: {path}")
    values: dict[int, list[float]] = {}
    row_count = 0
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        _require(header is not None, "transformed curves CSV is empty")
        expected_header = ["model_id", "curve_uid", "province", "species", "species_group", "age", "volume"]
        _require(header[:7] == expected_header, "transformed curves CSV header changed")
        for row in reader:
            row_count += 1
            _require(len(row) >= 7, "transformed curves CSV row is truncated")
            uid = _integer(row[1], "curve_uid", "transformed_curves")
            age = _integer(row[5], "age", f"transformed_curves uid {uid}")
            volume = _number(row[6], "volume", f"transformed_curves uid {uid} age {age}")
            _require(0 <= age <= 200, f"transformed age outside 1-200 for uid {uid}")
            bucket = values.setdefault(uid, [])
            _require(len(bucket) < 200, f"too many transformed rows for uid {uid}")
            bucket.append(volume)
    _require(row_count == EXPECTED_ROWS, f"transformed curves must carry {EXPECTED_ROWS} rows")
    _require(len(values) == EXPECTED_CURVES, f"transformed curves must cover {EXPECTED_CURVES} curves")
    for uid, volumes in values.items():
        _require(len(volumes) == 200, f"curve {uid} does not carry 200 ages")
        _require(all(math.isfinite(value) and value >= 0.0 for value in volumes), f"curve {uid} has invalid volume")
    return values


def _build_curve(
    *,
    metadata_row: dict[str, str],
    raw_row: dict[str, str],
    transformed: list[float],
    b1: float,
    b2: float,
    b3: float,
    b4: float,
) -> dict[str, Any]:
    uid = int(metadata_row["curve_uid"])
    raw = [_raw_volume(b1, b2, b3, b4, age) for age in AGES]
    _require(all(math.isfinite(value) and value >= 0.0 for value in raw), f"raw curve {uid} is invalid")

    for age in (50, 100, 150):
        source = _number(raw_row[f"volume_m3ha_age{age}"], f"volume_m3ha_age{age}", f"raw uid {uid}")
        _require(
            abs(raw[age - 1] - source) <= EXPECTED_RAW_AGE50_TOLERANCE,
            f"raw curve {uid} does not reproduce RSYC at age {age}",
        )
    raw_v100 = _number(metadata_row["raw_v100"], "raw_v100", f"metadata uid {uid}")
    _require(
        abs(raw[99] - raw_v100) <= EXPECTED_RAW_AGE50_TOLERANCE,
        f"raw curve {uid} does not reproduce raw_v100",
    )

    raw_stats = _curve_summary(raw, AGES)
    transformed_stats = _curve_summary(transformed, AGES)
    metadata_cmai_raw = _number(metadata_row["cmai_raw"], "cmai_raw", f"uid {uid}")
    metadata_cmai_transformed = _number(
        metadata_row["cmai_transformed"], "cmai_transformed", f"uid {uid}"
    )
    metadata_cmai_age_raw = _integer(metadata_row["cmai_age_raw"], "cmai_age_raw", f"uid {uid}")
    metadata_cmai_age_transformed = _integer(
        metadata_row["cmai_age_transformed"], "cmai_age_transformed", f"uid {uid}"
    )
    metadata_peak_age = _integer(
        metadata_row["peak_age_transformed"], "peak_age_transformed", f"uid {uid}"
    )
    _require(
        abs(raw_stats["cmai"] - metadata_cmai_raw) <= EXPECTED_TRANSFORMED_TOLERANCE,
        f"raw CMAI value mismatch for curve {uid}",
    )
    _require(
        abs(transformed_stats["cmai"] - metadata_cmai_transformed)
        <= EXPECTED_TRANSFORMED_TOLERANCE,
        f"transformed CMAI value mismatch for curve {uid}",
    )
    _require(
        1 <= metadata_cmai_age_raw <= 200 and 1 <= metadata_cmai_age_transformed <= 200,
        f"CMAI age outside 1-200 for curve {uid}",
    )
    # CSV volumes are rounded to 1e-3, so an exact CMAI tie can move by one age.
    _require(
        abs(raw[metadata_cmai_age_raw - 1] / metadata_cmai_age_raw - metadata_cmai_raw)
        <= EXPECTED_TRANSFORMED_TOLERANCE,
        f"raw CMAI age does not carry the reported CMAI for curve {uid}",
    )
    _require(
        abs(
            transformed[metadata_cmai_age_transformed - 1] / metadata_cmai_age_transformed
            - metadata_cmai_transformed
        )
        <= EXPECTED_TRANSFORMED_TOLERANCE,
        f"transformed CMAI age does not carry the reported CMAI for curve {uid}",
    )
    _require(
        abs(raw_stats["cmai_age"] - metadata_cmai_age_raw) <= 1,
        f"raw CMAI age mismatch for curve {uid}",
    )
    _require(
        abs(transformed_stats["cmai_age"] - metadata_cmai_age_transformed) <= 1,
        f"transformed CMAI age mismatch for curve {uid}",
    )
    _require(
        abs(transformed_stats["peak_age"] - metadata_peak_age) <= 1,
        f"transformed peak age mismatch for curve {uid}",
    )
    _require(
        abs(transformed[99] - raw_v100) <= EXPECTED_RAW_AGE50_TOLERANCE,
        f"transformed curve {uid} does not preserve V100",
    )

    return {
        "curve_uid": uid,
        "model_id": metadata_row["model_id"],
        "tile_id": metadata_row["tile_id"],
        "province": metadata_row["province"],
        "species": metadata_row["species"],
        "species_group": metadata_row["species_group"],
        "transform_class": metadata_row["transform_class"],
        "transform_style": metadata_row["transform_style"],
        "source_transform_class": metadata_row["source_transform_class"],
        "source_transform_style": metadata_row["source_transform_style"],
        "source_managed_rebuilt": metadata_row["source_transform_style"] == "managed_extended",
        "source_basis_mismatch": metadata_row["source_transform_style"] == "managed_extended",
        "qc_status": metadata_row["qc_status"],
        "usable": _boolean(metadata_row["usable"], "usable", f"uid {uid}"),
        "basis_mismatch": _boolean(metadata_row["basis_mismatch"], "basis_mismatch", f"uid {uid}"),
        "raw_cmai": round(metadata_cmai_raw, 6),
        "raw_cmai_age": metadata_cmai_age_raw,
        "transformed_cmai": round(metadata_cmai_transformed, 6),
        "transformed_cmai_age": metadata_cmai_age_transformed,
        "peak_age": metadata_peak_age,
        "v100": round(raw_v100, 3),
        "donor_class": metadata_row["donor_class_id"],
        "donor_distance": int(metadata_row["donor_distance"]),
        "b1": b1,
        "b2": b2,
        "b3": b3,
        "b4": b4,
        "raw": [float(_round_volume(value)) for value in raw],
        "transformed": [float(_round_volume(value)) for value in transformed],
    }


def _load_optional_psp_qc(out_dir: Path) -> dict[str, Any] | None:
    path = out_dir / PSP_QC_FILE
    if not path.is_file():
        return None
    payload = _load_json(path)
    _require(payload.get("schema_version") == SCHEMA_VERSION, "QC PEP payload schema mismatch")
    _require(payload.get("artifact") == "ui_yield_curves_qc_pep_v1", "QC PEP payload artifact mismatch")
    _require(payload.get("province") == "QC", "QC PEP payload province mismatch")
    _require(payload.get("basis_note"), "QC PEP basis note is missing")
    _require(payload.get("age_definition"), "QC PEP age definition is missing")
    _require(isinstance(payload.get("count"), int) and payload["count"] > 0, "QC PEP count is invalid")
    _require(
        isinstance(payload.get("points"), list)
        and len(payload["points"]) == payload["count"],
        "QC PEP point count mismatch",
    )
    _require(
        isinstance(payload.get("tiles"), list)
        and len(payload["tiles"]) == payload["tile_count"],
        "QC PEP tile list mismatch",
    )
    return payload


def _load_optional_sane(out_dir: Path) -> dict[str, dict[str, Any]] | None:
    present = {
        code: path
        for code, path in ((code, out_dir / name) for code, name in SANE_FILES.items())
        if path.is_file()
    }
    if not present:
        return None
    _require(
        set(present) == set(SANE_FILES),
        f"V_sane payloads must be complete: found {sorted(present)}",
    )
    payloads: dict[str, dict[str, Any]] = {}
    for code in sorted(SANE_FILES):
        payload = _load_json(present[code])
        _validate_sane_payload(payload, code)
        payloads[code] = payload
    return payloads


def _validate_sane_payload(payload: dict[str, Any], code: str) -> None:
    _require(payload.get("schema_version") == SANE_SCHEMA_VERSION, f"V_sane {code} schema mismatch")
    _require(payload.get("artifact") == SANE_ARTIFACT, f"V_sane {code} artifact mismatch")
    _require(payload.get("province") == code, f"V_sane {code} province mismatch")
    _require(payload.get("volume_basis") == "total", f"V_sane {code} basis must be total")
    _require(payload.get("ages") == [1, 200], f"V_sane {code} age span mismatch")
    anchors = payload.get("anchors")
    _require(isinstance(anchors, list) and anchors, f"V_sane {code} anchors are missing")
    _require(payload.get("count") == len(anchors), f"V_sane {code} count does not match its anchors")
    for anchor in anchors:
        context = f"V_sane {code} anchor {anchor.get('anchor_id')}"
        _require(isinstance(anchor.get("anchor_id"), str), context + " has no id")
        _require(isinstance(anchor.get("v_sane"), list) and len(anchor["v_sane"]) == 200, context + " v_sane is not 200 ages")
        _require(
            isinstance(anchor.get("ages"), list)
            and len(anchor["ages"]) == 200
            and anchor["ages"][0] == 1
            and anchor["ages"][-1] == 200,
            context + " age span mismatch",
        )
        _require(isinstance(anchor.get("coefficients"), dict) and anchor["coefficients"], context + " coefficients are missing")
        _require(isinstance(anchor.get("observed"), list), context + " observed bins are missing")
        _require(anchor.get("volume_basis") == "total", context + " basis must be total")
        _require(anchor.get("domain_level") is True, context + " must declare domain_level")
        portal = anchor.get("portal") or {}
        _require(isinstance(portal.get("matched_curve_uids"), list), context + " portal mapping is missing")
        _require(isinstance(portal.get("matched_tiles"), list), context + " matched tiles are missing")
    metadata = payload.get("metadata") or {}
    _require(metadata.get("not_production") is True, f"V_sane {code} not-production flag is missing")
    _require(isinstance(metadata.get("caveats"), list) and metadata["caveats"], f"V_sane {code} caveats are missing")


def _sane_summary(
    payload: dict[str, Any], digest: str, filename: str
) -> dict[str, Any]:
    anchors = payload["anchors"]
    mapped: set[int] = set()
    for anchor in anchors:
        mapped.update(int(uid) for uid in anchor["portal"]["matched_curve_uids"])
    quality: dict[str, int] = {}
    for anchor in anchors:
        quality[anchor["quality"]] = quality.get(anchor["quality"], 0) + 1
    return {
        "province": payload["province"],
        "schema_version": payload["schema_version"],
        "artifact": payload["artifact"],
        "path": f"yield_curves/{filename}",
        "count": payload["count"],
        "anchor_count": len(anchors),
        "mapped_curve_count": len(mapped),
        "observed_bin_count": sum(len(anchor["observed"]) for anchor in anchors),
        "quality_counts": dict(sorted(quality.items())),
        "source": payload["source"],
        "age_definition": payload["age_definition"],
        "volume_basis": payload["volume_basis"],
        "note": payload["metadata"]["status"],
        "caveat": payload["metadata"]["caveats"][0],
        "sha256": digest,
    }


def _load_optional_cloud_fit(out_dir: Path) -> dict[str, Any] | None:
    path = out_dir / CLOUD_FIT_FILE
    if not path.is_file():
        return None
    payload = _load_json(path)
    _require(payload.get("schema_version") == CLOUD_FIT_SCHEMA_VERSION, "cloud-fit schema mismatch")
    _require(payload.get("artifact") == CLOUD_FIT_ARTIFACT, "cloud-fit artifact mismatch")
    _require(payload.get("province") == "BC", "cloud-fit payload must be BC")
    _require(isinstance(payload.get("curves"), dict) and payload["curves"], "cloud-fit curves are missing")
    _require(payload.get("count") == len(payload["curves"]), "cloud-fit count mismatch")
    counts = payload.get("metadata", {}).get("counts") or {}
    _require(counts.get("group_mismatch") == 38, "cloud-fit group-mismatch count changed")
    for uid, record in payload["curves"].items():
        _require(str(record.get("curve_uid")) == str(uid), f"cloud-fit curve {uid} identity mismatch")
        _require(record.get("tile_fit") in {"good", "mixed", "poor", "not_assessed"}, f"cloud-fit curve {uid} tile fit is invalid")
        _require(record.get("bec_match") in {"high", "mixed", "low", "not_assessed"}, f"cloud-fit curve {uid} BEC match is invalid")
        _require(record.get("species_match") in {"exact", "group"}, f"cloud-fit curve {uid} species match is invalid")
        _require(isinstance(record.get("psp_groups"), list), f"cloud-fit curve {uid} PSP groups are missing")
    return payload


def _cloud_fit_summary(payload: dict[str, Any], digest: str) -> dict[str, Any]:
    counts = payload["metadata"]["counts"]
    return {
        "province": payload["province"],
        "schema_version": payload["schema_version"],
        "artifact": payload["artifact"],
        "path": f"yield_curves/{CLOUD_FIT_FILE}",
        "count": payload["count"],
        "assessed": counts["assessed"],
        "group_mismatch": counts["group_mismatch"],
        "tile_fit": counts["tile_fit"],
        "bec_match": counts["bec_match"],
        "species_match": counts["species_match"],
        "poor": counts["poor"],
        "source": payload["source"],
        "note": payload["metadata"]["status"],
        "sha256": digest,
    }


def _load_optional_nfi(out_dir: Path) -> dict[str, Any] | None:
    return _load_optional_nfi_file(out_dir / NFI_FILE, NFI_ARTIFACT, PSP_PROVINCE)


def _load_optional_nfi_qc(out_dir: Path) -> dict[str, Any] | None:
    return _load_optional_nfi_file(out_dir / NFI_QC_FILE, NFI_QC_ARTIFACT, "QC")


def _load_optional_nfi_file(path: Path, artifact: str, province: str) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    payload = _load_json(path)
    _require(payload.get("schema_version") == SCHEMA_VERSION, "NFI kNN payload schema mismatch")
    _require(payload.get("artifact") == artifact, "NFI kNN payload artifact mismatch")
    _require(payload.get("province") == province, "NFI kNN payload province mismatch")
    _require(isinstance(payload.get("count"), int) and payload["count"] > 0, "NFI kNN payload count is invalid")
    _require(isinstance(payload.get("points"), list) and len(payload["points"]) == payload["count"], "NFI kNN point count mismatch")
    _require(isinstance(payload.get("tile_count"), int) and payload["tile_count"] > 0, "NFI kNN tile count is invalid")
    _require(isinstance(payload.get("tiles"), list) and len(payload["tiles"]) == payload["tile_count"], "NFI kNN tile list mismatch")
    _require(payload.get("basis_note"), "NFI kNN basis note is missing")
    _require(payload.get("landcover", {}).get("threshold_pct") == 25, "NFI kNN forest mask is missing")
    _require(
        all(point.get("forest") is True for point in payload["points"]),
        "NFI kNN payload is not uniformly forest-masked",
    )
    return payload


def _nfi_summary(
    payload: dict[str, Any], digest: str, filename: str = NFI_FILE
) -> dict[str, Any]:
    province_tile_count = payload.get("qc_tile_count", payload.get("bc_tile_count"))
    return {
        "province": payload["province"],
        "artifact": payload["artifact"],
        "path": f"yield_curves/{filename}",
        "count": payload["count"],
        "tile_count": payload["tile_count"],
        "province_tile_count": province_tile_count,
        "bc_tile_count": payload.get("bc_tile_count"),
        "valid_pixel_count": payload["valid_pixel_count"],
        "unmasked_valid_pixel_count": payload["unmasked_valid_pixel_count"],
        "excluded_nonforest_pixel_count": payload["excluded_nonforest_pixel_count"],
        "landcover": payload["landcover"],
        "ages": payload["ages"],
        "basis": payload["basis"],
        "basis_note": payload["basis_note"],
        "source": payload["source"],
        "product": payload["product"],
        "vintage": payload["vintage"],
        "resolution_m": payload["resolution_m"],
        "crs": payload["crs"],
        "sample": payload["sample"],
        "metadata_quotes": payload["metadata_quotes"],
        "sha256": digest,
    }


def _load_optional_scanfi(out_dir: Path) -> dict[str, Any] | None:
    return _load_optional_scanfi_file(out_dir / SCANFI_FILE, SCANFI_ARTIFACT, PSP_PROVINCE)


def _load_optional_scanfi_qc(out_dir: Path) -> dict[str, Any] | None:
    return _load_optional_scanfi_file(out_dir / SCANFI_QC_FILE, SCANFI_QC_ARTIFACT, "QC")


def _load_optional_scanfi_file(
    path: Path, artifact: str, province: str
) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    payload = _load_json(path)
    _require(payload.get("schema_version") == SCHEMA_VERSION, "SCANFI payload schema mismatch")
    _require(payload.get("artifact") == artifact, "SCANFI payload artifact mismatch")
    _require(payload.get("province") == province, "SCANFI payload province mismatch")
    _require(isinstance(payload.get("count"), int) and payload["count"] > 0, "SCANFI payload count is invalid")
    _require(isinstance(payload.get("points"), list) and len(payload["points"]) == payload["count"], "SCANFI point count mismatch")
    _require(isinstance(payload.get("tile_count"), int) and payload["tile_count"] > 0, "SCANFI tile count is invalid")
    _require(isinstance(payload.get("tiles"), list) and len(payload["tiles"]) == payload["tile_count"], "SCANFI tile list mismatch")
    _require(payload.get("basis_note"), "SCANFI basis note is missing")
    _require(payload.get("model", {}).get("caps") is True, "SCANFI payload must use caps=True")
    return payload


def _scanfi_summary(
    payload: dict[str, Any], digest: str, filename: str = SCANFI_FILE
) -> dict[str, Any]:
    return {
        "province": payload["province"],
        "artifact": payload["artifact"],
        "path": f"yield_curves/{filename}",
        "count": payload["count"],
        "tile_count": payload["tile_count"],
        "ages": payload["ages"],
        "vintage": payload["vintage"],
        "resolution_m": payload["resolution_m"],
        "model": payload["model"]["name"],
        "caps": payload["model"]["caps"],
        "basis": payload["basis"],
        "basis_note": payload["basis_note"],
        "source": payload["source"],
        "validation": {
            "primary_basis": payload["validation"]["primary_basis"],
            "primary_comparison": payload["validation"]["primary_comparison"],
            "age_shift_years": payload["validation"]["age_shift_years"],
            "same_age": payload["validation"]["same_age"],
            "age_shifted": payload["validation"]["age_shifted"],
            "psp_vs_knn_same_age": payload["validation"]["psp_vs_knn_same_age"],
            "psp_vs_knn_age_shifted": payload["validation"][
                "psp_vs_knn_age_shifted"
            ],
            "reference_frame": payload["validation"]["reference_frame"],
            "cell_rule": payload["validation"]["cell_rule"],
        },
        "sha256": digest,
    }


def _load_optional_v2(out_dir: Path) -> dict[str, dict[str, Any]] | None:
    present = {
        code: path
        for code, path in ((code, out_dir / name) for code, name in V2_FILES.items())
        if path.is_file()
    }
    if not present:
        return None
    _require(
        set(present) == set(V2_FILES),
        f"v2 payloads must be complete: found {sorted(present)}",
    )
    payloads: dict[str, dict[str, Any]] = {}
    for code in sorted(V2_FILES):
        payload = _load_json(present[code])
        _validate_v2_payload(payload, code)
        payloads[code] = payload
    return payloads


def _validate_v2_payload(payload: dict[str, Any], code: str) -> None:
    _require(payload.get("schema_version") == V2_SCHEMA_VERSION, f"v2 {code} schema mismatch")
    _require(payload.get("artifact") == V2_ARTIFACT, f"v2 {code} artifact mismatch")
    _require(payload.get("province") == code, f"v2 {code} province mismatch")
    _require(payload.get("provisional") is True, f"v2 {code} must be provisional")
    metadata = payload.get("metadata") or {}
    _require(
        str(metadata.get("core_commit", "")).startswith(V2_CORE_COMMIT_PREFIX),
        f"v2 {code} core commit is not the reviewed BC/QC core",
    )
    _require(payload.get("ages") == [1, 200], f"v2 {code} age span mismatch")
    expected = V2_EXPECTED[code]
    counts = payload.get("counts") or {}
    _require(payload.get("count") == expected["count"], f"v2 {code} curve count mismatch")
    _require(counts.get("with_ratio_model") == expected["modelled"], f"v2 {code} ratio-model count mismatch")
    _require(counts.get("without_ratio_model") == expected["count"] - expected["modelled"], f"v2 {code} no-ratio-model count mismatch")
    _require(
        counts.get("with_operational_payload", 0) + counts.get("without_operational_payload", 0)
        == expected["count"],
        f"v2 {code} operational payload counts do not conserve",
    )
    curves = payload.get("curves")
    _require(isinstance(curves, dict) and len(curves) == expected["count"], f"v2 {code} curves do not conserve")
    for needle in ("pass_domains", "fail_domains", "no_model_domains"):
        _require(isinstance(payload.get("domains", {}).get(needle), list), f"v2 {code} {needle} missing")
    _require(bool(metadata.get("note")), f"v2 {code} provisional note is missing")


def _v2_summary(payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    provinces = {}
    total = {
        "curves": 0,
        "with_operational_payload": 0,
        "without_operational_payload": 0,
        "with_ratio_model": 0,
        "without_ratio_model": 0,
    }
    for code in sorted(payloads):
        payload = payloads[code]
        counts = payload["counts"]
        provinces[code] = {
            "province": code,
            "path": f"yield_curves/{V2_FILES[code]}",
            "count": payload["count"],
            "with_operational_payload_count": counts["with_operational_payload"],
            "without_operational_payload_count": counts["without_operational_payload"],
            "with_ratio_model_count": counts["with_ratio_model"],
            "without_ratio_model_count": counts["without_ratio_model"],
            "expected_count": V2_EXPECTED[code]["count"],
            "expected_with_ratio_model": V2_EXPECTED[code]["modelled"],
            "sha256": _sha256_bytes(_dump_json(payload).encode("utf-8")),
        }
        total["curves"] += payload["count"]
        total["with_operational_payload"] += counts["with_operational_payload"]
        total["without_operational_payload"] += counts["without_operational_payload"]
        total["with_ratio_model"] += counts["with_ratio_model"]
        total["without_ratio_model"] += counts["without_ratio_model"]
    first = payloads[min(payloads)]
    metadata = first["metadata"]
    return {
        "schema_version": V2_SCHEMA_VERSION,
        "artifact": V2_ARTIFACT,
        "provisional": True,
        "core_commit": metadata["core_commit"],
        "note": metadata["note"],
        "managed_quarantine": metadata["managed_quarantine"],
        "labels": metadata["labels"],
        "provinces": provinces,
        "counts": {
            **total,
            "by_province": {code: payloads[code]["counts"] for code in sorted(payloads)},
        },
        "domains": {
            "pass": metadata["pass_domains"],
            "fail": metadata["fail_domains"],
            "no_model": metadata["no_model_domains"],
        },
    }


def _psp_summary(
    payload: dict[str, Any], digest: str, filename: str = PSP_FILE
) -> dict[str, Any]:
    return {
        "province": payload["province"],
        "observed": True,
        "artifact": payload["artifact"],
        "path": f"yield_curves/{filename}",
        "count": payload["count"],
        "tile_count": payload["tile_count"],
        "mature_tile_count": sum(
            1 for tile in payload["tiles"] if tile["mature_median_m3ha"] is not None
        ),
        "basis": payload["basis"],
        "basis_note": payload["basis_note"],
        "age_definition": payload.get("age_definition"),
        "source": payload["source"],
        "source_csv": payload["source_csv"],
        "source_sha256": payload["source_sha256"],
        "license": payload.get("license"),
        "ages": payload["ages"],
        "mature_ages": payload["mature_ages"],
        "fallback_min_points": payload["fallback_min_points"],
        "envelope_ratio": payload["envelope_ratio"],
        "sha256": digest,
    }


def _build_payload(
    root: Path,
    psp_source: Path | None = None,
    nfi_payload: dict[str, Any] | None = None,
    scanfi_payload: dict[str, Any] | None = None,
    v2_payloads: dict[str, dict[str, Any]] | None = None,
    psp_qc_payload: dict[str, Any] | None = None,
    nfi_qc_payload: dict[str, Any] | None = None,
    scanfi_qc_payload: dict[str, Any] | None = None,
    sane_payloads: dict[str, dict[str, Any]] | None = None,
    cloud_fit_payload: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any]]:
    root = root.resolve()
    manifest = _load_json(root / TRANSFORM_MANIFEST)
    _require(
        manifest.get("artifact") == "national_rsyc_transform_natural_v1",
        "transform manifest artifact changed",
    )
    counts = manifest.get("record_counts") or {}
    _require(counts.get("curves") == EXPECTED_CURVES, "transform manifest curve count changed")
    _require(counts.get("rows") == EXPECTED_ROWS, "transform manifest row count changed")
    _require(counts.get("usable_curves") == EXPECTED_CURVES, "transform manifest usable count changed")
    labels = manifest.get("labels") or {}
    _require(labels.get("natural_5param_only") is True, "natural-only label missing")
    _require(labels.get("managed_basis_quarantined") is True, "managed quarantine label missing")
    _require(labels.get("official_osecan_changed") is False, "official OSeCAN changed flag must be false")

    raw_rows = _load_raw_rows(root)
    metadata_rows = _load_metadata(root)
    transformed_rows = _load_transformed_rows(root)

    curves: list[dict[str, Any]] = []
    province_curves: dict[str, dict[str, Any]] = defaultdict(dict)
    seen_keys: set[tuple[str, str, str]] = set()
    for metadata_row in metadata_rows:
        uid = int(metadata_row["curve_uid"])
        key = (metadata_row["tile_id"], metadata_row["province"], metadata_row["species"])
        _require(key in raw_rows, f"raw library is missing curve {uid} key {key}")
        _require(key not in seen_keys, f"duplicate curve key {key}")
        seen_keys.add(key)
        raw_row = raw_rows[key]
        _require(raw_row["model_id"] == metadata_row["model_id"], f"model_id mismatch for curve {uid}")
        b1 = _number(raw_row["b1"], "b1", f"curve {uid}")
        b2 = _number(raw_row["b2"], "b2", f"curve {uid}")
        b3 = _number(raw_row["b3"], "b3", f"curve {uid}")
        b4 = _number(raw_row["b4"], "b4", f"curve {uid}")
        _require(b1 > 0 and b2 > 0 and b3 > 0, f"non-positive b1/b2/b3 for curve {uid}")

        curve = _build_curve(
            metadata_row=metadata_row,
            raw_row=raw_row,
            transformed=transformed_rows[uid],
            b1=b1,
            b2=b2,
            b3=b3,
            b4=b4,
        )
        province = curve["province"]
        curve["raw_points"] = [[age, value] for age, value in zip(AGES, curve.pop("raw"), strict=True)]
        curve["transformed_points"] = [
            [age, value] for age, value in zip(AGES, curve.pop("transformed"), strict=True)
        ]
        province_curves[province][str(uid)] = {
            "raw": curve.pop("raw_points"),
            "transformed": curve.pop("transformed_points"),
        }
        curves.append(curve)

    _require(len(curves) == EXPECTED_CURVES, "curve index does not carry 3948 curves")
    _require(set(province_curves) == set(PROVINCE_LABELS), "province coverage is not 13 jurisdictions")
    _require(len(seen_keys) == EXPECTED_CURVES, "curve keys do not conserve")

    province_species: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for curve in curves:
        bucket = province_species[curve["province"]]
        species = bucket.setdefault(
            curve["species"],
            {"code": curve["species"], "group": curve["species_group"], "count": 0},
        )
        _require(species["group"] == curve["species_group"], f"mixed species group for {curve['species']}")
        species["count"] += 1

    provinces = []
    for code in sorted(PROVINCE_LABELS):
        species = sorted(province_species[code].values(), key=lambda item: item["code"])
        provinces.append(
            {
                "code": code,
                "label": PROVINCE_LABELS[code],
                "curve_count": len(province_curves[code]),
                "species": species,
            }
        )

    psp_payload, psp_source_record = _build_psp_payload(root, psp_source)
    psp_text = _dump_json(psp_payload)
    psp_sha256 = _sha256_bytes(psp_text.encode("utf-8"))
    psp_summary = _psp_summary(psp_payload, psp_sha256)
    psp_qc_summary = None
    if psp_qc_payload is not None:
        psp_qc_sha256 = _sha256_bytes(_dump_json(psp_qc_payload).encode("utf-8"))
        psp_qc_summary = _psp_summary(psp_qc_payload, psp_qc_sha256, PSP_QC_FILE)
    nfi_summary = None
    if nfi_payload is not None:
        nfi_sha256 = _sha256_bytes(_dump_json(nfi_payload).encode("utf-8"))
        nfi_summary = _nfi_summary(nfi_payload, nfi_sha256)
    nfi_qc_summary = None
    if nfi_qc_payload is not None:
        nfi_qc_sha256 = _sha256_bytes(_dump_json(nfi_qc_payload).encode("utf-8"))
        nfi_qc_summary = _nfi_summary(nfi_qc_payload, nfi_qc_sha256, NFI_QC_FILE)
    scanfi_summary = None
    if scanfi_payload is not None:
        scanfi_sha256 = _sha256_bytes(_dump_json(scanfi_payload).encode("utf-8"))
        scanfi_summary = _scanfi_summary(scanfi_payload, scanfi_sha256)
    scanfi_qc_summary = None
    if scanfi_qc_payload is not None:
        scanfi_qc_sha256 = _sha256_bytes(_dump_json(scanfi_qc_payload).encode("utf-8"))
        scanfi_qc_summary = _scanfi_summary(scanfi_qc_payload, scanfi_qc_sha256, SCANFI_QC_FILE)
    if v2_payloads is None:
        v2_payloads = _load_optional_v2(root / OUTPUT_DIR)
    v2_summary = _v2_summary(v2_payloads) if v2_payloads is not None else None
    if v2_payloads is not None:
        for curve in curves:
            payload = v2_payloads.get(curve["province"])
            v2_curve = (
                payload["curves"].get(str(curve["curve_uid"]))
                if payload is not None
                else None
            )
            if v2_curve is not None:
                curve["v2_group"] = v2_curve.get("group")
                curve["v2_species"] = v2_curve.get("species")
    if sane_payloads is None:
        sane_payloads = _load_optional_sane(root / OUTPUT_DIR)
    sane_summary = None
    if sane_payloads is not None:
        provinces_summary = {}
        for code in sorted(sane_payloads):
            payload = sane_payloads[code]
            provinces_summary[code] = _sane_summary(
                payload,
                _sha256_bytes(_dump_json(payload).encode("utf-8")),
                SANE_FILES[code],
            )
        first = sane_payloads[min(sane_payloads)]
        sane_summary = {
            "schema_version": SANE_SCHEMA_VERSION,
            "artifact": SANE_ARTIFACT,
            "provinces": provinces_summary,
            "note": first["metadata"]["status"],
            "caveat": first["metadata"]["caveats"][0],
            "default_visible": False,
            "counts": {
                "anchors": sum(item["count"] for item in provinces_summary.values()),
                "mapped_curves": sum(
                    item["mapped_curve_count"] for item in provinces_summary.values()
                ),
            },
        }
    if cloud_fit_payload is None:
        cloud_fit_payload = _load_optional_cloud_fit(root / OUTPUT_DIR)
    cloud_fit_summary = None
    if cloud_fit_payload is not None:
        cloud_fit_summary = _cloud_fit_summary(
            cloud_fit_payload,
            _sha256_bytes(_dump_json(cloud_fit_payload).encode("utf-8")),
        )

    source_paths = (RAW_LIBRARY, CURVE_METADATA, TRANSFORMED_CURVES, TRANSFORM_MANIFEST)
    source_hashes = {
        path.as_posix(): {
            "sha256": _sha256_file(root / path),
            "bytes": (root / path).stat().st_size,
        }
        for path in source_paths
    }
    _require(
        psp_source_record["path"] not in source_hashes,
        f"PSP source collides with a curve source: {psp_source_record['path']}",
    )
    source_hashes[psp_source_record["path"]] = {
        "sha256": psp_source_record["sha256"],
        "bytes": psp_source_record["bytes"],
    }
    if psp_qc_payload is not None:
        qc_path = psp_qc_payload["source_csv"]
        _require(
            qc_path not in source_hashes,
            f"QC PEP source collides with another source: {qc_path}",
        )
        source_hashes[qc_path] = {
            "sha256": psp_qc_payload["source_sha256"],
            "bytes": psp_qc_payload["source_bytes"],
        }

    generated_utc = datetime.now(UTC).replace(microsecond=0).isoformat()
    index = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_utc": generated_utc,
        "count": len(curves),
        "ages": [AGES[0], AGES[-1]],
        "labels": LABELS,
        "caveats": CAVEATS,
        "source_hashes": source_hashes,
        "psp": psp_summary,
        "provinces": provinces,
        "curves": curves,
    }
    if psp_qc_summary is not None:
        index["psp_qc"] = psp_qc_summary
    if nfi_summary is not None:
        index["nfi_knn"] = nfi_summary
    if nfi_qc_summary is not None:
        index["nfi_knn_qc"] = nfi_qc_summary
    if scanfi_summary is not None:
        index["scanfi_2025"] = scanfi_summary
    if scanfi_qc_summary is not None:
        index["scanfi_2025_qc"] = scanfi_qc_summary
    index["overlays"] = {
        "psp": [
            summary
            for summary in (psp_summary, psp_qc_summary)
            if summary is not None
        ],
        "scanfi_2025": [
            summary
            for summary in (scanfi_summary, scanfi_qc_summary)
            if summary is not None
        ],
        "nfi_knn": [
            summary
            for summary in (nfi_summary, nfi_qc_summary)
            if summary is not None
        ],
    }
    if v2_summary is not None:
        index["v2"] = v2_summary
    if sane_summary is not None:
        index["sane"] = sane_summary
    if cloud_fit_summary is not None:
        index["cloud_fit"] = cloud_fit_summary
    province_payloads = {
        code: {
            "schema_version": SCHEMA_VERSION,
            "artifact": ARTIFACT,
            "province": code,
            "province_label": PROVINCE_LABELS[code],
            "count": len(province_curves[code]),
            "curves": province_curves[code],
        }
        for code in sorted(province_curves)
    }
    return index, province_payloads, psp_payload


def _dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _validation_checks(
    index: dict[str, Any],
    psp: dict[str, Any],
    nfi: dict[str, Any] | None = None,
    scanfi: dict[str, Any] | None = None,
    v2: dict[str, dict[str, Any]] | None = None,
    psp_qc: dict[str, Any] | None = None,
    nfi_qc: dict[str, Any] | None = None,
    scanfi_qc: dict[str, Any] | None = None,
    sane: dict[str, dict[str, Any]] | None = None,
    cloud_fit: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    curves = index["curves"]
    uids = [curve["curve_uid"] for curve in curves]
    mature_tiles = sum(tile["mature_median_m3ha"] is not None for tile in psp["tiles"])
    checks = [
        {
            "name": "curve_count",
            "ok": index["count"] == len(curves) == EXPECTED_CURVES,
            "detail": len(curves),
        },
        {
            "name": "unique_curve_uids",
            "ok": len(set(uids)) == len(uids),
            "detail": len(set(uids)),
        },
        {
            "name": "provinces",
            "ok": len(index["provinces"]) == EXPECTED_PROVINCES
            and sum(item["curve_count"] for item in index["provinces"]) == EXPECTED_CURVES,
            "detail": [item["code"] for item in index["provinces"]],
        },
        {
            "name": "natural_only",
            "ok": all(curve["transform_style"] == "natural_5param" for curve in curves),
            "detail": sum(curve["transform_style"] == "natural_5param" for curve in curves),
        },
        {
            "name": "managed_source_flagged",
            "ok": sum(curve["source_managed_rebuilt"] for curve in curves)
            == 1926
            and sum(curve["source_basis_mismatch"] for curve in curves) == 1926,
            "detail": sum(curve["source_managed_rebuilt"] for curve in curves),
        },
        {
            "name": "basis_mismatch_carried",
            "ok": all(isinstance(curve["basis_mismatch"], bool) for curve in curves),
            "detail": sum(curve["basis_mismatch"] for curve in curves),
        },
        {
            "name": "cmai_metadata",
            "ok": all(
                curve["raw_cmai_age"] >= 1
                and curve["transformed_cmai_age"] >= 1
                and curve["peak_age"] >= 1
                and curve["v100"] >= 0
                for curve in curves
            ),
            "detail": len(curves),
        },
        {
            "name": "psp_count",
            "ok": psp["count"] == len(psp["points"]) == PSP_ELIGIBLE_ROWS
            and psp["tile_count"] == len(psp["tiles"]) == PSP_TILES,
            "detail": {"points": len(psp["points"]), "tiles": len(psp["tiles"])},
        },
        {
            "name": "psp_basis",
            "ok": psp["basis"] == PSP_BASIS
            and psp["basis_note"] == PSP_BASIS_NOTE
            and len(psp["source_sha256"]) == 64,
            "detail": psp["basis"],
        },
        {
            "name": "psp_observations",
            "ok": all(
                PSP_AGE_MIN <= point["age"] <= PSP_AGE_MAX
                and math.isfinite(point["volume_wsV"])
                and point["volume_wsV"] >= 0.0
                and point["n_trees"] >= 0
                for point in psp["points"]
            ),
            "detail": len(psp["points"]),
        },
        {
            "name": "psp_mature_medians",
            "ok": mature_tiles >= 40,
            "detail": mature_tiles,
        },
    ]
    if nfi is not None:
        checks.append(
            {
                "name": "nfi_knn_count",
                "ok": nfi["count"] == len(nfi["points"])
                and nfi["tile_count"] == len(nfi["tiles"])
                and bool(nfi["basis_note"]),
                "detail": {"points": nfi["count"], "tiles": nfi["tile_count"]},
            }
        )
        checks.append(
            {
                "name": "nfi_knn_forest_mask",
                "ok": nfi.get("landcover", {}).get("threshold_pct") == 25
                and all(point.get("forest") is True for point in nfi["points"])
                and nfi.get("unmasked_valid_pixel_count", 0)
                == nfi.get("valid_pixel_count", 0)
                + nfi.get("excluded_nonforest_pixel_count", 0),
                "detail": {
                    "threshold_pct": nfi.get("landcover", {}).get("threshold_pct"),
                    "forest_pixels": nfi.get("valid_pixel_count"),
                    "excluded_nonforest_pixels": nfi.get(
                        "excluded_nonforest_pixel_count"
                    ),
                },
            }
        )
    if scanfi is not None:
        checks.append(
            {
                "name": "scanfi_2025_count",
                "ok": scanfi["count"] == len(scanfi["points"])
                and scanfi["tile_count"] == len(scanfi["tiles"])
                and scanfi["model"]["caps"] is True,
                "detail": {"points": scanfi["count"], "tiles": scanfi["tile_count"]},
            }
        )
    if psp_qc is not None:
        checks.append(
            {
                "name": "psp_qc_count",
                "ok": psp_qc["count"] == len(psp_qc["points"])
                and psp_qc["tile_count"] == len(psp_qc["tiles"])
                and psp_qc["province"] == "QC",
                "detail": {"points": psp_qc["count"], "tiles": psp_qc["tile_count"]},
            }
        )
        checks.append(
            {
                "name": "psp_qc_age_definition",
                "ok": "core height" in psp_qc["age_definition"],
                "detail": psp_qc["age_definition"],
            }
        )
    if nfi_qc is not None:
        checks.append(
            {
                "name": "nfi_knn_qc_count",
                "ok": nfi_qc["count"] == len(nfi_qc["points"])
                and nfi_qc["tile_count"] == len(nfi_qc["tiles"])
                and nfi_qc["province"] == "QC"
                and nfi_qc["landcover"]["threshold_pct"] == 25,
                "detail": {"points": nfi_qc["count"], "tiles": nfi_qc["tile_count"]},
            }
        )
    if scanfi_qc is not None:
        checks.append(
            {
                "name": "scanfi_2025_qc_count",
                "ok": scanfi_qc["count"] == len(scanfi_qc["points"])
                and scanfi_qc["tile_count"] == len(scanfi_qc["tiles"])
                and scanfi_qc["province"] == "QC"
                and scanfi_qc["model"]["caps"] is True,
                "detail": {"points": scanfi_qc["count"], "tiles": scanfi_qc["tile_count"]},
            }
        )
    if v2 is not None:
        checks.append(
            {
                "name": "v2_provisional_bc_qc",
                "ok": set(v2) == set(V2_FILES)
                and all(
                    payload["counts"]["with_ratio_model"] == V2_EXPECTED[code]["modelled"]
                    and payload["count"] == V2_EXPECTED[code]["count"]
                    and payload["provisional"] is True
                    for code, payload in v2.items()
                ),
                "detail": {
                    code: {
                        "curves": payload["count"],
                        "with_operational_payload": payload["counts"]["with_operational_payload"],
                        "without_operational_payload": payload["counts"]["without_operational_payload"],
                        "with_ratio_model": payload["counts"]["with_ratio_model"],
                        "without_ratio_model": payload["counts"]["without_ratio_model"],
                    }
                    for code, payload in sorted(v2.items())
                },
            }
        )
        checks.append(
            {
                "name": "scanfi_2025_validation",
                "ok": scanfi["validation"]["primary_basis"] == "merchantable"
                and scanfi["validation"]["primary_comparison"] == "age_shifted"
                and scanfi["validation"]["age_shifted"]["n_cells"] >= 1,
                "detail": {
                    "n_cells": scanfi["validation"]["age_shifted"]["n_cells"],
                    "median_ratio": scanfi["validation"]["age_shifted"][
                        "median_ratio"
                    ],
                },
            }
        )
    if sane is not None:
        checks.append(
            {
                "name": "v_sane_bc_qc",
                "ok": set(sane) == set(SANE_FILES)
                and all(
                    payload["count"] == len(payload["anchors"])
                    and payload["ages"] == [1, 200]
                    and payload["metadata"]["not_production"] is True
                    and all(len(anchor["v_sane"]) == 200 for anchor in payload["anchors"])
                    for payload in sane.values()
                ),
                "detail": {
                    code: {
                        "anchors": payload["count"],
                        "mapped_curves": len(
                            {
                                uid
                                for anchor in payload["anchors"]
                                for uid in anchor["portal"]["matched_curve_uids"]
                            }
                        ),
                    }
                    for code, payload in sorted(sane.items())
                },
            }
        )
    if cloud_fit is not None:
        counts = cloud_fit["metadata"]["counts"]
        checks.append(
            {
                "name": "cloud_fit_bc",
                "ok": cloud_fit["province"] == "BC"
                and cloud_fit["count"] == len(cloud_fit["curves"]) == 116
                and counts["group_mismatch"] == 38
                and all(
                    record["tile_fit"] in {"good", "mixed", "poor", "not_assessed"}
                    and record["bec_match"] in {"high", "mixed", "low", "not_assessed"}
                    and record["species_match"] in {"exact", "group"}
                    for record in cloud_fit["curves"].values()
                ),
                "detail": {
                    "curves": cloud_fit["count"],
                    "group_mismatch": counts["group_mismatch"],
                    "tile_fit": counts["tile_fit"],
                },
            }
        )
    return checks


def build_bundle(
    root: Path, out_dir: Path, psp_source: Path | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    nfi_payload = _load_optional_nfi(out_dir)
    scanfi_payload = _load_optional_scanfi(out_dir)
    v2_payloads = _load_optional_v2(out_dir)
    psp_qc_payload = _load_optional_psp_qc(out_dir)
    nfi_qc_payload = _load_optional_nfi_qc(out_dir)
    scanfi_qc_payload = _load_optional_scanfi_qc(out_dir)
    sane_payloads = _load_optional_sane(out_dir)
    cloud_fit_payload = _load_optional_cloud_fit(out_dir)
    index, province_payloads, psp_payload = _build_payload(
        root,
        psp_source,
        nfi_payload,
        scanfi_payload,
        v2_payloads,
        psp_qc_payload,
        nfi_qc_payload,
        scanfi_qc_payload,
        sane_payloads,
        cloud_fit_payload,
    )
    checks = _validation_checks(
        index,
        psp_payload,
        nfi_payload,
        scanfi_payload,
        v2_payloads,
        psp_qc_payload,
        nfi_qc_payload,
        scanfi_qc_payload,
        sane_payloads,
        cloud_fit_payload,
    )
    index["validation"] = {"ok": all(check["ok"] for check in checks), "checks": checks}
    _require(index["validation"]["ok"], "yield-curve export validation failed")

    out_dir.mkdir(parents=True, exist_ok=True)
    province_dir = out_dir / PROVINCE_DIR
    province_dir.mkdir(parents=True, exist_ok=True)

    index_text = _dump_json(index)
    index_bytes = index_text.encode("utf-8")
    (out_dir / INDEX_FILE).write_text(index_text, encoding="utf-8")

    generated = [
        {
            "path": f"yield_curves/{INDEX_FILE}",
            "bytes": len(index_bytes),
            "sha256": _sha256_bytes(index_bytes),
            "curves": index["count"],
        }
    ]
    for code, payload in province_payloads.items():
        payload_text = _dump_json(payload)
        payload_bytes = payload_text.encode("utf-8")
        (province_dir / f"{code}.json").write_text(payload_text, encoding="utf-8")
        generated.append(
            {
                "path": f"yield_curves/{PROVINCE_DIR}/{code}.json",
                "bytes": len(payload_bytes),
                "sha256": _sha256_bytes(payload_bytes),
                "curves": payload["count"],
            }
        )

    psp_text = _dump_json(psp_payload)
    psp_bytes = psp_text.encode("utf-8")
    (out_dir / PSP_FILE).write_text(psp_text, encoding="utf-8")
    _require(
        _sha256_bytes(psp_bytes) == index["psp"]["sha256"],
        "PSP payload hash does not match the index",
    )
    generated.append(
        {
            "path": f"yield_curves/{PSP_FILE}",
            "bytes": len(psp_bytes),
            "sha256": _sha256_bytes(psp_bytes),
            "points": psp_payload["count"],
        }
    )
    if psp_qc_payload is not None:
        psp_qc_bytes = (out_dir / PSP_QC_FILE).read_bytes()
        _require(
            _sha256_bytes(psp_qc_bytes) == index["psp_qc"]["sha256"],
            "QC PEP payload hash does not match the index",
        )
        generated.append(
            {
                "path": f"yield_curves/{PSP_QC_FILE}",
                "bytes": len(psp_qc_bytes),
                "sha256": index["psp_qc"]["sha256"],
                "points": psp_qc_payload["count"],
            }
        )
    if nfi_payload is not None:
        nfi_path = out_dir / NFI_FILE
        nfi_bytes = nfi_path.read_bytes()
        _require(
            _sha256_bytes(nfi_bytes) == index["nfi_knn"]["sha256"],
            "NFI kNN payload hash does not match the index",
        )
        generated.append(
            {
                "path": f"yield_curves/{NFI_FILE}",
                "bytes": len(nfi_bytes),
                "sha256": index["nfi_knn"]["sha256"],
                "points": nfi_payload["count"],
            }
        )
    if nfi_qc_payload is not None:
        nfi_qc_bytes = (out_dir / NFI_QC_FILE).read_bytes()
        _require(
            _sha256_bytes(nfi_qc_bytes) == index["nfi_knn_qc"]["sha256"],
            "QC NFI kNN payload hash does not match the index",
        )
        generated.append(
            {
                "path": f"yield_curves/{NFI_QC_FILE}",
                "bytes": len(nfi_qc_bytes),
                "sha256": index["nfi_knn_qc"]["sha256"],
                "points": nfi_qc_payload["count"],
            }
        )
    if scanfi_payload is not None:
        scanfi_path = out_dir / SCANFI_FILE
        scanfi_bytes = scanfi_path.read_bytes()
        _require(
            _sha256_bytes(scanfi_bytes) == index["scanfi_2025"]["sha256"],
            "SCANFI payload hash does not match the index",
        )
        generated.append(
            {
                "path": f"yield_curves/{SCANFI_FILE}",
                "bytes": len(scanfi_bytes),
                "sha256": index["scanfi_2025"]["sha256"],
                "points": scanfi_payload["count"],
            }
        )
    if scanfi_qc_payload is not None:
        scanfi_qc_bytes = (out_dir / SCANFI_QC_FILE).read_bytes()
        _require(
            _sha256_bytes(scanfi_qc_bytes) == index["scanfi_2025_qc"]["sha256"],
            "QC SCANFI payload hash does not match the index",
        )
        generated.append(
            {
                "path": f"yield_curves/{SCANFI_QC_FILE}",
                "bytes": len(scanfi_qc_bytes),
                "sha256": index["scanfi_2025_qc"]["sha256"],
                "points": scanfi_qc_payload["count"],
            }
        )
    if v2_payloads is not None:
        for code in sorted(v2_payloads):
            v2_path = out_dir / V2_FILES[code]
            v2_bytes = v2_path.read_bytes()
            _require(
                _sha256_bytes(v2_bytes) == index["v2"]["provinces"][code]["sha256"],
                f"v2 {code} payload hash does not match the index",
            )
            generated.append(
                {
                    "path": f"yield_curves/{V2_FILES[code]}",
                    "bytes": len(v2_bytes),
                    "sha256": index["v2"]["provinces"][code]["sha256"],
                    "curves": v2_payloads[code]["count"],
                }
            )
    if sane_payloads is not None:
        for code in sorted(sane_payloads):
            sane_path = out_dir / SANE_FILES[code]
            sane_bytes = sane_path.read_bytes()
            _require(
                _sha256_bytes(sane_bytes) == index["sane"]["provinces"][code]["sha256"],
                f"V_sane {code} payload hash does not match the index",
            )
            generated.append(
                {
                    "path": f"yield_curves/{SANE_FILES[code]}",
                    "bytes": len(sane_bytes),
                    "sha256": index["sane"]["provinces"][code]["sha256"],
                    "anchors": sane_payloads[code]["count"],
                }
            )
    if cloud_fit_payload is not None:
        cloud_path = out_dir / CLOUD_FIT_FILE
        cloud_bytes = cloud_path.read_bytes()
        _require(
            _sha256_bytes(cloud_bytes) == index["cloud_fit"]["sha256"],
            "cloud-fit payload hash does not match the index",
        )
        generated.append(
            {
                "path": f"yield_curves/{CLOUD_FIT_FILE}",
                "bytes": len(cloud_bytes),
                "sha256": index["cloud_fit"]["sha256"],
                "curves": cloud_fit_payload["count"],
            }
        )

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_utc": index["generated_utc"],
        "count": index["count"],
        "generated": generated,
        "sources": [
            {"path": path, **record}
            for path, record in index["source_hashes"].items()
        ],
        "labels": LABELS,
        "psp": index["psp"],
        "validation": index["validation"],
    }
    if psp_qc_payload is not None:
        manifest["psp_qc"] = index["psp_qc"]
        manifest["overlays"] = index["overlays"]
    if nfi_payload is not None:
        manifest["nfi_knn"] = index["nfi_knn"]
    if nfi_qc_payload is not None:
        manifest["nfi_knn_qc"] = index["nfi_knn_qc"]
    if scanfi_payload is not None:
        manifest["scanfi_2025"] = index["scanfi_2025"]
    if scanfi_qc_payload is not None:
        manifest["scanfi_2025_qc"] = index["scanfi_2025_qc"]
    if v2_payloads is not None:
        manifest["v2"] = index["v2"]
    if sane_payloads is not None:
        manifest["sane"] = index["sane"]
    if cloud_fit_payload is not None:
        manifest["cloud_fit"] = index["cloud_fit"]
    (out_dir / MANIFEST_FILE).write_text(_dump_json(manifest), encoding="utf-8")
    return index, manifest


def check_bundle(
    root: Path, out_dir: Path, psp_source: Path | None = None
) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    index_path = out_dir / INDEX_FILE
    manifest_path = out_dir / MANIFEST_FILE
    _require(index_path.is_file(), f"missing exported payload: {index_path}")
    _require(manifest_path.is_file(), f"missing export manifest: {manifest_path}")
    committed = json.loads(index_path.read_text(encoding="utf-8"))
    committed_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    nfi_payload = _load_optional_nfi(out_dir)
    scanfi_payload = _load_optional_scanfi(out_dir)
    v2_payloads = _load_optional_v2(out_dir)
    psp_qc_payload = _load_optional_psp_qc(out_dir)
    nfi_qc_payload = _load_optional_nfi_qc(out_dir)
    scanfi_qc_payload = _load_optional_scanfi_qc(out_dir)
    sane_payloads = _load_optional_sane(out_dir)
    cloud_fit_payload = _load_optional_cloud_fit(out_dir)
    fresh, province_payloads, fresh_psp = _build_payload(
        root,
        psp_source,
        nfi_payload,
        scanfi_payload,
        v2_payloads,
        psp_qc_payload,
        nfi_qc_payload,
        scanfi_qc_payload,
        sane_payloads,
        cloud_fit_payload,
    )
    committed_core = {key: value for key, value in committed.items() if key != "validation"}
    fresh_core = {key: value for key, value in fresh.items() if key != "validation"}
    committed_core.pop("generated_utc", None)
    fresh_core.pop("generated_utc", None)
    _require(committed_core == fresh_core, "exported index.json is stale versus source artifacts")
    _require(committed.get("validation", {}).get("ok") is True, "exported index validation is not ok")
    for code, payload in province_payloads.items():
        path = out_dir / PROVINCE_DIR / f"{code}.json"
        _require(path.is_file(), f"missing exported province payload: {path}")
        committed_payload = json.loads(path.read_text(encoding="utf-8"))
        _require(committed_payload == payload, f"exported province payload is stale: {code}")
    psp_path = out_dir / PSP_FILE
    _require(psp_path.is_file(), f"missing exported PSP payload: {psp_path}")
    committed_psp = json.loads(psp_path.read_text(encoding="utf-8"))
    _require(committed_psp == fresh_psp, "exported PSP payload is stale versus its source CSV")
    committed_psp_qc = None
    if psp_qc_payload is not None:
        committed_psp_qc = json.loads((out_dir / PSP_QC_FILE).read_text(encoding="utf-8"))
    if psp_qc_payload is not None:
        psp_qc_path = out_dir / PSP_QC_FILE
        _require(
            _sha256_bytes(psp_qc_path.read_bytes()) == committed["psp_qc"]["sha256"],
            "QC PEP payload hash does not match the index",
        )
        _require(
            committed_psp_qc == psp_qc_payload,
            "exported QC PEP payload is stale versus its source CSV",
        )
        _require(
            committed_manifest.get("psp_qc") == committed["psp_qc"],
            "QC PEP manifest summary does not match the index",
        )
        _require(
            committed_manifest.get("overlays") == committed["overlays"],
            "overlay manifest summary does not match the index",
        )
    if nfi_payload is not None:
        nfi_path = out_dir / NFI_FILE
        nfi_bytes = nfi_path.read_bytes()
        _require(
            _sha256_bytes(nfi_bytes) == committed["nfi_knn"]["sha256"],
            "NFI kNN payload hash does not match the index",
        )
        _require(
            committed_manifest.get("nfi_knn") == committed["nfi_knn"],
            "NFI kNN manifest summary does not match the index",
        )
    if nfi_qc_payload is not None:
        _require(
            _sha256_bytes((out_dir / NFI_QC_FILE).read_bytes())
            == committed["nfi_knn_qc"]["sha256"],
            "QC NFI kNN payload hash does not match the index",
        )
        _require(
            committed_manifest.get("nfi_knn_qc") == committed["nfi_knn_qc"],
            "QC NFI kNN manifest summary does not match the index",
        )
    if scanfi_payload is not None:
        scanfi_path = out_dir / SCANFI_FILE
        scanfi_bytes = scanfi_path.read_bytes()
        _require(
            _sha256_bytes(scanfi_bytes) == committed["scanfi_2025"]["sha256"],
            "SCANFI payload hash does not match the index",
        )
        _require(
            committed_manifest.get("scanfi_2025") == committed["scanfi_2025"],
            "SCANFI manifest summary does not match the index",
        )
    if scanfi_qc_payload is not None:
        _require(
            _sha256_bytes((out_dir / SCANFI_QC_FILE).read_bytes())
            == committed["scanfi_2025_qc"]["sha256"],
            "QC SCANFI payload hash does not match the index",
        )
        _require(
            committed_manifest.get("scanfi_2025_qc") == committed["scanfi_2025_qc"],
            "QC SCANFI manifest summary does not match the index",
        )

    if v2_payloads is not None:
        _require(committed.get("v2") is not None, "exported index is missing the v2 summary")
        _require(
            committed_manifest.get("v2") == committed["v2"],
            "v2 manifest summary does not match the index",
        )
        for code, payload in v2_payloads.items():
            v2_path = out_dir / V2_FILES[code]
            v2_bytes = v2_path.read_bytes()
            _require(
                _sha256_bytes(v2_bytes)
                == committed["v2"]["provinces"][code]["sha256"],
                f"v2 {code} payload hash does not match the index",
            )
            _require(
                _sha256_bytes(_dump_json(payload).encode("utf-8")) == _sha256_bytes(v2_bytes),
                f"v2 {code} payload is not in canonical export form",
            )
    if sane_payloads is not None:
        _require(committed.get("sane") is not None, "exported index is missing the V_sane summary")
        _require(
            committed_manifest.get("sane") == committed["sane"],
            "V_sane manifest summary does not match the index",
        )
        for code, payload in sane_payloads.items():
            sane_path = out_dir / SANE_FILES[code]
            sane_bytes = sane_path.read_bytes()
            _require(
                _sha256_bytes(sane_bytes)
                == committed["sane"]["provinces"][code]["sha256"],
                f"V_sane {code} payload hash does not match the index",
            )
            _require(
                _sha256_bytes(_dump_json(payload).encode("utf-8")) == _sha256_bytes(sane_bytes),
                f"V_sane {code} payload is not in canonical export form",
            )
    if cloud_fit_payload is not None:
        _require(committed.get("cloud_fit") is not None, "exported index is missing the cloud-fit summary")
        _require(
            committed_manifest.get("cloud_fit") == committed["cloud_fit"],
            "cloud-fit manifest summary does not match the index",
        )
        cloud_path = out_dir / CLOUD_FIT_FILE
        cloud_bytes = cloud_path.read_bytes()
        _require(
            _sha256_bytes(cloud_bytes) == committed["cloud_fit"]["sha256"],
            "cloud-fit payload hash does not match the index",
        )
        _require(
            _sha256_bytes(_dump_json(cloud_fit_payload).encode("utf-8")) == _sha256_bytes(cloud_bytes),
            "cloud-fit payload is not in canonical export form",
        )

    generated = {item["path"]: item for item in committed_manifest.get("generated", [])}
    expected_generated = (
        EXPECTED_PROVINCES
        + 2
        + (1 if psp_qc_payload is not None else 0)
        + (1 if nfi_payload is not None else 0)
        + (1 if nfi_qc_payload is not None else 0)
        + (1 if scanfi_payload is not None else 0)
        + (1 if scanfi_qc_payload is not None else 0)
        + (len(v2_payloads) if v2_payloads is not None else 0)
        + (len(sane_payloads) if sane_payloads is not None else 0)
        + (1 if cloud_fit_payload is not None else 0)
    )
    _require(len(generated) == expected_generated, "manifest generated file count changed")
    for path, item in generated.items():
        target = out_dir.parent / path
        _require(target.is_file(), f"manifest generated file is missing: {path}")
        data = target.read_bytes()
        _require(item["bytes"] == len(data), f"manifest byte count mismatch: {path}")
        _require(item["sha256"] == _sha256_bytes(data), f"manifest payload hash mismatch: {path}")
    for source in committed_manifest.get("sources", []):
        target = root / source["path"]
        _require(target.is_file(), f"manifest source is missing: {source['path']}")
        _require(source["bytes"] == target.stat().st_size, f"manifest source byte count mismatch: {source['path']}")
        _require(source["sha256"] == _sha256_file(target), f"manifest source hash mismatch: {source['path']}")
    return {
        "ok": True,
        "curves": committed["count"],
        "provinces": len(province_payloads),
        "psp_points": committed_psp["count"],
        "psp_tiles": committed_psp["tile_count"],
        "psp_qc_points": committed.get("psp_qc", {}).get("count"),
        "psp_qc_tiles": committed.get("psp_qc", {}).get("tile_count"),
        "nfi_knn_points": committed.get("nfi_knn", {}).get("count"),
        "nfi_knn_tiles": committed.get("nfi_knn", {}).get("tile_count"),
        "nfi_knn_qc_points": committed.get("nfi_knn_qc", {}).get("count"),
        "nfi_knn_qc_tiles": committed.get("nfi_knn_qc", {}).get("tile_count"),
        "scanfi_2025_points": committed.get("scanfi_2025", {}).get("count"),
        "scanfi_2025_tiles": committed.get("scanfi_2025", {}).get("tile_count"),
        "scanfi_2025_qc_points": committed.get("scanfi_2025_qc", {}).get("count"),
        "scanfi_2025_qc_tiles": committed.get("scanfi_2025_qc", {}).get("tile_count"),
        "v2_curves": committed.get("v2", {}).get("counts", {}).get("curves"),
        "v2_modelled": committed.get("v2", {}).get("counts", {}).get("modelled"),
        "sane_anchors": committed.get("sane", {}).get("counts", {}).get("anchors"),
        "sane_mapped_curves": committed.get("sane", {}).get("counts", {}).get("mapped_curves"),
        "cloud_fit_curves": committed.get("cloud_fit", {}).get("count"),
        "cloud_fit_group_mismatch": committed.get("cloud_fit", {}).get("group_mismatch"),
        "index_sha256": generated[f"yield_curves/{INDEX_FILE}"]["sha256"],
    }


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root, help="Repository root")
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / OUTPUT_DIR,
        help="Yield-curve export directory",
    )
    parser.add_argument(
        "--psp-source",
        type=Path,
        default=None,
        help=f"PSP observation CSV inside the repository root (default: {PSP_OBSERVATIONS})",
    )
    parser.add_argument("--check", action="store_true", help="Verify the committed export against sources")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        result = check_bundle(args.root, args.out, args.psp_source)
        print(json.dumps(result, indent=2))
        return 0
    index, manifest = build_bundle(args.root, args.out, args.psp_source)
    print(
        json.dumps(
            {
                "curves": index["count"],
                "provinces": len(index["provinces"]),
                "psp_points": index["psp"]["count"],
                "psp_tiles": index["psp"]["tile_count"],
                "nfi_knn_points": index.get("nfi_knn", {}).get("count"),
                "nfi_knn_tiles": index.get("nfi_knn", {}).get("tile_count"),
                "v2_curves": index.get("v2", {}).get("counts", {}).get("curves"),
                "v2_modelled": index.get("v2", {}).get("counts", {}).get("modelled"),
                "generated_files": len(manifest["generated"]),
                "bytes": sum(item["bytes"] for item in manifest["generated"]),
                "out": str(args.out),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
