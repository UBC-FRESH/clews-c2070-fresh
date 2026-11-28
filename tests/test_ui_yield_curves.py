"""Contract tests for the read-only Yield curves view and its static export."""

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

from workflows.ui import export_yield_curves_ui as exporter

BUNDLE = ROOT / "ui/public/data/yield_curves"
RAW_LIBRARY = ROOT / exporter.RAW_LIBRARY
CURVE_METADATA = ROOT / exporter.CURVE_METADATA
TRANSFORMED_CURVES = ROOT / exporter.TRANSFORMED_CURVES
APP_JS = ROOT / "ui/app.js"
INDEX_HTML = ROOT / "ui/index.html"
STYLES_CSS = ROOT / "ui/styles.css"


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def provinces(index: dict) -> dict[str, dict]:
    return {
        province["code"]: json.loads(
            (BUNDLE / "province" / f"{province['code']}.json").read_text(encoding="utf-8")
        )
        for province in index["provinces"]
    }


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_export_has_3948_curves_and_all_13_provinces(index: dict) -> None:
    assert index["schema_version"] == "yield-curves/1"
    assert index["artifact"] == "ui_yield_curves_v1"
    assert index["count"] == 3948
    assert len(index["curves"]) == 3948
    assert index["ages"] == [1, 200]
    assert len(index["provinces"]) == 13
    assert sum(province["curve_count"] for province in index["provinces"]) == 3948
    assert index["labels"] == {
        "model_estimate": True,
        "observed": False,
        "policy_grade": False,
        "national_claim": False,
        "natural_5param_only": True,
        "managed_basis_quarantined": True,
        "official_osecan_changed": False,
        "read_only": True,
    }
    assert set(index["source_hashes"]) == {
        exporter.RAW_LIBRARY.as_posix(),
        exporter.CURVE_METADATA.as_posix(),
        exporter.TRANSFORMED_CURVES.as_posix(),
        exporter.TRANSFORM_MANIFEST.as_posix(),
    }

    uids = [curve["curve_uid"] for curve in index["curves"]]
    assert len(set(uids)) == len(uids) == 3948
    required = {
        "model_id",
        "tile_id",
        "province",
        "species",
        "species_group",
        "transform_class",
        "transform_style",
        "source_transform_style",
        "source_managed_rebuilt",
        "source_basis_mismatch",
        "qc_status",
        "usable",
        "basis_mismatch",
        "raw_cmai",
        "raw_cmai_age",
        "transformed_cmai",
        "transformed_cmai_age",
        "peak_age",
        "v100",
        "donor_class",
        "donor_distance",
        "b1",
        "b2",
        "b3",
        "b4",
    }
    for curve in index["curves"]:
        assert required <= set(curve)
        assert curve["transform_style"] == "natural_5param"
        assert curve["qc_status"] in {"pass", "flag"}
        assert isinstance(curve["usable"], bool)
        assert isinstance(curve["basis_mismatch"], bool)
        assert 1 <= curve["raw_cmai_age"] <= 200
        assert 1 <= curve["transformed_cmai_age"] <= 200
        assert 1 <= curve["peak_age"] <= 200
        assert curve["v100"] >= 0
        assert curve["b1"] > 0 and curve["b2"] > 0 and curve["b3"] > 0
        assert math.isfinite(curve["b4"])

    source_provinces = {row["province"] for row in _read_csv(CURVE_METADATA)}
    assert {province["code"] for province in index["provinces"]} == source_provinces


def test_province_files_cover_ages_and_round_to_one_decimal(
    index: dict, provinces: dict[str, dict]
) -> None:
    assert set(provinces) == {province["code"] for province in index["provinces"]}
    total = 0
    for code, payload in provinces.items():
        assert payload["schema_version"] == "yield-curves/1"
        assert payload["artifact"] == "ui_yield_curves_v1"
        assert payload["province"] == code
        assert payload["count"] == len(payload["curves"])
        total += payload["count"]
        for curve in payload["curves"].values():
            for basis in ("raw", "transformed"):
                points = curve[basis]
                assert len(points) == 200
                assert [point[0] for point in points] == list(range(1, 201))
                for age, volume in points:
                    assert isinstance(age, int)
                    assert isinstance(volume, (int, float))
                    assert math.isfinite(volume)
                    assert volume >= 0
                    assert round(volume, 1) == volume
            assert len(curve["raw"]) == len(curve["transformed"]) == 200
    assert total == 3948


