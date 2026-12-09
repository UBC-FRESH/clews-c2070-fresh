"""Annualize the P10 block-frame estate with the WS4 whole-block scheduler.

The annualization rule of record is the WS4 scheduler of
``workflows/national/facilities/ws4_sustainable_119m.py`` (ADR 0012): ten
10-year periods over a 100-year horizon, whole blocks only, rotation equal to
the integer age of maximum MAI on the block's composed curve clipped to 40-200
years with the 40-year floor flagged, longest-processing-time spread of the ten
annual offsets of a period, and no cross-province fallback.  Nothing here
re-implements that scheduler: it is called unchanged.

What this module adds is the P10 side of the join.

*Yield layer.*  A block-frame contribution carries a composed curve
``composed(a) = control_factor x composition_scale(a) x raw_ecodistrict(a)``
for an ecodistrict composition and the tile control curve itself for a
``tile_fallback`` composition, which is exactly the construction the P10.1
estate uses.  Curves are evaluated on the **published 1-200 age axis**
(:data:`SCHEDULE_MAX_AGE`): an age above that axis is evaluated at its bound
and never extrapolated, so the scheduled curve is flat above age 200.

The published estate artifact ``national_rsyc_block_estate_v2`` evaluates the
same composed curves on the **RSYC operational range** 1-150 years
(:data:`ESTATE_MAX_AGE`) and holds them at that bound.  The two axes are named
separately everywhere so a block older than 150 years is never silently given
the same volume by both layers: the annualization schedules on the published
axis and the estate-reconstruction check compares on the estate's own axis.

*Land base.*  The harvest unit is a whole block and the harvested area of that
block is its eligible land-base area for the screen case
(``eligible_area_ha`` summed over the block's cells).  Each contribution is
netted down by its own cell's eligible fraction, so the fragment areas of a
block sum exactly to the block's eligible area and the frame area is conserved
against the land-base artifact.  No block is ever split or partially selected,
and no volume is ever scaled to meet a target.

*Rotation.*  A block's composed curve is the eligible-area-weighted mean of its
contributions' composed curves, and its rotation is the integer age of maximum
MAI on that curve.  Rotation is never relaxed to meet a volume target.

Every emitted row is a model estimate: ``model_estimate``,
``sensitivity_only``, ``national_claim = false``, ``policy_grade = false`` and
``supply_total_published = false``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse

from workflows.national.facilities import ws4_sustainable_119m as base
from workflows.national.rsyc_block_estate.inputs import (
    CURVE_LENGTH,
    FIRST_AGE,
    LAST_AGE,
    OPERATIONAL_MAX_AGE,
)

CURVE_AGE_MAX = base.CURVE_AGE_MAX
PERIODS = base.PERIODS
PERIOD_LENGTH = base.PERIOD_LENGTH
HORIZON = base.HORIZON
ROTATION_MIN = base.ROTATION_MIN
ROTATION_MAX = base.ROTATION_MAX
PROVINCES = base.PROVINCES
SCHEDULE_TREATMENT = base.SCHEDULE_TREATMENT

# Maintainer decision of 2026-12-09 (ADR 0012 amendment): the annualization
# evaluates the composed curve on the published 1-200 age axis for rotation
# determination and for scheduling volumes.  The published estate artifact
# still evaluates the same curves on the RSYC operational range 1-150 and
# holds them at that bound, so the two axes are named explicitly.
SCHEDULE_MAX_AGE = LAST_AGE
ESTATE_MAX_AGE = OPERATIONAL_MAX_AGE

# The schedule is reconciled against an independent replay of its own ledger.
RECONCILIATION_TOLERANCE_M3_PER_HA = 1e-6

AREA_BASIS = "block_frame_species_area"
HARVEST_AREA_BASIS = "landbase_eligible_area"
BENCHMARK_STATUS = "not_benchmarked"
NATIONAL_LABEL = "CAN"

ROW_FLAGS: dict[str, str] = {
    "model_estimate": "true",
    "sensitivity_only": "true",
    "national_claim": "false",
    "policy_grade": "false",
    "supply_total_published": "false",
}

PROVENANCE_COLUMNS: tuple[str, ...] = (
    "curve_evidence_tier",
    "selected_level",
    "control_total_source",
    "control_factor",
    "weight_source",
    "area_basis",
    "benchmark_status",
    "pattern_floor_applied",
)

# The provenance columns that aggregate to a joined text label; `control_factor`
# is an area-weighted mean and `pattern_floor_applied` is a boolean any().
TEXT_PROVENANCE_COLUMNS: tuple[str, ...] = tuple(
    column
    for column in PROVENANCE_COLUMNS
    if column not in {"control_factor", "pattern_floor_applied"}
)


class AnnualizationError(ValueError):
    """Raised when the annualization cannot be built as specified."""


# ---------------------------------------------------------------------------
# Composed curves
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ComposedCurves:
    """Composed yield curves keyed by ``(composition curve row, control cell)``.

    ``published`` is the composed curve on the published 1-200 age axis, which
    is the axis the annualization rotates and schedules on.
    ``scheduled`` is the matrix the scheduler reads, indexed by absolute age
    ``0..CURVE_AGE_MAX`` with every age above :data:`SCHEDULE_MAX_AGE` evaluated
    at that bound and age zero left at zero.
    """

    keys: np.ndarray
    published: np.ndarray
    scheduled: np.ndarray

    def __len__(self) -> int:
        return int(self.keys.shape[0])


def compose_curves(
    *,
    composition_values: np.ndarray,
    control_values: np.ndarray,
    factor_of_cell: np.ndarray,
    composition_scale_of_cell: np.ndarray,
    control_curve_of_cell: np.ndarray,
    keys: np.ndarray,
) -> ComposedCurves:
    """Return the composed curve of every distinct contribution key.

    ``keys`` holds ``(composition_curve_row, control_cell)`` pairs; a
    composition curve row of ``-1`` marks a ``tile_fallback`` contribution,
    which takes the tile control curve and carries a factor of exactly one.
    """
    pair_keys = np.asarray(keys, dtype=np.int64)
    if pair_keys.ndim != 2 or pair_keys.shape[1] != 2:
        raise AnnualizationError(
            f"composed curve keys must be (n, 2); got {pair_keys.shape}"
        )
    if pair_keys.shape[0] == 0:
        raise AnnualizationError("no composed curve key was requested")
    if composition_values.shape[1] != CURVE_LENGTH:
        raise AnnualizationError(
            f"composition curves must hold {CURVE_LENGTH} ages; "
            f"got {composition_values.shape[1]}"
        )
    if control_values.shape[1] != CURVE_LENGTH:
        raise AnnualizationError(
            f"control curves must hold {CURVE_LENGTH} ages; "
            f"got {control_values.shape[1]}"
        )

    published = np.empty((pair_keys.shape[0], CURVE_LENGTH), dtype=np.float64)
    for position in range(pair_keys.shape[0]):
        row = int(pair_keys[position, 0])
        cell = int(pair_keys[position, 1])
        if row >= 0:
            factor = float(factor_of_cell[cell])
            if not math.isfinite(factor) or factor <= 0.0:
                raise AnnualizationError(
                    f"control cell {cell} has no usable control factor {factor!r}"
                )
            published[position] = (
                factor * composition_scale_of_cell[cell] * composition_values[row]
            )
            continue
        control_row = int(control_curve_of_cell[cell])
        if control_row < 0:
            raise AnnualizationError(
                f"tile-fallback contribution of control cell {cell} has no "
                "published control curve"
            )
        published[position] = control_values[control_row]

    if not np.isfinite(published).all():
        raise AnnualizationError("a composed curve holds a non-finite value")
    if (published < 0.0).any():
        raise AnnualizationError("a composed curve holds a negative value")

    scheduled = np.zeros((pair_keys.shape[0], CURVE_AGE_MAX + 1), dtype=np.float64)
    ages = np.arange(1, CURVE_AGE_MAX + 1, dtype=np.int64)
    evaluated = np.minimum(ages, SCHEDULE_MAX_AGE) - FIRST_AGE
    scheduled[:, 1:] = published[:, evaluated]
    return ComposedCurves(
        keys=pair_keys, published=published, scheduled=scheduled
    )


# ---------------------------------------------------------------------------
# Eligible estate
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EligibleEstate:
    """The blocks and fragments the scheduler may select, on the land base.

    ``area_ha`` is the block's eligible land-base area, which is the area the
    scheduler harvests; ``frame_area_ha`` is the block's gross block-frame area
    and is carried only so area conservation can be audited.
    """

    block_id: np.ndarray
    province: np.ndarray
    area_ha: np.ndarray
    frame_area_ha: np.ndarray
    mean_age: np.ndarray
    volume_initial: np.ndarray
    age_above_operational_range: np.ndarray
    frag_block_pos: np.ndarray
    frag_age: np.ndarray
    frag_area: np.ndarray
    frag_curve_row: np.ndarray

    @property
    def n_blocks(self) -> int:
        return int(self.block_id.size)

    @property
    def n_fragments(self) -> int:
        return int(self.frag_area.size)


def validate_eligible_estate(estate: EligibleEstate) -> None:
    """Fail loudly when the eligible estate violates its own contract."""
    count = estate.n_blocks
    if count == 0:
        raise AnnualizationError("the eligible estate holds no block")
    if estate.block_id.size != estate.province.size:
        raise AnnualizationError("block id and province arrays differ in length")
    if not np.all(np.diff(estate.block_id) > 0):
        raise AnnualizationError("block ids must be strictly ascending")
    if (estate.area_ha <= 0.0).any():
        raise AnnualizationError("an eligible block carries no eligible area")
    if (estate.area_ha > estate.frame_area_ha + 1e-9).any():
        raise AnnualizationError("a block's eligible area exceeds its frame area")
    if not np.isfinite(estate.mean_age).all():
        raise AnnualizationError("a block carries a non-finite mean age")
    if estate.frag_area.size == 0:
        raise AnnualizationError("the eligible estate holds no fragment")
    if (estate.frag_area <= 0.0).any():
        raise AnnualizationError("a fragment carries no eligible area")
    if (estate.frag_age < FIRST_AGE).any():
        raise AnnualizationError(f"a fragment age is below {FIRST_AGE}")
    if estate.frag_block_pos.min() < 0 or estate.frag_block_pos.max() >= count:
        raise AnnualizationError("a fragment references a block outside the estate")
    if (np.diff(estate.frag_block_pos) < 0).any():
        raise AnnualizationError("fragments must be sorted by block")
    if estate.frag_curve_row.min() < 0:
        raise AnnualizationError("a fragment references no composed curve")

    block_area = np.bincount(
        estate.frag_block_pos, weights=estate.frag_area, minlength=count
    )
    gap = float(np.abs(block_area - estate.area_ha).max())
    if gap > 1e-6 * max(1.0, float(estate.area_ha.max())):
        raise AnnualizationError(
            f"fragment areas do not sum to the block eligible area (max gap {gap!r} ha)"
        )
    unknown = sorted(set(estate.province.astype(str)) - set(PROVINCES))
    if unknown:
        raise AnnualizationError(f"unknown jurisdiction(s) in the estate: {unknown}")


def block_curve_matrix(
    *,
    frag_block_pos: np.ndarray,
    frag_area: np.ndarray,
    frag_curve_row: np.ndarray,
    n_blocks: int,
    n_curves: int,
) -> sparse.csr_matrix:
    """Return the ``(block, composed curve)`` eligible-area matrix."""
    return sparse.csr_matrix(
        (frag_area, (frag_block_pos, frag_curve_row)),
        shape=(n_blocks, n_curves),
        dtype=np.float64,
    )


def block_rotation_table(
    *,
    frag_block_pos: np.ndarray,
    frag_area: np.ndarray,
    frag_curve_row: np.ndarray,
    n_blocks: int,
    curves: ComposedCurves,
    chunk_blocks: int = 50_000,
) -> tuple[pd.DataFrame, sparse.csr_matrix]:
    """Return the per-block rotation table and the block/curve area matrix.

    The rotation columns come from the WS4 rotation rule
    (:func:`base.compute_rotation_table`) applied to the block's own composed
    curve, which is the eligible-area-weighted mean of its contributions.  The
    ``rsyc_axis_peak_age_years`` column is a diagnostic only: it reports where
    the MAI peak would fall on the RSYC operational 1-150 axis the published
    estate uses, and ``mai_peak_moved`` reports whether the maintainer's
    2026-12-09 move to the published axis changed this block's peak.  Neither
    column changes a rotation.
    """
    if chunk_blocks <= 0:
        raise AnnualizationError("chunk_blocks must be positive")
    area_matrix = block_curve_matrix(
        frag_block_pos=frag_block_pos,
        frag_area=frag_area,
        frag_curve_row=frag_curve_row,
        n_blocks=n_blocks,
        n_curves=len(curves),
    )
    block_area = np.asarray(area_matrix.sum(axis=1)).ravel()
    positions = np.flatnonzero(block_area > 0.0)
    if positions.size == 0:
        raise AnnualizationError("no block carries a positive eligible area")

    rsyc_ages = np.arange(FIRST_AGE, ESTATE_MAX_AGE + 1, dtype=np.float64)
    rsyc_columns = ESTATE_MAX_AGE - FIRST_AGE + 1
    frames: list[pd.DataFrame] = []
    for start in range(0, positions.size, chunk_blocks):
        rows = positions[start : start + chunk_blocks]
        block_curve = np.asarray(area_matrix[rows] @ curves.scheduled)
        table = base.compute_rotation_table(
            np.arange(rows.size, dtype=np.int64), block_curve
        )
        area = block_area[rows]
        raw = table["rotation_raw_years"].to_numpy(dtype=np.int64)
        rsyc_peak = (
            np.argmax(
                np.asarray(
                    area_matrix[rows] @ curves.published[:, :rsyc_columns]
                )
                / rsyc_ages,
                axis=1,
            )
            + FIRST_AGE
        ).astype(np.int64)
        frames.append(
            pd.DataFrame(
                {
                    "block_position": rows.astype(np.int64),
                    "block_area_ha": area,
                    "rotation_raw_years": raw,
                    "rotation_years": table["rotation_years"].to_numpy(dtype=np.int64),
                    "rotation_out_of_range": table[
                        "rotation_out_of_range"
                    ].to_numpy(dtype=bool),
                    "rotation_floor_applied": raw < ROTATION_MIN,
                    "rotation_cap_applied": raw > ROTATION_MAX,
                    "max_mai_m3_per_ha_year": (
                        block_curve[np.arange(rows.size), raw] / raw / area
                    ),
                    "rsyc_axis_peak_age_years": rsyc_peak,
                    "mai_peak_moved": raw != rsyc_peak,
                }
            )
        )
    rotations = pd.concat(frames, ignore_index=True)
    if rotations["block_position"].duplicated().any():
        raise AnnualizationError("a block appears twice in the rotation table")
    if not np.array_equal(rotations["block_position"].to_numpy(), positions):
        raise AnnualizationError("the rotation table is not aligned to the estate")
    return rotations, area_matrix


def dominant_curve_row(area_matrix: sparse.csr_matrix) -> np.ndarray:
    """Return the composed curve row carrying the largest area of every block."""
    if area_matrix.shape[0] == 0:
        raise AnnualizationError("cannot take a dominant curve of an empty estate")
    dense = area_matrix.tocoo()
    order = np.lexsort((dense.col, -dense.data, dense.row))
    rows = dense.row[order]
    first = np.searchsorted(rows, np.arange(area_matrix.shape[0]), side="left")
    if (first >= rows.size).any():
        raise AnnualizationError("a block carries no composed curve")
    if not np.array_equal(rows[first], np.arange(area_matrix.shape[0])):
        raise AnnualizationError("a block carries no composed curve")
    return dense.col[order][first].astype(np.int64)


# ---------------------------------------------------------------------------
# Scheduler bridge
# ---------------------------------------------------------------------------


def scheduler_estate(
    estate: EligibleEstate,
    rotations: pd.DataFrame,
    curves: ComposedCurves,
    area_matrix: sparse.csr_matrix,
) -> base.Estate:
    """Return the WS4 scheduler estate for the eligible P10 blocks."""
    validate_eligible_estate(estate)
    count = estate.n_blocks
    if len(curves) != area_matrix.shape[1]:
        raise AnnualizationError("composed curves and area matrix disagree")
    if not np.array_equal(
        rotations["block_position"].to_numpy(dtype=np.int64), np.arange(count)
    ):
        raise AnnualizationError("the rotation table does not cover every block")

    province = estate.province.astype(str)
    province_code = np.array(
        [PROVINCES.index(value) for value in province], dtype=np.int64
    )
    curve_row = dominant_curve_row(area_matrix)
    block_start = np.searchsorted(
        estate.frag_block_pos, np.arange(count), side="left"
    )
    block_end = np.searchsorted(estate.frag_block_pos, np.arange(count), side="right")
    if (block_end == block_start).any():
        raise AnnualizationError("an eligible block carries no fragment")

    min_age = np.full(count, np.iinfo(np.int64).max, dtype=np.int64)
    max_age = np.full(count, -1, dtype=np.int64)
    np.minimum.at(min_age, estate.frag_block_pos, estate.frag_age)
    np.maximum.at(max_age, estate.frag_block_pos, estate.frag_age)

    return base.Estate(
        block_ids=estate.block_id.astype(np.int64),
        province=province,
        province_code=province_code,
        area_ha=estate.area_ha.astype(np.float64),
        mean_age=estate.mean_age.astype(np.float64),
        min_age=min_age,
        max_age=max_age,
        fragment_count=(block_end - block_start).astype(np.int64),
        curve_id=curve_row,
        curve_row=curve_row,
        rotation_raw=rotations["rotation_raw_years"].to_numpy(dtype=np.int64),
        rotation=rotations["rotation_years"].to_numpy(dtype=np.int64),
        rotation_out_of_range=rotations["rotation_out_of_range"].to_numpy(dtype=bool),
        volume_initial=estate.volume_initial.astype(np.float64),
        frag_block_pos=estate.frag_block_pos.astype(np.int64),
        frag_age=estate.frag_age.astype(np.int64),
        frag_area=estate.frag_area.astype(np.float64),
        frag_curve_row=estate.frag_curve_row.astype(np.int64),
        block_start=block_start,
        block_end=block_end,
        curve_ids=np.arange(len(curves), dtype=np.int64),
        curve_matrix=curves.scheduled,
    )


def run_schedule(
    scheduler: base.Estate,
    *,
    shares: Mapping[str, float],
    target_period_m3: float,
    label: str,
    control_label: str,
) -> base.SelectionResult:
    """Run the WS4 whole-block scheduler on the eligible P10 estate."""
    missing = sorted(set(PROVINCES) - set(shares))
    if missing:
        raise AnnualizationError(f"control shares are missing {missing}")
    if target_period_m3 <= 0.0:
        raise AnnualizationError("the period target must be positive")
    return base.build_schedule(
        scheduler,
        province_shares=dict(shares),
        label=label,
        target_period_m3=target_period_m3,
        control_label=control_label,
        eligibility_mask=None,
        national_fallback=False,
    )


# ---------------------------------------------------------------------------
# Independent replay of the schedule ledger
# ---------------------------------------------------------------------------


def _block_fragment_plan(
    block_start: np.ndarray, block_end: np.ndarray, positions: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Return fragment indices and local block indices for selected blocks."""
    counts = block_end[positions] - block_start[positions]
    total = int(counts.sum())
    starts = np.repeat(block_start[positions], counts)
    offsets = np.arange(total, dtype=np.int64) - np.repeat(
        np.cumsum(counts) - counts, counts
    )
    local = np.repeat(np.arange(positions.size, dtype=np.int64), counts)
    return starts + offsets, local


