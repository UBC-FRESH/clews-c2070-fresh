"""Contract tests for the BC NFI kNN 2011 pixel overlay and its export."""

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

from workflows.ui import export_nfi_knn_ui as exporter

BUNDLE = ROOT / "ui/public/data/yield_curves"
PAYLOAD = BUNDLE / exporter.OUTPUT_FILE
INDEX = BUNDLE / "index.json"
MANIFEST = BUNDLE / "manifest.json"
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"
STYLES_CSS = ROOT / "ui/styles.css"


@pytest.fixture(scope="module")
def payload() -> dict:
    return json.loads(PAYLOAD.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_payload_is_nfi_knn_2011_bc(payload: dict) -> None:
    assert payload["schema_version"] == "yield-curves/1"
    assert payload["artifact"] == "ui_yield_curves_nfi_knn_bc_v1"
    assert payload["province"] == "BC"
    assert payload["species"] == "all species"
    assert payload["vintage"] == 2011
    assert payload["resolution_m"] == 250
    assert payload["basis"]["plotted"] == "total"
    assert payload["basis"]["volume_units"] == "m3/ha"
    assert payload["basis"]["age_units"] == "years"
    assert "2011" in payload["basis_note"]
    assert "2001" not in payload["basis_note"]
    assert "forest-masked" in payload["basis_note"]
    assert "leading-species age" in payload["basis_note"]
    assert "dead/decayed" in payload["basis_note"]
    assert "Not SCANFI 2025 age and not PSP" in payload["basis_note"]
    assert payload["labels"] == {
        "observed": False,
        "model_estimate": True,
        "policy_grade": False,
        "national_claim": False,
        "species_specific": False,
    }
    assert payload["crs"]["tiles"] == "EPSG:3978"
    assert payload["crs"]["raster"] == "NAD_1983_Canada_Lambert"
    assert payload["nodata"] == float(exporter.NODATA)
    assert payload["sample"]["seed"] == 20261128
    assert payload["sample"]["per_stratum"] == 12
    assert payload["sample"]["scheme"] == "stratified tile_id x 10-year age bin"

    quotes = {quote["field"]: quote for quote in payload["metadata_quotes"]}
    assert quotes["vintage"]["value"] == "2011"
    assert quotes["volume_total"]["units"] == "m3/ha"
    assert quotes["volume_merch"]["units"] == "m3/ha"
    assert quotes["age"]["units"] == "years"
    assert "2011" in quotes["nodata"]["source"] or "GeoTIFF" in quotes["nodata"]["source"]


def test_payload_counts_ages_tiles_and_volumes(payload: dict) -> None:
    points = payload["points"]
    tiles = payload["tiles"]
    strata = payload["strata"]
    assert payload["count"] == len(points) > 10000
    assert payload["tile_count"] == len(tiles) == 63
    assert payload["bc_tile_count"] == 65
    assert payload["valid_pixel_count"] >= payload["count"]
    assert payload["unmasked_valid_pixel_count"] >= payload["valid_pixel_count"]
    assert payload["unmasked_valid_pixel_count"] == (
        payload["valid_pixel_count"] + payload["excluded_nonforest_pixel_count"]
    )
    assert payload["ages"][0] >= 1
    assert payload["ages"][1] <= 250
    assert payload["ages"][1] > payload["ages"][0]

    tile_counts: dict[str, int] = {}
    for point in points:
        assert 1 <= point["age"] <= 250
        assert math.isfinite(point["age"])
        assert math.isfinite(point["vol_total"]) and point["vol_total"] >= 0
        assert math.isfinite(point["vol_merch"]) and point["vol_merch"] >= 0
        assert isinstance(point["vol_total"], float)
        assert isinstance(point["vol_merch"], float)
        assert point["forest"] is True
        assert 25.0 <= point["treed_pct"] <= 100.0
        assert isinstance(point["row"], int) and point["row"] >= 0
        assert isinstance(point["col"], int) and point["col"] >= 0
        assert point["row"] < 19200 and point["col"] < 22800
        assert math.isfinite(point["x"]) and math.isfinite(point["y"])
        tile_counts[point["tile_id"]] = tile_counts.get(point["tile_id"], 0) + 1

    assert sum(tile_counts.values()) == payload["count"]
    for tile in tiles:
        assert tile["count"] == tile_counts[tile["tile_id"]]
        assert tile["count"] <= tile["valid_pixels"]

    sampled = 0
    for stratum in strata:
        assert 0 <= stratum["sampled_points"] <= 12
        assert stratum["sampled_points"] <= stratum["available_pixels"]
        sampled += stratum["sampled_points"]
    assert sampled == payload["count"]


def test_forest_mask_metadata_is_explicit(payload: dict) -> None:
    landcover = payload["landcover"]
    assert landcover["source"] == exporter.LANDCOVER_TIF.removesuffix(".tif")
    assert landcover["field"] == "VegTreed"
    assert landcover["threshold_pct"] == 25.0
    assert "Beaudoin" in landcover["threshold_basis"]
    assert "VegTreed >= 25%" in landcover["mask"]
    assert landcover["forest_valid_pixel_count"] == payload["valid_pixel_count"]
    assert landcover["excluded_nonforest_pixel_count"] == payload["excluded_nonforest_pixel_count"]
    assert landcover["unmasked_valid_pixel_count"] == payload["unmasked_valid_pixel_count"]
    assert isinstance(landcover["strata_emptied_by_mask"], list)
    assert all(
        item["unmasked_available_pixels"] > 0
        for item in landcover["strata_emptied_by_mask"]
    )


def test_total_and_merchantable_are_separate(payload: dict) -> None:
    points = payload["points"]
    assert all("vol_total" in point and "vol_merch" in point for point in points)
    assert all("volume" not in point for point in points)
    assert any(point["vol_merch"] < point["vol_total"] for point in points)
    assert any(point["vol_total"] > 0 for point in points)


def test_payload_lifetime_metadata_and_hashes(payload: dict) -> None:
    hashes = payload["source_hashes"]
    for name in exporter.RASTER_MEMBERS:
        assert name in hashes
        assert len(hashes[name]["sha256"]) == 64
        assert hashes[name]["bytes"] > 0
    assert hashes[exporter.AGE_TIF]["bytes"] == 259251529
    assert hashes[exporter.TOTAL_TIF]["bytes"] == 277306021
    assert hashes[exporter.MERCH_TIF]["bytes"] == 257370377
    assert hashes[exporter.LANDCOVER_TIF]["bytes"] == 146249351
    assert hashes[exporter.LANDCOVER_TIF]["sha256"] == (
        "a2e45ad684d92edc7d7a234f5ccf125dbf2d7a110253270b6f17fb844523ced1"
    )
    assert all(
        "Structure_Stand_Age_v1" in name
        or "Volume_Total_v1" in name
        or "Volume_Merch_v1" in name
        or "LandCover_VegTreed_v1" in name
        for name in exporter.RASTER_MEMBERS
    )


def test_index_and_manifest_carry_the_payload_hash(
    payload: dict, index: dict, manifest: dict
) -> None:
    digest = _sha256(PAYLOAD)
    summary = index["nfi_knn"]
    assert summary["path"] == "yield_curves/nfi_knn_bc.json"
    assert summary["sha256"] == digest
    assert summary["count"] == payload["count"]
    assert summary["tile_count"] == payload["tile_count"]
    assert summary["vintage"] == 2011
    assert summary["resolution_m"] == 250
    assert summary["basis"]["plotted"] == "total"
    assert summary["basis_note"] == payload["basis_note"]
    assert summary["landcover"] == payload["landcover"]
    assert summary["excluded_nonforest_pixel_count"] == payload[
        "excluded_nonforest_pixel_count"
    ]

    generated = {item["path"]: item for item in manifest["generated"]}
    record = generated["yield_curves/nfi_knn_bc.json"]
    assert record["sha256"] == digest
    assert record["bytes"] == PAYLOAD.stat().st_size
    assert record["points"] == payload["count"]
    assert manifest["nfi_knn"] == summary


def test_nfi_toggle_tile_filter_and_tooltip_are_wired() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert 'id="yield-show-nfi"' in html
    assert "NFI kNN pixels" in html
    assert 'id="yield-nfi-notes"' in html
    assert 'id="yield-nfi-basis"' in html
    assert "NFI kNN 250 m, 2011" in html
    assert "forest-masked" in html
    assert "VegTreed" in html
    assert "showNfiKnn: false" in app
    assert "yield-show-nfi" in app
    assert "loadJSON(yc.index.nfi_knn.path)" in app
    assert "function validateYieldNfi(data)" in app
    assert "function yieldNfiSelection(meta)" in app
    assert "yc.nfiByTile.get(meta.tile_id)" in app
    assert "id: 'nfi_knn'" in app
    assert "NFI kNN 2011 pixels" in app
    assert "point.vol_total" in app
    assert "point.vol_merch" in app
    assert "point.forest" in app
    assert "point.treed_pct" in app
    assert "NFI kNN 2011 pixels are only available for BC" in app
    assert "No NFI kNN pixels in tile" in app
    assert "yield-knn-notes" in css
    assert "chart-tip-nfi" in css
    assert "yield_curves/nfi_knn_bc.json" not in app
    assert "17599" not in app and "17,599" not in html


def test_export_regenerates_when_rasters_are_available() -> None:
    raster_dir = exporter._resolve_raster_dir(ROOT, None)
    if raster_dir is None:
        pytest.skip("2011 NFI kNN rasters are not materialized")
    result = exporter.check_bundle(ROOT, BUNDLE)
    assert result["ok"] is True
    assert result["regenerated"] is True
    assert result["points"] == 16897
    assert result["tiles"] == 63
