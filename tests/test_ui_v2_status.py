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
        "modelled": 454,
        "operational": 98,
        "review_required": 142,
        "excluded": 214,
        "no_model": 705,
    }
    assert status["counts"]["by_province"] == {
        "BC": {"curves": 485, "modelled": 264, "operational": 26, "review_required": 101, "excluded": 137, "no_model": 221},
        "QC": {"curves": 674, "modelled": 190, "operational": 72, "review_required": 41, "excluded": 77, "no_model": 484},
    }
    assert status["counts"]["exclusion_reasons"] == {
        "invalid_zero_extrapolated_rounding": 6,
        "invalid_zero_in_fitted_range": 192,
        "juvenile_ratio_extreme_harmful": 16,
    }
    assert sum(status["counts"]["exclusion_reasons"].values()) == 214
    assert status["counts"]["review_reasons"] == {
        "bec_mismatch": 2,
        "group_fallback_gate": 91,
        "level_gate": 5,
        "model_misfit": 1,
        "no_matching_psp": 25,
        "review_flag": 18,
    }
    assert status["counts"]["qc_delay_flags"] == {
        "qc_young_delay_exaggerated": 115,
        "qc_young_delay_supported": 75,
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
                    "bec_mismatch",
                    "group_fallback_gate",
                    "level_gate",
                    "model_misfit",
                    "no_matching_psp",
                    "review_flag",
                }
            if curve["quality"] == "no_ratio_model" or record["coverage"] == "no_model":
                assert record["coverage"] == "no_model"
                assert record["disposition"] == "no_model"
                assert record["reason_code"] in {"no_ratio_model", "no_applicability_anchor"}
                assert record["qc_delay"] is None
                assert record["qc_hump"] is False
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
                assert record["reason"] != "operational with review flags"
    assert total == status["counts"]["totals"]["curves"]


def test_excluded_status_is_rendered_rather_than_hidden(status: dict) -> None:
    excluded = [
        record
        for code in ("BC", "QC")
        for record in status["provinces"][code]["curves"].values()
        if record["disposition"] == "excluded"
    ]
    assert len(excluded) == 214
    assert {record["reason_code"] for record in excluded} == {
        "invalid_zero_extrapolated_rounding",
        "invalid_zero_in_fitted_range",
        "juvenile_ratio_extreme_harmful",
    }
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "V2 STATUS: EXCLUDED — " in app
    assert "V2 STATUS: OPERATIONAL" in app
    assert "V2 STATUS: REVIEW REQUIRED" in app
    assert "V2 STATUS: NO MODEL" in app
    assert "REVIEW REQUIRED" in app
    assert "V2 REVIEW REQUIRED" in app
    assert "curve remains visible" in app
    assert "badge--yield-excluded" in app
    assert "V2 EXCLUDED" in app
    assert "badge--yield-no-model" in app
    assert "badge--yield-excluded" in css
    assert "badge--yield-no-model" in css
    assert 'id="yield-meta-status"' in html
    assert 'id="yield-meta-status-sub"' in html
    assert 'id="yield-meta-coverage"' in html
    assert 'id="yield-v2-release"' in html
    assert 'id="yield-v2-release-counts"' in html
    assert 'id="yield-v2-release-ws4"' in html
    assert '<details class="yield-basis-details" id="yield-basis-details">' in html
    assert 'id="yield-overlay-caption"' in html
    details = html[html.index('id="yield-basis-details"') : html.index('id="yield-v2-release-ws4"')]
    assert "open" not in details
    assert "Basis &amp; status" in details


def test_ws4_strict_diagnostic_is_available(status: dict) -> None:
    ws4 = status["ws4_119m"]
    assert ws4["status"] == "diagnostic_available"
    assert ws4["rerun_required"] is False
    assert ws4["national_holdout"] == "failed"
    assert ws4["v1_used"] is False
    assert ws4["source_mix"]["ws4_v2_area_share"] == pytest.approx(0.230704, abs=1e-9)
    assert ws4["source_mix"]["ws4_bcqc_core_v2_area_share"] == pytest.approx(0.023675, abs=1e-9)
    assert ws4["sustainable_delta_pct"] == pytest.approx(0.0503577495, abs=1e-9)
    assert ws4["operable_delta_pct"] == pytest.approx(-0.6615937424, abs=1e-9)
    assert ws4["shortfall_delta_pct"] == pytest.approx(14.9500779051, abs=1e-9)
    assert ws4["max_operable_delta_pct"] == pytest.approx(22.2918082651, abs=1e-9)
    assert ws4["osecan"] == {
        "sustainable_primary_matches": 7,
        "sustainable_positions": 7,
        "operable_primary_matches": 7,
        "operable_positions": 7,
        "operable_secondary_matches": 6,
        "official_unchanged": True,
    }
    assert ws4["operational_curves"] == 98
    assert ws4["review_required_curves"] == 142
    assert ws4["excluded_curves"] == 214
    assert ws4["no_model_curves"] == 705
    assert ws4["commits"]["ws4"] == "5034863"
    assert ws4["references"]["report"] == "docs/ws4-v2-operational-119m.md"
    assert ws4["references"]["audit_report"] == "tmp/v2_audit/REPORT.md"
    assert ws4["references"]["source_mix"] == "tmp/ws4_v2_operational/curve_source_mix.csv"
    app = APP_JS.read_text(encoding="utf-8")
    assert "Strict WS4 119 Mm3 diagnostic: " in app
    assert "sustainable " in app
    assert "operable " in app
    assert "shortfall " in app
    assert "not a national yield." in app
    assert "YIELD_V2_STATUS_PATH" in app


def test_status_copy_does_not_hardcode_the_audit_counts() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    for literal in ("98 operational", "142 review", "214 excluded", "705 no-model", "29.5", "+0.119", "-1.032", "+21.01"):
        assert literal not in app
    assert "'V2 ' + fmt(totals.operational, 0) + ' op / '" in app
    assert "review / '" in app
    assert "WS4 area · sustainable " in app
    assert "v1 experimental" not in app.lower()
    assert "yield-show-transformed" not in app
    assert "points.transformed" not in app
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    panel = html[html.index('id="yield-v2-release"') : html.index('id="yield-sane-note"')]
    for literal in ("98 operational", "142 review", "214 excluded", "705 no-model"):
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


def test_uid1023_is_model_misfit_review_required(status: dict) -> None:
    record = status["provinces"]["BC"]["curves"]["1023"]
    assert record["disposition"] == "review_required"
    assert record["reason_code"] == "model_misfit"
    assert "0 PICE.MAR points" in record["reason"]
    assert record["applicability"]["exact_species_points"] == 0
    assert record["applicability"]["v2_to_raw"] == pytest.approx(3.8454664342, abs=1e-9)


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
