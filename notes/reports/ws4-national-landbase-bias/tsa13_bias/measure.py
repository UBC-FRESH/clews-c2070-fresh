#!/usr/bin/env python3
"""Measure the national land-base proxy against the published Kootenay Lake TSA THLB.

The national proxy is NOT a THLB.  It is

    managed = SCANFI treed pixel
              minus CPCAD protected areas
              minus Map of Forest Management classes 20/31/32/33/40/50

and it overstates harvestable land.  This script measures by how much, in the
one jurisdiction where a published THLB exists.

Every area is computed in EPSG:3005 (BC Albers, equal-area).  The SCANFI tile
raster CRS is NAD83 Canada Lambert with latitude_of_origin = 0, which is not
EPSG:3978 (lat_0 = 49); routing a tile coordinate through EPSG:3978 lands
6,598 km off.  All transforms therefore start from the tile raster's own CRS WKT.

Read-only against every source.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import json
import math
import sys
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
CPCAD_GPKG = REPO / "data/raw/cpcad/cpcad_rest_current.gpkg"
CPCAD_LAYER = "cpcad"
MF_RASTER = (
    REPO / "data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif"
)
TILED_ROOT = REPO / "data/derived/ws4/tiled-30m"
THLB_GDB = Path("/srv/shared-data/gep/ws4/spatial-thlb/tsa13/tsa13_thlb.gdb")
THLB_LAYER = "tsa13_thlb"
TSA_GDB = Path(
    "/srv/shared-data/gep/ws4/femic/external/femic-public-data/data/bc/tsa/FADM_TSA.gdb"
)
TSA_LAYER = "WHSE_ADMIN_BOUNDARIES_FADM_TSA"
TSA_NUMBER = "13"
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

# The 14 tiles named by the task.  Parents E6 and F6, province BC.
TILES: tuple[str, ...] = (
    "E6-BC-S13",
    "E6-BC-S21",
    "E6-BC-S22",
    "E6-BC-S23",
    "E6-BC-S31",
    "E6-BC-S32",
    "E6-BC-S33",
    "F6-BC-S11",
    "F6-BC-S12",
    "F6-BC-S13",
    "F6-BC-S22",
    "F6-BC-S23",
    "F6-BC-S32",
    "F6-BC-S33",
)

# Clipped-to-TSA polygon areas already computed, EPSG:3005 ha.
PUBLISHED_TILE_AREA_HA: dict[str, float] = {
    "E6-BC-S13": 2083.729963,
    "E6-BC-S21": 44164.193981,
    "E6-BC-S22": 189398.506181,
    "E6-BC-S23": 52291.205211,
    "E6-BC-S31": 121154.213003,
    "E6-BC-S32": 186002.388969,
    "E6-BC-S33": 1681.080673,
    "F6-BC-S11": 11382.607374,
    "F6-BC-S12": 207269.662267,
    "F6-BC-S13": 31916.579789,
    "F6-BC-S22": 202860.981819,
    "F6-BC-S23": 62179.464616,
    "F6-BC-S32": 113327.351066,
    "F6-BC-S33": 14916.969296,
}

# Published benchmarks, EPSG:3005 ha.
PUBLISHED_GLB_HA = 1_240_878.0
PUBLISHED_AFLB_HA = 675_024.0
PUBLISHED_THLB_HA = 168_501.0

# Tile-model SCANFI forest inside the TSA, already computed (tile-CRS pixels).
PRECOMPUTED_TILEMODEL_FOREST_HA = 884_121.930

CONTAINS_XY_SAMPLE_PER_TILE = 120_000
RANDOM_SEED = 20261214

OUT_DIR = Path("/tmp/opencode/tsa13_bias")


class MeasurementError(RuntimeError):
    """Raised when an invariant of the measurement does not close."""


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


def load_tsa_boundary() -> tuple[Any, dict[str, Any]]:
    """Return the dissolved Kootenay Lake TSA geometry in EPSG:3005."""
    if not TSA_GDB.exists():
        raise MeasurementError(f"missing TSA geodatabase: {TSA_GDB}")
    frame = gpd.read_file(TSA_GDB, layer=TSA_LAYER)
    if frame.crs is None or frame.crs.to_epsg() != 3005:
        raise MeasurementError(f"{TSA_GDB}: expected EPSG:3005, got {frame.crs}")
    rows = frame[frame["TSA_NUMBER"].astype(str) == TSA_NUMBER]
    if rows.empty:
        raise MeasurementError(f"{TSA_GDB}: no rows for TSA_NUMBER {TSA_NUMBER!r}")
    whole = rows[rows["TSB_NUMBER"].isna()]
    blocks = rows[rows["TSB_NUMBER"].notna()]
    dissolved = make_valid(rows.geometry.unary_union)
    if dissolved.is_empty or dissolved.area <= 0.0:
        raise MeasurementError("dissolved TSA geometry is empty")
    facts = {
        "raw_rows_tsa13": int(len(rows)),
        "block_rows_tsa13": int(len(blocks)),
        "whole_tsa_rows_tsa13": int(len(whole)),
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


def load_subcell_polygon(
    slug: str, tile_crs_wkt: str, tiles_frame: gpd.GeoDataFrame, province: Any
) -> Any:
    """Reconstruct the committed subcell polygon (subcell x province) in tile CRS.

    The tile windows are pixel-aligned bounding boxes and overlap their
    neighbours by one pixel row/column, so the window alone double-counts the
    boundary strips.  The committed subcell polygon is the partition the tile
    model itself uses.
    """
    tile_id, _province, subcell = slug.split("-")
    row, col = int(subcell[1]), int(subcell[2])
    matches = tiles_frame[tiles_frame["TileID"].astype(str) == tile_id]
    if len(matches) != 1:
        raise MeasurementError(f"{RSYC_TILES}: expected one tile {tile_id!r}")
    rectangle = subcell_rectangle_3978(make_valid(matches.iloc[0].geometry), row, col)
    clipped = make_valid(rectangle.intersection(province))
    if clipped.is_empty or clipped.area <= 0.0:
        raise MeasurementError(f"{slug}: subcell has no province intersection")
    return reproject(clipped, "EPSG:3978", tile_crs_wkt)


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

    Only the intersecting features are repaired: the national layer carries
    ~1,000 invalid polygons and repairing all 22,438 is unnecessary when the
    measurement is confined to 14 windows.
    """
    if not CPCAD_GPKG.is_file():
        raise MeasurementError(f"missing CPCAD geopackage: {CPCAD_GPKG}")
    frame = gpd.read_file(CPCAD_GPKG, layer=CPCAD_LAYER)
    if frame.crs is None or frame.crs.to_epsg() != 4326:
        raise MeasurementError(f"{CPCAD_GPKG}: expected EPSG:4326, got {frame.crs}")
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


