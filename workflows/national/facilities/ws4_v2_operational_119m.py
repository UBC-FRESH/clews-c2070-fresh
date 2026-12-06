"""Run the WS4 119 Mm3 sustainable and operable cases on v2 operational curves.

This is the v2 diagnostic counterpart to ``ws4_transformed_natural_cases.py``.
It reads a dataset built by ``ws4_v2_operational_dataset.py`` and writes only
under ``tmp/ws4_v2_operational/cases``.  The v1 natural dataset, official
OSeCAN tree, frozen chain v5.1, and v1 case outputs are read-only.

Only the 119 Mm3 sustainable and 119 Mm3 operable cases are run.  The V100
preservation guard is intentionally relaxed: V100 changes with the v2
operational mix by design, so the builder records a V100 delta instead.  All
other integrity guards are retained.

All outputs are flagged diagnostics, not a validated national yield, AAC,
policy supply, legal THLB, official OSeCAN change, or chain v5.1 revision.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from workflows.national.facilities import forestry_osecan_handoff_ws4 as handoff
from workflows.national.facilities import ws4_chain_119m as chain
from workflows.national.facilities import ws4_operable_cases as operable
from workflows.national.facilities import ws4_operable_cases_osecan as operable_osecan
from workflows.national.facilities import ws4_sustainable_119m as base
from workflows.national.facilities import ws4_sustainable_cases as cases
from workflows.national.facilities import (
    ws4_sustainable_cases_osecan as sustainable_osecan,
)
from workflows.national.facilities import ws4_transformed_natural_cases as transformed
from workflows.national.facilities import ws4_v2_operational_dataset as v2_dataset

REPO_ROOT = base.REPO_ROOT
DATA_ROOT = base.DATA_ROOT
TMP_ROOT = REPO_ROOT / "tmp/ws4_v2_operational"
DEFAULT_DATASET = TMP_ROOT / "dataset"
DEFAULT_OUTPUT_ROOT = TMP_ROOT / "cases"

V1_CASES_ROOT = DATA_ROOT / "derived/national/facilities/ws4_transformed_natural_cases"
V1_DATASET = v2_dataset.V1_DATASET
V1_MASK_DIR = (
    DATA_ROOT / "derived/ws4/scanfi-national-990m-transformed-natural/operable-mask"
)
V1_SUSTAINABLE_SELECTED = (
    DATA_ROOT
    / "derived/ws4/scanfi-national-990m-transformed-natural/sustainable-119m"
    / "selected_blocks.csv"
)
V1_OPERABLE_SELECTED = (
    DATA_ROOT
    / "derived/ws4/scanfi-national-990m-transformed-natural/operable-119m"
    / "selected_blocks.csv"
)
ORIGINAL_MASK_DIR = DATA_ROOT / "derived/ws4/operable-mask"
DOC_PATH = REPO_ROOT / "docs/ws4-v2-operational-119m.md"

TARGET_119M = 118_977_339.1
V2_SOURCE_COMMIT = v2_dataset.SOURCE_COMMIT

# Frozen v5.1 119 Mm3 expectations used only as an independent guard on the
# scenario-summary read, not as the comparison values themselves.
EXPECTED_REFERENCE_119M = (
    ("solid_product_m3", 37_673_626.76106759, 1_000.0),
    ("pulp_product_odt", 12_066_311.269557, 1_000.0),
    ("process_residue_pj", 498.75091692, 0.001),
    ("harvest_residue_gross_pj", 444.410766076, 0.001),
    ("harvest_residue_recoverable_r060_pj", 266.646459646, 0.001),
    ("total_residue_gross_pj", 943.161682997, 0.001),
)

ARTIFACT = "ws4_v2_operational_119m"
ARTIFACT_VERSION = "1.0.0"
REPORT_NAME = "WS4_V2_OPERATIONAL_119M.md"

LABELS: dict[str, bool] = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "ws4_derived": True,
    "diagnostic_only": True,
    "national_yield_validated": False,
    "v1_status_experimental_no_fit": True,
    "v1_production_baseline": False,
    "v100_preserved": False,
    "v100_delta_recorded": True,
    "operational_curve_mix": True,
    "raw_rsyc_fallback": True,
    "sustainable_schedule": True,
    "official_osecan_changed": False,
    "chain_v51_unchanged": True,
    "v1_dataset_unchanged": True,
}
ROW_LABELS: dict[str, str] = {
    key: "true" if value else "false" for key, value in LABELS.items()
}
OPERABLE_LABELS: dict[str, str] = {
    "share_based_operable_proxy": "true",
    "legal_thlb": "false",
    "slope_screen": "false",
}


class Ws4V2Operational119mError(RuntimeError):
    """Raised when the v2 operational 119 Mm3 diagnostic fails a guardrail."""


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    base._write_json(path, payload)


def _write_csv(
    path: Path, fields: Sequence[str], rows: Sequence[Mapping[str, Any]]
) -> None:
    base._write_csv(path, fields, rows)


def _sha256(path: Path) -> str:
    return base._sha256(path)


def _relative(path: Path) -> str:
    return base._relative(path)


def _md_table(header: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _label_text() -> str:
    return ", ".join(f"`{key}={str(value).lower()}`" for key, value in LABELS.items())


def _relabel_report(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    replacement = f"**Labels:** {_label_text()}\n\n"
    updated, count = re.subn(
        r"\*\*Labels:\*\*.*?\n\n", replacement, text, count=1, flags=re.DOTALL
    )
    if count != 1:
        raise Ws4V2Operational119mError(f"report label block is missing in {path}")
    path.write_text(updated, encoding="utf-8")


def _add_v2_labels(summary: dict[str, Any]) -> None:
    summary["labels"] = {**summary.get("labels", {}), **LABELS}


def _label_case_csvs(chain_dir: Path) -> None:
    for path in sorted(chain_dir.glob("*.csv")):
        frame = pd.read_csv(path)
        for column, value in ROW_LABELS.items():
            frame[column] = value
        for column in (
            "natural_5param_only",
            "transformed_curves",
            "managed_basis_quarantined",
        ):
            if column in frame.columns:
                frame[column] = "false"
        frame.to_csv(path, index=False, lineterminator="\n")


def _sustainable_spec(dataset: Path, output_root: Path) -> cases.CaseSpec:
    return cases.CaseSpec(
        key="119m",
        target_annual_m3=TARGET_119M,
        primary_basis="sustainable_119m",
        control_csv=(
            DATA_ROOT / "derived/national/harvest_basis/provincial_allocation/119m.csv"
        ),
        output_dir=output_root / "sustainable/119m/schedule",
        chain_dir=output_root / "sustainable/119m",
        artifact="ws4_v2_operational_sustainable_119m",
        artifact_title=(
            "Sustainable 119 Mm3/yr WS4 schedule on v2 operational curves (diagnostic)"
        ),
        report_name="WS4_V2_OPERATIONAL_SUSTAINABLE_119M.md",
        dataset_dir=dataset,
    )


def _operable_spec(
    dataset: Path, output_root: Path, full_forest_summary: Path
) -> operable.OperableCaseSpec:
    return operable.OperableCaseSpec(
        key="119m",
        target_annual_m3=TARGET_119M,
        primary_basis="operable_119m",
        control_csv=(
            DATA_ROOT / "derived/national/harvest_basis/provincial_allocation/119m.csv"
        ),
        output_dir=output_root / "operable/119m/schedule",
        chain_dir=output_root / "operable/119m",
        artifact="ws4_v2_operational_operable_119m",
        artifact_title=(
            "Sustainable operable 119 Mm3/yr WS4 schedule on v2 operational "
            "curves (diagnostic)"
        ),
        report_name="WS4_V2_OPERATIONAL_OPERABLE_119M.md",
        dataset_dir=dataset,
        mask_dir=V1_MASK_DIR,
        full_forest_summary=full_forest_summary,
    )


def _run_sustainable_case(
    spec: cases.CaseSpec, estate: base.Estate
) -> tuple[dict[str, Any], base.SelectionResult]:
    spec.output_dir.mkdir(parents=True, exist_ok=True)
    spec.chain_dir.mkdir(parents=True, exist_ok=True)
    schedule_result, shares, target_annual = cases.build_case_schedule(spec, estate)
    validate_text = base.run_ws4_validate(spec.dataset_dir)
    (spec.output_dir / "validate.txt").write_text(
        validate_text + "\n", encoding="utf-8"
    )
    run_status = base.ensure_ws4_run(
        schedule_result.schedule,
        schedule_path=spec.output_dir / "schedule.csv",
        run_dir=spec.output_dir / "run_100y",
        horizon=base.HORIZON,
        dataset_dir=spec.dataset_dir,
    )
    run_values = base.extract_run_products(
        spec.output_dir / "run_100y", horizon=base.HORIZON
    )
    harvest_province, annual = base.harvest_by_province(
        schedule_result.selected, run_values
    )
    first_period = (
        schedule_result.selected[schedule_result.selected["period"] == 0]
        .groupby("province", as_index=False)
        .agg(volume_m3=("volume_m3", "sum"), area_ha=("area_ha", "sum"))
    )
    first_period["annual_m3"] = first_period["volume_m3"] / base.PERIOD_LENGTH
    first_period["annual_ha"] = first_period["area_ha"] / base.PERIOD_LENGTH

    cases._write_schedule_outputs(spec, schedule_result, harvest_province, annual)
    rotation_table = base.compute_rotation_table(estate.curve_ids, estate.curve_matrix)
    summary = cases.build_case_chain(
        spec,
        harvest_province=harvest_province,
        first_period_annual=first_period,
        rotation_table=rotation_table,
        schedule_result=schedule_result,
        run_values=run_values,
        validate_text=validate_text,
        shares=shares,
        target_annual=target_annual,
    )
    summary["run_status"] = run_status
    summary["schedule_files"] = {
        name: _sha256(spec.output_dir / name)
        for name in (
            "schedule.csv",
            "selected_blocks.csv",
            "annual_harvest.csv",
            "period_harvest.csv",
            "province_period_harvest.csv",
            "province_harvest.csv",
            "rotation_distribution.csv",
            "shortfalls.csv",
            "age_class_harvest.csv",
            "validate.txt",
        )
    }
    summary["chain_files"] = {
        name: _sha256(spec.chain_dir / name)
        for name in (
            "sustainable_harvest_by_province.csv",
            "sustainable_product_chain.csv",
            "comparison_vs_v51.csv",
        )
    }
    transformed._apply_119_scaled_basis(spec, summary)
    _add_v2_labels(summary)
    summary["diagnostic"] = {
        "basis": "v2 operational curve mix",
        "source_commit": V2_SOURCE_COMMIT,
        "v100_preserved": False,
        "v100_delta_recorded": True,
    }
    cases._write_case_report(spec, summary, schedule_result)
    _relabel_report(spec.chain_dir / spec.report_name)
    _label_case_csvs(spec.chain_dir)
    summary["chain_files"] = {
        name: _sha256(spec.chain_dir / name)
        for name in (
            "sustainable_harvest_by_province.csv",
            "sustainable_product_chain.csv",
            "comparison_vs_v51.csv",
        )
    }
    _write_json(spec.chain_dir / "summary.json", summary)
    cases._write_case_manifest(spec, summary)
    return summary, schedule_result


def _load_operable_mask(
    mask_dir: Path, estate: base.Estate
) -> tuple[np.ndarray, dict[str, Any]]:
    frame = pd.read_parquet(
        mask_dir / "operable_mask.parquet", columns=["block_id", "operable_block"]
    ).sort_values("block_id", kind="mergesort")
    if not np.array_equal(
        frame["block_id"].to_numpy(dtype=np.int64),
        estate.block_ids.astype(np.int64),
    ):
        raise Ws4V2Operational119mError(
            "operable mask block_ids do not match the v2 estate"
        )
    mask = frame["operable_block"].to_numpy(dtype=bool)
    original = pd.read_parquet(
        ORIGINAL_MASK_DIR / "operable_mask.parquet",
        columns=["block_id", "operable_block"],
    ).sort_values("block_id", kind="mergesort")
    if not np.array_equal(
        original["block_id"].to_numpy(dtype=np.int64), frame["block_id"].to_numpy()
    ) or not np.array_equal(original["operable_block"].to_numpy(dtype=bool), mask):
        raise Ws4V2Operational119mError(
            "v1 natural operable mask differs from the original mask"
        )
    summary = _read_json(mask_dir / "mask_summary.json")
    if int(mask.sum()) != int(summary["national"]["selected_blocks"]):
        raise Ws4V2Operational119mError(
            "operable mask block count does not match its summary"
        )
    return mask, summary


def _run_operable_case(
    spec: operable.OperableCaseSpec,
    estate: base.Estate,
    mask: np.ndarray,
    mask_summary: Mapping[str, Any],
    validate_text: str,
) -> dict[str, Any]:
    rotation_table = base.compute_rotation_table(estate.curve_ids, estate.curve_matrix)
    summary = operable._run_case(
        spec, estate, mask, mask_summary, rotation_table, validate_text
    )
    _add_v2_labels(summary)
    summary["diagnostic"] = {
        "basis": "v2 operational curve mix",
        "source_commit": V2_SOURCE_COMMIT,
        "v100_preserved": False,
        "v100_delta_recorded": True,
    }
    _relabel_report(spec.chain_dir / spec.report_name)
    _label_case_csvs(spec.chain_dir)
    summary["chain_files"] = {
        name: _sha256(spec.chain_dir / name)
        for name in (
            "sustainable_harvest_by_province.csv",
            "sustainable_product_chain.csv",
            "comparison_vs_v51.csv",
            "max_sustainable_by_province.csv",
        )
    }
    _write_json(spec.chain_dir / "summary.json", summary)
    operable._write_case_manifest(spec, summary, mask_summary)
    return summary


def _metric_units() -> dict[str, str]:
    return {
        "annual_min_m3": "m3/yr",
        "annual_max_m3": "m3/yr",
        "annual_mean_m3": "m3/yr",
        "annual_cv": "fraction",
        "period_shortfall_m3": "m3",
        "province_shortfall_m3": "m3",
        "selected_blocks": "blocks",
        "selected_area_ha": "ha",
        "blocks_reharvested": "blocks",
        "rotation_mean_years": "years",
        "max_nominal_control_m3": "m3/yr",
        "max_operable_harvest_m3": "m3/yr",
        "annual_100y_m3": "m3/yr",
        "annual_119m_m3": "m3/yr",
        "first_period_annual_m3": "m3/yr",
        "target_annual_m3": "m3/yr",
        "area_100y_ha": "ha",
        "block_count_100y": "blocks",
    }


def _delta(
    section: str, metric: str, unit: str, v1: float, v2: float
) -> dict[str, Any]:
    delta = v2 - v1
    return {
        "section": section,
        "metric": metric,
        "unit": unit,
        "v1_value": v1,
        "v2_value": v2,
        "delta": delta,
        "delta_pct": (delta / v1 * 100.0) if v1 else None,
    }


def _schedule_comparison(
    v1: Mapping[str, Any],
    v2: Mapping[str, Any],
    section: str,
    *,
    v1_selected: Path,
    v2_selected: Path,
) -> list[dict[str, Any]]:
    units = _metric_units()
    metrics = [
        "annual_min_m3",
        "annual_max_m3",
        "annual_mean_m3",
        "annual_cv",
        "period_shortfall_m3",
        "selected_blocks",
        "selected_area_ha",
        "blocks_reharvested",
    ]
    if section == "operable":
        metrics.extend(
            [
                "province_shortfall_m3",
                "max_nominal_control_m3",
                "max_operable_harvest_m3",
            ]
        )
    rows: list[dict[str, Any]] = []
    for metric in metrics:
        if metric.startswith("max_"):
            v1_value = float(v1["max_sustainable"][metric])
            v2_value = float(v2["max_sustainable"][metric])
        else:
            v1_value = float(v1["schedule"][metric])
            v2_value = float(v2["schedule"][metric])
        rows.append(_delta(section, metric, units[metric], v1_value, v2_value))
    if section == "sustainable":
        rows.append(
            _delta(
                section,
                "rotation_mean_years",
                "years",
                _rotation_mean(v1_selected),
                _rotation_mean(v2_selected),
            )
        )
    return rows


def _rotation_mean(selected_path: Path) -> float:
    selected = pd.read_csv(selected_path)
    return float(
        np.average(
            selected["rotation_years"].to_numpy(dtype=float),
            weights=selected["area_ha"].to_numpy(dtype=float),
        )
    )


def _province_comparison(
    v1_csv: Path, v2_csv: Path, section: str
) -> list[dict[str, Any]]:
    units = _metric_units()
    v1 = pd.read_csv(v1_csv).set_index("province")
    v2 = pd.read_csv(v2_csv).set_index("province")
    if set(v1.index) != set(v2.index):
        raise Ws4V2Operational119mError(
            f"{section} province sets differ between v1 and v2"
        )
    rows: list[dict[str, Any]] = []
    for province in sorted(v1.index, key=lambda value: (value != "CAN", value)):
        for metric in (
            "annual_100y_m3",
            "annual_119m_m3",
            "first_period_annual_m3",
            "target_annual_m3",
            "area_100y_ha",
            "block_count_100y",
        ):
            v1_value = float(v1.loc[province, metric])
            v2_value = float(v2.loc[province, metric])
            row = _delta(section, metric, units[metric], v1_value, v2_value)
            row["province"] = province
            rows.append(row)
    return rows


def _chain_national_rows(path: Path) -> dict[str, dict[str, Any]]:
    frame = pd.read_csv(path)
    frame = frame[frame["geography_level"] == "national"]
    return {str(row["basis"]): row for row in frame.to_dict("records")}


def _chain_comparison(v1_dir: Path, v2_dir: Path, section: str) -> list[dict[str, Any]]:
    v1_rows = _chain_national_rows(v1_dir / "sustainable_product_chain.csv")
    v2_rows = _chain_national_rows(v2_dir / "sustainable_product_chain.csv")
    if set(v1_rows) != set(v2_rows):
        raise Ws4V2Operational119mError(
            f"{section} chain bases differ between v1 and v2"
        )
    metrics = (
        ("harvest_m3", "m3"),
        ("solid_product_m3", "m3"),
        ("sawlog_product_m3", "m3"),
        ("panel_product_m3", "m3"),
        ("pulp_product_odt", "odt"),
        ("pellet_product_odt", "odt"),
        ("bio_product_mwh", "MWh"),
        ("process_residue_pj", "PJ"),
        ("harvest_residue_gross_pj", "PJ"),
        ("total_residue_gross_pj", "PJ"),
        ("harvest_residue_recoverable_r060_pj", "PJ"),
        ("total_residue_recoverable_r060_pj", "PJ"),
    )
    rows: list[dict[str, Any]] = []
    for basis in ("sustainable_119m", "operable_119m", "sustainable_achieved"):
        if basis not in v1_rows:
            continue
        v1 = v1_rows[basis]
        v2 = v2_rows[basis]
        for metric, unit in metrics:
            row = _delta(section, metric, unit, float(v1[metric]), float(v2[metric]))
            row["basis"] = basis
            rows.append(row)
        for metric, unit, getter in (
            (
                "solid_product_share_of_harvest",
                "fraction",
                lambda row: float(row["solid_product_m3"]) / float(row["harvest_m3"]),
            ),
            (
                "pulp_odt_per_m3",
                "odt/m3",
                lambda row: float(row["pulp_product_odt"]) / float(row["harvest_m3"]),
            ),
            (
                "process_residue_pj_per_m3",
                "PJ/m3",
                lambda row: float(row["process_residue_pj"]) / float(row["harvest_m3"]),
            ),
            (
                "total_residue_pj_per_m3",
                "PJ/m3",
                lambda row: (
                    float(row["total_residue_gross_pj"]) / float(row["harvest_m3"])
                ),
            ),
        ):
            row = _delta(section, metric, unit, getter(v1), getter(v2))
            row["basis"] = basis
            rows.append(row)
    return rows


def _osecan_case_summary(root: Path) -> dict[str, Any]:
    return _read_json(root / "summary.json")


def _osecan_national_rows(summary: Mapping[str, Any]) -> dict[tuple[str, ...], dict]:
    rows: dict[tuple[str, ...], dict] = {}
    for row in summary["national_totals"]:
        key = (
            str(row["case_key"]),
            str(row["basis"]),
            str(row["stream"]),
            str(row["availability_case"]),
        )
        rows[key] = row
    return rows


def _osecan_comparison(
    v1_root: Path, v2_root: Path, section: str
) -> list[dict[str, Any]]:
    v1 = _osecan_national_rows(_osecan_case_summary(v1_root))
    v2 = _osecan_national_rows(_osecan_case_summary(v2_root))
    v1 = {key: value for key, value in v1.items() if key[0] == "119m"}
    v2 = {key: value for key, value in v2.items() if key[0] == "119m"}
    if set(v1) != set(v2):
        raise Ws4V2Operational119mError(
            f"{section} OSeCAN national row keys differ between v1 and v2"
        )
    rows: list[dict[str, Any]] = []
    for key in sorted(v1):
        case_key, basis, stream, availability = key
        for metric, unit in (("odt", "odt"), ("pj", "PJ")):
            row = _delta(
                section,
                metric,
                unit,
                float(v1[key][metric]),
                float(v2[key][metric]),
            )
            row.update(
                {
                    "case_key": case_key,
                    "basis": basis,
                    "stream": stream,
                    "availability_case": availability,
                }
            )
            rows.append(row)
    return rows


def _osecan_tier_comparison(
    v1_root: Path, v2_root: Path, section: str
) -> list[dict[str, Any]]:
    v1 = pd.read_csv(v1_root / "tier_comparison_vs_v10.csv")
    v2 = pd.read_csv(v2_root / "tier_comparison_vs_v10.csv")
    v1 = v1[v1["scenario"] == "119m"].set_index(["stream", "case"])
    v2 = v2[v2["scenario"] == "119m"].set_index(["stream", "case"])
    if set(v1.index) != set(v2.index):
        raise Ws4V2Operational119mError(
            f"{section} OSeCAN tier rows differ between v1 and v2"
        )
    rows: list[dict[str, Any]] = []
    for index in sorted(v1.index):
        for metric, unit in (
            ("ws4_national_pj_primary", "PJ"),
            ("ws4_national_pj_secondary", "PJ"),
        ):
            row = _delta(
                section,
                metric,
                unit,
                float(v1.loc[index, metric]),
                float(v2.loc[index, metric]),
            )
            row["stream"] = index[0]
            row["availability_case"] = index[1]
            rows.append(row)
        rows.append(
            {
                "section": section,
                "metric": "tier_primary",
                "unit": "tier",
                "stream": index[0],
                "availability_case": index[1],
                "v1_value": str(v1.loc[index, "ws4_tier_primary"]),
                "v2_value": str(v2.loc[index, "ws4_tier_primary"]),
                "delta": None,
                "delta_pct": None,
            }
        )
        rows.append(
            {
                "section": section,
                "metric": "tier_secondary",
                "unit": "tier",
                "stream": index[0],
                "availability_case": index[1],
                "v1_value": str(v1.loc[index, "ws4_tier_secondary"]),
                "v2_value": str(v2.loc[index, "ws4_tier_secondary"]),
                "delta": None,
                "delta_pct": None,
            }
        )
    return rows


def _validate_curves(dataset: Path) -> dict[str, Any]:
    curves = pd.read_parquet(dataset / "curves.parquet", columns=["curve_id", "x", "y"])
    ages = np.arange(0, v2_dataset.CURVE_AGE_MAX + 1)
    checks = {
        "curve_count": int(curves["curve_id"].nunique()),
        "age_min": float(curves["x"].min()),
        "age_max": float(curves["x"].max()),
        "duplicate_curve_age_rows": int(curves.duplicated(["curve_id", "x"]).sum()),
        "curves_with_complete_age_grid": int(
            (curves.groupby("curve_id").size() == ages.size).sum()
        ),
        "nonfinite_volume_rows": int(
            (~np.isfinite(curves["y"].to_numpy(dtype=float))).sum()
        ),
        "negative_volume_rows": int((curves["y"] < -1e-12).sum()),
    }
    if checks["curve_count"] != v2_dataset.EXPECTED_WS4_CURVES:
        raise Ws4V2Operational119mError(
            f"v2 dataset has {checks['curve_count']} curves, expected 719"
        )
    if checks["curves_with_complete_age_grid"] != v2_dataset.EXPECTED_WS4_CURVES:
        raise Ws4V2Operational119mError("v2 curve age grid is incomplete")
    if checks["duplicate_curve_age_rows"] != 0:
        raise Ws4V2Operational119mError("v2 dataset has duplicate curve/age rows")
    if checks["age_min"] != 0.0 or checks["age_max"] != 600.0:
        raise Ws4V2Operational119mError("v2 dataset age range is not 0..600")
    if checks["nonfinite_volume_rows"] or checks["negative_volume_rows"]:
        raise Ws4V2Operational119mError("v2 dataset has invalid curve volumes")
    return checks


def _assert_no_under_rotation(spec: cases.CaseSpec | operable.OperableCaseSpec) -> None:
    selected = pd.read_csv(spec.output_dir / "selected_blocks.csv")
    under = selected["age_at_harvest"] < selected["rotation_years"] - 1e-9
    if bool(under.any()):
        raise Ws4V2Operational119mError(
            f"{spec.key} selected {int(under.sum())} blocks below rotation"
        )


def _tree_state(path: Path) -> dict[str, Any]:
    return handoff._tree_state(path)


def _dataset_build_summary(dataset: Path) -> dict[str, Any]:
    path = dataset / "build_summary.json"
    if not path.is_file():
        path = dataset.parent / "build_summary.json"
    if not path.is_file():
        raise Ws4V2Operational119mError(
            f"v2 dataset build summary is missing for {dataset}"
        )
    summary = _read_json(path)
    if summary["operational_curves"]["ws4_curves_mapped"] != 718:
        raise Ws4V2Operational119mError("v2 dataset does not map 718 curves")
    if summary["operational_curves"]["operational_cell_curves"] != 3948:
        raise Ws4V2Operational119mError(
            "v2 dataset does not reference 3,948 operational cells"
        )
    if summary["v100_delta"]["preserved"] is not False:
        raise Ws4V2Operational119mError(
            "v2 dataset must record a V100 delta, not a preservation claim"
        )
    if summary.get("v1_dataset_unchanged") is not True:
        raise Ws4V2Operational119mError("v1 dataset was not unchanged at build time")
    return summary


def _report(
    *,
    dataset_summary: Mapping[str, Any],
    sustainable: Mapping[str, Any],
    operable_summary: Mapping[str, Any],
    schedule_rows: Sequence[Mapping[str, Any]],
    province_rows: Sequence[Mapping[str, Any]],
    chain_rows: Sequence[Mapping[str, Any]],
    osecan_rows: Sequence[Mapping[str, Any]],
    osecan_tier_rows: Sequence[Mapping[str, Any]],
    validations: Mapping[str, Any],
    osecan: Mapping[str, Any],
) -> str:
    mix = dataset_summary["mix"]
    global_mix = mix["global"]
    mapped_mix = mix["ws4_mapped"]
    v2_cells = (
        global_mix["sources"]["v2_core"]["curve_uids"]
        + global_mix["sources"]["v2_transfer"]["curve_uids"]
    )
    v2_area = (
        global_mix["sources"]["v2_core"]["area_ha"]
        + global_mix["sources"]["v2_transfer"]["area_ha"]
    )
    mapped_v2_area = (
        mapped_mix["sources"]["v2_core"]["area_ha"]
        + mapped_mix["sources"]["v2_transfer"]["area_ha"]
    )
    mapped_v2_curves = mix["ws4_curves"]["curves_with_any_v2"]
    raw_cells = global_mix["sources"]["raw_rsyc"]["curve_uids"]
    raw_area = global_mix["sources"]["raw_rsyc"]["area_ha"]
    withheld_cells = global_mix["sources"]["withheld"]["curve_uids"]
    withheld_area = global_mix["sources"]["withheld"]["area_ha"]
    v100 = dataset_summary["v100_delta"]
    v100_raw = v100["raw_rsyc"]
    v100_v1 = v100["v1_experimental"]

    def rows_for(section: str, metrics: Sequence[str]) -> list[list[str]]:
        selected = [
            row
            for row in schedule_rows
            if row["section"] == section and row["metric"] in metrics
        ]
        return [
            [
                str(row["metric"]),
                str(row["unit"]),
                f"{float(row['v1_value']):,.6f}",
                f"{float(row['v2_value']):,.6f}",
                f"{float(row['delta']):+,.6f}",
                (
                    f"{float(row['delta_pct']):+.4f}%"
                    if row["delta_pct"] is not None
                    else "n/a"
                ),
            ]
            for row in selected
        ]

    sustainable_table = _md_table(
        ["Metric", "Unit", "v1 natural", "v2 operational", "Delta", "Delta %"],
        rows_for(
            "sustainable",
            (
                "annual_min_m3",
                "annual_max_m3",
                "annual_mean_m3",
                "annual_cv",
                "period_shortfall_m3",
                "selected_blocks",
                "selected_area_ha",
                "blocks_reharvested",
                "rotation_mean_years",
            ),
        ),
    )
    operable_table = _md_table(
        ["Metric", "Unit", "v1 natural", "v2 operational", "Delta", "Delta %"],
        rows_for(
            "operable",
            (
                "annual_min_m3",
                "annual_max_m3",
                "annual_mean_m3",
                "period_shortfall_m3",
                "province_shortfall_m3",
                "max_nominal_control_m3",
                "max_operable_harvest_m3",
                "selected_blocks",
                "selected_area_ha",
            ),
        ),
    )

    provincial_rows = [
        row
        for row in province_rows
        if row["section"] == "sustainable"
        and row["metric"] in ("annual_100y_m3", "annual_119m_m3")
    ]
    province_table = _md_table(
        [
            "Province",
            "Basis",
            "v1 natural Mm3/yr",
            "v2 operational Mm3/yr",
            "Delta Mm3/yr",
            "Delta %",
        ],
        [
            [
                str(row["province"]),
                str(row["metric"]).replace("annual_", "").replace("_m3", ""),
                f"{float(row['v1_value']) / 1e6:.6f}",
                f"{float(row['v2_value']) / 1e6:.6f}",
                f"{float(row['delta']) / 1e6:+.6f}",
                (
                    f"{float(row['delta_pct']):+.4f}%"
                    if row["delta_pct"] is not None
                    else "n/a"
                ),
            ]
            for row in provincial_rows
        ],
    )

    chain_primary = [
        row
        for row in chain_rows
        if row["basis"] in ("sustainable_119m", "operable_119m")
    ]
    chain_table = _md_table(
        ["Section", "Basis", "Metric", "Unit", "v1", "v2", "Delta", "Delta %"],
        [
            [
                str(row["section"]),
                str(row["basis"]),
                str(row["metric"]),
                str(row["unit"]),
                f"{float(row['v1_value']):,.6f}",
                f"{float(row['v2_value']):,.6f}",
                f"{float(row['delta']):+,.6f}",
                (
                    f"{float(row['delta_pct']):+.4f}%"
                    if row["delta_pct"] is not None
                    else "n/a"
                ),
            ]
            for row in chain_primary
            if row["metric"]
            in (
                "harvest_m3",
                "solid_product_m3",
                "pulp_product_odt",
                "process_residue_pj",
                "harvest_residue_gross_pj",
                "total_residue_gross_pj",
                "solid_product_share_of_harvest",
                "pulp_odt_per_m3",
                "process_residue_pj_per_m3",
            )
        ],
    )
    osecan_table = _md_table(
        ["Section", "Basis", "Stream", "Availability", "Metric", "v1", "v2", "Delta"],
        [
            [
                str(row["section"]),
                str(row["basis"]),
                str(row["stream"]),
                str(row["availability_case"]),
                str(row["metric"]),
                f"{float(row['v1_value']):,.6f}",
                f"{float(row['v2_value']):,.6f}",
                f"{float(row['delta']):+,.6f}",
            ]
            for row in osecan_rows
            if row["metric"] == "pj"
        ],
    )
    tier_table = _md_table(
        ["Section", "Stream", "Availability", "Metric", "v1", "v2"],
        [
            [
                str(row["section"]),
                str(row["stream"]),
                str(row["availability_case"]),
                str(row["metric"]),
                str(row["v1_value"]),
                str(row["v2_value"]),
            ]
            for row in osecan_tier_rows
            if row["metric"] in ("tier_primary", "tier_secondary")
        ],
    )

    flags = dataset_summary["flags"]["ws4_mapped"]
    mix_table = _md_table(
        ["Scope", "v2_core", "v2_transfer", "raw_rsyc", "withheld", "Total"],
        [
            [
                "All 3,948 cells (curve_uids)",
                str(global_mix["sources"]["v2_core"]["curve_uids"]),
                str(global_mix["sources"]["v2_transfer"]["curve_uids"]),
                str(global_mix["sources"]["raw_rsyc"]["curve_uids"]),
                str(global_mix["sources"]["withheld"]["curve_uids"]),
                str(global_mix["curve_uids"]),
            ],
            [
                "All 3,948 cells (Mha)",
                f"{global_mix['sources']['v2_core']['area_ha'] / 1e6:.3f}",
                f"{global_mix['sources']['v2_transfer']['area_ha'] / 1e6:.3f}",
                f"{global_mix['sources']['raw_rsyc']['area_ha'] / 1e6:.3f}",
                f"{global_mix['sources']['withheld']['area_ha'] / 1e6:.3f}",
                f"{global_mix['area_ha'] / 1e6:.3f}",
            ],
            [
                "WS4-mapped 2,723 cells (curve_uids)",
                str(mapped_mix["sources"]["v2_core"]["curve_uids"]),
                str(mapped_mix["sources"]["v2_transfer"]["curve_uids"]),
                str(mapped_mix["sources"]["raw_rsyc"]["curve_uids"]),
                str(mapped_mix["sources"]["withheld"]["curve_uids"]),
                str(mapped_mix["curve_uids"]),
            ],
            [
                "WS4-mapped 2,723 cells (Mha)",
                f"{mapped_mix['sources']['v2_core']['area_ha'] / 1e6:.3f}",
                f"{mapped_mix['sources']['v2_transfer']['area_ha'] / 1e6:.3f}",
                f"{mapped_mix['sources']['raw_rsyc']['area_ha'] / 1e6:.3f}",
                f"{mapped_mix['sources']['withheld']['area_ha'] / 1e6:.3f}",
                f"{mapped_mix['area_ha'] / 1e6:.3f}",
            ],
        ],
    )

    osecan_s = osecan["sustainable"]
    osecan_o = osecan["operable"]
    checks_lines = "\n".join(
        f"- {key}: `{value}`" for key, value in validations.items()
    )
    return f"""# WS4 119 Mm3 on the v2 operational curve set

