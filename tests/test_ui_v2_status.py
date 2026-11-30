"""Contract tests for the 485-curve BC operational-status payload."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BUNDLE = ROOT / "ui/public/data/yield_curves"
STATUS_PATH = BUNDLE / "v2_status.json"
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"
STYLES_CSS = ROOT / "ui/styles.css"
VERIFIED_UIDS = {"771", "1117", "1125", "2424"}
EXPECTED_GRADES = {
    "VERIFIED": 4,
    "LOCAL_EXACT": 42,
    "LOCAL_GROUP": 113,
    "DONOR": 70,
    "VDYP_TSA": 227,
    "VDYP_TSA_AU": 24,
    "TAIL_LIMIT": 5,
}


@pytest.fixture(scope="module")
def status() -> dict:
    return json.loads(STATUS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def payloads() -> dict[str, dict]:
    return {
        code: json.loads((BUNDLE / f"v2_{code.lower()}.json").read_text(encoding="utf-8"))
        for code in ("BC", "QC")
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_status_counts_match_the_485_bc_contract(status: dict) -> None:
    assert status["schema_version"] == "yield-curves/v2-status/1"
    assert status["artifact"] == "ui_yield_curves_v2_status_bc_qc_v1"
    assert status["provisional"] is True
    assert status["labels"]["provisional"] is True
    assert status["labels"]["national_yield"] is False
    assert status["labels"]["evidence_supported"] is True
    assert status["labels"]["bc_485_default"] is True
    assert "v1_baseline" not in status["labels"]
    assert "v1_experimental_no_fit" not in status["labels"]
    assert status["counts"]["totals"] == {
        "curves": 1159,
        "modelled": 1003,
        "operational": 641,
        "review_required": 362,
        "excluded": 0,
        "no_model": 156,
        "casebook_pending": 0,
    }
    assert status["counts"]["by_province"] == {
        "BC": {
            "curves": 485,
            "modelled": 485,
            "operational": 485,
            "review_required": 0,
            "excluded": 0,
            "no_model": 0,
            "casebook_pending": 0,
        },
        "QC": {
            "curves": 674,
            "modelled": 518,
            "operational": 156,
            "review_required": 362,
            "excluded": 0,
            "no_model": 156,
            "casebook_pending": 0,
        },
    }
    assert status["counts"]["exclusion_reasons"] == {}
    assert status["counts"]["review_reasons"] == {"qc_casebook_review": 362}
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
            assert record["disposition"] in {
                "operational",
                "review_required",
                "excluded",
                "no_model",
                "casebook_pending",
            }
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
    review = [
        record
        for code in ("BC", "QC")
        for record in status["provinces"][code]["curves"].values()
        if record["disposition"] == "review_required"
    ]
    no_model = [
        record
        for code in ("BC", "QC")
        for record in status["provinces"][code]["curves"].values()
        if record["disposition"] == "no_model"
    ]
    assert len(review) == 362
    assert len(no_model) == 156
    assert not any(
        record["disposition"] in {"review_required", "no_model", "excluded"}
        for record in status["provinces"]["BC"]["curves"].values()
    )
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
    assert casebook["after_tiers"] == {
        "operational": 485,
        "verified": 4,
        "local_exact": 42,
        "local_group": 113,
        "donor": 70,
        "vdyp_tsa": 227,
        "vdyp_tsa_au": 24,
        "tail": 5,
        "review": 0,
        "broken_no_model": 0,
    }
    assert casebook["evidence_breakdown"] == {
        "curves": 485,
        "verified": 4,
        "local_donor": 225,
        "local_exact": 42,
        "local_group": 113,
        "donor": 70,
        "prior_tsa": 251,
        "vdyp_tsa": 227,
        "vdyp_tsa_au": 24,
        "tail": 5,
    }
    assert casebook["qc_status"] == "qc_casebook_graded"
    assert casebook["status"] == "bc485_evidence_supported"
    assert casebook["report"] == "tmp/bc_all/vdyp_tsa37/REPORT.md"
    assert casebook["csv"] == "tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.csv"
    assert casebook["snapshot"] == "ui/public/data/yield_curves/v2_bc_485.json"
    assert casebook["source"] == "tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.json"
    assert casebook["source_sheets"] == 25
    assert casebook["tiers"] == EXPECTED_GRADES
    gate = casebook["gate"]
    assert gate["candidates"] == 485
    assert gate["casebook_candidates"] == 485
    assert gate["passed"] == 485
    assert gate["demoted"] == 0
    assert gate["verified_present"] == 4
    assert gate["failures"] == {}
    assert casebook["uid_778"]["evidence_grade"] == "LOCAL_GROUP"
    app = APP_JS.read_text(encoding="utf-8")
    assert "WS4 119 Mm3: not rerun for this BC 485 evidence-supported scope." in app
    assert "YIELD_V2_STATUS_PATH" in app


def test_status_and_v2_payloads_are_strict_json() -> None:
    for path in (STATUS_PATH, BUNDLE / "v2_qc.json", BUNDLE / "v2_bc.json"):
        text = path.read_text(encoding="utf-8")
        assert "NaN" not in text
        assert "Infinity" not in text
        json.loads(text)


def test_header_breakdown_sums_and_basis_note_uses_bc_counts(status: dict) -> None:
    tiers = status["counts"]["operational_tiers"]
    assert tiers["verified"] == 4
    assert tiers["local_exact"] == 42
    assert tiers["local_group"] == 113
    assert tiers["donor"] == 70
    assert tiers["vdyp_tsa"] == 227
    assert tiers["vdyp_tsa_au"] == 24
    assert tiers["tail_limit"] == 5
    assert tiers["casebook_group"] == 129
    assert tiers["casebook_provisional"] == 27
    assert sum(tiers.values()) == status["counts"]["totals"]["operational"] == 641
    bc = status["provinces"]["BC"]["curves"]
    operational = [record for record in bc.values() if record["disposition"] == "operational"]
    assert len(operational) == 485
    grades = {grade: 0 for grade in EXPECTED_GRADES}
    for record in operational:
        grades[record["evidence_grade"]] += 1
    assert grades == EXPECTED_GRADES
    assert sum(1 for record in operational if record.get("vdyp_prior")) == 251
    assert sum(1 for record in operational if record.get("unimodal")) == 0
    assert all(record["evidence"].strip() for record in operational)
    assert all(record["limit_reason"].strip() for record in operational)

    app = APP_JS.read_text(encoding="utf-8")
    assert "yieldBcTierCounts(data)" in app
    assert "'BC ' + fmt(bcTiers.operational, 0) + ' curves: '" in app
    assert "0 review/no-model" in app
    assert "prior_tsa" in app
    assert "prior_polygon" not in app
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
        app.index("function yieldFlagLabel(value)")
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
    assert "filter(Boolean)" in block
    assert "typeof value !== 'string' || value.trim() === ''" not in block
    assert "typeof value !== 'string' || value.trim() === ''" in app


def test_evidence_badges_cover_tsa_au_tail_and_local(status: dict) -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "VDYP_TSA: 'VDYP TSA'" in app
    assert "VDYP_TSA_AU: 'VDYP TSA AU'" in app
    assert "TAIL_LIMIT: 'TAIL LIMIT'" in app
    assert "badge--yield-prior-limit" in app
    assert "badge--yield-prior-limit" in css
    assert "NOT A LOCAL ROTATION" in app
    assert "badge--yield-vdyp_tsa_au" in css
    assert "badge--yield-tail_limit" in css
    assert 'id="yield-meta-badges"' in html
    assert "VDYP POLYGON" not in app
    assert "ROTATION PRIOR" not in app
    assert "RAW PRIOR" not in app

    samples = {
        "771": ("VERIFIED", "VERIFIED"),
        "763": ("VDYP_TSA", "VDYP TSA"),
        "1113": ("VDYP_TSA_AU", "VDYP TSA AU"),
        "781": ("TAIL_LIMIT", "TAIL LIMIT"),
        "778": ("LOCAL_GROUP", "LOCAL GROUP"),
        "783": ("LOCAL_EXACT", "LOCAL EXACT"),
    }
    for uid, (grade, label) in samples.items():
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["disposition"] == "operational"
        assert record["evidence_grade"] == grade
        assert record["evidence_label"] == label
        assert record["evidence"].strip()
        assert record["limit_reason"].strip()
    assert {uid for uid, record in status["provinces"]["BC"]["curves"].items() if record["evidence_grade"] == "VERIFIED"} == VERIFIED_UIDS


def test_header_breakdown_is_485_contract(status: dict) -> None:
    totals = status["counts"]["totals"]
    assert (totals["operational"], totals["review_required"], totals["no_model"]) == (641, 362, 156)
    bc = status["counts"]["by_province"]["BC"]
    assert (bc["operational"], bc["review_required"], bc["no_model"]) == (485, 0, 0)
    assert status["casebook"]["live_tiers"] == {
        "verified": 4,
        "local_exact": 42,
        "local_group": 113,
        "donor": 70,
        "vdyp_tsa": 227,
        "vdyp_tsa_au": 24,
        "tail": 5,
    }
    app = APP_JS.read_text(encoding="utf-8")
    assert "fmt(bcTiers.verified, 0) + ' verified · '" in app
    assert "fmt(bcTiers.local_donor, 0) + ' local/donor · '" in app
    assert "fmt(bcTiers.prior_tsa, 0) + ' VDYP TSA · '" in app
    assert "fmt(bcTiers.tail, 0) + ' tail · QC '" in app
    assert "0 review/no-model" in app


def test_status_copy_does_not_hardcode_pre_485_audit_counts() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    for literal in (
        "54 operational",
        "226 review",
        "205 broken",
        "465 operational",
        "11 operational",
        "269 review",
        "159 operational",
        "167 operational",
        "29.5",
        "+0.119",
        "-1.032",
        "+21.01",
    ):
        assert literal not in app
    assert "'BC ' + fmt(bcTiers.operational, 0) + ' curves: '" in app
    assert "VDYP TSA AU" in app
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
    assert casebook["report"] == "tmp/bc_all/vdyp_tsa37/REPORT.md"
    assert casebook["csv"] == "tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.csv"
    assert casebook["source_sheets"] == 25
    bc = status["provinces"]["BC"]["curves"]
    assert sum(1 for record in bc.values() if record["disposition"] == "operational") == 485
    assert not any(record["disposition"] != "operational" for record in bc.values())
    qc = status["provinces"]["QC"]["curves"]
    assert sum(1 for record in qc.values() if record["disposition"] == "operational") == 156
    assert sum(1 for record in qc.values() if record["disposition"] == "review_required") == 362
    assert sum(1 for record in qc.values() if record["disposition"] == "no_model") == 156
    assert status["qc_grades"] == {
        "BFEC_PRIOR": 156,
        "DONOR": 0,
        "GROUP": 129,
        "NO_MODEL": 0,
        "PROVISIONAL": 27,
        "REVIEW": 362,
        "VERIFIED": 0,
    }


def test_bc_485_operational_and_qc_frozen_status(status: dict) -> None:
    bc = status["provinces"]["BC"]["curves"]
    assert len(bc) == 485
    for record in bc.values():
        assert record["disposition"] == "operational"
        assert record["payload_available"] is True
        assert record["coverage"] == "modelled"
        assert record["evidence_grade"] in EXPECTED_GRADES
    assert bc["773"]["evidence_grade"] == "VDYP_TSA_AU"
    assert bc["800"]["evidence_grade"] == "DONOR"
    assert bc["796"]["evidence_grade"] == "LOCAL_EXACT"
    assert bc["2678"]["evidence_grade"] == "LOCAL_EXACT"
    assert bc["777"]["evidence_grade"] == "LOCAL_GROUP"
    assert bc["1023"]["evidence_grade"] == "VDYP_TSA"
    qc = status["provinces"]["QC"]["curves"]
    review_uids = [uid for uid, record in qc.items() if record["disposition"] == "review_required"]
    no_model_uids = [uid for uid, record in qc.items() if record["disposition"] == "no_model"]
    assert len(review_uids) == 362
    assert len(no_model_uids) == 156
    sample_review = qc[review_uids[0]]
    assert sample_review["payload_available"] is False
    assert sample_review["reason"]
    sample_no_model = qc[no_model_uids[0]]
    assert sample_no_model["payload_available"] is False
    assert sample_no_model["reason"]


def test_operational_bc_curves_have_v2_arrays() -> None:
    status = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
    v2 = json.loads((BUNDLE / "v2_bc.json").read_text(encoding="utf-8"))
    operational = [
        uid
        for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] == "operational"
    ]
    assert len(operational) == 485
    assert len(v2["curves"]) == 485
    assert set(operational) == set(v2["curves"])
    for uid in VERIFIED_UIDS:
        assert status["provinces"]["BC"]["curves"][uid]["grade"] == "VERIFIED"
    for uid in ("763", "1022"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["evidence_grade"] == "VDYP_TSA"
        assert record["vdyp_prior"] is True
    for uid in ("773", "1113"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["evidence_grade"] == "VDYP_TSA_AU"
        assert record["vdyp_prior"] is True
    for uid in ("781", "1145", "2020", "2401", "2451"):
        record = status["provinces"]["BC"]["curves"][uid]
        assert record["evidence_grade"] == "TAIL_LIMIT"
        assert record["vdyp_prior"] is False
        assert "not a local rotation" in record["limit_reason"]
    for uid in operational:
        curve = v2["curves"][uid]
        assert curve.get("v2_potential") is not None, uid
        assert len(curve["v2_potential"]) == 200, uid
        assert curve.get("v2_landscape") is not None, uid
        assert len(curve["v2_landscape"]) == 200, uid
        assert curve["modes"] == ["potential", "landscape"], uid
        assert curve["evidence"] == status["provinces"]["BC"]["curves"][uid]["evidence"]
        assert curve["limit_reason"] == status["provinces"]["BC"]["curves"][uid]["limit_reason"]
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    index = json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))
    digest = _sha256(BUNDLE / "v2_bc.json")
    assert index["v2"]["provinces"]["BC"]["sha256"] == digest
    generated = {row["path"]: row for row in manifest["generated"]}
    assert generated["yield_curves/v2_bc.json"]["sha256"] == digest


def test_777_and_1023_are_now_evidence_supported_operational(status: dict) -> None:
    record_777 = status["provinces"]["BC"]["curves"]["777"]
    assert record_777["disposition"] == "operational"
    assert record_777["evidence_grade"] == "LOCAL_GROUP"
    assert record_777["payload_available"] is True
    record_1023 = status["provinces"]["BC"]["curves"]["1023"]
    assert record_1023["disposition"] == "operational"
    assert record_1023["evidence_grade"] == "VDYP_TSA"
    assert record_1023["payload_available"] is True


def test_v1_is_absent_from_ws4_validation_text() -> None:
    docs = (ROOT / "docs/ws4-v2-operational-119m.md").read_text(encoding="utf-8")
    assert "v1 is `experimental_no_fit`" not in docs
    assert "not used as a fallback, benchmark, or" not in docs
    assert "No v1 baseline or fallback is used" in docs


def _builder_module():
    path = ROOT / "scripts/build_bc485_portal_bundle.py"
    spec = importlib.util.spec_from_file_location("build_bc485_portal_bundle_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bc485_bundle_is_not_stale_against_the_37_tsa_source(status: dict) -> None:
    builder = _builder_module()
    source_path, source = builder.select_source()
    assert source_path.name == "v2_bc_485_tsa37.json"
    province = builder.load_json(builder.PROVINCE)
    qc_status = builder.load_json(builder.QC_STATUS)
    curves = builder.parse_curve_arrays(source, province)
    rebuilt_v2 = builder.build_v2_bc(curves, source_path, source)
    committed_v2 = json.loads((BUNDLE / "v2_bc.json").read_text(encoding="utf-8"))
    assert committed_v2["curves"] == rebuilt_v2["curves"]
    assert committed_v2["counts"] == rebuilt_v2["counts"]
    assert committed_v2["metadata"]["bc485"]["source"] == "tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.json"
    assert committed_v2["metadata"]["bc485"]["source_sheets"] == 25
    rebuilt_status = builder.build_status(status, rebuilt_v2, qc_status, source_path, source)
    assert status["counts"] == rebuilt_status["counts"]
    assert status["casebook"] == rebuilt_status["casebook"]
    assert status["provinces"] == rebuilt_status["provinces"]
