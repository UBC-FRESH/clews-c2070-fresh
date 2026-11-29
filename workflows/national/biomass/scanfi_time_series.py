"""SCANFI v2 2005/2015/2025 volume increments through Boudewyn v2b.

The SCANFI time series supplies median stand age and live above-ground
biomass at the same 30 m points in 2005, 2015 and 2025.  This module inverts
each point-year biomass with the validated
:mod:`workflows.national.biomass.scanfi_inversion` wrapper, forms decadal
volume increments, and aggregates them for comparison with PSP PAI and the
RSYC raw/transformed yield-curve derivatives.

Design rules
------------
* One row per point-year is retained, including failures.  A failed inversion
  carries ``converged=False`` and a descriptive ``inversion_error``; it is
  never silently dropped or extrapolated.
* Total live-tree volume and gross merchantable volume are separate columns
  and separate aggregations.  They are never added or averaged together.
* The 2025 species composition is the only composition available.  It is held
  constant for 2005 and 2015 and the ``species_pct_matched`` flag records
  whether the point matched the 2025 sample.  Unmatched points fall back to
  ``{species_top: 100}`` and are flagged.
* Age bins are 20-year bins of the interval midpoint age, matching the PSP
  ``mid_age_bin`` convention (0-19, 20-39, ...).  This avoids using the 2025
  age for a 2005-2015 increment.
* BEC is attached by an explicit point-in-polygon join against the BC BEC
  polygon layer.  A point outside every polygon is labelled ``unknown_bec``;
  the ecozone field is never relabelled as BEC and no BEC is guessed.
* SCANFI is not a plot-level trend product.  Aggregates are the unit of
  inference; the point table exists for audit and re-aggregation.
"""

from __future__ import annotations

import json
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    import geopandas as gpd

from workflows.national.biomass.scanfi_inversion import (
    SPECIES_MAP,
    EcozoneLookup,
    invert_biomass,
    parse_species_percentages,
)

__all__ = [
    "AGE_BIN_WIDTH",
    "BEC_GROUP_KEYS",
    "BEC_UNKNOWN",
    "CURVE_GROUP_BY_SPECIES_TOP",
    "FULL_SAMPLE_POINTS",
    "FULL_SAMPLE_YEAR_ROWS",
    "INTERVALS",
    "SCANFI_POINT_CRS",
    "SERIES",
    "BecJoinResult",
    "ComparisonResult",
    "CurveLibrary",
    "TimeSeriesError",
    "aggregate_by_bec",
    "aggregate_increments",
    "attach_curve_derivatives",
    "compare_to_psp_and_curves",
    "compare_to_psp_and_curves_by_bec",
    "compute_volume_increments",
    "curve_derivative",
    "invert_series",
    "join_bec",
    "join_species_composition",
    "load_curve_library",
    "load_psp_pai",
    "load_time_series_points",
    "require_full_sample",
    "select_curve_uid",
    "species_top_to_curve_group",
]

YEARS: tuple[int, ...] = (2005, 2015, 2025)
INTERVALS: Mapping[str, tuple[int, int]] = {
    "2005-2015": (2005, 2015),
    "2015-2025": (2015, 2025),
}
INTERVAL_TAGS: Mapping[str, str] = {"2005-2015": "0515", "2015-2025": "1525"}
AGE_BIN_WIDTH = 20
FULL_SAMPLE_POINTS = 18_178
FULL_SAMPLE_YEAR_ROWS = 54_534
ROUND_TRIP_COLUMN = "roundtrip_agb_error"

SERIES: tuple[str, ...] = ("all", "positive", "undisturbed", "undisturbed_positive")

POINT_COLUMNS: tuple[str, ...] = (
    "point_id",
    "tile_id",
    "year",
    "age",
    "biomass",
    "landcover",
    "landcover_year",
    "species_top",
    "species_group",
    "ecozone",
    "row",
    "col",
)

SAMPLE_COLUMNS: tuple[str, ...] = ("row", "col", "species_pct", "species_top")

DEFAULT_GROUP_KEYS: tuple[str, ...] = (
    "tile_id",
    "ecozone",
    "species_top",
    "species_group",
    "age_bin_20",
)

#: BEC zone aggregation keys.  A point that falls outside every BC BEC
#: polygon is labelled ``BEC_UNKNOWN`` rather than assigned to a neighbour.
BEC_GROUP_KEYS: tuple[str, ...] = ("bec_zone", "species_group", "age_bin_20")
BEC_UNKNOWN = "unknown_bec"

#: SCANFI v2 raster CRS: NAD83 Lambert Conformal Conic with latitude of origin
#: 0, central meridian -95, standard parallels 49 and 77.  It has no EPSG code
#: (it is not EPSG:3978).  The 2025 sample ``x``/``y`` are metres in this CRS.
SCANFI_POINT_CRS = (
    "+proj=lcc +lat_0=0 +lon_0=-95 +lat_1=49 +lat_2=77 "
    "+x_0=0 +y_0=0 +datum=NAD83 +units=m +no_defs"
)

#: SCANFI top-species classes mapped to the published BC curve groups.  The
#: curve library uses ``deciduous`` for broadleaf and ``conifer_mixed`` for
#: the generic conifer curve.  A species-specific curve is preferred when the
#: tile has one; otherwise the tile's generic coniferous curve is used.
CURVE_GROUP_BY_SPECIES_TOP: Mapping[str, tuple[str, ...]] = {
    "balsamFir": ("fir",),
    "blackSpruce": ("spruce",),
    "douglasFir": ("fir",),
    "jackPine": ("pine",),
    "lodgepolePine": ("pine",),
    "ponderosaPine": ("pine",),
    "whiteRedPine": ("pine",),
    "tamarack": ("larch",),
    "broadleaf": ("deciduous",),
    "otherConiferous": ("conifer_mixed",),
}

_CURVE_GROUP_FALLBACKS: tuple[str, ...] = (
    "conifer_mixed",
    "spruce",
    "fir",
    "pine",
    "larch",
)


class TimeSeriesError(ValueError):
    """Raised when the SCANFI time series cannot be parsed safely."""


@dataclass(frozen=True)
class CurveLibrary:
    """Published BC curve metadata and raw/transformed yield arrays."""

    metadata: pd.DataFrame
    arrays: Mapping[int, Mapping[str, tuple[tuple[float, float], ...]]]
    province: str = "BC"
    warnings: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ComparisonResult:
    """Long comparison cells plus metric and verdict tables."""

    cells: pd.DataFrame
    metrics: pd.DataFrame
    verdict: Mapping[str, Any]


@dataclass(frozen=True)
class BecJoinResult:
    """Point-level BEC assignment plus an auditable coverage record."""

    points: pd.DataFrame
    coverage: Mapping[str, Any]


def require_full_sample(point_count: int, year_row_count: int) -> None:
    """Fail closed unless the full 18,178-point / 54,534-row sample is used."""
    if point_count != FULL_SAMPLE_POINTS or year_row_count != FULL_SAMPLE_YEAR_ROWS:
        raise TimeSeriesError(
            "full-sample guard failed: expected "
            f"{FULL_SAMPLE_POINTS:,} points and {FULL_SAMPLE_YEAR_ROWS:,} "
            f"point-year rows, got {point_count:,} points and "
            f"{year_row_count:,} rows"
        )


def _require_columns(
    frame: pd.DataFrame, required: Collection[str], context: str
) -> None:
    missing = sorted(set(required).difference(frame.columns))
    if missing:
        raise TimeSeriesError(f"{context} missing columns: {', '.join(missing)}")


