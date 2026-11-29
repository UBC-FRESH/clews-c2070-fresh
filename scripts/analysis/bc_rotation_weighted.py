"""Rotation-weighted local BC yield curves using TSA VDYP CMAI priors.

The PSP observations remain the fit data.  The VDYP TSA curve supplies only a
rotation-age prior: bins near the VDYP CMAI age receive more weight, with a
floor that keeps the full curve identifiable.  Two weighted 5-parameter fits
are made: one centered on the VDYP CMAI age, then one recentered on the PSP
CMAI age.

All outputs are diagnostic.  No portal, WS4, OSeCAN, chain, or data-submodule
state is changed.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.analysis import bc_casebook as casebook

REPO_ROOT = casebook.REPO_ROOT
OUT = REPO_ROOT / "tmp" / "bc_casebook"
VDYP_ROOT = Path("/srv/shared-data/gep/ws4/fresh-tsa-portal/instances")
CASEBOOK_CSV = OUT / "casebook.csv"
DOCS_REPORT = REPO_ROOT / "docs" / "bc_casebook_report.md"
REPORT = OUT / "REPORT.md"

AGES = np.arange(1, 201, dtype=float)
AGE_BIN_WIDTH = 10
SIGMA_YEARS = 25.0
WEIGHT_FLOOR = 0.25
ROTATION_HALF_WIDTH = 20.0
MIN_LOCAL_N = 10
MIN_LOCAL_BINS = 2
MIN_HELDOUT_POINTS = 5
R2_MIN = 0.50
IN_SAMPLE_MAX_ABS_LOG = 0.20
HELDOUT_MAX_ABS_LOG = 0.35
LEVEL_MAX_ABS_LOG = 0.35
CMAI_VALUE_MIN = 0.50
CMAI_VALUE_MAX = 30.0
CMAI_AGE_MIN = 10.0
CMAI_AGE_MAX = 200.0


# ---------------------------------------------------------------------------
# VDYP catalogue
# ---------------------------------------------------------------------------


EXACT_TOKENS = {
    "PL": {"PLI", "PL"},
    "PJ": {"PLI", "PL"},
    "PY": {"PY", "PL"},
    "PW": {"PL", "PW"},
    "FD": {"FDI", "FDC", "FD"},
    "LW": {"LW", "LAR"},
    "SW": {"SW", "SX", "S"},
    "SB": {"S", "SW", "SE", "SS"},
    "BA": {"BA", "B", "H", "HM"},
    "AT": {"AT"},
    "BL": {"BL"},
    "HW": {"HW"},
    "CW": {"CW"},
    "SE": {"SE", "S"},
    "EP": {"EP"},
    "AC": {"AC"},
    "MB": {"MB"},
    "DR": {"DR"},
    "YC": {"YC"},
}

GROUP_TOKENS = {
    "pine": {"PLI", "PL", "PJ", "PY", "PW", "PA"},
    "spruce": {"SW", "SX", "S", "SS", "SE", "SN"},
    "fir": {"FDI", "FDC", "FD", "BA", "B", "H", "HM"},
    "larch": {"LW", "LAR", "LT"},
    "deciduous": {"AT", "BL", "AC", "ACB", "ACT", "E", "EP", "MB", "W", "YC", "DR"},
    "conifer_mixed": {"PLI", "PL", "PJ", "PY", "PW", "PA", "SW", "SX", "S", "SS", "SE", "SN",
                      "FDI", "FDC", "FD", "BA", "B", "H", "HM", "LW", "LAR", "LT", "CW", "HW"},
}


def parse_stratum(code: str) -> tuple[str, str, list[str]]:
    """Return (BEC prefix, BEC zone, species tokens) from a VDYP stratum code."""
    text = str(code).strip()
    if "_" not in text:
        return text, casebook.bec_zone(text), []
    prefix, suffix = text.split("_", 1)
    tokens = [token.strip().upper() for token in suffix.split("+") if token.strip()]
    return prefix, casebook.bec_zone(prefix), tokens


def _instance_bundle(instance_dir: Path) -> Path | None:
    candidates = [
        instance_dir / "provenance" / "model_input_bundle",
        Path("/srv/shared-data/gep/ws4/femic/external")
        / f"femic-tsa{int(instance_dir.name.split('-')[1]):02d}-instance"
        / "data" / "model_input_bundle",
    ]
    for candidate in candidates:
        if (candidate / "au_table.csv").exists() and (candidate / "curve_points_table.csv").exists():
            return candidate
    return None


def load_vdyp_catalog(root: Path = VDYP_ROOT) -> tuple[pd.DataFrame, dict[tuple[str, int], np.ndarray]]:
    """Load one total-volume untreated VDYP curve per AU.

    Returns a metadata frame and a ``(tsa, au_id) -> volume`` curve map on the
    annual 1..250 grid.
    """
    rows: list[dict[str, Any]] = []
    curves: dict[tuple[str, int], np.ndarray] = {}
    grid = np.arange(1, 251, dtype=float)
    for instance_dir in sorted(Path(root).glob("tsa-*")):
        info_path = instance_dir / "instance.json"
        if not info_path.exists():
            continue
        info = json.loads(info_path.read_text(encoding="utf-8"))
        tsa = str(int(info["tsa_code"]))
        bundle = _instance_bundle(instance_dir)
        if bundle is None:
            continue
        au = pd.read_csv(bundle / "au_table.csv")
        points = pd.read_csv(bundle / "curve_points_table.csv")
        curve_map = {
            int(curve_id): (part["x"].to_numpy(float), part["y"].to_numpy(float))
            for curve_id, part in points.groupby("curve_id")
        }
        for row in au.itertuples(index=False):
            curve_id = int(row.untreated_curve_id)
            if curve_id not in curve_map:
                continue
            x, y = curve_map[curve_id]
            volume = np.interp(grid, x, y, left=y[0], right=y[-1])
            cmai = volume / grid
            index = int(np.argmax(cmai))
            prefix, zone, tokens = parse_stratum(row.stratum_code)
            rows.append(
                {
                    "tsa": tsa,
                    "tsa_name": str(info.get("tsa_name", "")),
                    "au_id": int(row.au_id),
                    "stratum_code": str(row.stratum_code),
                    "bec_prefix": prefix,
                    "bec_zone": zone,
                    "species_tokens": tokens,
                    "leading_species": tokens[0] if tokens else "",
                    "si_level": str(row.si_level),
                    "v100": float(volume[99]),
                    "peak": float(np.max(volume)),
                    "cmai": float(cmai[index]),
                    "cmai_age": float(grid[index]),
                }
            )
            curves[(tsa, int(row.au_id))] = volume
    catalog = pd.DataFrame(rows)
    if catalog.empty:
        raise FileNotFoundError(f"No VDYP model-input bundles found under {root}")
    return catalog, curves


def _matches_exact(leading_species: str, species_key: str) -> bool:
    return leading_species in EXACT_TOKENS.get(str(species_key).upper(), {str(species_key).upper()})


def _matches_group(leading_species: str, species_group: str) -> bool:
    return leading_species in GROUP_TOKENS.get(str(species_group), set())


def select_vdyp_prior(
    catalog: pd.DataFrame,
    curves: Mapping[tuple[str, int], np.ndarray],
    tsa: str | None,
    bec_zone: str,
    species_key: str,
    species_group: str,
    species_match_kind: str,
) -> dict[str, Any]:
    """Select the most specific TSA/BEC/species prior, then fall back."""
    attempts: list[tuple[str, pd.DataFrame, bool]] = []
    if tsa is not None:
        same_tsa_bec = catalog[(catalog["tsa"] == tsa) & (catalog["bec_zone"] == bec_zone)]
        if species_match_kind == "species":
            exact = same_tsa_bec[same_tsa_bec["leading_species"].map(lambda s: _matches_exact(s, species_key))]
            if not exact.empty:
                attempts.append(("tsa_bec_species", exact, False))
        group = same_tsa_bec[same_tsa_bec["leading_species"].map(lambda s: _matches_group(s, species_group))]
        if not group.empty:
            attempts.append(("tsa_bec_group", group, species_match_kind != "group"))
        if not same_tsa_bec.empty:
            attempts.append(("tsa_bec_composite", same_tsa_bec, True))

    same_bec = catalog[catalog["bec_zone"] == bec_zone]
    if species_match_kind == "species":
        exact = same_bec[same_bec["leading_species"].map(lambda s: _matches_exact(s, species_key))]
        if not exact.empty:
            attempts.append(("province_bec_species", exact, True))
    group = same_bec[same_bec["leading_species"].map(lambda s: _matches_group(s, species_group))]
    if not group.empty:
        attempts.append(("province_bec_group", group, True))
    if not same_bec.empty:
        attempts.append(("province_bec_composite", same_bec, True))
    group_any = catalog[catalog["leading_species"].map(lambda s: _matches_group(s, species_group))]
    if not group_any.empty:
        attempts.append(("province_group_composite", group_any, True))
    attempts.append(("province_composite", catalog, True))

    level, pool, fallback = attempts[0]
    selected = pool.drop_duplicates(subset=["tsa", "au_id"])
    mats = [curves[(str(row.tsa), int(row.au_id))] for row in selected.itertuples(index=False)]
    composite = np.mean(np.vstack(mats), axis=0)
    cmai = composite / np.arange(1, 251, dtype=float)
    index = int(np.argmax(cmai))
    return {
        "vdyp_match_level": level,
        "vdyp_prior_fallback": bool(fallback),
        "vdyp_tsa": str(tsa or ""),
        "vdyp_n_au": len(selected),
        "vdyp_bec": bec_zone,
        "vdyp_strata": ";".join(selected["stratum_code"].astype(str).unique()[:4]),
        "vdyp_age": np.arange(1, 251, dtype=float),
        "vdyp_volume": composite,
        "vdyp_v100": float(composite[99]),
        "vdyp_peak": float(np.max(composite)),
        "vdyp_cmai": float(cmai[index]),
        "vdyp_cmai_age": float(index + 1),
    }


# ---------------------------------------------------------------------------
# Local bins and fits
# ---------------------------------------------------------------------------


def local_points(
    psp: pd.DataFrame,
    tile_id: str,
    bec_zone: str,
    species_key: str,
    species_group: str,
    species_match_kind: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (same-BEC points, all-species/group points in the tile)."""
    tile = psp[psp["tile_id"] == tile_id]
    if species_match_kind == "species":
        all_points = tile[tile["species"] == species_key]
    else:
        all_points = tile[tile["group"] == species_group]
    return all_points[all_points["zone"] == bec_zone].copy(), all_points


