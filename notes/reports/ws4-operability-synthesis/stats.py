"""Pure statistical helpers for the operability-scaling analysis.

Every function here is a total function of its arguments: no file access, no
global state, no mutation of inputs.  Callers parse data at the boundary and
hand trusted arrays in.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from scipy import stats


# --------------------------------------------------------------------------
# descriptive
# --------------------------------------------------------------------------

def describe(values: Sequence[float]) -> dict[str, float]:
    """n, min, p10, Q1, median, Q3, p90, max, mean, sd, CV of a sample.

    Quantiles use numpy's default linear interpolation (Hyndman-Fan type 7).
    ``sd`` is the sample standard deviation (ddof=1); ``cv`` is sd / mean and is
    not meaningful for a mean-zero distribution such as a residual vector.
    """
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        raise ValueError("describe() needs at least one value")
    mean = float(x.mean())
    sd = float(x.std(ddof=1)) if x.size > 1 else 0.0
    return {
        "n": int(x.size),
        "min": float(x.min()),
        "p10": float(np.quantile(x, 0.10)),
        "q1": float(np.quantile(x, 0.25)),
        "median": float(np.quantile(x, 0.50)),
        "q3": float(np.quantile(x, 0.75)),
        "p90": float(np.quantile(x, 0.90)),
        "max": float(x.max()),
        "mean": mean,
        "sd": sd,
        "cv": sd / mean if mean != 0.0 else float("nan"),
    }


def describe_groups(groups: dict[str, Sequence[float]]) -> dict[str, dict[str, float]]:
    """describe() applied to each named group, plus a 'pooled' entry."""
    out = {name: describe(vals) for name, vals in groups.items()}
    pooled = [v for vals in groups.values() for v in vals]
    out["POOLED"] = describe(pooled)
    return out


# --------------------------------------------------------------------------
# regression
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Fit:
    """An ordinary-least-squares fit with the diagnostics this study reports."""

    n: int
    n_params: int
    names: tuple[str, ...]
    coef: tuple[float, ...]
    se: tuple[float, ...]
    t: tuple[float, ...]
    p: tuple[float, ...]
    r_squared: float
    adj_r_squared: float
    rse: float
    ssr: float
    aic: float
    residuals: tuple[float, ...]

    def coef_of(self, name: str) -> float:
        return self.coef[self.names.index(name)]


def _design_column(name: str, values: Sequence[float]) -> np.ndarray:
    """One named design column, or an intercept column when name is 'const'."""
    if name == "const":
        return np.ones(len(values), dtype=float)
    return np.asarray(values, dtype=float)


def ols(y: Sequence[float], columns: dict[str, Sequence[float]],
        through_origin: bool = False) -> Fit:
    """Least squares of ``y`` on ``columns`` (plus an intercept unless suppressed).

    Fails loudly on rank deficiency, on a singular fit, or when there are not
    enough observations to estimate the residual variance.
    """
    yv = np.asarray(y, dtype=float)
    n = yv.size
    names = tuple(columns)
    if not through_origin:
        names = ("const",) + names
    if n <= len(names):
        raise ValueError(f"ols() needs n > {len(names)} observations, got n = {n}")

    X = np.column_stack([_design_column(k, columns[k]) if k != "const"
                         else np.ones(n) for k in names])
    if np.linalg.matrix_rank(X) < X.shape[1]:
        raise ValueError(f"ols() design is rank deficient: {names}")

    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ (X.T @ yv)
    resid = yv - X @ beta
    ssr = float(resid @ resid)
    dof = n - len(names)
    sigma2 = ssr / dof
    se = np.sqrt(np.diag(XtX_inv) * sigma2)
    t = beta / se
    p = 2.0 * stats.t.sf(np.abs(t), dof)

    sst = float(((yv - yv.mean()) ** 2).sum())
    r2 = 1.0 - ssr / sst if sst > 0 else float("nan")
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / dof if sst > 0 else float("nan")
    aic = n * np.log(ssr / n) + 2 * len(names)

    return Fit(
        n=n, n_params=len(names), names=names,
        coef=tuple(float(b) for b in beta),
        se=tuple(float(s) for s in se),
        t=tuple(float(v) for v in t),
        p=tuple(float(v) for v in p),
        r_squared=float(r2), adj_r_squared=float(adj_r2),
        rse=float(np.sqrt(sigma2)), ssr=ssr, aic=float(aic),
        residuals=tuple(float(r) for r in resid),
    )


def nested_f_test(restricted: Fit, full: Fit) -> dict[str, float]:
    """F test that the extra parameters of ``full`` carry no information."""
    if full.n != restricted.n:
        raise ValueError("nested_f_test() compares fits on the same observations")
    q = full.n_params - restricted.n_params
    if q <= 0:
        raise ValueError("nested_f_test() needs full to have more parameters")
    dof_full = full.n - full.n_params
    f = ((restricted.ssr - full.ssr) / q) / (full.ssr / dof_full)
    if f < 0:
        raise ValueError(
            f"nested_f_test() got a negative F ({f:.4f}): {full.names} does not "
            f"nest {restricted.names}, because its residual sum of squares is larger")
    return {
        "f": float(f),
        "df_num": int(q),
        "df_den": int(dof_full),
        "p": float(stats.f.sf(f, q, dof_full)),
    }


# --------------------------------------------------------------------------
# group comparison
# --------------------------------------------------------------------------

def one_way_anova(groups: dict[str, Sequence[float]]) -> dict[str, float]:
    """Classic one-way ANOVA plus eta-squared and a Levene homogeneity test."""
    arrays = [np.asarray(v, dtype=float) for v in groups.values()]
    if len(arrays) < 2:
        raise ValueError("one_way_anova() needs at least two groups")
    f, p = stats.f_oneway(*arrays)
    grand = np.concatenate(arrays)
    ss_between = sum(a.size * (a.mean() - grand.mean()) ** 2 for a in arrays)
    ss_total = float(((grand - grand.mean()) ** 2).sum())
    lev_f, lev_p = stats.levene(*arrays, center="median")
    return {
        "f": float(f),
        "df_between": len(arrays) - 1,
        "df_within": int(grand.size - len(arrays)),
        "p": float(p),
        "eta_squared": float(ss_between / ss_total) if ss_total > 0 else float("nan"),
        "levene_f": float(lev_f),
        "levene_p": float(lev_p),
    }


def welch_anova(groups: dict[str, Sequence[float]]) -> dict[str, float]:
    """Welch's heteroscedastic one-way ANOVA (does not assume equal variance)."""
    arrays = [np.asarray(v, dtype=float) for v in groups.values()]
    k = len(arrays)
    if k < 2:
        raise ValueError("welch_anova() needs at least two groups")
    n = np.array([a.size for a in arrays], dtype=float)
    m = np.array([a.mean() for a in arrays], dtype=float)
    v = np.array([a.var(ddof=1) for a in arrays], dtype=float)
    if np.any(n < 2):
        raise ValueError("welch_anova() needs at least two observations per group")
    w = n / v
    w_sum = w.sum()
    grand = float((w * m).sum() / w_sum)
    num = float((w * (m - grand) ** 2).sum() / (k - 1))
    lam = float((3.0 * ((1.0 - w / w_sum) ** 2 / (n - 1)).sum()) / (k * k - 1))
    den = 1.0 + (2.0 * (k - 2) / 3.0) * lam
    f = num / den
    df2 = 1.0 / lam if lam > 0 else float("inf")
    return {
        "f": float(f),
        "df_between": k - 1,
        "df_within": float(df2),
        "p": float(stats.f.sf(f, k - 1, df2)),
    }


