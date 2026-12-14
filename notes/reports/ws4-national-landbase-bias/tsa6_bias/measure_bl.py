#!/usr/bin/env python3
"""Measure the national land-base proxy against the published THLB across six BC TSAs.

The national proxy is NOT a THLB.  It is

    managed = SCANFI treed pixel
              minus CPCAD protected areas
              minus Map of Forest Management classes 20/31/32/33/40/50

and it overstates harvestable land.  This script measures by how much, in six
TSAs chosen to span the full range of published THLB share of the land base.

Every area is computed in EPSG:3005 (BC Albers, equal-area).  The SCANFI tile
raster CRS is NAD83 Canada Lambert with latitude_of_origin = 0, which is not
EPSG:3978 (lat_0 = 49); routing a tile coordinate through EPSG:3978 lands
6,598 km off.  All transforms therefore start from the tile raster's own CRS WKT.

The pixel-centre logic, the CRS handling and the area computation are the
proven machinery from /tmp/opencode/tsa13_bias/measure.py, unchanged.

Read-only against every source.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass, field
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
from shapely.validation import make_valid

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
SCANFI_LANDCOVER = (
    REPO / "data/raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif"
)
SCANFI_AGE = REPO / "data/raw/scanfi/v2/SCANFI_age_median_2025_v2_20260119.tif"
SCANFI_BROADLEAF = (
    REPO / "data/raw/scanfi/v2/SCANFI_spsCC_broadleaf_2025_v2_20260119.tif"
)
SCANFI_BLACKSPRUCE = (
    REPO / "data/raw/scanfi/v2/SCANFI_spsCC_blackSpruce_2025_v2_20260119.tif"
)
SCANFI_TAMARACK = (
    REPO / "data/raw/scanfi/v2/SCANFI_spsCC_tamarack_2025_v2_20260119.tif"
)

# Crown-closure percent at or above which a pixel is treated as deciduous-leading.
# BC's inventory calls a stand deciduous-leading when deciduous composition
# exceeds 50 percent; 30 percent is carried as a sensitivity.
BROADLEAF_CC_PRIMARY = 50
BROADLEAF_CC_SENSITIVITY = 30
BROADLEAF_NODATA = 255

# Age screens, in years.  Pixels whose age is unknown are never excluded by an
# age screen: the screen must not invent a deduction that the data cannot support.
AGE_SCREENS = (40, 60)
CPCAD_GPKG = REPO / "data/raw/cpcad/cpcad_rest_current.gpkg"
CPCAD_LAYER = "cpcad"
MF_RASTER = (
    REPO / "data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif"
)
TILED_ROOT = REPO / "data/derived/ws4/tiled-30m"
THLB_ROOT = Path("/srv/shared-data/gep/ws4/spatial-thlb")
TSA_GDB = Path(
    "/srv/shared-data/gep/ws4/femic/external/femic-public-data/data/bc/tsa/FADM_TSA.gdb"
)
TSA_LAYER = "WHSE_ADMIN_BOUNDARIES_FADM_TSA"
RSYC_TILES = REPO / "data/raw/national/rsyc/RSYC_tiles.gpkg"
PROVINCE_GEOJSON = (
    REPO / "data/raw/boundaries/canada_adm1_geoboundaries_simplified.geojson"
)
PROVINCE_NAME = "British Columbia"
GRID_SIZE = 3

EQUAL_AREA_CRS = "EPSG:3005"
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

CONTAINS_XY_SAMPLE_PER_TILE = 120_000
RANDOM_SEED = 20261214
FULLY_INSIDE_TOLERANCE = 1e-6

OUT_DIR = Path("/tmp/opencode/tsa6_bl")

TSR_REFERENCE = Path("/srv/shared-data/gep/ws4/fresh-tsa-portal/data/tsr_reference")


class MeasurementError(RuntimeError):
    """Raised when an invariant of the measurement does not close."""


@dataclass(frozen=True, slots=True)
class TsaSpec:
    """One TSA's published benchmarks and source pointers."""

    number: str
    name: str
    thlb_gdb: Path
    thlb_layer: str
    vintage_year: int
    vintage_project: str
    published_glb_ha: float
    published_glb_source: str
    published_aflb_ha: float
    published_aflb_source: str
    published_thlb_ha: float
    published_thlb_source: str
    faib_layer_thlb_ha: float
    faib_layer_aflb_ha: float | None
    faib_layer_source: str


def tsa_specs() -> dict[str, TsaSpec]:
    """The six TSAs, with every published constant cited to a file and line."""
    return {
        "23": TsaSpec(
            number="23",
            name="100 Mile House",
            thlb_gdb=THLB_ROOT / "tsa23/tsa23_thlb.gdb",
            thlb_layer="tsa23_thlb",
            vintage_year=2014,
            vintage_project="tsa_23_2014",
            published_glb_ha=1_237_626.0,
            published_glb_source=(
                "tsr_reference/tsa-23/100_mile_house_tsa_rationale.txt:647"
            ),
            published_aflb_ha=839_789.0,
            published_aflb_source=(
                "tsr_reference/tsa-23/100_mile_house_tsa_rationale.txt:647"
            ),
            published_thlb_ha=670_372.0,
            published_thlb_source=(
                "tsr_reference/tsa-23/100_mile_house_tsa_rationale.txt:648"
            ),
            faib_layer_thlb_ha=670_372.031,
            faib_layer_aflb_ha=839_789.24,
            faib_layer_source="spatial-thlb/tsa23/metadata.json:projects[0]",
        ),
        "26": TsaSpec(
            number="26",
            name="Quesnel",
            thlb_gdb=THLB_ROOT / "tsa26/tsa26_thlb.gdb",
            thlb_layer="tsa26_thlb",
            vintage_year=2016,
            vintage_project="tsa_26_2016",
            published_glb_ha=2_077_293.0,
            published_glb_source="tsr_reference/tsa-26/quesnel_tsa_rationale.txt:631",
            published_aflb_ha=1_375_613.0,
            published_aflb_source="tsr_reference/tsa-26/quesnel_tsa_rationale.txt:631",
            published_thlb_ha=1_020_699.0,
            published_thlb_source="tsr_reference/tsa-26/quesnel_tsa_rationale.txt:639",
            faib_layer_thlb_ha=1_020_699.411,
            faib_layer_aflb_ha=1_375_612.98,
            faib_layer_source="spatial-thlb/tsa26/metadata.json:projects[0]",
        ),
        "24": TsaSpec(
            number="24",
            name="Prince George",
            thlb_gdb=THLB_ROOT / "tsa24/tsa24_thlb.gdb",
            thlb_layer="tsa24_thlb",
            vintage_year=2017,
            vintage_project="tsa_24_2017",
            published_glb_ha=7_970_000.0,
            published_glb_source=(
                "tsr_reference/tsa-24/prince_george_tsa_rationale_2017.txt:960"
            ),
            published_aflb_ha=5_100_000.0,
            published_aflb_source=(
                "tsr_reference/tsa-24/prince_george_tsa_rationale_2017.txt:961"
            ),
            published_thlb_ha=3_070_301.0,
            published_thlb_source=(
                "tsr_reference/tsa-24/prince_george_tsa_rationale_2017.txt:970"
            ),
            faib_layer_thlb_ha=2_724_750.629,
            faib_layer_aflb_ha=4_988_399.478,
            faib_layer_source="spatial-thlb/tsa24/metadata.json:projects[0]",
        ),
        "13": TsaSpec(
            number="13",
            name="Kootenay Lake",
            thlb_gdb=THLB_ROOT / "tsa13/tsa13_thlb.gdb",
            thlb_layer="tsa13_thlb",
            vintage_year=2024,
            vintage_project="tsa_13_2024",
            published_glb_ha=1_240_878.0,
            published_glb_source="tsr_reference/tsa-13/13ts_ra_2024.txt:426",
            published_aflb_ha=675_024.0,
            published_aflb_source="tsr_reference/tsa-13/13ts_ra_2024.txt:428",
            published_thlb_ha=168_501.0,
            published_thlb_source="tsr_reference/tsa-13/13ts_ra_2024.txt:438",
            faib_layer_thlb_ha=168_500.701,
            faib_layer_aflb_ha=675_023.978,
            faib_layer_source="spatial-thlb/tsa13/metadata.json:projects[0]",
        ),
        "08": TsaSpec(
            number="08",
            name="Fort Nelson",
            thlb_gdb=THLB_ROOT / "tsa08/tsa08_thlb.gdb",
            thlb_layer="tsa08_thlb",
            vintage_year=2019,
            vintage_project="tsa_8_2022",
            published_glb_ha=9_860_978.0,
            published_glb_source=(
                "tsr_reference/tsa-08/08tsdp_17.txt:676-690 (sum of Table 6 "
                "land-ownership areas; my arithmetic, not a single printed total)"
            ),
            published_aflb_ha=5_931_925.0,
            published_aflb_source=(
                "tsr_reference/tsa-08/08tsdp_17.txt:676-690 Table 6 CFMLB rows "
                "9 822 242 minus Table 7 non-forest rows 3 890 317 "
                "(lines 709-716); my arithmetic, not a single printed total"
            ),
            published_thlb_ha=630_562.836,
            published_thlb_source=(
                "spatial-thlb/tsa08/metadata.json:projects[0].thlb_ha (FAIB layer; "
                "no 2019-vintage rationale is on disk)"
            ),
            faib_layer_thlb_ha=630_562.836,
            faib_layer_aflb_ha=None,
            faib_layer_source="spatial-thlb/tsa08/metadata.json:projects[0]",
        ),
        "04": TsaSpec(
            number="04",
            name="Cassiar",
            thlb_gdb=THLB_ROOT / "tsa04/tsa04_thlb.gdb",
            thlb_layer="tsa04_thlb",
            vintage_year=2015,
            vintage_project="tsa_4_2015",
            published_glb_ha=13_131_876.0,
            published_glb_source="tsr_reference/tsa-04/04tsdp13.txt:430",
            published_aflb_ha=2_504_089.0,
            published_aflb_source="tsr_reference/tsa-04/04tsdp13.txt:438",
            published_thlb_ha=210_681.0,
            published_thlb_source="tsr_reference/tsa-04/04tsdp13.txt:476",
            faib_layer_thlb_ha=210_680.963,
            faib_layer_aflb_ha=3_023_269.485,
            faib_layer_source="spatial-thlb/tsa04/metadata.json:projects[0]",
        ),
    }