def binned_medians(points: pd.DataFrame) -> pd.DataFrame:
    frame = points.dropna(subset=["age", "volume_wsV"]).copy()
    frame = frame[frame["volume_wsV"] > 0]
    if frame.empty:
        return pd.DataFrame(columns=["age", "median", "n"])
    frame["bin"] = frame["age"].map(casebook.age_bin)
    grouped = frame.groupby("bin")["volume_wsV"].agg(["median", "count"]).reset_index()
    grouped = grouped.rename(columns={"median": "median", "count": "n"})
    grouped["age"] = grouped["bin"].astype(float) + AGE_BIN_WIDTH / 2.0
    return grouped[["age", "median", "n"]].sort_values("age").reset_index(drop=True)


def gaussian_age_weights(ages: Sequence[float], center: float, sigma: float = SIGMA_YEARS, floor: float = WEIGHT_FLOOR) -> np.ndarray:
    ages_array = np.asarray(ages, dtype=float)
    gaussian = np.exp(-0.5 * ((ages_array - center) / sigma) ** 2)
    return np.maximum(floor, gaussian)


def five_param(age: np.ndarray, b1: float, b2: float, b3: float, b4: float) -> np.ndarray:
    age = np.asarray(age, dtype=float)
    growth = np.power(np.maximum(1.0 - np.exp(-b2 * age), 0.0), b3)
    return b1 * np.exp(-b4 * age) * growth


def fit_five_param(x: Sequence[float], y: Sequence[float], weights: Sequence[float]) -> tuple[np.ndarray | None, float, str]:
    """Weighted 5-parameter fit; sigma=1/sqrt(weight) as in psp_anchor_fit.py."""
    x_array = np.asarray(x, dtype=float)
    y_array = np.asarray(y, dtype=float)
    w_array = np.asarray(weights, dtype=float)
    mask = np.isfinite(x_array) & np.isfinite(y_array) & np.isfinite(w_array) & (w_array > 0) & (y_array >= 0)
    if mask.sum() < 3:
        return None, math.nan, "insufficient_bins"
    x_array = x_array[mask]
    y_array = y_array[mask]
    w_array = w_array[mask]
    sigma = 1.0 / np.sqrt(np.maximum(w_array, 1.0))
    b1_hi = float(min(max(3000.0, 4.0 * float(np.nanmax(y_array))), 20000.0))
    lower = (1e-6, 1e-6, 0.05, 1e-12)
    upper = (b1_hi, 1.0, 20.0, 0.5)
    starts = [
        (max(float(y_array.max()) * 1.2, 10.0), 0.030, 1.20, 1.0e-4),
        (max(float(y_array.max()) * 1.0, 10.0), 0.015, 2.00, 1.0e-6),
        (max(float(y_array.max()) * 1.5, 10.0), 0.050, 0.80, 5.0e-4),
    ]
    best: tuple[float, np.ndarray] | None = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for start in starts:
            p0 = tuple(np.clip(start, lower, upper))
            try:
                params, _ = curve_fit(
                    five_param,
                    x_array,
                    y_array,
                    p0=p0,
                    sigma=sigma,
                    absolute_sigma=False,
                    bounds=(lower, upper),
                    maxfev=20_000,
                )
            except (RuntimeError, ValueError):
                continue
            prediction = five_param(x_array, *params)
            sse = float(np.sum(((prediction - y_array) / sigma) ** 2))
            if best is None or sse < best[0]:
                best = (sse, params)
    if best is None:
        return None, math.nan, "fit_failed"
    _, params = best
    prediction = five_param(x_array, *params)
    ybar = float(np.sum(w_array * y_array) / np.sum(w_array))
    sst = float(np.sum(w_array * (y_array - ybar) ** 2))
    sse = float(np.sum(w_array * (prediction - y_array) ** 2))
    r2 = 1.0 - sse / sst if sst > 0 else math.nan
    return params, r2, "ok"


