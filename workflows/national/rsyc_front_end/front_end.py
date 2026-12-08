"""National RSYC smoothstep front end.

The construction is the accepted QC taper copied into a reusable module:

``S(t) = 6t^5 - 15t^4 + 10t^3``
``g(a) = 1 - (1-s) * (1 - S((a/J)**p))`` for ``a < J``
``g(a) = 1`` at and after ``J``
``chosen(a) = g(a) * raw(a)``

``J_base = argmax(raw) + 1``.  Candidate ``J`` values are ``J_base`` plus the
10-year grid from the first multiple of 10 at or above ``J_base`` through 200.
``p`` is searched over 0.20-5.00 and ``s`` over 0.00-0.95 using the accepted
coarse/fine grid.  Hard checks are raw backend exact at/after ``J``, C2 at
``J``, total inflections 2-3 (Gaussian sigma = 5 years), and a chosen CMAI age
that is not 2, 20, or 24.

Selection minimises ``|chosen CMAI age - target|``; ties break on fewer
inflections, lower maximum annual absolute second difference on the front, and
lower mature delta.  No curve is forced when the target is unreachable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter1d

AGES = np.arange(1.0, 201.0)
S_VALUES = np.round(np.arange(0.0, 0.951, 0.01), 10)
P_MIN, P_MAX = 0.2, 5.0
P_COARSE_STEP = 0.2
P_FINE_STEP = 0.01
P_FINE_RADIUS = 0.2
C2_TOL = 1e-8
INFLECTION_SIGMA = 5.0
MATURE_LO, MATURE_HI = 100, 150
LATE_LO, LATE_HI = 151, 200
BAD_CMAI_AGES = frozenset((2, 20, 24))
TARGET_MIN, TARGET_MAX = 20.0, 200.0
TARGET_EXACT_TOL = 0.5e-9


class FrontEndError(ValueError):
    """Raised when a curve cannot be built without violating the contract."""


@dataclass(frozen=True)
class FrontCandidate:
    """One hard-check-valid (or best-attempt) front for a fixed J."""

    J: int
    p: float
    s: float
    age: int
    error: float
    inflections: int
    c2_gap_at_J: float
    raw_backend_exact: bool
    max_f2: float
    mature_delta: float
    late_delta: float
    valid: bool
    curve: np.ndarray
    used_full_p_grid: bool


@dataclass(frozen=True)
class FrontResult:
    """Best candidate across the national J candidate grid."""

    J_base: int
    candidate_J: tuple[int, ...]
    candidate: FrontCandidate
    reachable_ages: tuple[int, ...]
    status: str
    nearest_achievable_age: int | None
    target_gap_years: float | None


def smoothstep(values: np.ndarray) -> np.ndarray:
    """Return the quintic smoothstep S(t)."""
    return 6.0 * values**5 - 15.0 * values**4 + 10.0 * values**3


def raw_volume(
    b1: float,
    b2: float,
    b3: float,
    b4: float,
    *,
    model_id: str | None = None,
) -> np.ndarray:
    """Evaluate the published RSYC Chapman-Richards curve over ages 1-200."""
    parameters = (float(b1), float(b2), float(b3), float(b4))
    if not all(np.isfinite(value) for value in parameters):
        raise FrontEndError(f"non-finite RSYC coefficients for model {model_id!r}")
    b1_value, b2_value, b3_value, b4_value = parameters
    if b1_value <= 0.0 or b2_value <= 0.0 or b3_value <= 0.0:
        raise FrontEndError(
            f"non-positive b1/b2/b3 for model {model_id!r}: "
            f"{b1_value}, {b2_value}, {b3_value}"
        )
    volume = (
        b1_value
        * np.exp(-b4_value * AGES)
        * (1.0 - np.exp(-b2_value * AGES)) ** b3_value
    )
    if not np.isfinite(volume).all() or (volume < 0.0).any():
        raise FrontEndError(f"invalid RSYC volume for model {model_id!r}")
    return volume


def build_curve(
    raw: np.ndarray,
    J: int,
    p: float,
    s: float,
    *,
    q: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Build ``chosen`` and the front scale for one J/p/s/q candidate."""
    if raw.shape != AGES.shape:
        raise FrontEndError(f"raw curve shape {raw.shape}, expected {AGES.shape}")
    if not 1 <= J <= len(AGES):
        raise FrontEndError(f"J outside 1-200: {J}")
    if not P_MIN <= p <= P_MAX:
        raise FrontEndError(f"p outside {P_MIN}-{P_MAX}: {p}")
    if not 0.0 <= s <= 1.0:
        raise FrontEndError(f"s outside 0-1: {s}")
    if q <= 2.0 / 3.0:
        raise FrontEndError(
            f"three-parameter q={q} <= 2/3 cannot satisfy C2 at J={J}"
        )

    curve = raw.copy()
    scale = np.ones(0, dtype=float)
    if J > 1:
        front_ages = AGES[: J - 1]
        u = 1.0 - smoothstep((front_ages / J) ** p)
        if q == 1.0:
            scale = 1.0 - (1.0 - s) * u
        else:
            scale = 1.0 - (1.0 - s) * np.power(np.maximum(u, 0.0), q)
        curve[: J - 1] = scale * raw[: J - 1]
    return curve, scale


