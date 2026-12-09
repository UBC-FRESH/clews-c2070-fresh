"""Build the national block-frame control reconciliation and diagnostic estate.

Steps 3 and 4 of the national estate plan, run on the block frame rather than
on the area-weight CSV: one control scalar per ``tile x species`` control cell
reconciles the ecodistrict composition to the published tile front end at age
100, and the reconciled curves produce diagnostic block volumes.

The composition is composed on raw curves: the raw ecodistrict relative pattern
is carried and the tile front end supplies the control, so the front end applies
to the control only.

No published artifact, WS4 dataset, or chain input is read for writing, and no
national supply total is produced.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from .contributions import (
    COMPOSITION_SOURCE_ECODISTRICT,
    COMPOSITION_SOURCE_HIERARCHY_FALLBACK,
    COMPOSITION_SOURCE_TILE_FALLBACK,
    COMPOSITION_SOURCE_TILE_GROUP,
    ContributionSet,
    build_contributions,
    check_no_unassigned_ecodistrict_fill,
    unresolved_fallback_area,
)
from .estate import (
    COMPOSITION_SOURCE_MIXED,
    build_block_frame,
    build_estate_volumes,
    build_summary_frame,
)
from .inputs import (
    CONTROL_AGE,
    FIRST_AGE,
    OPERATIONAL_MAX_AGE,
    RECONCILIATION_AGES,
    BlockFrameCells,
    CurveSet,
    load_block_frame_blocks,
    load_block_frame_cells,
    load_composition_curves,
    load_composition_metadata,
    load_control_curves,
    load_overlay,
    load_tile_production_library,
    raw_control_matrix,
    sha256_file,
)
from .reconcile import (
    BACKBONE_TEST_MEDIAN,
    BACKBONE_TEST_P10,
    BACKBONE_TEST_P90,
    BACKBONE_TEST_RANGE,
    CELL_GRAINS,
    COMPOSITION_SOURCE_NONE,
    DEFAULT_CELL_GRAIN,
    PATTERN_DENOMINATOR_FLOOR_M3HA,
    ControlCell,
    Reconciliation,
    composite_key,
    distribution,
    factor_bands,
    reconcile,
    select_control,
)
from .species import build_species_plan
from .tile_group import tile_group_composition

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_ROOT = ROOT / "data"
DEFAULT_OUTPUT_DIR = DEFAULT_DATA_ROOT / "derived/national/rsyc_block_estate_v2"
DEFAULT_DURABLE_REPORT = ROOT / "notes/reports/national-block-estate-v2.md"

BLOCK_FRAME_DIR = "derived/national/assortments/national_block_frame_v1"
TILE_FRONT_END_DIR = "derived/national/rsyc_front_end_v1"
ECODISTRICT_FRONT_END_DIR = "derived/national/rsyc_ecodistrict_front_end_v1"
TILE_OVERLAY_DIR = "derived/national/assortments/rsyc_tile_production"

ARTIFACT = "national_rsyc_block_estate_v2"
SCHEMA_VERSION = "national-rsyc-block-estate/2"

AREA_TOLERANCE_HA = 1e-3
AREA_RELATIVE_TOLERANCE = 1e-9
RESIDUAL_TOLERANCE = 1e-9
BLOCK_FRAME_AREA_HA = 411250630.32

# A recomputed control factor must reproduce the published one to this absolute
# tolerance; anything larger is evidence that a factor was post-processed.
FACTOR_RECOMPUTE_TOLERANCE = 1e-12

# A stored control or composed value at the reconciliation age must reproduce the
# independently recomputed one to this relative tolerance.
VALUE_RECOMPUTE_RELATIVE_TOLERANCE = 1e-12

# The composition sources that mean "this block carries a composition".
COMPOSITION_SOURCES: tuple[str, ...] = (
    COMPOSITION_SOURCE_ECODISTRICT,
    COMPOSITION_SOURCE_TILE_FALLBACK,
    COMPOSITION_SOURCE_TILE_GROUP,
    COMPOSITION_SOURCE_HIERARCHY_FALLBACK,
    COMPOSITION_SOURCE_MIXED,
)


class BuildError(ValueError):
    """Raised when the build cannot be completed as specified."""


@dataclass(frozen=True)
class BuildConfig:
    """All paths for one reproducible block-frame estate build."""

    data_root: Path = DEFAULT_DATA_ROOT
    output_dir: Path = DEFAULT_OUTPUT_DIR
    durable_report_path: Path | None = DEFAULT_DURABLE_REPORT
    primary_grain: str = DEFAULT_CELL_GRAIN
    tile_group_fallback: bool = True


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


def _check(name: str, passed: bool, detail: Any) -> dict[str, Any]:
    return {"check": name, "passed": bool(passed), "detail": detail}


def _reconciled_cells(cells: tuple[ControlCell, ...]) -> list[ControlCell]:
    return [cell for cell in cells if cell.carries_composition]


def _composition_level_strata(
    cells: tuple[ControlCell, ...],
) -> dict[str, list[ControlCell]]:
    """Split the reconciled cells by where their composition pattern comes from.

    The backbone 3.4 test covered tiles with published models and ecodistrict
    curves.  Nationally a control cell can carry an ecodistrict-level key, a key
    the published ladder resolved above the ecodistrict, or a tile-group
    substitution.  The split is a diagnostic: it reports where the factor spread
    comes from and never changes a factor.
    """
    reconciled = _reconciled_cells(cells)
    substituted = [
        cell for cell in reconciled if cell.composition_tile_group_area_ha > 0.0
    ]
    hierarchy = [
        cell
        for cell in reconciled
        if cell.composition_tile_group_area_ha <= 0.0
        and cell.composition_fallback_key_count > 0
    ]
    ecodistrict = [
        cell
        for cell in reconciled
        if cell.composition_tile_group_area_ha <= 0.0
        and cell.composition_fallback_key_count == 0
    ]
    return {
        "ecodistrict_level_only": ecodistrict,
        "has_hierarchy_fallback_key": hierarchy,
        "has_tile_group_substitution": substituted,
    }


@dataclass(frozen=True)
class RecomputedCell:
    """One control cell's age-100 inputs and factor, recomputed from the inputs."""

    control_100: float
    composed_100: float | None
    factor: float


