"""Tests for the committed RSYC tile -> BEC / QC dom_bio label map."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from workflows.national.transform import local_calibration as lc

REPO_ROOT = Path(__file__).resolve().parents[1]
MAP_PATH = REPO_ROOT / "workflows/national/transform/config/tile_bec_dom_bio.json"
CONFIG_PATH = REPO_ROOT / "workflows/national/transform/config/local_calibration.json"
BUNDLE = REPO_ROOT / "ui/public/data/yield_curves"


def _map() -> dict:
    return json.loads(MAP_PATH.read_text(encoding="utf-8"))


def _observed_plot_labels(province: str) -> dict[str, str]:
    points = pd.DataFrame(json.loads((BUNDLE / f"psp_{province.lower()}.json").read_text(encoding="utf-8"))["points"])
    plots = points.drop_duplicates("plot_id")
    if province == "BC":
        plots = plots.assign(label=plots["bec"].astype(str).str.extract(r"^([A-Z]+)")[0])
        return plots.groupby("tile_id")["label"].agg(lambda values: values.value_counts().index[0]).to_dict()
    return plots.groupby("tile_id")["dom_bio_name"].agg(lambda values: values.value_counts().index[0]).to_dict()


def test_map_covers_every_bc_and_qc_curve_tile() -> None:
    payload = _map()
    assert payload["schema_version"] == "tile-bec-dom-bio/1"
    assert payload["summary"]["tiles"] == 158
    assert payload["summary"]["bc_tiles"] == 65
    assert payload["summary"]["qc_tiles"] == 93

    for province, key in (("BC", "bec_zone"), ("QC", "dom_bio")):
        bundle = json.loads((BUNDLE / f"v2_{province.lower()}.json").read_text(encoding="utf-8"))
        curve_tiles = {
            str(item.get("tile_id", "")).upper() for item in (bundle.get("curves") or {}).values()
        }
        map_tiles = {
            tile for tile, record in payload["tiles"].items() if record["province"] == province
        }
        assert curve_tiles <= map_tiles
        assert all(payload["tiles"][tile][key] for tile in curve_tiles)


def test_observed_psp_pep_labels_are_the_authority() -> None:
    payload = _map()
    for province, observed_key, label_key in (
        ("BC", "bec_observed_zone", "bec_zone"),
        ("QC", "dom_bio_observed", "dom_bio"),
    ):
        observed = _observed_plot_labels(province)
        for tile, label in observed.items():
            record = payload["tiles"][tile]
            assert record["province"] == province
            assert record[observed_key] == label
            assert record[label_key] == label


def test_missing_tiles_are_polygon_labelled_or_explicit_unknown() -> None:
    payload = _map()

    expected = {
        "E4": ("BC", "bec_zone", "BG"),
        "K7": ("BC", "bec_zone", "BWBS"),
        "L1": ("BC", "bec_zone", "CWH"),
        "B29": ("QC", "dom_bio", "Érablière à bouleau jaune"),
        "F32": ("QC", "dom_bio", "Sapinière à bouleau blanc"),
        "H24": ("QC", "dom_bio", "Pessière à lichens"),
        "K24": ("QC", "dom_bio", "Toundra forestière"),
    }
    for tile, (province, key, label) in expected.items():
        record = payload["tiles"][tile]
        assert record["province"] == province
        assert record[key] == label
        assert record["confidence"] in {"low", "medium", "high"}

    # M29 has no polygon intersection and no authoritative polygon within the
    # 25 km threshold, so it stays explicitly unknown rather than defaulting.
    m29 = payload["tiles"]["M29"]
    assert m29["dom_bio"] == "unknown"
    assert m29["dom_bio_source"] == "unknown"
    assert m29["confidence"] == "none"
    assert payload["summary"]["unresolved"] == ["M29"]

    # Observed labels outrank the polygon where they disagree.
    c26 = payload["tiles"]["C26"]
    assert c26["dom_bio_observed"] == "Sapinière à bouleau jaune"
    assert c26["dom_bio"] == "Sapinière à bouleau jaune"
    assert c26["dom_bio_conflict"] == {"observed_code": "4", "polygon_code": "3"}
    assert c26["dom_bio_observed_share"] == 74 / 161
    assert c26["confidence"] == "medium"


def test_map_loader_excludes_unknown_and_config_points_at_map() -> None:
    maps = lc.load_tile_bec_maps()
    assert len(maps["BC"]) == 65
    assert len(maps["QC"]) == 92  # 93 map records, one explicit unknown
    assert "M29" not in maps["QC"]
    assert _map()["tiles"]["M29"]["dom_bio"] == "unknown"

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert config["tile_label_map"] == "tile_bec_dom_bio.json"
    parsed = lc.CalibrationConfig.load(CONFIG_PATH)
    assert parsed.tile_label_map == MAP_PATH
