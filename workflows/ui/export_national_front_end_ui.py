"""Export the read-only national RSYC front-end explorer for the static portal.

The national front-end dataset holds 3,948 curves across 13 jurisdictions:
2,789 curves built against the national natural-transform prior, 485 accepted
BC front-end curves and 674 accepted QC front-end curves.  This exporter writes
one metadata index and one payload per province for the browser.  Curve arrays
are rounded to 0.1 m3/ha for display, matching the existing Yield curves view;
the source artifacts are never modified.

Usage:
    .venv/bin/python workflows/ui/export_national_front_end_ui.py
    .venv/bin/python workflows/ui/export_national_front_end_ui.py --check
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "national-front-end/1"
ARTIFACT = "ui_national_front_end_v1"
SOURCE_ARTIFACT = "national_rsyc_front_end_v1"
SOURCE_DIR = Path("data/derived/national/rsyc_front_end_v1")
CURVES_FILE = SOURCE_DIR / "curves.json"
METADATA_FILE = SOURCE_DIR / "curve_metadata.csv"
SOURCE_MANIFEST = SOURCE_DIR / "manifest.json"
OUTPUT_DIR = Path("ui/public/data/yield_curves/national_front_end")
INDEX_FILE = "index.json"
PROVINCE_DIR = "province"

SOURCE_COMMIT = "79215ef"
EXPECTED_CURVES = 3948
EXPECTED_PROVINCES = 13
EXPECTED_AGES = 200
EXPECTED_BUILT = 2789
EXPECTED_REUSED_BC = 485
EXPECTED_REUSED_QC = 674
EXPECTED_INHERITED_QC = 61
INHERITED_INFLECTION_RANGE = (4, 8)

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
    "read_only": True,
}

CAVEAT = (
    "National natural-transform prior for 2,789 built curves; 61 inherited QC "
    "curves with 4–8 inflections; exact target attainment is by construction."
)

CAVEATS = {
    "national_prior": (
        "2,789 built curves target cmai_age_transformed from the national "
        "natural transform. That value is a national prior, not a provincial "
        "CMAI observation."
    ),
    "inherited_qc": (
        "61 reused QC curves were accepted with inherited 4–8 inflections. "
        "Their arrays are preserved and they are labelled by their inherited "
        "hard-check reason."
    ),
    "target_attainment": (
        "Chosen-curve target attainment is exact by construction, not an "
        "independent validation."
    ),
}

REQUIRED_METADATA_COLUMNS = (
    "cell_key",
    "model_id",
    "tile_id",
    "province",
    "species",
    "species_group",
    "tile_ecozone",
    "tile_ecoprovince",
    "target_cmai_age_years",
    "target_source",
    "cmai_age_raw",
    "cmai_age_chosen",
    "cmai_age_error_years",
    "cmai_value_raw",
    "cmai_value_chosen",
    "cmai_ratio",
    "p",
    "s",
    "J",
    "status",
    "checks_all_pass",
    "inflections",
    "accepted_uid",
    "accepted_status",
)


class NationalFrontEndExportError(SystemExit):
    """Raised when a source artifact breaks the national front-end contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise NationalFrontEndExportError(
            "export_national_front_end_ui: " + message
        )


