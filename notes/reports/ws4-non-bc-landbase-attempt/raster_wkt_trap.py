#!/usr/bin/env python3
"""Show that `rectangle_bounds_epsg3978` is EPSG:3978, not the raster's own WKT.

Each committed tile summary carries two different coordinate references:

    geometry.rectangle_bounds_epsg3978   the tile rectangle, in the tile model's
                                         GEOMETRY CRS (EPSG:3978)
    geometry.raster_crs                  the raster's OWN WKT
                                         (NAD_1983_Canada_Lambert, latitude_of_origin = 0)

A boundary polygon projected into the raster WKT and then tested against those
same rectangle numbers does not intersect a single tile; projected into EPSG:3978
it does. `raster_crs` is for raster window sampling only, never for geometry.

Geometry only: no raster is read, and nothing is written outside this script's
own stdout.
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
ON_SHP = next((REPO / "data/raw/ontario_forest_management_units/shp").rglob("*.shp"))
MB_JSON = (
    REPO
    / "data/raw/manitoba_forest_management_boundaries/manitoba_fmu_v6_features.json"
)

GEOMETRY_CRS = CRS.from_epsg(3978)
PICKED_UNITS = {
    "ON": {"644", "490"},  # Kenora, Whiskey Jack
    "MB": {67, 801},
}


def tile_rectangles(province: str) -> tuple[dict[str, box], CRS]:
    """Return (slug -> rectangle in EPSG:3978, the shared raster CRS) for a province."""
    rectangles: dict[str, box] = {}
    raster_crses: set[CRS] = set()
    for summary in sorted(TILED.glob("*/inventory_summary.json")):
        slug = summary.parent.name
        if f"-{province}-" not in slug:
            continue
        geometry = json.loads(summary.read_text()).get("geometry") or {}
        bounds = geometry.get("rectangle_bounds_epsg3978")
        raster_wkt = geometry.get("raster_crs")
        if bounds is None or raster_wkt is None:
            continue
        rectangles[slug] = box(*bounds)
        raster_crses.add(CRS.from_wkt(raster_wkt))

    if not rectangles:
        raise SystemExit(f"no {province} tile carries rectangle_bounds_epsg3978")
    if len(raster_crses) != 1:
        raise SystemExit(f"{province} tiles declare {len(raster_crses)} raster CRSs, expected 1")
    return rectangles, raster_crses.pop()


def tiles_hit(geom, source_crs: CRS, rectangles: dict[str, box], target_crs: CRS) -> list[str]:
    """Slugs whose rectangle the geometry touches once projected into target_crs."""
    projected = transform(
        Transformer.from_crs(source_crs, target_crs, always_xy=True).transform, geom
    )
    return sorted(slug for slug, rectangle in rectangles.items() if projected.intersects(rectangle))


def picked_units() -> list[tuple[str, str, str, object, CRS]]:
    """(province, unit code, unit name, geometry, source CRS) for the picked units."""
    picks = []

    on_frame = pyogrio.read_dataframe(ON_SHP)
    on_crs = CRS.from_user_input(on_frame.crs)
    for _, row in on_frame.iterrows():
        if str(row["FMU_CODE"]) in PICKED_UNITS["ON"]:
            picks.append(("ON", str(row["FMU_CODE"]), str(row["FMU_NAME"]), row.geometry, on_crs))

    mb_payload = json.loads(MB_JSON.read_text())
    mb_crs = CRS.from_epsg(mb_payload["spatialReference"]["latestWkid"])
    for feature in mb_payload["features"]:
        attributes = feature["attributes"]
        if attributes["MU"] in PICKED_UNITS["MB"]:
            geometry = shape({"type": "Polygon", "coordinates": feature["geometry"]["rings"]})
            picks.append(("MB", str(attributes["MU"]), str(attributes["SEC_NAME"]), geometry, mb_crs))

    return picks


def main() -> int:
    for province in ("ON", "MB"):
        rectangles, raster_crs = tile_rectangles(province)
        print(f"\n{province}: {len(rectangles)} tiles carry rectangle_bounds_epsg3978")
        print(f"  raster_crs (all tiles identical): {raster_crs.name}")
        print(f"  raster_crs latitude_of_origin   : {raster_crs.to_dict().get('lat_0')}")

        for unit_province, code, name, geometry, source_crs in picked_units():
            if unit_province != province:
                continue
            in_geometry_crs = tiles_hit(geometry, source_crs, rectangles, GEOMETRY_CRS)
            in_raster_crs = tiles_hit(geometry, source_crs, rectangles, raster_crs)
            print(f"\n  unit {code} ({name})")
            print(f"    projected to EPSG:3978 -> {len(in_geometry_crs):3d} tiles intersect")
            print(f"    projected to raster WKT -> {len(in_raster_crs):3d} tiles intersect")
            print(f"    EPSG:3978 hits: {in_geometry_crs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
