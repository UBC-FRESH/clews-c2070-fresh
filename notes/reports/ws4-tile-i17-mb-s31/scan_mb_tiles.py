#!/usr/bin/env python3
"""Scan every Manitoba tiled-30m node for CPCAD overlap on its own 30 m grid.

The land base under test is SCANFI treed area outside CPCAD protected and
conserved areas, decided per 30 m pixel. This script measures, for every
``*-MB-S*`` node in ``data/derived/ws4/tiled-30m``, how much of the node's own
treed area falls inside CPCAD.

The window construction is imported from ``reconstruct_pixels.py`` so the scan
uses literally the same raster-window rule the tile build used. Treed area is
``treed_pixels * 0.09 ha``; that identity was proved against
``I18-MB-S12/dataset/fragments.parquet`` (1,499,094 px * 0.09 = 134,918.46 ha).

Results are appended to ``mb_tile_scan.csv`` as each node completes so a long
scan can be inspected while it runs.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyogrio
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.warp import transform_bounds
from shapely.geometry import box
from shapely.validation import make_valid

sys.path.insert(0, "/tmp/opencode/scanfi-tile-cpcad")
from reconstruct_pixels import (  # noqa: E402
    AGE_RASTER,
    DATA_ROOT,
    FOREST_LANDCOVER,
    LANDCOVER_RASTER,
    PIXEL_SIZE_M,
    aligned_window,
    load_province_geometry,
    read_window,
    subcell_polygon,
)

TILE_ROOT = DATA_ROOT / "derived/ws4/tiled-30m"
RSYC_TILES_GPKG = DATA_ROOT / "raw/national/rsyc/RSYC_tiles.gpkg"
CPCAD_GPKG = DATA_ROOT / "raw/cpcad/cpcad_rest_current.gpkg"
CPCAD_LAYER = "cpcad"
SUPPLY_NODES = (
    DATA_ROOT / "derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv"
)
SCRATCH = Path("/tmp/opencode/scanfi-tile-cpcad")
OUT_CSV = SCRATCH / "mb_tile_scan.csv"

PIXEL_AREA_HA = 0.09
PROVINCE = "MB"
BBOX_MARGIN_DEG = 0.05

COLUMNS = [
    "node_id",
    "tile_id",
    "row",
    "col",
    "window_width",
    "window_height",
    "treed_pixels",
    "treed_ha",
    "cpcad_pixels",
    "cpcad_ha",
    "outside_pixels",
    "outside_ha",
    "outside_share",
    "cpcad_features",
    "cpcad_names",
    "harvest_m3",
    "error",
]


def load_tiles() -> dict[str, object]:
    tiles = gpd.read_file(RSYC_TILES_GPKG, layer="RSYC_tiles")
    if tiles.crs is None or tiles.crs.to_epsg() != 3978:
        raise RuntimeError(f"expected EPSG:3978, got {tiles.crs}")
    return {
        str(row["TileID"]): make_valid(row.geometry)
        for _, row in tiles.iterrows()
    }


def load_harvest() -> dict[str, float]:
    with SUPPLY_NODES.open(newline="", encoding="utf-8") as handle:
        return {row["node_id"]: row["harvest_m3"] for row in csv.DictReader(handle)}


def scan_node(
    node_id: str,
    tile_id: str,
    node_row: int,
    node_col: int,
    tile_geometries: dict[str, object],
    province_geometry,
    raster_crs,
    harvest: dict[str, float],
) -> dict[str, object]:
    record: dict[str, object] = dict.fromkeys(COLUMNS, "")
    record["node_id"] = node_id
    record["tile_id"] = tile_id
    record["row"] = node_row
    record["col"] = node_col
    record["harvest_m3"] = harvest.get(node_id, "")

    geometry = tile_geometries.get(tile_id)
    if geometry is None:
        record["error"] = f"no RSYC tile geometry for {tile_id}"
        return record

    subcell = subcell_polygon(geometry, node_row, node_col)
    clipped = make_valid(subcell.intersection(province_geometry))
    if clipped.is_empty:
        record["error"] = "subcell does not intersect the province"
        return record

    window, transform, crs, window_geometry, inside_mask = aligned_window(
        AGE_RASTER, clipped
    )
    if crs != raster_crs:
        record["error"] = "window CRS differs from the cached raster CRS"
        return record
    lc_window, _, _, _, lc_mask = aligned_window(
        LANDCOVER_RASTER, clipped, expected_crs=crs
    )
    if lc_window != window or not np.array_equal(lc_mask, inside_mask):
        record["error"] = "landcover window/mask differs from the age window"
        return record

    age = read_window(AGE_RASTER, window)
    landcover = read_window(LANDCOVER_RASTER, window)
    treed = (
        np.isin(landcover, FOREST_LANDCOVER)
        & inside_mask
        & (landcover != 255)
        & (age != -32768)
        & (age > 0)
    )
    treed_pixels = int(treed.sum())

    min_x = transform.c
    max_y = transform.f
    max_x = min_x + int(window.width) * transform.a
    min_y = max_y + int(window.height) * transform.e
    west, south, east, north = transform_bounds(
        crs, "EPSG:4326", min_x, min_y, max_x, max_y, densify_pts=21
    )
    bbox = (
        west - BBOX_MARGIN_DEG,
        south - BBOX_MARGIN_DEG,
        east + BBOX_MARGIN_DEG,
        north + BBOX_MARGIN_DEG,
    )
    cpcad = pyogrio.read_dataframe(CPCAD_GPKG, layer=CPCAD_LAYER, bbox=bbox)
    if len(cpcad):
        cpcad = cpcad.to_crs(crs)
        cpcad["geometry"] = shapely.make_valid(cpcad["geometry"].to_numpy())
        cpcad["geometry"] = shapely.intersection(
            cpcad["geometry"].to_numpy(), box(min_x, min_y, max_x, max_y)
        )
        cpcad = cpcad[~shapely.is_empty(cpcad["geometry"].to_numpy())]

    if len(cpcad):
        burned = rasterize(
            [(geom, 1) for geom in cpcad["geometry"].to_numpy()],
            out_shape=(int(window.height), int(window.width)),
            transform=transform,
            fill=0,
            dtype="uint8",
            all_touched=False,
        )
        cpcad_pixels = int((burned.astype(bool) & treed).sum())
        names = "; ".join(sorted({str(v) for v in cpcad["NAME_E"]}))
    else:
        cpcad_pixels = 0
        names = ""

    outside_pixels = treed_pixels - cpcad_pixels
    record.update(
        window_width=int(window.width),
        window_height=int(window.height),
        treed_pixels=treed_pixels,
        treed_ha=round(treed_pixels * PIXEL_AREA_HA, 6),
        cpcad_pixels=cpcad_pixels,
        cpcad_ha=round(cpcad_pixels * PIXEL_AREA_HA, 6),
        outside_pixels=outside_pixels,
        outside_ha=round(outside_pixels * PIXEL_AREA_HA, 6),
        outside_share=(
            round(outside_pixels / treed_pixels, 12) if treed_pixels else ""
        ),
        cpcad_features=int(len(cpcad)),
        cpcad_names=names,
    )
    return record


def main() -> int:
    tile_geometries = load_tiles()
    province_geometry = load_province_geometry(PROVINCE)
    harvest = load_harvest()
    with rasterio.open(AGE_RASTER) as dataset:
        raster_crs = dataset.crs

    nodes: list[tuple[str, str, int, int]] = []
    for directory in sorted(TILE_ROOT.iterdir()):
        parts = directory.name.split("-")
        if len(parts) != 3 or parts[1] != PROVINCE or not parts[2].startswith("S"):
            continue
        if not (directory / "dataset/fragments.parquet").exists():
            continue
        nodes.append((f"{parts[0]}|{parts[1]}|{parts[2]}", parts[0], int(parts[2][1]), int(parts[2][2])))

    if not nodes:
        raise RuntimeError(f"no {PROVINCE} nodes found under {TILE_ROOT}")

    SCRATCH.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        handle.flush()
        for index, (node_id, tile_id, node_row, node_col) in enumerate(nodes, start=1):
            try:
                record = scan_node(
                    node_id,
                    tile_id,
                    node_row,
                    node_col,
                    tile_geometries,
                    province_geometry,
                    raster_crs,
                    harvest,
                )
            except Exception as error:  # noqa: BLE001 - reported per node, scan continues
                record = dict.fromkeys(COLUMNS, "")
                record.update(
                    node_id=node_id,
                    tile_id=tile_id,
                    row=node_row,
                    col=node_col,
                    harvest_m3=harvest.get(node_id, ""),
                    error=f"{type(error).__name__}: {error}",
                )
            writer.writerow(record)
            handle.flush()
            print(
                f"[{index}/{len(nodes)}] {node_id} treed={record['treed_pixels']} "
                f"cpcad={record['cpcad_pixels']} share={record['outside_share']} "
                f"err={record['error']}",
                flush=True,
            )
    print(json.dumps({"nodes_scanned": len(nodes), "out_csv": str(OUT_CSV)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
