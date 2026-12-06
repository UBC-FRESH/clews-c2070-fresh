"""Tests for the national RSYC v2 prototype (domains, levels, flags)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from workflows.national.transform import national, v2
from workflows.national.transform.domains import (
    DOMAIN_UNKNOWN,
    assign_domain,
    curve_domains,
)

# ---------------------------------------------------------------------------
# National domain map
# ---------------------------------------------------------------------------


def test_national_domains_are_explicit() -> None:
    assert (
        assign_domain(
            province="ON", ecozone="Boreal Shield East", species_group="spruce"
        )
        == "boreal_shield_east"
    )
    assert (
        assign_domain(
            province="AB", ecozone="Boreal Shield West", species_group="pine"
        )
        == "boreal_shield_west"
    )
    assert (
        assign_domain(
            province="NB", ecozone="Atlantic Maritime", species_group="spruce"
        )
        == "atlantic"
    )
    assert (
        assign_domain(
            province="NB", ecozone="Atlantic Maritime", species_group="deciduous"
        )
        == "temperate_hardwood"
    )
    assert (
        assign_domain(province="NT", ecozone="Taiga Plains", species_group="spruce")
        == "taiga"
    )
    assert (
        assign_domain(
            province="NU", ecozone="Hudson Plains", species_group="spruce"
        )
        == "hudson_plains"
    )
    assert (
        assign_domain(
            province="AB", ecozone="Montane Cordillera", species_group="pine"
        )
        == "montane"
    )


def test_bc_qc_core_rules_are_preserved() -> None:
    assert (
        assign_domain(province="BC", bec_zone="CWH", species_group="spruce")
        == "coastal_spruce"
    )
    assert (
        assign_domain(province="BC", bec_zone="CWH", species_group="fir")
        == "coastal_fir"
    )
    assert (
        assign_domain(
            province="QC", dom_bio="Pessière à mousses", species_group="spruce_fir"
        )
        == "boreal_moss"
    )
    assert (
        assign_domain(
            province="QC",
            dom_bio="Sapinière à bouleau blanc",
            species_group="deciduous",
        )
        == "boreal_mixedwood_white"
    )


def test_no_province_only_default() -> None:
    # Province alone must never silently become a BC domain.
    assert assign_domain(province="ON", species_group="spruce") == DOMAIN_UNKNOWN
    assert (
        assign_domain(
            province="XX", ecozone="Not A Mapped Ecozone", species_group="spruce"
        )
        == DOMAIN_UNKNOWN
    )
    frame = pd.DataFrame(
        {
            "province": ["ON", "AB", "NB", "NT", "NU"],
            "tile_id": ["T1", "T2", "T3", "T4", "T5"],
            "species_group": ["spruce", "pine", "spruce", "spruce", "spruce"],
            "tile_ecozone": [
                "Boreal Shield East",
                "Boreal Shield West",
                "Atlantic Maritime",
                "Taiga Plains",
                "Hudson Plains",
            ],
            "tile_ecoprovince": ["a", "b", "c", "d", "e"],
        }
    )
    assert curve_domains(frame).tolist() == [
        "boreal_shield_east",
        "boreal_shield_west",
        "atlantic",
        "taiga",
        "hudson_plains",
    ]


# ---------------------------------------------------------------------------
# Tile -> ecozone map
# ---------------------------------------------------------------------------


def _weights(path: Path) -> Path:
    frame = pd.DataFrame(
        {
            "tile_id": ["T1", "T1", "T2", "T2", "T3"],
            "ecozone": ["Eco A", "Eco B", "Eco B", "Eco A", "Eco C"],
            "ecoprovince": ["PA", "PB", "PB", "PA", "PC"],
            "intersection_area_ha": [300.0, 100.0, 50.0, 50.0, 10.0],
        }
    )
    frame.to_csv(path, index=False)
    return path


def test_tile_ecozone_is_deterministic_and_tie_broken(tmp_path: Path) -> None:
    path = _weights(tmp_path / "weights.csv")
    first = national.load_tile_ecology(path)
    second = national.load_tile_ecology(path)
    pd.testing.assert_frame_equal(first, second)
    mapping = dict(zip(first["tile_id"], first["tile_ecozone"]))
    assert mapping == {"T1": "Eco A", "T2": "Eco A", "T3": "Eco C"}
    t1 = first[first["tile_id"] == "T1"].iloc[0]
    assert t1["dominant_area_ha"] == 300.0
    assert t1["dominant_share"] == pytest.approx(0.75)


def test_tile_ecozone_sample_cross_check_does_not_override(tmp_path: Path) -> None:
    path = _weights(tmp_path / "weights.csv")
    sample = pd.DataFrame(
        {
            "tile_id": ["T1", "T1", "T1", "T2"],
            "ecozone": ["Eco B", "Eco B", "Eco B", "Eco B"],
        }
    )
    frame = national.load_tile_ecology(path, sample)
    t1 = frame[frame["tile_id"] == "T1"].iloc[0]
    assert t1["tile_ecozone"] == "Eco A"
    assert t1["sample_ecozone"] == "Eco B"
    assert bool(t1["sample_agrees"]) is False


def test_tile_ecology_does_not_invent_a_default(tmp_path: Path) -> None:
    path = _weights(tmp_path / "weights.csv")
    ecology = national.load_tile_ecology(path)
    frame = national.attach_tile_ecology(
        pd.DataFrame({"tile_id": ["MISSING"]}), ecology
    )
    assert bool(frame.iloc[0]["tile_ecology_missing"]) is True
    assert frame.iloc[0]["tile_ecozone"] == DOMAIN_UNKNOWN


# ---------------------------------------------------------------------------
# Level fitting
# ---------------------------------------------------------------------------


def _levels_config() -> dict:
    config = national.load_config()
    config["min_cell_n"] = 20
    config["min_age_bins"] = 2
    config["ok_cell_n"] = 40
    config["ok_age_bins"] = 3
    config["mid_age_min"] = 31
    config["mid_age_max"] = 130
    return config


def _synthetic_curve(
    *, province: str = "ON", domain: str = "boreal_spruce_fir"
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "curve_uid": [0],
            "model_id": ["synthetic"],
            "tile_id": ["T1"],
            "province": [province],
            "species": ["PICE.GLA"],
            "group": ["spruce_fir"],
            "domain": [domain],
            "tile_ecozone": ["Boreal Shield East"],
            "tile_ecoprovince": ["Boreal Shield East"],
            "basis": ["total"],
            "managed": [False],
            "usable": [True],
            "species_group_known": [True],
            "b1": [300.0],
            "b2": [0.03],
            "b3": [1.2],
            "b4": [0.0005],
        }
    )


def _synthetic_sample(
    curves: pd.DataFrame,
    *,
    multiplier: float = 2.0,
    rows_per_bin: int = 5,
    bins: int = 10,
    flags: str = "ok",
) -> pd.DataFrame:
    model = v2.load_models()[("BC", "boreal_spruce_fir", "spruce_fir")]["potential"]
    row = curves.iloc[0]
    records = []
    for index in range(bins):
        lower = 31 + 10 * index
        upper = lower + 9
        mid = (lower + upper) / 2.0
        raw = v2.raw_volume(
            float(row.b1), float(row.b2), float(row.b3), float(row.b4), [mid]
        )[0]
        shape = float(model.eval_ratio([mid])[0])
        for _ in range(rows_per_bin):
            records.append(
                {
                    "province": "ON",
                    "ecozone": "Boreal Shield East",
                    "domain": "boreal_spruce_fir",
                    "group": "spruce_fir",
                    "group_known": True,
                    "age_bin": f"{lower}-{upper}",
                    "age_bin_lower": lower,
                    "age_bin_upper": upper,
                    "age_mid": mid,
                    "inverted": flags == "ok",
                    "unsupported": flags.startswith("unsupported"),
                    "unknown_ecozone": False,
                    "non_converged": False,
                    "vol_total": raw * shape * multiplier,
                    "vol_merch": raw * shape * multiplier * 0.8,
                }
            )
    return pd.DataFrame(records)


def test_level_multiplier_recovers_known_value() -> None:
    config = _levels_config()
    curves = _synthetic_curve()
    sample = _synthetic_sample(curves, multiplier=2.0)
    fits, cells = national.fit_level_multipliers(
        sample, curves, v2.load_models(), config
    )
    row = fits[
        (fits["level_scope"] == "province_domain")
        & (fits["province"] == "ON")
        & (fits["domain"] == "boreal_spruce_fir")
        & (fits["group"] == "spruce_fir")
    ].iloc[0]
    assert row["quality_flag"] == "ok"
    assert row["n_rows"] == 50
    assert row["n_bins"] == 10
    assert row["level_multiplier"] == pytest.approx(2.0, rel=1e-6)
    assert row["level_lo"] <= row["level_multiplier"] <= row["level_hi"]
    assert not cells.empty


def test_thin_level_is_flagged_not_hidden() -> None:
    config = _levels_config()
    curves = _synthetic_curve()
    sample = _synthetic_sample(curves, rows_per_bin=2)
    fits, _ = national.fit_level_multipliers(
        sample, curves, v2.load_models(), config
    )
    row = fits[
        (fits["level_scope"] == "province_domain")
        & (fits["province"] == "ON")
    ].iloc[0]
    assert row["n_rows"] == 20
    assert row["quality_flag"] == "thin"


def test_too_few_bins_is_no_level() -> None:
    config = _levels_config()
    curves = _synthetic_curve()
    sample = _synthetic_sample(curves, rows_per_bin=20, bins=1)
    fits, _ = national.fit_level_multipliers(
        sample, curves, v2.load_models(), config
    )
    row = fits[
        (fits["level_scope"] == "province_domain")
        & (fits["province"] == "ON")
    ].iloc[0]
    assert row["quality_flag"] == "no_level"
    assert math.isnan(float(row["level_multiplier"]))


def test_unsupported_rows_are_flagged_and_not_forced() -> None:
    config = _levels_config()
    curves = _synthetic_curve()
    sample = _synthetic_sample(
        curves, rows_per_bin=30, flags="unsupported_model:missing_B3"
    )
    fits, _ = national.fit_level_multipliers(
        sample, curves, v2.load_models(), config
    )
    row = fits[
        (fits["level_scope"] == "province_domain")
        & (fits["province"] == "ON")
    ].iloc[0]
    assert row["quality_flag"] == "scafi_unsupported"
    assert math.isnan(float(row["level_multiplier"]))


# ---------------------------------------------------------------------------
# Shapes and application flags
# ---------------------------------------------------------------------------


def test_shape_donor_is_explicit() -> None:
    models = v2.load_models()
    config = national.load_config()
    donor = national.shape_for_key(
        "ON", "boreal_shield_east", "spruce_fir", models, config
    )
    assert donor is not None
    assert donor["shape_source"] == "donor"
    assert donor["shape_key"] == "QC|boreal_moss|spruce_fir"
    fitted = national.shape_for_key(
        "BC", "coastal_spruce", "spruce_fir", models, config
    )
    assert fitted is not None
    assert fitted["shape_source"] == "fitted_v2"
    assert national.shape_for_key("XX", "unknown", "spruce_fir", models, config) is None


def _curve_row(
    *,
    province: str,
    domain: str,
    group: str = "spruce_fir",
    species: str = "PICE.GLA",
    known: bool = True,
) -> dict:
    return {
        "curve_uid": 0,
        "model_id": "m",
        "tile_id": "T1",
        "province": province,
        "species": species,
        "group": group,
        "domain": domain,
        "tile_ecozone": "Eco",
        "tile_ecoprovince": "Prov",
        "basis": "total",
        "managed": False,
        "usable": True,
        "species_group_known": known,
        "b1": 300.0,
        "b2": 0.03,
        "b3": 1.2,
        "b4": 0.0005,
    }


def _level_row(quality: str, multiplier: float = 1.1) -> dict:
    return {
        "level_scope": "province_domain",
        "level_key": "key",
        "level_multiplier": multiplier,
        "level_lo": multiplier * 0.8,
        "level_hi": multiplier * 1.2,
        "level_sigma_log": 0.1,
        "level_n_rows": 50,
        "level_n_bins": 5,
        "level_quality": quality,
        "scafi_support_share": 1.0,
        "v100_multiplier": multiplier,
    }


def test_application_flags_no_domain_no_level_and_unsupported() -> None:
    models = v2.load_models()
    config = national.load_config()
    curves = pd.DataFrame(
        [
            _curve_row(province="ON", domain="unknown"),
            _curve_row(province="ON", domain="boreal_shield_east"),
            _curve_row(province="ON", domain="boreal_shield_west"),
        ]
    )
    curves["curve_uid"] = [0, 1, 2]
    levels = pd.DataFrame(
        [
            {
                "province": "ON",
                "domain": "unknown",
                "group": "spruce_fir",
                **_level_row("no_level", math.nan),
            },
            {
                "province": "ON",
                "domain": "boreal_shield_east",
                "group": "spruce_fir",
                **_level_row("no_level", math.nan),
            },
            {
                "province": "ON",
                "domain": "boreal_shield_west",
                "group": "spruce_fir",
                **_level_row("ok", 1.1),
            },
        ]
    )
    metadata, prototype = national.apply_national_v2(
        curves, models, levels, config
    )
    flags = dict(zip(metadata["curve_uid"], metadata["quality_flag"]))
    assert flags[0] == national.QUALITY_NO_DOMAIN
    assert flags[1] == national.QUALITY_NO_LEVEL
    assert flags[2] == national.QUALITY_THIN
    assert prototype["curve_uid"].unique().tolist() == [2]


def test_application_keeps_fitted_v2_and_checks_scafi() -> None:
    models = v2.load_models()
    config = national.load_config()
    curves = pd.DataFrame([_curve_row(province="QC", domain="temperate_hardwood", group="deciduous", species="BROADLEAF")])
    levels = pd.DataFrame(
        [
            {
                "province": "QC",
                "domain": "temperate_hardwood",
                "group": "deciduous",
                **_level_row("ok_donor", 1.01),
            }
        ]
    )
    metadata, prototype = national.apply_national_v2(
        curves, models, levels, config
    )
    assert metadata.iloc[0]["shape_source"] == "fitted_v2"
    assert metadata.iloc[0]["quality_flag"] == "ok"
    assert metadata.iloc[0]["level_multiplier"] == 1.0
    assert not prototype.empty


# ---------------------------------------------------------------------------
# Exact cell accounting
# ---------------------------------------------------------------------------


def test_exact_cells_keep_unsupported_and_unknown_visible() -> None:
    sample = pd.DataFrame(
        {
            "province": ["AB", "AB", "AB", "ON", "ON"],
            "ecozone": [
                "Boreal Plains",
                "Boreal Plains",
                "Taiga Plains",
                "unknown",
                "Boreal Shield East",
            ],
            "domain": [
                "boreal_spruce_fir",
                "boreal_spruce_fir",
                "taiga",
                "unknown",
                "boreal_shield_east",
            ],
            "group": ["spruce_fir"] * 5,
            "age_bin": ["1-10"] * 5,
            "inverted": [True, False, False, False, True],
            "unsupported": [False, True, True, False, False],
            "unknown_ecozone": [False, False, False, True, False],
            "non_converged": [False, False, False, False, False],
            "mixed_stand": [False] * 5,
            "unsupported_reason": [
                "",
                "unsupported_model:missing_B3",
                "unsupported_model:missing_B3",
                "",
                "",
            ],
            "vol_total": [10.0, np.nan, np.nan, np.nan, 20.0],
            "vol_merch": [8.0, np.nan, np.nan, np.nan, 16.0],
        }
    )
    cells = national.build_exact_cells(sample)
    assert int(cells["n_unsupported"].sum()) == 2
    assert int(cells["n_unknown_ecozone"].sum()) == 1
    flags = cells.set_index(["province", "ecozone"])["quality_flag"].to_dict()
    assert flags[("ON", "unknown")] == "unknown_ecozone"
    assert flags[("AB", "Taiga Plains")] == "scafi_unsupported"
    assert flags[("AB", "Boreal Plains")] == "thin_cell"
    assert not bool(cells["n_ge_20"].any())


# ---------------------------------------------------------------------------
# Exact-cell levels (dense sample)
# ---------------------------------------------------------------------------


def test_exact_cell_level_uses_n_ge_20_cell_and_reports_scope() -> None:
    config = _levels_config()
    curves = _synthetic_curve()
    sample = _synthetic_sample(curves, rows_per_bin=3)
    base = sample[sample["age_bin"] == "31-40"].iloc[0]
    extras = []
    for _ in range(23):
        row = base.copy()
        row["vol_total"] = float(base["vol_total"]) * 1.5
        row["vol_merch"] = float(base["vol_merch"]) * 1.5
        extras.append(row)
    sample = pd.concat([sample, pd.DataFrame(extras)], ignore_index=True)

    fits, cells = national.fit_level_multipliers(
        sample, curves, v2.load_models(), config
    )
    assert cells["level_scope"].eq("exact_cell").any()
    exact = fits[
        (fits["level_scope"] == "exact_cell")
        & (fits["province"] == "ON")
        & (fits["ecozone"] == "Boreal Shield East")
        & (fits["age_bin"] == "31-40")
    ]
    assert len(exact) == 1
    row = exact.iloc[0]
    assert int(row["n_rows"]) == 26
    assert row["quality_flag"] == "thin"
    assert row["level_multiplier"] == pytest.approx(3.0, rel=1e-6)

    # The scalar fallback still covers every age; the exact cell overrides
    # only its own 10-year bin.
    levels = national.select_levels(curves, fits, v2.load_models(), config)
    metadata, prototype = national.apply_national_v2(
        curves,
        v2.load_models(),
        levels,
        config,
        exact_levels=fits[fits["level_scope"].eq("exact_cell")],
    )
    assert metadata.iloc[0]["quality_flag"] == national.QUALITY_THIN
    assert "exact_cell" in str(metadata.iloc[0]["level_scope"])
    in_bin = prototype[prototype["age"].between(31, 40)]
    out_bin = prototype[~prototype["age"].between(31, 40)]
    assert in_bin["level_is_exact"].all()
    assert not out_bin["level_is_exact"].any()
    assert in_bin["level_multiplier"].to_numpy() == pytest.approx(3.0)
    assert out_bin["level_multiplier"].to_numpy() == pytest.approx(2.0)


def test_exact_cell_below_20_keeps_scalar_fallback() -> None:
    config = _levels_config()
    curves = _synthetic_curve()
    sample = _synthetic_sample(curves, rows_per_bin=2)
    fits, _ = national.fit_level_multipliers(
        sample, curves, v2.load_models(), config
    )
    exact = fits[fits["level_scope"].eq("exact_cell")]
    assert not exact["quality_flag"].isin(
        [national.QUALITY_OK, national.QUALITY_THIN]
    ).any()
    assert (exact["n_rows"] == 2).all()
    province = fits[fits["level_scope"].eq("province_domain")].iloc[0]
    assert province["quality_flag"] == national.QUALITY_THIN


# ---------------------------------------------------------------------------
# Explicit donor resolution
# ---------------------------------------------------------------------------


def test_donor_resolution_is_documented_and_flag_only() -> None:
    from workflows.national.biomass.national_inversion import (
        DONOR_ASSUMPTIONS,
        resolve_species_model,
    )

    resolved = resolve_species_model("ON", 6, "GENH.SPP")
    assert resolved.support.supported
    assert resolved.donor_code == "POPU.SPP"
    assert "POPU" in DONOR_ASSUMPTIONS["GENH.SPP"]

    # Ambiguous parameter tables are never rescued by a donor.
    ambiguous = resolve_species_model("NS", 7, "GENH.SPP")
    assert not ambiguous.support.supported
    assert ambiguous.donor_code is None
    assert ambiguous.support.reason == "ambiguous_B4"

    # A missing same-genus aggregate with no listed donor stays unsupported.
    missing = resolve_species_model("NU", 4, "PICE.MAR")
    assert not missing.support.supported
    assert missing.donor_code is None


def test_donor_inversion_carries_explicit_flag() -> None:
    import json

    from workflows.national.biomass.national_inversion import invert_sample_rows
    from workflows.national.biomass.scanfi_inversion import EcozoneLookup

    row = {
        "province": "ON",
        "tile_id": "T1",
        "age": 50,
        "age_bin": "41-50",
        "biomass_t_ha": 100.0,
        "species_top": "broadleaf",
        "species_pct": json.dumps({"broadleaf": 100.0}),
        "ecozone": "Boreal Shield East",
        "ecozone_code": 6,
        "x": 0.0,
        "y": 0.0,
        "row": 0,
        "col": 0,
    }
    annotations, summary = invert_sample_rows(
        [row],
        EcozoneLookup(by_name={"Boreal Shield East": 6}, source="test"),
        caps=True,
    )
    flags = annotations[0]["flags"]
    assert "ok" in flags.split(";")
    assert "donor_model:GENH.SPP->POPU.SPP" in flags.split(";")
    assert annotations[0]["species_code"] == "POPU.SPP"
    assert annotations[0]["requested_species_code"] == "GENH.SPP"
    assert summary["donor_rows"] == 1
    assert annotations[0]["vol_total"] > annotations[0]["vol_merch"] > 0


# ---------------------------------------------------------------------------
# Core precedence and operational selection
# ---------------------------------------------------------------------------


def test_core_profile_beats_configured_donor_in_holdout_shape() -> None:
    models = v2.load_models()
    config = national.load_config()
    core = models[("BC", "coastal_fir", "spruce_fir")]["potential"]

    # Even if a donor is (mis)configured for a core key, the fitted profile
    # remains primary.
    config = {
        **config,
        "shape_donors": {
            **config["shape_donors"],
            "coastal_fir": {
                **config["shape_donors"]["coastal_fir"],
                "spruce_fir": "BC|coastal|deciduous",
            },
        },
    }
    assert (
        national._validation_shape(
            "BC", "coastal_fir", "spruce_fir", models, config
        )
        is core
    )
    shape = national.shape_for_key(
        "BC", "coastal_fir", "spruce_fir", models, config
    )
    assert shape is not None
    assert shape["shape_source"] == "fitted_v2"
    assert national.is_core_key(
        "BC", "coastal_fir", "spruce_fir", models, config
    )


def test_core_provinces_do_not_fit_or_select_scafi_levels() -> None:
    models = v2.load_models()
    config = national.load_config()
    curves = _synthetic_curve(province="BC", domain="boreal_spruce_fir")
    sample = _synthetic_sample(curves, multiplier=2.0)
    sample["province"] = "BC"

    with pytest.raises(national.NationalV2Error, match="transfer provinces"):
        national.fit_level_multipliers(sample, curves, models, config)

    # A BC-only holdout fold contributes no transfer level.
    levels = national._fit_holdout_levels(sample, curves, models, config)
    assert levels == {}

    bc_missing_curve = _synthetic_curve(
        province="BC", domain="coastal"
    ).assign(curve_uid=2, group="pine")
    frames = pd.concat(
        [
            curves,
            _synthetic_curve(province="QC", domain="boreal_moss").assign(
                curve_uid=1
            ),
            bc_missing_curve,
        ],
        ignore_index=True,
    )
    fits = pd.DataFrame(
        columns=[
            "level_scope",
            "province",
            "domain",
            "group",
            "level_key",
            "level_multiplier",
            "level_lo",
            "level_hi",
            "level_sigma_log",
            "n_rows",
            "n_bins",
            "quality_flag",
            "scafi_support_share",
            "v100_multiplier",
        ]
    )
    selection = national.select_levels(frames, fits, models, config)
    bc_core = selection[
        (selection["province"] == "BC")
        & (selection["domain"] == "boreal_spruce_fir")
        & (selection["group"] == "spruce_fir")
    ].iloc[0]
    assert bc_core["level_quality"] == "core"
    assert bc_core["level_multiplier"] == 1.0
    bc_missing = selection[
        (selection["province"] == "BC")
        & (selection["domain"] == "coastal")
        & (selection["group"] == "pine")
    ].iloc[0]
    assert bc_missing["level_quality"] == national.QUALITY_CORE_MISSING
    assert math.isnan(float(bc_missing["level_multiplier"]))
    assert bc_missing["applies_to"] == "excluded_core_province"


def _operational_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    prototype = pd.DataFrame(
        [
            {
                "curve_uid": 0,
                "model_id": "m0",
                "tile_id": "T1",
                "province": "BC",
                "domain": "boreal_spruce_fir",
                "group": "spruce_fir",
                "tile_ecozone": "Boreal Plains",
                "shape_source": "fitted_v2",
                "quality_flag": "ok",
                "level_scope": "fitted_v2",
                "level_multiplier": 1.0,
                "output_age_min": 1,
                "output_age_max": 250,
            },
            {
                "curve_uid": 1,
                "model_id": "m1",
                "tile_id": "T2",
                "province": "BC",
                "domain": "boreal_mixedwood",
                "group": "deciduous",
                "tile_ecozone": "Boreal Plains",
                "shape_source": "donor",
                "quality_flag": national.QUALITY_CORE_MISSING,
                "level_scope": "none",
                "level_multiplier": math.nan,
                "output_age_min": 1,
                "output_age_max": 250,
            },
            {
                "curve_uid": 2,
                "model_id": "m2",
                "tile_id": "T3",
                "province": "ON",
                "domain": "boreal_shield_east",
                "group": "spruce_fir",
                "tile_ecozone": "Boreal Shield East",
                "shape_source": "donor",
                "quality_flag": "thin",
                "level_scope": "province_domain",
                "level_multiplier": 1.1,
                "output_age_min": 1,
                "output_age_max": 250,
            },
            {
                "curve_uid": 3,
                "model_id": "m3",
                "tile_id": "T4",
                "province": "ON",
                "domain": "boreal_shield_east",
                "group": "pine",
                "tile_ecozone": "Boreal Shield East",
                "shape_source": "donor",
                "quality_flag": "thin",
                "level_scope": "province_domain",
                "level_multiplier": 1.1,
                "output_age_min": 1,
                "output_age_max": 250,
            },
            {
                "curve_uid": 4,
                "model_id": "m4",
                "tile_id": "T5",
                "province": "QC",
                "domain": "temperate_hardwood",
                "group": "deciduous",
                "tile_ecozone": "Atlantic Maritime",
                "shape_source": "fitted_v2",
                "quality_flag": "ok_donor",
                "level_scope": "fitted_v2",
                "level_multiplier": 1.0,
                "output_age_min": 1,
                "output_age_max": 250,
            },
        ]
    )
    curves = pd.DataFrame(
        {
            "curve_uid": [0, 1, 2, 3, 4],
            "tile_id": ["T1", "T2", "T3", "T4", "T5"],
            "tile_ecozone": [
                "Boreal Plains",
                "Boreal Plains",
                "Boreal Shield East",
                "Boreal Shield East",
                "Atlantic Maritime",
            ],
            "area_ha": [100.0, 50.0, 300.0, 200.0, 350.0],
        }
    )
    return prototype, curves


def test_operational_sources_core_precedence_and_regression_fallback() -> None:
    config = national.load_config()
    prototype, curves = _operational_frames()
    flags = pd.DataFrame(
        [
            {
                "scope": "province",
                "unit": "ON",
                "source_validation": "leave_one_province_out",
            },
            {
                "scope": "domain",
                "unit": "boreal_spruce_fir",
                "source_validation": "leave_one_ecozone_out",
            },
        ]
    )
    manifest = national.select_operational_sources(
        prototype, curves, config, flags
    )
    sources = dict(zip(manifest["curve_uid"], manifest["source"]))
    # A core curve is never overridden by a transfer-regression domain flag.
    assert sources[0] == national.SOURCE_CORE
    # A core province without a core profile is an explicit fallback.
    assert sources[1] == national.SOURCE_FALLBACK
    # Province-level regression sends both ON transfer curves to v1.
    assert sources[2] == national.SOURCE_FALLBACK
    assert sources[3] == national.SOURCE_FALLBACK
    # QC core is retained even when its domain appears elsewhere.
    assert sources[4] == national.SOURCE_CORE

    reasons = dict(zip(manifest["curve_uid"], manifest["reason"]))
    assert "v2_regression" in reasons[2]
    assert reasons[1].startswith("BC/QC core profile unavailable")
    assert manifest["source"].isin(
        [
            national.SOURCE_CORE,
            national.SOURCE_TRANSFER,
            national.SOURCE_FALLBACK,
        ]
    ).all()
    assert (manifest["reason"].astype(str).str.len() > 0).all()
    assert (manifest["operational_age_min"] == 1).all()
    assert (manifest["operational_age_max"] == national.V1_MAX_AGE).all()


def test_operational_transfer_and_coverage_counts() -> None:
    config = national.load_config()
    prototype, curves = _operational_frames()
    manifest = national.select_operational_sources(
        prototype, curves, config, None
    )
    sources = dict(zip(manifest["curve_uid"], manifest["source"]))
    assert sources[2] == national.SOURCE_TRANSFER

    coverage = national.operational_coverage(manifest)
    assert int(coverage["curves"].sum()) == len(manifest)
    assert coverage["curve_share"].sum() == pytest.approx(1.0)
    assert coverage["area_share"].sum() == pytest.approx(1.0)
    by_source = coverage.set_index("source")
    assert int(by_source.loc[national.SOURCE_CORE, "curves"]) == 2
    assert int(by_source.loc[national.SOURCE_TRANSFER, "curves"]) == 2
    assert int(by_source.loc[national.SOURCE_FALLBACK, "curves"]) == 1


def test_operational_selection_fails_fast_without_silent_default() -> None:
    config = national.load_config()
    prototype, curves = _operational_frames()

    bad_quality = prototype.copy()
    bad_quality.loc[0, "quality_flag"] = "mystery"
    with pytest.raises(national.NationalV2Error, match="unknown quality"):
        national.select_operational_sources(bad_quality, curves, config, None)

    bad_province = prototype.copy()
    bad_province.loc[0, "province"] = "XX"
    with pytest.raises(national.NationalV2Error, match="neither core nor transfer"):
        national.select_operational_sources(bad_province, curves, config, None)

    no_area = curves.drop(columns=["area_ha"])
    with pytest.raises(national.NationalV2Error, match="area_ha"):
        national.select_operational_sources(prototype, no_area, config, None)

    bad_scope = pd.DataFrame({"scope": ["planet"], "unit": ["Earth"]})
    with pytest.raises(national.NationalV2Error, match="unknown regression"):
        national.select_operational_sources(
            prototype, curves, config, bad_scope
        )


def test_core_province_without_profile_rejects_scafi_level() -> None:
    models = v2.load_models()
    config = national.load_config()
    curves = pd.DataFrame(
        [
            _curve_row(
                province="BC",
                domain="boreal_mixedwood",
                group="deciduous",
                species="BROADLEAF",
            )
        ]
    )
    levels = pd.DataFrame(
        [
            {
                "province": "BC",
                "domain": "boreal_mixedwood",
                "group": "deciduous",
                **_level_row("ok", 2.0),
            }
        ]
    )
    metadata, prototype = national.apply_national_v2(
        curves, models, levels, config
    )
    row = metadata.iloc[0]
    assert row["shape_source"] == "donor"
    assert row["quality_flag"] == national.QUALITY_CORE_MISSING
    assert math.isnan(float(row["level_multiplier"]))
    assert prototype.empty


def test_core_profile_is_applied_at_level_one_even_with_scafi_row() -> None:
    models = v2.load_models()
    config = national.load_config()
    curves = pd.DataFrame(
        [_curve_row(province="BC", domain="coastal_fir", group="spruce_fir")]
    )
    levels = pd.DataFrame(
        [
            {
                "province": "BC",
                "domain": "coastal_fir",
                "group": "spruce_fir",
                **_level_row("ok", 2.0),
            }
        ]
    )
    metadata, prototype = national.apply_national_v2(
        curves, models, levels, config
    )
    row = metadata.iloc[0]
    assert row["shape_source"] == "fitted_v2"
    assert row["level_multiplier"] == 1.0
    assert row["level_scope"] == "fitted_v2"
    assert not prototype.empty
    assert prototype["level_multiplier"].eq(1.0).all()