def _value_tolerance(value: float) -> float:
    """Return the absolute tolerance of one recomputed curve value."""
    return max(
        FACTOR_RECOMPUTE_TOLERANCE, VALUE_RECOMPUTE_RELATIVE_TOLERANCE * abs(value)
    )


def _recomputed_factors(
    contribution_set: ContributionSet,
    cells: BlockFrameCells,
    composition: CurveSet,
    control: CurveSet,
    raw_control: np.ndarray,
    grain: str,
) -> dict[str, RecomputedCell]:
    """Recompute every control cell's control, composition and factor at age 100.

    The recomputation reads the raw ecodistrict curves, the tile front-end
    control curve, the raw control curve and the block-frame cell areas only.
    It never reads ``control_values``, ``composed_values``, ``control_factor``
    or ``factor_of_cell`` from a reconciliation, so a factor that was clipped or
    tuned after the reconciliation cannot be reproduced here: the value this
    returns is the pre-clip factor.

    ``composed_100`` is the area-weighted mean of the raw ecodistrict curves
    scaled by ``tile_front_control(100) / raw_tile_control(100)``, with the
    documented pattern floor standing in for a raw control that is not positive.
    A cell with no ecodistrict composition carries a factor of exactly one.
    """
    n_species = contribution_set.n_species
    n_provinces = len(cells.provinces)
    key_parts = [
        composite_key(contribution, cells, grain, n_species)
        for contribution in contribution_set.contributions
    ]
    used: set[int] = set()
    for key in key_parts:
        used.update(np.unique(key).tolist())
    if not used:
        raise BuildError("no contribution carries positive area")
    ordered = np.asarray(sorted(used), dtype=np.int64)
    lookup = np.full(int(ordered[-1]) + 1, -1, dtype=np.int32)
    lookup[ordered] = np.arange(ordered.size, dtype=np.int32)
    n_cells = int(ordered.size)
    control_age_index = CONTROL_AGE - FIRST_AGE

    area_ha = np.zeros(n_cells, dtype=np.float64)
    composition_area_ha = np.zeros(n_cells, dtype=np.float64)
    raw_composition_100 = np.zeros(n_cells, dtype=np.float64)
    area_by_province = np.zeros((n_cells, n_provinces), dtype=np.float64)
    for contribution, key in zip(
        contribution_set.contributions, key_parts, strict=True
    ):
        cell = lookup[key]
        area = contribution.area_ha
        area_ha += np.bincount(cell, weights=area, minlength=n_cells)
        province = cells.province_codes[contribution.cell_index]
        area_by_province += np.bincount(
            cell * n_provinces + province,
            weights=area,
            minlength=n_cells * n_provinces,
        ).reshape(n_cells, n_provinces)
        if contribution.composition_source == COMPOSITION_SOURCE_TILE_FALLBACK:
            continue
        composition_area_ha += np.bincount(cell, weights=area, minlength=n_cells)
        values = composition.values[contribution.curve_index, control_age_index]
        raw_composition_100 += np.bincount(
            cell, weights=area * values, minlength=n_cells
        )

    species_group_of = dict(
        zip(composition.species, composition.species_group, strict=True)
    )
    for species, group in zip(control.species, control.species_group, strict=True):
        species_group_of.setdefault(species, group)

    recomputed: dict[str, RecomputedCell] = {}
    for position, key in enumerate(ordered.tolist()):
        species_code = key % n_species
        remainder = key // n_species
        if grain == "tile_species":
            tile_code, province_code = remainder, None
        else:
            tile_code, province_code = remainder // n_provinces, remainder % n_provinces
        tile_id = contribution_set.tiles[tile_code]
        species = contribution_set.species_vocabulary[species_code]
        species_group = species_group_of.get(species)
        if species_group is None:
            raise BuildError(f"no published species group for {species!r}")
        cell_id = (
            f"{tile_id}|{species}"
            if province_code is None
            else f"{tile_id}|{cells.provinces[province_code]}|{species}"
        )
        cell_area = float(area_ha[position])
        if cell_area <= 0.0:
            raise BuildError(f"control cell {cell_id} carries no positive area")
        area_of_province = {
            cells.provinces[code]: float(area_by_province[position, code])
            for code in range(n_provinces)
            if area_by_province[position, code] > 0.0
        }
        choice = select_control(
            tile_id,
            species,
            species_group,
            area_of_province,
            cell_area,
            control,
        )
        if choice is None:
            continue
        control_100 = float(control.values[choice.curve_index, control_age_index])
        raw_100 = float(raw_control[choice.curve_index, control_age_index])
        denominator = raw_100 if raw_100 > 0.0 else PATTERN_DENOMINATOR_FLOOR_M3HA
        composition_area = float(composition_area_ha[position])
        if composition_area <= 0.0:
            recomputed[cell_id] = RecomputedCell(
                control_100=control_100, composed_100=None, factor=1.0
            )
            continue
        composed_100 = (
            control_100 / denominator * float(raw_composition_100[position])
        ) / composition_area
        if composed_100 <= 0.0:
            raise BuildError(
                f"control cell {cell_id} has a non-positive composition total at "
                f"age {CONTROL_AGE}"
            )
        recomputed[cell_id] = RecomputedCell(
            control_100=control_100,
            composed_100=composed_100,
            factor=control_100 / composed_100,
        )
    return recomputed


