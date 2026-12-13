#!/usr/bin/env python3
"""Rasterise CPCAD protected and conserved areas onto the tile's 30 m pixel grid.

The land base for this build is SCANFI treed area outside CPCAD. That is a
SCREENING PROXY and nothing more: it is NOT a legal harvest landbase, it is NOT
a timber harvesting landbase, and the string THLB is never used as a label for
it anywhere in this build. Treed area outside CPCAD overstates harvestable land
because it still contains private land, non-tenured land and land that is
operationally unreachable.

Inputs
------
* ``SCANFI_att_nfiLandcover_2025_v2_20260119.tif`` band 1 — treed classes 5/6/7.
  The treed pixels are already the tile's fragments; the proved reconstruction
  in ``reconstruct_pixels.py`` supplies their ``pixel_row``/``pixel_col``.
* ``cpcad_rest_current.gpkg`` layer ``cpcad`` (EPSG:4326), read with a bbox
  filter, reprojected to the SCANFI raster CRS and burned onto the same window
  transform with ``rasterio.features.rasterize`` at ``all_touched=False`` so the
  rule is "30 m pixel centre inside a CPCAD polygon" — the same pixel-centre
  rule the tile's own inside-mask was built with.

The burned mask is then checked against an independent shapely point-in-polygon
test on the pixel centres. If the two disagree on more than ``MAX_DISAGREEMENT``
of the sampled pixels the script exits non-zero and writes nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import transform_bounds
from shapely.geometry import box
from shapely.validation import make_valid

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
DATA_ROOT = REPO_ROOT / "data"
SCRATCH = Path("/tmp/opencode/scanfi-tile-cpcad")

CPCAD_GPKG = DATA_ROOT / "raw/cpcad/cpcad_rest_current.gpkg"
CPCAD_LAYER = "cpcad"
LANDCOVER_RASTER = (
    DATA_ROOT / "raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif"
)
LANDCOVER_BAND = 1
TREED_CLASSES = (5, 6, 7)

PIXEL_SIZE_M = 30.0
PIXEL_AREA_HA = 0.09
CHECK_SAMPLE = 50_000
MAX_DISAGREEMENT = 0.005
BBOX_MARGIN_DEG = 0.05


class MaskError(RuntimeError):
    """Raised when the CPCAD mask cannot be built or does not verify."""


def main() -> int:
    report = json.loads((SCRATCH / "reconstruct_report.json").read_text())
    pixels = pd.read_parquet(SCRATCH / "pixel_geometry.parquet")
    if len(pixels) == 0:
        raise MaskError("pixel_geometry.parquet is empty")

    width = int(report["window"]["width"])
    height = int(report["window"]["height"])
    transform = Affine(*report["window_transform"])
    if abs(transform.a - PIXEL_SIZE_M) > 1e-9 or abs(transform.e + PIXEL_SIZE_M) > 1e-9:
        raise MaskError(f"window transform is not a 30 m north-up grid: {transform!r}")

    with rasterio.open(LANDCOVER_RASTER) as dataset:
        raster_crs = dataset.crs
        if raster_crs is None:
            raise MaskError(f"{LANDCOVER_RASTER}: missing CRS")
        band_count = dataset.count

    # Window footprint in the raster CRS, then in the CPCAD layer's own CRS.
    min_x = transform.c
    max_y = transform.f
    max_x = min_x + width * transform.a
    min_y = max_y + height * transform.e
    west, south, east, north = transform_bounds(
        raster_crs,
        "EPSG:4326",
        min_x,
        min_y,
        max_x,
        max_y,
        densify_pts=21,
    )
    bbox_4326 = (
        west - BBOX_MARGIN_DEG,
        south - BBOX_MARGIN_DEG,
        east + BBOX_MARGIN_DEG,
        north + BBOX_MARGIN_DEG,
    )

    info = pyogrio.read_info(CPCAD_GPKG, layer=CPCAD_LAYER)
    layer_crs = str(info["crs"])
    layer_features = int(info["features"])

    cpcad = pyogrio.read_dataframe(CPCAD_GPKG, layer=CPCAD_LAYER, bbox=bbox_4326)
    if cpcad.crs is None:
        raise MaskError("CPCAD layer has no CRS")
    if len(cpcad) == 0:
        raise MaskError(
            f"no CPCAD feature intersects the tile window bbox {bbox_4326}; "
            "the land base would be degenerate"
        )
    cpcad = cpcad.to_crs(raster_crs)
    cpcad["geometry"] = shapely.make_valid(cpcad["geometry"].to_numpy())
    window_box = box(min_x, min_y, max_x, max_y)
    cpcad["geometry"] = shapely.intersection(cpcad["geometry"].to_numpy(), window_box)
    cpcad = cpcad[~shapely.is_empty(cpcad["geometry"].to_numpy())]
    if len(cpcad) == 0:
        raise MaskError("every CPCAD feature clipped to nothing inside the window")

    union = make_valid(shapely.unary_union(cpcad["geometry"].to_numpy()))
    burned = rasterize(
        [(geometry, 1) for geometry in cpcad["geometry"].to_numpy()],
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype="uint8",
        all_touched=False,
    )
    if burned.shape != (height, width):
        raise MaskError(f"burned mask shape {burned.shape} != window {(height, width)}")

    rows = pixels["pixel_row"].to_numpy(np.int64)
    cols = pixels["pixel_col"].to_numpy(np.int64)
    if rows.min() < 0 or rows.max() >= height or cols.min() < 0 or cols.max() >= width:
        raise MaskError("pixel geometry falls outside the reconstructed window")
    inside_cpcad = burned[rows, cols].astype(bool)

    # Independent check: shapely point-in-polygon on the pixel centres.
    sample_index = np.linspace(0, len(pixels) - 1, CHECK_SAMPLE, dtype=np.int64)
    sample_x = pixels["x_raster"].to_numpy(np.float64)[sample_index]
    sample_y = pixels["y_raster"].to_numpy(np.float64)[sample_index]
    point_inside = shapely.contains_xy(union, sample_x, sample_y)
    raster_inside = inside_cpcad[sample_index]
    disagree = int(np.sum(point_inside != raster_inside))
    disagreement_rate = disagree / len(sample_index)
    if disagreement_rate > MAX_DISAGREEMENT:
        raise MaskError(
            f"rasterized CPCAD mask disagrees with point-in-polygon on "
            f"{disagree}/{len(sample_index)} sampled pixels "
            f"({disagreement_rate:.6%} > {MAX_DISAGREEMENT:.6%})"
        )

    out = pd.DataFrame(
        {
            "fragment_id": pixels["fragment_id"].to_numpy(np.int64),
            "inside_cpcad": inside_cpcad,
        }
    )
    out.to_parquet(SCRATCH / "cpcad_mask.parquet", index=False)

    forest_pixels = int(len(pixels))
    inside_pixels = int(inside_cpcad.sum())
    outside_pixels = forest_pixels - inside_pixels
    window_inside = int(burned.sum())

    mask_report = {
        "node_id": report["node_id"],
        "tile_dir": report["tile_dir"],
        "land_base_definition": (
            "SCANFI treed area (land-cover classes 5/6/7) outside CPCAD protected "
            "and conserved areas, decided per 30 m pixel"
        ),
        "is_screening_proxy": True,
        "is_legal_harvest_landbase": False,
        "overstates_harvestable_land": (
            "yes: private land, non-tenured land and operationally unreachable "
            "land are all still inside the managed side"
        ),
        "rasters_read": [
            {
                "path": str(LANDCOVER_RASTER.relative_to(REPO_ROOT)),
                "band": LANDCOVER_BAND,
                "bands_in_file": band_count,
                "crs": str(raster_crs),
                "used_for": "treed classes 5/6/7 (already the tile's fragments)",
            }
        ],
        "cpcad": {
            "path": str(CPCAD_GPKG.relative_to(REPO_ROOT)),
            "layer": CPCAD_LAYER,
            "layer_crs": layer_crs,
            "layer_features_total": layer_features,
            "bbox_filter_crs": "EPSG:4326",
            "bbox_filter": [float(v) for v in bbox_4326],
            "features_returned": int(len(cpcad)),
            "reprojected_to": str(raster_crs),
            "clipped_to": "the reconstructed raster window footprint",
        },
        "rasterisation": {
            "function": "rasterio.features.rasterize",
            "out_shape": [height, width],
            "transform": [float(v) for v in tuple(transform)[:6]],
            "fill": 0,
            "dtype": "uint8",
            "all_touched": False,
            "rule": "a 30 m pixel is inside CPCAD when its centre falls in a polygon",
        },
        "pixel_counts": {
            "window_pixels": int(width * height),
            "window_pixels_inside_cpcad": window_inside,
            "treed_pixels": forest_pixels,
            "treed_pixels_inside_cpcad": inside_pixels,
            "treed_pixels_outside_cpcad": outside_pixels,
            "treed_ha_inside_cpcad": round(inside_pixels * PIXEL_AREA_HA, 6),
            "treed_ha_outside_cpcad": round(outside_pixels * PIXEL_AREA_HA, 6),
            "outside_share_of_treed": round(outside_pixels / forest_pixels, 12),
        },
        "verification": {
            "method": "shapely.contains_xy on the union of the clipped CPCAD polygons",
            "sampled_treed_pixels": int(len(sample_index)),
            "disagreements": disagree,
            "disagreement_rate": disagreement_rate,
            "max_allowed_disagreement_rate": MAX_DISAGREEMENT,
        },
        "cpcad_features_in_window": [
            {
                "name_e": str(row.get("NAME_E")),
                "type_e": str(row.get("TYPE_E")),
                "iucn_cat": None if pd.isna(row.get("IUCN_CAT")) else str(row.get("IUCN_CAT")),
                "status": str(row.get("STATUS")),
                "owner_e": None if pd.isna(row.get("OWNER_E")) else str(row.get("OWNER_E")),
                "o_area_ha": None if pd.isna(row.get("O_AREA_HA")) else float(row["O_AREA_HA"]),
                "clipped_area_ha": round(float(row["geometry"].area) / 10_000.0, 6),
            }
            for _, row in cpcad.sort_values("NAME_E").iterrows()
        ],
    }
    (SCRATCH / "cpcad_mask_report.json").write_text(
        json.dumps(mask_report, indent=2), encoding="utf-8"
    )
    print(json.dumps(mask_report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MaskError as error:
        print(f"CPCAD MASK FAILED: {error}", file=sys.stderr)
        sys.exit(1)
