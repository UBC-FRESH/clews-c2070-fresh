"""Contract tests for the provisional v2 operational-status portal payload."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import export_v2_status_ui as exporter

BUNDLE = ROOT / "ui/public/data/yield_curves"
STATUS_PATH = BUNDLE / "v2_status.json"
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"
STYLES_CSS = ROOT / "ui/styles.css"


@pytest.fixture(scope="module")
def status() -> dict:
    return json.loads(STATUS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def payloads() -> dict[str, dict]:
    return {
        code: json.loads((BUNDLE / f"v2_{code.lower()}.json").read_text(encoding="utf-8"))
        for code in ("BC", "QC")
    }


def test_status_counts_match_the_audited_operational_set(status: dict) -> None:
    assert status["schema_version"] == "yield-curves/v2-status/1"
    assert status["artifact"] == "ui_yield_curves_v2_status_bc_qc_v1"
    assert status["provisional"] is True
    assert status["labels"]["provisional"] is True
    assert status["labels"]["national_yield"] is False
    assert "v1_baseline" not in status["labels"]
    assert "v1_experimental_no_fit" not in status["labels"]
    assert status["counts"]["totals"] == {
        "curves": 1159,
        "modelled": 798,
        "operational": 159,
        "review_required": 639,
        "excluded": 0,
        "no_model": 361,
        "casebook_pending": 0,
    }
    assert status["counts"]["by_province"] == {
        "BC": {"curves": 485, "modelled": 280, "operational": 11, "review_required": 269, "excluded": 0, "no_model": 205, "casebook_pending": 0},
        "QC": {"curves": 674, "modelled": 518, "operational": 148, "review_required": 370, "excluded": 0, "no_model": 156, "casebook_pending": 0},
    }
    assert status["counts"]["exclusion_reasons"] == {}
    assert status["counts"]["review_reasons"] == {
        "casebook_review": 217,
        "level_local_median": 1,
        "qc_casebook_review": 370,
        "quality_gate": 49,
        "visual_artifact": 2,
    }
    assert status["counts"]["qc_delay_flags"] == {}
    assert status["counts"]["qc_midage_hump_curves"] == 0


def test_every_curve_has_a_disposition_and_excluded_curves_stay_visible(
    status: dict, payloads: dict[str, dict]
) -> None:
    total = 0
    for code, payload in payloads.items():
        records = status["provinces"][code]["curves"]
        assert set(records) == set(payload["curves"])
        total += len(records)
        for uid in payload["curves"]:
            record = records[uid]
            assert record["curve_uid"] == int(uid)
            assert record["province"] == code
            assert record["reason"]
            assert record["coverage"] in {"modelled", "no_model", "casebook_pending"}
            assert record["disposition"] in {"operational", "review_required", "excluded", "no_model", "casebook_pending"}
            if record["disposition"] == "review_required":
                assert record["reason_code"] in {
                    "casebook_review",
                    "level_local_median",
                    "qc_casebook_review",
                    "quality_gate",
                    "visual_artifact",
                }
            if record["coverage"] == "casebook_pending":
                assert record["disposition"] == "casebook_pending"
                continue
            if record["coverage"] == "no_model":
                assert record["coverage"] == "no_model"
                assert record["disposition"] == "no_model"
                assert record["reason_code"] in {
                    "no_ratio_model",
                    "casebook_broken",
                    "casebook_pending",
                    "bfec_merchantable_prior",
                    "qc_no_model",
                }
                continue
            assert record["coverage"] == "modelled"
            assert record["disposition"] in {"operational", "review_required", "excluded"}
            assert record["qc_delay_flag"] in {
                None,
                "qc_young_delay_supported",
                "qc_young_delay_exaggerated",
            }
            assert isinstance(record["qc_hump"], bool)
            if record["disposition"] == "excluded":
                assert record["reason_code"] in {
                    "invalid_zero_extrapolated_rounding",
                    "invalid_zero_in_fitted_range",
                    "juvenile_ratio_extreme_harmful",
                }
    assert total == status["counts"]["totals"]["curves"]


def test_review_and_no_model_status_are_rendered(status: dict) -> None:
    review = [r for code in ("BC", "QC") for r in status["provinces"][code]["curves"].values() if r["disposition"] == "review_required"]
    no_model = [r for code in ("BC", "QC") for r in status["provinces"][code]["curves"].values() if r["disposition"] == "no_model"]
    assert len(review) == 639
    assert len(no_model) == 361
    assert not any(r["disposition"] == "excluded" for r in status["provinces"]["BC"]["curves"].values())
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "V2 STATUS: " in app
    assert "V2 STATUS: REVIEW REQUIRED" in app
    assert "V2 STATUS: NO MODEL" in app
    assert "REVIEW REQUIRED" in app
    assert "V2 REVIEW REQUIRED" in app
    assert "VERIFIED" in app
    assert "PROVISIONAL" in app
    assert "OPERATIONAL — GROUP" in app
    assert "OPERATIONAL — DONOR" in app
    assert "CASEBOOK PENDING" in app
    assert "curve remains visible" in app
    assert "badge--yield-review" in app
    assert "badge--yield-no-model" in app
    assert "badge--yield-review" in css
    assert "badge--yield-no-model" in css
    assert 'id="yield-meta-status"' in html
    assert 'id="yield-meta-status-sub"' in html
    assert 'id="yield-meta-coverage"' in html
    assert 'id="yield-v2-release"' in html
    assert 'id="yield-v2-release-counts"' in html
    assert 'id="yield-v2-release-ws4"' in html
    assert '<details class="yield-basis-details" id="yield-basis-details">' in html
    assert 'id="yield-overlay-caption"' in html
    assert 'id="yield-basis-local"' in html
    details = html[html.index('id="yield-basis-details"') : html.index('id="yield-v2-release-ws4"')]
    assert "open" not in details
    assert "Basis &amp; status" in details


def test_ws4_is_marked_not_rerun_for_casebook(status: dict) -> None:
    ws4 = status["ws4_119m"]
    assert ws4["status"] == "not_rerun_for_casebook"
    assert ws4["rerun_required"] is True
    assert ws4["prior_status"] == "stale_not_reused"
    assert ws4["prior_scope"] == "C_qc_pep_full"
    assert "not rerun" in ws4["reason"]
    assert ws4["references"]["casebook"] == "docs/bc_casebook_report.md"
    casebook = status["casebook"]
    assert casebook["after_tiers"]["operational"] == 55
    assert casebook["after_tiers"]["operational_local_median_exact"] == 31
    assert casebook["after_tiers"]["operational_local_median_group"] == 22
    assert casebook["after_tiers"]["operational_donor"] == 2
    assert casebook["after_tiers"]["review"] == 225
    assert casebook["after_tiers"]["broken_no_model"] == 205
    assert casebook["weighted_vs_unweighted"]["heldout_older_half_median_abs_log"] == pytest.approx(0.3075004513, abs=1e-9)
    assert casebook["qc_status"] == "qc_casebook_graded"
    assert {row["family"] for row in casebook["level_families"]} == {"pice_3.85", "pinu_2.27", "pseu_2.62"}
    gate = casebook["gate"]
    assert gate["candidates"] == 63
    assert gate["casebook_candidates"] == 55
    assert gate["verified_overrides"] == 2
    assert gate["passed"] == 11
    assert gate["demoted"] == 52
    assert gate["verified_present"] == 4
    assert gate["failures"]["multiple_peaks"] == 15
    assert gate["failures"]["flat_plateau"] == 15
    assert gate["failures"]["level_local_median"] == 32
    assert gate["failures"]["unstable_vsane"] == 13
    assert gate["failures"]["visual_artifact"] == 2
    assert gate["vdyp_prior"] == {
        "candidates": 15,
        "passed": 2,
        "failed": 13,
        "pass_uids": [1777, 1945],
        "fail_uids": [778, 783, 795, 801, 905, 1108, 1128, 1438, 1601, 1764, 1769, 1772, 2646],
    }
    assert gate["table"].endswith("v418_hard_gate.csv")
    assert gate["contact_sheet"].endswith("v418_operational_contact_sheet.png")
    assert gate["snapshot"]["version"] == "bc-casebook-v4.20-2026-11-29"
    assert gate["snapshot"]["verified_uids"] == [771, 1117, 1125, 2424]
    app = APP_JS.read_text(encoding="utf-8")
    assert "WS4 119 Mm3: not rerun for casebook scope." in app
    assert "Casebook &amp; P0–P5 plan" in INDEX_HTML.read_text(encoding="utf-8")
    assert "YIELD_V2_STATUS_PATH" in app


def test_status_and_v2_payloads_are_strict_json() -> None:
    for path in (STATUS_PATH, BUNDLE / "v2_qc.json"):
        text = path.read_text(encoding="utf-8")
        assert "NaN" not in text
        assert "Infinity" not in text
        json.loads(text)


def test_header_breakdown_sums_and_basis_note_uses_bc_counts(status: dict) -> None:
    tiers = status["counts"]["operational_tiers"]
    total = status["counts"]["totals"]["operational"]
    assert (
        tiers["casebook_exact"]
        + tiers["casebook_group"]
        + tiers["casebook_provisional"]
        + tiers["casebook_donor"]
        == total
        == 159
    )
    bc = status["provinces"]["BC"]["curves"]
    operational = [record for record in bc.values() if record["disposition"] == "operational"]
    assert len(operational) == 11
    bc_verified = sum(1 for record in operational if record["grade"] == "verified")
    bc_provisional = sum(1 for record in operational if record["grade"] == "provisional")
    bc_group = sum(1 for record in operational if record["operational_tier"] == "casebook_group")
    bc_donor = sum(1 for record in operational if record["operational_tier"] == "casebook_donor")
    assert (bc_verified, bc_provisional, bc_group, bc_donor) == (4, 4, 3, 0)
    assert bc_verified + bc_provisional + bc_group + bc_donor == 11
    assert sum(1 for record in operational if record.get("vdyp_prior")) == 2
    assert sum(1 for record in operational if record.get("unimodal")) == 0

    app = APP_JS.read_text(encoding="utf-8")
    assert "qcGrades.PROVISIONAL" in app
    assert "yieldBcTierCounts(data)" in app
    assert "'BC v4.20: ' + fmt(bcCountsNote.operational, 0)" in app
    assert "bcCountsNote.review_required" in app
    assert "bcCountsNote.no_model" in app
    assert "BC rotation-weighted casebook: ' +" not in app


def test_sources_line_omits_undefined_and_flags_missing_refs(status: dict) -> None:
    refs = status["ws4_119m"]["references"]
    assert refs["report"] == "docs/ws4-v2-operational-119m.md"
    assert "audit_report" not in refs
    assert "audit_table" not in refs
    assert "source_mix" not in refs
    assert "model_flags" not in refs

    app = APP_JS.read_text(encoding="utf-8")
    block = app[
        app.index("var sources = $('yield-v2-release-sources');") :
        app.index("if (status && status.disposition === 'no_model' && note)")
    ]
    assert "sourceRef(" in block
    for raw_concat in (
        "'WS4 report: ' + ws4.references.report",
        "'Audit report: ' + ws4.references.audit_report",
        "'Audit table: ' + ws4.references.audit_table",
        "'Source mix: ' + ws4.references.source_mix",
        "'Model flags: ' + ws4.references.model_flags",
    ):
        assert raw_concat not in block
    assert "not published in this static bundle" in block
    assert "typeof value !== 'string' || value.trim() === ''" in app


def test_group_badge_priority_and_bfec_prior_copy() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    assert "status.operational_tier === 'casebook_group' ? 'OPERATIONAL — GROUP'" in app
    assert "status.operational_tier === 'casebook_donor' ? 'OPERATIONAL — DONOR'" in app
    assert "group median; not species-specific" in app
    assert "NO TOTAL MODEL — BFEC PRIOR" in app
    assert "merchantable managed/AAC prior; not total-volume truth" in app
    assert "QC: casebook pending (full QC PEP not yet audited)" not in app
    badges = app[app.index("var badges = $('yield-meta-badges');") : app.index("function yieldPspVolume")]
    assert badges.index("OPERATIONAL — GROUP") < badges.index("PROVISIONAL")
    assert badges.index("NO TOTAL MODEL — BFEC PRIOR") < badges.index("V2 NO MODEL")


def test_vdyp_prior_badge_and_labels_are_visible_and_not_verified(status: dict) -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "badge--yield-vdyp" in app
    assert "badge--yield-vdyp" in css
    assert "? 'vdyp_prior'" in app
    assert "is-vdyp_prior" in css
    assert "PROVISIONAL — VDYP PRIOR" in app
    assert "OPERATIONAL — GROUP · VDYP PRIOR" in app
    assert "VDYP-shape prior + local PSP level" in app
    assert "not exact-species observed evidence" in app
    assert 'id="yield-meta-badges"' in html
    for uid in ("1777", "1945"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["vdyp_prior"] is True
        assert record["grade"] != "verified"
        assert record["reason_code"].startswith("casebook_vdyp_prior")
    for uid in ("1601", "1128", "783", "778"):
        assert status["provinces"]["BC"]["curves"][uid]["vdyp_prior"] is True


def test_header_breakdown_is_159_639_361(status: dict) -> None:
    totals = status["counts"]["totals"]
    assert (totals["operational"], totals["review_required"], totals["no_model"]) == (159, 639, 361)
    bc = status["counts"]["by_province"]["BC"]
    assert (bc["operational"], bc["review_required"], bc["no_model"]) == (11, 269, 205)
    assert status["casebook"]["live_tiers"] == {
        "operational": 11,
        "verified": 4,
        "provisional_exact": 4,
        "group": 3,
        "donor": 0,
        "vdyp_prior": 2,
        "unimodal": 0,
    }
    app = APP_JS.read_text(encoding="utf-8")
    assert "fmt(bcTiers.verified, 0) + ' verified + '" in app
    assert "fmt(bcTiers.provisional, 0) + ' provisional exact + '" in app
    assert "fmt(bcTiers.group, 0) + ' group' + bcDonorText" in app
    assert "'BC v4.20: ' + fmt(bcCountsNote.operational, 0)" in app
    assert "QC casebook: ' +" in app
    assert "0 exact-species verified.'" in app


def test_status_copy_does_not_hardcode_the_audit_counts() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    for literal in ("54 operational", "226 review", "205 broken", "465 operational", "29.5", "+0.119", "-1.032", "+21.01"):
        assert literal not in app
    assert "'V2 ' + fmt(totals.operational, 0) + ' operational (BC '" in app
    assert "QC casebook:" in app
    assert "0 exact-species VERIFIED" in app
    assert "v1 experimental" not in app.lower()
    assert "yield-show-transformed" not in app
    assert "points.transformed" not in app
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    panel = html[html.index('id="yield-v2-release"') : html.index('id="yield-sane-note"')]
    for literal in ("54 operational", "226 review", "205 broken", "465 operational"):
        assert literal not in panel
    assert 'id="yield-v2-filter"' in html
    assert 'value="review_required"' in html
    assert 'id="yield-selected-status"' in html
    assert 'id="yield-scale-v2"' in html
    assert 'id="yield-scale-warning"' in html
    assert "function yieldCurveScope()" in app
    assert "record.disposition === yc.v2Filter" in app
    assert "REVIEW REQUIRED" in app
    assert "is-review_required" in css
    assert "includeV2Scale" in app
    assert "V2 off-scale (" in app
    assert "Include V2 in scale" in html
    assert "PROVISIONAL" in panel
    assert "Basis &amp; status" in panel
    assert "v1 experimental" not in panel.lower()
    assert "yield-show-transformed" not in html
    assert "yield-v1-note" not in html


def test_casebook_counts_and_payload_consistency(status: dict) -> None:
    casebook = status["casebook"]
    assert casebook["commit"] == "3817ae8"
    assert casebook["report"] == "docs/bc_casebook_report.md"
    assert casebook["csv"] == "tmp/bc_casebook/rotation_weighted_casebook.csv"
    assert casebook["p0_p5"][0].startswith("P0")
    assert casebook["p0_p5"][-1].startswith("P5")
    bc = status["provinces"]["BC"]["curves"]
    assert sum(1 for r in bc.values() if r["disposition"] == "operational") == 11
    assert sum(1 for r in bc.values() if r["disposition"] == "review_required") == 269
    assert sum(1 for r in bc.values() if r["disposition"] == "no_model") == 205
    qc = status["provinces"]["QC"]["curves"]
    assert sum(1 for r in qc.values() if r["disposition"] == "operational") == 148
    assert sum(1 for r in qc.values() if r["disposition"] == "review_required") == 370
    assert sum(1 for r in qc.values() if r["disposition"] == "no_model") == 156
    assert status["qc_grades"]["GROUP"] == 121
    assert status["qc_grades"]["PROVISIONAL"] == 27
    assert status["qc_grades"]["REVIEW"] == 370
    assert status["qc_grades"]["BFEC_PRIOR"] == 156
    assert status["qc_grades"]["VERIFIED"] == 0


def test_unimodal_and_diagnostic_anchor_labels(status: dict) -> None:
    for uid in ("773", "800"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["disposition"] == "review_required"
        assert record["grade"] is None
        assert record["unimodal"] is True
        assert record["reason_code"] == "visual_artifact"
        assert record["snapshot_method"] == "local_unimodal"
        assert record["reason"] == (
            "unimodal gate pass but visual artifact (flat plateau/step); "
            "not a working yield curve"
        )
    for uid in ("796", "2678"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["disposition"] == "operational"
        assert record["anchor_diagnostic_only"] is True
        assert record["grade"] != "verified"
        assert "diagnostic only" in record["reason"]
    for uid in ("2421", "2672", "2924"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["disposition"] == "review_required"
    for uid in ("57", "73", "89", "121", "217", "241", "258", "435"):
        record = status["provinces"]["QC"]["curves"][uid]
        assert record["disposition"] == "review_required"
        assert record["payload_available"] is False
        assert "flat group median" in record["reason"]


def test_operational_bc_curves_have_v2_arrays() -> None:
    status = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
    v2 = json.loads((BUNDLE / "v2_bc.json").read_text(encoding="utf-8"))
    operational = [
        uid for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] == "operational"
    ]
    assert len(operational) == 11
    for uid in ("771", "1117", "1125", "2424"):
        assert status["provinces"]["BC"]["curves"][uid]["disposition"] == "operational"
        assert status["provinces"]["BC"]["curves"][uid]["grade"] == "verified"
    for uid in ("1777", "1945"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["disposition"] == "operational"
        assert record["vdyp_prior"] is True
        assert record["reason_code"].startswith("casebook_vdyp_prior")
    for uid in ("1601", "1128", "783", "778"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["disposition"] == "review_required"
        assert record["vdyp_prior"] is True
    for uid in operational:
        curve = v2["curves"][uid]
        assert curve.get("v2_potential") is not None, uid
        assert len(curve["v2_potential"]) == 200, uid
        assert curve.get("v2_landscape") is not None, uid
        assert curve["modes"] == ["potential", "landscape"], uid
    for uid in ("778", "783", "1128", "1601"):
        curve = v2["curves"][uid]
        assert curve["v2_potential"] is None
        assert curve["vdyp_prior"] is True
    for uid in ("1777", "1945"):
        curve = v2["curves"][uid]
        assert curve["v2_potential"][99] > 0
        assert curve["anchor_source"] == "vdyp_prior_shrinkage"
        assert curve["vdyp_prior"] is True
    for uid in ("1144", "2411"):
        curve = v2["curves"][uid]
        assert curve["v2_potential"] is None
        assert curve["modes"] == []
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    index = json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))
    import hashlib
    digest = hashlib.sha256((BUNDLE / "v2_bc.json").read_bytes()).hexdigest()
    assert index["v2"]["provinces"]["BC"]["sha256"] == digest
    generated = {row["path"]: row for row in manifest["generated"]}
    assert generated["yield_curves/v2_bc.json"]["sha256"] == digest


def test_e6_broadleaf_777_is_review_not_operational(status: dict) -> None:
    record = status["provinces"]["BC"]["curves"]["777"]
    assert record["disposition"] == "review_required"
    assert record["reason_code"] == "quality_gate"
    assert "multiple_peaks" in record["reason"]
    assert "unstable_vsane" in record["reason"]
    assert record["payload_available"] is False


def test_uid1023_is_no_model_casebook_broken(status: dict) -> None:
    record = status["provinces"]["BC"]["curves"]["1023"]
    assert record["disposition"] == "no_model"
    assert record["reason_code"] == "casebook_broken"
    assert record["casebook_tier"] == "broken_no_model"
    assert "casebook broken" in record["reason"]


def test_v1_is_absent_from_ws4_validation_text() -> None:
    docs = (ROOT / "docs/ws4-v2-operational-119m.md").read_text(encoding="utf-8")
    assert "v1 is `experimental_no_fit`" not in docs
    assert "not used as a fallback, benchmark, or" not in docs
    assert "No v1 baseline or fallback is used" in docs


def test_status_export_is_not_stale(status: dict) -> None:
    audit = exporter._resolve(ROOT, exporter.AUDIT_CSV)
    if not audit.is_file():
        pytest.skip("audit table is not materialized in this workspace")
    fresh = exporter.build_status(ROOT)
    assert exporter.check_status(STATUS_PATH, fresh)["ok"] is True
