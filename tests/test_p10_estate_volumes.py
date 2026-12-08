"""Invariants of the diagnostic estate volume path on the block frame.

The estate evaluates every contribution at its own cell age as
``area_ha x control_factor x composed(age)``, where
``composed(a) = tile_front_control(a) x raw_ecodistrict(a) / raw_tile_control(a)``,
and a cell with no ecodistrict takes the tile control curve itself and therefore
carries a factor of exactly one.  These tests recompute that construction from
the published inputs, so they exercise the production path rather than a
test-local copy of it, and they tamper with the inputs to prove the emitted
frames can fail.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from workflows.national.rsyc_block_estate.contributions import (
    COMPOSITION_SOURCE_ECODISTRICT,
    COMPOSITION_SOURCE_TILE_FALLBACK,
    ContributionSet,
    build_contributions,
)
from workflows.national.rsyc_block_estate.estate import (
    COMPOSITION_SOURCE_MIXED,
    EstateError,
    block_index_of,
    build_block_frame,
    build_estate_volumes,
    build_summary_frame,
)
from workflows.national.rsyc_block_estate.inputs import (
    CONTROL_AGE,
    FIRST_AGE,
    OPERATIONAL_MAX_AGE,
    SCANFI_CLASSES,
    BlockFrameBlocks,
    BlockFrameCells,
    CurveSet,
)
from workflows.national.rsyc_block_estate.reconcile import (
    PATTERN_DENOMINATOR_FLOOR_M3HA,
    Reconciliation,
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
TILE_COMPOSED_COEFFICIENTS = (150.0, 0.030, 1.20, 0.0006)
TILE_FALLBACK_COEFFICIENTS = (120.0, 0.025, 1.10, 0.0008)

# Cell ages deliberately include one above the operational bound.
AGE_COMPOSED_A = 60
AGE_COMPOSED_B = 80
AGE_FALLBACK = 40
AGE_ABOVE_BOUND = 180

WEIGHT_SOURCES = ("species_area", "species_area_fallback")


def _raw(coefficients: tuple[float, float, float, float]) -> np.ndarray:
    return raw_volume(*coefficients, model_id="test_model")


def _front(raw: np.ndarray) -> np.ndarray:
    chosen, _scale = build_curve(raw, 120, 1.0, 0.2)
    return chosen


def _ecodistrict_coefficients(
    ecodistrict: int, species: str
) -> tuple[float, float, float, float]:
    rank = sorted(SPECIES_BY_CLASS.values()).index(species)
    offset = ecodistrict - ECODISTRICT_A
    return (
        120.0 + 7.0 * rank + 15.0 * offset,
        0.028 + 0.0005 * rank,
        1.10 + 0.01 * rank,
        0.0005 + 0.00005 * rank,
    )


def _age_index(age: int) -> int:
    return age - FIRST_AGE


def _cells() -> BlockFrameCells:
    shares = np.zeros((4, len(SCANFI_CLASSES)), dtype=np.float64)
    shares[:, SCANFI_CLASSES.index("blackSpruce")] = 1.0
    return BlockFrameCells(
        n_cells=4,
        block_id=np.asarray([1, 1, 2, 3], dtype=np.int64),
        tile_codes=np.asarray([0, 0, 1, 0], dtype=np.int32),
        tiles=(TILE_COMPOSED, TILE_FALLBACK),
        province_codes=np.zeros(4, dtype=np.int32),
        provinces=(PROVINCE,),
        ecodistrict_id=np.asarray(
            [ECODISTRICT_A, ECODISTRICT_B, 0, ECODISTRICT_A], dtype=np.int32
        ),
        status_codes=np.asarray([0, 0, 1, 0], dtype=np.int32),
        statuses=("assigned", "unassigned"),
        age=np.asarray(
            [AGE_COMPOSED_A, AGE_COMPOSED_B, AGE_FALLBACK, AGE_ABOVE_BOUND],
            dtype=np.int64,
        ),
        area_ha=np.asarray([100.0, 300.0, 50.0, 20.0], dtype=np.float64),
        weight_source_codes=np.asarray([0, 0, 1, 0], dtype=np.int32),
        weight_sources=WEIGHT_SOURCES,
        species_share=shares,
    )


def _blocks() -> BlockFrameBlocks:
    return BlockFrameBlocks(
        n_blocks=3,
        block_id=np.asarray([1, 2, 3], dtype=np.int64),
        tile_codes=np.asarray([0, 1, 0], dtype=np.int32),
        tiles=(TILE_COMPOSED, TILE_FALLBACK),
        province_codes=np.zeros(3, dtype=np.int32),
        provinces=(PROVINCE,),
        ecodistrict_id=np.asarray([ECODISTRICT_A, 0, ECODISTRICT_A], dtype=np.int32),
        ecodistrict_area_share=np.asarray([0.25, 0.0, 1.0], dtype=np.float64),
        ecodistrict_mixed=np.asarray([True, False, False]),
        ecodistrict_unassigned_area_ha=np.asarray([0.0, 50.0, 0.0], dtype=np.float64),
        ecodistrict_boundary_cells=np.asarray([0, 0, 0], dtype=np.int32),
        age=np.asarray([70.0, 40.0, 180.0], dtype=np.float64),
        age_class=np.asarray([3, 2, 8], dtype=np.int32),
        area_ha=np.asarray([400.0, 50.0, 20.0], dtype=np.float64),
        cell_count=np.asarray([2, 1, 1], dtype=np.int32),
        forest_pixels=np.asarray([4000, 500, 200], dtype=np.int64),
        weight_source_codes=np.asarray([0, 1, 0], dtype=np.int32),
        weight_sources=WEIGHT_SOURCES,
        weight_fallback=np.asarray([False, True, False]),
        landcover_group_codes=np.zeros(3, dtype=np.int32),
        landcover_groups=("needleleaf",),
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


def _fixture(
    raw_control: np.ndarray | None = None,
) -> tuple[
    ContributionSet, BlockFrameCells, BlockFrameBlocks, CurveSet, CurveSet, Reconciliation
]:
    cells = _cells()
    blocks = _blocks()
    composition = _composition()
    control = _control()
    plan = _plan()
    contribution_set = build_contributions(cells, plan, composition, control)
    reconciliation = reconcile(
        contribution_set,
        cells,
        plan,
        composition,
        control,
        _raw_control() if raw_control is None else raw_control,
    )
    return contribution_set, cells, blocks, composition, control, reconciliation


def _estate(
    raw_control: np.ndarray | None = None,
    reconciliation: Reconciliation | None = None,
):
    contribution_set, cells, blocks, composition, control, built = _fixture(raw_control)
    return (
        cells,
        blocks,
        build_estate_volumes(
            contribution_set,
            cells,
            blocks,
            composition,
            control,
            built if reconciliation is None else reconciliation,
        ),
        composition,
        control,
        built if reconciliation is None else reconciliation,
    )


def _block_frame(raw_control: np.ndarray | None = None, reconciliation=None):
    cells, blocks, volumes, composition, control, used = _estate(
        raw_control, reconciliation
    )
    return build_block_frame(
        cells, blocks, volumes, composition, control, used
    ), volumes, cells


def _scale(coefficients: tuple[float, float, float, float]) -> np.ndarray:
    """Return the age-wise composition scale of one tile control model."""
    return _front(_raw(coefficients)) / _raw(coefficients)


def _expected_factor() -> float:
    """Return the tile-vs-ecodistrict factor of the composed control cell."""
    scale = _scale(TILE_COMPOSED_COEFFICIENTS)
    weights = {
        (ECODISTRICT_A, 100.0),
        (ECODISTRICT_B, 300.0),
        (ECODISTRICT_A, 20.0),
    }
    area = sum(weight for _ecodistrict, weight in weights)
    weighted_raw = (
        sum(
            weight
            * _raw(_ecodistrict_coefficients(ecodistrict, SPECIES))[
                _age_index(CONTROL_AGE)
            ]
            for ecodistrict, weight in weights
        )
        / area
    )
    composed_100 = scale[_age_index(CONTROL_AGE)] * weighted_raw
    control_100 = _front(_raw(TILE_COMPOSED_COEFFICIENTS))[_age_index(CONTROL_AGE)]
    return control_100 / composed_100


def _expected_cell_volume(
    ecodistrict: int, area_ha: float, age: int
) -> float:
    """Return one cell's diagnostic volume, recomputed from the raw inputs."""
    evaluated = min(age, OPERATIONAL_MAX_AGE)
    raw = _raw(_ecodistrict_coefficients(ecodistrict, SPECIES))
    return (
        area_ha
        * _expected_factor()
        * _scale(TILE_COMPOSED_COEFFICIENTS)[_age_index(evaluated)]
        * raw[_age_index(evaluated)]
    )


