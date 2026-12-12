"""Assemble and run the P10 block-frame annualization (backbone G1).

The yield layer is rebuilt from the published inputs exactly as the P10.1
estate builds it, so the annualization cannot drift from
``national_rsyc_block_estate_v2``; the rebuild is verified against that
artifact's own ``diagnostic_volume_m3`` before anything is scheduled.  That
comparison runs on the estate's own axis (the RSYC operational range, held at
its 150-year bound), which is the axis the published artifact was built on; the
annualization itself rotates and schedules on the published 1-200 age axis
following the maintainer decision of 2026-12-09, and the difference between the
two axes is reported rather than hidden.  The land base is the per-block filter
of ``national_block_landbase_v1`` for one screen case, and the harvest level is
the frozen provincial allocation.

Run:
    .venv/bin/python scripts/national/build_p10_annualization.py \
        --data-root data --screen-cases v3_core30 v2_core30
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from workflows.national.facilities import ws4_chain_119m as chain
from workflows.national.facilities import ws4_sustainable_119m as base
from workflows.national.rsyc_block_estate import annualization as core
from workflows.national.rsyc_block_estate.artifacts import quarantine_output_dir
from workflows.national.rsyc_block_estate.build import (
    BLOCK_FRAME_DIR,
    DEFAULT_CELL_GRAIN,
    ECODISTRICT_FRONT_END_DIR,
    TILE_FRONT_END_DIR,
    TILE_OVERLAY_DIR,
)
from workflows.national.rsyc_block_estate.contributions import build_contributions
from workflows.national.rsyc_block_estate.estate import block_index_of
from workflows.national.rsyc_block_estate.inputs import (
    FIRST_AGE,
    OPERATIONAL_MAX_AGE,
    load_block_frame_blocks,
    load_block_frame_cells,
    load_composition_curves,
    load_composition_metadata,
    load_control_curves,
    load_tile_production_library,
    raw_control_matrix,
)
from workflows.national.rsyc_block_estate.reconcile import composite_key, reconcile
from workflows.national.rsyc_block_estate.species import build_species_plan
from workflows.national.rsyc_block_estate.tile_group import tile_group_composition

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_ROOT = REPO_ROOT / "data"
ESTATE_DIR = "derived/national/rsyc_block_estate_v2"
DEFAULT_OUT_DIR = "derived/national/rsyc_block_estate_v2/annualization"
LANDBASE_DIR = "derived/national/assortments/national_block_landbase_v1"
ALLOCATION_DIR = "derived/national/harvest_basis/provincial_allocation"
DEFAULT_DURABLE_REPORT = REPO_ROOT / "notes/reports/p10.2-annualization.md"
DEFAULT_DURABLE_PROVINCE_CSV = (
    REPO_ROOT / "notes/reports/p10.2-annualization-by-province.csv"
)
DEFAULT_DURABLE_SUMMARY = REPO_ROOT / "notes/reports/p10.2-annualization-summary.json"

ARTIFACT = "p10_block_estate_annualization"
ARTIFACT_VERSION = "1.0.0"
DEFAULT_SCREEN_CASE = "v3_core30"
ALTERNATIVE_SCREEN_CASE = "v2_core30"
# The land base of record (maintainer decision of 2026-12-12, issue #45):
# permanent exclusions only, no current-condition and no economic attribute.
PERMANENT_EXCLUSION_SCREEN_CASE = "permanent_exclusions"
SCREEN_CASES: tuple[str, ...] = (
    PERMANENT_EXCLUSION_SCREEN_CASE,
    DEFAULT_SCREEN_CASE,
    ALTERNATIVE_SCREEN_CASE,
)

# The nominal control total of every level; the exact total is read from the
# frozen allocation file and must agree with the nominal value.
LEVEL_NOMINAL_M3: dict[str, float] = {
    "100m": 100_000_000.1,
    "119m": 118_977_339.1,
    "150m": 150_000_000.2,
}
DEFAULT_LEVELS: tuple[str, ...] = ("100m", "119m", "150m")

PROVENANCE_FRAME_COLUMNS: tuple[str, ...] = (
    "block_id",
    "curve_evidence_tier",
    "selected_level",
    "control_total_source",
    "control_factor",
    "weight_source",
    "area_basis",
    "benchmark_status",
    "pattern_floor_applied",
)

CAVEATS: tuple[str, ...] = (
    (
        "The schedule is a national even-flow arithmetic model on the P10 "
        "block-frame estate. It is not an AAC, a tenure plan, an operability "
        "determination, an investment case, or a national supply claim."
    ),
    (
        "The land base is the per-block land base of "
        "national_block_landbase_v1, not a legal THLB: legal_thlb is false on "
        "every row and no jurisdiction without an open source is estimated. "
        "The `permanent_exclusions` case applies only permanent exclusions; "
        "the two `core30` cases are current-condition screens kept as "
        "labelled alternatives."
    ),
    (
        "Access is unpriced: no road construction, road maintenance or haul "
        "economics exist anywhere in the WS4 scheduler, so every supply figure "
        "on the `permanent_exclusions` land base is an **upper bound**."
    ),
    (
        "The harvest unit is a whole block and the harvested area of a block is "
        "its eligible land-base area. No block is split, partially selected, or "
        "scaled to meet a target."
    ),
    (
        "Yield and harvest level stay separate: the yield layer supplies m3/ha "
        "by age and the harvest level is the frozen provincial allocation."
    ),
    (
        "Rotation is the integer age of maximum MAI on the block's composed "
        "curve, clipped to 40-200 years. It is never relaxed to meet a volume "
        "target and the 40-year floor is flagged where it applies."
    ),
    (
        "The composed curve is evaluated on the published 1-200 age axis for "
        "rotation determination and for scheduling volumes; an age above that "
        "axis is evaluated at its 200-year bound and nothing is extrapolated."
    ),
    (
        "The published estate artifact evaluates the same curves on the RSYC "
        "operational range (1-150 years) and holds them at that bound, so a "
        "block older than 150 years carries a different volume in the schedule "
        "than in the estate. The difference is reported, never reconciled away."
    ),
    (
        "Provincial shortfalls are recorded and never filled from another "
        "province."
    ),
    (
        "Every row carries model_estimate, sensitivity_only, "
        "national_claim = false, policy_grade = false and "
        "supply_total_published = false."
    ),
)


class AnnualizationBuildError(ValueError):
    """Raised when the annualization build cannot be completed as specified."""


@dataclass(frozen=True)
class LevelSpec:
    """One harvest level of the frozen provincial allocation."""

    key: str
    nominal_annual_m3: float
    control_csv: Path


@dataclass(frozen=True)
class AssembledEstate:
    """Everything one screen case needs to run every harvest level."""

    screen_case: str
    landbase_weight_source: str
    estate: core.EligibleEstate
    curves: core.ComposedCurves
    rotations: pd.DataFrame
    area_matrix: Any
    provenance: pd.DataFrame
    coverage: dict[str, Any]
    reconstruction: dict[str, Any]
    axis_interaction: dict[str, Any]
    composition_area_by_source: dict[str, float]


@dataclass(frozen=True)
class HarvestUnit:
    """The contributions the scheduler may select, on the eligible land base."""

    cell_id: np.ndarray
    area_ha: np.ndarray
    pair_id: np.ndarray
    age: np.ndarray
    exclusion: dict[str, Any]


def _git_commit(root: Path) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    return completed.stdout.strip() or None


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def load_level_control(spec: LevelSpec) -> tuple[dict[str, float], float]:
    """Return the normalized frozen shares and the exact control total."""
    shares = base.load_control_shares(spec.control_csv)
    rows = chain._read_rows(spec.control_csv)
    harvest = {
        row["province"].strip().upper(): float(row["harvest_m3"]) for row in rows
    }
    total = math.fsum(harvest.values())
    if not math.isclose(total, spec.nominal_annual_m3, rel_tol=0.0, abs_tol=0.5):
        raise AnnualizationBuildError(
            f"{spec.key} control harvest total {total!r} does not match "
            f"{spec.nominal_annual_m3!r}"
        )
    return shares, total


def load_landbase_cells(
    path: Path, screen_case: str, cells_frame_path: Path
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Return per-cell eligible area, fraction, blank mask, and the case rows."""
    if not path.is_file():
        raise AnnualizationBuildError(f"missing land-base cells: {path}")
    frame = pd.read_parquet(
        path,
        columns=[
            "block_id",
            "cell_row",
            "cell_col",
            "screen_case",
            "frame_area_ha",
            "eligible_area_ha",
            "coverage_status",
            "weight_source",
        ],
    )
    case = frame[frame["screen_case"].astype(str) == screen_case]
    if case.empty:
        raise AnnualizationBuildError(
            f"the land base has no rows for screen case {screen_case!r}"
        )
    if case.duplicated(["cell_row", "cell_col"]).any():
        raise AnnualizationBuildError(
            f"land-base case {screen_case!r} is not unique on (cell_row, cell_col)"
        )
    case = case.reset_index(drop=True)
    cell_index, n_frame_cells = _cell_grid_position(case, cells_frame_path)

    eligible = case["eligible_area_ha"].to_numpy(dtype=np.float64)
    blank = np.isnan(eligible)
    frame_area = case["frame_area_ha"].to_numpy(dtype=np.float64)
    cell_eligible = np.zeros(n_frame_cells, dtype=np.float64)
    cell_frame_area = np.zeros(n_frame_cells, dtype=np.float64)
    cell_blank = np.zeros(n_frame_cells, dtype=bool)
    cell_eligible[cell_index] = np.nan_to_num(eligible, nan=0.0)
    cell_frame_area[cell_index] = frame_area
    cell_blank[cell_index] = blank
    if (cell_eligible > cell_frame_area + 1e-9).any():
        raise AnnualizationBuildError(
            "a cell's eligible area exceeds its block-frame area"
        )
    fraction = np.where(
        cell_frame_area > 0.0,
        cell_eligible / np.maximum(cell_frame_area, 1e-12),
        0.0,
    )
    return cell_eligible, fraction, cell_blank, case


