"""Contract tests for the read-only Yield curves view and its static export."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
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
ARCHIVE_HTML = ROOT / "ui/archive.html"
STYLES_CSS = ROOT / "ui/styles.css"
PANEL_CSS = ROOT / "ui/yield-curves-panel.css"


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


@pytest.fixture(scope="module")
def psp() -> dict:
    return json.loads((BUNDLE / "psp_bc.json").read_text(encoding="utf-8"))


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
        exporter.PSP_OBSERVATIONS.as_posix(),
        "tmp/qc_pep/qc_plot_observations.csv",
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
    assert manifest["psp"] == index["psp"]
    assert len(manifest["generated"]) == 20 + (2 if "v2" in index else 0) + (2 if "sane" in index else 0) + (1 if "cloud_fit" in index else 0)
    paths = {item["path"] for item in manifest["generated"]}
    assert "yield_curves/index.json" in paths
    assert "yield_curves/psp_bc.json" in paths
    assert "yield_curves/nfi_knn_bc.json" in paths
    assert "yield_curves/scanfi_2025_bc.json" in paths
    assert "yield_curves/psp_qc.json" in paths
    assert "yield_curves/nfi_knn_qc.json" in paths
    assert "yield_curves/scanfi_2025_qc.json" in paths
    if "v2" in index:
        assert "yield_curves/v2_bc.json" in paths
        assert "yield_curves/v2_qc.json" in paths
        assert manifest["v2"] == index["v2"]
    if "sane" in index:
        assert "yield_curves/sane_bc.json" in paths
        assert "yield_curves/sane_qc.json" in paths
        assert manifest["sane"] == index["sane"]
    if "cloud_fit" in index:
        assert "yield_curves/cloud_fit_bc.json" in paths
        assert manifest["cloud_fit"] == index["cloud_fit"]
    assert manifest["nfi_knn"] == index["nfi_knn"]
    assert manifest["scanfi_2025"] == index["scanfi_2025"]
    assert manifest["psp_qc"] == index["psp_qc"]
    assert manifest["nfi_knn_qc"] == index["nfi_knn_qc"]
    assert manifest["scanfi_2025_qc"] == index["scanfi_2025_qc"]
    assert {f"yield_curves/province/{province['code']}.json" for province in index["provinces"]} <= paths
    for item in manifest["generated"]:
        path = ROOT / "ui/public/data" / item["path"]
        assert path.is_file()
        assert item["bytes"] == path.stat().st_size
        assert item["sha256"] == _sha256(path)
    assert len(manifest["sources"]) == 6
    source_csv = ROOT / exporter.PSP_OBSERVATIONS
    for source in manifest["sources"]:
        path = ROOT / source["path"]
        if path == source_csv and not path.is_file():
            continue
        assert path.is_file()
        assert source["bytes"] == path.stat().st_size
        assert source["sha256"] == _sha256(path)
    for path, record in index["source_hashes"].items():
        target = ROOT / path
        if target == source_csv and not target.is_file():
            continue
        assert record["sha256"] == _sha256(target)
    psp_path = ROOT / "ui/public/data/yield_curves/psp_bc.json"
    assert index["psp"]["sha256"] == _sha256(psp_path)
    if source_csv.is_file():
        assert index["psp"]["source_sha256"] == _sha256(source_csv)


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
        'id="yield-show-psp"',
        'id="yield-psp-basis"',
        'id="yield-psp-status"',
        'id="yield-chart"',
        'id="yield-meta"',
    ):
        assert control in panel
    assert "PSP points" in panel
    assert 'id="yield-psp-basis"' in panel
    for numeric in ("3948", "20419", "20,419", "4.28408", "147.342", "1.48095", "2.91", "151.2"):
        assert numeric not in panel
    assert 'href="national-front-end.html"' in panel
    assert "Open 3,948-curve explorer" in panel
    assert 'href="archive.html"' in panel
    assert "Archive &amp; review pages" in panel
    assert 'id="yield-legacy"' in panel
    assert "<details id=\"yield-legacy\"" in panel
    assert "Legacy BC/QC v1/v2 explorer — audit only" in panel
    assert "yield-curves-panel.css" in html
    assert PANEL_CSS.is_file()
    first_link = panel.index("<a ")
    assert "national-front-end.html" in panel[first_link : first_link + 160]
    for stale in (
        "tsa08-estate-join.html",
        "qc-estate-join.html",
        "bc-v310-review.html",
        "bc-v31-review.html",
        "bc-v32-review.html",
        "bc-v33-review.html",
        "bc-v34-review.html",
        "bc-v35-review.html",
        "bc-v36-review.html",
        "bc-v37-review.html",
        "national-flag-counts",
        "QC remains the frozen v4.16",
        "yield-review-callout",
    ):
        assert stale not in panel
    assert "YIELD_INDEX_PATH = 'yield_curves/index.json'" in app
    assert "YIELD_PROVINCE_ROOT = 'yield_curves/province/'" in app
    assert "if (state.tab === 'yield-curves') initYieldCurves();" in app
    assert "'yield-curves'" in app
    assert "function initYieldCurves()" in app
    assert "state.yieldCurves.chart.resize()" in app
    assert "legacyPanel.addEventListener('toggle'" in app
    assert "loadJSON(YIELD_PROVINCE_ROOT" in app
    assert "3948" not in app
    assert "apiFetch" not in app[app.index("/* ---------------- Yield curves ---------------- */") : app.index("/* ---------------- Boot ---------------- */")]
    assert "client." not in app[app.index("/* ---------------- Yield curves ---------------- */") : app.index("/* ---------------- Boot ---------------- */")]
    assert ".solve" not in app[app.index("/* ---------------- Yield curves ---------------- */") : app.index("/* ---------------- Boot ---------------- */")]


def test_yield_focus_layout_hides_scenario_chrome() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    css = PANEL_CSS.read_text(encoding="utf-8")

    assert "document.querySelector('.app-shell')" in app
    assert "classList.toggle('is-yield-focus', state.tab === 'yield-curves')" in app
    assert ".app-shell.is-yield-focus" in css
    for selector in (
        ".app-shell.is-yield-focus .rail",
        ".app-shell.is-yield-focus .rail-toggle",
        ".app-shell.is-yield-focus #scenario-navigator",
        ".app-shell.is-yield-focus .time-deck",
        ".app-shell.is-yield-focus #time-deck",
        ".app-shell.is-yield-focus #tab-scenario-meta",
    ):
        assert selector in css
    focus_block = css.split(".app-shell.is-yield-focus {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns: minmax(0, 1fr)" in focus_block
    assert "grid-column: 1 / -1" in css
    assert "state.yieldCurves.chart.resize()" in app


def test_archive_page_archives_legacy_review_surfaces() -> None:
    assert ARCHIVE_HTML.is_file()
    archive = ARCHIVE_HTML.read_text(encoding="utf-8")
    for legacy in (
        "tsa08-estate-join.html",
        "qc-estate-join.html",
        "bc-v310-review.html",
        "bc-v31-review.html",
        "bc-v32-review.html",
        "bc-v33-review.html",
        "bc-v34-review.html",
        "bc-v35-review.html",
        "bc-v36-review.html",
        "bc-v37-review.html",
        "data/derived/national/rsyc_front_end_v1/REPORT.md",
        "notes/reports/p9.2-qc-front-end.md",
        "notes/reports/p9.2-qc-pilot.md",
        "notes/reports/p9.3-qc-pep-comparison.md",
        "notes/reports/p9.3-qc-vri-check.md",
    ):
        assert legacy in archive
    assert archive.count("review/legacy, not the default view") >= 10
    assert 'href="index.html#yield-curves"' in archive
    assert 'href="national-front-end.html"' in archive
    assert "http://" not in archive and "https://" not in archive


def test_footer_release_badge_is_publication_driven() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert 'id="footer-release"' in html
    assert 'data-release=""' in html
    assert "Release: loading…" in html
    assert "window.CLEWS_PUBLICATION" in app
    assert "function renderReleaseBadge()" in app
    assert "Development build · no static release" in app
    assert "footer-release" in app
    assert "v3.4" not in app
    assert ".release-badge" in css


def test_mobile_css_stacks_controls_and_chart() -> None:
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert ".chart-frame--yield" in css
    assert "grid-template-columns: repeat(4, minmax(0, 1fr));" in css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in css
    block = css[css.index(".chart-frame--yield"):]
    assert ".yield-controls .select-field" in block
    assert ".yield-controls .yield-psp-toggle" in block
    assert "flex: 1 1 100%;" in block
    assert "chart-frame--yield .chart" in block
    assert "height: 360px" in block
    assert "min-height: 360px" in block
    assert "overflow-x" not in block


def test_psp_payload_counts_ages_tiles_and_no_nan(index: dict, psp: dict) -> None:
    assert psp["schema_version"] == "yield-curves/1"
    assert psp["artifact"] == "ui_yield_curves_v1"
    assert psp["province"] == "BC"
    assert psp["labels"]["observed"] is True
    assert psp["labels"]["model_estimate"] is False
    assert psp["basis"] == exporter.PSP_BASIS
    assert psp["basis_note"] == exporter.PSP_BASIS_NOTE
    assert psp["count"] == psp["eligible_rows"] == len(psp["points"]) == 20419
    assert psp["source_rows"] == 23956
    assert psp["excluded_rows"] == 3537
    assert psp["tile_count"] == len(psp["tiles"]) == 50
    assert psp["ages"] == [1, 250]
    assert psp["mature_ages"] == [120, 200]
    assert psp["fallback_min_points"] == 5
    assert psp["envelope_ratio"] == 1.5
    assert len(psp["source_sha256"]) == 64
    assert psp["source_csv"] == exporter.PSP_OBSERVATIONS.as_posix()

    bc_tiles = {
        curve["tile_id"] for curve in index["curves"] if curve["province"] == "BC"
    }
    tile_ids = {tile["tile_id"] for tile in psp["tiles"]}
    assert tile_ids <= bc_tiles
    assert sum(tile["count"] for tile in psp["tiles"]) == psp["count"]
    assert sum(tile["mature_count"] for tile in psp["tiles"]) == 2532

    visits: set[tuple[str, int]] = set()
    points_by_tile: dict[str, list[dict]] = {}
    for point in psp["points"]:
        assert set(point) == {
            "plot_id",
            "visit",
            "tile_id",
            "tsa",
            "bec",
            "species",
            "group",
            "age",
            "volume_wsV",
            "volume_mer",
            "volume_dwb",
            "n_trees",
        }
        assert point["tile_id"] in tile_ids
        assert 1 <= point["age"] <= 250
        assert isinstance(point["age"], int)
        assert math.isfinite(point["volume_wsV"]) and point["volume_wsV"] >= 0
        assert round(point["volume_wsV"], 1) == point["volume_wsV"]
        for field in ("volume_mer", "volume_dwb"):
            assert point[field] is None or (
                math.isfinite(point[field]) and point[field] >= 0
            )
        assert isinstance(point["n_trees"], int) and point["n_trees"] >= 0
        key = (point["plot_id"], point["visit"])
        assert key not in visits
        visits.add(key)
        points_by_tile.setdefault(point["tile_id"], []).append(point)

    for tile in psp["tiles"]:
        points = points_by_tile[tile["tile_id"]]
        assert len(points) == tile["count"]
        assert sum(tile["groups"].values()) == tile["count"]
        mature = [
            point["volume_wsV"] for point in points if 120 <= point["age"] <= 200
        ]
        assert len(mature) == tile["mature_count"]
        if mature:
            assert tile["mature_median_m3ha"] == pytest.approx(
                round(float(statistics.median(mature)), 1)
            )
        else:
            assert tile["mature_median_m3ha"] is None

    source = ROOT / exporter.PSP_OBSERVATIONS
    if source.is_file():
        assert psp["source_sha256"] == _sha256(source)
        assert psp["source_bytes"] == source.stat().st_size


def test_psp_basis_metadata(index: dict, psp: dict) -> None:
    summary = index["psp"]
    assert summary["province"] == "BC"
    assert summary["observed"] is True
    assert summary["path"] == "yield_curves/psp_bc.json"
    assert summary["count"] == psp["count"]
    assert summary["tile_count"] == psp["tile_count"]
    assert summary["mature_tile_count"] == sum(
        tile["mature_median_m3ha"] is not None for tile in psp["tiles"]
    )
    assert summary["basis"] == exporter.PSP_BASIS
    assert summary["basis_note"] == exporter.PSP_BASIS_NOTE
    assert summary["envelope_ratio"] == 1.5
    assert summary["mature_ages"] == [120, 200]
    assert summary["fallback_min_points"] == 5
    assert summary["sha256"] == _sha256(BUNDLE / "psp_bc.json")


def test_every_yield_control_listener_has_a_matching_element() -> None:
    roots = [ROOT / "ui"]
    published = ROOT / "ui_publications/national-portal-v4.1"
    if published.is_dir():
        roots.append(published)
    for root in roots:
        html = (root / "index.html").read_text(encoding="utf-8")
        app = (root / "app.js").read_text(encoding="utf-8")
        controls = set(re.findall(r"\$\('(yield-show-[a-z0-9-]+)'\)", app))
        assert controls, f"no yield show controls found in {root}"
        for control in sorted(controls):
            assert f'id="{control}"' in html, f"{root}: missing #{control}"
        assert "yield-show-transformed" not in app, f"{root}: orphan v1 listener"
        assert "yield-show-transformed" not in html, f"{root}: orphan v1 control"


def test_psp_toggle_basis_is_wired_without_v1_comparator() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    app = APP_JS.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    assert 'id="yield-show-psp"' in html
    assert "PSP points" in html
    assert 'id="yield-psp-notes"' in html
    assert 'id="yield-psp-basis"' in html
    assert "showPsp: true" in app
    assert "yield-show-psp" in app
    assert "loadJSON(summary.path)" in app
    assert "function validateYieldPsp(data, summary)" in app
    assert "function yieldPspSelection(meta, curvePoints)" in app
    assert "function yieldPspEnvelopeWarning" not in app
    assert "v1 experimental" not in app.lower()
    assert "yield-show-transformed" not in app
    assert "points.transformed" not in app
    assert "TRANSFORM PEAK ABOVE PSP CROSS-SECTION" not in app
    assert "PSP observations" in app
    assert "yield-psp-toggle" in css
    assert "badge--yield-envelope" in css
    assert "chart-tip-psp" in css
    assert "yield_curves/psp_bc.json" not in app
    assert "20419" not in app and "20,419" not in app
    assert "20419" not in html and "20,419" not in html


def test_export_is_not_stale_against_sources(
    index: dict, provinces: dict, psp: dict
) -> None:
    if not (ROOT / exporter.PSP_OBSERVATIONS).is_file():
        pytest.skip("PSP observation CSV is not materialized")
    nfi = exporter._load_optional_nfi(BUNDLE)
    scanfi = exporter._load_optional_scanfi(BUNDLE)
    psp_qc = exporter._load_optional_psp_qc(BUNDLE)
    nfi_qc = exporter._load_optional_nfi_qc(BUNDLE)
    scanfi_qc = exporter._load_optional_scanfi_qc(BUNDLE)
    fresh_index, fresh_provinces, fresh_psp = exporter._build_payload(
        ROOT,
        nfi_payload=nfi,
        scanfi_payload=scanfi,
        psp_qc_payload=psp_qc,
        nfi_qc_payload=nfi_qc,
        scanfi_qc_payload=scanfi_qc,
    )
    committed_core = {key: value for key, value in index.items() if key not in {"validation", "generated_utc"}}
    fresh_core = {key: value for key, value in fresh_index.items() if key not in {"validation", "generated_utc"}}
    # The BC 485 snapshot and QC casebook block are owned by the 485 bundle
    # builder; validate them against the status payload, and compare the
    # exporter-owned v1/v2 summaries below.
    status = json.loads((BUNDLE / "v2_status.json").read_text(encoding="utf-8"))
    committed_v2 = committed_core.pop("v2")
    fresh_v2 = fresh_core.pop("v2")
    committed_qc_casebook = committed_v2.pop("qc_casebook")
    committed_bc485 = committed_v2.pop("bc485")
    committed_v2.pop("generated_utc", None)
    fresh_v2.pop("generated_utc", None)
    assert committed_qc_casebook == status["qc_casebook"]
    assert committed_bc485 == status["casebook"]
    assert committed_qc_casebook["grades"] == {
        "BFEC_PRIOR": 156,
        "DONOR": 0,
        "GROUP": 129,
        "NO_MODEL": 0,
        "PROVISIONAL": 27,
        "REVIEW": 362,
        "VERIFIED": 0,
    }
    assert committed_v2["provinces"] == fresh_v2["provinces"]
    assert committed_v2["counts"] == fresh_v2["counts"]
    assert committed_v2["domains"] == fresh_v2["domains"]
    assert committed_v2["counts"]["curves"] == 1159
    assert committed_v2["counts"]["with_operational_payload"] == 641
    assert committed_v2["counts"]["with_ratio_model"] == 641
    assert committed_v2["counts"]["without_ratio_model"] == 518
    for key in (
        "ages",
        "artifact",
        "caveats",
        "cloud_fit",
        "count",
        "labels",
        "nfi_knn",
        "nfi_knn_qc",
        "overlays",
        "provinces",
        "psp",
        "psp_qc",
        "sane",
        "scanfi_2025",
        "scanfi_2025_qc",
        "schema_version",
        "source_hashes",
    ):
        assert committed_core[key] == fresh_core[key], key
    assert len(committed_core["curves"]) == 3948
    assert [row["curve_uid"] for row in committed_core["curves"]] == [
        row["curve_uid"] for row in fresh_core["curves"]
    ]
    assert provinces == fresh_provinces
    assert psp == fresh_psp
