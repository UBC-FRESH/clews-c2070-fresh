"""Tests for the VDYP-shape-prior local BC curves."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import bc_rotation_weighted as rotation
from scripts.analysis import bc_vdyp_prior as vdyp


def _prior() -> dict[str, object]:
    volume = rotation.five_param(vdyp.PRIOR_AGES, 900.0, 0.035, 1.6, 8.0e-5)
    return {"vdyp_volume": volume, "vdyp_v100": float(volume[99])}


def _row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "vdyp_prior_available": True,
        "display_kind": "exact",
        "local_n_bec": 50,
        "psp_group_bec_n": 0,
        "eligible_bins": 5,
        "vdyp_prior_heldout_median_abs_log": 0.20,
        "vdyp_prior_level": 400.0,
        "psp_local_v100": 380.0,
        "vdyp_prior_level_log_ratio": math.log(400.0 / 380.0),
    }
    row.update(overrides)
    return row


def test_config_is_fixed_and_total_volume_only() -> None:
    config = vdyp.load_config()
    assert config.volume_basis == "total_wsV"
    assert config.prior_level_n0 == 20.0
    assert config.min_local_bin_n == 5
    assert config.heldout_max_abs_log == 0.35
    assert config.level_max_abs_log == 0.35


def test_vdyp_shape_normalizes_at_v100() -> None:
    shape = vdyp.vdyp_shape(_prior())
    assert shape[99] == pytest.approx(1.0)
    assert np.all(shape > 0)
    assert np.all(np.isfinite(shape))


def test_local_level_recovers_scale() -> None:
    prior = _prior()
    shape = vdyp.vdyp_shape(prior)
    ages = np.array([15.0, 25.0, 35.0, 45.0, 55.0])
    bins = pd.DataFrame(
        {
            "age": ages,
            "median": np.interp(ages, vdyp.AGES, shape) * 320.0,
            "n": [5, 10, 20, 40, 80],
        }
    )
    level = vdyp.local_level(bins, shape, vdyp.AGES, vdyp.load_config())
    assert level == pytest.approx(320.0)


def test_blended_anchor_uses_bin_n() -> None:
    config = vdyp.load_config()
    # n=20 gives lambda=0.5; n=5 gives lambda=0.8.
    assert vdyp._blended_anchor(200.0, 20.0, 1.0, 100.0, config) == pytest.approx(150.0)
    assert vdyp._blended_anchor(200.0, 5.0, 1.0, 100.0, config) == pytest.approx(120.0)
    # A thin bin is a pure prior anchor.
    assert vdyp._blended_anchor(200.0, 4.0, 1.0, 100.0, config) == pytest.approx(100.0)


def test_thin_bins_are_pure_vdyp_prior() -> None:
    prior = _prior()
    bins = pd.DataFrame({"age": [15.0, 25.0], "median": [100.0, 200.0], "n": [4, 4]})
    fit = vdyp.fit_shrinkage(bins, prior, vdyp.load_config())
    assert fit.pure_prior is True
    assert fit.eligible_bins == 0
    assert fit.level == pytest.approx(float(prior["vdyp_v100"]))
    assert np.allclose(fit.curve, np.asarray(prior["vdyp_volume"])[: len(vdyp.AGES)])


def test_large_bin_n_moves_curve_from_prior_to_local_median() -> None:
    prior = _prior()
    shape = vdyp.vdyp_shape(prior)
    level = float(prior["vdyp_v100"])
    young_age, old_age = 25.0, 125.0
    young_median = float(np.interp(young_age, vdyp.AGES, shape)) * level
    old_median = float(np.interp(old_age, vdyp.AGES, shape)) * level * 2.0

    thin = pd.DataFrame(
        {
            "age": [young_age, old_age],
            "median": [young_median, old_median],
            "n": [10_000, 5],
        }
    )
    thick = pd.DataFrame(
        {
            "age": [young_age, old_age],
            "median": [young_median, old_median],
            "n": [10_000, 10_000],
        }
    )
    config = vdyp.load_config()

    thin_curve = vdyp.fit_shrinkage(thin, prior, config).curve
    thick_curve = vdyp.fit_shrinkage(thick, prior, config).curve
    assert thin_curve[int(old_age) - 1] < thick_curve[int(old_age) - 1]
    assert thick_curve[int(old_age) - 1] == pytest.approx(old_median, rel=0.05)


def test_heldout_older_half_detects_shape_error() -> None:
    prior = _prior()
    shape = vdyp.vdyp_shape(prior)
    level = float(prior["vdyp_v100"])
    ages = np.arange(15.0, 155.0, 10.0)
    medians = np.interp(ages, vdyp.AGES, shape) * level
    bins = pd.DataFrame({"age": ages, "median": medians, "n": np.full(len(ages), 20)})
    config = vdyp.load_config()

    good = vdyp.heldout_older_half(bins, prior, config)
    assert good.median_abs_log < 0.02
    assert good.train_eligible_bins >= 2

    bad_bins = bins.copy()
    split_age = float(bins["age"].median())
    bad_bins.loc[bad_bins["age"] > split_age, "median"] *= 2.0
    bad = vdyp.heldout_older_half(bad_bins, prior, config)
    assert bad.median_abs_log > config.heldout_max_abs_log


def test_classification_operational_is_provisional_and_labeled() -> None:
    config = vdyp.load_config()
    status, reason = vdyp.classify_prior_curve(_row(), config)
    assert (status, reason) == (vdyp.STATUS_OPERATIONAL, "exact_species_shrinkage")

    group_status, group_reason = vdyp.classify_prior_curve(
        _row(display_kind="group"), config
    )
    assert (group_status, group_reason) == (vdyp.STATUS_OPERATIONAL, "group_shrinkage")


def test_classification_rejects_failed_heldout_or_level() -> None:
    config = vdyp.load_config()
    heldout = vdyp.classify_prior_curve(
        _row(vdyp_prior_heldout_median_abs_log=0.50), config
    )
    assert heldout == (vdyp.STATUS_REVIEW, "heldout_bias")

    level = vdyp.classify_prior_curve(_row(vdyp_prior_level_log_ratio=0.60), config)
    assert level == (vdyp.STATUS_REVIEW, "level_sanity")

    unverifiable = vdyp.classify_prior_curve(_row(psp_local_v100=math.nan), config)
    assert unverifiable == (vdyp.STATUS_REVIEW, "level_unverifiable")


def test_no_species_cloud_and_thin_local_are_not_operational() -> None:
    config = vdyp.load_config()
    group_only = vdyp.classify_prior_curve(
        _row(local_n_bec=0, psp_group_bec_n=40), config
    )
    assert group_only == (vdyp.STATUS_PRIOR_REVIEW, "no_species_cloud")

    thin = vdyp.classify_prior_curve(_row(local_n_bec=3), config)
    assert thin == (vdyp.STATUS_PRIOR_REVIEW, "thin_local")

    no_prior = vdyp.classify_prior_curve(_row(vdyp_prior_available=False), config)
    assert no_prior == (vdyp.STATUS_PRIOR_REVIEW, "no_vdyp_prior")


def test_grade_union_keeps_baseline_operational_and_promotes_review() -> None:
    assert vdyp.grade_from_baseline("operational", vdyp.STATUS_REVIEW) == "operational"
    assert (
        vdyp.grade_from_baseline("review", vdyp.STATUS_OPERATIONAL)
        == vdyp.STATUS_OPERATIONAL
    )
    assert vdyp.grade_from_baseline("review", vdyp.STATUS_REVIEW) == vdyp.STATUS_REVIEW
    assert (
        vdyp.grade_from_baseline("no_model", vdyp.STATUS_OPERATIONAL)
        == vdyp.STATUS_PRIOR_REVIEW
    )
    assert (
        vdyp.grade_from_baseline("review", vdyp.STATUS_PRIOR_REVIEW)
        == vdyp.STATUS_PRIOR_REVIEW
    )


@pytest.mark.skipif(
    not vdyp.CONFIG_PATH.exists()
    or not (
        vdyp.REPO_ROOT / "ui" / "public" / "data" / "yield_curves" / "psp_bc.json"
    ).exists()
    or not (
        vdyp.REPO_ROOT / "tmp" / "v2_local_calibration" / "local_calibration_curves.csv"
    ).exists()
    or not vdyp.ROTATION_CASEBOOK_CSV.exists(),
    reason="BC VDYP-prior inputs are not present",
)
def test_integration_vdyp_prior_casebook_has_485_curves() -> None:
    frame, curves, summary, families, worst = vdyp.build_casebook()
    assert len(frame) == 485
    assert frame["curve_uid"].nunique() == 485
    assert frame["vdyp_prior_label"].eq("VDYP_PRIOR").all()
    assert summary["after"]["total"] == 485
    assert (
        summary["after"]["operational"]
        == summary["after"]["operational_baseline"]
        + summary["after"]["operational_vdyp_prior"]
    )
    assert set(frame["after_grade"]).issubset(
        {
            "operational",
            vdyp.STATUS_OPERATIONAL,
            vdyp.STATUS_REVIEW,
            vdyp.STATUS_PRIOR_REVIEW,
        }
    )
    assert set(frame["vdyp_prior_status"]).issubset(
        {vdyp.STATUS_OPERATIONAL, vdyp.STATUS_REVIEW, vdyp.STATUS_PRIOR_REVIEW}
    )

    passing = frame[frame["after_grade"] == vdyp.STATUS_OPERATIONAL]
    assert not passing.empty
    assert (passing["vdyp_prior_heldout_median_abs_log"] <= 0.35).all()
    assert (passing["vdyp_prior_level_log_ratio"].abs() <= 0.35).all()
    assert not (
        (passing["display_kind"] == "exact") & (passing["local_n_bec"] == 0)
    ).any()

    no_local = frame[frame["local_n_bec"] == 0]
    assert (no_local["after_grade"] == vdyp.STATUS_PRIOR_REVIEW).all()

    pice = families[families["family"] == "pice_3.85"].iloc[0]
    assert pice["exact_points"] == 0
    assert pice["operational_vdyp_prior"] == 0
    assert (pice["vdyp_prior_review"] == pice["curves"]).all()
    coastal = frame[(frame["species"] == "PICE.MAR") & (frame["bec_zone"] == "CWH")]
    assert (coastal["after_grade"] == vdyp.STATUS_PRIOR_REVIEW).all()

    shrinkage = curves[curves["method"] == "vdyp_prior_shrinkage"]
    assert shrinkage.groupby("curve_uid").size().eq(200).all()
    assert shrinkage["prior_label"].eq("VDYP_PRIOR").all()
    assert not worst.empty
