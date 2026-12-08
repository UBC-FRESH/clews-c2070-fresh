#!/usr/bin/env python3
"""Build the national block frame v1 on the WS4 990 m estate grid.

The frame carries, for every 990 m forest cell and every connected WS4 block of
the national estate:

* species shares from the ten SCANFI species crown-closure rasters, normalised
  inside the 33 x 33 pixel (990 m) block window;
* an ecodistrict assignment read from the RSYC ecostrat layer at the block
  centre, with boundary and unassigned cells flagged instead of filled;
* the estate's own tile, province, age, landcover-group and area fields.

Grid authority is the WS4 estate block grid (``height // 33`` by ``width // 33``
blocks, trailing edge pixels ignored).  The national area-weights build uses a
``ceil`` block grid, which adds one partial block row and one partial block
column.  Both grids share origin and block size, so the estate grid is a strict
subset of the area-weights grid and no cell is remapped.  ``REPORT.md`` records
the reconciliation and the exact edge-pixel difference.

This script writes no supply estimate, changes no WS4 or chain artifact, and
publishes no national total as a supply figure.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import rasterio
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.windows import Window
from scipy.ndimage import distance_transform_edt

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "scripts/national") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts/national"))

from build_scanfi_area_weights import SPECIES_LAYERS

from workflows.ws4_instances.build_scanfi_national_estate import (
    AGE_NODATA,
    BLOCK_PIXELS,
    FOREST_LANDCOVER,
    LANDCOVER_NODATA,
    PIXEL_AREA_HA,
)

SCHEMA_VERSION = "national_block_frame_v1"
PIXEL_M = 30.0
BLOCK_M = PIXEL_M * BLOCK_PIXELS
CENTRE_PIXEL = BLOCK_PIXELS // 2
BLOCK_PIXEL_COUNT = BLOCK_PIXELS * BLOCK_PIXELS
SPECIES_NAMES = tuple(name for name, _ in SPECIES_LAYERS)
SPECIES_COUNT = len(SPECIES_NAMES)
SPECIES_MISSING = 255
SPECIES_MAX_CC = 100
LANDCOVER_CLASSES = tuple(range(1, 9))
FOREST_MIN = min(FOREST_LANDCOVER)
FOREST_MAX = max(FOREST_LANDCOVER)

# rasterio's windowed reads still assign ndarray.shape internally, which numpy
# 2.5 deprecates; the warning is library-internal and not actionable here.
warnings.filterwarnings(
    "ignore",
    message="Setting the shape on a NumPy array has been deprecated.*",
    category=DeprecationWarning,
)

LABELS = {
    "evidence_label": "model_estimate",
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "supply_estimate": False,
    "official_osecan_changed": False,
    "ui_changed": False,
    "sensitivity_only": True,
    "chain_v51_unchanged": True,
}

WEIGHT_SOURCE_SPECIES = "species_area"
WEIGHT_SOURCE_GROUP = "group"
WEIGHT_SOURCE_OTHER_POOL = "other_pool"

ECO_STATUS_ASSIGNED = "assigned"
ECO_STATUS_BOUNDARY = "boundary"
ECO_STATUS_UNASSIGNED = "unassigned"

_WORKER_CONFIG: dict[str, Any] = {}
_WORKER_SHAPES: list[tuple[Any, int]] | None = None


class FrameBuildError(RuntimeError):
    """Raised when a frame invariant does not hold."""


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(message: str) -> None:
    print(message, flush=True)


# ---------------------------------------------------------------------------
# Parsed inputs.
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FramePaths:
    """Every input and output path of the build, resolved once."""

    data_root: Path
    scanfi_dir: Path
    estate_dir: Path
    cells_parquet: Path
    blocks_parquet: Path
    node_lookup_parquet: Path
    estate_summary_json: Path
    ecostrat_gpkg: Path
    area_weights_summary_json: Path
    ecodistrict_qa_csv: Path
    crosswalk_csv: Path
    out_dir: Path

    @classmethod
    def from_args(cls, data_root: Path, out_dir: Path | None) -> FramePaths:
        if not data_root.is_dir():
            raise FrameBuildError(f"data root does not exist: {data_root}")
        estate_dir = data_root / "derived/ws4/scanfi-national-990m"
        assortments = data_root / "derived/national/assortments"
        paths = cls(
            data_root=data_root,
            scanfi_dir=data_root / "raw/scanfi/v2",
            estate_dir=estate_dir,
            cells_parquet=estate_dir / "inventory/forest_cells_990m.parquet",
            blocks_parquet=estate_dir / "dataset/blocks.parquet",
            node_lookup_parquet=estate_dir / "inventory/node_lookup.parquet",
            estate_summary_json=estate_dir / "inventory_summary.json",
            ecostrat_gpkg=data_root / "raw/national/rsyc/RSYC_ecostrat.gpkg",
            area_weights_summary_json=assortments
            / "national_area_weights/national_area_summary.json",
            ecodistrict_qa_csv=assortments
            / "national_area_weights/ecodistrict_attribution_qa.csv",
            crosswalk_csv=assortments / "national_area_weights/scanfi_class_crosswalk.csv",
            out_dir=out_dir
            or assortments / "national_block_frame_v1",
        )
        missing = [
            str(path)
            for path in (
                paths.scanfi_dir,
                paths.cells_parquet,
                paths.blocks_parquet,
                paths.node_lookup_parquet,
                paths.estate_summary_json,
                paths.ecostrat_gpkg,
                paths.area_weights_summary_json,
                paths.ecodistrict_qa_csv,
                paths.crosswalk_csv,
            )
            if not path.exists()
        ]
        if missing:
            raise FrameBuildError(f"missing frame inputs: {', '.join(missing)}")
        return paths

    def raster(self, filename: str) -> Path:
        path = self.scanfi_dir / filename
        if not path.exists():
            raise FrameBuildError(f"missing SCANFI raster: {path}")
        return path


@dataclass(frozen=True, slots=True)
class EstateGrid:
    """The WS4 estate 990 m block grid, derived from the 30 m SCANFI rasters."""

    crs: Any
    raster_width: int
    raster_height: int
    block_rows: int
    block_cols: int
    pixel_width: int
    pixel_height: int
    ignored_edge_rows: int
    ignored_edge_columns: int
    origin_x: float
    origin_y: float

    @property
    def block_count(self) -> int:
        return self.block_rows * self.block_cols

    @property
    def scanned_pixels(self) -> int:
        return self.pixel_width * self.pixel_height

    @property
    def block_transform(self) -> Affine:
        return Affine(BLOCK_M, 0.0, self.origin_x, 0.0, -BLOCK_M, self.origin_y)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_estate_grid(paths: FramePaths, estate_summary: dict[str, Any]) -> EstateGrid:
    """Derive the estate block grid and check it against the estate summary."""
    with rasterio.open(paths.raster(AGE_RASTER_NAME)) as dataset:
        if dataset.crs is None:
            raise FrameBuildError("SCANFI age raster has no CRS")
        if dataset.transform.b != 0.0 or dataset.transform.d != 0.0:
            raise FrameBuildError("rotated SCANFI transforms are unsupported")
        if not math.isclose(dataset.transform.a, PIXEL_M, abs_tol=1e-9):
            raise FrameBuildError(f"expected 30 m pixels, found {dataset.res}")
        if not math.isclose(dataset.transform.e, -PIXEL_M, abs_tol=1e-9):
            raise FrameBuildError(f"expected north-up 30 m pixels, found {dataset.res}")
        grid = EstateGrid(
            crs=dataset.crs,
            raster_width=dataset.width,
            raster_height=dataset.height,
            block_rows=dataset.height // BLOCK_PIXELS,
            block_cols=dataset.width // BLOCK_PIXELS,
            pixel_width=(dataset.width // BLOCK_PIXELS) * BLOCK_PIXELS,
            pixel_height=(dataset.height // BLOCK_PIXELS) * BLOCK_PIXELS,
            ignored_edge_rows=dataset.height % BLOCK_PIXELS,
            ignored_edge_columns=dataset.width % BLOCK_PIXELS,
            origin_x=dataset.transform.c,
            origin_y=dataset.transform.f,
        )
    expected = estate_summary["grid"]
    mismatches = {
        key: (expected.get(key), value)
        for key, value in (
            ("block_rows", grid.block_rows),
            ("block_cols", grid.block_cols),
            ("raster_width", grid.raster_width),
            ("raster_height", grid.raster_height),
        )
        if expected.get(key) != value
    }
    if mismatches:
        raise FrameBuildError(
            "derived estate grid does not match inventory_summary.json: "
            f"{mismatches}"
        )
    return grid


AGE_RASTER_NAME = "SCANFI_age_median_2025_v2_20260119.tif"
LANDCOVER_RASTER_NAME = "SCANFI_att_nfiLandcover_2025_v2_20260119.tif"

CELL_COLUMNS = (
    "fragment_id",
    "block_id",
    "cell_row",
    "cell_col",
    "node_index",
    "node_id",
    "tile_id",
    "province",
    "curve_key",
    "landcover_group",
    "group_fraction",
    "forest_pixels",
    "conifer_pixels",
    "broadleaf_pixels",
    "mixed_pixels",
    "area_ha",
    "age",
    "age_class",
)

BLOCK_COLUMNS = ("block_id", "track_id", "offset", "area_ha")


def load_cell_frame(
    paths: FramePaths, estate_summary: dict[str, Any], grid: EstateGrid
) -> pd.DataFrame:
    """Read the estate cell frame and check the invariants the build relies on."""
    frame = pq.read_table(paths.cells_parquet).to_pandas()
    missing = [column for column in CELL_COLUMNS if column not in frame.columns]
    if missing:
        raise FrameBuildError(f"cell frame is missing columns: {missing}")
    expected_rows = int(estate_summary["table_rows"]["fragments"])
    if len(frame) != expected_rows:
        raise FrameBuildError(
            f"cell frame has {len(frame)} rows, estate summary expects {expected_rows}"
        )
    if frame["cell_row"].max() >= grid.block_rows or frame["cell_col"].max() >= grid.block_cols:
        raise FrameBuildError(
            "cell frame holds a cell outside the estate grid: "
            f"max row {frame['cell_row'].max()} / col {frame['cell_col'].max()}"
        )
    if frame["cell_row"].min() < 0 or frame["cell_col"].min() < 0:
        raise FrameBuildError("cell frame holds a negative cell index")
    if frame.duplicated(subset=["cell_row", "cell_col"]).any():
        raise FrameBuildError("cell frame holds duplicate (cell_row, cell_col) cells")
    if (frame["forest_pixels"] <= 0).any():
        raise FrameBuildError("cell frame holds a cell without forest pixels")
    return frame


def load_block_frame(paths: FramePaths, estate_summary: dict[str, Any]) -> pd.DataFrame:
    frame = pq.read_table(paths.blocks_parquet).to_pandas()
    missing = [column for column in BLOCK_COLUMNS if column not in frame.columns]
    if missing:
        raise FrameBuildError(f"block table is missing columns: {missing}")
    expected_rows = int(estate_summary["table_rows"]["blocks"])
    if len(frame) != expected_rows:
        raise FrameBuildError(
            f"block table has {len(frame)} rows, estate summary expects {expected_rows}"
        )
    if not np.array_equal(
        frame["block_id"].to_numpy(), np.arange(1, len(frame) + 1, dtype=np.int64)
    ):
        raise FrameBuildError("block_id is not contiguous 1..N")
    return frame


# ---------------------------------------------------------------------------
# Strip scan.
# ---------------------------------------------------------------------------


def build_strip_tasks(
    frame: pd.DataFrame,
    grid: EstateGrid,
    strip_block_rows: int,
) -> list[tuple[int, int, np.ndarray, np.ndarray, np.ndarray]]:
    """Split the estate grid into block-row strips and attach their cells."""
    cell_rows = frame["cell_row"].to_numpy()
    cell_cols = frame["cell_col"].to_numpy()
    tasks: list[tuple[int, int, np.ndarray, np.ndarray, np.ndarray]] = []
    for start in range(0, grid.block_rows, strip_block_rows):
        row_count = min(strip_block_rows, grid.block_rows - start)
        in_strip = (cell_rows >= start) & (cell_rows < start + row_count)
        positions = np.flatnonzero(in_strip)
        tasks.append(
            (
                start,
                row_count,
                positions.astype(np.int32),
                (cell_rows[positions] - start).astype(np.int32),
                cell_cols[positions].astype(np.int32),
            )
        )
    return tasks


def _init_worker(config: dict[str, Any]) -> None:
    global _WORKER_CONFIG, _WORKER_SHAPES
    _WORKER_CONFIG = config
    _WORKER_SHAPES = None


def _ecodistrict_shapes() -> list[tuple[Any, int]]:
    """Load and project the ecodistrict polygons once per worker."""
    global _WORKER_SHAPES
    if _WORKER_SHAPES is None:
        frame = gpd.read_file(_WORKER_CONFIG["ecostrat_gpkg"], layer="ecodistricts")
        frame = frame.to_crs(_WORKER_CONFIG["crs"])
        _WORKER_SHAPES = [
            (geometry, int(value))
            for geometry, value in zip(frame.geometry, frame["ecodistrict_id"])
            if geometry is not None and not geometry.is_empty and int(value) > 0
        ]
        if not _WORKER_SHAPES:
            raise FrameBuildError("ecodistrict layer produced no rasterizable shapes")
    return _WORKER_SHAPES


def _read_window(path: Path, window: Window) -> np.ndarray:
    with rasterio.open(path) as dataset:
        if dataset.width != _WORKER_CONFIG["raster_width"]:
            raise FrameBuildError(f"{path.name}: raster width differs from the age raster")
        return dataset.read(1, window=window)


def scan_strip(
    task: tuple[int, int, np.ndarray, np.ndarray, np.ndarray],
) -> dict[str, Any]:
    """Aggregate one block-row strip into per-cell species and ecodistrict data.

    The worker is pure: it reads a fixed window, returns arrays, and writes no
    files, so the multiprocessing pool stays deterministic.
    """
    start, row_count, positions, local_rows, block_cols = task
    config = _WORKER_CONFIG
    pixel_rows = row_count * BLOCK_PIXELS
    pixel_width = config["pixel_width"]
    window = Window(0, start * BLOCK_PIXELS, pixel_width, pixel_rows)
    shape = (row_count, BLOCK_PIXELS, config["block_cols"], BLOCK_PIXELS)

    landcover = _read_window(config["landcover_path"], window)
    age = _read_window(config["age_path"], window)
    if landcover.shape != age.shape or landcover.shape != (pixel_rows, pixel_width):
        raise FrameBuildError(f"strip {start}: unexpected raster window shape")

    forest_class = (landcover >= FOREST_MIN) & (landcover <= FOREST_MAX)
    forest = forest_class & (age > 0) & (age != AGE_NODATA)
    nodata_pixels = int(np.count_nonzero(landcover == LANDCOVER_NODATA))
    forest_class_pixels = int(np.count_nonzero(forest_class))
    age_nodata_in_forest = int(np.count_nonzero(forest_class & (age == AGE_NODATA)))
    nonpositive_age = int(
        np.count_nonzero(
            forest_class & (age != AGE_NODATA) & (age <= 0)
        )
    )
    counters = {
        "scanned_pixels": int(landcover.size),
        "landcover_nodata_pixels": nodata_pixels,
        "forest_class_pixels": forest_class_pixels,
        "age_nodata_in_forest_class": age_nodata_in_forest,
        "forest_class_age_nonpositive_pixels": nonpositive_age,
        "nonforest_pixels": int(landcover.size) - forest_class_pixels - nodata_pixels,
        "forest_pixels_in_scan": int(np.count_nonzero(forest)),
    }
    class_counts = np.array(
        [int(np.count_nonzero(landcover == code)) for code in LANDCOVER_CLASSES],
        dtype=np.int64,
    )

    result: dict[str, Any] = {
        "start": start,
        "positions": positions,
        "counters": counters,
        "class_counts": class_counts,
    }
    if positions.size == 0:
        return result

    block_forest_pixels = forest.reshape(shape).sum(axis=(1, 3), dtype=np.int32)
    cc_sum = np.zeros((pixel_rows, pixel_width), dtype=np.uint16)
    species_sums = np.zeros((row_count, config["block_cols"], SPECIES_COUNT), dtype=np.int32)
    invalid_species_pixels = 0
    for index, filename in enumerate(config["species_filenames"]):
        band = _read_window(config["scanfi_dir"] + "/" + filename, window)
        missing = band == SPECIES_MISSING
        above_100 = (band > SPECIES_MAX_CC) & ~missing
        invalid_species_pixels += int(np.count_nonzero(above_100))
        band = np.where(missing | above_100, np.uint8(0), band)
        band[~forest] = 0
        cc_sum += band
        species_sums[:, :, index] = band.reshape(shape).sum(axis=(1, 3), dtype=np.int32)

    over_100_pixels = ((cc_sum > SPECIES_MAX_CC) & forest).reshape(shape).sum(
        axis=(1, 3), dtype=np.int32
    )
    zero_species_pixels = ((cc_sum == 0) & forest).reshape(shape).sum(
        axis=(1, 3), dtype=np.int32
    )

    district_ids = rasterize(
        _ecodistrict_shapes(),
        out_shape=(pixel_rows, pixel_width),
        transform=Affine(
            PIXEL_M,
            0.0,
            config["origin_x"],
            0.0,
            -PIXEL_M,
            config["origin_y"] - start * BLOCK_PIXELS * PIXEL_M,
        ),
        fill=0,
        dtype="uint16",
        all_touched=False,
    )
    blocks = district_ids.reshape(shape)
    centre_ids = blocks[:, CENTRE_PIXEL, :, CENTRE_PIXEL]
    boundary = blocks.min(axis=(1, 3)) != blocks.max(axis=(1, 3))
    centre_pixels = (blocks == centre_ids[:, None, :, None]).reshape(shape).sum(
        axis=(1, 3), dtype=np.int32
    )

    result.update(
        {
            "forest_pixels": block_forest_pixels[local_rows, block_cols],
            "species_sums": species_sums[local_rows, block_cols],
            "over_100_pixels": over_100_pixels[local_rows, block_cols],
            "zero_species_pixels": zero_species_pixels[local_rows, block_cols],
            "ecodistrict_id": centre_ids[local_rows, block_cols].astype(np.int32),
            "ecodistrict_boundary": boundary[local_rows, block_cols],
            "ecodistrict_centre_pixels": centre_pixels[local_rows, block_cols],
            "invalid_species_pixels": invalid_species_pixels,
        }
    )
    return result


def run_scan(
    tasks: list[tuple[int, int, np.ndarray, np.ndarray, np.ndarray]],
    paths: FramePaths,
    grid: EstateGrid,
    workers: int,
) -> dict[str, Any]:
    """Run the strip scan and scatter the per-cell results into frame order."""
    config = {
        "scanfi_dir": str(paths.scanfi_dir),
        "landcover_path": str(paths.raster(LANDCOVER_RASTER_NAME)),
        "age_path": str(paths.raster(AGE_RASTER_NAME)),
        "species_filenames": [filename for _, filename in SPECIES_LAYERS],
        "ecostrat_gpkg": str(paths.ecostrat_gpkg),
        "crs": grid.crs,
        "raster_width": grid.raster_width,
        "raster_height": grid.raster_height,
        "block_rows": grid.block_rows,
        "block_cols": grid.block_cols,
        "pixel_width": grid.pixel_width,
        "pixel_height": grid.pixel_height,
        "origin_x": grid.origin_x,
        "origin_y": grid.origin_y,
    }
    total_cells = sum(int(task[2].size) for task in tasks)
    scan: dict[str, Any] = {
        "forest_pixels": np.zeros(total_cells, dtype=np.int32),
        "species_sums": np.zeros((total_cells, SPECIES_COUNT), dtype=np.int32),
        "over_100_pixels": np.zeros(total_cells, dtype=np.int32),
        "zero_species_pixels": np.zeros(total_cells, dtype=np.int32),
        "ecodistrict_id": np.zeros(total_cells, dtype=np.int32),
        "ecodistrict_boundary": np.zeros(total_cells, dtype=bool),
        "ecodistrict_centre_pixels": np.zeros(total_cells, dtype=np.int32),
    }
    counters: dict[str, int] = {}
    class_counts = np.zeros(len(LANDCOVER_CLASSES), dtype=np.int64)
    invalid_species_pixels = 0
    seen = 0
    started = time.perf_counter()
    with Pool(processes=workers, initializer=_init_worker, initargs=(config,)) as pool:
        for completed, result in enumerate(
            pool.imap_unordered(scan_strip, tasks, chunksize=1), start=1
        ):
            positions = result["positions"]
            seen += int(positions.size)
            for key, value in result["counters"].items():
                counters[key] = counters.get(key, 0) + value
            class_counts += result["class_counts"]
            invalid_species_pixels += int(result.get("invalid_species_pixels", 0))
            if positions.size:
                for key in (
                    "forest_pixels",
                    "species_sums",
                    "over_100_pixels",
                    "zero_species_pixels",
                    "ecodistrict_id",
                    "ecodistrict_boundary",
                    "ecodistrict_centre_pixels",
                ):
                    scan[key][positions] = result[key]
            if completed % 25 == 0 or completed == len(tasks):
                elapsed = time.perf_counter() - started
                log(
                    f"  {completed}/{len(tasks)} strips, {seen} cells, "
                    f"{elapsed:.0f}s elapsed"
                )
    if seen != total_cells:
        raise FrameBuildError(f"scan covered {seen} cells, expected {total_cells}")
    scan["counters"] = counters
    scan["class_counts"] = class_counts
    scan["invalid_species_pixels"] = invalid_species_pixels
    return scan


def scan_ignored_edge(paths: FramePaths, grid: EstateGrid) -> dict[str, Any]:
    """Count landcover classes in the edge pixels the estate grid ignores."""
    class_counts = np.zeros(len(LANDCOVER_CLASSES), dtype=np.int64)
    forest_class_pixels = 0
    pixels = 0
    windows = []
    if grid.ignored_edge_rows:
        windows.append(
            Window(0, grid.pixel_height, grid.raster_width, grid.ignored_edge_rows)
        )
    if grid.ignored_edge_columns:
        windows.append(
            Window(
                grid.pixel_width,
                0,
                grid.ignored_edge_columns,
                grid.pixel_height,
            )
        )
    for window in windows:
        landcover = _read_window_with(paths.raster(LANDCOVER_RASTER_NAME), window)
        pixels += int(landcover.size)
        forest_class_pixels += int(
            np.count_nonzero((landcover >= FOREST_MIN) & (landcover <= FOREST_MAX))
        )
        class_counts += np.array(
            [int(np.count_nonzero(landcover == code)) for code in LANDCOVER_CLASSES],
            dtype=np.int64,
        )
    return {
        "pixels": pixels,
        "forest_class_pixels": forest_class_pixels,
        "class_counts": class_counts,
    }


def _read_window_with(path: Path, window: Window) -> np.ndarray:
    with rasterio.open(path) as dataset:
        return dataset.read(1, window=window)


# ---------------------------------------------------------------------------
# Weights.
# ---------------------------------------------------------------------------


def compute_species_weights(
    scan: dict[str, Any], frame: pd.DataFrame
) -> dict[str, np.ndarray]:
    """Turn per-cell crown-closure sums into area-conserving species shares."""
    forest_pixels = scan["forest_pixels"]
    frame_pixels = frame["forest_pixels"].to_numpy(dtype=np.int32)
    mismatched = np.flatnonzero(forest_pixels != frame_pixels)
    if mismatched.size:
        first = int(mismatched[0])
        raise FrameBuildError(
            "recomputed forest pixels differ from the estate cell frame at "
            f"{mismatched.size} cells; first cell row={frame['cell_row'].iloc[first]} "
            f"col={frame['cell_col'].iloc[first]} "
            f"recomputed={forest_pixels[first]} frame={frame_pixels[first]}"
        )

    area = frame["area_ha"].to_numpy(dtype=np.float64)
    species_sums = scan["species_sums"].astype(np.int64)
    total_species = species_sums.sum(axis=1)
    zero_pixels = scan["zero_species_pixels"].astype(np.int64)
    over_100_pixels = scan["over_100_pixels"].astype(np.int64)
    positive_pixels = forest_pixels.astype(np.int64) - zero_pixels - over_100_pixels
    if (positive_pixels < 0).any():
        raise FrameBuildError("a cell has more quarantined pixels than forest pixels")
    positive_share = positive_pixels / forest_pixels.astype(np.float64)

    shares = np.zeros((len(frame), SPECIES_COUNT), dtype=np.float64)
    has_signal = (total_species > 0) & (positive_pixels > 0)
    np.divide(
        species_sums,
        total_species[:, None],
        out=shares,
        where=has_signal[:, None],
    )
    shares *= positive_share[:, None]

    return {
        "area_ha": area,
        "forest_pixels": forest_pixels,
        "species_sums": species_sums,
        "total_species_cc": total_species,
        "zero_species_pixels": zero_pixels,
        "over_100_pixels": over_100_pixels,
        "positive_pixels": positive_pixels,
        "positive_share": positive_share,
        "shares": shares,
        "has_signal": has_signal,
    }


def resolve_weight_sources(
    frame: pd.DataFrame, weights: dict[str, np.ndarray]
) -> dict[str, np.ndarray]:
    """Label every cell with its weight source and fill any fallback shares."""
    shares = weights["shares"]
    has_signal = weights["has_signal"]
    area = weights["area_ha"]
    positive_share = weights["positive_share"]
    cell_count = len(frame)
    source = np.full(cell_count, WEIGHT_SOURCE_SPECIES, dtype=object)
    fallback = ~has_signal
    detail = np.full(cell_count, "none", dtype=object)
    if not fallback.any():
        return {"weight_source": source, "weight_fallback": fallback, "weight_fallback_detail": detail}

    tile_codes, tile_values = pd.factorize(frame["tile_id"])
    group_codes, group_values = pd.factorize(frame["landcover_group"])
    province_codes, province_values = pd.factorize(frame["province"])
    del tile_values, province_values
    group_key = tile_codes.astype(np.int64) * len(group_values) + group_codes
    tile_key = tile_codes.astype(np.int64)
    province_key = province_codes.astype(np.int64)

    def pool(key: np.ndarray, key_count: int) -> tuple[np.ndarray, np.ndarray]:
        pool_area = np.bincount(key[has_signal], weights=area[has_signal], minlength=key_count)
        composition = np.zeros((key_count, SPECIES_COUNT), dtype=np.float64)
        for index in range(SPECIES_COUNT):
            composition[:, index] = np.bincount(
                key[has_signal],
                weights=(area * shares[:, index])[has_signal],
                minlength=key_count,
            )
        with np.errstate(invalid="ignore", divide="ignore"):
            composition = np.divide(
                composition,
                pool_area[:, None],
                out=np.zeros_like(composition),
                where=pool_area[:, None] > 0,
            )
        return pool_area, composition

    group_area, group_composition = pool(group_key, int(group_key.max()) + 1)
    tile_area, tile_composition = pool(tile_key, int(tile_key.max()) + 1)
    province_area, province_composition = pool(province_key, int(province_key.max()) + 1)
    national_area = float(area[has_signal].sum())
    if national_area <= 0:
        raise FrameBuildError("no cell carries a species signal; cannot build fallback pools")
    national_composition = (area[has_signal, None] * shares[has_signal]).sum(axis=0) / national_area

    tiles = frame["tile_id"].to_numpy()
    groups = frame["landcover_group"].to_numpy()
    provinces = frame["province"].to_numpy()
    for position in np.flatnonzero(fallback):
        key = int(group_key[position])
        if group_area[key] > 0:
            shares[position] = group_composition[key] * positive_share[position]
            source[position] = WEIGHT_SOURCE_GROUP
            detail[position] = f"group_pool:{tiles[position]}:{groups[position]}"
            continue
        key = int(tile_key[position])
        if tile_area[key] > 0:
            shares[position] = tile_composition[key] * positive_share[position]
            source[position] = WEIGHT_SOURCE_OTHER_POOL
            detail[position] = f"other_pool:tile:{tiles[position]}"
            continue
        key = int(province_key[position])
        if province_area[key] > 0:
            shares[position] = province_composition[key] * positive_share[position]
            source[position] = WEIGHT_SOURCE_OTHER_POOL
            detail[position] = f"other_pool:province:{provinces[position]}"
            continue
        shares[position] = national_composition * positive_share[position]
        source[position] = WEIGHT_SOURCE_OTHER_POOL
        detail[position] = "other_pool:national"
    return {
        "weight_source": source,
        "weight_fallback": fallback,
        "weight_fallback_detail": detail,
    }


def build_ecodistrict_tables(
    paths: FramePaths, grid: EstateGrid
) -> dict[str, np.ndarray]:
    """Read the ecodistrict layer and index its attributes by ecodistrict_id."""
    frame = gpd.read_file(paths.ecostrat_gpkg, layer="ecodistricts")
    if frame["ecodistrict_id"].duplicated().any():
        raise FrameBuildError("ecodistrict layer holds duplicate ecodistrict_id values")
    ids = frame["ecodistrict_id"].astype(int).to_numpy()
    max_id = int(ids.max())
    table: dict[str, np.ndarray] = {
        "ecodistrict": np.full(max_id + 1, "UNASSIGNED", dtype=object),
        "ecoprovince": np.full(max_id + 1, "UNASSIGNED", dtype=object),
        "ecoprovince_id": np.full(max_id + 1, np.nan, dtype=np.float64),
        "ecozone": np.full(max_id + 1, "UNASSIGNED", dtype=object),
        "ecoregion": np.full(max_id + 1, "UNASSIGNED", dtype=object),
    }
    table["ecodistrict"][ids] = frame["ecodistrict"].astype(str).to_numpy()
    table["ecoprovince"][ids] = frame["ecoprovince"].astype(str).to_numpy()
    table["ecoprovince_id"][ids] = frame["ecoprovince_id"].astype(float).to_numpy()
    table["ecozone"][ids] = frame["ecozone"].astype(str).to_numpy()
    table["ecoregion"][ids] = frame["ecoregion"].astype(str).to_numpy()
    table["max_id"] = np.array([max_id])
    return table


def attach_ecodistrict_attributes(
    frame: pd.DataFrame, scan: dict[str, Any], table: dict[str, np.ndarray]
) -> dict[str, np.ndarray]:
    """Join ecodistrict names onto the per-cell assignment and flag the cases."""
    ids = scan["ecodistrict_id"].astype(np.int64)
    max_id = int(table["max_id"][0])
    if ids.max() > max_id:
        raise FrameBuildError("a cell carries an ecodistrict_id outside the layer")
    boundary = scan["ecodistrict_boundary"]
    status = np.where(
        ids == 0,
        ECO_STATUS_UNASSIGNED,
        np.where(boundary, ECO_STATUS_BOUNDARY, ECO_STATUS_ASSIGNED),
    )
    purity = scan["ecodistrict_centre_pixels"] / float(BLOCK_PIXEL_COUNT)
    return {
        "ecodistrict_id": ids.astype(np.int32),
        "ecodistrict": table["ecodistrict"][ids],
        "ecoprovince": table["ecoprovince"][ids],
        "ecoprovince_id": table["ecoprovince_id"][ids],
        "ecozone": table["ecozone"][ids],
        "ecoregion": table["ecoregion"][ids],
        "ecodistrict_status": status,
        "ecodistrict_boundary": boundary,
        "ecodistrict_purity": purity.astype(np.float32),
    }


# ---------------------------------------------------------------------------
# Frames.
# ---------------------------------------------------------------------------


def build_cell_frame(
    cells: pd.DataFrame,
    weights: dict[str, np.ndarray],
    sources: dict[str, np.ndarray],
    ecodistrict: dict[str, np.ndarray],
) -> pd.DataFrame:
    """Join species shares and ecodistrict onto the estate cell frame."""
    frame = cells.copy()
    area = weights["area_ha"]
    forest_pixels = weights["forest_pixels"].astype(np.float64)
    frame["ecodistrict_id"] = ecodistrict["ecodistrict_id"]
    frame["ecodistrict"] = pd.Categorical(ecodistrict["ecodistrict"])
    frame["ecoprovince"] = pd.Categorical(ecodistrict["ecoprovince"])
    frame["ecoprovince_id"] = ecodistrict["ecoprovince_id"]
    frame["ecozone"] = pd.Categorical(ecodistrict["ecozone"])
    frame["ecoregion"] = pd.Categorical(ecodistrict["ecoregion"])
    frame["ecodistrict_status"] = pd.Categorical(ecodistrict["ecodistrict_status"])
    frame["ecodistrict_boundary"] = ecodistrict["ecodistrict_boundary"]
    frame["ecodistrict_purity"] = ecodistrict["ecodistrict_purity"]
    shares = weights["shares"]
    for index, name in enumerate(SPECIES_NAMES):
        frame[f"species_share_{name}"] = shares[:, index].astype(np.float32)
    frame["species_area_ha"] = (area * weights["positive_share"]).astype(np.float64)
    frame["unspecified_area_ha"] = (
        area * weights["zero_species_pixels"] / forest_pixels
    ).astype(np.float64)
    frame["qa_over100_area_ha"] = (
        area * weights["over_100_pixels"] / forest_pixels
    ).astype(np.float64)
    frame["crown_closure_area_ha"] = (
        weights["total_species_cc"] * PIXEL_AREA_HA / 100.0
    ).astype(np.float64)
    frame["weight_source"] = pd.Categorical(sources["weight_source"])
    frame["weight_fallback"] = sources["weight_fallback"]
    frame["weight_fallback_detail"] = pd.Categorical(sources["weight_fallback_detail"])
    return frame


def build_block_frame(
    cells: pd.DataFrame, blocks: pd.DataFrame, weights: dict[str, np.ndarray]
) -> pd.DataFrame:
    """Aggregate the cell frame to the WS4 block grain."""
    block_index = cells["block_id"].to_numpy(dtype=np.int64) - 1
    block_count = len(blocks)
    area = weights["area_ha"]

    def total(values: np.ndarray) -> np.ndarray:
        return np.bincount(block_index, weights=values, minlength=block_count)

    block_area = total(area)
    if not np.allclose(block_area, blocks["area_ha"].to_numpy(), rtol=0, atol=1e-6):
        worst = float(np.abs(block_area - blocks["area_ha"].to_numpy()).max())
        raise FrameBuildError(
            f"block area does not reconcile with the estate block table (max {worst} ha)"
        )

    for column in ("province", "tile_id", "age_class", "curve_key", "landcover_group"):
        distinct = cells.groupby("block_id", sort=False)[column].nunique()
        if int((distinct > 1).sum()):
            raise FrameBuildError(
                f"block grain expects a constant {column}, found "
                f"{int((distinct > 1).sum())} mixed blocks"
            )

    last_cell = np.zeros(block_count, dtype=np.int64)
    last_cell[block_index] = np.arange(len(cells), dtype=np.int64)

    frame = blocks.copy()
    frame["cell_count"] = np.bincount(block_index, minlength=block_count).astype(np.int32)
    frame["forest_pixels"] = total(
        cells["forest_pixels"].to_numpy(dtype=np.float64)
    ).astype(np.int64)
    frame["cell_area_ha"] = block_area
    for column in ("province", "tile_id", "curve_key", "landcover_group"):
        frame[column] = pd.Categorical(cells[column].to_numpy()[last_cell])
    frame["age_class"] = cells["age_class"].to_numpy()[last_cell].astype(np.int32)
    frame["age"] = (total(area * cells["age"].to_numpy(dtype=np.float64)) / block_area).astype(
        np.float32
    )
    frame["group_fraction"] = (
        total(area * cells["group_fraction"].to_numpy(dtype=np.float64)) / block_area
    ).astype(np.float32)

    shares = weights["shares"]
    for index, name in enumerate(SPECIES_NAMES):
        frame[f"species_share_{name}"] = (
            total(area * shares[:, index]) / block_area
        ).astype(np.float32)
    frame["species_area_ha"] = total(area * weights["positive_share"])
    frame["unspecified_area_ha"] = total(
        area * weights["zero_species_pixels"] / weights["forest_pixels"].astype(np.float64)
    )
    frame["qa_over100_area_ha"] = total(
        area * weights["over_100_pixels"] / weights["forest_pixels"].astype(np.float64)
    )
    frame["crown_closure_area_ha"] = total(
        weights["total_species_cc"] * PIXEL_AREA_HA / 100.0
    )

    ecodistrict_area = (
        cells.groupby(["block_id", "ecodistrict_id"], sort=False)["area_ha"]
        .sum()
        .reset_index()
    )
    ecodistrict_area = ecodistrict_area.sort_values(
        ["block_id", "area_ha", "ecodistrict_id"], ascending=[True, False, True]
    )
    modal = ecodistrict_area.drop_duplicates("block_id")
    modal_ids = np.zeros(block_count, dtype=np.int32)
    modal_area = np.zeros(block_count, dtype=np.float64)
    modal_ids[modal["block_id"].to_numpy(dtype=np.int64) - 1] = modal[
        "ecodistrict_id"
    ].to_numpy(dtype=np.int32)
    modal_area[modal["block_id"].to_numpy(dtype=np.int64) - 1] = modal[
        "area_ha"
    ].to_numpy(dtype=np.float64)
    distinct_counts = (
        ecodistrict_area.groupby("block_id", sort=False)["ecodistrict_id"].size()
    )
    mixed = np.zeros(block_count, dtype=bool)
    mixed[distinct_counts.index.to_numpy(dtype=np.int64) - 1] = (
        distinct_counts.to_numpy() > 1
    )
    frame["ecodistrict_id"] = modal_ids
    frame["ecodistrict_area_share"] = (modal_area / block_area).astype(np.float32)
    frame["ecodistrict_mixed"] = mixed
    frame["ecodistrict_unassigned_area_ha"] = total(
        area * (cells["ecodistrict_id"].to_numpy() == 0)
    )
    frame["ecodistrict_boundary_cells"] = total(
        cells["ecodistrict_boundary"].to_numpy(dtype=np.float64)
    ).astype(np.int32)

    source_area = (
        cells.groupby(["block_id", "weight_source"], sort=False, observed=True)["area_ha"]
        .sum()
        .reset_index()
        .sort_values(["block_id", "area_ha", "weight_source"], ascending=[True, False, True])
        .drop_duplicates("block_id")
    )
    dominant = np.full(block_count, WEIGHT_SOURCE_SPECIES, dtype=object)
    dominant[source_area["block_id"].to_numpy(dtype=np.int64) - 1] = source_area[
        "weight_source"
    ].to_numpy()
    frame["weight_source"] = pd.Categorical(dominant)
    frame["weight_fallback"] = total(
        area * cells["weight_fallback"].to_numpy(dtype=np.float64)
    ) > 0
    frame["fallback_area_ha"] = total(
        area * cells["weight_fallback"].to_numpy(dtype=np.float64)
    )
    return frame


# ---------------------------------------------------------------------------
# Validation and reporting.
# ---------------------------------------------------------------------------


def validate_scan_counters(
    scan: dict[str, Any], estate_summary: dict[str, Any], grid: EstateGrid
) -> dict[str, Any]:
    """Check the scan reproduces the estate's own national pixel counters."""
    counts = estate_summary["counts"]
    counters = scan["counters"]
    expected = {
        "scanned_pixels": grid.scanned_pixels,
        "landcover_nodata_pixels": int(counts["landcover_nodata_pixels"]),
        "nonforest_pixels": int(counts["nonforest_pixels"]),
        "forest_class_age_nonpositive_pixels": int(
            counts["forest_class_age_nonpositive_pixels"]
        ),
        "age_nodata_in_forest_class": int(counts["age_nodata_in_forest_class_pixels"]),
        "forest_pixels_in_scan": int(counts["forest_pixels_in_scan"]),
    }
    checks = []
    for key, value in expected.items():
        observed = int(counters[key])
        checks.append(
            {
                "check": f"scan_counter_{key}",
                "passed": observed == value,
                "detail": {"observed": observed, "expected": value},
            }
        )
    checks.append(
        {
            "check": "scan_counter_partition",
            "passed": (
                counters["landcover_nodata_pixels"]
                + counters["nonforest_pixels"]
                + counters["age_nodata_in_forest_class"]
                + counters["forest_class_age_nonpositive_pixels"]
                + counters["forest_pixels_in_scan"]
            )
            == grid.scanned_pixels,
            "detail": {
                "scanned_pixels": grid.scanned_pixels,
                "parts": {key: int(counters[key]) for key in counters},
            },
        }
    )
    return {"checks": checks, "counters": {key: int(value) for key, value in counters.items()}}


