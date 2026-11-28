"""Tests for the SCANFI 2005/2015/2025 volume-increment module."""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from workflows.national.biomass.nfi_v2b import v2b
from workflows.national.biomass.scanfi_inversion import EcozoneLookup
from workflows.national.biomass.scanfi_time_series import (
    FULL_SAMPLE_POINTS,
    FULL_SAMPLE_YEAR_ROWS,
    CurveLibrary,
    TimeSeriesError,
    aggregate_increments,
    compute_volume_increments,
    curve_derivative,
    invert_series,
    join_species_composition,
    load_time_series_points,
    require_full_sample,
    select_curve_uid,
    species_top_to_curve_group,
)

LOOKUP = EcozoneLookup(
    by_name={"Montane Cordillera": 14, "Pacific Maritime": 13},
    source="test",
)


def _biomass(volume: float, species: str, ecozone: int) -> float:
    return float(v2b(volume, species, "BC", ecozone)["b_total"])


def _points_frame() -> pd.DataFrame:
    rows = []
    specs = (
        # point_id, tile, row, col, species, ecozone, ages, merchantable volumes
        (
            1,
            "E5",
            10,
            20,
            "douglasFir",
            "Montane Cordillera",
            (100, 110, 120),
            (200.0, 250.0, 300.0),
        ),
        (
            2,
            "E5",
            11,
            21,
            "broadleaf",
            "Pacific Maritime",
            (80, 90, 70),
            (150.0, 180.0, 100.0),
        ),
    )
    for point_id, tile, row, col, species, ecozone, ages, volumes in specs:
        code = "PSEU.MEN" if species == "douglasFir" else "GENH.SPP"
        ecozone_code = LOOKUP.by_name[ecozone]
        for year, age, volume in zip((2005, 2015, 2025), ages, volumes):
            rows.append(
                {
                    "point_id": point_id,
                    "tile_id": tile,
                    "year": year,
                    "age": float(age),
                    "biomass": _biomass(volume, code, ecozone_code),
                    "landcover": 6.0,
                    "landcover_year": 2025,
                    "species_top": species,
                    "species_group": "Douglas-fir"
                    if species == "douglasFir"
                    else "Broadleaf",
                    "ecozone": ecozone,
                    "row": row,
                    "col": col,
                }
            )
    return pd.DataFrame(rows)


def _sample_frame() -> pd.DataFrame:
    composition = {
        "balsamFir": 0.0,
        "blackSpruce": 0.0,
        "broadleaf": 0.0,
        "douglasFir": 60.0,
        "jackPine": 0.0,
        "lodgepolePine": 40.0,
        "otherConiferous": 0.0,
        "ponderosaPine": 0.0,
        "tamarack": 0.0,
        "whiteRedPine": 0.0,
    }
    return pd.DataFrame(
        {
            "row": [10],
            "col": [20],
            "species_top": ["douglasFir"],
            "species_pct": [json.dumps(composition)],
        }
    )


def _joined(flags: bool = False) -> pd.DataFrame:
    points = _points_frame()
    joined = join_species_composition(points, _sample_frame())
    return invert_series(joined, LOOKUP, caps=True)


def test_load_points_round_trip_and_rejects_missing_column(tmp_path) -> None:
    path = tmp_path / "points.csv"
    _points_frame().to_csv(path, index=False)
    loaded = load_time_series_points(path)
    assert len(loaded) == 6
    assert loaded["point_id"].nunique() == 2
    assert list(loaded["year"]) == [2005, 2015, 2025, 2005, 2015, 2025]

    broken = _points_frame().drop(columns="ecozone")
    broken_path = tmp_path / "broken.csv"
    broken.to_csv(broken_path, index=False)
    with pytest.raises(TimeSeriesError, match="missing columns"):
        load_time_series_points(broken_path)


def test_composition_join_uses_2025_share_and_falls_back() -> None:
    joined = join_species_composition(_points_frame(), _sample_frame())
    point_one = joined[joined["point_id"] == 1].iloc[0]
    point_two = joined[joined["point_id"] == 2].iloc[0]
    assert point_one["species_pct_matched"]
    assert point_one["species_share"] == pytest.approx(60.0)
    assert not point_one["mixed"]
    assert point_one["composition_source"] == "2025_sample_held_constant"

    assert not point_two["species_pct_matched"]
    assert point_two["species_share"] == pytest.approx(100.0)
    assert json.loads(point_two["species_pct"]) == {"broadleaf": 100.0}
    assert point_two["composition_source"] == "species_top_fallback"


def test_inversion_round_trip_and_total_merchantable_separation() -> None:
    inverted = _joined()
    assert len(inverted) == 6
    assert inverted["converged"].all()
    assert (inverted["vol_total"] >= inverted["vol_merch"]).all()
    assert (inverted["vol_merch"] >= 0).all()
    assert inverted["roundtrip_agb_error"].max() < 1e-6
    point_one = inverted[inverted["point_id"] == 1].sort_values("year")
    assert point_one["vol_merch"].to_numpy() == pytest.approx(
        [200.0, 250.0, 300.0], rel=1e-6
    )
    # The total-volume column must be larger and must not be a copy.
    assert not np.allclose(
        point_one["vol_total"].to_numpy(), point_one["vol_merch"].to_numpy()
    )


def test_unknown_ecozone_is_flagged_not_dropped() -> None:
    points = _points_frame()
    points.loc[points["point_id"] == 2, "ecozone"] = "unknown"
    joined = join_species_composition(points, _sample_frame())
    inverted = invert_series(joined, LOOKUP, caps=True)
    assert len(inverted) == 6
    unknown = inverted[inverted["point_id"] == 2]
    assert (~unknown["converged"]).all()
    assert unknown["inversion_error"].str.contains("unknown ecozone").all()
    assert math.isnan(unknown["vol_total"].iloc[0])


