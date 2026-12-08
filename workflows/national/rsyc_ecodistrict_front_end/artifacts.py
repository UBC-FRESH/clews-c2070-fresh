"""Artifact writers for the national ecodistrict composition front end."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..assortments.rsyc_tile_production import sha256_file
from ..rsyc_front_end.front_end import C2_TOL, P_MAX, P_MIN
from .build import (
    ARTIFACT,
    CONSTRUCTION,
    SCHEMA_VERSION,
    STATUSES,
    BuildConfig,
    CurveRecord,
)
from .resolve import ECOLOGICAL_LEVELS, PRIMARY_TARGET_SOURCE, REVERSAL_PREDICATE

METRIC_KEYS = (
    "cmai_age_raw",
    "cmai_value_raw",
    "cmai_age_chosen",
    "cmai_value_chosen",
    "cmai_ratio",
    "cmai_age_error_years",
    "abs_cmai_age_error_years",
    "mature_delta",
    "late_delta",
    "g_at_1",
    "g_at_J_minus_1",
    "max_front_second_difference",
)


def _json_number(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def _curve_payload(record: CurveRecord) -> dict[str, Any]:
    cell = record.cell
    curve = record.curve
    metrics = curve.metrics
    model = curve.model
    target = curve.target
    return {
        "cell_key": cell.cell_key,
        "curve_key": cell.curve_key,
        "unit_id": cell.unit_id,
        "province": cell.province,
        "ecodistrict_id": cell.ecodistrict_id,
        "ecodistrict": cell.ecodistrict,
        "ecoregion": cell.ecoregion,
        "ecoprovince": cell.ecoprovince,
        "ecozone": cell.ecozone,
        "scanfi_class": cell.scanfi_class,
        "target_species": cell.target_species,
        "species_kind": cell.species_kind,
        "species_group": cell.species_group,
        "area_ha": _json_number(cell.area_ha),
        "crown_closure_area_ha": _json_number(cell.crown_closure_area_ha),
        "forest_area_ha": _json_number(cell.forest_area_ha),
        "area_fraction_of_forest": _json_number(cell.area_fraction_of_forest),
        "basis": cell.basis,
        "allocation_fraction": _json_number(cell.allocation_fraction),
        "confidence": cell.confidence,
        "raw_volume": (
            [float(value) for value in curve.raw] if curve.raw is not None else None
        ),
        "chosen_volume": (
            [float(value) for value in curve.chosen]
            if curve.chosen is not None
            else None
        ),
        "source": {
            "model_id": model.model_id,
            "selected_level": model.selected_level,
            "strata_id": model.strata_id,
            "source_species": model.source_species,
            "source_kind": model.source_kind,
            "evidence_tier": model.evidence_tier,
            "backbone_evidence_tier": model.backbone_evidence_tier,
            "level_steps": model.level_steps,
            "fallback_steps": model.fallback_steps,
            "fallback_reason": model.fallback_reason,
            "ecodistrict_substitute": (
                None
                if model.ecodistrict_substitute is None
                else {
                    "model_id": model.ecodistrict_substitute.model_id,
                    "label": model.ecodistrict_substitute.label,
                }
            ),
            "status": model.status,
            "b1": _json_number(model.b1),
            "b2": _json_number(model.b2),
            "b3": _json_number(model.b3),
            "b4": _json_number(model.b4),
            "n_obs": _json_number(model.n_obs),
            "n_units": _json_number(model.n_units),
        },
        "target": {
            "target_cmai_age_years": _json_number(target.age),
            "target_source": target.source,
            "target_detail": target.detail,
            "target_pool_size": int(target.pool_size),
            "rejected": [
                {
                    "source": name,
                    "age": _json_number(age),
                    "reason": reason,
                }
                for name, age, reason in target.rejected
            ],
        },
        "front": {
            "p": _json_number(metrics.get("p")),
            "s": _json_number(metrics.get("s")),
            "J": _json_number(metrics.get("J")),
            "J_base": curve.j_base,
            "q": _json_number(metrics.get("q")),
            "construction": metrics.get("construction", CONSTRUCTION),
        },
        "metrics": {key: _json_number(metrics.get(key)) for key in METRIC_KEYS},
        "checks": {
            "raw_backend_exact": bool(metrics.get("raw_backend_exact", False)),
            "c2_gap_at_J": _json_number(metrics.get("c2_gap_at_J")),
            "inflections": _json_number(metrics.get("inflections")),
            "cmai_age_allowed": bool(metrics.get("cmai_age_allowed", False)),
            "all_pass": bool(metrics.get("all_pass", False)),
        },
        "status": curve.status,
        "reasons": list(curve.reasons),
        "nearest_achievable_cmai_age": curve.nearest_achievable_age,
        "target_gap_years": _json_number(curve.target_gap_years),
        "reachable_age_min": (
            min(curve.reachable_ages) if curve.reachable_ages else None
        ),
        "reachable_age_max": (
            max(curve.reachable_ages) if curve.reachable_ages else None
        ),
    }


def _metadata_row(record: CurveRecord) -> dict[str, Any]:
    cell = record.cell
    curve = record.curve
    metrics = curve.metrics
    model = curve.model
    target = curve.target
    return {
        "cell_key": cell.cell_key,
        "curve_key": cell.curve_key,
        "unit_id": cell.unit_id,
        "province": cell.province,
        "ecodistrict_id": cell.ecodistrict_id,
        "ecodistrict": cell.ecodistrict,
        "ecoregion": cell.ecoregion,
        "ecoprovince": cell.ecoprovince,
        "ecozone": cell.ecozone,
        "scanfi_class": cell.scanfi_class,
        "target_species": cell.target_species,
        "species_kind": cell.species_kind,
        "species_group": cell.species_group,
        "area_ha": cell.area_ha,
        "crown_closure_area_ha": cell.crown_closure_area_ha,
        "forest_area_ha": cell.forest_area_ha,
        "area_fraction_of_forest": cell.area_fraction_of_forest,
        "basis": cell.basis,
        "allocation_fraction": cell.allocation_fraction,
        "confidence": cell.confidence,
        "model_id": model.model_id or "",
        "selected_level": model.selected_level or "",
        "strata_id": model.strata_id or "",
        "source_species": model.source_species or "",
        "source_kind": model.source_kind or "",
        "evidence_tier": model.evidence_tier,
        "backbone_evidence_tier": model.backbone_evidence_tier,
        "level_steps": model.level_steps,
        "fallback_steps": model.fallback_steps,
        "model_fallback_reason": model.fallback_reason or "",
        "ecodistrict_substitute_model_id": (
            model.ecodistrict_substitute.model_id
            if model.ecodistrict_substitute is not None
            else ""
        ),
        "ecodistrict_substitute_label": (
            model.ecodistrict_substitute.label
            if model.ecodistrict_substitute is not None
            else ""
        ),
        "model_status": model.status,
        "b1": model.b1,
        "b2": model.b2,
        "b3": model.b3,
        "b4": model.b4,
        "n_obs": model.n_obs,
        "n_units": model.n_units,
        "target_cmai_age_years": target.age,
        "target_source": target.source,
        "target_detail": target.detail,
        "target_pool_size": target.pool_size,
        "target_rejected": ";".join(
            f"{name}:{reason}" for name, _age, reason in target.rejected
        ),
        "cmai_age_raw": metrics.get("cmai_age_raw"),
        "cmai_age_chosen": metrics.get("cmai_age_chosen"),
        "cmai_age_error_years": metrics.get("cmai_age_error_years"),
        "abs_cmai_age_error_years": metrics.get("abs_cmai_age_error_years"),
        "cmai_value_raw": metrics.get("cmai_value_raw"),
        "cmai_value_chosen": metrics.get("cmai_value_chosen"),
        "cmai_ratio": metrics.get("cmai_ratio"),
        "p": metrics.get("p"),
        "s": metrics.get("s"),
        "J": metrics.get("J"),
        "J_base": curve.j_base,
        "q": metrics.get("q"),
        "construction": metrics.get("construction", ""),
        "status": curve.status,
        "reasons": ";".join(curve.reasons),
        "raw_backend_exact": metrics.get("raw_backend_exact"),
        "c2_gap_at_J": metrics.get("c2_gap_at_J"),
        "inflections": metrics.get("inflections"),
        "cmai_age_allowed": metrics.get("cmai_age_allowed"),
        "checks_all_pass": metrics.get("all_pass"),
        "mature_delta": metrics.get("mature_delta"),
        "late_delta": metrics.get("late_delta"),
        "g_at_1": metrics.get("g_at_1"),
        "g_at_J_minus_1": metrics.get("g_at_J_minus_1"),
        "max_front_second_difference": metrics.get("max_front_second_difference"),
        "nearest_achievable_cmai_age": curve.nearest_achievable_age,
        "target_gap_years": curve.target_gap_years,
        "reachable_age_min": min(curve.reachable_ages) if curve.reachable_ages else None,
        "reachable_age_max": max(curve.reachable_ages) if curve.reachable_ages else None,
    }


def _counts(records: list[CurveRecord]) -> dict[str, int]:
    status_counts = Counter(record.curve.status for record in records)
    return {
        "attempted": len(records),
        "built": int(status_counts.get("built", 0)),
        "unreachable": int(status_counts.get("cmai_target_unreachable", 0)),
        "failed": int(status_counts.get("failed", 0)),
    }


def _group_counts(
    records: list[CurveRecord], key: Any
) -> dict[str, dict[str, int]]:
    buckets: dict[str, list[CurveRecord]] = defaultdict(list)
    for record in records:
        buckets[str(key(record))].append(record)
    return {name: _counts(bucket) for name, bucket in sorted(buckets.items())}


def _area_by(records: list[CurveRecord], key: Any) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for record in records:
        totals[str(key(record))] += float(record.cell.area_ha)
    return {name: float(value) for name, value in sorted(totals.items())}


def _error_values(records: list[CurveRecord], statuses: set[str]) -> np.ndarray:
    values = [
        float(record.curve.metrics["cmai_age_error_years"])
        for record in records
        if record.curve.status in statuses
        and record.curve.metrics.get("cmai_age_error_years") is not None
    ]
    return np.asarray(values, dtype=float)


def distribution(values: np.ndarray) -> dict[str, Any]:
    """Summarise a signed target-error sample without collapsing its shape."""
    if values.size == 0:
        return {
            "n": 0,
            "min": None,
            "p10": None,
            "median": None,
            "p90": None,
            "max": None,
            "exact": 0,
            "within_1": 0,
            "within_5": 0,
            "within_10": 0,
            "within_20": 0,
        }
    absolute = np.abs(values)
    return {
        "n": int(values.size),
        "min": float(values.min()),
        "p10": float(np.quantile(values, 0.10)),
        "median": float(np.median(values)),
        "p90": float(np.quantile(values, 0.90)),
        "max": float(values.max()),
        "exact": int(np.count_nonzero(absolute <= 1e-9)),
        "within_1": int(np.count_nonzero(absolute <= 1.0)),
        "within_5": int(np.count_nonzero(absolute <= 5.0)),
        "within_10": int(np.count_nonzero(absolute <= 10.0)),
        "within_20": int(np.count_nonzero(absolute <= 20.0)),
    }


def _age_distribution(ages: Any) -> dict[str, int]:
    counts = Counter(float(age) for age in ages)
    return {f"{age:g}": int(count) for age, count in sorted(counts.items())}


def _level_kind_table(records: list[CurveRecord]) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, str, str], list[CurveRecord]] = defaultdict(list)
    for record in records:
        model = record.curve.model
        buckets[
            (
                model.selected_level or "unresolved",
                model.source_kind or "none",
                model.source_species or "none",
            )
        ].append(record)
    rows = [
        {
            "selected_level": level,
            "source_kind": kind,
            "source_species": species,
            "keys": len(bucket),
            "area_ha": float(sum(record.cell.area_ha for record in bucket)),
        }
        for (level, kind, species), bucket in sorted(buckets.items())
    ]
    return rows


def _worst_gaps(records: list[CurveRecord], limit: int = 20) -> list[dict[str, Any]]:
    retained = [
        record
        for record in records
        if record.curve.metrics.get("cmai_age_error_years") is not None
    ]
    ordered = sorted(
        retained,
        key=lambda record: (
            -abs(float(record.curve.metrics["cmai_age_error_years"])),
            record.cell.cell_key,
        ),
    )
    return [
        {
            "cell_key": record.cell.cell_key,
            "province": record.cell.province,
            "target_species": record.cell.target_species,
            "species_group": record.cell.species_group,
            "status": record.curve.status,
            "target_cmai_age_years": float(record.curve.target.age),
            "chosen_cmai_age_years": int(record.curve.metrics["cmai_age_chosen"]),
            "error_years": float(record.curve.metrics["cmai_age_error_years"]),
            "abs_error_years": float(record.curve.metrics["abs_cmai_age_error_years"]),
        }
        for record in ordered[:limit]
    ]


def _check_summary(records: list[CurveRecord]) -> dict[str, Any]:
    retained = [record for record in records if record.curve.chosen is not None]
    failures = [
        {
            "cell_key": record.cell.cell_key,
            "status": record.curve.status,
            "reasons": list(record.curve.reasons),
            "inflections": _json_number(record.curve.metrics.get("inflections")),
            "c2_gap_at_J": _json_number(record.curve.metrics.get("c2_gap_at_J")),
        }
        for record in retained
        if not record.curve.metrics.get("all_pass", False)
    ]
    return {
        "retained_curves": len(retained),
        "retained_all_pass": int(
            sum(bool(record.curve.metrics.get("all_pass", False)) for record in retained)
        ),
        "raw_backend_exact": int(
            sum(
                bool(record.curve.metrics.get("raw_backend_exact", False))
                for record in retained
            )
        ),
        "c2_pass": int(
            sum(
                float(record.curve.metrics.get("c2_gap_at_J", 1.0)) <= C2_TOL
                for record in retained
            )
        ),
        "inflection_pass": int(
            sum(
                int(record.curve.metrics.get("inflections", -1)) in (2, 3)
                for record in retained
            )
        ),
        "age_allowed": int(
            sum(
                bool(record.curve.metrics.get("cmai_age_allowed", False))
                for record in retained
            )
        ),
        "hard_check_failures": failures,
    }


def _verification_failures(
    unresolved: list[str], checks: dict[str, Any]
) -> list[dict[str, Any]]:
    """List every gate that must stop a clean build, with examples."""
    failures: list[dict[str, Any]] = []
    if unresolved:
        failures.append(
            {
                "check": "every_needed_key_has_a_model",
                "keys": len(unresolved),
                "examples": unresolved[:10],
            }
        )
    hard_failures = checks["hard_check_failures"]
    if hard_failures:
        failures.append(
            {
                "check": "all_retained_curves_pass_hard_checks",
                "keys": len(hard_failures),
                "examples": [row["cell_key"] for row in hard_failures[:10]],
            }
        )
    return failures


def _input_records(config: BuildConfig) -> dict[str, dict[str, Any]]:
    """Record path, size, and SHA-256 for every input the build consumed."""
    inputs = {
        "area_frame": config.area_frame_path,
        "ecoprovince_frame": config.ecoprovince_frame_path,
        "ecostrat": config.ecostrat_path,
        "models": config.models_path,
        "tile_metadata": config.tile_metadata_path,
    }
    return {
        name: {
            "path": str(path),
            "bytes": int(Path(path).stat().st_size),
            "sha256": sha256_file(path),
        }
        for name, path in inputs.items()
    }


def _build_summary(
    *,
    config: BuildConfig,
    records: list[CurveRecord],
    frame_diagnostics: dict[str, Any],
    residual: dict[str, Any],
    prior: Any,
    model_index: dict[tuple[str, str, str], dict[str, Any]],
    runtime_s: float,
) -> dict[str, Any]:
    counts = _counts(records)
    retained_statuses = {"built", "cmai_target_unreachable"}
    target_sources = Counter(record.curve.target.source for record in records)
    unresolved = [
        record.cell.cell_key
        for record in records
        if not record.curve.model.is_resolved
    ]
    fallbacks = [
        {
            "cell_key": record.cell.cell_key,
            "selected_level": record.curve.model.selected_level,
            "source_species": record.curve.model.source_species,
            "source_kind": record.curve.model.source_kind,
            "evidence_tier": record.curve.model.evidence_tier,
            "fallback_steps": record.curve.model.fallback_steps,
            "reason": record.curve.model.fallback_reason,
        }
        for record in records
        if record.curve.model.is_fallback
    ]
    target_fallbacks = [
        {
            "cell_key": record.cell.cell_key,
            "target_source": record.curve.target.source,
            "target_cmai_age_years": float(record.curve.target.age),
            "rejected": [
                {"source": name, "age": _json_number(age), "reason": reason}
                for name, age, reason in record.curve.target.rejected
            ],
        }
        for record in records
        if record.curve.target.is_fallback
    ]
    unreachable = [
        {
            "cell_key": record.cell.cell_key,
            "province": record.cell.province,
            "target_species": record.cell.target_species,
            "target_cmai_age_years": float(record.curve.target.age),
            "nearest_achievable_cmai_age": record.curve.nearest_achievable_age,
            "target_gap_years": _json_number(record.curve.target_gap_years),
            "reachable_age_min": (
                min(record.curve.reachable_ages) if record.curve.reachable_ages else None
            ),
            "reachable_age_max": (
                max(record.curve.reachable_ages) if record.curve.reachable_ages else None
            ),
        }
        for record in records
        if record.curve.status == "cmai_target_unreachable"
    ]
    failed = [
        {
            "cell_key": record.cell.cell_key,
            "province": record.cell.province,
            "target_species": record.cell.target_species,
            "reasons": list(record.curve.reasons),
        }
        for record in records
        if record.curve.status == "failed"
    ]
    checks = _check_summary(records)
    verification_failures = _verification_failures(unresolved, checks)
    return {
        "artifact": ARTIFACT,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(),
        "runtime_s": float(runtime_s),
        "jobs": int(config.jobs),
        "scope": (
            "Composition and curve-shape evidence only. This layer is not an "
            "absolute control and does not replace the tile production layer."
        ),
        "inputs": _input_records(config),
        "keys": {
            **frame_diagnostics,
            "records_written": len(records),
        },
        "ecoprovince_frame_check": residual,
        "models": {
            "search_levels": list(ECOLOGICAL_LEVELS),
            "by_selected_level": _group_counts(
                records, lambda record: record.curve.model.selected_level or "unresolved"
            ),
            "by_evidence_tier": _group_counts(
                records, lambda record: record.curve.model.evidence_tier
            ),
            "by_level_and_source": _level_kind_table(records),
            "area_ha_by_selected_level": _area_by(
                records, lambda record: record.curve.model.selected_level or "unresolved"
            ),
            "area_ha_by_evidence_tier": _area_by(
                records, lambda record: record.curve.model.evidence_tier
            ),
            "fallback_keys": len(fallbacks),
            "fallback_area_ha": float(
                sum(
                    record.cell.area_ha
                    for record in records
                    if record.curve.model.is_fallback
                )
            ),
            "level_fallback_keys": sum(
                1 for record in records if record.curve.model.is_level_fallback
            ),
            "level_fallback_area_ha": float(
                sum(
                    record.cell.area_ha
                    for record in records
                    if record.curve.model.is_level_fallback
                )
            ),
            "label_substitution_keys": sum(
                1 for record in records if record.curve.model.is_label_substitution
            ),
            "label_substitution_area_ha": float(
                sum(
                    record.cell.area_ha
                    for record in records
                    if record.curve.model.is_label_substitution
                )
            ),
            "coarser_own_label_preferred_keys": sum(
                1
                for record in records
                if record.curve.model.prefers_coarser_own_label
            ),
            "coarser_own_label_preferred_area_ha": float(
                sum(
                    record.cell.area_ha
                    for record in records
                    if record.curve.model.prefers_coarser_own_label
                )
            ),
            "reversal_predicate": REVERSAL_PREDICATE,
            "ecodistrict_substitute_keys": sum(
                1
                for record in records
                if record.curve.model.ecodistrict_substitute is not None
            ),
            "ecodistrict_substitute_area_ha": float(
                sum(
                    record.cell.area_ha
                    for record in records
                    if record.curve.model.ecodistrict_substitute is not None
                )
            ),
            "unresolved_keys": unresolved,
            "tile_models_in_catalogue_never_used": sum(
                1
                for (level, _strata, _species) in model_index
                if level not in ECOLOGICAL_LEVELS
            ),
        },
        "counts": counts,
        "status_counts": {
            status: sum(1 for record in records if record.curve.status == status)
            for status in STATUSES
        },
        "by_province": _group_counts(records, lambda record: record.cell.province),
        "by_species_group": _group_counts(
            records, lambda record: record.cell.species_group
        ),
        "by_target_species": _group_counts(
            records, lambda record: record.cell.target_species
        ),
        "target_sources": dict(sorted(target_sources.items())),
        "target_source_pool": {
            "tile_front_end_cells": int(prior.n_cells),
            "tile_target_sources": dict(prior.target_source_counts),
        },
        "target_fallbacks": target_fallbacks,
        "target_distribution_by_source": {
            source: _age_distribution(
                record.curve.target.age
                for record in records
                if record.curve.target.source == source
            )
            for source in sorted(target_sources)
        },
        "target_error": {
            "all_retained": distribution(_error_values(records, retained_statuses)),
            "built": distribution(_error_values(records, {"built"})),
            "unreachable": distribution(
                _error_values(records, {"cmai_target_unreachable"})
            ),
        },
        "worst_gaps": _worst_gaps(records),
        "unreachable": unreachable,
        "failed": failed,
        "fallbacks": fallbacks,
        "checks": checks,
        "verification": {
            "every_needed_key_has_a_model": not unresolved,
            "every_needed_key_has_a_target": all(
                np.isfinite(record.curve.target.age) for record in records
            ),
            "primary_target_source": PRIMARY_TARGET_SOURCE,
            "status_sum_matches_records": (
                counts["built"] + counts["unreachable"] + counts["failed"]
                == counts["attempted"]
            ),
            "all_retained_curves_pass_hard_checks": (
                checks["retained_all_pass"] == checks["retained_curves"]
            ),
            "passed": not verification_failures,
            "failures": verification_failures,
        },
        "method": {
            "front": "smoothstep two-parameter taper",
            "p_range": [P_MIN, P_MAX],
            "s_range": [0.0, 0.95],
            "candidate_J": (
                "J_base plus 10-year grid from first multiple of 10 >= J_base "
                "through 200"
            ),
            "hard_checks": (
                "raw backend exact at/after J; C2 at J; total inflections 2-3; "
                "chosen CMAI age not 2/20/24"
            ),
            "selection": (
                "minimise |chosen CMAI age - target|; tie-break fewer inflections, "
                "lower max annual |second difference|, lower mature delta"
            ),
            "model_ladder": (
                "published RSYC backbone ladder restricted to ecodistrict -> "
                "ecoregion -> ecoprovince -> ecozone; exact-species curves are "
                "exhausted across those levels before any model-group curve, and "
                "the generic curve is last; tile and tile_region models are never "
                "used"
            ),
            "target_hierarchy": (
                "tile front-end target median for species_group x ecozone, then "
                "tile cmai_age_transformed median for the same cell, then species "
                "group median, then national median"
            ),
        },
    }


def write_artifacts(
    *,
    config: BuildConfig,
    records: list[CurveRecord],
    frame_diagnostics: dict[str, Any],
    residual: dict[str, Any],
    prior: Any,
    model_index: dict[tuple[str, str, str], dict[str, Any]],
    runtime_s: float,
) -> dict[str, Any]:
    """Write curves.json, curve_metadata.csv, and summary.json."""
    config.output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "artifact": ARTIFACT,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(),
        "ages": [1, 200],
        "n_curves": len(records),
        "method": {
            "front": "smoothstep two-parameter taper",
            "p_range": [P_MIN, P_MAX],
            "s_range": [0.0, 0.95],
            "hard_checks": (
                "raw backend exact at/after J; C2 at J; total inflections 2-3; "
                "chosen CMAI age not 2/20/24"
            ),
        },
        "curves": {record.cell.cell_key: _curve_payload(record) for record in records},
    }
    (config.output_dir / "curves.json").write_text(
        json.dumps(payload, separators=(",", ":"), allow_nan=False)
    )

    metadata = pd.DataFrame([_metadata_row(record) for record in records])
    metadata = metadata.sort_values("cell_key").reset_index(drop=True)
    metadata.to_csv(
        config.output_dir / "curve_metadata.csv", index=False, float_format="%.6f"
    )

    summary = _build_summary(
        config=config,
        records=records,
        frame_diagnostics=frame_diagnostics,
        residual=residual,
        prior=prior,
        model_index=model_index,
        runtime_s=runtime_s,
    )
    (config.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=_json_number)
    )
    return summary
