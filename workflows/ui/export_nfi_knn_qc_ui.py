"""Export the QC NFI kNN 2011 250 m pixel cloud for the yield-curve explorer.

The product is the Beaudoin et al. kNN National Forest Inventory V1 mosaic
(2011) published by Natural Resources Canada / Canadian Forest Service.  The
2011 ``nfi_knn2011.zip`` download endpoint returns HTTP 404, so the three
aligned 250 m GeoTIFF layers are taken directly from the official map archive:

* ``NFI_MODIS250m_2011_kNN_Structure_Stand_Age_v1.tif``
* ``NFI_MODIS250m_2011_kNN_Structure_Volume_Total_v1.tif``
* ``NFI_MODIS250m_2011_kNN_Structure_Volume_Merch_v1.tif``

Pixels are restricted to the QC-assigned RSYC 150-km tiles, clipped to the
QC ADM1 boundary, and filtered to valid forest pixels (2011 treed proportion
>= 25%, age 1-250, total and merchantable volume >= 0, neither NoData nor
NaN).  The 25% threshold is the forest/nonforest split used by Beaudoin et
al. (2018).  A deterministic sample of up to 12 pixels per
``tile_id x 10-year age bin`` stratum is written to
``ui/public/data/yield_curves/nfi_knn_qc.json``.  Total and merchantable
volume stay in separate fields; the UI plots total volume.

The exporter is fail-closed: unexpected raster grids, CRS, metadata values, or
counts stop the export.  ``--check`` re-runs the extraction when the rasters
are materialized, otherwise it still validates the committed payload and its
hash links.

Usage:
    .venv/bin/python workflows/ui/export_nfi_knn_ui.py \
        --nfi-dir /tmp/opencode/nfi_knn2011
    .venv/bin/python workflows/ui/export_nfi_knn_ui.py --check \
        --nfi-dir /tmp/opencode/nfi_knn2011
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

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.mask import mask as raster_mask
from shapely.geometry import mapping
from shapely.ops import transform as shapely_transform

SCHEMA_VERSION = "yield-curves/1"
ARTIFACT = "ui_yield_curves_nfi_knn_qc_v1"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
OUTPUT_FILE = "nfi_knn_qc.json"
INDEX_FILE = "index.json"
MANIFEST_FILE = "manifest.json"

PROVINCE = "QC"
PROVINCE_LABEL = "Quebec"
VINTAGE = 2011
RESOLUTION_M = 250
SEED = 20261128
PER_STRATUM = 12
AGE_BIN_WIDTH = 10
AGE_MIN = 1
AGE_MAX = 250
NODATA = float(np.finfo(np.float32).min)

RASTER_DIR = Path("tmp/nfi_knn2011")
AGE_TIF = "NFI_MODIS250m_2011_kNN_Structure_Stand_Age_v1.tif"
TOTAL_TIF = "NFI_MODIS250m_2011_kNN_Structure_Volume_Total_v1.tif"
MERCH_TIF = "NFI_MODIS250m_2011_kNN_Structure_Volume_Merch_v1.tif"
LANDCOVER_TIF = "NFI_MODIS250m_2011_kNN_LandCover_VegTreed_v1.tif"
RASTER_MEMBERS = (AGE_TIF, TOTAL_TIF, MERCH_TIF, LANDCOVER_TIF)
VOLUME_RASTER_MEMBERS = (AGE_TIF, TOTAL_TIF, MERCH_TIF)

# ``LandCover_VegTreed`` is a continuous percent tree-cover layer (0-100),
# not a categorical class map.  Beaudoin et al. (2018) split the NFI photo
# plots into forest and nonforest at 25% tree cover, so the same threshold
# makes the kNN frame comparable with the forest-masked SCANFI sample.
FOREST_TREED_MIN_PCT = 25.0
LANDCOVER_CLASSES = {
    "treed": "VegTreed percent tree cover >= 25 (forest)",
    "nonforest": "VegTreed percent tree cover < 25 (nonforest)",
}
LANDCOVER_URL = (
    "https://ftp.maps.canada.ca/pub/nrcan_rncan/Forests_Foret/"
    "canada-forests-attributes_attributs-forests-canada/"
    "2011-attributes_attributs-2011/" + LANDCOVER_TIF
)
METADATA_FILES = (
    "open_canada_ec9e2659-1c29-4ddb-87a2-6aced147a990.json",
    "kNN_Structure_Volume_Total_600_250m_2011_metadata.xml",
    "Beaudoin_et_al_2017.pdf",
)
TILE_LIBRARY = Path("data/raw/national/rsyc/RSYC_tiles.gpkg")
CURVE_METADATA = Path("data/derived/national/rsyc_transform_natural_v1/curve_metadata.csv")
QC_BOUNDARY = Path("data/raw/boundaries/canada_adm1_geoboundaries_simplified.geojson")

BASIS_NOTE = (
    "NFI kNN 250 m, 2011, forest-masked (2011 VegTreed >= 25%); age is "
    "leading-species age; total includes dead/decayed wood; merchantable is "
    "separate. Not SCANFI 2025 age and not PSP."
)
SOURCE_LABEL = (
    "Beaudoin et al. kNN NFI V1 maps, 2011 "
    "(Natural Resources Canada, Canadian Forest Service)"
)
PRODUCT_LABEL = (
    "NFI_MODIS250m_2011_kNN_Structure_Stand_Age/Volume_Total/Volume_Merch_v1"
)
DATASET_URL = "https://open.canada.ca/data/en/dataset/ec9e2659-1c29-4ddb-87a2-6aced147a990"
LAYER_URL_ROOT = (
    "https://ftp.maps.canada.ca/pub/nrcan_rncan/Forests_Foret/"
    "canada-forests-attributes_attributs-forests-canada/"
    "2011-attributes_attributs-2011"
)
SUPPLEMENT_URL = (
    "https://cdnsciencepub.com/doi/suppl/10.1139/cjfr-2017-0184/"
    "suppl_file/cjfr-2017-0184suppla.pdf"
)
WMS_URL = "https://nfi.nfis.org/mapserver/cgi-bin/nfis-kNN_2011.cgi"

# The acquisition note called the product MODIS sinusoidal.  The actual
# GeoTIFFs and the product workbook both carry this Lambert Conformal Conic
# grid; the exporter records the raster truth and reports the discrepancy.
EXPECTED_RASTER_CRS_NAME = "NAD_1983_Canada_Lambert"
TILE_CRS = "EPSG:3978"


class NfiKnnExportError(SystemExit):
    """Raised when the NFI kNN source or exported payload breaks its contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise NfiKnnExportError("export_nfi_knn_ui: " + message)


