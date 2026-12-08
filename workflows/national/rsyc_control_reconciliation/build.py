"""Build the national tile x species control reconciliation dataset.

The build allocates the SCANFI ecodistrict area frame to tiles through the
published overlay, reconciles the ecodistrict composition total to the tile
control at age 100 with one scalar per control cell, and records the scalar,
its age-wise residuals, and every flag the backbone 2.3 contract requires.
"""

from __future__ import annotations

import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from typing import Any

from .artifacts import write_allocation_csv, write_factors_csv, write_summary_json
from .inputs import (
    CONTROL_AGE,
    RECONCILIATION_AGES,
    AreaCell,
    CompositionCurve,
    ControlCurve,
    OverlayCell,
    load_area_frame,
    load_composition_curves,
    load_control_curves,
    load_overlay,
    load_production_library,
    sha256_file,
)
from .reconcile import (
    AREA_RELATIVE_TOLERANCE,
    AREA_TOLERANCE_HA,
    BACKBONE_TEST_RANGE,
    CELL_GRAINS,
    DEFAULT_CELL_GRAIN,
    RESIDUAL_TOLERANCE,
    SOURCE_EXACT_SPECIES,
    SOURCE_GROUP,
    SOURCE_GROUP_FALLBACK,
    ControlCell,
    Reconciliation,
    area_conservation,
    distribution,
    factor_bands,
    reconcile,
)
from .report import render_report

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_AREA_FRAME = (
    ROOT
    / "data/derived/national/assortments/national_area_weights"
    / "national_area_weights_ecodistrict.csv"
)
DEFAULT_OVERLAY = (
    ROOT
    / "data/derived/national/assortments/rsyc_tile_production"
    / "tile_ecodistrict_province_weights.csv"
)
DEFAULT_CONTROL_CURVES = ROOT / "data/derived/national/rsyc_front_end_v1/curves.json"
DEFAULT_COMPOSITION_CURVES = (
    ROOT / "data/derived/national/rsyc_ecodistrict_front_end_v1/curves.json"
)
DEFAULT_PRODUCTION_LIBRARY = (
    ROOT
    / "data/derived/national/assortments/rsyc_tile_production"
    / "rsyc_tile_production_library.csv"
)
DEFAULT_OUTPUT_DIR = ROOT / "data/derived/national/rsyc_control_reconciliation_v1"
DEFAULT_DURABLE_REPORT = (
    ROOT / "notes/reports/national-rsyc-control-reconciliation-v1.md"
)

ARTIFACT = "national_rsyc_control_reconciliation_v1"
SCHEMA_VERSION = "national-rsyc-control-reconciliation/1"
FRACTION_TOLERANCE = 1e-9
EXTREME_CELL_COUNT = 10


@dataclass(frozen=True)
class BuildConfig:
    """All paths and options for one reproducible reconciliation build."""

    area_frame_path: Path = DEFAULT_AREA_FRAME
    overlay_path: Path = DEFAULT_OVERLAY
    control_curves_path: Path = DEFAULT_CONTROL_CURVES
    composition_curves_path: Path = DEFAULT_COMPOSITION_CURVES
    production_library_path: Path | None = DEFAULT_PRODUCTION_LIBRARY
    output_dir: Path = DEFAULT_OUTPUT_DIR
    durable_report_path: Path | None = DEFAULT_DURABLE_REPORT
    cell_grain: str = DEFAULT_CELL_GRAIN


def _check(name: str, passed: bool, detail: Any) -> dict[str, Any]:
    return {"check": name, "passed": bool(passed), "detail": detail}


def _display_path(path: Path) -> str:
    """Return a repo-relative path when the artifact lives inside the repo."""
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


