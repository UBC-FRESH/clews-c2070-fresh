"""Contract tests for the per-curve cloud-fit / BEC-match display flags."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import build_cloud_fit_flags as builder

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
def payload() -> dict:
    return json.loads((BUNDLE / "cloud_fit_bc.json").read_text(encoding="utf-8"))


def test_cloud_fit_payload_counts_hashes_and_summary(
    payload: dict, index: dict, manifest: dict
) -> None:
    assert payload["schema_version"] == "yield-curves/cloud-fit/1"
    assert payload["artifact"] == "ui_yield_curves_cloud_fit_bc_v1"
    assert payload["province"] == "BC"
    assert payload["count"] == len(payload["curves"]) == 116
    counts = payload["metadata"]["counts"]
    assert counts["group_mismatch"] == 38
    assert counts["assessed"] == 54
    assert counts["tile_fit"] == {
        "good": 17,
        "mixed": 11,
        "poor": 26,
        "not_assessed": 62,
    }
    assert counts["bec_match"] == {"high": 45, "mixed": 8, "low": 6, "not_assessed": 57}
    assert counts["species_match"] == {"exact": 87, "group": 29}
    assert counts["poor"] == 26
    summary = index["cloud_fit"]
    assert summary["path"] == "yield_curves/cloud_fit_bc.json"
    assert summary["count"] == 116
    assert summary["group_mismatch"] == 38
    assert summary["tile_fit"] == counts["tile_fit"]
    assert summary["sha256"] == _sha256(BUNDLE / "cloud_fit_bc.json")
    assert manifest["cloud_fit"] == summary
    generated = {item["path"]: item for item in manifest["generated"]}
    assert generated["yield_curves/cloud_fit_bc.json"]["sha256"] == summary["sha256"]


def test_all_38_group_mismatches_use_the_v2_group_not_the_index_group(
    payload: dict,
) -> None:
    mismatches = [
        record for record in payload["curves"].values() if record["group_mismatch"]
    ]
    assert len(mismatches) == 38
    assert {record["index_group"] for record in mismatches} == {"fir", "spruce"}
    assert {record["v2_group"] for record in mismatches} == {
        "conifer_mixed",
        "spruce_fir",
    }
    for record in mismatches:
        assert record["group_agrees"] is False
        assert record["v2_group"] != record["index_group"]
        assert record["psp_groups"] == builder.BC_GROUP_TO_PSP[record["v2_group"]]
        assert record["psp_selection"].startswith("v2_")
        # No silent index-group selection for any known mismatch.
        assert record["psp_groups"] != [record["index_group"]]
    by_group: dict[tuple[str, str], int] = {}
    for record in mismatches:
        key = (record["index_group"], record["v2_group"])
        by_group[key] = by_group.get(key, 0) + 1
    assert by_group == {
        ("fir", "conifer_mixed"): 15,
        ("fir", "spruce_fir"): 11,
        ("spruce", "spruce_fir"): 12,
    }


def test_psp_filter_uses_v2_fields_and_labels_fallbacks() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    assert "function yieldPspFilterForCurve(meta, summary)" in app
    assert "meta.v2_group" in app
    assert "meta.v2_species" in app
    assert "v2 species " in app
    assert "v2 group " in app
    assert "index species_group" in app
    assert "documented index group fallback" in app
    assert "exact match" in app
    assert "group fallback" in app
    assert "yieldPspGroupsForCurve(meta, summary)" in app
    # The QC PEP path uses the same v2-group filter, not a BC-only branch.
    assert "function yieldV2PspGroups(province, group)" in app
    assert "if (province === 'QC')" in app
    assert "['intolerant_hardwood', 'tolerant_hardwood']" in app


def test_tile_fit_and_bec_flags_are_wired_in_metadata() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert 'id="yield-meta-fit"' in html
    assert 'id="yield-meta-fit-sub"' in html
    assert "tile fit: not assessed" in app
    assert "tile fit: ' + yieldFlagLabel(cloud.tile_fit)" in app
    assert "BEC match " in app
    assert "species ' + cloud.species_match" in app
    assert "badge--yield-fit-poor" in app
    assert "badge--yield-fit-poor" in css
    assert "badge--yield-fit-low" in css
    assert "tile fit poor" in app
    assert "cloud_fit" in app
    assert "yieldCloudFitSummary(code)" in app
    assert "loadYieldCloudFit(code)" in app
    assert "cloud_fit_bc.json" not in app
    assert "cloud_fit_bc.json" not in html


def test_curves_without_cloud_data_show_not_assessed(payload: dict) -> None:
    not_assessed = [
        record for record in payload["curves"].values()
        if record["tile_fit"] == "not_assessed"
    ]
    assert len(not_assessed) == 62
    assert all(record["cloud_assessed"] is False for record in not_assessed)
    assert "tile fit: not assessed" in APP_JS.read_text(encoding="utf-8")


def test_builder_check_matches_committed_payload() -> None:
    result = builder.check_bundle(ROOT, BUNDLE)
    assert result["ok"] is True
    assert result["count"] == 116
    assert result["counts"]["group_mismatch"] == 38