def _cell_grid_position(
    case: pd.DataFrame, cells_frame_path: Path
) -> tuple[np.ndarray, int]:
    """Return the block-frame cell row of every land-base row, and the grid size."""
    frame_cells = pd.read_parquet(
        cells_frame_path, columns=["cell_row", "cell_col", "block_id"]
    )
    key_frame = frame_cells["cell_row"].to_numpy(np.int64) * 100_000 + frame_cells[
        "cell_col"
    ].to_numpy(np.int64)
    order = np.argsort(key_frame, kind="stable")
    sorted_key = key_frame[order]
    key_case = case["cell_row"].to_numpy(np.int64) * 100_000 + case[
        "cell_col"
    ].to_numpy(np.int64)
    position = np.searchsorted(sorted_key, key_case)
    if position.max() >= sorted_key.size or not np.array_equal(
        sorted_key[position], key_case
    ):
        raise AnnualizationBuildError(
            "land-base cells do not match the block-frame cell grid"
        )
    cell_index = order[position]
    if not np.array_equal(
        frame_cells["block_id"].to_numpy(np.int64)[cell_index],
        case["block_id"].to_numpy(np.int64),
    ):
        raise AnnualizationBuildError(
            "land-base block ids do not match the block-frame cells"
        )
    return cell_index, len(frame_cells)


def blank_cell_ids_from_artifact(
    path: Path, screen_case: str, cells_frame_path: Path
) -> np.ndarray:
    """Return the block-frame cell ids the land base reports as blank.

    This reads the land-base artifact on its own and derives the blank set from
    ``eligible_area_ha`` alone.  It never reuses the eligible area the harvest
    unit was built from, so a defect in the loader that zero-fills or estimates
    a blank area cannot hide a blank cell from the exclusion evidence.
    """
    if not path.is_file():
        raise AnnualizationBuildError(f"missing land-base cells: {path}")
    frame = pd.read_parquet(
        path,
        columns=[
            "block_id",
            "cell_row",
            "cell_col",
            "screen_case",
            "eligible_area_ha",
        ],
    )
    case = frame[frame["screen_case"].astype(str) == screen_case]
    if case.empty:
        raise AnnualizationBuildError(
            f"the land base has no rows for screen case {screen_case!r}"
        )
    if case.duplicated(["cell_row", "cell_col"]).any():
        raise AnnualizationBuildError(
            f"land-base case {screen_case!r} is not unique on (cell_row, cell_col)"
        )
    cell_index, _n_frame_cells = _cell_grid_position(case, cells_frame_path)
    blank = case["eligible_area_ha"].isna().to_numpy()
    return np.unique(cell_index[blank].astype(np.int64))


def blank_cell_exclusion_evidence(
    *,
    blank_cell_ids: np.ndarray,
    harvest_unit_cell_ids: np.ndarray,
    harvest_fragments: int,
) -> dict[str, Any]:
    """Return the evidence that the harvest unit carries no blank cell.

    This verifies a **structural invariant enforced by the eligibility filter**,
    not an independent validation of the schedule: a contribution survives only
    when its own cell's eligible fraction is positive, and a cell the land base
    reports as blank has no eligible area, so the intersection is empty
    whenever the blank detection and the eligibility filter agree.  It fails when
    they do not — for example when a blank eligible area is zero-filled or
    estimated instead of being left out — and ``blank_cell_ids`` is read from the
    land-base artifact independently of the array the filter was built from, so
    such a defect cannot hide itself.
    """
    blank = np.unique(np.asarray(blank_cell_ids, dtype=np.int64))
    harvested = np.unique(np.asarray(harvest_unit_cell_ids, dtype=np.int64))
    offenders = np.intersect1d(blank, harvested, assume_unique=True)
    return {
        "what_it_proves": (
            "the harvest unit carries no cell the land-base artifact reports as "
            "blank; a structural invariant of the eligibility filter "
            "(eligible_area > 0), not an independent validation"
        ),
        "blank_cells_checked": int(blank.size),
        "harvest_unit_cells_checked": int(harvested.size),
        "harvest_fragments_checked": int(harvest_fragments),
        "blank_cells_in_harvest_unit": int(offenders.size),
        "offending_cell_ids": [int(value) for value in offenders[:20]],
        "pass": offenders.size == 0,
    }


def build_harvest_unit(
    *,
    cell_index: np.ndarray,
    contribution_area: np.ndarray,
    cell_fraction: np.ndarray,
    cell_age: np.ndarray,
    pair_id: np.ndarray,
    blank_cell_ids: np.ndarray,
) -> HarvestUnit:
    """Return the eligible contributions of one screen case and their evidence.

    A contribution survives only when its own cell's eligible fraction is
    positive.  A cell the land base reports as blank carries no eligible area
    and is therefore excluded here; ``blank_cell_ids`` is supplied from an
    independent read of the artifact so the exclusion evidence can fail when
    this filter and the artifact disagree.
    """
    eligible_area = contribution_area * cell_fraction[cell_index]
    keep = eligible_area > 0.0
    cell_id = cell_index[keep]
    return HarvestUnit(
        cell_id=cell_id,
        area_ha=eligible_area[keep],
        pair_id=pair_id[keep],
        age=cell_age[keep],
        exclusion=blank_cell_exclusion_evidence(
            blank_cell_ids=blank_cell_ids,
            harvest_unit_cell_ids=cell_id,
            harvest_fragments=int(cell_id.size),
        ),
    )