# ---------------------------------------------------------------------------
# Reprojection helpers.
# ---------------------------------------------------------------------------


def make_transformer(source: Any, target: Any) -> Any:
    """Always-xy transformer between two CRS given as WKT / EPSG / pyproj CRS."""
    return pyproj.Transformer.from_crs(
        pyproj.CRS.from_user_input(source),
        pyproj.CRS.from_user_input(target),
        always_xy=True,
    )


def reproject(geometry: Any, source: Any, target: Any) -> Any:
    """Reproject one geometry, returning a new geometry."""
    transformer = make_transformer(source, target)

    def _apply(coordinates: np.ndarray) -> np.ndarray:
        east, north = transformer.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((east, north))

    return shapely.transform(geometry, _apply)


# ---------------------------------------------------------------------------
# Boundary.
# ---------------------------------------------------------------------------


def load_tsa_boundary(tsa_number: str) -> tuple[Any, dict[str, Any]]:
    """Return the dissolved TSA geometry in EPSG:3005 and its facts."""
    if not TSA_GDB.exists():
        raise MeasurementError(f"missing TSA geodatabase: {TSA_GDB}")
    frame = gpd.read_file(TSA_GDB, layer=TSA_LAYER)
    if frame.crs is None or frame.crs.to_epsg() != 3005:
        raise MeasurementError(f"{TSA_GDB}: expected EPSG:3005, got {frame.crs}")
    rows = frame[frame["TSA_NUMBER"].astype(str) == tsa_number]
    if rows.empty:
        raise MeasurementError(f"{TSA_GDB}: no rows for TSA_NUMBER {tsa_number!r}")
    whole = rows[rows["TSB_NUMBER"].isna()]
    blocks = rows[rows["TSB_NUMBER"].notna()]
    dissolved = make_valid(rows.geometry.union_all())
    if dissolved.is_empty or dissolved.area <= 0.0:
        raise MeasurementError("dissolved TSA geometry is empty")
    facts = {
        "raw_rows": int(len(rows)),
        "block_rows": int(len(blocks)),
        "whole_tsa_rows": int(len(whole)),
        "undissolved_sum_ha": float(rows.geometry.area.sum() / 10_000.0),
        "block_sum_ha": float(blocks.geometry.area.sum() / 10_000.0),
        "whole_row_area_ha": (
            float(whole.geometry.area.sum() / 10_000.0) if len(whole) else float("nan")
        ),
        "whole_row_feature_area_sqm": (
            float(whole["FEATURE_AREA_SQM"].iloc[0]) if len(whole) else float("nan")
        ),
        "dissolved_area_ha_3005": float(dissolved.area / 10_000.0),
        "geometry_type": dissolved.geom_type,
        "part_count": int(len(dissolved.geoms) if hasattr(dissolved, "geoms") else 1),
    }
    return dissolved, facts


# ---------------------------------------------------------------------------
# Tile windows.
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TileWindow:
    slug: str
    window: Window
    transform: Any
    crs: Any
    summary: dict[str, Any]

    @property
    def height(self) -> int:
        return int(self.window.height)

    @property
    def width(self) -> int:
        return int(self.window.width)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        left = self.transform.c
        top = self.transform.f
        right = left + self.transform.a * self.width
        bottom = top + self.transform.e * self.height
        return (min(left, right), min(bottom, top), max(left, right), max(bottom, top))

    @property
    def window_box(self) -> Any:
        return box(*self.bounds)


def load_tile_window(slug: str, raster: rasterio.DatasetReader) -> TileWindow:
    """Read one tile's fixed raster window from its committed summary."""
    summary_path = TILED_ROOT / slug / "inventory_summary.json"
    if not summary_path.is_file():
        raise MeasurementError(f"missing tile summary: {summary_path}")
    summary = json.loads(summary_path.read_text())
    raw = summary.get("geometry", {}).get("raster_window")
    if not raw:
        raise MeasurementError(f"{summary_path}: no geometry.raster_window")
    window = Window(
        col_off=int(raw["col_off"]),
        row_off=int(raw["row_off"]),
        width=int(raw["width"]),
        height=int(raw["height"]),
    )
    if window.col_off < 0 or window.row_off < 0:
        raise MeasurementError(f"{slug}: negative window offset")
    if (
        window.col_off + window.width > raster.width
        or window.row_off + window.height > raster.height
    ):
        raise MeasurementError(f"{slug}: window runs off the raster")
    return TileWindow(
        slug=slug,
        window=window,
        transform=raster.window_transform(window),
        crs=raster.crs,
        summary=summary,
    )


def pixel_centre_grid(tile: TileWindow) -> tuple[np.ndarray, np.ndarray]:
    """Pixel-centre easting/northing in the tile's own CRS, shape (H, W)."""
    cols = np.arange(tile.width, dtype=np.float64)
    rows = np.arange(tile.height, dtype=np.float64)
    xs = tile.transform.c + (cols + 0.5) * tile.transform.a
    ys = tile.transform.f + (rows + 0.5) * tile.transform.e
    return np.tile(xs, (tile.height, 1)), np.tile(ys[:, None], (1, tile.width))


def pixel_area_ha_equal_area(tile: TileWindow) -> np.ndarray:
    """Per-pixel area in EPSG:3005 ha, shape (H, W).

    The tile CRS is conformal, so a 30 m tile pixel is not 900 m2 on the ground.
    Every pixel's four corners are transformed to BC Albers and the resulting
    quadrilateral is measured with the shoelace formula.  The pixel grid
    partitions the window rectangle, so the per-pixel areas sum to the window's
    EPSG:3005 area exactly.
    """
    to_equal_area = make_transformer(tile.crs.to_wkt(), EQUAL_AREA_CRS)
    cols = np.arange(tile.width + 1, dtype=np.float64)
    rows = np.arange(tile.height + 1, dtype=np.float64)
    xs = tile.transform.c + cols * tile.transform.a
    ys = tile.transform.f + rows * tile.transform.e
    grid_x, grid_y = np.meshgrid(xs, ys)
    east, north = to_equal_area.transform(grid_x.ravel(), grid_y.ravel())
    if not (np.all(np.isfinite(east)) and np.all(np.isfinite(north))):
        raise MeasurementError(f"{tile.slug}: non-finite corner transform")
    east = east.reshape(tile.height + 1, tile.width + 1)
    north = north.reshape(tile.height + 1, tile.width + 1)

    ul_e, ul_n = east[:-1, :-1], north[:-1, :-1]
    ur_e, ur_n = east[:-1, 1:], north[:-1, 1:]
    lr_e, lr_n = east[1:, 1:], north[1:, 1:]
    ll_e, ll_n = east[1:, :-1], north[1:, :-1]

    twice = (
        (ul_e * ur_n - ur_e * ul_n)
        + (ur_e * lr_n - lr_e * ur_n)
        + (lr_e * ll_n - ll_e * lr_n)
        + (ll_e * ul_n - ul_e * ll_n)
    )
    area_m2 = 0.5 * np.abs(twice)
    if np.any(area_m2 <= 0.0):
        raise MeasurementError(f"{tile.slug}: degenerate pixel area")
    return area_m2 / 10_000.0


def centre_in_polygon_mask(geometry: Any, tile: TileWindow) -> np.ndarray:
    """Burn a geometry into the tile window with all_touched=False.

    The geometry is clipped to the window first: no pixel centre lies on the
    window edge, so the clip cannot change which centres fall inside.
    """
    if geometry is None or geometry.is_empty:
        return np.zeros((tile.height, tile.width), dtype=bool)
    geometry = shapely.intersection(geometry, tile.window_box)
    if geometry.is_empty:
        return np.zeros((tile.height, tile.width), dtype=bool)
    burned = rasterize(
        [(geometry, 1)],
        out_shape=(tile.height, tile.width),
        transform=tile.transform,
        fill=0,
        dtype="uint8",
        all_touched=False,
    )
    return burned.astype(bool)


# ---------------------------------------------------------------------------
# Subcell geometry (the tile model's own universe).
# ---------------------------------------------------------------------------


