"""Build a national SCANFI 2025 forest-pixel sample and invert biomass.

Target domain
-------------
The 13 provinces and territories that have RSYC curves, restricted to the
RSYC 150 km tile grid and the 12 forested ecozones in ``RSYC_ecostrat.gpkg``.
A province ``unknown`` ecozone frame is sampled as an out-of-domain audit so
the report can show forest pixels that fall outside the RSYC ecozone domain;
those rows carry ``ecozone = unknown`` and are never inverted.

Design
------
Candidates are drawn uniformly by area inside each province x ecozone frame
(plus one unknown-ecozone frame per province).  Up to ``--max-per-stratum``
(default 8) forest pixels are retained per province x ecozone x 10-year age
stratum.  Candidate draw counts scale with that cap so the denser sample can
actually fill the strata; they are deliberately bounded, and the "available"
counts in the summary are observed valid candidates in the draw, not a full
raster census.  That distinction is recorded in every output.

The inversion is a model estimate, not a measured volume.  Merchantable and
total live-tree volume are kept in separate columns from separate model
stages; neither is derived from the other by a fixed ratio.

Outputs (default names in this directory):
    scanfi_2025_national_sample.csv
    sample_summary.json
    REPORT.md

Use ``--output PATH`` to write a differently named CSV (for example the
30-per-stratum comparison sample); summary and report names are derived from
that stem.

Run:
    /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/.venv/bin/python \
        -m workflows.national.biomass.build_national_sample \
        --max-per-stratum 30 \
        --output /srv/shared-data/gep/jupyterhub16-projects/tmp/scanfi_national/scanfi_2025_national_sample_30.csv
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import warnings
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

warnings.filterwarnings(
    "ignore",
    message="Setting the shape on a NumPy array has been deprecated",
    category=DeprecationWarning,
)

REPO_ROOT = Path(
    os.environ.get(
        "CLEWS_REPO_ROOT",
        "/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh",
    )
).resolve()
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry.base import BaseGeometry  # noqa: E402
from workflows.national.biomass.scanfi_inversion import (  # noqa: E402
    SPECIES_MAP,
    build_inversion_rows,
    load_ecozone_lookup,
)

from workflows.national.biomass.national_inversion import (  # noqa: E402
    invert_sample_rows,
    model_support_matrix,
)

# ---------------------------------------------------------------------------
# Fixed configuration
# ---------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE
DEFAULT_OUTPUT = HERE / "scanfi_2025_national_sample.csv"
SCANFI_DIR = REPO_ROOT / "data" / "raw" / "scanfi" / "v2"

AGE_RASTER = SCANFI_DIR / "SCANFI_age_median_2025_v2_20260119.tif"
BIOMASS_RASTER = SCANFI_DIR / "SCANFI_att_biomass_2025_v2_20260119.tif"
LANDCOVER_RASTER = SCANFI_DIR / "SCANFI_att_nfiLandcover_2025_v2_20260119.tif"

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
ECOSTRAT_PATH = (
    REPO_ROOT / "data" / "raw" / "national" / "rsyc" / "RSYC_ecostrat.gpkg"
)
BOUNDARY_PATH = (
    REPO_ROOT
    / "data"
    / "raw"
    / "boundaries"
    / "canada_adm1_geoboundaries_simplified.geojson"
)

FRAME_CRS = "EPSG:3978"
SEED = 20261129
DEFAULT_MAX_PER_STRATUM = 8
AGE_MIN, AGE_MAX = 1, 250
AGE_BIN_WIDTH = 10
AGE_BIN_COUNT = (AGE_MAX - AGE_MIN + 1) // AGE_BIN_WIDTH + (
    1 if (AGE_MAX - AGE_MIN + 1) % AGE_BIN_WIDTH else 0
)
FOREST_LANDCOVER = (5, 6, 7)

# Base draw budget for the original 8-per-stratum design.  The budget grows
# with the requested cap (up to the documented ceiling) because a 30-pixel
# stratum needs more candidate forest pixels than an 8-pixel stratum.
INITIAL_DRAWS_PER_FRAME = 4_000
EXTRA_DRAWS_PER_FRAME = 4_000
MAX_DRAWS_PER_FRAME = 8_000
UNKNOWN_INITIAL_DRAWS = 1_500
UNKNOWN_EXTRA_DRAWS = 1_500
UNKNOWN_MAX_DRAWS = 3_000
DRAW_BUDGET_CEILING = 10_000
UNKNOWN_DRAW_BUDGET_CEILING = 4_000
MIN_FRAME_AREA_KM2 = 1.0
MIN_UNKNOWN_FRAME_AREA_KM2 = 100.0

AGE_NODATA = -32768
BIOMASS_NODATA = -32768
LANDCOVER_NODATA = 255
SPECIES_NODATA = 255

PROVINCE_NAMES = {
    "Newfoundland and Labrador": "NL",
    "Prince Edward Island": "PE",
    "Nova Scotia": "NS",
    "New Brunswick": "NB",
    "Quebec": "QC",
    "Ontario": "ON",
    "Manitoba": "MB",
    "Saskatchewan": "SK",
    "Alberta": "AB",
    "British Columbia": "BC",
    "Yukon": "YT",
    "Northwest Territories": "NT",
    "Nunavut": "NU",
}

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
# Dataclasses and small pure helpers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Frame:
    """A sampling frame: one province intersected with one ecozone."""

    frame_id: str
    province: str
    ecozone: str
    ecozone_code: int | None
    area_km2: float
    geometry_3978: BaseGeometry
    geometry_raster: BaseGeometry
    is_unknown_ecozone: bool


@dataclass(frozen=True)
class DrawBudget:
    """Candidate draw counts for one frame type and stratum cap."""

    initial: int
    extra: int
    maximum: int


def scale_draw_budget(max_per_stratum: int, *, unknown: bool) -> DrawBudget:
    """Scale the base 8-pixel draw budget with the requested stratum cap.

    The scale is linear in the cap but capped at a documented ceiling so a
    dense run cannot silently become an unbounded raster scan.
    """
    if max_per_stratum < 1:
        raise ValueError("max_per_stratum must be positive")
    scale = max(1.0, max_per_stratum / DEFAULT_MAX_PER_STRATUM)
    if unknown:
        initial = min(
            UNKNOWN_DRAW_BUDGET_CEILING,
            round(UNKNOWN_INITIAL_DRAWS * scale),
        )
        extra = min(
            UNKNOWN_DRAW_BUDGET_CEILING,
            round(UNKNOWN_EXTRA_DRAWS * scale),
        )
    else:
        initial = min(
            DRAW_BUDGET_CEILING, round(INITIAL_DRAWS_PER_FRAME * scale)
        )
        extra = min(
            DRAW_BUDGET_CEILING, round(EXTRA_DRAWS_PER_FRAME * scale)
        )
    return DrawBudget(initial=initial, extra=extra, maximum=initial + extra)


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def age_bin_index(age: np.ndarray) -> np.ndarray:
    return (age.astype(np.int16) - AGE_MIN) // AGE_BIN_WIDTH


def age_bin_label(index: int) -> str:
    low = AGE_MIN + index * AGE_BIN_WIDTH
    high = min(low + AGE_BIN_WIDTH - 1, AGE_MAX)
    return f"{low}-{high}"


def age_bin_label_for_age(age: int) -> str:
    if not AGE_MIN <= age <= AGE_MAX:
        raise ValueError(f"age outside {AGE_MIN}-{AGE_MAX}: {age}")
    return age_bin_label((age - AGE_MIN) // AGE_BIN_WIDTH)


def polygonal(geometry: BaseGeometry) -> BaseGeometry:
    """Return only polygonal parts of a possibly mixed geometry."""
    if geometry.is_empty:
        return geometry
    if geometry.geom_type in ("Polygon", "MultiPolygon"):
        return geometry
    parts = [
        part
        for part in shapely.get_parts(geometry)
        if part.geom_type in ("Polygon", "MultiPolygon") and not part.is_empty
    ]
    return shapely.union_all(parts) if parts else shapely.Polygon()


def raster_record(
    dataset: rasterio.DatasetReader, path: Path, units: str, variable: str
) -> dict[str, Any]:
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


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_atomic(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    write_atomic(
        path,
        json.dumps(_json_safe(payload), indent=2, sort_keys=False) + "\n",
    )


def companion_paths(csv_path: Path) -> tuple[Path, Path]:
    """Return (summary, report) paths derived from the sample CSV name.

    The default sample keeps the historical names; a suffixed sample such as
    ``..._30.csv`` writes ``sample_summary_30.json`` and ``REPORT_30.md`` so
    the 8-per-stratum and 30-per-stratum runs can coexist.
    """
    prefix = "scanfi_2025_national_sample"
    stem = csv_path.stem
    tag = stem[len(prefix) :].lstrip("_") if stem.startswith(prefix) else stem
    if tag:
        return (
            csv_path.with_name(f"sample_summary_{tag}.json"),
            csv_path.with_name(f"REPORT_{tag}.md"),
        )
    return (
        csv_path.with_name("sample_summary.json"),
        csv_path.with_name("REPORT.md"),
    )


def normalise_species(raw: np.ndarray) -> tuple[str, dict[str, float] | None]:
    """Normalise one crown-closure vector to percentages summing to 100."""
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

    percentages = {
        name: float(tenths[i]) / 10.0 for i, name in enumerate(SPECIES)
    }
    top = min(SPECIES, key=lambda name: (-percentages[name], name))
    return top, percentages


# ---------------------------------------------------------------------------
# Input loading and frame construction
# ---------------------------------------------------------------------------


def load_inputs() -> tuple[
    gpd.GeoDataFrame,
    gpd.GeoDataFrame,
    gpd.GeoDataFrame,
    gpd.GeoDataFrame,
]:
    with rasterio.open(LANDCOVER_RASTER) as dataset:
        raster_crs = dataset.crs

    provinces = gpd.read_file(BOUNDARY_PATH).to_crs(FRAME_CRS)
    provinces["geometry"] = provinces.geometry.make_valid()
    provinces["geometry"] = provinces.geometry.map(polygonal)
    missing = sorted(
        set(provinces["shapeName"]).difference(PROVINCE_NAMES)
    )
    if missing:
        raise RuntimeError(
            "boundary file has unmapped province names: " + ", ".join(missing)
        )
    provinces["province"] = provinces["shapeName"].map(PROVINCE_NAMES)
    if provinces["province"].duplicated().any():
        raise RuntimeError("duplicate province codes in boundary file")

    ecozones = gpd.read_file(ECOSTRAT_PATH, layer="ecozones")
    if ecozones.crs is None:
        raise RuntimeError("RSYC ecozones layer has no CRS")
    ecozones = ecozones.to_crs(FRAME_CRS)
    ecozones["geometry"] = ecozones.geometry.make_valid()
    ecozones["geometry"] = ecozones.geometry.map(polygonal)
    if not ecozones.geometry.is_valid.all():
        raise RuntimeError("RSYC ecozones layer is invalid after make_valid")

    tiles = gpd.read_file(TILES_PATH).to_crs(FRAME_CRS)
    tiles["geometry"] = tiles.geometry.make_valid()
    tiles["geometry"] = tiles.geometry.map(polygonal)
    if not tiles.geometry.is_valid.all():
        raise RuntimeError("RSYC tiles layer is invalid after make_valid")

    return provinces, ecozones, tiles, raster_crs


def build_frames(
    provinces: gpd.GeoDataFrame,
    ecozones: gpd.GeoDataFrame,
    tiles: gpd.GeoDataFrame,
    raster_crs: rasterio.CRS,
) -> tuple[list[Frame], dict[str, Any]]:
    tile_union = tiles.geometry.union_all()
    ecozone_union = ecozones.geometry.union_all()
    frames: list[Frame] = []
    excluded = {"named_slivers": [], "unknown_slivers": []}

    for _, province_row in provinces.iterrows():
        province_code = str(province_row["province"])
        province_geometry = province_row.geometry
        for _, ecozone_row in ecozones.iterrows():
            intersection = polygonal(
                province_geometry.intersection(ecozone_row.geometry).intersection(
                    tile_union
                )
            )
            area_km2 = intersection.area / 1e6
            if area_km2 < MIN_FRAME_AREA_KM2:
                excluded["named_slivers"].append(
                    (
                        province_code,
                        str(ecozone_row["ecozone"]),
                        round(area_km2, 6),
                    )
                )
                continue
            frames.append(
                Frame(
                    frame_id=f"{province_code}|{ecozone_row['ecozone']}",
                    province=province_code,
                    ecozone=str(ecozone_row["ecozone"]),
                    ecozone_code=int(ecozone_row["ecozone_id"]),
                    area_km2=area_km2,
                    geometry_3978=intersection,
                    geometry_raster=intersection,
                    is_unknown_ecozone=False,
                )
            )

        residual = polygonal(
            province_geometry.intersection(tile_union).difference(ecozone_union)
        )
        residual_area = residual.area / 1e6
        if residual_area < MIN_UNKNOWN_FRAME_AREA_KM2:
            excluded["unknown_slivers"].append(
                (province_code, round(residual_area, 3))
            )
            continue
        frames.append(
            Frame(
                frame_id=f"{province_code}|unknown",
                province=province_code,
                ecozone="unknown",
                ecozone_code=None,
                area_km2=residual_area,
                geometry_3978=residual,
                geometry_raster=residual,
                is_unknown_ecozone=True,
            )
        )

    if not frames:
        raise RuntimeError("no province x ecozone frames intersect the tile grid")

    reprojected: list[Frame] = []
    for frame in frames:
        raster_geometry = polygonal(
            gpd.GeoSeries([frame.geometry_3978], crs=FRAME_CRS)
            .to_crs(raster_crs)
            .iloc[0]
        )
        if raster_geometry.is_empty:
            raise RuntimeError(f"{frame.frame_id}: empty geometry after reprojection")
        reprojected.append(
            Frame(
                frame_id=frame.frame_id,
                province=frame.province,
                ecozone=frame.ecozone,
                ecozone_code=frame.ecozone_code,
                area_km2=frame.area_km2,
                geometry_3978=frame.geometry_3978,
                geometry_raster=raster_geometry,
                is_unknown_ecozone=frame.is_unknown_ecozone,
            )
        )
    return reprojected, excluded


# ---------------------------------------------------------------------------
# Raster sampling
# ---------------------------------------------------------------------------


def draw_uniform_points(
    geometry: BaseGeometry, count: int, rng: np.random.Generator
) -> np.ndarray:
    if count <= 0 or geometry.is_empty:
        return np.empty((0, 2), dtype=np.float64)
    multipoint = (
        gpd.GeoSeries([geometry], crs=None)
        .sample_points(count, rng=rng)
        .iloc[0]
    )
    return np.array(
        [(point.x, point.y) for point in multipoint.geoms], dtype=np.float64
    )


def raster_rows_cols(
    transform: Any, xs: np.ndarray, ys: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    inverse = ~transform
    cols_float, rows_float = inverse * (xs, ys)
    return (
        np.floor(rows_float).astype(np.int64),
        np.floor(cols_float).astype(np.int64),
    )


def sample_sorted(
    dataset: rasterio.DatasetReader,
    xs: np.ndarray,
    ys: np.ndarray,
    order: np.ndarray,
) -> np.ndarray:
    coordinates = [(float(xs[i]), float(ys[i])) for i in order]
    return np.fromiter(
        (values[0] for values in dataset.sample(coordinates)),
        dtype=dataset.dtypes[0],
        count=len(order),
    )


def evaluate_candidates(
    frame: Frame,
    datasets: dict[str, rasterio.DatasetReader],
    xs: np.ndarray,
    ys: np.ndarray,
) -> dict[str, Any]:
    """Read the three filter layers and return valid forest candidates."""
    reference = datasets["landcover"]
    rows, cols = raster_rows_cols(reference.transform, xs, ys)
    inside = (
        (rows >= 0)
        & (rows < reference.height)
        & (cols >= 0)
        & (cols < reference.width)
    )
    counts: Counter[str] = Counter()
    counts["drawn"] = int(len(xs))
    counts["outside_raster"] = int((~inside).sum())

    if not inside.any():
        empty = np.empty(0, dtype=np.int64)
        return {
            "age": np.empty(0, dtype=np.int16),
            "biomass": np.empty(0, dtype=np.int16),
            "landcover": np.empty(0, dtype=np.uint8),
            "rows": empty,
            "cols": empty,
            "x": np.empty(0, dtype=np.float64),
            "y": np.empty(0, dtype=np.float64),
            "valid": np.empty(0, dtype=bool),
            "bin_index": empty,
            "pixel_counts": dict(counts),
        }

    xs_inside = xs[inside]
    ys_inside = ys[inside]
    rows_inside = rows[inside]
    cols_inside = cols[inside]
    order = np.lexsort((cols_inside, rows_inside))

    landcover_sorted = sample_sorted(
        datasets["landcover"], xs_inside, ys_inside, order
    )
    landcover = np.empty(len(order), dtype=landcover_sorted.dtype)
    landcover[order] = landcover_sorted

    landcover_nodata = landcover == LANDCOVER_NODATA
    forest = (
        (landcover == FOREST_LANDCOVER[0])
        | (landcover == FOREST_LANDCOVER[1])
        | (landcover == FOREST_LANDCOVER[2])
    )

    age_sorted = sample_sorted(datasets["age"], xs_inside, ys_inside, order)
    age = np.empty(len(order), dtype=age_sorted.dtype)
    age[order] = age_sorted

    biomass_sorted = sample_sorted(
        datasets["biomass"], xs_inside, ys_inside, order
    )
    biomass = np.empty(len(order), dtype=biomass_sorted.dtype)
    biomass[order] = biomass_sorted

    counts["landcover_nodata"] = int(landcover_nodata.sum())
    counts["nonforest_landcover"] = int((~landcover_nodata & ~forest).sum())
    age_nodata = forest & (age == AGE_NODATA)
    counts["age_nodata"] = int(age_nodata.sum())
    age_out = forest & ~age_nodata & ((age < AGE_MIN) | (age > AGE_MAX))
    counts["age_out_of_range"] = int(age_out.sum())
    age_ok = forest & ~age_nodata & (age >= AGE_MIN) & (age <= AGE_MAX)
    biomass_nodata = age_ok & (biomass == BIOMASS_NODATA)
    counts["biomass_nodata"] = int(biomass_nodata.sum())
    biomass_nonpositive = (
        age_ok & ~biomass_nodata & (biomass <= 0)
    )
    counts["biomass_nonpositive"] = int(biomass_nonpositive.sum())
    valid = age_ok & ~biomass_nodata & (biomass > 0)
    counts["valid_forest"] = int(valid.sum())
    counts["invalid_total"] = int(len(age) - valid.sum())

    if int(sum(counts[key] for key in (
        "outside_raster",
        "landcover_nodata",
        "nonforest_landcover",
        "age_nodata",
        "age_out_of_range",
        "biomass_nodata",
        "biomass_nonpositive",
        "valid_forest",
    ))) != counts["drawn"]:
        raise RuntimeError(f"{frame.frame_id}: candidate accounting mismatch")

    bin_index = (
        age_bin_index(age)
        if len(age)
        else np.empty(0, dtype=np.int64)
    )
    return {
        "age": age,
        "biomass": biomass,
        "landcover": landcover,
        "rows": rows_inside,
        "cols": cols_inside,
        "x": xs_inside,
        "y": ys_inside,
        "valid": valid,
        "bin_index": bin_index.astype(np.int64),
        "pixel_counts": dict(counts),
    }


def combine_batches(batches: list[dict[str, Any]]) -> dict[str, Any]:
    if not batches:
        raise RuntimeError("no candidate batches")
    counts: Counter[str] = Counter()
    for batch in batches:
        counts.update(batch["pixel_counts"])
    return {
        key: np.concatenate([batch[key] for batch in batches])
        for key in ("age", "biomass", "landcover", "rows", "cols", "x", "y", "valid", "bin_index")
    } | {"pixel_counts": dict(counts)}


def unique_available(
    rows: np.ndarray, cols: np.ndarray, valid: np.ndarray, bin_index: np.ndarray, width: int
) -> np.ndarray:
    available = np.zeros(AGE_BIN_COUNT, dtype=np.int64)
    for bin_value in range(AGE_BIN_COUNT):
        selected = np.flatnonzero(valid & (bin_index == bin_value))
        if selected.size == 0:
            continue
        keys = rows[selected] * width + cols[selected]
        available[bin_value] = np.unique(keys).size
    return available


def select_pixels(
    candidates: dict[str, Any],
    width: int,
    rng: np.random.Generator,
    max_per_stratum: int,
) -> tuple[list[int], np.ndarray]:
    selected: list[int] = []
    selected_per_bin = np.zeros(AGE_BIN_COUNT, dtype=np.int64)
    for bin_value in range(AGE_BIN_COUNT):
        indices = np.flatnonzero(
            candidates["valid"] & (candidates["bin_index"] == bin_value)
        )
        if indices.size == 0:
            continue
        keys = (
            candidates["rows"][indices].astype(np.int64) * width
            + candidates["cols"][indices].astype(np.int64)
        )
        _, first = np.unique(keys, return_index=True)
        indices = indices[first]
        if indices.size > max_per_stratum:
            indices = rng.choice(indices, size=max_per_stratum, replace=False)
        selected.extend(int(index) for index in indices)
        selected_per_bin[bin_value] = len(indices)
    return selected, selected_per_bin


def sample_frame(
    frame: Frame,
    datasets: dict[str, rasterio.DatasetReader],
    rng: np.random.Generator,
    *,
    max_per_stratum: int = DEFAULT_MAX_PER_STRATUM,
    budget: DrawBudget | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Sample one frame under an explicit per-stratum cap and draw budget."""
    if budget is None:
        budget = scale_draw_budget(
            max_per_stratum, unknown=frame.is_unknown_ecozone
        )

    batches: list[dict[str, Any]] = []
    draws = 0
    while draws < budget.maximum:
        count = min(
            budget.initial if draws == 0 else budget.extra,
            budget.maximum - draws,
        )
        if count <= 0:
            break
        points = draw_uniform_points(frame.geometry_raster, count, rng)
        if points.size == 0:
            break
        batches.append(
            evaluate_candidates(frame, datasets, points[:, 0], points[:, 1])
        )
        draws += len(points)
        combined = combine_batches(batches)
        available = unique_available(
            combined["rows"],
            combined["cols"],
            combined["valid"],
            combined["bin_index"],
            datasets["landcover"].width,
        )
        scarce = (available > 0) & (available < max_per_stratum)
        if draws >= budget.initial and not scarce.any():
            break

    if not batches:
        return [], {
            "frame_id": frame.frame_id,
            "province": frame.province,
            "ecozone": frame.ecozone,
            "ecozone_code": frame.ecozone_code,
            "area_km2": round(frame.area_km2, 3),
            "draws": 0,
            "draw_budget": {
                "initial": budget.initial,
                "extra": budget.extra,
                "maximum": budget.maximum,
            },
            "max_per_stratum": max_per_stratum,
            "pixel_counts": {"drawn": 0, "valid_forest": 0},
            "bins": {},
            "selected": 0,
            "empty_bins": [age_bin_label(i) for i in range(AGE_BIN_COUNT)],
            "underfilled_bins": [age_bin_label(i) for i in range(AGE_BIN_COUNT)],
            "status": "no_candidates",
        }

    candidates = combine_batches(batches)
    width = datasets["landcover"].width
    available = unique_available(
        candidates["rows"],
        candidates["cols"],
        candidates["valid"],
        candidates["bin_index"],
        width,
    )
    selected, selected_per_bin = select_pixels(
        candidates, width, rng, max_per_stratum
    )

    records: list[dict[str, Any]] = []
    transform = datasets["landcover"].transform
    for index in selected:
        row = int(candidates["rows"][index])
        col = int(candidates["cols"][index])
        x = float(
            transform.c
            + (col + 0.5) * transform.a
            + (row + 0.5) * transform.b
        )
        y = float(
            transform.f
            + (col + 0.5) * transform.d
            + (row + 0.5) * transform.e
        )
        age = int(candidates["age"][index])
        records.append(
            {
                "frame_id": frame.frame_id,
                "province_frame": frame.province,
                "ecozone_frame": frame.ecozone,
                "ecozone_code_frame": frame.ecozone_code,
                "age": age,
                "age_bin": age_bin_label_for_age(age),
                "biomass_t_ha": int(candidates["biomass"][index]),
                "landcover": int(candidates["landcover"][index]),
                "row": row,
                "col": col,
                "x": x,
                "y": y,
            }
        )

    bins: dict[str, dict[str, int]] = {}
    empty_bins: list[str] = []
    underfilled_bins: list[str] = []
    for bin_value in range(AGE_BIN_COUNT):
        label = age_bin_label(bin_value)
        bins[label] = {
            "available_observed": int(available[bin_value]),
            "selected": int(selected_per_bin[bin_value]),
        }
        if available[bin_value] == 0:
            empty_bins.append(label)
        elif selected_per_bin[bin_value] < max_per_stratum:
            underfilled_bins.append(label)

    if int(candidates["valid"].sum()) == 0:
        status = "no_valid_pixels"
    elif not underfilled_bins and not empty_bins:
        status = "complete"
    elif not underfilled_bins:
        status = "empty_bins_remain"
    elif draws >= budget.maximum:
        status = "draw_cap_reached"
    else:
        status = "underfilled"

    summary = {
        "frame_id": frame.frame_id,
        "province": frame.province,
        "ecozone": frame.ecozone,
        "ecozone_code": frame.ecozone_code,
        "area_km2": round(frame.area_km2, 3),
        "draws": draws,
        "draw_budget": {
            "initial": budget.initial,
            "extra": budget.extra,
            "maximum": budget.maximum,
        },
        "max_per_stratum": max_per_stratum,
        "candidate_batches": len(batches),
        "pixel_counts": candidates["pixel_counts"],
        "valid_forest_unique_pixels": int(
            sum(bins[label]["available_observed"] for label in bins)
        ),
        "bins": bins,
        "selected": len(records),
        "empty_bins": empty_bins,
        "underfilled_bins": underfilled_bins,
        "status": status,
    }
    return records, summary


