#!/usr/bin/env python3
"""National forest envelope across every built 30-m WS4 tile.

The envelope is NOT a THLB and NOT harvestable area.  It is

    envelope = SCANFI treed pixel (landcover 5/6/7)
               minus CPCAD protected and conserved areas
               minus Map of Forest Management classes 20/31/32/33/40/50

MF class 13 ("lands with no current Crown timber dispositions") is a FLAG, not a
gate; MF classes 11 and 12 are DIAGNOSTICS, not exclusions.

The pixel-centre logic, the CRS handling, the CPCAD burn, the MF nearest-cell
sampling and the shoelace area computation are the proven, debugged machinery
of /tmp/opencode/tsa6_bias/measure.py, imported and called unchanged.  The only
local deviation is that the equal-area CRS is a parameter (the national run
needs one CRS for the whole country, not BC Albers), implemented by pointing the
proven function at the requested CRS for the duration of the call.

Area CRS decision (documented in run_manifest.json):
  primary  EPSG:6931   WGS 84 / NSIDC EASE-Grid 2.0 North (Lambert Azimuthal
                       Equal Area, centred on the North Pole).  Equal-area,
                       EPSG-coded, and its domain is the whole northern
                       hemisphere, so it covers every built tile including the
                       high Arctic.  EPSG:10820 (WGS 84 / Agriculture Canada
                       Albers) is Canada-specific but its declared area of use
                       stops at 60 N and would be wrong for YT/NT; EPSG:3978
                       (Canada Atlas Lambert) is conformal and is never used
                       for area here.
  check    ESRI:102001 Canada Albers Equal Area Conic - the CRS of the MF
                       raster itself, equal-area, whole country, but ESRI-coded
                       (no EPSG code exists for it).  Every tile's per-pixel
                       areas are computed in BOTH and the relative difference
                       is recorded, so the choice is evidenced, not asserted.

Read-only against every source.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyproj
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.windows import Window
from shapely.geometry import box

sys.path.insert(0, "/tmp/opencode/tsa6_bias")
import measure as proven  # noqa: E402  - the debugged machinery, imported whole

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
OUT_DIR = Path("/tmp/opencode/national_envelope")
RESULTS_DIR = OUT_DIR / "results"
FAILURES_DIR = OUT_DIR / "failures"

SCANFI_LANDCOVER = (
    REPO / "data/raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif"
)
SCANFI_AGE = REPO / "data/raw/scanfi/v2/SCANFI_age_median_2025_v2_20260119.tif"
CPCAD_GPKG = REPO / "data/raw/cpcad/cpcad_rest_current.gpkg"
CPCAD_LAYER = "cpcad"
MF_RASTER = (
    REPO / "data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif"
)
TILED_ROOT = REPO / "data/derived/ws4/tiled-30m"
RSYC_TILES = REPO / "data/raw/national/rsyc/RSYC_tiles.gpkg"
PROVINCE_GEOJSON = (
    REPO / "data/raw/boundaries/canada_adm1_geoboundaries_simplified.geojson"
)
GFW_TENURES = REPO / "data/raw/gfw/tenures/Canada_Forest_Tenures_2016.shp"
NATIONAL_990M_SUMMARY = (
    REPO / "data/derived/ws4/scanfi-national-990m/inventory_summary.json"
)
SUPPLY_NODES_CSV = (
    REPO
    / "data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv"
)

# Province code -> geoBoundaries ADM1 shapeName.  Same mapping the tile builder
# uses (workflows/national/facilities/national_facility_inventory.py:PROVINCES,
# consumed at workflows/ws4_instances/build_scanfi_estate_pilot.py:450).
PROVINCES = {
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

EQUAL_AREA_CRS = "EPSG:6931"
EQUAL_AREA_CRS_CHECK = "ESRI:102001"
GEOMETRY_CRS = "EPSG:3978"  # the tile model's own CRS; geometry only, never area
GRID_SIZE = 3
RECTANGLE_AREA_HA = 250_000.0
PIXEL_SIZE_M = 30.0
PIXEL_AREA_HA_NATIVE = PIXEL_SIZE_M * PIXEL_SIZE_M / 10_000.0

TREED_LANDCOVER = (5, 6, 7)
LANDCOVER_NODATA = 255
AGE_NODATA = -32768

MF_PROTECTED_CLASS = 20
MF_OTHER_EXCLUSION_CLASSES = (31, 32, 33, 40, 50)
MF_DIAGNOSTIC_CLASSES = (11, 12)
MF_FLAG_CLASS = 13
MF_WATER_CLASS = 100
MF_BACKGROUND_CLASS = 0
# Filler for window pixels outside the committed subcell polygon.  No MF class
# has this value, so it can never be mistaken for a classification.
MF_NO_DATA = 255

CONTAINS_XY_SAMPLE_PER_TILE = 120_000
RANDOM_SEED = 20261214
# One 30 m pixel is 0.09 ha, so a 1e-4 ha tolerance cannot hide a misclassified
# pixel while still absorbing float summation order over ~2.8 million pixels.
PARTITION_ABS_TOL_HA = 1e-4
PARTITION_REL_TOL = 1e-12

# The source line of every constant above, so the report can cite them.
SOURCES = {
    "treed_landcover": (
        "workflows/ws4_instances/build_scanfi_estate_pilot.py:76 FOREST_LANDCOVER"
    ),
    "landcover_nodata": "SCANFI_att_nfiLandcover_2025_v2_20260119.tif nodata=255",
    "age_nodata": "SCANFI_age_median_2025_v2_20260119.tif nodata=-32768",
    "forest_definition": (
        "workflows/ws4_instances/build_scanfi_estate_pilot.py:1039-1043"
    ),
    "subcell_polygon": (
        "workflows/ws4_instances/build_scanfi_estate_pilot.py:423-436,463-474"
    ),
    "inside_mask": (
        "workflows/ws4_instances/build_scanfi_estate_pilot.py:527-555 "
        "(transform_geom EPSG:3978 -> raster CRS, rasterize all_touched=False)"
    ),
    "mf_classes": (
        "data/raw/nrcan/forest_management_canada/forest_management_canada_2020_legend.xlsx"
    ),
    "cpcad": "data/raw/cpcad/cpcad_rest_current.gpkg layer cpcad (EPSG:4326)",
    "mf_raster": (
        "data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif"
    ),
    "tile_windows": (
        "data/derived/ws4/tiled-30m/<slug>/inventory_summary.json geometry.*"
    ),
}


class MeasurementError(RuntimeError):
    """Raised when an invariant of the measurement does not close."""


# ---------------------------------------------------------------------------
# Static inputs, loaded once in the parent and inherited by fork.
# ---------------------------------------------------------------------------

_STATIC: dict[str, Any] = {}
_HANDLES: dict[str, Any] = {}


def load_static() -> dict[str, Any]:
    """Load every province polygon, RSYC tile bound and the CPCAD layer."""
    if _STATIC:
        return _STATIC
    started = time.time()

    with rasterio.open(SCANFI_LANDCOVER) as dataset:
        if dataset.crs is None or dataset.crs.to_epsg() is not None:
            raise MeasurementError(
                "expected the tile raster CRS to be un-EPSG-coded Canada Lambert"
            )
        tile_crs_wkt = dataset.crs.to_wkt()
    print(f"[static] raster CRS {time.time() - started:.1f}s", flush=True)

    provinces_frame = gpd.read_file(PROVINCE_GEOJSON).to_crs(3978)
    provinces: dict[str, Any] = {}
    for code, name in PROVINCES.items():
        matches = provinces_frame[provinces_frame["shapeName"].astype(str) == name]
        if len(matches) != 1:
            raise MeasurementError(
                f"{PROVINCE_GEOJSON}: expected one row for {name}, found {len(matches)}"
            )
        provinces[code] = shapely.make_valid(matches.iloc[0].geometry)
    del provinces_frame
    print(f"[static] provinces {time.time() - started:.1f}s", flush=True)

    tiles = gpd.read_file(RSYC_TILES, layer="RSYC_tiles")
    if tiles.crs is None or tiles.crs.to_epsg() != 3978:
        raise MeasurementError(f"{RSYC_TILES}: expected EPSG:3978, got {tiles.crs}")
    tile_bounds = {
        str(row.TileID): tuple(shapely.make_valid(row.geometry).bounds)
        for row in tiles.itertuples()
    }
    print(f"[static] RSYC tiles {time.time() - started:.1f}s", flush=True)

    cpcad = load_cpcad_in_tile_crs(tile_crs_wkt)
    print(f"[static] CPCAD {time.time() - started:.1f}s", flush=True)

    _STATIC.update(
        {
            "tile_crs_wkt": tile_crs_wkt,
            "provinces": provinces,
            "tile_bounds": tile_bounds,
            "cpcad": cpcad,
        }
    )
    return _STATIC


def load_cpcad_in_tile_crs(tile_crs_wkt: str) -> gpd.GeoDataFrame:
    """The whole CPCAD layer, repaired once and projected once into the tile CRS.

    The 3,345 tile windows together span the country, so the union of their
    bounding boxes is the layer's own extent: a per-tile bbox read would select
    the same features 3,345 times over.  Reading and projecting once per process
    is the same "filter before you reproject" rule applied at national scope,
    and it removes the per-tile reprojection that dominated the 6-TSA run.
    """
    frame = gpd.read_file(CPCAD_GPKG, layer=CPCAD_LAYER)
    if frame.crs is None or frame.crs.to_epsg() != 4326:
        raise MeasurementError(f"{CPCAD_GPKG}: expected EPSG:4326, got {frame.crs}")
    if frame.empty:
        raise MeasurementError(f"{CPCAD_GPKG}: no features")
    projected = frame.to_crs(pyproj.CRS.from_wkt(tile_crs_wkt))

    geometries = projected.geometry.to_numpy()
    invalid = ~shapely.is_valid(geometries)
    repaired = np.array(geometries, dtype=object)
    invalid_count = int(np.count_nonzero(invalid))
    if invalid_count:
        # GEOS releases the GIL inside shapely's ufuncs, so the repair of the
        # ~1,000 invalid national polygons runs on threads; it is minutes of
        # single-threaded work otherwise.
        with ThreadPoolExecutor(max_workers=min(32, os.cpu_count() or 1)) as pool:
            fixed = list(pool.map(proven.repair_geometry, geometries[invalid]))
        repaired[invalid] = np.array(fixed, dtype=object)
    still_invalid = int(np.count_nonzero(~shapely.is_valid(repaired)))
    if still_invalid:
        raise MeasurementError(
            f"{still_invalid} CPCAD geometries could not be repaired"
        )
    out = gpd.GeoDataFrame(
        {"source_index": np.arange(len(frame)), "geometry": repaired},
        geometry="geometry",
        crs=projected.crs,
    )
    _ = out.sindex  # build the STRtree now so forked workers inherit it
    return out


def _dataset(path: Path) -> rasterio.DatasetReader:
    """One open handle per process and per raster."""
    handle = _HANDLES.get(str(path))
    if handle is None:
        handle = rasterio.open(path)
        _HANDLES[str(path)] = handle
    return handle


# ---------------------------------------------------------------------------
# Geometry.
# ---------------------------------------------------------------------------


def subcell_polygon_3978(slug: str) -> Any:
    """The committed subcell polygon: 50-km subcell x province ADM1, EPSG:3978.

    Rebuilt exactly as the tile builder rebuilds it
    (build_scanfi_estate_pilot.py:423-436 then :463-474).
    """
    static = load_static()
    tile_id, province, subcell = slug.split("-")
    row, col = int(subcell[1]), int(subcell[2])
    if tile_id not in static["tile_bounds"]:
        raise MeasurementError(f"{RSYC_TILES}: no tile {tile_id!r} for {slug}")
    if province not in static["provinces"]:
        raise MeasurementError(f"{slug}: unknown province {province!r}")
    min_x, min_y, max_x, max_y = static["tile_bounds"][tile_id]
    width = (max_x - min_x) / GRID_SIZE
    height = (max_y - min_y) / GRID_SIZE
    rectangle = box(
        min_x + (col - 1) * width,
        min_y + (row - 1) * height,
        min_x + col * width,
        min_y + row * height,
    )
    if not math.isclose(rectangle.area / 10_000.0, RECTANGLE_AREA_HA, abs_tol=1e-3):
        raise MeasurementError(f"{slug}: reconstructed subcell is not 50 km x 50 km")
    clipped = shapely.make_valid(rectangle.intersection(static["provinces"][province]))
    if clipped.is_empty or clipped.area <= 0.0:
        raise MeasurementError(f"{slug}: subcell has no province intersection")
    return clipped


def builder_window(polygon_tile_crs: Any, raster: rasterio.DatasetReader) -> Window:
    """The window the builder would compute for this polygon."""
    min_x, min_y, max_x, max_y = polygon_tile_crs.bounds
    raw = rasterio.windows.from_bounds(
        min_x, min_y, max_x, max_y, transform=raster.transform
    )
    return Window(
        col_off=max(0, math.floor(raw.col_off)),
        row_off=max(0, math.floor(raw.row_off)),
        width=min(raster.width, math.ceil(raw.col_off + raw.width))
        - max(0, math.floor(raw.col_off)),
        height=min(raster.height, math.ceil(raw.row_off + raw.height))
        - max(0, math.floor(raw.row_off)),
    )


def pixel_area_ha(tile: Any, equal_area_crs: str) -> np.ndarray:
    """Per-pixel area in the requested equal-area CRS, ha, shape (H, W).

    This calls the proven shoelace implementation
    (tsa6_bias/measure.py:385-420) with the module's equal-area CRS pointed at
    `equal_area_crs` for the duration of the call.  The body is unchanged.
    """
    previous = proven.EQUAL_AREA_CRS
    proven.EQUAL_AREA_CRS = equal_area_crs
    try:
        return proven.pixel_area_ha_equal_area(tile)
    finally:
        proven.EQUAL_AREA_CRS = previous


# ---------------------------------------------------------------------------
# One tile.
# ---------------------------------------------------------------------------


def _mf_grid() -> dict[str, Any]:
    """The MF raster's grid facts, read once per process."""
    grid = _HANDLES.get("mf_grid")
    if grid is None:
        with rasterio.open(MF_RASTER) as mf:
            if mf.count != 1 or mf.dtypes[0] != "uint8":
                raise MeasurementError(f"{MF_RASTER}: expected one uint8 band")
            if mf.nodata is not None:
                raise MeasurementError(f"{MF_RASTER}: expected undeclared nodata")
            grid = {
                "crs_wkt": mf.crs.to_wkt(),
                "transform": mf.transform,
                "width": mf.width,
                "height": mf.height,
            }
        _HANDLES["mf_grid"] = grid
    return grid