def _factor_integrity(
    cells: tuple[ControlCell, ...], recomputed: Mapping[str, RecomputedCell]
) -> dict[str, Any]:
    """Return the evidence that no published factor was clipped or tuned.

    What this proves: the control value at the reconciliation age, the
    area-weighted composed value at that age, and the factor they imply are
    recomputed from the raw ecodistrict curves, the tile front-end control
    curve, the raw control curve and the cell areas (see
    :func:`_recomputed_factors`), and compared with the values the
    reconciliation stored.  The recomputed factor is the pre-clip value, so a
    stored factor that differs from it is evidence of clipping or tuning, and a
    stored control or composed value that differs is evidence the stored frame
    was edited.  A cell with no composition must carry a factor of exactly one
    and no composed values.

    What this does not prove: that a factor lies inside the backbone test range.
    The range is a reporting reference, never a clip, so a factor sitting on a
    bound is counted and reported but is only an offence when it also differs
    from its own recomputed value.
    """
    position = RECONCILIATION_AGES.index(CONTROL_AGE)
    low, high = BACKBONE_TEST_RANGE
    recomputed_count = 0
    fallback_cells = 0
    worst_factor_delta = 0.0
    worst_control_delta = 0.0
    worst_composed_delta = 0.0
    at_bound = 0
    offenders: list[str] = []
    unreproducible: list[str] = []
    for cell in cells:
        expected = recomputed.get(cell.cell_id)
        if expected is None:
            if cell.control_factor is not None or cell.control_values is not None:
                unreproducible.append(cell.cell_id)
            continue
        if cell.control_factor is None or cell.control_values is None:
            offenders.append(cell.cell_id)
            continue

        offending = False
        factor_delta = abs(cell.control_factor - expected.factor)
        worst_factor_delta = max(worst_factor_delta, factor_delta)
        offending = offending or factor_delta > FACTOR_RECOMPUTE_TOLERANCE

        control_delta = abs(cell.control_values[position] - expected.control_100)
        worst_control_delta = max(worst_control_delta, control_delta)
        offending = offending or control_delta > _value_tolerance(expected.control_100)

        if expected.composed_100 is None:
            fallback_cells += 1
            if cell.composed_values is not None or cell.control_factor != 1.0:
                offending = True
        else:
            recomputed_count += 1
            if cell.composed_values is None:
                offending = True
            else:
                composed_delta = abs(
                    cell.composed_values[position] - expected.composed_100
                )
                worst_composed_delta = max(worst_composed_delta, composed_delta)
                offending = offending or composed_delta > _value_tolerance(
                    expected.composed_100
                )

        if cell.control_factor in (low, high):
            at_bound += 1
        if offending:
            offenders.append(cell.cell_id)
    return {
        "cells_recomputed": recomputed_count,
        "fallback_cells_checked": fallback_cells,
        "max_abs_factor_delta": worst_factor_delta,
        "max_abs_control_100_delta": worst_control_delta,
        "max_abs_composed_100_delta": worst_composed_delta,
        "tolerance": FACTOR_RECOMPUTE_TOLERANCE,
        "value_relative_tolerance": VALUE_RECOMPUTE_RELATIVE_TOLERANCE,
        "cells_at_a_backbone_bound": at_bound,
        "cells_offending": len(offenders),
        "offending_cell_ids": offenders[:20],
        "cells_without_a_recomputation": len(unreproducible),
        "unreproducible_cell_ids": unreproducible[:20],
        "clipped_or_tuned": bool(offenders or unreproducible),
    }