def shape_error_rows(
    curves: np.ndarray,
    raw: np.ndarray,
    low: int,
    high: int,
    reference_age: int,
) -> np.ndarray:
    """Median absolute log shape difference over an age window."""
    mask = (AGES >= low) & (AGES <= high)
    reference = curves[:, reference_age - 1]
    raw_reference = raw[reference_age - 1]
    left = curves[:, mask] / reference[:, None]
    right = raw[mask] / raw_reference
    return np.median(np.abs(np.log(left / right)), axis=1)


def evaluate_p(raw: np.ndarray, J: int, p: float) -> dict[str, np.ndarray]:
    """Evaluate every s value for one p and J."""
    n_s = len(S_VALUES)
    curves = np.empty((n_s, len(AGES)), dtype=float)
    if J > 1:
        front = raw[: J - 1]
        scale = S_VALUES[:, None] + (1.0 - S_VALUES[:, None]) * smoothstep(
            (AGES[: J - 1] / J) ** p
        )[None, :]
        curves[:, : J - 1] = scale * front[None, :]
    curves[:, J - 1 :] = raw[J - 1 :]

    mai = curves / AGES
    age = np.argmax(mai, axis=1) + 1
    cmai = mai[np.arange(n_s), age - 1]
    if J >= 3:
        max_f2 = np.max(np.abs(np.diff(curves[:, :J], n=2, axis=1)), axis=1)
    else:
        max_f2 = np.zeros(n_s, dtype=float)
    mature = shape_error_rows(curves, raw, MATURE_LO, MATURE_HI, MATURE_LO)
    late = shape_error_rows(curves, raw, LATE_LO, LATE_HI, LATE_LO)
    return {
        "p": np.full(n_s, p),
        "s": S_VALUES.copy(),
        "age": age.astype(int),
        "cmai": cmai,
        "max_f2": max_f2,
        "mature": mature,
        "late": late,
    }