def _expected_fallback_volume(area_ha: float, age: int) -> float:
    evaluated = min(age, OPERATIONAL_MAX_AGE)
    front = _front(_raw(TILE_FALLBACK_COEFFICIENTS))
    return area_ha * 1.0 * front[_age_index(evaluated)]


# ---------------------------------------------------------------------------
# Composed-curve evaluation
# ---------------------------------------------------------------------------


def test_block_volume_is_area_times_factor_times_composed_at_the_cell_age() -> None:
    frame, _volumes, _cells = _block_frame()

    expected = _expected_cell_volume(
        ECODISTRICT_A, 100.0, AGE_COMPOSED_A
    ) + _expected_cell_volume(ECODISTRICT_B, 300.0, AGE_COMPOSED_B)
    row = frame[frame["block_id"] == 1].iloc[0]

    assert row["diagnostic_volume_m3"] == pytest.approx(expected)
    assert row["published_area_ha"] == pytest.approx(400.0)
    assert row["composition_source"] == COMPOSITION_SOURCE_ECODISTRICT
    assert row["row_emitted"]


def test_composition_source_is_mixed_when_a_block_carries_both_sources() -> None:
    _contribution_set, cells, blocks, composition, control, reconciliation = _fixture()
    widened = dataclasses.replace(
        cells, block_id=np.asarray([1, 1, 1, 3], dtype=np.int64)
    )
    volumes = build_estate_volumes(
        build_contributions(widened, _plan(), composition, control),
        widened,
        blocks,
        composition,
        control,
        reconciliation,
    )
    frame = build_block_frame(
        widened, blocks, volumes, composition, control, reconciliation
    )

    assert frame.loc[frame["block_id"] == 1, "composition_source"].iloc[0] == (
        COMPOSITION_SOURCE_MIXED
    )


