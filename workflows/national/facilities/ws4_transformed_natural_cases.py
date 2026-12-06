"""Rerun the WS4 sustainable and operable cases on natural-only curves.

This is the corrected feed after the managed-basis artifact diagnosis.  It uses
``scanfi-national-990m-transformed-natural`` for every track, runs the unchanged
100/119/150 Mm3/yr sustainable scheduler and the unchanged ``screen_core30``
operable proxy, and rebuilds the frozen-v5.1 chain and OSeCAN handoff for all
three cases.

All outputs are model estimates.  They are not AACs, policy supply, legal THLB,
investment cases, official OSeCAN changes, or national claims.  The old
managed-basis artifacts are retained and labelled, never deleted.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from workflows.national.facilities import ws4_chain_119m as chain
from workflows.national.facilities import ws4_operable_cases as operable
from workflows.national.facilities import ws4_operable_cases_osecan as operable_osecan
from workflows.national.facilities import ws4_sustainable_119m as base
from workflows.national.facilities import ws4_sustainable_cases as cases
from workflows.national.facilities import (
    ws4_sustainable_cases_osecan as sustainable_osecan,
)
from workflows.national.facilities import (
    ws4_transformed_natural_dataset as natural_dataset,
)

REPO_ROOT = base.REPO_ROOT
DATA_ROOT = base.DATA_ROOT
NATURAL_ROOT = natural_dataset.NATURAL_ROOT
DATASET_DIR = natural_dataset.NATURAL_DATASET
OPERABLE_MASK_DIR = NATURAL_ROOT / "operable-mask"
CASES_ROOT = DATA_ROOT / "derived/national/facilities/ws4_transformed_natural_cases"
SUSTAINABLE_CHAIN_ROOT = CASES_ROOT / "sustainable"
OPERABLE_CHAIN_ROOT = CASES_ROOT / "operable"
OSECAN_ROOT = CASES_ROOT / "osecan"

ORIGINAL_DATASET = DATA_ROOT / "derived/ws4/scanfi-national-990m/dataset"
ORIGINAL_SUSTAINABLE_CASES = (
    DATA_ROOT / "derived/national/facilities/ws4_sustainable_cases"
)
ORIGINAL_SUSTAINABLE_119 = (
    DATA_ROOT / "derived/national/facilities/ws4_sustainable_119m"
)
ORIGINAL_OPERABLE_CASES = DATA_ROOT / "derived/national/facilities/ws4_operable_cases"
ORIGINAL_OPERABLE_MASK = DATA_ROOT / "derived/ws4/operable-mask"
MANAGED_BASIS_CASES = DATA_ROOT / "derived/national/facilities/ws4_transformed_cases"
MANAGED_BASIS_119 = DATA_ROOT / "derived/national/facilities/ws4_transformed_119m"
NATURAL_METADATA = natural_dataset.NATURAL_METADATA
RSYC_LIBRARY = natural_dataset.base.RSYC_LIBRARY

ARTIFACT = "ws4_transformed_natural_cases"
ARTIFACT_VERSION = "1.0.0"
ARTIFACT_TITLE = (
    "Sustainable 100/119/150 Mm3/yr and operable WS4 cases on natural-only "
    "RSYC curves"
)
REPORT_NAME = "WS4_TRANSFORMED_NATURAL_CASES.md"

TARGET_100M = 100_000_000.1
TARGET_119M = 118_977_339.1
TARGET_150M = 150_000_000.2

LABELS: dict[str, bool] = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "ws4_derived": True,
    "sustainable_schedule": True,
    "transformed_curves": True,
    "natural_5param_only": True,
    "managed_basis_quarantined": True,
    "official_osecan_changed": False,
    "chain_v51_unchanged": True,
}
ROW_LABELS: dict[str, str] = {
    key: "true" if value else "false" for key, value in LABELS.items()
}
OPERABLE_LABELS: dict[str, str] = {
    "share_based_operable_proxy": "true",
    "legal_thlb": "false",
    "slope_screen": "false",
}

EXPECTED_FLOOR: dict[str, float] = {"conifer": 1.25, "deciduous": 1.75}

# The shared 100/150 reference guard does not include the 119 Mm3 row.  These
# are the frozen v5.1 119 Mm3 values, used only as an independent guard on the
# scenario-summary read, not as the comparison values themselves.
cases.EXPECTED_REFERENCE["119m"] = (
    ("solid_product_m3", 37_673_626.76106759, 1_000.0),
    ("pulp_product_odt", 12_066_311.269557, 1_000.0),
    ("process_residue_pj", 498.75091692, 0.001),
    ("harvest_residue_gross_pj", 444.410766076, 0.001),
    ("harvest_residue_recoverable_r060_pj", 266.646459646, 0.001),
    ("total_residue_gross_pj", 943.161682997, 0.001),
)


class Ws4TransformedNaturalCasesError(RuntimeError):
    """Raised when a natural-only case or handoff fails a guardrail."""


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


def _target_by_key() -> dict[str, float]:
    return {"100m": TARGET_100M, "119m": TARGET_119M, "150m": TARGET_150M}


def _sustainable_specs() -> tuple[cases.CaseSpec, ...]:
    targets = _target_by_key()
    return tuple(
        cases.CaseSpec(
            key=key,
            target_annual_m3=targets[key],
            primary_basis=f"sustainable_{key}",
            control_csv=(
                DATA_ROOT
                / "derived/national/harvest_basis/provincial_allocation"
                / f"{key}.csv"
            ),
            output_dir=NATURAL_ROOT / f"sustainable-{key}",
            chain_dir=SUSTAINABLE_CHAIN_ROOT / key,
            artifact=f"ws4_transformed_natural_sustainable_{key}",
            artifact_title=(
                f"Sustainable {key.replace('m', ' Mm3/yr')} WS4 schedule and "
                "chain on natural-only RSYC curves"
            ),
            report_name=f"WS4_TRANSFORMED_NATURAL_SUSTAINABLE_{key.upper()}.md",
            dataset_dir=DATASET_DIR,
        )
        for key in ("100m", "119m", "150m")
    )


def _operable_specs() -> tuple[operable.OperableCaseSpec, ...]:
    targets = _target_by_key()
    return tuple(
        operable.OperableCaseSpec(
            key=key,
            target_annual_m3=targets[key],
            primary_basis=f"operable_{key}",
            control_csv=(
                DATA_ROOT
                / "derived/national/harvest_basis/provincial_allocation"
                / f"{key}.csv"
            ),
            output_dir=NATURAL_ROOT / f"operable-{key}",
            chain_dir=OPERABLE_CHAIN_ROOT / key,
            artifact=f"ws4_transformed_natural_operable_{key}",
            artifact_title=(
                f"Sustainable operable {key.replace('m', ' Mm3/yr')} WS4 "
                "schedule and chain on natural-only RSYC curves"
            ),
            report_name=f"WS4_TRANSFORMED_NATURAL_OPERABLE_{key.upper()}.md",
            dataset_dir=DATASET_DIR,
            mask_dir=OPERABLE_MASK_DIR,
            full_forest_summary=SUSTAINABLE_CHAIN_ROOT / key / "summary.json",
        )
        for key in ("100m", "119m", "150m")
    )


SUSTAINABLE_SPECS = _sustainable_specs()
OPERABLE_SPECS = _operable_specs()
SUSTAINABLE_BY_KEY = {spec.key: spec for spec in SUSTAINABLE_SPECS}
OPERABLE_BY_KEY = {spec.key: spec for spec in OPERABLE_SPECS}
SECONDARY_BASIS = cases.SECONDARY_BASIS


def _label_text() -> str:
    labels = ROW_LABELS
    return (
        f"`model_estimate={labels['model_estimate']}`, "
        f"`observed={labels['observed']}`, "
        f"`policy_grade={labels['policy_grade']}`, "
        f"`national_claim={labels['national_claim']}`, "
        f"`ws4_derived={labels['ws4_derived']}`, "
        f"`sustainable_schedule={labels['sustainable_schedule']}`, "
        f"`transformed_curves={labels['transformed_curves']}`, "
        f"`natural_5param_only={labels['natural_5param_only']}`, "
        f"`managed_basis_quarantined={labels['managed_basis_quarantined']}`, "
        f"`official_osecan_changed={labels['official_osecan_changed']}`, "
        f"`chain_v51_unchanged={labels['chain_v51_unchanged']}`."
    )


def _add_natural_labels(payload: Any) -> None:
    if isinstance(payload, dict):
        if "model_estimate" in payload:
            payload["transformed_curves"] = True
            payload["natural_5param_only"] = True
            payload["managed_basis_quarantined"] = True
        for value in payload.values():
            _add_natural_labels(value)
    elif isinstance(payload, list):
        for value in payload:
            _add_natural_labels(value)


def _relabel_report(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    replacement = f"**Labels:** {_label_text()}\n\n"
    updated, count = re.subn(
        r"\*\*Labels:\*\*.*?\n\n", replacement, text, count=1, flags=re.DOTALL
    )
    if count != 1:
        raise Ws4TransformedNaturalCasesError(f"report label block is missing in {path}")
    path.write_text(updated, encoding="utf-8")


def _finalize_case(
    spec: cases.CaseSpec | operable.OperableCaseSpec,
    summary: dict[str, Any],
    mask_summary: Mapping[str, Any] | None = None,
) -> None:
    for path in sorted(spec.chain_dir.glob("*.csv")):
        frame = pd.read_csv(path)
        for column, value in ROW_LABELS.items():
            frame[column] = value
        if isinstance(spec, operable.OperableCaseSpec):
            for column, value in OPERABLE_LABELS.items():
                frame[column] = value
        frame.to_csv(path, index=False, lineterminator="\n")
    _add_natural_labels(summary)
    summary["labels"] = {**summary.get("labels", {}), **LABELS}
    summary["chain_files"] = {
        name: _sha256(spec.chain_dir / name)
        for name in (
            "sustainable_harvest_by_province.csv",
            "sustainable_product_chain.csv",
            "comparison_vs_v51.csv",
        )
    }
    _write_json(spec.chain_dir / "summary.json", summary)
    _relabel_report(spec.chain_dir / spec.report_name)
    if isinstance(spec, operable.OperableCaseSpec):
        if mask_summary is None:
            raise Ws4TransformedNaturalCasesError(
                "operable case finalization requires the mask summary"
            )
        operable._write_case_manifest(spec, summary, mask_summary)
    else:
        cases._write_case_manifest(spec, summary)


def _mask_summary() -> dict[str, Any]:
    return _read_json(OPERABLE_MASK_DIR / "mask_summary.json")


def _assert_mask_matches_original() -> None:
    original = pd.read_parquet(
        ORIGINAL_OPERABLE_MASK / "operable_mask.parquet",
        columns=["block_id", "operable_block"],
    ).sort_values("block_id", kind="mergesort")
    natural = pd.read_parquet(
        OPERABLE_MASK_DIR / "operable_mask.parquet",
        columns=["block_id", "operable_block"],
    ).sort_values("block_id", kind="mergesort")
    if not np.array_equal(
        original["block_id"].to_numpy(dtype=np.int64),
        natural["block_id"].to_numpy(dtype=np.int64),
    ):
        raise Ws4TransformedNaturalCasesError(
            "natural operable mask block ids differ from the original mask"
        )
    if not np.array_equal(
        original["operable_block"].to_numpy(dtype=bool),
        natural["operable_block"].to_numpy(dtype=bool),
    ):
        raise Ws4TransformedNaturalCasesError(
            "natural operable mask flags differ from the original mask"
        )


def _relabel_osecan_tree(root: Path) -> dict[str, Any]:
    for path in sorted(root.rglob("*.csv")):
        frame = pd.read_csv(path)
        for column, value in ROW_LABELS.items():
            frame[column] = value
        frame.to_csv(path, index=False, lineterminator="\n")
    summary_path = root / "summary.json"
    summary = _read_json(summary_path)
    _add_natural_labels(summary)
    summary["labels"] = {**summary.get("labels", {}), **LABELS}
    _write_json(summary_path, summary)
    report = next(root.glob("FORESTRY_OSECAN_HANDOFF_*.md"))
    _relabel_report(report)
    manifest_path = root / "manifest.json"
    if manifest_path.is_file():
        manifest = _read_json(manifest_path)
        manifest["labels"] = {**manifest.get("labels", {}), **LABELS}
        manifest["outputs"] = {
            path.name: {"bytes": path.stat().st_size, "sha256": _sha256(path)}
            for path in sorted(root.iterdir())
            if path.is_file() and path.name != "manifest.json"
        }
        _write_json(manifest_path, manifest)
    return summary


def _rotation_area_weighted_mean(selected_path: Path) -> float:
    selected = pd.read_csv(selected_path)
    return float(
        np.average(
            selected["rotation_years"].to_numpy(dtype=float),
            weights=selected["area_ha"].to_numpy(dtype=float),
        )
    )


# ---------------------------------------------------------------------------
# CMAI diagnostics
# ---------------------------------------------------------------------------


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    order = np.argsort(values, kind="mergesort")
    sorted_values = values[order]
    sorted_weights = weights[order]
    cumulative = np.cumsum(sorted_weights)
    cutoff = 0.5 * float(np.sum(sorted_weights))
    index = int(np.searchsorted(cumulative, cutoff, side="left"))
    return float(sorted_values[min(index, sorted_values.size - 1)])


def _distribution(
    frame: pd.DataFrame,
    *,
    subset: str,
    broad_group: str,
    weighted: bool,
) -> dict[str, Any]:
    if frame.empty:
        raise Ws4TransformedNaturalCasesError(
            f"CMAI subset {subset}/{broad_group} is empty"
        )
    values = frame["cmai_transformed"].to_numpy(dtype=float)
    ages = frame["cmai_age_transformed"].to_numpy(dtype=float)
    raw_values = frame["cmai_raw"].to_numpy(dtype=float)
    raw_ages = frame["cmai_age_raw"].to_numpy(dtype=float)
    weights = frame["area_ha"].to_numpy(dtype=float)
    if weighted:
        cmai = _weighted_median(values, weights)
        cmai_mean = float(np.average(values, weights=weights))
        age = _weighted_median(ages, weights)
        raw = _weighted_median(raw_values, weights)
        raw_age = _weighted_median(raw_ages, weights)
    else:
        cmai = float(np.median(values))
        cmai_mean = float(np.mean(values))
        age = float(np.median(ages))
        raw = float(np.median(raw_values))
        raw_age = float(np.median(raw_ages))
    floor = EXPECTED_FLOOR[broad_group]
    return {
        "subset": subset,
        "broad_group": broad_group,
        "weighted": weighted,
        "n": len(frame),
        "area_ha": float(np.sum(weights)),
        "cmai_median": cmai,
        "cmai_mean": cmai_mean,
        "cmai_age_median": age,
        "cmai_raw_median": raw,
        "cmai_raw_age_median": raw_age,
        "expected_floor": floor,
        "share_at_or_above_floor": float(np.mean(values >= floor)),
        "raw_share_at_or_above_floor": float(np.mean(raw_values >= floor)),
        "cmai_p25": float(np.percentile(values, 25)),
        "cmai_p75": float(np.percentile(values, 75)),
        "cmai_age_p25": float(np.percentile(ages, 25)),
        "cmai_age_p75": float(np.percentile(ages, 75)),
    }


def _cmai_rows() -> list[dict[str, Any]]:
    metadata = pd.read_csv(NATURAL_METADATA)
    inputs = natural_dataset._load_inputs()
    areas = inputs.weights.rename("area_ha").reset_index()
    areas.columns = ["curve_uid", "area_ha"]
    merged = metadata.merge(
        areas,
        on="curve_uid",
        how="left",
        validate="one_to_one",
    )
    if merged["area_ha"].isna().any():
        raise Ws4TransformedNaturalCasesError("natural curve area weight is missing")
    rows: list[dict[str, Any]] = []
    for broad_group, group in merged.groupby("broad_group"):
        rows.append(
            _distribution(
                group,
                subset="overall",
                broad_group=broad_group,
                weighted=False,
            )
        )
        rows.append(
            _distribution(
                group,
                subset="area_weighted",
                broad_group=broad_group,
                weighted=True,
            )
        )
        bc = group[group["province"] == "BC"]
        if not bc.empty:
            rows.append(
                _distribution(
                    bc,
                    subset="bc",
                    broad_group=broad_group,
                    weighted=False,
                )
            )
        productive = group[group["cmai_raw"] >= EXPECTED_FLOOR[broad_group]]
        if not productive.empty:
            rows.append(
                _distribution(
                    productive,
                    subset="productive_raw",
                    broad_group=broad_group,
                    weighted=False,
                )
            )
            rows.append(
                _distribution(
                    productive,
                    subset="productive_raw_area_weighted",
                    broad_group=broad_group,
                    weighted=True,
                )
            )
        for label, quantile in (
            ("productive_v100_q50", 0.50),
            ("productive_v100_q75", 0.75),
        ):
            threshold = float(group["raw_v100"].quantile(quantile))
            productive_v100 = group[group["raw_v100"] >= threshold]
            if productive_v100.empty:
                continue
            rows.append(
                _distribution(
                    productive_v100,
                    subset=label,
                    broad_group=broad_group,
                    weighted=False,
                )
            )
            rows.append(
                _distribution(
                    productive_v100,
                    subset=f"{label}_area_weighted",
                    broad_group=broad_group,
                    weighted=True,
                )
            )
    # WS4 model-level natural curves (718 models, forest-area weighted).
    inputs = natural_dataset._load_inputs()
    model_curves = natural_dataset.base.build_model_curves(
        transformed_curves=natural_dataset.NATURAL_CURVES,
        inputs=inputs,
    )
    model_area = inputs.weights.groupby(inputs.metadata["model_id"]).sum()
    model_rows: list[dict[str, Any]] = []
    ages = np.arange(1, model_curves.shape[1] + 1, dtype=float)
    for model_id, volumes in model_curves.iterrows():
        cmai = volumes.to_numpy(dtype=float) / ages
        index = int(np.argmax(cmai))
        model_rows.append(
            {
                "model_id": model_id,
                "area_ha": float(model_area.loc[model_id]),
                "cmai_transformed": float(cmai[index]),
                "cmai_age_transformed": float(ages[index]),
                "cmai_raw": float("nan"),
                "cmai_age_raw": float("nan"),
            }
        )
    model_frame = pd.DataFrame(model_rows)
    weights = model_frame["area_ha"].to_numpy(dtype=float)
    values = model_frame["cmai_transformed"].to_numpy(dtype=float)
    ages_used = model_frame["cmai_age_transformed"].to_numpy(dtype=float)
    rows.append(
        {
            "subset": "ws4_model_area_weighted",
            "broad_group": "all",
            "weighted": True,
            "n": len(model_frame),
            "area_ha": float(np.sum(weights)),
            "cmai_median": _weighted_median(values, weights),
            "cmai_mean": float(np.average(values, weights=weights)),
            "cmai_age_median": _weighted_median(ages_used, weights),
            "cmai_raw_median": None,
            "cmai_raw_age_median": None,
            "expected_floor": None,
            "share_at_or_above_floor": None,
            "raw_share_at_or_above_floor": None,
            "cmai_p25": float(np.percentile(values, 25)),
            "cmai_p75": float(np.percentile(values, 75)),
            "cmai_age_p25": float(np.percentile(ages_used, 25)),
            "cmai_age_p75": float(np.percentile(ages_used, 75)),
        }
    )
    return rows


# ---------------------------------------------------------------------------
# Comparisons
# ---------------------------------------------------------------------------


def _apply_119_scaled_basis(
    spec: cases.CaseSpec, summary: dict[str, Any]
) -> None:
    """Align the 119 Mm3 chain with the established scaled 100-year basis.

    The 119 Mm3 case is a fixed-volume comparison against frozen v5.1, so the
    chain applies the frozen coefficients to the 100-year achieved average
    scaled to exactly 118,977,339.1 m3/yr, as in the prior 119 Mm3 release.
    The schedule itself is unchanged and still reports its own overshoot.
    """
    if spec.key != "119m":
        raise Ws4TransformedNaturalCasesError(
            "the scaled basis is only defined for the 119m case"
        )
    annual_100y = float(summary["harvest"]["annual_mean_m3"])
    if not np.isfinite(annual_100y) or annual_100y <= 0.0:
        raise Ws4TransformedNaturalCasesError("119m achieved harvest is invalid")
    scale = TARGET_119M / annual_100y
    harvest_rows = [dict(row) for row in summary["harvest"]["province"]]
    total_row = dict(summary["harvest"]["national"])
    for row in harvest_rows:
        row["annual_119m_m3"] = float(row["annual_100y_m3"]) * scale
        row["scale_factor"] = scale
    total_row["annual_119m_m3"] = TARGET_119M
    total_row["scale_factor"] = scale
    _write_csv(
        spec.chain_dir / "sustainable_harvest_by_province.csv",
        list(harvest_rows[0].keys()),
        harvest_rows + [total_row],
    )
    summary["harvest"]["province"] = harvest_rows
    summary["harvest"]["national"] = total_row
    summary["harvest"]["annual_mean_m3"] = annual_100y
    summary["harvest"]["first_period_annual_mean_m3"] = float(
        total_row["first_period_annual_m3"]
    )

    frozen = chain._frozen_province_rows(chain.CHAIN_V51_CSV)
    _coefficient_rows, coefficients = chain._coefficient_rows(frozen)
    annual_100y_by_province = {
        str(row["province"]): float(row["annual_100y_m3"]) for row in harvest_rows
    }
    annual_scaled_by_province = {
        province: value * scale
        for province, value in annual_100y_by_province.items()
    }
    province_chain_rows: list[dict[str, Any]] = []
    national_rows: list[dict[str, Any]] = []
    for basis, values, factor in (
        ("sustainable_119m", annual_scaled_by_province, scale),
        (SECONDARY_BASIS, annual_100y_by_province, 1.0),
    ):
        rows, national = chain.build_chain_rows(
            values,
            basis,
            frozen,
            coefficients,
            scale_factor=factor,
        )
        for chain_row in rows + [national]:
            chain_row.update(ROW_LABELS)
            chain_row["sustainable_schedule"] = "true"
        province_chain_rows.extend(rows)
        national_rows.append(national)
    product_fields = [
        "province",
        "geography_level",
        "basis",
        "harvest_m3",
        "scale_factor",
        "coefficient_tier",
        "coefficient_source",
        *[metric for metric, _unit in chain.METRICS],
        *ROW_LABELS.keys(),
    ]
    _write_csv(
        spec.chain_dir / "sustainable_product_chain.csv",
        product_fields,
        province_chain_rows + national_rows,
    )

    reference_totals = cases.load_reference_totals(spec)
    comparison_rows: list[dict[str, Any]] = []
    for metric, unit in chain.METRICS:
        reference = float(reference_totals[metric])
        row: dict[str, Any] = {
            "metric": metric,
            "unit": unit,
            "chain_v51_value": reference,
        }
        for basis in ("sustainable_119m", SECONDARY_BASIS):
            value = float(
                next(
                    national
                    for national in national_rows
                    if national["basis"] == basis
                )[metric]
            )
            delta = value - reference
            row[f"{basis}_value"] = value
            row[f"{basis}_delta"] = delta
            row[f"{basis}_delta_pct"] = delta / reference * 100.0 if reference else 0.0
        row.update(ROW_LABELS)
        comparison_rows.append(row)
    comparison_fields = [
        "metric",
        "unit",
        "chain_v51_value",
        *[
            f"{basis}_{suffix}"
            for basis in ("sustainable_119m", SECONDARY_BASIS)
            for suffix in ("value", "delta", "delta_pct")
        ],
        *ROW_LABELS.keys(),
    ]
    _write_csv(
        spec.chain_dir / "comparison_vs_v51.csv",
        comparison_fields,
        comparison_rows,
    )
    summary["chain"]["basis"] = {
        "bases": ["sustainable_119m", SECONDARY_BASIS],
        "control_total_m3": TARGET_119M,
        "primary": "sustainable_119m",
        "scale_factor": scale,
        "secondary": SECONDARY_BASIS,
        "primary_definition": (
            "100-year achieved annual average scaled to the frozen 119 Mm3 "
            "control, with frozen v5.1 per-province coefficients"
        ),
        "secondary_definition": (
            "unscaled 100-year achieved annual average with frozen v5.1 "
            "per-province coefficients"
        ),
    }
    summary["chain"]["national"] = {
        national["basis"]: national for national in national_rows
    }
    summary["chain"]["comparison"] = comparison_rows
    summary["chain"]["reference"] = {
        "source": _relative(cases.SCENARIO_SUMMARY),
        "scenario": spec.key,
        "values": reference_totals,
    }


def _sustainable_comparison(
    summaries: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spec in SUSTAINABLE_SPECS:
        summary = summaries[spec.key]
        for row in summary["chain"]["comparison"]:
            rows.append(
                {
                    "case": spec.key,
                    "metric": row["metric"],
                    "unit": row["unit"],
                    "chain_v51_value": row["chain_v51_value"],
                    "primary_basis": spec.primary_basis,
                    "primary_value": row[f"{spec.primary_basis}_value"],
                    "primary_delta": row[f"{spec.primary_basis}_delta"],
                    "primary_delta_pct": row[f"{spec.primary_basis}_delta_pct"],
                    "achieved_value": row[f"{SECONDARY_BASIS}_value"],
                    "achieved_delta": row[f"{SECONDARY_BASIS}_delta"],
                    "achieved_delta_pct": row[
                        f"{SECONDARY_BASIS}_delta_pct"
                    ],
                    **ROW_LABELS,
                }
            )
    return rows


def _schedule_metrics(summary: Mapping[str, Any]) -> dict[str, float]:
    schedule = summary["schedule"]
    return {
        "annual_min_m3": float(schedule["annual_min_m3"]),
        "annual_max_m3": float(schedule["annual_max_m3"]),
        "annual_mean_m3": float(schedule["annual_mean_m3"]),
        "annual_cv": float(schedule["annual_cv"]),
        "period_shortfall_m3": float(schedule["period_shortfall_m3"]),
        "selected_blocks": int(schedule["selected_blocks"]),
        "selected_area_ha": float(schedule["selected_area_ha"]),
        "blocks_reharvested": int(schedule["blocks_reharvested"]),
    }


def _managed_basis_summary(key: str) -> dict[str, Any]:
    if key == "119m":
        return _read_json(MANAGED_BASIS_119 / "summary.json")
    return _read_json(MANAGED_BASIS_CASES / "summary.json")["sustainable"][key]


def _managed_basis_selected_path(key: str) -> Path:
    if key == "119m":
        return (
            DATA_ROOT
            / "derived/ws4/scanfi-national-990m-transformed"
            / "sustainable-119m"
            / "selected_blocks.csv"
        )
    return DATA_ROOT / "derived/ws4" / f"sustainable-{key}" / "selected_blocks.csv"


def _original_sustainable_summary(key: str) -> dict[str, Any]:
    if key == "119m":
        return _read_json(ORIGINAL_SUSTAINABLE_119 / "summary.json")
    return _read_json(ORIGINAL_SUSTAINABLE_CASES / key / "summary.json")


def _sustainable_comparisons(
    summaries: Mapping[str, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    managed_rows: list[dict[str, Any]] = []
    original_rows: list[dict[str, Any]] = []
    for spec in SUSTAINABLE_SPECS:
        natural = summaries[spec.key]
        natural_metrics = _schedule_metrics(natural)
        natural_rotation = _rotation_area_weighted_mean(
            spec.output_dir / "selected_blocks.csv"
        )
        managed = _managed_basis_summary(spec.key)
        managed_metrics = _schedule_metrics(managed)
        managed_rotation = _rotation_area_weighted_mean(
            _managed_basis_selected_path(spec.key)
        )
        original = _original_sustainable_summary(spec.key)
        original_metrics = _schedule_metrics(original)
        for metric, unit in (
            ("annual_min_m3", "m3/yr"),
            ("annual_max_m3", "m3/yr"),
            ("annual_mean_m3", "m3/yr"),
            ("annual_cv", "fraction"),
            ("period_shortfall_m3", "m3"),
            ("selected_blocks", "blocks"),
            ("selected_area_ha", "ha"),
            ("blocks_reharvested", "blocks"),
        ):
            managed_rows.append(
                {
                    "case": spec.key,
                    "metric": metric,
                    "unit": unit,
                    "managed_basis_value": managed_metrics[metric],
                    "natural_value": natural_metrics[metric],
                    "delta": natural_metrics[metric] - managed_metrics[metric],
                    "delta_pct": (
                        (
                            natural_metrics[metric] - managed_metrics[metric]
                        )
                        / managed_metrics[metric]
                        * 100.0
                        if managed_metrics[metric]
                        else 0.0
                    ),
                    **ROW_LABELS,
                }
            )
            original_rows.append(
                {
                    "case": spec.key,
                    "metric": metric,
                    "unit": unit,
                    "original_rsyc_value": original_metrics[metric],
                    "natural_value": natural_metrics[metric],
                    "delta": natural_metrics[metric] - original_metrics[metric],
                    "delta_pct": (
                        (
                            natural_metrics[metric] - original_metrics[metric]
                        )
                        / original_metrics[metric]
                        * 100.0
                        if original_metrics[metric]
                        else 0.0
                    ),
                    **ROW_LABELS,
                }
            )
        managed_rows.append(
            {
                "case": spec.key,
                "metric": "mean_rotation_years_area_weighted",
                "unit": "years",
                "managed_basis_value": managed_rotation,
                "natural_value": natural_rotation,
                "delta": natural_rotation - managed_rotation,
                "delta_pct": (
                    (natural_rotation - managed_rotation) / managed_rotation * 100.0
                ),
                **ROW_LABELS,
            }
        )
        original_rotation = _rotation_area_weighted_mean(
            DATA_ROOT / "derived/ws4" / f"sustainable-{spec.key}" / "selected_blocks.csv"
        )
        original_rows.append(
            {
                "case": spec.key,
                "metric": "mean_rotation_years_area_weighted",
                "unit": "years",
                "original_rsyc_value": original_rotation,
                "natural_value": natural_rotation,
                "delta": natural_rotation - original_rotation,
                "delta_pct": (
                    (natural_rotation - original_rotation) / original_rotation * 100.0
                ),
                **ROW_LABELS,
            }
        )
    return managed_rows, original_rows


def _operable_comparisons(
    summaries: Mapping[str, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    managed_artifact = _read_json(MANAGED_BASIS_CASES / "summary.json")
    original_artifact = _read_json(ORIGINAL_OPERABLE_CASES / "summary.json")
    managed_rows: list[dict[str, Any]] = []
    original_rows: list[dict[str, Any]] = []
    for spec in OPERABLE_SPECS:
        natural = summaries[spec.key]
        managed = managed_artifact["operable"][spec.key]
        original = original_artifact["cases"][spec.key]
        for metric, unit in (
            ("annual_min_m3", "m3/yr"),
            ("annual_max_m3", "m3/yr"),
            ("annual_mean_m3", "m3/yr"),
            ("period_shortfall_m3", "m3"),
            ("province_shortfall_m3", "m3"),
            ("selected_blocks", "blocks"),
            ("selected_area_ha", "ha"),
        ):
            natural_value = float(natural["schedule"][metric])
            managed_value = float(managed["schedule"][metric])
            original_value = float(original["schedule"][metric])
            managed_rows.append(
                {
                    "case": spec.key,
                    "metric": metric,
                    "unit": unit,
                    "managed_basis_value": managed_value,
                    "natural_value": natural_value,
                    "delta": natural_value - managed_value,
                    "delta_pct": (
                        (natural_value - managed_value) / managed_value * 100.0
                        if managed_value
                        else 0.0
                    ),
                    **ROW_LABELS,
                    **OPERABLE_LABELS,
                }
            )
            original_rows.append(
                {
                    "case": spec.key,
                    "metric": metric,
                    "unit": unit,
                    "original_rsyc_value": original_value,
                    "natural_value": natural_value,
                    "delta": natural_value - original_value,
                    "delta_pct": (
                        (natural_value - original_value) / original_value * 100.0
                        if original_value
                        else 0.0
                    ),
                    **ROW_LABELS,
                    **OPERABLE_LABELS,
                }
            )
        for metric, unit in (
            ("max_nominal_control_m3", "m3/yr"),
            ("max_operable_harvest_m3", "m3/yr"),
        ):
            natural_value = float(natural["max_sustainable"][metric])
            managed_value = float(managed["max_sustainable"][metric])
            original_value = float(original["max_sustainable"][metric])
            managed_rows.append(
                {
                    "case": spec.key,
                    "metric": metric,
                    "unit": unit,
                    "managed_basis_value": managed_value,
                    "natural_value": natural_value,
                    "delta": natural_value - managed_value,
                    "delta_pct": (
                        (natural_value - managed_value) / managed_value * 100.0
                        if managed_value
                        else 0.0
                    ),
                    **ROW_LABELS,
                    **OPERABLE_LABELS,
                }
            )
            original_rows.append(
                {
                    "case": spec.key,
                    "metric": metric,
                    "unit": unit,
                    "original_rsyc_value": original_value,
                    "natural_value": natural_value,
                    "delta": natural_value - original_value,
                    "delta_pct": (
                        (natural_value - original_value) / original_value * 100.0
                        if original_value
                        else 0.0
                    ),
                    **ROW_LABELS,
                    **OPERABLE_LABELS,
                }
            )
    return managed_rows, original_rows


# ---------------------------------------------------------------------------
# Report and manifest
# ---------------------------------------------------------------------------


def _schedule_table(summaries: Mapping[str, Mapping[str, Any]]) -> str:
    return _md_table(
        [
            "Case",
            "Target Mm3/yr",
            "Annual min Mm3/yr",
            "Annual max Mm3/yr",
            "Annual mean Mm3/yr",
            "Annual CV",
            "Period shortfall Mm3",
            "Sustained",
            "Blocks",
            "Area Mha",
            "Reharvests",
            "Mean rotation yr",
        ],
        [
            [
                spec.key,
                f"{summaries[spec.key]['target']['annual_m3'] / 1e6:.6f}",
                f"{summaries[spec.key]['schedule']['annual_min_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['annual_max_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['annual_mean_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['annual_cv']:.6f}",
                f"{summaries[spec.key]['schedule']['period_shortfall_m3'] / 1e6:.6f}",
                str(summaries[spec.key]["schedule"]["sustained"]),
                f"{summaries[spec.key]['schedule']['selected_blocks']:,}",
                f"{summaries[spec.key]['schedule']['selected_area_ha'] / 1e6:.3f}",
                f"{summaries[spec.key]['schedule']['blocks_reharvested']:,}",
                f"{summaries[spec.key]['rotation_mean_years']:.3f}",
            ]
            for spec in SUSTAINABLE_SPECS
        ],
    )


def _max_sustainability_table(
    summaries: Mapping[str, Mapping[str, Any]]
) -> str:
    rows = []
    for spec in ("100m", "119m", "150m"):
        max_level = summaries[spec]["max_sustainable"]
        no_coverage = ", ".join(
            item["province"]
            for item in max_level.get("no_operable_coverage", [])
        ) or "none"
        pre_gap = "; ".join(
            f"{item['province']} P{item['periods'][0]}-{item['periods'][-1]} "
            f"(first P{item['first_eligible_period']}, eligible P0 "
            f"{float(item['eligible_period_0_volume_m3']) / 1e6:.4f} Mm3)"
            for item in max_level.get("pre_eligibility_gap", [])
        ) or "none"
        binding = ", ".join(
            item["province"]
            for item in max_level.get("adequacy_shortfall_by_province", [])
        ) or "none"
        rows.append(
            [
                spec,
                f"{float(max_level['max_nominal_control_m3']) / 1e6:.4f}",
                f"{float(max_level['max_operable_harvest_m3']) / 1e6:.4f}",
                no_coverage,
                pre_gap,
                binding,
            ]
        )
    return _md_table(
        [
            "Case",
            "Max nominal Mm3/yr",
            "Max operable Mm3/yr",
            "No operable coverage",
            "Initial eligibility gap",
            "Nominal adequacy shortfalls",
        ],
        rows,
    )


def _operable_table(summaries: Mapping[str, Mapping[str, Any]]) -> str:
    return _md_table(
        [
            "Case",
            "Target Mm3/yr",
            "Annual min Mm3/yr",
            "Annual max Mm3/yr",
            "Annual mean Mm3/yr",
            "Period shortfall Mm3",
            "Province shortfall Mm3",
            "Sustained",
            "Covered sustained",
            "Blocks",
            "Area Mha",
            "Max nominal Mm3/yr",
            "Max operable Mm3/yr",
        ],
        [
            [
                spec.key,
                f"{summaries[spec.key]['target']['annual_m3'] / 1e6:.6f}",
                f"{summaries[spec.key]['schedule']['annual_min_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['annual_max_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['annual_mean_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['period_shortfall_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['schedule']['province_shortfall_m3'] / 1e6:.4f}",
                str(summaries[spec.key]["schedule"]["sustained"]),
                str(summaries[spec.key]["schedule"]["sustained_covered_provinces"]),
                f"{summaries[spec.key]['schedule']['selected_blocks']:,}",
                f"{summaries[spec.key]['schedule']['selected_area_ha'] / 1e6:.3f}",
                f"{summaries[spec.key]['max_sustainable']['max_nominal_control_m3'] / 1e6:.4f}",
                f"{summaries[spec.key]['max_sustainable']['max_operable_harvest_m3'] / 1e6:.4f}",
            ]
            for spec in OPERABLE_SPECS
        ],
    )


def _cmai_table(rows: Sequence[Mapping[str, Any]]) -> str:
    selected = [
        row
        for row in rows
        if row["subset"]
        in (
            "overall",
            "area_weighted",
            "bc",
            "productive_raw",
            "productive_v100_q50",
            "productive_v100_q75",
            "ws4_model_area_weighted",
        )
    ]
    return _md_table(
        [
            "Subset",
            "Group",
            "n",
            "Area Mha",
            "Natural CMAI median",
            "Natural CMAI age median",
            "Raw CMAI median",
            "Expected floor",
            "Natural share >= floor",
            "Raw share >= floor",
        ],
        [
            [
                str(row["subset"]),
                str(row["broad_group"]),
                f"{int(row['n']):,}",
                f"{float(row['area_ha']) / 1e6:.3f}",
                f"{float(row['cmai_median']):.3f}",
                f"{float(row['cmai_age_median']):.0f}",
                (
                    f"{float(row['cmai_raw_median']):.3f}"
                    if row["cmai_raw_median"] is not None
                    else "n/a"
                ),
                (
                    f"{float(row['expected_floor']):.2f}"
                    if row["expected_floor"] is not None
                    else "n/a"
                ),
                (
                    f"{float(row['share_at_or_above_floor']) * 100:.1f}%"
                    if row["share_at_or_above_floor"] is not None
                    else "n/a"
                ),
                (
                    f"{float(row['raw_share_at_or_above_floor']) * 100:.1f}%"
                    if row["raw_share_at_or_above_floor"] is not None
                    else "n/a"
                ),
            ]
            for row in selected
        ],
    )


def _write_report(summary: Mapping[str, Any]) -> None:
    sustainable = summary["sustainable"]
    operable = summary["operable"]
    osecan = summary["osecan"]
    sustainable_osecan = osecan["sustainable"]
    operable_osecan = osecan["operable"]
    osecan_text = (
        f"Sustainable 100/119/150: frozen v5.1 "
        f"{sustainable_osecan['frozen_matches']}/21; "
        + "; ".join(
            f"{key} primary {value['primary_matches']}/7, achieved "
            f"{value['secondary_matches']}/7"
            for key, value in sustainable_osecan["cases"].items()
        )
        + f". Operable 100/119/150: frozen v5.1 "
        f"{operable_osecan['frozen_matches']}/21; "
        + "; ".join(
            f"{key} primary {value['primary_matches']}/7, achieved "
            f"{value['secondary_matches']}/7"
            for key, value in operable_osecan["cases"].items()
        )
        + "."
    )
    report = f"""# WS4 sustainable and operable cases on natural-only RSYC curves

