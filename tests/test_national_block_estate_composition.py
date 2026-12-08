"""Invariants of the composed national block-estate reconciliation (P10.1).

The composition is composed on raw curves::

    pattern_d(a)  = raw_ecodistrict_d(a) / raw_tile_control(a)
    composed_d(a) = tile_front_control(a) * pattern_d(a)

These tests pin the properties that make that construction the backbone's
validated tile-vs-ecodistrict relation: the factor identity, the residual
identity, the pattern floor, area conservation, and the exclusion of the
tile-fallback area from the pattern.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest

from workflows.national.rsyc_block_estate import build
from workflows.national.rsyc_block_estate.contributions import (
    COMPOSITION_SOURCE_ECODISTRICT,
    COMPOSITION_SOURCE_TILE_FALLBACK,
    ContributionSet,
    build_contributions,
)
from workflows.national.rsyc_block_estate.inputs import (
    CONTROL_AGE,
    CURVE_LENGTH,
    FIRST_AGE,
    RECONCILIATION_AGES,
    SCANFI_CLASSES,
    BlockFrameCells,
    CurveSet,
    InputError,
    load_composition_curves,
    load_tile_production_library,
    raw_control_matrix,
)
from workflows.national.rsyc_block_estate.reconcile import (
    BACKBONE_TEST_RANGE,
    DEFAULT_CELL_GRAIN,
    FLAG_NO_COMPOSITION,
    PATTERN_DENOMINATOR_FLOOR_M3HA,
    ReconcileError,
    composition_scale,
    reconcile,
)
from workflows.national.rsyc_block_estate.species import build_species_plan
from workflows.national.rsyc_front_end.front_end import build_curve, raw_volume

SPECIES_BY_CLASS = {
    "blackSpruce": "PICE.GLA",
    "balsamFir": "ABIE.BAL",
    "jackPine": "PINU.BAN",
    "lodgepolePine": "PINU.CON",
    "ponderosaPine": "PINU.PON",
    "douglasFir": "PSEU.MEN",
    "tamarack": "LARI.LAR",
    "whiteRedPine": "PINU.RES",
    "broadleaf": "POPU.TRE",
    "otherConiferous": "PINU.ELL",
}
SPECIES_GROUP_BY_CLASS = {
    scanfi_class: ("deciduous" if scanfi_class == "broadleaf" else "spruce")
    for scanfi_class in SCANFI_CLASSES
}

SPECIES = SPECIES_BY_CLASS["blackSpruce"]
SPECIES_GROUP = SPECIES_GROUP_BY_CLASS["blackSpruce"]
MODEL_GROUP = "coniferous"
PROVINCE = "ON"
TILE_COMPOSED = "T1"
TILE_FALLBACK = "T2"
ECODISTRICT_A = 101
ECODISTRICT_B = 102

TILE_COMPOSED_MODEL = "rsyc_volume_national_tile_exact_t1"
TILE_FALLBACK_MODEL = "rsyc_volume_national_tile_exact_t2"

# (b1, b2, b3, b4) per published model; the tile and ecodistrict layers share
# the shape coefficients of a species and differ in b1, exactly like the
# backbone test.
TILE_COMPOSED_COEFFICIENTS = (150.0, 0.030, 1.20, 0.0006)
TILE_FALLBACK_COEFFICIENTS = (120.0, 0.025, 1.10, 0.0008)


def _ecodistrict_coefficients(
    ecodistrict: int, species: str
) -> tuple[float, float, float, float]:
    """Return deterministic ecodistrict coefficients for one species."""
    rank = sorted(SPECIES_BY_CLASS.values()).index(species)
    offset = ecodistrict - ECODISTRICT_A
    return (
        120.0 + 7.0 * rank + 15.0 * offset,
        0.028 + 0.0005 * rank,
        1.10 + 0.01 * rank,
        0.0005 + 0.00005 * rank,
    )


BASIS_BY_CLASS = {
    "blackSpruce": "scanfi_blackSpruce_crown_closure_normalised",
    "balsamFir": "scanfi_balsamFir_crown_closure_normalised",
    "jackPine": "scanfi_jackPine_crown_closure_normalised",
    "lodgepolePine": "scanfi_lodgepolePine_crown_closure_normalised",
    "ponderosaPine": "scanfi_ponderosaPine_crown_closure_normalised",
    "douglasFir": "scanfi_douglasFir_crown_closure_normalised",
    "tamarack": "scanfi_tamarack_crown_closure_normalised",
    "whiteRedPine": "scanfi_whiteRedPine_composite_split_PINU.STR_PINU.RES",
    "broadleaf": "scanfi_broadleaf_aggregate_to_BROADLEAF",
    "otherConiferous": "scanfi_otherConiferous_generic_to_CONIFEROUS",
}


def _raw(coefficients: tuple[float, float, float, float]) -> np.ndarray:
    return raw_volume(*coefficients, model_id="test_model")


def _front(raw: np.ndarray) -> np.ndarray:
    """Return a genuine front-ended curve for one raw curve."""
    chosen, _scale = build_curve(raw, 120, 1.0, 0.2)
    return chosen


def _cells() -> BlockFrameCells:
    shares = np.zeros((4, len(SCANFI_CLASSES)), dtype=np.float64)
    shares[:, SCANFI_CLASSES.index("blackSpruce")] = 1.0
    return BlockFrameCells(
        n_cells=4,
        block_id=np.asarray([1, 2, 3, 4], dtype=np.int64),
        tile_codes=np.asarray([0, 0, 0, 1], dtype=np.int32),
        tiles=(TILE_COMPOSED, TILE_FALLBACK),
        province_codes=np.zeros(4, dtype=np.int32),
        provinces=(PROVINCE,),
        ecodistrict_id=np.asarray(
            [ECODISTRICT_A, ECODISTRICT_B, 0, 0], dtype=np.int32
        ),
        status_codes=np.asarray([0, 0, 1, 1], dtype=np.int32),
        statuses=("assigned", "unassigned"),
        age=np.asarray([60, 80, 40, 30], dtype=np.int64),
        area_ha=np.asarray([100.0, 300.0, 50.0, 20.0], dtype=np.float64),
        weight_source_codes=np.zeros(4, dtype=np.int32),
        weight_sources=("species_area",),
        species_share=shares,
    )


def _control() -> CurveSet:
    keys = ((TILE_COMPOSED, PROVINCE, SPECIES), (TILE_FALLBACK, PROVINCE, SPECIES))
    values = np.vstack(
        [
            _front(_raw(TILE_COMPOSED_COEFFICIENTS)),
            _front(_raw(TILE_FALLBACK_COEFFICIENTS)),
        ]
    )
    return CurveSet(
        keys=keys,
        lookup={key: position for position, key in enumerate(keys)},
        values=values,
        cell_key=tuple(f"tile:{tile}|{PROVINCE}|{SPECIES}" for tile, _p, _s in keys),
        model_id=(TILE_COMPOSED_MODEL, TILE_FALLBACK_MODEL),
        evidence_tier=("rsyc_tile_exact", "rsyc_tile_exact"),
        selected_level=("tile", "tile"),
        backbone_evidence_tier=("rsyc_tile_exact", "rsyc_tile_exact"),
        species=(SPECIES, SPECIES),
        species_kind=("species", "species"),
        species_group=(SPECIES_GROUP, SPECIES_GROUP),
        model_group=(MODEL_GROUP, MODEL_GROUP),
        status=("built", "built"),
        checks_all_pass=np.asarray([True, True], dtype=bool),
        source_label="tile_front_end",
    )


def _composition() -> CurveSet:
    species_group_of = {
        SPECIES_BY_CLASS[scanfi_class]: SPECIES_GROUP_BY_CLASS[scanfi_class]
        for scanfi_class in SCANFI_CLASSES
    }
    keys = tuple(
        (ecodistrict, PROVINCE, species)
        for ecodistrict in (ECODISTRICT_A, ECODISTRICT_B)
        for species in sorted(SPECIES_BY_CLASS.values())
    )
    values = np.vstack(
        [_raw(_ecodistrict_coefficients(key[0], key[2])) for key in keys]
    )
    return CurveSet(
        keys=keys,
        lookup={key: position for position, key in enumerate(keys)},
        values=values,
        cell_key=tuple(f"ecodistrict:{key[0]}|{key[2]}" for key in keys),
        model_id=tuple(
            f"rsyc_volume_national_ecodistrict_{key[0]}_{key[2]}" for key in keys
        ),
        evidence_tier=("rsyc_ecodistrict",) * len(keys),
        selected_level=("ecodistrict",) * len(keys),
        backbone_evidence_tier=("rsyc_ecodistrict",) * len(keys),
        species=tuple(key[2] for key in keys),
        species_kind=("species",) * len(keys),
        species_group=tuple(species_group_of[key[2]] for key in keys),
        model_group=("species",) * len(keys),
        status=("built",) * len(keys),
        checks_all_pass=np.asarray([True] * len(keys), dtype=bool),
        source_label="ecodistrict_raw",
    )


def _plan():
    metadata = {}
    for ecodistrict in (ECODISTRICT_A, ECODISTRICT_B):
        for scanfi_class, species in SPECIES_BY_CLASS.items():
            metadata[(ecodistrict, PROVINCE, species)] = {
                "cell_key": f"ecodistrict:{ecodistrict}|{species}",
                "scanfi_class": scanfi_class,
                "allocation_fraction": 1.0,
                "basis": BASIS_BY_CLASS[scanfi_class],
                "confidence": "medium",
                "selected_level": "ecodistrict",
                "evidence_tier": "rsyc_ecodistrict",
                "backbone_evidence_tier": "rsyc_ecodistrict",
                "model_id": f"rsyc_volume_national_ecodistrict_{ecodistrict}_{species}",
                "species_group": SPECIES_GROUP_BY_CLASS[scanfi_class],
            }
    return build_species_plan(metadata)


def _raw_control() -> np.ndarray:
    return np.vstack(
        [
            _raw(TILE_COMPOSED_COEFFICIENTS),
            _raw(TILE_FALLBACK_COEFFICIENTS),
        ]
    )


def _fixture() -> tuple[ContributionSet, BlockFrameCells, object, CurveSet, CurveSet]:
    cells = _cells()
    composition = _composition()
    control = _control()
    plan = _plan()
    contribution_set = build_contributions(cells, plan, composition, control)
    return contribution_set, cells, plan, composition, control


def _cell(reconciliation, tile_id: str):
    matches = [cell for cell in reconciliation.cells if cell.tile_id == tile_id]
    assert len(matches) == 1
    return matches[0]


def _age_index(age: int) -> int:
    return age - FIRST_AGE


def _area_weighted_raw_ecodistrict(age: int) -> float:
    """Return the area-weighted mean raw ecodistrict curve at one age."""
    weights = {ECODISTRICT_A: 100.0, ECODISTRICT_B: 300.0}
    total = sum(weights.values())
    return (
        sum(
            weight
            * _raw(_ecodistrict_coefficients(ecodistrict, SPECIES))[_age_index(age)]
            for ecodistrict, weight in weights.items()
        )
        / total
    )


def test_composition_is_carried_as_raw_curves(tmp_path: Path) -> None:
    """The composition layer keeps ``raw_volume`` and never the chosen curve."""
    raw = _raw(TILE_COMPOSED_COEFFICIENTS)
    chosen = _front(raw)
    assert not np.allclose(raw, chosen)
    payload = {
        "ages": [FIRST_AGE, FIRST_AGE + CURVE_LENGTH - 1],
        "curves": {
            "ecodistrict:101|ON|PICE.GLA": {
                "cell_key": "ecodistrict:101|ON|PICE.GLA",
                "ecodistrict_id": ECODISTRICT_A,
                "province": PROVINCE,
                "target_species": SPECIES,
                "species_kind": "species",
                "species_group": SPECIES_GROUP,
                "raw_volume": [float(value) for value in raw],
                "chosen_volume": [float(value) for value in chosen],
                "source": {
                    "model_id": "rsyc_volume_national_ecodistrict_101",
                    "evidence_tier": "rsyc_ecodistrict",
                    "selected_level": "ecodistrict",
                    "backbone_evidence_tier": "rsyc_ecodistrict",
                    "source_kind": "species",
                },
                "checks": {"all_pass": True},
                "status": "built",
            }
        },
    }
    path = tmp_path / "curves.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    composition = load_composition_curves(path)
    assert np.allclose(composition.values[0], raw)
    assert not np.allclose(composition.values[0], chosen)


def test_library_recovers_the_raw_control_curve_by_model_id(tmp_path: Path) -> None:
    """The raw control curve comes from b1-b4 of the published model."""
    path = tmp_path / "library.csv"
    rows = [
        "model_id,b1,b2,b3,b4",
        f"{TILE_COMPOSED_MODEL},{','.join(map(str, TILE_COMPOSED_COEFFICIENTS))}",
        f"{TILE_FALLBACK_MODEL},{','.join(map(str, TILE_FALLBACK_COEFFICIENTS))}",
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    library = load_tile_production_library(path)

    assert np.allclose(
        library.raw(TILE_COMPOSED_MODEL), _raw(TILE_COMPOSED_COEFFICIENTS)
    )
    with pytest.raises(InputError, match="has no model"):
        library.raw("absent_model")

    matrix = raw_control_matrix(library, _control())
    assert matrix.shape == (2, CURVE_LENGTH)
    assert np.allclose(matrix[0], _raw(TILE_COMPOSED_COEFFICIENTS))


def test_library_rejects_one_model_with_two_coefficient_sets(tmp_path: Path) -> None:
    """A model published with two coefficient sets would be ambiguous."""
    path = tmp_path / "library.csv"
    path.write_text(
        "model_id,b1,b2,b3,b4\n"
        f"{TILE_COMPOSED_MODEL},150.0,0.030,1.20,0.0006\n"
        f"{TILE_COMPOSED_MODEL},151.0,0.030,1.20,0.0006\n",
        encoding="utf-8",
    )
    with pytest.raises(InputError, match="two coefficient sets"):
        load_tile_production_library(path)


def test_composition_scale_applies_the_documented_floor() -> None:
    """A non-positive raw control denominator uses the floor and is flagged."""
    front = np.asarray([2.0, 4.0, 6.0])
    raw = np.asarray([1.0, 0.0, -3.0])

    scale, floored = composition_scale(front, raw)

    assert floored is True
    assert np.all(np.isfinite(scale))
    assert scale[0] == pytest.approx(2.0)
    assert scale[1] == pytest.approx(4.0 / PATTERN_DENOMINATOR_FLOOR_M3HA)
    assert scale[2] == pytest.approx(6.0 / PATTERN_DENOMINATOR_FLOOR_M3HA)


def test_composition_scale_never_emits_a_non_finite_pattern() -> None:
    """A non-finite front control halts instead of emitting a broken pattern."""
    with pytest.raises(ReconcileError, match="non-finite"):
        composition_scale(np.asarray([np.inf]), np.asarray([1.0]))


def test_factor_is_the_raw_tile_over_raw_ecodistrict_level() -> None:
    """The factor is the backbone's validated tile-vs-ecodistrict relation."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    cell = _cell(reconciliation, TILE_COMPOSED)

    raw_tile_100 = _raw(TILE_COMPOSED_COEFFICIENTS)[_age_index(CONTROL_AGE)]
    raw_ecodistrict_100 = _area_weighted_raw_ecodistrict(CONTROL_AGE)

    assert cell.composition_source == "mixed"
    assert cell.composition_area_ha == pytest.approx(400.0)
    assert cell.tile_fallback_area_ha == pytest.approx(50.0)
    assert cell.control_factor == pytest.approx(raw_tile_100 / raw_ecodistrict_100)


