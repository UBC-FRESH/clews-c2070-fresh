#!/usr/bin/env python3
"""Confirm the acquired boundary polygons land on the measured national footprint.

Geometry only: no raster is read.  Each tile rectangle is taken from the
committed tile summary, and each unit polygon is transformed from its own CRS
into the tile raster's OWN WKT (NAD83 Canada Lambert, latitude_of_origin = 0 --
NOT EPSG:3978).  The point is to show that the boundary layers are usable for
the spatial side of a share even though they carry no land base.
"""

import json
import sys
from pathlib import Path

import pyogrio
from pyproj import CRS, Transformer
from shapely.geometry import box, shape
from shapely.ops import transform

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
TILED = REPO / "data/derived/ws4/tiled-30m"
RESULTS = Path("/tmp/opencode/national_envelope/results")
ON_SHP = next(
    (REPO / "data/raw/ontario_forest_management_units/shp").rglob("*.shp")
)
MB_JSON = (
    REPO
    / "data/raw/manitoba_forest_management_boundaries/manitoba_fmu_v6_features.json"
)


def tile_index() -> dict[str, tuple]:
    """slug -> (geometry CRS, rectangle shapely geometry in that CRS).

    `rectangle_bounds_epsg3978` is the committed tile rectangle in the tile
    model's GEOMETRY CRS (EPSG:3978), which is not the tile raster's own WKT.
    Geometry only -- never used for area.
    """
    index = {}
    for summary in sorted(TILED.glob("*/inventory_summary.json")):
        geometry = json.loads(summary.read_text()).get("geometry") or {}
        bounds = geometry.get("rectangle_bounds_epsg3978")
        if bounds is None:
            continue
        index[summary.parent.name] = (CRS.from_epsg(3978), box(*bounds))
    return index


def tiles_for_unit(geom, source_crs: CRS, index: dict[str, tuple], slugs: list[str]) -> list[str]:
    hits = []
    for slug in slugs:
        geometry_crs, rectangle = index[slug]
        projected = transform(
            Transformer.from_crs(source_crs, geometry_crs, always_xy=True).transform, geom
        )
        if projected.intersects(rectangle):
            hits.append(slug)
    return hits


def main() -> int:
    index = tile_index()
    measured = {path.stem for path in RESULTS.glob("*.json")}
    print(f"tiles with committed geometry : {len(index)}")
    print(f"tiles with measured envelope  : {len(measured)}")

    on_frame = pyogrio.read_dataframe(ON_SHP)
    on_crs = CRS.from_user_input(on_frame.crs)
    on_slugs = [slug for slug in index if "-ON-" in slug]
    print(f"\nOntario tiles in index        : {len(on_slugs)}")

    mb_payload = json.loads(MB_JSON.read_text())
    mb_crs = CRS.from_epsg(mb_payload["spatialReference"]["latestWkid"])
    mb_slugs = [slug for slug in index if "-MB-" in slug]
    print(f"Manitoba tiles in index       : {len(mb_slugs)}")

    picks = []
    for _, row in on_frame.iterrows():
        if str(row["FMU_CODE"]) in {"644", "490"}:
            picks.append(("ON", str(row["FMU_CODE"]), row["FMU_NAME"], row.geometry, on_crs, on_slugs))
    for feature in mb_payload["features"]:
        attrs = feature["attributes"]
        if attrs["MU"] in {67, 801}:
            geom = shape({"type": "Polygon", "coordinates": feature["geometry"]["rings"]})
            picks.append(("MB", str(attrs["MU"]), attrs["SEC_NAME"], geom, mb_crs, mb_slugs))

    for province, code, name, geom, source_crs, slugs in picks:
        hits = tiles_for_unit(geom, source_crs, index, slugs)
        measured_hits = sorted(set(hits) & measured)
        print(
            f"\n{province} unit {code} ({name}): "
            f"{len(hits)} tiles intersect, {len(measured_hits)} of them measured"
        )
        print(f"    {measured_hits}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