**Artifact:** `{ARTIFACT}` **Version:** {ARTIFACT_VERSION}

**Status:** {summary["status"]}. The 100, 119, and 150 Mm3/yr sustainable cases
and the 100, 119, and 150 Mm3/yr operable cases were rerun on the corrected
natural-only dataset. All outputs are model estimates, not AACs, policy
results, tenure plans, legal THLB determinations, official OSeCAN changes, or
national supply claims.

**Labels:** {_label_text()}

## 1. Corrected dataset

- Dataset: `{summary["dataset"]["path"]}`.
- Curve basis: natural 5-parameter only; the {summary["dataset"]["mapping"]["source_managed_cells_rebuilt"]:,}
  managed-basis cell curves are quarantined and replaced by natural donors.
- WS4 curves mapped: {summary["dataset"]["mapping"]["ws4_curves_mapped"]} of
  {summary["dataset"]["mapping"]["ws4_curves_in_dataset"]} referenced
  (curve 1 unreferenced).
- Natural cell curves aggregated: {summary["dataset"]["mapping"]["transformed_cell_curves"]:,}.
- V100 max error: {summary["dataset"]["v100"]["max_abs_error_m3_ha"]:.6f} m3/ha
  (tolerance {summary["dataset"]["v100"]["tolerance_m3_ha"]} m3/ha).