def _input_record(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def _cell_brief(cell: ControlCell) -> dict[str, Any]:
    return {
        "cell_id": cell.cell_id,
        "tile_id": cell.tile_id,
        "provinces": cell.provinces,
        "species": cell.species,
        "area_ha": cell.area_ha,
        "control_factor": cell.control_factor,
        "factor_flag": cell.factor_flag,
        "control_total_source": cell.control_total_source,
        "control_evidence_tier": cell.control_evidence_tier,
        "control_status": cell.control_status,
        "control_area_share": cell.control_area_share,
        "control_candidate_ratio_100": cell.control_candidate_ratio_100,
    }


def _grouped_counts(
    cells: Sequence[ControlCell], attribute: str
) -> dict[str, dict[str, Any]]:
    counts: Counter[str] = Counter()
    areas: defaultdict[str, float] = defaultdict(float)
    for cell in cells:
        value = str(getattr(cell, attribute))
        counts[value] += 1
        areas[value] += cell.area_ha
    return {
        value: {"cells": counts[value], "area_ha": areas[value]}
        for value in sorted(counts)
    }


def _allocation_counts(
    allocations: Sequence[Any], attribute: str
) -> dict[str, dict[str, Any]]:
    counts: Counter[str] = Counter()
    areas: defaultdict[str, float] = defaultdict(float)
    for record in allocations:
        value = str(getattr(record, attribute))
        counts[value] += 1
        areas[value] += record.allocated_area_ha
    return {
        value: {"records": counts[value], "area_ha": areas[value]}
        for value in sorted(counts)
    }


def _counts(
    area_cells: Sequence[AreaCell],
    overlay_cells: Sequence[OverlayCell],
    controls: dict[tuple[str, str, str], ControlCurve],
    result: Reconciliation,
) -> dict[str, Any]:
    cells = result.cells
    control_keys: set[tuple[str, ...]]
    cell_keys: set[tuple[str, ...]]
    if result.grain == "tile_species":
        control_keys = {(key[0], key[2]) for key in controls}
        cell_keys = {(cell.tile_id, cell.species) for cell in cells}
    else:
        control_keys = set(controls)
        cell_keys = {(cell.tile_id, cell.provinces, cell.species) for cell in cells}
    area_units = {(cell.ecodistrict_id, cell.province) for cell in area_cells}
    overlay_units = {overlay.unit_key for overlay in overlay_cells}
    return {
        "area_frame_cells": len(area_cells),
        "overlay_rows": len(overlay_cells),
        "overlay_units_without_area_frame": len(overlay_units - area_units),
        "allocation_records": len(result.allocations),
        "cells": len(cells),
        "cells_with_control": sum(
            1 for cell in cells if not cell.control_total_missing
        ),
        "control_total_missing": sum(
            1 for cell in cells if cell.control_total_missing
        ),
        "control_cells_without_allocated_area": len(control_keys - cell_keys),
        "tiles": len({cell.tile_id for cell in cells}),
        "species": len({cell.species for cell in cells}),
        "composition_keys_used": len(
            {record.composition_cell_key for record in result.allocations}
        ),
        "composition_ecodistricts_used": len(
            {record.ecodistrict_id for record in result.allocations}
        ),
    }


def _area_summary(
    area_cells: Sequence[AreaCell], result: Reconciliation
) -> dict[str, Any]:
    conservation = area_conservation(
        area_cells, result.allocations, result.unallocated
    )
    conservation["unallocated"] = [
        {
            "unit_id": item.unit_id,
            "ecodistrict_id": item.ecodistrict_id,
            "province": item.province,
            "species": item.species,
            "area_ha": item.area_ha,
            "reason": item.reason,
        }
        for item in result.unallocated
    ]
    return conservation


def _control_summary(cells: Sequence[ControlCell]) -> dict[str, Any]:
    with_control = [cell for cell in cells if not cell.control_total_missing]
    failed_checks = [cell for cell in with_control if not cell.control_checks_all_pass]
    multi_candidate = [cell for cell in with_control if cell.control_candidate_count > 1]
    return {
        "by_control_total_source": _grouped_counts(cells, "control_total_source"),
        "by_selected_level": _grouped_counts(cells, "selected_level"),
        "by_evidence_tier": _grouped_counts(with_control, "control_evidence_tier"),
        "by_status": _grouped_counts(with_control, "control_status"),
        "by_species_kind": _grouped_counts(with_control, "control_species_kind"),
        "control_checks_not_all_pass": {
            "cells": len(failed_checks),
            "area_ha": sum(cell.area_ha for cell in failed_checks),
        },
        "multi_candidate_cells": len(multi_candidate),
        "multi_candidate_area_ha": sum(cell.area_ha for cell in multi_candidate),
        "candidate_ratio_100": distribution(
            [cell.control_candidate_ratio_100 for cell in multi_candidate]
        ),
        "control_area_share": distribution(
            [cell.control_area_share for cell in with_control]
        ),
        "cells_with_control_area_share_below_half": sum(
            1 for cell in with_control if cell.control_area_share < 0.5
        ),
    }


def _factor_summary(cells: Sequence[ControlCell]) -> dict[str, Any]:
    low, high = BACKBONE_TEST_RANGE
    with_factor: list[tuple[ControlCell, float]] = []
    for cell in cells:
        if cell.control_factor is None:
            continue
        with_factor.append((cell, cell.control_factor))

    factors = [factor for _, factor in with_factor]
    outside = [
        (cell, factor) for cell, factor in with_factor if factor < low or factor > high
    ]
    total_area = sum(cell.area_ha for cell, _ in with_factor)
    outside_area = sum(cell.area_ha for cell, _ in outside)
    ordered = sorted(with_factor, key=lambda pair: pair[1])
    return {
        "backbone_test_range": list(BACKBONE_TEST_RANGE),
        "distribution": distribution(factors),
        "bands": factor_bands(factors),
        "outside_backbone_test_range": len(outside),
        "outside_backbone_test_range_share": (
            len(outside) / len(factors) if factors else 0.0
        ),
        "outside_backbone_test_range_area_ha": outside_area,
        "outside_backbone_test_range_area_share": (
            outside_area / total_area if total_area else 0.0
        ),
        "lowest": [_cell_brief(cell) for cell, _ in ordered[:EXTREME_CELL_COUNT]],
        "highest": [
            _cell_brief(cell) for cell, _ in reversed(ordered[-EXTREME_CELL_COUNT:])
        ],
    }


def _residual_summary(cells: Sequence[ControlCell]) -> dict[str, Any]:
    with_residuals: list[tuple[ControlCell, tuple[float, ...]]] = []
    for cell in cells:
        if cell.residuals is None:
            continue
        with_residuals.append((cell, cell.residuals))

    control_index = RECONCILIATION_AGES.index(CONTROL_AGE)
    by_age: dict[str, Any] = {}
    for index, age in enumerate(RECONCILIATION_AGES):
        values = [residuals[index] for _, residuals in with_residuals]
        by_age[str(age)] = {
            "relative": distribution(values),
            "absolute_relative": distribution([abs(value) for value in values]),
        }
    return {
        "by_age": by_age,
        "rmse_50_150": distribution(
            [
                cell.residual_rmse_50_150
                for cell, _ in with_residuals
                if cell.residual_rmse_50_150 is not None
            ]
        ),
        "max_abs_residual_at_control_age": max(
            (abs(residuals[control_index]) for _, residuals in with_residuals),
            default=0.0,
        ),
        "definition": (
            "(control_factor * composition_age - control_age) / control_age"
        ),
    }


def _composition_summary(result: Reconciliation) -> dict[str, Any]:
    allocations = result.allocations
    fallback = [
        record
        for record in allocations
        if record.composition_selected_level != "ecodistrict"
    ]
    unreachable = [
        record for record in allocations if record.composition_status != "built"
    ]
    return {
        "by_selected_level": _allocation_counts(allocations, "composition_selected_level"),
        "by_status": _allocation_counts(allocations, "composition_status"),
        "by_backbone_tier": _allocation_counts(allocations, "composition_backbone_tier"),
        "fallback_records": len(fallback),
        "fallback_area_ha": sum(record.allocated_area_ha for record in fallback),
        "unreachable_records": len(unreachable),
        "unreachable_area_ha": sum(
            record.allocated_area_ha for record in unreachable
        ),
    }


def _grain_sensitivity(
    area_cells: Sequence[AreaCell],
    overlay_cells: Sequence[OverlayCell],
    controls: dict[tuple[str, str, str], ControlCurve],
    composition: dict[tuple[str, str, str], CompositionCurve],
    grain: str,
) -> dict[str, Any]:
    result = reconcile(area_cells, overlay_cells, controls, composition, grain)
    factors = [
        float(cell.control_factor)
        for cell in result.cells
        if cell.control_factor is not None
    ]
    low, high = BACKBONE_TEST_RANGE
    return {
        "grain": grain,
        "cells": len(result.cells),
        "cells_with_control": sum(
            1 for cell in result.cells if not cell.control_total_missing
        ),
        "control_total_missing": sum(
            1 for cell in result.cells if cell.control_total_missing
        ),
        "factors": distribution(factors),
        "outside_backbone_test_range": sum(
            1 for factor in factors if factor < low or factor > high
        ),
        "residual_rmse_50_150": distribution(
            [
                float(cell.residual_rmse_50_150)
                for cell in result.cells
                if cell.residual_rmse_50_150 is not None
            ]
        ),
        "note": (
            "Same method and same inputs at the other cell grain; reported as a "
            "sensitivity only. The published factors are the build grain."
        ),
    }


def _cross_check(
    path: Path | None,
    result: Reconciliation,
    unallocated_area_ha: float,
) -> dict[str, Any]:
    if path is None or not Path(path).is_file():
        return {
            "status": "skipped",
            "production_library_path": str(path) if path else None,
            "detail": "no production library supplied; the allocation is checked "
            "against the area frame only",
        }
    library = load_production_library(path)
    mine: defaultdict[tuple[str, str, str], float] = defaultdict(float)
    for record in result.allocations:
        mine[(record.tile_id, record.province, record.species)] += (
            record.allocated_area_ha
        )

    compared = 0
    max_difference = 0.0
    province_cells_absent = 0
    mixed_basis_cells = 0
    for key, cell in library.items():
        if cell.allocation_basis == "province_intersection":
            if key not in mine:
                province_cells_absent += 1
                continue
            compared += 1
            max_difference = max(max_difference, abs(mine[key] - cell.area_ha))
        elif key in mine:
            mixed_basis_cells += 1

    library_no_province = sum(
        cell.no_province_intersection_area_ha for cell in library.values()
    )
    return {
        "status": "compared",
        "production_library_path": str(path),
        "province_intersection_cells_compared": compared,
        "max_abs_area_difference_ha": max_difference,
        "province_intersection_cells_absent_from_allocation": province_cells_absent,
        "mixed_basis_cells_excluded": mixed_basis_cells,
        "library_no_province_intersection_area_ha": library_no_province,
        "unallocated_area_ha": unallocated_area_ha,
        "unallocated_matches_library_no_province_intersection": abs(
            library_no_province - unallocated_area_ha
        )
        <= AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * library_no_province,
        "note": (
            "The upstream tile production library allocates the same "
            "ecodistrict x province x species area with "
            "fraction_of_district_province and adds a documented district "
            "fallback for units with no province intersection. This build uses "
            "the province overlay only and does not invent a fallback fraction."
        ),
    }


def _verification(
    area_cells: Sequence[AreaCell],
    overlay_cells: Sequence[OverlayCell],
    composition: dict[tuple[str, str, str], CompositionCurve],
    result: Reconciliation,
    area_summary: dict[str, Any],
    residuals: dict[str, Any],
    cross_check: dict[str, Any],
) -> dict[str, Any]:
    cells = result.cells
    factors = [
        float(cell.control_factor) for cell in cells if cell.control_factor is not None
    ]
    undecided = [
        cell.cell_id
        for cell in cells
        if cell.control_factor is None and not cell.control_total_missing
    ]
    missing_area = [cell.cell_id for cell in cells if cell.area_ha <= 0.0]

    fraction_sums: defaultdict[tuple[str, str], float] = defaultdict(float)
    for overlay in overlay_cells:
        fraction_sums[overlay.unit_key] += overlay.fraction_of_district_province
    max_fraction_gap = max(
        (abs(total - 1.0) for total in fraction_sums.values()), default=0.0
    )

    area_mismatch = 0
    max_area_gap = 0.0
    for record in result.allocations:
        curve = composition[(record.ecodistrict_id, record.province, record.species)]
        gap = abs(curve.area_ha - record.source_area_ha)
        max_area_gap = max(max_area_gap, gap)
        if gap > AREA_TOLERANCE_HA + AREA_RELATIVE_TOLERANCE * record.source_area_ha:
            area_mismatch += 1

    checks = [
        _check(
            "area_conservation",
            bool(area_summary["conserved"]),
            {
                "max_cell_residual_ha": area_summary["max_cell_residual_ha"],
                "total_residual_ha": area_summary["total_residual_ha"],
            },
        ),
        _check(
            "every_cell_has_a_factor_or_control_total_missing",
            not undecided,
            {"undecided_cells": undecided[:10], "count": len(undecided)},
        ),
        _check(
            "control_factors_finite_and_positive",
            all(isfinite(factor) and factor > 0.0 for factor in factors),
            {"factors": len(factors)},
        ),
        _check(
            "residual_at_control_age_is_zero",
            residuals["max_abs_residual_at_control_age"] <= RESIDUAL_TOLERANCE,
            {
                "max_abs_residual": residuals["max_abs_residual_at_control_age"],
                "tolerance": RESIDUAL_TOLERANCE,
            },
        ),
        _check(
            "every_cell_carries_positive_area",
            not missing_area,
            {"cells_without_area": missing_area[:10], "count": len(missing_area)},
        ),
        _check(
            "composition_area_matches_area_frame",
            area_mismatch == 0,
            {
                "mismatched_records": area_mismatch,
                "max_abs_gap_ha": max_area_gap,
            },
        ),
        _check(
            "overlay_fractions_sum_to_one_per_unit",
            max_fraction_gap <= FRACTION_TOLERANCE,
            {
                "units": len(fraction_sums),
                "max_abs_gap": max_fraction_gap,
                "tolerance": FRACTION_TOLERANCE,
            },
        ),
    ]
    if cross_check["status"] == "compared":
        checks.append(
            _check(
                "production_library_province_cells_match",
                cross_check["province_intersection_cells_absent_from_allocation"] == 0
                and cross_check["max_abs_area_difference_ha"]
                <= AREA_TOLERANCE_HA
                + AREA_RELATIVE_TOLERANCE
                * float(area_summary["allocated_area_ha"]),
                {
                    "compared": cross_check["province_intersection_cells_compared"],
                    "max_abs_area_difference_ha": cross_check[
                        "max_abs_area_difference_ha"
                    ],
                    "absent": cross_check[
                        "province_intersection_cells_absent_from_allocation"
                    ],
                },
            )
        )
    return {
        "passed": all(check["passed"] for check in checks),
        "checks": checks,
    }


def _summary(
    config: BuildConfig,
    area_cells: Sequence[AreaCell],
    overlay_cells: Sequence[OverlayCell],
    controls: dict[tuple[str, str, str], ControlCurve],
    composition: dict[tuple[str, str, str], CompositionCurve],
    result: Reconciliation,
    started: float,
) -> dict[str, Any]:
    area_summary = _area_summary(area_cells, result)
    residuals = _residual_summary(result.cells)
    cross_check = _cross_check(
        config.production_library_path,
        result,
        float(area_summary["unallocated_area_ha"]),
    )
    inputs = {
        "area_frame": _input_record(config.area_frame_path),
        "overlay": _input_record(config.overlay_path),
        "control_curves": _input_record(config.control_curves_path),
        "composition_curves": _input_record(config.composition_curves_path),
    }
    if cross_check["status"] == "compared":
        inputs["production_library"] = _input_record(
            Path(cross_check["production_library_path"])
        )
    return {
        "artifact": ARTIFACT,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(),
        "cell_grain": result.grain,
        "method": {
            "contract": "planning/national-rsyc-backbone.md 2.3",
            "control_age": CONTROL_AGE,
            "residual_ages": list(RECONCILIATION_AGES),
            "allocation": (
                "source ecodistrict x province x species area_ha x published "
                "fraction_of_district_province"
            ),
            "composition_total": (
                "allocated-area-weighted mean of the published ecodistrict "
                "composition chosen curves"
            ),
            "control_factor": "control_100 / composition_100",
            "residual": residuals["definition"],
            "control_ladder": [SOURCE_EXACT_SPECIES, SOURCE_GROUP, SOURCE_GROUP_FALLBACK],
            "control_selection_within_level": (
                "province with the largest allocated area in the cell; province "
                "code breaks ties"
            ),
            "backbone_test_range": list(BACKBONE_TEST_RANGE),
            "clipping": "none; no factor is clipped, tuned, or refitted",
            "area_frame_note": (
                "This is the area-frame reconciliation. The block frame will "
                "refine the area weights, not the method."
            ),
        },
        "inputs": inputs,
        "counts": _counts(area_cells, overlay_cells, controls, result),
        "area": area_summary,
        "control": _control_summary(result.cells),
        "factors": _factor_summary(result.cells),
        "residuals": residuals,
        "composition": _composition_summary(result),
        "verification": _verification(
            area_cells,
            overlay_cells,
            composition,
            result,
            area_summary,
            residuals,
            cross_check,
        ),
        "grain_sensitivity": _grain_sensitivity(
            area_cells,
            overlay_cells,
            controls,
            composition,
            next(grain for grain in CELL_GRAINS if grain != result.grain),
        ),
        "cross_check": cross_check,
        "runtime_seconds": round(time.perf_counter() - started, 1),
        "outputs": [],
    }


def build_dataset(config: BuildConfig) -> dict[str, Any]:
    """Run the reconciliation and write every artifact."""
    started = time.perf_counter()
    area_cells = load_area_frame(config.area_frame_path)
    overlay_cells = load_overlay(config.overlay_path)
    controls = load_control_curves(config.control_curves_path)
    composition = load_composition_curves(config.composition_curves_path)
    result = reconcile(
        area_cells, overlay_cells, controls, composition, config.cell_grain
    )

    summary = _summary(
        config, area_cells, overlay_cells, controls, composition, result, started
    )

    output_dir = Path(config.output_dir)
    factors_path = output_dir / "factors.csv"
    allocation_path = output_dir / "allocation.csv"
    summary_path = output_dir / "summary.json"
    report_path = output_dir / "REPORT.md"
    write_factors_csv(factors_path, result.cells)
    write_allocation_csv(allocation_path, result.allocations)

    outputs = [factors_path, allocation_path, summary_path, report_path]
    if config.durable_report_path is not None:
        outputs.append(Path(config.durable_report_path))
    summary["outputs"] = [str(path) for path in outputs]
    summary["outputs_display"] = [_display_path(path) for path in outputs]

    report = render_report(summary)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    if config.durable_report_path is not None:
        durable = Path(config.durable_report_path)
        durable.parent.mkdir(parents=True, exist_ok=True)
        durable.write_text(report, encoding="utf-8")
    write_summary_json(summary_path, summary)
    return summary
