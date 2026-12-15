#!/usr/bin/env python3
"""Test whether the productivity-weighted allocation depends on the curve level.

The curves are RSYC national tile curves, not BC's VDYP curves, so the absolute
level of the volume is suspect.  The allocation needs only the RELATIVE
productivity between tiles within a TSA to be right.  A constant multiplier
applied to every curve is the weakest possible perturbation of the level and
leaves the relative productivity untouched, so the allocation must not move.

This script rebuilds the allocation at a scaled curve level and reports the
largest difference in any tile's target.

Read-only.  Writes only the JSON report it is asked for.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

PW_DIR = Path("/tmp/opencode/pw")
PYTHON = "python3"


class ScaleError(RuntimeError):
    """Raised when the scaled allocation cannot be built or compared."""


def build(scale: float, out: Path) -> dict[str, Any]:
    command = [PYTHON, str(PW_DIR / "allocate_pw.py"), str(out), repr(scale)]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise ScaleError(f"allocate_pw.py at scale {scale}: {completed.stderr.strip()}")
    return json.loads(out.read_text())


def main() -> int:
    if len(sys.argv) != 2:
        raise ScaleError("usage: scale_test.py <out.json>")
    base = json.loads((PW_DIR / "allocation_pw.json").read_text())
    base_targets = {row["slug"]: float(row["tile_target_m3_per_year"]) for row in base["tiles"]}

    results: list[dict[str, Any]] = []
    for scale in (2.0, 0.5):
        scaled_path = PW_DIR / f"allocation_pw_scale_{scale}.json"
        scaled = build(scale, scaled_path)
        scaled_targets = {
            row["slug"]: float(row["tile_target_m3_per_year"]) for row in scaled["tiles"]
        }
        differences = {
            slug: abs(scaled_targets[slug] - base_targets[slug]) for slug in base_targets
        }
        worst = max(differences, key=differences.get)
        results.append(
            {
                "curve_scale": scale,
                "artifact": str(scaled_path),
                "total_supply_m3_per_year": float(
                    scaled["totals"]["total_supply_m3_per_year"]
                ),
                "allocated_total_m3_per_year": float(
                    scaled["totals"]["allocated_total_m3_per_year"]
                ),
                "max_abs_target_difference_m3_per_year": differences[worst],
                "worst_tile": worst,
                "tiles_compared": len(differences),
                "allocation_unchanged": differences[worst] <= 1e-6,
            }
        )

    report = {
        "artifact": "bc_province_curve_scale_test_v1",
        "what": (
            "every curve's volume multiplied by a constant; the CMAI age, the "
            "rotation and the relative productivity between tiles are untouched"
        ),
        "base_total_supply_m3_per_year": float(
            base["totals"]["total_supply_m3_per_year"]
        ),
        "runs": results,
    }
    out = Path(sys.argv[1])
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ScaleError as error:
        print(f"SCALE TEST FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