**Artifact:** `{ARTIFACT}` **Version:** {ARTIFACT_VERSION}

**Status:** diagnostic. The 119 Mm3 sustainable and operable cases were rerun
on the v2 operational curve set. This is not a validated national yield, AAC,
policy supply, legal THLB, investment case, official OSeCAN change, or chain
v5.1 revision.

**Labels:** {_label_text()}

## 1. Diagnostic basis

- v2 operational curve source: `{Path(dataset_summary["operational_curves"]["curves_path"]).name}`
  and `{Path(dataset_summary["operational_curves"]["manifest_path"]).name}`
  (source commit `{V2_SOURCE_COMMIT}`).
- Source policy: `{dataset_summary["policy"]["name"]}`.
  {dataset_summary["policy"]["description"]}. Cells without eligible v2
  coverage use raw RSYC; they do not use the experimental v1 transform.
- The supplied diagnostic flag was 47.7% of curves / about 51% of area on v2.
  The rebuilt manifest measures {v2_cells:,} of {global_mix["curve_uids"]:,}
  operational cells ({v2_cells / global_mix["curve_uids"] * 100:.1f}%) and
  {v2_area / global_mix["area_ha"] * 100:.1f}% of operational area as
  v2_core or v2_transfer; {raw_cells:,} cells
  ({raw_area / global_mix["area_ha"] * 100:.1f}% of area) use raw RSYC and
  {withheld_cells:,} cells ({withheld_area / global_mix["area_ha"] * 100:.1f}%)
  are withheld. {mapped_v2_curves} of
  {mix["ws4_curves"]["n_curves"]} WS4 curves ({mapped_v2_curves / mix["ws4_curves"]["n_curves"] * 100:.1f}%)
  contain v2 area, and {mapped_v2_area / mapped_mix["area_ha"] * 100:.1f}% of
  WS4-mapped area is v2.