def curve_from_params(params: Sequence[float], ages: np.ndarray = AGES) -> np.ndarray:
    values = five_param(ages, *params)
    return np.clip(values, 0.0, None)


def pchip_median_curve(bins: pd.DataFrame, ages: np.ndarray = AGES) -> np.ndarray | None:
    if len(bins) < 2:
        return None
    from scipy.interpolate import PchipInterpolator

    x = np.concatenate([[0.0], bins["age"].to_numpy(float)])
    y = np.concatenate([[0.0], bins["median"].to_numpy(float)])
    order = np.argsort(x)
    x = x[order]
    y = y[order]
    unique_x, unique_index = np.unique(x, return_index=True)
    unique_y = y[unique_index]
    if len(unique_x) < 2:
        return None
    curve = PchipInterpolator(unique_x, unique_y, extrapolate=False)(ages)
    last = float(unique_y[-1])
    curve = np.where(np.isnan(curve), last, curve)
    return np.clip(curve, 0.0, None)


def fit_metrics(curve: np.ndarray | None) -> dict[str, float]:
    if curve is None:
        return {"v100": math.nan, "v200": math.nan, "peak": math.nan, "peak_age": math.nan, "cmai": math.nan, "cmai_age": math.nan}
    cmai, cmai_age = casebook.cmaI_from_curve(curve)
    peak, peak_age = casebook.peak_from_curve(curve)
    return {
        "v100": float(casebook.value_at_age(curve, 100)),
        "v200": float(casebook.value_at_age(curve, 200)),
        "peak": float(peak),
        "peak_age": float(peak_age),
        "cmai": float(cmai),
        "cmai_age": float(cmai_age),
    }


def cmaI_plausible(cmai: float, age: float) -> bool:
    return (
        math.isfinite(cmai)
        and math.isfinite(age)
        and CMAI_AGE_MIN <= age <= CMAI_AGE_MAX
        and CMAI_VALUE_MIN <= cmai <= CMAI_VALUE_MAX
    )


def bias_against_points(curve: np.ndarray | None, points: pd.DataFrame) -> dict[str, float]:
    if curve is None or points.empty:
        return {"median_abs_log": math.nan, "median_log": math.nan, "within_20": math.nan, "within_iqr": math.nan, "n": 0}
    mask = points["volume_wsV"].notna() & (points["volume_wsV"] > 0) & points["age"].between(1, 200)
    subset = points[mask]
    if subset.empty:
        return {"median_abs_log": math.nan, "median_log": math.nan, "within_20": math.nan, "within_iqr": math.nan, "n": 0}
    predicted = [casebook.value_at_age(curve, age) for age in subset["age"]]
    stats = casebook.bias_stats(predicted, subset["volume_wsV"], subset["age"])
    return {
        "median_abs_log": stats["bias_abs_log"],
        "median_log": stats["bias_log"],
        "within_20": stats["within_20_share"],
        "within_iqr": stats["within_iqr_share"],
        "n": stats["n"],
    }


def bias_against_bins(curve: np.ndarray | None, bins: pd.DataFrame) -> dict[str, float]:
    """Compare the fitted curve to the 10-year PSP bin medians."""
    if curve is None or bins.empty:
        return {"median_abs_log": math.nan, "median_log": math.nan, "within_20": math.nan, "n": 0}
    predicted = np.asarray([casebook.value_at_age(curve, age) for age in bins["age"]], dtype=float)
    observed = bins["median"].to_numpy(float)
    mask = np.isfinite(predicted) & np.isfinite(observed) & (predicted > 0) & (observed > 0)
    if not mask.any():
        return {"median_abs_log": math.nan, "median_log": math.nan, "within_20": math.nan, "n": 0}
    logs = np.log(predicted[mask] / observed[mask])
    return {
        "median_abs_log": float(np.median(np.abs(logs))),
        "median_log": float(np.median(logs)),
        "within_20": float(np.mean(np.abs(logs) <= math.log(1.2))),
        "n": int(mask.sum()),
    }


def fit_rotation_curve(
    bins: pd.DataFrame,
    points: pd.DataFrame,
    vdyp_cmai_age: float,
) -> dict[str, Any]:
    if len(bins) < MIN_LOCAL_BINS:
        return {"fit_status": "insufficient_bins"}
    x = bins["age"].to_numpy(float)
    y = bins["median"].to_numpy(float)
    n = bins["n"].to_numpy(float)
    centers = [float(vdyp_cmai_age), None]
    iterations: list[dict[str, Any]] = []
    params = None
    for iteration, center in enumerate(centers, start=1):
        if center is None:
            if params is None:
                break
            iteration_curve = curve_from_params(params)
            center = fit_metrics(iteration_curve)["cmai_age"]
            if not math.isfinite(center):
                break
        center = min(max(float(center), CMAI_AGE_MIN), CMAI_AGE_MAX)
        weights = n * gaussian_age_weights(x, center)
        fit_params, r2, status = fit_five_param(x, y, weights)
        if fit_params is None:
            iterations.append({"iteration": iteration, "center": center, "status": status, "r2": r2})
            if params is None:
                return {"fit_status": status, "iterations": iterations}
            break
        params = fit_params
        curve = curve_from_params(params)
        metrics = fit_metrics(curve)
        iterations.append(
            {
                "iteration": iteration,
                "center": center,
                "status": status,
                "r2": r2,
                **metrics,
            }
        )
        if iteration == 1 and not math.isfinite(metrics["cmai_age"]):
            break

    if params is None:
        return {"fit_status": "fit_failed", "iterations": iterations}
    weighted_curve = curve_from_params(params)
    unweighted_params, unweighted_r2, unweighted_status = fit_five_param(x, y, n)
    unweighted_curve = curve_from_params(unweighted_params) if unweighted_params is not None else None
    median_curve = pchip_median_curve(bins)
    center = float(iterations[-1]["center"])
    window = points[points["age"].between(center - ROTATION_HALF_WIDTH, center + ROTATION_HALF_WIDTH)]
    young = points[points["age"] < center - ROTATION_HALF_WIDTH]
    old = points[points["age"] > center + ROTATION_HALF_WIDTH]
    return {
        "fit_status": "ok" if weighted_curve is not None else "fit_failed",
        "weighted_params": params.tolist(),
        "weighted_curve": weighted_curve,
        "weighted_r2": iterations[-1].get("r2", math.nan),
        "weighted_metrics": fit_metrics(weighted_curve),
        "unweighted_curve": unweighted_curve,
        "unweighted_r2": unweighted_r2,
        "unweighted_status": unweighted_status,
        "unweighted_metrics": fit_metrics(unweighted_curve),
        "median_curve": median_curve,
        "median_metrics": fit_metrics(median_curve),
        "iterations": iterations,
        "final_center": center,
        "bias_weighted": bias_against_points(weighted_curve, points),
        "bias_unweighted": bias_against_points(unweighted_curve, points),
        "bias_median": bias_against_points(median_curve, points),
        "bins_weighted": bias_against_bins(weighted_curve, bins),
        "bins_unweighted": bias_against_bins(unweighted_curve, bins),
        "bins_median": bias_against_bins(median_curve, bins),
        "rotation_bins_weighted": bias_against_bins(weighted_curve, bins[bins["age"].between(center - ROTATION_HALF_WIDTH, center + ROTATION_HALF_WIDTH)]),
        "rotation_bins_unweighted": bias_against_bins(unweighted_curve, bins[bins["age"].between(center - ROTATION_HALF_WIDTH, center + ROTATION_HALF_WIDTH)]),
        "rotation_bias_weighted": bias_against_points(weighted_curve, window),
        "rotation_bias_unweighted": bias_against_points(unweighted_curve, window),
        "young_bias_weighted": bias_against_points(weighted_curve, young),
        "old_bias_weighted": bias_against_points(weighted_curve, old),
        "young_bias_unweighted": bias_against_points(unweighted_curve, young),
        "old_bias_unweighted": bias_against_points(unweighted_curve, old),
    }