- WS4 validate: `{summary["dataset"]["ws4_validate"].split("→")[0].strip()}`.
- Managed tracks share the natural curve; there is no planting response.

## 2. Sustainable 100/119/150 Mm3/yr

{_schedule_table(sustainable)}

All cases use the unchanged 100-year whole-block scheduler with the frozen
provincial allocated shares. Period shortfall is the national 10-year target
gap. Whole blocks are never split, scaled, or harvested below rotation.

## 3. Chain versus frozen v5.1

The chain applies frozen v5.1 per-province coefficients to the first-period
annual average (primary) and the 100-year achieved annual average (secondary).
Reference values are the frozen v5.1 case targets. Full metric tables are in
`comparison_sustainable_vs_v51.csv` and each case `chain` directory.

## 4. Operable 100/119/150 Mm3/yr

{_operable_table(operable)}

The operable landbase is the unchanged `screen_core30` province-share mask:
{summary["operable_screen"]["national"]["selected_blocks"]:,} blocks,
{summary["operable_screen"]["national"]["selected_area_ha"] / 1e6:.3f} Mha. It is
an area-share proxy, not a legal THLB, slope screen, or spatial road overlay.
Provincial shortfalls are retained and the cross-province fallback is disabled.
No target is forced.

{_max_sustainability_table(operable)}

