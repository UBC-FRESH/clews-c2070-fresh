"""Export the Quebec PEP observed plot-visit cloud for the yield-curve explorer.

The source is the harmonised QC PEP visit table built from the provincial
permanent-sample-plot programme.  Each visit carries taper-integrated total
stem volume (stump to tip), gross merchantable volume (9 cm inside-bark top),
and a dominant study-tree age measured at core height.  QC PEP age is therefore
*not* the BC total-age convention used by the PSP overlay.

The export samples up to 12 visits per ``tile_id x 10-year age bin`` stratum so
the browser payload stays in the low-megabyte range while retaining every
QC RSYC tile that carries observations.  Total and merchantable volume remain
separate fields; the UI plots total stem volume.

Usage:
    .venv/bin/python workflows/ui/export_qc_pep_ui.py
    .venv/bin/python workflows/ui/export_qc_pep_ui.py --check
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
ARTIFACT = "ui_yield_curves_qc_pep_v1"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
OUTPUT_FILE = "psp_qc.json"
SOURCE_CSV = Path("tmp/qc_pep/qc_plot_observations.csv")
CURVE_METADATA = Path("data/derived/national/rsyc_transform_natural_v1/curve_metadata.csv")
TILE_LIBRARY = Path("data/raw/national/rsyc/RSYC_tiles.gpkg")
TILE_CRS = "EPSG:3978"

PROVINCE = "QC"
PROVINCE_LABEL = "Quebec"
SEED = 20261129
PER_STRATUM = 12
AGE_BIN_WIDTH = 10
AGE_MIN = 1
AGE_MAX = 250
MATURE_AGE_MIN = 120
MATURE_AGE_MAX = 200
FALLBACK_MIN_POINTS = 5
ENVELOPE_RATIO = 1.5

BASIS = "QC PEP observed total stem volume (taper-integrated, stump to tip)"
BASIS_NOTE = (
    "QC PEP = observed taper-integrated total stem volume (stump to tip); "
    "merchantable is the 9 cm inside-bark top. Age is the dominant study-tree "
    "median age at core height, not the BC total-age convention. Raw RSYC "
    "total is the comparable curve."
)
AGE_DEFINITION = (
    "Dominant study-tree median age at core height (age_cs); not BC total age."
)
VOLUME_DEFINITION = (
    "volume_total_m3ha = taper-integrated stem volume from stump to tip; "
    "volume_merch_m3ha = gross merchantable volume to a 9 cm inside-bark top."
)
LICENSE = "CC BY 4.0"
SOURCE_LABEL = (
    "Ministère des Ressources naturelles et des Forêts du Québec, "
    "placettes-échantillons permanentes (PEP)"
)


class QcPepExportError(SystemExit):
    """Raised when the QC PEP source or exported payload breaks its contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise QcPepExportError("export_qc_pep_ui: " + message)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _read_csv(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing source CSV: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _number(raw: str | None, field: str, context: str) -> float:
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError) as error:
        raise QcPepExportError(
            f"export_qc_pep_ui: invalid {field} in {context}: {raw!r}"
        ) from error
    _require(math.isfinite(value), f"non-finite {field} in {context}")
    return value


def _optional_number(raw: str | None, field: str, context: str) -> float | None:
    if raw is None or not str(raw).strip():
        return None
    return _number(raw, field, context)


def _round_volume(value: float) -> float:
    rounded = round(float(value), 1)
    _require(math.isfinite(rounded) and rounded >= 0.0, f"invalid volume {value}")
    return 0.0 if rounded == 0 else rounded