def replay_harvest(
    estate: EligibleEstate,
    curves: ComposedCurves,
    selected: pd.DataFrame,
    *,
    tolerance_m3_per_ha: float = RECONCILIATION_TOLERANCE_M3_PER_HA,
) -> pd.DataFrame:
    """Recompute every scheduled harvest from the ledger alone.

    The replay rebuilds the harvest state from the selected-block ledger and
    re-derives each block's volume at its own harvest offset from the fragment
    ages, so it is an independent path to the volumes the scheduler recorded.
    It fails when a volume differs by more than ``tolerance_m3_per_ha`` per
    harvested hectare, when a block is harvested twice in one period, or when a
    block is harvested below its rotation.
    """
    if selected.empty:
        raise AnnualizationError("the schedule selected no block")
    count = estate.n_blocks
    block_start = np.searchsorted(
        estate.frag_block_pos, np.arange(count), side="left"
    )
    block_end = np.searchsorted(estate.frag_block_pos, np.arange(count), side="right")
    position_of_block = np.searchsorted(
        estate.block_id, selected["block_id"].to_numpy(dtype=np.int64)
    )
    if not np.array_equal(
        estate.block_id[position_of_block],
        selected["block_id"].to_numpy(dtype=np.int64),
    ):
        raise AnnualizationError("the ledger references a block outside the estate")

    frag_harvest_year = np.full(estate.n_fragments, -1, dtype=np.int64)
    block_last_harvest = np.full(count, -1, dtype=np.int64)
    frames: list[pd.DataFrame] = []

    periods = selected["period"].to_numpy(dtype=np.int64)
    if periods.min() < 0 or periods.max() >= PERIODS:
        raise AnnualizationError("the ledger carries a period outside the horizon")
    for period in range(PERIODS):
        rows = np.flatnonzero(periods == period)
        if rows.size == 0:
            continue
        positions = position_of_block[rows]
        if np.unique(positions).size != positions.size:
            raise AnnualizationError(
                f"period {period} harvests a block twice"
            )
        offsets = selected["offset"].to_numpy(dtype=np.int64)[rows]
        if (offsets < period * PERIOD_LENGTH).any() or (
            offsets >= (period + 1) * PERIOD_LENGTH
        ).any():
            raise AnnualizationError(
                f"period {period} carries an offset outside the period"
            )

        fragment_index, local = _block_fragment_plan(
            block_start, block_end, positions
        )
        year_of_fragment = offsets[local]
        age = np.where(
            frag_harvest_year[fragment_index] < 0,
            estate.frag_age[fragment_index] + year_of_fragment,
            year_of_fragment - frag_harvest_year[fragment_index],
        )
        np.clip(age, 0, CURVE_AGE_MAX, out=age)
        values = (
            estate.frag_area[fragment_index]
            * curves.scheduled[estate.frag_curve_row[fragment_index], age]
        )
        volume = np.bincount(local, weights=values, minlength=positions.size)
        block_age = np.where(
            block_last_harvest[positions] < 0,
            estate.mean_age[positions] + offsets,
            offsets - block_last_harvest[positions],
        )

        frames.append(
            pd.DataFrame(
                {
                    "block_id": estate.block_id[positions],
                    "period": period,
                    "offset": offsets,
                    "replay_volume_m3": volume,
                    "replay_age_at_harvest": block_age,
                }
            )
        )
        frag_harvest_year[fragment_index] = year_of_fragment
        block_last_harvest[positions] = offsets

    replay = pd.concat(frames, ignore_index=True)
    merged = selected.merge(
        replay, on=["block_id", "period", "offset"], how="inner", validate="one_to_one"
    )
    if len(merged) != len(selected):
        raise AnnualizationError("the replay does not cover the whole ledger")
    merged["delta_m3"] = merged["replay_volume_m3"] - merged["volume_m3"]
    merged["delta_m3_per_ha"] = merged["delta_m3"] / merged["area_ha"]
    merged["age_delta_years"] = (
        merged["replay_age_at_harvest"] - merged["age_at_harvest"]
    )
    merged["below_rotation"] = (
        merged["replay_age_at_harvest"] + 1e-9 < merged["rotation_years"]
    )
    worst = float(np.abs(merged["delta_m3_per_ha"]).max())
    if worst > tolerance_m3_per_ha:
        offender = merged.loc[np.abs(merged["delta_m3_per_ha"]).idxmax()]
        raise AnnualizationError(
            "the replayed harvest does not match the schedule: block "
            f"{int(offender['block_id'])} offset {int(offender['offset'])} "
            f"differs by {float(offender['delta_m3_per_ha'])!r} m3/ha"
        )
    if bool(merged["below_rotation"].any()):
        offender = merged.loc[merged["below_rotation"].idxmax()]
        raise AnnualizationError(
            f"block {int(offender['block_id'])} was harvested below its rotation"
        )
    if float(np.abs(merged["age_delta_years"]).max()) > 1e-9:
        raise AnnualizationError("the replayed harvest age differs from the ledger")
    return merged