def test_raw_values_reproduce_rsyc_equation(index: dict, provinces: dict[str, dict]) -> None:
    raw_rows = {
        (row["tile_id"], row["province"], row["species"]): row
        for row in _read_csv(RAW_LIBRARY)
    }
    assert len(raw_rows) == 3948
    for curve in index["curves"]:
        source = raw_rows[(curve["tile_id"], curve["province"], curve["species"])]
        assert source["model_id"] == curve["model_id"]
        for field in ("b1", "b2", "b3", "b4"):
            assert float(source[field]) == curve[field]
        points = provinces[curve["province"]]["curves"][str(curve["curve_uid"])]["raw"]
        for age in (1, 50, 100, 150, 200):
            b1, b2, b3, b4 = (curve[field] for field in ("b1", "b2", "b3", "b4"))
            expected = b1 * math.exp(-b4 * age) * (1.0 - math.exp(-b2 * age)) ** b3
            assert abs(points[age - 1][1] - expected) <= 0.051
        for age in (50, 100, 150):
            assert abs(points[age - 1][1] - float(source[f"volume_m3ha_age{age}"])) <= 0.051
        assert abs(points[99][1] - curve["v100"]) <= 0.051


def test_transformed_values_match_source_curves(
    index: dict, provinces: dict[str, dict]
) -> None:
    rows = 0
    seen: set[int] = set()
    with TRANSFORMED_CURVES.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        assert header[:7] == [
            "model_id",
            "curve_uid",
            "province",
            "species",
            "species_group",
            "age",
            "volume",
        ]
        for row in reader:
            rows += 1
            uid = int(row[1])
            age = int(row[5])
            volume = float(row[6])
            payload = provinces[row[2]]["curves"][str(uid)]["transformed"]
            assert payload[age - 1][0] == age
            assert payload[age - 1][1] == round(volume, 1)
            seen.add(uid)
    assert rows == 789600
    assert len(seen) == 3948


def test_cmai_metadata_is_carried_and_consistent(
    index: dict, provinces: dict[str, dict]
) -> None:
    metadata = {
        int(row["curve_uid"]): row for row in _read_csv(CURVE_METADATA)
    }
    for curve in index["curves"]:
        uid = str(curve["curve_uid"])
        source = metadata[curve["curve_uid"]]
        assert curve["model_id"] == source["model_id"]
        assert curve["province"] == source["province"]
        assert curve["species"] == source["species"]
        assert curve["species_group"] == source["species_group"]
        assert curve["transform_class"] == source["transform_class"]
        assert curve["transform_style"] == source["transform_style"]
        assert curve["qc_status"] == source["qc_status"]
        assert curve["usable"] is (source["usable"] == "True")
        assert curve["basis_mismatch"] is (source["basis_mismatch"] == "True")
        assert curve["transformed_cmai"] == pytest.approx(
            float(source["cmai_transformed"]), abs=1e-6
        )
        assert curve["transformed_cmai_age"] == int(source["cmai_age_transformed"])
        assert curve["raw_cmai"] == pytest.approx(float(source["cmai_raw"]), abs=1e-6)
        assert curve["raw_cmai_age"] == int(source["cmai_age_raw"])
        assert curve["peak_age"] == int(source["peak_age_transformed"])
        assert curve["v100"] == pytest.approx(float(source["raw_v100"]), abs=0.001)
        assert curve["donor_class"] == source["donor_class_id"]
        assert curve["donor_distance"] == int(source["donor_distance"])
        assert curve["source_transform_style"] == source["source_transform_style"]
        assert curve["source_managed_rebuilt"] is (
            source["source_transform_style"] == "managed_extended"
        )

        transformed = provinces[curve["province"]]["curves"][uid]["transformed"]
        cmai = [volume / age for age, volume in transformed]
        assert abs(max(cmai) - curve["transformed_cmai"]) <= 0.051
        reported = transformed[curve["transformed_cmai_age"] - 1][1] / curve["transformed_cmai_age"]
        assert abs(reported - curve["transformed_cmai"]) <= 0.051
        peak = max(range(len(transformed)), key=lambda position: transformed[position][1])
        assert abs(peak + 1 - curve["peak_age"]) <= 1
        assert abs(transformed[99][1] - curve["v100"]) <= 0.051

        raw = provinces[curve["province"]]["curves"][uid]["raw"]
        raw_cmai = [volume / age for age, volume in raw]
        assert abs(max(raw_cmai) - curve["raw_cmai"]) <= 0.051
        reported_raw = raw[curve["raw_cmai_age"] - 1][1] / curve["raw_cmai_age"]
        assert abs(reported_raw - curve["raw_cmai"]) <= 0.051