PE and NU have no operable tenure/mask coverage and are excluded from the
common-control requirement; they are reported as `no_operable_coverage`, not as
zero harvest. A covered province whose first operable block reaches rotation
after period 0 is tested from its first eligible period; earlier periods are
reported as an initial eligibility gap and do not collapse the maximum. From
that first eligible period onward the unchanged per-period even-flow target
binds, including positive-but-insufficient volume and zero volume caused by
earlier harvest. Rotation is never relaxed. The remaining strict cap is real:
NB has one eligible operable block at period 0 with 0.016 Mm3 of eligible
volume against a 62.35 Mm3 period target at the 119 Mm3 control, so the strict
common control is about 0.03 Mm3/yr. Treating that block as zero eligibility or
relaxing NB's fixed share would be a different, unapproved policy change.
Per-province evidence for every case is in `max_sustainable_by_province.csv`
under each case directory and in `operable_eligibility_by_province.csv`.

## 5. OSeCAN handoff

{osecan_text} Official OSeCAN is unchanged:
`sustainable={sustainable_osecan["official_unchanged"]}`,
`operable={operable_osecan["official_unchanged"]}`.

## 6. CMAI diagnostics for the corrected natural curves

{_cmai_table(summary["cmai_rows"])}

`overall` is the unweighted cell-curve median, `area_weighted` weights each
cell by RSYC area, `bc` is the BC subset, `productive_raw` is the subset whose
raw RSYC CMAI is at or above the expected natural floor (conifer 1.25,
deciduous 1.75 m3/ha/yr), and `ws4_model_area_weighted` is the 718 model curves
weighted by model area. The low overall median is driven by northern
low-productivity curves; BC and productive subsets sit inside the expected
natural ranges.