def reconcile_grids(
    scan: dict[str, Any],
    edge: dict[str, Any],
    area_weights_summary: dict[str, Any],
    grid: EstateGrid,
) -> dict[str, Any]:
    """Compare the estate block grid with the area-weights block grid."""
    area_weights_grid = {
        "block_rows": math.ceil(grid.raster_height / BLOCK_PIXELS),
        "block_cols": math.ceil(grid.raster_width / BLOCK_PIXELS),
        "rule": "ceil(raster / 33) with padded partial edge blocks",
    }
    estate_grid = {
        "block_rows": grid.block_rows,
        "block_cols": grid.block_cols,
        "rule": "floor(raster / 33) with trailing edge pixels ignored",
    }
    full_class_counts = scan["class_counts"] + edge["class_counts"]
    full_forest_pixels = int(scan["counters"]["forest_class_pixels"]) + int(
        edge["forest_class_pixels"]
    )
    qa = area_weights_summary["qa"]
    class_names = {
        1: "bryoid",
        2: "herbs",
        3: "rock",
        4: "shrub",
        5: "treed_broadleaf",
        6: "treed_conifer",
        7: "treed_mixed",
        8: "water",
    }
    class_diffs = {
        class_names[code]: int(full_class_counts[index])
        - round(qa["class_area_ha"][class_names[code]] / PIXEL_AREA_HA)
        for index, code in enumerate(LANDCOVER_CLASSES)
    }
    checks = [
        {
            "check": "area_weights_forest_pixels_reproduced",
            "passed": full_forest_pixels == int(qa["forest_pixels"]),
            "detail": {
                "full_raster_forest_pixels": full_forest_pixels,
                "area_weights_forest_pixels": int(qa["forest_pixels"]),
            },
        },
        {
            "check": "area_weights_class_counts_reproduced",
            "passed": all(value == 0 for value in class_diffs.values()),
            "detail": class_diffs,
        },
        {
            "check": "edge_pixels_match_estate_ignored_edge",
            "passed": int(edge["pixels"])
            == grid.ignored_edge_rows * grid.raster_width
            + grid.ignored_edge_columns * grid.pixel_height,
            "detail": {
                "edge_pixels": int(edge["pixels"]),
                "ignored_edge_rows": grid.ignored_edge_rows,
                "ignored_edge_columns": grid.ignored_edge_columns,
            },
        },
    ]
    return {
        "estate_grid": estate_grid,
        "area_weights_grid": area_weights_grid,
        "shared_origin": {"x": grid.origin_x, "y": grid.origin_y},
        "block_size_m": BLOCK_M,
        "extra_area_weights_blocks": {
            "rows": area_weights_grid["block_rows"] - grid.block_rows,
            "cols": area_weights_grid["block_cols"] - grid.block_cols,
        },
        "edge_pixels": int(edge["pixels"]),
        "edge_forest_pixels": int(edge["forest_class_pixels"]),
        "edge_forest_area_ha": float(edge["forest_class_pixels"]) * PIXEL_AREA_HA,
        "estate_scan_forest_pixels": int(scan["counters"]["forest_pixels_in_scan"]),
        "full_raster_forest_pixels": full_forest_pixels,
        "area_weights_forest_area_ha": float(qa["forest_area_ha"]),
        "checks": checks,
    }