# ---------------------------------------------------------------------------
# Output frames
# ---------------------------------------------------------------------------


def _joined(values: Sequence[Any]) -> str:
    return "+".join(sorted({str(value) for value in values}))


def _empty_provenance() -> dict[str, Any]:
    """Return the provenance columns of a row that carries no selected block."""
    return {
        "curve_evidence_tier": "",
        "selected_level": "",
        "control_total_source": "",
        "control_factor": float("nan"),
        "weight_source": "",
        "area_basis": "",
        "benchmark_status": "",
        "pattern_floor_applied": False,
    }


def _provenance_columns(frame: pd.DataFrame) -> dict[str, Any]:
    """Return the provenance columns of one aggregate row."""
    if frame.empty:
        return _empty_provenance()
    area = frame["area_ha"].to_numpy(dtype=np.float64)
    factor = frame["control_factor"].to_numpy(dtype=np.float64)
    weighted = (
        float(np.average(factor, weights=area))
        if area.size and float(area.sum()) > 0.0
        else float("nan")
    )
    return {
        "curve_evidence_tier": _joined(frame["curve_evidence_tier"]),
        "selected_level": _joined(frame["selected_level"]),
        "control_total_source": _joined(frame["control_total_source"]),
        "control_factor": weighted,
        "weight_source": _joined(frame["weight_source"]),
        "area_basis": _joined(frame["area_basis"]),
        "benchmark_status": _joined(frame["benchmark_status"]),
        "pattern_floor_applied": bool(frame["pattern_floor_applied"].any()),
    }


