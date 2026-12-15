#!/usr/bin/env python3
"""Measure the sustainable supply of each of the 38 built BC tiles.

Sustainable supply per tile is the long-run regulated yield of the model's own
managed development types:

    supply = sum over managed development types of
             (area_dt / rotation_dt) x V_dt(rotation_dt)

where ``rotation_dt`` is that curve's CMAI age floored at the recipe's declared
minimum harvest age and ``V_dt`` is the curve's volume at that age.  A development
type is an initial track, and an initial track is identified by its curve: the
recipe builds one track per (AU, IFM, ORIGIN, SILV_STATE, CURVE, RETENTION) and
every initial fragment is ORIGIN(natural)+SILV_STATE(baseline).

The area is the model's own AREA_HA: the fragment's equal-area per-pixel area
times the jurisdiction share of the TSA it falls in.  It is NOT a THLB and it is
NOT the envelope.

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
MANAGED_AREA_FEATURE = "feature.Area.managed"

CURVE_IN_TRACK = re.compile(r"CURVE\(([^)]*)\)")


class SupplyError(RuntimeError):
    """Raised when a tile's supply cannot be measured from its compiled dataset."""


def latest_lane_dir(scratch: Path) -> Path:
    root = scratch / "lanes" / BASIS_KEY
    runs = sorted(path for path in root.iterdir() if path.is_dir())
    if not runs:
        raise SupplyError(f"{root}: no run directory")
    return runs[-1]


def cmai_rotation(xs: np.ndarray, ys: np.ndarray, floor_age: int) -> dict[str, Any]:
    """Return the CMAI age, the floored rotation and the volume at the rotation."""
    ages = np.arange(int(xs.min()), int(xs.max()) + 1, dtype=np.float64)
    volume = np.interp(ages, xs, ys)
    positive = ages >= 1.0
    mai = np.zeros_like(volume)
    mai[positive] = volume[positive] / ages[positive]
    best = int(np.argmax(mai[positive]))
    cmai_age = int(ages[positive][best])
    rotation = max(cmai_age, floor_age)
    return {
        "cmai_age": cmai_age,
        "mai_at_cmai_age_m3_per_ha_per_year": float(mai[positive][best]),
        "floor_bound": bool(cmai_age < floor_age),
        "rotation_age": rotation,
        "volume_at_rotation_m3_per_ha": float(np.interp(rotation, xs, ys)),
    }


def tile_supply(slug: str) -> dict[str, Any]:
    """Return one tile's managed area, per-development-type supply and total."""
    scratch = TILES_DIR / slug
    lane_dir = latest_lane_dir(scratch)
    compiled = lane_dir / "compiled"

    tracks = pd.read_parquet(compiled / "tracks.parquet")
    treatments = pd.read_parquet(compiled / "treatments.parquet")
    products = pd.read_parquet(compiled / "products.parquet")
    features = pd.read_parquet(compiled / "features.parquet")
    curves = pd.read_parquet(compiled / "curves.parquet")
    fragments = pd.read_parquet(compiled / "fragments.parquet")

    names = {int(row.track_id): str(row.name) for row in tracks.itertuples(index=False)}
    offering = treatments[treatments["treatment"].astype(str) == "CC"]
    if offering.empty:
        raise SupplyError(f"{compiled}: no track offers the CC treatment")
    begin_by_track = {
        int(row.track_id): int(row.begin) for row in offering.itertuples(index=False)
    }
    floor_age = max(begin_by_track.values())

    harvest = products[
        (products["treatment"].astype(str) == "CC")
        & (products["label"].astype(str) == HARVEST_ACCOUNT)
    ]
    curve_by_track = {
        int(row.track_id): int(row.curve_id) for row in harvest.itertuples(index=False)
    }
    missing = sorted(set(begin_by_track) - set(curve_by_track))
    if missing:
        raise SupplyError(f"{compiled}: tracks {missing} offer CC with no harvest curve")

    managed_area_tracks = set(
        features.loc[features["label"] == MANAGED_AREA_FEATURE, "track_id"]
        .astype(int)
        .unique()
        .tolist()
    )

    points: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for curve_id, frame in curves.groupby("curve_id", sort=True):
        ordered = frame.sort_values("x")
        points[int(curve_id)] = (
            ordered["x"].to_numpy(np.float64),
            ordered["y"].to_numpy(np.float64),
        )

    track_of = fragments["track_id"].to_numpy(np.int64)
    area_of = fragments["area_ha"].to_numpy(np.float64)

    per_type: list[dict[str, Any]] = []
    for track in sorted(begin_by_track):
        mask = track_of == track
        if not mask.any():
            continue
        curve_id = curve_by_track[track]
        xs, ys = points[curve_id]
        rotation = cmai_rotation(xs, ys, floor_age)
        area_ha = float(area_of[mask].sum())
        supply = area_ha / rotation["rotation_age"] * rotation[
            "volume_at_rotation_m3_per_ha"
        ]
        match = CURVE_IN_TRACK.search(names[track])
        if match is None:
            raise SupplyError(f"{compiled}: track {track} names no curve")
        per_type.append(
            {
                "track_id": track,
                "track_name": names[track],
                "curve_id": curve_id,
                "curve_key": match.group(1),
                "is_managed_area_track": track in managed_area_tracks,
                "managed_fragments": int(np.count_nonzero(mask)),
                "area_ha": area_ha,
                "minimum_harvest_age": int(begin_by_track[track]),
                **rotation,
                "supply_m3_per_year": supply,
            }
        )

    managed_area_ha = float(
        sum(row["area_ha"] for row in per_type if row["is_managed_area_track"])
    )
    total_supply = float(sum(row["supply_m3_per_year"] for row in per_type))
    return {
        "slug": slug,
        "lane_dir": str(lane_dir),
        "minimum_harvest_age": int(floor_age),
        "managed_area_ha": managed_area_ha,
        "development_types": per_type,
        "supply_m3_per_year": total_supply,
        "supply_per_managed_hectare_m3_per_year": (
            total_supply / managed_area_ha if managed_area_ha > 0.0 else None
        ),
    }


def main() -> int:
    if len(sys.argv) != 2:
        raise SupplyError("usage: tile_supply_38.py <out.json>")
    slugs = sorted(path.name for path in TILES_DIR.iterdir() if path.is_dir())
    rows = [tile_supply(slug) for slug in slugs]
    out = Path(sys.argv[1])
    out.write_text(json.dumps({"tiles": rows}, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} tiles -> {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SupplyError as error:
        print(f"SUPPLY FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