- National holdout gate: `failed` (v2 was not validated against the national
  holdout for this use).
- BC core / ON fallback is present in the v2 cells and is flagged, not
  resolved. v1 is only an `experimental_no_fit` reference, never a production
  curve or valid fallback.

## 2. Dataset build

- Parent v1 dataset (read-only, `experimental_no_fit`): `{dataset_summary["parent_v1_dataset"]}`.
- Diagnostic dataset: `{dataset_summary["target_dataset"]}`.
- WS4 curves: {dataset_summary["operational_curves"]["ws4_curves_in_dataset"]}
  total, {dataset_summary["operational_curves"]["ws4_curves_mapped"]} mapped
  to {dataset_summary["operational_curves"]["models_mapped"]} models. Curve 1
  is unreferenced and copied unchanged from v1.
- Operational cells: {dataset_summary["operational_curves"]["operational_cell_curves"]:,}
  total, {dataset_summary["operational_curves"]["ws4_mapped_cell_curves"]:,}
  attached to WS4 curves.
- Aggregation: area-weighted mean of selected cell volumes by model, then
  mapped to `curve_id`.
- Ages: 0 = 0 for mapped curves, 1-200 = selected operational/raw volume,
  201-600 = age-200 value held flat.
- V100 delta vs raw RSYC (primary): max {v100_raw["max_abs_delta_m3_ha"]:.6f} m3/ha,
  mean {v100_raw["mean_abs_delta_m3_ha"]:.6f} m3/ha, median
  {v100_raw["median_abs_delta_m3_ha"]:.6f} m3/ha.
  {v100_raw["curves_over_0_01_m3_ha"]} of {v100_raw["n_curves"]} curves
  exceed the old 0.01 m3/ha reference tolerance. V100 is **not preserved**.
