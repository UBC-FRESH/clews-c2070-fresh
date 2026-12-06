"""RSYC natural transform v2: domain-specific 10-year ratio models.

The v1 transform rescaled the raw RSYC age axis with a BC natural donor and a
global level factor.  The BC/QC diagnostic showed that the empirical-to-RSYC
ratio is not a province-wide constant: it differs by ecological domain, by
species group, and by age.  v2 therefore keeps the raw RSYC curve and applies
a smooth, domain- and group-specific ratio

    V_v2(age) = V_RSYC_raw(age) * R_{province, domain, group, mode}(age)

where ``R`` is fitted on 10-year bins from the BC PSP and QC PEP ratio tables.
Two modes are produced from the same potential shape:

``potential``
    A monotone non-decreasing ratio.  This is the undisturbed/positive-growth
    envelope; late-age declines in the observed cross-section are not allowed.

``landscape``
    The potential ratio discounted by the observed negative-increment share,
    ``R_potential(age) * exp(-gamma * s_neg(age))``.  ``gamma >= 0`` is fitted
    on mature ages (``age >= 50``) so the adjustment is identified where
    negative increments are common.  Both modes are anchored to the observed
    V100 ratio, so they differ in shape, not in level at age 100.

The fit is a penalised monotone I-spline in ``log R``.  Ten-year bins are
combined across source strata with inverse-variance weights; between-stratum
spread is added to the bin variance.  Uncertainty is a deterministic bootstrap
over source strata and age rows, stored as a 5-95% band on ages 1-200.

Scope and guardrails
--------------------
* v2 is **total volume only**.  Merchantable inputs are rejected, not silently
  transformed.
* v2 is **natural-only**.  Managed-basis curves are quarantined.
* A curve whose domain/group has no stable ratio model gets
  ``quality_flag = "no_ratio_model"`` and no v2 volume.  There is no fallback
  to v1, to another province, or to a pooled group except for the explicitly
  labelled QC group-level hardwood donor.
* Ages outside the fitted range are held flat at the boundary and flagged
  ``extrapolated_young`` / ``extrapolated_old``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.interpolate import BSpline
from scipy.optimize import lsq_linear

from workflows.national.transform.domains import (
    curve_domains,
    domain_counts,
    harmonise_group,
    validate_domain_map,
)

CONFIG_DIR = Path(__file__).with_name("config")
DEFAULT_MODELS_PATH = CONFIG_DIR / "v2_models.json"
DEFAULT_SHARES_PATH = CONFIG_DIR / "disturbance_shares.csv"
DEFAULT_OBSERVATION_PATHS = (
    CONFIG_DIR / "ratio_observations_bc.csv",
    CONFIG_DIR / "ratio_observations_qc.csv",
    CONFIG_DIR / "ratio_observations_qc_group.csv",
)

MODEL_ARTIFACT = "rsyc_transform_v2_models"
MODEL_VERSION = "2.0.0"
AGES = np.arange(1, 201, dtype=float)
ANCHOR_AGE = 100
GAMMA_MIN_AGE = 50
MIN_FIT_AGE = 20
MIN_AGE_BINS = 4
MIN_N_OBS = 20
RATIO_FLOOR = 1e-6
DEFAULT_BOOTSTRAP = 200
DEFAULT_SEED = 20261129
KNOTS: tuple[float, ...] = (10.0, 20.0, 30.0, 45.0, 60.0, 80.0, 100.0, 125.0, 150.0, 185.0)
KNOT_MAX = 220.0
SPLINE_DEGREE = 3
RIDGE = 1e-3

MANAGED_MARKERS = ("managed",)
NATURAL_STYLES = frozenset({"natural_5param", "rsyc_raw", "raw"})


class TransformV2Error(RuntimeError):
    """Raised when the v2 transform cannot be fitted or applied safely."""


# ---------------------------------------------------------------------------
# I-spline basis and fitting
# ---------------------------------------------------------------------------


def _ispline_lookup(
    interior_knots: Sequence[float] = KNOTS,
    degree: int = SPLINE_DEGREE,
    age_max: float = KNOT_MAX,
) -> Any:
    """Build an evaluator for an I-spline basis on ``[0, age_max]``."""
    knots = [0.0] * (degree + 1) + list(interior_knots) + [age_max] * (degree + 1)
    grid = np.linspace(0.0, age_max, 4401)
    design = BSpline.design_matrix(grid, knots, degree, extrapolate=True).toarray()
    integral = np.zeros_like(design)
    integral[1:] = np.cumsum(
        (design[1:] + design[:-1]) / 2.0 * np.diff(grid)[:, None], axis=0
    )
    integral /= integral[-1]

    def evaluate(ages: np.ndarray | Sequence[float]) -> np.ndarray:
        values = np.atleast_1d(np.asarray(ages, dtype=float))
        out = np.empty((len(values), design.shape[1]), dtype=float)
        for column in range(design.shape[1]):
            out[:, column] = np.interp(
                values,
                grid,
                integral[:, column],
                left=0.0,
                right=1.0,
            )
        return out

    return evaluate


_BASIS = _ispline_lookup()


def _design(ages: np.ndarray) -> np.ndarray:
    """Intercept plus I-spline basis columns."""
    return np.column_stack([np.ones(len(ages)), _BASIS(ages)])


def _ridge_matrix(n_columns: int) -> np.ndarray:
    """Second-difference penalty on the slope coefficients (not the level)."""
    size = max(n_columns - 2, 0)
    matrix = np.zeros((size, n_columns), dtype=float)
    for row in range(size):
        matrix[row, row] = 1.0
        matrix[row, row + 1] = -2.0
        matrix[row, row + 2] = 1.0
    return matrix


def _fit_spline(
    ages: np.ndarray,
    values: np.ndarray,
    weights: np.ndarray,
    *,
    monotone: bool,
    ridge: float = RIDGE,
) -> np.ndarray:
    """Penalised weighted least squares fit of ``log R`` at the given ages."""
    if len(ages) < 3:
        raise TransformV2Error("at least three age bins are required")
    design = _design(ages)
    sqrt_w = np.sqrt(weights)
    penalty = _ridge_matrix(design.shape[1])
    augmented = np.vstack([design * sqrt_w[:, None], math.sqrt(ridge) * penalty])
    target = np.concatenate([values * sqrt_w, np.zeros(len(penalty))])
    lower = np.full(design.shape[1], -np.inf)
    upper = np.full(design.shape[1], np.inf)
    if monotone:
        lower[1:] = 0.0
    result = lsq_linear(augmented, target, bounds=(lower, upper))
    if not result.success:
        raise TransformV2Error(f"spline fit failed: {result.message}")
    return result.x


def _fit_anchored(
    ages: np.ndarray,
    values: np.ndarray,
    weights: np.ndarray,
    *,
    anchor_age: int = ANCHOR_AGE,
    ridge: float = RIDGE,
) -> np.ndarray:
    """Monotone I-spline fit constrained to pass through the V100 ratio.

    The slope basis is centred on the anchor age, so the anchor is part of the
    fit rather than a post-hoc intercept shift.  This prevents the common
    failure mode where an unconstrained monotone fit is shifted upward and
    overshoots young ages.
    """
    if len(ages) < 3:
        raise TransformV2Error("at least three age bins are required")
    anchor_value = float(np.interp(anchor_age, ages, values))
    basis = _BASIS(ages)
    anchor_basis = _BASIS(np.array([float(anchor_age)]))[0]
    slope = basis - anchor_basis
    sqrt_w = np.sqrt(weights)
    penalty = np.zeros((max(slope.shape[1] - 2, 0), slope.shape[1]))
    for row in range(len(penalty)):
        penalty[row, row] = 1.0
        penalty[row, row + 1] = -2.0
        penalty[row, row + 2] = 1.0
    augmented = np.vstack([slope * sqrt_w[:, None], math.sqrt(ridge) * penalty])
    target = np.concatenate([(values - anchor_value) * sqrt_w, np.zeros(len(penalty))])
    result = lsq_linear(
        augmented,
        target,
        bounds=(np.zeros(slope.shape[1]), np.full(slope.shape[1], np.inf)),
    )
    if not result.success:
        raise TransformV2Error(f"anchored spline fit failed: {result.message}")
    coefficients = np.empty(slope.shape[1] + 1, dtype=float)
    coefficients[0] = anchor_value - float(anchor_basis @ result.x)
    coefficients[1:] = result.x
    return coefficients


def _eval_coefficients(coefficients: np.ndarray, ages: np.ndarray) -> np.ndarray:
    return _design(np.atleast_1d(np.asarray(ages, dtype=float))) @ coefficients


def _aggregate_bins(
    observations: pd.DataFrame,
    *,
    min_n_obs: int = MIN_N_OBS,
) -> pd.DataFrame:
    """Combine source strata into one weighted observation per age bin."""
    if observations.empty:
        return pd.DataFrame(columns=["age", "log_ratio", "se_log", "n_obs", "n_fits"])
    rows: list[dict[str, float]] = []
    for age, chunk in observations.groupby("age", sort=True):
        chunk = chunk[chunk["n_obs"].fillna(0) >= min_n_obs]
        if chunk.empty:
            continue
        values = chunk["log_ratio"].to_numpy(dtype=float)
        se = np.clip(chunk["se_log"].to_numpy(dtype=float), 0.02, None)
        weights = 1.0 / se**2
        mean = float(np.average(values, weights=weights))
        variance = 1.0 / float(weights.sum())
        if len(values) > 1:
            variance += float(np.average((values - mean) ** 2, weights=weights))
        rows.append(
            {
                "age": float(age),
                "log_ratio": mean,
                "se_log": math.sqrt(max(variance, 0.02**2)),
                "n_obs": float(chunk["n_obs"].fillna(0).sum()),
                "n_fits": float(len(chunk)),
            }
        )
    return pd.DataFrame(rows)


def _interp_share(
    share_frame: pd.DataFrame,
    ages: np.ndarray,
) -> np.ndarray:
    if share_frame.empty:
        return np.zeros(len(ages), dtype=float)
    frame = share_frame.sort_values("age_mid")
    values = frame["negative_share"].to_numpy(dtype=float)
    return np.interp(
        np.asarray(ages, dtype=float),
        frame["age_mid"].to_numpy(dtype=float),
        values,
        left=float(values[0]),
        right=float(values[-1]),
    )


def _cumulative_excess(
    share_frame: pd.DataFrame,
    ages: np.ndarray | Sequence[float],
) -> np.ndarray:
    """Cumulative negative-share excess above the age-100 share.

    ``H(age) = 0`` for age <= 100 and grows only where the observed negative
    share exceeds its age-100 value.  It is scaled by 100 years so its
    magnitude is comparable to a log ratio.  This makes the landscape
    adjustment a pure old-age discount: it cannot boost young ages above the
    potential profile and it leaves the V100 anchor unchanged.
    """
    if share_frame.empty:
        return np.zeros(len(np.atleast_1d(ages)), dtype=float)
    frame = share_frame.sort_values("age_mid")
    grid = np.arange(1, 201, dtype=float)
    share = np.interp(
        grid,
        frame["age_mid"].to_numpy(dtype=float),
        frame["negative_share"].to_numpy(dtype=float),
        left=float(frame["negative_share"].iloc[0]),
        right=float(frame["negative_share"].iloc[-1]),
    )
    anchor_share = float(
        np.interp(
            ANCHOR_AGE,
            frame["age_mid"].to_numpy(dtype=float),
            frame["negative_share"].to_numpy(dtype=float),
            left=float(frame["negative_share"].iloc[0]),
            right=float(frame["negative_share"].iloc[-1]),
        )
    )
    excess = np.maximum(0.0, share - anchor_share)
    cumulative = np.concatenate([[0.0], np.cumsum((excess[1:] + excess[:-1]) / 2.0)])
    cumulative /= 100.0
    return np.interp(
        np.atleast_1d(np.asarray(ages, dtype=float)),
        grid,
        cumulative,
        left=0.0,
        right=float(cumulative[-1]),
    )


def _fit_landscape_gamma(
    ages: np.ndarray,
    observed: np.ndarray,
    weights: np.ndarray,
    potential: np.ndarray,
    excess: np.ndarray,
    *,
    min_age: int = GAMMA_MIN_AGE,
) -> tuple[float, float]:
    """Fit ``log R_obs - log R_pot = -gamma * H`` through the origin."""
    mask = (ages >= min_age) & np.isfinite(excess) & (excess > 1e-12)
    if mask.sum() < 3:
        return 0.0, 0.0
    design = (-excess[mask])[:, None]
    sqrt_w = np.sqrt(weights[mask])
    try:
        result = lsq_linear(
            design * sqrt_w[:, None],
            (observed[mask] - potential[mask]) * sqrt_w,
            bounds=(0.0, np.inf),
        )
        gamma = max(0.0, float(result.x[0]))
    except (ValueError, np.linalg.LinAlgError) as error:  # pragma: no cover
        raise TransformV2Error(f"landscape gamma fit failed: {error}") from error
    residuals = (observed[mask] - potential[mask]) + gamma * excess[mask]
    dof = max(int(mask.sum()) - 1, 1)
    residual_var = float(np.sum(weights[mask] * residuals**2) / dof)
    denominator = float(np.sum(weights[mask] * excess[mask] ** 2))
    gamma_se = math.sqrt(residual_var / denominator) if denominator > 0 else 0.0
    return gamma, gamma_se


def _anchor(
    coefficients: np.ndarray,
    ages: np.ndarray,
    observed: np.ndarray,
    *,
    anchor_age: int = ANCHOR_AGE,
) -> tuple[np.ndarray, float, str]:
    """Shift the intercept so the fitted ratio passes through observed V100."""
    if len(ages) == 0:
        raise TransformV2Error("cannot anchor an empty profile")
    exact = np.isclose(ages, anchor_age)
    if exact.any():
        target_age = float(anchor_age)
        source = f"observed_{anchor_age}"
    else:
        nearest = int(np.argmin(np.abs(ages - anchor_age)))
        target_age = float(ages[nearest])
        source = f"nearest_{round(target_age)}"
    target = float(
        np.interp(
            target_age,
            ages,
            observed,
        )
    )
    current = float(_eval_coefficients(coefficients, np.array([target_age]))[0])
    shifted = coefficients.copy()
    shifted[0] += target - current
    return shifted, math.exp(target), source


# ---------------------------------------------------------------------------
# Profile dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RatioProfile:
    """A fitted domain x species-group ratio profile for one mode."""

    province: str
    domain: str
    group: str
    mode: str
    coefficients: tuple[float, ...]
    knots: tuple[float, ...]
    anchor_age: int
    anchor_ratio: float
    anchor_source: str
    age_min: int
    age_max: int
    n_obs: int
    n_strata: int
    gamma: float
    gamma_se: float
    share_ages: tuple[float, ...]
    share_values: tuple[float, ...]
    se_grid: tuple[float, ...]
    lo_grid: tuple[float, ...]
    hi_grid: tuple[float, ...]
    source: str
    donor: str
    quality_flag: str
    uncertainty: str

    def _clamped(self, ages: np.ndarray) -> np.ndarray:
        return np.clip(np.asarray(ages, dtype=float), self.age_min, self.age_max)

    def eval_log(self, ages: np.ndarray | Sequence[float]) -> np.ndarray:
        """Evaluate log R with flat boundary extrapolation."""
        values = np.atleast_1d(np.asarray(ages, dtype=float))
        base = _eval_coefficients(np.asarray(self.coefficients), self._clamped(values))
        if self.mode == "landscape" and self.gamma:
            base = base - self.gamma * self._excess_at(self._clamped(values))
        return base

    def eval_ratio(self, ages: np.ndarray | Sequence[float]) -> np.ndarray:
        return np.exp(self.eval_log(ages))

    def _share_at(self, ages: np.ndarray) -> np.ndarray:
        if not self.share_ages:
            return np.zeros(len(ages), dtype=float)
        return np.interp(
            np.asarray(ages, dtype=float),
            np.asarray(self.share_ages, dtype=float),
            np.asarray(self.share_values, dtype=float),
            left=self.share_values[0],
            right=self.share_values[-1],
        )

    def _excess_at(self, ages: np.ndarray) -> np.ndarray:
        if not self.share_ages:
            return np.zeros(len(ages), dtype=float)
        grid = np.arange(1, 201, dtype=float)
        share = np.interp(
            grid,
            np.asarray(self.share_ages, dtype=float),
            np.asarray(self.share_values, dtype=float),
            left=self.share_values[0],
            right=self.share_values[-1],
        )
        anchor = float(
            np.interp(
                ANCHOR_AGE,
                np.asarray(self.share_ages, dtype=float),
                np.asarray(self.share_values, dtype=float),
                left=self.share_values[0],
                right=self.share_values[-1],
            )
        )
        excess = np.maximum(0.0, share - anchor)
        cumulative = np.concatenate(
            [[0.0], np.cumsum((excess[1:] + excess[:-1]) / 2.0)]
        )
        cumulative /= 100.0
        return np.interp(
            np.asarray(ages, dtype=float),
            grid,
            cumulative,
            left=0.0,
            right=float(cumulative[-1]),
        )

    def eval_band(
        self, ages: np.ndarray | Sequence[float]
    ) -> tuple[np.ndarray, np.ndarray]:
        values = np.atleast_1d(np.asarray(ages, dtype=float))
        index = np.clip(np.rint(values).astype(int) - 1, 0, len(self.lo_grid) - 1)
        return (
            np.exp(np.asarray(self.lo_grid, dtype=float)[index]),
            np.exp(np.asarray(self.hi_grid, dtype=float)[index]),
        )

    def extrapolation_mask(self, ages: np.ndarray | Sequence[float]) -> np.ndarray:
        values = np.atleast_1d(np.asarray(ages, dtype=float))
        return (values < self.age_min) | (values > self.age_max)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> RatioProfile:
        return cls(
            province=str(payload["province"]),
            domain=str(payload["domain"]),
            group=str(payload["group"]),
            mode=str(payload["mode"]),
            coefficients=tuple(float(value) for value in payload["coefficients"]),
            knots=tuple(float(value) for value in payload["knots"]),
            anchor_age=int(payload["anchor_age"]),
            anchor_ratio=float(payload["anchor_ratio"]),
            anchor_source=str(payload["anchor_source"]),
            age_min=int(payload["age_min"]),
            age_max=int(payload["age_max"]),
            n_obs=int(payload["n_obs"]),
            n_strata=int(payload["n_strata"]),
            gamma=float(payload["gamma"]),
            gamma_se=float(payload["gamma_se"]),
            share_ages=tuple(float(value) for value in payload["share_ages"]),
            share_values=tuple(float(value) for value in payload["share_values"]),
            se_grid=tuple(float(value) for value in payload["se_grid"]),
            lo_grid=tuple(float(value) for value in payload["lo_grid"]),
            hi_grid=tuple(float(value) for value in payload["hi_grid"]),
            source=str(payload["source"]),
            donor=str(payload["donor"]),
            quality_flag=str(payload["quality_flag"]),
            uncertainty=str(payload["uncertainty"]),
        )


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_observations(
    paths: Iterable[Path] = DEFAULT_OBSERVATION_PATHS,
) -> pd.DataFrame:
    frames = []
    for path in paths:
        if not path.exists():
            raise TransformV2Error(f"ratio observations not found: {path}")
        frame = pd.read_csv(path)
        frame["source_path"] = path.name
        frames.append(frame)
    observations = pd.concat(frames, ignore_index=True)
    required = {"province", "domain", "group", "age", "log_ratio", "se_log", "n_obs"}
    missing = required - set(observations.columns)
    if missing:
        raise TransformV2Error(f"ratio observations missing columns: {sorted(missing)}")
    observations["stable_fit"] = observations["stable_fit"].fillna(False).astype(bool)
    observations["n_obs"] = pd.to_numeric(observations["n_obs"], errors="coerce").fillna(0)
    observations["se_log"] = pd.to_numeric(observations["se_log"], errors="coerce").fillna(0.15)
    observations["age"] = pd.to_numeric(observations["age"], errors="coerce")
    observations = observations.dropna(subset=["age", "log_ratio"])
    return observations


def load_shares(path: Path = DEFAULT_SHARES_PATH) -> pd.DataFrame:
    if not path.exists():
        raise TransformV2Error(f"disturbance shares not found: {path}")
    shares = pd.read_csv(path)
    required = {"province", "domain", "group", "age_mid", "negative_share"}
    missing = required - set(shares.columns)
    if missing:
        raise TransformV2Error(f"disturbance shares missing columns: {sorted(missing)}")
    shares["negative_share"] = shares["negative_share"].fillna(0.0).clip(0.0, 1.0)
    shares["n"] = pd.to_numeric(shares.get("n", 0), errors="coerce").fillna(0)
    return shares


# ---------------------------------------------------------------------------
# Fitting
# ---------------------------------------------------------------------------


def _bootstrap_profiles(
    observations: pd.DataFrame,
    shares: pd.DataFrame,
    *,
    age_min: int,
    age_max: int,
    n_boot: int,
    seed: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return bootstrap SE, potential band and landscape band on AGES."""
    bins = _aggregate_bins(observations)
    if bins.empty:
        raise TransformV2Error("no usable age bins")
    strata = sorted(observations["stratum"].dropna().astype(str).unique())
    rng = np.random.default_rng(seed)
    potential_paths: list[np.ndarray] = []
    landscape_paths: list[np.ndarray] = []
    for _ in range(max(n_boot, 0)):
        chosen = (
            rng.choice(strata, size=len(strata), replace=True)
            if strata
            else np.array([], dtype=object)
        )
        sampled = (
            observations[observations["stratum"].astype(str).isin(chosen)]
            if len(chosen)
            else observations
        )
        boot_bins = _resample_bins(sampled, rng)
        if boot_bins.empty or len(boot_bins) < MIN_AGE_BINS:
            continue
        boot_ages = boot_bins["age"].to_numpy(dtype=float)
        boot_values = boot_bins["log_ratio"].to_numpy(dtype=float) + rng.normal(
            0.0, boot_bins["se_log"].to_numpy(dtype=float)
        )
        boot_weights = 1.0 / boot_bins["se_log"].to_numpy(dtype=float) ** 2
        try:
            boot_coefficients = _fit_anchored(
                boot_ages, boot_values, boot_weights
            )
        except TransformV2Error:
            continue
        boot_excess = _cumulative_excess(shares, boot_ages)
        if len(shares):
            share_se = np.sqrt(
                np.clip(
                    shares["negative_share"].to_numpy(dtype=float)
                    * (1.0 - shares["negative_share"].to_numpy(dtype=float))
                    / np.clip(shares["n"].to_numpy(dtype=float), 1.0, None),
                    0.0,
                    None,
                )
            )
            noisy_frame = shares.copy()
            noisy_frame["negative_share"] = np.clip(
                noisy_frame["negative_share"].to_numpy(dtype=float)
                + rng.normal(0.0, np.maximum(share_se, 1e-6)),
                0.0,
                1.0,
            )
            boot_excess = _cumulative_excess(noisy_frame, boot_ages)
        boot_potential = _eval_coefficients(boot_coefficients, boot_ages)
        boot_gamma, _ = _fit_landscape_gamma(
            boot_ages, boot_values, boot_weights, boot_potential, boot_excess
        )
        grid = np.clip(AGES, age_min, age_max)
        pot = _eval_coefficients(boot_coefficients, grid)
        land = pot - boot_gamma * _cumulative_excess(shares, grid)
        landscape_paths.append(land)
        potential_paths.append(pot)
    if not potential_paths:
        raise TransformV2Error("bootstrap produced no usable replicates")
    potential_stack = np.vstack(potential_paths)
    landscape_stack = np.vstack(landscape_paths)
    se_grid = np.std(landscape_stack, axis=0, ddof=1)
    pot_lo = np.percentile(potential_stack, 5, axis=0)
    pot_hi = np.percentile(potential_stack, 95, axis=0)
    land_lo = np.percentile(landscape_stack, 5, axis=0)
    land_hi = np.percentile(landscape_stack, 95, axis=0)
    return se_grid, pot_lo, pot_hi, land_lo, land_hi