def load_province_geometry_3978() -> Any:
    """BC ADM1 polygon in EPSG:3978, as the tile builder uses it."""
    provinces = gpd.read_file(PROVINCE_GEOJSON).to_crs(3978)
    matches = provinces[provinces["shapeName"].astype(str) == PROVINCE_NAME]
    if len(matches) != 1:
        raise MeasurementError(
            f"{PROVINCE_GEOJSON}: expected one {PROVINCE_NAME} row, found {len(matches)}"
        )
    return make_valid(matches.iloc[0].geometry)


def subcell_rectangle_3978(tile_geometry: Any, row: int, col: int) -> Any:
    """One 50-km subcell of a 150-km RSYC tile, in EPSG:3978."""
    min_x, min_y, max_x, max_y = tile_geometry.bounds
    width = (max_x - min_x) / GRID_SIZE
    height = (max_y - min_y) / GRID_SIZE
    if width <= 0.0 or height <= 0.0:
        raise MeasurementError("tile bounding box is degenerate")
    return box(
        min_x + (col - 1) * width,
        min_y + (row - 1) * height,
        min_x + col * width,
        min_y + row * height,
    )


def built_bc_slugs() -> list[str]:
    """Every built BC tile, sorted."""
    return sorted(p.name for p in TILED_ROOT.iterdir() if "-BC-" in p.name)


def load_subcell_polygons_3978(
    slugs: list[str], tiles_frame: gpd.GeoDataFrame, province: Any
) -> dict[str, Any]:
    """The committed subcell polygon (subcell x province) of every slug, EPSG:3978.

    The tile windows are pixel-aligned bounding boxes and overlap their
    neighbours by one pixel row/column, so the window alone double-counts the
    boundary strips.  The committed subcell polygon is the partition the tile
    model itself uses.
    """
    bounds = {
        str(row.TileID): make_valid(row.geometry).bounds
        for row in tiles_frame.itertuples()
    }
    shapely.prepare(province)
    polygons: dict[str, Any] = {}
    for slug in slugs:
        tile_id, _province, subcell = slug.split("-")
        row, col = int(subcell[1]), int(subcell[2])
        if tile_id not in bounds:
            raise MeasurementError(f"{RSYC_TILES}: no tile {tile_id!r} for {slug}")
        min_x, min_y, max_x, max_y = bounds[tile_id]
        width = (max_x - min_x) / GRID_SIZE
        height = (max_y - min_y) / GRID_SIZE
        rectangle = box(
            min_x + (col - 1) * width,
            min_y + (row - 1) * height,
            min_x + col * width,
            min_y + row * height,
        )
        clipped = make_valid(rectangle.intersection(province))
        if clipped.is_empty or clipped.area <= 0.0:
            raise MeasurementError(f"{slug}: subcell has no province intersection")
        polygons[slug] = clipped
    return polygons


# ---------------------------------------------------------------------------
# Layers.
# ---------------------------------------------------------------------------


def repair_geometry(geometry: Any) -> Any:
    """Return a valid geometry, trying GEOS repair then a zero-width buffer."""
    if geometry is None or geometry.is_empty or geometry.is_valid:
        return geometry
    for repair in (shapely.make_valid, lambda g: shapely.buffer(g, 0.0)):
        try:
            fixed = repair(geometry)
        except Exception:  # noqa: BLE001 - fall through to the next repair
            continue
        if fixed is not None and not fixed.is_empty:
            return fixed
    return geometry


def load_cpcad_in_tile_crs(
    tile_crs_wkt: str, window_boxes: list[Any]
) -> gpd.GeoDataFrame:
    """Read the CPCAD features that touch any tile window, in the tile CRS.

    The read is bbox-filtered in the layer's own EPSG:4326 first; only the
    intersecting features are repaired.  The national layer carries ~1,000
    invalid polygons and repairing all 22,438 is unnecessary when the
    measurement is confined to the windows of one TSA.
    """
    if not CPCAD_GPKG.is_file():
        raise MeasurementError(f"missing CPCAD geopackage: {CPCAD_GPKG}")
    union_box = shapely.unary_union(window_boxes)
    to_4326 = make_transformer(tile_crs_wkt, "EPSG:4326")
    min_x, min_y, max_x, max_y = union_box.bounds
    corners_x = np.array([min_x, max_x, max_x, min_x])
    corners_y = np.array([min_y, min_y, max_y, max_y])
    lon, lat = to_4326.transform(corners_x, corners_y)
    bbox = (float(lon.min()), float(lat.min()), float(lon.max()), float(lat.max()))

    frame = gpd.read_file(CPCAD_GPKG, layer=CPCAD_LAYER, bbox=bbox)
    if frame.crs is None or frame.crs.to_epsg() != 4326:
        raise MeasurementError(f"{CPCAD_GPKG}: expected EPSG:4326, got {frame.crs}")
    if frame.empty:
        raise MeasurementError("no CPCAD feature intersects any tile window")
    frame = frame.to_crs(pyproj.CRS.from_wkt(tile_crs_wkt))

    hits: set[int] = set()
    for window_box in window_boxes:
        hits.update(frame.sindex.query(window_box, predicate="intersects").tolist())
    if not hits:
        raise MeasurementError("no CPCAD feature intersects any tile window")

    keep = np.array(sorted(hits), dtype=np.int64)
    geoms = frame.geometry.to_numpy()[keep]
    repaired = np.array([repair_geometry(g) for g in geoms], dtype=object)
    still_invalid = int(np.count_nonzero(~shapely.is_valid(repaired)))
    if still_invalid:
        raise MeasurementError(
            f"{still_invalid} CPCAD geometries in the tile windows could not be repaired"
        )
    return gpd.GeoDataFrame(
        {"source_index": keep, "geometry": repaired},
        geometry="geometry",
        crs=frame.crs,
    )


def cpcad_union_in_window(
    frame: gpd.GeoDataFrame, tile: TileWindow
) -> tuple[Any, int]:
    """Clip CPCAD to the tile window and dissolve it, in the tile CRS."""
    hits = frame.sindex.query(tile.window_box, predicate="intersects")
    if hits.size == 0:
        return shapely.GeometryCollection(), 0
    geoms = frame.geometry.to_numpy()[hits]
    clipped = shapely.make_valid(shapely.intersection(geoms, tile.window_box))
    clipped = clipped[~shapely.is_empty(clipped)]
    if clipped.size == 0:
        return shapely.GeometryCollection(), int(hits.size)
    return shapely.unary_union(clipped), int(hits.size)


def sample_contains_xy_disagreement(
    geometry: Any, tile: TileWindow, mask: np.ndarray, rng: np.random.Generator
) -> tuple[int, int]:
    """Independent shapely.contains_xy check on a random sample of centres."""
    if geometry.is_empty:
        return 0, 0
    sample = min(CONTAINS_XY_SAMPLE_PER_TILE, tile.height * tile.width)
    rows = rng.integers(0, tile.height, size=sample)
    cols = rng.integers(0, tile.width, size=sample)
    xs = tile.transform.c + (cols + 0.5) * tile.transform.a
    ys = tile.transform.f + (rows + 0.5) * tile.transform.e
    shapely.prepare(geometry)
    inside = shapely.contains_xy(geometry, xs, ys)
    return int(np.count_nonzero(inside != mask[rows, cols])), int(sample)


def mf_class_for_window(
    tile: TileWindow, centres_x: np.ndarray, centres_y: np.ndarray
) -> tuple[np.ndarray, dict[str, Any]]:
    """Nearest-cell sample of the 250 m Map of Forest Management raster."""
    with rasterio.open(MF_RASTER) as mf:
        if mf.count != 1 or mf.dtypes[0] != "uint8":
            raise MeasurementError(f"{MF_RASTER}: expected one uint8 band")
        if mf.nodata is not None:
            raise MeasurementError(f"{MF_RASTER}: expected undeclared nodata")
        if not math.isclose(float(mf.transform.a), 250.0, abs_tol=1e-9):
            raise MeasurementError(f"{MF_RASTER}: expected 250 m cells")
        mf_crs_wkt = mf.crs.to_wkt()
        mf_width, mf_height = mf.width, mf.height
        mf_a, mf_e = float(mf.transform.a), float(mf.transform.e)
        mf_c, mf_f = float(mf.transform.c), float(mf.transform.f)

        to_mf = make_transformer(tile.crs.to_wkt(), mf_crs_wkt)
        east, north = to_mf.transform(centres_x.ravel(), centres_y.ravel())
        if not (np.all(np.isfinite(east)) and np.all(np.isfinite(north))):
            raise MeasurementError(f"{tile.slug}: non-finite MF transform")
        east = east.reshape(centres_x.shape)
        north = north.reshape(centres_y.shape)

        # Floor the inverse affine: fractional col/row -> containing cell.
        col = np.floor((east - mf_c) / mf_a).astype(np.int64)
        row = np.floor((north - mf_f) / mf_e).astype(np.int64)
        if col.min() < 0 or row.min() < 0:
            raise MeasurementError(f"{tile.slug}: MF sample falls outside the raster")
        if col.max() >= mf_width or row.max() >= mf_height:
            raise MeasurementError(f"{tile.slug}: MF sample falls outside the raster")

        row_off = int(row.min())
        col_off = int(col.min())
        height = int(row.max()) - row_off + 1
        width = int(col.max()) - col_off + 1
        block = mf.read(
            1, window=Window(col_off=col_off, row_off=row_off, width=width, height=height)
        )

    classes = block[row - row_off, col - col_off]
    facts = {
        "mf_crs": pyproj.CRS.from_wkt(mf_crs_wkt).to_string(),
        "mf_pixel_size_m": mf_a,
        "mf_window": [col_off, row_off, width, height],
        "mf_window_pixels": int(width * height),
        "mf_cells_touched": int(np.unique(row * mf_width + col).size),
    }
    return classes, facts


