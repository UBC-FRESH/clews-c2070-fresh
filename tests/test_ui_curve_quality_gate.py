"""Unit tests for the pre-registered BC display quality gate."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import curve_quality_gate as gate


def smooth_curve(peak: float = 100.0) -> list[float]:
    return [
        round(peak * (1.0 - math.exp(-((age / 40.0) ** 2))), 4)
        for age in range(1, 201)
    ]


def base_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "display_kind": "exact",
        "local_n": "20",
        "local_bins": "5",
        "local_bec_share": "1.0",
        "local_v100_observed": "90",
        "cross_species": "False",
        "calibration_reason": "local_species_fit",
    }
    row.update(overrides)
    return row


def test_smooth_single_peak_curve_passes() -> None:
    assert gate.evaluate(base_row(), {"v2_potential": smooth_curve()}, "ok") == []


def test_adjacent_jump_fails() -> None:
    values = smooth_curve()
    values[100] += 150.0
    assert "adjacent_jump" in gate.evaluate(base_row(), {"v2_potential": values}, "ok")


def test_double_peak_with_terminal_plateau_fails() -> None:
    values = []
    for age in range(1, 201):
        if age <= 40:
            value = 2.0 * age
        elif age <= 70:
            value = 80.0 - (age - 40) * 1.2
        elif age <= 120:
            value = 44.0 + (age - 70) * 1.12
        else:
            value = 100.0
        values.append(value)
    assert "multiple_peaks" in gate.evaluate(base_row(), {"v2_potential": values}, "ok")


def test_flat_plateau_after_drop_fails() -> None:
    values = []
    for age in range(1, 201):
        if age <= 60:
            value = 1.667 * age
        elif age <= 90:
            value = 100.0 - (age - 60)
        else:
            value = 70.0
        values.append(value)
    assert "flat_plateau" in gate.evaluate(base_row(), {"v2_potential": values}, "ok")


def test_terminal_collapse_fails() -> None:
    values = []
    for age in range(1, 201):
        value = 1.43 * age if age <= 70 else max(0.0, 100.0 - (age - 70) * 0.62)
        values.append(value)
    assert "terminal_collapse" in gate.evaluate(base_row(), {"v2_potential": values}, "ok")


def test_unstable_vsane_anchor_never_certifies() -> None:
    assert "unstable_vsane" in gate.evaluate(base_row(), {"v2_potential": smooth_curve()}, "unstable")


def test_diagnostic_anchor_rule_is_narrow_and_fail_closed() -> None:
    # Only an unused unstable anchor can be downgraded, and only when it is
    # the sole remaining hard failure.
    assert gate.apply_diagnostic_anchor_rule(["unstable_vsane"], "rotation_weighted_5param") == ([], True)
    assert gate.apply_diagnostic_anchor_rule(["unstable_vsane"], "local_unimodal") == ([], True)
    # Any other failure keeps the certification failure.
    assert gate.apply_diagnostic_anchor_rule(
        ["unstable_vsane", "flat_plateau"], "rotation_weighted_5param"
    ) == (["unstable_vsane", "flat_plateau"], False)
    # A payload that actually consumes V_sane cannot use the diagnostic rule.
    assert gate.apply_diagnostic_anchor_rule(["unstable_vsane"], "vsane_anchor_5param") == (
        ["unstable_vsane"],
        False,
    )
    assert gate.method_uses_vsane("V_SANE_ANCHOR") is True
    assert gate.method_uses_vsane("local_binned_median") is False
    assert gate.method_uses_vsane(None) is False


def test_thin_exact_and_group_evidence_fail() -> None:
    row = base_row(local_n="5", local_bins="1")
    assert "exact_evidence" in gate.evaluate(row, {"v2_potential": smooth_curve()}, "ok")
    group = base_row(display_kind="group", local_n="9", local_bins="1")
    assert "group_evidence" in gate.evaluate(group, {"v2_potential": smooth_curve()}, "ok")


def test_missing_payload_fails() -> None:
    assert gate.evaluate(base_row(), {"v2_potential": None}, "ok") == ["payload_missing"]


def psp_points(species: str = "FD", zone: str = "CWH", low: float = 90, high: float = 110) -> list[dict[str, object]]:
    values = [low + (high - low) * index / 9 for index in range(10)]
    return [
        {"species": species, "bec": zone + "vm1", "group": "fir", "age": start + index + 0.5, "volume_wsV": value}
        for start in range(10, 111, 10)
        for index, value in enumerate(values)
    ]


def test_level_metrics_requires_enough_local_bins() -> None:
    row = base_row(species_key="FD", bec_zone="CWH")
    metrics = gate.level_metrics(row, [100.0] * 200, psp_points()[:4])
    assert metrics["status"] == "level_support"
    assert metrics["passed"] is False


def test_level_metrics_passes_at_local_median() -> None:
    row = base_row(species_key="FD", bec_zone="CWH")
    metrics = gate.level_metrics(row, [100.0] * 200, psp_points())
    assert metrics["status"] == "pass"
    assert metrics["median_abs_log"] == 0.0


def test_level_metrics_fails_when_curve_is_above_local_median() -> None:
    row = base_row(species_key="FD", bec_zone="CWH")
    metrics = gate.level_metrics(row, [150.0] * 200, psp_points())
    assert metrics["status"] == "fail"
    assert metrics["median_abs_log"] > 0.20


def test_level_metrics_requires_both_median_and_iqr() -> None:
    row = base_row(species_key="FD", bec_zone="CWH")
    points = psp_points(low=20, high=180)
    metrics = gate.level_metrics(row, [130.0] * 200, points, strict=True)
    assert metrics["status"] == "fail"
    assert metrics["iqr_share"] == 1.0
    assert metrics["median_abs_log"] > gate.LEVEL_MEDIAN_ABS_LOG_MAX


def test_evaluate_appends_level_failure() -> None:
    row = base_row(species_key="FD", bec_zone="CWH")
    level = gate.level_metrics(row, [150.0] * 200, psp_points())
    assert "level_local_median" in gate.evaluate(
        row, {"v2_potential": [150.0] * 200}, "ok", level
    )