def test_increment_flags_age_reset_and_negative() -> None:
    increments = compute_volume_increments(_joined())
    point_two = increments.set_index("point_id").loc[2]
    assert point_two["age_reset_0515"] == False
    assert point_two["age_reset_1525"] == True
    assert point_two["age_reset_strong_1525"] == True
    assert point_two["disturbance_1525"] == True
    assert math.isnan(point_two["annual_total_1525"])
    assert point_two["negative_total_0515"] == False
    assert point_two["negative_total_1525"] == True

    point_one = increments.set_index("point_id").loc[1]
    assert point_one["dvol_merch_0515"] > 0
    assert point_one["dvol_total_0515"] > 0
    assert point_one["annual_total_0515"] != pytest.approx(
        point_one["annual_merch_0515"]
    )


def test_increment_flags_are_checked_against_supplied_table() -> None:
    inverted = _joined()
    increments = compute_volume_increments(inverted)
    supplied = increments[
        [
            "point_id",
            "age_reset_0515",
            "age_reset_strong_0515",
            "age_static_0515",
            "biomass_drop_0515",
            "disturbance_0515",
            "age_reset_1525",
            "age_reset_strong_1525",
            "age_static_1525",
            "biomass_drop_1525",
            "disturbance_1525",
        ]
    ].copy()
    supplied.loc[supplied["point_id"] == 1, "disturbance_0515"] = True
    with pytest.raises(TimeSeriesError, match="disagree"):
        compute_volume_increments(inverted, flags=supplied)


def test_aggregate_counts_and_medians() -> None:
    increments = compute_volume_increments(_joined())
    aggregated = aggregate_increments(
        increments,
        interval="2005-2015",
        basis="total",
        group_keys=("species_group", "age_bin_20"),
        series=("all", "positive"),
    )
    assert set(aggregated["series"]) == {"all", "positive"}
    for group, part in increments.groupby("species_group"):
        all_row = aggregated[
            (aggregated["species_group"] == group) & (aggregated["series"] == "all")
        ].iloc[0]
        expected = part["annual_total_0515"].dropna()
        assert all_row["n"] == len(expected)
        assert all_row["median_annual"] == pytest.approx(expected.median())

    # The age-reset / non-converged point has no 2015-2025 rate.
    later = aggregate_increments(
        increments,
        interval="2015-2025",
        basis="total",
        group_keys=("species_group", "age_bin_20"),
        series=("all",),
    )
    assert int(later["n"].sum()) == 1
    assert "Broadleaf" not in set(later["species_group"])


def test_merchantable_aggregation_is_separate() -> None:
    increments = compute_volume_increments(_joined())
    total = aggregate_increments(
        increments,
        interval="2005-2015",
        basis="total",
        group_keys=("species_group", "age_bin_20"),
        series=("all",),
    )
    merch = aggregate_increments(
        increments,
        interval="2005-2015",
        basis="merchantable",
        group_keys=("species_group", "age_bin_20"),
        series=("all",),
    )
    merged = total.merge(
        merch,
        on=["species_group", "age_bin_20"],
        suffixes=("_total", "_merch"),
    )
    # Total and merchantable increments are different quantities.  Their
    # ordering is not fixed because the merchantable proportion changes with
    # volume, so the test is separation, not a monotone inequality.
    assert not np.allclose(merged["median_annual_total"], merged["median_annual_merch"])


def test_full_sample_guard() -> None:
    require_full_sample(FULL_SAMPLE_POINTS, FULL_SAMPLE_YEAR_ROWS)
    with pytest.raises(TimeSeriesError, match="full-sample guard"):
        require_full_sample(FULL_SAMPLE_POINTS, FULL_SAMPLE_YEAR_ROWS - 1)
    with pytest.raises(TimeSeriesError, match="full-sample guard"):
        require_full_sample(FULL_SAMPLE_POINTS - 1, FULL_SAMPLE_YEAR_ROWS)


def _curve_library() -> CurveLibrary:
    ages = np.arange(1, 201, dtype=float)
    metadata = pd.DataFrame(
        [
            {
                "tile_id": "E5",
                "species_group": "fir",
                "curve_uid": 7,
                "model_id": "rsyc_volume_national_tile_pseu_men_e5",
                "province": "BC",
                "species": "PSEU.MEN",
            },
            {
                "tile_id": "K7",
                "species_group": "fir",
                "curve_uid": 9,
                "model_id": "rsyc_volume_national_tile_coniferous_k7",
                "province": "BC",
                "species": "ABIE.BAL",
            },
        ]
    )
    arrays = {}
    for uid, slope in ((7, 10.0), (9, 20.0)):
        arrays[uid] = {
            "raw": tuple((age, slope * age) for age in ages),
            "transformed": tuple((age, 0.5 * slope * age) for age in ages),
        }
    return CurveLibrary(metadata=metadata, arrays=arrays)


def test_curve_match_and_derivative() -> None:
    library = _curve_library()
    assert species_top_to_curve_group("douglasFir") == "fir"
    assert select_curve_uid(library, "E5", "douglasFir") == 7
    # K7 has no generic conifer_mixed group; the generic coniferous curve wins.
    assert select_curve_uid(library, "K7", "otherConiferous") == 9
    assert curve_derivative(library, 7, 50.0, basis="raw") == pytest.approx(10.0)
    assert curve_derivative(library, 7, 50.0, basis="transformed") == pytest.approx(5.0)
    assert math.isnan(curve_derivative(library, 7, 250.0))