def rasterize_block_ecodistricts(paths: FramePaths, grid: EstateGrid) -> np.ndarray:
    """Rasterize the ecodistrict layer on the 990 m block grid (centre rule).

    This is the attribution rule the national area-weights build uses before it
    applies its nearest-neighbour fill, so it is the reference the per-cell
    assignment is checked against.
    """
    frame = gpd.read_file(paths.ecostrat_gpkg, layer="ecodistricts").to_crs(grid.crs)
    shapes = [
        (geometry, int(value))
        for geometry, value in zip(frame.geometry, frame["ecodistrict_id"])
        if geometry is not None and not geometry.is_empty and int(value) > 0
    ]
    if not shapes:
        raise FrameBuildError("ecodistrict layer produced no rasterizable shapes")
    return rasterize(
        shapes,
        out_shape=(grid.block_rows, grid.block_cols),
        transform=grid.block_transform,
        fill=0,
        dtype="uint16",
        all_touched=False,
    )


def validate_ecodistrict_assignment(
    cells: pd.DataFrame,
    block_ecodistricts: np.ndarray,
    paths: FramePaths,
) -> dict[str, Any]:
    """Check the per-cell assignment against the block raster and the old QA."""
    rows = cells["cell_row"].to_numpy()
    cols = cells["cell_col"].to_numpy()
    ids = cells["ecodistrict_id"].to_numpy()
    centre = block_ecodistricts[rows, cols].astype(np.int32)
    mismatches = int(np.count_nonzero(centre != ids))

    distance, (nearest_rows, nearest_cols) = distance_transform_edt(
        block_ecodistricts == 0, return_indices=True
    )
    unassigned = ids == 0
    unassigned_distance = distance[rows, cols][unassigned]
    fill_candidates = block_ecodistricts[
        nearest_rows[rows, cols], nearest_cols[rows, cols]
    ][unassigned]

    qa = pd.read_csv(paths.ecodistrict_qa_csv)
    mine = (
        cells.loc[ids > 0]
        .assign(province=cells["province"].astype(str))
        .groupby(["ecodistrict_id", "province"], observed=True)["area_ha"]
        .sum()
        .reset_index()
    )
    joined = mine.merge(
        qa[["ecodistrict_id", "province", "forest_area_ha"]],
        on=["ecodistrict_id", "province"],
        how="left",
    )
    if joined["forest_area_ha"].isna().any():
        raise FrameBuildError(
            "an assigned ecodistrict/province pair is absent from the existing "
            "attribution QA"
        )
    ratio = joined["area_ha"] / joined["forest_area_ha"]
    correlation = float(
        np.corrcoef(joined["area_ha"], joined["forest_area_ha"])[0, 1]
    )
    checks = [
        {
            "check": "ecodistrict_centre_matches_block_raster",
            "passed": mismatches == 0,
            "detail": {"mismatched_cells": mismatches},
        },
        {
            "check": "ecodistrict_attribution_reconciles_with_area_weights_qa",
            "passed": 0.9 <= float(ratio.median()) <= 1.1 and correlation >= 0.95,
            "detail": {
                "pairs": len(joined),
                "pairs_only_in_area_weights_qa": int(len(qa) - len(joined)),
                "median_area_ratio": float(ratio.median()),
                "p05_area_ratio": float(ratio.quantile(0.05)),
                "pearson_r": correlation,
            },
        },
    ]
    return {
        "checks": checks,
        "unassigned_cells": int(np.count_nonzero(unassigned)),
        "unassigned_area_ha": float(cells["area_ha"].to_numpy()[unassigned].sum()),
        "nearest_fill_distance_blocks": {
            "median": float(np.median(unassigned_distance)) if unassigned.size else 0.0,
            "p90": float(np.quantile(unassigned_distance, 0.90))
            if unassigned.size
            else 0.0,
            "max": float(unassigned_distance.max()) if unassigned.size else 0.0,
            "max_m": float(unassigned_distance.max() * BLOCK_M)
            if unassigned.size
            else 0.0,
            "cells_within_one_block": int(np.count_nonzero(unassigned_distance <= 1.0)),
        },
        "nearest_fill_would_introduce_ecodistricts": int(
            np.unique(fill_candidates).size
        ),
    }