# ---------------------------------------------------------------------------
# Species, labels, and inversion
# ---------------------------------------------------------------------------


def sample_species_values(
    sample: pd.DataFrame,
    datasets: dict[str, rasterio.DatasetReader],
) -> np.ndarray:
    xs = sample["x"].to_numpy(dtype=np.float64)
    ys = sample["y"].to_numpy(dtype=np.float64)
    rows, cols = raster_rows_cols(datasets["age"].transform, xs, ys)
    order = np.lexsort((cols, rows))
    raw = np.empty((len(sample), len(SPECIES)), dtype=np.uint8)
    for column, name in enumerate(SPECIES):
        values = sample_sorted(
            datasets[f"species_{name}"], xs, ys, order
        )
        unsorted = np.empty(len(order), dtype=values.dtype)
        unsorted[order] = values
        raw[:, column] = unsorted
    return raw


def attach_species(sample: pd.DataFrame, raw: np.ndarray) -> pd.DataFrame:
    tops: list[str] = []
    percentages: list[str | None] = []
    for vector in raw:
        top, pct = normalise_species(vector)
        tops.append(top)
        percentages.append(
            json.dumps(pct, separators=(",", ":"), sort_keys=True)
            if pct is not None
            else None
        )
    result = sample.copy()
    result["species_top"] = tops
    result["species_pct"] = percentages
    return result


