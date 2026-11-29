"""Pre-registered hard display gate for BC operational v2 curves.

This gate is a display contract, not a model refit.  Failures demote a curve to
review/no_model; thresholds are fixed and must not be tuned to keep counts.
"""

from __future__ import annotations

import math
from typing import Any

JUMP_ABS_MAX = 100.0
JUMP_FRACTION_MAX = 0.35
PEAK_PROMINENCE_FRACTION = 0.05
PLATEAU_FRACTION = 0.02
PLATEAU_MIN_AGES = 25
PLATEAU_DROP_FRACTION = 0.10
PLATEAU_LOOKBACK_AGES = 60
TERMINAL_COLLAPSE_FRACTION = 0.35
CMAI_AGE_MIN = 15.0
CMAI_AGE_MAX = 200.0
CMAI_VALUE_MIN = 0.5
CMAI_VALUE_MAX = 15.0
PEAK_AGE_MIN = 20.0
PEAK_AGE_MAX = 200.0
PEAK_TO_V100_MIN = 0.8
PEAK_TO_V100_MAX = 1.8
LEVEL_RATIO_MIN = 0.5
LEVEL_RATIO_MAX = 2.0


def _local_peaks(values: list[float]) -> int:
    """Count prominent maxima, including the start of a terminal plateau.

    A model curve that peaks early, dips, then climbs to a flat terminal
    plateau is still a double peak even though the plateau is not a strict
    local maximum.  Counting the plateau start closes that hole.
    """
    if len(values) < 3:
        return 0
    peak = max(values) if values else 0.0
    prominence = max(5.0, PEAK_PROMINENCE_FRACTION * peak)
    count = 0
    for index in range(1, len(values) - 1):
        value = values[index]
        starts_plateau = value == values[index + 1] and value > values[index - 1]
        if not starts_plateau and (value < values[index - 1] or value < values[index + 1]):
            continue
        left = min(values[max(0, index - 20):index] or [value])
        right = min(values[index + 1:index + 21] or [value])
        baseline = left if starts_plateau else max(left, right)
        if value - baseline >= prominence:
            count += 1
    return count


def _plateau_after_drop(values: list[float]) -> bool:
    """Flag a long flat tail that sits materially below an earlier local peak.

    This is the display signature seen in E6 BROADLEAF: the binned median
    steps down and then clips flat.  A legitimate plateau at the peak is not
    flagged.
    """
    peak = max(values) if values else 0.0
    if peak <= 0:
        return False
    index = 0
    while index < len(values) - PLATEAU_MIN_AGES:
        end = index + 1
        while end < len(values) and abs(values[end] - values[index]) <= PLATEAU_FRACTION * peak:
            end += 1
        if end - index >= PLATEAU_MIN_AGES and index >= 60:
            prior = values[max(0, index - PLATEAU_LOOKBACK_AGES):index] or [values[index]]
            prior_peak = max(prior)
            plateau = sum(values[index:end]) / (end - index)
            if prior_peak - plateau >= PLATEAU_DROP_FRACTION * peak:
                return True
        index = max(index + 1, end)
    return False


def _terminal_collapse(values: list[float]) -> bool:
    peak = max(values) if values else 0.0
    if peak <= 0:
        return False
    terminal = sum(values[-20:]) / min(20, len(values))
    return terminal < TERMINAL_COLLAPSE_FRACTION * peak


def evaluate(
    row: dict[str, Any],
    curve: dict[str, Any],
    anchor_quality: str | None,
) -> list[str]:
    """Return hard-gate failure codes for one casebook row and v2 curve."""
    failures: list[str] = []
    values = curve.get("v2_potential")
    if not isinstance(values, list) or len(values) != 200:
        return ["payload_missing"]
    if any(not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0
           for value in values):
        failures.append("array_nonfinite")

    v100 = float(values[99]) if values else 0.0
    peak = max(values)
    peak_age = values.index(peak) + 1
    jumps = [abs(values[index + 1] - values[index]) for index in range(199)]
    if jumps and (max(jumps) > JUMP_ABS_MAX or max(jumps) > JUMP_FRACTION_MAX * max(v100, 1.0)):
        failures.append("adjacent_jump")

    if _local_peaks(values) >= 2:
        failures.append("multiple_peaks")
    if _plateau_after_drop(values):
        failures.append("flat_plateau")
    if _terminal_collapse(values):
        failures.append("terminal_collapse")

    cmais = [(age, values[age - 1] / age) for age in range(1, 201) if values[age - 1] > 0]
    if not cmais:
        failures.append("no_volume")
    else:
        cmai_age, cmai_value = max(cmais, key=lambda item: item[1])
        if not (CMAI_AGE_MIN <= cmai_age <= CMAI_AGE_MAX):
            failures.append("cmai_age")
        if not (CMAI_VALUE_MIN <= cmai_value <= CMAI_VALUE_MAX):
            failures.append("cmai_value")
    if not (PEAK_AGE_MIN <= peak_age <= PEAK_AGE_MAX):
        failures.append("peak_age")
    if v100 <= 0 or not (PEAK_TO_V100_MIN <= peak / v100 <= PEAK_TO_V100_MAX):
        failures.append("peak_v100")
    if anchor_quality in {"unstable", "flagged"}:
        failures.append("unstable_vsane")

    display = str(row.get("display_kind") or "")
    local_n = float(row.get("local_n") or 0)
    local_bins = float(row.get("local_bins") or 0)
    if display == "group":
        if local_n < 10 or local_bins < 2:
            failures.append("group_evidence")
    else:
        if local_n < 10 or local_bins < 2:
            failures.append("exact_evidence")
        if float(row.get("local_bec_share") or 0) < 0.5:
            failures.append("bec_mixing")

    observed = row.get("local_v100_observed") or row.get("v100")
    if display != "group" or row.get("calibration_reason") != "donor_species_bec":
        try:
            observed_value = float(observed or 0)
        except ValueError:
            observed_value = 0.0
        if observed_value > 0:
            ratio = v100 / observed_value
            if not (LEVEL_RATIO_MIN <= ratio <= LEVEL_RATIO_MAX):
                failures.append("level")
    if row.get("cross_species") not in (None, "", "False"):
        failures.append("cross_species")
    return failures
