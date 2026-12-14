#!/usr/bin/env python3
"""Identify BC TSAs that have both a FAIB THLB geodatabase and a clean tile set.

Read-only.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyproj
import rasterio
import shapely
from shapely.geometry import box
from shapely.validation import make_valid

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
TILED_ROOT = REPO / "data/derived/ws4/tiled-30m"
RSYC_TILES = REPO / "data/raw/national/rsyc/RSYC_tiles.gpkg"
MF_RASTER = (
    REPO / "data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif"
)
TSA_GDB = Path(
    "/srv/shared-data/gep/ws4/femic/external/femic-public-data/data/bc/tsa/FADM_TSA.gdb"
)
TSA_LAYER = "WHSE_ADMIN_BOUNDARIES_FADM_TSA"
THLB_ROOT = Path("/srv/shared-data/gep/ws4/spatial-thlb")
GRID_SIZE = 3
OUT = Path("/tmp/opencode/tsa13_bias/candidates.json")
MF_WATER_CLASS = 100
MF_BACKGROUND_CLASS = 0

_MF_CACHE: dict[str, Any] = {}


def _mf_state() -> dict[str, Any]:
    """Read the whole 250 m MF raster once; it is the land mask for coverage."""
    if not _MF_CACHE:
        with rasterio.open(MF_RASTER) as mf:
            block = mf.read(1)
            _MF_CACHE.update(
                {
                    "block": block,
                    "transform": mf.transform,
                    "crs_wkt": mf.crs.to_wkt(),
                    "cell_area_ha": abs(mf.transform.a * mf.transform.e) / 10_000.0,
                }
            )
    return _MF_CACHE


def land_coverage(tsa_3005: Any, covered_3005: Any) -> dict[str, float]:
    """Land-only coverage of a TSA by the built tiles, on the 250 m MF grid.

    Coastal TSA polygons include ocean, so gross polygon coverage understates
    how much of the *land* the built tiles reach.  The MF raster is equal-area,
    so each cell is exactly 6.25 ha and land is "not water, not background".
    """
    state = _mf_state()
    to_mf = pyproj.Transformer.from_crs(
        "EPSG:3005", state["crs_wkt"], always_xy=True
    )
    to_3005 = pyproj.Transformer.from_crs(state["crs_wkt"], "EPSG:3005", always_xy=True)
    transform = state["transform"]

    def _to_mf(coordinates: np.ndarray) -> np.ndarray:
        east, north = to_mf.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((east, north))

    tsa_mf = shapely.transform(tsa_3005, _to_mf)
    min_x, min_y, max_x, max_y = tsa_mf.bounds
    col_off = max(0, int((min_x - transform.c) // transform.a) - 1)
    row_off = max(0, int((max_y - transform.f) // transform.e) - 1)
    col_end = min(state["block"].shape[1], int((max_x - transform.c) // transform.a) + 2)
    row_end = min(state["block"].shape[0], int((min_y - transform.f) // transform.e) + 2)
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
        inside_built = shapely.contains_xy(covered_3005, east, north).reshape(block.shape)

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


def built_bc_slugs() -> list[str]:
    return sorted(p.name for p in TILED_ROOT.iterdir() if "-BC-" in p.name)


def subcell_rectangles(slugs: list[str], tiles_frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """The 50-km subcell rectangle of every built BC tile, in EPSG:3978."""
    bounds = {
        str(row.TileID): make_valid(row.geometry).bounds
        for row in tiles_frame.itertuples()
    }
    records = []
    for slug in slugs:
        tile_id, _province, subcell = slug.split("-")
        row, col = int(subcell[1]), int(subcell[2])
        min_x, min_y, max_x, max_y = bounds[tile_id]
        width = (max_x - min_x) / GRID_SIZE
        height = (max_y - min_y) / GRID_SIZE
        records.append(
            {
                "slug": slug,
                "geometry": box(
                    min_x + (col - 1) * width,
                    min_y + (row - 1) * height,
                    min_x + col * width,
                    min_y + row * height,
                ),
            }
        )
    return gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:3978").to_crs(3005)


def main() -> int:
    slugs = built_bc_slugs()
    tiles_frame = gpd.read_file(RSYC_TILES, layer="RSYC_tiles")
    rects = subcell_rectangles(slugs, tiles_frame)

    tsa_frame = gpd.read_file(TSA_GDB, layer=TSA_LAYER)
    tsa_frame = tsa_frame[tsa_frame["TSA_NUMBER"].notna()]

    thlb_meta: dict[str, dict] = {}
    for meta_path in sorted(THLB_ROOT.glob("tsa*/metadata.json")):
        payload = json.loads(meta_path.read_text())
        thlb_meta[str(payload["tsa_code"]).zfill(2)] = payload

    rows = []
    for code, group in tsa_frame.groupby(tsa_frame["TSA_NUMBER"].astype(str)):
        geometry = make_valid(group.geometry.union_all())
        area_ha = geometry.area / 10_000.0
        hits = rects.sindex.query(geometry, predicate="intersects")
        covered = shapely.unary_union(rects.geometry.to_numpy()[hits]) if hits.size else None
        covered_ha = (
            float(shapely.intersection(geometry, covered).area / 10_000.0)
            if covered is not None
            else 0.0
        )
        land = land_coverage(geometry, covered)
        meta = thlb_meta.get(str(code).zfill(2))
        project = (meta or {}).get("projects", [{}])[0] if meta else {}
        rows.append(
            {
                "tsa": str(code),
                "name": str(group["TSA_NUMBER_DESCRIPTION"].iloc[0]),
                "boundary_ha_3005": area_ha,
                "tiles_intersecting": int(hits.size),
                "covered_ha_3005": covered_ha,
                "coverage_pct": 100.0 * covered_ha / area_ha if area_ha else 0.0,
                "land_ha_3005": land["land_ha"],
                "land_covered_ha_3005": land["land_covered_ha"],
                "land_coverage_pct": land["land_coverage_pct"],
                "has_thlb_gdb": meta is not None,
                "thlb_project": project.get("project_name"),
                "thlb_report_year": project.get("tsr_report_year"),
                "thlb_ha_layer": project.get("thlb_ha"),
                "aflb_ha_layer": project.get("aflb_ha"),
                "thlb_rows": project.get("rows"),
                "thlb_version_id": project.get("thlb_version_id"),
            }
        )

    rows.sort(key=lambda r: r["tsa"])
    OUT.write_text(json.dumps(rows, indent=2))
    print(f"[write] {OUT}")
    header = (
        f"{'tsa':>4s} {'name':32s} {'boundary_ha':>12s} {'tiles':>6s} "
        f"{'gross%':>8s} {'land_ha':>12s} {'land%':>8s} {'thlb_gdb':>9s} "
        f"{'year':>5s} {'layer_thlb_ha':>14s} {'layer_aflb_ha':>14s}"
    )
    print(header)
    for row in rows:
        print(
            f"{row['tsa']:>4s} {row['name'][:32]:32s} {row['boundary_ha_3005']:12,.0f} "
            f"{row['tiles_intersecting']:6d} {row['coverage_pct']:8.2f} "
            f"{row['land_ha_3005']:12,.0f} {row['land_coverage_pct']:8.2f} "
            f"{str(row['has_thlb_gdb']):>9s} {str(row['thlb_report_year'] or '-'):>5s} "
            f"{(row['thlb_ha_layer'] or float('nan')):14,.0f} "
            f"{(row['aflb_ha_layer'] or float('nan')):14,.0f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