def _resample_bins(observations: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Resample rows within each age bin (stratum resampling is done outside)."""
    rows: list[pd.DataFrame] = []
    for _, chunk in observations.groupby("age", sort=True):
        if chunk.empty:
            continue
        take = rng.integers(0, len(chunk), size=len(chunk))
        rows.append(chunk.iloc[take])
    if not rows:
        return pd.DataFrame(columns=observations.columns)
    return pd.concat(rows, ignore_index=True)


def _make_profile(
    *,
    province: str,
    domain: str,
    group: str,
    mode: str,
    observations: pd.DataFrame,
    shares: pd.DataFrame,
    coefficients: np.ndarray,
    gamma: float,
    gamma_se: float,
    anchor_ratio: float,
    anchor_source: str,
    age_min: int,
    age_max: int,
    source: str,
    donor: str,
    quality_flag: str,
    uncertainty: str,
    se_grid: np.ndarray,
    lo_grid: np.ndarray,
    hi_grid: np.ndarray,
    n_obs: int,
    n_strata: int,
) -> RatioProfile:
    share_frame = shares.sort_values("age_mid")
    return RatioProfile(
        province=province,
        domain=domain,
        group=group,
        mode=mode,
        coefficients=tuple(float(value) for value in coefficients),
        knots=tuple(float(value) for value in KNOTS),
        anchor_age=ANCHOR_AGE,
        anchor_ratio=float(anchor_ratio),
        anchor_source=anchor_source,
        age_min=int(age_min),
        age_max=int(age_max),
        n_obs=int(n_obs),
        n_strata=int(n_strata),
        gamma=float(gamma),
        gamma_se=float(gamma_se),
        share_ages=tuple(float(value) for value in share_frame["age_mid"]),
        share_values=tuple(float(value) for value in share_frame["negative_share"]),
        se_grid=tuple(float(value) for value in se_grid),
        lo_grid=tuple(float(value) for value in lo_grid),
        hi_grid=tuple(float(value) for value in hi_grid),
        source=source,
        donor=donor,
        quality_flag=quality_flag,
        uncertainty=uncertainty,
    )


def _fit_one(
    observations: pd.DataFrame,
    shares: pd.DataFrame,
    *,
    province: str,
    domain: str,
    group: str,
    n_boot: int,
    seed: int,
    donor: str = "",
    quality_flag: str = "ok",
) -> dict[str, RatioProfile] | None:
    stable = observations[
        (observations["province"] == province)
        & (observations["domain"] == domain)
        & (observations["group"] == group)
        & (observations["stable_fit"])
    ].copy()
    if stable.empty:
        return None
    bins = _aggregate_bins(stable)
    if len(bins) < MIN_AGE_BINS:
        return None
    ages = bins["age"].to_numpy(dtype=float)
    observed = bins["log_ratio"].to_numpy(dtype=float)
    weights = 1.0 / bins["se_log"].to_numpy(dtype=float) ** 2
    coefficients = _fit_anchored(ages, observed, weights)
    anchor_ratio = math.exp(float(np.interp(ANCHOR_AGE, ages, observed)))
    anchor_source = (
        f"observed_{ANCHOR_AGE}"
        if np.isclose(ages, ANCHOR_AGE).any()
        else f"nearest_{round(float(ages[np.argmin(np.abs(ages - ANCHOR_AGE))]))}"
    )
    age_min = int(np.floor(ages.min()))
    age_max = int(np.ceil(ages.max()))
    share_frame = shares[
        (shares["province"] == province)
        & (shares["domain"] == domain)
        & (shares["group"] == group)
    ]
    excess_values = _cumulative_excess(share_frame, ages)
    potential_values = _eval_coefficients(coefficients, ages)
    gamma, gamma_se = _fit_landscape_gamma(
        ages, observed, weights, potential_values, excess_values
    )
    potential_coefficients = coefficients.copy()
    landscape_coefficients = coefficients.copy()

    n_strata = int(stable["stratum"].nunique())
    flags: list[str] = []
    if quality_flag == "ok" and n_strata < 2:
        flags.append("single_stratum")
    if n_strata < 1:
        flags.append("no_stratum")
    if len(share_frame) == 0:
        flags.append("no_disturbance_share")
    if gamma == 0.0 and len(share_frame):
        flags.append("gamma_zero")
    fit_flag = quality_flag
    if flags and quality_flag == "ok":
        fit_flag = "thin" if "single_stratum" in flags else quality_flag

    # Bootstrap bands.  A zero-bootstrap fit still records analytic SE.
    if n_boot > 0:
        try:
            se_grid, pot_lo, pot_hi, land_lo, land_hi = _bootstrap_profiles(
                stable,
                share_frame,
                age_min=age_min,
                age_max=age_max,
                n_boot=n_boot,
                seed=seed,
            )
            uncertainty = f"bootstrap_{n_boot}"
        except TransformV2Error:
            se_grid, pot_lo, pot_hi, land_lo, land_hi = _analytic_bands(
                ages, observed, weights, coefficients, gamma, share_frame, age_min, age_max
            )
            uncertainty = "analytic"
    else:
        se_grid, pot_lo, pot_hi, land_lo, land_hi = _analytic_bands(
            ages, observed, weights, coefficients, gamma, share_frame, age_min, age_max
        )
        uncertainty = "analytic"

    potential = _make_profile(
        province=province,
        domain=domain,
        group=group,
        mode="potential",
        observations=stable,
        shares=share_frame,
        coefficients=potential_coefficients,
        gamma=0.0,
        gamma_se=0.0,
        anchor_ratio=anchor_ratio,
        anchor_source=anchor_source,
        age_min=age_min,
        age_max=age_max,
        source=str(stable["source"].iloc[0]),
        donor=donor,
        quality_flag=fit_flag,
        uncertainty=uncertainty,
        se_grid=se_grid,
        lo_grid=pot_lo,
        hi_grid=pot_hi,
        n_obs=int(stable["n_obs"].sum()),
        n_strata=n_strata,
    )
    landscape = _make_profile(
        province=province,
        domain=domain,
        group=group,
        mode="landscape",
        observations=stable,
        shares=share_frame,
        coefficients=landscape_coefficients,
        gamma=gamma,
        gamma_se=gamma_se,
        anchor_ratio=anchor_ratio,
        anchor_source=anchor_source,
        age_min=age_min,
        age_max=age_max,
        source=str(stable["source"].iloc[0]),
        donor=donor,
        quality_flag=fit_flag,
        uncertainty=uncertainty,
        se_grid=se_grid,
        lo_grid=land_lo,
        hi_grid=land_hi,
        n_obs=int(stable["n_obs"].sum()),
        n_strata=n_strata,
    )
    return {"potential": potential, "landscape": landscape}


def _analytic_bands(
    ages: np.ndarray,
    observed: np.ndarray,
    weights: np.ndarray,
    coefficients: np.ndarray,
    gamma: float,
    share_frame: pd.DataFrame,
    age_min: int,
    age_max: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    design = _design(ages)
    xtwx = design.T @ (design * weights[:, None])
    residuals = observed - design @ coefficients
    dof = max(len(ages) - design.shape[1], 1)
    sigma2 = max(float(np.sum(weights * residuals**2) / dof), 1.0)
    try:
        covariance = sigma2 * np.linalg.pinv(xtwx)
        se_bins = np.sqrt(np.clip(np.diag(design @ covariance @ design.T), 0.0, None))
    except np.linalg.LinAlgError:  # pragma: no cover
        se_bins = np.full(len(ages), 0.15)
    grid = np.clip(AGES, age_min, age_max)
    grid_design = _design(grid)
    se_grid = np.interp(AGES, ages, se_bins, left=se_bins[0], right=se_bins[-1])
    base = grid_design @ coefficients
    land = base - gamma * _cumulative_excess(share_frame, grid)
    pot_lo = base - 1.645 * se_grid
    pot_hi = base + 1.645 * se_grid
    land_lo = land - 1.645 * se_grid
    land_hi = land + 1.645 * se_grid
    return se_grid, pot_lo, pot_hi, land_lo, land_hi


def fit_models(
    observations: pd.DataFrame | None = None,
    shares: pd.DataFrame | None = None,
    *,
    n_boot: int = DEFAULT_BOOTSTRAP,
    seed: int = DEFAULT_SEED,
    include_group_donor: bool = True,
) -> dict[tuple[str, str, str], dict[str, RatioProfile]]:
    """Fit v2 potential/landscape profiles for every supported key.

    The result is keyed by ``(province, domain, group)``.  A key absent from
    the mapping has no stable ratio model; callers must flag it and must not
    fall back silently.
    """
    if observations is None:
        observations = load_observations()
    if shares is None:
        shares = load_shares()
    observations = observations.copy()
    observations["stable_fit"] = observations["stable_fit"].fillna(False).astype(bool)
    models: dict[tuple[str, str, str], dict[str, RatioProfile]] = {}
    domain_keys = (
        observations[observations["stable_fit"]]
        .groupby(["province", "domain", "group"], dropna=False)
        .size()
        .reset_index()
    )
    for row in domain_keys.itertuples(index=False):
        province, domain, group = str(row.province), str(row.domain), str(row.group)
        if domain == "__group_level__":
            continue
        profiles = _fit_one(
            observations,
            shares,
            province=province,
            domain=domain,
            group=group,
            n_boot=n_boot,
            seed=seed,
        )
        if profiles is not None:
            models[(province, domain, group)] = profiles

    if include_group_donor:
        group_level = observations[observations["domain"] == "__group_level__"]
        for (province, group), chunk in group_level.groupby(["province", "group"]):
            key = (str(province), "temperate_hardwood", str(group))
            if key in models:
                continue
            if not chunk["stable_fit"].any():
                continue
            profiles = _fit_one(
                observations,
                shares,
                province=str(province),
                domain="__group_level__",
                group=str(group),
                n_boot=n_boot,
                seed=seed,
                donor="QC_group_level",
                quality_flag="ok_donor",
            )
            if profiles is None:
                continue
            # Re-key the donor profiles to the receiving domain.
            models[key] = {
                mode: RatioProfile(**{**asdict(profile), "domain": "temperate_hardwood"})
                for mode, profile in profiles.items()
            }
    return models


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


def save_models(
    models: Mapping[tuple[str, str, str], Mapping[str, RatioProfile]],
    path: Path = DEFAULT_MODELS_PATH,
) -> None:
    payload = {
        "artifact": MODEL_ARTIFACT,
        "version": MODEL_VERSION,
        "anchor_age": ANCHOR_AGE,
        "knots": list(KNOTS),
        "models": [
            profile.to_dict()
            for key in sorted(models)
            for profile in (
                models[key]["potential"],
                models[key]["landscape"],
            )
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, allow_nan=False, sort_keys=False) + "\n",
        encoding="utf-8",
    )


def load_models(
    path: Path = DEFAULT_MODELS_PATH,
) -> dict[tuple[str, str, str], dict[str, RatioProfile]]:
    if not path.exists():
        raise TransformV2Error(
            f"v2 model config not found: {path}; run fit_models() and save_models()"
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("artifact") != MODEL_ARTIFACT:
        raise TransformV2Error(f"unexpected model artifact in {path}")
    models: dict[tuple[str, str, str], dict[str, RatioProfile]] = {}
    for item in payload["models"]:
        profile = RatioProfile.from_dict(item)
        key = (profile.province, profile.domain, profile.group)
        models.setdefault(key, {})[profile.mode] = profile
    return models


def model_table(
    models: Mapping[tuple[str, str, str], Mapping[str, RatioProfile]]
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for key in sorted(models):
        potential = models[key]["potential"]
        landscape = models[key]["landscape"]
        for profile in (potential, landscape):
            rows.append(
                {
                    "province": profile.province,
                    "domain": profile.domain,
                    "group": profile.group,
                    "mode": profile.mode,
                    "anchor_age": profile.anchor_age,
                    "anchor_ratio": profile.anchor_ratio,
                    "gamma": profile.gamma,
                    "gamma_se": profile.gamma_se,
                    "age_min": profile.age_min,
                    "age_max": profile.age_max,
                    "n_obs": profile.n_obs,
                    "n_strata": profile.n_strata,
                    "quality_flag": profile.quality_flag,
                    "donor": profile.donor,
                    "uncertainty": profile.uncertainty,
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Raw RSYC and application
# ---------------------------------------------------------------------------


def raw_volume(
    b1: float,
    b2: float,
    b3: float,
    b4: float,
    ages: np.ndarray | Sequence[float] = AGES,
) -> np.ndarray:
    """Raw RSYC total-volume curve ``b1*exp(-b4*a)*(1-exp(-b2*a))**b3``."""
    values = np.atleast_1d(np.asarray(ages, dtype=float))
    return b1 * np.exp(-b4 * values) * (1.0 - np.exp(-b2 * values)) ** b3


def _attach_tile_ecology(library: pd.DataFrame, weights_path: Path | str) -> pd.DataFrame:
    weights_path = Path(weights_path)
    if not weights_path.exists():
        raise TransformV2Error(f"tile ecology weights not found: {weights_path}")
    weights = pd.read_csv(weights_path)
    grouped = (
        weights.groupby(["tile_id", "ecozone", "ecoprovince"], as_index=False)[
            "intersection_area_ha"
        ]
        .sum()
        .sort_values("intersection_area_ha")
        .drop_duplicates("tile_id", keep="last")
    )
    grouped = grouped.rename(
        columns={"ecozone": "tile_ecozone", "ecoprovince": "tile_ecoprovince"}
    )[["tile_id", "tile_ecozone", "tile_ecoprovince"]]
    return library.merge(grouped, on="tile_id", how="left")


def build_curves(
    library: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, RatioProfile]],
    *,
    province: str,
    mode: str,
    weights_path: Path,
    ages: np.ndarray | Sequence[float] = AGES,
    curve_metadata: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply v2 ratios to one province's raw RSYC library.

    Returns ``(metadata, curves)``.  ``metadata`` has one row per curve with
    domain, model key, quality flag, age range and anchor.  ``curves`` has one
    row per curve x age with raw volume, ratio and v2 volume.  Curves without a
    model are present in ``metadata`` with ``quality_flag="no_ratio_model"``
    and are absent from ``curves`` rather than silently passed through.
    """
    if mode not in {"potential", "landscape"}:
        raise TransformV2Error(f"unknown mode: {mode}")
    if province not in {"BC", "QC"}:
        raise TransformV2Error(
            f"v2 BC/QC core does not support province {province!r}"
        )
    library = library.copy()
    if "curve_uid" not in library.columns:
        library["curve_uid"] = np.arange(len(library), dtype=int)
    selected = library[library["province"] == province].copy()
    if selected.empty:
        raise TransformV2Error(f"no RSYC library rows for {province}")
    for column in ("tile_ecozone", "tile_ecoprovince"):
        if column in selected.columns:
            selected = selected.drop(columns=[column])
    if "basis" in selected.columns:
        selected["basis"] = selected["basis"].fillna("total").astype(str)
    else:
        selected["basis"] = "total"
    if curve_metadata is not None:
        versioned = curve_metadata[
            ["curve_uid", "transform_style", "qc_status", "usable"]
        ].copy()
        for column in ("transform_style", "qc_status", "usable"):
            if column in selected.columns:
                selected = selected.drop(columns=[column])
        selected = selected.merge(versioned, on="curve_uid", how="left")
    else:
        selected["transform_style"] = "rsyc_raw"
        selected["qc_status"] = "ok"
        selected["usable"] = True
    selected = _attach_tile_ecology(selected, weights_path)
    selected["species_group"] = selected["species"].map(
        _native_group_from_species
    )
    selected["group"] = selected["species_group"].map(harmonise_group)
    selected["domain"] = curve_domains(selected)
    validate_domain_map(selected)
    selected["managed"] = selected["transform_style"].fillna("").astype(str).map(
        lambda value: any(marker in value.lower() for marker in MANAGED_MARKERS)
    )

    age_values = np.asarray(ages, dtype=float)
    metadata_rows: list[dict[str, Any]] = []
    curve_frames: list[pd.DataFrame] = []
    for row in selected.itertuples(index=False):
        base: dict[str, Any] = {
            "curve_uid": int(row.curve_uid),
            "model_id": str(row.model_id),
            "tile_id": str(row.tile_id),
            "province": str(row.province),
            "species": str(row.species),
            "species_group": str(row.species_group),
            "group": str(row.group),
            "domain": str(row.domain),
            "mode": mode,
            "model_key": "",
            "basis": str(row.basis),
            "age_min": np.nan,
            "age_max": np.nan,
            "anchor_age": ANCHOR_AGE,
            "anchor_ratio": np.nan,
            "gamma": np.nan,
            "quality_flag": "",
            "extrapolated": False,
        }
        if str(row.basis) != "total":
            base["quality_flag"] = "merchantable_quarantined"
            metadata_rows.append(base)
            continue
        if bool(row.managed):
            base["quality_flag"] = "managed_quarantined"
            metadata_rows.append(base)
            continue
        if not pd.isna(row.usable) and not bool(row.usable):
            base["quality_flag"] = "source_qc_fail"
            metadata_rows.append(base)
            continue
        key = (str(row.province), str(row.domain), str(row.group))
        if key not in models or mode not in models[key]:
            base["quality_flag"] = "no_ratio_model"
            metadata_rows.append(base)
            continue
        profile = models[key][mode]
        ratio = profile.eval_ratio(age_values)
        volume_raw = raw_volume(
            float(row.b1), float(row.b2), float(row.b3), float(row.b4), age_values
        )
        volume_v2 = volume_raw * ratio
        band_lo, band_hi = profile.eval_band(age_values)
        extrapolated = profile.extrapolation_mask(age_values)
        base.update(
            {
                "model_key": f"{row.province}|{row.domain}|{row.group}|{mode}",
                "age_min": profile.age_min,
                "age_max": profile.age_max,
                "anchor_ratio": profile.anchor_ratio,
                "gamma": profile.gamma,
                "quality_flag": profile.quality_flag,
                "extrapolated": bool(extrapolated.any()),
                "anchor_source": profile.anchor_source,
                "uncertainty": profile.uncertainty,
                "n_obs": profile.n_obs,
                "n_strata": profile.n_strata,
                "donor": profile.donor,
            }
        )
        metadata_rows.append(base)
        curve_frames.append(
            pd.DataFrame(
                {
                    "curve_uid": int(row.curve_uid),
                    "model_id": str(row.model_id),
                    "tile_id": str(row.tile_id),
                    "province": str(row.province),
                    "species": str(row.species),
                    "species_group": str(row.species_group),
                    "group": str(row.group),
                    "domain": str(row.domain),
                    "mode": mode,
                    "basis": str(row.basis),
                    "age": age_values.astype(int),
                    "volume_raw": volume_raw,
                    "ratio": ratio,
                    "ratio_lo": band_lo,
                    "ratio_hi": band_hi,
                    "volume_v2": volume_v2,
                    "extrapolated": extrapolated,
                    "quality_flag": profile.quality_flag,
                }
            )
        )
    metadata = pd.DataFrame(metadata_rows)
    curves = (
        pd.concat(curve_frames, ignore_index=True)
        if curve_frames
        else pd.DataFrame(
            columns=[
                "curve_uid",
                "model_id",
                "province",
                "domain",
                "group",
                "mode",
                "basis",
                "age",
                "volume_raw",
                "ratio",
                "volume_v2",
            ]
        )
    )
    return metadata, curves


def _native_group_from_species(species: str) -> str:
    """Map raw RSYC species/group labels to the native BC/QC group names."""
    value = str(species).strip().upper()
    if value in {"BROADLEAF"}:
        return "deciduous"
    if value in {"CONIFEROUS"}:
        return "conifer_mixed"
    if value.startswith(("PICE.GLA", "PICE.MAR")):
        return "spruce"
    if value.startswith("ABIE."):
        return "fir"
    if value.startswith("PINU."):
        return "pine"
    if value.startswith("LARI."):
        return "larch"
    if value.startswith(("THUJ.", "CHAM.")):
        return "cedar"
    if value.startswith(("PSEU.", "TSUG.")):
        return "conifer_mixed"
    return "unknown"


def summarise_domains(
    library: pd.DataFrame,
    *,
    province: str,
    weights_path: Path,
) -> pd.DataFrame:
    """Domain counts for one province's natural RSYC curves."""
    selected = library[library["province"] == province].copy()
    selected = _attach_tile_ecology(selected, weights_path)
    selected["species_group"] = selected["species"].map(_native_group_from_species)
    selected["group"] = selected["species_group"].map(harmonise_group)
    selected["domain"] = curve_domains(selected)
    validate_domain_map(selected)
    counts = domain_counts(selected)
    counts.insert(0, "province", province)
    return counts


def holdout_folds(
    observations: pd.DataFrame,
    *,
    n_folds: int = 5,
    seed: int = DEFAULT_SEED,
) -> pd.DataFrame:
    """Assign whole source strata to deterministic folds.

    The split is reproducible for a given ``seed`` and is stratified by
    ``(province, domain, group)`` so every model keeps at least one source
    stratum when possible.
    """
    stable = observations[observations["stable_fit"]].copy()
    if stable.empty:
        raise TransformV2Error("no stable observations for holdout")
    frame = stable[["province", "domain", "group", "stratum"]].drop_duplicates()
    frame = frame.sort_values(["province", "domain", "group", "stratum"]).reset_index(
        drop=True
    )
    rng = np.random.default_rng(seed)
    folds = np.zeros(len(frame), dtype=int)
    for _, group in frame.groupby(["province", "domain", "group"], sort=True):
        indices = group.index.to_numpy()
        order = rng.permutation(len(indices))
        for position, index in enumerate(indices[order]):
            folds[index] = position % n_folds
    frame["fold"] = folds
    return frame


def fit_holdout(
    observations: pd.DataFrame,
    shares: pd.DataFrame,
    fold_frame: pd.DataFrame,
    *,
    fold: int,
    n_boot: int = 0,
) -> dict[tuple[str, str, str], dict[str, RatioProfile]]:
    """Refit models on all strata outside ``fold``."""
    held = fold_frame[fold_frame["fold"] == fold]
    keys = set(zip(held["province"], held["domain"], held["group"]))
    train = observations[
        ~observations.set_index(["province", "domain", "group", "stratum"]).index.isin(
            list(zip(held["province"], held["domain"], held["group"], held["stratum"]))
        )
    ].copy()
    models = fit_models(train, shares, n_boot=n_boot)
    return {key: value for key, value in models.items() if key in keys}


__all__ = [
    "AGES",
    "ANCHOR_AGE",
    "DEFAULT_MODELS_PATH",
    "MODEL_ARTIFACT",
    "RatioProfile",
    "TransformV2Error",
    "build_curves",
    "curve_domains",
    "domain_counts",
    "fit_holdout",
    "fit_models",
    "holdout_folds",
    "load_models",
    "load_observations",
    "load_shares",
    "model_table",
    "raw_volume",
    "save_models",
    "summarise_domains",
]
