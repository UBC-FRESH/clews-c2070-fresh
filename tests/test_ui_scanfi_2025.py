"""Contract tests for the BC SCANFI 2025 inverted stem-volume overlay."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.national.biomass import scanfi_inversion
from workflows.ui import export_scanfi_2025_ui as exporter

BUNDLE = ROOT / "ui/public/data/yield_curves"
PAYLOAD = BUNDLE / exporter.OUTPUT_FILE
INDEX = BUNDLE / "index.json"
MANIFEST = BUNDLE / "manifest.json"
SAMPLE = ROOT / exporter.SAMPLE_FILE
VALIDATION = ROOT / exporter.VALIDATION_FILE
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


def test_payload_is_scanfi_2025_bc_inversion(payload: dict) -> None:
    assert payload["schema_version"] == "yield-curves/1"
    assert payload["artifact"] == "ui_yield_curves_scanfi_2025_bc_v1"
    assert payload["province"] == "BC"
    assert payload["source"].startswith("SCANFI v2 2025")
    assert payload["vintage"] == 2025
    assert payload["resolution_m"] == 30
    assert payload["model"]["name"] == "Boudewyn et al. (2007) v2b"
    assert payload["model"]["caps"] is True
    assert payload["model"]["bounds_m3ha"] == [0.0, 2000.0]
    assert payload["basis"]["plotted"] == "total"
    assert payload["basis"]["volume_units"] == "m3/ha"
    assert payload["basis"]["species_share_units"] == "percent"
    assert payload["basis_note"] == exporter.BASIS_NOTE
    assert payload["knn_caveat"] == exporter.KNN_CAVEAT
    assert payload["labels"] == {
        "observed": False,
        "model_estimate": True,
        "measured_volume": False,
        "policy_grade": False,
        "national_claim": False,
        "species_specific": True,
    }


def test_payload_counts_no_nan_and_separated_bases(payload: dict) -> None:
    points = payload["points"]
    assert payload["count"] == len(points) > 18000
    assert payload["tile_count"] == len(payload["tiles"]) == 63
    assert payload["counts"]["input_rows"] == payload["count"] + payload["counts"]["unknown_ecozone"] + payload["counts"]["non_converged"]
    assert payload["counts"]["converged"] == payload["count"]
    assert payload["counts"]["non_converged"] == 1
    assert payload["counts"]["unknown_ecozone"] == 15
    assert payload["counts"]["unmapped_species"] == 0
    assert payload["counts"]["mixed"] > 0
    assert payload["counts"]["species_unknown"] == 0

    tiles = {tile["tile_id"]: tile["count"] for tile in payload["tiles"]}
    seen = 0
    for point in points:
        assert 1 <= point["age"] <= 250
        assert math.isfinite(point["biomass_t_ha"]) and point["biomass_t_ha"] > 0
        assert math.isfinite(point["vol_total"]) and point["vol_total"] >= 0
        assert math.isfinite(point["vol_merch"]) and point["vol_merch"] >= 0
        assert point["vol_total"] >= point["vol_merch"]
        assert isinstance(point["vol_total"], float)
        assert isinstance(point["vol_merch"], float)
        assert 0 <= point["species_share"] <= 100
        assert point["mixed"] is (point["species_share"] < 50)
        assert isinstance(point["ecozone_code"], int) and 1 <= point["ecozone_code"] <= 15
        assert math.isfinite(point["x"]) and math.isfinite(point["y"])
        tiles[point["tile_id"]] -= 1
        seen += 1
    assert seen == payload["count"]
    assert all(value == 0 for value in tiles.values())
    assert any(point["vol_merch"] < point["vol_total"] for point in points)


def test_species_and_ecozone_mappings_are_explicit(payload: dict) -> None:
    mapping = payload["species_mapping"]
    assert mapping["broadleaf"]["code"] == "GENH.SPP"
    assert "generic hardwood" in mapping["broadleaf"]["note"].lower()
    assert mapping["otherConiferous"]["code"] == "GENC.SPP"
    assert "generic conifer" in mapping["otherConiferous"]["note"].lower()
    assert mapping["whiteRedPine"]["code"] == "PINU.ALB"
    assert "PINU.STR" in mapping["whiteRedPine"]["note"]
    assert "PINU.RES" in mapping["whiteRedPine"]["note"]
    assert mapping["lodgepolePine"]["code"] == "PINU.CON"
    assert payload["ecozone_mapping"]["by_name"]["Pacific Maritime"] == 13
    assert payload["ecozone_mapping"]["by_name"]["Montane Cordillera"] == 14
    assert payload["ecozone_mapping"]["by_name"]["Boreal Cordillera"] == 12
    assert payload["ecozone_mapping"]["by_name"]["Taiga Plains"] == 4
    assert payload["ecozone_mapping"]["unknown_ecozones"]
    assert sum(payload["ecozone_mapping"]["unknown_ecozones"].values()) == payload["counts"]["unknown_ecozone"]


def test_caps_sensitivity_is_reported(payload: dict) -> None:
    caps = payload["caps_sensitivity"]
    assert caps["subset_size"] == 1000
    assert caps["inverted"] == 1000
    assert caps["seed"] == 20261128
    assert caps["caps_true"] is True
    assert caps["caps_false"] is False
    assert caps["median_vol_merch_difference_m3ha"] < 0
    assert caps["mean_vol_merch_difference_m3ha"] < 0
    assert caps["p05_vol_merch_difference_m3ha"] <= caps["median_vol_merch_difference_m3ha"]
    assert caps["median_percent_difference"] < 0


def test_round_trip_and_monotonic_override_are_reported(payload: dict) -> None:
    assert payload["round_trip_agb"]["max_abs_rel_error"] <= 1e-6
    assert payload["round_trip_agb"]["tolerance"] == 1e-6
    assert payload["monotonic_override"] > 0
    assert "GENC.SPP@ecozone12" in payload["monotonic_override_by_pair"]


def test_validation_is_merchantable_primary_and_age_shifted(payload: dict) -> None:
    validation = payload["validation"]
    assert validation["primary_basis"] == "merchantable"
    assert validation["primary_comparison"] == "age_shifted"
    assert validation["age_shift_years"] == 14
    assert validation["cell_rule"]["min_total"] == 20
    assert validation["cell_rule"]["min_scanfi"] == 5
    assert validation["cell_rule"]["min_reference"] == 5
    for key in (
        "same_age",
        "age_shifted",
        "same_age_total",
        "age_shifted_total",
        "psp",
        "psp_vs_knn_same_age",
        "psp_vs_knn_age_shifted",
    ):
        assert validation[key]["n_cells"] > 0
        assert math.isfinite(validation[key]["median_ratio"])
    assert validation["age_shifted"]["median_ratio"] > 1.0
    assert validation["age_shifted"]["direction"] == "high"
    assert validation["psp"]["direction"] in {"high", "low", "consistent"}
    assert "different basis" in payload["psp_basis_note"].lower()

    frame = validation["reference_frame"]
    assert frame["previous_same_age_median_ratio"] == pytest.approx(2.1050962773, rel=1e-9)
    assert frame["previous_age_shifted_median_ratio"] == pytest.approx(2.2615546487, rel=1e-9)
    assert frame["forest_same_age_median_ratio"] == validation["same_age"]["median_ratio"]
    assert frame["forest_age_shifted_median_ratio"] == validation["age_shifted"]["median_ratio"]
    assert frame["same_age_change"] < 0.0
    assert frame["age_shifted_change"] < 0.0
    assert "forest-masked" in frame["forest_sample"]


def test_psp_vs_forest_masked_knn_is_reported(payload: dict) -> None:
    validation = payload["validation"]
    same = validation["psp_vs_knn_same_age"]
    shifted = validation["psp_vs_knn_age_shifted"]
    assert same["n_cells"] > 0 and shifted["n_cells"] > 0
    assert same["median_ratio"] > 1.0
    assert shifted["median_ratio"] > same["median_ratio"]
    assert same["direction"] == "high"
    assert "different measurement basis" in same["note"]
    assert "forest-masked kNN" in shifted["note"]


def test_payload_index_and_manifest_hashes(payload: dict, index: dict, manifest: dict) -> None:
    digest = _sha256(PAYLOAD)
    summary = index["scanfi_2025"]
    assert summary["path"] == "yield_curves/scanfi_2025_bc.json"
    assert summary["sha256"] == digest
    assert summary["count"] == payload["count"]
    assert summary["tile_count"] == payload["tile_count"]
    assert summary["vintage"] == 2025
    assert summary["resolution_m"] == 30
    assert summary["caps"] is True
    assert summary["basis_note"] == payload["basis_note"]
    assert summary["validation"]["primary_basis"] == "merchantable"
    assert summary["validation"]["age_shifted"]["median_ratio"] == payload["validation"]["age_shifted"]["median_ratio"]

    generated = {item["path"]: item for item in manifest["generated"]}
    record = generated["yield_curves/scanfi_2025_bc.json"]
    assert record["sha256"] == digest
    assert record["bytes"] == PAYLOAD.stat().st_size
    assert record["points"] == payload["count"]
    assert manifest["scanfi_2025"] == summary
    assert manifest["validation"]["ok"] is True


def test_validation_csv_rule_if_present() -> None:
    if not VALIDATION.is_file():
        pytest.skip("SCANFI validation CSV is not materialized")
    rows = list(csv.DictReader(VALIDATION.open(encoding="utf-8")))
    assert rows
    comparisons = {row["comparison"] for row in rows}
    assert {"same_age", "age_shifted", "psp_same_age"} <= comparisons
    included = [row for row in rows if row["included"] == "True"]
    assert included
    for row in included:
        assert int(row["n_total"]) >= 20
        assert int(row["n_scanfi"]) >= 5
        assert int(row["n_reference"]) >= 5
        assert math.isfinite(float(row["bias_m3ha"]))
    assert any(row["basis"] == "merchantable" for row in included)
    assert any(row["basis"] == "total" for row in included)
    assert any(row["basis"] == "psp_whole_stem_total" for row in included)


def test_inversion_examples_are_finite_and_round_trip() -> None:
    for species, ecozone, biomass in (
        ("PICE.MAR", 13, 50.0),
        ("GENC.SPP", 14, 200.0),
        ("GENH.SPP", 12, 100.0),
        ("PINU.CON", 14, 300.0),
    ):
        result = scanfi_inversion.invert_biomass(biomass, species, ecozone, caps=True)
        assert result["converged"] is True
        assert math.isfinite(result["vol_merch"])
        assert math.isfinite(result["vol_total"])
        assert result["vol_total"] >= result["vol_merch"]
        assert result["roundtrip_agb_error"] <= scanfi_inversion.ROUND_TRIP_TOLERANCE


def test_inversion_subset_has_no_nan() -> None:
    lookup = scanfi_inversion.load_ecozone_lookup(ROOT / exporter.ECOSTRAT_FILE)
    rows = scanfi_inversion.read_sample_rows(SAMPLE)[:100]
    summary = scanfi_inversion.build_inversion_rows(rows, lookup, caps=True, strict=False)
    assert summary.rows
    assert summary.malformed == 0
    assert summary.unmapped_species == 0
    for row in summary.rows:
        assert math.isfinite(row.vol_merch)
        assert math.isfinite(row.vol_total)
        assert row.vol_total >= row.vol_merch
        assert row.roundtrip_agb_error <= scanfi_inversion.ROUND_TRIP_TOLERANCE


def test_scanfi_toggle_tile_filter_tooltip_and_basis_are_wired() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert 'id="yield-show-scanfi"' in html
    assert "SCANFI 2025 pixels" in html
    assert 'id="yield-scanfi-notes"' in html
    assert 'id="yield-scanfi-basis"' in html
    assert 'id="yield-scanfi-validation"' in html
    assert "NFI kNN 250 m, 2011, forest-masked (2011 VegTreed" in html
    assert "forest-masked" in html
    assert "VegTreed" in html
    assert "showScanfi: true" in app
    assert "showNfiKnn: false" in app
    assert "yield-show-scanfi" in app
    assert "loadJSON(summary.path)" in app
    assert "function validateYieldScanfi(data, summary)" in app
    assert "function yieldScanfiSelection(meta)" in app
    assert "yc.scanfiByTile.get(meta.tile_id)" in app
    assert "id: 'scanfi_2025'" in app
    assert "SCANFI 2025 pixels" in app
    assert "point.vol_total" in app
    assert "point.vol_merch" in app
    assert "point.biomass_t_ha" in app
    assert "point.species_share" in app
    assert "point.ecozone" in app
    assert "SCANFI 2025 pixels are not published for " in app
    assert "No SCANFI 2025 pixels in tile" in app
    assert "SCANFI vs forest-masked kNN: merchantable median ratio" in app
    assert "Previous unmasked frame" in app
    assert "' vs kNN total '" in app
    assert "summary.province === 'QC' ? 'QC PEP' : 'PSP'" in app
    assert "age-shifted" in app
    assert "chart-tip-scanfi" in css
    assert "yield-scanfi-notes" in css
    assert "yield_curves/scanfi_2025_bc.json" not in app


def test_no_hardcoded_payload_counts_in_ui() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    for literal in ("18162", "18,162", "18178", "18,178", "17599", "17,599"):
        assert literal not in html
        assert literal not in app
