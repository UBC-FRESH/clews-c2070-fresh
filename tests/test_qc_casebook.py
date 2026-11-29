"""Tests for the QC PEP casebook and QC status export."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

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
    assert summary["grades"]["GROUP"] == 81
    assert summary["grades"]["BFEC_PRIOR"] == 156
    assert summary["grades"]["REVIEW"] == 437
    assert summary["operational"] == 81
    assert "Pessière à mousses" in set(frame["qc_dom_bio_name"])
    assert not curves.empty
    assert set(curves["age_basis"]) == {"core_height"}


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
    assert len(operational) == 81
    for record in operational:
        payload = v2["curves"][str(record["curve_uid"])].get("v2_potential")
        assert isinstance(payload, list) and len(payload) == 200
        assert record["payload_available"] is True
        assert record["age_basis"] == "qc_pep_core_height"
    bfec = [record for record in qc_records.values() if record["grade"] == "bfec_prior"]
    assert len(bfec) == 156
    for record in bfec:
        assert record["coverage"] == "no_model"
        assert record["payload_available"] is False
        assert v2["curves"][str(record["curve_uid"])]["v2_potential"] is None