# ---------------------------------------------------------------------------
# Tile fallback carries a factor of exactly one
# ---------------------------------------------------------------------------


def test_tile_fallback_cell_carries_the_control_curve_at_factor_one() -> None:
    frame, _volumes, _cells = _block_frame()
    row = frame[frame["block_id"] == 2].iloc[0]

    assert row["composition_source"] == COMPOSITION_SOURCE_TILE_FALLBACK
    assert row["diagnostic_volume_m3"] == pytest.approx(
        _expected_fallback_volume(50.0, AGE_FALLBACK)
    )
    assert row["control_factor"] == pytest.approx(1.0)
    assert row["control_factor_min"] == pytest.approx(1.0)
    assert row["control_factor_max"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Operational bound
# ---------------------------------------------------------------------------


def test_age_above_the_operational_bound_is_evaluated_at_the_bound_and_flagged() -> None:
    frame, _volumes, _cells = _block_frame()
    row = frame[frame["block_id"] == 3].iloc[0]

    assert row["age_above_operational_range"]
    assert row["age_evaluated"] == pytest.approx(float(OPERATIONAL_MAX_AGE))
    assert row["diagnostic_volume_m3"] == pytest.approx(
        _expected_cell_volume(ECODISTRICT_A, 20.0, OPERATIONAL_MAX_AGE)
    )
    assert not frame.loc[frame["block_id"] == 1, "age_above_operational_range"].iloc[0]
    assert not frame.loc[frame["block_id"] == 2, "age_above_operational_range"].iloc[0]


# ---------------------------------------------------------------------------
# Suppression and fail-loud behaviour
# ---------------------------------------------------------------------------


def test_a_block_without_a_control_total_suppresses_its_volume_row() -> None:
    contribution_set, cells, blocks, composition, control, reconciliation = _fixture()
    composed_position = next(
        position
        for position, cell in enumerate(reconciliation.cells)
        if cell.tile_id == TILE_COMPOSED
    )
    tampered_factor = reconciliation.factor_of_cell.copy()
    tampered_factor[composed_position] = np.nan
    tampered = dataclasses.replace(reconciliation, factor_of_cell=tampered_factor)

    volumes = build_estate_volumes(
        contribution_set, cells, blocks, composition, control, tampered
    )
    frame = build_block_frame(
        cells, blocks, volumes, composition, control, tampered
    )

    suppressed = frame[frame["block_id"].isin([1, 3])]
    assert not suppressed["row_emitted"].any()
    assert suppressed["diagnostic_volume_m3"].isna().all()
    assert suppressed["volume_m3_per_ha"].isna().all()
    assert suppressed["control_total_missing"].all()
    assert suppressed["missing_control_area_ha"].gt(0.0).all()
    # The fallback block never used the tampered control cell.
    kept = frame[frame["block_id"] == 2].iloc[0]
    assert kept["row_emitted"]
    assert kept["diagnostic_volume_m3"] == pytest.approx(
        _expected_fallback_volume(50.0, AGE_FALLBACK)
    )


def test_block_index_rejects_a_cell_outside_the_block_table() -> None:
    cells = _cells()
    broken = dataclasses.replace(
        cells, block_id=np.asarray([1, 1, 2, 99], dtype=np.int64)
    )

    with pytest.raises(EstateError):
        block_index_of(broken, _blocks())


def test_estate_rejects_a_block_table_the_cells_do_not_align_with() -> None:
    cells = _cells()
    blocks = dataclasses.replace(
        _blocks(), block_id=np.asarray([1, 2, 4], dtype=np.int64)
    )

    with pytest.raises(EstateError):
        block_index_of(cells, blocks)


# ---------------------------------------------------------------------------
# Pattern floor propagation
# ---------------------------------------------------------------------------


def test_pattern_floor_is_propagated_to_the_block_frame_without_moving_a_volume() -> None:
    raw_control = _raw_control()
    raw_control[0, _age_index(120)] = 0.0

    floored_frame, _volumes, _cells = _block_frame(raw_control)
    plain_frame, _plain_volumes, _plain_cells = _block_frame()

    assert bool(floored_frame.loc[floored_frame["block_id"] == 1, "pattern_floor_applied"].iloc[0])
    assert bool(floored_frame.loc[floored_frame["block_id"] == 3, "pattern_floor_applied"].iloc[0])
    assert not bool(floored_frame.loc[floored_frame["block_id"] == 2, "pattern_floor_applied"].iloc[0])
    assert not plain_frame["pattern_floor_applied"].any()
    assert np.allclose(
        floored_frame["diagnostic_volume_m3"].to_numpy(dtype=np.float64),
        plain_frame["diagnostic_volume_m3"].to_numpy(dtype=np.float64),
        rtol=0.0,
        atol=0.0,
    )
    assert PATTERN_DENOMINATOR_FLOOR_M3HA > 0.0


# ---------------------------------------------------------------------------
# Summary frame
# ---------------------------------------------------------------------------


def test_summary_frame_weight_source_is_the_groups_own_sources() -> None:
    cells, _blocks, volumes, composition, control, reconciliation = _estate()
    summary = build_summary_frame(
        cells, volumes, composition, control, reconciliation
    )

    national = summary[summary["level"] == "national"].iloc[0]
    fallback_tile = summary[
        (summary["level"] == "tile") & (summary["unit_id"] == TILE_FALLBACK)
    ].iloc[0]
    unassigned = summary[
        (summary["level"] == "ecodistrict") & (summary["unit_id"] == "UNASSIGNED")
    ].iloc[0]

    assert national["weight_source"] == "species_area+species_area_fallback"
    assert fallback_tile["weight_source"] == "species_area_fallback"
    assert unassigned["weight_source"] == "species_area_fallback"


def test_summary_frame_national_volume_is_the_sum_of_the_block_volumes() -> None:
    cells, blocks, volumes, composition, control, reconciliation = _estate()
    frame = build_block_frame(
        cells, blocks, volumes, composition, control, reconciliation
    )
    summary = build_summary_frame(
        cells, volumes, composition, control, reconciliation
    )

    national = summary[summary["level"] == "national"].iloc[0]
    assert national["diagnostic_volume_m3"] == pytest.approx(
        float(frame["diagnostic_volume_m3"].sum())
    )
    assert national["area_ha"] == pytest.approx(float(cells.area_ha.sum()))
