"""Contract tests for the frozen BC casebook v2 snapshot."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "ui/public/data/yield_curves"
SNAPSHOT = BUNDLE / "v2_casebook_snapshot.json"
STATUS = BUNDLE / "v2_status.json"
V2 = BUNDLE / "v2_bc.json"


def test_snapshot_hash_and_verified_set() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    from workflows.ui.export_v2_casebook_snapshot import check_snapshot

    checked = check_snapshot(SNAPSHOT)
    assert checked["snapshot_sha256"] == snapshot["snapshot_sha256"]
    assert snapshot["snapshot_version"] == "bc-casebook-v4.20-2026-11-29"
    assert snapshot["verified_uids"] == [771, 1117, 1125, 2424]
    assert snapshot["counts"]["candidates"] == 63
    assert snapshot["counts"]["passed"] == 11
    assert snapshot["counts"]["failed"] == 52
    assert snapshot["counts"]["verified_present"] == 4
    assert snapshot["counts"]["vdyp_prior_candidates"] == 15
    assert snapshot["counts"]["vdyp_prior_passed"] == 2
    assert snapshot["counts"]["vdyp_prior_failed"] == 13
    assert snapshot["counts"]["unimodal_candidates"] == 2
    assert snapshot["counts"]["unimodal_passed"] == 0
    assert snapshot["counts"]["unimodal_failed"] == 2
    assert snapshot["counts"]["anchor_diagnostic_only"] == 2
    for uid in ("771", "1117", "1125", "2424"):
        assert snapshot["curves"][str(uid)]["verified"] is True
        assert snapshot["curves"][str(uid)]["gate_pass"] is True


def test_level_gate_outcomes_for_the_level_family() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    for uid in ("1363", "2451"):
        curve = snapshot["curves"][uid]
        assert curve["gate_pass"] is False
        assert "level_local_median" in curve["hard_failures"]
        assert curve["level"]["status"] == "fail"
    for uid in ("1257", "2107"):
        curve = snapshot["curves"][uid]
        assert curve["gate_pass"] is False
        assert curve["level"]["status"] == "fail"


def test_every_operational_curve_matches_the_frozen_snapshot() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    operational = [
        uid for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] == "operational"
    ]
    assert len(operational) == 11
    for uid in operational:
        curve = snapshot["curves"][uid]
        assert curve["gate_pass"] is True
        assert len(curve["v2_potential"]) == 200
        assert v2["curves"][uid]["v2_potential"] == curve["v2_potential"]
        assert v2["curves"][uid]["v2_landscape"] == curve["v2_potential"]
    operating_without_payload = [
        uid for uid in operational if not v2["curves"][uid].get("v2_potential")
    ]
    assert operating_without_payload == []
    review_or_no_model_with_payload = [
        uid for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] in {"review_required", "no_model"}
        and record.get("payload_available") is True
    ]
    assert review_or_no_model_with_payload == []
    assert v2["counts"]["with_operational_payload"] == 11
    assert v2["counts"]["without_operational_payload"] == 474
    non_operational_with_array = [
        uid for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] != "operational"
        and v2["curves"][uid].get("v2_potential") is not None
    ]
    assert non_operational_with_array == []
    assert all(
        len(v2["curves"][uid]["v2_potential"]) == 200
        for uid in operational
    )
    for uid in ("773", "800"):
        assert snapshot["curves"][uid]["gate_pass"] is False
        assert snapshot["curves"][uid]["hard_failures"] == ["visual_artifact"]
        assert snapshot["curves"][uid]["casebook_status"] == "review"
        assert snapshot["curves"][uid]["visual_artifact"] is True
        assert status["provinces"]["BC"]["curves"][uid]["disposition"] == "review_required"
        assert status["provinces"]["BC"]["curves"][uid]["reason_code"] == "visual_artifact"
        assert v2["curves"][uid]["v2_potential"] is None
        assert v2["curves"][uid]["v2_landscape"] is None


def test_anchor_diagnostic_only_promotes_only_unused_unstable_anchors() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    expected = {796, 2678}
    promoted = {
        int(uid)
        for uid, curve in snapshot["curves"].items()
        if curve.get("anchor_diagnostic_only")
    }
    assert promoted == expected
    assert snapshot["counts"]["anchor_diagnostic_only"] == 2
    for uid in expected:
        curve = snapshot["curves"][str(uid)]
        assert curve["gate_pass"] is True
        assert curve["hard_failures"] == []
        assert curve["anchor_quality"] in {"unstable", "flagged"}
        assert curve["method"] not in {"vsane", "v_sane", "sane_anchor"}
        assert curve["heldout_older_half_median_abs_log"] <= 0.35
    # Every other unstable-anchor curve keeps its review failure.
    for uid, curve in snapshot["curves"].items():
        if "unstable_vsane" in curve["hard_failures"]:
            assert curve["gate_pass"] is False
            assert curve.get("anchor_diagnostic_only") is not True


def test_vdyp_prior_gate_passes_six_and_rejects_nine() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    audit = snapshot["vdyp_prior"]
    assert set(audit["passed_uids"]) == {1777, 1945}
    assert set(audit["failed_uids"]) == {778, 783, 795, 801, 905, 1108, 1128, 1438, 1601, 1764, 1769, 1772, 2646}
    for uid in audit["passed_uids"]:
        curve = audit["curves"][str(uid)]
        assert curve["gate_pass"] is True
        assert curve["hard_failures"] == []
        assert curve["method"] == "vdyp_prior_shrinkage"
        assert curve["vdyp_prior_label"] in {
            "PROVISIONAL — VDYP PRIOR",
            "OPERATIONAL — GROUP · VDYP PRIOR",
        }
        assert snapshot["curves"][str(uid)]["gate_pass"] is True
    for uid in audit["failed_uids"]:
        curve = audit["curves"][str(uid)]
        assert curve["gate_pass"] is False
        assert curve["hard_failures"]
        assert audit["curves"][str(uid)]["gate_pass"] is False


def test_vdyp_prior_labels_are_never_verified() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    for uid in ("1777",):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["grade"] == "provisional"
        assert record["vdyp_prior_label"] == "PROVISIONAL — VDYP PRIOR"
        assert snapshot["curves"][uid]["verified"] is False
    for uid in ("1945",):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["operational_tier"] == "casebook_group"
        assert record["vdyp_prior_label"] == "OPERATIONAL — GROUP · VDYP PRIOR"
        assert snapshot["curves"][uid]["verified"] is False
    for uid in ("778", "783", "1128", "1601"):
        assert status["provinces"]["BC"]["curves"][uid]["disposition"] == "review_required"
        assert snapshot["curves"][uid]["verified"] is False
    assert not any(
        record["grade"] == "verified"
        for uid, record in status["provinces"]["BC"]["curves"].items()
        if uid in {"1601", "1128", "1777", "783", "778", "1945"}
    )