def validate_frames(
    cells: pd.DataFrame,
    blocks: pd.DataFrame,
    weights: dict[str, np.ndarray],
    estate_summary: dict[str, Any],
) -> dict[str, Any]:
    """Run the area, share-sum, coverage and count validations."""
    area = weights["area_ha"]
    shares = weights["shares"]
    expected_area = float(estate_summary["counts"]["included_forest_area_ha"])
    cell_area = float(cells["area_ha"].sum())
    block_area = float(blocks["area_ha"].sum())
    share_sums = shares.sum(axis=1)
    positive_share = weights["positive_share"]
    allocated = float((area * positive_share).sum())
    unspecified = float(
        (area * weights["zero_species_pixels"] / weights["forest_pixels"]).sum()
    )
    over_100 = float(
        (area * weights["over_100_pixels"] / weights["forest_pixels"]).sum()
    )
    uncovered = cell_area - allocated - unspecified - over_100
    share_columns = [f"species_share_{name}" for name in SPECIES_NAMES]
    stored_share_sums = cells[share_columns].to_numpy(dtype=np.float64).sum(axis=1)
    block_share_sums = blocks[share_columns].to_numpy(dtype=np.float64).sum(axis=1)
    quarantined_area = unspecified + over_100
    checks = [
        {
            "check": "cell_area_matches_estate",
            "passed": math.isclose(cell_area, expected_area, rel_tol=0, abs_tol=1e-3),
            "detail": {"cell_area_ha": cell_area, "estate_area_ha": expected_area},
        },
        {
            "check": "block_area_matches_estate",
            "passed": math.isclose(block_area, expected_area, rel_tol=0, abs_tol=1e-3),
            "detail": {"block_area_ha": block_area, "estate_area_ha": expected_area},
        },
        {
            "check": "cell_count_matches_estate",
            "passed": len(cells) == int(estate_summary["table_rows"]["fragments"]),
            "detail": {"cells": len(cells)},
        },
        {
            "check": "block_count_matches_estate",
            "passed": len(blocks) == int(estate_summary["table_rows"]["blocks"]),
            "detail": {"blocks": len(blocks)},
        },
        {
            "check": "species_share_sums_match_positive_share",
            "passed": float(np.abs(share_sums - positive_share).max()) <= 1e-9,
            "detail": {
                "max_abs_deviation": float(np.abs(share_sums - positive_share).max())
            },
        },
        {
            "check": "stored_species_share_sums_within_tolerance",
            "passed": float(np.abs(stored_share_sums - positive_share).max()) <= 1e-5,
            "detail": {
                "max_abs_deviation": float(
                    np.abs(stored_share_sums - positive_share).max()
                )
            },
        },
        {
            "check": "species_share_sums_sum_to_one_without_quarantine",
            "passed": quarantined_area > 0
            or float(np.abs(share_sums - 1.0).max()) <= 1e-9,
            "detail": {
                "max_abs_deviation_from_one": float(np.abs(share_sums - 1.0).max()),
                "quarantined_area_ha": quarantined_area,
            },
        },
        {
            "check": "block_species_share_sums_within_tolerance",
            "passed": float(np.abs(block_share_sums - 1.0).max()) <= 1e-5
            or quarantined_area > 0,
            "detail": {
                "max_abs_deviation_from_one": float(np.abs(block_share_sums - 1.0).max())
            },
        },
        {
            "check": "zero_uncovered_area",
            "passed": abs(uncovered) <= 1e-3,
            "detail": {
                "uncovered_area_ha": uncovered,
                "species_allocated_area_ha": allocated,
                "unspecified_area_ha": unspecified,
                "qa_over100_area_ha": over_100,
            },
        },
        {
            "check": "no_missing_weight_source",
            "passed": bool(cells["weight_source"].isna().sum() == 0),
            "detail": {"missing": int(cells["weight_source"].isna().sum())},
        },
        {
            "check": "no_missing_ecodistrict_flag",
            "passed": bool(cells["ecodistrict_status"].isna().sum() == 0),
            "detail": {"missing": int(cells["ecodistrict_status"].isna().sum())},
        },
        {
            "check": "no_invented_ecodistrict",
            "passed": bool(
                (
                    cells.loc[cells["ecodistrict_id"] == 0, "ecodistrict_status"]
                    == ECO_STATUS_UNASSIGNED
                ).all()
            ),
            "detail": {
                "unassigned_cells": int((cells["ecodistrict_id"] == 0).sum()),
            },
        },
    ]
    return {
        "checks": checks,
        "cell_area_ha": cell_area,
        "block_area_ha": block_area,
        "estate_area_ha": expected_area,
        "species_allocated_area_ha": allocated,
        "unspecified_area_ha": unspecified,
        "qa_over100_area_ha": over_100,
        "uncovered_area_ha": uncovered,
    }


