#!/usr/bin/env python3
"""Build the committed RSYC tile -> BEC / QC dom_bio label map.

Observed PSP/PEP plots are the authority for every tile that has them.  Tiles
without plots are labelled by area overlay: BC BEC 250K polygons for the BEC
zone/subzone, and the Quebec bioclimatic-domain polygons for QC ``dom_bio``.
A tile that is not covered by a polygon may use the nearest authoritative
polygon only when it is close; otherwise it stays ``unknown``.

The output is deterministic apart from ``generated_utc``.  Polygon inputs stay
under ``tmp/`` and are not committed.  No portal, WS4, OSeCAN, chain, or data
submodule file is touched.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely import make_valid

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TILES = REPO_ROOT / "data/raw/national/rsyc/RSYC_tiles.gpkg"
DEFAULT_LIBRARY = (
    REPO_ROOT / "data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv"
)
DEFAULT_WEIGHTS = (
    REPO_ROOT / "data/derived/national/assortments/rsyc_tile_production/tile_ecodistrict_weights.csv"
)
DEFAULT_BUNDLE = REPO_ROOT / "ui/public/data/yield_curves"
DEFAULT_OUT = REPO_ROOT / "workflows/national/transform/config/tile_bec_dom_bio.json"
DEFAULT_BEC = Path("/srv/shared-data/gep/jupyterhub16-projects/tmp/bec/bec_biogeoclimatic_250k.gpkg")
DEFAULT_DOM_BIO = REPO_ROOT / "tmp/qc_dom_bio/dom_bio.geojson"
DOM_BIO_WFS = "https://geoegl.msp.gouv.qc.ca/ws/mffpecofor.fcgi"
DOM_BIO_LAYER = "ms:sh_dom_bio"
BEC_LAYER = "bec_biogeoclimatic_250k"
NEAREST_DOM_BIO_MAX_KM = 25.0

# Quebec's official domain names differ from the PEP label for code 5.  The
# PEP name is canonical here because every calibration join uses PEP labels.
QC_DOM_BIO_NAMES = {
    "1": "Érablière à caryer cordiforme",
    "2": "Érablière à tilleul",
    "3": "Érablière à bouleau jaune",
    "4": "Sapinière à bouleau jaune",
    "5": "Sapinière à bouleau blanc",
    "6": "Pessière à mousses",
    "7": "Pessière à lichens",
    "8": "Toundra forestière",
    "9": "Toundra à arbustes dressés",
    "10": "Toundra à arbustes prostrés",
}
QC_DOM_BIO_ALIASES = {
    "Sapinière à bouleau à papier": "Sapinière à bouleau blanc",
}


class TileLabelError(RuntimeError):
    """Raised when a tile label input is malformed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TileLabelError("tile labels: " + message)


def _dominant_by_weight(frame: pd.DataFrame, key: str, weight: str = "area") -> pd.Series:
    """Return the maximum-weight row per TileID, with its share of tile area."""
    if frame.empty:
        return pd.Series(dtype=object)
    grouped = frame.groupby(["TileID", key], as_index=False)[weight].sum()
    grouped["fraction"] = grouped[weight] / grouped.groupby("TileID")[weight].transform("sum")
    order = grouped.sort_values(["TileID", "fraction", weight], ascending=[True, False, False])
    return order.drop_duplicates("TileID").set_index("TileID")


def _tile_frame(path: Path, tile_ids: Iterable[str]) -> gpd.GeoDataFrame:
    wanted = {str(tile).upper() for tile in tile_ids}
    tiles = gpd.read_file(path, layer="RSYC_tiles")
    _require("TileID" in tiles.columns, f"{path} has no TileID column")
    tiles = tiles[tiles["TileID"].astype(str).str.upper().isin(wanted)].copy()
    tiles["TileID"] = tiles["TileID"].astype(str).str.upper()
    missing = wanted - set(tiles["TileID"])
    _require(not missing, f"RSYC tile layer is missing {sorted(missing)}")
    return tiles


def _normalise_bec_label(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"\.0+$", "", text)
    return re.sub(r"\s+", " ", text)


