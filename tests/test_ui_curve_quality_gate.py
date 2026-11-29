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


def test_thin_exact_and_group_evidence_fail() -> None:
    row = base_row(local_n="5", local_bins="1")
    assert "exact_evidence" in gate.evaluate(row, {"v2_potential": smooth_curve()}, "ok")
    group = base_row(display_kind="group", local_n="9", local_bins="1")
    assert "group_evidence" in gate.evaluate(group, {"v2_potential": smooth_curve()}, "ok")


def test_missing_payload_fails() -> None:
    assert gate.evaluate(base_row(), {"v2_potential": None}, "ok") == ["payload_missing"]
