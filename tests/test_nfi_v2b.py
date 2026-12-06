"""Tests for the national NFI Boudewyn volume-to-biomass model."""

from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from workflows.national.biomass import nfi_v2b

PARAMETER_DIR = REPO_ROOT / "workflows/national/biomass/parameters"

EXPECTED_MANIFEST = {
    "B3": {
        "file": "appendix2_table3.csv",
        "rows": 1816,
        "sha256": "e4caf94bf9cff06111366b1be28c4d4d802be3a98c98e2f88322c18765f0a59e",
    },
    "B4": {
        "file": "appendix2_table4.csv",
        "rows": 1816,
        "sha256": "dc9314f4f3d6902be5119afc9275a8215d8a3f7d7a4c77885a724dc62f9cc67d",
    },
    "B5": {
        "file": "appendix2_table5.csv",
        "rows": 638,
        "sha256": "af7594abe21e15860d416be74973ea271b76534b92a933bd7e3dc9a30064e680",
    },
    "B6_vol": {
        "file": "appendix2_table6.csv",
        "rows": 1816,
        "sha256": "85d2efa1028efc7e7d850a9b45eca60a8a9376f36b08ba834dff95a6fb925e92",
    },
    "B7_vol": {
        "file": "appendix2_table7.csv",
        "rows": 1816,
        "sha256": "9b0f66b746c2cf79e5188102156fefef10877f347591d90128804c7863cfda6d",
    },
    "B14": {
        "file": "appendix6_table14.csv",
        "rows": 2755,
        "sha256": "05f4edd6f311330fbe3d91a051da47e7c0627ad297295aba1bdb842a4094bcca",
    },
}

PUBLISHED_EXAMPLES = (
    (
        "PSEU.MEN",
        "BC",
        13,
        350.0,
        {
            "b_total": 241.36172726431096,
            "b_bark": 33.208857736082024,
            "b_branches": 24.007071172931067,
            "b_foliage": 6.034925913994719,
        },
    ),
    (
        "PICE.MAR",
        "AB",
        5,
        120.0,
        {
            "b_total": 136.02285792991046,
            "b_bark": 13.624579662986115,
            "b_branches": 14.087468680437196,
            "b_foliage": 8.869390734377868,
        },
    ),
    (
        "PINU.BAN",
        "ON",
        6,
        300.0,
        {
            "b_total": 176.02889077858492,
            "b_bark": 13.479813897253619,
            "b_branches": 14.259908881485917,
            "b_foliage": 7.551892299496598,
        },
    ),
)


def test_parameter_hash_and_row_count() -> None:
    manifest = nfi_v2b.parameter_manifest()
    assert manifest == EXPECTED_MANIFEST

    table3a = PARAMETER_DIR / "appendix2_table3a.csv"
    assert hashlib.sha256(table3a.read_bytes()).hexdigest() == (
        "639062860d58e6ef96a713fc6c1ee820fe4bbb2b15933188472ba7e373001a0b"
    )
    with table3a.open(newline="", encoding="utf-8-sig") as handle:
        assert sum(1 for _ in handle) == 9061


@pytest.mark.parametrize(
    ("species", "jurisdiction", "ecozone", "volume", "expected"),
    PUBLISHED_EXAMPLES,
)
def test_published_examples(
    species: str,
    jurisdiction: str,
    ecozone: int,
    volume: float,
    expected: dict[str, float],
) -> None:
    result = nfi_v2b.v2b(volume, species, jurisdiction, ecozone)
    for component, value in expected.items():
        assert result[component] == pytest.approx(value, rel=1e-6)


