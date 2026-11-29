"""Contract tests for the QC observed/pixel clouds and the V100 anchor UI."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import export_qc_pep_ui as pep_exporter
from workflows.ui import export_yield_curves_ui as exporter

BUNDLE = ROOT / "ui/public/data/yield_curves"
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def psp_qc() -> dict:
    return json.loads((BUNDLE / "psp_qc.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def nfi_qc() -> dict:
    return json.loads((BUNDLE / "nfi_knn_qc.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def scanfi_qc() -> dict:
    return json.loads((BUNDLE / "scanfi_2025_qc.json").read_text(encoding="utf-8"))


def test_qc_payload_paths_counts_and_hashes(index: dict, manifest: dict) -> None:
    expected = {
        "psp_qc": ("psp_qc.json", 8602, 56),
        "nfi_knn_qc": ("nfi_knn_qc.json", 14502, 90),
        "scanfi_2025_qc": ("scanfi_2025_qc.json", 17733, 88),
    }
    for key, (filename, count, tiles) in expected.items():
        summary = index[key]
        assert summary["province"] == "QC"
        assert summary["path"] == f"yield_curves/{filename}"
        assert summary["count"] == count
        assert summary["tile_count"] == tiles
        assert summary["sha256"] == _sha256(BUNDLE / filename)
        assert manifest[key] == summary
        generated = {item["path"]: item for item in manifest["generated"]}
        assert generated[f"yield_curves/{filename}"]["sha256"] == summary["sha256"]
    codes = {summary["province"] for summary in index["overlays"]["psp"]}
    assert codes == {"BC", "QC"}
    assert {summary["province"] for summary in index["overlays"]["scanfi_2025"]} == {"BC", "QC"}
    assert {summary["province"] for summary in index["overlays"]["nfi_knn"]} == {"BC", "QC"}


def test_qc_pep_sampling_tile_filter_and_basis(psp_qc: dict) -> None:
    assert psp_qc["province"] == "QC"
    assert psp_qc["labels"]["observed"] is True
    assert psp_qc["license"] == "CC BY 4.0"
    assert "core height" in psp_qc["age_definition"].lower()
    assert "taper-integrated" in psp_qc["basis"].lower()
    assert psp_qc["count"] == len(psp_qc["points"])
    assert psp_qc["count"] <= psp_qc["eligible_rows"]
    assert psp_qc["tile_count"] == len(psp_qc["tiles"]) == 56
    strata: dict[tuple[str, int], int] = {}
    tile_ids = {tile["tile_id"] for tile in psp_qc["tiles"]}
    for point in psp_qc["points"]:
        assert point["tile_id"] in tile_ids
        assert 1 <= point["age"] <= 250
        assert point["volume_total"] >= 0
        if point["volume_merch"] is not None:
            assert 0 <= point["volume_merch"] <= point["volume_total"] + 1e-6
        key = (point["tile_id"], int((point["age"] - 1) // 10))
        strata[key] = strata.get(key, 0) + 1
    assert max(strata.values()) <= 12
    assert tile_ids


def test_qc_cloud_basis_labels(nfi_qc: dict, scanfi_qc: dict) -> None:
    assert nfi_qc["labels"]["observed"] is False
    assert nfi_qc["landcover"]["threshold_pct"] == 25
    assert all(point["forest"] is True for point in nfi_qc["points"])
    assert "leading-species age" in nfi_qc["basis_note"]
    assert "dead/decayed" in nfi_qc["basis_note"]
    assert nfi_qc["province"] == "QC"
    assert scanfi_qc["model"]["caps"] is True
    assert "invert" in scanfi_qc["basis_note"].lower()
    assert scanfi_qc["province"] == "QC"
    assert all(point["vol_total"] >= point["vol_merch"] for point in scanfi_qc["points"])


def test_qc_toggles_are_province_driven_not_bc_hardcoded() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "function yieldOverlaySummary(kind, code)" in app
    assert "yieldOverlaySummary('psp', yc.province)" in app
    assert "yieldOverlaySummary('scanfi_2025', yc.province)" in app
    assert "yieldOverlaySummary('nfi_knn', yc.province)" in app
    assert "yc.index.psp.province" not in app
    assert "yc.index.scanfi_2025.province" not in app
    assert "yc.index.nfi_knn.province" not in app
    assert 'id="yield-psp-label"' in html
    assert 'id="yield-overlay-note"' in html
    assert "PSP/PEP observations are not available" in app
    assert "v1 experimental (not validated)" not in html
    assert "yield-show-transformed" not in html
    assert 'id="yield-basis-details"' in html
    assert "Basis &amp; status" in html
    assert "V100 anchor" in html
    assert "v2_anchor" in app
    assert "No v2 model" in app


def test_v2_anchor_ratio_matches_r100() -> None:
    tolerance_rounded = 0.002
    checked = 0
    for province in ("bc", "qc"):
        payload = json.loads((BUNDLE / f"v2_{province}.json").read_text(encoding="utf-8"))
        for uid, curve in payload["curves"].items():
            if curve["quality"] == "no_ratio_model" or not curve["modes"]:
                assert curve["r100"] is None
                continue
            checked += 1
            assert curve["anchor_age"] == 100
            # The stored anchor_ratio is the potential-mode R100.  Landscape is
            # a separate domain-level ratio and may differ.
            assert abs(curve["anchor_ratio"] - curve["r100_potential"]) <= 1e-9
            raw100 = curve["raw"][99]
            for key, ratio_key in (
                ("v2_potential", "r100_potential"),
                ("v2_landscape", "r100_landscape"),
            ):
                rounded_ratio = curve[key][99] / raw100
                assert math.isclose(
                    rounded_ratio,
                    curve[ratio_key],
                    rel_tol=0,
                    abs_tol=tolerance_rounded,
                ), f"{uid} {key} drifts from {ratio_key} beyond the 0.1 rounding tolerance"
    assert checked == 500


def test_qc_pep_exporter_check() -> None:
    result = pep_exporter.check_bundle(ROOT, BUNDLE)
    assert result["ok"] is True
    assert result["points"] == 8602
    assert result["tiles"] == 56
