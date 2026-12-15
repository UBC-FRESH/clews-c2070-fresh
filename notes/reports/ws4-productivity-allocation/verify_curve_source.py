#!/usr/bin/env python3
"""Prove that a tile's curves can be read without a lane build, exactly.

The productivity-weighted allocation reads each tile's volume curves from the
committed tile dataset's own ``curves.parquet`` and ``manifest.json`` curve
specs -- the same two files the proven recipe builder consumes.  This script
proves that is exact rather than assumed, by comparing, for every already-built
tile, the curve the compiled dataset actually used against the curve the
committed dataset carries for the same curve key.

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
CURVE_IN_TRACK = re.compile(r"CURVE\(([^)]*)\)")


class VerifyError(RuntimeError):
    """Raised when a tile's compiled and committed curves cannot be compared."""


def latest_lane_dir(scratch: Path) -> Path:
    root = scratch / "lanes" / BASIS_KEY
    runs = sorted(path for path in root.iterdir() if path.is_dir())
    if not runs:
        raise VerifyError(f"{root}: no run directory")
    return runs[-1]


def verify(slug: str) -> dict[str, Any]:
    lane_dir = latest_lane_dir(TILES_DIR / slug)
    compiled = lane_dir / "compiled"
    reconstruct_report = json.loads(
        (TILES_DIR / slug / "reconstruct_report.json").read_text()
    )
    tile_dir = Path(reconstruct_report["tile_dir"])

    tracks = pd.read_parquet(compiled / "tracks.parquet")
    products = pd.read_parquet(compiled / "products.parquet")
    compiled_curves = pd.read_parquet(compiled / "curves.parquet")
    names = {int(row.track_id): str(row.name) for row in tracks.itertuples(index=False)}
    harvest = products[
        (products["treatment"].astype(str) == "CC")
        & (products["label"].astype(str) == HARVEST_ACCOUNT)
    ]

    manifest = json.loads((tile_dir / "manifest.json").read_text())
    committed_curves = pd.read_parquet(tile_dir / "curves.parquet")
    committed_id_by_key = {
        str(spec["curve_key"]): int(spec["curve_id"])
        for spec in manifest["metadata"]["curve_specs"]
    }

    rows: list[dict[str, Any]] = []
    for row in harvest.itertuples(index=False):
        match = CURVE_IN_TRACK.search(names[int(row.track_id)])
        if match is None:
            raise VerifyError(f"{compiled}: track {row.track_id} names no curve")
        key = match.group(1)
        if key not in committed_id_by_key:
            raise VerifyError(f"{slug}: curve key {key!r} is not in the committed specs")
        used = compiled_curves[
            compiled_curves["curve_id"] == int(row.curve_id)
        ].sort_values("x")
        committed = committed_curves[
            committed_curves["curve_id"] == committed_id_by_key[key]
        ].sort_values("x")
        identical = (
            len(used) == len(committed)
            and np.array_equal(used["x"].to_numpy(), committed["x"].to_numpy())
            and np.array_equal(used["y"].to_numpy(), committed["y"].to_numpy())
        )
        rows.append(
            {
                "track_id": int(row.track_id),
                "curve_key": key,
                "compiled_curve_id": int(row.curve_id),
                "committed_curve_id": committed_id_by_key[key],
                "points_compiled": int(len(used)),
                "points_committed": int(len(committed)),
                "identical": bool(identical),
            }
        )
    return {
        "slug": slug,
        "lane_dir": str(lane_dir),
        "tile_dir": str(tile_dir),
        "curves": rows,
        "all_identical": all(row["identical"] for row in rows),
    }


def main() -> int:
    if len(sys.argv) != 2:
        raise VerifyError("usage: verify_curve_source.py <out.json>")
    slugs = sorted(path.name for path in TILES_DIR.iterdir() if path.is_dir())
    rows = [verify(slug) for slug in slugs]
    out = Path(sys.argv[1])
    out.write_text(json.dumps({"tiles": rows}, indent=2) + "\n", encoding="utf-8")
    bad = [row["slug"] for row in rows if not row["all_identical"]]
    print(
        json.dumps(
            {
                "tiles": len(rows),
                "curve_comparisons": sum(len(row["curves"]) for row in rows),
                "tiles_with_a_difference": bad,
            },
            indent=2,
        )
    )
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerifyError as error:
        print(f"VERIFY FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
