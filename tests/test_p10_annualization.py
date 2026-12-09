"""Annualization invariants of the P10 block-frame estate (P10.2, backbone G1).

The scheduler itself is the WS4 module and is not re-tested here; these tests
cover the P10 side of the join: the composed curves, the rotation rule, the
eligible-estate contract, the schedule/replay reconciliation, and the labels
every emitted row must carry.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from workflows.national.rsyc_block_estate import annualization as core
from workflows.national.rsyc_block_estate import annualization_build
from workflows.national.rsyc_block_estate.inputs import (
    CURVE_LENGTH,
    FIRST_AGE,
    OPERATIONAL_MAX_AGE,
)

AGES = np.arange(FIRST_AGE, FIRST_AGE + CURVE_LENGTH, dtype=np.float64)


def _curve(peak_age: float, width: float = 60.0, scale: float = 20.0) -> np.ndarray:
    """Return a curve whose mean annual increment peaks at ``peak_age``."""
    return scale * AGES * np.exp(-(((AGES - peak_age) / width) ** 2))


def _composed_curves(peaks: tuple[float, ...]) -> core.ComposedCurves:
    """Return composed curves built by the production ``compose_curves``."""
    published = np.stack([_curve(peak) for peak in peaks])
    return core.compose_curves(
        composition_values=published,
        control_values=np.ones((1, CURVE_LENGTH)),
        factor_of_cell=np.ones(len(peaks), dtype=np.float64),
        composition_scale_of_cell=np.ones((len(peaks), CURVE_LENGTH)),
        control_curve_of_cell=np.zeros(len(peaks), dtype=np.int64),
        keys=np.stack(
            [np.arange(len(peaks), dtype=np.int64), np.zeros(len(peaks), dtype=np.int64)],
            axis=1,
        ),
    )


def _shares() -> dict[str, float]:
    remaining = 0.2 / (len(core.PROVINCES) - 2)
    shares = {"BC": 0.5, "ON": 0.3}
    for province in core.PROVINCES:
        shares.setdefault(province, remaining)
    total = sum(shares.values())
    return {province: value / total for province, value in shares.items()}


def _estate(curves: core.ComposedCurves) -> core.EligibleEstate:
    """Return a small eligible estate with two populated jurisdictions."""
    block_ids: list[int] = []
    provinces: list[str] = []
    area: list[float] = []
    frame_area: list[float] = []
    frag_block: list[int] = []
    frag_age: list[int] = []
    frag_area: list[float] = []
    frag_curve: list[int] = []

    def add_block(block_id: int, province: str, rows: list[tuple[int, int, float]]) -> None:
        position = len(block_ids)
        block_ids.append(block_id)
        provinces.append(province)
        area.append(sum(row[2] for row in rows))
        frame_area.append(2.0 * sum(row[2] for row in rows))
        for curve_row, age, fragment_area in rows:
            frag_block.append(position)
            frag_age.append(age)
            frag_area.append(fragment_area)
            frag_curve.append(curve_row)

    add_block(1, "BC", [(0, 50, 6.0), (0, 70, 4.0)])
    for index in range(2, 61):
        add_block(index, "BC", [(0, 40 + (index % 50), 10.0)])
    add_block(61, "BC", [(2, 100, 10.0)])
    add_block(62, "BC", [(3, 100, 10.0)])
    for index in range(1001, 1031):
        add_block(index, "ON", [(1, 60 + (index % 50), 10.0)])

    frag_block_array = np.asarray(frag_block, dtype=np.int64)
    frag_age_array = np.asarray(frag_age, dtype=np.int64)
    frag_area_array = np.asarray(frag_area, dtype=np.float64)
    frag_curve_array = np.asarray(frag_curve, dtype=np.int64)
    block_area = np.asarray(area, dtype=np.float64)
    count = len(block_ids)
    mean_age = (
        np.bincount(
            frag_block_array, weights=frag_area_array * frag_age_array, minlength=count
        )
        / block_area
    )
    volume_initial = np.bincount(
        frag_block_array,
        weights=frag_area_array
        * curves.scheduled[frag_curve_array, np.clip(frag_age_array, 0, core.CURVE_AGE_MAX)],
        minlength=count,
    )
    above_range = np.zeros(count, dtype=bool)
    np.logical_or.at(above_range, frag_block_array, frag_age_array > 150)
    return core.EligibleEstate(
        block_id=np.asarray(block_ids, dtype=np.int64),
        province=np.asarray(provinces, dtype=str),
        area_ha=block_area,
        frame_area_ha=np.asarray(frame_area, dtype=np.float64),
        mean_age=mean_age,
        volume_initial=volume_initial,
        age_above_operational_range=above_range,
        frag_block_pos=frag_block_array,
        frag_age=frag_age_array,
        frag_area=frag_area_array,
        frag_curve_row=frag_curve_array,
    )


def _provenance(estate: core.EligibleEstate) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "block_id": estate.block_id,
            "curve_evidence_tier": "rsyc_tile_exact",
            "selected_level": "tile",
            "control_total_source": "tile_front_end_exact_species",
            "control_factor": 1.0,
            "weight_source": "species_area",
            "area_basis": core.AREA_BASIS,
            "benchmark_status": core.BENCHMARK_STATUS,
            "pattern_floor_applied": False,
        }
    )


def _rotations(
    estate: core.EligibleEstate, curves: core.ComposedCurves
) -> tuple[pd.DataFrame, object]:
    return core.block_rotation_table(
        frag_block_pos=estate.frag_block_pos,
        frag_area=estate.frag_area,
        frag_curve_row=estate.frag_curve_row,
        n_blocks=estate.n_blocks,
        curves=curves,
        chunk_blocks=16,
    )


def _run(
    target_annual_m3: float = 4_000.0,
) -> tuple[core.EligibleEstate, core.ComposedCurves, dict[str, object], pd.DataFrame]:
    curves = _composed_curves((25.0, 60.0, 120.0, 180.0))
    estate = _estate(curves)
    rotations, area_matrix = _rotations(estate, curves)
    scheduler = core.scheduler_estate(estate, rotations, curves, area_matrix)
    result = core.run_schedule(
        scheduler,
        shares=_shares(),
        target_period_m3=target_annual_m3 * core.PERIOD_LENGTH,
        label="test",
        control_label="test control",
    )
    ledger = core.attach_provenance(
        result.selected,
        _provenance(estate),
        rotations,
        estate,
        screen_case="v3_core30",
        landbase_weight_source="tenure_2016_ecodistrict_managed_share",
    )
    return estate, curves, {"result": result, "rotations": rotations}, ledger


# ---------------------------------------------------------------------------
# Composed curves
# ---------------------------------------------------------------------------


def test_compose_curves_applies_factor_and_scale_to_a_composition() -> None:
    composition = np.tile(np.arange(1.0, CURVE_LENGTH + 1.0), (1, 1))
    control = np.full((1, CURVE_LENGTH), 2.0)
    scale = np.full((1, CURVE_LENGTH), 3.0)
    curves = core.compose_curves(
        composition_values=composition,
        control_values=control,
        factor_of_cell=np.array([0.5]),
        composition_scale_of_cell=scale,
        control_curve_of_cell=np.array([0]),
        keys=np.array([[0, 0]], dtype=np.int64),
    )
    expected = 0.5 * 3.0 * composition[0]
    assert np.allclose(curves.published[0], expected)


def test_compose_curves_uses_the_control_curve_for_a_tile_fallback() -> None:
    composition = np.ones((1, CURVE_LENGTH))
    control = np.tile(np.arange(1.0, CURVE_LENGTH + 1.0), (1, 1))
    curves = core.compose_curves(
        composition_values=composition,
        control_values=control,
        factor_of_cell=np.array([4.0]),
        composition_scale_of_cell=np.full((1, CURVE_LENGTH), 9.0),
        control_curve_of_cell=np.array([0]),
        keys=np.array([[-1, 0]], dtype=np.int64),
    )
    assert np.allclose(curves.published[0], control[0])


def test_compose_curves_holds_the_published_bound_and_zeroes_age_zero() -> None:
    composition = np.stack([_curve(25.0)])
    curves = core.compose_curves(
        composition_values=composition,
        control_values=np.ones((1, CURVE_LENGTH)),
        factor_of_cell=np.array([1.0]),
        composition_scale_of_cell=np.ones((1, CURVE_LENGTH)),
        control_curve_of_cell=np.array([0]),
        keys=np.array([[0, 0]], dtype=np.int64),
    )
    assert curves.scheduled.shape == (1, core.CURVE_AGE_MAX + 1)
    # Age zero is never read by the scheduler and stays zero.
    assert curves.scheduled[0, 0] == 0.0
    assert curves.scheduled[0, FIRST_AGE] == pytest.approx(composition[0, 0])
    assert np.allclose(curves.scheduled[0, FIRST_AGE:core.SCHEDULE_MAX_AGE + 1], composition[0])
    bound = core.SCHEDULE_MAX_AGE - FIRST_AGE
    assert curves.scheduled[0, core.SCHEDULE_MAX_AGE] == pytest.approx(
        curves.published[0, bound]
    )
    assert np.allclose(
        curves.scheduled[0, core.SCHEDULE_MAX_AGE + 1 :], curves.published[0, bound]
    )
    assert np.allclose(curves.published[0], composition[0])


def test_compose_curves_no_longer_holds_the_rsyc_operational_bound() -> None:
    """The maintainer decision of 2026-12-09 moved the axis to 1-200 years."""
    composition = np.stack([_curve(180.0)])
    curves = core.compose_curves(
        composition_values=composition,
        control_values=np.ones((1, CURVE_LENGTH)),
        factor_of_cell=np.array([1.0]),
        composition_scale_of_cell=np.ones((1, CURVE_LENGTH)),
        control_curve_of_cell=np.array([0]),
        keys=np.array([[0, 0]], dtype=np.int64),
    )
    rsyc_bound = OPERATIONAL_MAX_AGE - FIRST_AGE
    assert curves.scheduled[0, OPERATIONAL_MAX_AGE] == pytest.approx(
        composition[0, rsyc_bound]
    )
    assert curves.scheduled[0, OPERATIONAL_MAX_AGE + 1] == pytest.approx(
        composition[0, rsyc_bound + 1]
    )
    assert curves.scheduled[0, OPERATIONAL_MAX_AGE + 1] > curves.scheduled[0, OPERATIONAL_MAX_AGE]


def test_compose_curves_rejects_a_missing_control_factor() -> None:
    with pytest.raises(core.AnnualizationError):
        core.compose_curves(
            composition_values=np.ones((1, CURVE_LENGTH)),
            control_values=np.ones((1, CURVE_LENGTH)),
            factor_of_cell=np.array([np.nan]),
            composition_scale_of_cell=np.ones((1, CURVE_LENGTH)),
            control_curve_of_cell=np.array([0]),
            keys=np.array([[0, 0]], dtype=np.int64),
        )


# ---------------------------------------------------------------------------
# Rotation
# ---------------------------------------------------------------------------


def test_rotation_flags_the_forty_year_floor_without_relaxing_it() -> None:
    curves = _composed_curves((25.0, 60.0, 120.0, 180.0))
    estate = _estate(curves)
    rotations, _ = _rotations(estate, curves)
    floor = rotations[rotations["rotation_floor_applied"]]
    assert not floor.empty
    assert (floor["rotation_raw_years"] < core.ROTATION_MIN).all()
    assert (floor["rotation_years"] == core.ROTATION_MIN).all()
    assert (rotations["rotation_out_of_range"] == rotations["rotation_floor_applied"]).all()


def test_rotation_uses_the_published_axis_and_flags_the_moved_peaks() -> None:
    curves = _composed_curves((25.0, 60.0, 120.0, 180.0))
    estate = _estate(curves)
    rotations, _ = _rotations(estate, curves)
    assert rotations["rotation_raw_years"].max() == 180
    assert int(rotations["rotation_cap_applied"].sum()) == 0
    moved = rotations[rotations["mai_peak_moved"]]
    assert not moved.empty
    assert (moved["rotation_raw_years"] == 180).all()
    assert (moved["rsyc_axis_peak_age_years"] <= OPERATIONAL_MAX_AGE).all()
    still = rotations[~rotations["mai_peak_moved"]]
    assert not still.empty
    assert np.array_equal(
        still["rotation_raw_years"].to_numpy(dtype=np.int64),
        still["rsyc_axis_peak_age_years"].to_numpy(dtype=np.int64),
    )


def test_rotation_is_the_integer_age_of_maximum_mean_annual_increment() -> None:
    curves = _composed_curves((60.0,))
    estate = core.EligibleEstate(
        block_id=np.array([1], dtype=np.int64),
        province=np.array(["BC"]),
        area_ha=np.array([10.0]),
        frame_area_ha=np.array([20.0]),
        mean_age=np.array([70.0]),
        volume_initial=np.array([1.0]),
        age_above_operational_range=np.array([False]),
        frag_block_pos=np.array([0], dtype=np.int64),
        frag_age=np.array([70], dtype=np.int64),
        frag_area=np.array([10.0]),
        frag_curve_row=np.array([0], dtype=np.int64),
    )
    rotations, _ = core.block_rotation_table(
        frag_block_pos=estate.frag_block_pos,
        frag_area=estate.frag_area,
        frag_curve_row=estate.frag_curve_row,
        n_blocks=1,
        curves=curves,
    )
    assert int(rotations["rotation_raw_years"].iloc[0]) == 60
    assert int(rotations["rotation_years"].iloc[0]) == 60
    assert float(rotations["max_mai_m3_per_ha_year"].iloc[0]) == pytest.approx(
        20.0, rel=1e-9
    )


# ---------------------------------------------------------------------------
# Eligible estate contract
# ---------------------------------------------------------------------------


def test_eligible_estate_rejects_unsorted_fragments() -> None:
    curves = _composed_curves((25.0, 60.0, 120.0, 180.0))
    estate = _estate(curves)
    broken = core.EligibleEstate(
        **{
            **estate.__dict__,
            "frag_block_pos": estate.frag_block_pos[::-1].copy(),
        }
    )
    with pytest.raises(core.AnnualizationError):
        core.validate_eligible_estate(broken)


def test_eligible_estate_rejects_an_eligible_area_above_the_frame() -> None:
    curves = _composed_curves((25.0, 60.0, 120.0, 180.0))
    estate = _estate(curves)
    broken = core.EligibleEstate(
        **{
            **estate.__dict__,
            "frame_area_ha": estate.frame_area_ha * 0.4,
        }
    )
    with pytest.raises(core.AnnualizationError):
        core.validate_eligible_estate(broken)


def test_eligible_estate_rejects_a_fragment_area_mismatch() -> None:
    curves = _composed_curves((25.0, 60.0, 120.0, 180.0))
    estate = _estate(curves)
    broken = core.EligibleEstate(
        **{
            **estate.__dict__,
            "frag_area": estate.frag_area * 1.5,
        }
    )
    with pytest.raises(core.AnnualizationError):
        core.validate_eligible_estate(broken)


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------


def test_schedule_selects_whole_blocks_never_below_rotation() -> None:
    _, _, run, ledger = _run()
    result = run["result"]
    assert not ledger.empty
    assert int(ledger.drop_duplicates(["block_id", "period"]).shape[0]) == len(ledger)
    assert (
        ledger["age_at_harvest"].to_numpy(dtype=np.float64)
        >= ledger["rotation_years"].to_numpy(dtype=np.float64)
    ).all()
    assert np.array_equal(
        ledger["rotation_years"].to_numpy(dtype=np.int64),
        np.clip(
            ledger["rotation_raw_years"].to_numpy(dtype=np.int64),
            core.ROTATION_MIN,
            core.ROTATION_MAX,
        ),
    )
    assert len(result.selected) == len(ledger)


def test_schedule_never_selects_a_block_before_its_rotation() -> None:
    _, _, _, ledger = _run()
    late = ledger[ledger["block_id"] == 62]
    assert not late.empty
    assert int(late["period"].min()) >= 5
    assert (
        late["age_at_harvest"].to_numpy(dtype=np.float64)
        >= late["rotation_years"].to_numpy(dtype=np.float64)
    ).all()


def test_schedule_records_a_shortfall_and_never_falls_back_across_provinces() -> None:
    _, _, run, ledger = _run()
    result = run["result"]
    shortfalls = result.shortfalls
    assert not shortfalls.empty
    assert set(shortfalls["province"].astype(str)) - {core.NATIONAL_LABEL}
    assert (shortfalls["shortfall_m3"].to_numpy(dtype=np.float64) > 0.0).all()

    # Every scheduled province volume is the sum of that province's own blocks,
    # recomputed here from the ledger rather than read back from the scheduler.
    scheduled = result.province_period_rows.set_index(["period", "province"])[
        "achieved_m3"
    ]
    own = (
        ledger.groupby(["period", "province"])["volume_m3"]
        .sum()
        .reindex(scheduled.index, fill_value=0.0)
    )
    assert float(own.sum()) > 0.0
    assert np.allclose(
        scheduled.to_numpy(dtype=np.float64),
        own.to_numpy(dtype=np.float64),
        rtol=0.0,
        atol=1e-6,
    )
    # No province carries a scheduled volume without blocks of its own, and no
    # province carrying blocks is reported as having harvested nothing.
    assert set(own.index.get_level_values(1)[own.to_numpy() > 0.0]) == set(
        ledger["province"].astype(str)
    )

    max_block = (
        ledger.groupby(["period", "province"], as_index=False)["volume_m3"]
        .max()
        .rename(columns={"volume_m3": "max_block_volume_m3"})
    )
    merged = result.province_period_rows.merge(
        max_block, on=["period", "province"], how="left", validate="one_to_one"
    ).fillna(0.0)
    overshoot = np.maximum(0.0, merged["achieved_m3"] - merged["target_m3"])
    assert (overshoot <= merged["max_block_volume_m3"] + 1e-6).all()


def test_schedule_spreads_a_period_over_its_annual_offsets() -> None:
    _, _, run, ledger = _run()
    result = run["result"]
    annual = result.annual_rows
    assert int(annual["offset"].min()) >= 0
    assert int(annual["offset"].max()) < core.HORIZON
    assert (ledger["offset"] // core.PERIOD_LENGTH == ledger["period"]).all()
    used = ledger.groupby("period")["offset"].nunique()
    selected = ledger.groupby("period").size()
    assert (used == np.minimum(core.PERIOD_LENGTH, selected)).all()
    period_totals = annual.groupby("period")["harvest_m3"].sum()
    assert np.allclose(
        period_totals.to_numpy(dtype=np.float64),
        result.period_rows["achieved_m3"].to_numpy(dtype=np.float64),
        rtol=0.0,
        atol=1e-6,
    )


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------


def test_replay_reproduces_the_scheduled_volumes() -> None:
    estate, curves, run, ledger = _run()
    replay = core.replay_harvest(estate, curves, ledger)
    assert len(replay) == len(ledger)
    assert (
        np.abs(replay["delta_m3_per_ha"].to_numpy(dtype=np.float64))
        <= core.RECONCILIATION_TOLERANCE_M3_PER_HA
    ).all()
    summary = core.validate_replay_aggregates(run["result"], ledger, replay)
    assert summary["max_abs_block_delta_m3_per_ha"] <= 1e-6


def test_replay_rejects_a_tampered_volume() -> None:
    estate, curves, _, ledger = _run()
    tampered = ledger.copy()
    tampered.loc[0, "volume_m3"] = float(tampered.loc[0, "volume_m3"]) * 1.01
    with pytest.raises(core.AnnualizationError):
        core.replay_harvest(estate, curves, tampered)


def test_replay_rejects_a_harvest_below_rotation() -> None:
    estate, curves, _, ledger = _run()
    tampered = ledger.copy()
    row = tampered.index[0]
    tampered.loc[row, "offset"] = 0
    tampered.loc[row, "period"] = 0
    tampered.loc[row, "rotation_years"] = 10_000
    with pytest.raises(core.AnnualizationError):
        core.replay_harvest(estate, curves, tampered)


def test_replay_rejects_a_block_harvested_twice_in_one_period() -> None:
    estate, curves, _, ledger = _run()
    tampered = pd.concat([ledger, ledger.iloc[[0]]], ignore_index=True)
    with pytest.raises(core.AnnualizationError):
        core.replay_harvest(estate, curves, tampered)


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


def test_every_ledger_row_carries_the_diagnostic_flags() -> None:
    _, _, _, ledger = _run()
    for key, value in core.ROW_FLAGS.items():
        assert (ledger[key] == value).all()
    for column in core.PROVENANCE_COLUMNS:
        assert column in ledger.columns
        assert ledger[column].notna().all()


def test_aggregate_frames_carry_the_diagnostic_flags() -> None:
    _, _, run, ledger = _run()
    result = run["result"]
    frames = {
        "period": core.build_period_frame(result, ledger),
        "province_period": core.build_province_period_frame(result, ledger),
        "annual": core.build_annual_frame(result, ledger),
        "province": core.build_province_frame(
            result, ledger, shares=_shares(), target_annual_m3=4_000.0
        ),
        "rotation": core.build_rotation_frame(ledger),
        "age_class": core.build_age_class_frame(ledger),
        "shortfall": core.build_shortfall_frame(result, ledger),
    }
    for name, frame in frames.items():
        assert not frame.empty, name
        for key, value in core.ROW_FLAGS.items():
            assert (frame[key] == value).all(), f"{name} is missing {key}"
        for column in core.PROVENANCE_COLUMNS:
            assert column in frame.columns, f"{name} is missing {column}"
    schedule = core.build_schedule_frame(ledger)
    for column in core.PROVENANCE_COLUMNS:
        assert column in schedule.columns
    for key, value in core.ROW_FLAGS.items():
        assert (schedule[key] == value).all()
    province = frames["province"]
    assert core.NATIONAL_LABEL in set(province["province"])
    assert int(province.loc[province["province"] == "BC", "harvest_events_100y"].iloc[0]) > 0


def test_pattern_floor_flag_reaches_every_aggregate_and_the_schedule() -> None:
    """``pattern_floor_applied`` is part of the provenance contract."""
    assert "pattern_floor_applied" in core.PROVENANCE_COLUMNS
    _, _, run, ledger = _run()
    result = run["result"]
    floored = ledger.copy()
    floored["pattern_floor_applied"] = floored["block_id"] == floored["block_id"].iloc[0]

    frames = {
        "period": core.build_period_frame(result, floored),
        "province_period": core.build_province_period_frame(result, floored),
        "annual": core.build_annual_frame(result, floored),
        "rotation": core.build_rotation_frame(floored),
        "age_class": core.build_age_class_frame(floored),
    }
    for name, frame in frames.items():
        assert "pattern_floor_applied" in frame.columns, name
        assert frame["pattern_floor_applied"].dtype == bool, name
        assert frame["pattern_floor_applied"].any(), name

    schedule = core.build_schedule_frame(floored)
    assert "pattern_floor_applied" in schedule.columns
    assert schedule["pattern_floor_applied"].sum() == int(floored["pattern_floor_applied"].sum())


# ---------------------------------------------------------------------------
# Checks that can fail
# ---------------------------------------------------------------------------


def test_harvest_unit_carries_no_blank_landbase_cell() -> None:
    """The production harvest-unit construction excludes every blank cell."""
    unit = annualization_build.build_harvest_unit(
        cell_index=np.asarray([0, 1, 2, 3], dtype=np.int64),
        contribution_area=np.asarray([10.0, 10.0, 10.0, 10.0]),
        cell_fraction=np.asarray([0.5, 0.0, 0.25, 0.0]),
        cell_age=np.asarray([60, 70, 80, 90], dtype=np.int64),
        pair_id=np.asarray([0, 1, 2, 3], dtype=np.int64),
        blank_cell_ids=np.asarray([1, 3], dtype=np.int64),
    )

    assert np.array_equal(unit.cell_id, np.asarray([0, 2], dtype=np.int64))
    assert np.allclose(unit.area_ha, [5.0, 2.5])
    assert np.array_equal(unit.age, np.asarray([60, 80], dtype=np.int64))
    assert unit.exclusion["pass"] is True
    assert unit.exclusion["blank_cells_checked"] == 2
    assert unit.exclusion["harvest_unit_cells_checked"] == 2
    assert unit.exclusion["harvest_fragments_checked"] == 2
    assert unit.exclusion["blank_cells_in_harvest_unit"] == 0
    assert unit.exclusion["offending_cell_ids"] == []


def test_harvest_unit_exclusion_fails_when_a_blank_cell_is_zero_filled() -> None:
    """A blank cell that reaches the harvest unit fails the exclusion evidence.

    The tamper is applied to the eligible fraction the production filter reads,
    not to the check's own arguments, so the failure travels through the real
    harvest-unit construction.
    """
    cell_fraction = np.asarray([0.5, 0.0, 0.25, 0.0])
    estimated = cell_fraction.copy()
    estimated[3] = 0.5

    unit = annualization_build.build_harvest_unit(
        cell_index=np.asarray([0, 1, 2, 3], dtype=np.int64),
        contribution_area=np.asarray([10.0, 10.0, 10.0, 10.0]),
        cell_fraction=estimated,
        cell_age=np.asarray([60, 70, 80, 90], dtype=np.int64),
        pair_id=np.asarray([0, 1, 2, 3], dtype=np.int64),
        blank_cell_ids=np.asarray([1, 3], dtype=np.int64),
    )

    assert 3 in unit.cell_id
    assert unit.exclusion["pass"] is False
    assert unit.exclusion["blank_cells_in_harvest_unit"] == 1
    assert unit.exclusion["offending_cell_ids"] == [3]
    assert unit.exclusion["harvest_fragments_checked"] == 3


def test_blank_cell_ids_are_read_from_the_landbase_artifact(tmp_path: Path) -> None:
    """The blank set comes from the artifact, not from the filtered arrays."""
    cells = pd.DataFrame(
        {
            "cell_row": [0, 0, 1, 1],
            "cell_col": [0, 1, 0, 1],
            "block_id": [1, 1, 2, 2],
        }
    )
    cells_path = tmp_path / "cells.parquet"
    cells.to_parquet(cells_path, index=False)
    landbase = pd.DataFrame(
        {
            "block_id": [1, 1, 2, 2],
            "cell_row": [0, 0, 1, 1],
            "cell_col": [0, 1, 0, 1],
            "screen_case": ["v3_core30"] * 4,
            "eligible_area_ha": [5.0, np.nan, 0.0, np.nan],
        }
    )
    landbase_path = tmp_path / "landbase.parquet"
    landbase.to_parquet(landbase_path, index=False)

    blank = annualization_build.blank_cell_ids_from_artifact(
        landbase_path, "v3_core30", cells_path
    )

    assert np.array_equal(blank, np.asarray([1, 3], dtype=np.int64))


def test_blank_cell_ids_reject_a_case_that_is_not_on_the_cell_grid(
    tmp_path: Path,
) -> None:
    cells = pd.DataFrame(
        {"cell_row": [0, 0], "cell_col": [0, 1], "block_id": [1, 1]}
    )
    cells_path = tmp_path / "cells.parquet"
    cells.to_parquet(cells_path, index=False)
    landbase = pd.DataFrame(
        {
            "block_id": [1, 1],
            "cell_row": [0, 5],
            "cell_col": [0, 1],
            "screen_case": ["v3_core30", "v3_core30"],
            "eligible_area_ha": [5.0, np.nan],
        }
    )
    landbase_path = tmp_path / "landbase.parquet"
    landbase.to_parquet(landbase_path, index=False)

    with pytest.raises(annualization_build.AnnualizationBuildError):
        annualization_build.blank_cell_ids_from_artifact(
            landbase_path, "v3_core30", cells_path
        )


def _assemble_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    """Write the on-disk artifacts ``assemble_estate`` reads for one case.

    The curve, cell and block tables are the ones the estate-volume module
    already builds, so the composition, the reconciliation and the published
    estate frame all come from production code; only the file parsers are
    replaced, which leaves the harvest-unit wiring under test.
    """
    from tests.test_p10_estate_volumes import (
        _fixture,
        _plan,
        _raw_control,
    )
    from workflows.national.rsyc_block_estate.estate import (
        build_block_frame,
        build_estate_volumes,
    )

    data_root = tmp_path / "data"
    frame_dir = data_root / "derived/national/assortments/national_block_frame_v1"
    landbase_dir = data_root / "derived/national/assortments/national_block_landbase_v1"
    estate_dir = tmp_path / "estate"
    for directory in (frame_dir, landbase_dir, estate_dir):
        directory.mkdir(parents=True, exist_ok=True)

    contribution_set, cells, blocks, composition, control, reconciliation = _fixture()
    volumes = build_estate_volumes(
        contribution_set, cells, blocks, composition, control, reconciliation
    )
    build_block_frame(
        cells, blocks, volumes, composition, control, reconciliation
    ).to_parquet(estate_dir / "estate_blocks.parquet", index=False)

    grid = pd.DataFrame(
        {
            "cell_row": np.arange(cells.n_cells, dtype=np.int64),
            "cell_col": np.zeros(cells.n_cells, dtype=np.int64),
            "block_id": cells.block_id,
        }
    )
    grid.to_parquet(frame_dir / "cells.parquet", index=False)

    # Cell 2 carries the tile-fallback composition and is the blank cell.
    pd.DataFrame(
        {
            "block_id": cells.block_id,
            "cell_row": np.arange(cells.n_cells, dtype=np.int64),
            "cell_col": np.zeros(cells.n_cells, dtype=np.int64),
            "screen_case": ["v3_core30"] * cells.n_cells,
            "frame_area_ha": cells.area_ha,
            "eligible_area_ha": [100.0, 300.0, np.nan, 20.0],
            "coverage_status": ["covered"] * cells.n_cells,
            "weight_source": ["species_area"] * cells.n_cells,
        }
    ).to_parquet(
        landbase_dir / "national_block_landbase_cells.parquet", index=False
    )

    plan = _plan()
    raw_control = _raw_control()
    monkeypatch.setattr(annualization_build, "load_block_frame_cells", lambda _p: cells)
    monkeypatch.setattr(annualization_build, "load_block_frame_blocks", lambda _p: blocks)
    monkeypatch.setattr(annualization_build, "load_control_curves", lambda _p: control)
    monkeypatch.setattr(
        annualization_build, "load_composition_curves", lambda _p: composition
    )
    monkeypatch.setattr(annualization_build, "load_composition_metadata", lambda _p: {})
    monkeypatch.setattr(
        annualization_build, "load_tile_production_library", lambda _p: None
    )
    monkeypatch.setattr(
        annualization_build, "raw_control_matrix", lambda _library, _control: raw_control
    )
    monkeypatch.setattr(annualization_build, "build_species_plan", lambda _m: plan)
    return data_root, estate_dir


def test_assemble_estate_excludes_the_blank_cell_and_reports_the_axis_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The production assembly excludes a blank cell and reports both axes."""
    data_root, estate_dir = _assemble_fixture(tmp_path, monkeypatch)

    assembled = annualization_build.assemble_estate(
        data_root=data_root, screen_case="v3_core30", estate_dir=estate_dir
    )

    exclusion = assembled.coverage["blank_cell_exclusion"]
    assert exclusion["pass"] is True
    assert exclusion["blank_cells_checked"] == 1
    assert exclusion["blank_cells_in_harvest_unit"] == 0
    assert exclusion["offending_cell_ids"] == []
    assert 2 not in assembled.estate.frag_block_pos
    assert assembled.coverage["cells_blank_eligible"] == 1

    # The reconstruction compares on the estate's own axis and still closes.
    assert assembled.reconstruction["max_abs_delta_m3_per_ha"] == 0.0
    assert assembled.reconstruction["comparison_axis"].startswith("rsyc_operational")
    # Cell 3 is 180 years old, so the two axes disagree for its block.
    interaction = assembled.axis_interaction
    assert interaction["cells_above_estate_bound"] == 1
    assert interaction["blocks_with_a_different_volume"] == 1
    assert interaction["max_abs_delta_m3"] > 0.0