def _read_csv(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing source CSV: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    _require(rows, f"source CSV is empty: {path}")
    missing = [column for column in REQUIRED_METADATA_COLUMNS if column not in rows[0]]
    _require(not missing, f"source CSV is missing columns: {missing}")
    return rows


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
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise NationalFrontEndExportError(
            f"export_national_front_end_ui: invalid JSON in {path}: {error}"
        ) from error
    _require(isinstance(payload, dict), f"source JSON is not an object: {path}")
    return payload


def _number(value: str | None, field: str, context: str) -> float:
    text = str(value or "").strip()
    _require(bool(text), f"missing {field} in {context}")
    try:
        number = float(text)
    except ValueError as error:
        raise NationalFrontEndExportError(
            f"export_national_front_end_ui: non-numeric {field} in {context}: {value!r}"
        ) from error
    _require(math.isfinite(number), f"non-finite {field} in {context}")
    return number


def _integer(value: str | None, field: str, context: str) -> int:
    number = _number(value, field, context)
    _require(number.is_integer(), f"non-integer {field} in {context}")
    return int(number)


def _optional_integer(value: str | None, field: str, context: str) -> int | None:
    text = str(value or "").strip()
    return _integer(text, field, context) if text else None


def _optional_text(value: str | None) -> str | None:
    text = str(value or "").strip()
    return text or None


def _boolean(value: str | None, field: str, context: str) -> bool:
    normalized = str(value or "").strip().lower()
    _require(normalized in {"true", "false"}, f"non-boolean {field} in {context}")
    return normalized == "true"


def _round_volume(value: float) -> float:
    rounded = round(value, 1)
    _require(
        math.isfinite(rounded) and rounded >= 0.0,
        f"invalid rounded volume {value}",
    )
    return float(rounded)


def _load_sources(
    root: Path,
) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any]]:
    curves_payload = _load_json(root / CURVES_FILE)
    source_manifest = _load_json(root / SOURCE_MANIFEST)
    rows = _read_csv(root / METADATA_FILE)

    _require(
        curves_payload.get("artifact") == SOURCE_ARTIFACT,
        "curves.json artifact changed",
    )
    _require(
        curves_payload.get("schema_version") == "national-rsyc-front-end/1",
        "curves.json schema changed",
    )
    curves = curves_payload.get("curves")
    _require(isinstance(curves, dict), "curves.json curves payload is missing")
    _require(
        curves_payload.get("n_curves") == EXPECTED_CURVES,
        f"curves.json must carry {EXPECTED_CURVES} curves",
    )
    _require(
        len(curves) == EXPECTED_CURVES,
        f"curves.json carries {len(curves)} curves, expected {EXPECTED_CURVES}",
    )
    _require(
        curves_payload.get("ages") == [1, EXPECTED_AGES],
        "curves.json age span changed",
    )

    _require(
        source_manifest.get("artifact") == SOURCE_ARTIFACT,
        "source manifest artifact changed",
    )
    _require(
        str(source_manifest.get("source_commit", "")).startswith(SOURCE_COMMIT),
        "source manifest does not point at the pinned national build",
    )
    source_counts = source_manifest.get("counts") or {}
    _require(
        source_counts.get("attempted") == EXPECTED_CURVES,
        "source manifest curve count changed",
    )
    _require(
        source_counts.get("built") == EXPECTED_BUILT,
        "source manifest built count changed",
    )
    _require(
        source_counts.get("reused_bc") == EXPECTED_REUSED_BC,
        "source manifest BC count changed",
    )
    _require(
        source_counts.get("reused_qc") == EXPECTED_REUSED_QC,
        "source manifest QC count changed",
    )
    target_sources = source_manifest.get("target_sources") or {}
    _require(
        target_sources.get("national_natural_transform_prior") == EXPECTED_BUILT,
        "source manifest national-prior count changed",
    )
    _require(
        target_sources.get("accepted_bc_front_end") == EXPECTED_REUSED_BC,
        "source manifest accepted-BC count changed",
    )
    _require(
        target_sources.get("accepted_qc_front_end") == EXPECTED_REUSED_QC,
        "source manifest accepted-QC count changed",
    )
    inherited = source_manifest.get("inherited_qc_checks") or {}
    _require(
        inherited.get("count") == EXPECTED_INHERITED_QC,
        "source manifest inherited-QC count changed",
    )
    _require(
        len(inherited.get("curves") or []) == EXPECTED_INHERITED_QC,
        "source manifest inherited-QC list does not conserve",
    )

    _require(
        len(rows) == EXPECTED_CURVES,
        f"curve metadata must carry {EXPECTED_CURVES} rows",
    )
    metadata_keys = [row["cell_key"] for row in rows]
    _require(
        len(set(metadata_keys)) == EXPECTED_CURVES,
        "curve metadata carries duplicate cell_key values",
    )
    _require(
        set(metadata_keys) == set(curves),
        "curve metadata and curves.json cover different cells",
    )
    provinces = {row["province"] for row in rows}
    _require(
        len(provinces) == EXPECTED_PROVINCES,
        f"province coverage changed: {len(provinces)}",
    )
    _require(
        provinces == set(PROVINCE_LABELS),
        "province codes do not match the 13-jurisdiction label set",
    )
    return curves_payload, rows, source_manifest


def _verify_source_file(
    root: Path, relative_path: Path, expected: dict[str, Any], extra: dict[str, Any]
) -> dict[str, Any]:
    path = root / relative_path
    _require(path.is_file(), f"missing source file: {path}")
    sha256 = _sha256_file(path)
    size = path.stat().st_size
    _require(
        sha256 == expected.get("sha256"),
        f"source hash changed for {relative_path.as_posix()}",
    )
    _require(
        size == expected.get("bytes"),
        f"source size changed for {relative_path.as_posix()}",
    )
    return {"sha256": sha256, "bytes": size, **extra}


