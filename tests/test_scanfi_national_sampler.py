"""Tests for the reusable national SCANFI sampler options."""

from __future__ import annotations

from pathlib import Path

import pytest

from workflows.national.biomass.build_national_sample import (
    DEFAULT_MAX_PER_STRATUM,
    DRAW_BUDGET_CEILING,
    UNKNOWN_DRAW_BUDGET_CEILING,
    companion_paths,
    scale_draw_budget,
)


def test_default_budget_matches_eight_per_stratum_design() -> None:
    budget = scale_draw_budget(DEFAULT_MAX_PER_STRATUM, unknown=False)
    assert budget.initial == 4_000
    assert budget.extra == 4_000
    assert budget.maximum == 8_000
    unknown = scale_draw_budget(DEFAULT_MAX_PER_STRATUM, unknown=True)
    assert unknown.initial == 1_500
    assert unknown.extra == 1_500
    assert unknown.maximum == 3_000


def test_dense_budget_scales_and_respects_ceiling() -> None:
    budget = scale_draw_budget(30, unknown=False)
    assert budget.initial <= DRAW_BUDGET_CEILING
    assert budget.extra <= DRAW_BUDGET_CEILING
    assert budget.maximum == budget.initial + budget.extra
    assert budget.maximum > 8_000
    unknown = scale_draw_budget(30, unknown=True)
    assert unknown.initial <= UNKNOWN_DRAW_BUDGET_CEILING
    assert unknown.maximum > 3_000


def test_negative_cap_is_rejected() -> None:
    with pytest.raises(ValueError):
        scale_draw_budget(0, unknown=False)


def test_companion_names_keep_default_and_suffixed_runs_separate() -> None:
    default_summary, default_report = companion_paths(
        Path("/tmp/scanfi_national/scanfi_2025_national_sample.csv")
    )
    assert default_summary.name == "sample_summary.json"
    assert default_report.name == "REPORT.md"
    summary, report = companion_paths(
        Path("/tmp/scanfi_national/scanfi_2025_national_sample_30.csv")
    )
    assert summary.name == "sample_summary_30.json"
    assert report.name == "REPORT_30.md"
