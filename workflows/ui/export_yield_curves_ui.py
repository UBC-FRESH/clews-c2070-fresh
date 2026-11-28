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
from typing import Any

SCHEMA_VERSION = "yield-curves/1"
ARTIFACT = "ui_yield_curves_v1"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
INDEX_FILE = "index.json"
MANIFEST_FILE = "manifest.json"
PROVINCE_DIR = "province"

RAW_LIBRARY = Path(
    "data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv"
)
TRANSFORM_DIR = Path("data/derived/national/rsyc_transform_natural_v1")
CURVE_METADATA = TRANSFORM_DIR / "curve_metadata.csv"
TRANSFORMED_CURVES = TRANSFORM_DIR / "transformed_curves.csv"
TRANSFORM_MANIFEST = TRANSFORM_DIR / "manifest.json"

AGES = tuple(range(1, 201))
EXPECTED_CURVES = 3948
EXPECTED_ROWS = 789600
EXPECTED_PROVINCES = 13
EXPECTED_SPECIES = 12
EXPECTED_RAW_AGE50_TOLERANCE = 0.01
EXPECTED_TRANSFORMED_TOLERANCE = 1e-4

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


def _build_payload(root: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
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

    source_paths = (RAW_LIBRARY, CURVE_METADATA, TRANSFORMED_CURVES, TRANSFORM_MANIFEST)
    source_hashes = {
        path.as_posix(): {
            "sha256": _sha256_file(root / path),
            "bytes": (root / path).stat().st_size,
        }
        for path in source_paths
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
        "provinces": provinces,
        "curves": curves,
    }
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
    return index, province_payloads


def _dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _validation_checks(index: dict[str, Any]) -> list[dict[str, Any]]:
    curves = index["curves"]
    uids = [curve["curve_uid"] for curve in curves]
    return [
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
    ]


def build_bundle(root: Path, out_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    index, province_payloads = _build_payload(root)
    checks = _validation_checks(index)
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
        "validation": index["validation"],
    }
    (out_dir / MANIFEST_FILE).write_text(_dump_json(manifest), encoding="utf-8")
    return index, manifest


def check_bundle(root: Path, out_dir: Path) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    index_path = out_dir / INDEX_FILE
    manifest_path = out_dir / MANIFEST_FILE
    _require(index_path.is_file(), f"missing exported payload: {index_path}")
    _require(manifest_path.is_file(), f"missing export manifest: {manifest_path}")
    committed = json.loads(index_path.read_text(encoding="utf-8"))
    committed_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fresh, province_payloads = _build_payload(root)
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

    generated = {item["path"]: item for item in committed_manifest.get("generated", [])}
    _require(len(generated) == EXPECTED_PROVINCES + 1, "manifest generated file count changed")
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
    parser.add_argument("--check", action="store_true", help="Verify the committed export against sources")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        result = check_bundle(args.root, args.out)
        print(json.dumps(result, indent=2))
        return 0
    index, manifest = build_bundle(args.root, args.out)
    print(
        json.dumps(
            {
                "curves": index["count"],
                "provinces": len(index["provinces"]),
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