def _source_hashes(
    root: Path, source_manifest: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    outputs = source_manifest.get("outputs") or {}
    curve_record = _verify_source_file(
        root,
        CURVES_FILE,
        outputs.get("curves") or {},
        {"curves": EXPECTED_CURVES},
    )
    metadata_record = _verify_source_file(
        root,
        METADATA_FILE,
        outputs.get("curve_metadata") or {},
        {"rows": EXPECTED_CURVES},
    )
    manifest_path = root / SOURCE_MANIFEST
    manifest_record = {
        "sha256": _sha256_file(manifest_path),
        "bytes": manifest_path.stat().st_size,
    }
    return {
        CURVES_FILE.as_posix(): curve_record,
        METADATA_FILE.as_posix(): metadata_record,
        SOURCE_MANIFEST.as_posix(): manifest_record,
    }


def _validate_curve_arrays(
    cell_key: str, curve: dict[str, Any], row: dict[str, str]
) -> None:
    raw = curve.get("raw_volume")
    chosen = curve.get("chosen_volume")
    _require(
        isinstance(raw, list) and len(raw) == EXPECTED_AGES,
        f"curve {cell_key} raw array does not carry {EXPECTED_AGES} points",
    )
    _require(
        isinstance(chosen, list) and len(chosen) == EXPECTED_AGES,
        f"curve {cell_key} chosen array does not carry {EXPECTED_AGES} points",
    )
    for name, values in (("raw", raw), ("chosen", chosen)):
        _require(
            all(
                isinstance(value, (int, float))
                and math.isfinite(value)
                and value >= 0.0
                for value in values
            ),
            f"curve {cell_key} {name} array has an invalid volume",
        )

    raw_cmai_age = max(range(1, EXPECTED_AGES + 1), key=lambda age: raw[age - 1] / age)
    chosen_cmai_age = max(
        range(1, EXPECTED_AGES + 1), key=lambda age: chosen[age - 1] / age
    )
    _require(
        raw_cmai_age == int(row["cmai_age_raw"]),
        f"curve {cell_key} raw CMAI age does not match its array",
    )
    _require(
        chosen_cmai_age == int(row["cmai_age_chosen"]),
        f"curve {cell_key} chosen CMAI age does not match its array",
    )


def _metadata_record(
    uid: int, cell_key: str, row: dict[str, str]
) -> dict[str, Any]:
    context = f"curve {cell_key}"
    target_age = _number(row["target_cmai_age_years"], "target_cmai_age_years", context)
    cmai_age_raw = _integer(row["cmai_age_raw"], "cmai_age_raw", context)
    cmai_age_chosen = _integer(row["cmai_age_chosen"], "cmai_age_chosen", context)
    error_years = _number(row["cmai_age_error_years"], "cmai_age_error_years", context)
    _require(
        1 <= cmai_age_raw <= EXPECTED_AGES and 1 <= cmai_age_chosen <= EXPECTED_AGES,
        f"{context} CMAI age is outside 1-{EXPECTED_AGES}",
    )
    _require(
        abs(target_age - cmai_age_chosen) <= 1e-9,
        f"{context} does not attain its target CMAI age",
    )
    _require(
        abs(error_years) <= 1e-9,
        f"{context} carries a nonzero CMAI age error",
    )
    checks_all_pass = _boolean(row["checks_all_pass"], "checks_all_pass", context)
    inflections = _integer(row["inflections"], "inflections", context)
    _require(2 <= inflections <= 8, f"{context} inflection count is out of range")

    if checks_all_pass:
        _require(
            inflections <= 3,
            f"{context} passes checks with unexpected inflections {inflections}",
        )
    else:
        _require(
            row["status"] == "reused_qc"
            and row["target_source"] == "accepted_qc_front_end",
            f"{context} is a non-passing curve outside the inherited QC set",
        )
        _require(
            INHERITED_INFLECTION_RANGE[0]
            <= inflections
            <= INHERITED_INFLECTION_RANGE[1],
            f"{context} inherited inflection count is outside 4-8",
        )

    return {
        "uid": uid,
        "cell_key": cell_key,
        "model_id": row["model_id"],
        "province": row["province"],
        "tile_id": row["tile_id"],
        "ecozone": row["tile_ecozone"],
        "ecoprovince": row["tile_ecoprovince"],
        "species": row["species"],
        "species_group": row["species_group"],
        "target_cmai_age_years": target_age,
        "target_source": row["target_source"],
        "cmai_age_raw": cmai_age_raw,
        "cmai_age_chosen": cmai_age_chosen,
        "cmai_age_error_years": error_years,
        "cmai_value_raw": _number(row["cmai_value_raw"], "cmai_value_raw", context),
        "cmai_value_chosen": _number(
            row["cmai_value_chosen"], "cmai_value_chosen", context
        ),
        "cmai_ratio": _number(row["cmai_ratio"], "cmai_ratio", context),
        "p": _number(row["p"], "p", context),
        "s": _number(row["s"], "s", context),
        "J": _integer(row["J"], "J", context),
        "status": row["status"],
        "checks_all_pass": checks_all_pass,
        "inflections": inflections,
        "accepted_uid": _optional_integer(
            row["accepted_uid"], "accepted_uid", context
        ),
        "accepted_status": _optional_text(row["accepted_status"]),
    }


def _counted(values: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def _domain(counts: dict[str, int], key: str = "id") -> list[dict[str, Any]]:
    return [{key: value, "count": count} for value, count in counts.items()]


def _build_index(
    curves_payload: dict[str, Any],
    rows: list[dict[str, str]],
    source_manifest: dict[str, Any],
    source_hashes: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    curves_by_key = curves_payload["curves"]
    rows_by_key = {row["cell_key"]: row for row in rows}
    ordered_keys = sorted(
        curves_by_key,
        key=lambda key: (
            curves_by_key[key]["province"],
            curves_by_key[key]["tile_id"],
            curves_by_key[key]["species"],
            key,
        ),
    )

    curve_records: list[dict[str, Any]] = []
    province_curves: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(dict)
    tile_province_pairs: Counter[tuple[str, str]] = Counter()
    species_groups: dict[str, str] = {}

    for uid, cell_key in enumerate(ordered_keys, start=1):
        curve = curves_by_key[cell_key]
        row = rows_by_key[cell_key]
        for field, curve_field in (
            ("province", "province"),
            ("tile_id", "tile_id"),
            ("species", "species"),
            ("species_group", "species_group"),
            ("model_id", "model_id"),
        ):
            _require(
                curve[curve_field] == row[field],
                f"curve {cell_key} {field} does not match curve_metadata.csv",
            )
        _require(
            curve["tile_ecozone"] == row["tile_ecozone"],
            f"curve {cell_key} ecozone does not match curve_metadata.csv",
        )
        _require(
            curve["tile_ecoprovince"] == row["tile_ecoprovince"],
            f"curve {cell_key} ecoprovince does not match curve_metadata.csv",
        )
        target = curve.get("target") or {}
        front = curve.get("front") or {}
        metrics = curve.get("metrics") or {}
        checks = curve.get("checks") or {}
        _require(
            abs(float(target.get("target_cmai_age_years")) - float(row["target_cmai_age_years"]))
            <= 1e-9,
            f"curve {cell_key} target age does not match curve_metadata.csv",
        )
        _require(
            target.get("target_source") == row["target_source"],
            f"curve {cell_key} target source does not match curve_metadata.csv",
        )
        _require(
            int(metrics.get("cmai_age_raw")) == int(row["cmai_age_raw"])
            and int(metrics.get("cmai_age_chosen")) == int(row["cmai_age_chosen"]),
            f"curve {cell_key} CMAI ages do not match curve_metadata.csv",
        )
        _require(
            int(front.get("J")) == int(row["J"])
            and abs(float(front.get("p")) - float(row["p"])) <= 1e-9
            and abs(float(front.get("s")) - float(row["s"])) <= 1e-9,
            f"curve {cell_key} front parameters do not match curve_metadata.csv",
        )
        _require(
            bool(checks.get("all_pass")) == (row["checks_all_pass"] == "True")
            and int(checks.get("inflections")) == int(row["inflections"]),
            f"curve {cell_key} check fields do not match curve_metadata.csv",
        )
        _require(
            curve.get("status") == row["status"],
            f"curve {cell_key} status does not match curve_metadata.csv",
        )
        expected_accepted_uid = (
            int(row["accepted_uid"]) if row["accepted_uid"].strip() else None
        )
        record_accepted_uid = curve.get("accepted_uid")
        record_accepted_uid_int = (
            int(record_accepted_uid) if record_accepted_uid is not None else None
        )
        _require(
            record_accepted_uid_int == expected_accepted_uid,
            f"curve {cell_key} accepted UID does not match curve_metadata.csv",
        )
        _require(
            _optional_text(curve.get("accepted_status"))
            == _optional_text(row["accepted_status"]),
            f"curve {cell_key} accepted status does not match curve_metadata.csv",
        )

        _validate_curve_arrays(cell_key, curve, row)
        record = _metadata_record(uid, cell_key, row)
        previous_group = species_groups.setdefault(record["species"], record["species_group"])
        _require(
            previous_group == record["species_group"],
            f"species {record['species']} carries mixed species groups",
        )

        province = record["province"]
        province_curves[province][cell_key] = {
            "raw": [_round_volume(value) for value in curve["raw_volume"]],
            "chosen": [_round_volume(value) for value in curve["chosen_volume"]],
        }
        curve_records.append(record)
        tile_province_pairs[(record["tile_id"], province)] += 1

    _require(
        len(province_curves) == EXPECTED_PROVINCES,
        "province payload coverage changed",
    )
    _require(
        sum(len(items) for items in province_curves.values()) == EXPECTED_CURVES,
        "province payloads do not conserve curves",
    )

    tile_ids = _counted(record["tile_id"] for record in curve_records)
    province_counts = _counted(record["province"] for record in curve_records)
    ecozone_counts = _counted(record["ecozone"] for record in curve_records)
    ecoprovince_counts = _counted(record["ecoprovince"] for record in curve_records)
    species_counts = _counted(record["species"] for record in curve_records)
    species_group_counts = _counted(record["species_group"] for record in curve_records)
    target_source_counts = _counted(record["target_source"] for record in curve_records)
    status_counts = _counted(record["status"] for record in curve_records)

    _require(
        status_counts.get("built") == EXPECTED_BUILT
        and status_counts.get("reused_bc") == EXPECTED_REUSED_BC
        and status_counts.get("reused_qc") == EXPECTED_REUSED_QC,
        "status counts changed",
    )
    inherited_count = sum(not record["checks_all_pass"] for record in curve_records)
    _require(
        inherited_count == EXPECTED_INHERITED_QC,
        "inherited QC curve count changed",
    )

    tile_domain = [
        {"id": tile_id, "province": province, "count": count}
        for (tile_id, province), count in sorted(tile_province_pairs.items())
    ]
    _require(
        sum(item["count"] for item in tile_domain) == EXPECTED_CURVES,
        "tile domain does not conserve curves",
    )
    species_domain = [
        {"id": species, "species_group": group, "count": species_counts[species]}
        for species, group in sorted(species_groups.items())
    ]

    generated_utc = datetime.now(UTC).replace(microsecond=0).isoformat()
    index = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_utc": generated_utc,
        "ages": [1, EXPECTED_AGES],
        "count": EXPECTED_CURVES,
        "source_commit": str(source_manifest["source_commit"]),
        "source_commit_short": SOURCE_COMMIT,
        "labels": dict(LABELS),
        "caveat": CAVEAT,
        "caveats": dict(CAVEATS),
        "source": {
            "artifact": SOURCE_ARTIFACT,
            "schema_version": curves_payload["schema_version"],
            "generated_utc": curves_payload.get("generated_utc"),
            "source_commit": source_manifest["source_commit"],
            "counts": dict(source_manifest["counts"]),
            "target_sources": dict(source_manifest["target_sources"]),
            "inherited_qc_count": EXPECTED_INHERITED_QC,
            "inherited_qc_inflections": list(INHERITED_INFLECTION_RANGE),
        },
        "source_hashes": source_hashes,
        "counts": {
            "provinces": province_counts,
            "tiles": tile_ids,
            "tile_province_pairs": len(tile_province_pairs),
            "ecozones": ecozone_counts,
            "ecoprovinces": ecoprovince_counts,
            "species": species_counts,
            "species_groups": species_group_counts,
            "target_sources": target_source_counts,
            "statuses": status_counts,
        },
        "filter_domains": {
            "provinces": [
                {
                    "code": code,
                    "label": PROVINCE_LABELS[code],
                    "count": province_counts[code],
                }
                for code in sorted(province_counts)
            ],
            "tiles": tile_domain,
            "ecozones": _domain(ecozone_counts),
            "ecoprovinces": _domain(ecoprovince_counts),
            "species": species_domain,
            "species_groups": _domain(species_group_counts),
            "target_sources": _domain(target_source_counts),
            "statuses": _domain(status_counts),
        },
        "curves": curve_records,
    }
    return index, province_curves


def _build_province_payloads(
    province_curves: dict[str, dict[str, dict[str, list[float]]]]
) -> dict[str, dict[str, Any]]:
    return {
        code: {
            "schema_version": SCHEMA_VERSION,
            "artifact": ARTIFACT,
            "province": code,
            "province_label": PROVINCE_LABELS[code],
            "count": len(province_curves[code]),
            "ages": [1, EXPECTED_AGES],
            "curves": province_curves[code],
        }
        for code in sorted(province_curves)
    }


def build_payloads(
    root: Path,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    root = root.resolve()
    curves_payload, rows, source_manifest = _load_sources(root)
    source_hashes = _source_hashes(root, source_manifest)
    index, province_curves = _build_index(
        curves_payload, rows, source_manifest, source_hashes
    )
    return index, _build_province_payloads(province_curves)


def _dump_json(payload: dict[str, Any]) -> str:
    return (
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    )


def write_payloads(
    out_dir: Path,
    index: dict[str, Any],
    provinces: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    generated: list[dict[str, Any]] = []
    index_text = _dump_json(index)
    index_path = out_dir / INDEX_FILE
    index_path.write_text(index_text, encoding="utf-8")
    generated.append(
        {
            "path": INDEX_FILE,
            "bytes": index_path.stat().st_size,
            "sha256": _sha256_bytes(index_text.encode("utf-8")),
            "curves": index["count"],
        }
    )

    province_dir = out_dir / PROVINCE_DIR
    province_dir.mkdir(parents=True, exist_ok=True)
    for code in sorted(provinces):
        text = _dump_json(provinces[code])
        path = province_dir / f"{code}.json"
        path.write_text(text, encoding="utf-8")
        generated.append(
            {
                "path": f"{PROVINCE_DIR}/{code}.json",
                "bytes": path.stat().st_size,
                "sha256": _sha256_bytes(text.encode("utf-8")),
                "curves": provinces[code]["count"],
            }
        )
    return generated


def build_bundle(
    root: Path, out_dir: Path
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    index, provinces = build_payloads(root)
    generated = write_payloads(out_dir, index, provinces)
    return index, provinces, generated


def check_bundle(root: Path, out_dir: Path) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    committed_index_path = out_dir / INDEX_FILE
    _require(
        committed_index_path.is_file(),
        f"missing exported index: {committed_index_path}",
    )
    index, provinces = build_payloads(root)

    committed_text = committed_index_path.read_text(encoding="utf-8")
    committed_index = json.loads(committed_text)
    _require(
        committed_text == _dump_json(committed_index),
        "committed index.json is not in canonical export form",
    )
    committed_core = {
        key: value for key, value in committed_index.items() if key != "generated_utc"
    }
    fresh_core = {key: value for key, value in index.items() if key != "generated_utc"}
    _require(
        committed_core == fresh_core,
        "exported national front-end index is stale versus the source artifacts",
    )

    for code in sorted(provinces):
        path = out_dir / PROVINCE_DIR / f"{code}.json"
        _require(path.is_file(), f"missing exported province payload: {path}")
        text = path.read_text(encoding="utf-8")
        committed = json.loads(text)
        _require(
            text == _dump_json(committed),
            f"committed province/{code}.json is not in canonical export form",
        )
        _require(
            committed == provinces[code],
            f"exported province/{code}.json is stale versus the source artifacts",
        )

    extra = sorted(
        path.name
        for path in (out_dir / PROVINCE_DIR).glob("*.json")
        if path.stem not in provinces
    )
    _require(not extra, f"unexpected province payloads: {extra}")

    total_bytes = committed_index_path.stat().st_size + sum(
        (out_dir / PROVINCE_DIR / f"{code}.json").stat().st_size
        for code in provinces
    )
    return {
        "ok": True,
        "curves": index["count"],
        "provinces": len(provinces),
        "bytes": total_bytes,
        "index_sha256": _sha256_bytes(committed_text.encode("utf-8")),
    }


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root, help="Repository root")
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / OUTPUT_DIR,
        help="National front-end export directory",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the committed export against the source artifacts",
    )
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        result = check_bundle(args.root, args.out)
        print(json.dumps(result, indent=2))
        return 0

    index, provinces, generated = build_bundle(args.root.resolve(), args.out.resolve())
    print(
        json.dumps(
            {
                "curves": index["count"],
                "provinces": len(provinces),
                "generated_files": len(generated),
                "bytes": sum(item["bytes"] for item in generated),
                "out": str(args.out),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
