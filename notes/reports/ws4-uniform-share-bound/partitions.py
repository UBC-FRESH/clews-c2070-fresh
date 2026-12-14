#!/usr/bin/env python3
"""Which national partitions split the 14 Kootenay Lake tiles, and are they national?

Vector only: no raster is read.  The committed subcell polygons are rebuilt
from RSYC_tiles.gpkg and the BC province polygon, exactly as the tile builder
and the TSA measurement build them -- never from the tile windows, which
overlap their neighbours by one pixel row/column.

Areas are computed in EPSG:3005 (BC Albers, equal-area), the same equal-area
CRS the TSA measurement uses.

Read-only.  Writes only /tmp/opencode/tsa13_share_bound/partitions.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import shapely
from shapely.geometry import box
from shapely.validation import make_valid

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
RSYC_TILES = REPO / "data/raw/national/rsyc/RSYC_tiles.gpkg"
RSYC_ECOSTRAT = REPO / "data/raw/national/rsyc/RSYC_ecostrat.gpkg"
PROVINCE_GEOJSON = (
    REPO / "data/raw/boundaries/canada_adm1_geoboundaries_simplified.geojson"
)
PROVINCE_NAME = "British Columbia"
TILED_ROOT = REPO / "data/derived/ws4/tiled-30m"
OUT_DIR = Path("/tmp/opencode/tsa13_share_bound")

EQUAL_AREA_CRS = "EPSG:3005"
GRID_SIZE = 3

TILE_SLUGS = (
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


class PartitionError(RuntimeError):
    """Raised when a partition layer is not what the catalogue says it is."""


def province_geometry_3978() -> shapely.Geometry:
    """Return the BC ADM1 polygon in EPSG:3978, as the tile builder uses it."""
    provinces = gpd.read_file(PROVINCE_GEOJSON).to_crs(3978)
    matches = provinces[provinces["shapeName"].astype(str) == PROVINCE_NAME]
    if len(matches) != 1:
        raise PartitionError(
            f"{PROVINCE_GEOJSON}: expected one {PROVINCE_NAME} row, got {len(matches)}"
        )
    return make_valid(matches.iloc[0].geometry)


def subcell_polygons_3978() -> dict[str, shapely.Geometry]:
    """Return the committed subcell polygon of each of the 14 slugs, EPSG:3978."""
    tiles = gpd.read_file(RSYC_TILES, layer="RSYC_tiles")
    bounds = {
        str(row.TileID): make_valid(row.geometry).bounds for row in tiles.itertuples()
    }
    province = province_geometry_3978()
    shapely.prepare(province)
    polygons: dict[str, shapely.Geometry] = {}
    for slug in TILE_SLUGS:
        tile_id, _province, subcell = slug.split("-")
        if tile_id not in bounds:
            raise PartitionError(f"{RSYC_TILES}: no tile {tile_id!r} for {slug}")
        row, col = int(subcell[1]), int(subcell[2])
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
            raise PartitionError(f"{slug}: subcell has no province intersection")
        polygons[slug] = clipped
    return polygons


def layer_partition(
    layer: str, name_column: str, subcells_3005: dict[str, shapely.Geometry]
) -> dict:
    """Return, per tile, the share of its area in each feature of one layer."""
    frame = gpd.read_file(RSYC_ECOSTRAT, layer=layer)
    if frame.crs is None or frame.crs.to_epsg() != 3978:
        raise PartitionError(f"{RSYC_ECOSTRAT}:{layer} expected EPSG:3978")
    frame = frame.to_crs(EQUAL_AREA_CRS)
    frame["geometry"] = frame.geometry.map(make_valid)

    per_tile: dict[str, list[dict]] = {}
    for slug, subcell in subcells_3005.items():
        hits = frame.sindex.query(subcell, predicate="intersects")
        pieces: list[dict] = []
        for index in sorted(hits):
            piece = shapely.intersection(frame.geometry.iloc[index], subcell)
            if piece.is_empty:
                continue
            area_ha = piece.area / 10_000.0
            if area_ha <= 0.0:
                continue
            pieces.append(
                {
                    "name": str(frame[name_column].iloc[index]),
                    "area_ha": area_ha,
                    "share_of_tile": area_ha / (subcell.area / 10_000.0),
                }
            )
        pieces.sort(key=lambda item: -item["area_ha"])
        per_tile[slug] = pieces
    return {
        "layer": layer,
        "name_column": name_column,
        "feature_count_national": int(len(frame)),
        "per_tile": per_tile,
    }


def main() -> int:
    subcells_3978 = subcell_polygons_3978()
    subcells_3005 = {
        slug: gpd.GeoSeries([geom], crs="EPSG:3978").to_crs(EQUAL_AREA_CRS).iloc[0]
        for slug, geom in subcells_3978.items()
    }

    payload = {
        "layers": {
            "ecoprovinces": layer_partition(
                "ecoprovinces", "ecoprovince", subcells_3005
            ),
            "ecoregions": layer_partition("ecoregions", "ecoregion", subcells_3005),
            "ecodistricts": layer_partition("ecodistricts", "ecodistrict", subcells_3005),
        },
        "subcell_area_ha_3005": {
            slug: geom.area / 10_000.0 for slug, geom in subcells_3005.items()
        },
        "built_corpus": {
            "tile_directories": len(list(TILED_ROOT.iterdir())),
            "distinct_tile_ids": len({p.name.split("-")[0] for p in TILED_ROOT.iterdir()}),
            "bc_tile_directories": len(
                [p for p in TILED_ROOT.iterdir() if "-BC-" in p.name]
            ),
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "partitions.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PartitionError as error:
        print(f"PARTITION FAILED: {error}", file=sys.stderr)
        sys.exit(1)
