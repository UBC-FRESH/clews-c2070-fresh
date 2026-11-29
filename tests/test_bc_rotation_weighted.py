"""Tests for rotation-weighted local BC yield curves."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import bc_rotation_weighted as rotation


def test_parse_stratum_keeps_subzone_and_species() -> None:
    prefix, zone, tokens = rotation.parse_stratum("ESSFwc_BL+SE")
    assert prefix == "ESSFwc"
    assert zone == "ESSF"
    assert tokens == ["BL", "SE"]


def test_gaussian_age_weights_peak_and_floor() -> None:
    ages = np.array([10.0, 50.0, 100.0, 140.0])
    weights = rotation.gaussian_age_weights(ages, center=100.0, sigma=25.0, floor=0.25)
    assert weights[2] == pytest.approx(1.0)
    assert weights[0] == pytest.approx(0.25)
    assert weights[3] > 0.25


def test_select_vdyp_prior_hierarchy() -> None:
    catalog = pd.DataFrame(
        [
            {"tsa": "1", "au_id": 1, "bec_zone": "CWH", "leading_species": "FD", "stratum_code": "CWH_FD", "si_level": "M", "v100": 700.0},
            {"tsa": "1", "au_id": 2, "bec_zone": "CWH", "leading_species": "HW", "stratum_code": "CWH_HW", "si_level": "M", "v100": 800.0},
            {"tsa": "2", "au_id": 3, "bec_zone": "CWH", "leading_species": "FD", "stratum_code": "CWH_FD", "si_level": "M", "v100": 750.0},
        ]
    )
    curves = {
        ("1", 1): np.linspace(0, 1000, 250),
        ("1", 2): np.linspace(0, 1100, 250),
        ("2", 3): np.linspace(0, 1050, 250),
    }
    exact = rotation.select_vdyp_prior(catalog, curves, "1", "CWH", "FD", "conifer_mixed", "species")
    assert exact["vdyp_match_level"] == "tsa_bec_species"
    assert exact["vdyp_prior_fallback"] is False

    group = rotation.select_vdyp_prior(catalog, curves, "1", "CWH", "PL", "conifer_mixed", "species")
    assert group["vdyp_match_level"] == "tsa_bec_group"
    assert group["vdyp_prior_fallback"] is True

    missing_tsa = rotation.select_vdyp_prior(catalog, curves, "99", "CWH", "FD", "conifer_mixed", "species")
    assert missing_tsa["vdyp_match_level"] == "province_bec_species"
    assert missing_tsa["vdyp_prior_fallback"] is True


def test_weighted_five_param_recovers_smooth_curve() -> None:
    ages = np.array([15, 25, 35, 45, 55, 65, 75, 85, 95, 105, 115, 125], dtype=float)
    truth = rotation.five_param(ages, 800.0, 0.035, 1.6, 1e-4)
    weights = np.linspace(1, 10, len(ages))
    params, r2, status = rotation.fit_five_param(ages, truth, weights)
    assert status == "ok"
    assert params is not None
    assert r2 > 0.98
    curve = rotation.curve_from_params(params)
    assert curve[99] > 0
    assert np.all(np.isfinite(curve))


def test_bias_against_bins_is_zero_when_curve_hits_medians() -> None:
    bins = pd.DataFrame({"age": [15.0, 25.0, 35.0], "median": [10.0, 50.0, 100.0], "n": [5, 5, 5]})
    curve = np.interp(rotation.AGES, bins["age"], bins["median"])
    stats = rotation.bias_against_bins(curve, bins)
    assert stats["n"] == 3
    assert stats["median_abs_log"] == pytest.approx(0.0, abs=1e-12)


def test_rotation_fit_recenters_once() -> None:
    rng = np.random.default_rng(7)
    ages = np.arange(15, 160, 10, dtype=float)
    volume = rotation.five_param(ages, 700.0, 0.04, 1.7, 1e-4)
    bins = pd.DataFrame({"age": ages, "median": volume, "n": np.full(len(ages), 10)})
    points = pd.DataFrame(
        {
            "age": np.repeat(ages, 3),
            "volume_wsV": np.repeat(volume, 3) * np.exp(rng.normal(0, 0.05, len(ages) * 3)),
        }
    )
    fit = rotation.fit_rotation_curve(bins, points, vdyp_cmai_age=80.0)
    assert fit["fit_status"] == "ok"
    assert len(fit["iterations"]) == 2
    assert fit["iterations"][0]["center"] == 80.0
    assert math.isfinite(fit["iterations"][1]["center"])
    assert fit["weighted_curve"] is not None
    assert rotation.heldout_older_half(bins, points, 80.0) >= 0


def _class_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "psp_tile_n": 100,
        "local_n_all_bec": 50,
        "local_n_bec": 50,
        "psp_group_n": 60,
        "species_match_kind": "species",
        "donor_gate_pass": False,
        "current_payload_available": True,
        "v2_raw_ratio_v100": 1.2,
        "fit_status": "ok",
        "weighted_r2": 0.9,
        "weighted_bins_median_abs_log": 0.10,
        "heldout_older_half_median_abs_log": 0.20,
        "weighted_cmai": 4.0,
        "weighted_cmai_age": 70.0,
        "level_log_ratio": 0.05,
        "level_check_available": True,
        "display_kind": "exact",
    }
    row.update(overrides)
    return row


def test_local_curve_is_not_rejected_by_v2_raw_ratio() -> None:
    row = _class_row(v2_raw_ratio_v100=3.85)
    status, reason = rotation.classify_local_curve(row, pd.DataFrame({"age": [15, 25]}), {})
    assert status == "operational_local_median_exact"
    assert reason == "exact_binned_median"


def test_group_curve_gets_group_label() -> None:
    row = _class_row(display_kind="group")
    status, _ = rotation.classify_local_curve(row, pd.DataFrame({"age": [15, 25]}), {})
    assert status == "operational_local_median_group"


def test_no_species_cloud_and_no_tile_are_not_certified() -> None:
    group_only = _class_row(local_n_all_bec=0, local_n_bec=0, psp_tile_n=100, psp_group_n=40)
    status, reason = rotation.classify_local_curve(group_only, pd.DataFrame(), {})
    assert (status, reason) == ("review", "no_species_cloud")

    no_tile = _class_row(psp_tile_n=0, local_n_all_bec=0)
    status, reason = rotation.classify_local_curve(no_tile, pd.DataFrame(), {})
    assert (status, reason) == ("broken_no_model", "no_tile_psp")


def test_donor_requires_gate_and_ratio() -> None:
    donor = _class_row(local_n_bec=5, local_n_all_bec=5, donor_gate_pass=True, v2_raw_ratio_v100=1.2)
    status, reason = rotation.classify_local_curve(donor, pd.DataFrame({"age": [15]}), {})
    assert (status, reason) == ("operational_donor", "donor_gate")

    bad_ratio = _class_row(local_n_bec=5, local_n_all_bec=5, donor_gate_pass=True, v2_raw_ratio_v100=2.6)
    status, reason = rotation.classify_local_curve(bad_ratio, pd.DataFrame({"age": [15]}), {})
    assert (status, reason) == ("review", "donor_ratio")

    no_gate = _class_row(local_n_bec=5, local_n_all_bec=5, donor_gate_pass=False)
    status, reason = rotation.classify_local_curve(no_gate, pd.DataFrame({"age": [15]}), {})
    assert (status, reason) == ("review", "donor_gate")


@pytest.mark.skipif(
    not (rotation.REPO_ROOT / "ui" / "public" / "data" / "yield_curves" / "psp_bc.json").exists()
    or not (rotation.REPO_ROOT / "tmp" / "v2_local_calibration" / "local_calibration_curves.csv").exists(),
    reason="BC rotation inputs are not present",
)
def test_integration_rotation_casebook_has_485_curves() -> None:
    inputs = rotation.casebook.load_inputs()
    frame, curves, summary = rotation.build_local_rotation_casebook(inputs)
    assert len(frame) == 485
    assert frame["curve_uid"].nunique() == 485
    assert sum(summary["after"][key] for key in ("operational", "review", "broken_no_model")) == 485
    assert summary["after"]["operational"] >= 11
    assert summary["prior_casebook"].get("fixable", 0) == 62
    assert set(frame["after_status"]).issubset(
        {"operational_local_median_exact", "operational_local_median_group", "operational_donor", "review", "broken_no_model"}
    )
    assert not ((frame["species_match_kind"] != "species") & (frame["after_status"] == "operational_local_median_exact")).any()
    assert not curves.empty
