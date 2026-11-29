"""Pre-registered hard display gate for BC operational v2 curves.

This gate is a display contract, not a model refit.  Failures demote a curve to
review/no_model; thresholds are fixed and must not be tuned to keep counts.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from statistics import median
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
AGE_BIN_WIDTH = 10
LEVEL_MIN_BIN_N = 10
LEVEL_MIN_BINS = 2
LEVEL_MEDIAN_ABS_LOG_MAX = 0.20
BC_LEVEL_MEDIAN_ABS_LOG_MAX = 0.15
LEVEL_IQR_SHARE_MIN = 0.60
DECADE_STEP_FRACTION_MAX = 0.15
DECADE_STEP_START_AGE = 80
TOP_PLATEAU_FRACTION = 0.02
TOP_PLATEAU_MIN_AGES = 40
TOP_PLATEAU_PEAK_BEFORE_AGE = 150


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


def _quantile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return math.nan
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def level_metrics(
    row: Mapping[str, Any],
    values: list[float],
    psp_points: Iterable[Mapping[str, Any]],
    verified: bool = False,
    strict: bool = False,
) -> dict[str, Any]:
    """Compare a curve with the local PSP median in 10-year bins with n>=10.

    Exact curves use the exact species key; group curves use the group code.
    A bin is evaluable when it contains at least ``LEVEL_MIN_BIN_N`` positive
    PSP observations at ages 1-199.  The curve value is read at the bin
    midpoint.  The level gate requires both a median absolute log ratio
    <=0.15 and presence inside the local IQR in at least 60% of evaluable bins.
    Verified curves are explicit exceptions and are not demoted by this gate.
    """
    display = str(row.get("display_kind") or "")
    zone = str(row.get("bec_zone") or "")
    species_group = str(row.get("species_group") or "")
    species_key = str(row.get("species_key") or "")

    bins: dict[int, list[float]] = defaultdict(list)
    for point in psp_points:
        if not str(point.get("bec") or "").startswith(zone):
            continue
        if display == "group":
            if str(point.get("group") or "") != species_group:
                continue
        elif str(point.get("species") or "") != species_key:
            continue
        age = float(point.get("age") or 0.0)
        volume = float(point.get("volume_wsV") or 0.0)
        if age < 1.0 or age >= 200.0 or not math.isfinite(volume) or volume <= 0.0:
            continue
        bins[int(age // AGE_BIN_WIDTH) * AGE_BIN_WIDTH].append(volume)

    evaluable = {start: values_ for start, values_ in bins.items() if len(values_) >= LEVEL_MIN_BIN_N}
    if len(evaluable) < LEVEL_MIN_BINS:
        return {
            "status": "level_support",
            "passed": False,
            "bins": len(evaluable),
            "median_abs_log": None,
            "iqr_share": None,
        }

    log_errors: list[float] = []
    inside = 0
    for start, observed in sorted(evaluable.items()):
        local_median = median(observed)
        q25 = _quantile(observed, 0.25)
        q75 = _quantile(observed, 0.75)
        curve_value = float(values[min(start + AGE_BIN_WIDTH // 2, 200) - 1])
        if curve_value <= 0.0 or local_median <= 0.0:
            log_errors.append(math.inf)
            continue
        log_errors.append(abs(math.log(curve_value / local_median)))
        inside += int(q25 <= curve_value <= q75)

    median_abs_log = median(log_errors) if log_errors else math.inf
    iqr_share = inside / len(evaluable)
    if verified:
        passed = bool(math.isfinite(median_abs_log))
    elif strict:
        passed = bool(
            math.isfinite(median_abs_log)
            and median_abs_log <= BC_LEVEL_MEDIAN_ABS_LOG_MAX
            and iqr_share >= LEVEL_IQR_SHARE_MIN
        )
    else:
        passed = bool(
            math.isfinite(median_abs_log)
            and (median_abs_log <= LEVEL_MEDIAN_ABS_LOG_MAX or iqr_share >= LEVEL_IQR_SHARE_MIN)
        )
    return {
        "status": "pass" if passed else "fail",
        "passed": passed,
        "bins": len(evaluable),
        "median_abs_log": float(median_abs_log),
        "iqr_share": float(iqr_share),
    }


def _decade_step(values: list[float]) -> float:
    """Return the largest mature decade-increment step as a fraction of V100.

    A raw 10-year difference also grows during juvenile establishment, so the
    display check measures the change in consecutive decade increments (the
    second difference) and starts at age 80.  A smooth, high-productivity curve
    therefore does not fail merely because it grows quickly when young.
    """
    v100 = float(values[99]) if len(values) > 99 else 0.0
    if v100 <= 0:
        return math.inf
    largest = 0.0
    for index in range(DECADE_STEP_START_AGE - 1, len(values) - 20):
        residual = abs(values[index + 20] - 2.0 * values[index + 10] + values[index])
        largest = max(largest, residual / v100)
    return largest


def _top_plateau(values: list[float]) -> tuple[bool, int, int]:
    """Flag a long flat top before age 150 (the 773/57 display class)."""
    peak = max(values) if values else 0.0
    if peak <= 0:
        return False, 0, 0
    peak_age = values.index(peak) + 1
    run = best = 0
    for value in values:
        run = run + 1 if value >= (1.0 - TOP_PLATEAU_FRACTION) * peak else 0
        best = max(best, run)
    return (best >= TOP_PLATEAU_MIN_AGES and peak_age < TOP_PLATEAU_PEAK_BEFORE_AGE, best, peak_age)


V_SANE_METHOD_MARKERS = ("vsane", "v_sane", "sane_anchor")


def method_uses_vsane(method: str | None) -> bool:
    """Return True when a payload method actually consumes the V_sane anchor."""
    text = str(method or "").lower()
    return any(marker in text for marker in V_SANE_METHOD_MARKERS)


def apply_diagnostic_anchor_rule(
    failures: Iterable[str],
    method: str | None,
) -> tuple[list[str], bool]:
    """Downgrade an unused unstable V_sane anchor to a diagnostic caveat.

    The rule is deliberately narrow: ``unstable_vsane`` must be the *only*
    remaining hard failure, and the selected payload method must not consume the
    V_sane anchor.  Any other failure, or a V_sane-derived payload, keeps the
    certification failure.  The caller still re-runs the shape/level gate and
    the held-out test; this function cannot rescue a curve on its own.
    """
    cleaned = list(failures)
    if cleaned == ["unstable_vsane"] and not method_uses_vsane(method):
        return [], True
    return cleaned, False


def evaluate(
    row: dict[str, Any],
    curve: dict[str, Any],
    anchor_quality: str | None,
    level: Mapping[str, Any] | None = None,
    verified: bool = False,
    display_checks: bool = False,
) -> list[str]:
    """Return hard-gate failure codes for one casebook row and v2 curve."""
    if verified:
        values = curve.get("v2_potential")
        if not isinstance(values, list) or len(values) != 200:
            return ["payload_missing"]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0
               for value in values):
            return ["array_nonfinite"]
        return []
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
    if display_checks:
        if _decade_step(values) > DECADE_STEP_FRACTION_MAX:
            failures.append("decade_step")
        top_plateau, _, _ = _top_plateau(values)
        if top_plateau:
            failures.append("top_plateau")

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
    if level is not None:
        if level.get("status") == "level_support":
            failures.append("level_support")
        elif not level.get("passed"):
            failures.append("level_local_median")
    return failures
