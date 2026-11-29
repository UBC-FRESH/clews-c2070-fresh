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
    assert snapshot["snapshot_version"] == "bc-casebook-rotation-2026-11-29"
    assert snapshot["verified_uids"] == [771, 1117, 1125, 2424]
    assert snapshot["counts"]["candidates"] == 57
    assert snapshot["counts"]["passed"] == 13
    assert snapshot["counts"]["failed"] == 44
    assert snapshot["counts"]["verified_present"] == 4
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
        assert curve["gate_pass"] is True
        assert curve["level"]["status"] == "pass"


def test_every_operational_curve_matches_the_frozen_snapshot() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    operational = [
        uid for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] == "operational"
    ]
    assert len(operational) == 13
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