def kruskal_wallis(groups: dict[str, Sequence[float]]) -> dict[str, float]:
    """Kruskal-Wallis H test on the ranks, with epsilon-squared effect size."""
    arrays = [np.asarray(v, dtype=float) for v in groups.values()]
    if len(arrays) < 2:
        raise ValueError("kruskal_wallis() needs at least two groups")
    h, p = stats.kruskal(*arrays)
    n = sum(a.size for a in arrays)
    eps2 = float(h) / ((n * n - 1) / (n + 1))
    return {
        "h": float(h),
        "df": len(arrays) - 1,
        "p": float(p),
        "epsilon_squared": float(eps2),
    }


def mann_whitney(a: Sequence[float], b: Sequence[float]) -> dict[str, float]:
    """Two-sided Mann-Whitney U with the rank-biserial effect size."""
    av, bv = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    u, p = stats.mannwhitneyu(av, bv, alternative="two-sided")
    rank_biserial = 2.0 * u / (av.size * bv.size) - 1.0
    return {"u": float(u), "p": float(p), "rank_biserial": float(rank_biserial)}


def correlation(x: Sequence[float], y: Sequence[float]) -> dict[str, float]:
    """Pearson r and Spearman rho with their two-sided p-values."""
    xv, yv = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if xv.size != yv.size:
        raise ValueError("correlation() needs equal-length inputs")
    if xv.size < 3:
        raise ValueError("correlation() needs at least three pairs")
    r, pr = stats.pearsonr(xv, yv)
    rho, prho = stats.spearmanr(xv, yv)
    return {"n": int(xv.size), "pearson_r": float(r), "pearson_p": float(pr),
            "spearman_rho": float(rho), "spearman_p": float(prho)}