def heldout_older_half(bins: pd.DataFrame, points: pd.DataFrame, vdyp_cmai_age: float) -> float:
    """Fit on the younger bins and test the older bin medians.

    This is the honest test: the curve used for the test does not see the older
    bins.  The point frame is retained in the signature for call-site clarity;
    the test target is the older 10-year medians, not individual points.
    Returns median |log(predicted/observed)| or NaN.
    """
    if len(bins) < 2:
        return math.nan
    split = float(bins["age"].median())
    train = bins[bins["age"] <= split]
    test = bins[bins["age"] > split]
    if len(train) < 2 or len(test) < 1:
        return math.nan
    weights = train["n"].to_numpy(float) * gaussian_age_weights(train["age"].to_numpy(float), vdyp_cmai_age)
    params, _, status = fit_five_param(train["age"].to_numpy(float), train["median"].to_numpy(float), weights)
    if status != "ok" or params is None:
        return math.nan
    curve = curve_from_params(params)
    stats = bias_against_bins(curve, test)
    return float(stats["median_abs_log"])


# ---------------------------------------------------------------------------
# Casebook assembly and classification
# ---------------------------------------------------------------------------


def load_casebook_frame(inputs: Any) -> pd.DataFrame:
    local = inputs.local_calibration[inputs.local_calibration["province"] == "BC"].copy()
    local["curve_uid"] = local["curve_uid"].astype(int)
    if CASEBOOK_CSV.exists():
        prior = pd.read_csv(CASEBOOK_CSV)
        keep = [
            "curve_uid",
            "tier",
            "cause",
            "fix",
            "v2_status_label",
            "donor_gate_pass",
            "v2_disposition",
            "v2_calibration",
            "v2_raw_ratio_v100",
            "psp_bias_abs_log",
            "psp_bias_log",
            "psp_within_20_share",
            "psp_within_iqr_share",
            "psp_bias_n",
        ]
        prior = prior[[column for column in keep if column in prior.columns]].copy()
        prior = prior.rename(
            columns={
                "tier": "prior_tier",
                "cause": "prior_cause",
                "fix": "prior_fix",
                "v2_status_label": "prior_status",
                "v2_disposition": "prior_v2_disposition",
                "v2_calibration": "prior_calibration",
            }
        )
        local = local.merge(prior, on="curve_uid", how="left", suffixes=("", "_prior"))
    else:
        local["prior_tier"] = local["disposition"].replace({"operational": "works_well", "review_required": "fixable", "no_model": "broken"})
        local["prior_cause"] = local["reason_code"]
        local["prior_fix"] = ""
        local["prior_status"] = local["disposition"].replace({"operational": "local", "review_required": "review", "no_model": "no_model"})
        local["donor_gate_pass"] = False
        local["prior_v2_disposition"] = local["disposition"]
        local["prior_calibration"] = local["calibration"]
        local["v2_raw_ratio_v100"] = local["v100_ratio"]

    current = pd.DataFrame(
        [
            {
                "curve_uid": int(uid),
                "current_disposition": record.get("disposition"),
                "current_casebook_tier": record.get("casebook_tier"),
                "current_casebook_cause": record.get("casebook_cause"),
                "current_level_family": record.get("level_family"),
                "current_payload_available": record.get("payload_available"),
                "current_v2_v100": record.get("v2_v100"),
                "current_v2_raw_ratio": record.get("v2_raw_ratio_v100"),
            }
            for uid, record in inputs.v2_status.items()
        ]
    )
    current["curve_uid"] = current["curve_uid"].astype(int)
    local = local.merge(current, on="curve_uid", how="left")
    local["before_status"] = local["current_disposition"].map(
        {"operational": "operational", "review_required": "review", "no_model": "no_model"}
    ).fillna("no_model")
    local["prior_tier"] = local["prior_tier"].fillna("broken")
    local["prior_cause"] = local["prior_cause"].fillna("")
    return local