def load_time_series_points(path: Path) -> pd.DataFrame:
    """Load and validate the long 2005/2015/2025 SCANFI point table."""
    if not path.is_file():
        raise TimeSeriesError(f"missing SCANFI time-series points: {path}")
    frame = pd.read_csv(path)
    _require_columns(frame, POINT_COLUMNS, "SCANFI time series")
    frame = frame.copy()

    numeric = ("year", "age", "biomass", "landcover", "landcover_year", "row", "col")
    for column in numeric:
        frame[column] = pd.to_numeric(frame[column], errors="raise")

    if frame[list(POINT_COLUMNS)].isna().any().any():
        bad = frame[list(POINT_COLUMNS)].isna().sum()
        bad = bad[bad > 0].to_dict()
        raise TimeSeriesError(f"SCANFI time series has nulls: {bad}")

    observed_years = set(frame["year"].astype(int))
    if observed_years != set(YEARS):
        raise TimeSeriesError(f"expected years {YEARS}, found {sorted(observed_years)}")
    if (frame["age"] < 0).any() or (frame["biomass"] < 0).any():
        raise TimeSeriesError("SCANFI age and biomass must be non-negative")

    duplicate_years = frame.duplicated(["point_id", "year"])
    if duplicate_years.any():
        raise TimeSeriesError(f"{int(duplicate_years.sum())} duplicate point-year rows")
    rows_per_point = frame.groupby("point_id", sort=False).size()
    incomplete = rows_per_point[rows_per_point != len(YEARS)]
    if not incomplete.empty:
        raise TimeSeriesError(
            f"{len(incomplete)} points do not have exactly {len(YEARS)} year rows"
        )

    return frame.sort_values(["point_id", "year"]).reset_index(drop=True)


def join_bec(
    points: pd.DataFrame,
    polygons: gpd.GeoDataFrame,
    *,
    x_column: str = "x",
    y_column: str = "y",
    point_crs: str = SCANFI_POINT_CRS,
    zone_column: str = "ZONE",
    subzone_column: str = "SUBZONE",
    variant_column: str = "VARIANT",
    label_column: str = "BGC_LABEL",
    unknown_label: str = BEC_UNKNOWN,
) -> BecJoinResult:
    """Spatially join SCANFI points to BC BEC polygons.

    The point coordinates are interpreted in ``point_crs`` (the SCANFI custom
    NAD83 LCC by default) and reprojected to the polygon CRS.  A point is
    assigned only when it falls inside a polygon (``within``); a point
    outside every polygon is labelled ``unknown_label``.  If a point falls
    inside overlapping polygons of the same BEC zone, the zone is unambiguous
    and the smallest polygon supplies the subzone/variant; if the overlaps
    disagree on the zone, the point is labelled ``unknown_label``.  The join
    never fills a missing BEC from a neighbouring point or ecozone.

    The polygon table may be the 1:250,000 BEC layer or the full BEC layer;
    at least ``ZONE`` is required.  Subzone, variant and map label are copied
    when present.  All input points are retained.
    """
    import geopandas as gpd

    _require_columns(points, (x_column, y_column), "SCANFI BEC points")
    if not isinstance(polygons, gpd.GeoDataFrame):
        raise TimeSeriesError("BEC polygons must be a GeoDataFrame")
    _require_columns(polygons, (zone_column,), "BEC polygons")
    if polygons.crs is None:
        raise TimeSeriesError("BEC polygons have no CRS")
    if polygons.geometry.isna().any():
        raise TimeSeriesError("BEC polygons contain null geometries")

    coordinates = points[[x_column, y_column]].apply(
        pd.to_numeric, errors="raise"
    )
    if not np.isfinite(coordinates.to_numpy(float)).all():
        raise TimeSeriesError("SCANFI BEC point coordinates must be finite")

    bec = polygons.copy()
    valid_geometry = ~(bec.geometry.is_empty | ~bec.geometry.is_valid)
    invalid_count = int((~valid_geometry).sum())
    bec = bec.loc[valid_geometry].copy()
    bec["bec_zone"] = bec[zone_column].astype(str).str.strip().str.upper()
    bec = bec[bec["bec_zone"].ne("") & bec["bec_zone"].ne("NONE")].copy()
    before_dedupe = len(bec)
    bec = bec.drop_duplicates(subset=["bec_zone", "geometry"]).copy()
    duplicate_polygons = before_dedupe - len(bec)
    if bec.empty:
        raise TimeSeriesError("BEC polygons have no usable zone labels")

    optional = {
        "bec_subzone": subzone_column,
        "bec_variant": variant_column,
        "bec_label": label_column,
    }
    columns = ["bec_zone", "geometry"]
    for target, source in optional.items():
        if source in bec.columns:
            bec[target] = bec[source].fillna("").astype(str).str.strip()
            columns.append(target)
    area_column = "FEATURE_AREA_SQM" if "FEATURE_AREA_SQM" in bec.columns else None
    if area_column is not None:
        columns.append(area_column)

    point_frame = points.copy()
    point_frame["__point_order"] = np.arange(len(point_frame))
    point_gdf = gpd.GeoDataFrame(
        point_frame,
        geometry=gpd.points_from_xy(
            coordinates[x_column].to_numpy(float),
            coordinates[y_column].to_numpy(float),
        ),
        crs=point_crs,
    )
    if point_gdf.crs != bec.crs:
        point_gdf = point_gdf.to_crs(bec.crs)

    joined = gpd.sjoin(
        point_gdf,
        bec[columns],
        how="left",
        predicate="within",
    )
    candidate_counts = (
        joined.dropna(subset=["bec_zone"]).groupby("__point_order").size()
    )
    overlap_points = int((candidate_counts > 1).sum())
    ambiguous_points = 0
    if overlap_points:
        zones_per_point = joined.groupby("__point_order")["bec_zone"].nunique()
        ambiguous = zones_per_point[zones_per_point > 1].index
        ambiguous_points = len(ambiguous)
        if len(ambiguous):
            joined = joined[~joined["__point_order"].isin(ambiguous)]
        sort_columns = ["__point_order"]
        if area_column is not None:
            sort_columns.append(area_column)
        joined = joined.sort_values(sort_columns, na_position="last").drop_duplicates(
            "__point_order", keep="first"
        )

    matched = joined.set_index("__point_order")
    order = np.arange(len(points))
    result = points.copy()
    result["bec_zone"] = matched["bec_zone"].reindex(order).fillna(unknown_label)
    result["bec_match"] = result["bec_zone"].ne(unknown_label)
    for target in optional:
        if target in matched.columns:
            result[target] = matched[target].reindex(order).fillna("")
        else:
            result[target] = ""
    result["bec_zone"] = result["bec_zone"].astype(str)
    result["bec_match"] = result["bec_match"].astype(bool)
    result["bec_candidate_count"] = (
        candidate_counts.reindex(order).fillna(0).astype(int)
    )

    zone_counts = (
        result.loc[result["bec_match"], "bec_zone"].value_counts().sort_index()
    )
    n_matched = int(result["bec_match"].sum())
    coverage: dict[str, Any] = {
        "n_points": len(result),
        "n_matched": n_matched,
        "n_unknown": int(len(result) - n_matched),
        "matched_share": float(n_matched / len(result)) if len(result) else math.nan,
        "polygon_features": len(polygons),
        "polygon_features_used": len(bec),
        "duplicate_polygons": duplicate_polygons,
        "invalid_polygons": invalid_count,
        "overlap_points": overlap_points,
        "ambiguous_bec_points": ambiguous_points,
        "point_crs": str(point_gdf.crs),
        "polygon_crs": str(bec.crs),
        "predicate": "within",
        "unknown_label": unknown_label,
        "zone_counts": {str(zone): int(n) for zone, n in zone_counts.items()},
    }
    return BecJoinResult(points=result, coverage=coverage)


def _parse_composition(raw: str) -> dict[str, float]:
    try:
        return parse_species_percentages(raw)
    except ValueError as error:
        raise TimeSeriesError(str(error)) from error