def _factor_summary(
    cells: tuple[ControlCell, ...], integrity: Mapping[str, Any]
) -> dict[str, Any]:
    factors = [
        cell.control_factor
        for cell in cells
        if cell.control_factor is not None and cell.carries_composition
    ]
    missing = [cell for cell in cells if cell.control_total_missing]
    flagged_low = [
        cell for cell in cells if cell.factor_flag == "below_backbone_test_range"
    ]
    flagged_high = [
        cell for cell in cells if cell.factor_flag == "above_backbone_test_range"
    ]
    floored = [cell for cell in cells if cell.pattern_floor_applied]
    return {
        "control_cells": len(cells),
        "reconciled_cells": len(factors),
        "control_total_missing_cells": len(missing),
        "control_total_missing_area_ha": float(
            sum(cell.area_ha for cell in missing)
        ),
        "factor_distribution": distribution(factors),
        "factor_bands": factor_bands(factors),
        "factor_distribution_by_composition_level": {
            name: {
                "cells": len(stratum),
                "area_ha": float(sum(cell.area_ha for cell in stratum)),
                "factor_distribution": distribution(
                    [cell.control_factor for cell in stratum]
                ),
                "outside_backbone_test_range_cells": sum(
                    1
                    for cell in stratum
                    if cell.factor_flag
                    in ("below_backbone_test_range", "above_backbone_test_range")
                ),
            }
            for name, stratum in _composition_level_strata(cells).items()
        },
        "below_backbone_test_range_cells": len(flagged_low),
        "above_backbone_test_range_cells": len(flagged_high),
        "outside_backbone_test_range_cells": len(flagged_low) + len(flagged_high),
        "outlier_cell_ids_below": [cell.cell_id for cell in flagged_low],
        "outlier_cell_ids_above": [cell.cell_id for cell in flagged_high],
        "backbone_test_range": list(BACKBONE_TEST_RANGE),
        "backbone_test_p10": BACKBONE_TEST_P10,
        "backbone_test_median": BACKBONE_TEST_MEDIAN,
        "backbone_test_p90": BACKBONE_TEST_P90,
        "factor_clipped_or_tuned": integrity["clipped_or_tuned"],
        "factor_integrity": integrity,
        "pattern_floor_applied_cells": len(floored),
        "pattern_floor_applied_cell_ids": [cell.cell_id for cell in floored],
        "pattern_denominator_floor_m3ha": PATTERN_DENOMINATOR_FLOOR_M3HA,
    }