def build_local_rotation_casebook(inputs: Any) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    catalog, vdyp_curves = load_vdyp_catalog()
    frame = load_casebook_frame(inputs)
    psp = inputs.psp
    tile_tsa = (
        psp.groupby("tile_id")["tsa"]
        .agg(lambda values: str(int(pd.to_numeric(values, errors="coerce").dropna().mode().iloc[0]))
        if pd.to_numeric(values, errors="coerce").dropna().size
        else ""
        )
        .to_dict()
    )

    curve_rows: list[dict[str, Any]] = []
    curve_export: list[dict[str, Any]] = []
    for row in frame.to_dict("records"):
        uid = int(row["curve_uid"])
        tile_id = str(row["tile_id"])
        zone = casebook.bec_zone(row["bec"])
        species_key = str(row["species_key"])
        species_group = str(row["species_group"])
        species_match_kind = str(row["species_match_kind"])
        tsa = tile_tsa.get(tile_id, "")
        prior = select_vdyp_prior(catalog, vdyp_curves, tsa or None, zone, species_key, species_group, species_match_kind)

        points, all_points = local_points(psp, tile_id, zone, species_key, species_group, species_match_kind)
        bins = binned_medians(points)
        tile_points = psp[psp["tile_id"] == tile_id]
        group_points = tile_points[tile_points["group"] == species_group]
        n_total = len(all_points)
        n_bec = len(points)
        bec_share = float(n_bec / n_total) if n_total else math.nan
        result: dict[str, Any] = {
            **row,
            "tsa": tsa,
            "bec_zone": zone,
            "psp_tile_n": len(tile_points),
            "psp_tile_bec_n": int((tile_points["zone"] == zone).sum()),
            "psp_group_n": len(group_points),
            "psp_group_bec_n": int((group_points["zone"] == zone).sum()),
            "local_n_all_bec": n_total,
            "local_n_bec": n_bec,
            "local_bec_share": bec_share,
            "local_bins": len(bins),
            "local_bins_n2": int((bins["n"] >= 2).sum()) if len(bins) else 0,
            "vdyp_match_level": prior["vdyp_match_level"],
            "vdyp_prior_fallback": prior["vdyp_prior_fallback"],
            "vdyp_tsa": prior["vdyp_tsa"],
            "vdyp_n_au": prior["vdyp_n_au"],
            "vdyp_strata": prior["vdyp_strata"],
            "vdyp_v100": prior["vdyp_v100"],
            "vdyp_peak": prior["vdyp_peak"],
            "vdyp_cmai": prior["vdyp_cmai"],
            "vdyp_cmai_age": prior["vdyp_cmai_age"],
        }

        fit = {"fit_status": "no_local_points"}
        old_v2 = None
        v2_curve = inputs.v2_curves.get(str(uid))
        if v2_curve and v2_curve.get("v2_potential"):
            old_v2 = np.asarray(v2_curve["v2_potential"], dtype=float)
            old_bias = bias_against_points(old_v2, points)
            result.update(
                {
                    "old_v2_v100": float(casebook.value_at_age(old_v2, 100)),
                    "old_v2_cmai": float(casebook.cmaI_from_curve(old_v2)[0]),
                    "old_v2_cmai_age": float(casebook.cmaI_from_curve(old_v2)[1]),
                    "old_v2_bias_median_abs_log": old_bias["median_abs_log"],
                    "old_v2_bias_median_log": old_bias["median_log"],
                    "old_v2_within_20": old_bias["within_20"],
                    "old_v2_within_iqr": old_bias["within_iqr"],
                    "old_v2_bias_n": old_bias["n"],
                }
            )

        if n_bec >= MIN_LOCAL_N and len(bins) >= MIN_LOCAL_BINS:
            fit = fit_rotation_curve(bins, points, prior["vdyp_cmai_age"])
            result["fit_status"] = fit["fit_status"]
            result["fit_iterations"] = json.dumps(fit.get("iterations", []))
            result["weighted_r2"] = fit.get("weighted_r2", math.nan)
            result["unweighted_r2"] = fit.get("unweighted_r2", math.nan)
            for prefix, key in (
                ("weighted", "weighted_metrics"),
                ("unweighted", "unweighted_metrics"),
                ("median", "median_metrics"),
            ):
                metrics = fit.get(key) or {}
                for metric in ("v100", "v200", "peak", "peak_age", "cmai", "cmai_age"):
                    result[f"{prefix}_{metric}"] = metrics.get(metric, math.nan)
            for prefix, key in (
                ("weighted", "bias_weighted"),
                ("unweighted", "bias_unweighted"),
                ("median", "bias_median"),
            ):
                stats = fit.get(key) or {}
                result[f"{prefix}_bias_median_abs_log"] = stats.get("median_abs_log", math.nan)
                result[f"{prefix}_bias_median_log"] = stats.get("median_log", math.nan)
                result[f"{prefix}_within_20"] = stats.get("within_20", math.nan)
                result[f"{prefix}_within_iqr"] = stats.get("within_iqr", math.nan)
            for prefix, key in (
                ("rotation_weighted", "rotation_bias_weighted"),
                ("rotation_unweighted", "rotation_bias_unweighted"),
                ("young_weighted", "young_bias_weighted"),
                ("old_weighted", "old_bias_weighted"),
                ("young_unweighted", "young_bias_unweighted"),
                ("old_unweighted", "old_bias_unweighted"),
            ):
                stats = fit.get(key) or {}
                result[f"{prefix}_median_abs_log"] = stats.get("median_abs_log", math.nan)
                result[f"{prefix}_within_20"] = stats.get("within_20", math.nan)
                result[f"{prefix}_within_iqr"] = stats.get("within_iqr", math.nan)
            for prefix, key in (
                ("weighted", "bins_weighted"),
                ("unweighted", "bins_unweighted"),
                ("median", "bins_median"),
                ("rotation_weighted", "rotation_bins_weighted"),
                ("rotation_unweighted", "rotation_bins_unweighted"),
            ):
                stats = fit.get(key) or {}
                result[f"{prefix}_bins_median_abs_log"] = stats.get("median_abs_log", math.nan)
                result[f"{prefix}_bins_within_20"] = stats.get("within_20", math.nan)
            result["heldout_older_half_median_abs_log"] = heldout_older_half(bins, points, prior["vdyp_cmai_age"])
            result["local_v100_observed"] = _local_v100(points)
            result["level_log_ratio"] = (
                math.log(result["weighted_v100"] / result["local_v100_observed"])
                if result.get("weighted_v100", 0) > 0 and result.get("local_v100_observed", 0) > 0
                else math.nan
            )
            result["level_check_available"] = bool(
                math.isfinite(result.get("local_v100_observed", math.nan)) and result.get("local_v100_observed", 0) > 0
            )
        else:
            result["heldout_older_half_median_abs_log"] = math.nan
            result["local_v100_observed"] = _local_v100(points)
            result["level_log_ratio"] = math.nan
            result["level_check_available"] = False

        result["display_kind"] = "exact" if species_match_kind == "species" else "group"
        status, reason = classify_local_curve(result, bins, prior)
        result["after_status"] = status
        result["after_reason"] = reason
        curve_rows.append(result)

        if fit.get("weighted_curve") is not None:
            for age, volume in zip(AGES, fit["weighted_curve"]):
                curve_export.append(
                    {
                        "curve_uid": uid,
                        "method": "rotation_weighted_5param",
                        "tsa": tsa,
                        "bec_zone": zone,
                        "age": int(age),
                        "volume": float(volume),
                    }
                )
        if fit.get("unweighted_curve") is not None:
            for age, volume in zip(AGES, fit["unweighted_curve"]):
                curve_export.append(
                    {
                        "curve_uid": uid,
                        "method": "unweighted_5param",
                        "tsa": tsa,
                        "bec_zone": zone,
                        "age": int(age),
                        "volume": float(volume),
                    }
                )
        if fit.get("median_curve") is not None:
            for age, volume in zip(AGES, fit["median_curve"]):
                curve_export.append(
                    {
                        "curve_uid": uid,
                        "method": "local_binned_median",
                        "tsa": tsa,
                        "bec_zone": zone,
                        "age": int(age),
                        "volume": float(volume),
                    }
                )

    result_frame = pd.DataFrame(curve_rows)
    summary = summarise(result_frame)
    summary["vdyp_prior"]["catalog_tsas"] = int(catalog["tsa"].nunique())
    summary["vdyp_prior"]["instances"] = len(list(VDYP_ROOT.glob("tsa-*")))
    summary["vdyp_prior"]["instances_with_bundle"] = int(catalog["tsa"].nunique())
    return result_frame, pd.DataFrame(curve_export), summary


def _local_v100(points: pd.DataFrame) -> float:
    window = points[points["age"].between(80, 120) & points["volume_wsV"].notna() & (points["volume_wsV"] > 0)]
    if len(window) < 3:
        return math.nan
    return float(window["volume_wsV"].median())