def _preferred_join(
    points: gpd.GeoDataFrame,
    polygons: gpd.GeoDataFrame,
    output_columns: list[str],
    label_column: str,
) -> tuple[gpd.GeoDataFrame, int]:
    joined = gpd.sjoin(
        points,
        polygons[output_columns + ["geometry"]],
        how="left",
        predicate="intersects",
    )
    joined["_preferred"] = (
        joined[label_column] == joined[f"{label_column}_frame"]
    )
    duplicates = int(joined["point_id"].duplicated().sum())
    joined = joined.sort_values(
        ["point_id", "_preferred"], ascending=[True, False]
    ).drop_duplicates("point_id", keep="first")
    return joined.set_index("point_id"), duplicates


def join_labels(
    sample: pd.DataFrame,
    provinces: gpd.GeoDataFrame,
    ecozones: gpd.GeoDataFrame,
    tiles: gpd.GeoDataFrame,
    raster_crs: rasterio.CRS,
) -> tuple[pd.DataFrame, dict[str, int]]:
    points = gpd.GeoDataFrame(
        sample[["point_id", "province_frame", "ecozone_frame"]].copy(),
        geometry=gpd.points_from_xy(sample["x"], sample["y"]),
        crs=raster_crs,
    ).to_crs(FRAME_CRS)

    province_join, province_duplicates = _preferred_join(
        points,
        provinces[["province", "geometry"]],
        ["province"],
        "province",
    )

    ecozone_join, ecozone_duplicates = _preferred_join(
        points,
        ecozones[["ecozone", "ecozone_id", "geometry"]],
        ["ecozone", "ecozone_id"],
        "ecozone",
    )

    tile_join = gpd.sjoin(
        points,
        tiles[["TileID", "geometry"]],
        how="left",
        predicate="intersects",
    )
    tile_duplicates = int(tile_join["point_id"].duplicated().sum())
    tile_join = tile_join.drop_duplicates("point_id", keep="first").set_index(
        "point_id"
    )

    result = sample.copy()
    result["province_joined"] = province_join["province"].reindex(
        result["point_id"]
    ).to_numpy()
    result["ecozone_joined"] = ecozone_join["ecozone"].reindex(
        result["point_id"]
    ).to_numpy()
    result["ecozone_id_joined"] = ecozone_join["ecozone_id"].reindex(
        result["point_id"]
    ).to_numpy()
    result["tile_id"] = tile_join["TileID"].reindex(
        result["point_id"]
    ).to_numpy()

    counts = {
        "province_duplicate_join_points": province_duplicates,
        "ecozone_duplicate_join_points": ecozone_duplicates,
        "tile_duplicate_join_points": tile_duplicates,
        "province_missing_join": int(result["province_joined"].isna().sum()),
        "ecozone_missing_join": int(result["ecozone_joined"].isna().sum()),
        "tile_missing_join": int(result["tile_id"].isna().sum()),
        "province_relabelled": int(
            (
                result["province_joined"].notna()
                & (result["province_joined"] != result["province_frame"])
            ).sum()
        ),
        "ecozone_relabelled": int(
            (
                result["ecozone_joined"].notna()
                & (result["ecozone_joined"] != result["ecozone_frame"])
            ).sum()
        ),
    }
    return result, counts


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _check(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "passed": bool(passed), "detail": detail}