def test_composed_curve_is_the_front_control_times_the_raw_pattern() -> None:
    """The composed curve carries the raw relative pattern, not a front end."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    cell = _cell(reconciliation, TILE_COMPOSED)

    raw_tile = _raw(TILE_COMPOSED_COEFFICIENTS)
    front_tile = control.values[0]
    for position, age in enumerate(RECONCILIATION_AGES):
        expected = (
            front_tile[_age_index(age)]
            * _area_weighted_raw_ecodistrict(age)
            / raw_tile[_age_index(age)]
        )
        assert cell.composed_values[position] == pytest.approx(expected)


def test_residual_is_the_age_trajectory_of_the_relative_pattern() -> None:
    """``residual(a) = P(a)/P(100) - 1`` with ``P`` the area-weighted pattern."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    cell = _cell(reconciliation, TILE_COMPOSED)

    raw_tile = _raw(TILE_COMPOSED_COEFFICIENTS)

    def pattern(age: int) -> float:
        return _area_weighted_raw_ecodistrict(age) / raw_tile[_age_index(age)]

    for position, age in enumerate(RECONCILIATION_AGES):
        expected = pattern(age) / pattern(CONTROL_AGE) - 1.0
        assert cell.residuals[position] == pytest.approx(expected, abs=1e-12)
    assert cell.residuals[RECONCILIATION_AGES.index(CONTROL_AGE)] == pytest.approx(
        0.0, abs=1e-12
    )