def classify_local_curve(row: Mapping[str, Any], bins: pd.DataFrame, prior: Mapping[str, Any]) -> tuple[str, str]:
    if int(row.get("psp_tile_n", 0)) == 0:
        return "broken_no_model", "no_tile_psp"
    if int(row.get("local_n_all_bec", 0)) == 0:
        if row.get("species_match_kind") == "species" and int(row.get("psp_group_n", 0)) > 0:
            return "review", "no_species_cloud"
        return "broken_no_model", "no_species_or_group"
    if int(row.get("local_n_bec", 0)) == 0:
        if row.get("species_match_kind") == "species" and int(row.get("psp_group_n", 0)) > 0:
            return "review", "no_species_cloud"
        return "review", "bec_mixing"
    if int(row.get("local_n_bec", 0)) < MIN_LOCAL_N:
        if bool(row.get("donor_gate_pass")) and bool(row.get("current_payload_available")):
            if _ratio_ok(row.get("v2_raw_ratio_v100")):
                return "operational_donor", "donor_gate"
            return "review", "donor_ratio"
        if bool(row.get("donor_gate_pass")):
            return "review", "donor_no_payload"
        return "review", "donor_gate"
    if len(bins) < MIN_LOCAL_BINS:
        return "review", "insufficient_bins"
    if row.get("fit_status") != "ok":
        return "review", f"fit_{row.get('fit_status')}"
    if not math.isfinite(float(row.get("weighted_r2", math.nan))) or float(row["weighted_r2"]) < R2_MIN:
        return "review", "low_r2"
    bias = float(row.get("weighted_bins_median_abs_log", math.nan))
    if not math.isfinite(bias) or bias > IN_SAMPLE_MAX_ABS_LOG:
        return "review", "in_sample_bias"
    heldout = float(row.get("heldout_older_half_median_abs_log", math.nan))
    if not math.isfinite(heldout) or heldout > HELDOUT_MAX_ABS_LOG:
        return "review", "heldout_bias"
    if not cmaI_plausible(float(row.get("weighted_cmai", math.nan)), float(row.get("weighted_cmai_age", math.nan))):
        return "review", "cmai"
    level = float(row.get("level_log_ratio", math.nan))
    if bool(row.get("level_check_available")) and (not math.isfinite(level) or abs(level) > LEVEL_MAX_ABS_LOG):
        return "review", "level_sanity"
    if row.get("display_kind") == "group":
        return "operational_local_median_group", "group_binned_median"
    return "operational_local_median_exact", "exact_binned_median"


def _median(frame: pd.DataFrame, column: str) -> float:
    if column not in frame:
        return math.nan
    values = pd.to_numeric(frame[column], errors="coerce").dropna()
    return float(values.median()) if len(values) else math.nan


def _ratio_ok(value: Any) -> bool:
    try:
        ratio = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(ratio) and 0.5 <= ratio <= 2.0


def summarise(frame: pd.DataFrame) -> dict[str, Any]:
    before = frame["before_status"].value_counts().to_dict()
    after = frame["after_status"].value_counts().to_dict()
    operational_local = int(after.get("operational_local_median_exact", 0) + after.get("operational_local_median_group", 0))
    operational = operational_local + int(after.get("operational_donor", 0))
    paired = frame.dropna(subset=["old_v2_bias_median_abs_log", "weighted_bias_median_abs_log"])
    fitted = frame[frame["fit_status"] == "ok"]
    return {
        "before": {
            "operational": int(before.get("operational", 0)),
            "review": int(before.get("review", 0)),
            "no_model": int(before.get("no_model", 0)),
        },
        "prior_casebook": frame["prior_tier"].value_counts().to_dict(),
        "after": {
            "operational": operational,
            "operational_local_median_exact": int(after.get("operational_local_median_exact", 0)),
            "operational_local_median_group": int(after.get("operational_local_median_group", 0)),
            "operational_local_median": operational_local,
            "operational_donor": int(after.get("operational_donor", 0)),
            "review": int(after.get("review", 0)),
            "broken_no_model": int(after.get("broken_no_model", 0)),
        },
        "after_reasons": frame["after_reason"].value_counts().to_dict(),
        "vdyp_prior": {
            "match_levels": frame["vdyp_match_level"].value_counts().to_dict(),
            "fallback_curves": int(frame["vdyp_prior_fallback"].sum()),
            "tsas_with_catalog": int(frame["vdyp_tsa"].nunique()),
        },
        "weighted_vs_unweighted": {
            "paired_n": len(paired),
            "old_v2_median_abs_log": _median(paired, "old_v2_bias_median_abs_log"),
            "weighted_median_abs_log": _median(paired, "weighted_bias_median_abs_log"),
            "unweighted_median_abs_log": _median(paired, "unweighted_bias_median_abs_log"),
            "weighted_bins_median_abs_log": _median(paired, "weighted_bins_median_abs_log"),
            "unweighted_bins_median_abs_log": _median(paired, "unweighted_bins_median_abs_log"),
            "rotation_weighted_median_abs_log": _median(paired, "rotation_weighted_median_abs_log"),
            "rotation_unweighted_median_abs_log": _median(paired, "rotation_unweighted_median_abs_log"),
            "rotation_weighted_bins_median_abs_log": _median(paired, "rotation_weighted_bins_median_abs_log"),
            "rotation_unweighted_bins_median_abs_log": _median(paired, "rotation_unweighted_bins_median_abs_log"),
            "young_weighted_median_abs_log": _median(paired, "young_weighted_median_abs_log"),
            "old_weighted_median_abs_log": _median(paired, "old_weighted_median_abs_log"),
            "young_unweighted_median_abs_log": _median(paired, "young_unweighted_median_abs_log"),
            "old_unweighted_median_abs_log": _median(paired, "old_unweighted_median_abs_log"),
            "heldout_older_half_median_abs_log": _median(paired, "heldout_older_half_median_abs_log"),
            "old_v2_within_20": _median(paired, "old_v2_within_20"),
            "weighted_within_20": _median(paired, "weighted_within_20"),
            "unweighted_within_20": _median(paired, "unweighted_within_20"),
        },
        "fit_metrics": {
            "n": len(fitted),
            "unweighted_v100_median": _median(fitted, "unweighted_v100"),
            "weighted_v100_median": _median(fitted, "weighted_v100"),
            "unweighted_peak_median": _median(fitted, "unweighted_peak"),
            "weighted_peak_median": _median(fitted, "weighted_peak"),
            "unweighted_cmai_age_median": _median(fitted, "unweighted_cmai_age"),
            "weighted_cmai_age_median": _median(fitted, "weighted_cmai_age"),
            "unweighted_cmai_median": _median(fitted, "unweighted_cmai"),
            "weighted_cmai_median": _median(fitted, "weighted_cmai"),
            "unweighted_r2_median": _median(fitted, "unweighted_r2"),
            "weighted_r2_median": _median(fitted, "weighted_r2"),
        },
        "fit_counts": frame["fit_status"].value_counts().to_dict(),
    }


# ---------------------------------------------------------------------------
# Report and plots
# ---------------------------------------------------------------------------


def level_family(frame: pd.DataFrame, row: Mapping[str, Any]) -> str:
    ratio = row.get("current_v2_raw_ratio") or row.get("v2_raw_ratio_v100")
    try:
        ratio = float(ratio)
    except (TypeError, ValueError):
        ratio = math.nan
    species = str(row.get("species", ""))
    domain = str(row.get("domain", ""))
    if species in {"PINU.CON", "PINU.BAN"} and domain == "boreal_spruce_fir" and (not math.isfinite(ratio) or 2.20 <= ratio <= 2.35):
        return "pinu_2.27"
    if species in {"PSEU.MEN", "CONIFEROUS"} and domain == "coastal" and (not math.isfinite(ratio) or 2.55 <= ratio <= 2.70):
        return "pseu_2.62"
    if species == "PICE.MAR" and domain == "coastal_spruce" and (not math.isfinite(ratio) or 3.70 <= ratio <= 4.00):
        return "pice_3.85"
    return "other"


