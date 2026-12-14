#!/usr/bin/env python3
"""Envelope inside an arbitrary geometry, measured with the proven primitives.

Two uses, both diagnostics that never replace the tile-model denominator:

  gap    the part of a unit that lies outside every committed subcell polygon,
         measured part by part so the coverage gap is quantified in envelope
         hectares rather than argued about;
  whole  the whole unit polygon in one window, as an independent cross-check
         of the sum over tiles for units the tile model covers completely.

The pixel-centre grid, the per-pixel four-corner shoelace area, the CPCAD burn,
the MF nearest-cell sampler and the CRS handling are all called from
/tmp/opencode/tsa6_bias/measure.py and
/tmp/opencode/national_envelope/measure_national.py.  The only thing this adds
is a window computed for the geometry instead of read from a committed tile
summary, and no subcell mask - by construction the geometry given here is
outside every subcell polygon (gap) or is the whole unit (whole).

Read-only.  Writes only under /tmp/opencode.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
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


def measure_geometry_envelope(geometry_3978: Any, static: dict[str, Any]) -> dict[str, Any]:
    """Envelope, treed and excluded area inside one geometry, ha."""
    geometry_tile_crs = proven.reproject(
        geometry_3978, national.GEOMETRY_CRS, static["tile_crs_wkt"]
    )
    if geometry_tile_crs.is_empty:
        return _empty_result()

    with rasterio.open(national.SCANFI_LANDCOVER) as dataset:
        window = national.builder_window(geometry_tile_crs, dataset)
        if window.width <= 0 or window.height <= 0:
            return _empty_result()
        tile = proven.TileWindow(
            slug="geometry",
            window=window,
            transform=dataset.window_transform(window),
            crs=dataset.crs,
            summary={},
        )
        landcover = dataset.read(1, window=window)

    inside = proven.centre_in_polygon_mask(geometry_tile_crs, tile)
    if not np.any(inside):
        return _empty_result()

    area_ha = national.pixel_area_ha(tile, national.EQUAL_AREA_CRS)
    centres_x, centres_y = proven.pixel_centre_grid(tile)
    cpcad_geometry, cpcad_hits = proven.cpcad_union_in_window(static["cpcad"], tile)
    in_cpcad = proven.centre_in_polygon_mask(cpcad_geometry, tile)

    rows, cols = np.nonzero(inside)
    mf_inside, mf_facts = national.mf_class_for_centres(
        tile, centres_x[rows, cols], centres_y[rows, cols]
    )
    mf_class = np.full(inside.shape, national.MF_NO_DATA, dtype=np.uint8)
    mf_class[rows, cols] = mf_inside
    mf_excluded = (mf_class == national.MF_PROTECTED_CLASS) | np.isin(
        mf_class, national.MF_OTHER_EXCLUSION_CLASSES
    )

    treed = np.isin(landcover, national.TREED_LANDCOVER) & inside
    excluded = treed & (in_cpcad | mf_excluded)
    envelope = treed & ~excluded

    class_ha: dict[str, float] = {}
    for value in np.unique(mf_class[inside]):
        code = int(value)
        if code == national.MF_NO_DATA:
            continue
        class_ha[str(code)] = float(area_ha[inside & (mf_class == value)].sum())

    values, counts = np.unique(landcover[inside], return_counts=True)
    return {
        "pixels": int(np.count_nonzero(inside)),
        "geometry_area_ha": float(area_ha[inside].sum()),
        "treed_ha": float(area_ha[treed].sum()),
        "excluded_ha": float(area_ha[excluded].sum()),
        "envelope_ha": float(area_ha[envelope].sum()),
        "cpcad_features_in_window": int(cpcad_hits),
        "mf_class_ha": class_ha,
        "landcover_pixels": {
            str(int(value)): int(count)
            for value, count in zip(values, counts, strict=True)
        },
        "mf_facts": mf_facts,
    }


def _empty_result() -> dict[str, Any]:
    return {
        "pixels": 0,
        "geometry_area_ha": 0.0,
        "treed_ha": 0.0,
        "excluded_ha": 0.0,
        "envelope_ha": 0.0,
        "cpcad_features_in_window": 0,
        "mf_class_ha": {},
        "landcover_pixels": {},
        "mf_facts": {},
    }


def _merge(target: dict[str, Any], part: dict[str, Any]) -> dict[str, Any]:
    for key in ("pixels", "geometry_area_ha", "treed_ha", "excluded_ha", "envelope_ha"):
        target[key] = target.get(key, 0) + part[key]
    for key in ("mf_class_ha", "landcover_pixels"):
        merged = target.setdefault(key, {})
        for code, value in part[key].items():
            merged[code] = merged.get(code, 0) + value
    target["cpcad_features_in_window"] = (
        target.get("cpcad_features_in_window", 0) + part["cpcad_features_in_window"]
    )
    return target


def gap_geometry(unit_3978: Any, province_code: str) -> Any:
    """The unit minus the union of the committed subcell polygons of its province."""
    covered = [
        national.subcell_polygon_3978(slug)
        for slug in national.built_slugs()
        if f"-{province_code}-" in slug
    ]
    return shapely.difference(unit_3978, shapely.unary_union(covered))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", required=True)
    parser.add_argument(
        "--mode", choices=("gap", "whole"), required=True
    )
    args = parser.parse_args()

    started = time.time()
    static = national.load_static()
    spec = units.UNITS[args.unit]
    unit_3978, facts = units.load_unit_polygon(spec)

    if args.mode == "gap":
        geometry = gap_geometry(unit_3978, spec.province_code)
        parts = (
            list(geometry.geoms)
            if hasattr(geometry, "geoms")
            else ([] if geometry.is_empty else [geometry])
        )
        total: dict[str, Any] = {}
        for part in parts:
            _merge(total, measure_geometry_envelope(part, static))
        payload = {
            "unit": spec.key,
            "mode": "gap",
            "parts": len(parts),
            "result": total,
            "unit_area_ha_equal_area": facts["unit_area_ha_equal_area"],
        }
    else:
        payload = {
            "unit": spec.key,
            "mode": "whole",
            "result": measure_geometry_envelope(unit_3978, static),
            "unit_area_ha_equal_area": facts["unit_area_ha_equal_area"],
        }

    payload["wall_seconds"] = round(time.time() - started, 1)
    path = OUT_DIR / f"{args.mode}_{spec.key}.json"
    path.write_text(json.dumps(payload, indent=1, sort_keys=True))
    print(json.dumps(payload, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