## 7. Comparison to the quarantined managed-basis feed

`comparison_sustainable_natural_vs_managed_basis.csv` and
`comparison_operable_vs_managed_basis.csv` show the correction effect for the
schedule metrics. The managed-basis rows are retained, labelled, and never used
as total volume.

## 8. Integrity

- Frozen chain v5.1 unchanged: `{summary["frozen_integrity"]["chain_v51_unchanged"]}`.
- Official OSeCAN unchanged: `{summary["frozen_integrity"]["official_osecan_unchanged"]}`.
- Original dataset unchanged: `{summary["frozen_integrity"]["original_dataset_unchanged"]}`.
- Old transformed dataset unchanged:
  `{summary["frozen_integrity"]["old_transformed_dataset_unchanged"]}`.
- No unexpected deletion: `{summary["d_status"]["no_unexpected_deletions"]}`.

## 9. Caveats

- RSYC is a total-volume curve. The natural transform repairs shape and
  preserves V100; it is not a merchantable-volume conversion.
- Natural donor shapes are matched by ecoprovince, ecozone, then BC species
  group. For eastern provinces without a local natural donor, the BC province
  fallback is distant and flagged in provenance.
- The full-forest cases use the whole 411.25 Mha estate with no operability,
  tenure, road, slope, or mill-capacity screen. The operable cases use an
  area-share proxy with no legal THLB, national slope DEM, or spatial
  road/tenure overlay.