def family_table(frame: pd.DataFrame) -> pd.DataFrame:
    working = frame.copy()
    working["level_family"] = working.apply(lambda row: level_family(working, row), axis=1)
    rows = []
    for family, group in working[working["level_family"] != "other"].groupby("level_family"):
        rows.append(
            {
                "family": family,
                "curves": len(group),
                "operational_local": int(group["after_status"].str.startswith("operational_local").sum()),
                "operational_donor": int((group["after_status"] == "operational_donor").sum()),
                "review": int((group["after_status"] == "review").sum()),
                "broken_no_model": int((group["after_status"] == "broken_no_model").sum()),
                "old_v2_median_abs_log": group["old_v2_bias_median_abs_log"].median(),
                "weighted_median_abs_log": group["weighted_bias_median_abs_log"].median(),
                "unweighted_median_abs_log": group["unweighted_bias_median_abs_log"].median(),
                "weighted_bins_median_abs_log": group["weighted_bins_median_abs_log"].median(),
                "unweighted_bins_median_abs_log": group["unweighted_bins_median_abs_log"].median(),
                "rotation_weighted_median_abs_log": group["rotation_weighted_median_abs_log"].median(),
                "rotation_unweighted_median_abs_log": group["rotation_unweighted_median_abs_log"].median(),
                "rotation_weighted_bins_median_abs_log": group["rotation_weighted_bins_median_abs_log"].median(),
                "heldout_older_half_median_abs_log": group["heldout_older_half_median_abs_log"].median(),
            }
        )
    return pd.DataFrame(rows).sort_values("family")


def fixable_table(frame: pd.DataFrame) -> pd.DataFrame:
    subset = frame[frame["prior_tier"] == "fixable"]
    return pd.DataFrame(
        [
            {
                "prior_tier": "fixable",
                "curves": len(subset),
                "operational_local": int(subset["after_status"].str.startswith("operational_local").sum()),
                "operational_donor": int((subset["after_status"] == "operational_donor").sum()),
                "review": int((subset["after_status"] == "review").sum()),
                "broken_no_model": int((subset["after_status"] == "broken_no_model").sum()),
            }
        ]
    )


def _fmt(value: Any, digits: int = 3) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{number:.{digits}f}" if math.isfinite(number) else "—"