def mf_class_for_centres(
    tile: Any, centres_x: np.ndarray, centres_y: np.ndarray
) -> tuple[np.ndarray, dict[str, Any]]:
    """Nearest-cell MF class at the given pixel centres, in-bounds only.

    The sampling itself is the proven implementation
    (tsa6_bias/measure.py:616-663): transform the centres into the MF CRS, floor
    the inverse affine, read the containing cell, no interpolation.  The only
    addition is that centres whose MF cell falls outside the raster are marked
    MF_NO_DATA instead of aborting the tile: two coastal tiles overhang the MF
    raster's western edge by a few 250 m cells.
    """
    grid = _mf_grid()
    to_mf = proven.make_transformer(tile.crs.to_wkt(), grid["crs_wkt"])
    east, north = to_mf.transform(centres_x, centres_y)
    transform = grid["transform"]
    col = np.floor((east - transform.c) / transform.a)
    row = np.floor((north - transform.f) / transform.e)
    in_bounds = (
        (col >= 0) & (row >= 0) & (col < grid["width"]) & (row < grid["height"])
    )
    classes = np.full(centres_x.shape, MF_NO_DATA, dtype=np.uint8)
    if not np.any(in_bounds):
        raise MeasurementError(f"{tile.slug}: no pixel centre falls inside the MF raster")
    sampled, facts = proven.mf_class_for_window(
        tile, centres_x[in_bounds], centres_y[in_bounds]
    )
    classes[in_bounds] = sampled
    facts["centres_outside_mf_raster"] = int(np.count_nonzero(~in_bounds))
    return classes, facts