def test_age_100_residual_is_zero_for_every_cell() -> None:
    """Age 100 is the reconciliation point and closes by construction."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    position = RECONCILIATION_AGES.index(CONTROL_AGE)
    for cell in reconciliation.cells:
        if cell.residuals is None:
            continue
        assert abs(cell.residuals[position]) <= 1e-12


def test_pattern_floor_is_flagged_and_never_non_finite() -> None:
    """A cell whose raw control is not positive is flagged, never broken."""
    contribution_set, cells, plan, composition, control = _fixture()
    raw_control = _raw_control()
    raw_control[0, _age_index(120)] = 0.0

    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, raw_control
    )
    cell = _cell(reconciliation, TILE_COMPOSED)

    assert cell.pattern_floor_applied is True
    assert np.all(np.isfinite(reconciliation.composition_scale_of_cell[0]))
    floored_scale = reconciliation.composition_scale_of_cell[0, _age_index(120)]
    assert floored_scale == pytest.approx(
        control.values[0, _age_index(120)] / PATTERN_DENOMINATOR_FLOOR_M3HA
    )
    # The floor sits at age 120, so the reconciliation ages are untouched.
    unflagged = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    assert _cell(unflagged, TILE_COMPOSED).pattern_floor_applied is False
    assert cell.control_factor == pytest.approx(
        _cell(unflagged, TILE_COMPOSED).control_factor
    )
    assert cell.residuals == pytest.approx(unflagged.cells[0].residuals)


def test_tile_fallback_area_is_excluded_from_the_pattern() -> None:
    """The fallback area never enters the pattern or the factor."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    composed_cell = _cell(reconciliation, TILE_COMPOSED)

    widened = BlockFrameCells(
        n_cells=cells.n_cells,
        block_id=cells.block_id,
        tile_codes=cells.tile_codes,
        tiles=cells.tiles,
        province_codes=cells.province_codes,
        provinces=cells.provinces,
        ecodistrict_id=cells.ecodistrict_id,
        status_codes=cells.status_codes,
        statuses=cells.statuses,
        age=cells.age,
        area_ha=np.asarray([100.0, 300.0, 5000.0, 20.0], dtype=np.float64),
        weight_source_codes=cells.weight_source_codes,
        weight_sources=cells.weight_sources,
        species_share=cells.species_share,
    )
    widened_reconciliation = reconcile(
        build_contributions(widened, plan, composition, control),
        widened,
        plan,
        composition,
        control,
        _raw_control(),
    )
    widened_cell = _cell(widened_reconciliation, TILE_COMPOSED)

    assert widened_cell.tile_fallback_area_ha == pytest.approx(5000.0)
    assert widened_cell.composition_area_ha == pytest.approx(400.0)
    assert widened_cell.control_factor == pytest.approx(composed_cell.control_factor)
    assert widened_cell.residuals == pytest.approx(composed_cell.residuals)