def load_thlb_in_tile_crs(
    tile_crs_wkt: str, window_boxes: list[Any]
) -> gpd.GeoDataFrame:
    """Read the published FAIB THLB polygons that touch any tile window.

    This layer carries ``thlb_fact`` and ``aflb_fact`` contribution factors,
    not a classification, so it is rasterised as a weight and multiplied by
    each pixel's EPSG:3005 area.  It is used only to measure how the proxy and
    the published land bases overlap; it is never used to define the proxy.
    """
    if not THLB_GDB.exists():
        raise MeasurementError(f"missing THLB geodatabase: {THLB_GDB}")
    frame = gpd.read_file(THLB_GDB, layer=THLB_LAYER)
    if frame.crs is None or frame.crs.to_epsg() != 3005:
        raise MeasurementError(f"{THLB_GDB}: expected EPSG:3005, got {frame.crs}")
    frame = frame[frame["tsa_number"].astype(str) == TSA_NUMBER]
    if frame.empty:
        raise MeasurementError(f"{THLB_GDB}: no rows for TSA {TSA_NUMBER}")
    frame = frame.to_crs(pyproj.CRS.from_wkt(tile_crs_wkt))

    hits: set[int] = set()
    for window_box in window_boxes:
        hits.update(frame.sindex.query(window_box, predicate="intersects").tolist())
    if not hits:
        raise MeasurementError("no THLB polygon intersects any tile window")
    keep = np.array(sorted(hits), dtype=np.int64)
    geoms = frame.geometry.to_numpy()[keep]
    repaired = np.array([repair_geometry(g) for g in geoms], dtype=object)
    return gpd.GeoDataFrame(
        {
            "thlb_fact": frame["thlb_fact"].to_numpy()[keep].astype(np.float64),
            "aflb_fact": frame["aflb_fact"].to_numpy()[keep].astype(np.float64),
            "geometry": repaired,
        },
        geometry="geometry",
        crs=frame.crs,
    )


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
# Independent cross-check of the MF sampling.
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
    treed_pixels: int
    treed_ha_3005: float
    tilemodel_forest_pixels: int
    tilemodel_forest_ha_3005: float
    cpcad_only_ha: float
    mf20_only_ha: float
    mf_other_only_ha: float
    both_ha: float
    managed_ha: float
    mf_class_ha_3005: dict[int, float] = field(default_factory=dict)
    mf_class_treed_ha_3005: dict[int, float] = field(default_factory=dict)
    contains_xy_disagree: int = 0
    contains_xy_sample: int = 0
    cpcad_features_in_window: int = 0
    thlb_ha_3005: float = 0.0
    aflb_ha_3005: float = 0.0
    thlb_on_treed_ha: float = 0.0
    thlb_on_managed_ha: float = 0.0
    thlb_on_excluded_ha: float = 0.0
    aflb_on_treed_ha: float = 0.0
    aflb_on_managed_ha: float = 0.0
    notes: dict[str, Any] = field(default_factory=dict)