def measure_tile(slug: str) -> dict[str, Any]:
    started = time.time()
    timings: dict[str, float] = {}

    def lap(name: str, mark: float) -> float:
        now = time.time()
        timings[name] = round(now - mark, 3)
        return now

    mark = started
    static = load_static()
    landcover_ds = _dataset(SCANFI_LANDCOVER)
    age_ds = _dataset(SCANFI_AGE)
    tile = proven.load_tile_window(slug, landcover_ds)
    rng = np.random.default_rng([RANDOM_SEED, zlib.crc32(slug.encode())])
    mark = lap("setup", mark)

    polygon_3978 = subcell_polygon_3978(slug)
    committed_area_ha = float(
        tile.summary["geometry"]["committed_subcell_geometry_area_ha"]
    )
    rebuilt_area_ha = float(polygon_3978.area / 10_000.0)
    area_tolerance_ha = max(0.01, 1e-6 * committed_area_ha)
    if not math.isclose(rebuilt_area_ha, committed_area_ha, abs_tol=area_tolerance_ha):
        raise MeasurementError(
            f"{slug}: rebuilt subcell area {rebuilt_area_ha:.6f} ha != committed "
            f"{committed_area_ha:.6f} ha (tol {area_tolerance_ha:.6f})"
        )

    polygon_tile_crs = proven.reproject(
        polygon_3978, GEOMETRY_CRS, static["tile_crs_wkt"]
    )
    recomputed_window = builder_window(polygon_tile_crs, landcover_ds)
    window_matches = bool(
        recomputed_window.col_off == tile.window.col_off
        and recomputed_window.row_off == tile.window.row_off
        and recomputed_window.width == tile.window.width
        and recomputed_window.height == tile.window.height
    )

    inside = proven.centre_in_polygon_mask(polygon_tile_crs, tile)
    committed_inside = int(tile.summary["geometry"]["rasterized_pixels_inside_polygon"])
    inside_pixels = int(np.count_nonzero(inside))
    if inside_pixels != committed_inside:
        raise MeasurementError(
            f"{slug}: reconstructed subcell mask {inside_pixels} != committed "
            f"{committed_inside}"
        )
    mark = lap("subcell_mask", mark)

    landcover = landcover_ds.read(1, window=tile.window)
    age = age_ds.read(1, window=tile.window)
    if landcover.shape != (tile.height, tile.width):
        raise MeasurementError(f"{slug}: landcover window shape mismatch")
    if age.shape != landcover.shape:
        raise MeasurementError(f"{slug}: age and landcover windows differ")
    mark = lap("read_rasters", mark)

    treed = np.isin(landcover, TREED_LANDCOVER) & inside
    tile_forest = (
        treed
        & (landcover != LANDCOVER_NODATA)
        & (age != AGE_NODATA)
        & (age > 0)
    )
    committed_forest = int(tile.summary["counts"]["forest_fragments"])
    tile_forest_pixels = int(np.count_nonzero(tile_forest))
    if tile_forest_pixels != committed_forest:
        raise MeasurementError(
            f"{slug}: reconstructed forest {tile_forest_pixels} != committed "
            f"{committed_forest}"
        )
    mark = lap("forest_counts", mark)

    area_ha = pixel_area_ha(tile, EQUAL_AREA_CRS)
    mark = lap("area_primary", mark)
    area_check_ha = pixel_area_ha(tile, EQUAL_AREA_CRS_CHECK)
    mark = lap("area_check", mark)

    centres_x, centres_y = proven.pixel_centre_grid(tile)
    cpcad_geometry, cpcad_hits = proven.cpcad_union_in_window(static["cpcad"], tile)
    mark = lap("cpcad_union", mark)
    cpcad_mask = proven.centre_in_polygon_mask(cpcad_geometry, tile)
    mark = lap("cpcad_burn", mark)
    disagree, sampled = proven.sample_contains_xy_disagreement(
        cpcad_geometry, tile, cpcad_mask, rng
    )
    in_cpcad = cpcad_mask & inside
    mark = lap("cpcad_check", mark)

    # Sample the MF raster only where the measurement needs it - at the centres
    # of the pixels inside the committed subcell polygon.  The window is a
    # bounding box that can overhang the MF raster on the coast; the polygon
    # cannot, so this keeps the proven nearest-cell sampler in bounds.
    inside_rows, inside_cols = np.nonzero(inside)
    mf_inside, mf_facts = mf_class_for_centres(
        tile, centres_x[inside_rows, inside_cols], centres_y[inside_rows, inside_cols]
    )
    mf_class = np.full(inside.shape, MF_NO_DATA, dtype=np.uint8)
    mf_class[inside_rows, inside_cols] = mf_inside
    mf_outside = inside & (mf_class == MF_NO_DATA)
    mark = lap("mf_sample", mark)

    mf_protected = mf_class == MF_PROTECTED_CLASS
    mf_other = np.isin(mf_class, MF_OTHER_EXCLUSION_CLASSES)
    mf_excluded = mf_protected | mf_other

    cpcad_only = treed & in_cpcad & ~mf_excluded
    mf20_only = treed & ~in_cpcad & mf_protected
    mf_other_only = treed & ~in_cpcad & mf_other
    both = treed & in_cpcad & mf_excluded
    excluded = treed & (in_cpcad | mf_excluded)
    envelope = treed & ~excluded

    cells = {
        "cpcad_only": cpcad_only,
        "mf20_only": mf20_only,
        "mf_other_only": mf_other_only,
        "both": both,
    }
    partition_ha = sum(float(area_ha[mask].sum()) for mask in cells.values())
    excluded_ha = float(area_ha[excluded].sum())
    if not math.isclose(
        partition_ha, excluded_ha, rel_tol=PARTITION_REL_TOL, abs_tol=PARTITION_ABS_TOL_HA
    ):
        raise MeasurementError(
            f"{slug}: exclusion partition does not close: {partition_ha!r} != "
            f"{excluded_ha!r}"
        )
    partition_pixels = sum(int(np.count_nonzero(mask)) for mask in cells.values())
    excluded_pixels = int(np.count_nonzero(excluded))
    if partition_pixels != excluded_pixels:
        raise MeasurementError(
            f"{slug}: exclusion partition pixel count {partition_pixels} != "
            f"{excluded_pixels}"
        )
    treed_ha = float(area_ha[treed].sum())
    envelope_ha = float(area_ha[envelope].sum())
    if not math.isclose(
        envelope_ha + excluded_ha, treed_ha, rel_tol=1e-12, abs_tol=PARTITION_ABS_TOL_HA
    ):
        raise MeasurementError(f"{slug}: envelope + excluded != treed")
    if int(np.count_nonzero(envelope)) + excluded_pixels != int(np.count_nonzero(treed)):
        raise MeasurementError(f"{slug}: envelope + excluded pixels != treed pixels")

    class_ha: dict[str, float] = {}
    class_treed_ha: dict[str, float] = {}
    for value in np.unique(mf_class[inside]):
        code = int(value)
        if code == MF_NO_DATA:
            continue
        selector = inside & (mf_class == value)
        class_ha[str(code)] = float(area_ha[selector].sum())
        class_treed_ha[str(code)] = float(area_ha[selector & treed].sum())

    subcell_equal_area_ha = float(
        proven.reproject(polygon_3978, GEOMETRY_CRS, EQUAL_AREA_CRS).area / 10_000.0
    )
    inside_area_ha = float(area_ha[inside].sum())
    # The inside-centre pixel set and the polygon differ only by the boundary
    # strip of one pixel width, so the two areas can differ by at most
    # perimeter x 30 m.  Anything larger is a real defect, not a boundary effect.
    boundary_bound_ha = float(polygon_3978.length / 10_000.0 * PIXEL_SIZE_M)
    if abs(inside_area_ha - subcell_equal_area_ha) > boundary_bound_ha:
        raise MeasurementError(
            f"{slug}: pixel areas inside the subcell {inside_area_ha!r} differ from "
            f"the subcell polygon area {subcell_equal_area_ha!r} by more than the "
            f"one-pixel boundary bound {boundary_bound_ha!r}"
        )
    window_box_equal_area = proven.reproject(
        tile.window_box, static["tile_crs_wkt"], EQUAL_AREA_CRS
    )
    window_polygon_ha = float(window_box_equal_area.area / 10_000.0)
    area_total = float(area_ha.sum())
    area_check_total = float(area_check_ha.sum())
    if not math.isclose(area_total, window_polygon_ha, rel_tol=2e-4, abs_tol=1.0):
        raise MeasurementError(
            f"{slug}: pixel areas {area_total!r} do not sum to the window polygon "
            f"area {window_polygon_ha!r}"
        )
    if area_total <= 0.0 or area_check_total <= 0.0:
        raise MeasurementError(f"{slug}: non-positive window area")
    mark = lap("areas_and_checks", mark)

    def _ha(mask: np.ndarray) -> float:
        return float(area_ha[mask].sum())

    return {
        "slug": slug,
        "province": str(tile.summary["node"]["province"]),
        "tile_id": str(tile.summary["node"]["tile_id"]),
        "row": int(tile.summary["node"]["row"]),
        "col": int(tile.summary["node"]["col"]),
        "window": [
            int(tile.window.col_off),
            int(tile.window.row_off),
            int(tile.window.width),
            int(tile.window.height),
        ],
        "window_matches_builder": window_matches,
        "window_pixels": int(tile.height * tile.width),
        "inside_pixels": inside_pixels,
        "committed_inside_pixels": committed_inside,
        "tile_forest_pixels": tile_forest_pixels,
        "committed_forest_fragments": committed_forest,
        "treed_pixels": int(np.count_nonzero(treed)),
        "subcell_area_ha_3978": rebuilt_area_ha,
        "committed_subcell_geometry_area_ha": committed_area_ha,
        "subcell_area_ha_equal_area": subcell_equal_area_ha,
        "inside_area_ha": inside_area_ha,
        "treed_ha": treed_ha,
        "treed_native_ha": float(np.count_nonzero(treed) * PIXEL_AREA_HA_NATIVE),
        "tile_forest_ha": _ha(tile_forest),
        "tile_forest_native_ha": float(
            np.count_nonzero(tile_forest) * PIXEL_AREA_HA_NATIVE
        ),
        "cpcad_only_ha": _ha(cpcad_only),
        "mf20_only_ha": _ha(mf20_only),
        "mf_other_only_ha": _ha(mf_other_only),
        "both_ha": _ha(both),
        "excluded_ha": excluded_ha,
        "envelope_ha": envelope_ha,
        "cpcad_inside_ha": _ha(in_cpcad),
        "mf_excluded_inside_ha": _ha(mf_excluded & inside),
        "class13_ha": class_ha.get(str(MF_FLAG_CLASS), 0.0),
        "class13_treed_ha": class_treed_ha.get(str(MF_FLAG_CLASS), 0.0),
        "class11_ha": class_ha.get(str(MF_DIAGNOSTIC_CLASSES[0]), 0.0),
        "class12_ha": class_ha.get(str(MF_DIAGNOSTIC_CLASSES[1]), 0.0),
        "class11_treed_ha": class_treed_ha.get(str(MF_DIAGNOSTIC_CLASSES[0]), 0.0),
        "class12_treed_ha": class_treed_ha.get(str(MF_DIAGNOSTIC_CLASSES[1]), 0.0),
        "mf_class_ha": class_ha,
        "mf_class_treed_ha": class_treed_ha,
        "mf_background_inside_ha": class_ha.get(str(MF_BACKGROUND_CLASS), 0.0),
        "mf_water_inside_ha": class_ha.get(str(MF_WATER_CLASS), 0.0),
        "mf_outside_raster_ha": _ha(mf_outside),
        "mf_outside_raster_treed_ha": _ha(mf_outside & treed),
        "cpcad_features_in_window": int(cpcad_hits),
        "contains_xy_disagree": int(disagree),
        "contains_xy_sample": int(sampled),
        "window_area_ha_equal_area": area_total,
        "window_area_ha_check_crs": area_check_total,
        "window_area_rel_diff": abs(area_total - area_check_total) / area_total,
        "inside_minus_subcell_ha": inside_area_ha - subcell_equal_area_ha,
        "boundary_bound_ha": boundary_bound_ha,
        "mf_facts": mf_facts,
        "timings": timings,
        "wall_seconds": round(time.time() - started, 3),
    }


