"""Generate one smooth five-parameter v2 curve for every BC curve UID.

The five-parameter RSYC form is fitted directly to the best available
evidence: exact species x BEC local PSP bins, group x BEC local bins, donor
bins, the TSA VDYP prior, or the raw RSYC prior.  A prior-shape penalty is
part of the least-squares objective; a PCHIP median is never blended into the
output.

This is a generator, not a filter.  Every UID receives a curve and an evidence
tier label that states what generated it.  No curve is dropped.

Usage:
    .venv/bin/python scripts/analysis/bc_all_curves.py --batch1
    .venv/bin/python scripts/analysis/bc_all_curves.py --all
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.analysis import bc_casebook as casebook
from scripts.analysis import bc_rotation_weighted as rotation

PSP = REPO_ROOT / "ui/public/data/yield_curves/psp_bc.json"
RAW = REPO_ROOT / "ui/public/data/yield_curves/province/BC.json"
CASEBOOK = REPO_ROOT / "tmp/bc_casebook/rotation_weighted_casebook.csv"
OUT_ROOT = REPO_ROOT / "tmp/bc_all"
AGES = np.arange(1, 201, dtype=float)
BIN_WIDTH = 10
PRIOR_AGES = np.arange(20.0, 201.0, 20.0)
BOUNDS = (
    np.array([1e-6, 1e-6, 0.05, 1e-12]),
    np.array([20000.0, 1.0, 20.0, 0.5]),
)

BATCH1 = [771, 1117, 778, 783]


def five_param(age: np.ndarray, params: np.ndarray) -> np.ndarray:
    b1, b2, b3, b4 = params
    age = np.asarray(age, dtype=float)
    growth = np.power(np.maximum(1.0 - np.exp(-b2 * age), 0.0), b3)
    return b1 * np.exp(-b4 * age) * growth


def bins_frame(points: pd.DataFrame) -> pd.DataFrame:
    frame = points.dropna(subset=["age", "volume_wsV"]).copy()
    frame = frame[(frame["volume_wsV"] > 0) & (frame["age"] >= 1) & (frame["age"] <= 200)]
    if frame.empty:
        return pd.DataFrame(columns=["age", "median", "n", "q25", "q75"])
    frame["bin"] = (frame["age"] // BIN_WIDTH) * BIN_WIDTH
    rows = []
    for start, part in frame.groupby("bin"):
        rows.append(
            {
                "age": float(start) + BIN_WIDTH / 2.0,
                "median": float(part["volume_wsV"].median()),
                "n": int(len(part)),
                "q25": float(part["volume_wsV"].quantile(0.25)),
                "q75": float(part["volume_wsV"].quantile(0.75)),
            }
        )
    return pd.DataFrame(rows).sort_values("age").reset_index(drop=True)


def evidence_points(
    psp: pd.DataFrame,
    row: pd.Series,
    tier: str,
) -> tuple[pd.DataFrame, str, float]:
    tile = psp[psp["tile_id"] == str(row["tile_id"])]
    zone = str(row["bec_zone"])
    species = str(row["species_key"])
    group = str(row["species_group"])
    if tier == "LOCAL_EXACT":
        points = tile[(tile["species"] == species) & (tile["zone"] == zone)]
    elif tier == "LOCAL_GROUP":
        points = tile[(tile["group"] == group) & (tile["zone"] == zone)]
    elif tier == "DONOR":
        points = psp[(psp["species"] == species) & (psp["zone"] == zone) & (psp["tile_id"] != str(row["tile_id"]))]
    else:
        return pd.DataFrame(), "", math.nan
    share = float(len(points) / len(tile)) if len(tile) else math.nan
    return points, zone, share


def prior_curve_for(
    row: pd.Series,
    catalog: pd.DataFrame,
    vdyp_curves: dict[tuple[str, int], np.ndarray],
) -> np.ndarray | None:
    prior = rotation.select_vdyp_prior(
        catalog,
        vdyp_curves,
        str(row["tsa"]) if pd.notna(row.get("tsa")) else None,
        str(row["bec_zone"]),
        str(row["species_key"]),
        str(row["species_group"]),
        str(row["species_match_kind"]),
    )
    values = np.asarray(prior["vdyp_volume"], dtype=float)[:200]
    if len(values) != 200 or not np.all(np.isfinite(values)):
        return None
    return values


def fit_once(
    bins: pd.DataFrame,
    prior: np.ndarray | None,
    prior_weight: float,
    center_age: float,
) -> tuple[np.ndarray | None, dict[str, float]]:
    x = bins["age"].to_numpy(float)
    y = bins["median"].to_numpy(float)
    n = np.maximum(bins["n"].to_numpy(float), 1.0)
    age_weight = np.maximum(0.25, np.exp(-0.5 * ((x - center_age) / 25.0) ** 2))
    evidence_sigma = np.sqrt(n * age_weight)

    def residuals(params: np.ndarray) -> np.ndarray:
        predicted = five_param(x, params)
        residual = (predicted - y) * evidence_sigma
        # A natural stand has essentially zero volume at age 1.  Without this
        # soft origin anchor the flexible form can put several m3/ha at age 1.
        origin = five_param(np.array([1.0]), params) * 50.0
        if prior is None or prior_weight <= 0 or len(x) == 0:
            return np.concatenate([residual, origin])
        prior_pred = np.interp(PRIOR_AGES, AGES, prior)
        prior_residual = (five_param(PRIOR_AGES, params) - prior_pred) * math.sqrt(prior_weight)
        return np.concatenate([residual, origin, prior_residual])

    starts = [
        (max(float(y.max()) * 1.2, 10.0), 0.030, 1.20, 1e-4),
        (max(float(y.max()), 10.0), 0.020, 1.80, 1e-6),
        (max(float(y.max()) * 1.5, 10.0), 0.050, 0.80, 5e-4),
    ]
    best: tuple[float, np.ndarray] | None = None
    for start in starts:
        p0 = np.clip(np.asarray(start, dtype=float), BOUNDS[0], BOUNDS[1])
        try:
            result = least_squares(
                residuals,
                p0,
                bounds=BOUNDS,
                max_nfev=30_000,
                x_scale="jac",
            )
        except (ValueError, RuntimeError):
            continue
        sse = float(np.sum(residuals(result.x) ** 2))
        if best is None or sse < best[0]:
            best = (sse, result.x)
    if best is None:
        return None, {}
    params = best[1]
    predicted = five_param(x, params)
    mask = (predicted > 0) & (y > 0)
    logs = np.log(predicted[mask] / y[mask]) if mask.any() else np.array([])
    metrics = {
        "sse": best[0],
        "bin_median_abs_log": float(np.median(np.abs(logs))) if len(logs) else math.nan,
        "bin_median_log": float(np.median(logs)) if len(logs) else math.nan,
    }
    return params, metrics


def curve_metrics(curve: np.ndarray) -> dict[str, float]:
    curve = np.clip(np.asarray(curve, dtype=float), 0.0, None)
    v100 = float(curve[99])
    peak = float(curve.max())
    peak_age = float(int(curve.argmax()) + 1)
    cmai = curve / AGES
    index = int(np.argmax(cmai))
    second = np.abs(curve[2:] - 2.0 * curve[1:-1] + curve[:-2])
    sign = np.sign(curve[2:] - 2.0 * curve[1:-1] + curve[:-2])
    inflections = int(np.sum(sign[1:] * sign[:-1] < 0))
    near_peak = curve >= 0.98 * peak if peak > 0 else np.zeros_like(curve, dtype=bool)
    plateau = best = 0
    for value in near_peak:
        plateau = plateau + 1 if value else 0
        best = max(best, plateau)
    return {
        "v100": v100,
        "v200": float(curve[-1]),
        "peak": peak,
        "peak_age": peak_age,
        "cmai": float(cmai[index]),
        "cmai_age": float(index + 1),
        "max_adjacent_jump_ratio": float(np.max(np.abs(np.diff(curve))) / v100) if v100 > 0 else math.inf,
        "max_curvature_ratio": float(second.max() / v100) if v100 > 0 else math.inf,
        "inflections": inflections,
        "top_plateau_years": best,
    }


def fit_curve(
    uid: int,
    row: pd.Series,
    psp: pd.DataFrame,
    prior: np.ndarray | None,
    forced_tier: str | None = None,
) -> dict[str, Any]:
    exact_points, zone, bec_share = evidence_points(psp, row, "LOCAL_EXACT")
    group_points, _, group_share = evidence_points(psp, row, "LOCAL_GROUP")
    donor_points, _, donor_share = evidence_points(psp, row, "DONOR")
    exact_bins = bins_frame(exact_points)
    group_bins = bins_frame(group_points)
    donor_bins = bins_frame(donor_points)

    if forced_tier:
        tier = forced_tier
    elif len(exact_bins) >= 2 and len(exact_points) >= 10:
        tier = "LOCAL_EXACT"
    elif len(group_bins) >= 2 and len(group_points) >= 10:
        tier = "LOCAL_GROUP"
    elif len(donor_bins) >= 2 and len(donor_points) >= 10:
        tier = "DONOR"
    elif prior is not None:
        tier = "VDYP_PRIOR"
    else:
        tier = "RAW_PRIOR"

    bins_by_tier = {
        "LOCAL_EXACT": exact_bins,
        "LOCAL_GROUP": group_bins,
        "DONOR": donor_bins,
    }
    bins = bins_by_tier.get(tier, pd.DataFrame())
    points = {
        "LOCAL_EXACT": exact_points,
        "LOCAL_GROUP": group_points,
        "DONOR": donor_points,
    }.get(tier, pd.DataFrame())

    attempts: list[dict[str, Any]] = []
    best: tuple[tuple[int, float], np.ndarray, dict[str, float], float, str, dict[str, Any]] | None = None
    if len(bins) >= 2:
        local_v100 = float(np.interp(100.0, bins["age"], bins["median"]))
        total_n = float(bins["n"].sum())
        base_weight = max(1.0, total_n * 0.04)
        bec_share_value = float(row["local_bec_share"]) if pd.notna(row.get("local_bec_share")) else 1.0
        schedule = (
            [0.5, 1.0, 2.0, 4.0, 10.0]
            if bec_share_value < 0.75
            else [0.02, 0.05, 0.1, 0.5, 1.0, 3.0, 10.0]
        )
        center = float(row["vdyp_cmai_age"]) if pd.notna(row.get("vdyp_cmai_age")) else 60.0
        for multiplier in schedule:
            weight = base_weight * multiplier
            params, fit_stats = fit_once(bins, prior, weight, center)
            if params is None:
                attempts.append({"prior_weight": weight, "status": "fit_failed"})
                continue
            curve = np.clip(five_param(AGES, params), 0.0, None)
            metrics = curve_metrics(curve)
            level_log = abs(math.log(metrics["v100"] / local_v100)) if local_v100 > 0 else math.inf
            shape_penalty = (
                max(0.0, metrics["max_curvature_ratio"] - 0.15) * 20.0
                + max(0.0, metrics["max_adjacent_jump_ratio"] - 0.35) * 10.0
                + max(0, metrics["inflections"] - 2) * 2.0
            )
            score = fit_stats.get("bin_median_abs_log", math.inf) + 0.25 * level_log + shape_penalty
            plateau_ok = metrics["top_plateau_years"] < 40 and metrics["inflections"] <= 2
            attempts.append(
                {
                    "prior_weight": round(weight, 3),
                    "status": "ok",
                    **fit_stats,
                    **metrics,
                    "level_log_vs_local": level_log,
                    "score": score,
                }
            )
            rank = (0 if plateau_ok and fit_stats.get("bin_median_abs_log", math.inf) < 0.20 else 1, score)
            if best is None or rank < best[0]:
                best = (rank, params, metrics, weight, "ok", attempts[-1])
    else:
        # No local bins: fit the prior (or raw) shape directly.
        if prior is not None:
            target = prior
            source = "VDYP_PRIOR"
        else:
            target = np.asarray(row.get("raw_curve"), dtype=float) if "raw_curve" in row else None
            source = "RAW_PRIOR"
        if target is None or len(target) != 200 or not np.all(np.isfinite(target)):
            return {
                "uid": uid,
                "tier": "GAP_PRIOR",
                "status": "no_evidence",
                "attempts": [],
                "curve": None,
            }
        pseudo = pd.DataFrame(
            {
                "age": PRIOR_AGES,
                "median": np.interp(PRIOR_AGES, AGES, target),
                "n": 10,
                "q25": np.interp(PRIOR_AGES, AGES, target),
                "q75": np.interp(PRIOR_AGES, AGES, target),
            }
        )
        params, fit_stats = fit_once(pseudo, None, 0.0, 100.0)
        if params is None:
            return {
                "uid": uid,
                "tier": tier,
                "status": "fit_failed",
                "attempts": [],
                "curve": None,
            }
        curve = np.clip(five_param(AGES, params), 0.0, None)
        metrics = curve_metrics(curve)
        attempts.append({"prior_weight": 0.0, "status": "ok", **fit_stats, **metrics, "score": fit_stats.get("bin_median_abs_log")})
        best = ((0, fit_stats.get("bin_median_abs_log", 0.0)), params, metrics, 0.0, "ok", attempts[-1])
        tier = source

    if best is None:
        fallback = prior if prior is not None else (
            np.asarray(row.get("raw_curve"), dtype=float) if row.get("raw_curve") is not None else None
        )
        fallback_tier = "VDYP_PRIOR" if prior is not None else "GAP_PRIOR"
        if fallback is None or len(fallback) != 200 or not np.all(np.isfinite(fallback)):
            return {
                "uid": uid,
                "tier": "GAP_PRIOR",
                "status": "no_curve_available",
                "attempts": attempts,
                "curve": None,
            }
        curve = np.clip(fallback, 0.0, None)
        metrics = curve_metrics(curve)
        return {
            "uid": uid,
            "tier": fallback_tier,
            "status": "prior_fallback",
            "params": None,
            "curve": [round(float(value), 4) for value in curve],
            "metrics": metrics,
            "local_v100": float(np.interp(100.0, bins["age"], bins["median"])) if len(bins) >= 2 else math.nan,
            "prior_v100": float(prior[99]) if prior is not None else math.nan,
            "bec_share": float(row["local_bec_share"]) if pd.notna(row.get("local_bec_share")) else bec_share,
            "local_n": int(len(points)),
            "local_bins": int(len(bins)),
            "attempts": attempts,
            "selected_prior_weight": None,
            "selected_fit": {},
            "verdict": "prior-only",
            "bins": bins.to_dict("records") if len(bins) else [],
            "points": int(len(points)),
            "group_share": group_share,
            "donor_share": donor_share,
            "exact_bins": int(len(exact_bins)),
            "group_bins": int(len(group_bins)),
            "donor_bins": int(len(donor_bins)),
        }
    _, params, metrics, weight, status, selected_fit = best
    curve = np.clip(five_param(AGES, params), 0.0, None)
    local_v100 = (
        float(np.interp(100.0, bins["age"], bins["median"])) if len(bins) >= 2 else math.nan
    )
    prior_v100 = float(prior[99]) if prior is not None else math.nan
    verdict = "supported"
    if tier in {"VDYP_PRIOR", "RAW_PRIOR", "GAP_PRIOR"}:
        verdict = "prior-only"
    if len(bins) >= 2:
        level_log = abs(math.log(metrics["v100"] / local_v100)) if local_v100 > 0 else math.inf
        if level_log > 0.20 or metrics["max_curvature_ratio"] > 0.20 or metrics["inflections"] > 3:
            verdict = "needs refit"
    return {
        "uid": uid,
        "tier": tier,
        "status": status,
        "params": [float(value) for value in params],
        "curve": [round(float(value), 4) for value in curve],
        "metrics": metrics,
        "local_v100": local_v100,
        "prior_v100": prior_v100,
        "bec_share": float(row["local_bec_share"]) if pd.notna(row.get("local_bec_share")) else bec_share,
        "local_n": int(len(points)),
        "local_bins": int(len(bins)),
        "attempts": attempts,
        "selected_prior_weight": weight,
        "selected_fit": selected_fit,
        "verdict": verdict,
        "bins": bins.to_dict("records"),
        "points": int(len(points)),
        "group_share": group_share,
        "donor_share": donor_share,
        "exact_bins": int(len(exact_bins)),
        "group_bins": int(len(group_bins)),
        "donor_bins": int(len(donor_bins)),
    }


def plot_batch(results: list[dict[str, Any]], psp: pd.DataFrame, rows: pd.DataFrame, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 9), constrained_layout=True)
    for axis, result in zip(axes.ravel(), results, strict=False):
        uid = result["uid"]
        row = rows.set_index("curve_uid").loc[uid]
        tier = result["tier"]
        points, _, _ = evidence_points(psp, row, tier)
        if len(points):
            axis.scatter(points["age"], points["volume_wsV"], s=12, alpha=0.25, color="#7a8b99", label="local PSP")
        bins = pd.DataFrame(result["bins"])
        if len(bins):
            yerr = np.vstack([bins["median"] - bins["q25"], bins["q75"] - bins["median"]])
            axis.errorbar(bins["age"], bins["median"], yerr=yerr, fmt="o", color="#1f5f8b", ms=4, lw=1, label="10-yr median/IQR")
        if result.get("curve"):
            axis.plot(AGES, result["curve"], color="#c0392b", lw=2, label=tier)
        axis.set_title(f"{uid} · {row['species']} / {row['bec_zone']} / {row['tile_id']} · {tier}", fontsize=10)
        axis.set_xlim(0, 200)
        axis.set_ylim(bottom=0)
        axis.grid(alpha=0.2)
        axis.legend(fontsize=7, loc="upper left")
    fig.suptitle("BC all-curves generator · first batch", fontsize=14)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    plt.close(fig)


def run(uids: list[int], out_dir: Path, label: str) -> dict[str, Any]:
    psp = pd.DataFrame(json.loads(PSP.read_text(encoding="utf-8"))["points"])
    psp["age"] = pd.to_numeric(psp["age"], errors="coerce")
    psp["volume_wsV"] = pd.to_numeric(psp["volume_wsV"], errors="coerce")
    psp["zone"] = psp["bec"].map(casebook.bec_zone)
    raw = json.loads(RAW.read_text(encoding="utf-8"))["curves"]
    rows = pd.read_csv(CASEBOOK)
    catalog, vdyp_curves = rotation.load_vdyp_catalog()

    results = []
    for uid in uids:
        row = rows.set_index("curve_uid").loc[uid]
        raw_curve = np.array([point[1] for point in raw[str(uid)]["raw"]], dtype=float)
        row = row.copy()
        row["raw_curve"] = raw_curve.tolist()
        prior = prior_curve_for(row, catalog, vdyp_curves)
        result = fit_curve(uid, row, psp, prior, forced_tier=None)
        result["species"] = str(row["species"])
        result["bec"] = str(row["bec_zone"])
        result["tile"] = str(row["tile_id"])
        result["display_kind"] = str(row["display_kind"])
        result["raw_v100"] = float(raw_curve[99])
        results.append(result)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{label}_curves.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    wide = pd.DataFrame({"age": AGES.astype(int)})
    for result in results:
        if result.get("curve") is not None:
            wide[f"uid_{result['uid']}"] = result["curve"]
    wide.to_csv(out_dir / f"{label}_curves_200.csv", index=False)
    table = []
    for result in results:
        metrics = result.get("metrics") or {}
        selected = result.get("selected_fit") or {}
        table.append(
            {
                "uid": result["uid"],
                "species": result["species"],
                "bec": result["bec"],
                "tile": result["tile"],
                "tier": result["tier"],
                "n": result["local_n"],
                "bins": result["local_bins"],
                "bec_share": round(result["bec_share"], 3) if math.isfinite(result["bec_share"]) else "",
                "v100_local": round(result["local_v100"], 1) if math.isfinite(result["local_v100"]) else "",
                "v100_prior": round(result["prior_v100"], 1) if math.isfinite(result["prior_v100"]) else "",
                "v100_fit": round(metrics.get("v100", math.nan), 1),
                "peak": round(metrics.get("peak", math.nan), 1),
                "peak_age": metrics.get("peak_age", ""),
                "cmai": round(metrics.get("cmai", math.nan), 2),
                "cmai_age": metrics.get("cmai_age", ""),
                "residual_median_abs_log": round(selected.get("bin_median_abs_log", math.nan), 3),
                "max_curvature_ratio": round(metrics.get("max_curvature_ratio", math.nan), 3),
                "inflections": metrics.get("inflections", ""),
                "top_plateau_years": metrics.get("top_plateau_years", ""),
                "attempts": len(result["attempts"]),
                "prior_weight": result.get("selected_prior_weight", ""),
                "verdict": result["verdict"],
            }
        )
    table_frame = pd.DataFrame(table)
    table_frame.to_csv(out_dir / f"{label}_metrics.csv", index=False)
    plot_batch(results, psp, rows, out_dir / f"{label}_contact_sheet.png")
    return {
        "label": label,
        "uids": uids,
        "output": str(out_dir),
        "tiers": dict(Counter(result["tier"] for result in results)),
        "verdicts": dict(Counter(result["verdict"] for result in results)),
        "table": table_frame.to_dict("records"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch1", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--uids", type=int, nargs="*")
    args = parser.parse_args()
    if args.batch1:
        summary = run(BATCH1, OUT_ROOT / "batch1", "batch1")
    elif args.uids:
        summary = run(args.uids, OUT_ROOT / "custom", "custom")
    elif args.all:
        rows = pd.read_csv(CASEBOOK)
        summary = run(sorted(rows["curve_uid"].astype(int)), OUT_ROOT / "all", "all")
    else:
        parser.error("choose --batch1, --all, or --uids")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