def measure_tile(
    tile: TileWindow,
    tsa_in_tile_crs: Any,
    tsa_3005: Any,
    subcell_in_tile_crs: Any,
    cpcad_tile: gpd.GeoDataFrame,
    thlb_tile: gpd.GeoDataFrame,
    rng: np.random.Generator,
) -> TileResult:
    with rasterio.open(SCANFI_LANDCOVER) as landcover_ds:
        landcover = landcover_ds.read(1, window=tile.window)
    with rasterio.open(SCANFI_AGE) as age_ds:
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
        treed_pixels=int(np.count_nonzero(treed)),
        treed_ha_3005=float(area_ha[treed].sum()),
        tilemodel_forest_pixels=int(np.count_nonzero(tilemodel_forest)),
        tilemodel_forest_ha_3005=float(area_ha[tilemodel_forest].sum()),
        cpcad_only_ha=float(area_ha[cpcad_only].sum()),
        mf20_only_ha=float(area_ha[mf20_only].sum()),
        mf_other_only_ha=float(area_ha[mf_other_only].sum()),
        both_ha=float(area_ha[both].sum()),
        managed_ha=float(area_ha[managed].sum()),
        mf_class_ha_3005=class_ha,
        mf_class_treed_ha_3005=class_treed_ha,
        contains_xy_disagree=disagree,
        contains_xy_sample=sampled,
        cpcad_features_in_window=cpcad_hits,
        thlb_ha_3005=float(thlb_ha.sum()),
        aflb_ha_3005=float(aflb_ha.sum()),
        thlb_on_treed_ha=float(thlb_ha[treed].sum()),
        thlb_on_managed_ha=float(thlb_ha[managed].sum()),
        thlb_on_excluded_ha=float(thlb_ha[excluded].sum()),
        aflb_on_treed_ha=float(aflb_ha[treed].sum()),
        aflb_on_managed_ha=float(aflb_ha[managed].sum()),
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
            "subcell_polygon_ha_3005": float(subcell_3005.area / 10_000.0),
            "cpcad_mask_ha_3005": float(area_ha[cpcad_mask & inside_tsa].sum()),
            **mf_facts,
        },
    )