def summarise_species(
    cells: pd.DataFrame, weights: dict[str, np.ndarray]
) -> list[dict[str, Any]]:
    area = weights["area_ha"]
    shares = weights["shares"]
    rows = []
    for index, name in enumerate(SPECIES_NAMES):
        share = shares[:, index]
        rows.append(
            {
                "scanfi_class": name,
                "species_area_ha": float((area * share).sum()),
                "share_of_forest_area": float((area * share).sum() / area.sum()),
                "crown_closure_area_ha": float(
                    weights["species_sums"][:, index].sum() * PIXEL_AREA_HA / 100.0
                ),
                "cells_with_positive_share": int(np.count_nonzero(share > 0)),
            }
        )
    return rows


def summarise_groups(
    cells: pd.DataFrame, column: str, top: int | None = None
) -> list[dict[str, Any]]:
    grouped = (
        cells.groupby(column, sort=False, observed=True)
        .agg(
            cells=("fragment_id", "size"),
            area_ha=("area_ha", "sum"),
            species_area_ha=("species_area_ha", "sum"),
            unspecified_area_ha=("unspecified_area_ha", "sum"),
            qa_over100_area_ha=("qa_over100_area_ha", "sum"),
        )
        .reset_index()
    )
    fallback_area = (
        cells.loc[cells["weight_fallback"]]
        .groupby(column, sort=False, observed=True)["area_ha"]
        .sum()
    )
    grouped["fallback_area_ha"] = (
        grouped[column].map(fallback_area).fillna(0.0).astype(float)
    )
    grouped = grouped.sort_values("area_ha", ascending=False)
    if top is not None:
        grouped = grouped.head(top)
    return grouped.to_dict(orient="records")


