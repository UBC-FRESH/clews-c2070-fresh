"""Deterministic unimodal PCHIP fallback for local binned yield curves.

The fallback is pre-registered: it uses the same ten-year bin medians as the
five-parameter fit, finds the maximum bin, and builds a monotone non-decreasing
PCHIP from age 0 to that peak and a monotone non-increasing PCHIP from the peak
to age 200.  The construction removes bin-noise multiple peaks by construction.
It does not add a new threshold, rescale the level, or choose a peak from a
fitted curve.

A cumulative maximum/minimum envelope can contain equal-y steps.  Those steps
would be read as a plateau start by the display gate, so equal-y anchors are
collapsed (keeping the last anchor on the rising side and the first on the
falling side).  The resulting PCHIP is strictly monotone on each side.  Beyond
the last observed bin the curve holds the last monotone anchor, which is the
honest no-data plateau; the existing display gate decides whether that is
acceptable.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

AGES = np.arange(1, 201, dtype=float)
MAX_AGE = 200.0
MIN_BINS = 2


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError("unimodal_fit: " + message)


def _clean_bins(bins: pd.DataFrame) -> pd.DataFrame:
    """Return finite positive bins on the annual display grid, sorted by age."""
    _require(isinstance(bins, pd.DataFrame), "bins must be a DataFrame")
    if bins.empty:
        return bins.iloc[0:0]
    required = {"age", "median"}
    missing = required - set(bins.columns)
    _require(not missing, f"bins missing columns: {sorted(missing)}")
    frame = bins.copy()
    frame["age"] = pd.to_numeric(frame["age"], errors="coerce")
    frame["median"] = pd.to_numeric(frame["median"], errors="coerce")
    frame = frame[
        frame["age"].notna()
        & frame["median"].notna()
        & (frame["age"] > 0)
        & (frame["age"] <= MAX_AGE)
        & (frame["median"] > 0)
    ]
    return frame.sort_values("age").drop_duplicates("age").reset_index(drop=True)


def _monotone_anchors(
    x: np.ndarray,
    y: np.ndarray,
    increasing: bool,
) -> tuple[np.ndarray, np.ndarray]:
    """Return distinct-y monotone anchors for one PCHIP side.

    A cumulative envelope can repeat a value across ages.  PCHIP through the
    repeated anchors is flat between them and the display gate counts each
    plateau start as a second peak.  Collapsing equal-y anchors keeps the
    envelope shape without creating gate-visible flat steps.
    """
    values = np.maximum.accumulate(y) if increasing else np.minimum.accumulate(y)
    keep: list[int] = []
    for index, value in enumerate(values):
        if increasing:
            if index == len(values) - 1 or value != values[index + 1]:
                keep.append(index)
        else:
            if index == 0 or value != values[index - 1]:
                keep.append(index)
    return x[keep], values[keep]


def unimodal_pchip(
    bins: pd.DataFrame,
    ages: Sequence[float] | np.ndarray = AGES,
) -> np.ndarray | None:
    """Fit the pre-registered unimodal PCHIP through ten-year bin medians.

    Returns a non-negative annual array on ``ages`` or ``None`` when fewer than
    two usable bins are available.  The peak is the maximum bin median; no
    five-parameter or VDYP peak is substituted.
    """
    frame = _clean_bins(bins)
    if len(frame) < MIN_BINS:
        return None
    ages_array = np.asarray(ages, dtype=float)
    x = frame["age"].to_numpy(float)
    y = frame["median"].to_numpy(float)
    peak_index = int(np.argmax(y))
    peak_age = float(x[peak_index])
    peak_volume = float(y[peak_index])

    left_x = np.concatenate([[0.0], x[: peak_index + 1]])
    left_y = np.concatenate([[0.0], y[: peak_index + 1]])
    left_x, left_y = _monotone_anchors(left_x, left_y, increasing=True)
    _require(len(left_x) >= 2, "left side needs at least two distinct anchors")
    left = PchipInterpolator(left_x, left_y, extrapolate=False)

    if peak_age >= MAX_AGE:
        values = left(ages_array)
        values = np.where(np.isfinite(values), values, peak_volume)
        return np.clip(values, 0.0, None)

    right_x = np.concatenate([x[peak_index:], [MAX_AGE]])
    right_y = np.concatenate([y[peak_index:], [peak_volume]])
    right_x, right_y = _monotone_anchors(right_x, right_y, increasing=False)
    if len(right_x) < 2:
        values = np.array(
            [left(age) if age <= peak_age else peak_volume for age in ages_array],
            dtype=float,
        )
        return np.clip(values, 0.0, None)
    right = PchipInterpolator(right_x, right_y, extrapolate=False)

    values = np.empty_like(ages_array)
    for index, age in enumerate(ages_array):
        if age <= peak_age:
            value = left(age)
            fallback = left_y[-1]
        else:
            value = right(age)
            fallback = right_y[-1]
        values[index] = value if math.isfinite(float(value)) else float(fallback)
    return np.clip(values, 0.0, None)


def curve_at_ages(curve: np.ndarray, ages: Sequence[float]) -> np.ndarray:
    """Read an annual 1..200 curve at arbitrary ages, clipping to the grid."""
    values = np.asarray(curve, dtype=float)
    _require(values.shape == AGES.shape, "curve must contain 200 annual values")
    indices = np.clip(np.rint(np.asarray(ages, dtype=float)).astype(int) - 1, 0, len(values) - 1)
    return values[indices]


def median_abs_log_bias(curve: np.ndarray, bins: pd.DataFrame) -> float:
    """Median absolute log ratio of a curve against bin medians."""
    frame = _clean_bins(bins)
    if frame.empty:
        return math.nan
    predicted = curve_at_ages(curve, frame["age"])
    observed = frame["median"].to_numpy(float)
    mask = np.isfinite(predicted) & np.isfinite(observed) & (predicted > 0) & (observed > 0)
    if not mask.any():
        return math.nan
    return float(np.median(np.abs(np.log(predicted[mask] / observed[mask]))))


def heldout_unimodal(bins: pd.DataFrame) -> float:
    """Fit the unimodal PCHIP on younger bins, test older bin medians.

    The split is the median bin age, matching the five-parameter held-out rule.
    The older bins are never used to construct the test curve.
    """
    frame = _clean_bins(bins)
    if len(frame) < MIN_BINS:
        return math.nan
    split = float(frame["age"].median())
    train = frame[frame["age"] <= split]
    test = frame[frame["age"] > split]
    if len(train) < MIN_BINS or test.empty:
        return math.nan
    curve = unimodal_pchip(train)
    if curve is None:
        return math.nan
    return median_abs_log_bias(curve, test)
