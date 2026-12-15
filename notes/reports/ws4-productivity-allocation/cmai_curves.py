#!/usr/bin/env python3
"""Report the CMAI age of every curve the 38 built BC tiles actually compiled.

Reads only the compiled datasets the lane runs produced.  A curve is identified
by its key, which the compiled track name carries, so the report can never drift
from the curve the model used.

    MAI(age) = V(age) / age          (mean annual increment)
    CMAI age = argmax over age of MAI(age)

The rotation the productivity-weighted allocation uses is the CMAI age floored at
the recipe's declared minimum harvest age.  A curve whose CMAI age is below that
floor is reported as floor-bound: its rotation is set by the minimum age, not by
culmination, so its yield is not the maximum sustained yield.

Read-only.  Writes only the JSON report it is asked for.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

TILES_DIR = Path("/tmp/opencode/bc_province/tiles")
BASIS_KEY = "envelope_bc_allocated"
HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"

#: The recipe's declared minimum harvest age (TREATMENT_BEGIN in the estate
#: builder), which the compiled treatments table carries as ``begin``.
MINIMUM_HARVEST_AGE = 40

CURVE_IN_TRACK = re.compile(r"CURVE\(([^)]*)\)")


class CurveError(RuntimeError):
    """Raised when a compiled curve cannot be read or trusted."""


def latest_lane_dir(scratch: Path) -> Path:
    """Return the most recent run directory of the tile's lane."""
    root = scratch / "lanes" / BASIS_KEY
    runs = sorted(path for path in root.iterdir() if path.is_dir())
    if not runs:
        raise CurveError(f"{root}: no run directory")
    return runs[-1]


def curve_key_by_curve_id(compiled: Path) -> dict[int, str]:
    """Return the curve key of every volume curve the compiled dataset uses."""
    tracks = pd.read_parquet(compiled / "tracks.parquet")
    products = pd.read_parquet(compiled / "products.parquet")
    harvest = products[
        (products["treatment"].astype(str) == "CC")
        & (products["label"].astype(str) == HARVEST_ACCOUNT)
    ]
    names = {int(row.track_id): str(row.name) for row in tracks.itertuples(index=False)}
    keys: dict[int, str] = {}
    for row in harvest.itertuples(index=False):
        match = CURVE_IN_TRACK.search(names[int(row.track_id)])
        if match is None:
            raise CurveError(f"{compiled}: track {row.track_id} names no curve")
        key = match.group(1)
        if int(row.curve_id) in keys and keys[int(row.curve_id)] != key:
            raise CurveError(f"{compiled}: curve {row.curve_id} has two keys")
        keys[int(row.curve_id)] = key
    return keys


def cmai(xs: np.ndarray, ys: np.ndarray) -> dict[str, Any]:
    """Return the culmination statistics of one volume-age curve."""
    if xs.size == 0:
        raise CurveError("an empty curve")
    ages = np.arange(int(xs.min()), int(xs.max()) + 1, dtype=np.float64)
    volume = np.interp(ages, xs, ys)
    positive = ages >= 1.0
    if not positive.any():
        raise CurveError("a curve with no positive age")
    mai = np.zeros_like(volume)
    mai[positive] = volume[positive] / ages[positive]
    best = int(np.argmax(mai[positive]))
    cmai_age = int(ages[positive][best])
    return {
        "age_min": float(xs.min()),
        "age_max": float(xs.max()),
        "volume_min": float(ys.min()),
        "volume_max": float(ys.max()),
        "volume_at_cmai_age_m3_per_ha": float(np.interp(cmai_age, xs, ys)),
        "mai_at_cmai_age_m3_per_ha_per_year": float(mai[positive][best]),
        "cmai_age": cmai_age,
        "rotation_age": max(cmai_age, MINIMUM_HARVEST_AGE),
        "volume_at_rotation_m3_per_ha": float(
            np.interp(max(cmai_age, MINIMUM_HARVEST_AGE), xs, ys)
        ),
        "floor_bound": bool(cmai_age < MINIMUM_HARVEST_AGE),
        "minimum_harvest_age": MINIMUM_HARVEST_AGE,
    }


def tile_curves(slug: str) -> list[dict[str, Any]]:
    """Return one record per volume curve the tile's compiled dataset uses."""
    lane_dir = latest_lane_dir(TILES_DIR / slug)
    compiled = lane_dir / "compiled"
    keys = curve_key_by_curve_id(compiled)
    curves = pd.read_parquet(compiled / "curves.parquet")
    rows: list[dict[str, Any]] = []
    for curve_id in sorted(keys):
        frame = curves[curves["curve_id"] == curve_id].sort_values("x")
        if frame.empty:
            raise CurveError(f"{compiled}: curve {curve_id} has no points")
        record = {
            "slug": slug,
            "lane_dir": str(lane_dir),
            "curve_id": curve_id,
            "curve_key": keys[curve_id],
        }
        record.update(cmai(frame["x"].to_numpy(np.float64), frame["y"].to_numpy(np.float64)))
        rows.append(record)
    return rows


def main() -> int:
    if len(sys.argv) != 2:
        raise CurveError("usage: cmai_curves.py <out.json>")
    slugs = sorted(path.name for path in TILES_DIR.iterdir() if path.is_dir())
    rows: list[dict[str, Any]] = []
    for slug in slugs:
        rows.extend(tile_curves(slug))
    out = Path(sys.argv[1])
    out.write_text(json.dumps({"curves": rows}, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} curve records over {len(slugs)} tiles -> {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CurveError as error:
        print(f"CURVE FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