def summarise_ecodistrict_status(cells: pd.DataFrame) -> list[dict[str, Any]]:
    grouped = (
        cells.groupby("ecodistrict_status", sort=False, observed=True)
        .agg(cells=("fragment_id", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
    )
    return grouped.to_dict(orient="records")


def summarise_weight_sources(cells: pd.DataFrame) -> list[dict[str, Any]]:
    total_area = float(cells["area_ha"].sum())
    grouped = (
        cells.groupby("weight_source", sort=False, observed=True)
        .agg(cells=("fragment_id", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
    )
    grouped["area_share"] = grouped["area_ha"] / total_area
    grouped["cell_share"] = grouped["cells"] / len(cells)
    return grouped.to_dict(orient="records")


def build_summary(
    paths: FramePaths,
    grid: EstateGrid,
    scan: dict[str, Any],
    cells: pd.DataFrame,
    blocks: pd.DataFrame,
    weights: dict[str, np.ndarray],
    grid_reconciliation: dict[str, Any],
    scan_validation: dict[str, Any],
    frame_validation: dict[str, Any],
    ecodistrict_validation: dict[str, Any],
    runtime_seconds: float,
    command: str,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_utc": utc_now(),
        "command": command,
        "runtime_seconds": runtime_seconds,
        "labels": LABELS,
        "grid": {
            "authority": "ws4_estate_990m_block_grid",
            "block_pixels": BLOCK_PIXELS,
            "block_size_m": BLOCK_M,
            "pixel_size_m": PIXEL_M,
            "raster_width": grid.raster_width,
            "raster_height": grid.raster_height,
            "block_rows": grid.block_rows,
            "block_cols": grid.block_cols,
            "block_cells": grid.block_count,
            "ignored_edge_rows": grid.ignored_edge_rows,
            "ignored_edge_columns": grid.ignored_edge_columns,
            "crs": str(grid.crs),
        },
        "grid_reconciliation": grid_reconciliation,
        "inputs": {
            "cells": str(paths.cells_parquet),
            "blocks": str(paths.blocks_parquet),
            "node_lookup": str(paths.node_lookup_parquet),
            "estate_summary": str(paths.estate_summary_json),
            "ecostrat_gpkg": str(paths.ecostrat_gpkg),
            "area_weights_summary": str(paths.area_weights_summary_json),
            "ecodistrict_attribution_qa": str(paths.ecodistrict_qa_csv),
            "species_crosswalk": str(paths.crosswalk_csv),
            "species_rasters": [filename for _, filename in SPECIES_LAYERS],
            "landcover_raster": LANDCOVER_RASTER_NAME,
            "age_raster": AGE_RASTER_NAME,
        },
        "outputs": {
            "cells": str(paths.out_dir / "cells.parquet"),
            "blocks": str(paths.out_dir / "blocks.parquet"),
            "summary": str(paths.out_dir / "summary.json"),
            "report": str(paths.out_dir / "REPORT.md"),
        },
        "counts": {
            "cells": len(cells),
            "blocks": len(blocks),
            "provinces": int(cells["province"].nunique()),
            "tiles": int(cells["tile_id"].nunique()),
            "nodes": int(cells["node_index"].nunique()),
            "ecodistricts": int(cells.loc[cells["ecodistrict_id"] > 0, "ecodistrict_id"].nunique()),
            "curve_keys": int(cells["curve_key"].nunique()),
        },
        "areas": {
            "cell_area_ha": frame_validation["cell_area_ha"],
            "block_area_ha": frame_validation["block_area_ha"],
            "estate_area_ha": frame_validation["estate_area_ha"],
            "species_allocated_area_ha": frame_validation["species_allocated_area_ha"],
            "unspecified_area_ha": frame_validation["unspecified_area_ha"],
            "qa_over100_area_ha": frame_validation["qa_over100_area_ha"],
            "uncovered_area_ha": frame_validation["uncovered_area_ha"],
        },
        "scan": {
            "counters": scan_validation["counters"],
            "invalid_species_pixels": int(scan["invalid_species_pixels"]),
            "quarantined_pixels": {
                "zero_species_pixels": int(weights["zero_species_pixels"].sum()),
                "over_100_pixels": int(weights["over_100_pixels"].sum()),
            },
        },
        "species": summarise_species(cells, weights),
        "weight_sources": summarise_weight_sources(cells),
        "ecodistrict_status": summarise_ecodistrict_status(cells),
        "ecodistrict_unassigned": {
            key: value
            for key, value in ecodistrict_validation.items()
            if key != "checks"
        },
        "by_province": summarise_groups(cells, "province"),
        "by_ecodistrict": summarise_groups(cells, "ecodistrict_id"),
        "by_tile": summarise_groups(cells, "tile_id", top=25),
        "validation": {
            "scan": scan_validation["checks"],
            "grid_reconciliation": grid_reconciliation["checks"],
            "frames": frame_validation["checks"],
            "ecodistrict": ecodistrict_validation["checks"],
        },
        "caveats": [
            (
                "Species shares are crown-closure composition normalised inside "
                "each 990 m block; they are not plot-based species inventories."
            ),
            (
                "No supply estimate is produced and no national total is "
                "published as a supply figure."
            ),
            (
                "Ecodistrict assignment uses the block centre; boundary and "
                "unassigned cells are flagged, never filled."
            ),
            (
                "Tile assignment uses the per-cell tile_id of the estate frame, "
                "not an ecodistrict centroid."
            ),
        ],
    }


def render_report(summary: dict[str, Any]) -> str:
    lines: list[str] = []
    add = lines.append
    add("# National block frame v1")
    add("")
    add(f"Generated {summary['generated_utc']} by `{summary['command']}`.")
    add("")
    add(
        "Evidence label: `model_estimate`. This frame is not a supply estimate, "
        "not policy grade, and changes no WS4 or chain artifact."
    )
    add("")
    add("## 1. Grid reconciliation")
    add("")
    reconciliation = summary["grid_reconciliation"]
    add("| grid | block rows | block cols | rule |")
    add("|---|---|---|---|")
    add(
        f"| WS4 estate (authoritative) | {reconciliation['estate_grid']['block_rows']} "
        f"| {reconciliation['estate_grid']['block_cols']} "
        f"| {reconciliation['estate_grid']['rule']} |"
    )
    add(
        f"| national area weights | {reconciliation['area_weights_grid']['block_rows']} "
        f"| {reconciliation['area_weights_grid']['block_cols']} "
        f"| {reconciliation['area_weights_grid']['rule']} |"
    )
    add("")
    add(
        f"Both grids share origin ({reconciliation['shared_origin']['x']}, "
        f"{reconciliation['shared_origin']['y']}) and a "
        f"{reconciliation['block_size_m']:.0f} m block, so the estate grid is a "
        "strict subset of the area-weights grid. The area-weights grid adds "
        f"{reconciliation['extra_area_weights_blocks']['rows']} block row and "
        f"{reconciliation['extra_area_weights_blocks']['cols']} block column of "
        "partial blocks covering "
        f"{reconciliation['edge_pixels']:,} edge pixels, of which "
        f"{reconciliation['edge_forest_pixels']:,} are forest "
        f"({reconciliation['edge_forest_area_ha']:.2f} ha)."
    )
    add("")
    add("## 2. Counts and areas")
    add("")
    counts = summary["counts"]
    areas = summary["areas"]
    add("| quantity | value |")
    add("|---|---|")
    add(f"| cells | {counts['cells']:,} |")
    add(f"| blocks | {counts['blocks']:,} |")
    add(f"| provinces | {counts['provinces']} |")
    add(f"| tiles | {counts['tiles']} |")
    add(f"| nodes | {counts['nodes']:,} |")
    add(f"| ecodistricts | {counts['ecodistricts']} |")
    add(f"| cell area (ha) | {areas['cell_area_ha']:,.2f} |")
    add(f"| block area (ha) | {areas['block_area_ha']:,.2f} |")
    add(f"| estate area (ha) | {areas['estate_area_ha']:,.2f} |")
    add(f"| species allocated area (ha) | {areas['species_allocated_area_ha']:,.2f} |")
    add(f"| UNSPECIFIED area (ha) | {areas['unspecified_area_ha']:,.2f} |")
    add(f"| QA_OVER100 area (ha) | {areas['qa_over100_area_ha']:,.2f} |")
    add(f"| uncovered area (ha) | {areas['uncovered_area_ha']:,.6f} |")
    add("")
    add("## 3. Species shares")
    add("")
    add("| SCANFI class | species area (ha) | share of forest area | crown-closure area (ha) | cells with share > 0 |")
    add("|---|---|---|---|---|")
    for row in summary["species"]:
        add(
            f"| {row['scanfi_class']} | {row['species_area_ha']:,.2f} | "
            f"{row['share_of_forest_area']:.6f} | {row['crown_closure_area_ha']:,.2f} | "
            f"{row['cells_with_positive_share']:,} |"
        )
    add("")
    add("## 4. Weight source and fallback")
    add("")
    add("| weight source | cells | cell share | area (ha) | area share |")
    add("|---|---|---|---|---|")
    for row in summary["weight_sources"]:
        add(
            f"| {row['weight_source']} | {row['cells']:,} | {row['cell_share']:.6f} | "
            f"{row['area_ha']:,.2f} | {row['area_share']:.6f} |"
        )
    add("")
    add("## 5. Ecodistrict assignment")
    add("")
    add("| status | cells | area (ha) |")
    add("|---|---|---|")
    for row in summary["ecodistrict_status"]:
        add(f"| {row['ecodistrict_status']} | {row['cells']:,} | {row['area_ha']:,.2f} |")
    add("")
    unassigned = summary["ecodistrict_unassigned"]
    add(
        "Unassigned cells are never filled. The nearest ecodistrict block lies a "
        f"median {unassigned['nearest_fill_distance_blocks']['median']:.1f} blocks "
        f"away (p90 {unassigned['nearest_fill_distance_blocks']['p90']:.1f}, max "
        f"{unassigned['nearest_fill_distance_blocks']['max']:.1f} blocks = "
        f"{unassigned['nearest_fill_distance_blocks']['max_m'] / 1000:.0f} km); a "
        "nearest-neighbour fill would introduce "
        f"{unassigned['nearest_fill_would_introduce_ecodistricts']} ecodistricts "
        f"into {unassigned['unassigned_cells']:,} cells "
        f"({unassigned['unassigned_area_ha']:,.2f} ha)."
    )
    add("")
    add("## 6. Counts by province")
    add("")
    add("| province | cells | area (ha) | species area (ha) | fallback area (ha) |")
    add("|---|---|---|---|---|")
    for row in summary["by_province"]:
        add(
            f"| {row['province']} | {row['cells']:,} | {row['area_ha']:,.2f} | "
            f"{row['species_area_ha']:,.2f} | {row['fallback_area_ha']:,.2f} |"
        )
    add("")
    add("## 7. Validation")
    add("")
    add("| check | result | detail |")
    add("|---|---|---|")
    for group in ("scan", "grid_reconciliation", "frames", "ecodistrict"):
        for check in summary["validation"][group]:
            detail = json.dumps(check["detail"], sort_keys=True)
            if len(detail) > 160:
                detail = detail[:157] + "..."
            add(
                f"| {group}.{check['check']} | {'PASS' if check['passed'] else 'FAIL'} | "
                f"`{detail}` |"
            )
    add("")
    add("## 8. Caveats")
    add("")
    for caveat in summary["caveats"]:
        add(f"- {caveat}")
    add("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Entry point.
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root",
        type=Path,
        default=REPO_ROOT / "data",
        help="Root of the data submodule checkout holding the estate and rasters.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory; defaults to the national_block_frame_v1 assortment.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=min(16, os.cpu_count() or 1),
        help="Strip workers for the raster scan.",
    )
    parser.add_argument(
        "--strip-block-rows",
        type=int,
        default=16,
        help="Block rows per scan strip.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.workers <= 0:
        raise FrameBuildError("--workers must be positive")
    if args.strip_block_rows <= 0:
        raise FrameBuildError("--strip-block-rows must be positive")
    started = time.perf_counter()
    command = " ".join(["python", *sys.argv])

    paths = FramePaths.from_args(args.data_root.resolve(), args.out_dir)
    estate_summary = load_json(paths.estate_summary_json)
    area_weights_summary = load_json(paths.area_weights_summary_json)
    grid = load_estate_grid(paths, estate_summary)
    log(
        f"estate grid {grid.block_rows} x {grid.block_cols} blocks "
        f"({grid.pixel_width} x {grid.pixel_height} pixels, "
        f"{grid.ignored_edge_rows} edge rows, {grid.ignored_edge_columns} edge cols)"
    )

    cells = load_cell_frame(paths, estate_summary, grid)
    blocks = load_block_frame(paths, estate_summary)
    log(f"cell frame {len(cells):,} cells, block table {len(blocks):,} blocks")

    tasks = build_strip_tasks(cells, grid, args.strip_block_rows)
    log(f"scanning {len(tasks)} strips with {args.workers} workers")
    scan = run_scan(tasks, paths, grid, args.workers)

    scan_validation = validate_scan_counters(scan, estate_summary, grid)
    edge = scan_ignored_edge(paths, grid)
    grid_reconciliation = reconcile_grids(scan, edge, area_weights_summary, grid)

    weights = compute_species_weights(scan, cells)
    sources = resolve_weight_sources(cells, weights)
    ecodistrict_table = build_ecodistrict_tables(paths, grid)
    ecodistrict = attach_ecodistrict_attributes(cells, scan, ecodistrict_table)

    cell_frame = build_cell_frame(cells, weights, sources, ecodistrict)
    block_frame = build_block_frame(cell_frame, blocks, weights)
    frame_validation = validate_frames(cell_frame, block_frame, weights, estate_summary)
    block_ecodistricts = rasterize_block_ecodistricts(paths, grid)
    ecodistrict_validation = validate_ecodistrict_assignment(
        cell_frame, block_ecodistricts, paths
    )

    runtime = time.perf_counter() - started
    summary = build_summary(
        paths=paths,
        grid=grid,
        scan=scan,
        cells=cell_frame,
        blocks=block_frame,
        weights=weights,
        grid_reconciliation=grid_reconciliation,
        scan_validation=scan_validation,
        frame_validation=frame_validation,
        ecodistrict_validation=ecodistrict_validation,
        runtime_seconds=runtime,
        command=command,
    )

    failures = [
        check
        for group in summary["validation"].values()
        for check in group
        if not check["passed"]
    ]
    if failures:
        for check in failures:
            log(f"FAILED {check['check']}: {json.dumps(check['detail'], sort_keys=True)}")
        raise FrameBuildError(f"{len(failures)} validation checks failed")

    paths.out_dir.mkdir(parents=True, exist_ok=True)
    cell_frame.to_parquet(paths.out_dir / "cells.parquet", index=False)
    block_frame.to_parquet(paths.out_dir / "blocks.parquet", index=False)
    with (paths.out_dir / "summary.json").open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True, default=str)
        handle.write("\n")
    (paths.out_dir / "REPORT.md").write_text(render_report(summary), encoding="utf-8")
    log(f"wrote {paths.out_dir} in {time.perf_counter() - started:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