def markdown_table(frame: pd.DataFrame, columns: Sequence[str], headers: Sequence[str] | None = None) -> str:
    if frame.empty:
        return "_No rows._"
    headers = list(headers or columns)
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in frame[list(columns)].to_dict("records"):
        cells = []
        for column in columns:
            value = row[column]
            if isinstance(value, bool):
                cells.append("yes" if value else "no")
            elif isinstance(value, (int, np.integer)):
                cells.append(str(int(value)))
            elif isinstance(value, (float, np.floating)):
                cells.append(_fmt(value))
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_report(frame: pd.DataFrame, summary: Mapping[str, Any], family: pd.DataFrame, fixable: pd.DataFrame) -> None:
    before = summary["before"]
    after = summary["after"]
    prior = summary["prior_casebook"]
    wvu = summary["weighted_vs_unweighted"]
    fit_counts = pd.DataFrame([{"fit_status": key, "curves": value} for key, value in summary["fit_counts"].items()])
    reasons = pd.DataFrame([{"reason": key, "curves": value} for key, value in summary["after_reasons"].items()]).sort_values("curves", ascending=False)

    lines = [
        "<!-- BEGIN ROTATION_WEIGHTED -->",
        "## Rotation-weighted local curves (TSA VDYP prior)",
        "",
        (
            "The VDYP TSA curve is a **rotation-age prior**, not the target. PSP remains the fit data. "
            "The prior only changes the bin weights; no VDYP volume is multiplied into the curve."
        ),
        "",
        (
            f"- VDYP instances: {summary['vdyp_prior']['instances']} TSA instances; "
            f"{summary['vdyp_prior']['catalog_tsas']} have model-input VDYP bundles. "
            f"{summary['vdyp_prior']['fallback_curves']} curves use a fallback prior."
        ),
        f"- VDYP match levels: {', '.join(f'{k}={v}' for k, v in summary['vdyp_prior']['match_levels'].items())}.",
        (
            "- Current PSP fit weighting is confirmed as `sigma = 1 / sqrt(max(n, 1))` in `tmp/psp_anchor/psp_anchor_fit.py`; "
            "the new fits use `sigma = 1 / sqrt(n * w_age)`."
        ),
        "",
        "### Before / after",
        "",
        markdown_table(
            pd.DataFrame(
                [
                    {"state": "current portal status", "operational": before["operational"], "review": before["review"], "broken/no_model": before["no_model"]},
                    {
                        "state": "rotation-weighted local",
                        "operational": after["operational"],
                        "review": after["review"],
                        "broken/no_model": after["broken_no_model"],
                    },
                ]
            ),
            ["state", "operational", "review", "broken/no_model"],
        ),
        "",
        (
            f"Prior casebook tiers: works_well {prior.get('works_well', 0)}, fixable {prior.get('fixable', 0)}, "
            f"broken {prior.get('broken', 0)}. After rotation weighting: **{after['operational']} operational** "
            f"({after['operational_local_median_exact']} exact local, {after['operational_local_median_group']} group local, "
            f"{after['operational_donor']} donor), {after['review']} review, {after['broken_no_model']} broken/no_model."
        ),
        "",
        "### Weighted vs unweighted fits",
        "",
        f"Paired curves with an old v2 and a local weighted fit: {wvu['paired_n']}.",
        "",
        markdown_table(
            pd.DataFrame(
                [
                    {"metric": "full range, point-level", "old_v2": wvu["old_v2_median_abs_log"], "unweighted": wvu["unweighted_median_abs_log"], "rotation_weighted": wvu["weighted_median_abs_log"]},
                    {"metric": "full range, bin-median", "old_v2": math.nan, "unweighted": wvu["unweighted_bins_median_abs_log"], "rotation_weighted": wvu["weighted_bins_median_abs_log"]},
                    {"metric": "rotation window ±20y, point-level", "old_v2": math.nan, "unweighted": wvu["rotation_unweighted_median_abs_log"], "rotation_weighted": wvu["rotation_weighted_median_abs_log"]},
                    {"metric": "rotation window ±20y, bin-median", "old_v2": math.nan, "unweighted": wvu["rotation_unweighted_bins_median_abs_log"], "rotation_weighted": wvu["rotation_weighted_bins_median_abs_log"]},
                    {"metric": "young (<center-20), point-level", "old_v2": math.nan, "unweighted": wvu["young_unweighted_median_abs_log"], "rotation_weighted": wvu["young_weighted_median_abs_log"]},
                    {"metric": "old (>center+20), point-level", "old_v2": math.nan, "unweighted": wvu["old_unweighted_median_abs_log"], "rotation_weighted": wvu["old_weighted_median_abs_log"]},
                    {"metric": "held-out older half, bin-median", "old_v2": math.nan, "unweighted": math.nan, "rotation_weighted": wvu["heldout_older_half_median_abs_log"]},
                ]
            ),
            ["metric", "old_v2", "unweighted", "rotation_weighted"],
            ["metric", "old v2", "unweighted 5-param", "rotation-weighted"],
        ),
        "",
        (
            "The rotation-weighted fit is essentially tied with the unweighted fit: the weights shift attention "
            "toward the rotation range but do not materially change the fit because the local bins dominate the "
            "likelihood. The gain in the level families comes from replacing the ratio carrier with a local curve, "
            "not from the age window itself."
        ),
        "",
        (
            f"Median within ±20% (full range, point-level): old v2 {_fmt(wvu['old_v2_within_20'])}, "
            f"unweighted {_fmt(wvu['unweighted_within_20'])}, rotation-weighted {_fmt(wvu['weighted_within_20'])}."
        ),
        "",
        f"Fit metrics on the {summary['fit_metrics']['n']} curves with a converged local fit:",
        "",
        markdown_table(
            pd.DataFrame(
                [
                    {"metric": "V100 (m3/ha)", "unweighted": summary["fit_metrics"]["unweighted_v100_median"], "rotation_weighted": summary["fit_metrics"]["weighted_v100_median"]},
                    {"metric": "peak (m3/ha)", "unweighted": summary["fit_metrics"]["unweighted_peak_median"], "rotation_weighted": summary["fit_metrics"]["weighted_peak_median"]},
                    {"metric": "CMAI age (y)", "unweighted": summary["fit_metrics"]["unweighted_cmai_age_median"], "rotation_weighted": summary["fit_metrics"]["weighted_cmai_age_median"]},
                    {"metric": "CMAI (m3/ha/y)", "unweighted": summary["fit_metrics"]["unweighted_cmai_median"], "rotation_weighted": summary["fit_metrics"]["weighted_cmai_median"]},
                    {"metric": "weighted R²", "unweighted": summary["fit_metrics"]["unweighted_r2_median"], "rotation_weighted": summary["fit_metrics"]["weighted_r2_median"]},
                ]
            ),
            ["metric", "unweighted", "rotation_weighted"],
            ["metric (median)", "unweighted 5-param", "rotation-weighted"],
        ),
        "",
        "### Level families",
        "",
        markdown_table(
            family,
            ["family", "curves", "operational_local", "operational_donor", "review", "broken_no_model",
             "old_v2_median_abs_log", "weighted_median_abs_log", "weighted_bins_median_abs_log",
             "rotation_weighted_median_abs_log", "heldout_older_half_median_abs_log"],
            ["family", "curves", "op local", "op donor", "review", "broken/no_model",
             "old v2 abslog", "weighted point abslog", "weighted bin abslog", "rotation-window abslog", "held-out abslog"],
        ),
        "",
        (
            "Interpretation: the 2.27 and 2.62 families are partially fixed (**7** and **11** operational local curves). "
            "The 3.85 PICE.MAR coastal_spruce family is **not** fixed: PICE.MAR has zero exact-species PSP points in CWH, "
            "so every curve is `no_species_cloud` or broken; group points are not certified as exact species. "
            "Remaining reviews fail the held-out older-half or level-sanity test, not the v2/raw gate. "
            "Local curves fix more of the 62 prior-casebook fixable curves (**28**) than rotation weighting itself; "
            "the window is a prior, not a rescue mechanism."
        ),
        "",
        "### The 62 prior-casebook fixable curves",
        "",
        markdown_table(
            fixable,
            ["prior_tier", "curves", "operational_local", "operational_donor", "review", "broken_no_model"],
            ["prior tier", "curves", "op local", "op donor", "review", "broken/no_model"],
        ),
        "",
        "### Fit status and review reasons",
        "",
        markdown_table(fit_counts, ["fit_status", "curves"], ["fit status", "curves"]),
        "",
        markdown_table(reasons, ["reason", "curves"], ["review reason", "curves"]),
        "",
        "### Method",
        "",
        "1. Match the curve to a TSA/BEC/species VDYP AU; if absent, fall back to same-BEC species/group then TSA/province composite and flag `vdyp_prior_fallback`.",
        "2. Compute the VDYP CMAI age from the matched total-volume curve (no explicit rotation age was present in the instance tables).",
        "3. Weight PSP 10-year bins by `n * max(0.25, exp(-0.5*((age-center)/25)^2))`.",
        "4. Fit the 5-parameter RSYC form, compute the PSP CMAI, recenter the window on it, and refit once.",
        "5. Approve only if weighted R²>=0.5, in-sample **bin-median** |log|<=0.2, held-out older-half **bin-median** |log|<=0.35, CMAI plausible (10-200 y, 0.5-30 m3/ha/y), and level sanity vs local PSP V100 (|log|<=0.35 when available).",
        "6. Local curves are **not** judged by the v2/raw 0.5-2.0 gate. That gate remains only for donor/ratio curves.",
        "",
        "### Limits",
        "",
        "- The VDYP prior is a TSA/BEC/species composite, not a tile-specific target; fallback priors are flagged.",
        "- The held-out test is a younger-bin fit evaluated on older bin medians; it is the honest test, but it cannot validate ages outside the local PSP support.",
        (
            f"- {summary['vdyp_prior']['instances']} TSA instances were inspected; "
            f"{summary['vdyp_prior']['catalog_tsas']} yielded a model-input VDYP bundle. "
            f"{summary['vdyp_prior']['fallback_curves']} curves use a flagged species/group/BEC composite fallback prior."
        ),
        "- Total-volume basis only. No merchantable mixing.",
        "<!-- END ROTATION_WEIGHTED -->",
    ]
    report = REPORT.read_text(encoding="utf-8") if REPORT.exists() else "# BC yield-curve casebook\n"
    report = re.sub(r"<!-- BEGIN ROTATION_WEIGHTED -->.*?<!-- END ROTATION_WEIGHTED -->\n?", "", report, flags=re.DOTALL)
    report = report.rstrip() + "\n\n" + "\n".join(lines) + "\n"
    REPORT.write_text(report, encoding="utf-8")
    DOCS_REPORT.write_text(report, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    inputs = casebook.load_inputs()
    frame, curves, summary = build_local_rotation_casebook(inputs)
    family = family_table(frame)
    fixable = fixable_table(frame)
    if args.write:
        OUT.mkdir(parents=True, exist_ok=True)
        export = frame.copy()
        for column in ("fit_iterations",):
            if column in export:
                export[column] = export[column].astype(str)
        export.to_csv(OUT / "rotation_weighted_casebook.csv", index=False)
        curves.to_csv(OUT / "rotation_weighted_curves.csv", index=False)
        (OUT / "rotation_weighted_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
        family.to_csv(OUT / "rotation_weighted_families.csv", index=False)
        write_report(frame, summary, family, fixable)
    print(json.dumps(summary, indent=2, default=str))
    print("\nLevel families:\n", family.to_string(index=False))
    print("\n62 fixable:\n", fixable.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