def test_manifest_hashes_cover_payload_and_sources(
    index: dict, manifest: dict
) -> None:
    assert manifest["schema_version"] == "yield-curves/1"
    assert manifest["artifact"] == "ui_yield_curves_v1"
    assert manifest["count"] == 3948
    assert manifest["validation"]["ok"] is True
    assert manifest["labels"] == index["labels"]
    assert len(manifest["generated"]) == 14
    paths = {item["path"] for item in manifest["generated"]}
    assert "yield_curves/index.json" in paths
    assert {f"yield_curves/province/{province['code']}.json" for province in index["provinces"]} <= paths
    for item in manifest["generated"]:
        path = ROOT / "ui/public/data" / item["path"]
        assert path.is_file()
        assert item["bytes"] == path.stat().st_size
        assert item["sha256"] == _sha256(path)
    assert len(manifest["sources"]) == 4
    for source in manifest["sources"]:
        path = ROOT / source["path"]
        assert path.is_file()
        assert source["bytes"] == path.stat().st_size
        assert source["sha256"] == _sha256(path)
    for path, record in index["source_hashes"].items():
        assert record["sha256"] == _sha256(ROOT / path)


def test_managed_basis_is_quarantined_not_published_as_normal(index: dict) -> None:
    assert index["labels"]["natural_5param_only"] is True
    assert index["labels"]["managed_basis_quarantined"] is True
    assert index["labels"]["official_osecan_changed"] is False
    curves = index["curves"]
    assert all(curve["transform_style"] == "natural_5param" for curve in curves)
    assert all(curve["source_transform_style"] in {"natural_5param", "managed_extended"} for curve in curves)
    rebuilt = [curve for curve in curves if curve["source_managed_rebuilt"]]
    natural = [curve for curve in curves if not curve["source_managed_rebuilt"]]
    assert len(rebuilt) == 1926
    assert len(natural) == 2022
    assert all(curve["source_transform_style"] == "managed_extended" for curve in rebuilt)
    assert all(curve["source_transform_style"] == "natural_5param" for curve in natural)
    assert all(curve["source_managed_rebuilt"] is True for curve in rebuilt)
    assert all(curve["source_basis_mismatch"] is True for curve in rebuilt)
    assert all(curve["source_basis_mismatch"] is False for curve in natural)
    assert all(isinstance(curve["basis_mismatch"], bool) for curve in curves)
    assert all(curve["basis_mismatch"] is False for curve in curves)
    assert "managed source rebuilt" in APP_JS.read_text(encoding="utf-8")


def test_ui_is_lazy_static_and_wired_after_facilities() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    assert 'id="tab-yield-curves"' in html
    assert 'data-tab="yield-curves"' in html
    assert 'id="panel-yield-curves"' in html
    assert html.index('id="tab-facilities"') < html.index('id="tab-yield-curves"') < html.index('id="tab-zones"')
    assert html.index('id="panel-facilities"') < html.index('id="panel-yield-curves"') < html.index('id="panel-zones"')
    panel = html[html.index('id="panel-yield-curves"') : html.index('id="panel-zones"')]
    for control in (
        'id="yield-province"',
        'id="yield-species"',
        'id="yield-curve"',
        'id="yield-show-raw"',
        'id="yield-show-transformed"',
        'id="yield-chart"',
        'id="yield-meta"',
    ):
        assert control in panel
    for numeric in ("3948", "3,948", "4.28408", "147.342", "1.48095", "2.91", "151.2"):
        assert numeric not in panel
    assert "YIELD_INDEX_PATH = 'yield_curves/index.json'" in app
    assert "YIELD_PROVINCE_ROOT = 'yield_curves/province/'" in app
    assert "if (state.tab === 'yield-curves') initYieldCurves();" in app
    assert "'yield-curves'" in app
    assert "function initYieldCurves()" in app
    assert "state.yieldCurves.chart.resize()" in app
    assert "loadJSON(YIELD_PROVINCE_ROOT" in app
    assert "3948" not in app
    assert "apiFetch" not in app[app.index("/* ---------------- Yield curves ---------------- */") : app.index("/* ---------------- Boot ---------------- */")]
    assert "client." not in app[app.index("/* ---------------- Yield curves ---------------- */") : app.index("/* ---------------- Boot ---------------- */")]
    assert ".solve" not in app[app.index("/* ---------------- Yield curves ---------------- */") : app.index("/* ---------------- Boot ---------------- */")]


def test_mobile_css_stacks_controls_and_chart() -> None:
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert ".chart-frame--yield" in css
    assert "grid-template-columns: repeat(4, minmax(0, 1fr));" in css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in css
    block = css[css.index(".chart-frame--yield"):]
    assert ".yield-controls .select-field" in block
    assert "flex: 1 1 100%;" in block
    assert "chart-frame--yield .chart" in block
    assert "height: 360px" in block
    assert "min-height: 360px" in block
    assert "overflow-x" not in block


def test_export_is_not_stale_against_sources(index: dict, provinces: dict) -> None:
    fresh_index, fresh_provinces = exporter._build_payload(ROOT)
    committed_core = {key: value for key, value in index.items() if key not in {"validation", "generated_utc"}}
    fresh_core = {key: value for key, value in fresh_index.items() if key not in {"validation", "generated_utc"}}
    assert committed_core == fresh_core
    assert provinces == fresh_provinces