- V100 delta vs experimental v1: max {v100_v1["max_abs_delta_m3_ha"]:.6f} m3/ha,
  mean {v100_v1["mean_abs_delta_m3_ha"]:.6f} m3/ha. This is retained only as
  an experimental reference.
- Flags on WS4-mapped cells: regression
  {flags["regression_rows"]:,} rows / {flags["regression_area_share"] * 100:.1f}%
  area; no-level {flags["no_level_rows"]:,} rows;
  SCANFI-unsupported {flags["unsupported_rows"]:,} rows. These are replaced by
  raw RSYC, not by v1.

{mix_table}

## 3. Sustainable 119 Mm3/yr

{sustainable_table}

Annual harvest by province (100-year achieved and chain-scaled 119 Mm3 basis):

{province_table}

## 4. Operable 119 Mm3/yr

{operable_table}

The operable landbase reuses the unchanged `screen_core30` mask:
{operable_summary["schedule"]["operable_mask_blocks"]:,} blocks,
{operable_summary["schedule"]["operable_mask_area_ha"] / 1e6:.3f} Mha. It is an
area-share proxy, not a legal THLB, slope screen, or road/tenure overlay. No
target is forced.

## 5. Chain totals and product shares

{chain_table}

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` and the residue intensities use the same harvest denominator.
The primary sustainable basis is the achieved 100-year average scaled to the
frozen 118,977,339.1 m3/yr control. The operable primary basis is the first
period annual average.

## 6. OSeCAN outputs

- Sustainable: frozen v5.1 {osecan_s["frozen_matches"]}/21; 119m primary
  {osecan_s["cases"]["119m"]["primary_matches"]}/7, achieved
  {osecan_s["cases"]["119m"]["secondary_matches"]}/7; official OSeCAN
  unchanged `{osecan_s["official_unchanged"]}`.
- Operable: frozen v5.1 {osecan_o["frozen_matches"]}/21; 119m primary
  {osecan_o["cases"]["119m"]["primary_matches"]}/7, achieved
  {osecan_o["cases"]["119m"]["secondary_matches"]}/7; official OSeCAN
  unchanged `{osecan_o["official_unchanged"]}`.

{osecan_table}

{tier_table}

## 7. Integrity evidence

{checks_lines}

- Official OSeCAN: {validations.get("official_osecan_file_count")} files,
  SHA-256 `{validations.get("official_osecan_tree_sha256")}`.
- Frozen chain v5.1 unchanged:
  `{validations.get("chain_v51_unchanged")}`.
- v1 dataset byte-identical: `{validations.get("v1_dataset_unchanged")}`.
- Unexpected deletions: `{validations.get("no_unexpected_deletions")}`.

## 8. Caveats

- Diagnostic only. The v2 operational curve set is not a validated national
  yield, and the national holdout gate failed.
- The 47.7% / ~51% diagnostic basis is retained as supplied; the exact rebuilt
  shares are reported in section 1.
- BC core and ON fallback are mixed in the curve set; they are not a
  province-specific validation.
- V100 changes by design. No V100 preservation claim is made.
- The operable case is a share-based proxy, not legal THLB.
- Official OSeCAN, chain v5.1, and the v1 dataset are unchanged.
"""


def build(
    *,
    dataset: Path = DEFAULT_DATASET,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    doc_path: Path = DOC_PATH,
    reuse_cases: bool = False,
) -> dict[str, Any]:
    """Run the 119 Mm3 sustainable and operable v2 diagnostic cases."""
    if not dataset.is_dir():
        raise Ws4V2Operational119mError(f"v2 dataset is missing: {dataset}")
    dataset = dataset.resolve()
    output_root = output_root.resolve()
    d_before = base.assert_no_unexpected_deletions()
    v1_before = v2_dataset._v1_snapshot()
    chain_v51_before = _tree_state(chain.CHAIN_V51_DIR)
    osecan_before = _tree_state(handoff.OSECAN_DIR)
    if osecan_before["file_count"] != handoff.EXPECTED_OSECAN_FILE_COUNT:
        raise Ws4V2Operational119mError("official OSeCAN file count changed")
    if osecan_before["tree_sha256"] != handoff.EXPECTED_OSECAN_TREE_SHA256:
        raise Ws4V2Operational119mError("official OSeCAN tree hash changed")

    dataset_summary = _dataset_build_summary(dataset)
    curve_checks = _validate_curves(dataset)
    validate_text = base.run_ws4_validate(dataset)
    if "valid" not in validate_text.lower():
        raise Ws4V2Operational119mError(
            f"WS4 validate did not report a valid dataset: {validate_text}"
        )
    cases.EXPECTED_REFERENCE["119m"] = EXPECTED_REFERENCE_119M
    sustainable_spec = _sustainable_spec(dataset, output_root)
    operable_spec = _operable_spec(
        dataset,
        output_root,
        sustainable_spec.chain_dir / "summary.json",
    )
    if reuse_cases:
        estate_curve_count = v2_dataset.EXPECTED_WS4_CURVES
        sustainable = _read_json(sustainable_spec.chain_dir / "summary.json")
        operable_summary = _read_json(operable_spec.chain_dir / "summary.json")
        sustainable_schedule = None
        _assert_no_under_rotation(sustainable_spec)
        _assert_no_under_rotation(operable_spec)
    else:
        estate = base.load_estate(dataset)
        if estate.curve_ids.size != v2_dataset.EXPECTED_WS4_CURVES:
            raise Ws4V2Operational119mError("estate does not contain 719 curves")
        estate_curve_count = int(estate.curve_ids.size)
        rotation_table = base.compute_rotation_table(
            estate.curve_ids, estate.curve_matrix
        )
        _ = rotation_table
        sustainable, sustainable_schedule = _run_sustainable_case(
            sustainable_spec, estate
        )
        _assert_no_under_rotation(sustainable_spec)
        mask, mask_summary = _load_operable_mask(V1_MASK_DIR, estate)
        operable_summary = _run_operable_case(
            operable_spec, estate, mask, mask_summary, validate_text
        )
        _assert_no_under_rotation(operable_spec)

    osecan_root = output_root / "osecan"
    sustainable_osecan_summary = sustainable_osecan.build(
        case_specs=(sustainable_spec,),
        case_dirs={sustainable_spec.key: sustainable_spec.chain_dir},
        output_dir=osecan_root / "sustainable",
        require_case_tier_match=False,
    )
    operable_osecan_summary = operable_osecan.build(
        case_specs=(operable_spec,),
        case_dirs={operable_spec.key: operable_spec.chain_dir},
        output_dir=osecan_root / "operable",
    )

    v1_sustainable = _read_json(V1_CASES_ROOT / "sustainable/119m/summary.json")
    v1_operable = _read_json(V1_CASES_ROOT / "operable/119m/summary.json")
    schedule_rows = _schedule_comparison(
        v1_sustainable,
        sustainable,
        "sustainable",
        v1_selected=V1_SUSTAINABLE_SELECTED,
        v2_selected=sustainable_spec.output_dir / "selected_blocks.csv",
    ) + _schedule_comparison(
        v1_operable,
        operable_summary,
        "operable",
        v1_selected=V1_OPERABLE_SELECTED,
        v2_selected=operable_spec.output_dir / "selected_blocks.csv",
    )
    province_rows = _province_comparison(
        V1_CASES_ROOT / "sustainable/119m/sustainable_harvest_by_province.csv",
        sustainable_spec.chain_dir / "sustainable_harvest_by_province.csv",
        "sustainable",
    ) + _province_comparison(
        V1_CASES_ROOT / "operable/119m/sustainable_harvest_by_province.csv",
        operable_spec.chain_dir / "sustainable_harvest_by_province.csv",
        "operable",
    )
    chain_rows = _chain_comparison(
        V1_CASES_ROOT / "sustainable/119m", sustainable_spec.chain_dir, "sustainable"
    ) + _chain_comparison(
        V1_CASES_ROOT / "operable/119m", operable_spec.chain_dir, "operable"
    )
    osecan_rows = _osecan_comparison(
        V1_CASES_ROOT / "osecan/sustainable",
        osecan_root / "sustainable",
        "sustainable",
    ) + _osecan_comparison(
        V1_CASES_ROOT / "osecan/operable",
        osecan_root / "operable",
        "operable",
    )
    osecan_tier_rows = _osecan_tier_comparison(
        V1_CASES_ROOT / "osecan/sustainable",
        osecan_root / "sustainable",
        "sustainable",
    ) + _osecan_tier_comparison(
        V1_CASES_ROOT / "osecan/operable",
        osecan_root / "operable",
        "operable",
    )

    output_root.mkdir(parents=True, exist_ok=True)
    _write_csv(
        output_root / "comparison_schedule_119m_v1_v2.csv",
        [
            "section",
            "metric",
            "unit",
            "v1_value",
            "v2_value",
            "delta",
            "delta_pct",
        ],
        schedule_rows,
    )
    _write_csv(
        output_root / "comparison_harvest_by_province_119m_v1_v2.csv",
        [
            "section",
            "province",
            "metric",
            "unit",
            "v1_value",
            "v2_value",
            "delta",
            "delta_pct",
        ],
        province_rows,
    )
    _write_csv(
        output_root / "comparison_chain_119m_v1_v2.csv",
        [
            "section",
            "basis",
            "metric",
            "unit",
            "v1_value",
            "v2_value",
            "delta",
            "delta_pct",
        ],
        chain_rows,
    )
    _write_csv(
        output_root / "comparison_osecan_119m_v1_v2.csv",
        [
            "section",
            "case_key",
            "basis",
            "stream",
            "availability_case",
            "metric",
            "unit",
            "v1_value",
            "v2_value",
            "delta",
            "delta_pct",
        ],
        osecan_rows,
    )
    _write_csv(
        output_root / "comparison_osecan_tiers_119m_v1_v2.csv",
        [
            "section",
            "stream",
            "availability_case",
            "metric",
            "unit",
            "v1_value",
            "v2_value",
            "delta",
            "delta_pct",
        ],
        osecan_tier_rows,
    )

    v1_after = v2_dataset._v1_snapshot()
    v1_unchanged = v1_before == v1_after
    if not v1_unchanged:
        changed = sorted(
            key for key in v1_before if v1_before.get(key) != v1_after.get(key)
        )
        raise Ws4V2Operational119mError(
            "v1 dataset changed during the v2 run: " + ", ".join(changed)
        )
    chain_v51_after = _tree_state(chain.CHAIN_V51_DIR)
    osecan_after = _tree_state(handoff.OSECAN_DIR)
    if chain_v51_before != chain_v51_after:
        raise Ws4V2Operational119mError("frozen chain v5.1 tree changed")
    if osecan_before != osecan_after:
        raise Ws4V2Operational119mError("official OSeCAN tree changed")
    if osecan_after["file_count"] != handoff.EXPECTED_OSECAN_FILE_COUNT:
        raise Ws4V2Operational119mError("official OSeCAN file count is not 146")
    if osecan_after["tree_sha256"] != handoff.EXPECTED_OSECAN_TREE_SHA256:
        raise Ws4V2Operational119mError("official OSeCAN tree hash changed")

    validations = {
        "ws4_validate": validate_text,
        "curve_checks": curve_checks,
        "estate_curve_count": int(estate_curve_count),
        "v1_dataset_unchanged": True,
        "chain_v51_unchanged": True,
        "official_osecan_unchanged": True,
        "official_osecan_file_count": osecan_after["file_count"],
        "official_osecan_tree_sha256": osecan_after["tree_sha256"],
        "no_unexpected_deletions": bool(
            d_before["no_unexpected_deletions"]
            and base.assert_no_unexpected_deletions()["no_unexpected_deletions"]
        ),
    }
    summary: dict[str, Any] = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": "diagnostic",
        "title": "WS4 119 Mm3 sustainable and operable cases on v2 operational curves",
        "labels": LABELS,
        "source_commit": V2_SOURCE_COMMIT,
        "dataset": {
            "path": _relative(dataset),
            "build_summary": _relative(dataset.parent / "build_summary.json"),
            "checks": curve_checks,
            "v100_delta": dataset_summary["v100_delta"],
            "mix": dataset_summary["mix"],
            "flags": dataset_summary["flags"],
        },
        "sustainable": {
            "chain_dir": _relative(sustainable_spec.chain_dir),
            "schedule_dir": _relative(sustainable_spec.output_dir),
            "target": sustainable["target"],
            "schedule": sustainable["schedule"],
            "harvest": sustainable["harvest"],
            "chain": sustainable["chain"],
            "validation": {
                "sustained": sustainable["schedule"]["sustained"],
                "period_shortfall_m3": sustainable["schedule"]["period_shortfall_m3"],
            },
        },
        "operable": {
            "chain_dir": _relative(operable_spec.chain_dir),
            "schedule_dir": _relative(operable_spec.output_dir),
            "target": operable_summary["target"],
            "schedule": operable_summary["schedule"],
            "harvest": operable_summary["harvest"],
            "chain": operable_summary["chain"],
            "max_sustainable": operable_summary["max_sustainable"],
            "validation": {
                "sustained": operable_summary["schedule"]["sustained"],
                "period_shortfall_m3": operable_summary["schedule"][
                    "period_shortfall_m3"
                ],
            },
        },
        "osecan": {
            "sustainable": {
                "dir": _relative(osecan_root / "sustainable"),
                "status": sustainable_osecan_summary["status"],
                "frozen_matches": sustainable_osecan_summary["frozen_matches"],
                "cases": {
                    key: {
                        "primary_matches": value["primary_matches"],
                        "secondary_matches": value["secondary_matches"],
                        "positions": value["positions"],
                    }
                    for key, value in sustainable_osecan_summary["cases"].items()
                },
                "official_unchanged": sustainable_osecan_summary["official_unchanged"],
            },
            "operable": {
                "dir": _relative(osecan_root / "operable"),
                "status": operable_osecan_summary["status"],
                "frozen_matches": operable_osecan_summary["frozen_matches"],
                "cases": {
                    key: {
                        "primary_matches": value["primary_matches"],
                        "secondary_matches": value["secondary_matches"],
                        "positions": value["positions"],
                    }
                    for key, value in operable_osecan_summary["cases"].items()
                },
                "official_unchanged": operable_osecan_summary["official_unchanged"],
            },
        },
        "comparisons": {
            "schedule": _relative(output_root / "comparison_schedule_119m_v1_v2.csv"),
            "province": _relative(
                output_root / "comparison_harvest_by_province_119m_v1_v2.csv"
            ),
            "chain": _relative(output_root / "comparison_chain_119m_v1_v2.csv"),
            "osecan": _relative(output_root / "comparison_osecan_119m_v1_v2.csv"),
            "osecan_tiers": _relative(
                output_root / "comparison_osecan_tiers_119m_v1_v2.csv"
            ),
        },
        "validations": validations,
        "v1_dataset_path": _relative(V1_DATASET),
        "v1_hashes_before": v1_before,
        "v1_hashes_after": v1_after,
        "chain_v51_state": chain_v51_after,
        "official_osecan_state": osecan_after,
        "d_status": base.assert_no_unexpected_deletions(),
    }
    _write_json(output_root / "summary.json", summary)
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_text(
        _report(
            dataset_summary=dataset_summary,
            sustainable=sustainable,
            operable_summary=operable_summary,
            schedule_rows=schedule_rows,
            province_rows=province_rows,
            chain_rows=chain_rows,
            osecan_rows=osecan_rows,
            osecan_tier_rows=osecan_tier_rows,
            validations=validations,
            osecan=summary["osecan"],
        ),
        encoding="utf-8",
    )
    _ = sustainable_schedule
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run only the 119 Mm3 sustainable and operable WS4 cases on the "
            "v2 operational diagnostic dataset"
        )
    )
    parser.add_argument(
        "--dataset", type=Path, default=DEFAULT_DATASET, help="v2 dataset directory"
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help="output root under tmp/ws4_v2_operational",
    )
    parser.add_argument(
        "--doc",
        type=Path,
        default=DOC_PATH,
        help="markdown report path",
    )
    parser.add_argument(
        "--reuse-cases",
        action="store_true",
        help="reuse existing case schedules and rerun only OSeCAN/comparisons",
    )
    args = parser.parse_args()
    summary = build(
        dataset=args.dataset,
        output_root=args.output_root,
        doc_path=args.doc,
        reuse_cases=args.reuse_cases,
    )
    print(
        json.dumps(
            {
                "status": summary["status"],
                "sustainable": summary["sustainable"]["schedule"],
                "operable": summary["operable"]["schedule"],
                "validations": summary["validations"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