def test_capped_vs_uncapped_web_mode() -> None:
    capped = nfi_v2b.v2b(200.0, "PINU.CON", "BC", 14, include_props=True)
    uncapped = nfi_v2b.v2b(
        200.0, "PINU.CON", "BC", 14, caps=False, include_props=True
    )

    assert capped["b_total"] == pytest.approx(134.84281035140117, rel=1e-12)
    assert uncapped["b_total"] == pytest.approx(148.3646220046531, rel=1e-12)
    assert uncapped["b_total"] > capped["b_total"]
    assert uncapped["b_total"] - capped["b_total"] == pytest.approx(
        13.52181165325193, rel=1e-12
    )
    for result in (capped, uncapped):
        assert sum(result[key] for key in ("p_sw", "p_sb", "p_br", "p_fl")) == (
            pytest.approx(1.0)
        )
    assert uncapped["p_sb"] > capped["p_sb"]


def test_agb_to_volume_round_trip() -> None:
    cases = (
        ("PSEU.MEN", "BC", 13, 350.0),
        ("PICE.MAR", "AB", 5, 120.0),
        ("PINU.BAN", "ON", 6, 300.0),
        ("PINU.CON", "BC", 14, 200.0),
    )
    for species, jurisdiction, ecozone, volume in cases:
        for caps in (True, False):
            agb = nfi_v2b.v2b(
                volume, species, jurisdiction, ecozone, caps=caps
            )["b_total"]
            inverted = nfi_v2b.invert_agb_to_volume(
                agb, species, jurisdiction, ecozone, caps=caps
            )
            assert inverted["converged"] is True
            assert inverted["monotonic"] is True
            assert math.isclose(
                inverted["vol_merchantable"], volume, rel_tol=1e-6, abs_tol=1e-9
            )
            assert math.isclose(
                inverted["value_check"], agb, rel_tol=1e-6, abs_tol=1e-9
            )


def test_total_to_merchantable_round_trip() -> None:
    cases = (
        ("PSEU.MEN", "BC", 13),
        ("PICE.MAR", "AB", 5),
        ("PINU.BAN", "ON", 6),
        ("PINU.CON", "BC", 14),
    )
    for species, jurisdiction, ecozone in cases:
        for total_volume in (100.0, 300.0, 600.0):
            merchantable = nfi_v2b.vol_total_to_merchantable(
                total_volume, species, jurisdiction, ecozone
            )["vol_merchantable"]
            inverted = nfi_v2b.invert_total_to_merchantable(
                merchantable, species, jurisdiction, ecozone
            )
            assert inverted["converged"] is True
            assert inverted["monotonic"] is True
            assert math.isclose(
                inverted["vol_total"],
                total_volume,
                rel_tol=1e-6,
                abs_tol=1e-9,
            )


def test_non_convergence_is_fail_closed() -> None:
    result = nfi_v2b.invert_agb_to_volume(
        1.0e9, "PSEU.MEN", "BC", 13
    )
    assert result["converged"] is False
    assert math.isnan(result["vol_merchantable"])
    assert "outside the bracket" in result["error"]

    result = nfi_v2b.invert_total_to_merchantable(
        1.0e9, "PSEU.MEN", "BC", 13
    )
    assert result["converged"] is False
    assert math.isnan(result["vol_total"])


def test_unknown_inputs_fail_loudly() -> None:
    with pytest.raises(nfi_v2b.NFIModelError, match="unrecognized species"):
        nfi_v2b.v2b(200.0, "BAD", "BC", 14)
    with pytest.raises(nfi_v2b.NFIModelError, match="unknown jurisdiction"):
        nfi_v2b.v2b(200.0, "PSEU.MEN", "ZZ", 14)
    with pytest.raises(nfi_v2b.NFIModelError, match="ecozone must be"):
        nfi_v2b.v2b(200.0, "PSEU.MEN", "BC", 99)
    with pytest.raises(nfi_v2b.NFIModelError, match="no B3 parameters"):
        nfi_v2b.v2b(200.0, "PSEU.MEN", "NU", 14)
    with pytest.raises(nfi_v2b.NFIModelError, match="non-negative"):
        nfi_v2b.v2b(-1.0, "PSEU.MEN", "BC", 14)