def test_tile_fallback_only_cell_reconciles_at_factor_one() -> None:
    """A cell with no ecodistrict takes the control curve and a factor of 1."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    cell = _cell(reconciliation, TILE_FALLBACK)

    assert cell.composition_source == COMPOSITION_SOURCE_TILE_FALLBACK
    assert cell.composition_area_ha == 0.0
    assert cell.composed_values is None
    assert cell.pattern_floor_applied is False
    assert cell.control_factor == 1.0
    assert cell.factor_flag == FLAG_NO_COMPOSITION
    assert set(cell.residuals) == {0.0}


def test_area_is_conserved_across_contributions_and_control_cells() -> None:
    """Every hectare of the block frame is carried exactly once."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )

    covered = sum(item.total_area_ha for item in contribution_set.contributions)
    uncovered = float(contribution_set.uncovered_area_ha.sum())
    assert covered + uncovered == pytest.approx(float(cells.area_ha.sum()))
    assert uncovered == pytest.approx(0.0)

    composition_area = sum(
        item.total_area_ha
        for item in contribution_set.contributions
        if item.composition_source == COMPOSITION_SOURCE_ECODISTRICT
    )
    fallback_area = sum(
        item.total_area_ha
        for item in contribution_set.contributions
        if item.composition_source == COMPOSITION_SOURCE_TILE_FALLBACK
    )
    assert composition_area + fallback_area == pytest.approx(
        float(cells.area_ha.sum())
    )
    assert sum(cell.area_ha for cell in reconciliation.cells) == pytest.approx(
        float(cells.area_ha.sum())
    )
    for cell in reconciliation.cells:
        assert cell.composition_area_ha + cell.tile_fallback_area_ha == (
            pytest.approx(cell.area_ha)
        )


