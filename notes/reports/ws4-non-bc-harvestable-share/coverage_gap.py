#!/usr/bin/env python3
"""Why does the tile model not cover the whole of one unit?

Diagnostic only - it never produces a reported denominator.  For one unit it
reports, in EPSG:6931:

  * the part of the unit polygon that lies outside every committed subcell
    polygon of the built tiles of its province;
  * whether that part lies inside the province polygon the tile builder clips
    subcells to (so the cause is the province clip, not a missing tile);
  * whether any RSYC subcell rectangle covers it at all;
  * the SCANFI landcover composition of the uncovered part, sampled with the
    proven nearest-cell logic in the raster's own WKT, so the size of the
    coverage gap can be judged in forest terms and not only in area.

Read-only.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import shapely

sys.path.insert(0, "/tmp/opencode/tsa6_bias")
sys.path.insert(0, "/tmp/opencode/national_envelope")
import measure as proven
import measure_national as national
import measure_unit as units

OUT_DIR = Path("/tmp/opencode/nonbc_landbase")


def uncovered_part(unit_3978: Any, province_code: str) -> tuple[Any, list[str]]:
    """The unit minus the union of the committed subcell polygons of its province."""
    covered: list[Any] = []
    slugs: list[str] = []
    for slug in national.built_slugs():
        _tile_id, province, _subcell = slug.split("-")
        if province != province_code:
            continue
        slugs.append(slug)
        covered.append(national.subcell_polygon_3978(slug))
    union = shapely.unary_union(covered)
    missing = shapely.difference(unit_3978, union)
    return missing, slugs


def landcover_composition(geometry_3978: Any, static: dict[str, Any]) -> dict[str, Any]:
    """SCANFI landcover class shares inside a geometry, sampled per pixel centre.

    Uses the proven pixel-centre logic (centre grid + burn with
    all_touched=False) on a window computed for the geometry, in the raster's
    own WKT.  This is a diagnostic of the coverage gap, not the envelope.
    """
    geometry_tile_crs = proven.reproject(
        geometry_3978, national.GEOMETRY_CRS, static["tile_crs_wkt"]
    )
    with rasterio.open(national.SCANFI_LANDCOVER) as dataset:
        window = national.builder_window(geometry_tile_crs, dataset)
        transform = dataset.window_transform(window)
        tile = proven.TileWindow(
            slug="diagnostic",
            window=window,
            transform=transform,
            crs=dataset.crs,
            summary={},
        )
        landcover = dataset.read(1, window=window)
    inside = proven.centre_in_polygon_mask(geometry_tile_crs, tile)
    values, counts = np.unique(landcover[inside], return_counts=True)
    total = int(counts.sum())
    composition = {
        str(int(value)): int(count) for value, count in zip(values, counts, strict=True)
    }
    treed = sum(
        count for value, count in composition.items() if int(value) in national.TREED_LANDCOVER
    )
    return {
        "pixels": total,
        "treed_pixels": int(treed),
        "treed_share": treed / total if total else 0.0,
        "composition": composition,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", required=True)
    args = parser.parse_args()

    spec = units.UNITS[args.unit]
    static = national.load_static()
    unit_3978, facts = units.load_unit_polygon(spec)
    missing, slugs = uncovered_part(unit_3978, spec.province_code)
    missing_equal_area = proven.reproject(
        missing, national.GEOMETRY_CRS, national.EQUAL_AREA_CRS
    )
    province = static["provinces"][spec.province_code]
    inside_province = shapely.intersection(missing, province)
    outside_province = shapely.difference(missing, province)

    min_x, min_y, max_x, max_y = missing.bounds
    to_4326 = proven.make_transformer(national.GEOMETRY_CRS, "EPSG:4326")
    lon, lat = to_4326.transform(
        np.array([min_x, max_x, max_x, min_x]), np.array([min_y, min_y, max_y, max_y])
    )
    centroid = missing.centroid
    centroid_lon, centroid_lat = to_4326.transform(centroid.x, centroid.y)

    report = {
        "unit": spec.key,
        "unit_area_ha_equal_area": facts["unit_area_ha_equal_area"],
        "tiles_of_province": len(slugs),
        "uncovered_ha_equal_area": float(missing_equal_area.area / 10_000.0),
        "uncovered_share_of_unit": float(
            missing_equal_area.area / 10_000.0 / facts["unit_area_ha_equal_area"]
        ),
        "uncovered_inside_province_polygon_ha": float(
            proven.reproject(
                inside_province, national.GEOMETRY_CRS, national.EQUAL_AREA_CRS
            ).area
            / 10_000.0
        ),
        "uncovered_outside_province_polygon_ha": float(
            proven.reproject(
                outside_province, national.GEOMETRY_CRS, national.EQUAL_AREA_CRS
            ).area
            / 10_000.0
        ),
        "uncovered_bbox_lonlat": [
            float(lon.min()),
            float(lat.min()),
            float(lon.max()),
            float(lat.max()),
        ],
        "uncovered_centroid_lonlat": [float(centroid_lon), float(centroid_lat)],
        "uncovered_geometry_type": missing.geom_type,
        "uncovered_part_count": int(
            len(missing.geoms) if hasattr(missing, "geoms") else 1
        ),
    }
    if not missing.is_empty:
        report["landcover_of_uncovered"] = landcover_composition(missing, static)
        report["landcover_of_uncovered_note"] = (
            "Diagnostic only: SCANFI landcover sampled at pixel centres inside the "
            "uncovered part, in the raster's own WKT.  No exclusions applied; this "
            "is not the envelope."
        )

    path = OUT_DIR / f"coverage_gap_{spec.key}.json"
    path.write_text(json.dumps(report, indent=1, sort_keys=True))
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