def attach_group_provenance(
    frame: pd.DataFrame, ledger: pd.DataFrame, keys: Sequence[str]
) -> pd.DataFrame:
    """Return ``frame`` with the provenance of the ledger rows it aggregates."""
    grouped = ledger.groupby(list(keys), dropna=False, sort=False)
    records: list[dict[str, Any]] = []
    for key_values, group in grouped:
        values = key_values if isinstance(key_values, tuple) else (key_values,)
        record = dict(zip(keys, values, strict=True))
        record.update(_provenance_columns(group))
        records.append(record)
    provenance = pd.DataFrame(records, columns=[*keys, *PROVENANCE_COLUMNS])
    merged = frame.merge(provenance, on=list(keys), how="left", validate="one_to_one")
    for column in TEXT_PROVENANCE_COLUMNS:
        merged[column] = merged[column].fillna("")
    merged["pattern_floor_applied"] = (
        merged["pattern_floor_applied"].fillna(False).astype(bool)
    )
    return merged


def attach_provenance(
    selected: pd.DataFrame,
    provenance: pd.DataFrame,
    rotations: pd.DataFrame,
    estate: EligibleEstate,
    *,
    screen_case: str,
    landbase_weight_source: str,
) -> pd.DataFrame:
    """Return the selected-block ledger with provenance, flags and labels."""
    ledger = selected.copy()
    positions = np.searchsorted(
        estate.block_id, ledger["block_id"].to_numpy(dtype=np.int64)
    )
    if not np.array_equal(
        estate.block_id[positions], ledger["block_id"].to_numpy(dtype=np.int64)
    ):
        raise AnnualizationError("the ledger references a block outside the estate")

    ledger["frame_area_ha"] = estate.frame_area_ha[positions]
    ledger["age_above_operational_range"] = estate.age_above_operational_range[
        positions
    ]
    ledger["rotation_floor_applied"] = rotations["rotation_floor_applied"].to_numpy(
        dtype=bool
    )[positions]
    ledger["rotation_cap_applied"] = rotations["rotation_cap_applied"].to_numpy(
        dtype=bool
    )[positions]
    ledger["screen_case"] = screen_case
    ledger["harvest_area_basis"] = HARVEST_AREA_BASIS
    ledger["landbase_weight_source"] = landbase_weight_source

    merged = ledger.merge(
        provenance,
        on="block_id",
        how="left",
        validate="many_to_one",
        suffixes=("", "_estate"),
    )
    if merged["control_factor"].isna().any():
        raise AnnualizationError("a selected block has no estate provenance row")
    for column in PROVENANCE_COLUMNS:
        if column not in merged.columns:
            raise AnnualizationError(f"provenance column {column!r} is missing")
    for key, value in ROW_FLAGS.items():
        merged[key] = value
    return merged


