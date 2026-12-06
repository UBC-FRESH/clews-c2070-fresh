"""Contract tests for the corrected natural-only WS4 feed.

These tests cover the managed-basis quarantine, the natural-only dataset
mapping, V100 preservation, WS4 validation, sustainable/operable eligibility,
chain/OSeCAN handoff, and finite outputs.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
import pandas as pd
import pytest

from workflows.national.facilities import ws4_transformed_natural_cases as natural
from workflows.national.facilities import ws4_transformed_natural_dataset as dataset

LEGACY_METADATA = (
    dataset.DATA_ROOT / "derived/national/rsyc_transform_v1/curve_metadata.csv"
)
REQUIRED_SCHEDULE = (
    "schedule.csv",
    "selected_blocks.csv",
    "annual_harvest.csv",
    "period_harvest.csv",
    "province_period_harvest.csv",
    "rotation_distribution.csv",
    "shortfalls.csv",
)
REQUIRED_CHAIN = (
    "summary.json",
    "comparison_vs_v51.csv",
    "sustainable_product_chain.csv",
    "sustainable_harvest_by_province.csv",
)
requires_dataset = pytest.mark.skipif(
    not (dataset.NATURAL_DATASET / "curves.parquet").is_file(),
    reason="natural-only WS4 dataset has not been generated",
)
requires_artifacts = pytest.mark.skipif(
    not (natural.CASES_ROOT / "summary.json").is_file()
    or not all(
        (spec.output_dir / name).exists()
        for spec in natural.SUSTAINABLE_SPECS + natural.OPERABLE_SPECS
        for name in REQUIRED_SCHEDULE
    )
    or not all(
        (spec.chain_dir / name).exists()
        for spec in natural.SUSTAINABLE_SPECS + natural.OPERABLE_SPECS
        for name in REQUIRED_CHAIN
    ),
    reason="natural-only WS4 cases have not been generated",
)


def _summary() -> dict[str, Any]:
    return json.loads(
        (natural.CASES_ROOT / "summary.json").read_text(encoding="utf-8")
    )


def _case_summary(spec: Any) -> dict[str, Any]:
    return json.loads((spec.chain_dir / "summary.json").read_text(encoding="utf-8"))


def _schedule(spec: Any, name: str) -> pd.DataFrame:
    return pd.read_csv(spec.output_dir / name)


def test_managed_basis_quarantine_flags() -> None:
    metadata = pd.read_csv(LEGACY_METADATA)
    assert len(metadata) == 3948
    assert metadata["transform_style"].eq("managed_extended").sum() == 1926
    assert metadata["transform_style"].eq("natural_5param").sum() == 2022

    managed = metadata[metadata["transform_style"].eq("managed_extended")]
    natural_curves = metadata[metadata["transform_style"].eq("natural_5param")]
    assert managed["basis_mismatch"].astype(bool).all()
    assert not managed["usable_total_volume"].astype(bool).any()
    assert not managed["comparable_total_volume"].astype(bool).any()
    assert managed["basis_mismatch_reason"].fillna("").str.len().gt(0).all()
    assert managed["donor_class_id"].fillna("").str.len().gt(0).all()

    assert not natural_curves["basis_mismatch"].astype(bool).any()
    assert natural_curves["usable_total_volume"].astype(bool).all()
    assert natural_curves["comparable_total_volume"].astype(bool).all()
    assert natural_curves["basis_mismatch_reason"].fillna("").eq("").all()
    for column in (
        "curve_uid",
        "model_id",
        "province",
        "species",
        "transform_class",
        "donor_class_id",
        "cmai_transformed",
    ):
        assert metadata[column].notna().all()


@requires_dataset
def test_natural_library_is_natural_only_and_preserves_v100() -> None:
    metadata = pd.read_csv(dataset.NATURAL_METADATA)
    assert len(metadata) == 3948
    assert metadata["transform_style"].eq("natural_5param").all()
    assert not metadata["basis_mismatch"].astype(bool).any()
    assert metadata["usable_total_volume"].astype(bool).all()
    assert metadata["comparable_total_volume"].astype(bool).all()
    assert metadata["source_transform_style"].eq("managed_extended").sum() == 1926
    assert metadata["cmai_transformed"].notna().all()
    assert metadata["cmai_age_transformed"].between(1, 200).all()
    summary = json.loads(
        (dataset.NATURAL_LIBRARY_DIR / "summary.json").read_text(encoding="utf-8")
    )
    assert summary["v100"]["max_abs_error_m3_ha"] <= summary["v100"][
        "tolerance_m3_ha"
    ]
    assert summary["qc"]["failed_curves"] == 0


@requires_dataset
def test_dataset_mapping_unique_and_complete() -> None:
    build = json.loads(
        (dataset.NATURAL_ROOT / "build_summary.json").read_text(encoding="utf-8")
    )
    assert build["mapping"]["ws4_curves_mapped"] == 718
    assert build["mapping"]["models_mapped"] == 718
    assert build["mapping"]["tracks_mapped"] == 2799
    assert build["mapping"]["transformed_cell_curves"] == 3948
    assert build["mapping"]["source_managed_cells_rebuilt"] == 1926
    assert build["v100"]["max_abs_error_m3_ha"] <= build["v100"][
        "tolerance_m3_ha"
    ]
    mapping = pd.read_csv(dataset.NATURAL_ROOT / "curve_mapping.csv")
    assert len(mapping) == 718
    assert mapping["curve_id"].is_unique
    assert mapping["model_id"].is_unique
    natural_models = set(
        pd.read_csv(dataset.NATURAL_METADATA, usecols=["model_id"])[
            "model_id"
        ].unique()
    )
    assert set(mapping["model_id"]) <= natural_models
    assert (mapping["model_id"].str.contains("rsyc_volume_national_tile")).all()


@requires_dataset
def test_ws4_validate_natural_dataset() -> None:
    text = natural.base.run_ws4_validate(natural.DATASET_DIR)
    assert "valid" in text.lower()
    original = pd.read_parquet(
        dataset.base.ORIGINAL_DATASET / "curves.parquet",
        columns=["curve_id", "x", "y"],
    )
    patched = pd.read_parquet(
        dataset.NATURAL_DATASET / "curves.parquet",
        columns=["curve_id", "x", "y"],
    )
    assert patched["y"].notna().all()
    assert patched["y"].ge(0.0).all()
    assert patched["x"].drop_duplicates().sort_values().tolist() == list(
        range(601)
    )
    mapped = patched[patched["curve_id"] != 1]
    age_zero = mapped.loc[mapped["x"] == 0.0, "y"]
    assert np.allclose(age_zero, 0.0, atol=0.0)
    for curve_id in sorted(mapped["curve_id"].unique())[:20]:
        curve = patched[patched["curve_id"] == curve_id].sort_values("x")
        age_200 = curve.loc[curve["x"] == 200.0, "y"].iloc[0]
        held = curve.loc[curve["x"] >= 200.0, "y"]
        assert np.allclose(held, age_200, rtol=0.0, atol=1e-12)
    assert len(patched) == len(original)


@requires_artifacts
def test_sustainable_eligibility_and_no_under_rotation() -> None:
    summary = _summary()
    for spec in natural.SUSTAINABLE_SPECS:
        schedule = _schedule(spec, "schedule.csv")
        assert schedule["treatment"].eq("CC").all()
        assert schedule["offset"].between(0, natural.base.HORIZON - 1).all()
        assert not schedule.duplicated(["block_id", "offset"]).any()

        selected = _schedule(spec, "selected_blocks.csv")
        assert len(selected) == len(schedule)
        assert selected["block_id"].is_unique
        assert selected["age_at_harvest"].ge(
            selected["rotation_years"] - 1e-9
        ).all()
        assert selected["rotation_years"].between(40, 200).all()
        assert selected["period"].between(0, 9).all()
        assert (
            selected["offset"] // natural.base.PERIOD_LENGTH
            == selected["period"]
        ).all()
        assert selected["volume_m3"].gt(0.0).all()
        assert selected["area_ha"].gt(0.0).all()
        assert np.isfinite(selected["volume_m3"]).all()
        assert np.isfinite(selected["area_ha"]).all()

        case_summary = _case_summary(spec)
        assert case_summary["target"]["annual_m3"] == pytest.approx(
            spec.target_annual_m3, abs=0.5
        )
        schedule_summary = case_summary["schedule"]
        assert schedule_summary["period_shortfall_m3"] >= 0.0
        if schedule_summary["sustained"]:
            assert schedule_summary["period_shortfall_m3"] <= 1e-6
        else:
            assert schedule_summary["period_shortfall_m3"] > 0.0
        assert summary["sustainable"][spec.key]["schedule"]["sustained"] == (
            schedule_summary["sustained"]
        )


@requires_artifacts
def test_operable_mask_and_shortfalls() -> None:
    summary = _summary()
    original_mask = pd.read_parquet(
        natural.ORIGINAL_OPERABLE_MASK / "operable_mask.parquet",
        columns=["block_id", "operable_block"],
    ).sort_values("block_id", kind="mergesort")
    natural_mask = pd.read_parquet(
        natural.OPERABLE_MASK_DIR / "operable_mask.parquet",
        columns=["block_id", "operable_block"],
    ).sort_values("block_id", kind="mergesort")
    assert original_mask["block_id"].equals(natural_mask["block_id"])
    assert np.array_equal(
        original_mask["operable_block"].to_numpy(dtype=bool),
        natural_mask["operable_block"].to_numpy(dtype=bool),
    )
    operable_ids = set(
        natural_mask.loc[
            natural_mask["operable_block"].astype(bool), "block_id"
        ].astype(int)
    )
    for spec in natural.OPERABLE_SPECS:
        selected = _schedule(spec, "selected_blocks.csv")
        assert set(selected["block_id"].astype(int)) <= operable_ids
        assert selected["age_at_harvest"].ge(
            selected["rotation_years"] - 1e-9
        ).all()
        assert selected["rotation_years"].between(40, 200).all()
        case_summary = _case_summary(spec)
        max_level = case_summary["max_sustainable"]
        assert max_level["max_nominal_control_m3"] > 0.0
        assert max_level["max_operable_harvest_m3"] > 0.0
        assert max_level["nominal_sustained_on_covered"] is False
        assert case_summary["schedule"]["period_shortfall_m3"] > 0.0
        assert set(max_level["covered_provinces"]) == set(
            natural.operable.PROVINCES
        ) - {"PE", "NU"}
        assert {
            item["province"] for item in max_level["no_operable_coverage"]
        } == {"PE", "NU"}
        assert {
            item["province"] for item in max_level["pre_eligibility_gap"]
        } == {"NS"}
        diagnostics = {
            row["province"]: row for row in max_level["province_diagnostics"]
        }
        assert diagnostics["PE"]["operable_blocks"] == 0
        assert diagnostics["NU"]["operable_blocks"] == 0
        assert diagnostics["NS"]["eligible_period_0_blocks"] == 0
        assert diagnostics["NS"]["eligible_period_0_volume_m3"] == 0.0
        assert diagnostics["NS"]["first_eligible_period"] == 2
        assert summary["operable"][spec.key]["schedule"]["period_shortfall_m3"] == (
            case_summary["schedule"]["period_shortfall_m3"]
        )


@requires_artifacts
def test_chain_and_osecan_handoff() -> None:
    summary = _summary()
    for spec in natural.SUSTAINABLE_SPECS + natural.OPERABLE_SPECS:
        case_summary = _case_summary(spec)
        assert case_summary["labels"]["natural_5param_only"] is True
        assert case_summary["labels"]["managed_basis_quarantined"] is True
        comparison = pd.read_csv(spec.chain_dir / "comparison_vs_v51.csv")
        assert len(comparison) >= 22
        numeric = comparison.select_dtypes(include=[np.number])
        assert np.isfinite(numeric.to_numpy(dtype=float)).all()
        assert comparison["chain_v51_value"].gt(0.0).all()

    for section in ("sustainable", "operable"):
        osecan = summary["osecan"][section]
        assert osecan["frozen_matches"] == 21
        assert osecan["frozen_21_of_21"] is True
        assert osecan["official_unchanged"] is True
        assert set(osecan["cases"]) == {"100m", "119m", "150m"}
        for case in osecan["cases"].values():
            assert case["positions"] == 7
            assert 0 <= case["primary_matches"] <= 7
            assert 0 <= case["secondary_matches"] <= 7
            if section == "sustainable":
                assert case["primary_matches"] == 7
                assert case["secondary_matches"] == 7
        osecan_summary = json.loads(
            (natural.CASES_ROOT / "osecan" / section / "summary.json").read_text(
                encoding="utf-8"
            )
        )
        assert osecan_summary["frozen_matches"] == 21
        assert osecan_summary["official_unchanged"] is True


@requires_artifacts
def test_no_nan_in_case_outputs() -> None:
    summary = _summary()
    assert summary["validation"]["no_under_rotation"] is True
    assert summary["validation"]["mask_matches_original"] is True
    assert summary["frozen_integrity"]["chain_v51_unchanged"] is True
    assert summary["frozen_integrity"]["official_osecan_unchanged"] is True
    assert summary["frozen_integrity"]["original_dataset_unchanged"] is True
    assert summary["frozen_integrity"]["old_transformed_dataset_unchanged"] is True
    assert summary["d_status"]["no_unexpected_deletions"] is True

    for spec in natural.SUSTAINABLE_SPECS + natural.OPERABLE_SPECS:
        for name in ("schedule.csv", "selected_blocks.csv", "annual_harvest.csv"):
            frame = pd.read_csv(spec.output_dir / name)
            numeric = frame.select_dtypes(include=[np.number])
            assert np.isfinite(numeric.to_numpy(dtype=float)).all()
        chain = pd.read_csv(spec.chain_dir / "sustainable_product_chain.csv")
        numeric = chain.select_dtypes(include=[np.number])
        assert np.isfinite(numeric.to_numpy(dtype=float)).all()
    cma = pd.read_csv(natural.CASES_ROOT / "cmai_distributions.csv")
    required = cma[cma["subset"] != "ws4_model_area_weighted"]
    assert required["cmai_median"].notna().all()
    assert required["cmai_age_median"].notna().all()
    assert required["cmai_median"].gt(0.0).all()
    assert math.isfinite(float(required["cmai_median"].max()))
