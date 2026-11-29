"""Tests for the RSYC natural transform v2 (BC/QC core)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from workflows.national.transform import v2
from workflows.national.transform.domains import (
    DOMAIN_IDS,
    DOMAIN_UNKNOWN,
    DomainError,
    assign_domain,
    curve_domains,
    domain_counts,
    harmonise_group,
    unmatched_curves,
    validate_domain_map,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = (
    REPO_ROOT
    / "data/derived/national/assortments/rsyc_tile_production/tile_ecodistrict_weights.csv"
)


def _synthetic_observations() -> pd.DataFrame:
    ages = np.arange(20, 201, 10, dtype=float)
    # Rise to age 80, then a modest landscape decline.
    log_ratio = np.where(
        ages <= 80,
        -2.0 + 3.0 * (ages - 20) / 60.0,
        1.0 - 0.004 * (ages - 80),
    )
    rows = []
    for stratum in ("S1", "S2"):
        for age, value in zip(ages, log_ratio):
            rows.append(
                {
                    "province": "BC",
                    "source": "synthetic",
                    "stratum": stratum,
                    "bec_zone": "CWH",
                    "domain": "coastal_spruce",
                    "group": "spruce_fir",
                    "group_native": "spruce",
                    "age": age,
                    "log_ratio": value + (0.01 if stratum == "S2" else 0.0),
                    "se_log": 0.05,
                    "n_obs": 100,
                    "n_plots": 20,
                    "stable_fit": True,
                    "quality_class": "stable",
                    "v_sane_m3ha": 100.0,
                    "v_rsyc_m3ha": 100.0 * np.exp(-value),
                    "bin_age_min": np.nan,
                    "bin_age_max": np.nan,
                    "in_fit_range": True,
                }
            )
    return pd.DataFrame(rows)


def _synthetic_shares() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "province": ["BC"] * 8,
            "domain": ["coastal_spruce"] * 8,
            "group": ["spruce_fir"] * 8,
            "age_mid": [20, 40, 60, 80, 100, 120, 140, 160],
            "negative_share": [0.0, 0.02, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50],
            "disturbance_share": [0.0] * 8,
            "n": [100.0] * 8,
        }
    )


# ---------------------------------------------------------------------------
# Domain mapping
# ---------------------------------------------------------------------------


def test_domain_ids_and_config_targets_are_complete() -> None:
    assert DOMAIN_UNKNOWN in DOMAIN_IDS
    assert len(DOMAIN_IDS) == len(set(DOMAIN_IDS))
    assert "coastal" in DOMAIN_IDS
    assert "coastal_spruce" in DOMAIN_IDS
    assert "coastal_fir" in DOMAIN_IDS
    assert "boreal_moss" in DOMAIN_IDS
    assert "boreal_lichen" in DOMAIN_IDS
    assert "boreal_mixedwood_white" in DOMAIN_IDS
    assert "boreal_mixedwood_yellow" in DOMAIN_IDS
    assert "boreal_spruce_fir" in DOMAIN_IDS


def test_domain_matching_is_deterministic() -> None:
    first = assign_domain(province="BC", bec_zone="CWH", species_group="spruce")
    assert first == "coastal_spruce"
    for _ in range(50):
        assert assign_domain(province="BC", bec_zone="CWH", species_group="spruce") == first


def test_bec_and_species_group_rules() -> None:
    assert assign_domain(province="BC", bec_zone="CWH", species_group="fir") == "coastal_fir"
    assert assign_domain(province="BC", bec_zone="IDF", species_group="pine") == "dry_interior"
    assert assign_domain(province="BC", bec_zone="MS", species_group="spruce") == "dry_interior"
    assert assign_domain(province="BC", bec_zone="ICH", species_group="larch") == "moist_interior"
    assert assign_domain(province="BC", bec_zone="ESSF", species_group="spruce") == "moist_interior"
    assert (
        assign_domain(province="BC", bec_zone="BWBS", species_group="spruce")
        == "boreal_spruce_fir"
    )
    assert (
        assign_domain(province="BC", bec_zone="BWBS", species_group="deciduous")
        == "boreal_mixedwood"
    )


def test_qc_dom_bio_rules_and_unknown() -> None:
    assert (
        assign_domain(province="QC", dom_bio="Pessière à mousses", species_group="spruce_fir")
        == "boreal_moss"
    )
    assert (
        assign_domain(province="QC", dom_bio="Pessière à lichens", species_group="spruce_fir")
        == "boreal_lichen"
    )
    assert (
        assign_domain(
            province="QC",
            dom_bio="Sapinière à bouleau blanc",
            species_group="spruce_fir",
        )
        == "boreal_mixedwood_white"
    )
    assert (
        assign_domain(
            province="QC",
            dom_bio="Sapinière à bouleau jaune",
            species_group="spruce_fir",
        )
        == "boreal_mixedwood_yellow"
    )
    assert (
        assign_domain(
            province="QC", dom_bio="Érablière à bouleau jaune", species_group="hardwood"
        )
        == "temperate_hardwood"
    )
    assert (
        assign_domain(province="QC", dom_bio="Toundra forestière", species_group="spruce_fir")
        == DOMAIN_UNKNOWN
    )
    assert assign_domain(province="QC", species_group="spruce_fir") == DOMAIN_UNKNOWN


def test_coastal_split_rules() -> None:
    assert assign_domain(province="BC", bec_zone="CWH", species_group="spruce") == "coastal_spruce"
    assert assign_domain(province="BC", bec_zone="CWH", species_group="fir") == "coastal_fir"
    assert assign_domain(province="BC", bec_zone="CWH", species_group="conifer_mixed") == "coastal"
    assert assign_domain(province="BC", bec_zone="CWH", species_group="deciduous") == "coastal"
    assert assign_domain(province="BC", bec_zone="CWH", species_group="pine") == "coastal"
    # The split follows the leading species, not the province label.
    assert assign_domain(province="BC", bec_zone="CWH", species_group="PICE.GLA") == "coastal_spruce"
    assert assign_domain(province="BC", bec_zone="CWH", species_group="ABIE.BAL") == "coastal_fir"


def test_qc_boreal_and_mixedwood_split_rules() -> None:
    assert (
        assign_domain(province="QC", dom_bio="Pessière à mousses", species_group="spruce_fir")
        == "boreal_moss"
    )
    assert (
        assign_domain(province="QC", dom_bio="Pessière à lichens", species_group="spruce_fir")
        == "boreal_lichen"
    )
    assert (
        assign_domain(
            province="QC", dom_bio="Sapinière à bouleau blanc", species_group="spruce_fir"
        )
        == "boreal_mixedwood_white"
    )
    assert (
        assign_domain(
            province="QC", dom_bio="Sapinière à bouleau jaune", species_group="spruce_fir"
        )
        == "boreal_mixedwood_yellow"
    )
    # Deciduous curves stay in the subdomain, not in a generic mixedwood pool.
    assert (
        assign_domain(
            province="QC", dom_bio="Pessière à mousses", species_group="intolerant_hardwood"
        )
        == "boreal_moss"
    )
    assert (
        assign_domain(
            province="QC", dom_bio="Sapinière à bouleau blanc", species_group="intolerant_hardwood"
        )
        == "boreal_mixedwood_white"
    )


def test_split_models_are_separate_not_pooled() -> None:
    models = v2.load_models()
    assert ("BC", "coastal_spruce", "spruce_fir") in models
    assert ("BC", "coastal_fir", "spruce_fir") in models
    assert ("BC", "coastal", "spruce_fir") not in models
    assert ("QC", "boreal_moss", "spruce_fir") in models
    assert ("QC", "boreal_lichen", "spruce_fir") in models
    assert ("QC", "boreal_spruce_fir", "spruce_fir") not in models
    assert ("QC", "boreal_mixedwood_white", "spruce_fir") in models
    assert ("QC", "boreal_mixedwood_yellow", "spruce_fir") in models
    assert ("QC", "boreal_mixedwood", "spruce_fir") not in models


def test_split_single_stratum_holdout_is_explicit() -> None:
    observations = _synthetic_observations()
    # The split synthetic domain has two strata; use only one to emulate a
    # homogeneous split subdomain.
    single = observations[observations["stratum"] == "S1"].copy()
    folds = v2.holdout_folds(single, n_folds=2, seed=7)
    assert folds["stratum"].nunique() == 1
    held = v2.fit_holdout(single, _synthetic_shares(), folds, fold=0, n_boot=0)
    assert held == {}


def test_split_subdomain_without_stable_fit_is_no_model() -> None:
    models = v2.load_models()
    library = pd.DataFrame(
        {
            "tile_id": ["C25"],
            "province": ["QC"],
            "species": ["BROADLEAF"],
            "species_kind": ["group"],
            "model_id": ["m"],
            "b1": [200.0],
            "b2": [0.03],
            "b3": [1.2],
            "b4": [0.0005],
            "basis": ["total"],
            "usable": [True],
        }
    )
    metadata, curves = v2.build_curves(
        library, models, province="QC", mode="potential", weights_path=WEIGHTS
    )
    assert metadata.iloc[0]["domain"] == "boreal_mixedwood_yellow"
    assert metadata.iloc[0]["quality_flag"] == "no_ratio_model"
    assert curves.empty


def test_conflicting_evidence_fails_fast() -> None:
    with pytest.raises(DomainError):
        assign_domain(
            province="BC",
            bec_zone="CWH",
            dom_bio="Pessière à mousses",
            species_group="spruce_fir",
        )


def test_curve_domains_handles_missing_columns() -> None:
    frame = pd.DataFrame(
        {
            "province": ["BC", "QC", "ON"],
            "tile_id": ["F2", "B24", "A24"],
            "species_group": ["spruce", "spruce_fir", "spruce"],
            "tile_ecozone": ["Pacific Maritime", "Boreal Shield East", "Boreal Shield East"],
            "tile_ecoprovince": [
                "Georgia Depression",
                "Southern Boreal Shield",
                "Southern Boreal Shield",
            ],
        }
    )
    domains = curve_domains(frame)
    assert domains.tolist() == ["coastal_spruce", "temperate_hardwood", "boreal_shield_east"]
    validate_domain_map(frame.assign(domain=domains))
    counts = domain_counts(frame.assign(domain=domains))
    assert int(counts.loc[counts.domain == "unknown", "curves"].iloc[0]) == 0
    assert counts["curves"].sum() == len(frame)
    assert unmatched_curves(frame.assign(domain=domains)).empty


def test_unknown_is_explicit_not_silent() -> None:
    frame = pd.DataFrame(
        {
            "province": ["BC"],
            "tile_id": ["E4"],
            "species_group": ["deciduous"],
            "tile_ecozone": ["Not A Mapped Ecozone"],
            "tile_ecoprovince": ["Not A Mapped Ecoprovince"],
        }
    )
    domains = curve_domains(frame)
    assert domains.iloc[0] == DOMAIN_UNKNOWN
    counts = domain_counts(frame.assign(domain=domains))
    assert int(counts.loc[counts.domain == DOMAIN_UNKNOWN, "curves"].iloc[0]) == 1

    # Montane Cordillera is now an explicit national domain, not unknown.
    montane = frame.assign(tile_ecozone="Montane Cordillera")
    assert curve_domains(montane).iloc[0] == "montane"


def test_group_aliases() -> None:
    assert harmonise_group("spruce") == "spruce_fir"
    assert harmonise_group("fir") == "spruce_fir"
    assert harmonise_group("intolerant_hardwood") == "deciduous"
    assert harmonise_group("other_conifer") == "conifer_mixed"
    assert harmonise_group("PINU.CON") == "pinu.con"  # unknown labels stay explicit


# ---------------------------------------------------------------------------
# Ratio fitting
# ---------------------------------------------------------------------------


def test_ratio_fit_shape_anchor_and_coverage() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    key = ("BC", "coastal_spruce", "spruce_fir")
    assert key in models
    potential = models[key]["potential"]
    assert potential.mode == "potential"
    assert potential.age_min == 20
    assert potential.age_max == 200
    grid = np.arange(1, 201, dtype=float)
    fitted = potential.eval_log(grid)
    # Monotone non-decreasing: every step is at least a tiny negative rounding.
    assert np.all(np.diff(fitted) >= -1e-9)
    # Anchored to the observed V100 ratio.
    observations = _synthetic_observations()
    observed_100 = np.exp(
        observations.loc[observations["age"] == 100, "log_ratio"].mean()
    )
    assert potential.eval_ratio([100])[0] == pytest.approx(observed_100, rel=1e-6)
    # Extrapolation is explicit and held flat at the boundary.
    assert potential.extrapolation_mask([1, 19, 100, 200, 201]).tolist() == [
        True,
        True,
        False,
        False,
        True,
    ]
    assert potential.eval_log([1])[0] == pytest.approx(potential.eval_log([20])[0])
    lo, hi = potential.eval_band(grid)
    assert np.all(np.isfinite(lo))
    assert np.all(np.isfinite(hi))
    assert np.all(lo <= hi)


def test_potential_and_landscape_modes_differ_in_shape() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    key = ("BC", "coastal_spruce", "spruce_fir")
    potential = models[key]["potential"]
    landscape = models[key]["landscape"]
    assert landscape.gamma > 0
    assert landscape.anchor_ratio == pytest.approx(potential.anchor_ratio)
    # Both modes agree at the anchor but not at the old-age tail.
    assert landscape.eval_log([100])[0] == pytest.approx(
        potential.eval_log([100])[0], abs=1e-9
    )
    assert landscape.eval_log([160])[0] < potential.eval_log([160])[0]


def test_apply_shape_and_age_coverage() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    profile = models[("BC", "coastal_spruce", "spruce_fir")]["potential"]
    raw = v2.raw_volume(200.0, 0.03, 1.2, 0.0005, np.arange(1, 201))
    volume = raw * profile.eval_ratio(np.arange(1, 201))
    assert np.all(np.isfinite(volume))
    assert np.all(volume >= 0)
    assert len(volume) == 200


def test_profile_round_trip() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    profile = models[("BC", "coastal_spruce", "spruce_fir")]["landscape"]
    restored = v2.RatioProfile.from_dict(profile.to_dict())
    assert restored == profile
    assert np.allclose(restored.eval_ratio([50, 100, 150]), profile.eval_ratio([50, 100, 150]))


# ---------------------------------------------------------------------------
# Application guardrails
# ---------------------------------------------------------------------------


def _tiny_library(basis: str = "total") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cell_key": ["tile:F2|BC|PICE.GLA", "tile:F2|BC|PICE.GLA"],
            "tile_id": ["F2", "F2"],
            "province": ["BC", "BC"],
            "species": ["PICE.GLA", "PICE.GLA"],
            "species_kind": ["species", "species"],
            "model_id": ["m1", "m2"],
            "b1": [220.0, 220.0],
            "b2": [0.03, 0.03],
            "b3": [1.2, 1.2],
            "b4": [0.0005, 0.0005],
            "basis": [basis, basis],
            "usable": [True, True],
        }
    )


def test_total_merchantable_separation_and_no_model() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    total = _tiny_library("total")
    metadata, curves = v2.build_curves(
        total, models, province="BC", mode="potential", weights_path=WEIGHTS
    )
    assert len(metadata) == 2
    assert set(metadata["quality_flag"]) == {"ok"}
    assert len(curves) == 400

    merchantable = _tiny_library("merchantable")
    metadata, curves = v2.build_curves(
        merchantable, models, province="BC", mode="potential", weights_path=WEIGHTS
    )
    assert set(metadata["quality_flag"]) == {"merchantable_quarantined"}
    assert curves.empty


def test_managed_curves_are_quarantined() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    library = _tiny_library("total")
    library["curve_uid"] = [0, 1]
    metadata_side = pd.DataFrame(
        {
            "curve_uid": [0, 1],
            "transform_style": ["natural_5param", "managed_extended"],
            "qc_status": ["ok", "ok"],
            "usable": [True, True],
        }
    )
    metadata, curves = v2.build_curves(
        library,
        models,
        province="BC",
        mode="potential",
        weights_path=WEIGHTS,
        curve_metadata=metadata_side,
    )
    flags = dict(zip(metadata["curve_uid"], metadata["quality_flag"]))
    assert flags[0] == "ok"
    assert flags[1] == "managed_quarantined"
    assert len(curves) == 200


def test_no_silent_fallback_for_unmodelled_domain() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    library = pd.DataFrame(
        {
            "tile_id": ["K4"],
            "province": ["BC"],
            "species": ["BROADLEAF"],
            "species_kind": ["group"],
            "model_id": ["m"],
            "b1": [200.0],
            "b2": [0.03],
            "b3": [1.2],
            "b4": [0.0005],
            "basis": ["total"],
            "usable": [True],
        }
    )
    metadata, curves = v2.build_curves(
        library, models, province="BC", mode="potential", weights_path=WEIGHTS
    )
    assert metadata.iloc[0]["domain"] == "boreal_mixedwood"
    assert metadata.iloc[0]["quality_flag"] == "no_ratio_model"
    assert curves.empty


def test_unsupported_province_fails_fast() -> None:
    models = v2.fit_models(
        _synthetic_observations(), _synthetic_shares(), n_boot=0
    )
    library = _tiny_library("total")
    library["province"] = "AB"
    with pytest.raises(v2.TransformV2Error):
        v2.build_curves(
            library, models, province="AB", mode="potential", weights_path=WEIGHTS
        )


# ---------------------------------------------------------------------------
# Holdout reproducibility
# ---------------------------------------------------------------------------


def test_holdout_split_is_reproducible() -> None:
    observations = _synthetic_observations()
    first = v2.holdout_folds(observations, n_folds=2, seed=7)
    second = v2.holdout_folds(observations, n_folds=2, seed=7)
    pd.testing.assert_frame_equal(first, second)
    assert first["fold"].isin([0, 1]).all()
    assert first["stratum"].nunique() == 2
    assert first.groupby("stratum")["fold"].nunique().max() == 1

    other = v2.holdout_folds(observations, n_folds=2, seed=8)
    assert first["fold"].tolist() != other["fold"].tolist()


def test_holdout_fit_refits_without_held_out_stratum() -> None:
    observations = _synthetic_observations()
    shares = _synthetic_shares()
    folds = v2.holdout_folds(observations, n_folds=2, seed=7)
    full = v2.fit_models(observations, shares, n_boot=0)
    held = v2.fit_holdout(observations, shares, folds, fold=0, n_boot=0)
    assert set(held) <= set(full)
    assert held
    for key in held:
        assert np.isfinite(held[key]["potential"].anchor_ratio)
        assert held[key]["potential"].anchor_ratio == pytest.approx(
            full[key]["potential"].anchor_ratio, rel=0.02
        )


# ---------------------------------------------------------------------------
# Committed model config
# ---------------------------------------------------------------------------


def test_committed_models_are_finite_and_labelled() -> None:
    models = v2.load_models()
    assert models
    for key, profiles in models.items():
        assert key[0] in {"BC", "QC"}
        assert key[1] in DOMAIN_IDS
        assert key[1] != DOMAIN_UNKNOWN
        assert {"potential", "landscape"} <= set(profiles)
        potential = profiles["potential"]
        landscape = profiles["landscape"]
        assert potential.anchor_ratio > 0
        assert potential.anchor_ratio == pytest.approx(landscape.anchor_ratio)
        assert potential.quality_flag
        assert potential.uncertainty
        assert 1 <= potential.age_min <= potential.age_max <= 200
        assert len(potential.lo_grid) == 200
        assert len(potential.hi_grid) == 200
        assert np.all(np.isfinite(np.asarray(potential.lo_grid, dtype=float)))
        assert np.all(np.isfinite(np.asarray(potential.hi_grid, dtype=float)))
        assert np.all(
            np.asarray(potential.lo_grid, dtype=float)
            <= np.asarray(potential.hi_grid, dtype=float) + 1e-12
        )
