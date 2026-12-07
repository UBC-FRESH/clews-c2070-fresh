"""Focused regression tests for the national RSYC front end."""

from __future__ import annotations

import numpy as np
import pytest

from workflows.national.rsyc_front_end.build import _age_distribution
from workflows.national.rsyc_front_end.front_end import (
    FrontEndError,
    build_curve,
    c2_gap_at_J,
    raw_volume,
    search_curve,
)
from workflows.national.rsyc_front_end.inputs import (
    InputError,
    _require_complete_map,
    _require_final_layer_identity,
)

CHOSEN = tuple(float(value) for value in np.linspace(0.1, 100.0, 200))


def _sample_raw() -> np.ndarray:
    return raw_volume(
        166.21809210232,
        0.0293094320189197,
        1.03423280911212,
        0.000638469722672,
        model_id="test_curve",
    )


def test_fractional_target_selects_nearest_integer_age() -> None:
    """A 103.9 target must select age 104 with +0.1 error, not false zero."""
    result = search_curve(_sample_raw(), 103.9)
    assert result.status == "cmai_target_unreachable"
    assert result.candidate.age == 104
    assert result.candidate.error == pytest.approx(0.1, abs=1e-9)
    assert result.target_gap_years == pytest.approx(0.1, abs=1e-9)
    assert result.candidate.age != 103

    integral = search_curve(_sample_raw(), 111.0)
    assert integral.status == "built"
    assert integral.candidate.age == 111
    assert integral.candidate.error == 0.0


def test_q_at_or_below_two_thirds_is_c2_noncompliant() -> None:
    """q <= 2/3 must not be reported as C2-compliant."""
    assert c2_gap_at_J(1.0, 0.2, 120, q=0.5) == float("inf")
    assert c2_gap_at_J(1.0, 0.2, 120, q=2.0 / 3.0) == float("inf")
    assert c2_gap_at_J(1.0, 0.2, 120, q=1.0) == 0.0
    with pytest.raises(FrontEndError, match="q=0.5"):
        build_curve(np.ones(200), 120, 1.0, 0.2, q=0.5)


def test_complete_map_postcondition_rejects_missing_uid() -> None:
    with pytest.raises(InputError, match="missing 1 UIDs"):
        _require_complete_map("bc", {}, 485, 485, ["123"])
    with pytest.raises(InputError, match="covers 0 of 485"):
        _require_complete_map("bc", {}, 485, 485, [])


def test_final_layer_identity_rejects_array_mismatch() -> None:
    final_layer = {"1": {"chosen": list(CHOSEN)}}
    assert _require_final_layer_identity("BC", {"1": CHOSEN}, final_layer) == 1
    storage_rounding = list(CHOSEN)
    storage_rounding[0] += 5e-7
    assert _require_final_layer_identity(
        "BC", {"1": CHOSEN}, {"1": {"chosen": storage_rounding}}
    ) == 1
    changed = list(CHOSEN)
    changed[0] += 1.0
    with pytest.raises(InputError, match="chosen arrays differ"):
        _require_final_layer_identity(
            "BC", {"1": CHOSEN}, {"1": {"chosen": changed}}
        )


def test_target_distribution_preserves_fractional_ages() -> None:
    distribution = _age_distribution([103.9, 103.9, 104.0, 76.5])
    assert distribution == {"76.5": 1, "103.9": 2, "104": 1}
