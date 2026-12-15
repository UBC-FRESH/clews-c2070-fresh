#!/usr/bin/env python3
"""Prove the extraction reproduces the model's own managed areas, curve by curve.

The productivity-weighted allocation measures each tile's managed area per
development type from the proven reconstruction (``pixel_geometry.parquet``
curve key) and the proven land base (``envelope_landbase_masks.parquet``).  This
script proves that is the same quantity the compiled dataset carries, by
comparing, for every already-built tile, the extracted area per curve key against
the compiled dataset's area per managed track carrying that curve key.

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
SUPPLY_DIR = Path("/tmp/opencode/pw/supply")
BASIS_KEY = "envelope_bc_allocated"
MANAGED_AREA_FEATURE = "feature.Area.managed"
CURVE_IN_TRACK = re.compile(r"CURVE\(([^)]*)\)")
#: One 30 m pixel is 0.09 ha; the two routes sum ~2.8 million fragments in a
#: different order, so this absorbs float summation order and nothing else.
AREA_ABS_TOLERANCE_HA = 1e-6


class AreaError(RuntimeError):
    """Raised when a tile's extracted and compiled areas cannot be compared."""


def latest_lane_dir(scratch: Path) -> Path:
    root = scratch / "lanes" / BASIS_KEY
    runs = sorted(path for path in root.iterdir() if path.is_dir())
    if not runs:
        raise AreaError(f"{root}: no run directory")
    return runs[-1]


def compiled_area_by_curve(slug: str) -> tuple[dict[str, float], float]:
    """Return the compiled managed area per curve key and the managed total."""
    compiled = latest_lane_dir(TILES_DIR / slug) / "compiled"
    tracks = pd.read_parquet(compiled / "tracks.parquet")
    features = pd.read_parquet(compiled / "features.parquet")
    fragments = pd.read_parquet(compiled / "fragments.parquet")

    names = {int(row.track_id): str(row.name) for row in tracks.itertuples(index=False)}
    managed_tracks = set(
        features.loc[features["label"] == MANAGED_AREA_FEATURE, "track_id"]
        .astype(int)
        .unique()
        .tolist()
    )
    track_of = fragments["track_id"].to_numpy(np.int64)
    area_of = fragments["area_ha"].to_numpy(np.float64)

    by_curve: dict[str, float] = {}
    total = 0.0
    for track in sorted(managed_tracks):
        mask = track_of == track
        if not mask.any():
            continue
        match = CURVE_IN_TRACK.search(names[track])
        if match is None:
            raise AreaError(f"{compiled}: track {track} names no curve")
        area = float(area_of[mask].sum())
        by_curve[match.group(1)] = by_curve.get(match.group(1), 0.0) + area
        total += area
    return by_curve, total


def verify(slug: str) -> dict[str, Any]:
    record_path = SUPPLY_DIR / f"{slug}.json"
    if not record_path.is_file():
        raise AreaError(f"{slug}: no extraction record")
    record = json.loads(record_path.read_text())
    extracted = {
        key: float(entry["area_ha"]) for key, entry in record["curves"].items()
    }
    compiled, compiled_total = compiled_area_by_curve(slug)
    keys = sorted(set(extracted) | set(compiled))
    rows = []
    for key in keys:
        mine = extracted.get(key, 0.0)
        theirs = compiled.get(key, 0.0)
        rows.append(
            {
                "curve_key": key,
                "extracted_area_ha": mine,
                "compiled_area_ha": theirs,
                "difference_ha": mine - theirs,
                "within_tolerance": abs(mine - theirs) <= AREA_ABS_TOLERANCE_HA,
            }
        )
    extracted_total = float(record["managed_contributing_ha"])
    return {
        "slug": slug,
        "curves": rows,
        "extracted_managed_contributing_ha": extracted_total,
        "compiled_managed_contributing_ha": compiled_total,
        "total_difference_ha": extracted_total - compiled_total,
        "all_within_tolerance": all(row["within_tolerance"] for row in rows)
        and abs(extracted_total - compiled_total) <= AREA_ABS_TOLERANCE_HA,
    }


def main() -> int:
    if len(sys.argv) != 2:
        raise AreaError("usage: verify_extracted_areas.py <out.json>")
    sample = json.loads(Path("/tmp/opencode/bc_province/sample.json").read_text())
    slugs = [
        row["slug"]
        for row in sample["tiles"]
        if (SUPPLY_DIR / f"{row['slug']}.json").is_file()
    ]
    rows = [verify(slug) for slug in slugs]
    out = Path(sys.argv[1])
    out.write_text(json.dumps({"tiles": rows}, indent=2) + "\n", encoding="utf-8")
    bad = [row["slug"] for row in rows if not row["all_within_tolerance"]]
    print(
        json.dumps(
            {
                "tiles_compared": len(rows),
                "curve_comparisons": sum(len(row["curves"]) for row in rows),
                "tiles_outside_tolerance": bad,
                "worst_total_difference_ha": max(
                    (abs(row["total_difference_ha"]) for row in rows), default=0.0
                ),
            },
            indent=2,
        )
    )
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AreaError as error:
        print(f"AREA VERIFY FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