# ---------------------------------------------------------------------------
# Report.
# ---------------------------------------------------------------------------


def build_report(
    results: list[TileResult],
    boundary_facts: dict[str, Any],
    mf_cross_check: dict[str, Any],
) -> dict[str, Any]:
    total = {
        "window_pixels": sum(r.window_pixels for r in results),
        "window_area_ha_native": sum(r.window_area_ha_native for r in results),
        "window_area_ha_3005": sum(r.window_area_ha_3005 for r in results),
        "inside_tsa_pixels": sum(r.inside_tsa_pixels for r in results),
        "inside_tsa_ha_3005": sum(r.inside_tsa_ha_3005 for r in results),
        "polygon_clip_ha_3005": sum(r.polygon_clip_ha_3005 for r in results),
        "treed_pixels": sum(r.treed_pixels for r in results),
        "treed_ha_3005": sum(r.treed_ha_3005 for r in results),
        "tilemodel_forest_pixels": sum(r.tilemodel_forest_pixels for r in results),
        "tilemodel_forest_ha_3005": sum(r.tilemodel_forest_ha_3005 for r in results),
        "cpcad_only_ha": sum(r.cpcad_only_ha for r in results),
        "mf20_only_ha": sum(r.mf20_only_ha for r in results),
        "mf_other_only_ha": sum(r.mf_other_only_ha for r in results),
        "both_ha": sum(r.both_ha for r in results),
        "managed_ha": sum(r.managed_ha for r in results),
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
        "thlb_on_treed_ha": sum(r.thlb_on_treed_ha for r in results),
        "thlb_on_managed_ha": sum(r.thlb_on_managed_ha for r in results),
        "thlb_on_excluded_ha": sum(r.thlb_on_excluded_ha for r in results),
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

    ratios = {
        "managed_over_thlb": total["managed_ha"] / PUBLISHED_THLB_HA,
        "treed_over_aflb": total["treed_ha_3005"] / PUBLISHED_AFLB_HA,
        "treed_over_glb": total["treed_ha_3005"] / PUBLISHED_GLB_HA,
        "managed_over_aflb": total["managed_ha"] / PUBLISHED_AFLB_HA,
        "managed_over_treed": total["managed_ha"] / total["treed_ha_3005"],
        "published_thlb_over_aflb": PUBLISHED_THLB_HA / PUBLISHED_AFLB_HA,
        "published_aflb_over_glb": PUBLISHED_AFLB_HA / PUBLISHED_GLB_HA,
    }

    return {
        "boundary": boundary_facts,
        "mf_cell_cross_check": mf_cross_check,
        "published": {
            "glb_ha": PUBLISHED_GLB_HA,
            "aflb_ha": PUBLISHED_AFLB_HA,
            "thlb_ha": PUBLISHED_THLB_HA,
            "tile_area_sum_ha": sum(PUBLISHED_TILE_AREA_HA.values()),
            "precomputed_tilemodel_forest_ha": PRECOMPUTED_TILEMODEL_FOREST_HA,
        },
        "totals": total,
        "mf_class_ha_3005": {str(k): v for k, v in sorted(class_ha.items())},
        "mf_class_treed_ha_3005": {
            str(k): v for k, v in sorted(class_treed_ha.items())
        },
        "ratios": ratios,
        "tiles": [
            {
                "slug": r.slug,
                "window_pixels": r.window_pixels,
                "window_area_ha_native": r.window_area_ha_native,
                "window_area_ha_3005": r.window_area_ha_3005,
                "window_polygon_ha_3005": r.window_polygon_ha_3005,
                "inside_tsa_pixels": r.inside_tsa_pixels,
                "inside_tsa_ha_3005": r.inside_tsa_ha_3005,
                "polygon_clip_ha_3005": r.polygon_clip_ha_3005,
                "published_tile_area_ha": PUBLISHED_TILE_AREA_HA[r.slug],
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
                "thlb_ha_3005": r.thlb_ha_3005,
                "aflb_ha_3005": r.aflb_ha_3005,
                "thlb_on_treed_ha": r.thlb_on_treed_ha,
                "thlb_on_managed_ha": r.thlb_on_managed_ha,
                "thlb_on_excluded_ha": r.thlb_on_excluded_ha,
                "aflb_on_treed_ha": r.aflb_on_treed_ha,
                "aflb_on_managed_ha": r.aflb_on_managed_ha,
                "mf_class_ha_3005": {
                    str(k): v for k, v in sorted(r.mf_class_ha_3005.items())
                },
                "notes": r.notes,
            }
            for r in results
        ],
    }


def main() -> int:
    rng = np.random.default_rng(RANDOM_SEED)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    tsa_3005, boundary_facts = load_tsa_boundary()
    print("[boundary] " + json.dumps(boundary_facts, sort_keys=True), flush=True)

    with rasterio.open(SCANFI_LANDCOVER) as landcover_ds:
        tile_crs_wkt = landcover_ds.crs.to_wkt()
        tiles = [load_tile_window(slug, landcover_ds) for slug in TILES]

    tsa_in_tile_crs = reproject(tsa_3005, EQUAL_AREA_CRS, tile_crs_wkt)
    boundary_facts["tsa_area_ha_tile_crs"] = float(tsa_in_tile_crs.area / 10_000.0)
    boundary_facts["tsa_area_ha_3005"] = float(tsa_3005.area / 10_000.0)
    boundary_facts["conformal_vs_equal_area_gap_ha"] = (
        boundary_facts["tsa_area_ha_3005"] - boundary_facts["tsa_area_ha_tile_crs"]
    )
    boundary_facts["conformal_vs_equal_area_gap_pct"] = (
        100.0
        * boundary_facts["conformal_vs_equal_area_gap_ha"]
        / boundary_facts["tsa_area_ha_3005"]
    )

    tiles_frame = gpd.read_file(RSYC_TILES, layer="RSYC_tiles")
    province = load_province_geometry_3978()
    subcells = {
        slug: load_subcell_polygon(slug, tile_crs_wkt, tiles_frame, province)
        for slug in TILES
    }

    cpcad_tile = load_cpcad_in_tile_crs(
        tile_crs_wkt, [tile.window_box for tile in tiles]
    )
    print(
        f"[cpcad] {len(cpcad_tile)} features touch the 14 tile windows "
        "(reprojected to tile CRS)",
        flush=True,
    )
    thlb_tile = load_thlb_in_tile_crs(
        tile_crs_wkt, [tile.window_box for tile in tiles]
    )
    print(
        f"[thlb] {len(thlb_tile)} published THLB polygons touch the 14 tile windows",
        flush=True,
    )

    results: list[TileResult] = []
    for tile in tiles:
        result = measure_tile(
            tile,
            tsa_in_tile_crs,
            tsa_3005,
            subcells[tile.slug],
            cpcad_tile,
            thlb_tile,
            rng,
        )
        results.append(result)
        print(
            f"[tile] {result.slug}: in_tsa={result.inside_tsa_ha_3005:,.3f} ha "
            f"treed={result.treed_ha_3005:,.3f} ha "
            f"managed={result.managed_ha:,.3f} ha",
            flush=True,
        )

    report = build_report(results, boundary_facts, mf_cell_area_cross_check(tsa_3005))
    out_path = OUT_DIR / "measurement.json"
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(f"\n[write] {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
