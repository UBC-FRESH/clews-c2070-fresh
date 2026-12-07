"""Contract tests for the national RSYC front-end export and portal page."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import export_national_front_end_ui as exporter

BUNDLE = ROOT / exporter.OUTPUT_DIR
SOURCE_BUNDLE = ROOT / exporter.SOURCE_DIR
PAGE_HTML = ROOT / "ui/national-front-end.html"
PAGE_JS = ROOT / "ui/national-front-end.js"
PAGE_CSS = ROOT / "ui/national-front-end.css"
SITE_INDEX = ROOT / "ui/index.html"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def source_manifest() -> dict:
    return json.loads(
        (SOURCE_BUNDLE / "manifest.json").read_text(encoding="utf-8")
    )


@pytest.fixture(scope="module")
def metadata_rows() -> list[dict[str, str]]:
    return _read_csv(SOURCE_BUNDLE / "curve_metadata.csv")


@pytest.fixture(scope="module")
def provinces(index: dict) -> dict[str, dict]:
    return {
        item["code"]: json.loads(
            (BUNDLE / "province" / f"{item['code']}.json").read_text(encoding="utf-8")
        )
        for item in index["filter_domains"]["provinces"]
    }


@pytest.fixture(scope="module")
def exported(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out_dir = tmp_path_factory.mktemp("national_front_end")
    exported_index, exported_provinces, generated = exporter.build_bundle(ROOT, out_dir)
    return {
        "out_dir": out_dir,
        "index": exported_index,
        "provinces": exported_provinces,
        "generated": generated,
    }


def _counts(values: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def test_export_writes_3948_curves_and_13_provinces(exported: dict) -> None:
    out_dir: Path = exported["out_dir"]
    fresh_index = exported["index"]
    fresh_provinces = exported["provinces"]

    assert fresh_index["count"] == 3948
    assert len(fresh_index["curves"]) == 3948
    assert len(fresh_provinces) == 13
    assert sum(payload["count"] for payload in fresh_provinces.values()) == 3948
    assert len(exported["generated"]) == 14
    assert (out_dir / "index.json").is_file()
    assert sorted(path.stem for path in (out_dir / "province").glob("*.json")) == sorted(
        fresh_provinces
    )
    assert sum(record["curves"] for record in exported["generated"]) == 3948 * 2

    committed = json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))
    committed_core = {
        key: value for key, value in committed.items() if key != "generated_utc"
    }
    fresh_core = {
        key: value for key, value in fresh_index.items() if key != "generated_utc"
    }
    assert committed_core == fresh_core


def test_committed_index_contract(index: dict, source_manifest: dict) -> None:
    assert index["schema_version"] == "national-front-end/1"
    assert index["artifact"] == "ui_national_front_end_v1"
    assert index["count"] == 3948
    assert len(index["curves"]) == 3948
    assert index["ages"] == [1, 200]
    assert index["source_commit"] == source_manifest["source_commit"]
    assert index["source_commit_short"] == "79215ef"
    assert index["source_commit"].startswith("79215ef")
    assert index["labels"] == {
        "model_estimate": True,
        "observed": False,
        "policy_grade": False,
        "national_claim": False,
        "read_only": True,
    }
    assert "2,789 built curves" in index["caveat"]
    assert "61 inherited QC" in index["caveat"]
    assert "4–8 inflections" in index["caveat"]
    assert "by construction" in index["caveat"]

    required = {
        "cell_key",
        "uid",
        "model_id",
        "province",
        "tile_id",
        "ecozone",
        "ecoprovince",
        "species",
        "species_group",
        "target_cmai_age_years",
        "target_source",
        "cmai_age_raw",
        "cmai_age_chosen",
        "cmai_age_error_years",
        "p",
        "s",
        "J",
        "status",
        "checks_all_pass",
        "inflections",
        "accepted_uid",
        "accepted_status",
    }
    cell_keys = set()
    for position, curve in enumerate(index["curves"], start=1):
        assert required <= set(curve)
        assert curve["uid"] == position
        assert curve["cell_key"] not in cell_keys
        cell_keys.add(curve["cell_key"])
        assert isinstance(curve["checks_all_pass"], bool)
        assert 2 <= curve["inflections"] <= 8
        assert 1 <= curve["cmai_age_raw"] <= 200
        assert 1 <= curve["cmai_age_chosen"] <= 200
        assert abs(curve["target_cmai_age_years"] - curve["cmai_age_chosen"]) <= 1e-9
        assert abs(curve["cmai_age_error_years"]) <= 1e-9
        assert curve["status"] in {"built", "reused_bc", "reused_qc"}
        if curve["checks_all_pass"]:
            assert curve["inflections"] <= 3
        else:
            assert curve["status"] == "reused_qc"
            assert 4 <= curve["inflections"] <= 8
            assert curve["accepted_uid"] is not None

    provinces = {
        item["code"]: item["count"] for item in index["filter_domains"]["provinces"]
    }
    assert len(provinces) == 13
    assert sum(provinces.values()) == 3948
    status_counts = index["counts"]["statuses"]
    assert status_counts == {
        "built": 2789,
        "reused_bc": 485,
        "reused_qc": 674,
    }
    target_counts = index["counts"]["target_sources"]
    assert target_counts == {
        "accepted_bc_front_end": 485,
        "accepted_qc_front_end": 674,
        "national_natural_transform_prior": 2789,
    }
    assert (
        sum(not curve["checks_all_pass"] for curve in index["curves"]) == 61
    )


def test_filter_domains_match_the_source_metadata(
    index: dict, metadata_rows: list[dict[str, str]]
) -> None:
    domains = index["filter_domains"]
    rows = metadata_rows

    assert len(domains["provinces"]) == 13
    assert {item["code"] for item in domains["provinces"]} == {
        row["province"] for row in rows
    }
    for item in domains["provinces"]:
        assert item["label"] == exporter.PROVINCE_LABELS[item["code"]]
        assert item["count"] == sum(row["province"] == item["code"] for row in rows)

    tile_pair_counts = Counter((row["tile_id"], row["province"]) for row in rows)
    assert len(domains["tiles"]) == len(tile_pair_counts) == 555
    assert {
        (item["id"], item["province"]): item["count"] for item in domains["tiles"]
    } == dict(tile_pair_counts)
    assert sum(item["count"] for item in domains["tiles"]) == 3948
    assert len(index["counts"]["tiles"]) == 385
    assert sum(index["counts"]["tiles"].values()) == 3948
    assert index["counts"]["tile_province_pairs"] == 555

    for field, domain_name in (
        ("tile_ecozone", "ecozones"),
        ("tile_ecoprovince", "ecoprovinces"),
        ("species", "species"),
        ("species_group", "species_groups"),
        ("target_source", "target_sources"),
        ("status", "statuses"),
    ):
        expected = _counts([row[field] for row in rows])
        assert {
            item["id"]: item["count"] for item in domains[domain_name]
        } == expected
        assert sum(item["count"] for item in domains[domain_name]) == 3948

    species_groups = {row["species"]: row["species_group"] for row in rows}
    assert {
        item["id"]: (item["species_group"], item["count"])
        for item in domains["species"]
    } == {
        species: (group, sum(row["species"] == species for row in rows))
        for species, group in species_groups.items()
    }
    assert len(domains["ecozones"]) == 12
    assert len(domains["ecoprovinces"]) == 36
    assert len(domains["species"]) == 12
    assert len(domains["species_groups"]) == 6
    assert len(domains["target_sources"]) == 3
    assert len(domains["statuses"]) == 3


def test_province_payloads_carry_200_point_arrays(
    index: dict, provinces: dict[str, dict]
) -> None:
    assert len(provinces) == 13
    index_keys = {curve["cell_key"] for curve in index["curves"]}
    seen_keys: set[str] = set()
    total = 0

    for code, payload in provinces.items():
        assert payload["schema_version"] == "national-front-end/1"
        assert payload["artifact"] == "ui_national_front_end_v1"
        assert payload["province"] == code
        assert payload["province_label"] == exporter.PROVINCE_LABELS[code]
        assert payload["ages"] == [1, 200]
        assert payload["count"] == len(payload["curves"])
        total += payload["count"]

        for cell_key, record in payload["curves"].items():
            assert cell_key not in seen_keys
            seen_keys.add(cell_key)
            assert set(record) == {"raw", "chosen"}
            for name in ("raw", "chosen"):
                values = record[name]
                assert len(values) == 200
                assert all(
                    isinstance(value, (int, float))
                    and math.isfinite(value)
                    and value >= 0.0
                    for value in values
                )

    assert total == 3948
    assert len(seen_keys) == 3948
    assert seen_keys == index_keys


def test_source_manifest_hashes_match_the_export(
    index: dict, source_manifest: dict
) -> None:
    outputs = source_manifest["outputs"]
    expected = {
        exporter.CURVES_FILE.as_posix(): outputs["curves"],
        exporter.METADATA_FILE.as_posix(): outputs["curve_metadata"],
    }
    for relative, source_record in expected.items():
        path = ROOT / relative
        record = index["source_hashes"][relative]
        assert path.is_file()
        assert record["sha256"] == source_record["sha256"] == _sha256(path)
        assert record["bytes"] == source_record["bytes"] == path.stat().st_size

    manifest_path = ROOT / exporter.SOURCE_MANIFEST
    manifest_record = index["source_hashes"][exporter.SOURCE_MANIFEST.as_posix()]
    assert manifest_record["sha256"] == _sha256(manifest_path)
    assert manifest_record["bytes"] == manifest_path.stat().st_size
    assert index["source"]["counts"] == source_manifest["counts"]
    assert index["source"]["target_sources"] == source_manifest["target_sources"]
    assert index["source"]["inherited_qc_count"] == 61
    assert index["source"]["inherited_qc_inflections"] == [4, 8]


def test_export_round_trips_to_a_temp_directory(exported: dict) -> None:
    fresh_provinces = exported["provinces"]
    for code, payload in fresh_provinces.items():
        committed = json.loads(
            (BUNDLE / "province" / f"{code}.json").read_text(encoding="utf-8")
        )
        assert payload == committed


def test_check_mode_accepts_the_committed_bundle() -> None:
    result = exporter.check_bundle(ROOT, BUNDLE)
    assert result["ok"] is True
    assert result["curves"] == 3948
    assert result["provinces"] == 13
    assert result["bytes"] == sum(
        path.stat().st_size for path in BUNDLE.rglob("*.json")
    )
    assert len(result["index_sha256"]) == 64


def test_portal_keyboard_shortcuts_are_wired() -> None:
    html = PAGE_HTML.read_text(encoding="utf-8")
    javascript = PAGE_JS.read_text(encoding="utf-8")
    css = PAGE_CSS.read_text(encoding="utf-8")

    assert 'id="nf-announce"' in html
    assert 'aria-live="polite"' in html
    assert 'href="#nf-curve-list"' in html
    assert "Skip to curve list" in html
    assert "Keyboard: / search · ↑/↓ move · Home/End jump · Enter load · Esc leave list" in html
    assert 'aria-keyshortcuts="/ Escape"' in html
    assert (
        'aria-keyshortcuts="ArrowUp ArrowDown Home End Enter Escape"' in html
    )
    assert "function handlePageKeydown(event)" in javascript
    assert "document.addEventListener('keydown', handlePageKeydown)" in javascript
    assert "event.key === '/'" in javascript
    assert "event.key === 'Escape'" in javascript
    assert "function focusCurveList()" in javascript
    assert "function announceLoadedCurve(curve)" in javascript
    assert "announceLoadedCurve(curve);" in javascript
    assert "function isTypingTarget(target)" in javascript
    assert "INPUT" in javascript and "TEXTAREA" in javascript and "isContentEditable" in javascript
    assert ".nf-skip-list" in css
    assert ".nf-keyboard-help" in css


def test_portal_page_and_link_are_wired() -> None:
    for path in (PAGE_HTML, PAGE_JS, PAGE_CSS):
        assert path.is_file()
    html = PAGE_HTML.read_text(encoding="utf-8")
    javascript = PAGE_JS.read_text(encoding="utf-8")
    site_index = SITE_INDEX.read_text(encoding="utf-8")

    assert "national-front-end.js" in html
    assert "national-front-end.css" in html
    assert "public/data/yield_curves/national_front_end" in javascript
    assert "'/index.json'" in javascript or '"/index.json"' in javascript
    assert "'national-front-end/1'" in javascript or '"national-front-end/1"' in javascript
    assert "Showing " in javascript
    assert "3,948" in html
    assert 'href="national-front-end.html"' in site_index
    assert "Open 3,948-curve explorer" in site_index
    assert "</html>" in html
    assert "http://" not in html and "https://" not in html
    assert "http://" not in javascript and "https://" not in javascript
