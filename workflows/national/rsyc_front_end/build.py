"""Build the national-scale modified RSYC curve dataset."""

from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .front_end import (
    BAD_CMAI_AGES,
    C2_TOL,
    P_MAX,
    P_MIN,
    FrontEndError,
    curve_metrics,
    raw_volume,
    search_curve,
)
from .inputs import (
    AcceptedCurve,
    AcceptedMap,
    Cell,
    InputError,
    Target,
    compute_fallback_pools,
    load_bc_accepted,
    load_cells,
    load_qc_accepted,
    reject_reason,
    valid_target,
)

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LIBRARY = (
    ROOT
    / "data/derived/national/assortments/rsyc_tile_production"
    / "rsyc_tile_production_library.csv"
)
DEFAULT_METADATA = (
    ROOT / "data/derived/national/rsyc_transform_natural_v1/curve_metadata.csv"
)
DEFAULT_BC_MAP = ROOT / "tmp/bc_all/final/v2_bc_485.csv"
DEFAULT_BC_CURVES = ROOT / "tmp/bc_all/v3/v310_rotation/curves_pass.json"
DEFAULT_BC_CHECKS = ROOT / "tmp/bc_all/v3/v310_delivery/bc_v310_curves.json"
DEFAULT_BC_FINAL_LAYER = (
    ROOT / "tmp/bc_all/vri_full_join/assembly/final_bc_layer_rysc.json"
)
DEFAULT_QC_CROSSWALK = ROOT / "tmp/qc_yield/qc_layer_stratum/crosswalk.csv"
DEFAULT_QC_CURVES = ROOT / "tmp/qc_yield/qc_tail_closure/curves.json"
DEFAULT_QC_METRICS = ROOT / "tmp/qc_yield/qc_tail_closure/metrics.csv"
DEFAULT_OUTPUT_DIR = ROOT / "tmp/national_rsyc_front_end_v1"
DEFAULT_DURABLE_REPORT = ROOT / "notes/reports/national-rsyc-front-end-v1.md"

ARTIFACT = "national_rsyc_front_end_v1"
STATUSES = (
    "built",
    "reused_bc",
    "reused_qc",
    "cmai_target_unreachable",
    "failed",
)


@dataclass(frozen=True)
class BuildConfig:
    """All paths for one reproducible national build."""

    library_path: Path = DEFAULT_LIBRARY
    metadata_path: Path = DEFAULT_METADATA
    bc_map_path: Path = DEFAULT_BC_MAP
    bc_curves_path: Path = DEFAULT_BC_CURVES
    bc_checks_path: Path = DEFAULT_BC_CHECKS
    bc_final_layer_path: Path = DEFAULT_BC_FINAL_LAYER
    qc_crosswalk_path: Path = DEFAULT_QC_CROSSWALK
    qc_curves_path: Path = DEFAULT_QC_CURVES
    qc_metrics_path: Path = DEFAULT_QC_METRICS
    output_dir: Path = DEFAULT_OUTPUT_DIR
    durable_report_path: Path | None = DEFAULT_DURABLE_REPORT
    limit: int | None = None


@dataclass
class CurveRecord:
    """One national cell, its raw backend, retained front, and checks."""

    cell: Cell
    target: Target
    raw: np.ndarray
    chosen: np.ndarray | None
    status: str
    metrics: dict[str, Any]
    accepted: AcceptedCurve | None
    raw_precision: str
    reasons: tuple[str, ...]
    nearest_achievable_age: int | None
    target_gap_years: float | None
    reachable_ages: tuple[int, ...]
    j_base: int
    accepted_status: str | None