def test_reconcile_rejects_a_raw_control_matrix_of_the_wrong_shape() -> None:
    """A misaligned raw control matrix halts at the boundary."""
    contribution_set, cells, plan, composition, control = _fixture()
    with pytest.raises(ReconcileError, match="does not match"):
        reconcile(
            contribution_set, cells, plan, composition, control, _raw_control()[:, :10]
        )


# ---------------------------------------------------------------------------
# The factor-integrity check can fail
# ---------------------------------------------------------------------------


def _integrity_fixture():
    """Return the reconciliation and its independently recomputed factors."""
    contribution_set, cells, plan, composition, control = _fixture()
    reconciliation = reconcile(
        contribution_set, cells, plan, composition, control, _raw_control()
    )
    recomputed = build._recomputed_factors(
        contribution_set,
        cells,
        composition,
        control,
        _raw_control(),
        DEFAULT_CELL_GRAIN,
    )
    return reconciliation, recomputed


def _replace_cell(reconciliation, tile_id: str, **changes):
    """Return the reconciliation cells with one cell's fields replaced."""
    cells = list(reconciliation.cells)
    position = next(
        index for index, cell in enumerate(cells) if cell.tile_id == tile_id
    )
    cells[position] = dataclasses.replace(cells[position], **changes)
    return tuple(cells)


