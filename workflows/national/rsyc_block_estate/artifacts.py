"""Artifact writers for the national block-frame reconciliation and estate."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .build import BuildConfig
from .estate import (
    MODEL_ESTIMATE,
    NATIONAL_CLAIM,
    POLICY_GRADE,
    SENSITIVITY_ONLY,
    SUPPLY_TOTAL_PUBLISHED,
)
from .inputs import RECONCILIATION_AGES
from .reconcile import ControlCell, Reconciliation

FACTORS_NAME = "factors.csv"
BLOCKS_NAME = "estate_blocks.parquet"
SUMMARY_NAME = "estate_summary.csv"
SUMMARY_JSON_NAME = "summary.json"
REPORT_NAME = "REPORT.md"


class ArtifactError(ValueError):
    """Raised when an artifact cannot be written as specified."""


def quarantine_output_dir(output_dir: Path, *, label: str) -> Path | None:
    """Rename a failed run's output directory so nothing appears current.

    A validation failure must not leave the previous successful run's artifacts
    looking like the output of this run, and it must not destroy them either.
    The directory is therefore renamed to ``<dir>.failed-<UTC timestamp>`` and
    nothing is deleted.  Only the directory passed in — the one this run owns —
    is renamed, and an absent or empty directory is left untouched.

    Returns the new path, or ``None`` when there was nothing to rename.
    """
    path = Path(output_dir)
    if not path.is_dir() or not any(path.iterdir()):
        return None
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = path.with_name(f"{path.name}.failed-{stamp}")
    suffix = 0
    while target.exists():
        suffix += 1
        target = path.with_name(f"{path.name}.failed-{stamp}-{suffix}")
    path.rename(target)
    print(f"{label}: renamed {path} to {target}; nothing was deleted", flush=True)
    return target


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
        return number if np.isfinite(number) else None
    return value


def factors_frame(reconciliations: dict[str, Reconciliation]) -> pd.DataFrame:
    """Return one row per control cell for every reconciled grain."""
    rows: list[dict[str, Any]] = []
    for reconciliation in reconciliations.values():
        for cell in reconciliation.cells:
            rows.append(_factor_row(cell))
    return pd.DataFrame(rows)


def _factor_row(cell: ControlCell) -> dict[str, Any]:
    control_values = cell.control_values or (None,) * len(RECONCILIATION_AGES)
    composed_values = cell.composed_values or (None,) * len(RECONCILIATION_AGES)
    residuals = cell.residuals or (None,) * len(RECONCILIATION_AGES)
    absolute_residuals = cell.absolute_residuals or (None,) * len(RECONCILIATION_AGES)
    row: dict[str, Any] = {
        "cell_id": cell.cell_id,
        "cell_grain": cell.cell_grain,
        "tile_id": cell.tile_id,
        "provinces": cell.provinces,
        "species": cell.species,
        "area_ha": cell.area_ha,
        "composition_area_ha": cell.composition_area_ha,
        "tile_fallback_area_ha": cell.tile_fallback_area_ha,
        "weight_source": cell.weight_source,
        "composition_weight_source": cell.composition_weight_source,
        "area_basis": cell.area_basis,
        "composition_source": cell.composition_source,
        "composition_key_count": cell.composition_key_count,
        "composition_ecodistrict_count": cell.composition_ecodistrict_count,
        "composition_fallback_key_count": cell.composition_fallback_key_count,
        "composition_unreachable_key_count": cell.composition_unreachable_key_count,
        "composition_tile_group_source_count": cell.composition_tile_group_source_count,
        "composition_tile_group_area_ha": cell.composition_tile_group_area_ha,
        "composition_hierarchy_fallback_area_ha": (
            cell.composition_hierarchy_fallback_area_ha
        ),
        "composition_level_mix": cell.composition_level_mix,
        "control_total_source": cell.control_total_source,
        "selected_level": cell.selected_level,
        "control_total_missing": cell.control_total_missing,
        "control_cell_key": cell.control_cell_key,
        "control_model_id": cell.control_model_id,
        "control_evidence_tier": cell.control_evidence_tier,
        "control_species_kind": cell.control_species_kind,
        "control_status": cell.control_status,
        "control_checks_all_pass": cell.control_checks_all_pass,
        "control_province": cell.control_province,
        "control_area_share": cell.control_area_share,
        "control_candidate_count": cell.control_candidate_count,
        "control_candidate_ratio_100": cell.control_candidate_ratio_100,
    }
    for position, age in enumerate(RECONCILIATION_AGES):
        row[f"control_{age}"] = control_values[position]
        row[f"composed_{age}"] = composed_values[position]
        row[f"residual_{age}"] = residuals[position]
        row[f"residual_m3ha_{age}"] = absolute_residuals[position]
    row["pattern_floor_applied"] = cell.pattern_floor_applied
    row["control_factor"] = cell.control_factor
    row["residual_rmse_50_150"] = cell.residual_rmse_50_150
    row["factor_flag"] = cell.factor_flag
    row["model_estimate"] = MODEL_ESTIMATE
    row["sensitivity_only"] = SENSITIVITY_ONLY
    row["national_claim"] = NATIONAL_CLAIM
    row["policy_grade"] = POLICY_GRADE
    row["supply_total_published"] = SUPPLY_TOTAL_PUBLISHED
    return row


def write_artifacts(
    config: BuildConfig,
    result: dict[str, Any],
    render: Callable[[dict[str, Any]], str],
) -> dict[str, str]:
    """Write every output artifact and return the written paths.

    The report is rendered last so it can list the paths it was written to.
    """
    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "factors": output_dir / FACTORS_NAME,
        "estate_blocks": output_dir / BLOCKS_NAME,
        "estate_summary": output_dir / SUMMARY_NAME,
        "summary_json": output_dir / SUMMARY_JSON_NAME,
        "report": output_dir / REPORT_NAME,
    }
    factors_frame(result["reconciliations"]).to_csv(paths["factors"], index=False)
    result["block_frame"].to_parquet(paths["estate_blocks"], index=False)
    result["summary_frame"].to_csv(paths["estate_summary"], index=False)
    summary = dict(result["summary"])
    summary["outputs"] = {name: str(path) for name, path in paths.items()}
    if config.durable_report_path is not None:
        summary["outputs"]["durable_report"] = str(config.durable_report_path)
    paths["summary_json"].write_text(
        json.dumps(_jsonable(summary), indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    report_markdown = render(summary)
    paths["report"].write_text(report_markdown, encoding="utf-8")
    if config.durable_report_path is not None:
        durable = Path(config.durable_report_path)
        durable.parent.mkdir(parents=True, exist_ok=True)
        durable.write_text(report_markdown, encoding="utf-8")
        paths["durable_report"] = durable
    return {name: str(path) for name, path in paths.items()}
