#!/usr/bin/env python3
"""Sample the Map of Forest Management in Canada (2020) class onto the tile's 30 m pixels.

The layer is a single-band ``uint8`` raster at 250 m in ``ESRI:102001`` (NAD83 / Albers
Conic Equal Area). It is sampled by NEAREST CELL: the pixel centre is transformed into the
MF CRS, the inverse MF transform is floored, and that cell's class is stamped onto the
30 m pixel. No interpolation, no resampling, no up-rasterising of MF to 30 m — one MF cell
stamps ~69.4 SCANFI pixels, which is the honest representation of a 250 m classification.

Two traps this script refuses to walk into:

* **The CRS trap.** The tile's raster CRS is NAD83 Canada Lambert with
  ``latitude_of_origin = 0`` — it is NOT EPSG:3978 (``lat_0 = 49``). The transform is built
  from the tile window's own CRS WKT straight to ``ESRI:102001``. A naive
  ``to_crs("EPSG:3978")`` on SCANFI pixel coordinates lands thousands of kilometres south;
  this script measures that miss and fails if the correct path does not land inside the
  MF grid.
* **The background trap.** Value 0 is background, is NOT nodata and is NOT an exclusion.
  The GeoTIFF declares no nodata at all. The band is read as shipped and 0 is reported as
  a class like any other.

The shipped ``.vat.dbf`` is stale by 0.2-2%; the raster band is read, never the vat.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import CRS, Transformer
from rasterio.transform import Affine
from rasterio.warp import transform as gdal_transform
from rasterio.windows import Window

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
DATA_ROOT = REPO_ROOT / "data"
SCRATCH = Path("/tmp/opencode/scanfi-tile-mf")

MF_RASTER = (
    DATA_ROOT / "interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif"
)
LANDCOVER_RASTER = (
    DATA_ROOT / "raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif"
)

PIXEL_SIZE_M = 30.0
PIXEL_AREA_HA = 0.09
MF_BAND = 1
MF_EXPECTED_RES_M = 250.0
MF_EXPECTED_DTYPE = "uint8"
NAIVE_EPSG = "EPSG:3978"

#: The legend shipped with the raster (``forest_management_canada_2020_legend.xlsx``).
MF_CLASS_NAMES = {
    0: "background / unclassified (not in the legend; NOT nodata, NOT an exclusion)",
    11: "Long-Term Tenure",
    12: "Short-Term Tenure",
    13: "Other (no current Crown timber dispositions)",
    20: "Protected Areas",
    31: "Federal Reserves",
    32: "Indian Reserves",
    33: "Restricted Areas",
    40: "Treaty and Settlement Lands",
    50: "Private Forests",
    100: "Water",
}

#: The exclusion set applied on top of CPCAD by ``build_fragments_and_recipe.py``.
MF_EXCLUSION_CLASSES = (20, 31, 32, 33, 40, 50)


class MfMaskError(RuntimeError):
    """Raised when the MF sampling cannot be built or does not verify."""


def load_window() -> tuple[Affine, int, int, CRS]:
    """Return the reconstructed window transform, size and CRS."""
    report = json.loads((SCRATCH / "reconstruct_report.json").read_text())
    transform = Affine(*report["window_transform"])
    width = int(report["window"]["width"])
    height = int(report["window"]["height"])
    if abs(transform.a - PIXEL_SIZE_M) > 1e-9 or abs(transform.e + PIXEL_SIZE_M) > 1e-9:
        raise MfMaskError(f"window transform is not a 30 m north-up grid: {transform!r}")
    with rasterio.open(LANDCOVER_RASTER) as dataset:
        if dataset.crs is None:
            raise MfMaskError(f"{LANDCOVER_RASTER}: missing CRS")
        raster_crs = CRS.from_wkt(dataset.crs.to_wkt())
    if raster_crs != CRS.from_wkt(report["raster_crs"]):
        raise MfMaskError("the land-cover CRS differs from the reconstructed window CRS")
    if raster_crs.to_epsg() == 3978:
        raise MfMaskError(
            "the tile CRS resolved to EPSG:3978; the CRS-trap guard expects the "
            "latitude_of_origin = 0 Canada Lambert definition"
        )
    return transform, width, height, raster_crs


def pixel_centres(
    pixels: pd.DataFrame, transform: Affine, width: int, height: int
) -> tuple[np.ndarray, np.ndarray]:
    """Return the raster-CRS centre of every fragment pixel."""
    rows = pixels["pixel_row"].to_numpy(np.int64)
    cols = pixels["pixel_col"].to_numpy(np.int64)
    if rows.min() < 0 or rows.max() >= height or cols.min() < 0 or cols.max() >= width:
        raise MfMaskError("pixel geometry falls outside the reconstructed window")
    x = transform.c + (cols + 0.5) * transform.a
    y = transform.f + (rows + 0.5) * transform.e
    if not np.allclose(x, pixels["x_raster"].to_numpy(np.float64), atol=1e-6):
        raise MfMaskError("recomputed pixel x disagrees with pixel_geometry.parquet")
    if not np.allclose(y, pixels["y_raster"].to_numpy(np.float64), atol=1e-6):
        raise MfMaskError("recomputed pixel y disagrees with pixel_geometry.parquet")
    return x, y


def naive_epsg3978_miss_m(
    x: np.ndarray, y: np.ndarray, source_crs: CRS, mf_crs: CRS
) -> float:
    """Return how far the naive EPSG:3978 reading lands from the correct position."""
    correct = Transformer.from_crs(source_crs, mf_crs, always_xy=True)
    naive = Transformer.from_crs(CRS.from_user_input(NAIVE_EPSG), mf_crs, always_xy=True)
    index = np.array([len(x) // 2])
    cx, cy = correct.transform(x[index], y[index])
    nx, ny = naive.transform(x[index], y[index])
    return float(np.hypot(nx[0] - cx[0], ny[0] - cy[0]))


def sample_mf_classes(
    x: np.ndarray, y: np.ndarray, source_crs: CRS
) -> tuple[np.ndarray, dict[str, object], CRS]:
    """Return the MF class per pixel, the sampling diagnostics and the MF CRS."""
    with rasterio.open(MF_RASTER) as dataset:
        if dataset.count != 1:
            raise MfMaskError(f"{MF_RASTER}: expected 1 band, found {dataset.count}")
        if dataset.dtypes[0] != MF_EXPECTED_DTYPE:
            raise MfMaskError(f"{MF_RASTER}: expected uint8, found {dataset.dtypes[0]}")
        if dataset.nodata is not None:
            raise MfMaskError(
                f"{MF_RASTER}: declares nodata {dataset.nodata!r}; the layer ships none "
                "and 0 is background, not nodata"
            )
        if abs(dataset.res[0] - MF_EXPECTED_RES_M) > 1e-9:
            raise MfMaskError(f"{MF_RASTER}: resolution {dataset.res!r} is not 250 m")
        mf_crs = CRS.from_wkt(dataset.crs.to_wkt())

        to_mf = Transformer.from_crs(source_crs, mf_crs, always_xy=True)
        x_mf, y_mf = to_mf.transform(x, y)

        inverse = ~dataset.transform
        mf_cols_f, mf_rows_f = inverse * (x_mf, y_mf)
        mf_cols = np.floor(mf_cols_f).astype(np.int64)
        mf_rows = np.floor(mf_rows_f).astype(np.int64)

        inside = (
            (mf_rows >= 0)
            & (mf_rows < dataset.height)
            & (mf_cols >= 0)
            & (mf_cols < dataset.width)
        )
        if not inside.all():
            raise MfMaskError(
                f"{int((~inside).sum())} of {inside.size} fragments fall outside the MF grid"
            )

        row_min, row_max = int(mf_rows.min()), int(mf_rows.max())
        col_min, col_max = int(mf_cols.min()), int(mf_cols.max())
        block = dataset.read(
            MF_BAND,
            window=Window(col_min, row_min, col_max - col_min + 1, row_max - row_min + 1),
        )
        sampled = block[mf_rows - row_min, mf_cols - col_min]

        # Independent cross-check of the CRS path: GDAL's own transform, not pyproj.
        gx, gy = gdal_transform(
            rasterio.crs.CRS.from_wkt(source_crs.to_wkt()),
            dataset.crs,
            x.tolist(),
            y.tolist(),
        )
        g_cols_f, g_rows_f = inverse * (np.asarray(gx), np.asarray(gy))
        cell_disagreements = int(
            np.sum(
                (np.floor(g_cols_f).astype(np.int64) != mf_cols)
                | (np.floor(g_rows_f).astype(np.int64) != mf_rows)
            )
        )
        if cell_disagreements:
            raise MfMaskError(
                f"pyproj and GDAL disagree on {cell_disagreements} MF cells; "
                "the nearest-cell rule is not reproducible"
            )

        diagnostics = {
            "mf_raster": str(MF_RASTER.relative_to(REPO_ROOT)),
            "mf_band": MF_BAND,
            "mf_dtype": dataset.dtypes[0],
            "mf_nodata": dataset.nodata,
            "mf_crs": dataset.crs.to_string(),
            "mf_resolution_m": [float(dataset.res[0]), float(dataset.res[1])],
            "mf_shape": [int(dataset.height), int(dataset.width)],
            "source_crs_wkt": source_crs.to_wkt(),
            "source_crs_epsg": source_crs.to_epsg(),
            "transform": (
                "pyproj.Transformer.from_crs(<tile window CRS WKT>, ESRI:102001, "
                "always_xy=True)"
            ),
            "sampling_rule": (
                "nearest cell: floor the inverse MF transform of the 30 m pixel centre; "
                "no interpolation, no resampling, no up-rasterising of MF to 30 m"
            ),
            "mf_row_range": [row_min, row_max],
            "mf_col_range": [col_min, col_max],
            "mf_window_read": [row_max - row_min + 1, col_max - col_min + 1],
            "fragments": int(sampled.size),
            "fragments_inside_mf_grid": int(inside.sum()),
            "all_fragments_inside_mf_grid": bool(inside.all()),
            "distinct_mf_cells_touched": int(
                np.unique(mf_rows * dataset.width + mf_cols).size
            ),
            "crs_crosscheck": {
                "method": "rasterio.warp.transform (GDAL) against pyproj",
                "cell_disagreements": cell_disagreements,
            },
        }

    return sampled.astype(np.uint8), diagnostics, mf_crs


def build_report(
    sampled: np.ndarray, diagnostics: dict[str, object], node_id: str
) -> dict[str, object]:
    """Return the JSON report for the sampled classes."""
    counts = np.bincount(sampled.astype(np.int64), minlength=256)
    unknown = sorted(
        int(value) for value in np.nonzero(counts)[0] if int(value) not in MF_CLASS_NAMES
    )
    if unknown:
        raise MfMaskError(f"the MF band carries classes absent from the legend: {unknown}")
    per_class = [
        {
            "mf_class": int(value),
            "name": MF_CLASS_NAMES[int(value)],
            "pixels": int(counts[value]),
            "area_ha": round(int(counts[value]) * PIXEL_AREA_HA, 6),
            "share_of_fragments": round(int(counts[value]) / sampled.size, 12),
            "is_exclusion": int(value) in MF_EXCLUSION_CLASSES,
        }
        for value in np.nonzero(counts)[0]
    ]
    return {
        "node_id": node_id,
        "layer": "Map of Forest Management in Canada, 2020 raster",
        "legend_source": (
            "data/raw/nrcan/forest_management_canada/forest_management_canada_2020_legend.xlsx"
        ),
        "vat_note": "the shipped .vat.dbf is stale by 0.2-2%; the raster band was read",
        "background_note": (
            "value 0 is background, is NOT nodata and is NOT an exclusion; the GeoTIFF "
            "declares no nodata value"
        ),
        "exclusion_classes": list(MF_EXCLUSION_CLASSES),
        "sampling": diagnostics,
        "per_class": per_class,
        "total_pixels": int(sampled.size),
        "total_area_ha": round(sampled.size * PIXEL_AREA_HA, 6),
    }


def main() -> int:
    node_id = json.loads((SCRATCH / "reconstruct_report.json").read_text())["node_id"]
    transform, width, height, source_crs = load_window()
    pixels = pd.read_parquet(SCRATCH / "pixel_geometry.parquet")
    if len(pixels) == 0:
        raise MfMaskError("pixel_geometry.parquet is empty")

    x, y = pixel_centres(pixels, transform, width, height)
    sampled, diagnostics, mf_crs = sample_mf_classes(x, y, source_crs)
    diagnostics["naive_epsg3978_miss_m"] = naive_epsg3978_miss_m(
        x, y, source_crs, mf_crs
    )

    fragment_ids = pixels["fragment_id"].to_numpy(np.int64)
    if not np.array_equal(fragment_ids, np.arange(1, len(pixels) + 1, dtype=np.int64)):
        raise MfMaskError("fragment_id is not the row-major raster order")

    pd.DataFrame({"fragment_id": fragment_ids, "mf_class": sampled}).to_parquet(
        SCRATCH / "mf_mask.parquet", index=False
    )

    report = build_report(sampled, diagnostics, node_id)
    (SCRATCH / "mf_mask_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MfMaskError as error:
        print(f"MF MASK FAILED: {error}", file=sys.stderr)
        sys.exit(1)