def test_assemble_estate_exclusion_fails_when_the_loader_estimates_a_blank_cell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A loader that estimates a blank cell instead of excluding it is caught."""
    data_root, estate_dir = _assemble_fixture(tmp_path, monkeypatch)
    honest = annualization_build.load_landbase_cells

    def estimating(
        path: Path, screen_case: str, cells_frame_path: Path
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
        cell_eligible, fraction, cell_blank, case_rows = honest(
            path, screen_case, cells_frame_path
        )
        estimated = fraction.copy()
        estimated[2] = 0.5
        return cell_eligible, estimated, cell_blank, case_rows

    monkeypatch.setattr(annualization_build, "load_landbase_cells", estimating)

    assembled = annualization_build.assemble_estate(
        data_root=data_root, screen_case="v3_core30", estate_dir=estate_dir
    )

    exclusion = assembled.coverage["blank_cell_exclusion"]
    assert exclusion["pass"] is False
    assert exclusion["blank_cells_in_harvest_unit"] == 1
    assert exclusion["offending_cell_ids"] == [2]


def test_shortfall_check_fails_when_a_gap_row_is_dropped() -> None:
    _, _, run, ledger = _run()
    result = run["result"]
    province_period = core.build_province_period_frame(result, ledger)
    honest = annualization_build._shortfall_check(result, province_period)
    assert honest["pass"] is True
    assert honest["province_period_gaps"] > 0

    provincial = result.shortfalls[
        result.shortfalls["province"].astype(str) != core.NATIONAL_LABEL
    ]
    assert not provincial.empty
    tampered = dataclasses.replace(
        result, shortfalls=result.shortfalls.drop(index=provincial.index[0])
    )
    broken = annualization_build._shortfall_check(tampered, province_period)

    assert broken["pass"] is False
    assert broken["unrecorded_gap_province_periods"]
    assert broken["province_period_gaps"] == honest["province_period_gaps"]


def _replay_rows() -> tuple[pd.DataFrame, pd.DataFrame]:
    scheduler_rows = pd.DataFrame({"period": [0, 1], "achieved_m3": [10.0, 4.0]})
    replay_rows = pd.DataFrame(
        {
            "period": [0, 1],
            "replay_m3": [10.0, 4.0],
            "replay_area_ha": [2.0, 1.0],
        }
    )
    return scheduler_rows, replay_rows


def test_merge_replay_accepts_a_complete_pair_of_frames() -> None:
    scheduler_rows, replay_rows = _replay_rows()

    merged = core._merge_replay(scheduler_rows, replay_rows, ["period"], "test")

    assert len(merged) == 2
    assert "_merge" not in merged.columns


def test_merge_replay_rejects_a_dropped_scheduler_row() -> None:
    scheduler_rows, replay_rows = _replay_rows()

    with pytest.raises(core.AnnualizationError, match="have no scheduler row"):
        core._merge_replay(scheduler_rows.iloc[[0]], replay_rows, ["period"], "test")


def test_merge_replay_rejects_a_replay_only_row() -> None:
    scheduler_rows, replay_rows = _replay_rows()
    extra = pd.DataFrame(
        {"period": [2], "replay_m3": [5.0], "replay_area_ha": [1.0]}
    )

    with pytest.raises(core.AnnualizationError, match="have no scheduler row"):
        core._merge_replay(
            scheduler_rows,
            pd.concat([replay_rows, extra], ignore_index=True),
            ["period"],
            "test",
        )


def test_merge_replay_rejects_a_scheduler_row_with_volume_missing_from_the_replay() -> None:
    scheduler_rows, replay_rows = _replay_rows()

    with pytest.raises(core.AnnualizationError, match="missing from the replay"):
        core._merge_replay(scheduler_rows, replay_rows.iloc[[0]], ["period"], "test")