# ---------------------------------------------------------------------------
# Published THLB / AFLB overlay.
# ---------------------------------------------------------------------------


def load_thlb_frame(spec: TsaSpec) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Read the published FAIB THLB layer for one TSA, in its own EPSG:3005.

    This layer carries ``thlb_fact`` and ``aflb_fact`` contribution factors,
    not a classification, so it is rasterised as a weight and multiplied by
    each pixel's EPSG:3005 area.  It is used only to measure how the proxy and
    the published land bases overlap; it is never used to define the proxy.

    A null factor means "no contribution" (SOURCE_REGISTRY.json field
    semantics), so nulls are burned as 0 and counted here.
    """
    if not spec.thlb_gdb.exists():
        raise MeasurementError(f"missing THLB geodatabase: {spec.thlb_gdb}")
    frame = gpd.read_file(spec.thlb_gdb, layer=spec.thlb_layer)
    if frame.crs is None or frame.crs.to_epsg() != 3005:
        raise MeasurementError(
            f"{spec.thlb_gdb}: expected EPSG:3005, got {frame.crs}"
        )
    thlb_null = frame["thlb_fact"].isna()
    aflb_null = frame["aflb_fact"].isna()
    area_ha = frame["area_ha"].astype(float)
    facts = {
        "rows": int(len(frame)),
        "tsa_numbers": sorted(frame["tsa_number"].astype(str).unique().tolist()),
        "project_names": sorted(
            frame["project_name"].dropna().astype(str).unique().tolist()
        ),
        "tsr_report_years": sorted(
            int(v) for v in frame["tsr_report_year"].dropna().unique()
        ),
        "thlb_version_ids": sorted(
            int(v) for v in frame["thlb_version_id"].dropna().unique()
        ),
        "thlb_fact_null_rows": int(thlb_null.sum()),
        "aflb_fact_null_rows": int(aflb_null.sum()),
        "thlb_fact_null_area_ha": float(area_ha[thlb_null].sum()),
        "aflb_fact_null_area_ha": float(area_ha[aflb_null].sum()),
        "thlb_fact_min": float(frame["thlb_fact"].min()),
        "thlb_fact_max": float(frame["thlb_fact"].max()),
        "aflb_fact_min": float(frame["aflb_fact"].min()),
        "aflb_fact_max": float(frame["aflb_fact"].max()),
        "thlb_area_ha_sum": float(frame["thlb_area_ha"].astype(float).sum()),
        "aflb_ha_sum": float(frame["aflb_ha"].astype(float).sum()),
        "polygon_area_ha_sum": float(area_ha.sum()),
    }
    out = gpd.GeoDataFrame(
        {
            "thlb_fact": frame["thlb_fact"].astype(float).fillna(0.0).to_numpy(),
            "aflb_fact": frame["aflb_fact"].astype(float).fillna(0.0).to_numpy(),
            "geometry": frame.geometry.to_numpy(),
        },
        geometry="geometry",
        crs=frame.crs,
    )
    return out, facts


def prepare_thlb_tile_crs(
    frame_3005: gpd.GeoDataFrame, tile_crs_wkt: str
) -> gpd.GeoDataFrame:
    """Repair the THLB geometries once and project them into the tile CRS.

    Repair and reprojection are per-geometry work; doing them once per TSA
    instead of once per tile keeps a 77-tile TSA with a handful of
    province-scale polygons from paying for the same repair 77 times.  The
    burn itself is unchanged: the same geometries, the same transform, the same
    all_touched=False centre-in-polygon rule.
    """
    geometries = frame_3005.geometry.to_numpy()
    invalid = ~shapely.is_valid(geometries)
    repaired = np.array(geometries, dtype=object)
    if np.any(invalid):
        repaired[invalid] = np.array(
            [repair_geometry(g) for g in geometries[invalid]], dtype=object
        )
    frame = gpd.GeoDataFrame(
        {
            "thlb_fact": frame_3005["thlb_fact"].to_numpy(),
            "aflb_fact": frame_3005["aflb_fact"].to_numpy(),
            "geometry": repaired,
        },
        geometry="geometry",
        crs=frame_3005.crs,
    )
    return frame.to_crs(pyproj.CRS.from_wkt(tile_crs_wkt))


def select_thlb_for_tile(
    frame_tile_crs: gpd.GeoDataFrame, tile: TileWindow
) -> gpd.GeoDataFrame:
    """The THLB polygons touching one tile window, already in the tile CRS."""
    hits = frame_tile_crs.sindex.query(tile.window_box, predicate="intersects")
    if hits.size == 0:
        return frame_tile_crs.iloc[[]]
    keep = np.sort(hits)
    return frame_tile_crs.iloc[keep]


def burn_fact(frame: gpd.GeoDataFrame, column: str, tile: TileWindow) -> np.ndarray:
    """Burn a contribution factor into the tile window, centre-in-polygon."""
    if frame.empty:
        return np.zeros((tile.height, tile.width), dtype=np.float32)
    geoms = shapely.intersection(frame.geometry.to_numpy(), tile.window_box)
    keep = ~shapely.is_empty(geoms)
    if not np.any(keep):
        return np.zeros((tile.height, tile.width), dtype=np.float32)
    shapes = [
        (geom, float(value))
        for geom, value in zip(geoms[keep], frame[column].to_numpy()[keep])
    ]
    return rasterize(
        shapes,
        out_shape=(tile.height, tile.width),
        transform=tile.transform,
        fill=0.0,
        dtype="float32",
        all_touched=False,
    )


# ---------------------------------------------------------------------------
# Independent cross-check of the MF sampling, and land coverage.
# ---------------------------------------------------------------------------


def mf_cell_area_cross_check(tsa_3005: Any) -> dict[str, Any]:
    """MF class areas from the 250 m grid's own cells, independent of SCANFI.

    The MF raster is in an equal-area Albers projection, so each cell is exactly
    250 m x 250 m = 6.25 ha.  Counting cells whose centre falls inside the TSA
    gives a class breakdown that shares no code with the 30 m sampling path.
    """
    with rasterio.open(MF_RASTER) as mf:
        to_3005 = make_transformer(mf.crs.to_wkt(), EQUAL_AREA_CRS)
        tsa_mf = reproject(tsa_3005, EQUAL_AREA_CRS, mf.crs.to_wkt())
        min_x, min_y, max_x, max_y = tsa_mf.bounds
        col_off = max(0, int(math.floor((min_x - mf.transform.c) / mf.transform.a)) - 1)
        row_off = max(0, int(math.floor((max_y - mf.transform.f) / mf.transform.e)) - 1)
        col_end = min(
            mf.width, int(math.ceil((max_x - mf.transform.c) / mf.transform.a)) + 1
        )
        row_end = min(
            mf.height, int(math.ceil((min_y - mf.transform.f) / mf.transform.e)) + 1
        )
        window = Window(
            col_off=col_off,
            row_off=row_off,
            width=col_end - col_off,
            height=row_end - row_off,
        )
        block = mf.read(1, window=window)
        window_transform = mf.window_transform(window)
        cell_area_ha = abs(mf.transform.a * mf.transform.e) / 10_000.0

    cols = np.arange(block.shape[1], dtype=np.float64)
    rows = np.arange(block.shape[0], dtype=np.float64)
    xs = window_transform.c + (cols + 0.5) * window_transform.a
    ys = window_transform.f + (rows + 0.5) * window_transform.e
    grid_x, grid_y = np.meshgrid(xs, ys)
    east, north = to_3005.transform(grid_x.ravel(), grid_y.ravel())
    inside = shapely.contains_xy(tsa_3005, east, north).reshape(block.shape)

    class_ha: dict[str, float] = {}
    for value in np.unique(block[inside]):
        class_ha[str(int(value))] = float(
            np.count_nonzero(inside & (block == value)) * cell_area_ha
        )
    return {
        "cell_area_ha": float(cell_area_ha),
        "cells_inside_tsa": int(np.count_nonzero(inside)),
        "area_inside_tsa_ha": float(np.count_nonzero(inside) * cell_area_ha),
        "class_ha": class_ha,
    }


_MF_CACHE: dict[str, Any] = {}


def land_coverage(tsa_3005: Any, covered_3005: Any) -> dict[str, float]:
    """Land-only coverage of a TSA by the built tiles, on the 250 m MF grid.

    Coastal TSA polygons include ocean, so gross polygon coverage understates
    how much of the *land* the built tiles reach.  The MF raster is equal-area,
    so each cell is exactly 6.25 ha and land is "not water, not background".
    """
    if not _MF_CACHE:
        with rasterio.open(MF_RASTER) as mf:
            _MF_CACHE.update(
                {
                    "block": mf.read(1),
                    "transform": mf.transform,
                    "crs_wkt": mf.crs.to_wkt(),
                    "cell_area_ha": abs(mf.transform.a * mf.transform.e) / 10_000.0,
                }
            )
    state = _MF_CACHE
    to_mf = make_transformer(EQUAL_AREA_CRS, state["crs_wkt"])
    to_3005 = make_transformer(state["crs_wkt"], EQUAL_AREA_CRS)
    transform = state["transform"]

    def _to_mf(coordinates: np.ndarray) -> np.ndarray:
        east, north = to_mf.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((east, north))

    tsa_mf = shapely.transform(tsa_3005, _to_mf)
    min_x, min_y, max_x, max_y = tsa_mf.bounds
    col_off = max(0, int((min_x - transform.c) // transform.a) - 1)
    row_off = max(0, int((max_y - transform.f) // transform.e) - 1)
    col_end = min(
        state["block"].shape[1], int((max_x - transform.c) // transform.a) + 2
    )
    row_end = min(
        state["block"].shape[0], int((min_y - transform.f) // transform.e) + 2
    )
    if col_end <= col_off or row_end <= row_off:
        return {"land_ha": 0.0, "land_covered_ha": 0.0, "land_coverage_pct": 0.0}

    block = state["block"][row_off:row_end, col_off:col_end]
    cols = np.arange(col_off, col_end, dtype=np.float64)
    rows = np.arange(row_off, row_end, dtype=np.float64)
    xs = transform.c + (cols + 0.5) * transform.a
    ys = transform.f + (rows + 0.5) * transform.e
    grid_x, grid_y = np.meshgrid(xs, ys)
    east, north = to_3005.transform(grid_x.ravel(), grid_y.ravel())
    inside_tsa = shapely.contains_xy(tsa_3005, east, north).reshape(block.shape)

    if covered_3005 is None:
        inside_built = np.zeros(block.shape, dtype=bool)
    else:
        inside_built = shapely.contains_xy(covered_3005, east, north).reshape(
            block.shape
        )

    land = (block != MF_WATER_CLASS) & (block != MF_BACKGROUND_CLASS)
    land_cells = int(np.count_nonzero(inside_tsa & land))
    covered_cells = int(np.count_nonzero(inside_tsa & land & inside_built))
    cell_area = float(state["cell_area_ha"])
    return {
        "land_ha": land_cells * cell_area,
        "land_covered_ha": covered_cells * cell_area,
        "land_coverage_pct": (
            100.0 * covered_cells / land_cells if land_cells else 0.0
        ),
    }


# ---------------------------------------------------------------------------
# Per-tile measurement.
# ---------------------------------------------------------------------------


@dataclass
class TileResult:
    slug: str
    window_pixels: int
    window_area_ha_native: float
    window_area_ha_3005: float
    window_polygon_ha_3005: float
    inside_tsa_pixels: int
    inside_tsa_ha_3005: float
    polygon_clip_ha_3005: float
    subcell_polygon_ha_3005: float
    fully_inside: bool
    treed_pixels: int
    treed_ha_3005: float
    tilemodel_forest_pixels: int
    tilemodel_forest_ha_3005: float
    cpcad_only_ha: float
    mf20_only_ha: float
    mf_other_only_ha: float
    both_ha: float
    managed_ha: float
    managed_bl50_ha: float = 0.0
    managed_bl30_ha: float = 0.0
    managed_age40_ha: float = 0.0
    managed_age60_ha: float = 0.0
    managed_combined_ha: float = 0.0
    managed_species50_ha: float = 0.0
    managed_species50_age40_ha: float = 0.0
    thlb_on_managed_bl50_ha: float = 0.0
    thlb_on_managed_combined_ha: float = 0.0
    broadleaf_on_managed_ha: float = 0.0
    age_unknown_on_managed_ha: float = 0.0
    mf_class_ha_3005: dict[int, float] = field(default_factory=dict)
    mf_class_treed_ha_3005: dict[int, float] = field(default_factory=dict)
    contains_xy_disagree: int = 0
    contains_xy_sample: int = 0
    cpcad_features_in_window: int = 0
    thlb_ha_3005: float = 0.0
    aflb_ha_3005: float = 0.0
    thlb_in_tsa_ha: float = 0.0
    aflb_in_tsa_ha: float = 0.0
    thlb_on_treed_ha: float = 0.0
    thlb_on_managed_ha: float = 0.0
    thlb_on_excluded_ha: float = 0.0
    thlb_on_nontreed_ha: float = 0.0
    aflb_on_treed_ha: float = 0.0
    aflb_on_managed_ha: float = 0.0
    thlb_features_in_window: int = 0
    notes: dict[str, Any] = field(default_factory=dict)


def measure_tile(
    tile: TileWindow,
    tsa_in_tile_crs: Any,
    tsa_3005: Any,
    subcell_in_tile_crs: Any,
    cpcad_tile: gpd.GeoDataFrame,
    thlb_frame_tile_crs: gpd.GeoDataFrame,
    landcover_ds: rasterio.DatasetReader,
    age_ds: rasterio.DatasetReader,
    broadleaf_ds: rasterio.DatasetReader,
    blackspruce_ds: rasterio.DatasetReader,
    tamarack_ds: rasterio.DatasetReader,
    rng: np.random.Generator,
) -> TileResult:
    landcover = landcover_ds.read(1, window=tile.window)
    age = age_ds.read(1, window=tile.window)
    if landcover.shape != (tile.height, tile.width):
        raise MeasurementError(f"{tile.slug}: landcover window shape mismatch")
    if age.shape != landcover.shape:
        raise MeasurementError(f"{tile.slug}: age and landcover windows differ")

    area_ha = pixel_area_ha_equal_area(tile)
    centres_x, centres_y = pixel_centre_grid(tile)

    inside_subcell = centre_in_polygon_mask(subcell_in_tile_crs, tile)
    committed_inside = int(tile.summary["geometry"]["rasterized_pixels_inside_polygon"])
    if int(np.count_nonzero(inside_subcell)) != committed_inside:
        raise MeasurementError(
            f"{tile.slug}: reconstructed subcell mask "
            f"{int(np.count_nonzero(inside_subcell))} != committed {committed_inside}"
        )

    window_forest = (
        np.isin(landcover, TREED_LANDCOVER)
        & (landcover != LANDCOVER_NODATA)
        & (age != AGE_NODATA)
        & (age > 0)
        & inside_subcell
    )
    committed_forest = int(tile.summary["counts"]["forest_fragments"])
    if int(np.count_nonzero(window_forest)) != committed_forest:
        raise MeasurementError(
            f"{tile.slug}: reconstructed forest {int(np.count_nonzero(window_forest))} "
            f"!= committed {committed_forest}"
        )

    inside_tsa_window = centre_in_polygon_mask(tsa_in_tile_crs, tile)
    inside_tsa = inside_tsa_window & inside_subcell

    cpcad_geom, cpcad_hits = cpcad_union_in_window(cpcad_tile, tile)
    cpcad_mask = centre_in_polygon_mask(cpcad_geom, tile)
    mf_class, mf_facts = mf_class_for_window(tile, centres_x, centres_y)

    # The contains_xy check compares the raw CPCAD burn against GEOS, so it
    # must not see the subcell mask applied afterwards.
    disagree, sampled = sample_contains_xy_disagreement(
        cpcad_geom, tile, cpcad_mask, rng
    )
    in_cpcad = cpcad_mask & inside_subcell

    treed = np.isin(landcover, TREED_LANDCOVER) & inside_tsa
    tilemodel_forest = window_forest & inside_tsa

    mf_protected = mf_class == MF_PROTECTED_CLASS
    mf_other = np.isin(mf_class, MF_OTHER_EXCLUSION_CLASSES)
    mf_excluded = mf_protected | mf_other

    cpcad_only = treed & in_cpcad & ~mf_excluded
    mf20_only = treed & ~in_cpcad & mf_protected
    mf_other_only = treed & ~in_cpcad & mf_other
    both = treed & in_cpcad & mf_excluded
    excluded = treed & (in_cpcad | mf_excluded)
    managed = treed & ~excluded

    # --- candidate national screens -------------------------------------
    # Neither screen touches the pixel-centre, CRS or area logic above; both
    # only subtract from the already-computed `managed` mask.
    broadleaf = broadleaf_ds.read(1, window=tile.window)
    if broadleaf.shape != landcover.shape:
        raise MeasurementError(f"{tile.slug}: broadleaf window shape mismatch")

    broadleaf_known = broadleaf != BROADLEAF_NODATA
    deciduous_50 = broadleaf_known & (broadleaf >= BROADLEAF_CC_PRIMARY)
    deciduous_30 = broadleaf_known & (broadleaf >= BROADLEAF_CC_SENSITIVITY)

    age_known = (age != AGE_NODATA) & (age > 0)
    age_unknown_on_managed = managed & ~age_known
    young_40 = age_known & (age < AGE_SCREENS[0])
    young_60 = age_known & (age < AGE_SCREENS[1])

    managed_bl50 = managed & ~deciduous_50
    managed_bl30 = managed & ~deciduous_30
    managed_age40 = managed & ~young_40
    managed_age60 = managed & ~young_60
    managed_combined = managed & ~deciduous_50 & ~young_40

    # Non-merchantable / problem forest types.  Fort Nelson removes birch,
    # black spruce and larch outright (08tsdp_17.txt:986-990, 3,444,798 ha);
    # SCANFI carries black spruce and tamarack (larch) as separate crown-closure
    # layers and broadleaf as the birch/deciduous aggregate.
    blackspruce = blackspruce_ds.read(1, window=tile.window)
    tamarack = tamarack_ds.read(1, window=tile.window)
    if blackspruce.shape != landcover.shape or tamarack.shape != landcover.shape:
        raise MeasurementError(f"{tile.slug}: species window shape mismatch")

    nonmerchantable_50 = (
        deciduous_50
        | (blackspruce != BROADLEAF_NODATA) & (blackspruce >= BROADLEAF_CC_PRIMARY)
        | (tamarack != BROADLEAF_NODATA) & (tamarack >= BROADLEAF_CC_PRIMARY)
    )
    managed_species50 = managed & ~nonmerchantable_50
    managed_species50_age40 = managed_species50 & ~young_40

    class_ha: dict[int, float] = {}
    class_treed_ha: dict[int, float] = {}
    for value in np.unique(mf_class[inside_tsa]):
        code = int(value)
        selector = inside_tsa & (mf_class == value)
        class_ha[code] = float(area_ha[selector].sum())
        class_treed_ha[code] = float(area_ha[selector & treed].sum())

    window_box_3005 = reproject(tile.window_box, tile.crs.to_wkt(), EQUAL_AREA_CRS)
    subcell_3005 = reproject(subcell_in_tile_crs, tile.crs.to_wkt(), EQUAL_AREA_CRS)
    polygon_clip = float(shapely.intersection(tsa_3005, subcell_3005).area / 10_000.0)
    window_clip = float(shapely.intersection(tsa_3005, window_box_3005).area / 10_000.0)
    subcell_area_3005 = float(subcell_3005.area / 10_000.0)
    fully_inside = bool(
        polygon_clip >= subcell_area_3005 * (1.0 - FULLY_INSIDE_TOLERANCE)
    )

    thlb_tile = select_thlb_for_tile(thlb_frame_tile_crs, tile)
    thlb_ha = area_ha * burn_fact(thlb_tile, "thlb_fact", tile) * inside_subcell
    aflb_ha = area_ha * burn_fact(thlb_tile, "aflb_fact", tile) * inside_subcell

    window_polygon_ha = float(window_box_3005.area / 10_000.0)
    if not math.isclose(
        float(area_ha.sum()), window_polygon_ha, rel_tol=2e-4, abs_tol=1.0
    ):
        raise MeasurementError(
            f"{tile.slug}: pixel areas {float(area_ha.sum())!r} do not sum to the "
            f"window polygon area {window_polygon_ha!r}"
        )

    return TileResult(
        slug=tile.slug,
        window_pixels=tile.height * tile.width,
        window_area_ha_native=float(tile.height * tile.width * PIXEL_AREA_HA_NATIVE),
        window_area_ha_3005=float(area_ha.sum()),
        window_polygon_ha_3005=window_polygon_ha,
        inside_tsa_pixels=int(np.count_nonzero(inside_tsa)),
        inside_tsa_ha_3005=float(area_ha[inside_tsa].sum()),
        polygon_clip_ha_3005=polygon_clip,
        subcell_polygon_ha_3005=subcell_area_3005,
        fully_inside=fully_inside,
        treed_pixels=int(np.count_nonzero(treed)),
        treed_ha_3005=float(area_ha[treed].sum()),
        tilemodel_forest_pixels=int(np.count_nonzero(tilemodel_forest)),
        tilemodel_forest_ha_3005=float(area_ha[tilemodel_forest].sum()),
        cpcad_only_ha=float(area_ha[cpcad_only].sum()),
        mf20_only_ha=float(area_ha[mf20_only].sum()),
        mf_other_only_ha=float(area_ha[mf_other_only].sum()),
        both_ha=float(area_ha[both].sum()),
        managed_ha=float(area_ha[managed].sum()),
        managed_bl50_ha=float(area_ha[managed_bl50].sum()),
        managed_bl30_ha=float(area_ha[managed_bl30].sum()),
        managed_age40_ha=float(area_ha[managed_age40].sum()),
        managed_age60_ha=float(area_ha[managed_age60].sum()),
        managed_combined_ha=float(area_ha[managed_combined].sum()),
        managed_species50_ha=float(area_ha[managed_species50].sum()),
        managed_species50_age40_ha=float(area_ha[managed_species50_age40].sum()),
        thlb_on_managed_bl50_ha=float(thlb_ha[managed_bl50].sum()),
        thlb_on_managed_combined_ha=float(thlb_ha[managed_combined].sum()),
        broadleaf_on_managed_ha=float(
            area_ha[managed & broadleaf_known].sum()
        ),
        age_unknown_on_managed_ha=float(area_ha[age_unknown_on_managed].sum()),
        mf_class_ha_3005=class_ha,
        mf_class_treed_ha_3005=class_treed_ha,
        contains_xy_disagree=disagree,
        contains_xy_sample=sampled,
        cpcad_features_in_window=cpcad_hits,
        thlb_ha_3005=float(thlb_ha.sum()),
        aflb_ha_3005=float(aflb_ha.sum()),
        thlb_in_tsa_ha=float(thlb_ha[inside_tsa].sum()),
        aflb_in_tsa_ha=float(aflb_ha[inside_tsa].sum()),
        thlb_on_treed_ha=float(thlb_ha[treed].sum()),
        thlb_on_managed_ha=float(thlb_ha[managed].sum()),
        thlb_on_excluded_ha=float(thlb_ha[excluded].sum()),
        thlb_on_nontreed_ha=float(thlb_ha[inside_tsa & ~treed].sum()),
        aflb_on_treed_ha=float(aflb_ha[treed].sum()),
        aflb_on_managed_ha=float(aflb_ha[managed].sum()),
        thlb_features_in_window=int(len(thlb_tile)),
        notes={
            "excluded_ha_3005": float(area_ha[excluded].sum()),
            "cpcad_union_type": cpcad_geom.geom_type,
            "cpcad_union_empty": bool(cpcad_geom.is_empty),
            "treed_native_ha": float(np.count_nonzero(treed) * PIXEL_AREA_HA_NATIVE),
            "tilemodel_forest_native_ha": float(
                np.count_nonzero(tilemodel_forest) * PIXEL_AREA_HA_NATIVE
            ),
            "cpcad_any_ha_3005": float(area_ha[in_cpcad & inside_tsa].sum()),
            "mf_excluded_any_ha_3005": float(
                area_ha[mf_excluded & inside_tsa].sum()
            ),
            "window_clip_ha_3005": window_clip,
            "inside_tsa_window_ha_3005": float(area_ha[inside_tsa_window].sum()),
            "subcell_area_ha_native": float(
                np.count_nonzero(inside_subcell) * PIXEL_AREA_HA_NATIVE
            ),
            "subcell_polygon_ha_3005": subcell_area_3005,
            "cpcad_mask_ha_3005": float(area_ha[cpcad_mask & inside_tsa].sum()),
            **mf_facts,
        },
    )


# ---------------------------------------------------------------------------
# Report.
# ---------------------------------------------------------------------------


def build_report(
    spec: TsaSpec,
    results: list[TileResult],
    boundary_facts: dict[str, Any],
    thlb_facts: dict[str, Any],
    mf_cross_check: dict[str, Any],
    coverage: dict[str, Any],
) -> dict[str, Any]:
    total = {
        "window_pixels": sum(r.window_pixels for r in results),
        "window_area_ha_native": sum(r.window_area_ha_native for r in results),
        "window_area_ha_3005": sum(r.window_area_ha_3005 for r in results),
        "inside_tsa_pixels": sum(r.inside_tsa_pixels for r in results),
        "inside_tsa_ha_3005": sum(r.inside_tsa_ha_3005 for r in results),
        "polygon_clip_ha_3005": sum(r.polygon_clip_ha_3005 for r in results),
        "subcell_polygon_ha_3005": sum(r.subcell_polygon_ha_3005 for r in results),
        "treed_pixels": sum(r.treed_pixels for r in results),
        "treed_ha_3005": sum(r.treed_ha_3005 for r in results),
        "tilemodel_forest_pixels": sum(r.tilemodel_forest_pixels for r in results),
        "tilemodel_forest_ha_3005": sum(r.tilemodel_forest_ha_3005 for r in results),
        "cpcad_only_ha": sum(r.cpcad_only_ha for r in results),
        "mf20_only_ha": sum(r.mf20_only_ha for r in results),
        "mf_other_only_ha": sum(r.mf_other_only_ha for r in results),
        "both_ha": sum(r.both_ha for r in results),
        "managed_ha": sum(r.managed_ha for r in results),
        "managed_bl50_ha": sum(r.managed_bl50_ha for r in results),
        "managed_bl30_ha": sum(r.managed_bl30_ha for r in results),
        "managed_age40_ha": sum(r.managed_age40_ha for r in results),
        "managed_age60_ha": sum(r.managed_age60_ha for r in results),
        "managed_combined_ha": sum(r.managed_combined_ha for r in results),
        "managed_species50_ha": sum(r.managed_species50_ha for r in results),
        "managed_species50_age40_ha": sum(
            r.managed_species50_age40_ha for r in results
        ),
        "thlb_on_managed_bl50_ha": sum(r.thlb_on_managed_bl50_ha for r in results),
        "thlb_on_managed_combined_ha": sum(
            r.thlb_on_managed_combined_ha for r in results
        ),
        "broadleaf_on_managed_ha": sum(r.broadleaf_on_managed_ha for r in results),
        "age_unknown_on_managed_ha": sum(
            r.age_unknown_on_managed_ha for r in results
        ),
        "contains_xy_disagree": sum(r.contains_xy_disagree for r in results),
        "contains_xy_sample": sum(r.contains_xy_sample for r in results),
        "window_clip_ha_3005": sum(
            r.notes["window_clip_ha_3005"] for r in results
        ),
        "inside_tsa_window_ha_3005": sum(
            r.notes["inside_tsa_window_ha_3005"] for r in results
        ),
        "thlb_ha_3005": sum(r.thlb_ha_3005 for r in results),
        "aflb_ha_3005": sum(r.aflb_ha_3005 for r in results),
        "thlb_in_tsa_ha": sum(r.thlb_in_tsa_ha for r in results),
        "aflb_in_tsa_ha": sum(r.aflb_in_tsa_ha for r in results),
        "thlb_on_treed_ha": sum(r.thlb_on_treed_ha for r in results),
        "thlb_on_managed_ha": sum(r.thlb_on_managed_ha for r in results),
        "thlb_on_excluded_ha": sum(r.thlb_on_excluded_ha for r in results),
        "thlb_on_nontreed_ha": sum(r.thlb_on_nontreed_ha for r in results),
        "aflb_on_treed_ha": sum(r.aflb_on_treed_ha for r in results),
        "aflb_on_managed_ha": sum(r.aflb_on_managed_ha for r in results),
    }
    total["excluded_ha_3005"] = total["treed_ha_3005"] - total["managed_ha"]
    total["treed_native_ha"] = total["treed_pixels"] * PIXEL_AREA_HA_NATIVE
    total["tilemodel_forest_native_ha"] = (
        total["tilemodel_forest_pixels"] * PIXEL_AREA_HA_NATIVE
    )

    partition = (
        total["cpcad_only_ha"]
        + total["mf20_only_ha"]
        + total["mf_other_only_ha"]
        + total["both_ha"]
    )
    if not math.isclose(partition, total["excluded_ha_3005"], rel_tol=1e-9, abs_tol=1e-6):
        raise MeasurementError(
            "exclusion partition does not close: "
            f"{partition!r} != {total['excluded_ha_3005']!r}"
        )
    if not math.isclose(
        total["managed_ha"] + total["excluded_ha_3005"],
        total["treed_ha_3005"],
        rel_tol=1e-9,
        abs_tol=1e-6,
    ):
        raise MeasurementError("managed + excluded does not equal treed")

    class_ha: dict[int, float] = {}
    class_treed_ha: dict[int, float] = {}
    for result in results:
        for code, value in result.mf_class_ha_3005.items():
            class_ha[code] = class_ha.get(code, 0.0) + value
        for code, value in result.mf_class_treed_ha_3005.items():
            class_treed_ha[code] = class_treed_ha.get(code, 0.0) + value

    # Report the flag and diagnostic classes explicitly, including a zero when
    # the class does not occur, so a missing class is never read as "unknown".
    for code in (MF_FLAG_CLASS, *MF_DIAGNOSTIC_CLASSES):
        class_ha.setdefault(code, 0.0)
        class_treed_ha.setdefault(code, 0.0)

    thlb_outside_proxy = total["thlb_in_tsa_ha"] - total["thlb_on_managed_ha"]
    ratios = {
        "managed_over_published_thlb": total["managed_ha"] / spec.published_thlb_ha,
        "managed_over_faib_layer_thlb": total["managed_ha"] / spec.faib_layer_thlb_ha,
        "treed_over_published_aflb": total["treed_ha_3005"] / spec.published_aflb_ha,
        "treed_over_published_glb": total["treed_ha_3005"] / spec.published_glb_ha,
        "managed_over_published_aflb": total["managed_ha"] / spec.published_aflb_ha,
        "managed_over_treed": total["managed_ha"] / total["treed_ha_3005"],
        "published_thlb_over_published_glb": (
            spec.published_thlb_ha / spec.published_glb_ha
        ),
        "faib_layer_thlb_over_published_glb": (
            spec.faib_layer_thlb_ha / spec.published_glb_ha
        ),
        "published_aflb_over_published_glb": (
            spec.published_aflb_ha / spec.published_glb_ha
        ),
        "managed_over_published_glb": total["managed_ha"] / spec.published_glb_ha,
    }
    if spec.faib_layer_aflb_ha:
        ratios["treed_over_faib_layer_aflb"] = (
            total["treed_ha_3005"] / spec.faib_layer_aflb_ha
        )

    # Candidate-screen ratios.  Same denominator (published THLB) as the
    # headline ratio, so the effect of each screen is directly comparable.
    screens = {
        "baseline": total["managed_ha"],
        "bl50": total["managed_bl50_ha"],
        "bl30": total["managed_bl30_ha"],
        "age40": total["managed_age40_ha"],
        "age60": total["managed_age60_ha"],
        "bl50_age40": total["managed_combined_ha"],
        "species50": total["managed_species50_ha"],
        "species50_age40": total["managed_species50_age40_ha"],
    }
    ratios["screen_over_published_thlb"] = {
        name: area / spec.published_thlb_ha for name, area in screens.items()
    }
    ratios["screen_over_published_glb"] = {
        name: area / spec.published_glb_ha for name, area in screens.items()
    }
    ratios["screen_ha"] = screens
    ratios["screen_reduction_of_baseline_pct"] = {
        name: (
            100.0 * (total["managed_ha"] - area) / total["managed_ha"]
            if total["managed_ha"]
            else 0.0
        )
        for name, area in screens.items()
    }
    ratios["age_unknown_share_of_managed_pct"] = (
        100.0 * total["age_unknown_on_managed_ha"] / total["managed_ha"]
        if total["managed_ha"]
        else 0.0
    )

    overlay = {
        "thlb_rasterised_subcell_ha": total["thlb_ha_3005"],
        "thlb_rasterised_in_tsa_ha": total["thlb_in_tsa_ha"],
        "aflb_rasterised_subcell_ha": total["aflb_ha_3005"],
        "aflb_rasterised_in_tsa_ha": total["aflb_in_tsa_ha"],
        "thlb_on_treed_ha": total["thlb_on_treed_ha"],
        "thlb_on_managed_ha": total["thlb_on_managed_ha"],
        "thlb_on_excluded_ha": total["thlb_on_excluded_ha"],
        "thlb_on_nontreed_ha": total["thlb_on_nontreed_ha"],
        "thlb_outside_proxy_ha": thlb_outside_proxy,
        "recall_thlb_inside_proxy_pct": (
            100.0 * total["thlb_on_managed_ha"] / total["thlb_in_tsa_ha"]
            if total["thlb_in_tsa_ha"]
            else float("nan")
        ),
        "precision_proxy_that_is_thlb_pct": (
            100.0 * total["thlb_on_managed_ha"] / total["managed_ha"]
            if total["managed_ha"]
            else float("nan")
        ),
        "proxy_not_thlb_ha": total["managed_ha"] - total["thlb_on_managed_ha"],
        "recall_subcell_basis_pct": (
            100.0 * total["thlb_on_managed_ha"] / total["thlb_ha_3005"]
            if total["thlb_ha_3005"]
            else float("nan")
        ),
        "precision_subcell_basis_pct": (
            100.0 * total["thlb_on_managed_ha"] / total["managed_ha"]
            if total["managed_ha"]
            else float("nan")
        ),
        "aflb_on_treed_ha": total["aflb_on_treed_ha"],
        "aflb_on_managed_ha": total["aflb_on_managed_ha"],
    }

    return {
        "tsa": spec.number,
        "name": spec.name,
        "published": {
            "glb_ha": spec.published_glb_ha,
            "glb_source": spec.published_glb_source,
            "aflb_ha": spec.published_aflb_ha,
            "aflb_source": spec.published_aflb_source,
            "thlb_ha": spec.published_thlb_ha,
            "thlb_source": spec.published_thlb_source,
            "faib_layer_thlb_ha": spec.faib_layer_thlb_ha,
            "faib_layer_aflb_ha": spec.faib_layer_aflb_ha,
            "faib_layer_source": spec.faib_layer_source,
            "vintage_year": spec.vintage_year,
            "vintage_project": spec.vintage_project,
        },
        "boundary": boundary_facts,
        "thlb_layer": thlb_facts,
        "coverage": coverage,
        "mf_cell_cross_check": mf_cross_check,
        "totals": total,
        "mf_class_ha_3005": {str(k): v for k, v in sorted(class_ha.items())},
        "mf_class_treed_ha_3005": {
            str(k): v for k, v in sorted(class_treed_ha.items())
        },
        "ratios": ratios,
        "overlay": overlay,
        "tiles": [
            {
                "slug": r.slug,
                "fully_inside": r.fully_inside,
                "window_pixels": r.window_pixels,
                "window_area_ha_native": r.window_area_ha_native,
                "window_area_ha_3005": r.window_area_ha_3005,
                "window_polygon_ha_3005": r.window_polygon_ha_3005,
                "inside_tsa_pixels": r.inside_tsa_pixels,
                "inside_tsa_ha_3005": r.inside_tsa_ha_3005,
                "polygon_clip_ha_3005": r.polygon_clip_ha_3005,
                "subcell_polygon_ha_3005": r.subcell_polygon_ha_3005,
                "treed_pixels": r.treed_pixels,
                "treed_ha_3005": r.treed_ha_3005,
                "tilemodel_forest_pixels": r.tilemodel_forest_pixels,
                "tilemodel_forest_ha_3005": r.tilemodel_forest_ha_3005,
                "cpcad_only_ha": r.cpcad_only_ha,
                "mf20_only_ha": r.mf20_only_ha,
                "mf_other_only_ha": r.mf_other_only_ha,
                "both_ha": r.both_ha,
                "managed_ha": r.managed_ha,
                "contains_xy_disagree": r.contains_xy_disagree,
                "contains_xy_sample": r.contains_xy_sample,
                "cpcad_features_in_window": r.cpcad_features_in_window,
                "thlb_features_in_window": r.thlb_features_in_window,
                "thlb_ha_3005": r.thlb_ha_3005,
                "aflb_ha_3005": r.aflb_ha_3005,
                "thlb_in_tsa_ha": r.thlb_in_tsa_ha,
                "thlb_on_treed_ha": r.thlb_on_treed_ha,
                "thlb_on_managed_ha": r.thlb_on_managed_ha,
                "thlb_on_excluded_ha": r.thlb_on_excluded_ha,
                "thlb_on_nontreed_ha": r.thlb_on_nontreed_ha,
                "aflb_on_treed_ha": r.aflb_on_treed_ha,
                "aflb_on_managed_ha": r.aflb_on_managed_ha,
                "mf_class_ha_3005": {
                    str(k): v for k, v in sorted(r.mf_class_ha_3005.items())
                },
                "mf_class_treed_ha_3005": {
                    str(k): v for k, v in sorted(r.mf_class_treed_ha_3005.items())
                },
                "notes": r.notes,
            }
            for r in results
        ],
    }


# ---------------------------------------------------------------------------
# Driver.
# ---------------------------------------------------------------------------


def discover_tiles(
    tsa_3005: Any, subcells_3005: dict[str, Any]
) -> list[str]:
    """Every built BC tile whose committed subcell polygon touches the TSA."""
    slugs = list(subcells_3005)
    geometries = np.array([subcells_3005[s] for s in slugs], dtype=object)
    frame = gpd.GeoDataFrame(
        {"slug": slugs, "geometry": geometries}, geometry="geometry", crs=EQUAL_AREA_CRS
    )
    hits = frame.sindex.query(tsa_3005, predicate="intersects")
    if hits.size == 0:
        raise MeasurementError("no built tile intersects the TSA")
    return sorted(frame["slug"].to_numpy()[np.sort(hits)].tolist())


def run_tsa(spec: TsaSpec, discover_only: bool = False) -> dict[str, Any]:
    started = time.time()
    rng = np.random.default_rng(RANDOM_SEED)
    tsa_dir = OUT_DIR / f"tsa{spec.number}"
    tsa_dir.mkdir(parents=True, exist_ok=True)

    tsa_3005, boundary_facts = load_tsa_boundary(spec.number)
    print(f"[tsa{spec.number}] boundary " + json.dumps(boundary_facts, sort_keys=True))

    tiles_frame = gpd.read_file(RSYC_TILES, layer="RSYC_tiles")
    province = load_province_geometry_3978()
    slugs = built_bc_slugs()
    subcells_3978 = load_subcell_polygons_3978(slugs, tiles_frame, province)
    subcells_3005 = {
        slug: reproject(geom, "EPSG:3978", EQUAL_AREA_CRS)
        for slug, geom in subcells_3978.items()
    }
    selected = discover_tiles(tsa_3005, subcells_3005)
    print(f"[tsa{spec.number}] {len(selected)} built tiles intersect the TSA")

    covered = shapely.unary_union(
        np.array([subcells_3005[s] for s in selected], dtype=object)
    )
    coverage = land_coverage(tsa_3005, covered)
    coverage["tiles"] = len(selected)
    coverage["tiles_fully_inside"] = int(
        sum(
            1
            for s in selected
            if shapely.intersection(tsa_3005, subcells_3005[s]).area
            >= subcells_3005[s].area * (1.0 - FULLY_INSIDE_TOLERANCE)
        )
    )
    coverage["tiles_straddling"] = coverage["tiles"] - coverage["tiles_fully_inside"]
    coverage["clipped_area_sum_ha_3005"] = float(
        sum(
            shapely.intersection(tsa_3005, subcells_3005[s]).area / 10_000.0
            for s in selected
        )
    )
    coverage["covered_polygon_ha_3005"] = float(
        shapely.intersection(tsa_3005, covered).area / 10_000.0
    )
    coverage["published_glb_ha"] = spec.published_glb_ha
    coverage["clipped_minus_published_glb_ha"] = (
        coverage["clipped_area_sum_ha_3005"] - spec.published_glb_ha
    )
    coverage["clipped_minus_fadm_ha"] = (
        coverage["clipped_area_sum_ha_3005"] - boundary_facts["dissolved_area_ha_3005"]
    )
    print(f"[tsa{spec.number}] coverage " + json.dumps(coverage, sort_keys=True))

    if discover_only:
        payload = {
            "tsa": spec.number,
            "name": spec.name,
            "boundary": boundary_facts,
            "coverage": coverage,
            "tiles": selected,
        }
        (tsa_dir / "discovery.json").write_text(json.dumps(payload, indent=2))
        return payload

    with rasterio.open(SCANFI_LANDCOVER) as landcover_ds:
        tile_crs_wkt = landcover_ds.crs.to_wkt()
        tiles = [load_tile_window(slug, landcover_ds) for slug in selected]

        tsa_in_tile_crs = reproject(tsa_3005, EQUAL_AREA_CRS, tile_crs_wkt)
        boundary_facts["tsa_area_ha_tile_crs"] = float(
            tsa_in_tile_crs.area / 10_000.0
        )
        boundary_facts["tsa_area_ha_3005"] = float(tsa_3005.area / 10_000.0)
        boundary_facts["conformal_vs_equal_area_gap_ha"] = (
            boundary_facts["tsa_area_ha_3005"]
            - boundary_facts["tsa_area_ha_tile_crs"]
        )
        boundary_facts["conformal_vs_equal_area_gap_pct"] = (
            100.0
            * boundary_facts["conformal_vs_equal_area_gap_ha"]
            / boundary_facts["tsa_area_ha_3005"]
        )

        subcells_tile_crs = {
            slug: reproject(subcells_3978[slug], "EPSG:3978", tile_crs_wkt)
            for slug in selected
        }

        print(f"[tsa{spec.number}] loading CPCAD", flush=True)
        cpcad_tile = load_cpcad_in_tile_crs(
            tile_crs_wkt, [tile.window_box for tile in tiles]
        )
        print(
            f"[tsa{spec.number}] {len(cpcad_tile)} CPCAD features touch the "
            f"{len(tiles)} tile windows",
            flush=True,
        )

        print(f"[tsa{spec.number}] loading published THLB layer", flush=True)
        thlb_frame_3005, thlb_facts = load_thlb_frame(spec)
        print(
            f"[tsa{spec.number}] THLB layer " + json.dumps(thlb_facts, sort_keys=True),
            flush=True,
        )
        thlb_frame_tile_crs = prepare_thlb_tile_crs(thlb_frame_3005, tile_crs_wkt)
        del thlb_frame_3005
        print(
            f"[tsa{spec.number}] THLB layer repaired and projected to the tile CRS",
            flush=True,
        )

        results: list[TileResult] = []
        with (
            rasterio.open(SCANFI_AGE) as age_ds,
            rasterio.open(SCANFI_BROADLEAF) as broadleaf_ds,
            rasterio.open(SCANFI_BLACKSPRUCE) as blackspruce_ds,
            rasterio.open(SCANFI_TAMARACK) as tamarack_ds,
        ):
            for index, tile in enumerate(tiles, start=1):
                result = measure_tile(
                    tile,
                    tsa_in_tile_crs,
                    tsa_3005,
                    subcells_tile_crs[tile.slug],
                    cpcad_tile,
                    thlb_frame_tile_crs,
                    landcover_ds,
                    age_ds,
                    broadleaf_ds,
                    blackspruce_ds,
                    tamarack_ds,
                    rng,
                )
                results.append(result)
                print(
                    f"[tsa{spec.number}] {index}/{len(tiles)} {result.slug}: "
                    f"clip={result.polygon_clip_ha_3005:,.1f} ha "
                    f"treed={result.treed_ha_3005:,.1f} ha "
                    f"managed={result.managed_ha:,.1f} ha "
                    f"({time.time() - started:.0f}s)",
                    flush=True,
                )

    report = build_report(
        spec,
        results,
        boundary_facts,
        thlb_facts,
        mf_cell_area_cross_check(tsa_3005),
        coverage,
    )
    report["wall_seconds"] = time.time() - started
    out_path = tsa_dir / "measurement.json"
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(f"[tsa{spec.number}] wrote {out_path} in {time.time() - started:.0f}s")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tsa", default="all", help="TSA number or 'all'")
    parser.add_argument(
        "--discover-only", action="store_true", help="tile sets and coverage only"
    )
    args = parser.parse_args()

    specs = tsa_specs()
    order = list(specs) if args.tsa == "all" else [args.tsa]
    for number in order:
        if number not in specs:
            raise MeasurementError(f"unknown TSA {number!r}; known: {sorted(specs)}")
        run_tsa(specs[number], discover_only=args.discover_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