def _age_bin_start(age: float) -> int:
    return AGE_MIN + int((age - AGE_MIN) // AGE_BIN_WIDTH) * AGE_BIN_WIDTH


def _priority(seed: int, visit_id: str) -> bytes:
    return hashlib.sha256(f"{seed}|{visit_id}".encode("utf-8")).digest()


def _qc_tile_ids(root: Path) -> list[str]:
    rows = _read_csv(root / CURVE_METADATA)
    tile_ids = sorted({row["tile_id"] for row in rows if row["province"] == PROVINCE})
    _require(len(tile_ids) > 0, "QC curve metadata has no tile identifiers")
    return tile_ids


def _join_tiles(root: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import geopandas as gpd
    from shapely.geometry import Point

    tile_ids = set(_qc_tile_ids(root))
    tiles = gpd.read_file(root / TILE_LIBRARY).to_crs(TILE_CRS)
    tiles = tiles[tiles["TileID"].isin(tile_ids)]
    _require(len(tiles) == len(tile_ids), "an RSYC QC tile has no geometry")

    points = gpd.GeoDataFrame(
        rows,
        geometry=[Point(row["lon"], row["lat"]) for row in rows],
        crs="EPSG:4326",
    ).to_crs(TILE_CRS)
    joined = gpd.sjoin(points, tiles[["TileID", "geometry"]], how="inner", predicate="within")
    _require(not joined.index.duplicated().any(), "a QC PEP plot joined more than one tile")
    joined = joined.drop(columns=["index_right", "geometry"])
    return joined.to_dict("records")


def _build_payload(root: Path, source: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    path = (Path(source) if source is not None else root / SOURCE_CSV).resolve()
    _require(path.is_file(), f"missing QC PEP observation CSV: {path}")
    try:
        source_key = path.relative_to(root).as_posix()
    except ValueError as error:
        raise QcPepExportError(
            "export_qc_pep_ui: the QC PEP observation CSV must live inside the repository root"
        ) from error

    rows = _read_csv(path)
    _require(len(rows) > 0, "QC PEP source has no visits")

    candidates: list[dict[str, Any]] = []
    excluded = 0
    for line_number, row in enumerate(rows, start=2):
        context = f"QC PEP row {line_number}"
        lat = _optional_number(row.get("latitude"), "latitude", context)
        lon = _optional_number(row.get("longitude"), "longitude", context)
        age = _optional_number(row.get("age"), "age", context)
        total = _optional_number(row.get("volume_total_m3ha"), "volume_total_m3ha", context)
        merch = _optional_number(row.get("volume_merch_m3ha"), "volume_merch_m3ha", context)
        if lat is None or lon is None or age is None or total is None:
            excluded += 1
            continue
        if not (AGE_MIN <= age <= AGE_MAX) or total <= 0.0:
            excluded += 1
            continue
        if merch is not None:
            _require(
                merch <= total + 1e-6,
                f"merchantable volume exceeds total in {context}",
            )
        group = (row.get("leading_group") or "").strip()
        _require(group, f"missing leading_group in {context}")
        plot_id = (row.get("plot_id") or "").strip()
        visit_id = (row.get("visit_id") or "").strip()
        _require(plot_id and visit_id, f"missing plot/visit identity in {context}")
        candidates.append(
            {
                "plot_id": plot_id,
                "visit_id": visit_id,
                "visit": int(round(_number(row.get("visit_no") or "1", "visit_no", context))),
                "tile_id": "",
                "lat": lat,
                "lon": lon,
                "bec": (row.get("zone_veg") or "").strip(),
                "bec_name": (row.get("zone_veg_name") or "").strip(),
                "reg_eco": (row.get("reg_eco") or "").strip(),
                "dom_bio": (row.get("dom_bio") or "").strip(),
                "dom_bio_name": (row.get("dom_bio_name") or "").strip(),
                "species": group,
                "group": group,
                "age": round(float(age), 1),
                "volume_total": float(_round_volume(total)),
                "volume_merch": None if merch is None else float(_round_volume(merch)),
                "n_trees": None
                if row.get("n_trees_live") is None or not str(row.get("n_trees_live")).strip()
                else int(round(_number(row.get("n_trees_live"), "n_trees_live", context))),
                "year": int(_number(row.get("year"), "year", context))
                if str(row.get("year") or "").strip()
                else None,
            }
        )

    _require(candidates, "no QC PEP visits passed the volume/age filter")
    joined = _join_tiles(root, candidates)

    strata: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in joined:
        tile_id = str(row.get("TileID") or "").strip()
        _require(tile_id, "QC PEP tile join produced an empty tile_id")
        row["tile_id"] = tile_id
        strata[(tile_id, _age_bin_start(float(row["age"])))].append(row)

    sampled: list[dict[str, Any]] = []
    for key in sorted(strata):
        bucket = sorted(
            strata[key],
            key=lambda row: (_priority(SEED, row["visit_id"]), row["visit_id"]),
        )
        sampled.extend(bucket[:PER_STRATUM])

    _require(sampled, "QC PEP sampling produced no points")
    sampled.sort(key=lambda row: (row["tile_id"], row["age"], row["plot_id"], row["visit"]))

    points = []
    for row in sampled:
        points.append(
            {
                "plot_id": row["plot_id"],
                "visit": int(row["visit"]),
                "visit_id": row["visit_id"],
                "tile_id": row["tile_id"],
                "bec": row["bec"],
                "bec_name": row["bec_name"],
                "reg_eco": row["reg_eco"],
                "dom_bio": row["dom_bio"],
                "dom_bio_name": row["dom_bio_name"],
                "species": row["species"],
                "group": row["group"],
                "age": row["age"],
                "volume_total": row["volume_total"],
                "volume_merch": row["volume_merch"],
                "n_trees": row["n_trees"],
                "year": row["year"],
            }
        )

    points_by_tile: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for point in points:
        points_by_tile[point["tile_id"]].append(point)
    _require(len(points_by_tile) >= 40, f"QC PEP tile coverage collapsed: {len(points_by_tile)}")

    tiles = []
    for tile_id in sorted(points_by_tile):
        tile_points = points_by_tile[tile_id]
        groups: dict[str, int] = defaultdict(int)
        for point in tile_points:
            groups[point["group"]] += 1
        mature = [
            point["volume_total"]
            for point in tile_points
            if MATURE_AGE_MIN <= point["age"] <= MATURE_AGE_MAX
        ]
        mature_median = round(float(median(mature)), 1) if mature else None
        tiles.append(
            {
                "tile_id": tile_id,
                "count": len(tile_points),
                "groups": dict(sorted(groups.items())),
                "mature_count": len(mature),
                "mature_median_m3ha": mature_median,
            }
        )

    ages = [point["age"] for point in points]
    source_record = {
        "path": source_key,
        "sha256": _sha256_file(path),
        "bytes": path.stat().st_size,
    }
    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "province": PROVINCE,
        "province_label": PROVINCE_LABEL,
        "labels": {
            "observed": True,
            "model_estimate": False,
            "policy_grade": False,
            "national_claim": False,
        },
        "basis": BASIS,
        "basis_note": BASIS_NOTE,
        "age_definition": AGE_DEFINITION,
        "volume_definition": VOLUME_DEFINITION,
        "license": LICENSE,
        "source": SOURCE_LABEL,
        "source_csv": source_key,
        "source_sha256": source_record["sha256"],
        "source_bytes": source_record["bytes"],
        "source_rows": len(rows),
        "eligible_rows": len(candidates),
        "excluded_rows": excluded,
        "count": len(points),
        "tile_count": len(tiles),
        "strata_sampled": len(strata),
        "per_stratum": PER_STRATUM,
        "sample_seed": SEED,
        "ages": [float(min(ages)), float(max(ages))],
        "mature_ages": [MATURE_AGE_MIN, MATURE_AGE_MAX],
        "fallback_min_points": FALLBACK_MIN_POINTS,
        "envelope_ratio": ENVELOPE_RATIO,
        "tiles": tiles,
        "points": points,
    }
    return payload, source_record


def summary(payload: dict[str, Any], sha256: str) -> dict[str, Any]:
    return {
        "province": payload["province"],
        "observed": True,
        "path": f"yield_curves/{OUTPUT_FILE}",
        "count": payload["count"],
        "tile_count": payload["tile_count"],
        "mature_tile_count": sum(
            1 for tile in payload["tiles"] if tile["mature_median_m3ha"] is not None
        ),
        "basis": payload["basis"],
        "basis_note": payload["basis_note"],
        "age_definition": payload["age_definition"],
        "source": payload["source"],
        "source_csv": payload["source_csv"],
        "source_sha256": payload["source_sha256"],
        "license": payload["license"],
        "ages": payload["ages"],
        "mature_ages": payload["mature_ages"],
        "fallback_min_points": payload["fallback_min_points"],
        "envelope_ratio": payload["envelope_ratio"],
        "sha256": sha256,
    }


def build_bundle(root: Path, out_dir: Path, source: Path | None = None) -> dict[str, Any]:
    payload, _ = _build_payload(root, source)
    text = _dump_json(payload)
    data = text.encode("utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / OUTPUT_FILE).write_text(text, encoding="utf-8")
    return {
        "points": payload["count"],
        "tiles": payload["tile_count"],
        "bytes": len(data),
        "sha256": _sha256_bytes(data),
        "out": str(out_dir / OUTPUT_FILE),
    }


def check_bundle(root: Path, out_dir: Path, source: Path | None = None) -> dict[str, Any]:
    path = out_dir / OUTPUT_FILE
    _require(path.is_file(), f"missing exported QC PEP payload: {path}")
    committed = json.loads(path.read_text(encoding="utf-8"))
    fresh, _ = _build_payload(root, source)
    _require(committed == fresh, "exported QC PEP payload is stale versus its source CSV")
    return {
        "ok": True,
        "points": fresh["count"],
        "tiles": fresh["tile_count"],
        "sha256": _sha256_bytes(path.read_bytes()),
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
        "--source",
        type=Path,
        default=None,
        help=f"QC PEP observation CSV inside the repository root (default: {SOURCE_CSV})",
    )
    parser.add_argument("--check", action="store_true", help="Verify the committed payload")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        print(json.dumps(check_bundle(args.root, args.out, args.source), indent=2))
        return 0
    print(json.dumps(build_bundle(args.root, args.out, args.source), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