def build_period_frame(
    result: base.SelectionResult, ledger: pd.DataFrame
) -> pd.DataFrame:
    """Return the per-period harvest with the ledger's provenance."""
    frame = result.period_rows.copy()
    frame["annual_mean_m3"] = frame["achieved_m3"] / PERIOD_LENGTH
    frame["overshoot_m3"] = np.maximum(0.0, frame["achieved_m3"] - frame["target_m3"])
    provenance = [
        _provenance_columns(ledger[ledger["period"] == int(period)])
        for period in frame["period"]
    ]
    for column in PROVENANCE_COLUMNS:
        frame[column] = [row[column] for row in provenance]
    for key, value in ROW_FLAGS.items():
        frame[key] = value
    return frame


def build_province_period_frame(
    result: base.SelectionResult, ledger: pd.DataFrame
) -> pd.DataFrame:
    """Return the per-province, per-period harvest with provenance."""
    frame = result.province_period_rows.copy()
    frame["annual_mean_m3"] = frame["achieved_m3"] / PERIOD_LENGTH
    frame["overshoot_m3"] = np.maximum(0.0, frame["achieved_m3"] - frame["target_m3"])
    provenance: list[dict[str, Any]] = []
    for row in frame.itertuples(index=False):
        provenance.append(
            _provenance_columns(
                ledger[
                    (ledger["period"] == int(row.period))
                    & (ledger["province"] == row.province)
                ]
            )
        )
    for column in PROVENANCE_COLUMNS:
        frame[column] = [row[column] for row in provenance]
    for key, value in ROW_FLAGS.items():
        frame[key] = value
    return frame