def _residual_summary(cells: tuple[ControlCell, ...]) -> dict[str, Any]:
    by_age: dict[str, Any] = {}
    for age_position, age in enumerate(RECONCILIATION_AGES):
        values = [
            cell.residuals[age_position]
            for cell in cells
            if cell.residuals is not None and cell.carries_composition
        ]
        by_age[str(age)] = distribution(values)
    rmse = [
        cell.residual_rmse_50_150
        for cell in cells
        if cell.residual_rmse_50_150 is not None and cell.carries_composition
    ]
    return {
        "ages": list(RECONCILIATION_AGES),
        "relative_residual_by_age": by_age,
        "relative_rmse_50_150": distribution(rmse),
        "relative_rmse_50_150_by_composition_level": {
            name: distribution(
                [
                    cell.residual_rmse_50_150
                    for cell in stratum
                    if cell.residual_rmse_50_150 is not None
                ]
            )
            for name, stratum in _composition_level_strata(cells).items()
        },
    }


def _source_summary(cells: tuple[ControlCell, ...]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    area: dict[str, float] = {}
    for cell in cells:
        counts[cell.control_total_source] = (
            counts.get(cell.control_total_source, 0) + 1
        )
        area[cell.control_total_source] = (
            area.get(cell.control_total_source, 0.0) + cell.area_ha
        )
    return {"cells_by_control_total_source": counts, "area_ha_by_source": area}


def _composition_source_summary(cells: tuple[ControlCell, ...]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    area: dict[str, float] = {}
    for cell in cells:
        counts[cell.composition_source] = counts.get(cell.composition_source, 0) + 1
        area[cell.composition_source] = (
            area.get(cell.composition_source, 0.0) + cell.area_ha
        )
    return {
        "cells_by_composition_source": counts,
        "area_ha_by_composition_source": area,
    }


def build_dataset(config: BuildConfig) -> dict[str, Any]:
    """Run the reconciliation and the diagnostic estate, returning the summary."""
    started = time.time()
    data_root = Path(config.data_root)
    block_frame = data_root / BLOCK_FRAME_DIR
    tile_front_end = data_root / TILE_FRONT_END_DIR
    ecodistrict_front_end = data_root / ECODISTRICT_FRONT_END_DIR
    overlay_path = data_root / TILE_OVERLAY_DIR / "tile_ecodistrict_province_weights.csv"

    cells = load_block_frame_cells(block_frame / "cells.parquet")
    blocks = load_block_frame_blocks(block_frame / "blocks.parquet")
    control = load_control_curves(tile_front_end / "curves.json")
    published_composition = load_composition_curves(
        ecodistrict_front_end / "curves.json"
    )
    metadata = load_composition_metadata(
        ecodistrict_front_end / "curve_metadata.csv"
    )
    overlay = load_overlay(overlay_path)
    library_path = data_root / TILE_OVERLAY_DIR / "rsyc_tile_production_library.csv"
    library = load_tile_production_library(library_path)
    raw_control = raw_control_matrix(library, control)
    check_no_unassigned_ecodistrict_fill(cells)

    tile_group = (
        tile_group_composition(
            published_composition, control, raw_control, cells.tiles, cells.provinces
        )
        if config.tile_group_fallback
        else None
    )
    composition = published_composition if tile_group is None else tile_group.curves

    plan = build_species_plan(metadata)
    contribution_set = build_contributions(
        cells, plan, composition, control, tile_group=tile_group
    )
    unresolved = unresolved_fallback_area(cells, plan, control)

    reconciliations: dict[str, Reconciliation] = {}
    for grain in CELL_GRAINS:
        reconciliations[grain] = reconcile(
            contribution_set, cells, plan, composition, control, raw_control, grain
        )
    primary = reconciliations[config.primary_grain]

    volumes = build_estate_volumes(
        contribution_set, cells, blocks, composition, control, primary
    )
    block_frame_out = build_block_frame(
        cells, blocks, volumes, composition, control, primary
    )
    summary_frame = build_summary_frame(
        cells, volumes, composition, control, primary
    )

    cell_area_ha = float(cells.area_ha.sum())
    block_area_ha = float(blocks.area_ha.sum())
    contribution_area_ha = float(
        sum(item.total_area_ha for item in contribution_set.contributions)
    )
    unresolved_area_ha = float(contribution_set.uncovered_area_ha.sum())
    composition_area_ha = float(
        sum(
            item.total_area_ha
            for item in contribution_set.contributions
            if item.composition_source == COMPOSITION_SOURCE_ECODISTRICT
        )
    )
    tile_group_area_ha = float(
        sum(
            item.total_area_ha
            for item in contribution_set.contributions
            if item.composition_source == COMPOSITION_SOURCE_TILE_GROUP
        )
    )
    hierarchy_area_ha = float(
        sum(
            item.total_area_ha
            for item in contribution_set.contributions
            if item.composition_source == COMPOSITION_SOURCE_HIERARCHY_FALLBACK
        )
    )
    fallback_area_ha = float(
        sum(
            item.total_area_ha
            for item in contribution_set.contributions
            if item.composition_source == COMPOSITION_SOURCE_TILE_FALLBACK
        )
    )
    missing_control_area_ha = float(volumes.missing_control_area_ha.sum())

    reconciliation_residual = _control_cell_age100_residual(primary)
    closure_residual = _reconciliation_closure(primary)
    factor_integrity = {
        grain: _factor_integrity(
            reconciliation.cells,
            _recomputed_factors(
                contribution_set,
                cells,
                composition,
                control,
                raw_control,
                grain,
            ),
        )
        for grain, reconciliation in reconciliations.items()
    }
    checks = [
        _check(
            "area.cell_area_matches_block_frame_reference",
            abs(cell_area_ha - BLOCK_FRAME_AREA_HA)
            <= AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * BLOCK_FRAME_AREA_HA,
            {
                "cell_area_ha": cell_area_ha,
                "reference_area_ha": BLOCK_FRAME_AREA_HA,
                "difference_ha": cell_area_ha - BLOCK_FRAME_AREA_HA,
            },
        ),
        _check(
            "area.block_area_matches_cell_area",
            abs(block_area_ha - cell_area_ha)
            <= AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * cell_area_ha,
            {"block_area_ha": block_area_ha, "cell_area_ha": cell_area_ha},
        ),
        _check(
            "area.contributions_conserve_block_frame_area",
            abs(contribution_area_ha + unresolved_area_ha - cell_area_ha)
            <= AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * cell_area_ha,
            {
                "contribution_area_ha": contribution_area_ha,
                "unresolved_area_ha": unresolved_area_ha,
                "cell_area_ha": cell_area_ha,
                "difference_ha": contribution_area_ha
                + unresolved_area_ha
                - cell_area_ha,
            },
        ),
        _check(
            "area.no_uncovered_area",
            abs(
                composition_area_ha
                + tile_group_area_ha
                + hierarchy_area_ha
                + fallback_area_ha
                + unresolved_area_ha
                - cell_area_ha
            )
            <= AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * cell_area_ha,
            {
                "composition_area_ha": composition_area_ha,
                "tile_group_area_ha": tile_group_area_ha,
                "hierarchy_fallback_area_ha": hierarchy_area_ha,
                "tile_fallback_area_ha": fallback_area_ha,
                "unresolved_area_ha": unresolved_area_ha,
            },
        ),
        _check(
            "coverage.every_block_has_a_weight_source",
            bool(np.all(np.asarray(blocks.weight_source_codes) >= 0)),
            {"missing": int(np.count_nonzero(blocks.weight_source_codes < 0))},
        ),
        _check(
            "coverage.every_block_has_a_composition_source",
            bool(block_frame_out["composition_source"].isin(COMPOSITION_SOURCES).all()),
            {
                "empty": int(
                    (~block_frame_out["composition_source"].isin(COMPOSITION_SOURCES)).sum()
                ),
                "none": int(
                    block_frame_out["composition_source"].eq(COMPOSITION_SOURCE_NONE).sum()
                ),
            },
        ),
        _check(
            "coverage.no_ecodistrict_filled_for_unassigned_cells",
            bool(
                np.all(
                    cells.ecodistrict_id[cells.status_mask("unassigned")] == 0
                )
            ),
            {
                "unassigned_cells": int(
                    np.count_nonzero(cells.status_mask("unassigned"))
                )
            },
        ),
        _check(
            "coverage.every_cell_has_a_composition_source",
            bool(
                np.all(
                    (volumes.composition_area_ha > 0.0)
                    | (volumes.fallback_area_ha > 0.0)
                    | (volumes.uncovered_area_ha > 0.0)
                )
            ),
            {
                "cells_without_any_composition_source": int(
                    np.count_nonzero(
                        (volumes.composition_area_ha <= 0.0)
                        & (volumes.fallback_area_ha <= 0.0)
                        & (volumes.uncovered_area_ha <= 0.0)
                    )
                )
            },
        ),
        _check(
            "reconciliation.age_100_residual_is_zero",
            reconciliation_residual <= RESIDUAL_TOLERANCE,
            {"max_abs_relative_residual_100": reconciliation_residual},
        ),
        _check(
            "reconciliation.control_cell_total_closes_at_age_100",
            closure_residual <= RESIDUAL_TOLERANCE,
            {"max_relative_gap": closure_residual},
        ),
        _check(
            "reconciliation.factors_not_clipped_or_tuned",
            not any(
                item["clipped_or_tuned"] for item in factor_integrity.values()
            ),
            {
                "backbone_test_range": list(BACKBONE_TEST_RANGE),
                "note": (
                    "every stored factor, control value and composed value at age "
                    "100 is compared with one recomputed from the raw curves and "
                    "the cell areas; the range is a reporting reference and never "
                    "a clip"
                ),
                "by_grain": factor_integrity,
            },
        ),
    ]

    summary: dict[str, Any] = {
        "artifact": ARTIFACT,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(ROOT),
        "evidence_label": "model_estimate",
        "parameters": {
            "primary_cell_grain": config.primary_grain,
            "cell_grains": list(CELL_GRAINS),
            "control_age": CONTROL_AGE,
            "reconciliation_ages": list(RECONCILIATION_AGES),
            "operational_max_age": OPERATIONAL_MAX_AGE,
            "backbone_test_range": list(BACKBONE_TEST_RANGE),
            "area_basis": "block_frame_species_area",
            "composition_construction": (
                "pattern_d(a) = raw_ecodistrict_d(a) / raw_tile_control(a); "
                "composed_d(a) = tile_front_control(a) * pattern_d(a)"
            ),
            "composition_front_ended": False,
            "tile_group_fallback": config.tile_group_fallback,
            "tile_group_substitution": (
                "a composition key whose published model sits above the "
                "ecodistrict level takes the raw curve of the tile's broader "
                "species-group model instead of the coarser-geography curve"
            ),
            "pattern_denominator_floor_m3ha": PATTERN_DENOMINATOR_FLOOR_M3HA,
            "unassigned_ecodistrict_rule": (
                "tile control curve as composition; never nearest-filled"
            ),
        },
        "inputs": {
            "block_frame_cells": {
                "path": str(block_frame / "cells.parquet"),
                "sha256": sha256_file(block_frame / "cells.parquet"),
            },
            "block_frame_blocks": {
                "path": str(block_frame / "blocks.parquet"),
                "sha256": sha256_file(block_frame / "blocks.parquet"),
            },
            "tile_front_end": {
                "path": str(tile_front_end / "curves.json"),
                "sha256": sha256_file(tile_front_end / "curves.json"),
            },
            "ecodistrict_front_end": {
                "path": str(ecodistrict_front_end / "curves.json"),
                "sha256": sha256_file(ecodistrict_front_end / "curves.json"),
                "role": "raw_volume only; the published chosen curve is not used",
            },
            "ecodistrict_metadata": {
                "path": str(ecodistrict_front_end / "curve_metadata.csv"),
                "sha256": sha256_file(ecodistrict_front_end / "curve_metadata.csv"),
            },
            "tile_production_library": {
                "path": str(library_path),
                "sha256": sha256_file(library_path),
                "models": len(library.raw_by_model),
                "role": "raw control curve by model_id (b1-b4 at ages 1-200)",
            },
            "tile_overlay": {
                "path": str(overlay_path),
                "sha256": sha256_file(overlay_path),
                "rows": len(overlay),
                "role": "cross-check only; the block frame carries its own tile, "
                "ecodistrict, and province per cell",
            },
        },
        "counts": {
            "cells": cells.n_cells,
            "blocks": blocks.n_blocks,
            "tiles": len(cells.tiles),
            "provinces": len(cells.provinces),
            "ecodistricts": int(
                np.unique(cells.ecodistrict_id[cells.ecodistrict_id > 0]).size
            ),
            "tile_control_curves": len(control),
            "ecodistrict_composition_curves": len(composition),
            "contributions": len(contribution_set.contributions),
            "contribution_rows": int(
                sum(item.size for item in contribution_set.contributions)
            ),
        },
        "area": {
            "block_frame_cell_area_ha": cell_area_ha,
            "block_frame_block_area_ha": block_area_ha,
            "contribution_area_ha": contribution_area_ha,
            "ecodistrict_composition_area_ha": composition_area_ha,
            "tile_group_substitution_area_ha": tile_group_area_ha,
            "hierarchy_fallback_area_ha": hierarchy_area_ha,
            "tile_fallback_area_ha": fallback_area_ha,
            "unresolved_tile_fallback_area_ha": unresolved_area_ha,
            "unresolved_tile_fallback_area_by_class_ha": unresolved,
            "tile_fallback_area_ha_by_resolution": _tile_fallback_resolution_area(
                contribution_set
            ),
            "missing_control_area_ha": missing_control_area_ha,
            "no_control_area_ha": missing_control_area_ha + unresolved_area_ha,
            "tile_fallback_share_of_area": (
                fallback_area_ha / cell_area_ha if cell_area_ha else 0.0
            ),
        },
        "reconciliation": {
            grain: {
                "control_cells": len(reconciliation.cells),
                "control_total_source": _source_summary(reconciliation.cells),
                "composition_source": _composition_source_summary(
                    reconciliation.cells
                ),
                "factors": _factor_summary(
                    reconciliation.cells, factor_integrity[grain]
                ),
                "residuals": _residual_summary(reconciliation.cells),
            }
            for grain, reconciliation in reconciliations.items()
        },
        "estate": _estate_summary(summary_frame, block_frame_out),
        "validation": {
            "checks": checks,
            "passed": all(check["passed"] for check in checks),
        },
        "runtime_seconds": time.time() - started,
    }
    return {
        "summary": summary,
        "cells": cells,
        "blocks": blocks,
        "control": control,
        "composition": composition,
        "reconciliations": reconciliations,
        "block_frame": block_frame_out,
        "summary_frame": summary_frame,
        "volumes": volumes,
    }


def _control_cell_age100_residual(reconciliation: Reconciliation) -> float:
    position = RECONCILIATION_AGES.index(CONTROL_AGE)
    residuals = [
        abs(cell.residuals[position])
        for cell in reconciliation.cells
        if cell.residuals is not None
    ]
    return float(max(residuals)) if residuals else 0.0


def _reconciliation_closure(reconciliation: Reconciliation) -> float:
    """Return the worst relative gap between the scaled cell total and control.

    A control cell reconciles exactly when the ecodistrict-composition area
    scaled by the factor plus the tile-fallback area, all evaluated at age 100,
    equals the control curve times the cell area.
    """
    position = RECONCILIATION_AGES.index(CONTROL_AGE)
    worst = 0.0
    for cell in reconciliation.cells:
        if cell.control_values is None or cell.control_factor is None:
            continue
        control_100 = cell.control_values[position]
        scaled = cell.tile_fallback_area_ha * control_100
        if cell.composed_values is not None:
            scaled += (
                cell.control_factor
                * cell.composition_area_ha
                * cell.composed_values[position]
            )
        expected = cell.area_ha * control_100
        if expected <= 0.0:
            continue
        worst = max(worst, abs(scaled - expected) / expected)
    return worst


def _tile_fallback_resolution_area(
    contribution_set: Any,
) -> dict[str, float]:
    """Return tile-fallback area by the resolution label that produced it."""
    area: dict[str, float] = {}
    for contribution in contribution_set.contributions:
        if contribution.composition_source != COMPOSITION_SOURCE_TILE_FALLBACK:
            continue
        for code in np.unique(contribution.resolution_code):
            label = contribution_set.resolution_label(int(code))
            mask = contribution.resolution_code == code
            area[label] = area.get(label, 0.0) + float(
                contribution.area_ha[mask].sum()
            )
    return area


def _estate_summary(summary_frame: Any, block_frame_out: Any) -> dict[str, Any]:
    national = summary_frame[summary_frame["level"] == "national"]
    province = summary_frame[summary_frame["level"] == "province"]
    return {
        "national": national.to_dict(orient="records"),
        "by_province": province.to_dict(orient="records"),
        "levels": {
            level: int((summary_frame["level"] == level).sum())
            for level in ("national", "province", "ecodistrict", "tile")
        },
        "blocks": len(block_frame_out),
        "blocks_row_emitted": int(block_frame_out["row_emitted"].sum()),
        "blocks_control_total_missing": int(
            block_frame_out["control_total_missing"].sum()
        ),
        "blocks_age_above_operational_range": int(
            block_frame_out["age_above_operational_range"].sum()
        ),
        "supply_total_published": False,
        "open_gaps": {
            "G1": "national AAC and annualization are undecided",
            "G2": "THLB and operability are undecided",
        },
    }