def join_species_composition(
    points: pd.DataFrame,
    sample: pd.DataFrame,
    *,
    unmatched_share: float = 100.0,
) -> pd.DataFrame:
    """Attach the 2025 species composition to every point-year.

    The composition is a 2025-only attribute and is held constant across the
    three years.  Unmatched points use ``{species_top: 100}`` and set
    ``species_pct_matched=False``.
    """
    _require_columns(points, POINT_COLUMNS, "SCANFI points")
    _require_columns(sample, SAMPLE_COLUMNS, "SCANFI 2025 sample")
    if sample.duplicated(["row", "col"]).any():
        raise TimeSeriesError("SCANFI 2025 sample has duplicate row/col keys")

    sample_frame = sample[list(SAMPLE_COLUMNS)].copy()
    sample_frame["species_pct"] = sample_frame["species_pct"].astype(str)
    merged = points.merge(
        sample_frame,
        on=["row", "col"],
        how="left",
        suffixes=("", "_sample"),
        validate="many_to_one",
    )
    if "species_top_sample" in merged.columns:
        mismatch = merged["species_top_sample"].notna() & (
            merged["species_top"] != merged["species_top_sample"]
        )
        if mismatch.any():
            raise TimeSeriesError(
                f"{int(mismatch.sum())} points have a species_top mismatch "
                "between the time series and the 2025 sample"
            )
        merged = merged.drop(columns="species_top_sample")

    matched = merged["species_pct"].notna()
    merged["species_pct_matched"] = matched
    merged["composition_source"] = np.where(
        matched, "2025_sample_held_constant", "species_top_fallback"
    )

    parsed_cache: dict[str, dict[str, float]] = {}
    compositions: list[dict[str, float]] = []
    shares: list[float] = []
    for row in merged.itertuples(index=False):
        if bool(row.species_pct_matched):
            raw = str(row.species_pct)
            parsed = parsed_cache.get(raw)
            if parsed is None:
                parsed = _parse_composition(raw)
                parsed_cache[raw] = parsed
        else:
            parsed = {str(row.species_top): float(unmatched_share)}
        top = str(row.species_top)
        share = parsed.get(top)
        if share is None or share <= 0.0:
            raise TimeSeriesError(
                f"point {row.point_id}: top species {top!r} is absent from "
                f"the composition or has zero share"
            )
        compositions.append(parsed)
        shares.append(float(share))

    merged["species_pct"] = [
        json.dumps(value, sort_keys=True) for value in compositions
    ]
    merged["species_share"] = shares
    merged["mixed"] = merged["species_share"] < 50.0
    return merged


def _inversion_columns(
    frame: pd.DataFrame, ecozone_lookup: EcozoneLookup, caps: bool
) -> pd.DataFrame:
    frame = frame.copy()
    frame["species_code"] = frame["species_top"].map(SPECIES_MAP)
    frame["ecozone_code"] = frame["ecozone"].map(ecozone_lookup.by_name)

    results: list[dict[str, Any]] = []
    for row in frame.itertuples(index=False):
        biomass = float(row.biomass)
        species_code = row.species_code
        ecozone_code = row.ecozone_code
        if not isinstance(species_code, str) or not species_code:
            results.append(
                _failed_inversion(
                    f"no NFI species mapping for {row.species_top!r}",
                    monotonic_override=False,
                )
            )
            continue
        if pd.isna(ecozone_code):
            results.append(
                _failed_inversion(
                    f"unknown ecozone {row.ecozone!r}",
                    monotonic_override=False,
                )
            )
            continue
        try:
            inverted = invert_biomass(
                biomass, species_code, int(ecozone_code), caps=caps
            )
        except ValueError as error:
            results.append(_failed_inversion(str(error), monotonic_override=False))
            continue
        results.append(
            {
                "vol_merch": float(inverted["vol_merch"]),
                "vol_total": float(inverted["vol_total"]),
                "converged": bool(inverted["converged"]),
                "monotonic_override": bool(inverted["monotonic_override"]),
                ROUND_TRIP_COLUMN: float(inverted["roundtrip_agb_error"]),
                "inversion_error": str(inverted["error"]),
            }
        )

    appended = pd.DataFrame(results, index=frame.index)
    return pd.concat([frame, appended], axis=1)


def _failed_inversion(error: str, *, monotonic_override: bool) -> dict[str, Any]:
    return {
        "vol_merch": math.nan,
        "vol_total": math.nan,
        "converged": False,
        "monotonic_override": monotonic_override,
        ROUND_TRIP_COLUMN: math.nan,
        "inversion_error": error,
    }


def invert_series(
    points: pd.DataFrame,
    ecozone_lookup: EcozoneLookup,
    *,
    caps: bool = True,
) -> pd.DataFrame:
    """Invert every point-year to merchantable and total volume.

    Unknown ecozones, unmapped species and non-converged inversions are kept
    as rows with ``converged=False``.  The caller can therefore account for
    every input row instead of guessing why rows disappeared.
    """
    _require_columns(
        points,
        ("point_id", "tile_id", "year", "age", "biomass", "species_top", "ecozone"),
        "SCANFI points",
    )
    return _inversion_columns(points, ecozone_lookup, caps)


def _wide_point_table(points: pd.DataFrame) -> pd.DataFrame:
    base_columns = (
        "point_id",
        "tile_id",
        "row",
        "col",
        "ecozone",
        "ecozone_code",
        "species_top",
        "species_group",
        "species_code",
        "species_share",
        "mixed",
        "species_pct_matched",
    )
    base = points.drop_duplicates("point_id")[list(base_columns)].set_index("point_id")
    value_columns = ("age", "biomass", "vol_merch", "vol_total", "converged")
    wide = base.copy()
    for column in value_columns:
        pivot = points.pivot(index="point_id", columns="year", values=column)
        pivot.columns = [f"{column}_{int(year)}" for year in pivot.columns]
        wide = wide.join(pivot)
    return wide.reset_index()


def _compare_flags(computed: pd.Series, expected: pd.Series, column: str) -> None:
    computed_bool = computed.fillna(False).astype(bool).to_numpy()
    expected_bool = expected.fillna(False).astype(bool).to_numpy()
    if not np.array_equal(computed_bool, expected_bool):
        mismatches = int(np.count_nonzero(computed_bool != expected_bool))
        raise TimeSeriesError(
            f"{mismatches} rows disagree with the supplied {column!r} flag"
        )