def validate_sample(
    sample: pd.DataFrame,
    *,
    frame_summaries: dict[str, dict[str, Any]],
    inversion_summary: dict[str, Any],
    ecozone_lookup: Any,
    provinces: gpd.GeoDataFrame,
    ecozones: gpd.GeoDataFrame,
    tiles: gpd.GeoDataFrame,
    join_counts: dict[str, int],
    bc_equivalence: dict[str, Any],
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    checks.append(
        _check(
            "sample_not_empty",
            len(sample) > 0,
            f"{len(sample)} rows",
        )
    )
    checks.append(
        _check(
            "unique_pixels",
            int(sample.duplicated(["row", "col"]).sum()) == 0,
            f"{int(sample.duplicated(['row', 'col']).sum())} duplicate row/col",
        )
    )
    checks.append(
        _check(
            "unique_coordinates",
            int(sample.duplicated(["x", "y"]).sum()) == 0,
            f"{int(sample.duplicated(['x', 'y']).sum())} duplicate x/y",
        )
    )

    key_columns = [
        "province",
        "tile_id",
        "age",
        "age_bin",
        "biomass_t_ha",
        "landcover",
        "species_top",
        "x",
        "y",
        "row",
        "col",
    ]
    key_nulls = {
        column: int(sample[column].isna().sum()) for column in key_columns
    }
    checks.append(
        _check(
            "key_fields_non_null",
            all(value == 0 for value in key_nulls.values()),
            json.dumps(key_nulls, sort_keys=True),
        )
    )
    checks.append(
        _check(
            "age_range",
            bool(sample["age"].between(AGE_MIN, AGE_MAX).all()),
            f"{int(sample['age'].min())}-{int(sample['age'].max())}",
        )
    )
    expected_bins = sample["age"].map(age_bin_label_for_age)
    checks.append(
        _check(
            "age_bin_labels",
            bool((expected_bins == sample["age_bin"]).all()),
            f"{int((expected_bins != sample['age_bin']).sum())} mismatches",
        )
    )
    checks.append(
        _check(
            "biomass_positive",
            bool((sample["biomass_t_ha"] > 0).all()),
            f"min {sample['biomass_t_ha'].min()}",
        )
    )
    checks.append(
        _check(
            "forest_landcover",
            bool(sample["landcover"].isin(FOREST_LANDCOVER).all()),
            f"classes {sorted(sample['landcover'].unique().tolist())}",
        )
    )

    parsed_pct = sample["species_pct"].map(
        lambda value: json.loads(value) if isinstance(value, str) and value else None
    )
    pct_sums = parsed_pct.map(
        lambda value: sum(value.values()) if value else None
    )
    non_null_sums = pct_sums.dropna()
    checks.append(
        _check(
            "species_pct_sums_100",
            bool(
                len(non_null_sums) == 0
                or (non_null_sums.sub(100.0).abs() <= 0.2).all()
            ),
            (
                f"{len(non_null_sums)} non-null; max deviation "
                f"{float(non_null_sums.sub(100.0).abs().max()):.6f}"
                if len(non_null_sums)
                else "no percentage rows"
            ),
        )
    )
    top_ok = True
    for top, parsed in zip(sample["species_top"], parsed_pct):
        if top == "species_unknown":
            top_ok = top_ok and parsed is None
        else:
            top_ok = top_ok and parsed is not None and parsed.get(top, 0) > 0
    checks.append(
        _check("species_top_matches_composition", top_ok, "top species share > 0")
    )

    ok_flags = sample["flags"].str.contains(r"(?:^|;)ok(?:;|$)", regex=True)
    merch_present = sample["vol_merch"].notna()
    total_present = sample["vol_total"].notna()
    checks.append(
        _check(
            "ok_rows_have_volumes",
            bool((merch_present == ok_flags).all() and (total_present == ok_flags).all()),
            f"{int(ok_flags.sum())} ok rows",
        )
    )
    ok_rows = sample[ok_flags]
    bounds_ok = bool(
        (ok_rows["vol_merch"] >= 0).all()
        and (ok_rows["vol_merch"] <= ok_rows["vol_total"] + 1e-9).all()
        and (ok_rows["vol_total"] <= 2000.0 + 1e-6).all()
    )
    checks.append(
        _check(
            "volume_bounds_and_order",
            bounds_ok,
            f"{len(ok_rows)} rows; merch<=total<=2000",
        )
    )

    allowed_provinces = set(PROVINCE_NAMES.values())
    checks.append(
        _check(
            "province_labels",
            set(sample["province"]).issubset(allowed_provinces),
            f"{sorted(sample['province'].unique().tolist())}",
        )
    )
    allowed_ecozones = set(ecozones["ecozone"].astype(str)).union({"unknown"})
    checks.append(
        _check(
            "ecozone_labels",
            set(sample["ecozone"]).issubset(allowed_ecozones),
            f"{sorted(sample['ecozone'].unique().tolist())}",
        )
    )
    checks.append(
        _check(
            "tile_labels",
            set(sample["tile_id"]).issubset(
                set(tiles["TileID"].astype(str))
            ),
            f"{sample['tile_id'].nunique()} unique tile ids",
        )
    )
    code_match = True
    for name, code in zip(sample["ecozone"], sample["ecozone_code"]):
        expected = ecozone_lookup.by_name.get(name)
        if expected is None:
            code_match = code_match and pd.isna(code)
        else:
            code_match = code_match and (not pd.isna(code)) and int(code) == expected
    checks.append(
        _check("ecozone_code_matches_lookup", code_match, "name -> code")
    )

    roundtrip = inversion_summary["round_trip_agb"]["max_abs_rel_error"]
    checks.append(
        _check(
            "inversion_round_trip",
            roundtrip is not None
            and roundtrip <= inversion_summary["round_trip_agb"]["tolerance"],
            f"max abs rel error {roundtrip!r}",
        )
    )
    checks.append(
        _check(
            "bc_equivalence",
            bool(bc_equivalence.get("passed", False)),
            bc_equivalence.get("detail", ""),
        )
    )
    checks.append(
        _check(
            "join_counts_reported",
            all(value >= 0 for value in join_counts.values()),
            json.dumps(join_counts, sort_keys=True),
        )
    )
    checks.append(
        _check(
            "frames_have_records",
            len(frame_summaries) > 0
            and any(info.get("selected", 0) > 0 for info in frame_summaries.values()),
            f"{sum(1 for info in frame_summaries.values() if info.get('selected', 0) > 0)}"
            f"/{len(frame_summaries)} frames selected",
        )
    )

    province_counts = {
        str(key): int(value)
        for key, value in sample["province"].value_counts().sort_index().items()
    }
    return {
        "all_passed": all(check["passed"] for check in checks),
        "checks": checks,
        "province_counts": province_counts,
        "targeted_provinces": sorted(PROVINCE_NAMES.values()),
        "province_coverage": {
            province: province_counts.get(province, 0)
            for province in sorted(PROVINCE_NAMES.values())
        },
    }


def check_bc_equivalence(
    sample: pd.DataFrame, ecozone_lookup: Any
) -> dict[str, Any]:
    """Compare the national wrapper with the BC-only inversion on BC rows."""
    bc_rows = sample[
        (sample["province"] == "BC")
        & sample["ecozone"].isin(ecozone_lookup.by_name)
        & sample["flags"].str.contains(r"(?:^|;)ok(?:;|$)", regex=True)
    ]
    if bc_rows.empty:
        return {
            "passed": True,
            "detail": "no BC rows available for equivalence check",
            "compared_rows": 0,
        }
    payload = []
    for record in bc_rows.to_dict("records"):
        payload.append(
            {
                "tile_id": str(record["tile_id"]),
                "age": str(record["age"]),
                "biomass_t_ha": str(record["biomass_t_ha"]),
                "species_top": str(record["species_top"]),
                "species_pct": str(record["species_pct"]),
                "ecozone": str(record["ecozone"]),
                "x": str(record["x"]),
                "y": str(record["y"]),
                "row": str(record["row"]),
                "col": str(record["col"]),
            }
        )
    original = build_inversion_rows(
        payload, ecozone_lookup, caps=True, strict=False
    )
    original_by_point = {(row.row, row.col): row for row in original.rows}
    merch_differences: list[float] = []
    total_differences: list[float] = []
    missing = 0
    for record in bc_rows.to_dict("records"):
        key = (int(record["row"]), int(record["col"]))
        reference = original_by_point.get(key)
        if reference is None:
            missing += 1
            continue
        merch_differences.append(
            abs(float(record["vol_merch"]) - float(reference.vol_merch))
        )
        total_differences.append(
            abs(float(record["vol_total"]) - float(reference.vol_total))
        )
    max_merch = max(merch_differences, default=None)
    max_total = max(total_differences, default=None)
    passed = (
        missing == 0
        and max_merch is not None
        and max_total is not None
        and max_merch <= 1e-9
        and max_total <= 1e-9
    )
    return {
        "passed": passed,
        "compared_rows": len(merch_differences),
        "bc_rows_in_sample": len(bc_rows),
        "missing_from_bc_reference": missing,
        "max_abs_diff_vol_merch": max_merch,
        "max_abs_diff_vol_total": max_total,
        "detail": (
            f"{len(merch_differences)} BC rows compared against "
            f"build_inversion_rows; max |diff| merch={max_merch}, "
            f"total={max_total}; missing={missing}"
        ),
    }


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _markdown_table(rows: list[list[Any]], header: list[str]) -> list[str]:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(["---"] * len(header)) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return lines


def build_report(
    *,
    sample: pd.DataFrame,
    summary: dict[str, Any],
    frame_summaries: dict[str, dict[str, Any]],
    inversion_summary: dict[str, Any],
    validation: dict[str, Any],
    metadata: dict[str, dict[str, Any]],
    excluded: dict[str, Any],
    species_support: dict[str, dict[str, dict[str, bool]]],
    runtime: float,
) -> str:
    reference = metadata["age"]
    max_per_stratum = int(summary["method"]["max_per_stratum"])
    draw_initial = int(summary["method"]["initial_draws_per_frame"])
    draw_extra = int(summary["method"]["extra_draws_per_frame"])
    lines: list[str] = [
        "# SCANFI 2025 national forest-pixel sample and biomass inversion",
        "",
        f"Generated: {summary['generated_utc']}  ",
        f"Seed: `{SEED}`  ",
        "Script: `tmp/scanfi_national/build_national_sample.py`  ",
        f"Runtime: {runtime} s",
        "",
        "## Purpose and scope",
        "",
        "This sample supports SCANFI 2025 level calibration for the RSYC",
        "biomass-to-volume transform. SCANFI aboveground biomass (t/ha) is the",
        "model input; the 30 m rasters are **not** a volume source. Every volume",
        "in the CSV is an inversion estimate, not a measured volume.",
        "",
        "The target domain is the 13 provinces and territories with RSYC curves,",
        "restricted to the RSYC 150 km tile grid and the 12 forested ecozones in",
        "`RSYC_ecostrat.gpkg`. A province-level `unknown` ecozone frame samples",
        "forest pixels outside those 12 ecozones; those rows are flagged and",
        "never inverted.",
        "",
        "## Inputs and grid",
        "",
    ]
    lines += _markdown_table(
        [
            [
                f"`{Path(record['path']).name}`",
                record["variable"],
                record["nodata"],
                record["dtype"],
                record["units_documented"],
            ]
            for record in metadata.values()
        ],
        ["Layer", "Role", "NoData", "dtype", "Units"],
    )
    lines += [
        "",
        (
            f"All {len(metadata)} layers share one grid: "
            f"{reference['width']} x {reference['height']} pixels, "
            f"{reference['resolution_m'][0]} m, north-up, origin "
            f"({reference['transform'][2]}, {reference['transform'][5]})."
        ),
        "",
        "The embedded CRS is a custom NAD83 Lambert Conformal Conic with no EPSG",
        "code. RSYC tiles, boundaries, and ecozones were reprojected to that CRS",
        "for candidate sampling; labels were joined independently in EPSG:3978.",
        "`x` and `y` in the CSV are pixel-centre coordinates in the SCANFI raster",
        "CRS; `row` and `col` are global zero-based raster indices.",
        "",
        "## Method",
        "",
        "1. Reprojected the simplified GeoBoundaries ADM1 provinces and the RSYC",
        "   ecozones to EPSG:3978, repaired invalid geometry with `make_valid`,",
        "   and built one sampling frame per province x ecozone intersection",
        f"   (>= {MIN_FRAME_AREA_KM2:g} km2) clipped to the RSYC tile union.",
        "2. Built one additional province `unknown` frame from province minus",
        "   ecozone union, clipped to the tile union, when at least",
        f"   {MIN_UNKNOWN_FRAME_AREA_KM2:g} km2 remained.",
        "3. Drew uniform-by-area candidate points inside each frame with",
        f"   `{SEED}`. Named frames used {draw_initial:,} initial draws plus one",
        f"   {draw_extra:,}-draw top-up when a non-empty age stratum held fewer",
        f"   than {max_per_stratum}; draw budgets scale with the stratum cap and are",
        "   recorded per frame in `sample_summary.json`.",
        "4. Read age, biomass, and landcover at every candidate pixel centre.",
        "   Forest was landcover {5, 6, 7}, age 1-250, biomass > 0; NoData was",
        "   excluded. Pixels were binned into 10-year age classes.",
        f"5. Retained up to {max_per_stratum} unique pixels per province x ecozone",
        "   x age bin, chosen randomly without replacement from the observed",
        "   valid candidates. The same RNG stream is used for draws and selection.",
        "6. Sampled all ten species crown-closure layers at retained pixel",
        "   centres, normalised each vector to percentages summing to 100.0",
        "   (largest-remainder rounding to 0.1 point), and set the top species.",
        "   Any species NoData value or an all-zero vector is `species_unknown`.",
        "7. Joined province, ecozone name/code, and tile id independently by",
        "   point-in-polygon in EPSG:3978. Joined labels are authoritative;",
        "   mismatches against the sampling frame are counted, not hidden.",
        "8. Inverted biomass with the validated Boudewyn v2b equations and",
        "   Appendix 6 Table 14, passing the jurisdiction and NFI ecozone code,",
        "   with `caps=True`. Missing or ambiguous parameter tables were flagged,",
        "   never guessed. Merchantable and total volume remain separate columns.",
        "",
        "The \"available\" count in the summary is the number of unique valid",
        "forest pixels observed in the candidate draw for a stratum. It is not a",
        "raster census, and selection is not area-weighted.",
        "",
        "## Sample counts",
        "",
        f"- Retained pixels: **{len(sample):,}**",
        f"- Selected before label joins: **{summary['sample_size'] + summary['dropped_for_missing_province_or_tile']:,}**; "
        f"dropped for missing province/tile join: **{summary['dropped_for_missing_province_or_tile']}**",
        f"- Frames: **{len(frame_summaries)}** "
        f"({sum(1 for f in frame_summaries.values() if not f['ecozone'] == 'unknown')} named, "
        f"{sum(1 for f in frame_summaries.values() if f['ecozone'] == 'unknown')} unknown-ecozone)",
        f"- Species unknown: **{int((sample['species_top'] == 'species_unknown').sum()):,}**",
        f"- Ecozone unknown rows: **{int((sample['ecozone'] == 'unknown').sum()):,}**",
        f"- Inverted rows: **{inversion_summary['inverted_rows']:,} / "
        f"{inversion_summary['input_rows']:,}**",
        f"- Donor-model rows: **{inversion_summary.get('donor_rows', 0):,}**",
        f"- Exact province x ecozone x top-species x 10-year cells with n>=20: "
        f"**{summary['exact_cells']['cells_n_ge_20']:,}** "
        f"({summary['exact_cells']['cells']:,} cells; max n="
        f"{summary['exact_cells']['max_cell_n']})",
        f"- Label joins: province missing {summary['join_counts']['province_missing_join']}, "
        f"ecozone missing {summary['join_counts']['ecozone_missing_join']} "
        f"(kept as `unknown` except dropped rows), tile missing "
        f"{summary['join_counts']['tile_missing_join']}; "
        f"province relabelled {summary['join_counts']['province_relabelled']}, "
        f"ecozone relabelled {summary['join_counts']['ecozone_relabelled']}",
        f"- Age range: {int(sample['age'].min())}-{int(sample['age'].max())} years",
        f"- Biomass range: {int(sample['biomass_t_ha'].min())}-"
        f"{int(sample['biomass_t_ha'].max())} t/ha",
        "",
        "### Selected pixels by province",
        "",
    ]
    province_counts = (
        sample["province"].value_counts().sort_index().rename_axis("province").reset_index(name="pixels")
    )
    lines += _markdown_table(
        [[row.province, int(row.pixels)] for row in province_counts.itertuples()],
        ["Province / territory", "Pixels"],
    )
    lines += ["", "### Selected pixels by province x ecozone", ""]
    crosstab = pd.crosstab(sample["province"], sample["ecozone"])
    crosstab = crosstab.reindex(sorted(crosstab.index), axis=0)
    crosstab = crosstab.reindex(sorted(crosstab.columns), axis=1)
    header = ["Province"] + [str(column) for column in crosstab.columns] + ["Total"]
    rows = []
    for province, row in crosstab.iterrows():
        rows.append(
            [province]
            + [int(row[column]) for column in crosstab.columns]
            + [int(row.sum())]
        )
    rows.append(
        ["All"]
        + [int(crosstab[column].sum()) for column in crosstab.columns]
        + [int(crosstab.to_numpy().sum())]
    )
    lines += _markdown_table(rows, header)
    lines += [
        "",
        "### Frame coverage and stratum fill",
        "",
        "`empty` means no valid forest candidate was observed in the draw for",
        f"that age bin. `underfilled` means 1-{max_per_stratum - 1} unique valid",
        "pixels were observed and all were retained. `empty_bins_remain` means",
        f"every non-empty bin reached {max_per_stratum} but some age classes had",
        "no observed candidate. `draw_cap_reached` means underfilled bins",
        "remained after the draw cap.",
        "",
    ]
    frame_rows = []
    for frame_id, info in frame_summaries.items():
        frame_rows.append(
            [
                frame_id,
                f"{info['area_km2']:.0f}",
                f"{info['draws']:,}",
                f"{info['pixel_counts'].get('valid_forest', 0):,}",
                info["selected"],
                len(info["empty_bins"]),
                len(info["underfilled_bins"]),
                info["status"],
            ]
        )
    lines += _markdown_table(
        frame_rows,
        [
            "Frame",
            "Area km2",
            "Draws",
            "Valid px",
            "Selected",
            "Empty bins",
            "Underfilled bins",
            "Status",
        ],
    )
    totals_by_bin = (
        sample.groupby("age_bin", sort=False).size().reindex(
            [age_bin_label(i) for i in range(AGE_BIN_COUNT)], fill_value=0
        )
    )
    lines += ["", "### Selected pixels by age bin", ""]
    lines += _markdown_table(
        [[label, int(totals_by_bin[label])] for label in totals_by_bin.index],
        ["Age bin", "Selected"],
    )
    lines += [
        "",
        "### Stratum fill by age bin across frames",
        "",
        f"Counts are frames (of {len(frame_summaries)}) where the age bin had no",
        "(empty), observed valid pixels under the cap (underfilled), or at least",
        f"{max_per_stratum} (complete). Full per-frame lists are in",
        "`sample_summary.json` under `frames.<frame_id>.empty_bins` and",
        "`underfilled_bins`; the flat `strata` object gives available, selected,",
        "and final counts for every province x ecozone x age-bin stratum.",
        "",
    ]
    fill_rows = []
    for label in [age_bin_label(i) for i in range(AGE_BIN_COUNT)]:
        empty_count = sum(
            1 for info in frame_summaries.values() if label in info["empty_bins"]
        )
        underfilled_count = sum(
            1
            for info in frame_summaries.values()
            if label in info["underfilled_bins"]
        )
        selected_count = int(totals_by_bin[label])
        complete_count = len(frame_summaries) - empty_count - underfilled_count
        fill_rows.append(
            [label, empty_count, underfilled_count, complete_count, selected_count]
        )
    lines += _markdown_table(
        fill_rows,
        ["Age bin", "Frames empty", "Frames underfilled", "Frames complete", "Pixels"],
    )
    if excluded["named_slivers"] or excluded["unknown_slivers"]:
        lines += [
            "",
            "### Excluded slivers",
            "",
            f"- Named frames below {MIN_FRAME_AREA_KM2:g} km2: "
            f"{len(excluded['named_slivers'])}",
            f"- Unknown frames below {MIN_UNKNOWN_FRAME_AREA_KM2:g} km2: "
            f"{len(excluded['unknown_slivers'])}",
        ]
    lines += [
        "",
        "## Inversion",
        "",
        f"Input rows: **{inversion_summary['input_rows']:,}**  ",
        f"Inverted: **{inversion_summary['inverted_rows']:,}**  ",
        f"Failed / flagged: **{inversion_summary['failed_rows']:,}**",
        "",
        "### Flag counts",
        "",
    ]
    lines += _markdown_table(
        [[flag, count] for flag, count in inversion_summary["flag_counts"].items()],
        ["Flag", "Rows"],
    )
    if inversion_summary.get("donor_by_code"):
        lines += ["", "### Donor model substitutions", ""]
        lines += _markdown_table(
            [
                [pair, count]
                for pair, count in inversion_summary["donor_by_code"].items()
            ],
            ["Donor flag", "Rows"],
        )
        lines += [
            "",
            "Each substitution is the first complete donor in a fixed documented",
            "order for the same province and ecozone. A donor is never used when",
            "the requested table is ambiguous or the donor itself is incomplete.",
            "Rows without a supported donor remain `unsupported_model:*`.",
        ]
    if inversion_summary["unsupported_by_species"]:
        lines += ["", "### Unsupported model by species", ""]
        lines += _markdown_table(
            [
                [species, count]
                for species, count in inversion_summary["unsupported_by_species"].items()
            ],
            ["Species class", "Rows"],
        )
    if inversion_summary.get("unsupported_by_reason"):
        lines += ["", "### Unsupported model by missing table", ""]
        lines += _markdown_table(
            [
                [reason, count]
                for reason, count in inversion_summary["unsupported_by_reason"].items()
            ],
            ["Flag", "Rows"],
        )
    lines += [
        "",
        "`mixed_stand` and `monotonic_override` are informational flags on rows",
        "that did invert successfully; they are not failures. The `ok` flag marks",
        "a row with both volumes present.",
        "",
    ]
    if inversion_summary["unsupported_by_province_ecozone"]:
        lines += [
            "",
            "### Unsupported model by province / ecozone / species (top 25)",
            "",
        ]
        top_unsupported = list(
            inversion_summary["unsupported_by_province_ecozone"].items()
        )[:25]
        lines += _markdown_table(
            [[pair, count] for pair, count in top_unsupported],
            ["Province | ecozone | species", "Rows"],
        )
    if inversion_summary["non_converged_by_pair"]:
        lines += ["", "### Non-converged inversions", ""]
        lines += _markdown_table(
            [
                [pair, count]
                for pair, count in inversion_summary["non_converged_by_pair"].items()
            ],
            ["Species @ province / ecozone", "Rows"],
        )
    roundtrip = inversion_summary["round_trip_agb"]
    lines += [
        "",
        "### Convergence and round-trip",
        "",
        f"- Round-trip tolerance: {roundtrip['tolerance']:.1e} relative AGB error",
        f"- Max abs relative round-trip error: {roundtrip['max_abs_rel_error']}",
        f"- Median abs relative round-trip error: {roundtrip['median_abs_rel_error']}",
        f"- Monotonic overrides: {sum(inversion_summary['monotonic_override_by_pair'].values()):,}",
        "",
        "### Volume ranges (m3/ha)",
        "",
    ]
    ranges = inversion_summary["volume_ranges_m3ha"]
    if ranges["vol_merch"] and ranges["vol_total"]:
        lines += _markdown_table(
            [
                [
                    "vol_merch",
                    f"{ranges['vol_merch']['min']:.3f}",
                    f"{ranges['vol_merch']['p05']:.3f}",
                    f"{ranges['vol_merch']['median']:.3f}",
                    f"{ranges['vol_merch']['p95']:.3f}",
                    f"{ranges['vol_merch']['max']:.3f}",
                ],
                [
                    "vol_total",
                    f"{ranges['vol_total']['min']:.3f}",
                    f"{ranges['vol_total']['p05']:.3f}",
                    f"{ranges['vol_total']['median']:.3f}",
                    f"{ranges['vol_total']['p95']:.3f}",
                    f"{ranges['vol_total']['max']:.3f}",
                ],
            ],
            ["Column", "Min", "P05", "Median", "P95", "Max"],
        )
    else:
        lines.append("No successful inversions.")
    highest = inversion_summary.get("highest_merchantable_volumes", [])
    if highest:
        lines += [
            "",
            "### Highest inverted merchantable volumes",
            "",
            "These are converged model values. A very high volume at modest",
            "biomass indicates a nearly flat published v2b curve, where the",
            "inverse is weakly identified; see the caveat below.",
            "",
        ]
        lines += _markdown_table(
            [
                [
                    row["province"],
                    row["ecozone"],
                    row["age"],
                    row["biomass_t_ha"],
                    row["species_top"],
                    f"{row['vol_merch']:.1f}",
                    f"{row['vol_total']:.1f}",
                    row["flags"],
                ]
                for row in highest
            ],
            [
                "Province",
                "Ecozone",
                "Age",
                "Biomass t/ha",
                "Species",
                "vol_merch",
                "vol_total",
                "Flags",
            ],
        )
    lines += [
        "",
        "## Species mapping",
        "",
    ]
    lines += _markdown_table(
        [
            [name, code]
            for name, code in sorted(SPECIES_MAP.items())
        ],
        ["SCANFI class", "NFI code"],
    )
    lines += [
        "",
        "`whiteRedPine` uses `PINU.ALB`, the published white-pine code present",
        "in the BC parameter tables; this is a proxy for the white/red pine",
        "class, not a species guess. `broadleaf` and `otherConiferous` use the",
        "published generic hardwood and conifer codes. No other substitution is",
        "made.",
        "",
        "### Published-model support",
        "",
        "Counts are province/ecozone cells (of 13 x 15 possible) with a complete",
        "B3, B4, B6, B7, and B14 parameter set for each SCANFI class.",
        "",
    ]
    support_rows = []
    for species in sorted(SPECIES_MAP):
        supported_cells = sum(
            1
            for province in species_support
            for ecozone in species_support[province]
            if species_support[province][ecozone][species]
        )
        supported_provinces = sum(
            1
            for province in species_support
            if any(
                species_support[province][ecozone][species]
                for ecozone in species_support[province]
            )
        )
        support_rows.append(
            [species, SPECIES_MAP[species], supported_cells, supported_provinces]
        )
    lines += _markdown_table(
        support_rows,
        ["SCANFI class", "NFI code", "Supported cells", "Supported provinces"],
    )
    lines += [
        "",
        "## Ecozone mapping",
        "",
    ]
    lines += _markdown_table(
        [
            [name, code]
            for name, code in sorted(
                summary["ecozone_source"]["name_to_code"].items()
            )
        ],
        ["Ecozone name", "NFI code"],
    )
    lines += [
        "",
        "Ecozone source: RSYC `RSYC_ecostrat.gpkg`, layer `ecozones`, EPSG:3978.",
        "Licence: Open Government Licence - Canada; Agriculture and Agri-Food",
        "Canada National Ecological Framework. Names with no numeric code are",
        "not invented.",
        "",
        "## Validation",
        "",
        f"Overall: **{'PASS' if validation['all_passed'] else 'FAIL'}**",
        "",
    ]
    lines += _markdown_table(
        [
            [check["name"], "PASS" if check["passed"] else "FAIL", check["detail"]]
            for check in validation["checks"]
        ],
        ["Check", "Result", "Detail"],
    )
    lines += [
        "",
        "## Caveats",
        "",
        "- SCANFI is a modelled wall-to-wall product. This sample characterises",
        "  the SCANFI surface; it is not independent ground validation.",
        "- The design is stratified by province x ecozone x 10-year age bin with",
        f"  up to {max_per_stratum} pixels per stratum. It is not an area-weighted",
        "  random sample; apply SCANFI pixel-area weights for population inference.",
        "- \"Available\" counts are observed valid candidates in the draw, not a",
        "  complete raster census. Empty and underfilled strata are reported but",
        "  may reflect the draw budget as well as true rarity.",
        "- Selection uses province x ecozone names. Taiga Shield East and West",
        "  share NFI ecozone code 5, and Boreal Shield East and West share code 6;",
        "  the inversion therefore uses the shared code while the CSV keeps the",
        "  finer name.",
        "- The inversion uses the top species class at 100% for the v2b lookup.",
        "  `mixed_stand` flags rows whose top class is below 50%; no weighted",
        "  species mixture is computed here.",
        "- When the requested species code has a missing published table, a donor",
        "  from the fixed documented candidate list may be used only if that donor",
        "  has a complete model in the same province and ecozone. Every donor row",
        "  carries an explicit `donor_model:<requested>-><donor>` flag; ambiguous",
        "  or absent models with no supported donor stay `unsupported_model:*`.",
        "  Donor volume is a proxy, not a species measurement.",
        "- `whiteRedPine` uses `PINU.ALB` as the published white-pine proxy. It is",
        "  supported only where that code exists in the parameter tables.",
        "- Total and merchantable volumes come from separate model stages and are",
        "  never mixed. `vol_total` is not a fixed multiple of `vol_merch`.",
        "- Some published species/ecozone v2b curves are nearly flat: a small",
        "  biomass difference maps to a large volume difference, so the inverse",
        "  is weakly identified. The highest-volume table above shows where this",
        "  occurs. Those rows are converged model estimates, not observations.",
        f"- The sample allocates up to {max_per_stratum} pixels per stratum, so",
        "  provinces with more ecozones and more frames contribute more rows than",
        "  their forest area would imply. Use area weights for population summaries.",
        "- Province and ecozone labels come from independent point-in-polygon",
        "  joins against the simplified GeoBoundaries ADM1 polygon and the RSYC",
        "  ecozone layer. Boundary pixels may be relabelled; counts are in the",
        "  summary.",
        "- Rows with `ecozone = unknown` are out of the RSYC ecozone domain and",
        "  have no ecozone code or volume.",
        "- No kNN, portal, OSeCAN, chain, or data-submodule changes were made.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--max-per-stratum",
        type=int,
        default=DEFAULT_MAX_PER_STRATUM,
        help=(
            "maximum unique forest pixels retained per province x ecozone x "
            "10-year age bin (default 8)"
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="path for the sample CSV; summary and report names derive from it",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=None,
        help="debug: limit the number of sampling frames",
    )
    parser.add_argument(
        "--skip-bc-equivalence",
        action="store_true",
        help="skip the BC reference comparison (faster)",
    )
    args = parser.parse_args()
    if args.max_per_stratum < 1:
        parser.error("--max-per-stratum must be positive")

    started = time.time()
    csv_path = args.output.resolve()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path, report_path = companion_paths(csv_path)
    budget_named = scale_draw_budget(args.max_per_stratum, unknown=False)
    print(
        f"[{utc_now()}] max_per_stratum={args.max_per_stratum}; named draw budget "
        f"{budget_named.initial:,}+{budget_named.extra:,} (cap {budget_named.maximum:,})",
        flush=True,
    )

    provinces, ecozones, tiles, raster_crs = load_inputs()
    frames, excluded = build_frames(provinces, ecozones, tiles, raster_crs)
    if args.max_frames is not None:
        frames = frames[: args.max_frames]
    print(
        f"[{utc_now()}] sampling frames: {len(frames)} "
        f"(named={sum(1 for f in frames if not f.is_unknown_ecozone)}, "
        f"unknown={sum(1 for f in frames if f.is_unknown_ecozone)})",
        flush=True,
    )

    datasets: dict[str, rasterio.DatasetReader] = {}
    metadata: dict[str, dict[str, Any]] = {}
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
            f"at {reference['resolution_m'][0]} m",
            flush=True,
        )

        rng = np.random.default_rng(SEED)
        all_records: list[dict[str, Any]] = []
        frame_summaries: dict[str, dict[str, Any]] = {}
        for number, frame in enumerate(frames, start=1):
            records, frame_summary = sample_frame(
                frame,
                datasets,
                rng,
                max_per_stratum=args.max_per_stratum,
            )
            all_records.extend(records)
            frame_summaries[frame.frame_id] = frame_summary
            print(
                f"[{utc_now()}] {number:02d}/{len(frames)} {frame.frame_id}: "
                f"draws={frame_summary['draws']:,} "
                f"valid={frame_summary['pixel_counts'].get('valid_forest', 0):,} "
                f"selected={frame_summary['selected']} "
                f"empty={len(frame_summary['empty_bins'])} "
                f"underfilled={len(frame_summary['underfilled_bins'])} "
                f"({time.time() - started:.1f}s)",
                flush=True,
            )

        if not all_records:
            raise RuntimeError("no pixels selected; refusing to write empty sample")

        selected = pd.DataFrame(all_records)
        selected["point_id"] = np.arange(len(selected), dtype=np.int64)
        duplicate_pixels = int(
            selected.duplicated(["row", "col"], keep="first").sum()
        )
        selected = selected.drop_duplicates(["row", "col"], keep="first").reset_index(
            drop=True
        )

        print(
            f"[{utc_now()}] selected {len(selected)} unique pixels "
            f"(global duplicate pixels skipped: {duplicate_pixels})",
            flush=True,
        )
        raw_species = sample_species_values(selected, datasets)
        selected = attach_species(selected, raw_species)

        print(f"[{utc_now()}] joining province / ecozone / tile labels", flush=True)
        selected, join_counts = join_labels(
            selected, provinces, ecozones, tiles, raster_crs
        )

        # Missing province or tile labels are dropped; missing ecozone becomes
        # the explicit unknown class. No label is imputed from the frame alone.
        before = len(selected)
        keep_mask = (
            selected["province_joined"].notna()
            & selected["tile_id"].notna()
        )
        missing_province = int(selected["province_joined"].isna().sum())
        missing_tile = int(selected["tile_id"].isna().sum())
        selected = selected[keep_mask].copy()
        dropped_labels = before - len(selected)
        selected["province"] = selected["province_joined"].astype(str)
        selected["ecozone"] = selected["ecozone_joined"].fillna("unknown").astype(str)
        selected["ecozone_code"] = pd.Series(
            [
                int(value) if pd.notna(value) else None
                for value in selected["ecozone_id_joined"]
            ],
            index=selected.index,
            dtype=object,
        )
        selected["tile_id"] = selected["tile_id"].astype(str)
        selected = selected.reset_index(drop=True)
        selected["point_id"] = np.arange(len(selected), dtype=np.int64)

        print(
            f"[{utc_now()}] after label joins: {len(selected)} rows "
            f"({dropped_labels} dropped for missing province/tile; "
            f"missing province={missing_province}, missing tile={missing_tile})",
            flush=True,
        )

        ecozone_lookup = load_ecozone_lookup(ECOSTRAT_PATH)
        inversion_rows = selected.to_dict("records")
        annotations, inversion_summary = invert_sample_rows(
            inversion_rows, ecozone_lookup, caps=True
        )
        annotation_frame = pd.DataFrame(annotations)
        for column in (
            "vol_merch",
            "vol_total",
            "flags",
            "species_code",
            "species_share",
            "mixed",
            "model_support",
            "roundtrip_agb_error",
            "inversion_error",
        ):
            selected[column] = annotation_frame[column].to_numpy()

        highest_volumes = selected.nlargest(5, "vol_merch")[
            [
                "province",
                "ecozone",
                "age",
                "biomass_t_ha",
                "species_top",
                "vol_merch",
                "vol_total",
                "flags",
            ]
        ].to_dict("records")
        inversion_summary["highest_merchantable_volumes"] = highest_volumes

        selected = selected.sort_values(
            ["province", "ecozone", "age", "row", "col"]
        ).reset_index(drop=True)
        selected["x"] = selected["x"].round(3)
        selected["y"] = selected["y"].round(3)

        output_columns = [
            "province",
            "ecozone",
            "ecozone_code",
            "tile_id",
            "age",
            "age_bin",
            "biomass_t_ha",
            "landcover",
            "species_top",
            "species_pct",
            "vol_merch",
            "vol_total",
            "flags",
            "row",
            "col",
            "x",
            "y",
        ]
        output = selected[output_columns].copy()

        csv_path = args.output
        temporary_csv = csv_path.with_suffix(csv_path.suffix + ".tmp")
        output.to_csv(temporary_csv, index=False)
        os.replace(temporary_csv, csv_path)
        print(f"[{utc_now()}] wrote {csv_path}", flush=True)

        bc_equivalence = (
            {"passed": True, "detail": "skipped", "compared_rows": 0}
            if args.skip_bc_equivalence
            else check_bc_equivalence(selected, ecozone_lookup)
        )
        print(
            f"[{utc_now()}] BC equivalence: {bc_equivalence['detail']}",
            flush=True,
        )

        species_support_provinces = sorted(PROVINCE_NAMES.values())
        species_support = model_support_matrix(
            species_support_provinces, range(1, 16)
        )

        validation = validate_sample(
            selected,
            frame_summaries=frame_summaries,
            inversion_summary=inversion_summary,
            ecozone_lookup=ecozone_lookup,
            provinces=provinces,
            ecozones=ecozones,
            tiles=tiles,
            join_counts=join_counts,
            bc_equivalence=bc_equivalence,
        )

        province_counts = {
            str(key): int(value)
            for key, value in selected["province"].value_counts().sort_index().items()
        }
        ecozone_counts = {
            str(key): int(value)
            for key, value in selected["ecozone"].value_counts().sort_index().items()
        }
        species_top_counts = {
            str(key): int(value)
            for key, value in selected["species_top"].value_counts().sort_index().items()
        }
        counts_by_province_ecozone = {}
        for (province, ecozone), group in selected.groupby(
            ["province", "ecozone"], sort=True
        ):
            counts_by_province_ecozone[f"{province}|{ecozone}"] = int(len(group))
        counts_by_stratum = {}
        for (province, ecozone, age_bin), group in selected.groupby(
            ["province", "ecozone", "age_bin"], sort=True
        ):
            counts_by_stratum[f"{province}|{ecozone}|{age_bin}"] = int(len(group))

        final_by_frame_bin = {
            f"{frame_id}|{age_bin}": int(len(group))
            for (frame_id, age_bin), group in selected.groupby(
                ["frame_id", "age_bin"], sort=True
            )
        }
        strata = {}
        for frame_id, info in frame_summaries.items():
            for label, values in info["bins"].items():
                key = f"{frame_id}|{label}"
                strata[key] = {
                    "available_observed": int(values["available_observed"]),
                    "selected_prejoin": int(values["selected"]),
                    "final_rows": int(final_by_frame_bin.get(key, 0)),
                }

        age_summary = {
            key: float(value) for key, value in selected["age"].describe().items()
        }
        biomass_summary = {
            key: float(value)
            for key, value in selected["biomass_t_ha"].describe().items()
        }
        ok_mask = selected["flags"].str.contains(
            r"(?:^|;)ok(?:;|$)", regex=True
        )
        exact_cell_counts = (
            selected[ok_mask]
            .groupby(["province", "ecozone", "species_top", "age_bin"])
            .size()
        )
        exact_cell_summary = {
            "definition": (
                "province x ecozone x SCANFI top-species class x 10-year age bin"
            ),
            "cells": int(len(exact_cell_counts)),
            "cells_n_ge_20": int((exact_cell_counts >= 20).sum()),
            "cells_n_ge_40": int((exact_cell_counts >= 40).sum()),
            "max_cell_n": int(exact_cell_counts.max())
            if len(exact_cell_counts)
            else 0,
            "note": (
                "Raw top-species classes; the transform pools species into "
                "model groups, so its exact-cell count can differ."
            ),
        }

        summary = {
            "generated_utc": utc_now(),
            "seed": SEED,
            "method": {
                "design": (
                    "Uniform-by-area candidate points inside each province x "
                    "ecozone frame clipped to the RSYC tile union; forest pixels "
                    "binned by 10-year age; up to "
                    f"{args.max_per_stratum} unique pixels retained per province "
                    "x ecozone x age bin."
                ),
                "domain": (
                    "13 provinces/territories with RSYC curves, RSYC 150 km tile "
                    "grid, 12 RSYC forested ecozones; province unknown-ecozone "
                    "frames are an out-of-domain audit."
                ),
                "age_range": [AGE_MIN, AGE_MAX],
                "age_bin_width": AGE_BIN_WIDTH,
                "max_per_stratum": args.max_per_stratum,
                "initial_draws_per_frame": scale_draw_budget(
                    args.max_per_stratum, unknown=False
                ).initial,
                "extra_draws_per_frame": scale_draw_budget(
                    args.max_per_stratum, unknown=False
                ).extra,
                "max_draws_per_frame": scale_draw_budget(
                    args.max_per_stratum, unknown=False
                ).maximum,
                "unknown_initial_draws": scale_draw_budget(
                    args.max_per_stratum, unknown=True
                ).initial,
                "unknown_extra_draws": scale_draw_budget(
                    args.max_per_stratum, unknown=True
                ).extra,
                "unknown_max_draws": scale_draw_budget(
                    args.max_per_stratum, unknown=True
                ).maximum,
                "draw_budget_ceiling": DRAW_BUDGET_CEILING,
                "unknown_draw_budget_ceiling": UNKNOWN_DRAW_BUDGET_CEILING,
                "min_frame_area_km2": MIN_FRAME_AREA_KM2,
                "min_unknown_frame_area_km2": MIN_UNKNOWN_FRAME_AREA_KM2,
                "forest_landcover_classes": list(FOREST_LANDCOVER),
                "species_normalisation": (
                    "Ten crown-closure layers divided by their sum and expressed "
                    "as percentages summing to 100.0 (largest-remainder rounding "
                    "to 0.1 point). Any nodata species value or an all-zero "
                    "vector yields species_unknown."
                ),
                "availability_definition": (
                    "Available counts are unique valid forest pixels observed in "
                    "the candidate draw, not a full raster census."
                ),
                "area_weighted": False,
            },
            "target_provinces": sorted(PROVINCE_NAMES.values()),
            "province_names": PROVINCE_NAMES,
            "raster_metadata": metadata,
            "grid_alignment": {
                "all_layers_aligned": True,
                "checked_layers": len(metadata),
                "detail": alignment,
            },
            "ecozone_source": {
                "path": str(ECOSTRAT_PATH.relative_to(REPO_ROOT)),
                "layer": "ecozones",
                "crs": FRAME_CRS,
                "features": len(ecozones),
                "name_to_code": dict(sorted(ecozone_lookup.by_name.items())),
                "licence": "Open Government Licence - Canada",
                "upstream": (
                    "https://open.canada.ca/data/dataset/"
                    "3ef8e8a9-8d05-4fea-a8bf-7f5023d2b6e1"
                ),
                "attribution": (
                    "Contains information licensed under the Open Government "
                    "Licence - Canada."
                ),
            },
            "frames_requested": len(frames),
            "frames_with_sample": int(
                sum(1 for info in frame_summaries.values() if info["selected"] > 0)
            ),
            "sample_size": len(selected),
            "global_duplicate_pixels_skipped": duplicate_pixels,
            "dropped_for_missing_province_or_tile": dropped_labels,
            "join_counts": join_counts,
            "counts_by_province": province_counts,
            "counts_by_province_ecozone": counts_by_province_ecozone,
            "counts_by_province_ecozone_age_bin": counts_by_stratum,
            "strata": strata,
            "ecozone_counts": ecozone_counts,
            "species_top_counts": species_top_counts,
            "species_unknown": int(
                (selected["species_top"] == "species_unknown").sum()
            ),
            "age_summary": age_summary,
            "biomass_summary": biomass_summary,
            "exact_cells": exact_cell_summary,
            "inversion": inversion_summary,
            "species_support_matrix": species_support,
            "frames": frame_summaries,
            "sampling_exclusions": excluded,
            "validation": validation,
            "bc_equivalence": bc_equivalence,
            "runtime_seconds": round(time.time() - started, 1),
        }
        write_json_atomic(summary_path, summary)
        print(f"[{utc_now()}] wrote {summary_path}", flush=True)

        report = build_report(
            sample=selected,
            summary=summary,
            frame_summaries=frame_summaries,
            inversion_summary=inversion_summary,
            validation=validation,
            metadata=metadata,
            excluded=excluded,
            species_support=species_support,
            runtime=summary["runtime_seconds"],
        )
        write_atomic(report_path, report)
        print(f"[{utc_now()}] wrote {report_path}", flush=True)

        # Required console output.
        print()
        print("Selected pixels by province and ecozone")
        crosstab = pd.crosstab(selected["province"], selected["ecozone"])
        print(crosstab.to_string())
        print()
        print("Inversion summary")
        for key in (
            "input_rows",
            "inverted_rows",
            "failed_rows",
            "donor_rows",
            "donor_by_code",
            "flag_counts",
            "unsupported_by_species",
            "unsupported_by_province_ecozone",
            "non_converged_by_pair",
            "monotonic_override_by_pair",
            "round_trip_agb",
            "volume_ranges_m3ha",
        ):
            print(f"  {key}: {inversion_summary[key]}")
        print()
        print(f"SAMPLE SIZE: {len(selected):,} pixels")
        print(f"VALIDATION: {'PASS' if validation['all_passed'] else 'FAIL'}")
        print(f"CSV: {csv_path}")
        print(f"Summary: {summary_path}")
        print(f"Report: {report_path}")
        return 0
    finally:
        for dataset in datasets.values():
            dataset.close()


if __name__ == "__main__":
    sys.exit(main())
