"""Tests for per-curve local and species/BEC v2 calibration."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from workflows.national.transform import local_calibration as lc

REPO_ROOT = Path(__file__).resolve().parents[1]
BUNDLE = REPO_ROOT / "ui/public/data/yield_curves"
CONFIG = lc.CalibrationConfig.load()
FORMER_MISSING_LABEL_TILES = frozenset(
    {
        "E4", "I1", "K7", "L1", "L4", "L7", "M2", "M4", "N2", "N6", "O2", "O4",
        "P2", "P3", "Q2", "B29", "F32", "G23", "H23", "H24", "H25", "H26", "I23",
        "I24", "I25", "I26", "I27", "J23", "J24", "J25", "J26", "J27", "J28",
        "J29", "J33", "K23", "K24", "K25", "K26", "K27", "K28", "K29", "L24",
        "L25", "L26", "L27", "L28", "L29", "M25", "M27", "M28", "M29",
    }
)


def _five(t: np.ndarray, b1: float = 400.0, b2: float = 0.03, b3: float = 1.2, b4: float = 0.0) -> np.ndarray:
    return lc._five_param(np.asarray(t, dtype=float), b1, b2, b3, b4)


def _points(
    *,
    tile_id: str,
    species: str,
    group: str,
    bec: str,
    ages: list[float],
    volumes: list[float],
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "tile_id": tile_id,
            "species": species,
            "group": group,
            "bec_key": bec,
            "age": ages,
            "value": volumes,
        }
    )


def _curve(
    *,
    uid: int = 1,
    province: str = "BC",
    tile_id: str,
    species: str,
    species_group: str,
    group: str,
    bec: str,
    raw: np.ndarray | None = None,
    potential: np.ndarray | None = None,
    landscape: np.ndarray | None = None,
    label_confidence: str = "unknown",
) -> lc.CurveInput:
    raw_values = np.asarray(raw if raw is not None else _five(lc.AGES), dtype=float)
    potential_values = potential if potential is not None else None
    landscape_values = landscape if landscape is not None else None
    return lc.CurveInput(
        uid=uid,
        province=province,
        tile_id=tile_id,
        species=species,
        species_group=species_group,
        group=group,
        domain="test",
        quality="thin",
        bec=bec,
        species_rule=lc._species_rule(province, species, species_group, CONFIG),
        raw=tuple(float(value) for value in raw_values),
        potential=tuple(float(value) for value in potential_values) if potential_values is not None else None,
        landscape=tuple(float(value) for value in landscape_values) if landscape_values is not None else None,
        label_confidence=label_confidence,
    )


def _even_ages(start: int, stop: int, step: int = 10, per_bin: int = 4) -> list[float]:
    ages: list[float] = []
    for age in range(start, stop + 1, step):
        ages.extend([float(age)] * per_bin)
    return ages


def test_local_species_fit_is_selected_and_used_as_curve() -> None:
    ages = _even_ages(20, 160)
    points = _points(
        tile_id="T1",
        species="SB",
        group="conifer_mixed",
        bec="CWH",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    curve = _curve(tile_id="T1", species="PICE.MAR", species_group="spruce", group="spruce_fir", bec="CWH")

    calibration = lc.select_calibration(curve, points, CONFIG)
    assert calibration.kind == "local_species_fit"
    assert calibration.anchor is not None
    assert calibration.anchor.species_key == "SB"
    assert calibration.volume_potential is not None
    assert calibration.volume_potential[99] == pytest.approx(float(_five(np.array([100.0]))[0]), rel=0.15)

    gate = lc.evaluate_gate(calibration, CONFIG)
    assert gate.coverage == "modelled"
    assert gate.species_match is True
    assert gate.bec_match is True
    assert gate.disposition == "operational"


def test_qc_group_level_species_match_uses_the_documented_group() -> None:
    ages = _even_ages(30, 150)
    points = _points(
        tile_id="Q1",
        species="spruce_fir",
        group="spruce_fir",
        bec="Pessière à mousses",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    curve = _curve(
        province="QC",
        tile_id="Q1",
        species="PICE.MAR",
        species_group="spruce",
        group="spruce_fir",
        bec="Pessière à mousses",
    )
    calibration = lc.select_calibration(curve, points, CONFIG)
    assert calibration.kind == "local_species_fit"
    assert calibration.anchor is not None
    assert calibration.anchor.species_key == "spruce_fir"
    assert calibration.anchor.species_kind == "group"


def test_uid_1023_stays_no_model_when_tile_has_no_black_spruce() -> None:
    # F3 has fir (FD/PSEU.MEN) and pine points, but zero PICE.MAR (SB).
    ages = _even_ages(60, 160)
    points = _points(
        tile_id="F3",
        species="FD",
        group="conifer_mixed",
        bec="CWH",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    potential = _five(lc.AGES) * 3.845332
    curve = _curve(
        uid=1023,
        tile_id="F3",
        species="PICE.MAR",
        species_group="spruce",
        group="spruce_fir",
        bec="CWH",
        potential=potential,
        landscape=potential,
    )

    calibration = lc.select_calibration(curve, points, CONFIG)
    gate = lc.evaluate_gate(calibration, CONFIG)
    assert calibration.kind == "no_model"
    assert calibration.reason == "no_species_points"
    assert gate.coverage == "no_model"
    assert gate.disposition == "no_model"
    assert gate.species_match is False
    assert calibration.local_n == 0


def test_local_level_scales_domain_shape_to_local_v100() -> None:
    ages = [70.0, 72.0, 74.0, 80.0, 82.0, 84.0, 90.0, 92.0, 94.0, 100.0, 102.0, 104.0]
    points = _points(
        tile_id="T2",
        species="PL",
        group="pine",
        bec="IDF",
        ages=ages,
        volumes=[200.0] * len(ages),
    )
    raw = np.full(len(lc.AGES), 100.0)
    shape = np.full(len(lc.AGES), 120.0)
    curve = _curve(
        tile_id="T2",
        species="PINU.CON",
        species_group="pine",
        group="pine",
        bec="IDF",
        raw=raw,
        potential=shape,
        landscape=shape,
    )

    calibration = lc.select_calibration(curve, points, CONFIG)
    assert calibration.kind == "local_level"
    assert calibration.volume_potential is not None
    assert calibration.volume_potential[99] == pytest.approx(200.0, rel=1e-9)
    # The domain shape is kept: every age is scaled by the same factor.
    ratio = calibration.volume_potential / shape
    assert np.allclose(ratio, ratio[0])
    gate = lc.evaluate_gate(calibration, CONFIG)
    assert gate.disposition == "operational"


def test_donor_requires_matching_species_and_bec() -> None:
    ages = _even_ages(20, 140)
    points = _points(
        tile_id="T3",
        species="SB",
        group="conifer_mixed",
        bec="SBS",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    same_bec = _curve(tile_id="T9", species="PICE.MAR", species_group="spruce", group="spruce_fir", bec="SBS")
    other_bec = _curve(tile_id="T9", species="PICE.MAR", species_group="spruce", group="spruce_fir", bec="CWH")
    wrong_species = _curve(tile_id="T9", species="ABIE.BAL", species_group="fir", group="spruce_fir", bec="SBS")

    donor = lc.select_calibration(same_bec, points, CONFIG)
    assert donor.kind == "donor_species_bec"
    assert donor.anchor is not None
    assert donor.anchor.species_key == "SB"
    assert lc.evaluate_gate(donor, CONFIG).disposition == "review_required"

    assert lc.select_calibration(other_bec, points, CONFIG).kind == "no_model"
    assert lc.select_calibration(wrong_species, points, CONFIG).kind == "no_model"
    assert lc.evaluate_gate(donor, CONFIG).disposition != "operational_donor"


def test_donor_tier_thresholds_are_pre_registered() -> None:
    tier = CONFIG.donor_tier
    assert tier is not None
    assert tier["pre_registered"] is True
    assert tier["min_n"] == 20
    assert tier["min_bins"] == 5
    assert tier["bias_max_log"] == 0.15
    assert tier["within_20_min"] == 0.75
    assert tier["require_quality_ok"] is True
    assert tier["label_confidence"] == ["high", "medium"]
    assert tier["local_level_ratio_max"] == 2.0


def test_validated_donor_tier_promotes_only_when_all_pre_registered_checks_pass() -> None:
    ages = _even_ages(20, 160)
    points = _points(
        tile_id="T3",
        species="SB",
        group="conifer_mixed",
        bec="SBS",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    curve = _curve(
        tile_id="T9",
        species="PICE.MAR",
        species_group="spruce",
        group="spruce_fir",
        bec="SBS",
        label_confidence="high",
    )
    calibration = lc.select_calibration(curve, points, CONFIG)
    assert calibration.kind == "donor_species_bec"
    gate = lc.evaluate_gate(calibration, CONFIG)
    assert gate.disposition == "operational_donor"
    assert gate.reason_code == "donor_species_bec_validated"
    assert gate.gate_failures == ()


def test_donor_tier_rejects_low_label_confidence_and_thin_bins() -> None:
    ages = _even_ages(20, 160)
    points = _points(
        tile_id="T3",
        species="SB",
        group="conifer_mixed",
        bec="SBS",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    low_confidence = _curve(
        tile_id="T9",
        species="PICE.MAR",
        species_group="spruce",
        group="spruce_fir",
        bec="SBS",
        label_confidence="low",
    )
    gate = lc.evaluate_gate(lc.select_calibration(low_confidence, points, CONFIG), CONFIG)
    assert gate.disposition == "review_required"
    assert gate.reason_code == "donor_tier_gate"
    assert "label_confidence" in gate.gate_failures

    thin_ages = [20.0] * 5 + [40.0] * 5 + [60.0] * 5 + [80.0] * 5
    thin_points = _points(
        tile_id="T3",
        species="SB",
        group="conifer_mixed",
        bec="SBS",
        ages=thin_ages,
        volumes=[float(value) for value in _five(np.asarray(thin_ages))],
    )
    thin = _curve(
        tile_id="T9",
        species="PICE.MAR",
        species_group="spruce",
        group="spruce_fir",
        bec="SBS",
        label_confidence="high",
    )
    gate = lc.evaluate_gate(lc.select_calibration(thin, thin_points, CONFIG), CONFIG)
    assert gate.disposition == "review_required"
    assert gate.reason_code == "donor_tier_gate"
    assert "donor_min_bins" in gate.gate_failures


def test_donor_tier_rejects_local_level_contradiction() -> None:
    donor_ages = _even_ages(20, 160)
    donor_points = _points(
        tile_id="T3",
        species="SB",
        group="conifer_mixed",
        bec="SBS",
        ages=donor_ages,
        volumes=[float(value) for value in _five(np.asarray(donor_ages))],
    )
    local_ages = [80.0] * 3 + [90.0] * 3 + [100.0] * 3
    local_points = _points(
        tile_id="T9",
        species="SB",
        group="conifer_mixed",
        bec="SBS",
        ages=local_ages,
        volumes=[10.0] * len(local_ages),
    )
    points = pd.concat([donor_points, local_points], ignore_index=True)
    curve = _curve(
        tile_id="T9",
        species="PICE.MAR",
        species_group="spruce",
        group="spruce_fir",
        bec="SBS",
        label_confidence="high",
    )
    calibration = lc.select_calibration(curve, points, CONFIG)
    assert calibration.kind == "donor_species_bec"
    assert calibration.local_n == 9
    assert calibration.local_v100 == pytest.approx(10.0)
    gate = lc.evaluate_gate(calibration, CONFIG)
    assert gate.disposition == "review_required"
    assert gate.reason_code == "donor_tier_gate"
    assert "local_level_contradiction" in gate.gate_failures


def test_group_anchor_is_not_applied_across_a_species_gap() -> None:
    ages = _even_ages(30, 150)
    points = _points(
        tile_id="F3",
        species="FD",
        group="conifer_mixed",
        bec="CWH",
        ages=ages,
        volumes=[float(value) for value in _five(np.asarray(ages))],
    )
    # A spruce/fir curve must not use the deer/Douglas-fir group just because
    # the old domain/group anchor pooled them.
    curve = _curve(tile_id="F3", species="PICE.MAR", species_group="spruce", group="spruce_fir", bec="CWH")
    calibration = lc.select_calibration(curve, points, CONFIG)
    assert calibration.kind == "no_model"
    assert calibration.reason == "no_species_points"


def test_coverage_counts_conserve_and_no_model_is_not_operational() -> None:
    frame = pd.DataFrame(
        [
            {"province": "BC", "curve_uid": 1, "coverage": "modelled", "disposition": "operational", "reason_code": "local_species_fit"},
            {"province": "BC", "curve_uid": 2, "coverage": "modelled", "disposition": "review_required", "reason_code": "donor_species_bec"},
            {"province": "BC", "curve_uid": 3, "coverage": "modelled", "disposition": "excluded", "reason_code": "invalid_zero_in_fitted_range"},
            {"province": "BC", "curve_uid": 4, "coverage": "no_model", "disposition": "no_model", "reason_code": "no_species_points"},
            {"province": "QC", "curve_uid": 5, "coverage": "modelled", "disposition": "operational", "reason_code": "local_level"},
            {"province": "QC", "curve_uid": 6, "coverage": "modelled", "disposition": "operational_donor", "reason_code": "donor_species_bec_validated"},
        ]
    )
    counts = lc.summarise_records(frame)
    totals = counts["totals"]
    assert totals == {
        "curves": 6,
        "modelled": 5,
        "operational": 3,
        "operational_local": 2,
        "operational_donor": 1,
        "review_required": 1,
        "excluded": 1,
        "no_model": 1,
    }
    assert counts["by_province"]["BC"]["curves"] == 4
    assert counts["by_province"]["QC"]["curves"] == 2
    assert counts["reasons"]["no_model"] == {"no_species_points": 1}
    assert counts["reasons"]["operational_donor"] == {"donor_species_bec_validated": 1}


@pytest.mark.skipif(not (BUNDLE / "v2_bc.json").exists(), reason="committed v2 bundle not present")
def test_committed_bundle_recomputes_without_cross_species_and_conserves(tmp_path: Path) -> None:
    mix = pd.DataFrame(
        {
            "model_id": [
                "rsyc_volume_national_tile_coniferous_f3",
                "rsyc_volume_national_tile_broadleaf_f3",
                "rsyc_volume_national_tile_coniferous_b24",
                "rsyc_volume_national_tile_broadleaf_b24",
            ],
            "area_ha": [10_000.0, 5_000.0, 20_000.0, 7_500.0],
        }
    )
    mix_path = tmp_path / "mix.csv"
    mix.to_csv(mix_path, index=False)
    result = lc.run_calibration(
        bundle_dir=BUNDLE,
        config_path=lc.CONFIG_PATH,
        ws4_mix_path=mix_path,
    )
    status = result["status"]
    totals = status["after"]["totals"]
    assert totals["curves"] == 1159
    assert totals["curves"] == totals["modelled"] + totals["no_model"]
    assert totals["modelled"] == totals["operational"] + totals["review_required"] + totals["excluded"]
    # 1392 and 1393 (QC G32 PICE.GLA/PICE.MAR) became reachable validated
    # donors after the QC v4.13 casebook stripped their review payloads: the
    # local-level branch cannot run without a shape, so the unchanged donor
    # tier applies.  Both have donor_n=1092, donor_bins=22, quality ok, high
    # label confidence, and a 1.15 local level ratio, so they pass the frozen
    # donor gate.  The previous 446/194/252 snapshot predates that change.
    #
    # P4.4 then gave the 485 BC rematch curves their 200-point v2 shapes.
    # Eight curves that already had 10-30 local observations in at least two
    # 10-year bins, but fewer than five bins for a local fit, now reach the
    # local-level branch: 1143, 1149, 2673, and 2676 become newly operational;
    # 2397 and 2402 move from validated donor to local_level but stay
    # operational; 1437 and 2103 leave validated-donor operation because their
    # local-level comparison fails (strict_comparison_gate and
    # psp_pep_comparison).  The net is +2 operational over the P4.1 snapshot
    # (450 vs 448): operational_local 193 -> 199 and operational_donor
    # 255 -> 251.  This is not cross-species drift: each operational local
    # keeps its documented species/group and BEC match.
    assert totals["operational"] == 450
    assert totals["operational_local"] == 199
    assert totals["operational_donor"] == 251
    assert totals["review_required"] == 203
    assert totals["no_model"] == 506
    assert totals["operational"] == totals["operational_local"] + totals["operational_donor"]
    assert status["point_sources"]["BC"]["psp_bc"] == 20419
    assert status["point_sources"]["QC"]["qc_pep_sample"] == 8602

    frame = result["frame"]
    operational = frame[frame["disposition"] == "operational"]
    assert not operational.empty
    assert operational["species_match"].all()
    assert operational["bec_match"].all()
    # A donor never becomes operational without local validation.
    assert not (operational["calibration"] == "donor_species_bec").any()
    validated = frame[frame["disposition"] == "operational_donor"]
    assert len(validated) == 251
    assert (validated["calibration"] == "donor_species_bec").all()
    assert validated["label_confidence"].isin(["high", "medium"]).all()
    assert (validated["donor_n"] >= 20).all()
    assert (validated["donor_bins"] >= 5).all()

    # The P4.4 shape addition is the only reason these counts moved; pin the
    # eight affected curves so a future bundle edit cannot silently absorb a
    # different local-level promotion or donor demotion.
    rematch = frame.set_index("curve_uid")
    local_level_operational = rematch.loc[[1143, 1149, 2397, 2402, 2673, 2676]]
    assert (local_level_operational["calibration"] == "local_level").all()
    assert (local_level_operational["disposition"] == "operational").all()
    demoted = rematch.loc[[1437, 2103]]
    assert (demoted["disposition"] == "review_required").all()
    assert set(demoted["reason_code"]) == {
        "strict_comparison_gate",
        "psp_pep_comparison",
    }

    uid = frame[frame["curve_uid"] == 1023].iloc[0]
    assert uid["disposition"] == "no_model"
    assert uid["calibration"] == "no_model"
    assert uid["local_n"] == 0
    assert uid["donor_n"] == 0

    # The extended tile map fills the 328 formerly missing-label curves without
    # promoting any of them: they become donor review or remain no_model.
    former = frame[frame["tile_id"].isin(FORMER_MISSING_LABEL_TILES)]
    assert len(former) == 328
    assert not (former["disposition"] == "operational").any()
    assert (former["calibration"] == "donor_species_bec").sum() == 66
    assert (former["reason_code"] == "missing_bec").sum() == 5  # M29 is explicit unknown
    assert (former["reason_code"] == "no_species_points").sum() == 257
    assert status["after"]["reasons"]["no_model"]["missing_bec"] == 5
    assert status["donor_evidence"]["available"] is True
    assert status["donor_evidence"]["overall"]["curves"] == len(
        frame[frame["calibration"] == "donor_species_bec"]
    )

    coverage = status["coverage_ws4"]
    assert coverage["available"] is True
    assert coverage["operational_share_of_mapped"] >= 0.0
    assert coverage["operational_share_of_mapped"] <= 1.0
    assert math.isclose(
        sum(coverage["area_ha"].values()),
        coverage["mapped_area_ha"],
        rel_tol=1e-9,
    )