def build_annual_frame(result: base.SelectionResult, ledger: pd.DataFrame) -> pd.DataFrame:
    """Return the annual harvest series with provenance."""
    frame = result.annual_rows.copy()
    provenance: list[dict[str, Any]] = []
    for offset in frame["offset"]:
        subset = ledger[ledger["offset"] == int(offset)]
        if subset.empty:
            raise AnnualizationError(f"offset {int(offset)} has no selected block")
        provenance.append(_provenance_columns(subset))
    for column in PROVENANCE_COLUMNS:
        frame[column] = [row[column] for row in provenance]
    for key, value in ROW_FLAGS.items():
        frame[key] = value
    return frame


def build_province_frame(
    result: base.SelectionResult,
    ledger: pd.DataFrame,
    *,
    shares: Mapping[str, float],
    target_annual_m3: float,
) -> pd.DataFrame:
    """Return the 100-year provincial harvest, annual means and shortfalls."""
    province_shortfalls = result.shortfalls[
        result.shortfalls["province"] != NATIONAL_LABEL
    ]
    rows: list[dict[str, Any]] = []
    for province in (*PROVINCES, NATIONAL_LABEL):
        subset = (
            ledger
            if province == NATIONAL_LABEL
            else ledger[ledger["province"] == province]
        )
        shortfall_rows = (
            province_shortfalls
            if province == NATIONAL_LABEL
            else province_shortfalls[province_shortfalls["province"] == province]
        )
        scheduled = float(subset["volume_m3"].sum())
        first_period = subset[subset["period"] == 0]
        target = (
            target_annual_m3
            if province == NATIONAL_LABEL
            else target_annual_m3 * float(shares[province])
        )
        annual_mean = scheduled / HORIZON
        row: dict[str, Any] = {
            "province": province,
            "control_share": (
                1.0 if province == NATIONAL_LABEL else float(shares[province])
            ),
            "target_annual_m3": target,
            "scheduled_100y_m3": scheduled,
            "annual_mean_m3": annual_mean,
            "first_period_m3": float(first_period["volume_m3"].sum()),
            "first_period_annual_m3": float(first_period["volume_m3"].sum())
            / PERIOD_LENGTH,
            "area_100y_ha": float(subset["area_ha"].sum()),
            "harvest_events_100y": len(subset),
            "unique_blocks_100y": int(subset["block_id"].nunique()),
            "annual_shortfall_m3": max(0.0, target - annual_mean),
            "target_met_100y": bool(annual_mean + 1e-6 >= target),
            "period_shortfall_m3": float(shortfall_rows["shortfall_m3"].sum()),
            "shortfall_periods": int(
                shortfall_rows.loc[
                    shortfall_rows["shortfall_m3"] > 1e-6, "period"
                ].nunique()
            ),
            "rotation_floor_applied_events": int(
                subset["rotation_floor_applied"].sum()
            ),
            "rotation_cap_applied_events": int(subset["rotation_cap_applied"].sum()),
        }
        row.update(_provenance_columns(subset))
        row.update(ROW_FLAGS)
        rows.append(row)
    return pd.DataFrame(rows)