def merge_rows(rows: list[dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    """Concatenate per-p evaluation dictionaries."""
    return {key: np.concatenate([row[key] for row in rows]) for key in rows[0]}


def build_candidates(
    raw: np.ndarray,
    J: int,
    p_values: np.ndarray,
    s_values: np.ndarray,
) -> np.ndarray:
    """Vectorised candidate matrix for one J."""
    curves = np.empty((len(p_values), len(AGES)), dtype=float)
    if J > 1:
        scale = s_values[:, None] + (1.0 - s_values[:, None]) * smoothstep(
            (AGES[None, : J - 1] / J) ** p_values[:, None]
        )
        curves[:, : J - 1] = scale * raw[None, : J - 1]
    curves[:, J - 1 :] = raw[J - 1 :]
    return curves


def inflection_counts(curves: np.ndarray) -> np.ndarray:
    """Count significant second-derivative sign changes on smoothed curves."""
    smoothed = gaussian_filter1d(
        curves, sigma=INFLECTION_SIGMA, mode="reflect", axis=1
    )
    second = np.diff(smoothed, n=2, axis=1)
    signs = np.sign(second)
    significant = np.abs(second) > 1e-9
    counts = np.empty(len(curves), dtype=int)
    for index in range(len(curves)):
        row_signs = signs[index][significant[index]]
        counts[index] = (
            int(np.count_nonzero(row_signs[1:] != row_signs[:-1]))
            if row_signs.size > 1
            else 0
        )
    return counts


def c2_gap_at_J(p: float, s: float, J: int, *, q: float = 1.0) -> float:
    """Analytic value/slope/curvature gap at the join J.

    For the three-parameter taper ``g=1-(1-s)(1-S(u))**q`` the join behaviour
    is governed by ``u=(a/J)**p`` and ``1-S(u) ~ (1-u)**3`` at ``u=1``.
    The second derivative of ``g`` is proportional to
    ``(1-u)**(3q-2)``; it therefore vanishes only for ``q > 2/3``.  A
    ``q <= 2/3`` candidate is explicitly non-compliant and is rejected by
    returning infinity (and by ``build_curve`` raising a labelled error).
    """
    if q <= 2.0 / 3.0:
        return float("inf")
    return 0.0


def select_valid(
    row_set: dict[str, np.ndarray],
    raw: np.ndarray,
    J: int,
    target: float,
) -> tuple[int | None, int | None, bool]:
    """Select the accepted valid candidate at one J, or fail softly."""
    abs_error = np.abs(row_set["age"] - target)
    for error in np.unique(abs_error):
        candidates = np.flatnonzero(abs_error == error)
        candidates = candidates[~np.isin(row_set["age"][candidates], list(BAD_CMAI_AGES))]
        if candidates.size == 0:
            continue
        inflections = inflection_counts(
            build_candidates(
                raw,
                J,
                row_set["p"][candidates],
                row_set["s"][candidates],
            )
        )
        valid_local = np.flatnonzero((inflections >= 2) & (inflections <= 3))
        if valid_local.size == 0:
            continue
        selected = candidates[valid_local]
        selected_inflections = inflections[valid_local]
        order = np.lexsort(
            (
                row_set["mature"][selected],
                row_set["max_f2"][selected],
                selected_inflections,
            )
        )
        return int(selected[order[0]]), int(selected_inflections[order[0]]), True
    return None, None, False


def select_soft(row_set: dict[str, np.ndarray], target: float) -> int:
    """Nearest available candidate when no hard-check-valid row exists."""
    abs_error = np.abs(row_set["age"] - target)
    candidates = np.flatnonzero(abs_error == abs_error.min())
    allowed = [
        candidate
        for candidate in candidates
        if int(row_set["age"][candidate]) not in BAD_CMAI_AGES
    ]
    if not allowed:
        allowed = list(range(len(row_set["age"])))
    candidates = np.asarray(allowed, dtype=int)
    order = np.lexsort((row_set["mature"][candidates], row_set["max_f2"][candidates]))
    return int(candidates[order[0]])


def candidate_J_values(j_base: int) -> tuple[int, ...]:
    """J_base plus the 10-year grid from the first multiple of 10 >= J_base."""
    first = ((j_base + 9) // 10) * 10
    grid = range(first, 201, 10)
    return tuple(sorted({j_base, *grid}))


def search_j(raw: np.ndarray, J: int, target: float) -> FrontCandidate:
    """Run the accepted coarse/fine p search for one J."""
    coarse_p = np.round(np.arange(P_MIN, P_MAX + 1e-9, P_COARSE_STEP), 10)
    coarse = merge_rows([evaluate_p(raw, J, float(p)) for p in coarse_p])
    index, _, coarse_valid = select_valid(coarse, raw, J, target)
    centre = (
        float(coarse["p"][index])
        if coarse_valid
        else float(coarse["p"][select_soft(coarse, target)])
    )
    fine_p = np.round(
        np.arange(
            max(P_MIN, centre - P_FINE_RADIUS),
            min(P_MAX, centre + P_FINE_RADIUS) + 1e-9,
            P_FINE_STEP,
        ),
        10,
    )
    local_p = np.unique(np.concatenate([coarse["p"], fine_p]))
    local = merge_rows([evaluate_p(raw, J, float(p)) for p in local_p])
    index, _, valid = select_valid(local, raw, J, target)
    used_full = False

    if not valid or abs(float(local["age"][index]) - target) > TARGET_EXACT_TOL:
        full_p = np.round(np.arange(P_MIN, P_MAX + 1e-9, P_FINE_STEP), 10)
        local = merge_rows([evaluate_p(raw, J, float(p)) for p in full_p])
        index, _, valid = select_valid(local, raw, J, target)
        used_full = True
        if not valid:
            index = select_soft(local, target)

    p = float(local["p"][index])
    s = float(local["s"][index])
    curve, _ = build_curve(raw, J, p, s)
    age = int(np.argmax(curve / AGES)) + 1
    inflections = int(inflection_counts(curve[None, :])[0])
    max_f2 = (
        float(np.max(np.abs(np.diff(curve[:J], n=2)))) if J >= 3 else 0.0
    )
    mature = float(
        shape_error_rows(curve[None, :], raw, MATURE_LO, MATURE_HI, MATURE_LO)[0]
    )
    late = float(
        shape_error_rows(curve[None, :], raw, LATE_LO, LATE_HI, LATE_LO)[0]
    )
    raw_exact = bool(np.array_equal(curve[J - 1 :], raw[J - 1 :]))
    c2_gap = c2_gap_at_J(p, s, J)
    hard_valid = (
        raw_exact
        and c2_gap <= C2_TOL
        and inflections in (2, 3)
        and age not in BAD_CMAI_AGES
    )
    return FrontCandidate(
        J=J,
        p=p,
        s=s,
        age=age,
        error=float(age - target),
        inflections=inflections,
        c2_gap_at_J=c2_gap,
        raw_backend_exact=raw_exact,
        max_f2=max_f2,
        mature_delta=mature,
        late_delta=late,
        valid=hard_valid,
        curve=curve,
        used_full_p_grid=used_full,
    )


def search_curve(raw: np.ndarray, target: float) -> FrontResult:
    """Search all candidate J values and return the selected front."""
    j_base = int(np.argmax(raw)) + 1
    candidate_J = candidate_J_values(j_base)
    attempts = [search_j(raw, J, target) for J in candidate_J]
    valid = [attempt for attempt in attempts if attempt.valid]
    pool = valid if valid else attempts
    best = min(
        pool,
        key=lambda row: (
            abs(row.error),
            row.inflections,
            row.max_f2,
            row.mature_delta,
        ),
    )
    reachable_ages = tuple(sorted({attempt.age for attempt in valid}))
    if not valid:
        return FrontResult(
            J_base=j_base,
            candidate_J=candidate_J,
            candidate=best,
            reachable_ages=(),
            status="failed",
            nearest_achievable_age=None,
            target_gap_years=None,
        )
    if abs(best.error) <= TARGET_EXACT_TOL:
        return FrontResult(
            J_base=j_base,
            candidate_J=candidate_J,
            candidate=best,
            reachable_ages=reachable_ages,
            status="built",
            nearest_achievable_age=None,
            target_gap_years=None,
        )
    return FrontResult(
        J_base=j_base,
        candidate_J=candidate_J,
        candidate=best,
        reachable_ages=reachable_ages,
        status="cmai_target_unreachable",
        nearest_achievable_age=best.age,
        target_gap_years=float(abs(best.age - target)),
    )


def curve_metrics(
    raw: np.ndarray,
    chosen: np.ndarray,
    target: float,
    *,
    p: float | None,
    s: float,
    J: int,
    q: float,
    construction: str,
) -> dict[str, Any]:
    """Compute report metrics and hard checks for any retained curve."""
    if chosen.shape != raw.shape:
        raise FrontEndError("raw and chosen curve shapes differ")
    raw_mai = raw / AGES
    chosen_mai = chosen / AGES
    raw_age = int(np.argmax(raw_mai)) + 1
    chosen_age = int(np.argmax(chosen_mai)) + 1
    inflections = int(inflection_counts(chosen[None, :])[0])
    raw_exact = bool(np.array_equal(chosen[J - 1 :], raw[J - 1 :]))
    c2_gap = (
        c2_gap_at_J(float(p), s, J, q=q)
        if p is not None
        else 0.0
    )
    allowed_age = chosen_age not in BAD_CMAI_AGES
    all_pass = raw_exact and c2_gap <= C2_TOL and inflections in (2, 3) and allowed_age
    front = chosen[: J - 1] / raw[: J - 1] if J > 1 else np.ones(0)
    max_f2 = (
        float(np.max(np.abs(np.diff(chosen[:J], n=2)))) if J >= 3 else 0.0
    )
    return {
        "p": p,
        "s": s,
        "J": J,
        "q": q,
        "construction": construction,
        "cmai_age_raw": raw_age,
        "cmai_value_raw": float(raw_mai[raw_age - 1]),
        "cmai_age_chosen": chosen_age,
        "cmai_value_chosen": float(chosen_mai[chosen_age - 1]),
        "cmai_ratio": float(chosen_mai[chosen_age - 1] / raw_mai[raw_age - 1]),
        "cmai_age_error_years": float(chosen_age - target),
        "abs_cmai_age_error_years": float(abs(chosen_age - target)),
        "mature_delta": float(
            shape_error_rows(
                chosen[None, :], raw, MATURE_LO, MATURE_HI, MATURE_LO
            )[0]
        ),
        "late_delta": float(
            shape_error_rows(chosen[None, :], raw, LATE_LO, LATE_HI, LATE_LO)[0]
        ),
        "g_at_1": float(front[0]) if front.size else 1.0,
        "g_at_J_minus_1": float(front[-1]) if front.size else 1.0,
        "max_front_second_difference": max_f2,
        "raw_backend_exact": raw_exact,
        "c2_gap_at_J": c2_gap,
        "inflections": inflections,
        "cmai_age_allowed": allowed_age,
        "all_pass": bool(all_pass),
    }