- Demo schedules are model estimates, not AACs, policy supply, or investment
  cases. No national supply claim is made.
"""
    (CASES_ROOT / REPORT_NAME).write_text(report, encoding="utf-8")


def _write_manifest(summary: Mapping[str, Any]) -> None:
    outputs = {
        path.name: {"bytes": path.stat().st_size, "sha256": _sha256(path)}
        for path in sorted(CASES_ROOT.iterdir())
        if path.is_file() and path.name != "manifest.json"
    }
    inputs: dict[str, str] = {}
    for spec in SUSTAINABLE_SPECS + OPERABLE_SPECS:
        inputs[_relative(spec.dataset_dir / "manifest.json")] = _sha256(
            spec.dataset_dir / "manifest.json"
        )
        inputs[_relative(spec.control_csv)] = _sha256(spec.control_csv)
    inputs[_relative(chain.CHAIN_V51_CSV)] = _sha256(chain.CHAIN_V51_CSV)
    inputs[_relative(chain.CHAIN_V51_COEFFICIENTS)] = _sha256(
        chain.CHAIN_V51_COEFFICIENTS
    )
    inputs[_relative(NATURAL_METADATA)] = _sha256(NATURAL_METADATA)
    manifest = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": summary["generated_utc"],
        "title": ARTIFACT_TITLE,
        "labels": summary["labels"],
        "cases": {
            "sustainable": {
                spec.key: {
                    "chain_dir": _relative(spec.chain_dir),
                    "schedule_dir": _relative(spec.output_dir),
                    "target_annual_m3": summary["sustainable"][spec.key]["target"][
                        "annual_m3"
                    ],
                    "sustained": summary["sustainable"][spec.key]["schedule"][
                        "sustained"
                    ],
                }
                for spec in SUSTAINABLE_SPECS
            },
            "operable": {
                spec.key: {
                    "chain_dir": _relative(spec.chain_dir),
                    "schedule_dir": _relative(spec.output_dir),
                    "target_annual_m3": summary["operable"][spec.key]["target"][
                        "annual_m3"
                    ],
                    "sustained": summary["operable"][spec.key]["schedule"][
                        "sustained"
                    ],
                    "max_nominal_control_m3": summary["operable"][spec.key][
                        "max_sustainable"
                    ]["max_nominal_control_m3"],
                }
                for spec in OPERABLE_SPECS
            },
        },
        "operable_mask": {
            "dir": _relative(OPERABLE_MASK_DIR),
            "selected_area_ha": summary["operable_screen"]["national"][
                "selected_area_ha"
            ],
            "selected_blocks": summary["operable_screen"]["national"][
                "selected_blocks"
            ],
        },
        "inputs": inputs,
        "outputs": outputs,
        "osecan": summary["osecan"],
        "validation": summary["validation"],
        "frozen_integrity": summary["frozen_integrity"],
        "d_status": summary["d_status"],
    }
    _write_json(CASES_ROOT / "manifest.json", manifest)


def build() -> dict[str, Any]:
    """Run the natural-only sustainable and operable cases end to end."""
    d_before = base.assert_no_unexpected_deletions()
    from workflows.national.facilities import forestry_osecan_handoff_ws4 as handoff

    chain_v51_before = handoff._tree_state(chain.CHAIN_V51_DIR)
    osecan_before = handoff._tree_state(handoff.OSECAN_DIR)
    original_dataset_hashes_before = {
        name: _sha256(ORIGINAL_DATASET / name)
        for name in ("curves.parquet", "blocks.parquet", "fragments.parquet")
    }
    old_dataset_hashes_before = {
        name: _sha256(natural_dataset.base.TRANSFORMED_DATASET / name)
        for name in ("curves.parquet", "blocks.parquet", "fragments.parquet")
    }
    build_summary_path = NATURAL_ROOT / "build_summary.json"
    if not build_summary_path.is_file():
        raise Ws4TransformedNaturalCasesError(
            f"natural dataset build summary is missing: {build_summary_path}"
        )
    dataset_summary = _read_json(build_summary_path)
    if dataset_summary["mapping"]["ws4_curves_mapped"] != 718:
        raise Ws4TransformedNaturalCasesError(
            "natural dataset does not map 718 curves"
        )
    if dataset_summary["mapping"]["transformed_cell_curves"] != 3948:
        raise Ws4TransformedNaturalCasesError(
            "natural dataset does not aggregate 3,948 cell curves"
        )
    if dataset_summary["v100"]["max_abs_error_m3_ha"] > dataset_summary["v100"][
        "tolerance_m3_ha"
    ]:
        raise Ws4TransformedNaturalCasesError(
            "natural dataset does not preserve V100"
        )
    CASES_ROOT.mkdir(parents=True, exist_ok=True)

    validate_text = base.run_ws4_validate(DATASET_DIR)
    if "valid" not in validate_text.lower():
        raise Ws4TransformedNaturalCasesError(
            "WS4 validate did not report a valid natural dataset"
        )
    estate = base.load_estate(DATASET_DIR)
    rotation_table = base.compute_rotation_table(
        estate.curve_ids, estate.curve_matrix
    )

    sustainable_summaries = {
        spec.key: cases._run_case(spec, estate) for spec in SUSTAINABLE_SPECS
    }
    _apply_119_scaled_basis(
        SUSTAINABLE_BY_KEY["119m"], sustainable_summaries["119m"]
    )
    for spec in SUSTAINABLE_SPECS:
        _finalize_case(spec, sustainable_summaries[spec.key])

    mask, mask_province_summary, mask_summary = operable.build_operable_mask(
        estate, OPERABLE_MASK_DIR
    )
    _ = mask_province_summary
    _assert_mask_matches_original()
    operable_summaries = {
        ospec.key: operable._run_case(
            ospec,
            estate,
            mask,
            mask_summary,
            rotation_table,
            validate_text,
        )
        for ospec in OPERABLE_SPECS
    }
    for ospec in OPERABLE_SPECS:
        _finalize_case(
            ospec,
            operable_summaries[ospec.key],
            mask_summary,
        )
    max_province_rows = [
        {"case": ospec.key, **row}
        for ospec in OPERABLE_SPECS
        for row in operable_summaries[ospec.key]["max_sustainable"][
            "province_diagnostics"
        ]
    ]
    _write_csv(
        CASES_ROOT / "operable_eligibility_by_province.csv",
        list(max_province_rows[0].keys()),
        max_province_rows,
    )

    sustainable_osecan_summary = sustainable_osecan.build(
        case_specs=SUSTAINABLE_SPECS,
        case_dirs={spec.key: spec.chain_dir for spec in SUSTAINABLE_SPECS},
        output_dir=OSECAN_ROOT / "sustainable",
    )
    sustainable_osecan_summary = _relabel_osecan_tree(OSECAN_ROOT / "sustainable")
    operable_osecan_summary = operable_osecan.build(
        case_specs=OPERABLE_SPECS,
        case_dirs={ospec.key: ospec.chain_dir for ospec in OPERABLE_SPECS},
        output_dir=OSECAN_ROOT / "operable",
    )
    operable_osecan_summary = _relabel_osecan_tree(OSECAN_ROOT / "operable")

    comparison_sustainable = _sustainable_comparison(sustainable_summaries)
    _write_csv(
        CASES_ROOT / "comparison_sustainable_vs_v51.csv",
        [
            "case",
            "metric",
            "unit",
            "chain_v51_value",
            "primary_basis",
            "primary_value",
            "primary_delta",
            "primary_delta_pct",
            "achieved_value",
            "achieved_delta",
            "achieved_delta_pct",
            *ROW_LABELS.keys(),
        ],
        comparison_sustainable,
    )
    comparison_managed, comparison_original = _sustainable_comparisons(
        sustainable_summaries
    )
    _write_csv(
        CASES_ROOT / "comparison_sustainable_natural_vs_managed_basis.csv",
        list(comparison_managed[0].keys()),
        comparison_managed,
    )
    _write_csv(
        CASES_ROOT / "comparison_sustainable_natural_vs_original_curves.csv",
        list(comparison_original[0].keys()),
        comparison_original,
    )
    operable_managed, operable_original = _operable_comparisons(
        operable_summaries
    )
    _write_csv(
        CASES_ROOT / "comparison_operable_natural_vs_managed_basis.csv",
        list(operable_managed[0].keys()),
        operable_managed,
    )
    _write_csv(
        CASES_ROOT / "comparison_operable_natural_vs_original_curves.csv",
        list(operable_original[0].keys()),
        operable_original,
    )
    cma_rows = _cmai_rows()
    _write_csv(
        CASES_ROOT / "cmai_distributions.csv",
        list(cma_rows[0].keys()),
        cma_rows,
    )

    original_dataset_hashes_after = {
        name: _sha256(ORIGINAL_DATASET / name)
        for name in ("curves.parquet", "blocks.parquet", "fragments.parquet")
    }
    old_dataset_hashes_after = {
        name: _sha256(natural_dataset.base.TRANSFORMED_DATASET / name)
        for name in ("curves.parquet", "blocks.parquet", "fragments.parquet")
    }
    original_dataset_unchanged = (
        original_dataset_hashes_before == original_dataset_hashes_after
    )
    old_transformed_dataset_unchanged = (
        old_dataset_hashes_before == old_dataset_hashes_after
    )
    if not original_dataset_unchanged:
        raise Ws4TransformedNaturalCasesError(
            "original national 990 m dataset hashes changed during the build"
        )
    if not old_transformed_dataset_unchanged:
        raise Ws4TransformedNaturalCasesError(
            "old transformed dataset hashes changed during the build"
        )
    chain_v51_after = handoff._tree_state(chain.CHAIN_V51_DIR)
    osecan_after = handoff._tree_state(handoff.OSECAN_DIR)
    if chain_v51_before != chain_v51_after:
        raise Ws4TransformedNaturalCasesError(
            "frozen chain v5.1 tree changed during the build"
        )
    if osecan_before != osecan_after:
        raise Ws4TransformedNaturalCasesError(
            "official OSeCAN tree changed during the build"
        )

    sustainable_compact = {
        spec.key: {
            "target": sustainable_summaries[spec.key]["target"],
            "schedule": sustainable_summaries[spec.key]["schedule"],
            "rotation": sustainable_summaries[spec.key]["rotation"],
            "rotation_mean_years": _rotation_area_weighted_mean(
                spec.output_dir / "selected_blocks.csv"
            ),
            "harvest": sustainable_summaries[spec.key]["harvest"],
            "chain": sustainable_summaries[spec.key]["chain"],
            "ws4": sustainable_summaries[spec.key]["ws4"],
        }
        for spec in SUSTAINABLE_SPECS
    }
    operable_compact = {
        spec.key: {
            "target": operable_summaries[spec.key]["target"],
            "schedule": operable_summaries[spec.key]["schedule"],
            "rotation": operable_summaries[spec.key]["rotation"],
            "harvest": operable_summaries[spec.key]["harvest"],
            "chain": operable_summaries[spec.key]["chain"],
            "max_sustainable": operable_summaries[spec.key]["max_sustainable"],
            "full_forest_reference": operable_summaries[spec.key][
                "full_forest_reference"
            ],
            "ws4": operable_summaries[spec.key]["ws4"],
        }
        for spec in OPERABLE_SPECS
    }
    summary: dict[str, Any] = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": (
            "pass"
            if all(
                sustainable_summaries[spec.key]["schedule"]["sustained"]
                for spec in SUSTAINABLE_SPECS
            )
            else "shortfall"
        ),
        "title": ARTIFACT_TITLE,
        "labels": LABELS,
        "dataset": {
            "path": _relative(DATASET_DIR),
            "build_summary": _relative(build_summary_path),
            "ws4_validate": validate_text,
            "mapping": dataset_summary["mapping"],
            "v100": dataset_summary["v100"],
        },
        "sustainable": sustainable_compact,
        "operable_screen": mask_summary,
        "operable": operable_compact,
        "comparison_sustainable_vs_v51": comparison_sustainable,
        "comparison_sustainable_natural_vs_managed_basis": comparison_managed,
        "comparison_sustainable_natural_vs_original_curves": comparison_original,
        "comparison_operable_natural_vs_managed_basis": operable_managed,
        "comparison_operable_natural_vs_original_curves": operable_original,
        "cmai_rows": cma_rows,
        "osecan": {
            "sustainable": {
                "dir": _relative(OSECAN_ROOT / "sustainable"),
                "status": sustainable_osecan_summary["status"],
                "status_text": sustainable_osecan_summary["status_text"],
                "frozen_matches": sustainable_osecan_summary["frozen_matches"],
                "frozen_21_of_21": sustainable_osecan_summary["frozen_21_of_21"],
                "cases": {
                    key: {
                        "positions": value["positions"],
                        "primary_basis": value["primary_basis"],
                        "primary_matches": value["primary_matches"],
                        "secondary_matches": value["secondary_matches"],
                    }
                    for key, value in sustainable_osecan_summary["cases"].items()
                },
                "official_unchanged": sustainable_osecan_summary[
                    "official_unchanged"
                ],
                "official_detail": sustainable_osecan_summary["official_detail"],
            },
            "operable": {
                "dir": _relative(OSECAN_ROOT / "operable"),
                "status": operable_osecan_summary["status"],
                "status_text": operable_osecan_summary["status_text"],
                "frozen_matches": operable_osecan_summary["frozen_matches"],
                "frozen_21_of_21": operable_osecan_summary["frozen_21_of_21"],
                "cases": {
                    key: {
                        "positions": value["positions"],
                        "primary_basis": value["primary_basis"],
                        "primary_matches": value["primary_matches"],
                        "secondary_matches": value["secondary_matches"],
                    }
                    for key, value in operable_osecan_summary["cases"].items()
                },
                "official_unchanged": operable_osecan_summary["official_unchanged"],
                "official_detail": operable_osecan_summary["official_detail"],
            },
        },
        "validation": {
            "sustainable_case_count": len(SUSTAINABLE_SPECS),
            "operable_case_count": len(OPERABLE_SPECS),
            "sustainable_all_sustained": all(
                sustainable_summaries[spec.key]["schedule"]["sustained"]
                for spec in SUSTAINABLE_SPECS
            ),
            "operable_sustained_cases": [
                spec.key
                for spec in OPERABLE_SPECS
                if operable_summaries[spec.key]["schedule"]["sustained"]
            ],
            "operable_sustained_covered_cases": [
                spec.key
                for spec in OPERABLE_SPECS
                if operable_summaries[spec.key]["schedule"][
                    "sustained_covered_provinces"
                ]
            ],
            "no_under_rotation": all(
                bool(
                    (
                        pd.read_csv(spec.output_dir / "selected_blocks.csv")[
                            "age_at_harvest"
                        ]
                        >= pd.read_csv(spec.output_dir / "selected_blocks.csv")[
                            "rotation_years"
                        ]
                        - 1e-9
                    ).all()
                )
                for spec in SUSTAINABLE_SPECS + OPERABLE_SPECS
            ),
            "mask_matches_original": True,
            "osecan_checks": {
                "sustainable": len(
                    sustainable_osecan_summary["validation"]["checks"]
                ),
                "operable": len(operable_osecan_summary["validation"]["checks"]),
            },
        },
        "frozen_integrity": {
            "chain_v51_before": chain_v51_before,
            "chain_v51_after": chain_v51_after,
            "chain_v51_unchanged": chain_v51_before == chain_v51_after,
            "official_osecan_before": osecan_before,
            "official_osecan_after": osecan_after,
            "official_osecan_unchanged": osecan_before == osecan_after,
            "original_dataset_hashes": original_dataset_hashes_after,
            "original_dataset_unchanged": original_dataset_unchanged,
            "old_transformed_dataset_hashes": old_dataset_hashes_after,
            "old_transformed_dataset_unchanged": old_transformed_dataset_unchanged,
        },
        "d_status": base.assert_no_unexpected_deletions(),
    }
    if d_before["no_unexpected_deletions"] is not True:
        raise Ws4TransformedNaturalCasesError(
            "unexpected deletion status before the build"
        )
    _write_json(CASES_ROOT / "summary.json", summary)
    _write_report(summary)
    _write_manifest(summary)
    return summary


def main() -> None:
    print(json.dumps(build(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
