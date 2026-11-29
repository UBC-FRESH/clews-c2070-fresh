"""Tests for the BC yield-curve casebook analysis.

The pure tests pin the pre-registered gates and the level-correction helpers.
The integration test is skipped when the BC/PSP analysis inputs are absent.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import bc_casebook as casebook


def test_bec_zone_parses_subzone_and_keeps_non_bc_labels() -> None:
    assert casebook.bec_zone("CWHvm1.0") == "CWH"
    assert casebook.bec_zone("BWBSmk") == "BWBS"
    assert casebook.bec_zone("IDFdk3.0") == "IDF"
    assert casebook.bec_zone("BG") == "BG"
    assert casebook.bec_zone("Pessière à mousses") == "Pessière à mousses"


def test_age_bin_uses_ten_year_floor() -> None:
    assert casebook.age_bin(1) == 0
    assert casebook.age_bin(10) == 10
    assert casebook.age_bin(19.9) == 10
    assert casebook.age_bin(100) == 100


def test_value_at_age_is_one_based_and_safe() -> None:
    values = [10.0, 20.0, 30.0]
    assert casebook.value_at_age(values, 1) == 10.0
    assert casebook.value_at_age(values, 3) == 30.0
    assert math.isnan(casebook.value_at_age(values, 0))
    assert math.isnan(casebook.value_at_age(values, 4))
    assert math.isnan(casebook.value_at_age(None, 2))


def test_bias_stats_median_log_and_within_20() -> None:
    observed = [100.0, 100.0, 100.0]
    predicted = [100.0, 110.0, 90.0]
    result = casebook.bias_stats(predicted, observed, [50, 60, 70])
    assert result["n"] == 3
    assert result["bias_log"] == pytest.approx(0.0, abs=1e-12)
    assert result["bias_abs_log"] == pytest.approx(math.log(1.1), abs=1e-12)
    assert result["within_20_share"] == pytest.approx(1.0)


def test_bias_stats_rejects_nonpositive_pairs() -> None:
    result = casebook.bias_stats([0.0, 10.0], [100.0, 0.0], [50, 60])
    assert result["n"] == 0
    assert math.isnan(result["bias_log"])


def test_cmai_ignores_juvenile_ages_and_peak_is_annual_max() -> None:
    values = [100.0, 100.0] + [10.0] * 97 + [500.0] + [1.0] * 100
    cmai, cmai_age = casebook.cmaI_from_curve(values)
    peak, peak_age = casebook.peak_from_curve(values)
    assert cmai == pytest.approx(5.0)
    assert cmai_age == 100
    assert peak == 500.0
    assert peak_age == 100


def test_cmai_plausibility_band() -> None:
    assert casebook.cmaI_plausible(4.0, 60)
    assert not casebook.cmaI_plausible(0.1, 60)
    assert not casebook.cmaI_plausible(40.0, 60)
    assert not casebook.cmaI_plausible(4.0, 5)


def test_select_vsane_anchor_prefers_exact_then_mapped_group() -> None:
    anchors = [
        {
            "anchor_id": "BC|zone_species|CWH|FD|total",
            "bec": "CWH",
            "domain": "CWH",
            "group": "FD",
            "level": "zone_species",
            "portal": {"matched_tiles": []},
            "v100": 700.0,
            "peak": 900.0,
            "cmai": 7.0,
            "cmai_age": 90.0,
            "quality": "ok",
            "thin": False,
            "flags": "",
            "n_obs": 500,
            "n_bins": 12,
        },
        {
            "anchor_id": "BC|zone_group|CWH|conifer_mixed|total",
            "bec": "CWH",
            "domain": "CWH",
            "group": "conifer_mixed",
            "level": "zone_group",
            "portal": {"matched_tiles": ["F3"]},
            "v100": 900.0,
            "peak": 1000.0,
            "cmai": 9.0,
            "cmai_age": 80.0,
            "quality": "monotone",
            "thin": False,
            "flags": "",
            "n_obs": 1000,
            "n_bins": 15,
        },
        {
            "anchor_id": "BC|zone_group|CWH|deciduous|total",
            "bec": "CWH",
            "domain": "CWH",
            "group": "deciduous",
            "level": "zone_group",
            "portal": {"matched_tiles": ["F3"]},
            "v100": 500.0,
            "peak": 600.0,
            "cmai": 6.0,
            "cmai_age": 70.0,
            "quality": "ok",
            "thin": False,
            "flags": "",
            "n_obs": 300,
            "n_bins": 9,
        },
    ]

    exact = casebook.select_vsane_anchor(anchors, "CWH", "conifer_mixed", "FD", "species", "F3")
    assert exact["anchor_id"].endswith("FD|total")
    assert exact["match"] == "exact_species"
    assert exact["exact"] is True

    group = casebook.select_vsane_anchor(anchors, "CWH", "conifer_mixed", "PL", "species", "F3")
    assert group["anchor_id"].endswith("conifer_mixed|total")
    assert group["match"] == "group"
    assert group["mapped"] is True

    deciduous = casebook.select_vsane_anchor(anchors, "CWH", "deciduous", "deciduous", "group", "F3")
    assert deciduous["anchor_id"].endswith("deciduous|total")

    missing = casebook.select_vsane_anchor(anchors, "SBS", "pine", "PL", "species", "F3")
    assert missing["match"] == "none"
    assert math.isnan(missing["v100"])


def _base_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "curve_uid": 1,
        "tile_id": "F3",
        "species": "PINU.CON",
        "species_group": "pine",
        "species_key": "PL",
        "species_match_kind": "species",
        "bec_curve": "CWH",
        "bec_zone": "CWH",
        "domain": "coastal",
        "psp_tile_n": 100,
        "psp_exact_n": 50,
        "psp_group_n": 60,
        "psp_match_n": 50,
        "psp_match_bins": 8,
        "psp_match_bec_share": 0.9,
        "psp_bias_log": 0.1,
        "v2_payload_present": True,
        "v2_disposition": "operational",
        "v2_calibration": "local_species_fit",
        "v2_status_label": "local",
        "v2_anchor_id": "local|BC|F3|pine|CWH",
        "v2_flags": [],
        "v2_raw_ratio_v100": 1.1,
        "v2_v100": 250.0,
        "v2_cmai": 4.0,
        "v2_cmai_age": 60.0,
        "raw_v100": 225.0,
        "cloud_assessed": False,
        "cloud_species_match": "not_assessed",
        "cloud_group_mismatch": False,
        "cloud_tile_fit": "not_assessed",
        "vsane_quality": "ok",
        "vsane_thin": False,
    }
    row.update(overrides)
    return row


def _classify(rows: list[dict[str, object]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    return casebook.classify_casebook(frame, {"PL", "FD", "LW", "SW"})


def test_classify_works_well_requires_all_gates() -> None:
    result = _classify([_base_row()])
    assert result.loc[0, "tier"] == "works_well"
    assert result.loc[0, "cause"] == "within_tolerance"


def test_classify_no_species_is_broken_and_does_not_use_group() -> None:
    result = _classify(
        [
            _base_row(
                psp_exact_n=0,
                psp_match_n=0,
                psp_group_n=60,
                psp_bias_log=math.nan,
                v2_payload_present=False,
            )
        ]
    )
    assert result.loc[0, "tier"] == "broken"
    assert result.loc[0, "cause"] == "no_exact_species"


def test_classify_bec_mixing_and_level_extreme_are_broken() -> None:
    bec = _classify([_base_row(psp_match_bec_share=0.3)])
    assert bec.loc[0, "cause"] == "bec_mixing"

    level = _classify([_base_row(v2_raw_ratio_v100=2.6)])
    assert level.loc[0, "cause"] == "v2_level_extreme"


def test_classify_generic_group_is_fixable_not_works() -> None:
    result = _classify(
        [
            _base_row(
                species="BROADLEAF",
                species_key="deciduous",
                species_group="deciduous",
                species_match_kind="group",
                psp_exact_n=0,
                psp_match_n=50,
                psp_bias_log=0.2,
            )
        ]
    )
    assert result.loc[0, "tier"] == "fixable"
    assert result.loc[0, "cause"] == "group_pooling"


def test_classify_thin_exact_is_fixable_but_under_10_is_not() -> None:
    fixable = _classify(
        [
            _base_row(
                psp_exact_n=12,
                psp_match_n=12,
                v2_disposition="no_model",
                v2_payload_present=False,
                psp_bias_log=math.nan,
            )
        ]
    )
    assert fixable.loc[0, "tier"] == "fixable"

    broken = _classify(
        [
            _base_row(
                psp_exact_n=5,
                psp_match_n=5,
                v2_disposition="no_model",
                v2_payload_present=False,
                psp_bias_log=math.nan,
            )
        ]
    )
    assert broken.loc[0, "tier"] == "broken"
    assert broken.loc[0, "cause"] == "insufficient_sample"


def test_level_correction_preserves_shape_and_sets_median_level() -> None:
    shape = [float(age) for age in range(1, 201)]
    points = pd.DataFrame(
        {
            "age": [50, 60, 70, 80, 90, 100, 110, 120],
            "volume_wsV": [100.0, 120.0, 140.0, 160.0, 180.0, 200.0, 220.0, 240.0],
        }
    )
    row = {
        "curve_uid": 1,
        "tile_id": "F3",
        "species_match_kind": "species",
        "species_key": "PL",
        "species_group": "pine",
        "vsane_anchor_id": "",
        "vsane_match": "none",
        "raw_v100": 100.0,
    }
    inputs = type(
        "Inputs",
        (),
        {
            "sane_anchors": [],
            "psp": points.assign(tile_id="F3", species="PL", group="pine"),
        },
    )()
    corrected, source = casebook._level_corrected_curve(row, inputs, shape)
    assert source == "v2"
    assert corrected is not None
    # The observed level is twice the unit-slope shape, so the corrected V100
    # is 200 and the median observed/corrected ratio is 1.
    assert corrected[99] == pytest.approx(200.0, abs=1e-9)
    ratios = [
        observed / corrected[int(age) - 1]
        for age, observed in zip(points["age"], points["volume_wsV"])
    ]
    assert np.median(ratios) == pytest.approx(1.0, abs=1e-9)


@pytest.mark.skipif(
    not (casebook.UI_DATA / "province" / "BC.json").exists()
    or not (casebook.REPO_ROOT / "tmp" / "v2_local_calibration" / "local_calibration_curves.csv").exists(),
    reason="BC casebook inputs are not present in this checkout",
)
def test_integration_casebook_has_485_curves_and_sum_tiers() -> None:
    inputs = casebook.load_inputs()
    frame = casebook.build_casebook(inputs)
    frame = casebook.classify_casebook(frame, set(inputs.psp["species"].dropna().astype(str)))
    frame = casebook.apply_fixes(frame, inputs)

    assert len(frame) == 485
    assert frame["curve_uid"].nunique() == 485
    assert set(frame["tier"]) <= {"works_well", "fixable", "broken"}
    assert set(frame["after_tier"]) <= {"operational_works", "operational_fixed", "fixable", "broken"}
    assert not ((frame["species_match_kind"] != "species") & (frame["fix_approved"] == True)).any()
    assert frame["after_tier"].value_counts().sum() == 485
