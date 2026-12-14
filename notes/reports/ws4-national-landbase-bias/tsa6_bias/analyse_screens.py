#!/usr/bin/env python3
"""Compare the national proxy against the published THLB under each candidate screen.

Reads the per-TSA measurement.json written by measure_bl.py and reports, for the
baseline proxy and for every candidate national screen, the proxy/THLB ratio
distribution and whether the monotone relationship with THLB share weakens.

The proxy is NOT a THLB.  Every screen here is a screening proxy.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

BL_DIR = Path("/tmp/opencode/tsa6_bl")
SCREENS = (
    "baseline",
    "bl30",
    "bl50",
    "age40",
    "age60",
    "bl50_age40",
    "species50",
    "species50_age40",
)


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Rank correlation, ties averaged.  Returns nan for a constant input."""
    if len(set(a.tolist())) < 2 or len(set(b.tolist())) < 2:
        return float("nan")

    def rank(values: np.ndarray) -> np.ndarray:
        order = np.argsort(values, kind="mergesort")
        ranks = np.empty(len(values), dtype=float)
        ranks[order] = np.arange(len(values), dtype=float)
        # average ties
        sorted_values = values[order]
        start = 0
        for index in range(1, len(sorted_values) + 1):
            if index == len(sorted_values) or sorted_values[index] != sorted_values[start]:
                if index - start > 1:
                    ranks[order[start:index]] = ranks[order[start:index]].mean()
                start = index
        return ranks

    ra, rb = rank(a), rank(b)
    ra -= ra.mean()
    rb -= rb.mean()
    denominator = math.sqrt(float((ra * ra).sum()) * float((rb * rb).sum()))
    if denominator == 0.0:
        return float("nan")
    return float((ra * rb).sum() / denominator)


def describe(values: np.ndarray) -> dict[str, float]:
    mean = float(values.mean())
    sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return {
        "min": float(values.min()),
        "max": float(values.max()),
        "max_over_min": float(values.max() / values.min()),
        "mean": mean,
        "sd": sd,
        "cv": sd / mean if mean else float("nan"),
    }


def main() -> int:
    rows: dict[str, dict] = {}
    for tsa_dir in sorted(BL_DIR.glob("tsa*")):
        path = tsa_dir / "measurement.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text())
        rows[payload["name"]] = payload

    if not rows:
        raise SystemExit(f"no measurement.json under {BL_DIR}")

    names = sorted(rows, key=lambda n: rows[n]["ratios"]["screen_over_published_thlb"]["baseline"])
    thlb_share = np.array(
        [rows[n]["ratios"]["published_thlb_over_published_glb"] for n in names]
    )

    print("=" * 100)
    print("HEADLINE - proxy / published THLB under each national screen")
    print("=" * 100)
    header = f"{'TSA':>4} {'name':<16}" + "".join(f"{s:>17}" for s in SCREENS)
    print(header)
    for number, name in zip(sorted(rows, key=lambda n: rows[n]["ratios"]["screen_over_published_thlb"]["baseline"]), names):
        ratios = rows[name]["ratios"]["screen_over_published_thlb"]
        line = f"{number:>4} {name:<16}"
        for screen in SCREENS:
            line += f"{ratios.get(screen, float('nan')):>17.6f}"
        print(line)
    print()

    print("=" * 100)
    print("SPREAD under each screen (proxy / published THLB)")
    print("=" * 100)
    print(f"{'screen':<18}{'min':>10}{'max':>12}{'max/min':>11}{'mean':>11}{'sd':>11}{'CV':>9}{'spearman vs THLB share':>26}")
    for screen in SCREENS:
        values = np.array(
            [rows[n]["ratios"]["screen_over_published_thlb"][screen] for n in names]
        )
        stats = describe(values)
        rho = spearman(values, thlb_share)
        print(
            f"{screen:<18}{stats['min']:>10.4f}{stats['max']:>12.4f}"
            f"{stats['max_over_min']:>11.4f}{stats['mean']:>11.4f}"
            f"{stats['sd']:>11.4f}{stats['cv']:>9.4f}{rho:>26.6f}"
        )
    print()

    print("=" * 100)
    print("Per-TSA screen reduction of the baseline proxy, percent")
    print("=" * 100)
    print(f"{'TSA':>4} {'name':<16}" + "".join(f"{s:>17}" for s in SCREENS if s != "baseline"))
    for number, name in zip(sorted(rows, key=lambda n: rows[n]["ratios"]["screen_over_published_thlb"]["baseline"]), names):
        reductions = rows[name]["ratios"]["screen_reduction_of_baseline_pct"]
        line = f"{number:>4} {name:<16}"
        for screen in SCREENS:
            if screen == "baseline":
                continue
            line += f"{reductions.get(screen, float('nan')):>17.4f}"
        print(line)
    print()

    print("=" * 100)
    print("Age-unknown share of the managed proxy (age screen cannot act on these), percent")
    print("=" * 100)
    for number, name in zip(sorted(rows, key=lambda n: rows[n]["ratios"]["screen_over_published_thlb"]["baseline"]), names):
        share = rows[name]["ratios"]["age_unknown_share_of_managed_pct"]
        print(f"{number:>4} {name:<16}{share:>10.4f}")
    print()

    out = {
        "tsa_order": names,
        "thlb_share_of_glb": {n: rows[n]["ratios"]["published_thlb_over_published_glb"] for n in names},
        "screens": {},
    }
    for screen in SCREENS:
        values = np.array(
            [rows[n]["ratios"]["screen_over_published_thlb"][screen] for n in names]
        )
        out["screens"][screen] = {
            "per_tsa": {n: float(v) for n, v in zip(names, values)},
            "spread": describe(values),
            "spearman_vs_thlb_share": spearman(values, thlb_share),
        }
    (BL_DIR / "screen_summary.json").write_text(json.dumps(out, indent=2, sort_keys=True))
    print(f"wrote {BL_DIR / 'screen_summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
