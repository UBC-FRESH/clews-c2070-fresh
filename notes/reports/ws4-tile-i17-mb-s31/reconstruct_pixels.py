#!/usr/bin/env python3
"""Reconstruct the I18-MB-S12 30-m pixel geometry behind the compiled WS4 tile.

The compiled `fragments.parquet` carries no geometry: `fragment_id` is the
row-major order of forest pixels inside the raster window built by
`workflows/ws4_instances/build_scanfi_estate_pilot.py`. This script replays that
window/mask construction and then PROVES the mapping by re-deriving `age`,
`track_id` and `block_id` and comparing them to the parquet row by row.

If any invariant fails the script exits non-zero and writes nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from rasterio.windows import Window
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely.geometry import Polygon, shape
from shapely.validation import make_valid

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
DATA_ROOT = REPO_ROOT / "data"
TILED_30M = DATA_ROOT / "derived/ws4/tiled-30m"
OUT_DIR = Path("/tmp/opencode/scanfi-tile-cpcad")
DEFAULT_NODE_ID = "I17|MB|S31"

RSYC_TILES_GPKG = DATA_ROOT / "raw/national/rsyc/RSYC_tiles.gpkg"
BOUNDARY_GEOJSON = (
    DATA_ROOT / "raw/boundaries/canada_adm1_geoboundaries_simplified.geojson"
)
SCANFI_DIR = DATA_ROOT / "raw/scanfi/v2"
AGE_RASTER = SCANFI_DIR / "SCANFI_age_median_2025_v2_20260119.tif"
LANDCOVER_RASTER = SCANFI_DIR / "SCANFI_att_nfiLandcover_2025_v2_20260119.tif"

PIXEL_SIZE_M = 30.0
GRID_SIZE = 3
FOREST_LANDCOVER = (5, 6, 7)
LANDCOVER_GROUP = {5: "BROADLEAF", 6: "CONIFEROUS", 7: "GENERIC"}
SPECIES_TO_CODES = {
    "blackSpruce": ("PICE.MAR",),
    "balsamFir": ("ABIE.BAL",),
    "jackPine": ("PINU.BAN",),
    "lodgepolePine": ("PINU.CON",),
    "ponderosaPine": ("PINU.PON",),
    "douglasFir": ("PSEU.MEN",),
    "tamarack": ("LARI.LAR",),
    "whiteRedPine": ("PINU.STR", "PINU.RES"),
    "broadleaf": ("BROADLEAF",),
    "otherConiferous": ("CONIFEROUS",),
}

TILE_ID = "I18"
PROVINCE = "MB"
NODE_ROW = 1
NODE_COL = 2


class ReconstructError(RuntimeError):
    """Raised when a reconstruction invariant does not close."""


def parse_node_id(node_id: str) -> tuple[str, str, int, int, Path]:
    """Split ``TILE|PROV|S<row><col>`` into the parts this script needs."""
    parts = node_id.split("|")
    if len(parts) != 3 or not parts[2].startswith("S") or len(parts[2]) != 3:
        raise ReconstructError(f"malformed node id {node_id!r}")
    tile_id, province, subcell = parts
    tile_dir = TILED_30M / f"{tile_id}-{province}-{subcell}" / "dataset"
    if not (tile_dir / "fragments.parquet").exists():
        raise ReconstructError(f"{tile_dir}: no fragments.parquet")
    return tile_id, province, int(subcell[1]), int(subcell[2]), tile_dir


def load_tile_geometry(tile_id: str):
    tiles = gpd.read_file(RSYC_TILES_GPKG, layer="RSYC_tiles")
    if tiles.crs is None or tiles.crs.to_epsg() != 3978:
        raise ReconstructError(f"expected EPSG:3978, got {tiles.crs}")
    matches = tiles[tiles["TileID"].astype(str) == tile_id]
    if len(matches) != 1:
        raise ReconstructError(f"expected one tile {tile_id!r}, found {len(matches)}")
    return make_valid(matches.iloc[0].geometry)


def subcell_polygon(tile_geometry, row: int, col: int) -> Polygon:
    min_x, min_y, max_x, max_y = tile_geometry.bounds
    width = (max_x - min_x) / GRID_SIZE
    height = (max_y - min_y) / GRID_SIZE
    return Polygon(
        [
            (min_x + (col - 1) * width, min_y + (row - 1) * height),
            (min_x + col * width, min_y + (row - 1) * height),
            (min_x + col * width, min_y + row * height),
            (min_x + (col - 1) * width, min_y + row * height),
        ]
    )


def load_province_geometry(province: str):
    provinces = gpd.read_file(BOUNDARY_GEOJSON).to_crs(3978)
    wanted = {"MB": "Manitoba"}[province]
    matches = provinces[provinces["shapeName"].astype(str) == wanted]
    if len(matches) != 1:
        raise ReconstructError(f"expected one {wanted} geometry, found {len(matches)}")
    return make_valid(matches.iloc[0].geometry)


def aligned_window(path: Path, polygon_3978, *, expected_crs=None, expected_transform=None):
    with rasterio.open(path) as dataset:
        if dataset.crs is None:
            raise ReconstructError(f"{path}: missing CRS")
        if expected_crs is not None and dataset.crs != expected_crs:
            raise ReconstructError(f"{path}: CRS differs from the age raster")
        if expected_transform is not None and dataset.transform != expected_transform:
            raise ReconstructError(f"{path}: transform differs from the age raster")
        if not (
            abs(dataset.res[0] - PIXEL_SIZE_M) < 1e-9
            and abs(dataset.res[1] - PIXEL_SIZE_M) < 1e-9
        ):
            raise ReconstructError(f"{path}: not 30-m pixels: {dataset.res!r}")
        geometry = shape(
            transform_geom("EPSG:3978", dataset.crs, polygon_3978.__geo_interface__)
        )
        min_x, min_y, max_x, max_y = geometry.bounds
        raw = rasterio.windows.from_bounds(
            min_x, min_y, max_x, max_y, transform=dataset.transform
        )
        col_off = max(0, int(np.floor(raw.col_off)))
        row_off = max(0, int(np.floor(raw.row_off)))
        col_end = min(dataset.width, int(np.ceil(raw.col_off + raw.width)))
        row_end = min(dataset.height, int(np.ceil(raw.row_off + raw.height)))
        window = Window(
            col_off=col_off,
            row_off=row_off,
            width=col_end - col_off,
            height=row_end - row_off,
        )
        window_transform = dataset.window_transform(window)
        mask = rasterize(
            [(geometry, 1)],
            out_shape=(int(window.height), int(window.width)),
            transform=window_transform,
            fill=0,
            dtype="uint8",
            all_touched=False,
        )
        return window, window_transform, dataset.crs, geometry, mask.astype(bool)


def read_window(path: Path, window: Window) -> np.ndarray:
    with rasterio.open(path) as dataset:
        return dataset.read(1, window=window)


def label_blocks(code_grid: np.ndarray, forest: np.ndarray) -> tuple[np.ndarray, int]:
    positions = np.flatnonzero(forest)
    fragment_count = positions.size
    rows, cols = code_grid.shape
    cell_index = np.full(code_grid.shape, -1, dtype=np.int32)
    cell_index.ravel()[positions] = np.arange(fragment_count, dtype=np.int32)
    edge_sources: list[np.ndarray] = []
    edge_targets: list[np.ndarray] = []
    directions = ((0, 1), (1, 0), (1, 1), (1, -1))
    for delta_row, delta_col in directions:
        if delta_row == 0:
            source_slice = (slice(None), slice(0, cols - 1))
            target_slice = (slice(None), slice(1, cols))
        elif delta_col == 0:
            source_slice = (slice(0, rows - 1), slice(None))
            target_slice = (slice(1, rows), slice(None))
        elif delta_col > 0:
            source_slice = (slice(0, rows - 1), slice(0, cols - 1))
            target_slice = (slice(1, rows), slice(1, cols))
        else:
            source_slice = (slice(0, rows - 1), slice(1, cols))
            target_slice = (slice(1, rows), slice(0, cols - 1))
        source_index = cell_index[source_slice]
        target_index = cell_index[target_slice]
        same_code = code_grid[source_slice] == code_grid[target_slice]
        mask = (source_index >= 0) & (target_index >= 0) & same_code
        if mask.any():
            edge_sources.append(source_index[mask].astype(np.int32))
            edge_targets.append(target_index[mask].astype(np.int32))
    if not edge_sources:
        full_labels = np.zeros(code_grid.shape, dtype=np.int32)
        full_labels.ravel()[positions] = np.arange(1, fragment_count + 1, dtype=np.int32)
        return full_labels, fragment_count
    sources = np.concatenate(edge_sources)
    targets = np.concatenate(edge_targets)
    graph = coo_matrix(
        (np.ones(len(sources), dtype=np.uint8), (sources, targets)),
        shape=(fragment_count, fragment_count),
    )
    block_count, labels = connected_components(graph, directed=False, return_labels=True)
    full_labels = np.zeros(code_grid.shape, dtype=np.int32)
    full_labels.ravel()[positions] = labels.astype(np.int32) + 1
    return full_labels, int(block_count)


def relabel_by_first_pixel(labels: np.ndarray, positions: np.ndarray, block_count: int):
    flat_labels = labels.ravel()[positions]
    first_position = np.full(block_count + 1, positions.size, dtype=np.int64)
    np.minimum.at(first_position, flat_labels, np.arange(positions.size, dtype=np.int64))
    old_ids = np.argsort(first_position[1:], kind="stable") + 1
    remap = np.zeros(block_count + 1, dtype=np.int64)
    remap[old_ids] = np.arange(1, block_count + 1, dtype=np.int64)
    return remap[flat_labels]


def main() -> int:
    node_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_NODE_ID
    tile_id, province, node_row, node_col, tile_dir = parse_node_id(node_id)
    manifest = json.loads((tile_dir / "manifest.json").read_text())
    if manifest["metadata"]["node_id"] != node_id:
        raise ReconstructError(
            f"manifest node_id {manifest['metadata']['node_id']!r} != {node_id!r}"
        )
    specs = manifest["metadata"]["curve_specs"]
    curve_count = len(specs)
    species_layers = {name: SPECIES_TO_CODES[name] for name in SPECIES_TO_CODES}

    tile_geometry = load_tile_geometry(tile_id)
    subcell = subcell_polygon(tile_geometry, node_row, node_col)
    clipped = make_valid(subcell.intersection(load_province_geometry(province)))

    window, transform, crs, geometry, inside_mask = aligned_window(
        AGE_RASTER, clipped, expected_crs=None, expected_transform=None
    )
    lc_window, _, _, _, lc_mask = aligned_window(
        LANDCOVER_RASTER, clipped, expected_crs=crs, expected_transform=None
    )
    if lc_window != window or not np.array_equal(lc_mask, inside_mask):
        raise ReconstructError("landcover window/mask differs from the age window")

    age = read_window(AGE_RASTER, window)
    landcover = read_window(LANDCOVER_RASTER, window)

    max_closure = np.zeros(age.shape, dtype=np.uint8)
    dominant_species = np.full(age.shape, -1, dtype=np.int8)
    for index, species in enumerate(species_layers):
        layer_window, _, _, _, _ = aligned_window(
            SCANFI_DIR / f"SCANFI_spsCC_{species}_2025_v2_20260119.tif",
            clipped,
            expected_crs=crs,
            expected_transform=None,
        )
        if layer_window != window:
            raise ReconstructError(f"{species}: species window differs")
        closure = read_window(
            SCANFI_DIR / f"SCANFI_spsCC_{species}_2025_v2_20260119.tif", window
        )
        better = closure > max_closure
        max_closure[better] = closure[better]
        dominant_species[better] = index

    forest_class = np.isin(landcover, FOREST_LANDCOVER) & inside_mask
    landcover_nodata = (landcover == 255) & inside_mask
    age_nodata = (age == -32768) & inside_mask
    forest = forest_class & ~landcover_nodata & ~age_nodata & (age > 0)

    # Curve assignment: species closure first, landcover group fallback, then
    # species closure again where it is positive (mirrors build_inventory).
    # Resolve from the manifest's own curve_specs rather than hard-coding.
    key_to_index = {spec["curve_key"]: index for index, spec in enumerate(specs)}
    diag = manifest["metadata"]["curve_diagnostics"]
    species_spec_index = {}
    for layer, info in diag["species_resolution"].items():
        if info.get("curve_key"):
            species_spec_index[layer] = key_to_index[info["curve_key"]]
    landcover_spec_index = {}
    for lc_class, info in diag["landcover_resolution"].items():
        if info.get("curve_key"):
            landcover_spec_index[int(lc_class)] = key_to_index[info["curve_key"]]

    spec_index = np.full(age.shape, -1, dtype=np.int16)
    for layer_index, layer in enumerate(species_layers):
        target = species_spec_index.get(layer)
        if target is not None:
            spec_index[dominant_species == layer_index] = target
    for landcover_class, target in landcover_spec_index.items():
        spec_index[landcover == landcover_class] = target
    for layer_index, layer in enumerate(species_layers):
        target = species_spec_index.get(layer)
        if target is None:
            continue
        mask = (dominant_species == layer_index) & (max_closure > 0)
        spec_index[mask] = target
    missing = forest & (spec_index < 0)
    if missing.any():
        raise ReconstructError(f"{int(missing.sum())} forest pixels have no curve")

    age_class = (age // 10).astype(np.int16) * 10
    age_class_index = (age_class // 10).astype(np.int16)
    code_grid = np.full(age.shape, -1, dtype=np.int32)
    code_grid[forest] = age_class_index[forest].astype(np.int32) * curve_count + spec_index[
        forest
    ].astype(np.int32)
    labels, block_count = label_blocks(code_grid, forest)
    positions = np.flatnonzero(forest)
    fragment_block_ids = relabel_by_first_pixel(labels, positions, block_count)

    # --- PROOF: compare against the compiled parquet -------------------------
    fragments = pd.read_parquet(tile_dir / "fragments.parquet")
    if len(fragments) != positions.size:
        raise ReconstructError(
            f"fragment count mismatch: parquet {len(fragments)} vs raster {positions.size}"
        )
    pixel_age = age.ravel()[positions].astype(np.int64)
    if not np.array_equal(fragments["age"].to_numpy(), pixel_age):
        raise ReconstructError("reconstructed age does not match fragments.parquet")
    if not np.array_equal(
        fragments["fragment_id"].to_numpy(), np.arange(1, positions.size + 1)
    ):
        raise ReconstructError("fragment_id is not the row-major raster order")
    natural_track_ids = np.array(
        [2 * index + 1 for index in range(curve_count)], dtype=np.int64
    )
    pixel_track = natural_track_ids[spec_index.ravel()[positions].astype(np.int64)]
    if not np.array_equal(fragments["track_id"].to_numpy(), pixel_track):
        raise ReconstructError("reconstructed track_id does not match fragments.parquet")
    if not np.array_equal(
        fragments["block_id"].to_numpy(), fragment_block_ids.astype(np.int64)
    ):
        raise ReconstructError("reconstructed block_id does not match fragments.parquet")
    if not np.allclose(fragments["area_ha"].to_numpy(), 0.09):
        raise ReconstructError("fragment area is not uniformly 0.09 ha")

    # --- pixel geometry in the raster CRS and in EPSG:3978 -------------------
    rows = positions // age.shape[1]
    cols = positions % age.shape[1]
    pixel_x = transform.c + (cols + 0.5) * transform.a
    pixel_y = transform.f + (rows + 0.5) * transform.e

    out = pd.DataFrame(
        {
            "fragment_id": np.arange(1, positions.size + 1, dtype=np.int64),
            "pixel_row": rows.astype(np.int32),
            "pixel_col": cols.astype(np.int32),
            "x_raster": pixel_x.astype(np.float64),
            "y_raster": pixel_y.astype(np.float64),
            "curve_key": np.array([specs[i]["curve_key"] for i in spec_index.ravel()[positions]]),
        }
    )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_DIR / "pixel_geometry.parquet", index=False)

    report = {
        "node_id": node_id,
        "tile_id": tile_id,
        "province": province,
        "node_row": node_row,
        "node_col": node_col,
        "tile_dir": str(tile_dir),
        "raster_crs": str(crs),
        "window": {
            "col_off": int(window.col_off),
            "row_off": int(window.row_off),
            "width": int(window.width),
            "height": int(window.height),
        },
        "window_transform": [float(v) for v in tuple(transform)[:6]],
        "window_pixels": int(age.size),
        "inside_pixels": int(inside_mask.sum()),
        "forest_pixels": int(positions.size),
        "blocks": int(block_count),
        "clipped_polygon_area_ha": float(geometry.area / 10_000.0),
        "proof": {
            "age_matches_parquet": True,
            "fragment_id_is_row_major": True,
            "track_id_matches_parquet": True,
            "block_id_matches_parquet": True,
            "area_matches_parquet": True,
        },
        "pixel_x_range": [float(pixel_x.min()), float(pixel_x.max())],
        "pixel_y_range": [float(pixel_y.min()), float(pixel_y.max())],
    }
    (OUT_DIR / "reconstruct_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ReconstructError as error:
        print(f"RECONSTRUCT FAILED: {error}", file=sys.stderr)
        sys.exit(1)