def _read_csv(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing source CSV: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _load_json(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing JSON: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise NfiKnnExportError(
            f"export_nfi_knn_ui: invalid JSON in {path}: {error}"
        ) from error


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


def _round_one(value: float) -> float:
    rounded = round(float(value), 1)
    _require(math.isfinite(rounded) and rounded >= 0.0, f"invalid rounded value {value}")
    return 0.0 if rounded == 0 else rounded


def _qc_tile_ids(root: Path) -> list[str]:
    rows = _read_csv(root / CURVE_METADATA)
    tile_ids = sorted({row["tile_id"] for row in rows if row["province"] == PROVINCE})
    _require(len(tile_ids) == 93, f"QC tile list changed: {len(tile_ids)}")
    return tile_ids


def _metadata_quotes(raster_dir: Path) -> list[dict[str, str]]:
    """Return the 2011 product metadata quotes used by the export.

    The 2011 zip endpoint is HTTP 404.  The surviving authoritative sources
    are the Open Government record (vintage, 250 m, attribute list), the
    Beaudoin et al. 2018 supplementary Table S2 (attribute definitions and
    units), and the GeoTIFF itself (CRS, NoData, grid).
    """

    with rasterio.open(raster_dir / AGE_TIF) as dataset:
        _require(dataset.crs is not None, "2011 age GeoTIFF has no CRS")
        crs_name = CRS.from_wkt(dataset.crs.to_wkt()).name
        _require(crs_name == EXPECTED_RASTER_CRS_NAME, f"unexpected 2011 CRS: {crs_name}")
        _require(dataset.nodata == NODATA, f"unexpected 2011 NoData: {dataset.nodata}")
        _require(dataset.transform.a == RESOLUTION_M, "2011 raster resolution is not 250 m")

    return [
        {
            "field": "vintage",
            "value": "2011",
            "source": f"Open Government record title/notes, {DATASET_URL}",
        },
        {
            "field": "resolution_m",
            "value": "250 m by 250 m spatial resolution",
            "source": f"Open Government record notes, {DATASET_URL}",
        },
        {
            "field": "age",
            "definition": "Site age: Mean age of the leading species of polygons",
            "units": "years",
            "source": f"Beaudoin et al. 2018 Supplementary Table S2, {SUPPLEMENT_URL}",
        },
        {
            "field": "volume_total",
            "definition": "Total Volume: Mean total volume of polygons",
            "units": "m3/ha",
            "source": f"Beaudoin et al. 2018 Supplementary Table S2, {SUPPLEMENT_URL}",
        },
        {
            "field": "volume_merch",
            "definition": "Merchantable volume: Mean merchantable volume of polygons",
            "units": "m3/ha",
            "source": f"Beaudoin et al. 2018 Supplementary Table S2, {SUPPLEMENT_URL}",
        },
        {
            "field": "landcover",
            "value": "VegTreed percent tree cover; forest >= 25%",
            "definition": (
                "LandCover_VegTreed is continuous percent tree cover (0-100), "
                "not a categorical class map"
            ),
            "source": f"2011 land-cover GeoTIFF, {LANDCOVER_URL}",
        },
        {
            "field": "nodata",
            "value": repr(NODATA),
            "source": f"{AGE_TIF} GeoTIFF band NoData",
        },
        {
            "field": "crs",
            "value": EXPECTED_RASTER_CRS_NAME,
            "source": f"{AGE_TIF} GeoTIFF WKT",
        },
        {
            "field": "grid",
            "value": "250 m MODIS grid; distributed in NAD83 Canada Lambert Conformal Conic",
            "source": f"Open Government record notes and GeoTIFF WKT, {DATASET_URL}",
        },
    ]


def _resolve_raster_dir(root: Path, nfi_dir: Path | None) -> Path | None:
    candidates: list[Path] = []
    if nfi_dir is not None:
        candidates.append(Path(nfi_dir))
    else:
        candidates.extend([root / RASTER_DIR, Path("/tmp/opencode/nfi_knn2011")])
    for candidate in candidates:
        directory = candidate if candidate.is_absolute() else (root / candidate)
        if all((directory / name).is_file() for name in RASTER_MEMBERS):
            return directory.resolve()
    return None


def _load_tile_geometries(root: Path, tile_ids: list[str]) -> dict[str, Any]:
    import geopandas as gpd

    tiles = gpd.read_file(root / TILE_LIBRARY)
    _require(len(tiles) == 385, f"RSYC tile library changed: {len(tiles)}")
    _require("TileID" in tiles.columns, "RSYC tile library has no TileID")
    selected = tiles[tiles["TileID"].isin(tile_ids)].to_crs(TILE_CRS)
    _require(len(selected) == len(tile_ids), "an RSYC tile has no geometry")
    _require(selected["TileID"].is_unique, "RSYC tile identifiers are not unique")

    boundary = gpd.read_file(root / QC_BOUNDARY)
    _require("shapeISO" in boundary.columns, "QC boundary has no shapeISO")
    qc_rows = boundary[boundary["shapeISO"] == "CA-QB"].to_crs(TILE_CRS)
    _require(len(qc_rows) == 1, f"expected one QC boundary polygon, found {len(qc_rows)}")
    from shapely import make_valid

    qc_geometry = make_valid(qc_rows.geometry.apply(make_valid).union_all())
    _require(qc_geometry.is_valid and not qc_geometry.is_empty, "QC boundary is invalid")

    geometries: dict[str, Any] = {}
    for row in selected.itertuples(index=False):
        clipped = row.geometry.intersection(qc_geometry)
        if clipped.is_empty:
            geometries[str(row.TileID)] = None
            continue
        geometries[str(row.TileID)] = clipped
    return geometries


def _read_masked_windows(
    datasets: tuple[rasterio.io.DatasetReader, ...],
    geometry: Any,
) -> tuple[tuple[np.ndarray, ...], Any] | None:
    arrays: list[np.ndarray] = []
    transforms = []
    for dataset in datasets:
        try:
            data, transform = raster_mask(
                dataset,
                [mapping(geometry)],
                crop=True,
                all_touched=False,
                filled=False,
            )
        except ValueError:
            return None
        arrays.append(data[0])
        transforms.append(transform)
    first = transforms[0]
    _require(all(transform == first for transform in transforms), "raster windows are not aligned")
    first_shape = arrays[0].shape
    _require(all(array.shape == first_shape for array in arrays), "raster windows differ in shape")
    return tuple(arrays), first


def _raster_validity(
    age_array: np.ndarray,
    total_array: np.ndarray,
    merch_array: np.ndarray,
    nodata: float,
) -> np.ndarray:
    age_data = np.ma.getdata(age_array)
    total_data = np.ma.getdata(total_array)
    merch_data = np.ma.getdata(merch_array)
    valid = ~(
        np.ma.getmaskarray(age_array)
        | np.ma.getmaskarray(total_array)
        | np.ma.getmaskarray(merch_array)
    )
    valid &= np.isfinite(age_data) & np.isfinite(total_data) & np.isfinite(merch_data)
    valid &= age_data != nodata
    valid &= total_data != nodata
    valid &= merch_data != nodata
    valid &= (age_data >= AGE_MIN) & (age_data <= AGE_MAX)
    valid &= (total_data >= 0.0) & (merch_data >= 0.0)
    return valid


def _extract_points(
    root: Path,
    raster_dir: Path,
    tile_ids: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    geometries = _load_tile_geometries(root, tile_ids)
    age_path = raster_dir / AGE_TIF
    total_path = raster_dir / TOTAL_TIF
    merch_path = raster_dir / MERCH_TIF
    landcover_path = raster_dir / LANDCOVER_TIF

    with (
        rasterio.open(age_path) as age_dataset,
        rasterio.open(total_path) as total_dataset,
        rasterio.open(merch_path) as merch_dataset,
        rasterio.open(landcover_path) as landcover_dataset,
    ):
        datasets = (age_dataset, total_dataset, merch_dataset, landcover_dataset)
        _require(all(dataset.count == 1 for dataset in datasets), "raster band count changed")
        _require(
            all(dataset.transform == age_dataset.transform for dataset in datasets),
            "the NFI kNN rasters are not on the same grid",
        )
        _require(
            all(dataset.shape == age_dataset.shape for dataset in datasets),
            "the NFI kNN rasters differ in shape",
        )
        raster_crs = age_dataset.crs
        _require(raster_crs is not None, "NFI kNN raster has no CRS")
        raster_crs_name = CRS.from_wkt(raster_crs.to_wkt()).name
        _require(
            raster_crs_name == EXPECTED_RASTER_CRS_NAME,
            f"unexpected NFI kNN CRS: {raster_crs_name}",
        )
        nodata_values = {dataset.nodata for dataset in datasets}
        _require(nodata_values == {NODATA}, f"unexpected NFI kNN NoData values: {sorted(nodata_values)}")
        transform = age_dataset.transform
        _require(transform.a == RESOLUTION_M and transform.e == -RESOLUTION_M, "NFI kNN resolution changed")
        _require(transform.b == 0.0 and transform.d == 0.0, "NFI kNN grid is rotated")

        to_tile_crs = Transformer.from_crs(raster_crs, TILE_CRS, always_xy=True)
        to_raster_crs = Transformer.from_crs(TILE_CRS, raster_crs, always_xy=True)
        rng = np.random.default_rng(SEED)
        points: list[dict[str, Any]] = []
        tile_records: list[dict[str, Any]] = []
        strata: list[dict[str, Any]] = []
        available_by_bin: dict[int, int] = defaultdict(int)
        unmasked_available_by_bin: dict[int, int] = defaultdict(int)
        sampled_by_bin: dict[int, int] = defaultdict(int)
        unmasked_by_stratum: dict[tuple[str, int], int] = defaultdict(int)
        forest_by_stratum: dict[tuple[str, int], int] = defaultdict(int)
        unmasked_valid_pixels = 0
        forest_valid_pixels = 0

        for tile_id in sorted(tile_ids):
            geometry = geometries[tile_id]
            if geometry is None:
                continue
            geometry_raster = shapely_transform(to_raster_crs.transform, geometry)
            window = _read_masked_windows(datasets, geometry_raster)
            if window is None:
                continue
            (age_array, total_array, merch_array, landcover_array), window_transform = window
            treed = np.ma.getdata(landcover_array)
            treed_ok = (
                ~np.ma.getmaskarray(landcover_array)
                & np.isfinite(treed)
                & (treed != NODATA)
                & (treed >= 0.0)
                & (treed <= 100.0)
            )
            valid = _raster_validity(age_array, total_array, merch_array, NODATA) & treed_ok
            forest = valid & (treed >= FOREST_TREED_MIN_PCT)
            flat_valid = valid.ravel()
            flat_forest = forest.ravel()
            valid_count = int(flat_valid.sum())
            forest_count = int(flat_forest.sum())
            if valid_count == 0:
                continue
            unmasked_valid_pixels += valid_count
            forest_valid_pixels += forest_count

            age_data = np.ma.getdata(age_array).ravel()[flat_forest]
            total_data = np.ma.getdata(total_array).ravel()[flat_forest]
            merch_data = np.ma.getdata(merch_array).ravel()[flat_forest]
            treed_data = treed.ravel()[flat_forest]
            flat_indices = np.flatnonzero(flat_forest)
            bin_index = np.floor((age_data - AGE_MIN) / AGE_BIN_WIDTH).astype(np.int16)
            np.clip(bin_index, 0, (AGE_MAX - AGE_MIN) // AGE_BIN_WIDTH, out=bin_index)

            all_age_data = np.ma.getdata(age_array).ravel()[flat_valid]
            all_bin_index = np.floor((all_age_data - AGE_MIN) / AGE_BIN_WIDTH).astype(np.int16)
            np.clip(all_bin_index, 0, (AGE_MAX - AGE_MIN) // AGE_BIN_WIDTH, out=all_bin_index)

            for bin_id in range((AGE_MAX - AGE_MIN) // AGE_BIN_WIDTH + 1):
                bin_start = AGE_MIN + bin_id * AGE_BIN_WIDTH
                forest_available = int(np.count_nonzero(bin_index == bin_id))
                unmasked_available = int(np.count_nonzero(all_bin_index == bin_id))
                forest_by_stratum[(tile_id, bin_start)] = forest_available
                unmasked_by_stratum[(tile_id, bin_start)] = unmasked_available
                if unmasked_available:
                    unmasked_available_by_bin[bin_start] += unmasked_available
                if forest_available == 0:
                    continue
                available_by_bin[bin_start] += forest_available

            if forest_count == 0:
                continue

            # One PCG64 priority per forest pixel; keeping the lowest
            # priorities per age bin is a uniform sample without replacement
            # per stratum.
            priorities = rng.random(forest_count)
            order = np.argsort(priorities, kind="stable")
            sampled = np.zeros((AGE_MAX - AGE_MIN) // AGE_BIN_WIDTH + 1, dtype=np.int32)
            chosen_positions: list[int] = []
            for position in order:
                bin_id = int(bin_index[position])
                if sampled[bin_id] >= PER_STRATUM:
                    continue
                sampled[bin_id] += 1
                chosen_positions.append(int(position))
            chosen_positions.sort()

            row_offset = round((window_transform.f - transform.f) / transform.e)
            col_offset = round((window_transform.c - transform.c) / transform.a)
            _require(
                abs(window_transform.f - transform.f - row_offset * transform.e) < 1e-6
                and abs(window_transform.c - transform.c - col_offset * transform.a) < 1e-6,
                f"tile {tile_id} window does not align to the NFI kNN grid",
            )
            window_width = age_array.shape[1]
            for position in chosen_positions:
                local_row, local_col = divmod(int(flat_indices[position]), window_width)
                row = row_offset + local_row
                col = col_offset + local_col
                x_source, y_source = window_transform * (local_col + 0.5, local_row + 0.5)
                x_tile, y_tile = to_tile_crs.transform(x_source, y_source)
                points.append(
                    {
                        "tile_id": tile_id,
                        "age": _round_one(float(age_data[position])),
                        "vol_total": _round_one(float(total_data[position])),
                        "vol_merch": _round_one(float(merch_data[position])),
                        "treed_pct": _round_one(float(treed_data[position])),
                        "forest": True,
                        "x": round(float(x_tile), 1),
                        "y": round(float(y_tile), 1),
                        "row": row,
                        "col": col,
                    }
                )

            for bin_id in range(sampled.size):
                if sampled[bin_id] == 0:
                    continue
                bin_start = AGE_MIN + bin_id * AGE_BIN_WIDTH
                sampled_by_bin[bin_start] += int(sampled[bin_id])
                strata.append(
                    {
                        "tile_id": tile_id,
                        "age_bin_start": bin_start,
                        "age_bin_end": min(bin_start + AGE_BIN_WIDTH - 1, AGE_MAX),
                        "available_pixels": int(np.count_nonzero(bin_index == bin_id)),
                        "available_pixels_unmasked": unmasked_by_stratum[(tile_id, bin_start)],
                        "sampled_points": int(sampled[bin_id]),
                    }
                )

            tile_records.append(
                {
                    "tile_id": tile_id,
                    "count": int(sampled.sum()),
                    "valid_pixels": forest_count,
                    "unmasked_valid_pixels": valid_count,
                    "excluded_nonforest_pixels": valid_count - forest_count,
                    "valid_age_range": [
                        _round_one(float(age_data.min())) if float(age_data.min()) >= AGE_MIN else AGE_MIN,
                        _round_one(float(age_data.max())) if float(age_data.max()) <= AGE_MAX else AGE_MAX,
                    ],
                }
            )

    _require(len(points) > 0, "no forest-masked NFI kNN pixels were sampled")
    emptied = [
        {
            "tile_id": tile_id,
            "age_bin_start": start,
            "unmasked_available_pixels": count,
        }
        for (tile_id, start), count in sorted(unmasked_by_stratum.items())
        if count > 0 and forest_by_stratum.get((tile_id, start), 0) == 0
    ]
    diagnostics = {
        "unmasked_valid_pixels": unmasked_valid_pixels,
        "forest_valid_pixels": forest_valid_pixels,
        "excluded_nonforest_pixels": unmasked_valid_pixels - forest_valid_pixels,
        "available_by_bin": dict(available_by_bin),
        "unmasked_available_by_bin": dict(unmasked_available_by_bin),
        "sampled_by_bin": dict(sampled_by_bin),
        "strata_emptied_by_mask": emptied,
    }
    points.sort(key=lambda point: (point["tile_id"], point["age"], point["row"], point["col"]))
    tile_records.sort(key=lambda tile: tile["tile_id"])
    strata.sort(key=lambda stratum: (stratum["tile_id"], stratum["age_bin_start"]))
    return points, tile_records, strata, diagnostics


def _source_hashes(raster_dir: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    hashed = [*RASTER_MEMBERS, *(f"{name}.aux.xml" for name in RASTER_MEMBERS)]
    hashed.extend(name for name in METADATA_FILES if (raster_dir / name).is_file())
    for name in hashed:
        path = raster_dir / name
        _require(path.is_file(), f"missing hashed source member: {path}")
        records[name] = {"sha256": _sha256_file(path), "bytes": path.stat().st_size}
    return records


def _build_payload(
    root: Path,
    nfi_dir: Path | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    raster_dir = _resolve_raster_dir(root, nfi_dir)
    if raster_dir is None:
        raise NfiKnnExportError(
            "export_nfi_knn_ui: NFI kNN rasters are not materialized; "
            f"extract {', '.join(RASTER_MEMBERS)} to {RASTER_DIR} or pass --nfi-dir"
        )
    tile_ids = _qc_tile_ids(root)
    quotes = _metadata_quotes(raster_dir)
    points, tiles, strata, diagnostics = _extract_points(root, raster_dir, tile_ids)
    with rasterio.open(raster_dir / AGE_TIF) as age_dataset:
        raster_wkt = age_dataset.crs.to_wkt()
    forest_valid_pixels = diagnostics["forest_valid_pixels"]
    age_bins = [
        {
            "age_bin_start": start,
            "age_bin_end": min(start + AGE_BIN_WIDTH - 1, AGE_MAX),
            "available_pixels": diagnostics["available_by_bin"][start],
            "available_pixels_unmasked": diagnostics["unmasked_available_by_bin"][start],
            "sampled_points": diagnostics["sampled_by_bin"].get(start, 0),
        }
        for start in sorted(diagnostics["available_by_bin"])
    ]

    ages = [min(point["age"] for point in points), max(point["age"] for point in points)]
    count = len(points)
    tile_count = len(tiles)
    _require(tile_count > 0, "no QC tile carries a sample")
    _require(sum(tile["count"] for tile in tiles) == count, "tile counts do not conserve")
    _require(sum(stratum["sampled_points"] for stratum in strata) == count, "stratum counts do not conserve")
    _require(
        all(stratum["sampled_points"] <= PER_STRATUM for stratum in strata),
        "a stratum exceeds the per-stratum sample cap",
    )

    checks = [
        {"name": "count", "ok": count == len(points), "detail": count},
        {"name": "tile_count", "ok": tile_count == len(tiles), "detail": tile_count},
        {
            "name": "age_range",
            "ok": AGE_MIN <= ages[0] <= ages[1] <= AGE_MAX,
            "detail": ages,
        },
        {
            "name": "no_invalid_volume",
            "ok": all(
                math.isfinite(point["vol_total"])
                and point["vol_total"] >= 0.0
                and math.isfinite(point["vol_merch"])
                and point["vol_merch"] >= 0.0
                for point in points
            ),
            "detail": count,
        },
        {
            "name": "basis_separated",
            "ok": all(
                isinstance(point["vol_total"], float) and isinstance(point["vol_merch"], float)
                for point in points
            ),
            "detail": "vol_total and vol_merch are separate fields",
        },
        {
            "name": "forest_mask",
            "ok": all(
                point["forest"] is True
                and math.isfinite(point["treed_pct"])
                and point["treed_pct"] >= FOREST_TREED_MIN_PCT
                and point["treed_pct"] <= 100.0
                for point in points
            ),
            "detail": {
                "threshold_pct": FOREST_TREED_MIN_PCT,
                "forest_pixels": forest_valid_pixels,
                "excluded_nonforest_pixels": diagnostics["excluded_nonforest_pixels"],
            },
        },
        {
            "name": "valid_pixels",
            "ok": forest_valid_pixels >= count,
            "detail": forest_valid_pixels,
        },
        {
            "name": "sample_cap",
            "ok": sum(diagnostics["sampled_by_bin"].values()) == count,
            "detail": {"strata": len(strata), "seed": SEED, "per_stratum": PER_STRATUM},
        },
    ]
    _require(all(check["ok"] for check in checks), "NFI kNN payload validation failed")

    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "province": PROVINCE,
        "province_label": PROVINCE_LABEL,
        "species": "all species",
        "product": PRODUCT_LABEL,
        "source": SOURCE_LABEL,
        "source_dataset_url": DATASET_URL,
        "source_layer_url_root": LAYER_URL_ROOT,
        "source_wms": WMS_URL,
        "source_archive": None,
        "source_members": list(RASTER_MEMBERS),
        "vintage": VINTAGE,
        "resolution_m": RESOLUTION_M,
        "crs": {
            "raster": EXPECTED_RASTER_CRS_NAME,
            "raster_wkt": raster_wkt,
            "tiles": TILE_CRS,
            "acquisition_note": (
                "The Open Government record describes the 250 m MODIS grid; "
                "the 2011 GeoTIFFs carry NAD83 Canada Lambert Conformal Conic. "
                "The nfi_knn2011.zip endpoint returned HTTP 404, so the "
                "individual official 2011 GeoTIFFs, including the land-cover "
                "layer, were used."
            ),
        },
        "nodata": NODATA,
        "basis": {
            "plotted": "total",
            "total": "Mean total volume of polygons",
            "merchantable": "Mean merchantable volume of polygons",
            "volume_units": "m3/ha",
            "age_units": "years",
        },
        "basis_note": BASIS_NOTE,
        "labels": {
            "observed": False,
            "model_estimate": True,
            "policy_grade": False,
            "national_claim": False,
            "species_specific": False,
        },
        "landcover": {
            "source": "NFI_MODIS250m_2011_kNN_LandCover_VegTreed_v1",
            "source_url": LANDCOVER_URL,
            "field": "VegTreed",
            "units": "percent tree cover (0-100)",
            "threshold_pct": FOREST_TREED_MIN_PCT,
            "threshold_basis": (
                "Beaudoin et al. (2018) forest/nonforest split at 25% tree cover"
            ),
            "classes": LANDCOVER_CLASSES,
            "mask": "forest = VegTreed >= 25%; nonforest pixels are excluded",
            "unmasked_valid_pixel_count": diagnostics["unmasked_valid_pixels"],
            "forest_valid_pixel_count": forest_valid_pixels,
            "excluded_nonforest_pixel_count": diagnostics[
                "excluded_nonforest_pixels"
            ],
            "strata_emptied_by_mask": diagnostics["strata_emptied_by_mask"],
        },
        "sample": {
            "scheme": "stratified tile_id x 10-year age bin",
            "seed": SEED,
            "per_stratum": PER_STRATUM,
            "age_bin_width": AGE_BIN_WIDTH,
            "selection": "one PCG64 priority per forest pixel; lowest priorities per stratum",
            "strata_available": len(strata),
            "strata_sampled": sum(1 for stratum in strata if stratum["sampled_points"] > 0),
        },
        "count": count,
        "tile_count": tile_count,
        "qc_tile_count": len(tile_ids),
        "valid_pixel_count": forest_valid_pixels,
        "unmasked_valid_pixel_count": diagnostics["unmasked_valid_pixels"],
        "excluded_nonforest_pixel_count": diagnostics["excluded_nonforest_pixels"],
        "ages": ages,
        "metadata_quotes": quotes,
        "tiles": tiles,
        "age_bins": age_bins,
        "strata": strata,
        "points": points,
        "source_hashes": _source_hashes(raster_dir),
        "validation": {"ok": True, "checks": checks},
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
    }
    return payload


def _payload_core(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key != "generated_utc"}


def _validate_committed(payload: dict[str, Any]) -> None:
    _require(payload.get("schema_version") == SCHEMA_VERSION, "payload schema mismatch")
    _require(payload.get("artifact") == ARTIFACT, "payload artifact mismatch")
    _require(payload.get("province") == PROVINCE, "payload province mismatch")
    points = payload.get("points")
    tiles = payload.get("tiles")
    strata = payload.get("strata")
    _require(isinstance(points, list) and points, "payload points are missing")
    _require(isinstance(tiles, list) and tiles, "payload tiles are missing")
    _require(isinstance(strata, list) and strata, "payload strata are missing")
    _require(payload.get("count") == len(points), "payload count does not match its points")
    _require(payload.get("tile_count") == len(tiles), "payload tile count does not match its tiles")
    ages = payload.get("ages")
    _require(
        isinstance(ages, list) and len(ages) == 2 and AGE_MIN <= ages[0] <= ages[1] <= AGE_MAX,
        "payload age range is invalid",
    )
    tile_by_id = {tile["tile_id"]: tile for tile in tiles}
    _require(len(tile_by_id) == len(tiles), "payload tile identifiers are not unique")
    tile_counts: dict[str, int] = defaultdict(int)
    for index, point in enumerate(points):
        context = f"point {index}"
        _require(point.get("tile_id") in tile_by_id, f"{context} has an unknown tile")
        for field in ("age", "vol_total", "vol_merch", "treed_pct", "x", "y"):
            value = point.get(field)
            _require(
                isinstance(value, (int, float)) and math.isfinite(float(value)),
                f"{context} has a non-finite {field}",
            )
        _require(AGE_MIN <= point["age"] <= AGE_MAX, f"{context} has an age outside 1-250")
        _require(point["vol_total"] >= 0.0, f"{context} has a negative total volume")
        _require(point["vol_merch"] >= 0.0, f"{context} has a negative merchantable volume")
        _require(point.get("forest") is True, f"{context} is not flagged as forest")
        _require(
            FOREST_TREED_MIN_PCT <= point["treed_pct"] <= 100.0,
            f"{context} has a treed percentage outside the forest mask",
        )
        _require(isinstance(point.get("row"), int) and point["row"] >= 0, f"{context} has an invalid row")
        _require(isinstance(point.get("col"), int) and point["col"] >= 0, f"{context} has an invalid col")
        tile_counts[point["tile_id"]] += 1
    _require(sum(tile_counts.values()) == len(points), "point tile counts do not conserve")
    for tile in tiles:
        _require(tile_counts[tile["tile_id"]] == tile["count"], f"tile {tile['tile_id']} count does not conserve")
        _require(tile["count"] <= tile["valid_pixels"], f"tile {tile['tile_id']} sample exceeds valid pixels")
    sampled = 0
    for stratum in strata:
        _require(stratum["sampled_points"] <= PER_STRATUM, "a stratum exceeds the sample cap")
        _require(
            stratum["sampled_points"] <= stratum["available_pixels"],
            "a stratum sample exceeds available pixels",
        )
        sampled += stratum["sampled_points"]
    _require(sampled == len(points), "stratum counts do not conserve")
    _require(payload.get("sample", {}).get("seed") == SEED, "payload seed mismatch")
    _require(payload.get("sample", {}).get("per_stratum") == PER_STRATUM, "payload sample cap mismatch")
    landcover = payload.get("landcover")
    _require(isinstance(landcover, dict), "payload landcover metadata is missing")
    _require(
        landcover.get("threshold_pct") == FOREST_TREED_MIN_PCT,
        "payload forest threshold mismatch",
    )
    _require(
        landcover.get("forest_valid_pixel_count") == payload.get("valid_pixel_count"),
        "payload forest pixel count does not match",
    )
    _require(
        payload.get("unmasked_valid_pixel_count", 0)
        == payload.get("valid_pixel_count", 0)
        + payload.get("excluded_nonforest_pixel_count", 0),
        "payload masked and unmasked pixel counts do not conserve",
    )
    hashes = payload.get("source_hashes") or {}
    _require(len(hashes) >= len(RASTER_MEMBERS), "payload source hashes are incomplete")
    for record in hashes.values():
        _require(
            isinstance(record.get("sha256"), str) and len(record["sha256"]) == 64,
            "payload source hash is invalid",
        )
        _require(isinstance(record.get("bytes"), int) and record["bytes"] > 0, "payload source size is invalid")


def _hash_links(root: Path, out_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    index = _load_json(out_dir / INDEX_FILE)
    manifest = _load_json(out_dir / MANIFEST_FILE)
    summary = index.get("nfi_knn_qc")
    _require(isinstance(summary, dict), "yield-curve index has no nfi_knn summary")
    payload_text = _dump_json(payload)
    payload_bytes = payload_text.encode("utf-8")
    digest = _sha256_bytes(payload_bytes)
    _require(summary.get("path") == f"yield_curves/{OUTPUT_FILE}", "nfi_knn_qc index path mismatch")
    _require(summary.get("sha256") == digest, "nfi_knn_qc index hash mismatch")
    _require(summary.get("count") == payload["count"], "nfi_knn_qc index count mismatch")
    _require(summary.get("tile_count") == payload["tile_count"], "nfi_knn_qc index tile count mismatch")
    generated = {item["path"]: item for item in manifest.get("generated", [])}
    record = generated.get(f"yield_curves/{OUTPUT_FILE}")
    _require(isinstance(record, dict), "yield-curve manifest has no nfi_knn record")
    _require(record.get("sha256") == digest, "nfi_knn_qc manifest hash mismatch")
    _require(record.get("bytes") == len(payload_bytes), "nfi_knn_qc manifest byte count mismatch")
    _require(record.get("points") == payload["count"], "nfi_knn_qc manifest point count mismatch")
    return {"sha256": digest, "bytes": len(payload_bytes)}


def build_bundle(root: Path, out_dir: Path, nfi_dir: Path | None = None) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    payload = _build_payload(root, nfi_dir)
    payload_text = _dump_json(payload)
    payload_bytes = payload_text.encode("utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / OUTPUT_FILE).write_text(payload_text, encoding="utf-8")
    digest = _sha256_bytes(payload_bytes)

    index_path = out_dir / INDEX_FILE
    manifest_path = out_dir / MANIFEST_FILE
    _require(index_path.is_file(), f"missing yield-curve index: {index_path}")
    _require(manifest_path.is_file(), f"missing yield-curve manifest: {manifest_path}")
    index = _load_json(index_path)
    manifest = _load_json(manifest_path)
    summary = {
        "province": PROVINCE,
        "path": f"yield_curves/{OUTPUT_FILE}",
        "count": payload["count"],
        "tile_count": payload["tile_count"],
        "qc_tile_count": payload["qc_tile_count"],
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
    index["nfi_knn_qc"] = summary
    index_text = _dump_json(index)
    index_path.write_text(index_text, encoding="utf-8")

    generated = [
        item
        for item in manifest.get("generated", [])
        if item.get("path") != f"yield_curves/{OUTPUT_FILE}"
    ]
    generated.append(
        {
            "path": f"yield_curves/{OUTPUT_FILE}",
            "bytes": len(payload_bytes),
            "sha256": digest,
            "points": payload["count"],
        }
    )
    generated.sort(key=lambda item: item["path"])
    manifest["generated"] = generated
    manifest["nfi_knn_qc"] = summary
    manifest_path.write_text(_dump_json(manifest), encoding="utf-8")
    return {
        "points": payload["count"],
        "tiles": payload["tile_count"],
        "valid_pixels": payload["valid_pixel_count"],
        "bytes": len(payload_bytes),
        "sha256": digest,
        "out": str(out_dir / OUTPUT_FILE),
    }


def check_bundle(root: Path, out_dir: Path, nfi_dir: Path | None = None) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    payload = _load_json(out_dir / OUTPUT_FILE)
    _validate_committed(payload)
    links = _hash_links(root, out_dir, payload)
    raster_dir = _resolve_raster_dir(root, nfi_dir)
    result: dict[str, Any] = {
        "ok": True,
        "points": payload["count"],
        "tiles": payload["tile_count"],
        "valid_pixels": payload["valid_pixel_count"],
        "sha256": links["sha256"],
        "bytes": links["bytes"],
        "source_available": raster_dir is not None,
    }
    if raster_dir is None:
        return result
    fresh = _build_payload(root, raster_dir)
    _require(_payload_core(fresh) == _payload_core(payload), "exported NFI kNN payload is stale versus the rasters")
    result["regenerated"] = True
    return result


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
        "--nfi-dir",
        type=Path,
        default=None,
        help=f"Directory with extracted NFI kNN rasters (default: {RASTER_DIR} or /tmp/opencode/nfi_knn)",
    )
    parser.add_argument("--check", action="store_true", help="Validate the committed payload against the rasters")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        print(json.dumps(check_bundle(args.root, args.out, args.nfi_dir), indent=2))
        return 0
    print(json.dumps(build_bundle(args.root, args.out, args.nfi_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