# ---------------------------------------------------------------------------
# Worker and driver.
# ---------------------------------------------------------------------------


def _result_path(slug: str) -> Path:
    return RESULTS_DIR / f"{slug}.json"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomic write: a crash mid-write can never leave a half-written result."""
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True))
    temporary.replace(path)


def _already_done(slug: str) -> dict[str, Any] | None:
    path = _result_path(slug)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None
    return payload if payload.get("slug") == slug else None


def _worker(slug: str) -> tuple[str, str, dict[str, Any] | None, str | None]:
    """Process-pool entry point; never raises across the process boundary."""
    try:
        record = measure_tile(slug)
    except Exception as error:  # noqa: BLE001 - recorded, then reported
        reason = f"{type(error).__name__}: {error}"
        _write_json(
            FAILURES_DIR / f"{slug}.json",
            {"slug": slug, "reason": reason, "utc": time.strftime("%Y-%m-%dT%H:%M:%S")},
        )
        return slug, "failed", None, reason
    _write_json(_result_path(slug), record)
    return slug, "ok", record, None


def built_slugs() -> list[str]:
    return sorted(
        path.name
        for path in TILED_ROOT.iterdir()
        if path.is_dir() and (path / "inventory_summary.json").is_file()
    )


def run(workers: int, limit: int | None, order_seed: int) -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FAILURES_DIR.mkdir(parents=True, exist_ok=True)
    started = time.time()
    # GDAL's default block cache is 5% of RAM per process; with a process pool
    # that is a needless ceiling.  Each tile reads one ~2.8 MB window.
    os.environ.setdefault("GDAL_CACHEMAX", "256")

    static = load_static()
    print(
        f"static inputs ready in {time.time() - started:.0f}s: "
        f"{len(static['provinces'])} provinces, {len(static['tile_bounds'])} RSYC "
        f"tiles, {len(static['cpcad'])} CPCAD features",
        flush=True,
    )

    slugs = built_slugs()
    if limit is not None:
        slugs = slugs[:limit]
    # Deterministic shuffle so that any prefix of the run is a national sample.
    rng = np.random.default_rng(order_seed)
    slugs = [slugs[i] for i in rng.permutation(len(slugs))]

    todo = [slug for slug in slugs if _already_done(slug) is None]
    print(
        f"{len(slugs)} tiles, {len(slugs) - len(todo)} already checkpointed, "
        f"{len(todo)} to measure",
        flush=True,
    )

    done = 0
    failed: dict[str, str] = {}
    context = mp.get_context("fork")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = {pool.submit(_worker, slug): slug for slug in todo}
        for future in as_completed(futures):
            slug, status, record, reason = future.result()
            done += 1
            if status != "ok":
                failed[slug] = reason or "unknown"
            if done % 25 == 0 or status != "ok" or done == len(todo):
                elapsed = time.time() - started
                rate = done / elapsed if elapsed else 0.0
                remaining = (len(todo) - done) / rate if rate else float("nan")
                print(
                    f"{done}/{len(todo)} ok={done - len(failed)} failed={len(failed)} "
                    f"elapsed={elapsed:.0f}s eta={remaining:.0f}s",
                    flush=True,
                )

    manifest = {
        "artifact": "national_forest_envelope_v1",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(started)),
        "wall_seconds": round(time.time() - started, 1),
        "tiles_total": len(slugs),
        "tiles_measured_this_pass": len(todo),
        "tiles_failed_this_pass": len(failed),
        "workers": workers,
        "equal_area_crs": EQUAL_AREA_CRS,
        "equal_area_crs_check": EQUAL_AREA_CRS_CHECK,
        "geometry_crs": GEOMETRY_CRS,
        "sources": SOURCES,
        "failures": failed,
    }
    _write_json(OUT_DIR / "run_manifest.json", manifest)
    print(f"wrote {OUT_DIR / 'run_manifest.json'}", flush=True)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=min(32, os.cpu_count() or 1))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--order-seed", type=int, default=20261214)
    parser.add_argument("--slug", action="append", default=None)
    args = parser.parse_args()

    if args.slug:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        FAILURES_DIR.mkdir(parents=True, exist_ok=True)
        for slug in args.slug:
            status, record, reason = _worker(slug)[1:]
            print(json.dumps({"slug": slug, "status": status, "reason": reason}))
            if record is not None:
                print(json.dumps(record, sort_keys=True)[:2000])
        return 0

    run(args.workers, args.limit, args.order_seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
