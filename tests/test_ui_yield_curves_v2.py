"""Contract tests for the provisional BC/QC v2 yield-curve payload and UI."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import export_v2_curves_ui as exporter
from workflows.ui import export_yield_curves_ui as v1

BUNDLE = ROOT / "ui/public/data/yield_curves"
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"
STYLES_CSS = ROOT / "ui/styles.css"
PASS_DOMAINS = [
    "coastal",
    "coastal_spruce",
    "dry_interior",
    "moist_interior",
    "boreal_spruce_fir",
    "boreal_moss",
    "boreal_mixedwood_yellow",
    "temperate_hardwood",
]
FAIL_DOMAINS = ["coastal_fir", "boreal_lichen", "boreal_mixedwood_white"]
NO_MODEL_DOMAINS = ["boreal_mixedwood", "unknown"]
NOTE = (
    "v2 provisional — BC/QC core only. 8 domains pass, 3 fail, 2 no-model. "
    "Managed curves quarantined. Not a national yield."
)


@pytest.fixture(scope="module")
def payloads() -> dict[str, dict]:
    return {
        code: json.loads((BUNDLE / f"v2_{code.lower()}.json").read_text(encoding="utf-8"))
        for code in ("BC", "QC")
    }


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_payload_counts_match_the_reviewed_bc_qc_core(payloads: dict[str, dict]) -> None:
    expected = {
        "BC": {
            "count": 485,
            "with_operational_payload": 485,
            "without_operational_payload": 0,
            "with_ratio_model": 485,
            "without_ratio_model": 0,
            "ok": 229,
            "thin": 256,
            "fail": 0,
        },
        "QC": {
            "count": 674,
            "with_operational_payload": 156,
            "without_operational_payload": 518,
            "with_ratio_model": 156,
            "without_ratio_model": 518,
            "ok": 129,
            "thin": 27,
            "fail": 0,
        },
    }
    for code, payload in payloads.items():
        assert payload["schema_version"] == "yield-curves/v2/1"
        assert payload["artifact"] == "ui_yield_curves_v2_bc_qc"
        assert payload["province"] == code
        assert payload["provisional"] is True
        assert payload["ages"] == [1, 200]
        assert payload["modes"] == ["potential", "landscape"]
        assert payload["count"] == expected[code]["count"]
        assert len(payload["curves"]) == expected[code]["count"]
        assert payload["counts"]["with_operational_payload"] == expected[code]["with_operational_payload"]
        assert payload["counts"]["without_operational_payload"] == expected[code]["without_operational_payload"]
        assert payload["counts"]["with_ratio_model"] == expected[code]["with_ratio_model"]
        assert payload["counts"]["without_ratio_model"] == expected[code]["without_ratio_model"]
        assert payload["counts"]["quality"] == {
            "ok": expected[code]["ok"],
            "thin": expected[code]["thin"],
            "fail": expected[code]["fail"],
            "no_ratio_model": expected[code]["without_ratio_model"],
        }
        assert payload["domains"]["pass_domains"] == PASS_DOMAINS
        assert payload["domains"]["fail_domains"] == FAIL_DOMAINS
        assert payload["domains"]["no_model_domains"] == NO_MODEL_DOMAINS
        assert payload["metadata"]["core_commit"] == exporter.CORE_COMMIT
        assert payload["metadata"]["core_commit_short"] == "f7a1540"
        assert payload["metadata"]["note"] == NOTE
        assert "Managed" in payload["metadata"]["managed_quarantine"]
        assert payload["labels"]["provisional"] is True
        assert payload["labels"]["national_yield"] is False
        assert payload["labels"]["managed_basis_quarantined"] is True
        assert payload["labels"]["official_osecan_changed"] is False
        assert re.fullmatch(r"[0-9a-f]{64}", payload["hashes"]["curves_sha256"])


def test_curve_arrays_match_the_v1_curve_set_and_are_finite(payloads: dict[str, dict]) -> None:
    status = json.loads((BUNDLE / "v2_status.json").read_text(encoding="utf-8"))
    for code, payload in payloads.items():
        v1_payload = json.loads((BUNDLE / "province" / f"{code}.json").read_text(encoding="utf-8"))
        assert set(payload["curves"]) == set(v1_payload["curves"])
        assert len(payload["curves"]) == payload["count"]
        operational = {
            uid for uid, record in status["provinces"][code]["curves"].items()
            if record["disposition"] == "operational"
        }
        for uid, curve in payload["curves"].items():
            assert curve["curve_uid"] == int(uid)
            assert len(curve["raw"]) == 200
            assert all(isinstance(value, (int, float)) and value >= 0 for value in curve["raw"])
            assert curve["age_range"] == [1, 200]
            assert curve["quality"] in {"ok", "thin", "fail", "no_ratio_model"}
            if curve["quality"] == "no_ratio_model":
                assert curve["modes"] == []
                assert curve["v2_potential"] is None
                assert curve["v2_landscape"] is None
                assert curve["r100"] is None
                continue
            if code == "BC" and uid not in operational:
                assert curve["modes"] == [], uid
                assert curve["v2_potential"] is None, uid
                assert curve["v2_landscape"] is None, uid
                assert curve["r100"] is None, uid
                continue
            assert curve["modes"] == ["potential", "landscape"]
            assert len(curve["v2_potential"]) == 200
            assert len(curve["v2_landscape"]) == 200
            assert all(value >= 0 for value in curve["v2_potential"])
            assert all(value >= 0 for value in curve["v2_landscape"])
            assert curve["r100_potential"] > 0
            assert curve["r100_landscape"] > 0
            assert curve["anchor_age"] == 100
            assert curve["model_age_range"][0] >= 1
            assert curve["model_age_range"][1] <= 200
        # Raw arrays are the raw RSYC curve, not a v2 pass-through.
        for uid in list(payload["curves"])[:25]:
            raw = payload["curves"][uid]["raw"]
            v1_raw = v1_payload["curves"][uid]["raw"]
            assert raw == [point[1] for point in v1_raw]


def test_no_model_curves_are_flagged_not_passed_through(payloads: dict[str, dict]) -> None:
    for code, payload in payloads.items():
        no_model = [curve for curve in payload["curves"].values() if curve["quality"] == "no_ratio_model"]
        assert len(no_model) == payload["counts"]["without_ratio_model"]
        if code == "BC":
            assert payload["counts"]["without_ratio_model"] == 0
            assert no_model == []
            assert all(curve["modes"] == ["potential", "landscape"] for curve in payload["curves"].values())
            continue
        assert no_model
        for curve in no_model:
            assert curve["modes"] == []
            assert curve["v2_potential"] is None
            assert curve["v2_landscape"] is None
            assert curve["r100"] is None
            assert curve["raw"]
    # The explicit no-model domain counts stay reported instead of silently dropped.
    assert payloads["BC"]["domains"]["summary"]
    assert {
        row["domain"]
        for row in payloads["BC"]["domains"]["summary"]
        if row["models"] == []
    } == {"unknown"}


def test_index_and_manifest_carry_v2_hashes(
    payloads: dict[str, dict], index: dict, manifest: dict
) -> None:
    v2 = index["v2"]
    assert v2["artifact"] == "ui_yield_curves_v2_bc_qc"
    assert v2["provisional"] is True
    assert v2["core_commit"] == exporter.CORE_COMMIT
    assert v2["note"] == NOTE
    assert v2["counts"]["curves"] == 1159
    assert v2["counts"]["with_operational_payload"] == 641
    assert v2["counts"]["without_operational_payload"] == 518
    assert v2["counts"]["with_ratio_model"] == 641
    assert v2["counts"]["without_ratio_model"] == 518
    assert v2["domains"] == {
        "pass": PASS_DOMAINS,
        "fail": FAIL_DOMAINS,
        "no_model": NO_MODEL_DOMAINS,
    }
    assert manifest["v2"] == v2
    generated = {item["path"]: item for item in manifest["generated"]}
    for code, payload in payloads.items():
        path = BUNDLE / f"v2_{code.lower()}.json"
        record = generated[f"yield_curves/v2_{code.lower()}.json"]
        assert record["sha256"] == _sha256(path)
        assert record["curves"] == payload["count"]
        assert v2["provinces"][code]["sha256"] == _sha256(path)
        assert v2["provinces"][code]["count"] == payload["count"]
        assert v2["provinces"][code]["with_operational_payload_count"] == payload["counts"]["with_operational_payload"]
        assert v2["provinces"][code]["without_operational_payload_count"] == payload["counts"]["without_operational_payload"]
        assert v2["provinces"][code]["with_ratio_model_count"] == payload["counts"]["with_ratio_model"]
        assert v2["provinces"][code]["without_ratio_model_count"] == payload["counts"]["without_ratio_model"]
    checks = {check["name"]: check for check in index["validation"]["checks"]}
    assert checks["v2_provisional_bc_qc"]["ok"] is True
    assert index["validation"]["ok"] is True


def test_export_check_is_not_stale(payloads: dict[str, dict]) -> None:
    """The committed BC payload must still be the 37-TSA source, not the old fallback."""
    builder_path = ROOT / "scripts/build_bc485_portal_bundle.py"
    spec = importlib.util.spec_from_file_location("build_bc485_portal_bundle_v2_test", builder_path)
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    source_path, source = builder.select_source()
    assert source_path.name == "v2_bc_485_tsa37.json"
    assert source["summary"]["missing"] == 0
    assert source["summary"]["curves"] == 485
    assert len(source["summary"]["sheet_paths"]) == 25
    curves = builder.parse_curve_arrays(source, builder.load_json(builder.PROVINCE))
    rebuilt = builder.build_v2_bc(curves, source_path, source)
    committed_bc = payloads["BC"]
    assert committed_bc["curves"] == rebuilt["curves"]
    assert committed_bc["counts"] == rebuilt["counts"]
    assert committed_bc["metadata"]["bc485"]["source"] == "tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.json"
    assert committed_bc["counts"]["with_operational_payload"] == 485
    assert committed_bc["counts"]["without_ratio_model"] == 0
    assert len(committed_bc["curves"]) == 485

    committed_qc = payloads["QC"]
    assert committed_qc["counts"]["curves"] == 674
    assert committed_qc["counts"]["with_operational_payload"] == 156
    assert committed_qc["counts"]["with_ratio_model"] == 156
    assert committed_qc["counts"]["without_ratio_model"] == 518
    assert len(committed_qc["curves"]) == 674


def test_ui_wires_v2_toggle_mode_lines_and_no_model_message() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    panel = html[html.index('id="panel-yield-curves"') : html.index('id="panel-zones"')]
    for control in (
        'id="yield-show-v2"',
        'id="yield-v2-mode-fieldset"',
        'name="yield-v2-mode"',
        'value="potential" checked',
        'value="landscape"',
        'id="yield-key-hint"',
        'id="yield-v2-note"',
        'id="yield-v2-status"',
        'id="yield-meta-v2"',
        'id="yield-meta-v2-sub"',
    ):
        assert control in panel
    assert "V2 provisional" in panel
    assert "↑/↓ switch curve" in panel
    assert v1.V2_ARTIFACT not in panel
    assert "v2 provisional — BC/QC core only" not in panel
    assert "No v2 model for this curve" not in panel

    assert "YIELD_V2_ARTIFACT = 'ui_yield_curves_v2_bc_qc'" in app
    assert "function validateYieldV2Summary(" in app
    assert "function validateYieldV2Payload(" in app
    assert "async function loadYieldV2(" in app
    assert "function yieldV2Selection(" in app
    assert "function updateYieldV2Notes(" in app
    assert "function stepYieldCurve(" in app
    assert "function isYieldTextTarget(" in app
    assert "event.key !== 'ArrowUp' && event.key !== 'ArrowDown'" in app
    assert "isYieldTextTarget(document.activeElement)" in app
    assert "tag === 'SELECT'" in app
    assert "tag === 'INPUT'" in app
    assert "tag === 'TEXTAREA'" in app
    assert "tag === 'BUTTON'" in app
    assert "isContentEditable" in app
    assert "% curves.length" in app
    assert "announce(" in app[app.index("function stepYieldCurve"):]
    assert "'No v2 model for this curve (domain/no_ratio_model)'" in app
    assert "badge--yield-provisional" in app
    assert "V2 potential (provisional)" in app
    assert "V2 landscape (provisional)" in app
    assert "lineStyle: { color: '#2f6fb0', width: 2.3, type: 'dotted' }" in app
    assert "yieldV2Selection(meta)" in app
    assert "updateYieldV2Notes(v2)" in app
    assert "renderYieldChart(meta, points, psp, nfi, scanfi, v2, sane)" in app
    assert "yc.index.v2.note" in app
    assert ".yield-v2-note" in css
    assert ".badge--yield-provisional" in css
    assert ".yield-key-hint" in css


def test_no_curve_volumes_are_hardcoded_in_the_ui(payloads: dict[str, dict]) -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    for payload in payloads.values():
        uid = next(iter(payload["curves"]))
        assert '"' + uid + '"' not in app
        assert '"' + uid + '"' not in html
    assert '"v2_potential":[' not in app
    assert '"v2_landscape":[' not in app
    assert "297" not in app
    assert "190" not in app


def test_header_and_footer_release_chips_are_publication_driven() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert 'id="header-release"' in html
    assert 'id="footer-release"' in html
    assert "Release: loading…" in html
    assert "window.CLEWS_PUBLICATION" in app
    assert "function renderReleaseBadge()" in app
    assert "$('header-release')" in app
    assert "$('footer-release')" in app
    assert "dev build · no static release" in app
    assert "Development build · no static release" in app
    assert ".release-chip" in css
    assert "white-space: nowrap" in css[css.index(".release-chip"):css.index(".provisional-banner")]
