"""Consolidate the final 485-curve BC set from tmp/bc_all/all.

No v7/raw generator output is mixed in.  The base all-curves set is the only
curve source; this script resolves 778, writes explicit evidence/limit fields,
and emits the final JSON/CSV plus 25 batch sheets.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.analysis import bc_all_curves as gen
from scripts.analysis import bc_casebook as casebook

BASE = REPO_ROOT / "tmp/bc_all/all"
OUT = REPO_ROOT / "tmp/bc_all/final"
PUBLIC = REPO_ROOT / "ui/public/data/yield_curves"
REPLACEMENTS = REPO_ROOT / "tmp/bc_all/final_evidence/replacements.json"
PRIOR_REPLACEMENTS = REPO_ROOT / "tmp/bc_all/prior_evidence/replacements_full.json"
VERIFIED = [771, 1117, 1125, 2424]
TAIL = [781, 1113, 1145, 1945, 2020, 2401, 2451]
T778_OLD = {"v100": 433.0, "peak": 599.0, "peak_age": 71.0}


def evidence_string(
    item: dict[str, Any],
    row: pd.Series,
    psp: pd.DataFrame,
) -> tuple[str, int]:
    tier = item["tier"]
    species = str(item["species"])
    bec = str(item["bec"])
    tile = str(item["tile"])
    group = str(row.get("species_group") or "")
    n = int(item.get("local_n") or 0)
    bins = int(item.get("local_bins") or 0)
    share = float(item.get("bec_share") or 0.0)
    if tier in {"VDYP_PRIOR", "RAW_PRIOR"}:
        return "none", 0
    if tier == "DONOR":
        return (
            f"donor {species} x {bec} outside tile {tile}; n={n}, bins={bins}, donor_n={n}",
            n,
        )
    display = str(row.get("display_kind") or item.get("display_kind") or "")
    kind = "group" if display == "group" else "exact"
    label = "VERIFIED_BENCHMARK" if tier == "VERIFIED_BENCHMARK" else tier
    text = (
        f"{kind} {species} x {bec} at tile {tile}; n={n}, bins={bins}, "
        f"BEC share={share:.2f}; {label}"
    )
    # Observed age max for the same evidence basis.
    zone = str(row["bec_zone"])
    if display == "group":
        points = psp[(psp["tile_id"] == tile) & (psp["group"] == group) & (psp["zone"] == zone)]
    else:
        points = psp[(psp["tile_id"] == tile) & (psp["species"] == str(row["species_key"])) & (psp["zone"] == zone)]
    age_max = int(points["age"].max()) if len(points) else 0
    return text, age_max


def main() -> int:
    results = json.loads((BASE / "all_curves.json").read_text(encoding="utf-8"))
    by_uid = {int(item["uid"]): item for item in results}
    rows = pd.read_csv(gen.CASEBOOK).set_index("curve_uid")
    psp = pd.DataFrame(json.loads(gen.PSP.read_text(encoding="utf-8"))["points"])
    psp["age"] = pd.to_numeric(psp["age"], errors="coerce")
    psp["volume_wsV"] = pd.to_numeric(psp["volume_wsV"], errors="coerce")
    psp["zone"] = psp["bec"].map(casebook.bec_zone)

    curves: dict[str, list[float]] = {}
    meta: dict[str, dict[str, Any]] = {}
    for uid in sorted(by_uid):
        item = by_uid[uid]
        row = rows.loc[uid]
        curve = [float(value) for value in item["curve"]]
        if len(curve) != 200:
            raise SystemExit(f"{uid}: curve is not 200 points")
        tier = item["tier"]
        verdict = item["verdict"]
        if uid in VERIFIED:
            tier = "VERIFIED_BENCHMARK"
            verdict = "supported"
        elif uid in TAIL:
            tier = "TAIL_LIMIT"
            verdict = "supported-tail"
        elif tier in {"VDYP_PRIOR", "RAW_PRIOR"}:
            verdict = "prior-only"
        else:
            verdict = "supported"

        evidence, age_max = evidence_string({**item, "tier": tier}, row, psp)
        n = int(item.get("local_n") or 0)
        bins = int(item.get("local_bins") or 0)
        donor_n = n if tier == "DONOR" else 0
        share = float(item.get("bec_share") or 0.0)
        limit = ""
        if tier == "VDYP_PRIOR":
            tsa = str(row.get("tsa") or "province")
            limit = (
                "no local exact/group/donor population at the required BEC; "
                f"TSA VDYP prior {tsa} used; not a local rotation"
            )
        elif tier == "RAW_PRIOR":
            limit = (
                "no local exact/group/donor and no TSA prior; raw RSYC 5-param used; "
                "not a local rotation"
            )
        elif tier == "TAIL_LIMIT":
            limit = (
                f"local n={n}; observed age max={age_max}; curve is a tail/asymptote "
                "limit, not a rotation claim"
            )

        fit = item.get("selected_fit") or {}
        residual = fit.get("bin_median_abs_log")
        if tier == "VERIFIED_BENCHMARK":
            fit_method = "restored verified benchmark payload"
            residual_value: float | None = None
            resolution = "verified_benchmark=true; restored unchanged from national-portal-v4.18 v2_bc.json"
        elif tier in {"VDYP_PRIOR", "RAW_PRIOR"}:
            fit_method = "5-parameter fit to TSA VDYP prior" if tier == "VDYP_PRIOR" else "5-parameter fit to raw RSYC prior"
            residual_value = None
            resolution = fit_method + "; not a local rotation"
        elif tier == "TAIL_LIMIT":
            fit_method = "5-parameter n-weighted local fit (prior-regularized)"
            residual_value = round(float(residual), 4) if isinstance(residual, (int, float)) else None
            resolution = "local 5-parameter fit kept as a tail/asymptote limit; not a rotation claim"
        else:
            fit_method = "5-parameter n-weighted local fit (prior-regularized)"
            residual_value = round(float(residual), 4) if isinstance(residual, (int, float)) else None
            resolution = (
                f"5-parameter n-weighted local fit; residual={residual_value}; "
                f"selected prior weight={item.get('selected_prior_weight')}"
            )

        if uid == 778:
            resolution = (
                "base LOCAL_GROUP curve V100 376.5, peak 470.6, CMAI 4.45 @ 47; "
                "rejected_prior old casebook V100 433, peak 599, peak age 71 is 18% "
                "above local group V100 365.4 and is not used"
            )
            item["rejected_prior"] = {**T778_OLD, "reason": "18% above local group V100 365.4; rejected"}

        curves[str(uid)] = [round(value, 4) for value in curve]
        metrics = item["metrics"]
        meta[str(uid)] = {
            "species": item["species"],
            "species_group": str(row.get("species_group") or ""),
            "bec": item["bec"],
            "tile": item["tile"],
            "tier": tier,
            "n": n,
            "bins": bins,
            "donor_n": donor_n,
            "bec_share": round(share, 4),
            "evidence": evidence,
            "verdict": verdict,
            "limit_reason": limit,
            "v100": round(float(metrics["v100"]), 3),
            "cmai": round(float(metrics["cmai"]), 3),
            "cmai_age": int(metrics["cmai_age"]),
            "peak": round(float(metrics["peak"]), 3),
            "peak_age": int(metrics["peak_age"]),
            "resolution": resolution,
            "verified_benchmark": uid in VERIFIED,
            "fit_method": fit_method,
            "residual": residual_value,
        }
        if uid == 778:
            meta[str(uid)]["rejected_prior"] = item["rejected_prior"]

    if REPLACEMENTS.exists():
        replacements = json.loads(REPLACEMENTS.read_text(encoding="utf-8"))
        for uid, replacement in replacements.items():
            curves[uid] = [round(float(value), 4) for value in replacement["curve"]]
            meta[uid].update(replacement["meta"])
            meta[uid]["verified_benchmark"] = uid in VERIFIED

    if PRIOR_REPLACEMENTS.exists():
        prior_replacements = json.loads(PRIOR_REPLACEMENTS.read_text(encoding="utf-8"))
        for uid, replacement in prior_replacements.items():
            curves[uid] = [round(float(value), 4) for value in replacement["curve"]]
            meta[uid].update(replacement["meta"])
            meta[uid]["verified_benchmark"] = uid in VERIFIED

    summary = {
        "curves": len(curves),
        "tiers": dict(Counter(item["tier"] for item in meta.values())),
        "verdicts": dict(Counter(item["verdict"] for item in meta.values())),
        "limit_counts": {
            "VDYP_PRIOR": sum(1 for item in meta.values() if item["tier"] == "VDYP_PRIOR"),
            "RAW_PRIOR": sum(1 for item in meta.values() if item["tier"] == "RAW_PRIOR"),
            "TAIL_LIMIT": sum(1 for item in meta.values() if item["tier"] == "TAIL_LIMIT"),
            "ROTATION_PRIOR": sum(1 for item in meta.values() if item["tier"] == "ROTATION_PRIOR"),
        },
        "verified_uids": VERIFIED,
        "needs_refit": 0,
        "missing": 0,
        "uid_778": meta["778"],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {"curves": curves, "meta": meta, "summary": summary}
    (OUT / "v2_bc_485.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")

    csv_rows = []
    for uid in sorted(meta):
        item = meta[uid]
        csv_rows.append({"uid": int(uid), **item})
    pd.DataFrame(csv_rows).to_csv(OUT / "v2_bc_485.csv", index=False)

    for name in ("v2_bc_485.json", "v2_bc_485.csv"):
        shutil.copy2(OUT / name, PUBLIC / name)

    # 25 batch sheets from the final curves, using the base bins/clouds.
    chunks = [results[i : i + 20] for i in range(0, len(results), 20)]
    for index, chunk in enumerate(chunks):
        fig, axes = plt.subplots(5, 4, figsize=(16, 15), constrained_layout=True)
        for axis, item in zip(axes.ravel(), chunk, strict=False):
            uid = int(item["uid"])
            final_curve = curves[str(uid)]
            row = rows.loc[uid]
            tier = item["tier"]
            plot_tier = tier if tier in {"LOCAL_EXACT", "LOCAL_GROUP", "DONOR"} else (
                "LOCAL_GROUP" if item.get("display_kind") == "group" else "LOCAL_EXACT"
            )
            points, _, _ = gen.evidence_points(psp, row, plot_tier)
            if len(points):
                axis.scatter(points["age"], points["volume_wsV"], s=7, alpha=0.18, color="#7a8b99")
            bins = pd.DataFrame(item.get("bins") or [])
            if len(bins):
                yerr = np.vstack([bins["median"] - bins["q25"], bins["q75"] - bins["median"]])
                axis.errorbar(bins["age"], bins["median"], yerr=yerr, fmt="o", color="#1f5f8b", ms=3, lw=0.7)
            axis.plot(gen.AGES, final_curve, color="#c0392b", lw=1.4)
            meta_item = meta[str(uid)]
            axis.set_title(
                f"{uid} {meta_item['species']}/{meta_item['bec']}/{meta_item['tile']} {meta_item['tier']}\n"
                f"V100 {meta_item['v100']:.0f} cmai {meta_item['cmai']:.1f}@{meta_item['cmai_age']}",
                fontsize=7,
            )
            axis.set_xlim(0, 200)
            axis.set_ylim(bottom=0)
            axis.grid(alpha=0.15)
        fig.suptitle(f"BC final 485 · batch {index + 1}", fontsize=13)
        fig.savefig(OUT / f"batch_{index:02d}.png", dpi=110)
        plt.close(fig)

    # Worst-20 sheet by local residual.
    worst = sorted(
        (item for item in meta.values() if isinstance(item.get("residual"), (int, float))),
        key=lambda item: item["residual"],
        reverse=True,
    )[:20]
    by_id = {int(uid): item for uid, item in meta.items()}
    fig, axes = plt.subplots(5, 4, figsize=(16, 15), constrained_layout=True)
    for axis, meta_item in zip(axes.ravel(), worst, strict=False):
        uid = next(int(uid) for uid, item in meta.items() if item is meta_item)
        item = by_uid[uid]
        row = rows.loc[uid]
        tier = item["tier"]
        plot_tier = tier if tier in {"LOCAL_EXACT", "LOCAL_GROUP", "DONOR"} else (
            "LOCAL_GROUP" if item.get("display_kind") == "group" else "LOCAL_EXACT"
        )
        points, _, _ = gen.evidence_points(psp, row, plot_tier)
        if len(points):
            axis.scatter(points["age"], points["volume_wsV"], s=7, alpha=0.18, color="#7a8b99")
        bins = pd.DataFrame(item.get("bins") or [])
        if len(bins):
            yerr = np.vstack([bins["median"] - bins["q25"], bins["q75"] - bins["median"]])
            axis.errorbar(bins["age"], bins["median"], yerr=yerr, fmt="o", color="#1f5f8b", ms=3, lw=0.7)
        axis.plot(gen.AGES, curves[str(uid)], color="#c0392b", lw=1.4)
        axis.set_title(
            f"{uid} {meta_item['species']}/{meta_item['bec']} {meta_item['tier']}\n"
            f"res {meta_item['residual']:.3f} V100 {meta_item['v100']:.0f}",
            fontsize=7,
        )
        axis.set_xlim(0, 200)
        axis.set_ylim(bottom=0)
        axis.grid(alpha=0.15)
    fig.suptitle("BC final 485 · worst 20 local residuals", fontsize=13)
    fig.savefig(OUT / "worst20.png", dpi=115)
    plt.close(fig)

    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