def _require_file(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")


def _reuse_curve(cell: Cell, accepted: AcceptedCurve) -> AcceptedCurve:
    if cell.mapping_key != (accepted.tile_id, accepted.species):
        raise InputError(f"{cell.cell_key}: accepted curve mapping key differs")
    return accepted


def _accepted_for(
    cell: Cell, bc: AcceptedMap, qc: AcceptedMap
) -> AcceptedCurve | None:
    if cell.province == "BC":
        return bc.by_key.get(cell.mapping_key)
    if cell.province == "QC":
        return qc.by_key.get(cell.mapping_key)
    return None


def _fallback_target(
    cell: Cell,
    prior_age: float,
    reason: str,
    global_median: float,
    group_medians: dict[str, float],
    group_eco_medians: dict[tuple[str, str], float],
) -> Target:
    candidates: list[tuple[str, float, str]] = []
    if cell.tile_ecozone:
        key = (cell.species_group, cell.tile_ecozone)
        if key in group_eco_medians:
            candidates.append(
                (
                    "fallback_species_group_ecozone_median",
                    group_eco_medians[key],
                    f"{cell.species_group} x {cell.tile_ecozone}",
                )
            )
    if cell.species_group in group_medians:
        candidates.append(
            (
                "fallback_species_group_median",
                group_medians[cell.species_group],
                cell.species_group,
            )
        )
    candidates.append(("fallback_global_median", global_median, "national"))
    for source, age, detail in candidates:
        if valid_target(age):
            return Target(
                age=float(age),
                source=source,
                detail=(
                    f"fallback {detail} median {float(age):g} y; "
                    f"rejected prior {float(prior_age):g} y ({reason})"
                ),
                prior_age=float(prior_age),
                fallback_reason=reason,
            )
    raise InputError(f"{cell.cell_key}: no valid fallback target")


def resolve_targets(
    cells: list[Cell],
    bc: AcceptedMap,
    qc: AcceptedMap,
    global_median: float,
    group_medians: dict[str, float],
    group_eco_medians: dict[tuple[str, str], float],
) -> dict[str, Target]:
    """Resolve every cell's target using the documented hierarchy."""
    targets: dict[str, Target] = {}
    for cell in cells:
        accepted = _accepted_for(cell, bc, qc)
        if accepted is not None:
            accepted_age = float(accepted.target_age)
            if valid_target(accepted_age):
                source = (
                    "accepted_bc_front_end"
                    if accepted.source == "bc"
                    else "accepted_qc_front_end"
                )
                detail = (
                    f"accepted {accepted.source.upper()} front-ended curve "
                    f"uid {accepted.uid}; chosen CMAI age {accepted_age:g} y"
                )
                targets[cell.cell_key] = Target(
                    age=accepted_age,
                    source=source,
                    detail=detail,
                    prior_age=cell.prior_cmai_age_transformed,
                    fallback_reason=None,
                )
                continue
            reason = reject_reason(accepted_age)
            targets[cell.cell_key] = _fallback_target(
                cell,
                cell.prior_cmai_age_transformed,
                f"accepted_{accepted.source}_target_{reason}",
                global_median,
                group_medians,
                group_eco_medians,
            )
            continue

        prior_age = cell.prior_cmai_age_transformed
        if valid_target(prior_age):
            targets[cell.cell_key] = Target(
                age=float(prior_age),
                source="national_natural_transform_prior",
                detail=(
                    "national natural transform prior "
                    f"cmai_age_transformed {float(prior_age):g} y"
                ),
                prior_age=float(prior_age),
                fallback_reason=None,
            )
            continue
        targets[cell.cell_key] = _fallback_target(
            cell,
            prior_age,
            reject_reason(prior_age),
            global_median,
            group_medians,
            group_eco_medians,
        )
    return targets


def _check_reasons(metrics: dict[str, Any]) -> tuple[str, ...]:
    reasons: list[str] = []
    if not metrics["raw_backend_exact"]:
        reasons.append("raw_backend")
    if float(metrics["c2_gap_at_J"]) > C2_TOL:
        reasons.append("c2_join")
    if int(metrics["inflections"]) not in (2, 3):
        reasons.append("total_infl")
    if int(metrics["cmai_age_chosen"]) in BAD_CMAI_AGES:
        reasons.append("cmai_age_excluded")
    return tuple(reasons)


def _reused_record(
    cell: Cell,
    target: Target,
    raw_national: np.ndarray,
    accepted: AcceptedCurve,
) -> CurveRecord:
    raw = np.asarray(accepted.raw, dtype=float)
    chosen = np.asarray(accepted.chosen, dtype=float)
    if not np.array_equal(np.round(raw_national, 1), raw):
        return CurveRecord(
            cell=cell,
            target=target,
            raw=raw_national,
            chosen=None,
            status="failed",
            metrics={},
            accepted=accepted,
            raw_precision="full",
            reasons=("accepted_raw_not_rounded_national_backend",),
            nearest_achievable_age=None,
            target_gap_years=None,
            reachable_ages=(),
            j_base=int(np.argmax(raw_national)) + 1,
            accepted_status=accepted.accepted_status,
        )
    metrics = curve_metrics(
        raw,
        chosen,
        target.age,
        p=accepted.p,
        s=accepted.s,
        J=accepted.J,
        q=accepted.q,
        construction=accepted.construction,
    )
    reasons = _check_reasons(metrics)
    status = "reused_bc" if accepted.source == "bc" else "reused_qc"
    return CurveRecord(
        cell=cell,
        target=target,
        raw=raw,
        chosen=chosen,
        status=status,
        metrics=metrics,
        accepted=accepted,
        raw_precision="accepted_1dp",
        reasons=reasons,
        nearest_achievable_age=None,
        target_gap_years=None,
        reachable_ages=(),
        j_base=int(np.argmax(raw)) + 1,
        accepted_status=accepted.accepted_status,
    )


def _built_record(
    cell: Cell,
    target: Target,
    raw: np.ndarray,
) -> CurveRecord:
    result = search_curve(raw, target.age)
    candidate = result.candidate
    metrics = curve_metrics(
        raw,
        candidate.curve,
        target.age,
        p=candidate.p,
        s=candidate.s,
        J=candidate.J,
        q=1.0,
        construction="national_two_param_taper",
    )
    reasons = _check_reasons(metrics)
    if result.status == "failed":
        return CurveRecord(
            cell=cell,
            target=target,
            raw=raw,
            chosen=None,
            status="failed",
            metrics=metrics,
            accepted=None,
            raw_precision="full",
            reasons=(*reasons, "no_hard_check_valid_candidate"),
            nearest_achievable_age=None,
            target_gap_years=None,
            reachable_ages=result.reachable_ages,
            j_base=result.J_base,
            accepted_status=None,
        )
    if result.status == "cmai_target_unreachable":
        reasons = (*reasons, "target_not_reached")
    return CurveRecord(
        cell=cell,
        target=target,
        raw=raw,
        chosen=candidate.curve,
        status=result.status,
        metrics=metrics,
        accepted=None,
        raw_precision="full",
        reasons=reasons,
        nearest_achievable_age=result.nearest_achievable_age,
        target_gap_years=result.target_gap_years,
        reachable_ages=result.reachable_ages,
        j_base=result.J_base,
        accepted_status=None,
    )


def build_records(
    cells: list[Cell],
    bc: AcceptedMap,
    qc: AcceptedMap,
) -> tuple[list[CurveRecord], dict[str, Target]]:
    """Build or reuse a front for every cell, with no silent drops."""
    global_median, group_medians, group_eco_medians = compute_fallback_pools(cells)
    targets = resolve_targets(
        cells, bc, qc, global_median, group_medians, group_eco_medians
    )
    records: list[CurveRecord] = []
    for index, cell in enumerate(cells, start=1):
        raw = raw_volume(cell.b1, cell.b2, cell.b3, cell.b4, model_id=cell.model_id)
        target = targets[cell.cell_key]
        accepted = _accepted_for(cell, bc, qc)
        if accepted is not None:
            record = _reused_record(cell, target, raw, _reuse_curve(cell, accepted))
        else:
            record = _built_record(cell, target, raw)
        records.append(record)
        if index % 250 == 0:
            print(f"  {index}/{len(cells)} cells", flush=True)
    return records, targets


def _json_number(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _curve_payload(record: CurveRecord) -> dict[str, Any]:
    metrics = record.metrics
    checks = {
        "raw_backend_exact": bool(metrics.get("raw_backend_exact", False)),
        "c2_gap_at_J": _json_number(metrics.get("c2_gap_at_J")),
        "inflections": _json_number(metrics.get("inflections")),
        "cmai_age_allowed": bool(metrics.get("cmai_age_allowed", False)),
        "all_pass": bool(metrics.get("all_pass", False)),
    }
    front = {
        "p": _json_number(metrics.get("p")),
        "s": _json_number(metrics.get("s")),
        "J": _json_number(metrics.get("J")),
        "J_base": int(record.j_base),
        "q": _json_number(metrics.get("q")),
        "construction": metrics.get("construction", ""),
    }
    return {
        "cell_key": record.cell.cell_key,
        "model_id": record.cell.model_id,
        "tile_id": record.cell.tile_id,
        "province": record.cell.province,
        "species": record.cell.species,
        "species_kind": record.cell.species_kind,
        "species_group": record.cell.species_group,
        "model_group": record.cell.model_group,
        "evidence_tier": record.cell.evidence_tier,
        "tile_ecozone": record.cell.tile_ecozone,
        "tile_ecoprovince": record.cell.tile_ecoprovince,
        "raw_volume": [float(value) for value in record.raw],
        "chosen_volume": (
            [float(value) for value in record.chosen]
            if record.chosen is not None
            else None
        ),
        "target": {
            "target_cmai_age_years": _json_number(record.target.age),
            "target_source": record.target.source,
            "target_detail": record.target.detail,
            "prior_cmai_age_years": _json_number(record.target.prior_age),
            "fallback_reason": record.target.fallback_reason,
        },
        "front": front,
        "metrics": {
            key: _json_number(value)
            for key, value in metrics.items()
            if key
            in {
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
            }
        },
        "checks": checks,
        "status": record.status,
        "reasons": list(record.reasons),
        "accepted_source": record.accepted.source if record.accepted else None,
        "accepted_uid": record.accepted.uid if record.accepted else None,
        "accepted_status": record.accepted_status,
        "raw_precision": record.raw_precision,
        "nearest_achievable_cmai_age": record.nearest_achievable_age,
        "target_gap_years": _json_number(record.target_gap_years),
        "reachable_age_min": (
            min(record.reachable_ages) if record.reachable_ages else None
        ),
        "reachable_age_max": (
            max(record.reachable_ages) if record.reachable_ages else None
        ),
    }


def _metadata_row(record: CurveRecord) -> dict[str, Any]:
    metrics = record.metrics
    return {
        "cell_key": record.cell.cell_key,
        "model_id": record.cell.model_id,
        "tile_id": record.cell.tile_id,
        "province": record.cell.province,
        "species": record.cell.species,
        "species_kind": record.cell.species_kind,
        "species_group": record.cell.species_group,
        "model_group": record.cell.model_group,
        "evidence_tier": record.cell.evidence_tier,
        "tile_ecozone": record.cell.tile_ecozone,
        "tile_ecoprovince": record.cell.tile_ecoprovince,
        "prior_cmai_age_transformed": record.cell.prior_cmai_age_transformed,
        "prior_cmai_age_raw": record.cell.prior_cmai_age_raw,
        "prior_cmai_value": record.cell.prior_cmai_value,
        "target_cmai_age_years": record.target.age,
        "target_source": record.target.source,
        "target_detail": record.target.detail,
        "target_prior_age": record.target.prior_age,
        "fallback_reason": record.target.fallback_reason or "",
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
        "J_base": record.j_base,
        "q": metrics.get("q"),
        "construction": metrics.get("construction", ""),
        "status": record.status,
        "raw_precision": record.raw_precision,
        "raw_backend_exact": metrics.get("raw_backend_exact"),
        "c2_gap_at_J": metrics.get("c2_gap_at_J"),
        "inflections": metrics.get("inflections"),
        "cmai_age_allowed": metrics.get("cmai_age_allowed"),
        "checks_all_pass": metrics.get("all_pass"),
        "mature_delta": metrics.get("mature_delta"),
        "late_delta": metrics.get("late_delta"),
        "g_at_1": metrics.get("g_at_1"),
        "g_at_J_minus_1": metrics.get("g_at_J_minus_1"),
        "max_front_second_difference": metrics.get(
            "max_front_second_difference"
        ),
        "accepted_source": record.accepted.source if record.accepted else "",
        "accepted_uid": record.accepted.uid if record.accepted else "",
        "accepted_status": record.accepted_status or "",
        "nearest_achievable_cmai_age": record.nearest_achievable_age,
        "target_gap_years": record.target_gap_years,
        "reachable_age_min": (
            min(record.reachable_ages) if record.reachable_ages else None
        ),
        "reachable_age_max": (
            max(record.reachable_ages) if record.reachable_ages else None
        ),
        "reasons": ";".join(record.reasons),
    }


def _counts(records: list[CurveRecord]) -> dict[str, int]:
    status_counts = Counter(record.status for record in records)
    return {
        "attempted": len(records),
        "built": int(status_counts.get("built", 0)),
        "reused_bc": int(status_counts.get("reused_bc", 0)),
        "reused_qc": int(status_counts.get("reused_qc", 0)),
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


def _error_values(records: list[CurveRecord], statuses: set[str]) -> np.ndarray:
    values = [
        float(record.metrics["cmai_age_error_years"])
        for record in records
        if record.status in statuses
        and record.metrics
        and record.metrics.get("cmai_age_error_years") is not None
    ]
    return np.asarray(values, dtype=float)


def _distribution(values: np.ndarray) -> dict[str, Any]:
    if values.size == 0:
        return {
            "n": 0,
            "min": None,
            "p10": None,
            "median": None,
            "p90": None,
            "max": None,
            "exact": 0,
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
        "within_5": int(np.count_nonzero(absolute <= 5.0)),
        "within_10": int(np.count_nonzero(absolute <= 10.0)),
        "within_20": int(np.count_nonzero(absolute <= 20.0)),
    }


def _worst_gaps(records: list[CurveRecord], limit: int = 20) -> list[dict[str, Any]]:
    retained = [
        record
        for record in records
        if record.metrics
        and record.metrics.get("cmai_age_error_years") is not None
    ]
    ordered = sorted(
        retained,
        key=lambda record: (-abs(float(record.metrics["cmai_age_error_years"])), record.cell.cell_key),
    )
    rows: list[dict[str, Any]] = []
    for record in ordered[:limit]:
        rows.append(
            {
                "cell_key": record.cell.cell_key,
                "province": record.cell.province,
                "species_group": record.cell.species_group,
                "status": record.status,
                "target_cmai_age_years": float(record.target.age),
                "chosen_cmai_age_years": int(
                    record.metrics["cmai_age_chosen"]
                ),
                "error_years": float(
                    record.metrics["cmai_age_error_years"]
                ),
                "abs_error_years": float(
                    record.metrics["abs_cmai_age_error_years"]
                ),
            }
        )
    return rows


def _unmatched_cells(
    cells: list[Cell], accepted: AcceptedMap, province: str
) -> list[dict[str, str]]:
    return [
        {
            "cell_key": cell.cell_key,
            "tile_id": cell.tile_id,
            "species": cell.species,
        }
        for cell in cells
        if cell.province == province and cell.mapping_key not in accepted.by_key
    ]


def _mapping_summary(
    cells: list[Cell], accepted: AcceptedMap, province: str
) -> dict[str, Any]:
    mapped = sum(
        1
        for cell in cells
        if cell.province == province and cell.mapping_key in accepted.by_key
    )
    return {
        "province": province,
        "accepted_curves": accepted.total,
        "mapped_cells": int(mapped),
        "unmatched_cells": _unmatched_cells(cells, accepted, province),
        "duplicate_keys": list(accepted.duplicate_keys),
        "missing_uid_in_curves": list(accepted.missing_uid_in_curves),
        "also_in_final_layer": accepted.also_in_final_layer,
        "not_in_final_layer": accepted.not_in_final_layer,
        "final_layer_mismatches": list(accepted.final_layer_mismatches),
        "mapping_rule": (
            "exact tile_id + species"
            if province in {"BC", "QC"}
            else ""
        ),
    }


def _check_summary(records: list[CurveRecord]) -> dict[str, Any]:
    built = [record for record in records if record.status == "built"]
    reused = [
        record
        for record in records
        if record.status in {"reused_bc", "reused_qc"}
    ]
    built_failures = [
        {
            "cell_key": record.cell.cell_key,
            "reasons": list(record.reasons),
        }
        for record in built
        if not record.metrics.get("all_pass", False)
    ]
    inherited = [
        {
            "cell_key": record.cell.cell_key,
            "accepted_source": record.accepted.source if record.accepted else "",
            "accepted_uid": record.accepted.uid if record.accepted else "",
            "status": record.status,
            "reasons": list(record.reasons),
            "inflections": record.metrics.get("inflections"),
            "c2_gap_at_J": record.metrics.get("c2_gap_at_J"),
        }
        for record in reused
        if not record.metrics.get("all_pass", False)
    ]
    return {
        "built_curves": len(built),
        "built_all_pass": int(
            sum(bool(record.metrics.get("all_pass", False)) for record in built)
        ),
        "built_raw_backend_exact": int(
            sum(
                bool(record.metrics.get("raw_backend_exact", False))
                for record in built
            )
        ),
        "built_c2_pass": int(
            sum(
                float(record.metrics.get("c2_gap_at_J", 1.0)) <= C2_TOL
                for record in built
            )
        ),
        "built_inflection_pass": int(
            sum(
                int(record.metrics.get("inflections", -1)) in (2, 3)
                for record in built
            )
        ),
        "built_age_allowed": int(
            sum(
                bool(record.metrics.get("cmai_age_allowed", False))
                for record in built
            )
        ),
        "built_failures": built_failures,
        "reused_curves": len(reused),
        "reused_all_pass": int(
            sum(bool(record.metrics.get("all_pass", False)) for record in reused)
        ),
        "reused_inherited_nonconforming": inherited,
    }


def _age_distribution(ages: Any) -> dict[str, int]:
    """Count targets by exact age, preserving fractional ages."""
    counts = Counter(float(age) for age in ages)
    return {
        f"{age:g}": int(count)
        for age, count in sorted(counts.items())
    }


def _build_summary(
    cells: list[Cell],
    records: list[CurveRecord],
    bc: AcceptedMap,
    qc: AcceptedMap,
    runtime_s: float,
) -> dict[str, Any]:
    counts = _counts(records)
    retained_statuses = {"built", "reused_bc", "reused_qc", "cmai_target_unreachable"}
    status_sets = {
        "all_retained": retained_statuses,
        "built": {"built"},
        "reused": {"reused_bc", "reused_qc"},
        "reused_bc": {"reused_bc"},
        "reused_qc": {"reused_qc"},
        "unreachable": {"cmai_target_unreachable"},
    }
    errors = {
        name: _distribution(_error_values(records, statuses))
        for name, statuses in status_sets.items()
    }
    fallbacks = [
        {
            "cell_key": record.cell.cell_key,
            "target_source": record.target.source,
            "target_cmai_age_years": record.target.age,
            "rejected_prior_age": record.target.prior_age,
            "reason": record.target.fallback_reason,
        }
        for record in records
        if record.target.fallback_reason is not None
    ]
    unreachable = [
        {
            "cell_key": record.cell.cell_key,
            "province": record.cell.province,
            "species_group": record.cell.species_group,
            "target_cmai_age_years": float(record.target.age),
            "nearest_achievable_cmai_age": record.nearest_achievable_age,
            "target_gap_years": record.target_gap_years,
            "reachable_age_min": (
                min(record.reachable_ages) if record.reachable_ages else None
            ),
            "reachable_age_max": (
                max(record.reachable_ages) if record.reachable_ages else None
            ),
        }
        for record in records
        if record.status == "cmai_target_unreachable"
    ]
    failed = [
        {
            "cell_key": record.cell.cell_key,
            "province": record.cell.province,
            "species_group": record.cell.species_group,
            "reasons": list(record.reasons),
        }
        for record in records
        if record.status == "failed"
    ]
    target_sources = Counter(record.target.source for record in records)
    return {
        "artifact": ARTIFACT,
        "schema_version": "national-rsyc-front-end/1",
        "generated_utc": datetime.now(UTC).isoformat(),
        "counts": counts,
        "status_counts": {
            status: int(sum(record.status == status for record in records))
            for status in STATUSES
        },
        "by_province": _group_counts(records, lambda record: record.cell.province),
        "by_species_group": _group_counts(
            records, lambda record: record.cell.species_group
        ),
        "by_province_species_group": _group_counts(
            records,
            lambda record: (
                f"{record.cell.province}|{record.cell.species_group}"
            ),
        ),
        "target_sources": dict(sorted(target_sources.items())),
        "target_distribution": _age_distribution(
            record.target.age for record in records
        ),
        "target_distribution_by_source": {
            source: _age_distribution(
                record.target.age
                for record in records
                if record.target.source == source
            )
            for source in sorted(target_sources)
        },
        "target_distribution_by_status": {
            status: _age_distribution(
                record.target.age
                for record in records
                if record.status == status
            )
            for status in STATUSES
        },
        "target_error": errors,
        "worst_gaps": _worst_gaps(records),
        "unreachable": unreachable,
        "failed": failed,
        "fallbacks": fallbacks,
        "mapping": {
            "bc": _mapping_summary(cells, bc, "BC"),
            "qc": _mapping_summary(cells, qc, "QC"),
        },
        "checks": _check_summary(records),
        "method": {
            "front": "smoothstep two-parameter taper",
            "p_range": [P_MIN, P_MAX],
            "s_range": [0.0, 0.95],
            "candidate_J": "J_base plus 10-year grid from first multiple of 10 >= J_base through 200",
            "hard_checks": (
                "raw backend exact at/after J; C2 at J; total inflections 2-3; "
                "chosen CMAI age not 2/20/24"
            ),
            "selection": (
                "minimise |chosen CMAI age - target|; tie-break fewer inflections, "
                "lower max annual |second difference|, lower mature delta"
            ),
        },
        "runtime_s": float(runtime_s),
    }


def _fmt(value: Any, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{digits}f}"


def _province_table(summary: dict[str, Any]) -> str:
    lines = [
        "| Province | Attempted | Reused BC | Reused QC | Built | Unreachable | Failed |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for province, counts in summary["by_province"].items():
        lines.append(
            f"| {province} | {counts['attempted']} | {counts['reused_bc']} | "
            f"{counts['reused_qc']} | {counts['built']} | "
            f"{counts['unreachable']} | {counts['failed']} |"
        )
    total = summary["counts"]
    lines.append(
        f"| **Total** | **{total['attempted']}** | **{total['reused_bc']}** | "
        f"**{total['reused_qc']}** | **{total['built']}** | "
        f"**{total['unreachable']}** | **{total['failed']}** |"
    )
    return "\n".join(lines)


def _group_table(summary: dict[str, Any]) -> str:
    lines = [
        "| Species group | Attempted | Reused BC | Reused QC | Built | Unreachable | Failed |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for group, counts in summary["by_species_group"].items():
        lines.append(
            f"| {group} | {counts['attempted']} | {counts['reused_bc']} | "
            f"{counts['reused_qc']} | {counts['built']} | "
            f"{counts['unreachable']} | {counts['failed']} |"
        )
    return "\n".join(lines)


def _target_table(summary: dict[str, Any]) -> str:
    by_source = summary["target_distribution_by_source"]
    sources = list(by_source)
    ages = sorted(
        {
            float(age)
            for distribution in by_source.values()
            for age in distribution
        }
    )
    header = (
        "| Target CMAI age (y) | "
        + " | ".join(f"`{source}`" for source in sources)
        + " | Total |"
    )
    lines = [
        header,
        "|---:|" + "---:|" * len(sources) + "---:|",
    ]
    for age in ages:
        key = f"{age:g}"
        counts = [int(by_source[source].get(key, 0)) for source in sources]
        lines.append(
            f"| {key} | "
            + " | ".join(str(count) for count in counts)
            + f" | {sum(counts)} |"
        )
    return "\n".join(lines)


def _target_source_summary(summary: dict[str, Any]) -> str:
    lines = [
        "| Target source | n | min (y) | p10 (y) | median (y) | p90 (y) | max (y) | Distinct ages |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for source, distribution in summary["target_distribution_by_source"].items():
        values = np.asarray(
            [float(age) for age, count in distribution.items() for _ in range(count)],
            dtype=float,
        )
        lines.append(
            f"| `{source}` | {values.size} | {values.min():g} | "
            f"{np.quantile(values, 0.10):g} | {np.median(values):g} | "
            f"{np.quantile(values, 0.90):g} | {values.max():g} | "
            f"{len(distribution)} |"
        )
    return "\n".join(lines)


def _source_table(summary: dict[str, Any]) -> str:
    lines = ["| Target source | Cells |", "|---|---:|"]
    for source, count in summary["target_sources"].items():
        lines.append(f"| `{source}` | {count} |")
    return "\n".join(lines)


def _error_table(summary: dict[str, Any]) -> str:
    lines = [
        "| Metric | All retained | Built only | Reused BC+QC | Unreachable |",
        "|---|---:|---:|---:|---:|",
    ]
    keys = ("n", "min", "p10", "median", "p90", "max", "exact", "within_5", "within_10", "within_20")
    labels = {
        "n": "n",
        "min": "min (y)",
        "p10": "p10 (y)",
        "median": "median (y)",
        "p90": "p90 (y)",
        "max": "max (y)",
        "exact": "exact (|e| = 0)",
        "within_5": "within +/-5 y",
        "within_10": "within +/-10 y",
        "within_20": "within +/-20 y",
    }
    error = summary["target_error"]
    for key in keys:
        cells = [error["all_retained"][key], error["built"][key], error["reused"][key], error["unreachable"][key]]
        if key == "n" or key.startswith("within") or key == "exact":
            formatted = [f"{int(value)}" for value in cells]
        else:
            formatted = [_fmt(value) for value in cells]
        lines.append(f"| {labels[key]} | " + " | ".join(formatted) + " |")
    return "\n".join(lines)


def _exceptions_table(summary: dict[str, Any]) -> str:
    if not summary["unreachable"] and not summary["failed"] and not summary["fallbacks"]:
        return "_No unreachable, failed, or fallback rows._"
    lines = [
        "| Cell | Province | Group | Status | Target (y) | Chosen/nearest (y) | Gap (y) | Reason |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    for row in summary["unreachable"]:
        lines.append(
            f"| `{row['cell_key']}` | {row['province']} | {row['species_group']} | "
            f"unreachable | {_fmt(row['target_cmai_age_years'], 1)} | "
            f"{row['nearest_achievable_cmai_age']} | "
            f"{_fmt(row['target_gap_years'], 1)} | target not reached |"
        )
    for row in summary["failed"]:
        lines.append(
            f"| `{row['cell_key']}` | {row['province']} | {row['species_group']} | "
            f"failed | n/a | n/a | n/a | {'; '.join(row['reasons'])} |"
        )
    for row in summary["fallbacks"]:
        lines.append(
            f"| `{row['cell_key']}` |  |  | fallback | "
            f"{_fmt(row['target_cmai_age_years'], 1)} | n/a | n/a | "
            f"`{row['target_source']}`; prior {_fmt(row['rejected_prior_age'], 1)} y "
            f"({row['reason']}) |"
        )
    return "\n".join(lines)


def _inherited_table(summary: dict[str, Any]) -> str:
    inherited = summary["checks"]["reused_inherited_nonconforming"]
    if not inherited:
        return "_All reused BC/QC curves satisfy the national hard checks._"
    lines = [
        "| Cell | Source | UID | Inflections | C2 gap | Reasons |",
        "|---|---|---|---:|---:|---|",
    ]
    for row in inherited:
        lines.append(
            f"| `{row['cell_key']}` | {row['accepted_source'].upper()} | "
            f"{row['accepted_uid']} | {row['inflections']} | "
            f"{_fmt(row['c2_gap_at_J'], 6)} | {', '.join(row['reasons'])} |"
        )
    return "\n".join(lines)


def _worst_gap_table(summary: dict[str, Any]) -> str:
    if not summary["worst_gaps"]:
        return "_No retained curves._"
    if all(
        abs(float(row["error_years"])) <= 1e-9 for row in summary["worst_gaps"]
    ):
        return (
            f"_All {summary['target_error']['all_retained']['n']} retained curves "
            "reached their target CMAI age exactly; there is no non-zero gap._"
        )
    lines = [
        "| Cell | Province | Group | Status | Target (y) | Chosen (y) | Error (y) |",
        "|---|---|---|---|---:|---:|---:|",
    ]
    for row in summary["worst_gaps"]:
        lines.append(
            f"| `{row['cell_key']}` | {row['province']} | {row['species_group']} | "
            f"{row['status']} | {_fmt(row['target_cmai_age_years'])} | "
            f"{row['chosen_cmai_age_years']} | {_fmt(row['error_years'], 1)} |"
        )
    return "\n".join(lines)


def write_report(
    summary: dict[str, Any],
    metadata: pd.DataFrame,
    output_dir: Path,
    durable_report_path: Path | None,
) -> None:
    """Write the provisional and, when requested, durable reports."""
    counts = summary["counts"]
    bc_map = summary["mapping"]["bc"]
    qc_map = summary["mapping"]["qc"]
    inherited_count = len(summary["checks"]["reused_inherited_nonconforming"])
    durable_line = (
        f"- `{durable_report_path}`: this durable report."
        if durable_report_path is not None
        else "- Durable report not written for this limited run."
    )
    report = f"""# National RSYC front end v1

Generated {summary['generated_utc']}.

## Scope

- Processed **{counts['attempted']}** national tile x province x species cells from the
  national RSYC production library.
- Reused **{counts['reused_bc']}** BC and **{counts['reused_qc']}** QC accepted
  front-ended curves.
- Built **{counts['built']}** new curves; **{counts['unreachable']}** reached no
  candidate target and **{counts['failed']}** failed.
- No portal, WS4, or chain integration is used.

## Front-end construction

`S(t)=6t^5-15t^4+10t^3` and
`g(a)=1-(1-s)(1-S((a/J)^p))` for `a<J`, with `g(a)=1` at and after `J`;
`chosen(a)=g(a)*raw(a)`. `J_base=argmax(raw)+1`; candidate `J` values are
`J_base` plus the 10-year grid from the first multiple of 10 at or above
`J_base` through 200. `p` is searched over {P_MIN:.2f}-{P_MAX:.2f} and `s`
over 0.00-0.95 with the accepted coarse/fine search.

Hard checks are raw backend exact at/after `J`, C2 at `J`, total inflections
2-3 (Gaussian sigma = 5 years), and a chosen CMAI age that is not 2, 20, or
24. Selection minimises `|chosen CMAI age - target|`; ties break on fewer
inflections, lower maximum annual `|second difference|`, and lower mature
delta. No curve is forced when the target is unreachable.

## Counts by province

{_province_table(summary)}

## Counts by species group

{_group_table(summary)}

## Target construction

1. BC cells use the accepted BC 485 front-ended curve target where an exact
   `tile_id + species` mapping exists.
2. QC cells use the accepted QC 674 front-ended curve target where an exact
   `tile_id + species` mapping exists.
3. All other cells use `cmai_age_transformed` from the national transform
   metadata matched by `model_id + tile_id + province + species`, labelled
   `national_natural_transform_prior`.
4. Missing, non-finite, out-of-range, or 2/20/24 targets fall back to the
   median `cmai_age_transformed` for the same species group x ecozone, then
   species group, then the national median. Every fallback is labelled.

### Target sources

{_source_table(summary)}

### Target distribution by source

{_target_source_summary(summary)}

Exact-age distribution (ages are not collapsed):

{_target_table(summary)}

The national-prior targets are the natural-transform `cmai_age_transformed`
prior, not provincial CMAI observations. Exact target attainment is by
construction of the selected front end; this report does not claim
independent validation of the prior as a provincial observation.

## CMAI target error

Error is `chosen CMAI age - target CMAI age` in years. Reused BC/QC curves
anchor at zero by construction, so built-only and reused rows are shown
separately. The built rows target the national natural-transform prior, not a
provincial CMAI observation; exact agreement means the front end attained its
input target, not that the prior was independently validated.

{_error_table(summary)}

### Worst target gaps

{_worst_gap_table(summary)}

## BC reuse

- Accepted BC delivery: **{bc_map['accepted_curves']}** curves.
- Exact tile/species mappings to national BC cells: **{bc_map['mapped_cells']}**.
- Accepted curves also referenced in the 598-curve final BC layer:
  **{bc_map['also_in_final_layer']}**.
- Unmatched BC cells: **{len(bc_map['unmatched_cells'])}**.
- Ambiguous/duplicate BC keys: **{len(bc_map['duplicate_keys'])}**.

The frozen 485-curve v3.10 delivery is the accepted BC front-end payload. Its
chosen arrays are identical to the 598-curve final layer for the
**{bc_map['also_in_final_layer']}** curves referenced there; the remaining
**{bc_map['not_in_final_layer']}** accepted base curves are not re-keyed into
the final layer but remain the exact accepted curve for their national cell.
All **{bc_map['also_in_final_layer']}** overlapping chosen arrays were compared
element-by-element at 1e-6 absolute tolerance (the final layer stores
6-decimal chosen values); mismatches: **{len(bc_map['final_layer_mismatches'])}**.
Raw BC backends are the accepted 1-decimal arrays and equal
`round(national RSYC raw, 1)` for all reused cells.

## QC reuse

- Accepted QC tail-closure curves: **{qc_map['accepted_curves']}**.
- Exact tile/species mappings to national QC cells: **{qc_map['mapped_cells']}**.
- Unmatched QC cells: **{len(qc_map['unmatched_cells'])}**.
- Ambiguous/duplicate QC keys: **{len(qc_map['duplicate_keys'])}**.

The QC accepted 674-curve payload includes its retained two-parameter and
three-parameter (`q`) constructions. Chosen arrays are preserved as accepted.

## Exceptions and labelled cases

{_exceptions_table(summary)}

## Inherited hard-check flags on reused curves

**{inherited_count}** reused BC/QC curves carry a non-conforming inherited
hard-check flag. They remain in the dataset because the task requires the
accepted arrays to be preserved; the flags are not hidden.

{_inherited_table(summary)}

## Verification

- Cells attempted: **{counts['attempted']}**; status sum:
  **{sum(counts[key] for key in ('built', 'reused_bc', 'reused_qc', 'unreachable', 'failed'))}**.
- No silent drops: failed cells are listed explicitly.
- Newly built curves with all hard checks passing:
  **{summary['checks']['built_all_pass']} / {summary['checks']['built_curves']}**.
- Built raw backend exact at/after `J`:
  **{summary['checks']['built_raw_backend_exact']} / {summary['checks']['built_curves']}**.
- Built C2 join at `J`:
  **{summary['checks']['built_c2_pass']} / {summary['checks']['built_curves']}**.
- Built total inflections 2-3:
  **{summary['checks']['built_inflection_pass']} / {summary['checks']['built_curves']}**.
- Built chosen CMAI age allowed (not 2/20/24):
  **{summary['checks']['built_age_allowed']} / {summary['checks']['built_curves']}**.
- Reused BC/QC curves with all hard checks passing:
  **{summary['checks']['reused_all_pass']} / {summary['checks']['reused_curves']}**.
- Fallback rows: **{len(summary['fallbacks'])}**.
- Unreachable rows: **{counts['unreachable']}**.
- Failed rows: **{counts['failed']}**.

## Outputs

- `{output_dir / 'curves.json'}`: 200-point raw/chosen arrays and per-curve
  targets, fronts, metrics, checks, and status.
- `{output_dir / 'curve_metadata.csv'}`: one row per national cell.
- `{output_dir / 'summary.json'}`: counts, target errors, mappings, exceptions.
- `{output_dir / 'REPORT.md'}`: provisional report.
{durable_line}

## Runtime

- Full build: **{summary['runtime_s']:.1f} s ({summary['runtime_s'] / 60.0:.1f} min)**.
"""
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "REPORT.md").write_text(report)
    if durable_report_path is not None:
        durable_report_path.parent.mkdir(parents=True, exist_ok=True)
        durable_report_path.write_text(report)


def build_dataset(config: BuildConfig) -> dict[str, Any]:
    """Load inputs, build all curves, and write the provisional artifacts."""
    for path, label in (
        (config.library_path, "national library"),
        (config.metadata_path, "national transform metadata"),
        (config.bc_map_path, "BC accepted map"),
        (config.bc_curves_path, "BC accepted curves"),
        (config.bc_checks_path, "BC accepted checks"),
        (config.bc_final_layer_path, "BC final layer"),
        (config.qc_crosswalk_path, "QC crosswalk"),
        (config.qc_curves_path, "QC accepted curves"),
        (config.qc_metrics_path, "QC accepted metrics"),
    ):
        _require_file(path, label)

    start = time.perf_counter()
    cells = load_cells(config.library_path, config.metadata_path)
    if config.limit is not None:
        cells = cells[: config.limit]
        print(f"limited run: {len(cells)} cells", flush=True)
    bc = load_bc_accepted(
        config.bc_map_path,
        config.bc_curves_path,
        config.bc_checks_path,
        config.bc_final_layer_path,
    )
    qc = load_qc_accepted(
        config.qc_crosswalk_path,
        config.qc_curves_path,
        config.qc_metrics_path,
    )
    records, targets = build_records(cells, bc, qc)
    runtime_s = time.perf_counter() - start

    if len(records) != len(cells) or len(targets) != len(cells):
        raise FrontEndError("record/target count does not match the cell count")
    if any(record.cell.cell_key not in targets for record in records):
        raise FrontEndError("a record has no resolved target")

    config.output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "artifact": ARTIFACT,
        "schema_version": "national-rsyc-front-end/1",
        "generated_utc": datetime.now(UTC).isoformat(),
        "ages": [1, 200],
        "n_curves": len(records),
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
        },
        "curves": {record.cell.cell_key: _curve_payload(record) for record in records},
    }
    (config.output_dir / "curves.json").write_text(
        json.dumps(payload, separators=(",", ":"), allow_nan=False)
    )
    metadata = pd.DataFrame([_metadata_row(record) for record in records])
    metadata = metadata.sort_values("cell_key").reset_index(drop=True)
    metadata.to_csv(
        config.output_dir / "curve_metadata.csv",
        index=False,
        float_format="%.6f",
    )
    summary = _build_summary(cells, records, bc, qc, runtime_s)
    summary["inputs"] = {
        "library": str(config.library_path),
        "metadata": str(config.metadata_path),
        "bc_map": str(config.bc_map_path),
        "bc_curves": str(config.bc_curves_path),
        "bc_checks": str(config.bc_checks_path),
        "bc_final_layer": str(config.bc_final_layer_path),
        "qc_crosswalk": str(config.qc_crosswalk_path),
        "qc_curves": str(config.qc_curves_path),
        "qc_metrics": str(config.qc_metrics_path),
    }
    (config.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=_json_number)
    )
    write_report(summary, metadata, config.output_dir, config.durable_report_path)
    return summary