def _observed_bc(points: pd.DataFrame) -> pd.DataFrame:
    frame = points.copy()
    frame["zone"] = frame["bec"].astype(str).str.extract(r"^([A-Z]+)")[0]
    frame["label"] = frame["bec"].map(_normalise_bec_label)
    frame = frame.dropna(subset=["zone"])
    if frame.empty:
        return pd.DataFrame(
            columns=["observed_zone", "observed_label", "observed_share", "observed_points"]
        )
    # One plot contributes one label, so repeat visits do not dominate.
    plot_frame = frame.drop_duplicates("plot_id")
    rows: list[dict[str, Any]] = []
    for tile_id, tile in plot_frame.groupby("tile_id"):
        zone_counts = tile["zone"].value_counts()
        zone = str(zone_counts.index[0])
        label = str(tile["label"].value_counts().index[0])
        rows.append(
            {
                "TileID": str(tile_id).upper(),
                "observed_zone": zone,
                "observed_label": label,
                "observed_share": float(zone_counts.iloc[0] / len(tile)),
                "observed_points": len(tile),
            }
        )
    return pd.DataFrame(rows).set_index("TileID")


def _observed_qc(points: pd.DataFrame) -> pd.DataFrame:
    frame = points.copy()
    frame["code"] = frame["dom_bio"].astype(str).str.strip()
    frame["name"] = frame["dom_bio_name"].astype(str).str.strip()
    plot_frame = frame.drop_duplicates("plot_id")
    rows: list[dict[str, Any]] = []
    for tile_id, tile in plot_frame.groupby("tile_id"):
        code_counts = tile["code"].value_counts()
        code = str(code_counts.index[0])
        name = str(tile["name"].value_counts().index[0])
        rows.append(
            {
                "TileID": str(tile_id).upper(),
                "observed_code": code,
                "observed_name": name,
                "observed_share": float(code_counts.iloc[0] / len(tile)),
                "observed_points": len(tile),
            }
        )
    return pd.DataFrame(rows).set_index("TileID")


def _bec_overlay(
    tiles: gpd.GeoDataFrame, bec_path: Path
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame]:
    _require(bec_path.exists(), f"BEC polygon file not found: {bec_path}")
    bec = gpd.read_file(
        bec_path,
        layer=BEC_LAYER,
        columns=["ZONE", "SUBZONE", "VARIANT", "BGC_LABEL"],
    )
    _require(not bec.empty, "BEC polygon layer is empty")
    bec["geometry"] = bec.geometry.apply(make_valid)
    bec = bec[bec.geometry.notna() & ~bec.geometry.is_empty].copy()
    projected_tiles = tiles.to_crs(bec.crs)
    intersection = gpd.overlay(
        projected_tiles[["TileID", "geometry"]],
        bec[["ZONE", "BGC_LABEL", "geometry"]],
        how="intersection",
        keep_geom_type=True,
    )
    _require(not intersection.empty, "BEC overlay produced no intersections")
    intersection["area"] = intersection.geometry.area
    zone = _dominant_by_weight(intersection, "ZONE")
    label = _dominant_by_weight(intersection, "BGC_LABEL")
    covered = intersection.groupby("TileID")["area"].sum().rename("covered_area")
    tile_area = projected_tiles.set_index("TileID").geometry.area.rename("tile_area")
    coverage = (covered / tile_area).rename("coverage")
    return zone, label, coverage


def _download_dom_bio(destination: Path, timeout: int = 180) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    query = urllib.parse.urlencode(
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeName": DOM_BIO_LAYER,
            "outputFormat": "application/json; subtype=geojson; charset=iso-8859-1",
        }
    )
    with urllib.request.urlopen(f"{DOM_BIO_WFS}?{query}", timeout=timeout) as response:
        payload = response.read()
    destination.write_bytes(payload)


def _load_dom_bio(path: Path, *, download: bool) -> gpd.GeoDataFrame:
    if download and not path.exists():
        _download_dom_bio(path)
    _require(path.exists(), f"QC dom_bio polygon file not found: {path} (use --download-dom-bio)")
    frame = gpd.read_file(path, columns=["DOM_BIO", "NOM_DB"])
    _require(not frame.empty, "QC dom_bio polygon layer is empty")
    frame["DOM_BIO"] = frame["DOM_BIO"].astype(str).str.strip()
    frame["name"] = frame["NOM_DB"].map(
        lambda value: QC_DOM_BIO_ALIASES.get(str(value).strip(), str(value).strip())
    )
    frame["name"] = frame.apply(
        lambda row: QC_DOM_BIO_NAMES.get(str(row["DOM_BIO"]), str(row["name"])),
        axis=1,
    )
    frame = frame.to_crs(3978)
    frame["geometry"] = frame.geometry.apply(make_valid)
    return frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()