def test_factor_integrity_recomputes_every_factor_from_the_raw_inputs() -> None:
    """The honest run reproduces every stored value exactly."""
    reconciliation, recomputed = _integrity_fixture()

    integrity = build._factor_integrity(reconciliation.cells, recomputed)

    assert integrity["clipped_or_tuned"] is False
    assert integrity["max_abs_factor_delta"] == 0.0
    assert integrity["max_abs_control_100_delta"] == 0.0
    assert integrity["max_abs_composed_100_delta"] == 0.0
    assert integrity["cells_recomputed"] == 1
    assert integrity["fallback_cells_checked"] == 1
    assert integrity["cells_offending"] == 0
    # The bound count is reported and is not by itself an offence.
    assert "cells_at_a_backbone_bound" in integrity


def test_factor_integrity_fails_when_a_stored_factor_is_tuned() -> None:
    """A factor that no longer equals its recomputed value is an offence."""
    reconciliation, recomputed = _integrity_fixture()
    cell = _cell(reconciliation, TILE_COMPOSED)

    tampered = _replace_cell(
        reconciliation, TILE_COMPOSED, control_factor=cell.control_factor * 1.05
    )
    integrity = build._factor_integrity(tampered, recomputed)

    assert integrity["clipped_or_tuned"] is True
    assert integrity["cells_offending"] == 1
    assert integrity["offending_cell_ids"] == [cell.cell_id]
    assert integrity["max_abs_factor_delta"] > build.FACTOR_RECOMPUTE_TOLERANCE