def compute_volume_increments(
    wide_points: pd.DataFrame,
    *,
    flags: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Form 2005-2015 and 2015-2025 volume increments and growth flags.

    ``flags`` is the wide point table from ``scanfi_ts_increments.csv``.  When
    supplied, its age-reset, biomass-drop and disturbance flags are reused and
    checked against the recomputed values; a disagreement fails the run.
    Total and merchantable increments are separate columns.
    """
    required = {
        "point_id",
        "tile_id",
        "row",
        "col",
        "ecozone",
        "species_top",
        "species_group",
        "species_code",
        "species_share",
        "mixed",
        "species_pct_matched",
    }
    _require_columns(wide_points, required, "SCANFI point table")
    wide = _wide_point_table(wide_points)

    flag_lookup: pd.DataFrame | None = None
    if flags is not None:
        flag_lookup = flags.drop_duplicates("point_id").set_index("point_id")

    for interval, (start_year, end_year) in INTERVALS.items():
        tag = INTERVAL_TAGS[interval]
        dage = wide[f"age_{end_year}"] - wide[f"age_{start_year}"]
        dbiomass = wide[f"biomass_{end_year}"] - wide[f"biomass_{start_year}"]
        wide[f"dage_{tag}"] = dage
        wide[f"dbiomass_{tag}"] = dbiomass

        converged = wide[f"converged_{start_year}"] & wide[f"converged_{end_year}"]
        wide[f"converged_{tag}"] = converged
        wide[f"integral_age_change_{tag}"] = dage.between(5, 20)

        for basis, prefix in (("total", "total"), ("merchantable", "merch")):
            source = f"vol_{'total' if basis == 'total' else 'merch'}"
            delta = wide[f"{source}_{end_year}"] - wide[f"{source}_{start_year}"]
            wide[f"dvol_{prefix}_{tag}"] = delta
            valid = converged & (dage > 0) & delta.notna()
            annual = delta / dage.where(dage > 0)
            wide[f"annual_{prefix}_{tag}"] = annual.where(valid)
            wide[f"annual_{prefix}_{tag}_core"] = annual.where(
                valid & dage.between(5, 20)
            )
            wide[f"decadal_{prefix}_{tag}"] = (delta / 10.0).where(valid)
            wide[f"negative_{prefix}_{tag}"] = delta.notna() & (delta < 0)

        wide[f"age_reset_{tag}"] = dage < 0
        wide[f"age_reset_strong_{tag}"] = dage < -2
        wide[f"age_static_{tag}"] = dage == 0
        wide[f"biomass_drop_{tag}"] = dbiomass < 0
        wide[f"disturbance_{tag}"] = wide[f"age_reset_strong_{tag}"] | (dbiomass < -20)

        mid_age = (wide[f"age_{start_year}"] + wide[f"age_{end_year}"]) / 2.0
        wide[f"mid_age_{tag}"] = mid_age
        age_bin = np.floor(mid_age / AGE_BIN_WIDTH) * AGE_BIN_WIDTH
        wide[f"age_bin_20_{tag}"] = age_bin.astype("Int64")
        wide[f"age_mid_20_{tag}"] = age_bin + AGE_BIN_WIDTH / 2.0
        wide[f"age_bin_label_{tag}"] = age_bin.map(
            lambda value: (
                f"{int(value)}-{int(value) + AGE_BIN_WIDTH - 1}"
                if pd.notna(value)
                else ""
            )
        )

        if flag_lookup is not None:
            for flag in (
                "age_reset",
                "age_reset_strong",
                "age_static",
                "biomass_drop",
                "disturbance",
            ):
                column = f"{flag}_{tag}"
                if column not in flag_lookup.columns:
                    raise TimeSeriesError(f"supplied flags missing column {column!r}")
                expected = flag_lookup[column].reindex(wide["point_id"])
                _compare_flags(wide[column], expected, column)
                wide[column] = expected.fillna(False).astype(bool).to_numpy()

    wide["inversion_complete"] = wide[[f"converged_{year}" for year in YEARS]].all(
        axis=1
    )
    return wide


def _basis_prefix(basis: str) -> str:
    if basis == "total":
        return "total"
    if basis == "merchantable":
        return "merch"
    raise TimeSeriesError(f"unknown volume basis {basis!r}")


def _interval_tag(interval: str) -> str:
    try:
        return INTERVAL_TAGS[interval]
    except KeyError as error:
        raise TimeSeriesError(f"unknown interval {interval!r}") from error


def aggregate_increments(
    increments: pd.DataFrame,
    *,
    interval: str,
    basis: str = "total",
    group_keys: Sequence[str] = DEFAULT_GROUP_KEYS,
    series: Sequence[str] = SERIES,
) -> pd.DataFrame:
    """Aggregate annual volume increments by the requested cells and series.

    Each output row is one cell x series.  ``series`` selects the population:
    all valid increments, positive increments only, undisturbed points only,
    or undisturbed positive increments.  Median, IQR, mean, n, negative share
    and disturbance share are reported; total and merchantable bases must be
    aggregated separately.
    """
    tag = _interval_tag(interval)
    prefix = _basis_prefix(basis)
    value_column = f"annual_{prefix}_{tag}"
    required = {
        "point_id",
        f"dage_{tag}",
        f"disturbance_{tag}",
        f"converged_{tag}",
        f"age_bin_20_{tag}",
        f"age_mid_20_{tag}",
        value_column,
    }
    _require_columns(increments, required, "SCANFI increments")

    frame = increments.copy()
    frame["age_bin_20"] = frame[f"age_bin_20_{tag}"]
    frame["age_mid_20"] = frame[f"age_mid_20_{tag}"]
    frame["age_bin_label"] = frame["age_bin_20"].map(
        lambda value: (
            f"{int(value)}-{int(value) + AGE_BIN_WIDTH - 1}" if pd.notna(value) else ""
        )
    )
    unknown_series = sorted(set(series).difference(SERIES))
    if unknown_series:
        raise TimeSeriesError(f"unknown series: {', '.join(unknown_series)}")

    resolved_keys = tuple(
        "age_bin_20" if key in ("age_bin_20", f"age_bin_20_{tag}") else key
        for key in group_keys
    )
    _require_columns(frame, resolved_keys, "SCANFI increments")

    valid = (
        frame[f"converged_{tag}"]
        & (frame[f"dage_{tag}"] > 0)
        & frame[value_column].notna()
    )
    base = frame.loc[valid].copy()
    if base.empty:
        raise TimeSeriesError(f"no valid {basis} increments for {interval}")

    rows: list[dict[str, Any]] = []
    grouped = base.groupby(list(resolved_keys), dropna=False, sort=False)
    for keys, part in grouped:
        key_values = keys if isinstance(keys, tuple) else (keys,)
        record = dict(zip(resolved_keys, key_values))
        record.update(
            {
                "interval": interval,
                "volume_basis": basis,
                "n_group": len(part),
                "share_disturbance": float(part[f"disturbance_{tag}"].mean()),
                "share_age_reset": float((part[f"dage_{tag}"] < 0).mean()),
            }
        )
        for series_name in series:
            if series_name == "all":
                mask = pd.Series(True, index=part.index)
            elif series_name == "positive":
                mask = part[value_column] > 0
            elif series_name == "undisturbed":
                mask = ~part[f"disturbance_{tag}"]
            else:
                mask = (~part[f"disturbance_{tag}"]) & (part[value_column] > 0)
            values = part.loc[mask, value_column].dropna()
            positive = values[values > 0]
            n_values = int(values.size)
            mean_value = float(values.mean()) if n_values else math.nan
            se_value = (
                float(values.std(ddof=1) / math.sqrt(n_values))
                if n_values > 1
                else math.nan
            )
            ci_half = 1.959963984540054 * se_value
            record.update(
                {
                    "series": series_name,
                    "n": n_values,
                    "median_annual": float(values.median())
                    if n_values
                    else math.nan,
                    "mean_annual": mean_value,
                    "q25_annual": float(values.quantile(0.25))
                    if n_values
                    else math.nan,
                    "q75_annual": float(values.quantile(0.75))
                    if n_values
                    else math.nan,
                    "median_positive": float(positive.median())
                    if positive.size
                    else math.nan,
                    "share_negative": float((values < 0).mean())
                    if n_values
                    else math.nan,
                    "n_positive": int(positive.size),
                    "se_mean": se_value,
                    "mean_ci95_low": mean_value - ci_half
                    if np.isfinite(ci_half)
                    else math.nan,
                    "mean_ci95_high": mean_value + ci_half
                    if np.isfinite(ci_half)
                    else math.nan,
                }
            )
            record["iqr_annual"] = record["q75_annual"] - record["q25_annual"]
            rows.append(dict(record))

    result = pd.DataFrame(rows)
    sort_keys = [key for key in resolved_keys if key != "age_bin_20"]
    if "age_bin_20" in result.columns:
        result["age_bin_sort"] = result["age_bin_20"].astype("Float64").fillna(10**6)
        if "age_mid_20" not in result.columns:
            result["age_mid_20"] = (
                result["age_bin_20"].astype("Float64") + AGE_BIN_WIDTH / 2.0
            )
        if "age_bin_label" not in result.columns:
            result["age_bin_label"] = result["age_bin_20"].map(
                lambda value: (
                    f"{int(value)}-{int(value) + AGE_BIN_WIDTH - 1}"
                    if pd.notna(value)
                    else ""
                )
            )
        result = result.sort_values(
            sort_keys + ["age_bin_sort", "series"], kind="stable"
        ).drop(columns="age_bin_sort")
        result["age_bin_20"] = result["age_bin_20"].astype("Int64")
    else:
        result = result.sort_values(sort_keys + ["series"], kind="stable")
    return result.reset_index(drop=True)


def aggregate_by_bec(
    increments: pd.DataFrame,
    *,
    interval: str,
    basis: str = "total",
    bec_column: str = "bec_zone",
    group_keys: Sequence[str] = BEC_GROUP_KEYS,
    series: Sequence[str] = SERIES,
) -> pd.DataFrame:
    """Aggregate increments by BEC zone and the requested cell keys.

    ``bec_column`` is always included in the grouping, even when the caller
    passes a shorter ``group_keys`` tuple.  Every increment row must already
    carry an explicit BEC label (including ``unknown_bec``); a null BEC label
    fails the run instead of being silently pooled.  Total and merchantable
    bases must be requested separately, as in :func:`aggregate_increments`.
    """
    _require_columns(increments, (bec_column,), "SCANFI increments")
    if increments[bec_column].isna().any():
        raise TimeSeriesError(f"SCANFI increments have null {bec_column!r} labels")
    if increments[bec_column].astype(str).str.strip().eq("").any():
        raise TimeSeriesError(f"SCANFI increments have blank {bec_column!r} labels")
    keys = tuple(group_keys)
    if bec_column not in keys:
        keys = (bec_column, *keys)
    return aggregate_increments(
        increments,
        interval=interval,
        basis=basis,
        group_keys=keys,
        series=series,
    )


def load_psp_pai(path: Path) -> pd.DataFrame:
    """Load the PSP PAI cell table and validate its comparison keys."""
    if not path.is_file():
        raise TimeSeriesError(f"missing PSP PAI table: {path}")
    frame = pd.read_csv(path)
    required = (
        "bec_zone",
        "species_group",
        "mid_age_bin",
        "volume_basis",
        "n",
        "median_pai",
        "q25_pai",
        "q75_pai",
    )
    _require_columns(frame, required, "PSP PAI")
    for column in ("mid_age_bin", "n", "median_pai", "q25_pai", "q75_pai"):
        frame[column] = pd.to_numeric(frame[column], errors="raise")
    if not set(frame["volume_basis"]).issubset({"total", "merchantable"}):
        raise TimeSeriesError("PSP PAI volume_basis must be total or merchantable")
    return frame


def load_curve_library(
    index_path: Path, province_path: Path, province: str = "BC"
) -> CurveLibrary:
    """Load the published curve index and the province raw/transformed arrays."""
    if not index_path.is_file():
        raise TimeSeriesError(f"missing curve index: {index_path}")
    if not province_path.is_file():
        raise TimeSeriesError(f"missing province curve payload: {province_path}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    payload = json.loads(province_path.read_text(encoding="utf-8"))
    metadata = pd.DataFrame(index.get("curves", []))
    _require_columns(
        metadata,
        ("tile_id", "species_group", "curve_uid", "model_id", "province"),
        "curve index",
    )
    metadata = metadata[
        metadata["province"].astype(str).str.upper() == province.upper()
    ]
    metadata = metadata.copy()
    metadata["curve_uid"] = metadata["curve_uid"].astype(int)

    raw_arrays = payload.get("curves", {})
    arrays: dict[int, dict[str, tuple[tuple[float, float], ...]]] = {}
    warnings: list[str] = []
    for row in metadata.itertuples(index=False):
        uid = int(row.curve_uid)
        entry = raw_arrays.get(str(uid))
        if entry is None:
            warnings.append(f"curve {uid} missing from {province_path.name}")
            continue
        parsed: dict[str, tuple[tuple[float, float], ...]] = {}
        for basis in ("raw", "transformed"):
            points = entry.get(basis)
            if not points:
                warnings.append(f"curve {uid} missing {basis} array")
                continue
            array = np.asarray(points, dtype=float)
            if array.ndim != 2 or array.shape[1] != 2 or len(array) < 2:
                warnings.append(f"curve {uid} has malformed {basis} array")
                continue
            if not np.all(np.diff(array[:, 0]) > 0):
                warnings.append(f"curve {uid} {basis} ages are not increasing")
                continue
            parsed[basis] = tuple((float(age), float(volume)) for age, volume in array)
        if {"raw", "transformed"}.issubset(parsed):
            arrays[uid] = parsed
    if not arrays:
        raise TimeSeriesError("no usable BC curve arrays")
    return CurveLibrary(
        metadata=metadata, arrays=arrays, province=province, warnings=tuple(warnings)
    )


def species_top_to_curve_group(species_top: str) -> str:
    """Return the preferred published curve group for a SCANFI top species."""
    groups = CURVE_GROUP_BY_SPECIES_TOP.get(str(species_top))
    if not groups:
        raise TimeSeriesError(f"no curve-group mapping for {species_top!r}")
    return groups[0]


def select_curve_uid(
    library: CurveLibrary, tile_id: str, species_top: str
) -> int | None:
    """Choose the tile curve for a SCANFI point and document the fallback.

    Preference order: species-exact match in the preferred group, the tile's
    generic coniferous curve, the preferred group's lowest uid, then the
    conifer fallback groups.  ``None`` means the tile has no published curve.
    """
    tile = str(tile_id)
    candidates = library.metadata[library.metadata["tile_id"].astype(str) == tile]
    if candidates.empty:
        return None
    preferred = list(CURVE_GROUP_BY_SPECIES_TOP.get(str(species_top), ()))
    c = candidates[candidates["species_group"].isin(preferred)]
    if c.empty and preferred:
        c = candidates[candidates["species_group"].isin(("conifer_mixed", "conifer"))]
    if c.empty:
        c = candidates[candidates["species_group"].isin(_CURVE_GROUP_FALLBACKS)]
    if c.empty:
        return None

    exact_species = (
        "BROADLEAF" if species_top == "broadleaf" else SPECIES_MAP.get(str(species_top))
    )
    if exact_species:
        exact = c[c["species"].astype(str) == exact_species]
        if not exact.empty:
            return int(exact.sort_values("curve_uid").iloc[0]["curve_uid"])

    generic_id = f"_coniferous_{tile.lower()}"
    generic = candidates[candidates["model_id"].astype(str).str.endswith(generic_id)]
    if not generic.empty:
        return int(generic.sort_values("curve_uid").iloc[0]["curve_uid"])
    return int(c.sort_values("curve_uid").iloc[0]["curve_uid"])


def _finite_difference(points: Sequence[tuple[float, float]], age: float) -> float:
    ages: np.ndarray = np.asarray([point[0] for point in points], dtype=float)
    volumes: np.ndarray = np.asarray([point[1] for point in points], dtype=float)
    if not math.isfinite(age) or age < ages[0] or age > ages[-1]:
        return math.nan
    lower = max(float(ages[0]), age - 0.5)
    upper = min(float(ages[-1]), age + 0.5)
    if upper <= lower:
        return math.nan
    lower_volume = float(np.interp(lower, ages, volumes))
    upper_volume = float(np.interp(upper, ages, volumes))
    return (upper_volume - lower_volume) / (upper - lower)


def curve_derivative(
    library: CurveLibrary, curve_uid: int, age: float, *, basis: str = "raw"
) -> float:
    """Return dV/dage (m3/ha/yr) by centred finite difference on the array."""
    if basis not in ("raw", "transformed"):
        raise TimeSeriesError(f"unknown curve basis {basis!r}")
    arrays = library.arrays.get(int(curve_uid))
    if arrays is None:
        return math.nan
    return _finite_difference(arrays[basis], float(age))


def attach_curve_derivatives(
    increments: pd.DataFrame,
    library: CurveLibrary,
) -> pd.DataFrame:
    """Attach matched curve metadata and raw/transformed derivatives.

    The derivative is evaluated at each interval's midpoint age, only inside
    the published 1-200 year array support.  ``curve_uid`` and
    ``curve_match_note`` record the tile/species match for audit.
    """
    _require_columns(
        increments,
        ("tile_id", "species_top", "species_group"),
        "SCANFI increments",
    )
    frame = increments.copy()

    matches: dict[tuple[str, str], int | None] = {}
    for row in (
        frame[["tile_id", "species_top"]].drop_duplicates().itertuples(index=False)
    ):
        matches[(str(row.tile_id), str(row.species_top))] = select_curve_uid(
            library, str(row.tile_id), str(row.species_top)
        )
    frame["curve_uid"] = [
        matches[(str(tile), str(species))]
        for tile, species in zip(frame["tile_id"], frame["species_top"])
    ]
    metadata = library.metadata.set_index("curve_uid")
    frame["curve_group"] = frame["curve_uid"].map(
        lambda uid: (
            metadata.loc[int(uid), "species_group"]
            if pd.notna(uid) and int(uid) in metadata.index
            else None
        )
    )
    frame["curve_model_id"] = frame["curve_uid"].map(
        lambda uid: (
            metadata.loc[int(uid), "model_id"]
            if pd.notna(uid) and int(uid) in metadata.index
            else None
        )
    )
    frame["curve_species"] = frame["curve_uid"].map(
        lambda uid: (
            metadata.loc[int(uid), "species"]
            if pd.notna(uid) and int(uid) in metadata.index
            else None
        )
    )
    frame["curve_match_note"] = [
        f"{species_top} -> {curve_group}"
        if pd.notna(uid)
        else f"{species_top}: no curve for tile {tile}"
        for tile, species_top, curve_group, uid in zip(
            frame["tile_id"],
            frame["species_top"],
            frame["curve_group"],
            frame["curve_uid"],
        )
    ]

    derivative_cache: dict[tuple[int, float, str], float] = {}
    for interval, (start_year, end_year) in INTERVALS.items():
        tag = INTERVAL_TAGS[interval]
        mid_age = (frame[f"age_{start_year}"] + frame[f"age_{end_year}"]) / 2.0
        raw_values: list[float] = []
        transformed_values: list[float] = []
        for uid, age in zip(frame["curve_uid"], mid_age):
            if pd.isna(uid) or pd.isna(age):
                raw_values.append(math.nan)
                transformed_values.append(math.nan)
                continue
            key = (int(uid), round(float(age), 6), "raw")
            raw = derivative_cache.get(key)
            if raw is None:
                raw = curve_derivative(library, int(uid), float(age), basis="raw")
                derivative_cache[key] = raw
            key = (int(uid), round(float(age), 6), "transformed")
            transformed = derivative_cache.get(key)
            if transformed is None:
                transformed = curve_derivative(
                    library, int(uid), float(age), basis="transformed"
                )
                derivative_cache[key] = transformed
            raw_values.append(raw)
            transformed_values.append(transformed)
        frame[f"curve_raw_deriv_{tag}"] = raw_values
        frame[f"curve_transformed_deriv_{tag}"] = transformed_values
    return frame


def _aggregate_scanfi_for_comparison(
    increments: pd.DataFrame,
    *,
    interval: str,
    basis: str,
    group_keys: Sequence[str],
    series: Sequence[str],
) -> pd.DataFrame:
    result = aggregate_increments(
        increments,
        interval=interval,
        basis=basis,
        group_keys=group_keys,
        series=series,
    )
    return result


def _psp_bec_cells(psp: pd.DataFrame, basis: str) -> pd.DataFrame:
    """Return PSP cells with BEC retained, before pooling to group x age."""
    subset = psp[psp["volume_basis"] == basis].copy()
    if subset.empty:
        raise TimeSeriesError(f"PSP PAI has no {basis} cells")
    subset["age_bin_20"] = subset["mid_age_bin"].astype(int)
    subset["age_mid_20"] = subset["age_bin_20"] + AGE_BIN_WIDTH / 2.0
    subset["age_bin_label"] = subset["age_bin_20"].map(
        lambda value: f"{value}-{value + AGE_BIN_WIDTH - 1}"
    )
    return subset[
        [
            "bec_zone",
            "species_group",
            "age_bin_20",
            "age_mid_20",
            "age_bin_label",
            "n",
            "median_pai",
            "q25_pai",
            "q75_pai",
        ]
    ]


def _psp_reference(psp: pd.DataFrame, basis: str) -> pd.DataFrame:
    subset = _psp_bec_cells(psp, basis)
    return subset.groupby(["species_group", "age_bin_20"], as_index=False).agg(
        age_mid_20=("age_mid_20", "first"),
        age_bin_label=("age_bin_label", "first"),
        n_bec_cells=("bec_zone", "nunique"),
        n_psp=("n", "sum"),
        psp_median=("median_pai", "median"),
        psp_q25=("q25_pai", "median"),
        psp_q75=("q75_pai", "median"),
    )


def _curve_reference(
    increments: pd.DataFrame,
    *,
    interval: str,
    group_keys: Sequence[str],
) -> pd.DataFrame:
    tag = _interval_tag(interval)
    frame = increments.copy()
    frame["age_bin_20"] = frame[f"age_bin_20_{tag}"]
    frame["age_mid_20"] = frame[f"age_mid_20_{tag}"]
    frame["age_bin_label"] = frame["age_bin_20"].map(
        lambda value: (
            f"{int(value)}-{int(value) + AGE_BIN_WIDTH - 1}" if pd.notna(value) else ""
        )
    )
    raw = f"curve_raw_deriv_{tag}"
    transformed = f"curve_transformed_deriv_{tag}"
    _require_columns(frame, list(group_keys) + [raw, transformed], "curve derivatives")
    grouped = frame.groupby(list(group_keys), dropna=False, sort=False)
    rows = []
    for keys, part in grouped:
        key_values = keys if isinstance(keys, tuple) else (keys,)
        record = dict(zip(group_keys, key_values))
        record.update(
            {
                "n_curve_points": int(
                    (part[raw].notna() | part[transformed].notna()).sum()
                ),
                "curve_raw_median": float(part[raw].median()),
                "curve_transformed_median": float(part[transformed].median()),
                "age_mid_20": float(part["age_mid_20"].median()),
                "age_bin_label": part["age_bin_label"].iloc[0],
            }
        )
        rows.append(record)
    return pd.DataFrame(rows)


def _metric_block(
    cells: pd.DataFrame,
    *,
    comparison: str,
    series: str,
    group_key: str,
) -> dict[str, Any]:
    part = cells[
        (cells["comparison"] == comparison)
        & (cells["series"] == series)
        & cells["scanfi_value"].notna()
        & cells["reference_value"].notna()
    ]
    if part.empty:
        return {
            "comparison": comparison,
            "series": series,
            "interval": "",
            "group_key": group_key,
            "group": "overall",
            "n_cells": 0,
        }
    scanfi = part["scanfi_value"].to_numpy(float)
    reference = part["reference_value"].to_numpy(float)
    diff = scanfi - reference
    pearson = (
        float(np.corrcoef(scanfi, reference)[0, 1])
        if len(part) >= 3 and np.std(scanfi) > 0 and np.std(reference) > 0
        else math.nan
    )
    spearman = (
        float(pd.Series(scanfi).corr(pd.Series(reference), method="spearman"))
        if len(part) >= 3
        else math.nan
    )
    return {
        "comparison": comparison,
        "series": series,
        "interval": str(part["interval"].iloc[0]),
        "group_key": group_key,
        "group": "overall",
        "n_cells": len(part),
        "pearson": pearson,
        "spearman": spearman,
        "median_diff": float(np.median(diff)),
        "mean_diff": float(np.mean(diff)),
        "median_abs_diff": float(np.median(np.abs(diff))),
        "rmse": float(np.sqrt(np.mean(diff**2))),
        "median_reference": float(np.median(reference)),
        "median_scanfi": float(np.median(scanfi)),
    }


def _metrics_by_group(
    cells: pd.DataFrame,
    *,
    comparison: str,
    series: str,
    group_column: str,
    group_key: str,
) -> list[dict[str, Any]]:
    rows = []
    subset = cells[(cells["comparison"] == comparison) & (cells["series"] == series)]
    subset = subset[subset["scanfi_value"].notna() & subset["reference_value"].notna()]
    for group, part in subset.groupby(group_column, dropna=False, sort=True):
        if part.empty:
            continue
        scanfi = part["scanfi_value"].to_numpy(float)
        reference = part["reference_value"].to_numpy(float)
        diff = scanfi - reference
        pearson = (
            float(np.corrcoef(scanfi, reference)[0, 1])
            if len(part) >= 3 and np.std(scanfi) > 0 and np.std(reference) > 0
            else math.nan
        )
        spearman = (
            float(pd.Series(scanfi).corr(pd.Series(reference), method="spearman"))
            if len(part) >= 3
            else math.nan
        )
        rows.append(
            {
                "comparison": comparison,
                "series": series,
                "interval": str(part["interval"].iloc[0]),
                "group_key": group_key,
                "group": str(group),
                "n_cells": len(part),
                "pearson": pearson,
                "spearman": spearman,
                "median_diff": float(np.nanmedian(diff)),
                "mean_diff": float(np.nanmean(diff)),
                "median_abs_diff": float(np.nanmedian(np.abs(diff))),
                "rmse": float(np.sqrt(np.nanmean(diff**2))),
                "median_reference": float(np.nanmedian(reference)),
                "median_scanfi": float(np.nanmedian(scanfi)),
            }
        )
    return rows


def compare_to_psp_and_curves(
    increments: pd.DataFrame,
    psp_pai: pd.DataFrame,
    *,
    interval: str = "2015-2025",
    basis: str = "total",
    series: Sequence[str] = SERIES,
) -> ComparisonResult:
    """Compare SCANFI volume increments with PSP PAI and curve derivatives.

    PSP cells retain their BEC detail; SCANFI has ecozone, not BEC, so the
    shared comparison is species group x 20-year midpoint age.  PSP BEC cell
    medians are aggregated by median and their IQR is preserved in the output.
    Curve comparisons are made at species group x age and at the finer
    tile x species group x age level.  Only total volume is compared here.
    """
    if basis != "total":
        raise TimeSeriesError("PSP/curve comparison is defined for total volume only")
    _require_columns(
        increments,
        ("tile_id", "species_top", "curve_uid", "curve_group"),
        "curve-matched increments",
    )
    frame = increments.copy()
    frame["curve_group"] = frame["curve_group"].fillna(
        frame["species_top"].map(species_top_to_curve_group)
    )

    cells: list[pd.DataFrame] = []
    scanfi_group_age = aggregate_increments(
        frame,
        interval=interval,
        basis=basis,
        group_keys=("curve_group", "age_bin_20"),
        series=series,
    )
    scanfi_group_age = scanfi_group_age.rename(columns={"curve_group": "species_group"})

    psp = _psp_reference(psp_pai, basis)
    psp_merged = scanfi_group_age.merge(
        psp,
        on=["species_group", "age_bin_20"],
        how="inner",
        suffixes=("", "_psp"),
    )
    psp_merged["comparison"] = "psp_group_age"
    psp_merged["reference_value"] = psp_merged["psp_median"]
    psp_merged["scanfi_value"] = psp_merged["median_annual"]
    psp_merged["diff"] = psp_merged["scanfi_value"] - psp_merged["reference_value"]
    psp_merged["n_reference"] = psp_merged["n_psp"]
    cells.append(psp_merged)

    psp_bec = _psp_bec_cells(psp_pai, basis)
    bec_merged = scanfi_group_age.merge(
        psp_bec,
        on=["species_group", "age_bin_20"],
        how="inner",
        suffixes=("", "_psp"),
    )
    bec_merged["comparison"] = "psp_bec_group_age"
    bec_merged["reference_value"] = bec_merged["median_pai"]
    bec_merged["scanfi_value"] = bec_merged["median_annual"]
    bec_merged["diff"] = bec_merged["scanfi_value"] - bec_merged["reference_value"]
    bec_merged["n_reference"] = bec_merged["n_psp"]
    cells.append(bec_merged)

    scanfi_tile = aggregate_increments(
        frame,
        interval=interval,
        basis=basis,
        group_keys=("tile_id", "curve_group", "age_bin_20"),
        series=series,
    )
    curve_tile = _curve_reference(
        frame, interval=interval, group_keys=("tile_id", "curve_group", "age_bin_20")
    )
    tile_merged = scanfi_tile.merge(
        curve_tile,
        on=["tile_id", "curve_group", "age_bin_20"],
        how="inner",
        suffixes=("", "_curve"),
    )
    for curve_basis in ("raw", "transformed"):
        part = tile_merged.copy()
        part["comparison"] = f"curve_{curve_basis}_tile_group_age"
        part["species_group"] = part["curve_group"]
        part["reference_value"] = part[f"curve_{curve_basis}_median"]
        part["scanfi_value"] = part["median_annual"]
        part["diff"] = part["scanfi_value"] - part["reference_value"]
        part["n_reference"] = part["n_curve_points"]
        cells.append(part)

    scanfi_group_curve = aggregate_increments(
        frame,
        interval=interval,
        basis=basis,
        group_keys=("curve_group", "age_bin_20"),
        series=series,
    )
    curve_group = _curve_reference(
        frame, interval=interval, group_keys=("curve_group", "age_bin_20")
    )
    group_merged = scanfi_group_curve.merge(
        curve_group,
        on=["curve_group", "age_bin_20"],
        how="inner",
        suffixes=("", "_curve"),
    )
    for curve_basis in ("raw", "transformed"):
        part = group_merged.copy()
        part["comparison"] = f"curve_{curve_basis}_group_age"
        part["species_group"] = part["curve_group"]
        part["reference_value"] = part[f"curve_{curve_basis}_median"]
        part["scanfi_value"] = part["median_annual"]
        part["diff"] = part["scanfi_value"] - part["reference_value"]
        part["n_reference"] = part["n_curve_points"]
        cells.append(part)

    combined = pd.concat(cells, ignore_index=True, sort=False)
    keep = [
        "comparison",
        "volume_basis",
        "series",
        "interval",
        "tile_id",
        "bec_zone",
        "species_group",
        "ecozone",
        "age_bin_20",
        "age_mid_20",
        "age_bin_label",
        "n",
        "n_group",
        "n_reference",
        "n_bec_cells",
        "scanfi_value",
        "reference_value",
        "diff",
        "median_annual",
        "q25_annual",
        "q75_annual",
        "psp_median",
        "psp_q25",
        "psp_q75",
        "curve_raw_median",
        "curve_transformed_median",
    ]
    combined = combined[[column for column in keep if column in combined.columns]]

    metric_rows: list[dict[str, Any]] = []
    for comparison in sorted(combined["comparison"].unique()):
        for series_name in series:
            metric_rows.append(
                _metric_block(
                    combined,
                    comparison=comparison,
                    series=series_name,
                    group_key="overall",
                )
            )
            if comparison == "psp_bec_group_age":
                group_column = "bec_zone"
            elif "group_age" in comparison:
                group_column = "species_group"
            else:
                group_column = "tile_id"
            metric_rows.extend(
                _metrics_by_group(
                    combined,
                    comparison=comparison,
                    series=series_name,
                    group_column=group_column,
                    group_key=group_column,
                )
            )
    metrics = pd.DataFrame(metric_rows)
    metrics = metrics.sort_values(
        ["interval", "comparison", "series", "group_key", "group"], kind="stable"
    ).reset_index(drop=True)

    verdict = _curve_verdict(combined, metrics)
    return ComparisonResult(cells=combined, metrics=metrics, verdict=verdict)


def compare_to_psp_and_curves_by_bec(
    increments: pd.DataFrame,
    psp_pai: pd.DataFrame,
    *,
    interval: str = "2015-2025",
    basis: str = "total",
    bec_column: str = "bec_zone",
    series: Sequence[str] = SERIES,
) -> ComparisonResult:
    """Compare SCANFI increments with PSP PAI and curves inside each BEC zone.

    Unlike :func:`compare_to_psp_and_curves`, which pools PSP BEC cells to
    species group x age, this function keeps the point-level BEC assignment.
    A SCANFI cell is matched only to the PSP cell with the same BEC zone,
    species group and 20-year midpoint age bin.  Curve references are the
    median raw/transformed derivative of the same BEC x species group x age
    cell, so the comparison is at the requested BEC resolution.

    Only total volume is compared; merchantable increments remain in the
    separate BEC aggregation table.  Cells labelled ``unknown_bec`` do not
    match PSP and are excluded from the comparison metrics, not imputed.
    """
    if basis != "total":
        raise TimeSeriesError("PSP/curve BEC comparison is defined for total volume only")
    tag = _interval_tag(interval)
    _require_columns(
        increments,
        (
            bec_column,
            "species_top",
            "curve_uid",
            "curve_group",
            f"curve_raw_deriv_{tag}",
            f"curve_transformed_deriv_{tag}",
        ),
        "BEC-matched increments",
    )
    frame = increments.copy()
    if bec_column != "bec_zone":
        frame["bec_zone"] = frame[bec_column]
    unknown_mask = frame["bec_zone"].eq(BEC_UNKNOWN)
    excluded_unknown_rows = int(unknown_mask.sum())
    frame = frame.loc[~unknown_mask].copy()
    if frame.empty:
        raise TimeSeriesError("no BEC-assigned increments for the BEC comparison")
    frame["curve_group"] = frame["curve_group"].fillna(
        frame["species_top"].map(species_top_to_curve_group)
    )

    scanfi = aggregate_by_bec(
        frame,
        interval=interval,
        basis=basis,
        bec_column="bec_zone",
        group_keys=("bec_zone", "curve_group", "age_bin_20"),
        series=series,
    )
    scanfi["species_group"] = scanfi["curve_group"]

    cells: list[pd.DataFrame] = []
    psp = _psp_bec_cells(psp_pai, basis)
    psp_merged = scanfi.merge(
        psp,
        on=["bec_zone", "species_group", "age_bin_20"],
        how="inner",
        suffixes=("", "_psp"),
    )
    psp_merged["comparison"] = "psp_bec_group_age"
    psp_merged["reference_value"] = psp_merged["median_pai"]
    psp_merged["scanfi_value"] = psp_merged["median_annual"]
    psp_merged["diff"] = psp_merged["scanfi_value"] - psp_merged["reference_value"]
    psp_merged["n_reference"] = psp_merged["n_psp"]
    cells.append(psp_merged)

    curve_reference = _curve_reference(
        frame,
        interval=interval,
        group_keys=("bec_zone", "curve_group", "age_bin_20"),
    )
    curve_merged = scanfi.merge(
        curve_reference,
        on=["bec_zone", "curve_group", "age_bin_20"],
        how="inner",
        suffixes=("", "_curve"),
    )
    for curve_basis in ("raw", "transformed"):
        part = curve_merged.copy()
        part["comparison"] = f"curve_{curve_basis}_bec_group_age"
        part["species_group"] = part["curve_group"]
        part["reference_value"] = part[f"curve_{curve_basis}_median"]
        part["scanfi_value"] = part["median_annual"]
        part["diff"] = part["scanfi_value"] - part["reference_value"]
        part["n_reference"] = part["n_curve_points"]
        cells.append(part)

    combined = pd.concat(cells, ignore_index=True, sort=False)
    keep = [
        "comparison",
        "volume_basis",
        "series",
        "interval",
        "bec_zone",
        "species_group",
        "age_bin_20",
        "age_mid_20",
        "age_bin_label",
        "n",
        "n_group",
        "n_reference",
        "scanfi_value",
        "reference_value",
        "diff",
        "median_annual",
        "q25_annual",
        "q75_annual",
        "psp_median",
        "psp_q25",
        "psp_q75",
        "curve_raw_median",
        "curve_transformed_median",
    ]
    combined = combined[[column for column in keep if column in combined.columns]]

    metric_rows: list[dict[str, Any]] = []
    for comparison in sorted(combined["comparison"].unique()):
        for series_name in series:
            metric_rows.append(
                _metric_block(
                    combined,
                    comparison=comparison,
                    series=series_name,
                    group_key="overall",
                )
            )
            metric_rows.extend(
                _metrics_by_group(
                    combined,
                    comparison=comparison,
                    series=series_name,
                    group_column="bec_zone",
                    group_key="bec_zone",
                )
            )
    metrics = pd.DataFrame(metric_rows)
    metrics = metrics.sort_values(
        ["interval", "comparison", "series", "group_key", "group"], kind="stable"
    ).reset_index(drop=True)

    verdict = _curve_verdict(
        combined,
        metrics,
        comparison_suffix="_bec_group_age",
        group_keys=("bec_zone", "species_group", "age_bin_20"),
    )
    verdict["aggregation"] = "bec_zone"
    verdict["excluded_unknown_rows"] = excluded_unknown_rows
    return ComparisonResult(cells=combined, metrics=metrics, verdict=verdict)


def _curve_verdict(
    cells: pd.DataFrame,
    metrics: pd.DataFrame,
    *,
    comparison_suffix: str = "_tile_group_age",
    group_keys: Sequence[str] = ("tile_id", "species_group", "age_bin_20"),
) -> dict[str, Any]:
    """Summarise whether raw or transformed derivatives track SCANFI better."""
    series_name = "undisturbed_positive"
    comparison_prefix = "curve_"
    overall_metrics = metrics[
        (metrics["series"] == series_name)
        & (metrics["group_key"] == "overall")
        & (metrics["comparison"].str.endswith(comparison_suffix))
    ].set_index("comparison")
    result: dict[str, Any] = {
        "series": series_name,
        "basis": "total",
        "comparison_suffix": comparison_suffix,
    }
    for curve_basis in ("raw", "transformed"):
        key = f"{comparison_prefix}{curve_basis}{comparison_suffix}"
        if key in overall_metrics.index:
            row = overall_metrics.loc[key]
            result[curve_basis] = {
                "n_cells": int(row["n_cells"]),
                "spearman": float(row["spearman"]),
                "pearson": float(row["pearson"]),
                "median_abs_diff": float(row["median_abs_diff"]),
                "rmse": float(row["rmse"]),
                "median_diff": float(row["median_diff"]),
            }

    raw_key = f"{comparison_prefix}raw{comparison_suffix}"
    transformed_key = f"{comparison_prefix}transformed{comparison_suffix}"
    if (
        raw_key in cells["comparison"].unique()
        and transformed_key in cells["comparison"].unique()
    ):
        keys = [*group_keys, "series"]
        raw = cells[cells["comparison"] == raw_key][keys + ["diff"]].rename(
            columns={"diff": "diff_raw"}
        )
        transformed = cells[cells["comparison"] == transformed_key][
            keys + ["diff"]
        ].rename(columns={"diff": "diff_transformed"})
        paired = raw.merge(transformed, on=keys, how="inner")
        paired = paired[paired["series"] == series_name]
        paired = paired.dropna(subset=["diff_raw", "diff_transformed"])
        if not paired.empty:
            raw_closer = paired["diff_raw"].abs() < paired["diff_transformed"].abs()
            result["paired_cells"] = len(paired)
            result["raw_closer_share"] = float(raw_closer.mean())
            result["median_abs_diff_raw"] = float(paired["diff_raw"].abs().median())
            result["median_abs_diff_transformed"] = float(
                paired["diff_transformed"].abs().median()
            )

    raw = result.get("raw", {})
    transformed = result.get("transformed", {})
    if raw and transformed:
        raw_spearman = raw.get("spearman", math.nan)
        transformed_spearman = transformed.get("spearman", math.nan)
        raw_mad = raw.get("median_abs_diff", math.nan)
        transformed_mad = transformed.get("median_abs_diff", math.nan)
        best_spearman = max(raw_spearman, transformed_spearman)
        best_mad = min(raw_mad, transformed_mad)
        result["best_spearman"] = float(best_spearman)
        result["best_median_abs_diff"] = float(best_mad)
        if raw_mad < transformed_mad:
            result["less_inconsistent"] = "raw"
        elif transformed_mad < raw_mad:
            result["less_inconsistent"] = "transformed"
        elif raw_spearman >= transformed_spearman:
            result["less_inconsistent"] = "raw"
        else:
            result["less_inconsistent"] = "transformed"

        raw_score = (
            raw_spearman > transformed_spearman,
            raw_mad < transformed_mad,
            raw.get("rmse", math.inf) < transformed.get("rmse", math.inf),
        )
        transformed_score = (
            transformed_spearman > raw_spearman,
            transformed_mad < raw_mad,
            transformed.get("rmse", math.inf) < raw.get("rmse", math.inf),
        )
        raw_wins = sum(raw_score)
        transformed_wins = sum(transformed_score)
        result["raw_wins"] = int(raw_wins)
        result["transformed_wins"] = int(transformed_wins)

        # A correlation/bias gate keeps a "least bad" curve from being
        # reported as support.  0.30 rank correlation and 3 m3/ha/yr median
        # absolute bias are deliberately lenient; failing both means neither
        # curve reproduces the undisturbed increment profile.
        if best_spearman < 0.30 or best_mad > 3.0:
            result["preferred"] = "neither"
            result["quality_gate"] = "failed"
        elif raw_wins > transformed_wins:
            result["preferred"] = "raw"
            result["quality_gate"] = "passed"
        elif transformed_wins > raw_wins:
            result["preferred"] = "transformed"
            result["quality_gate"] = "passed"
        else:
            result["preferred"] = "neither"
            result["quality_gate"] = "tie"
    else:
        result["preferred"] = "neither"
        result["quality_gate"] = "missing"
    return result
