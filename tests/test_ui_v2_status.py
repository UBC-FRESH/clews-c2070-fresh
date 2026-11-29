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
        "modelled": 588,
        "operational": 191,
        "review_required": 397,
        "excluded": 0,
        "no_model": 571,
    }
    assert status["counts"]["by_province"] == {
        "BC": {"curves": 485, "modelled": 208, "operational": 72, "review_required": 136, "excluded": 0, "no_model": 277},
        "QC": {"curves": 674, "modelled": 380, "operational": 119, "review_required": 261, "excluded": 0, "no_model": 294},
    }
    assert status["counts"]["exclusion_reasons"] == {}
    assert status["counts"]["review_reasons"] == {
        "donor_fit_quality": 5,
        "donor_species_bec": 337,
        "fit_quality": 28,
        "level_plausibility": 5,
        "strict_comparison_gate": 22,
    }
    assert status["counts"]["qc_delay_flags"] == {
        "qc_young_delay_exaggerated": 111,
        "qc_young_delay_supported": 73,
    }
    assert status["counts"]["qc_midage_hump_curves"] == 45


def test_every_curve_has_a_disposition_and_excluded_curves_stay_visible(
    status: dict, payloads: dict[str, dict]
) -> None:
    total = 0
    for code, payload in payloads.items():
        records = status["provinces"][code]["curves"]
        assert set(records) == set(payload["curves"])
        total += len(records)
        for uid, curve in payload["curves"].items():
            record = records[uid]
            assert record["curve_uid"] == int(uid)
            assert record["province"] == code
            assert record["reason"]
            assert record["coverage"] in {"modelled", "no_model"}
            assert record["disposition"] in {"operational", "review_required", "excluded", "no_model"}
            if record["disposition"] == "review_required":
                assert record["reason_code"] in {
                    "donor_fit_quality",
                    "donor_species_bec",
                    "fit_quality",
                    "level_plausibility",
                    "strict_comparison_gate",
                }
            if record["coverage"] == "no_model":
                assert record["coverage"] == "no_model"
                assert record["disposition"] == "no_model"
                assert record["reason_code"] in {
                    "no_ratio_model",
                    "no_applicability_anchor",
                    "missing_bec",
                    "no_species_points",
                    "insufficient_local_points",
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
    assert len(review) == 397
    assert len(no_model) == 571
    assert not any(r["disposition"] == "excluded" for r in status["provinces"]["BC"]["curves"].values())
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "V2 STATUS: OPERATIONAL" in app
    assert "V2 STATUS: REVIEW REQUIRED" in app
    assert "V2 STATUS: NO MODEL" in app
    assert "REVIEW REQUIRED" in app
    assert "V2 REVIEW REQUIRED" in app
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


def test_ws4_local_diagnostic_is_available(status: dict) -> None:
    ws4 = status["ws4_119m"]
    assert ws4["status"] == "diagnostic_available"
    assert ws4["rerun_required"] is False
    assert ws4["national_holdout"] == "failed"
    assert ws4["v1_used"] is False
    assert ws4["source_mix"]["ws4_v2_area_share"] == pytest.approx(0.342622, abs=1e-9)
    assert ws4["source_mix"]["ws4_bcqc_core_v2_area_share"] == pytest.approx(0.135593, abs=1e-9)
    assert ws4["sustainable_delta_pct"] == pytest.approx(0.0953464328, abs=1e-9)
    assert ws4["operable_delta_pct"] == pytest.approx(-1.4708427099, abs=1e-9)
    assert ws4["shortfall_delta_pct"] == pytest.approx(28.3737748881, abs=1e-9)
    assert ws4["max_operable_delta_pct"] == pytest.approx(18.3301638157, abs=1e-9)
    assert ws4["osecan"] == {
        "sustainable_primary_matches": 7,
        "sustainable_positions": 7,
        "operable_primary_matches": 7,
        "operable_positions": 7,
        "operable_secondary_matches": 6,
        "official_unchanged": True,
    }
    assert ws4["operational_curves"] == 191
    assert ws4["review_required_curves"] == 397
    assert ws4["excluded_curves"] == 0
    assert ws4["no_model_curves"] == 571
    assert ws4["commits"]["ws4"] == "1e34d43"
    assert ws4["fit_evidence"]["median_abs_log_bias_before"] == 0.289
    assert ws4["fit_evidence"]["median_abs_log_bias_after"] == 0.0
    assert ws4["fit_evidence"]["within_20_share_before"] == 0.325
    assert ws4["fit_evidence"]["within_20_share_after"] == 0.96
    app = APP_JS.read_text(encoding="utf-8")
    assert "Local-calibrated WS4 119 Mm3 diagnostic: " in app
    assert "In-sample local fit:" in app
    assert "Remaining gaps:" in app
    assert "donor/local-level out-of-sample evidence is weaker" in app
    assert "YIELD_V2_STATUS_PATH" in app


def test_status_copy_does_not_hardcode_the_audit_counts() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    for literal in ("191 operational", "397 review", "0 excluded", "571 no-model", "29.5", "+0.119", "-1.032", "+21.01"):
        assert literal not in app
    assert "'V2 ' + fmt(totals.operational, 0) + ' op / '" in app
    assert "review / '" in app
    assert "WS4-mapped area (" in app
    assert "v1 experimental" not in app.lower()
    assert "yield-show-transformed" not in app
    assert "points.transformed" not in app
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    panel = html[html.index('id="yield-v2-release"') : html.index('id="yield-sane-note"')]
    for literal in ("191 operational", "397 review", "0 excluded", "571 no-model"):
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


def test_local_calibration_fit_and_gaps(status: dict) -> None:
    local = status["local_calibration"]
    assert local["commit"] == "4f8b9f1"
    assert local["fit_metrics"]["overall"]["before_bias_median_abs_log"] == pytest.approx(0.2887372431, abs=1e-9)
    assert local["fit_metrics"]["overall"]["after_bias_median_abs_log"] == pytest.approx(0.0, abs=1e-9)
    assert local["fit_metrics"]["overall"]["before_within_20_share"] == pytest.approx(0.3253886769, abs=1e-9)
    assert local["fit_metrics"]["overall"]["after_within_20_share"] == pytest.approx(0.9600007705, abs=1e-9)
    assert local["counts"]["reasons"]["no_model"] == {
        "insufficient_local_points": 31,
        "missing_bec": 328,
        "no_species_points": 212,
    }
    assert local["counts"]["reasons"]["review"] == {
        "donor_fit_quality": 5,
        "donor_species_bec": 337,
        "fit_quality": 28,
        "level_plausibility": 5,
        "strict_comparison_gate": 22,
    }


def test_uid1023_is_no_model_no_species_points(status: dict) -> None:
    record = status["provinces"]["BC"]["curves"]["1023"]
    assert record["disposition"] == "no_model"
    assert record["reason_code"] == "no_species_points"
    assert "no same-tile" in record["reason"]
    assert status["local_calibration"]["uid_1023"]["disposition"] == "no_model"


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
