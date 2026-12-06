"""Tests for the QC PEP casebook and QC status export."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import bc_rotation_weighted as rotation
from scripts.analysis import qc_casebook as qc
from workflows.ui import export_qc_casebook_ui as exporter

BUNDLE = Path("ui/public/data/yield_curves")


def test_dom_bio_mapping_and_age_basis() -> None:
    assert qc.dom_bio_code("Pessière à mousses") == 6
    assert qc.dom_bio_code("Sapinière à bouleau blanc") == 5
    assert qc.dom_bio_code("Toundra forestière") == 8
    assert qc.dom_bio_code("not a dom_bio") is None
    assert qc.DOM_BIO_NAME[6] == "Pessière à mousses"


def test_bins_and_local_curve_are_finite_and_zero_at_origin() -> None:
    points = pd.DataFrame(
        {
            "age": [15, 25, 35, 45, 55, 65, 75, 85],
            "volume_total_m3ha": [5.0, 25.0, 55.0, 80.0, 100.0, 110.0, 115.0, 118.0],
        }
    )
    bins = qc.bins_for(points)
    assert len(bins) == 8
    curve = qc.local_curve(bins)
    assert curve is not None
    assert len(curve) == 200
    assert np.all(np.isfinite(curve))
    assert np.all(curve >= 0)
    assert curve[0] > 0
    assert curve[99] > 0


def test_level_metrics_flags_support_and_passes_local_curve() -> None:
    points = pd.DataFrame(
        {
            "age": [15] * 10 + [25] * 10 + [35] * 10,
            "volume_total_m3ha": [10.0] * 10 + [30.0] * 10 + [60.0] * 10,
        }
    )
    bins = qc.bins_for(points)
    curve = qc.local_curve(bins)
    assert curve is not None
    level = qc.level_metrics(curve, bins)
    assert level["passed"] is True
    assert level["bins"] >= 2


def test_donor_gate_requires_payload_and_ratio() -> None:
    old_v2 = np.ones(200)
    base = {
        "calibration": "donor_species_bec",
        "disposition": "operational_donor",
        "donor_n": 100,
        "donor_bins": 10,
        "fit_quality": True,
        "level_plausible": True,
        "v100_ratio": 1.2,
    }
    assert qc._donor_gate(base, old_v2) is True
    assert qc._donor_gate({**base, "v100_ratio": 2.6}, old_v2) is False
    assert qc._donor_gate(base, None) is False


@pytest.mark.skipif(
    not (qc.REPO_ROOT / "tmp/v2_local_calibration/local_calibration_curves.csv").exists()
    or not qc.resolve("tmp/qc_pep/qc_plot_observations.csv").exists(),
    reason="QC casebook inputs are absent",
)
def test_integration_qc_casebook_grades_and_snapshot() -> None:
    frame, curves = qc.build_casebook()
    summary = qc.summarise(frame)
    assert len(frame) == 674
    assert summary["curves"] == 674
    assert summary["exact_species_available"] is False
    assert summary["age_basis"].startswith("QC PEP core-height")
    assert sum(summary["grades"].values()) == 674
    assert summary["grades"]["VERIFIED"] == 0
    assert summary["grades"]["GROUP"] == 121
    assert summary["grades"]["PROVISIONAL"] == 27
    assert summary["grades"]["BFEC_PRIOR"] == 156
    assert summary["grades"]["REVIEW"] == 370
    assert summary["operational"] == 148
    assert summary["payload_method"] == "qc_local_5param"
    assert "old_v2_level_median_abs_log" not in summary["evidence"]
    assert "Pessière à mousses" in set(frame["qc_dom_bio_name"])
    assert not curves.empty
    assert set(curves["age_basis"]) == {"core_height"}


@pytest.mark.skipif(
    not (qc.OUT / "qc_casebook_snapshot.json").exists(),
    reason="QC snapshot has not been written",
)
def test_flat_tolerant_hardwood_cell_is_review_without_payload() -> None:
    import json

    snapshot = json.loads((qc.OUT / "qc_casebook_snapshot.json").read_text(encoding="utf-8"))
    demoted = {57, 73, 89, 121, 217, 241, 258, 435}
    assert qc.FLAT_GROUP_MEDIAN_CELLS == {(3, "tolerant_hardwood")}
    for uid in demoted:
        record = snapshot["curves"][str(uid)]
        assert record["operational"] is False
        assert record["grade"] == "REVIEW"
        assert record["grade_reason"] == qc.FLAT_GROUP_MEDIAN_REASON
        assert record["payload_available"] is False
        assert "payload" not in record


@pytest.mark.skipif(
    not (qc.OUT / "qc_casebook_snapshot.json").exists(),
    reason="QC snapshot has not been written",
)
def test_qc_status_export_has_no_operational_without_payload() -> None:
    snapshot = exporter._load(exporter.ROOT / exporter.SNAPSHOT)
    v2 = exporter.update_v2_qc(exporter._load(exporter.ROOT / exporter.V2_QC), snapshot)
    status = exporter.update_status(exporter._load(exporter.ROOT / exporter.V2_STATUS), snapshot)
    qc_records = status["provinces"]["QC"]["curves"]
    operational = [record for record in qc_records.values() if record["disposition"] == "operational"]
    assert len(operational) == 148
    for record in operational:
        payload = v2["curves"][str(record["curve_uid"])].get("v2_potential")
        assert isinstance(payload, list) and len(payload) == 200
        assert record["payload_available"] is True
        assert record["age_basis"] == "qc_pep_core_height"
        assert record["qc_fit_method"] == "five_param"
    review = [record for record in qc_records.values() if record["disposition"] == "review_required"]
    assert len(review) == 370
    for record in review:
        assert v2["curves"][str(record["curve_uid"])]["v2_potential"] is None
    bfec = [record for record in qc_records.values() if record["grade"] == "bfec_prior"]
    assert len(bfec) == 156
    for record in bfec:
        assert record["coverage"] == "no_model"
        assert record["payload_available"] is False
        assert v2["curves"][str(record["curve_uid"])]["v2_potential"] is None


def _synthetic_points(scale_old: float = 1.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    params = (250.0, 0.05, 2.5, 1e-4)
    ages = np.arange(5, 200)
    volumes = rotation.five_param(ages, *params)
    volumes = np.where(ages > np.median(ages), volumes * scale_old, volumes)
    points = pd.DataFrame(
        {
            "age": np.repeat(ages, 3),
            "volume_total_m3ha": np.repeat(volumes, 3),
        }
    )
    return points, qc.bins_for(points)


def test_five_param_recovers_a_synthetic_group_curve() -> None:
    points, bins = _synthetic_points()
    fit = qc.fit_local_curve(bins)
    assert fit["status"] == "ok"
    assert fit["acceptable"] is True
    assert fit["r2"] > 0.99
    assert fit["curve"] is not None
    truth = rotation.curve_from_params((250.0, 0.05, 2.5, 1e-4))
    ratio = fit["curve"] / np.maximum(truth, 1e-9)
    assert np.median(np.abs(np.log(ratio[49:]))) < 0.05


def test_heldout_uses_only_younger_bins_and_can_fail_honestly() -> None:
    _, bins = _synthetic_points()
    assert qc.heldout_five_param(bins) <= qc.HELDOUT_MAX_ABS_LOG
    _, shifted = _synthetic_points(scale_old=2.0)
    assert qc.heldout_five_param(shifted) > qc.HELDOUT_MAX_ABS_LOG


def test_group_and_review_gates_are_not_tuned_by_curve_count() -> None:
    points, bins = _synthetic_points()
    group = qc.classify_local_cell(bins, points, "spruce_fir", "primary", 6)
    assert group["grade"] == "GROUP"
    assert group["curve"] is not None
    fallback = qc.classify_local_cell(bins, points, "softwood", "softwood", 6)
    assert fallback["grade"] == "PROVISIONAL"
    thin = qc.classify_local_cell(bins, points.iloc[:15], "spruce_fir", "primary", 6)
    assert thin["grade"] == "PROVISIONAL"
    _, shifted = _synthetic_points(scale_old=2.0)
    review = qc.classify_local_cell(shifted, points, "spruce_fir", "primary", 6)
    assert review["grade"] == "REVIEW"