def test_factor_integrity_fails_when_a_stored_composed_value_is_edited() -> None:
    """A stored composed value that is not the recomputed one is an offence."""
    reconciliation, recomputed = _integrity_fixture()
    cell = _cell(reconciliation, TILE_COMPOSED)
    position = RECONCILIATION_AGES.index(CONTROL_AGE)
    composed = list(cell.composed_values)
    composed[position] = composed[position] * 1.02

    tampered = _replace_cell(
        reconciliation, TILE_COMPOSED, composed_values=tuple(composed)
    )
    integrity = build._factor_integrity(tampered, recomputed)

    assert integrity["clipped_or_tuned"] is True
    assert integrity["cells_offending"] == 1
    assert integrity["offending_cell_ids"] == [cell.cell_id]
    assert integrity["max_abs_composed_100_delta"] > 0.0


def test_factor_integrity_fails_when_a_factor_is_clipped_to_a_backbone_bound() -> None:
    """Clipping to a bound is caught by the pre-clip comparison, not the bound."""
    reconciliation, recomputed = _integrity_fixture()
    cell = _cell(reconciliation, TILE_COMPOSED)

    tampered = _replace_cell(
        reconciliation, TILE_COMPOSED, control_factor=BACKBONE_TEST_RANGE[1]
    )
    integrity = build._factor_integrity(tampered, recomputed)

    assert integrity["cells_at_a_backbone_bound"] == 1
    assert integrity["clipped_or_tuned"] is True
    assert integrity["offending_cell_ids"] == [cell.cell_id]


def test_factor_integrity_fails_when_a_fallback_cell_leaves_factor_one() -> None:
    """A cell with no composition must carry a factor of exactly one."""
    reconciliation, recomputed = _integrity_fixture()

    tampered = _replace_cell(reconciliation, TILE_FALLBACK, control_factor=1.5)
    integrity = build._factor_integrity(tampered, recomputed)

    assert integrity["clipped_or_tuned"] is True
    assert integrity["fallback_cells_checked"] == 1
    assert integrity["offending_cell_ids"] == [_cell(reconciliation, TILE_FALLBACK).cell_id]