def _dom_bio_overlay(
    tiles: gpd.GeoDataFrame,
    dom_bio_path: Path,
    *,
    download: bool,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    dom_bio = _load_dom_bio(dom_bio_path, download=download)
    projected_tiles = tiles.to_crs(dom_bio.crs)
    intersection = gpd.overlay(
        projected_tiles[["TileID", "geometry"]],
        dom_bio[["DOM_BIO", "name", "geometry"]],
        how="intersection",
        keep_geom_type=True,
    )
    _require(not intersection.empty, "QC dom_bio overlay produced no intersections")
    intersection["area"] = intersection.geometry.area
    code = _dominant_by_weight(intersection, "DOM_BIO")
    covered = intersection.groupby("TileID")["area"].sum().rename("covered_area")
    tile_area = projected_tiles.set_index("TileID").geometry.area.rename("tile_area")
    coverage = (covered / tile_area).rename("coverage")
    # Cache the chosen name beside the dominant code.  A plain index join would
    # align the tile index to the DOM_BIO index and silently produce NaN names.
    names = dom_bio.drop_duplicates("DOM_BIO").set_index("DOM_BIO")["name"]
    code["dominant_name"] = code["DOM_BIO"].map(names)
    return code.join(coverage), dom_bio


def _nearest_dom_bio(
    tile: Any,
    dom_bio: gpd.GeoDataFrame,
    *,
    max_km: float,
) -> dict[str, Any] | None:
    distances = dom_bio.geometry.distance(tile)
    if distances.empty:
        return None
    index = distances.idxmin()
    distance_km = float(distances.loc[index]) / 1000.0
    if not math.isfinite(distance_km) or distance_km > max_km:
        return None
    row = dom_bio.loc[index]
    return {
        "code": str(row["DOM_BIO"]),
        "name": str(row["name"]),
        "distance_km": distance_km,
    }


def _ecozone_weights(path: Path, tile_ids: Iterable[str]) -> pd.DataFrame:
    weights = pd.read_csv(path)
    required = {"tile_id", "ecozone", "ecoprovince", "intersection_area_ha"}
    missing = required - set(weights.columns)
    _require(not missing, f"tile ecozone weights missing columns: {sorted(missing)}")
    wanted = {str(tile).upper() for tile in tile_ids}
    weights = weights[weights["tile_id"].astype(str).str.upper().isin(wanted)].copy()
    weights["TileID"] = weights["tile_id"].astype(str).str.upper()
    grouped = (
        weights.groupby(["TileID", "ecozone", "ecoprovince"], as_index=False)["intersection_area_ha"].sum()
    )
    grouped["fraction"] = grouped["intersection_area_ha"] / grouped.groupby("TileID")[
        "intersection_area_ha"
    ].transform("sum")
    order = grouped.sort_values(["TileID", "fraction"], ascending=[True, False])
    return order.drop_duplicates("TileID").set_index("TileID")


def _confidence(
    source: str,
    fraction: float | None,
    coverage: float | None,
    observed_share: float | None = None,
) -> str:
    if source in {"psp_observed", "pep_observed"}:
        if observed_share is not None and observed_share >= 0.60:
            return "high"
        if observed_share is not None and observed_share >= 0.45:
            return "medium"
        return "low"
    if source == "nearest_dom_bio":
        return "low"
    if source.endswith("_polygon"):
        if fraction is not None and coverage is not None and coverage >= 0.95 and fraction >= 0.75:
            return "high"
        if fraction is not None and coverage is not None and coverage >= 0.80 and fraction >= 0.50:
            return "medium"
        return "low"
    return "none"


def _record_for_bc(
    tile_id: str,
    observed: Mapping[str, Any] | None,
    polygon: Mapping[str, Any] | None,
    ecozone: Mapping[str, Any] | None,
) -> dict[str, Any]:
    polygon_zone = str(polygon["ZONE"]) if polygon is not None else ""
    polygon_label = _normalise_bec_label(polygon["BGC_LABEL"]) if polygon is not None else ""
    polygon_fraction = float(polygon["fraction"]) if polygon is not None else None
    coverage = float(polygon["coverage"]) if polygon is not None else None
    observed_zone = str(observed["observed_zone"]) if observed is not None else ""
    observed_label = str(observed["observed_label"]) if observed is not None else ""
    observed_share = float(observed["observed_share"]) if observed is not None else None

    if observed_zone:
        zone = observed_zone
        zone_source = "psp_observed"
        subzone = observed_label or polygon_label
        subzone_source = "psp_observed" if observed_label else "bec_polygon"
    elif polygon_zone:
        zone = polygon_zone
        zone_source = "bec_polygon"
        subzone = polygon_label
        subzone_source = "bec_polygon"
    else:
        return {
            "province": "BC",
            "tile_id": tile_id,
            "bec_zone": "unknown",
            "bec_subzone": "unknown",
            "bec_zone_source": "unknown",
            "bec_subzone_source": "unknown",
            "bec_zone_fraction": None,
            "bec_subzone_fraction": None,
            "bec_polygon_coverage": coverage,
            "bec_observed_zone": observed_zone or None,
            "bec_observed_label": observed_label or None,
            "bec_observed_share": observed_share,
            "bec_observed_points": int(observed["observed_points"]) if observed is not None else 0,
            "bec_polygon_dominant_zone": polygon_zone or None,
            "bec_polygon_dominant_label": polygon_label or None,
            "bec_polygon_dominant_fraction": polygon_fraction,
            "bec_conflict": None,
            "confidence": "none",
            "ecozone": str(ecozone["ecozone"]) if ecozone is not None else "",
            "ecoprovince": str(ecozone["ecoprovince"]) if ecozone is not None else "",
            "ecozone_fraction": float(ecozone["fraction"]) if ecozone is not None else None,
        }

    zone_fraction = polygon_fraction if zone_source == "bec_polygon" else None
    conflict = None
    if observed_zone and polygon_zone and observed_zone != polygon_zone:
        conflict = {"observed_zone": observed_zone, "polygon_zone": polygon_zone}
    return {
        "province": "BC",
        "tile_id": tile_id,
        "bec_zone": zone,
        "bec_subzone": subzone,
        "bec_zone_source": zone_source,
        "bec_subzone_source": subzone_source,
        "bec_zone_fraction": zone_fraction,
        "bec_subzone_fraction": polygon_fraction if subzone_source == "bec_polygon" else None,
        "bec_polygon_coverage": coverage,
        "bec_observed_zone": observed_zone or None,
        "bec_observed_label": observed_label or None,
        "bec_observed_share": observed_share,
        "bec_observed_points": int(observed["observed_points"]) if observed is not None else 0,
        "bec_polygon_dominant_zone": polygon_zone or None,
        "bec_polygon_dominant_label": polygon_label or None,
        "bec_polygon_dominant_fraction": polygon_fraction,
        "bec_conflict": conflict,
        "confidence": _confidence(zone_source, zone_fraction, coverage, observed_share),
        "ecozone": str(ecozone["ecozone"]) if ecozone is not None else "",
        "ecoprovince": str(ecozone["ecoprovince"]) if ecozone is not None else "",
        "ecozone_fraction": float(ecozone["fraction"]) if ecozone is not None else None,
    }


def _record_for_qc(
    tile_id: str,
    observed: Mapping[str, Any] | None,
    polygon: Mapping[str, Any] | None,
    nearest: Mapping[str, Any] | None,
    ecozone: Mapping[str, Any] | None,
) -> dict[str, Any]:
    polygon_code = str(polygon["DOM_BIO"]) if polygon is not None else ""
    polygon_name = str(polygon["dominant_name"]) if polygon is not None else ""
    polygon_fraction = float(polygon["fraction"]) if polygon is not None else None
    coverage = float(polygon["coverage"]) if polygon is not None else None
    observed_code = str(observed["observed_code"]) if observed is not None else ""
    observed_name = str(observed["observed_name"]) if observed is not None else ""
    observed_share = float(observed["observed_share"]) if observed is not None else None

    if observed_code:
        code = observed_code
        name = observed_name
        source = "pep_observed"
    elif polygon_code:
        code = polygon_code
        name = polygon_name
        source = "dom_bio_polygon"
    elif nearest is not None:
        code = str(nearest["code"])
        name = str(nearest["name"])
        source = "nearest_dom_bio"
    else:
        code = ""
        name = "unknown"
        source = "unknown"

    conflict = None
    if observed_code and polygon_code and observed_code != polygon_code:
        conflict = {"observed_code": observed_code, "polygon_code": polygon_code}
    return {
        "province": "QC",
        "tile_id": tile_id,
        "dom_bio": name,
        "dom_bio_code": code or None,
        "dom_bio_source": source,
        "dom_bio_fraction": polygon_fraction if source in {"dom_bio_polygon", "nearest_dom_bio"} else None,
        "dom_bio_polygon_coverage": coverage,
        "dom_bio_observed": observed_name or None,
        "dom_bio_observed_code": observed_code or None,
        "dom_bio_observed_share": observed_share,
        "dom_bio_observed_points": int(observed["observed_points"]) if observed is not None else 0,
        "dom_bio_polygon_dominant": polygon_name or None,
        "dom_bio_polygon_dominant_code": polygon_code or None,
        "dom_bio_polygon_dominant_fraction": polygon_fraction,
        "nearest_dom_bio_distance_km": float(nearest["distance_km"]) if nearest is not None else None,
        "dom_bio_conflict": conflict,
        "confidence": _confidence(source, polygon_fraction, coverage, observed_share),
        "ecozone": str(ecozone["ecozone"]) if ecozone is not None else "",
        "ecoprovince": str(ecozone["ecoprovince"]) if ecozone is not None else "",
        "ecozone_fraction": float(ecozone["fraction"]) if ecozone is not None else None,
    }


def _row_lookup(frame: pd.DataFrame | None) -> dict[str, Mapping[str, Any]]:
    if frame is None or frame.empty:
        return {}
    return {str(index): row.to_dict() for index, row in frame.iterrows()}


def build_map(
    *,
    tiles_path: Path,
    library_path: Path,
    weights_path: Path,
    bundle_dir: Path,
    bec_path: Path,
    dom_bio_path: Path,
    download_dom_bio: bool,
    nearest_max_km: float = NEAREST_DOM_BIO_MAX_KM,
) -> dict[str, Any]:
    library = pd.read_csv(library_path, usecols=["tile_id", "province"])
    library = library.drop_duplicates(["tile_id", "province"])
    bc_tiles = sorted({str(value).upper() for value in library.loc[library["province"] == "BC", "tile_id"]})
    qc_tiles = sorted({str(value).upper() for value in library.loc[library["province"] == "QC", "tile_id"]})
    _require(bool(bc_tiles and qc_tiles), "library has no BC or QC tiles")

    tiles = _tile_frame(tiles_path, [*bc_tiles, *qc_tiles])
    tiles = tiles.set_index("TileID")
    ecozone_weights = _ecozone_weights(weights_path, [*bc_tiles, *qc_tiles])
    ecozone_rows = _row_lookup(ecozone_weights)

    bc_payload = json.loads((bundle_dir / "psp_bc.json").read_text(encoding="utf-8"))
    qc_payload = json.loads((bundle_dir / "psp_qc.json").read_text(encoding="utf-8"))
    bc_observed = _row_lookup(_observed_bc(pd.DataFrame(bc_payload.get("points", []))))
    qc_observed = _row_lookup(_observed_qc(pd.DataFrame(qc_payload.get("points", []))))

    bc_zone, bc_label, bc_coverage = _bec_overlay(tiles.loc[bc_tiles].reset_index(), bec_path)
    bc_zone_rows = _row_lookup(bc_zone)
    bc_coverage_rows = _row_lookup(bc_coverage.to_frame())
    bc_polygon: dict[str, dict[str, Any] | None] = {}
    for tile_id in bc_tiles:
        zone_row = bc_zone_rows.get(tile_id)
        if zone_row is None:
            bc_polygon[tile_id] = None
            continue
        label_row = bc_label.loc[tile_id].to_dict() if tile_id in bc_label.index else {}
        coverage_row = bc_coverage_rows.get(tile_id, {})
        bc_polygon[tile_id] = {
            **zone_row,
            "BGC_LABEL": label_row.get("BGC_LABEL"),
            "fraction_label": label_row.get("fraction", zone_row.get("fraction")),
            "coverage": coverage_row.get("coverage", 0.0),
        }

    qc_zone, dom_bio_polygons = _dom_bio_overlay(
        tiles.loc[qc_tiles].reset_index(), dom_bio_path, download=download_dom_bio
    )
    qc_zone_rows = _row_lookup(qc_zone)
    qc_polygon: dict[str, Mapping[str, Any] | None] = {
        tile_id: qc_zone_rows.get(tile_id) for tile_id in qc_tiles
    }
    projected_tiles = tiles.loc[qc_tiles].reset_index().to_crs(dom_bio_polygons.crs).set_index("TileID")
    nearest: dict[str, Mapping[str, Any] | None] = {}
    for tile_id in qc_tiles:
        if qc_polygon.get(tile_id) is not None:
            nearest[tile_id] = None
            continue
        nearest[tile_id] = _nearest_dom_bio(
            projected_tiles.loc[tile_id].geometry,
            dom_bio_polygons,
            max_km=nearest_max_km,
        )

    records: dict[str, dict[str, Any]] = {}
    for tile_id in bc_tiles:
        records[tile_id] = _record_for_bc(
            tile_id,
            bc_observed.get(tile_id),
            bc_polygon.get(tile_id),
            ecozone_rows.get(tile_id),
        )
    for tile_id in qc_tiles:
        records[tile_id] = _record_for_qc(
            tile_id,
            qc_observed.get(tile_id),
            qc_polygon.get(tile_id),
            nearest.get(tile_id),
            ecozone_rows.get(tile_id),
        )

    source_counts: dict[str, int] = defaultdict(int)
    confidence_counts: dict[str, int] = defaultdict(int)
    conflicts: list[dict[str, str]] = []
    unresolved: list[str] = []
    for tile_id, record in records.items():
        source = record["bec_zone_source"] if record["province"] == "BC" else record["dom_bio_source"]
        source_counts[source] += 1
        confidence_counts[str(record["confidence"])] += 1
        conflict = record.get("bec_conflict") or record.get("dom_bio_conflict")
        if conflict:
            conflicts.append({"tile_id": tile_id, **{str(key): str(value) for key, value in conflict.items()}})
        label = record["bec_zone"] if record["province"] == "BC" else record["dom_bio"]
        if label == "unknown":
            unresolved.append(tile_id)

    return {
        "schema_version": "tile-bec-dom-bio/1",
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "description": (
            "RSYC tile -> BC BEC zone/subzone and QC dom_bio labels. "
            "PSP/PEP observed dominant labels are authoritative; polygon area "
            "overlay is the fallback; unresolved tiles are explicit unknown."
        ),
        "policy": {
            "bc": (
                "BC PSP plot dominant BEC zone when the tile has plots; otherwise "
                "dominant BEC 250K polygon zone by tile intersection area. The "
                "subzone/label follows the same authority."
            ),
            "qc": (
                "QC PEP plot dominant dom_bio when the tile has plots; otherwise "
                "dominant bioclimatic-domain polygon by tile intersection area. "
                "A tile with no polygon intersection may use the nearest polygon "
                f"within {nearest_max_km:g} km; otherwise unknown."
            ),
            "unknown": "No observed or polygon/nearest authoritative label; never a default.",
        },
        "sources": {
            "bc_bec": {
                "path": str(bec_path),
                "layer": BEC_LAYER,
                "crs": "EPSG:3005",
                "licence": "Open Government Licence - British Columbia (OGL-BC)",
                "role": "BC BEC zone/subzone area overlay",
            },
            "qc_dom_bio": {
                "path": str(dom_bio_path),
                "wfs": DOM_BIO_WFS,
                "type_name": DOM_BIO_LAYER,
                "role": "QC bioclimatic domain area overlay",
            },
            "observations": {
                "bc": str(bundle_dir / "psp_bc.json"),
                "qc": str(bundle_dir / "psp_qc.json"),
                "role": "observed dominant label authority",
            },
            "ecozone": {
                "path": str(weights_path),
                "role": "ecozone/ecoprovince cross-check only",
            },
            "tiles": str(tiles_path),
        },
        "summary": {
            "tiles": len(records),
            "bc_tiles": len(bc_tiles),
            "qc_tiles": len(qc_tiles),
            "source_counts": dict(sorted(source_counts.items())),
            "confidence_counts": dict(sorted(confidence_counts.items())),
            "conflicts": len(conflicts),
            "conflict_tiles": conflicts,
            "unresolved": unresolved,
        },
        "tiles": dict(sorted(records.items())),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiles", type=Path, default=DEFAULT_TILES)
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--bundle-dir", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--bec", type=Path, default=DEFAULT_BEC)
    parser.add_argument("--dom-bio", type=Path, default=DEFAULT_DOM_BIO)
    parser.add_argument("--download-dom-bio", action="store_true")
    parser.add_argument("--nearest-dom-bio-max-km", type=float, default=NEAREST_DOM_BIO_MAX_KM)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_map(
        tiles_path=args.tiles,
        library_path=args.library,
        weights_path=args.weights,
        bundle_dir=args.bundle_dir,
        bec_path=args.bec,
        dom_bio_path=args.dom_bio,
        download_dom_bio=args.download_dom_bio,
        nearest_max_km=args.nearest_dom_bio_max_km,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload["summary"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
