#!/usr/bin/env python3
"""Build a stratified SCANFI 2025 pixel sample for QC.

The sample is the input to a separate biomass-to-volume inversion/validation.
It samples 30 m SCANFI pixels inside RSYC 150 km tile polygons clipped to the
Quebec provincial boundary.  Candidate points are drawn uniformly from each tile
bounding box and retained only when their pixel centre is inside the tile and
QC polygon.  Forest pixels are binned by 10-year age class; up to 12 pixels
are retained per tile x age bin.

Outputs (all under tmp/scanfi_2025/, which is gitignored):
    scanfi_2025_qc_sample.csv
    sample_summary.json
    REPORT.md
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import warnings
from datetime import UTC, datetime
from pathlib import Path

# rasterio 1.5 with NumPy 2.5 emits a harmless shape-assignment deprecation
# warning on every window read; the read result is correct.
warnings.filterwarnings(
    "ignore",
    message="Setting the shape on a NumPy array has been deprecated",
    category=DeprecationWarning,
)

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds

# ---------------------------------------------------------------------------
# Fixed configuration
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
SCANFI_DIR = REPO_ROOT / "data" / "raw" / "scanfi" / "v2"
OUT_DIR = REPO_ROOT / "tmp" / "scanfi_2025"

AGE_RASTER = SCANFI_DIR / "SCANFI_age_median_2025_v2_20260119.tif"
BIOMASS_RASTER = SCANFI_DIR / "SCANFI_att_biomass_2025_v2_20260119.tif"
LANDCOVER_RASTER = SCANFI_DIR / "SCANFI_att_nfiLandcover_2025_v2_20260119.tif"

# Alphabetical order, matching the filenames.
SPECIES = (
    "balsamFir",
    "blackSpruce",
    "broadleaf",
    "douglasFir",
    "jackPine",
    "lodgepolePine",
    "otherConiferous",
    "ponderosaPine",
    "tamarack",
    "whiteRedPine",
)
SPECIES_RASTERS = {
    name: SCANFI_DIR / f"SCANFI_spsCC_{name}_2025_v2_20260119.tif"
    for name in SPECIES
}

TILES_PATH = REPO_ROOT / "data" / "raw" / "national" / "rsyc" / "RSYC_tiles.gpkg"
ECOSTRAT_PATH = REPO_ROOT / "data" / "raw" / "national" / "rsyc" / "RSYC_ecostrat.gpkg"
QC_BOUNDARY_PATH = (
    REPO_ROOT / "data" / "raw" / "boundaries" / "canada_adm1_geoboundaries_simplified.geojson"
)

SEED = 20261128
MAX_PER_TILE_AGE_BIN = 12
AGE_MIN, AGE_MAX = 1, 250
AGE_BIN_WIDTH = 10
AGE_BIN_COUNT = (AGE_MAX - AGE_MIN + 1) // AGE_BIN_WIDTH + (
    1 if (AGE_MAX - AGE_MIN + 1) % AGE_BIN_WIDTH else 0
)
FOREST_LANDCOVER = (5, 6, 7)

CANDIDATE_BATCH = 50_000
CANDIDATE_CAP_PER_TILE = 2_000_000

AGE_NODATA = -32768
BIOMASS_NODATA = -32768
LANDCOVER_NODATA = 255
SPECIES_NODATA = 255

RASTER_LAYERS = {
    "age": (AGE_RASTER, "years", "median stand age"),
    "biomass": (BIOMASS_RASTER, "t/ha", "aboveground biomass"),
    "landcover": (LANDCOVER_RASTER, "class", "NFI landcover class"),
    **{
        f"species_{name}": (path, "percent", f"{name} crown closure")
        for name, path in SPECIES_RASTERS.items()
    },
}


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def age_bin_index(age: np.ndarray) -> np.ndarray:
    """Return zero-based 10-year bin index for ages 1..250."""
    return (age.astype(np.int16) - AGE_MIN) // AGE_BIN_WIDTH


def age_bin_label(index: int) -> str:
    low = AGE_MIN + index * AGE_BIN_WIDTH
    high = min(low + AGE_BIN_WIDTH - 1, AGE_MAX)
    return f"{low}-{high}"


def raster_record(dataset: rasterio.DatasetReader, path: Path, units: str, variable: str) -> dict:
    return {
        "path": str(path.relative_to(REPO_ROOT)),
        "variable": variable,
        "dtype": dataset.dtypes[0],
        "width": dataset.width,
        "height": dataset.height,
        "resolution_m": list(dataset.res),
        "crs_wkt": dataset.crs.to_wkt(),
        "crs_proj4": dataset.crs.to_proj4(),
        "epsg": dataset.crs.to_epsg(),
        "transform": list(dataset.transform)[:6],
        "bounds": list(dataset.bounds),
        "nodata": dataset.nodata,
        "compression": dataset.profile.get("compress"),
        "block_shape": list(dataset.block_shapes[0]),
        "units_documented": units,
        "units_embedded": dataset.tags().get("units"),
    }


def build_window(dataset: rasterio.DatasetReader, bounds: tuple[float, float, float, float]) -> Window | None:
    """Integer pixel window covering bounds, clipped to the raster extent."""
    raw = from_bounds(*bounds, transform=dataset.transform)
    col_off = max(0, math.floor(raw.col_off))
    row_off = max(0, math.floor(raw.row_off))
    col_end = min(dataset.width, math.ceil(raw.col_off + raw.width))
    row_end = min(dataset.height, math.ceil(raw.row_off + raw.height))
    if col_end <= col_off or row_end <= row_off:
        return None
    return Window(col_off, row_off, col_end - col_off, row_end - row_off)


def choose_candidates(
    *,
    rng: np.random.Generator,
    valid_flat: np.ndarray,
    age_flat: np.ndarray,
    window_height: int,
    window_width: int,
    available_per_bin: np.ndarray,
    cap: int,
    batch_size: int,
) -> tuple[list[int], np.ndarray, int, int]:
    """Draw random pixels until every feasible bin holds 12 or the cap is hit.

    Returns (selected flat indices, selected counts per bin, attempts,
    accepted_valid_candidates).
    """
    selected: list[int] = []
    selected_set: set[int] = set()
    counts = np.zeros(AGE_BIN_COUNT, dtype=np.int64)
    targets = np.minimum(available_per_bin, MAX_PER_TILE_AGE_BIN)
    feasible = targets > 0
    attempts = 0
    accepted = 0

    while attempts < cap:
        if np.all(counts[feasible] >= targets[feasible]):
            break
        n_draw = min(batch_size, cap - attempts)
        rows = rng.integers(0, window_height, size=n_draw, dtype=np.int64)
        cols = rng.integers(0, window_width, size=n_draw, dtype=np.int64)
        flat = rows * window_width + cols
        keep = valid_flat[flat]
        valid_candidates = flat[keep]
        accepted += int(valid_candidates.size)

        for index in valid_candidates:
            flat_index = int(index)
            if flat_index in selected_set:
                continue
            bin_index = int(age_bin_index(age_flat[flat_index]))
            if counts[bin_index] >= targets[bin_index]:
                continue
            selected.append(flat_index)
            selected_set.add(flat_index)
            counts[bin_index] += 1
        attempts += int(n_draw)

    return selected, counts, attempts, accepted


def normalise_species(raw: np.ndarray) -> tuple[str, dict[str, float] | None]:
    """Normalise one raw crown-closure vector to percentages summing to 100.

    Returns ("species_unknown", None) when any layer is nodata or all values
    are zero.  Otherwise returns the top species and a 1-decimal percentage
    vector whose values sum exactly to 100.0 (largest-remainder rounding).
    """
    if np.any(raw == SPECIES_NODATA):
        return "species_unknown", None
    total = int(raw.sum())
    if total <= 0:
        return "species_unknown", None

    scaled = raw.astype(np.float64) / total * 1000.0
    tenths = np.floor(scaled).astype(np.int64)
    remainder = scaled - tenths
    shortfall = 1000 - int(tenths.sum())
    if shortfall:
        order = np.argsort(-remainder, kind="stable")
        tenths[order[:shortfall]] += 1

    percentages = {name: float(tenths[i]) / 10.0 for i, name in enumerate(SPECIES)}
    top = min(SPECIES, key=lambda name: (-percentages[name], name))
    return top, percentages


def write_atomic(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def write_json_atomic(path: Path, payload: dict) -> None:
    write_atomic(path, json.dumps(payload, indent=2, sort_keys=False) + "\n")


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def load_inputs() -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, rasterio.CRS]:
    with rasterio.open(LANDCOVER_RASTER) as dataset:
        raster_crs = dataset.crs

    qc_all = gpd.read_file(QC_BOUNDARY_PATH)
    qc = qc_all[qc_all["shapeName"] == "Quebec"].copy()
    if len(qc) != 1:
        raise RuntimeError(f"expected one Quebec feature, found {len(qc)}")
    qc = qc.to_crs(raster_crs)
    if not qc.geometry.is_valid.all():
        from shapely import make_valid

        qc["geometry"] = qc.geometry.apply(make_valid)
    if qc.geometry.is_empty.any() or not qc.geometry.is_valid.all():
        raise RuntimeError("QC boundary geometry is invalid after reprojection")

    tiles = gpd.read_file(TILES_PATH).to_crs(raster_crs)
    qc_union = qc.geometry.iloc[0]
    hit_indices = tiles.sindex.query(qc_union, predicate="intersects")
    qc_tiles = tiles.iloc[hit_indices].sort_values("TileID").reset_index(drop=True)
    if qc_tiles.empty:
        raise RuntimeError("no RSYC tiles intersect Quebec")

    ecozones = gpd.read_file(ECOSTRAT_PATH, layer="ecozones")
    return qc_tiles, qc, ecozones, raster_crs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-tiles", type=int, default=None, help="debug: limit tiles")
    parser.add_argument("--tile-ids", default=None, help="debug: comma-separated tile IDs")
    parser.add_argument("--cap", type=int, default=CANDIDATE_CAP_PER_TILE)
    args = parser.parse_args()

    started = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tiles, qc, ecozones, raster_crs = load_inputs()
    if args.max_tiles is not None:
        tiles = tiles.head(args.max_tiles).copy()
    if args.tile_ids:
        wanted = {value.strip() for value in args.tile_ids.split(",") if value.strip()}
        tiles = tiles[tiles["TileID"].isin(wanted)].copy()

    print(f"[{utc_now()}] QC-intersecting RSYC tiles: {len(tiles)}", flush=True)

    # Open every raster once and verify the common grid.
    datasets: dict[str, rasterio.DatasetReader] = {}
    metadata: dict[str, dict] = {}
    try:
        for key, (path, units, variable) in RASTER_LAYERS.items():
            dataset = rasterio.open(path)
            datasets[key] = dataset
            metadata[key] = raster_record(dataset, path, units, variable)

        reference = metadata["age"]
        alignment = {}
        for key, record in metadata.items():
            alignment[key] = {
                "same_crs": record["crs_wkt"] == reference["crs_wkt"],
                "same_transform": record["transform"] == reference["transform"],
                "same_shape": (record["width"], record["height"])
                == (reference["width"], reference["height"]),
            }
        if not all(all(flags.values()) for flags in alignment.values()):
            raise RuntimeError("SCANFI layers do not share the same 30 m grid")

        print(
            f"[{utc_now()}] grid OK: {reference['width']}x{reference['height']} "
            f"at {reference['resolution_m'][0]} m, custom NAD83 Lambert",
            flush=True,
        )

        rng = np.random.default_rng(SEED)
        rows_out: list[dict] = []
        tile_summaries: dict[str, dict] = {}
        total_by_bin = np.zeros(AGE_BIN_COUNT, dtype=np.int64)
        available_by_bin = np.zeros(AGE_BIN_COUNT, dtype=np.int64)

        for tile_number, tile in enumerate(tiles.itertuples(index=False), start=1):
            tile_id = str(tile.TileID)
            geometry = tile.geometry
            window = build_window(datasets["landcover"], geometry.bounds)
            if window is None:
                tile_summaries[tile_id] = {
                    "window": None,
                    "pixel_counts": {"inside_qc_and_tile": 0},
                    "bins": {},
                    "selected": 0,
                }
                continue

            age = datasets["age"].read(1, window=window)
            biomass = datasets["biomass"].read(1, window=window)
            landcover = datasets["landcover"].read(1, window=window)
            transform = datasets["landcover"].window_transform(window)
            out_shape = age.shape

            tile_mask = geometry_mask(
                [geometry], out_shape=out_shape, transform=transform, invert=True
            )
            qc_mask = geometry_mask(
                [qc.geometry.iloc[0]], out_shape=out_shape, transform=transform, invert=True
            )
            inside = tile_mask & qc_mask

            forest = (
                (landcover == FOREST_LANDCOVER[0])
                | (landcover == FOREST_LANDCOVER[1])
                | (landcover == FOREST_LANDCOVER[2])
            )
            age_ok = (age >= AGE_MIN) & (age <= AGE_MAX)
            biomass_ok = biomass > 0
            valid = inside & forest & age_ok & biomass_ok

            # Mutually exclusive pixel accounting (priority order).
            accounted = np.zeros(out_shape, dtype=np.int64)
            pixel_counts = {"window_pixels": int(age.size)}
            pixel_counts["outside_qc_or_tile"] = int(age.size - inside.sum())
            accounted += ~inside

            landcover_nodata = inside & (landcover == LANDCOVER_NODATA)
            pixel_counts["landcover_nodata"] = int(landcover_nodata.sum())
            accounted += landcover_nodata

            nonforest = inside & ~landcover_nodata & ~forest
            pixel_counts["nonforest_landcover"] = int(nonforest.sum())
            accounted += nonforest

            age_nodata = inside & forest & (age == AGE_NODATA)
            pixel_counts["age_nodata"] = int(age_nodata.sum())
            accounted += age_nodata

            age_out_of_range = inside & forest & ~age_nodata & (age < AGE_MIN)
            age_out_of_range |= inside & forest & ~age_nodata & (age > AGE_MAX)
            pixel_counts["age_out_of_range"] = int(age_out_of_range.sum())
            accounted += age_out_of_range

            biomass_nodata = inside & forest & age_ok & (biomass == BIOMASS_NODATA)
            pixel_counts["biomass_nodata"] = int(biomass_nodata.sum())
            accounted += biomass_nodata

            biomass_nonpositive = inside & forest & age_ok & ~biomass_nodata & (biomass <= 0)
            pixel_counts["biomass_nonpositive"] = int(biomass_nonpositive.sum())
            accounted += biomass_nonpositive

            pixel_counts["valid_forest"] = int(valid.sum())
            pixel_counts["invalid_total"] = int(age.size - valid.sum())
            accounted += valid
            if int(accounted.sum()) != age.size:
                raise RuntimeError(
                    f"{tile_id}: pixel accounting mismatch "
                    f"({int(accounted.sum())} != {age.size})"
                )

            valid_flat = np.ascontiguousarray(valid).ravel()
            age_flat = age.ravel()
            available = np.bincount(
                age_bin_index(age_flat[np.flatnonzero(valid_flat)]),
                minlength=AGE_BIN_COUNT,
            ).astype(np.int64)

            selected, selected_counts, attempts, accepted = choose_candidates(
                rng=rng,
                valid_flat=valid_flat,
                age_flat=age_flat,
                window_height=out_shape[0],
                window_width=out_shape[1],
                available_per_bin=available,
                cap=args.cap,
                batch_size=CANDIDATE_BATCH,
            )

            rows = np.array(selected, dtype=np.int64) // out_shape[1]
            cols = np.array(selected, dtype=np.int64) % out_shape[1]
            global_rows = rows + int(window.row_off)
            global_cols = cols + int(window.col_off)
            xs = (
                transform.c
                + (cols + 0.5) * transform.a
                + (rows + 0.5) * transform.b
            )
            ys = (
                transform.f
                + (cols + 0.5) * transform.d
                + (rows + 0.5) * transform.e
            )

            for position, flat_index in enumerate(selected):
                flat_index = int(flat_index)
                bin_index = int(age_bin_index(age_flat[flat_index]))
                rows_out.append(
                    {
                        "tile_id": tile_id,
                        "age": int(age_flat[flat_index]),
                        "age_bin": age_bin_label(bin_index),
                        "biomass_t_ha": int(biomass.ravel()[flat_index]),
                        "landcover": int(landcover.ravel()[flat_index]),
                        "row": int(global_rows[position]),
                        "col": int(global_cols[position]),
                        "x": float(xs[position]),
                        "y": float(ys[position]),
                    }
                )

            bins = {}
            for bin_index in range(AGE_BIN_COUNT):
                bins[age_bin_label(bin_index)] = {
                    "available": int(available[bin_index]),
                    "target": int(min(available[bin_index], MAX_PER_TILE_AGE_BIN)),
                    "selected": int(selected_counts[bin_index]),
                }
            total_by_bin += selected_counts
            available_by_bin += available
            target_total = int(np.minimum(available, MAX_PER_TILE_AGE_BIN).sum())
            if pixel_counts["valid_forest"] == 0:
                sampling_status = "no_valid_pixels"
            elif int(selected_counts.sum()) >= target_total:
                sampling_status = "complete"
            elif attempts >= args.cap:
                sampling_status = "cap_reached"
            else:
                sampling_status = "stopped_early"
            tile_summaries[tile_id] = {
                "qc_tile_overlap_km2_approx": round(float(inside.sum()) * 900.0 / 1e6, 3),
                "window": {
                    "col_off": int(window.col_off),
                    "row_off": int(window.row_off),
                    "width": int(window.width),
                    "height": int(window.height),
                },
                "candidate_attempts": attempts,
                "candidate_accepts_valid_forest": accepted,
                "sampling_status": sampling_status,
                "target_total": target_total,
                "pixel_counts": pixel_counts,
                "bins": bins,
                "empty_bins": [
                    age_bin_label(i) for i in range(AGE_BIN_COUNT) if available[i] == 0
                ],
                "underfilled_bins": [
                    age_bin_label(i)
                    for i in range(AGE_BIN_COUNT)
                    if 0 < min(available[i], MAX_PER_TILE_AGE_BIN)
                    and selected_counts[i] < min(available[i], MAX_PER_TILE_AGE_BIN)
                ],
                "selected": int(selected_counts.sum()),
            }
            print(
                f"[{utc_now()}] {tile_number:02d}/{len(tiles)} {tile_id}: "
                f"valid={pixel_counts['valid_forest']:,} attempts={attempts:,} "
                f"selected={int(selected_counts.sum())} "
                f"empty_bins={len(tile_summaries[tile_id]['empty_bins'])} "
                f"underfilled={len(tile_summaries[tile_id]['underfilled_bins'])} "
                f"({time.time() - started:.1f}s)",
                flush=True,
            )

        if not rows_out:
            raise RuntimeError("no pixels were selected; refusing to write empty sample")

        sample = pd.DataFrame(rows_out)

        # Sample the ten species layers only at selected pixel centres.
        print(f"[{utc_now()}] sampling species at {len(sample)} pixels", flush=True)
        coordinates = list(zip(sample["x"].to_numpy(), sample["y"].to_numpy()))
        raw_species = np.empty((len(sample), len(SPECIES)), dtype=np.uint8)
        for column, name in enumerate(SPECIES):
            dataset = datasets[f"species_{name}"]
            raw_species[:, column] = np.fromiter(
                (values[0] for values in dataset.sample(coordinates)),
                dtype=np.uint8,
                count=len(sample),
            )

        species_top: list[str] = []
        species_pct: list[str | None] = []
        unknown = 0
        for raw in raw_species:
            top, percentages = normalise_species(raw)
            species_top.append(top)
            if percentages is None:
                unknown += 1
                species_pct.append(None)
            else:
                species_pct.append(json.dumps(percentages, separators=(",", ":"), sort_keys=True))
        sample["species_top"] = species_top
        sample["species_pct"] = species_pct

        # Ecozone join in the native RSYC CRS.
        print(f"[{utc_now()}] joining ecozones", flush=True)
        points = gpd.GeoDataFrame(
            sample[["tile_id"]].copy(),
            geometry=gpd.points_from_xy(sample["x"], sample["y"]),
            crs=raster_crs,
        ).to_crs(3978)
        joined = gpd.sjoin(
            points,
            ecozones[["ecozone", "geometry"]],
            how="left",
            predicate="intersects",
        )
        duplicate_points = int(joined.index.duplicated().sum())
        joined = joined[~joined.index.duplicated(keep="first")]
        sample["ecozone"] = joined["ecozone"].fillna("unknown").to_numpy()
        sample["province"] = "QC"

        sample = sample.sort_values(["tile_id", "age", "row", "col"]).reset_index(drop=True)
        output_columns = [
            "tile_id",
            "age",
            "age_bin",
            "biomass_t_ha",
            "landcover",
            "species_top",
            "species_pct",
            "ecozone",
            "province",
            "x",
            "y",
            "row",
            "col",
        ]
        sample = sample[output_columns]
        sample["x"] = sample["x"].round(3)
        sample["y"] = sample["y"].round(3)

        csv_path = OUT_DIR / "scanfi_2025_qc_sample.csv"
        temporary_csv = csv_path.with_suffix(".csv.tmp")
        sample.to_csv(temporary_csv, index=False)
        os.replace(temporary_csv, csv_path)

        # ------------------------------------------------------------------
        # Summary JSON
        # ------------------------------------------------------------------
        species_top_counts = sample["species_top"].value_counts().sort_index().to_dict()
        ecozone_counts = sample["ecozone"].value_counts().sort_index().to_dict()
        age_counts = sample["age"].describe().to_dict()
        biomass_counts = sample["biomass_t_ha"].describe().to_dict()

        summary = {
            "generated_utc": utc_now(),
            "seed": SEED,
            "method": {
                "design": (
                    "Uniform random candidate pixels within each RSYC tile bounding "
                    "box; pixel-centre point-in-polygon retained candidates inside "
                    "tile AND British Columbia; forest pixels binned by 10-year age; "
                    "first up to 12 accepted pixels per tile x bin retained."
                ),
                "candidate_batch": CANDIDATE_BATCH,
                "candidate_cap_per_tile": args.cap,
                "age_range": [AGE_MIN, AGE_MAX],
                "age_bin_width": AGE_BIN_WIDTH,
                "max_per_tile_age_bin": MAX_PER_TILE_AGE_BIN,
                "target_per_tile_age_bin": "min(12, available valid pixels)",
                "area_weighted": False,
                "design_note": (
                    "The sample is stratified by tile x age bin with up to 12 "
                    "pixels per cell. It is not an area-weighted random sample "
                    "of QC; apply SCANFI pixel-area weights for population "
                    "inference."
                ),
                "forest_landcover_classes": list(FOREST_LANDCOVER),
                "species_normalisation": (
                    "Ten crown-closure layers divided by their sum and expressed "
                    "as percentages summing to 100.0 (largest-remainder rounding "
                    "to 0.1 percentage point). Any nodata species value or an "
                    "all-zero vector yields species_unknown."
                ),
            },
            "raster_metadata": metadata,
            "grid_alignment": {
                "all_layers_aligned": True,
                "checked_layers": len(metadata),
                "detail": alignment,
            },
            "ecozone_source": {
                "path": str(ECOSTRAT_PATH.relative_to(REPO_ROOT)),
                "layer": "ecozones",
                "crs": "EPSG:3978",
                "features": len(ecozones),
                "licence": "Open Government Licence - Canada",
                "upstream": (
                    "https://open.canada.ca/data/dataset/"
                    "3ef8e8a9-8d05-4fea-a8bf-7f5023d2b6e1"
                ),
                "attribution": (
                    "Contains information licensed under the Open Government "
                    "Licence - Canada."
                ),
                "note": (
                    "Agriculture and Agri-Food Canada National Ecological Framework "
                    "ecozones as redistributed with RSYC v20260923. The layer covers "
                    "the 12 forested ecozones used by RSYC; points outside those "
                    "polygons are marked unknown."
                ),
            },
            "tiles_requested": len(tiles),
            "tiles_with_sample": int(sample["tile_id"].nunique()),
            "sample_size": len(sample),
            "totals_by_age_bin": {
                age_bin_label(i): {
                    "selected": int(total_by_bin[i]),
                    "available_valid_pixels": int(available_by_bin[i]),
                }
                for i in range(AGE_BIN_COUNT)
            },
            "species_top_counts": {str(k): int(v) for k, v in species_top_counts.items()},
            "species_unknown": int(unknown),
            "species_duplicate_sjoin_points": duplicate_points,
            "ecozone_counts": {str(k): int(v) for k, v in ecozone_counts.items()},
            "age_summary": {k: float(v) for k, v in age_counts.items()},
            "biomass_summary": {k: float(v) for k, v in biomass_counts.items()},
            "tiles": tile_summaries,
            "runtime_seconds": round(time.time() - started, 1),
        }
        summary_path = OUT_DIR / "sample_summary.json"
        write_json_atomic(summary_path, summary)

        # ------------------------------------------------------------------
        # REPORT.md
        # ------------------------------------------------------------------
        report_lines = [
            "# SCANFI 2025 QC pixel sample",
            "",
            f"Generated: {summary['generated_utc']}  ",
            f"Seed: `{SEED}`  ",
            "Script: `tmp/scanfi_2025/build_qc_sample.py`  ",
            f"Runtime: {summary['runtime_seconds']} s",
            "",
            "## Purpose and scope",
            "",
            "This sample supports a separate aboveground-biomass to volume inversion",
            "and validation. The 30 m SCANFI layers are **not** used as a volume",
            "source; aboveground biomass (t/ha) is the model input. The sample covers",
            "QC forest pixels inside RSYC 150 km tiles and carries age, biomass,",
            "landcover, species composition, and ecozone.",
            "",
            "## Inputs and grid",
            "",
            "| Layer | Role | NoData | dtype | Units |",
            "|---|---|---:|---|---|",
        ]
        for key, record in metadata.items():
            report_lines.append(
                f"| `{Path(record['path']).name}` | {record['variable']} | "
                f"{record['nodata']} | {record['dtype']} | {record['units_documented']} |"
            )
        report_lines += [
            "",
            (
                f"All {len(metadata)} layers share one grid: "
                f"{reference['width']} x {reference['height']} pixels, "
                f"{reference['resolution_m'][0]} m x {reference['resolution_m'][1]} m, "
                "north-up transform with origin "
                f"({reference['transform'][2]}, {reference['transform'][5]})."
            ),
            "",
            "The embedded CRS is a custom NAD83 Lambert Conformal Conic",
            "(`+proj=lcc +lat_0=0 +lon_0=-95 +lat_1=49 +lat_2=77`), which has no",
            "EPSG code and is **not** EPSG:3978. RSYC tiles, the QC boundary, and",
            "the ecozones were reprojected to this raster CRS before masking or",
            "joining. No layer embeds a units tag; units above follow the SCANFI v2",
            "data dictionary and the task specification.",
            "",
            "In the CSV, `x` and `y` are pixel-centre coordinates in this SCANFI",
            "raster CRS (metres); `row` and `col` are zero-based global indices in",
            "the 178400 x 119100 grid. Ecozones were joined in EPSG:3978.",
            "",
            "## Method",
            "",
            "1. Selected the RSYC tiles whose polygons intersect the QC boundary",
            f"   ({len(tiles)} tiles).",
            "2. For each tile, read age, biomass, and landcover windows covering the",
            "   tile bounding box, and rasterised the tile polygon and QC polygon at",
            "   30 m (pixel-centre rule).",
            "3. Drew uniform random candidate pixels in the tile window (seed",
            f"   `{SEED}`, batches of {CANDIDATE_BATCH:,}, cap",
            f"   {args.cap:,} candidates per tile).",
            "4. Accepted candidates whose pixel centre was inside both the tile and",
            "   QC, with landcover in {5, 6, 7}, age 1-250 years, and biomass > 0;",
            "   NoData values were excluded.",
            "5. Binned accepted pixels into 10-year age bins and retained the first",
            f"   up to {MAX_PER_TILE_AGE_BIN} accepted pixels per tile x bin (or all",
            "   available pixels when a bin holds fewer than 12). Sampling stopped",
            "   early when every feasible bin reached its target, or at the attempt",
            "   cap.",
            "6. Sampled the ten species crown-closure layers at retained pixel",
            "   centres. Values were normalised to percentages summing to 100.0. An",
            "   all-zero vector or any species NoData value is `species_unknown`.",
            "7. Joined retained points to the RSYC `ecozones` layer (EPSG:3978) and",
            "   set `province = QC`.",
            "",
            "## Sample counts",
            "",
            f"- Total retained pixels: **{len(sample):,}**",
            f"- Tiles with at least one pixel: **{summary['tiles_with_sample']} / {len(tiles)}**",
            f"- Species unknown: **{unknown:,}**",
            f"- Ecozone unknown: **{int((sample['ecozone'] == 'unknown').sum()):,}**",
            f"- Age range: {int(sample['age'].min())}-{int(sample['age'].max())} years",
            (
                f"- Biomass range: {int(sample['biomass_t_ha'].min())}-"
                f"{int(sample['biomass_t_ha'].max())} t/ha"
            ),
            "",
            "### Selected pixels by age bin (all tiles)",
            "",
            "| Age bin | Selected | Available valid pixels |",
            "|---|---:|---:|",
        ]
        for i in range(AGE_BIN_COUNT):
            report_lines.append(
                f"| {age_bin_label(i)} | {int(total_by_bin[i]):,} | "
                f"{int(available_by_bin[i]):,} |"
            )
        report_lines += [
            "",
            "### Per-tile summary",
            "",
            "| Tile | QC overlap km2 (approx) | Valid forest px | Attempts | Selected | Empty bins | Underfilled bins | Status |",
            "|---|---:|---:|---:|---:|---|---|---|",
        ]
        for tile_id, info in tile_summaries.items():
            if info.get("window") is None:
                report_lines.append(f"| {tile_id} | 0 | 0 | 0 | 0 | all | all | no_window |")
                continue
            report_lines.append(
                f"| {tile_id} | {info['qc_tile_overlap_km2_approx']:.1f} | "
                f"{info['pixel_counts']['valid_forest']:,} | "
                f"{info['candidate_attempts']:,} | {info['selected']} | "
                f"{len(info['empty_bins'])} | {len(info['underfilled_bins'])} | "
                f"{info['sampling_status']} |"
            )
        report_lines += [
            "",
            "### Tile x age-bin matrix (selected pixels)",
            "",
            "Columns are 10-year age bins. The same counts, with available pixel",
            "counts and per-bin targets, are in `sample_summary.json` under",
            "`tiles.<tile_id>.bins`.",
            "",
            "```",
            "tile  " + " ".join(f"{age_bin_label(i):>7}" for i in range(AGE_BIN_COUNT)),
        ]
        for tile_id, info in tile_summaries.items():
            if info.get("window") is None:
                values = [0] * AGE_BIN_COUNT
            else:
                values = [
                    info["bins"][age_bin_label(i)]["selected"]
                    for i in range(AGE_BIN_COUNT)
                ]
            report_lines.append(
                f"{tile_id:<5} " + " ".join(f"{value:>7d}" for value in values)
            )
        report_lines += [
            "```",
            "",
            "### Species composition",
            "",
            "| Top species | Pixels |",
            "|---|---:|",
        ]
        for name, count in species_top_counts.items():
            report_lines.append(f"| {name} | {int(count):,} |")
        report_lines += [
            "",
            "`species_pct` in the CSV is a compact JSON object with all ten",
            "normalised percentages. Equality of percentages is broken",
            "alphabetically for `species_top`.",
            "",
            "### Ecozone coverage",
            "",
            "| Ecozone | Pixels |",
            "|---|---:|",
        ]
        for name, count in ecozone_counts.items():
            report_lines.append(f"| {name} | {int(count):,} |")
        report_lines += [
            "",
            "Ecozone source: RSYC `RSYC_ecostrat.gpkg`, layer `ecozones`,",
            "EPSG:3978, 12 forested ecozones. Licence: Open Government Licence -",
            "Canada; source Agriculture and Agri-Food Canada, National Ecological",
            "Framework (https://open.canada.ca/data/dataset/",
            "3ef8e8a9-8d05-4fea-a8bf-7f5023d2b6e1). Attribution: Contains",
            "information licensed under the Open Government Licence - Canada.",
            "Points outside the 12 ecozone polygons are marked `unknown`; no",
            "ecozone was imputed.",
            "",
            "## Caveats",
            "",
            "- SCANFI is a modelled, wall-to-wall product, not ground-plot data.",
            "  The sample characterises the SCANFI surface used by the inversion;",
            "  it is not an independent validation dataset.",
            "- The design is stratified by tile x age bin (up to 12 pixels per",
            "  cell), not an area-weighted random sample of QC. Use SCANFI pixel",
            "  area weights for population inference.",
            "- Age is SCANFI median stand age. Biomass is SCANFI aboveground",
            "  biomass (t/ha). Neither is a volume observation.",
            "- Candidate sampling uses pixel centres; edge pixels whose centre falls",
            "  outside the simplified QC boundary or the reprojected RSYC tile are",
            "  excluded. Consequently overlap areas in the table are approximate.",
            "- The QC boundary is the simplified GeoBoundaries ADM1 polygon; coastal",
            "  and international edge pixels may differ slightly from the legal",
            "  boundary.",
            "- Species crown closure is normalised to relative composition. A",
            "  `species_unknown` row has a valid forest pixel but no usable",
            "  composition; percentages were not imputed.",
            "- The RSYC ecozone layer contains only the 12 forested ecozones used by",
            "  the RSYC models. Any retained pixel outside those polygons is marked",
            "  `unknown`.",
            "- Tiles with little QC overlap or little forest may hit the candidate",
            "  cap before every age bin reaches 12; underfilled and empty bins are",
            "  reported per tile.",
            "",
        ]
        write_atomic(OUT_DIR / "REPORT.md", "\n".join(report_lines))

        # Console output required by the task.
        print()
        print("Selected counts by tile and age bin")
        header = "tile  " + " ".join(f"{age_bin_label(i):>7}" for i in range(AGE_BIN_COUNT))
        print(header)
        for tile_id, info in tile_summaries.items():
            if info.get("window") is None:
                values = [0] * AGE_BIN_COUNT
            else:
                values = [info["bins"][age_bin_label(i)]["selected"] for i in range(AGE_BIN_COUNT)]
            print(f"{tile_id:<5} " + " ".join(f"{v:>7d}" for v in values))
        print()
        print("Selected totals by age bin")
        for i in range(AGE_BIN_COUNT):
            print(f"  {age_bin_label(i):>7}: {int(total_by_bin[i]):,}")
        print()
        print(f"TOTAL SAMPLE SIZE: {len(sample):,} pixels")
        print(f"CSV: {csv_path}")
        print(f"Summary: {summary_path}")
        print(f"Report: {OUT_DIR / 'REPORT.md'}")
        return 0
    finally:
        for dataset in datasets.values():
            dataset.close()


if __name__ == "__main__":
    sys.exit(main())
