"""Unit tests for the pre-registered unimodal PCHIP fallback."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.analysis import unimodal_fit


def _bins(ages: list[float], medians: list[float], n: int = 20) -> pd.DataFrame:
    return pd.DataFrame({"age": ages, "median": medians, "n": [n] * len(ages)})


def test_unimodal_curve_is_finite_nonnegative_and_single_peaked() -> None:
    bins = _bins(
        [15, 25, 35, 45, 55, 65, 75, 85, 95, 105, 115],
        [10, 80, 160, 150, 230, 210, 300, 270, 360, 340, 380],
    )
    curve = unimodal_fit.unimodal_pchip(bins)
    assert curve is not None
    assert curve.shape == (200,)
    assert np.all(np.isfinite(curve))
    assert np.all(curve >= 0)
    peak = int(np.argmax(curve))
    assert np.all(np.diff(curve[: peak + 1]) >= -1e-9)
    assert np.all(np.diff(curve[peak:]) <= 1e-9)
    # A monotone side has no second prominent local maximum.
    assert np.count_nonzero(np.diff(np.sign(np.diff(curve))) < 0) <= 1


def test_oldest_bin_peak_rises_to_a_plateau() -> None:
    bins = _bins([15, 25, 35, 45, 55], [20, 60, 100, 140, 180])
    curve = unimodal_fit.unimodal_pchip(bins)
    assert curve is not None
    assert curve[54] == curve[-1]
    assert np.all(np.diff(curve) >= -1e-9)


def test_peak_is_the_maximum_bin_not_a_fitted_peak() -> None:
    bins = _bins([15, 25, 35, 45, 55, 65], [10, 50, 120, 90, 70, 60])
    curve = unimodal_fit.unimodal_pchip(bins)
    assert curve is not None
    assert int(np.argmax(curve)) + 1 == 35


def test_heldout_uses_only_the_younger_bins() -> None:
    bins = _bins([15, 25, 35, 45, 55, 65, 75], [10, 40, 90, 140, 180, 220, 260])
    split = float(bins["age"].median())
    young = bins[bins["age"] <= split]
    changed = bins.copy()
    changed.loc[changed["age"] > split, "median"] *= 10.0
    changed_young = changed[changed["age"] <= split]
    assert np.allclose(
        unimodal_fit.unimodal_pchip(young),
        unimodal_fit.unimodal_pchip(changed_young),
    )
    first = unimodal_fit.heldout_unimodal(bins)
    second = unimodal_fit.heldout_unimodal(changed)
    assert math.isfinite(first)
    assert second > first


def test_insufficient_bins_returns_none() -> None:
    assert unimodal_fit.unimodal_pchip(_bins([15], [10])) is None
    assert math.isnan(unimodal_fit.heldout_unimodal(_bins([15], [10])))