def build_rotation_frame(ledger: pd.DataFrame) -> pd.DataFrame:
    """Return the rotation distribution of the selected blocks."""
    frame = (
        ledger.groupby(
            ["rotation_raw_years", "rotation_years", "rotation_floor_applied"],
            as_index=False,
        )
        .agg(
            harvest_events=("block_id", "size"),
            unique_blocks=("block_id", "nunique"),
            area_ha=("area_ha", "sum"),
            volume_m3=("volume_m3", "sum"),
        )
        .sort_values(["rotation_raw_years", "rotation_years"], kind="mergesort")
        .reset_index(drop=True)
    )
    frame = attach_group_provenance(
        frame, ledger, ["rotation_raw_years", "rotation_years", "rotation_floor_applied"]
    )
    for key, value in ROW_FLAGS.items():
        frame[key] = value
    return frame


def build_age_class_frame(ledger: pd.DataFrame) -> pd.DataFrame:
    """Return the harvest by period, province and age class."""
    frame = (
        ledger.groupby(["period", "province", "age_class"], as_index=False)
        .agg(
            harvest_events=("block_id", "size"),
            area_ha=("area_ha", "sum"),
            volume_m3=("volume_m3", "sum"),
        )
        .sort_values(["period", "province", "age_class"], kind="mergesort")
        .reset_index(drop=True)
    )
    frame = attach_group_provenance(frame, ledger, ["period", "province", "age_class"])
    for key, value in ROW_FLAGS.items():
        frame[key] = value
    return frame


def build_schedule_frame(ledger: pd.DataFrame) -> pd.DataFrame:
    """Return the WS4-shaped schedule of the selected blocks."""
    columns = [
        "block_id",
        "treatment",
        "offset",
        "province",
        "period",
        *PROVENANCE_COLUMNS,
        *ROW_FLAGS.keys(),
    ]
    frame = ledger.copy()
    frame["treatment"] = SCHEDULE_TREATMENT
    frame = frame[columns].sort_values(
        ["offset", "block_id"], kind="mergesort"
    ).reset_index(drop=True)
    return frame


