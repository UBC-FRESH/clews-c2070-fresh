"""Contract tests for the BC/QC empirical V_sane anchor payload and UI."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import build_v_sane_anchors as builder

BUNDLE = ROOT / "ui/public/data/yield_curves"
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"
STYLES_CSS = ROOT / "ui/styles.css"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def payloads() -> dict[str, dict]:
    return {
        code: json.loads((BUNDLE / f"sane_{code.lower()}.json").read_text(encoding="utf-8"))
        for code in ("BC", "QC")
    }


def test_payload_counts_hashes_and_index_summary(
    payloads: dict[str, dict], index: dict, manifest: dict
) -> None:
    expected = {"BC": 71, "QC": 19}
    assert index["sane"]["schema_version"] == "yield-curves/sane/1"
    assert index["sane"]["artifact"] == "ui_yield_curves_v_sane_bc_qc_v1"
    assert index["sane"]["default_visible"] is False
    assert set(index["sane"]["provinces"]) == {"BC", "QC"}
    assert index["sane"]["counts"] == {"anchors": 90, "mapped_curves": 739}
    assert manifest["sane"] == index["sane"]
    generated = {item["path"]: item for item in manifest["generated"]}
    for code, payload in payloads.items():
        filename = f"sane_{code.lower()}.json"
        summary = index["sane"]["provinces"][code]
        assert payload["schema_version"] == "yield-curves/sane/1"
        assert payload["artifact"] == "ui_yield_curves_v_sane_bc_qc_v1"
        assert payload["province"] == code
        assert payload["count"] == expected[code] == len(payload["anchors"])
        assert summary["path"] == f"yield_curves/{filename}"
        assert summary["count"] == expected[code]
        assert summary["sha256"] == _sha256(BUNDLE / filename)
        assert generated[f"yield_curves/{filename}"]["sha256"] == summary["sha256"]
        assert payload["metadata"]["not_production"] is True
        assert payload["metadata"]["caveats"]


def test_every_anchor_is_two_hundred_ages_and_declares_its_basis(
    payloads: dict[str, dict],
) -> None:
    for code, payload in payloads.items():
        assert payload["ages"] == [1, 200]
        assert payload["volume_basis"] == "total"
        for anchor in payload["anchors"]:
            assert anchor["ages"] == list(range(1, 201))
            assert len(anchor["v_sane"]) == 200
            assert all(value >= 0 for value in anchor["v_sane"])
            assert anchor["domain_level"] is True
            assert anchor["volume_basis"] == "total"
            assert anchor["source"] in {"FAIB PSP", "QC PEP"}
            assert anchor["age_definition"]
            assert anchor["coefficients"]
            assert anchor["quality"] in {"ok", "monotone", "thin", "unstable", "flagged"}
            assert anchor["line_style"] in {"solid", "dashed"}
            assert 1 <= anchor["peak_age"] <= 200
            assert 1 <= anchor["cmai_age"] <= 200
            assert anchor["observed"]
            for bin_row in anchor["observed"]:
                assert bin_row["p25"] <= bin_row["median"] <= bin_row["p75"]
                assert bin_row["n"] >= 1
                assert bin_row["iqr"] >= 0


def test_key_anchor_mapping_and_domain_level_contract(payloads: dict[str, dict]) -> None:
    bc = {anchor["anchor_id"]: anchor for anchor in payloads["BC"]["anchors"]}
    idf = bc["BC|zone_group|IDF|conifer_mixed|total"]
    assert idf["domain"] == "IDF"
    assert idf["group"] == "conifer_mixed"
    assert idf["domain_level"] is True
    assert idf["portal"]["matched_curve_uids"]
    assert "H4" in idf["portal"]["matched_tiles"]
    assert idf["portal"]["priority"] == 2

    qc = {anchor["anchor_id"]: anchor for anchor in payloads["QC"]["anchors"]}
    spruce = qc["QC|group|spruce_fir|ALL|total"]
    assert spruce["portal"]["portal_groups"] == ["fir", "spruce"]
    assert len(spruce["portal"]["matched_curve_uids"]) == 268
    hardwood = qc["QC|group|intolerant_hardwood|ALL|total"]
    assert hardwood["portal"]["portal_groups"] == ["deciduous"]
    assert len(hardwood["portal"]["matched_curve_uids"]) == 93
    cedar = qc["QC|group|cedar|ALL|total"]
    assert cedar["portal"]["matched_curve_uids"] == []
    assert cedar["thin"] is True
    assert cedar["line_style"] == "dashed"


def test_no_anchor_curve_exists_in_portal_mapping(payloads: dict[str, dict], index: dict) -> None:
    matched = {
        int(uid)
        for payload in payloads.values()
        for anchor in payload["anchors"]
        for uid in anchor["portal"]["matched_curve_uids"]
    }
    qc_pine = [
        curve["curve_uid"]
        for curve in index["curves"]
        if curve["province"] == "QC" and curve["species_group"] == "pine"
    ]
    assert qc_pine
    assert not (set(qc_pine) & matched)
    assert "No V_sane anchor for this curve" in APP_JS.read_text(encoding="utf-8")


def test_toggle_defaults_off_and_is_bc_qc_only() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "showSane: false" in app
    assert 'id="yield-show-sane"' in html
    assert html.count('id="yield-show-sane"') == 1
    assert "function updateYieldSaneControls()" in app
    assert "V_sane anchors are available for BC and QC only." in app
    assert "yield-sane-toggle" in css
    assert "yield-show-sane" in app
    assert "validateYieldSaneSummary(index)" in app
    assert "validateYieldSanePayload(data, summary)" in app


def test_cmai_marker_and_line_style_are_wired() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    assert "id: 'v_sane'" in app
    assert "saneAnchor.line_style === 'dashed' ? 'dashed' : 'solid'" in app
    assert "id: 'v_sane_cmai'" in app
    assert "symbol: 'triangle'" in app
    assert "id: 'v_sane_obs'" in app
    assert "id: 'v_sane_iqr'" in app
    assert "V_sane anchor (" in app
    assert "fitted to ' + saneAnchor.source + ' cross-section; not production" in app
    assert "yield_meta_sane" not in app
    assert 'id="yield-meta-sane"' in INDEX_HTML.read_text(encoding="utf-8")


def test_payloads_are_not_hardcoded_in_the_app_or_html() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "sane_bc.json" not in app
    assert "sane_qc.json" not in app
    assert "sane_bc.json" not in html
    assert "sane_qc.json" not in html
    assert "yieldSaneProvinceSummary(code)" in app
    assert "loadYieldSane(yc.province)" in app
    assert "summary.path" in app


def test_builder_check_matches_committed_payloads() -> None:
    result = builder.check_bundle(ROOT, BUNDLE)
    assert result["ok"] is True
    assert result["provinces"]["BC"]["anchors"] == 71
    assert result["provinces"]["QC"]["anchors"] == 19