def assemble_estate(
    *,
    data_root: Path,
    screen_case: str,
    estate_dir: Path,
    tile_group_fallback: bool = True,
) -> AssembledEstate:
    """Build the eligible P10 estate, its composed curves and its rotations.

    ``tile_group_fallback`` is the maintainer decision of 2026-12-09 (issue #44):
    a composition key whose published model sits above the ecodistrict level
    takes the tile's broader species-group curve.  It is applied here exactly as
    the estate build applies it, so the annualization and the published estate
    cannot drift apart.
    """
    block_frame = data_root / BLOCK_FRAME_DIR
    cells = load_block_frame_cells(block_frame / "cells.parquet")
    blocks = load_block_frame_blocks(block_frame / "blocks.parquet")
    control = load_control_curves(data_root / TILE_FRONT_END_DIR / "curves.json")
    published_composition = load_composition_curves(
        data_root / ECODISTRICT_FRONT_END_DIR / "curves.json"
    )
    metadata = load_composition_metadata(
        data_root / ECODISTRICT_FRONT_END_DIR / "curve_metadata.csv"
    )
    library = load_tile_production_library(
        data_root / TILE_OVERLAY_DIR / "rsyc_tile_production_library.csv"
    )
    raw_control = raw_control_matrix(library, control)
    plan = build_species_plan(metadata)
    tile_group = (
        tile_group_composition(
            published_composition, control, raw_control, cells.tiles, cells.provinces
        )
        if tile_group_fallback
        else None
    )
    composition = published_composition if tile_group is None else tile_group.curves
    contribution_set = build_contributions(
        cells, plan, composition, control, tile_group=tile_group
    )
    reconciliation = reconcile(
        contribution_set,
        cells,
        plan,
        composition,
        control,
        raw_control,
        DEFAULT_CELL_GRAIN,
    )

    cell_eligible, cell_fraction, cell_blank, case_rows = load_landbase_cells(
        data_root / LANDBASE_DIR / "national_block_landbase_cells.parquet",
        screen_case,
        block_frame / "cells.parquet",
    )
    if cell_eligible.size != cells.n_cells:
        raise AnnualizationBuildError(
            "the land base does not cover the block-frame cell table"
        )

    order = np.argsort(blocks.block_id, kind="stable")
    rank = np.empty(blocks.n_blocks, dtype=np.int64)
    rank[order] = np.arange(blocks.n_blocks, dtype=np.int64)
    cell_block = rank[block_index_of(cells, blocks)]

    n_control_cells = len(reconciliation.cells)
    n_species = contribution_set.n_species
    pair_parts: list[np.ndarray] = []
    cell_parts: list[np.ndarray] = []
    area_parts: list[np.ndarray] = []
    for contribution in contribution_set.contributions:
        key = composite_key(contribution, cells, DEFAULT_CELL_GRAIN, n_species)
        control_cell = reconciliation.lookup[key]
        if control_cell.size != contribution.size:
            raise AnnualizationBuildError("control-cell lookup length mismatch")
        if (control_cell < 0).any():
            raise AnnualizationBuildError(
                "a contribution resolves to no reconciled control cell"
            )
        pair_parts.append(
            (contribution.curve_index.astype(np.int64) + 1) * (n_control_cells + 1)
            + control_cell.astype(np.int64)
        )
        cell_parts.append(contribution.cell_index)
        area_parts.append(contribution.area_ha)

    pair_code = np.concatenate(pair_parts)
    cell_index = np.concatenate(cell_parts)
    contribution_area = np.concatenate(area_parts)
    unique_codes, pair_id = np.unique(pair_code, return_inverse=True)
    pair_keys = np.stack(
        [
            (unique_codes // (n_control_cells + 1)) - 1,
            unique_codes % (n_control_cells + 1),
        ],
        axis=1,
    )
    curves = core.compose_curves(
        composition_values=composition.values,
        control_values=control.values,
        factor_of_cell=reconciliation.factor_of_cell,
        composition_scale_of_cell=reconciliation.composition_scale_of_cell,
        control_curve_of_cell=reconciliation.control_curve_of_cell,
        keys=pair_keys,
    )

    cell_age = cells.age[cell_index]

    # Rebuild the published estate volume from the same composed curves so the
    # annualization provably uses the P10.1 yield layer.  The published artifact
    # evaluates every cell on the RSYC operational range and holds it at that
    # bound, so the comparison runs on that axis; the annualization schedules on
    # the published 1-200 axis and the difference is reported separately.
    estate_axis_age = np.minimum(cell_age, core.ESTATE_MAX_AGE) - FIRST_AGE
    schedule_axis_age = np.minimum(cell_age, core.SCHEDULE_MAX_AGE) - FIRST_AGE
    block_gross_volume = np.bincount(
        cell_block[cell_index],
        weights=contribution_area * curves.published[pair_id, estate_axis_age],
        minlength=blocks.n_blocks,
    )
    block_gross_volume_scheduled = np.bincount(
        cell_block[cell_index],
        weights=contribution_area * curves.published[pair_id, schedule_axis_age],
        minlength=blocks.n_blocks,
    )
    published_volume = _published_estate_volume(
        estate_dir / "estate_blocks.parquet", blocks.block_id[order]
    )
    reconstruction = _verify_estate_reconstruction(
        published_volume=published_volume,
        block_id=blocks.block_id[order],
        rebuilt_volume=block_gross_volume,
        block_frame_area=blocks.area_ha[order],
    )

    harvest_unit = build_harvest_unit(
        cell_index=cell_index,
        contribution_area=contribution_area,
        cell_fraction=cell_fraction,
        cell_age=cell_age,
        pair_id=pair_id,
        blank_cell_ids=blank_cell_ids_from_artifact(
            data_root / LANDBASE_DIR / "national_block_landbase_cells.parquet",
            screen_case,
            block_frame / "cells.parquet",
        ),
    )
    frag_cell = harvest_unit.cell_id
    frag_area = harvest_unit.area_ha
    frag_pair = harvest_unit.pair_id
    frag_age = harvest_unit.age
    frag_block = cell_block[frag_cell]

    block_eligible_area = np.bincount(
        frag_block, weights=frag_area, minlength=blocks.n_blocks
    )
    eligible_blocks = np.flatnonzero(block_eligible_area > 0.0)
    if eligible_blocks.size == 0:
        raise AnnualizationBuildError(
            f"screen case {screen_case!r} leaves no eligible block"
        )
    dense = np.full(blocks.n_blocks, -1, dtype=np.int64)
    dense[eligible_blocks] = np.arange(eligible_blocks.size, dtype=np.int64)
    frag_block_dense = dense[frag_block]
    if (frag_block_dense < 0).any():
        raise AnnualizationBuildError("a fragment references an ineligible block")

    fragment_order = np.argsort(frag_block_dense, kind="stable")
    frag_block_dense = frag_block_dense[fragment_order]
    frag_area = frag_area[fragment_order]
    frag_pair = frag_pair[fragment_order]
    frag_age = frag_age[fragment_order]

    block_area = block_eligible_area[eligible_blocks]
    age_weighted = np.bincount(
        frag_block_dense, weights=frag_area * frag_age, minlength=eligible_blocks.size
    )
    volume_initial = np.bincount(
        frag_block_dense,
        weights=frag_area
        * curves.scheduled[frag_pair, np.clip(frag_age, 0, core.CURVE_AGE_MAX)],
        minlength=eligible_blocks.size,
    )
    above_range = np.zeros(eligible_blocks.size, dtype=bool)
    np.logical_or.at(above_range, frag_block_dense, frag_age > OPERATIONAL_MAX_AGE)

    axis_interaction = _axis_interaction(
        published_volume=published_volume,
        scheduled_volume=block_gross_volume_scheduled,
        block_frame_area=blocks.area_ha[order],
        eligible_blocks=block_eligible_area > 0.0,
        cell_age=cells.age,
        cell_area_ha=cells.area_ha,
    )

    estate = core.EligibleEstate(
        block_id=blocks.block_id[order][eligible_blocks].astype(np.int64),
        province=np.asarray(blocks.provinces, dtype=object)[
            blocks.province_codes[order][eligible_blocks]
        ].astype(str),
        area_ha=block_area,
        frame_area_ha=blocks.area_ha[order][eligible_blocks],
        mean_age=age_weighted / block_area,
        volume_initial=volume_initial,
        age_above_operational_range=above_range,
        frag_block_pos=frag_block_dense,
        frag_age=frag_age.astype(np.int64),
        frag_area=frag_area,
        frag_curve_row=frag_pair.astype(np.int64),
    )
    core.validate_eligible_estate(estate)

    rotations, area_matrix = core.block_rotation_table(
        frag_block_pos=estate.frag_block_pos,
        frag_area=estate.frag_area,
        frag_curve_row=estate.frag_curve_row,
        n_blocks=estate.n_blocks,
        curves=curves,
    )
    provenance = pd.read_parquet(
        estate_dir / "estate_blocks.parquet", columns=list(PROVENANCE_FRAME_COLUMNS)
    )
    if provenance["block_id"].duplicated().any():
        raise AnnualizationBuildError("the estate block frame has duplicate block ids")

    coverage = _coverage_summary(
        case_rows=case_rows,
        cell_eligible=cell_eligible,
        cell_blank=cell_blank,
        estate=estate,
        blocks=blocks,
        order=order,
        eligible_blocks=eligible_blocks,
        block_eligible_area=block_eligible_area,
        blank_cell_exclusion=harvest_unit.exclusion,
    )
    landbase_weight_source = str(case_rows["weight_source"].mode().iloc[0])
    composition_area_by_source = {
        source: float(
            sum(
                contribution.total_area_ha
                for contribution in contribution_set.contributions
                if contribution.composition_source == source
            )
        )
        for source in sorted(
            {
                contribution.composition_source
                for contribution in contribution_set.contributions
            }
        )
    }
    return AssembledEstate(
        screen_case=screen_case,
        landbase_weight_source=landbase_weight_source,
        estate=estate,
        curves=curves,
        rotations=rotations,
        area_matrix=area_matrix,
        provenance=provenance,
        coverage=coverage,
        reconstruction=reconstruction,
        axis_interaction=axis_interaction,
        composition_area_by_source=composition_area_by_source,
    )


def _published_estate_volume(path: Path, block_id: np.ndarray) -> np.ndarray:
    """Return the published estate's diagnostic volume, aligned to the blocks."""
    if not path.is_file():
        raise AnnualizationBuildError(f"missing estate block frame: {path}")
    published = pd.read_parquet(
        path, columns=["block_id", "diagnostic_volume_m3", "row_emitted"]
    ).sort_values("block_id", kind="mergesort")
    if not np.array_equal(published["block_id"].to_numpy(np.int64), block_id):
        raise AnnualizationBuildError(
            "the estate block frame does not align with the block table"
        )
    if not bool(published["row_emitted"].all()):
        missing = int((~published["row_emitted"]).sum())
        raise AnnualizationBuildError(
            f"{missing} estate blocks have no control total; the annualization "
            "requires a complete control"
        )
    return published["diagnostic_volume_m3"].to_numpy(dtype=np.float64)


def _verify_estate_reconstruction(
    *,
    published_volume: np.ndarray,
    block_id: np.ndarray,
    rebuilt_volume: np.ndarray,
    block_frame_area: np.ndarray,
) -> dict[str, Any]:
    """Fail when the rebuilt yield layer differs from the published estate.

    The comparison axis is the published estate's own: every cell is evaluated
    on the RSYC operational range and held at its 150-year bound.  The
    annualization schedules on the published 1-200 axis, so a block older than
    150 years is expected to differ between the two layers; that difference is
    reported by :func:`_axis_interaction` and is never folded into this check.
    """
    delta = np.abs(rebuilt_volume - published_volume)
    per_ha = delta / np.maximum(block_frame_area, 1e-12)
    worst = float(per_ha.max())
    if worst > core.RECONCILIATION_TOLERANCE_M3_PER_HA:
        position = int(per_ha.argmax())
        raise AnnualizationBuildError(
            "the rebuilt yield layer does not reproduce the published estate: "
            f"block {int(block_id[position])} differs by {worst!r} m3/ha"
        )
    return {
        "blocks": int(block_id.size),
        "comparison_axis": f"rsyc_operational_1_{core.ESTATE_MAX_AGE}_held_at_bound",
        "max_abs_delta_m3_per_ha": worst,
        "max_abs_delta_m3": float(delta.max()),
        "tolerance_m3_per_ha": core.RECONCILIATION_TOLERANCE_M3_PER_HA,
    }


def _axis_interaction(
    *,
    published_volume: np.ndarray,
    scheduled_volume: np.ndarray,
    block_frame_area: np.ndarray,
    eligible_blocks: np.ndarray,
    cell_age: np.ndarray,
    cell_area_ha: np.ndarray,
) -> dict[str, Any]:
    """Return how far the annualization axis departs from the published estate.

    The published estate evaluates every cell above the RSYC operational bound
    at that bound; the annualization evaluates the same composed curve on the
    published 1-200 axis.  A block that carries a cell older than 150 years
    therefore has a different volume in the schedule than in the estate.  This
    is reported, not reconciled: whether the estate should also move to the
    1-200 axis is a maintainer decision.
    """
    delta = scheduled_volume - published_volume
    per_ha = np.abs(delta) / np.maximum(block_frame_area, 1e-12)
    moved = per_ha > core.RECONCILIATION_TOLERANCE_M3_PER_HA
    above_bound = cell_age > core.ESTATE_MAX_AGE
    return {
        "estate_axis": f"rsyc_operational_1_{core.ESTATE_MAX_AGE}_held_at_bound",
        "annualization_axis": f"published_1_{core.SCHEDULE_MAX_AGE}_held_at_bound",
        "blocks": int(published_volume.size),
        "blocks_with_a_different_volume": int(moved.sum()),
        "eligible_blocks_with_a_different_volume": int(
            (moved & eligible_blocks).sum()
        ),
        "frame_area_ha_of_differing_blocks": float(block_frame_area[moved].sum()),
        "max_abs_delta_m3": float(np.abs(delta).max()),
        "max_abs_delta_m3_per_ha": float(per_ha.max()),
        "total_delta_m3": float(delta.sum()),
        "total_abs_delta_m3": float(np.abs(delta).sum()),
        "cells_above_estate_bound": int(above_bound.sum()),
        "cell_area_ha_above_estate_bound": float(cell_area_ha[above_bound].sum()),
    }


def _coverage_summary(
    *,
    case_rows: pd.DataFrame,
    cell_eligible: np.ndarray,
    cell_blank: np.ndarray,
    estate: core.EligibleEstate,
    blocks: Any,
    order: np.ndarray,
    eligible_blocks: np.ndarray,
    block_eligible_area: np.ndarray,
    blank_cell_exclusion: dict[str, Any],
) -> dict[str, Any]:
    """Return the land-base coverage and area-conservation summary."""
    status = case_rows["coverage_status"].astype(str)
    frame_area = float(case_rows["frame_area_ha"].sum())
    eligible_ha = float(cell_eligible.sum())
    block_ha = float(estate.area_ha.sum())
    fragment_ha = float(estate.frag_area.sum())
    fragment_block_area = np.bincount(
        estate.frag_block_pos, weights=estate.frag_area, minlength=estate.n_blocks
    )

    province_of_block = np.asarray(blocks.provinces, dtype=object)[
        blocks.province_codes[order]
    ]
    eligible_provinces = sorted(set(province_of_block[eligible_blocks].astype(str)))
    by_province: list[dict[str, Any]] = []
    for province in core.PROVINCES:
        mask = province_of_block == province
        by_province.append(
            {
                "province": province,
                "frame_area_ha": float(blocks.area_ha[order][mask].sum()),
                "eligible_area_ha": float(block_eligible_area[mask].sum()),
                "blocks": int(np.count_nonzero(mask)),
                "eligible_blocks": int(
                    np.count_nonzero(mask & (block_eligible_area > 0.0))
                ),
            }
        )
    return {
        "screen_case": str(case_rows["screen_case"].iloc[0]),
        "frame_area_ha": frame_area,
        "eligible_area_ha_landbase": eligible_ha,
        "eligible_area_ha_blocks": block_ha,
        "eligible_area_ha_fragments": fragment_ha,
        "eligible_area_delta_ha": block_ha - eligible_ha,
        "eligible_area_delta_relative": (
            (block_ha - eligible_ha) / eligible_ha if eligible_ha else 0.0
        ),
        "max_block_fragment_area_gap_ha": float(
            np.abs(fragment_block_area - estate.area_ha).max()
        ),
        "cells": len(case_rows),
        "cells_blank_eligible": int(cell_blank.sum()),
        "blank_cell_exclusion": blank_cell_exclusion,
        "blank_eligible_frame_area_ha": float(
            case_rows.loc[case_rows["eligible_area_ha"].isna(), "frame_area_ha"].sum()
        ),
        "cells_by_coverage_status": {
            str(key): int(value) for key, value in status.value_counts().items()
        },
        "eligible_blocks": int(estate.n_blocks),
        "fragments": int(estate.n_fragments),
        "eligible_provinces": eligible_provinces,
        "provinces_without_eligible_area": sorted(
            set(core.PROVINCES) - set(eligible_provinces)
        ),
        "by_province": by_province,
        "weight_sources": sorted(set(case_rows["weight_source"].astype(str))),
    }


def run_level(
    assembled: AssembledEstate,
    spec: LevelSpec,
    *,
    shares: Mapping[str, float],
    target_annual_m3: float,
) -> dict[str, Any]:
    """Schedule, replay and summarize one harvest level."""
    scheduler = core.scheduler_estate(
        assembled.estate, assembled.rotations, assembled.curves, assembled.area_matrix
    )
    result = core.run_schedule(
        scheduler,
        shares=shares,
        target_period_m3=target_annual_m3 * core.PERIOD_LENGTH,
        label=f"{assembled.screen_case}_{spec.key}",
        control_label=f"frozen {spec.key} allocated_share control",
    )
    ledger = core.attach_provenance(
        result.selected,
        assembled.provenance,
        assembled.rotations,
        assembled.estate,
        screen_case=assembled.screen_case,
        landbase_weight_source=assembled.landbase_weight_source,
    )
    replay = core.replay_harvest(assembled.estate, assembled.curves, ledger)
    reconciliation = core.validate_replay_aggregates(result, ledger, replay)
    province_period_frame = core.build_province_period_frame(result, ledger)
    run = {
        "spec": spec,
        "shares": dict(shares),
        "target_annual_m3": target_annual_m3,
        "result": result,
        "ledger": ledger,
        "replay": replay,
        "reconciliation": reconciliation,
        "period_frame": core.build_period_frame(result, ledger),
        "province_period_frame": province_period_frame,
        "annual_frame": core.build_annual_frame(result, ledger),
        "province_frame": core.build_province_frame(
            result, ledger, shares=shares, target_annual_m3=target_annual_m3
        ),
        "rotation_frame": core.build_rotation_frame(ledger),
        "age_class_frame": core.build_age_class_frame(ledger),
        "shortfall_frame": core.build_shortfall_frame(result, ledger),
        "schedule_frame": core.build_schedule_frame(ledger),
    }
    run["checks"] = _level_checks(run)
    return run


def _shortfall_check(
    result: base.SelectionResult, province_period: pd.DataFrame
) -> dict[str, Any]:
    """Return the evidence that every province with a gap has a shortfall row.

    A shortfall is recorded by the scheduler whenever a province ends a period
    below its target, so a province-period that ends below target and carries no
    shortfall row means the gap was dropped.  An empty shortfall frame is only
    acceptable when no province-period ended below target.
    """
    shortfalls = result.shortfalls
    recorded: set[tuple[str, int]] = set()
    if not shortfalls.empty:
        provincial = shortfalls[
            shortfalls["province"].astype(str) != core.NATIONAL_LABEL
        ]
        recorded = {
            (str(province), int(period))
            for province, period in zip(
                provincial["province"], provincial["period"], strict=True
            )
        }
    achieved = province_period["achieved_m3"].to_numpy(dtype=np.float64)
    target = province_period["target_m3"].to_numpy(dtype=np.float64)
    gap_mask = achieved + base.PROVINCE_TARGET_TOLERANCE_M3 < target
    gaps = {
        (str(province), int(period))
        for province, period in zip(
            province_period.loc[gap_mask, "province"],
            province_period.loc[gap_mask, "period"],
            strict=True,
        )
    }
    unrecorded = sorted(gaps - recorded)
    return {
        "shortfall_rows": len(shortfalls),
        "provinces": (
            sorted({str(value) for value in shortfalls["province"]})
            if not shortfalls.empty
            else []
        ),
        "province_period_gaps": len(gaps),
        "unrecorded_gap_province_periods": [
            f"{province}:{period}" for province, period in unrecorded
        ],
        "pass": not unrecorded,
    }


def _level_checks(run: dict[str, Any]) -> dict[str, Any]:
    """Return the invariants that hold for one level run."""
    result = run["result"]
    ledger = run["ledger"]
    province_period = run["province_period_frame"]
    raw = ledger["rotation_raw_years"].to_numpy(dtype=np.int64)
    used = ledger["rotation_years"].to_numpy(dtype=np.int64)
    expected = np.clip(raw, core.ROTATION_MIN, core.ROTATION_MAX)
    rotation_ok = bool(np.array_equal(used, expected)) and bool(
        (ledger["age_at_harvest"].to_numpy(dtype=np.float64) + 1e-9 >= used).all()
    )

    own = (
        ledger.groupby(["period", "province"], as_index=False)
        .agg(ledger_m3=("volume_m3", "sum"), ledger_area_ha=("area_ha", "sum"))
    )
    merged = province_period.merge(
        own, on=["period", "province"], how="left", validate="one_to_one"
    ).fillna(0.0)
    own_blocks_only = bool(
        np.allclose(
            merged["achieved_m3"].to_numpy(dtype=np.float64),
            merged["ledger_m3"].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=1e-6 * np.maximum(merged["ledger_area_ha"].to_numpy(dtype=np.float64), 1.0),
        )
    )
    overshoot_recorded = bool(
        np.allclose(
            merged["overshoot_m3"].to_numpy(dtype=np.float64),
            np.maximum(
                0.0,
                merged["achieved_m3"].to_numpy(dtype=np.float64)
                - merged["target_m3"].to_numpy(dtype=np.float64),
            ),
            rtol=0.0,
            atol=1e-9,
        )
    )
    national_gap_periods = {
        int(value)
        for value in result.period_rows.loc[
            result.period_rows["achieved_m3"] + 1e-6
            < result.period_rows["target_m3"],
            "period",
        ]
    }
    recorded_gap_periods = {
        int(value)
        for value in result.shortfalls.loc[
            result.shortfalls["province"] == core.NATIONAL_LABEL, "period"
        ]
    }
    unrecorded_gaps = sorted(national_gap_periods - recorded_gap_periods)
    fallback_disabled = not bool(result.diagnostics["national_fallback"])

    return {
        "schedule_reconciles_with_replay": {
            **run["reconciliation"],
            "pass": run["reconciliation"]["max_abs_block_delta_m3_per_ha"]
            <= core.RECONCILIATION_TOLERANCE_M3_PER_HA,
        },
        "no_rotation_relaxation": {
            "rotation_equals_clipped_raw_peak": bool(np.array_equal(used, expected)),
            "floor_applied_events": int(ledger["rotation_floor_applied"].sum()),
            "cap_applied_events": int(ledger["rotation_cap_applied"].sum()),
            "min_age_minus_rotation_years": float(
                (
                    ledger["age_at_harvest"].to_numpy(dtype=np.float64)
                    - used.astype(np.float64)
                ).min()
            ),
            "pass": rotation_ok,
        },
        "no_cross_province_fallback": {
            "national_fallback": bool(result.diagnostics["national_fallback"]),
            "province_volume_is_own_blocks_only": own_blocks_only,
            "national_gap_periods": sorted(national_gap_periods),
            "unrecorded_national_gap_periods": unrecorded_gaps,
            "max_province_overshoot_m3": float(merged["overshoot_m3"].max()),
            "pass": fallback_disabled and own_blocks_only and not unrecorded_gaps,
        },
        "overshoot_recorded": {
            "max_province_overshoot_m3": float(merged["overshoot_m3"].max()),
            "max_period_overshoot_m3": float(
                np.maximum(
                    0.0,
                    result.period_rows["achieved_m3"] - result.period_rows["target_m3"],
                ).max()
            ),
            "pass": overshoot_recorded,
        },
        "whole_blocks_only": {
            "harvest_events": len(ledger),
            "unique_block_period_pairs": int(
                ledger.drop_duplicates(["block_id", "period"]).shape[0]
            ),
            "pass": len(ledger)
            == int(ledger.drop_duplicates(["block_id", "period"]).shape[0]),
        },
        "shortfall_recorded_per_province": _shortfall_check(result, province_period),
    }


def level_summary(assembled: AssembledEstate, run: dict[str, Any]) -> dict[str, Any]:
    """Return the durable summary of one level run."""
    result = run["result"]
    ledger = run["ledger"]
    province_frame = run["province_frame"]
    national = province_frame[province_frame["province"] == core.NATIONAL_LABEL].iloc[0]
    province_shortfalls = result.shortfalls[
        result.shortfalls["province"] != core.NATIONAL_LABEL
    ]
    national_shortfalls = result.shortfalls[
        result.shortfalls["province"] == core.NATIONAL_LABEL
    ]
    rotations = assembled.rotations
    return {
        "screen_case": assembled.screen_case,
        "level": run["spec"].key,
        "target_annual_m3": run["target_annual_m3"],
        "target_period_m3": run["target_annual_m3"] * core.PERIOD_LENGTH,
        "national": {
            "scheduled_100y_m3": float(national["scheduled_100y_m3"]),
            "annual_mean_m3": float(national["annual_mean_m3"]),
            "first_period_annual_m3": float(national["first_period_annual_m3"]),
            "annual_shortfall_m3": float(national["annual_shortfall_m3"]),
            "target_met_100y": bool(national["target_met_100y"]),
            "period_shortfall_m3": float(national["period_shortfall_m3"]),
            "shortfall_periods": int(national["shortfall_periods"]),
            "harvest_events": int(national["harvest_events_100y"]),
            "unique_blocks": int(national["unique_blocks_100y"]),
            "area_100y_ha": float(national["area_100y_ha"]),
            "period_min_m3": float(result.period_rows["achieved_m3"].min()),
            "period_max_m3": float(result.period_rows["achieved_m3"].max()),
            "annual_min_m3": float(result.annual_rows["harvest_m3"].min()),
            "annual_max_m3": float(result.annual_rows["harvest_m3"].max()),
            "annual_cv_max": float(result.period_rows["annual_cv"].max()),
            "national_period_shortfall_m3": float(
                national_shortfalls["shortfall_m3"].sum()
            ),
            "max_province_overshoot_m3": float(
                run["province_period_frame"]["overshoot_m3"].max()
            ),
        },
        "selection": {
            "harvest_events": len(ledger),
            "unique_blocks": int(ledger["block_id"].nunique()),
            "blocks_reharvested": int(ledger["block_id"].duplicated().sum()),
            "area_ha": float(ledger["area_ha"].sum()),
            "volume_m3": float(ledger["volume_m3"].sum()),
            "province_shortfall_m3": float(province_shortfalls["shortfall_m3"].sum()),
            "shortfall_provinces": sorted(
                set(
                    province_shortfalls.loc[
                        province_shortfalls["shortfall_m3"] > 1e-6, "province"
                    ].astype(str)
                )
            ),
            "shortfall_periods": sorted(
                int(value)
                for value in province_shortfalls.loc[
                    province_shortfalls["shortfall_m3"] > 1e-6, "period"
                ].unique()
            ),
            "rotation_floor_applied_events": int(
                ledger["rotation_floor_applied"].sum()
            ),
            "rotation_cap_applied_events": int(ledger["rotation_cap_applied"].sum()),
            "age_above_operational_range_events": int(
                ledger["age_above_operational_range"].sum()
            ),
            "pattern_floor_applied_events": int(ledger["pattern_floor_applied"].sum()),
        },
        "rotation": {
            "eligible_blocks": len(rotations),
            "raw_min_years": int(rotations["rotation_raw_years"].min()),
            "raw_max_years": int(rotations["rotation_raw_years"].max()),
            "used_min_years": int(rotations["rotation_years"].min()),
            "used_max_years": int(rotations["rotation_years"].max()),
            "floor_applied_blocks": int(rotations["rotation_floor_applied"].sum()),
            "cap_applied_blocks": int(rotations["rotation_cap_applied"].sum()),
            "out_of_range_blocks": int(rotations["rotation_out_of_range"].sum()),
            "raw_peak_above_rsyc_bound_blocks": int(
                (rotations["rotation_raw_years"] > OPERATIONAL_MAX_AGE).sum()
            ),
            "rsyc_axis_peak_min_years": int(
                rotations["rsyc_axis_peak_age_years"].min()
            ),
            "rsyc_axis_peak_max_years": int(
                rotations["rsyc_axis_peak_age_years"].max()
            ),
            "blocks_with_moved_mai_peak": int(rotations["mai_peak_moved"].sum()),
        },
        "reconciliation": run["reconciliation"],
        "checks": run["checks"],
        "by_province": [
            {
                key: (None if isinstance(value, float) and math.isnan(value) else value)
                for key, value in row.items()
            }
            for row in province_frame.to_dict(orient="records")
        ],
    }


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    return value


def write_run_outputs(out_dir: Path, run: dict[str, Any]) -> dict[str, str]:
    """Write every artifact of one level run and return the written paths.

    The selected-block ledger and the replay reconciliation are the two largest
    tables and are written as parquet; every aggregate is written as CSV.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = {
        "schedule": run["schedule_frame"],
        "selected_blocks": run["ledger"],
        "period_harvest": run["period_frame"],
        "province_period_harvest": run["province_period_frame"],
        "annual_harvest": run["annual_frame"],
        "province_harvest": run["province_frame"],
        "shortfalls": run["shortfall_frame"],
        "rotation_distribution": run["rotation_frame"],
        "age_class_harvest": run["age_class_frame"],
        "reconciliation": run["replay"],
    }
    paths: dict[str, str] = {}
    for name, frame in frames.items():
        if name in {"selected_blocks", "reconciliation"}:
            parquet_path = out_dir / f"{name}.parquet"
            frame.to_parquet(parquet_path, index=False, compression="zstd")
            paths[name] = str(parquet_path)
            continue
        csv_path = out_dir / f"{name}.csv"
        frame.to_csv(csv_path, index=False)
        paths[name] = str(csv_path)
    return paths


def _md_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def render_report(summary: dict[str, Any]) -> str:
    """Render the durable annualization report."""
    lines: list[str] = []
    lines.append("# P10.2 annualization: the P10 block-frame estate under backbone G1")
    lines.append("")
    lines.append(
        f"Generated {summary['generated_utc']} by `{summary['command']}` "
        f"in {summary['runtime_seconds']:.1f} s."
    )
    lines.append("")
    lines.append(
        "Evidence label: `model_estimate`. Every emitted row carries "
        "`model_estimate = true`, `sensitivity_only = true`, "
        "`national_claim = false`, `policy_grade = false` and "
        "`supply_total_published = false`. This is not an AAC, not a legal "
        "THLB, not an operability determination, and not a national supply "
        "claim."
    )
    lines.append("")
    lines.append("## 1. Rule of record")
    lines.append("")
    lines.append(
        "The annualization rule is the WS4 whole-block scheduler of "
        "`workflows/national/facilities/ws4_sustainable_119m.py`, called "
        "unchanged (`notes/adr/0012-p10-g1-aac-annualization.md`, status "
        "**proposed — requires maintainer approval**):"
    )
    lines.append("")
    lines.append("| property | value |")
    lines.append("| --- | --- |")
    lines.append(f"| periods | {core.PERIODS} x {core.PERIOD_LENGTH} years |")
    lines.append(f"| horizon | {core.HORIZON} years |")
    lines.append(
        "| rotation | integer age of maximum MAI on the block's composed curve, "
        f"clipped to {core.ROTATION_MIN}-{core.ROTATION_MAX} years, floor flagged |"
    )
    lines.append(
        "| selection | whole blocks, oldest-first, then period-start volume "
        "descending, then block id |"
    )
    lines.append(
        "| annual spread | longest-processing-time balancing over the ten "
        "offsets of the period |"
    )
    lines.append("| cross-province fallback | disabled; shortfalls are recorded |")
    lines.append(
        f"| reconciliation tolerance | {core.RECONCILIATION_TOLERANCE_M3_PER_HA:g} m3/ha |"
    )
    lines.append("")
    lines.append("## 2. Inputs and join")
    lines.append("")
    lines.append("| input | role |")
    lines.append("| --- | --- |")
    for entry in summary["inputs"].values():
        lines.append(f"| `{entry['path']}` | {entry['role']} |")
    lines.append("")
    lines.append(
        "The yield layer is rebuilt from the published inputs with the P10.1 "
        "construction (`control_factor x composition_scale(a) x "
        "raw_ecodistrict(a)`, and the tile control curve itself for a "
        "`tile_fallback` composition) and is verified against the published "
        "`national_rsyc_block_estate_v2` block frame before anything is "
        "scheduled."
    )
    lines.append("")
    lines.append(
        "The annualization evaluates the composed curve on the **published "
        f"1-{core.SCHEDULE_MAX_AGE} age axis** (maintainer decision of "
        "2026-12-09, `notes/adr/0012-p10-g1-aac-annualization.md`) for rotation "
        "determination and for scheduling volumes; an age above that axis is "
        "evaluated at its bound and nothing is extrapolated. The published "
        f"estate artifact evaluates the same curves on the RSYC operational "
        f"range (1-{OPERATIONAL_MAX_AGE} years) and holds them at that bound, "
        "so the reconstruction check compares on the estate's own axis and the "
        f"difference between the two axes is reported in §3."
        f"{len(summary['cases']) + 1}."
    )
    lines.append("")
    lines.append("## 3. Land base and the harvest unit")
    lines.append("")
    lines.append(
        "The harvest unit is a whole block and the harvested area of that block "
        "is its eligible land-base area; each contribution is netted down by "
        "its own cell's eligible fraction, so the fragment areas of a block sum "
        "exactly to the block's eligible area. No block is split, partially "
        "selected, or scaled to meet a target."
    )
    lines.append("")
    for case in summary["cases"]:
        coverage = case["coverage"]
        reconstruction = case["reconstruction"]
        lines.append(f"### 3.{summary['cases'].index(case) + 1} `{coverage['screen_case']}`")
        lines.append("")
        lines.append("| quantity | value |")
        lines.append("| --- | --- |")
        lines.append(
            f"| estate reconstruction, worst block difference (m3/ha) | "
            f"{reconstruction['max_abs_delta_m3_per_ha']:.3e} over "
            f"{reconstruction['blocks']:,} blocks on the "
            f"`{reconstruction['comparison_axis']}` axis |"
        )
        lines.append(f"| block-frame area (ha) | {coverage['frame_area_ha']:,.2f} |")
        lines.append(
            f"| eligible area, land base (ha) | {coverage['eligible_area_ha_landbase']:,.2f} |"
        )
        lines.append(
            f"| eligible area, eligible blocks (ha) | {coverage['eligible_area_ha_blocks']:,.2f} |"
        )
        lines.append(
            f"| eligible area, fragments (ha) | {coverage['eligible_area_ha_fragments']:,.2f} |"
        )
        lines.append(
            f"| area conservation delta (ha) | {coverage['eligible_area_delta_ha']:+.6f} |"
        )
        lines.append(
            f"| worst block fragment-area gap (ha) | "
            f"{coverage['max_block_fragment_area_gap_ha']:.3e} |"
        )
        lines.append(f"| cells | {coverage['cells']:,} |")
        lines.append(
            f"| cells with a blank eligible area | {coverage['cells_blank_eligible']:,} "
            f"({coverage['blank_eligible_frame_area_ha']:,.2f} ha of frame area) |"
        )
        lines.append(f"| eligible blocks | {coverage['eligible_blocks']:,} |")
        lines.append(f"| eligible fragments | {coverage['fragments']:,} |")
        lines.append(
            f"| jurisdictions with no eligible area | "
            f"{', '.join(coverage['provinces_without_eligible_area']) or 'none'} |"
        )
        lines.append(
            f"| rotation raw peak range, published 1-{core.SCHEDULE_MAX_AGE} axis "
            f"(years) | {case['rotation']['raw_min_years']}-"
            f"{case['rotation']['raw_max_years']} |"
        )
        lines.append(
            f"| rotation raw peak range, RSYC 1-{OPERATIONAL_MAX_AGE} axis "
            f"(years) | {case['rotation']['rsyc_axis_peak_min_years']}-"
            f"{case['rotation']['rsyc_axis_peak_max_years']} |"
        )
        lines.append(
            f"| rotation floor applied (eligible blocks) | "
            f"{case['rotation']['floor_applied_blocks']:,} |"
        )
        lines.append(
            f"| rotation cap applied (eligible blocks) | "
            f"{case['rotation']['cap_applied_blocks']:,} |"
        )
        lines.append(
            f"| blocks whose MAI peak moved with the axis change | "
            f"{case['rotation']['blocks_with_moved_mai_peak']:,} |"
        )
        lines.append(
            f"| blocks whose MAI peak is above the RSYC bound | "
            f"{case['rotation']['raw_peak_above_rsyc_bound_blocks']:,} |"
        )
        lines.append("")
        lines.append(
            "A blank eligible area is never zero-filled and never estimated: the "
            "cell is excluded from the harvest unit and its frame area is "
            "reported. The exclusion is enforced by the eligibility filter "
            "(`eligible_area > 0`); the emitted evidence compares the harvest "
            "unit's cell ids against the blank-cell ids read independently from "
            "the land-base artifact, so it fails when the filter and the "
            "artifact disagree."
        )
        lines.append("")
    lines.append(f"### 3.{len(summary['cases']) + 1} Axis interaction with the published estate")
    lines.append("")
    lines.append(
        "The published estate `national_rsyc_block_estate_v2` evaluates every "
        f"cell on the RSYC operational range (1-{OPERATIONAL_MAX_AGE} years) and "
        "holds it at that bound; the annualization evaluates the same composed "
        f"curve on the published 1-{core.SCHEDULE_MAX_AGE} axis. A block that "
        f"carries a cell older than {OPERATIONAL_MAX_AGE} years therefore has a "
        "different volume in the schedule than in the estate. This is reported, "
        "never reconciled away."
    )
    lines.append("")
    lines.append(
        "| screen case | blocks | blocks with a different volume | of which "
        "eligible | frame area of those blocks (ha) | worst block difference "
        "(m3) | worst block difference (m3/ha) | total difference (m3) | cells "
        f"above age {OPERATIONAL_MAX_AGE} | cell area above age "
        f"{OPERATIONAL_MAX_AGE} (ha) |"
    )
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for case in summary["cases"]:
        interaction = case["axis_interaction"]
        lines.append(
            f"| `{case['screen_case']}` | {interaction['blocks']:,} | "
            f"{interaction['blocks_with_a_different_volume']:,} | "
            f"{interaction['eligible_blocks_with_a_different_volume']:,} | "
            f"{interaction['frame_area_ha_of_differing_blocks']:,.2f} | "
            f"{interaction['max_abs_delta_m3']:,.1f} | "
            f"{interaction['max_abs_delta_m3_per_ha']:,.4f} | "
            f"{interaction['total_delta_m3']:+,.1f} | "
            f"{interaction['cells_above_estate_bound']:,} | "
            f"{interaction['cell_area_ha_above_estate_bound']:,.2f} |"
        )
    lines.append("")
    lines.append(
        "The estate-reconstruction check still passes, and it compares on the "
        "estate's own axis (`"
        f"{summary['cases'][0]['reconstruction']['comparison_axis']}`). It "
        "proves the annualization rebuilds the P10.1 yield layer; it does not "
        "claim the two axes agree."
    )
    lines.append("")
    lines.append(f"### 3.{len(summary['cases']) + 2} Composition, the land base of record, and unpriced access")
    lines.append("")
    lines.append(
        "The yield layer applies the maintainer's tile-group substitution "
        "(issue #44): a composition key whose published model sits above the "
        "ecodistrict level takes the tile's broader species-group curve. It is "
        "applied in the annualization exactly as in the estate build, so the "
        "two cannot drift apart."
    )
    lines.append("")
    lines.append("| screen case | tile-group fallback | composition area by source (ha) |")
    lines.append("| --- | --- | --- |")
    for case in summary["cases"]:
        sources = ", ".join(
            f"`{source}` {area:,.2f}"
            for source, area in sorted(case["composition_area_by_source"].items())
        )
        lines.append(
            f"| `{case['screen_case']}` | "
            f"{'applied' if case['tile_group_fallback'] else 'not applied'} | "
            f"{sources} |"
        )
    lines.append("")
    lines.append(
        f"The land base of record is `{PERMANENT_EXCLUSION_SCREEN_CASE}` "
        "(maintainer decision of 2026-12-12, issue #45): permanent exclusions "
        "only — forested minus CPCAD protected areas minus private and "
        "non-tenured land. No age, height, biomass, closure, burn, road "
        "distance or slope screen is applied to it. The two `core30` cases are "
        "current-condition screens kept as labelled alternatives."
    )
    lines.append("")
    lines.append(
        "**The `permanent_exclusions` supply figure is an upper bound, because "
        "access is unpriced.** No road construction, road maintenance or haul "
        "economics exist anywhere in the WS4 scheduler, and none is built here. "
        "The supply figures below are what the land base could deliver if every "
        "eligible block were reachable at no cost, which is not the case."
    )
    lines.append("")
    lines.append(
        "**The rotation floor now binds.** Before the tile-group substitution "
        "was applied, the raw MAI peak of every eligible block lay between 46 "
        "and 164 years and the 40-year floor and the 200-year cap were both "
        "applied zero times. With the substitution applied the raw peak range "
        "widens and the floor is applied:"
    )
    lines.append("")
    lines.append("| screen case | raw MAI peak range (years) | floor applied (blocks) | cap applied (blocks) |")
    lines.append("| --- | --- | ---: | ---: |")
    for case in summary["cases"]:
        rotation = case["rotation"]
        lines.append(
            f"| `{case['screen_case']}` | "
            f"{rotation['raw_min_years']}-{rotation['raw_max_years']} | "
            f"{rotation['floor_applied_blocks']:,} | "
            f"{rotation['cap_applied_blocks']:,} |"
        )
    lines.append("")
    lines.append(
        "The floor is the WS4 rule of record: rotation is the clipped raw peak, "
        "it is never relaxed to meet a volume target, and every floored block is "
        "flagged in the emitted ledger. Nothing was tuned to remove these blocks."
    )
    lines.append("")
    lines.append("## 4. Results")
    lines.append("")
    for index, level in enumerate(summary["levels"], start=1):
        national = level["national"]
        selection = level["selection"]
        rotation = level["rotation"]
        lines.append(
            f"### 4.{index} `{level['screen_case']}` / `{level['level']}`"
        )
        lines.append("")
        lines.append("| quantity | value |")
        lines.append("| --- | --- |")
        lines.append(f"| target (m3/yr) | {level['target_annual_m3']:,.1f} |")
        lines.append(
            f"| scheduled 100-year volume (m3) | {national['scheduled_100y_m3']:,.1f} |"
        )
        lines.append(
            f"| national annual mean (m3/yr) | {national['annual_mean_m3']:,.1f} |"
        )
        lines.append(
            f"| first-period annual mean (m3/yr) | {national['first_period_annual_m3']:,.1f} |"
        )
        lines.append(
            f"| national annual shortfall (m3/yr) | {national['annual_shortfall_m3']:,.1f} |"
        )
        lines.append(
            f"| period minimum / maximum (m3) | {national['period_min_m3']:,.1f} / "
            f"{national['period_max_m3']:,.1f} |"
        )
        lines.append(
            f"| annual minimum / maximum (m3) | {national['annual_min_m3']:,.1f} / "
            f"{national['annual_max_m3']:,.1f} |"
        )
        lines.append(
            f"| worst period annual coefficient of variation | "
            f"{national['annual_cv_max']:.3e} |"
        )
        lines.append(
            f"| largest provincial period overshoot (m3) | "
            f"{national['max_province_overshoot_m3']:,.1f} |"
        )
        lines.append(f"| harvest events | {selection['harvest_events']:,} |")
        lines.append(f"| unique blocks harvested | {selection['unique_blocks']:,} |")
        lines.append(f"| blocks re-harvested | {selection['blocks_reharvested']:,} |")
        lines.append(f"| harvested area (ha) | {selection['area_ha']:,.2f} |")
        lines.append(
            f"| provincial shortfall (m3, 100 y) | {selection['province_shortfall_m3']:,.1f} |"
        )
        lines.append(
            f"| jurisdictions with a shortfall | "
            f"{', '.join(selection['shortfall_provinces']) or 'none'} |"
        )
        lines.append(
            f"| periods with a shortfall | "
            f"{', '.join(str(value) for value in selection['shortfall_periods']) or 'none'} |"
        )
        lines.append(
            f"| rotation floor applied (events) | "
            f"{selection['rotation_floor_applied_events']:,} |"
        )
        lines.append(
            f"| rotation cap applied (events) | "
            f"{selection['rotation_cap_applied_events']:,} |"
        )
        lines.append(
            f"| pattern floor applied (events) | "
            f"{selection['pattern_floor_applied_events']:,} |"
        )
        lines.append(
            f"| used rotation range (years) | {rotation['used_min_years']}-"
            f"{rotation['used_max_years']} |"
        )
        lines.append("")
        lines.append(
            "| province | target (m3/yr) | annual mean (m3/yr) | shortfall (m3/yr) "
            "| period shortfall (m3) | events | unique blocks |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for row in level["by_province"]:
            lines.append(
                f"| {row['province']} | {row['target_annual_m3']:,.1f} | "
                f"{row['annual_mean_m3']:,.1f} | {row['annual_shortfall_m3']:,.1f} | "
                f"{row['period_shortfall_m3']:,.1f} | {row['harvest_events_100y']:,} | "
                f"{row['unique_blocks_100y']:,} |"
            )
        lines.append("")
    lines.append("## 5. Level comparison")
    lines.append("")
    lines.append(
        "The provincial period target is met by selecting whole blocks on their "
        "period-start volume, and the achieved volume is the sum of those blocks "
        "at their assigned offsets, which are larger because the stands grow "
        "inside the period. The recorded overshoot is therefore the final block "
        "plus the within-period growth of the selected blocks, and it is never "
        "reduced by splitting or scaling a block. The annual offsets are "
        "balanced by the longest-processing-time rule, which leaves a very small "
        "residual because the block volumes are taken largest-first and the tail "
        "of the estate is made of very small blocks."
    )
    lines.append("")
    header = [
        "screen case",
        "level",
        "target (m3/yr)",
        "annual mean (m3/yr)",
        "annual shortfall (m3/yr)",
        "provincial shortfall (m3)",
        "events",
        "unique blocks",
        "floor events",
    ]
    rows = [
        [
            str(level["screen_case"]),
            str(level["level"]),
            f"{level['target_annual_m3']:,.1f}",
            f"{level['national']['annual_mean_m3']:,.1f}",
            f"{level['national']['annual_shortfall_m3']:,.1f}",
            f"{level['selection']['province_shortfall_m3']:,.1f}",
            f"{level['selection']['harvest_events']:,}",
            f"{level['selection']['unique_blocks']:,}",
            f"{level['selection']['rotation_floor_applied_events']:,}",
        ]
        for level in summary["levels"]
    ]
    lines.append(_md_table(header, rows))
    lines.append("")
    lines.append("## 6. Verification")
    lines.append("")
    lines.append("| check | result | detail |")
    lines.append("| --- | --- | --- |")
    for name, check in summary["validation"].items():
        if not isinstance(check, dict):
            continue
        detail = {key: value for key, value in check.items() if key != "pass"}
        lines.append(
            f"| {name} | {'PASS' if check.get('pass') else 'FAIL'} | "
            f"`{json.dumps(_jsonable(detail), sort_keys=True)}` |"
        )
    lines.append("")
    lines.append("## 7. Caveats")
    lines.append("")
    for caveat in CAVEATS:
        lines.append(f"- {caveat}")
    lines.append("")
    lines.append("## 8. Decisions the maintainer must make")
    lines.append("")
    for item in summary["open_decisions"]:
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def _level_comparison(levels: Sequence[dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for level in levels:
        for row in level["by_province"]:
            rows.append(
                {
                    "screen_case": level["screen_case"],
                    "level": level["level"],
                    "province": row["province"],
                    "control_share": row["control_share"],
                    "target_annual_m3": row["target_annual_m3"],
                    "scheduled_100y_m3": row["scheduled_100y_m3"],
                    "annual_mean_m3": row["annual_mean_m3"],
                    "annual_shortfall_m3": row["annual_shortfall_m3"],
                    "period_shortfall_m3": row["period_shortfall_m3"],
                    "shortfall_periods": row["shortfall_periods"],
                    "target_met_100y": row["target_met_100y"],
                    "harvest_events_100y": row["harvest_events_100y"],
                    "unique_blocks_100y": row["unique_blocks_100y"],
                    "area_100y_ha": row["area_100y_ha"],
                    "rotation_floor_applied_events": row[
                        "rotation_floor_applied_events"
                    ],
                    "curve_evidence_tier": row["curve_evidence_tier"],
                    "selected_level": row["selected_level"],
                    "control_total_source": row["control_total_source"],
                    "control_factor": row["control_factor"],
                    "weight_source": row["weight_source"],
                    "area_basis": row["area_basis"],
                    "benchmark_status": row["benchmark_status"],
                    **core.ROW_FLAGS,
                }
            )
    return pd.DataFrame(rows)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument(
        "--screen-cases",
        nargs="+",
        choices=SCREEN_CASES,
        default=[PERMANENT_EXCLUSION_SCREEN_CASE, DEFAULT_SCREEN_CASE],
    )
    parser.add_argument(
        "--levels",
        nargs="+",
        choices=sorted(LEVEL_NOMINAL_M3),
        default=list(DEFAULT_LEVELS),
    )
    parser.add_argument(
        "--no-tile-group-fallback",
        action="store_true",
        help=(
            "keep the published composition ladder instead of substituting the "
            "tile's broader species-group curve for a key resolved above the "
            "ecodistrict level"
        ),
    )
    parser.add_argument("--durable-report", type=Path, default=DEFAULT_DURABLE_REPORT)
    parser.add_argument("--no-durable-report", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    started = time.time()
    data_root = Path(args.data_root)
    out_dir = Path(args.out_dir) if args.out_dir is not None else data_root / DEFAULT_OUT_DIR
    estate_dir = data_root / ESTATE_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    cases: list[dict[str, Any]] = []
    levels: list[dict[str, Any]] = []
    pending_writes: list[tuple[str, Path, dict[str, Any]]] = []
    validation: dict[str, Any] = {}

    for screen_case in args.screen_cases:
        assembled = assemble_estate(
            data_root=data_root,
            screen_case=screen_case,
            estate_dir=estate_dir,
            tile_group_fallback=not args.no_tile_group_fallback,
        )
        print(
            f"screen case {screen_case}: {assembled.estate.n_blocks:,} eligible blocks, "
            f"{assembled.estate.n_fragments:,} fragments, "
            f"{float(assembled.estate.area_ha.sum()):,.2f} ha "
            f"t={time.time()-started:.1f}s",
            flush=True,
        )
        cases.append(
            {
                "screen_case": screen_case,
                "coverage": assembled.coverage,
                "reconstruction": assembled.reconstruction,
                "composition_area_by_source": assembled.composition_area_by_source,
                "tile_group_fallback": not args.no_tile_group_fallback,
                "rotation": {
                    "raw_min_years": int(assembled.rotations["rotation_raw_years"].min()),
                    "raw_max_years": int(assembled.rotations["rotation_raw_years"].max()),
                    "floor_applied_blocks": int(
                        assembled.rotations["rotation_floor_applied"].sum()
                    ),
                    "cap_applied_blocks": int(
                        assembled.rotations["rotation_cap_applied"].sum()
                    ),
                    "raw_peak_above_rsyc_bound_blocks": int(
                        (
                            assembled.rotations["rotation_raw_years"]
                            > OPERATIONAL_MAX_AGE
                        ).sum()
                    ),
                    "rsyc_axis_peak_min_years": int(
                        assembled.rotations["rsyc_axis_peak_age_years"].min()
                    ),
                    "rsyc_axis_peak_max_years": int(
                        assembled.rotations["rsyc_axis_peak_age_years"].max()
                    ),
                    "blocks_with_moved_mai_peak": int(
                        assembled.rotations["mai_peak_moved"].sum()
                    ),
                },
                "axis_interaction": assembled.axis_interaction,
            }
        )
        validation[f"{screen_case}_area_conserved_against_landbase"] = {
            "eligible_area_ha_landbase": assembled.coverage[
                "eligible_area_ha_landbase"
            ],
            "eligible_area_ha_blocks": assembled.coverage["eligible_area_ha_blocks"],
            "delta_ha": assembled.coverage["eligible_area_delta_ha"],
            "delta_relative": assembled.coverage["eligible_area_delta_relative"],
            "pass": abs(assembled.coverage["eligible_area_delta_relative"]) <= 1e-9,
        }
        validation[f"{screen_case}_fragment_area_matches_block_area"] = {
            "max_block_fragment_area_gap_ha": assembled.coverage[
                "max_block_fragment_area_gap_ha"
            ],
            "pass": assembled.coverage["max_block_fragment_area_gap_ha"] <= 1e-6,
        }
        validation[f"{screen_case}_harvest_unit_excludes_blank_landbase_cells"] = {
            "cells_blank_eligible": assembled.coverage["cells_blank_eligible"],
            "blank_eligible_frame_area_ha": assembled.coverage[
                "blank_eligible_frame_area_ha"
            ],
            **assembled.coverage["blank_cell_exclusion"],
        }
        validation[f"{screen_case}_estate_reconstruction"] = {
            **assembled.reconstruction,
            "pass": assembled.reconstruction["max_abs_delta_m3_per_ha"]
            <= core.RECONCILIATION_TOLERANCE_M3_PER_HA,
        }

        for key in args.levels:
            spec = LevelSpec(
                key=key,
                nominal_annual_m3=LEVEL_NOMINAL_M3[key],
                control_csv=data_root / ALLOCATION_DIR / f"{key}.csv",
            )
            shares, target_annual = load_level_control(spec)
            run = run_level(
                assembled, spec, shares=shares, target_annual_m3=target_annual
            )
            level_dir = out_dir / f"{screen_case}_{spec.key}"
            pending_writes.append((f"{screen_case}_{spec.key}", level_dir, run))
            summary = level_summary(assembled, run)
            levels.append(summary)
            for name, check in run["checks"].items():
                validation[f"{screen_case}_{spec.key}_{name}"] = check
            print(
                f"level {screen_case}/{key}: annual mean "
                f"{summary['national']['annual_mean_m3']:,.1f} m3/yr, events "
                f"{summary['selection']['harvest_events']:,}, province shortfall "
                f"{summary['selection']['province_shortfall_m3']:,.1f} m3 "
                f"t={time.time()-started:.1f}s",
                flush=True,
            )
        del assembled

    failed = [
        name
        for name, check in validation.items()
        if isinstance(check, dict) and not check.get("pass", False)
    ]
    if failed:
        print(json.dumps(_jsonable(validation), indent=2), file=sys.stderr)
        print(f"validation failed: {failed}", file=sys.stderr)
        quarantine_output_dir(out_dir, label="annualization")
        return 1

    # Every artifact is written only after the gate, and a failed gate renames
    # this run's own output directory, so a previous successful build can never
    # be mistaken for the output of a failed one.
    run_paths = {
        name: write_run_outputs(level_dir, run)
        for name, level_dir, run in pending_writes
    }
    pending_writes.clear()

    summary = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": _git_commit(REPO_ROOT),
        "command": " ".join(sys.argv),
        "runtime_seconds": time.time() - started,
        "evidence_label": "model_estimate",
        "screen_cases": list(args.screen_cases),
        "levels": levels,
        "cases": cases,
        "inputs": {
            "block_frame_cells": {
                "path": _relative(data_root / BLOCK_FRAME_DIR / "cells.parquet", data_root),
                "role": "block-frame cells and SCANFI species shares",
            },
            "block_frame_blocks": {
                "path": _relative(
                    data_root / BLOCK_FRAME_DIR / "blocks.parquet", data_root
                ),
                "role": "block table and province attribution",
            },
            "estate_blocks": {
                "path": _relative(estate_dir / "estate_blocks.parquet", data_root),
                "role": "P10 estate v2 provenance and reconstruction check",
            },
            "landbase_cells": {
                "path": _relative(
                    data_root / LANDBASE_DIR / "national_block_landbase_cells.parquet",
                    data_root,
                ),
                "role": "per-block eligible land-base area of the screen case",
            },
            "tile_front_end": {
                "path": _relative(
                    data_root / TILE_FRONT_END_DIR / "curves.json", data_root
                ),
                "role": "tile front-end control curves",
            },
            "ecodistrict_front_end": {
                "path": _relative(
                    data_root / ECODISTRICT_FRONT_END_DIR / "curves.json", data_root
                ),
                "role": "raw ecodistrict composition curves",
            },
            "provincial_allocation": {
                "path": _relative(data_root / ALLOCATION_DIR, data_root),
                "role": "frozen provincial allocation of every harvest level",
            },
        },
        "validation": validation,
        "outputs": run_paths,
        "caveats": list(CAVEATS),
        "open_decisions": [
            (
                "ADR 0012 is proposed, not accepted: the WS4 whole-block scheduler "
                "as the annualization rule of record, the 119 Mm3/yr base with "
                "100 and 150 Mm3/yr as bounds, and 200 Mm3/yr rejected all await "
                "maintainer approval."
            ),
            (
                "The annualization now evaluates the composed curve on the "
                f"published 1-{core.SCHEDULE_MAX_AGE} axis (maintainer decision "
                "of 2026-12-09) while the published estate "
                "`national_rsyc_block_estate_v2` still evaluates the same curves "
                f"on the RSYC operational range 1-{OPERATIONAL_MAX_AGE} and holds "
                "them at that bound. A block carrying a cell older than "
                f"{OPERATIONAL_MAX_AGE} years therefore has a different volume in "
                "the schedule than in the estate; see the axis-interaction table. "
                "The maintainer must decide whether the estate also moves to the "
                f"1-{core.SCHEDULE_MAX_AGE} axis or whether only the "
                "rotation/scheduling layer moves."
            ),
            (
                "The harvest unit is a whole block whose harvested area is its "
                "eligible land-base area. A block that is only partly eligible is "
                "still selected whole; dropping every block that is not fully "
                "eligible would change the eligible area frame and is a "
                "maintainer decision."
            ),
            (
                "ADR 0011 is proposed, not accepted. The land base of record is "
                f"`{PERMANENT_EXCLUSION_SCREEN_CASE}` (maintainer decision of "
                "2026-12-12: permanent exclusions only, no current-condition and "
                "no economic attribute); the two screen cases are kept as "
                "labelled alternatives."
            ),
            (
                "Access is unpriced. No road construction, road maintenance or "
                "haul economics exist anywhere in the WS4 scheduler, so every "
                f"supply figure computed on `{PERMANENT_EXCLUSION_SCREEN_CASE}` "
                "is an **upper bound** until those economics are wired into the "
                "scheduler."
            ),
        ],
    }
    report = render_report(summary)
    (out_dir / "ANNUALIZATION_REPORT.md").write_text(report, encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(_jsonable(summary), indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    comparison = _level_comparison(levels)
    comparison.to_csv(out_dir / "level_comparison.csv", index=False)

    if not args.no_durable_report:
        durable = Path(args.durable_report)
        durable.parent.mkdir(parents=True, exist_ok=True)
        durable.write_text(report, encoding="utf-8")
        DEFAULT_DURABLE_PROVINCE_CSV.parent.mkdir(parents=True, exist_ok=True)
        comparison.to_csv(DEFAULT_DURABLE_PROVINCE_CSV, index=False)
        DEFAULT_DURABLE_SUMMARY.write_text(
            json.dumps(_jsonable(summary), indent=2, sort_keys=False) + "\n",
            encoding="utf-8",
        )
    print(f"wrote {out_dir} in {time.time()-started:.1f}s", flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover - module entry point
    raise SystemExit(main())