def build_shortfall_frame(
    result: base.SelectionResult, ledger: pd.DataFrame
) -> pd.DataFrame:
    """Return the recorded shortfalls with the ledger's provenance and labels.

    ``eligible_volume_m3`` is the volume the province had achieved when the
    shortfall was recorded, which is the column the WS4 artifacts carry.  The
    ``CAN`` rows carry the provenance of every block selected in that period.
    """
    frame = result.shortfalls.copy()
    frame["scope"] = frame["scope"].astype(str)
    provenance: list[dict[str, Any]] = []
    for row in frame.itertuples(index=False):
        if str(row.province) == NATIONAL_LABEL:
            subset = ledger[ledger["period"] == int(row.period)]
        else:
            subset = ledger[
                (ledger["period"] == int(row.period))
                & (ledger["province"] == str(row.province))
            ]
        provenance.append(_provenance_columns(subset))
    for column in PROVENANCE_COLUMNS:
        frame[column] = [row[column] for row in provenance]
    for key, value in ROW_FLAGS.items():
        frame[key] = value
    return frame


def _merge_replay(
    scheduler_rows: pd.DataFrame,
    replay_rows: pd.DataFrame,
    keys: Sequence[str],
    label: str,
) -> pd.DataFrame:
    """Return an outer merge of scheduler rows and replay rows, fully checked.

    An inner join silently drops a scheduler row the replay does not cover and a
    replay row the scheduler does not report; a left join silently drops the
    latter.  The merge is therefore outer and every unmatched row is asserted:
    a replay row with no scheduler row is always a defect, and a scheduler row
    with no replay row is only legitimate when the scheduler achieved nothing
    in that group.
    """
    merged = scheduler_rows.merge(
        replay_rows,
        on=list(keys),
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    unmatched = merged[merged["_merge"] != "both"]
    replay_only = unmatched[unmatched["_merge"] == "right_only"]
    if not replay_only.empty:
        raise AnnualizationError(
            f"{label}: {len(replay_only)} replay row(s) have no scheduler row"
        )
    scheduler_only = unmatched[unmatched["_merge"] == "left_only"]
    if not scheduler_only.empty:
        achieved = scheduler_only["achieved_m3"].to_numpy(dtype=np.float64)
        if np.any(achieved > 0.0):
            raise AnnualizationError(
                f"{label}: {len(scheduler_only)} scheduler row(s) carrying a "
                "positive achieved volume are missing from the replay"
            )
    merged = merged.drop(columns="_merge")
    for column in ("replay_m3", "replay_area_ha"):
        merged[column] = merged[column].fillna(0.0)
    return merged


def validate_replay_aggregates(
    result: base.SelectionResult,
    ledger: pd.DataFrame,
    replay: pd.DataFrame,
    *,
    tolerance_m3_per_ha: float = RECONCILIATION_TOLERANCE_M3_PER_HA,
) -> dict[str, Any]:
    """Check the replay against the scheduler's own period and province rows."""
    period_replay = replay.groupby("period", as_index=False).agg(
        replay_m3=("replay_volume_m3", "sum"), replay_area_ha=("area_ha", "sum")
    )
    merged = _merge_replay(result.period_rows, period_replay, ["period"], "period rows")
    period_delta = np.abs(merged["replay_m3"] - merged["achieved_m3"])
    period_allowed = tolerance_m3_per_ha * np.maximum(merged["replay_area_ha"], 1.0)
    if bool((period_delta > period_allowed).any()):
        offender = merged.loc[period_delta.idxmax()]
        raise AnnualizationError(
            f"period {int(offender['period'])} total differs from the replay by "
            f"{float(period_delta.max())!r} m3"
        )

    province_replay = replay.groupby(["period", "province"], as_index=False).agg(
        replay_m3=("replay_volume_m3", "sum"), replay_area_ha=("area_ha", "sum")
    )
    province_merged = _merge_replay(
        result.province_period_rows,
        province_replay,
        ["period", "province"],
        "province period rows",
    )
    province_delta = np.abs(
        province_merged["replay_m3"] - province_merged["achieved_m3"]
    )
    province_allowed = tolerance_m3_per_ha * np.maximum(
        province_merged["replay_area_ha"], 1.0
    )
    if bool((province_delta > province_allowed).any()):
        offender = province_merged.loc[province_delta.idxmax()]
        raise AnnualizationError(
            f"province period total differs from the replay for "
            f"{offender['province']} period {int(offender['period'])}"
        )

    ledger_total = float(ledger["volume_m3"].sum())
    replay_total = float(replay["replay_volume_m3"].sum())
    total_area = float(ledger["area_ha"].sum())
    if abs(replay_total - ledger_total) > tolerance_m3_per_ha * max(total_area, 1.0):
        raise AnnualizationError("the replay total differs from the ledger total")

    return {
        "max_abs_block_delta_m3_per_ha": float(
            np.abs(replay["delta_m3_per_ha"]).max()
        ),
        "max_abs_period_delta_m3": float(period_delta.max()),
        "max_abs_province_period_delta_m3": float(province_delta.max()),
        "ledger_total_m3": ledger_total,
        "replay_total_m3": replay_total,
        "tolerance_m3_per_ha": tolerance_m3_per_ha,
        "blocks_replayed": len(replay),
    }
