"""Iterate the all-485 BC generator: verified benchmarks, prior-only fallbacks,
and refits for the unsupported/worst-residual curves.

Reads `tmp/bc_all/all/`, keeps the base curves except for an explicit retry
set, and rewrites the 485 outputs.  This is still a generator: every UID keeps
a curve; a local curve that cannot support a rotation becomes a clearly
labelled prior curve rather than being discarded.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.analysis import bc_all_curves as gen
from scripts.analysis import bc_casebook as casebook
from scripts.analysis import bc_rotation_weighted as rotation

ALL = REPO_ROOT / "tmp/bc_all/all"
BASE = REPO_ROOT / "tmp/bc_all/all_base"
VERIFIED_SOURCE = REPO_ROOT / "ui_publications/national-portal-v4.18/public/data/yield_curves/v2_bc.json"
VERIFIED = [771, 1117, 1125, 2424]
KEEP_BASE = {778, 783}
WORST20 = [
    1420, 2023, 1258, 1699, 1111, 2399, 2548, 2652, 2396, 1149,
    1775, 1125, 1767, 1143, 2659, 2109, 1367, 1440, 2924, 1790,
]


def schedule(total_n: float, bec_share: float) -> list[float]:
    base = max(1.0, total_n * 0.04)
    multipliers = (
        [0.5, 1.0, 2.0, 4.0, 10.0]
        if bec_share < 0.75
        else [0.0, 0.02, 0.05, 0.1, 0.5, 1.0, 3.0, 10.0]
    )
    return [base * value for value in multipliers]


def fit_tier(
    bins: pd.DataFrame,
    prior: np.ndarray | None,
    bec_share: float,
    center_age: float,
) -> tuple[np.ndarray | None, dict[str, Any], pd.DataFrame]:
    """Return the best attempt for one evidence tier."""
    if len(bins) < 2:
        return None, {}, bins
    total_n = float(bins["n"].sum())
    best: tuple[tuple[int, float], np.ndarray, dict[str, Any], dict[str, Any]] | None = None
    for weight in schedule(total_n, bec_share):
        params, stats = gen.fit_once(bins, prior, weight, center_age)
        if params is None:
            continue
        curve = np.clip(gen.five_param(gen.AGES, params), 0.0, None)
        metrics = gen.curve_metrics(curve)
        local_v100 = float(np.interp(100.0, bins["age"], bins["median"]))
        level = abs(math.log(metrics["v100"] / local_v100)) if local_v100 > 0 else math.inf
        plateau_ok = metrics["top_plateau_years"] < 40
        origin_ok = curve[0] <= 0.02 * max(metrics["v100"], 1.0)
        rank = (0 if plateau_ok and origin_ok and stats["bin_median_abs_log"] < 0.20 else 1,
                stats["bin_median_abs_log"] + 0.25 * level)
        attempt = {
            "prior_weight": weight,
            "status": "ok",
            **stats,
            **metrics,
            "level_log_local": level,
            "rank": rank,
        }
        if best is None or rank < best[0]:
            best = (rank, params, metrics, attempt)
    if best is None:
        return None, {}, bins
    return best[1], best[3], bins


def prior_candidate(
    target: np.ndarray | None,
    tier: str,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    if target is None or len(target) != 200 or not np.all(np.isfinite(target)):
        return None, {}
    pseudo = pd.DataFrame(
        {
            "age": gen.PRIOR_AGES,
            "median": np.interp(gen.PRIOR_AGES, gen.AGES, target),
            "n": 10,
            "q25": np.interp(gen.PRIOR_AGES, gen.AGES, target),
            "q75": np.interp(gen.PRIOR_AGES, gen.AGES, target),
        }
    )
    params, stats = gen.fit_once(pseudo, None, 0.0, 100.0)
    if params is None:
        return None, {}
    curve = np.clip(gen.five_param(gen.AGES, params), 0.0, None)
    metrics = gen.curve_metrics(curve)
    return curve, {
        "tier": tier,
        "params": params,
        "metrics": metrics,
        "fit": {"prior_weight": 0.0, "status": "ok", **stats, **metrics},
    }


def refit(uid: int, row: pd.Series, psp: pd.DataFrame, prior: np.ndarray | None) -> dict[str, Any]:
    exact_points, _, _ = gen.evidence_points(psp, row, "LOCAL_EXACT")
    group_points, _, _ = gen.evidence_points(psp, row, "LOCAL_GROUP")
    donor_points, _, _ = gen.evidence_points(psp, row, "DONOR")
    exact_bins = gen.bins_frame(exact_points)
    group_bins = gen.bins_frame(group_points)
    donor_bins = gen.bins_frame(donor_points)
    bec_share = float(row["local_bec_share"]) if pd.notna(row.get("local_bec_share")) else 1.0
    center = float(row["vdyp_cmai_age"]) if pd.notna(row.get("vdyp_cmai_age")) else 60.0
    local_v100 = float(np.interp(100.0, exact_bins["age"], exact_bins["median"])) if len(exact_bins) >= 2 else (
        float(np.interp(100.0, group_bins["age"], group_bins["median"])) if len(group_bins) >= 2 else math.nan
    )
    prior_v100 = float(prior[99]) if prior is not None else math.nan

    candidates: list[dict[str, Any]] = []
    for tier, bins, n_points in (
        ("LOCAL_EXACT", exact_bins, len(exact_points)),
        ("LOCAL_GROUP", group_bins, len(group_points)),
        ("DONOR", donor_bins, len(donor_points)),
    ):
        if len(bins) < 2 or n_points < 5:
            continue
        params, attempt, _ = fit_tier(bins, prior, bec_share, center)
        if params is None:
            continue
        curve = np.clip(gen.five_param(gen.AGES, params), 0.0, None)
        metrics = gen.curve_metrics(curve)
        candidates.append(
            {
                "tier": tier,
                "curve": curve,
                "params": params,
                "metrics": metrics,
                "fit": attempt,
                "bins": bins,
                "n": n_points,
                "bec_share": bec_share,
            }
        )
    for candidate in list(candidates):
        if not candidate["tier"].startswith("LOCAL"):
            continue
        metrics = candidate["metrics"]
        if not math.isfinite(local_v100) or metrics["v100"] <= 0:
            continue
        scale = local_v100 / metrics["v100"]
        curve = np.clip(candidate["curve"] * scale, 0.0, None)
        scaled_metrics = gen.curve_metrics(curve)
        bins = candidate["bins"]
        predicted = np.interp(bins["age"].to_numpy(float), gen.AGES, curve)
        observed = bins["median"].to_numpy(float)
        mask = (predicted > 0) & (observed > 0)
        resid = float(np.median(np.abs(np.log(predicted[mask] / observed[mask])))) if mask.any() else math.inf
        candidates.append(
            {
                **candidate,
                "curve": curve,
                "metrics": scaled_metrics,
                "level_corrected": True,
                "fit": {
                    **candidate["fit"],
                    "bin_median_abs_log": resid,
                    "level_scaled": True,
                },
            }
        )
    for tier, target in (("VDYP_PRIOR", prior), ("RAW_PRIOR", np.asarray(row.get("raw_curve"), dtype=float))):
        curve, candidate = prior_candidate(target, tier)
        if curve is None:
            continue
        candidates.append(
            {
                **candidate,
                "curve": curve,
                "bins": pd.DataFrame(),
                "n": 0,
                "bec_share": bec_share,
            }
        )

    if not candidates:
        return {}

    def badness(candidate: dict[str, Any]) -> float:
        metrics = candidate["metrics"]
        curve = candidate["curve"]
        fit = candidate.get("fit") or {}
        resid = fit.get("bin_median_abs_log", 0.0 if candidate["tier"] in {"VDYP_PRIOR", "RAW_PRIOR"} else math.inf)
        level_local = (
            abs(math.log(metrics["v100"] / local_v100)) if math.isfinite(local_v100) and metrics["v100"] > 0 else 0.0
        )
        level_prior = (
            abs(math.log(metrics["v100"] / prior_v100)) if math.isfinite(prior_v100) and metrics["v100"] > 0 else 0.0
        )
        penalty = 0.0
        penalty += 0.15 if metrics["top_plateau_years"] >= 40 else 0.0
        penalty += 0.50 if metrics["cmai_age"] <= 1 else 0.0
        penalty += 0.20 if metrics["max_curvature_ratio"] > 0.20 or metrics["inflections"] > 3 else 0.0
        penalty += 0.50 if curve[0] > 0.02 * max(metrics["v100"], 1.0) else 0.0
        return resid + 0.60 * level_local + 0.08 * level_prior + penalty

    for candidate in candidates:
        candidate["badness"] = badness(candidate)
    selected = min(candidates, key=lambda item: item["badness"])
    limit_reason = ""
    if selected["tier"] not in {"VDYP_PRIOR", "RAW_PRIOR"} and (
        (not math.isfinite(selected["fit"].get("bin_median_abs_log", math.nan)))
        or selected["fit"].get("bin_median_abs_log", 0.0) > 0.20
        or (
            math.isfinite(local_v100)
            and abs(math.log(selected["metrics"]["v100"] / local_v100)) > 0.20
        )
    ):
        prior_candidates = [item for item in candidates if item["tier"] in {"VDYP_PRIOR", "RAW_PRIOR"}]
        if prior_candidates:
            fallback = min(prior_candidates, key=lambda item: item["badness"])
            limit_reason = (
                "local 5-param could not represent the sparse/mixed bins at the local level; "
                f"prior curve used (local V100 {local_v100:.1f}, prior V100 {prior_v100:.1f})"
            )
            selected = fallback
    tier = selected["tier"]
    metrics = selected["metrics"]
    curve = selected["curve"]
    fit = selected.get("fit") or {}
    resid = fit.get("bin_median_abs_log", math.nan)
    level_local = (
        abs(math.log(metrics["v100"] / local_v100)) if math.isfinite(local_v100) and metrics["v100"] > 0 else math.nan
    )
    if tier in {"VDYP_PRIOR", "RAW_PRIOR"}:
        verdict = "prior-only"
    elif (
        math.isfinite(resid)
        and resid <= 0.20
        and (not math.isfinite(level_local) or level_local <= 0.20)
        and metrics["top_plateau_years"] < 40
        and metrics["cmai_age"] > 1
    ):
        verdict = "supported"
    elif metrics["top_plateau_years"] >= 40 and (not math.isfinite(resid) or resid <= 0.20):
        verdict = "supported (tail/asymptote limit)"
    else:
        verdict = "needs refit"
    return {
        "uid": uid,
        "tier": tier,
        "status": "refit",
        "params": [float(value) for value in selected["params"]],
        "curve": [round(float(value), 4) for value in curve],
        "metrics": metrics,
        "local_v100": local_v100,
        "prior_v100": prior_v100,
        "bec_share": bec_share,
        "local_n": selected["n"],
        "local_bins": len(selected["bins"]),
        "attempts": [candidate["fit"] for candidate in candidates],
        "selected_prior_weight": (selected.get("fit") or {}).get("prior_weight"),
        "selected_fit": fit,
        "verdict": verdict,
        "limit_reason": limit_reason,
        "bins": selected["bins"].to_dict("records") if len(selected["bins"]) else [],
        "points": selected["n"],
        "candidates": [
            {
                "tier": candidate["tier"],
                "badness": candidate["badness"],
                "resid": (candidate.get("fit") or {}).get("bin_median_abs_log"),
                "v100": candidate["metrics"]["v100"],
                "peak": candidate["metrics"]["peak"],
                "peak_age": candidate["metrics"]["peak_age"],
                "plateau": candidate["metrics"]["top_plateau_years"],
            }
            for candidate in candidates
        ],
    }


def main() -> int:
    if ALL.exists() and not BASE.exists():
        BASE.mkdir(parents=True)
        for name in ("all_curves.json", "all_metrics.csv", "summary.json"):
            shutil.copy2(ALL / name, BASE / name)
    results = json.loads((ALL / "all_curves.json").read_text(encoding="utf-8"))
    by_uid = {int(result["uid"]): result for result in results}
    table = pd.read_csv(ALL / "all_metrics.csv")
    rows = pd.read_csv(gen.CASEBOOK).set_index("curve_uid")
    psp = pd.DataFrame(json.loads(gen.PSP.read_text(encoding="utf-8"))["points"])
    psp["age"] = pd.to_numeric(psp["age"], errors="coerce")
    psp["volume_wsV"] = pd.to_numeric(psp["volume_wsV"], errors="coerce")
    psp["zone"] = psp["bec"].map(casebook.bec_zone)
    catalog, vdyp_curves = rotation.load_vdyp_catalog()

    verified_payload = json.loads(VERIFIED_SOURCE.read_text(encoding="utf-8"))["curves"]
    for uid in VERIFIED:
        curve = np.asarray(verified_payload[str(uid)]["v2_potential"], dtype=float)
        result = by_uid[uid]
        metrics = gen.curve_metrics(curve)
        result.update(
            {
                "tier": "VERIFIED_BENCHMARK",
                "status": "verified_benchmark",
                "params": None,
                "curve": [round(float(value), 4) for value in curve],
                "metrics": metrics,
                "selected_fit": {"bin_median_abs_log": None},
                "verdict": "supported (verified benchmark)",
                "attempts": [],
                "selected_prior_weight": None,
            }
        )

    retry = set(WORST20) | set(table.loc[table["verdict"] == "needs refit", "uid"].astype(int))
    for result in results:
        metrics = result.get("metrics") or {}
        if result["uid"] in KEEP_BASE or result["uid"] in VERIFIED:
            continue
        tier = result["tier"]
        if tier.startswith("LOCAL") and (
            metrics.get("top_plateau_years", 0) >= 40 or metrics.get("cmai_age", 99) <= 1
        ):
            retry.add(int(result["uid"]))
    retry -= set(VERIFIED) | KEEP_BASE

    refits: list[dict[str, Any]] = []
    for uid in sorted(retry):
        row = rows.loc[uid].copy()
        row["raw_curve"] = [point[1] for point in json.loads(gen.RAW.read_text(encoding="utf-8"))["curves"][str(uid)]["raw"]]
        prior = gen.prior_curve_for(row, catalog, vdyp_curves)
        updated = refit(uid, row, psp, prior)
        if not updated:
            continue
        base = by_uid[uid]
        updated.update(
            {
                "species": base["species"],
                "bec": base["bec"],
                "tile": base["tile"],
                "display_kind": base["display_kind"],
                "raw_v100": base["raw_v100"],
            }
        )
        by_uid[uid] = updated
        refits.append(
            {
                "uid": uid,
                "before_tier": base["tier"],
                "before_verdict": base["verdict"],
                "after_tier": updated["tier"],
                "after_verdict": updated["verdict"],
                "resid": updated.get("selected_fit", {}).get("bin_median_abs_log"),
                "v100": updated["metrics"]["v100"],
                "peak": updated["metrics"]["peak"],
                "peak_age": updated["metrics"]["peak_age"],
                "plateau": updated["metrics"]["top_plateau_years"],
            }
        )

    updated_results = [by_uid[int(result["uid"])] for result in results]
    (ALL / "all_curves.json").write_text(json.dumps(updated_results, indent=1), encoding="utf-8")
    wide = pd.DataFrame({"age": gen.AGES.astype(int)})
    for result in updated_results:
        if result.get("curve") is not None:
            wide[f"uid_{result['uid']}"] = result["curve"]
    wide.to_csv(ALL / "all_curves_200.csv", index=False)

    table_rows = []
    for result in updated_results:
        metrics = result.get("metrics") or {}
        fit = result.get("selected_fit") or {}
        table_rows.append(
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
                "residual_median_abs_log": (
                    round(fit["bin_median_abs_log"], 3)
                    if isinstance(fit.get("bin_median_abs_log"), (int, float))
                    else ""
                ),
                "max_curvature_ratio": round(metrics.get("max_curvature_ratio", math.nan), 3),
                "inflections": metrics.get("inflections", ""),
                "top_plateau_years": metrics.get("top_plateau_years", ""),
                "attempts": len(result.get("attempts") or []),
                "prior_weight": result.get("selected_prior_weight", ""),
                "verdict": result["verdict"],
            }
        )
    pd.DataFrame(table_rows).to_csv(ALL / "all_metrics.csv", index=False)
    (ALL / "refits.json").write_text(json.dumps(refits, indent=1), encoding="utf-8")
    summary = {
        "curves": len(updated_results),
        "tiers": dict(Counter(result["tier"] for result in updated_results)),
        "verdicts": dict(Counter(result["verdict"] for result in updated_results)),
        "refits": len(refits),
        "retry_set": len(retry),
    }
    (ALL / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
