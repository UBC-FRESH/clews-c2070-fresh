#!/usr/bin/env python3
"""Measure one BC tile's curve-assignment and productivity-weighted supply inputs.

Nothing here is a THLB and nothing here is harvestable area.  The forest envelope
is the national one; a managed fragment's contributing area is its equal-area
per-pixel area times the jurisdiction share of the TSA it falls in, exactly as the
lane's fragments table builds it.

What this script produces, per tile, is the input the productivity-weighted
allocation needs and nothing else:

    per (development type, TSA piece) the managed contributing area in hectares,
    and the curve each development type grows on.

The development type of an initial fragment is its curve: the lane's recipe
builds one track per (AU, IFM, ORIGIN, SILV_STATE, CURVE, RETENTION) and every
initial fragment is ORIGIN(natural)+SILV_STATE(baseline), so grouping managed
fragments by curve key reproduces the model's initial tracks exactly.  The CC
treatment a managed track offers transitions to a new track carrying the SAME
curve, so the rotation cycle stays on that curve.

The curve values come from the committed tile dataset's own ``curves.parquet``
and ``manifest.json`` curve specs -- the same two files the proven recipe builder
consumes -- so no lane build is needed to obtain them.

Read-only against every source.  Writes only under the scratch root it is given,
and removes the two large rasters-derived parquets it wrote once the small record
has been extracted.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROVINCE_DIR = Path("/tmp/opencode/bc_province")
PROVEN_TILE_DIR = Path("/tmp/opencode/tsa13-tile-bc")
ALLOCATION = PROVINCE_DIR / "allocation.json"

sys.path.insert(0, str(PROVINCE_DIR))
sys.path.insert(0, str(PROVEN_TILE_DIR))

import reconstruct_pixels as proven_reconstruct  # noqa: E402
import tile_landbase  # noqa: E402

#: The recipe's declared minimum harvest age (TREATMENT_BEGIN in the estate
#: builder), which the seed enforces as operability.
MINIMUM_HARVEST_AGE = 40

#: The two large artifacts this script writes and then removes.
BULKY_ARTIFACTS = ("pixel_geometry.parquet", "envelope_landbase_masks.parquet")


class ExtractError(RuntimeError):
    """Raised when a tile's supply inputs cannot be measured or trusted."""


def node_id_of(slug: str) -> str:
    return tile_landbase.node_id_of(slug)


def reconstruct(scratch: Path, node_id: str) -> None:
    """Replay the committed window construction into this tile's scratch."""
    scratch.mkdir(parents=True, exist_ok=True)
    proven_reconstruct.OUT_DIR = scratch
    original = sys.argv
    sys.argv = ["reconstruct_pixels.py", node_id]
    try:
        code = proven_reconstruct.main()
    finally:
        sys.argv = original
    if code != 0:
        raise ExtractError(f"the reconstruction exited {code}")


def load_shares() -> dict[str, float]:
    """Return the jurisdiction share per TSA code."""
    allocation = json.loads(ALLOCATION.read_text())
    return {code: float(row["share"]) for code, row in allocation["per_tsa"].items()}


def curve_points(tile_dir: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Return the volume curve of every curve key in the committed tile dataset."""
    manifest = json.loads((tile_dir / "manifest.json").read_text())
    curves = pd.read_parquet(tile_dir / "curves.parquet")
    points: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for spec in manifest["metadata"]["curve_specs"]:
        frame = curves[curves["curve_id"] == int(spec["curve_id"])].sort_values("x")
        if frame.empty:
            raise ExtractError(
                f"{tile_dir}: curve id {spec['curve_id']} for "
                f"{spec['curve_key']!r} is absent from curves.parquet"
            )
        points[str(spec["curve_key"])] = (
            frame["x"].to_numpy(np.float64),
            frame["y"].to_numpy(np.float64),
        )
    return points


def managed_area_by_curve(
    scratch: Path, codes: list[str], shares: dict[str, float]
) -> tuple[pd.DataFrame, float, float]:
    """Return the managed contributing area per (curve key, TSA code).

    The frame's ``area_ha`` column is the model's own AREA_HA for a managed
    fragment: the fragment's equal-area per-pixel area times the share of the TSA
    it falls in.  The two scalars are the managed contributing total and the
    envelope area on the fragment universe.
    """
    pixels = pd.read_parquet(scratch / "pixel_geometry.parquet")
    masks = pd.read_parquet(scratch / "envelope_landbase_masks.parquet")
    if len(pixels) != len(masks):
        raise ExtractError(
            f"{scratch}: pixel_geometry has {len(pixels)} rows, masks {len(masks)}"
        )
    if not np.array_equal(
        pixels["fragment_id"].to_numpy(np.int64),
        masks["fragment_id"].to_numpy(np.int64),
    ):
        raise ExtractError(f"{scratch}: the two artifacts are not aligned")

    pixel_area_ha = masks["pixel_area_ha"].to_numpy(np.float64)
    is_envelope = masks["is_envelope"].to_numpy(bool)
    tsa_index = masks["tsa_index"].to_numpy(np.int64)
    if tsa_index.min() < 0 or tsa_index.max() > len(codes):
        raise ExtractError(f"{scratch}: the TSA index is outside the code list")

    share_by_index = np.zeros(len(codes) + 1, dtype=np.float64)
    for index, code in enumerate(codes, start=1):
        share_by_index[index] = shares[code]
    share_by_index[0] = 0.0

    is_managed = is_envelope & (tsa_index >= 1)
    area_ha = pixel_area_ha * share_by_index[tsa_index]
    curve_key = pixels["curve_key"].astype(str).to_numpy()

    frame = pd.DataFrame(
        {
            "curve_key": curve_key[is_managed],
            "tsa_code": np.array(codes, dtype=object)[tsa_index[is_managed] - 1],
            "area_ha": area_ha[is_managed],
        }
    )
    grouped = (
        frame.groupby(["curve_key", "tsa_code"], as_index=False)["area_ha"]
        .sum()
        .sort_values(["curve_key", "tsa_code"], kind="stable")
        .reset_index(drop=True)
    )
    envelope_on_forest_ha = float(pixel_area_ha[is_envelope].sum())
    return grouped, float(area_ha[is_managed].sum()), envelope_on_forest_ha


def extract(scratch: Path, slug: str) -> dict[str, Any]:
    """Build, measure and record one tile's supply inputs."""
    node_id = node_id_of(slug)
    reconstruct(scratch, node_id)
    tile_landbase.build(scratch, slug)

    landbase = json.loads((scratch / "envelope_landbase_report.json").read_text())
    codes = [str(code) for code in landbase["tsa_resolution"]["codes"]]
    shares = load_shares()
    grouped, managed_ha, envelope_on_forest_ha = managed_area_by_curve(
        scratch, codes, shares
    )

    tile_dir = proven_reconstruct.parse_node_id(node_id)[4]
    points = curve_points(tile_dir)

    per_curve: dict[str, Any] = {}
    for curve_key in sorted(grouped["curve_key"].unique()):
        if curve_key not in points:
            raise ExtractError(f"{slug}: curve key {curve_key!r} has no committed curve")
        per_curve[curve_key] = {
            "curve_source": str(tile_dir / "curves.parquet"),
            "area_ha": float(grouped.loc[grouped["curve_key"] == curve_key, "area_ha"].sum()),
            "area_ha_by_tsa": {
                str(row.tsa_code): float(row.area_ha)
                for row in grouped[grouped["curve_key"] == curve_key].itertuples(
                    index=False
                )
            },
        }

    return {
        "slug": slug,
        "node_id": node_id,
        "tile_dir": str(tile_dir),
        "tsa_codes": codes,
        "managed_contributing_ha": managed_ha,
        "envelope_on_forest_fragments_ha": envelope_on_forest_ha,
        "tile_envelope_ha": float(landbase["tile"]["envelope_ha"]),
        "curves": per_curve,
        "curve_points": {
            key: {"x": points[key][0].tolist(), "y": points[key][1].tolist()}
            for key in sorted(points)
        },
        "minimum_harvest_age": MINIMUM_HARVEST_AGE,
    }


def main() -> int:
    if len(sys.argv) < 3:
        raise ExtractError(
            "usage: extract_tile_supply.py <scratch-root> <slug> [<slug> ...]"
        )
    root = Path(sys.argv[1])
    out_dir = root / "supply"
    out_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    for slug in sys.argv[2:]:
        record_path = out_dir / f"{slug}.json"
        if record_path.is_file():
            print(f"{slug}: already measured", flush=True)
            continue
        scratch = root / "tiles" / slug
        started = time.time()
        try:
            record = extract(scratch, slug)
        except Exception as error:  # noqa: BLE001 - recorded, then reported
            print(f"{slug}: FAILED {type(error).__name__}: {error}", file=sys.stderr)
            failures += 1
            continue
        record["seconds"] = round(time.time() - started, 1)
        (out_dir / f"{slug}.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        for name in BULKY_ARTIFACTS:
            path = scratch / name
            if path.is_file():
                path.unlink()
        print(
            f"{slug}: ok ({record['seconds']}s) managed "
            f"{record['managed_contributing_ha']:.3f} ha",
            flush=True,
        )
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ExtractError as error:
        print(f"EXTRACT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
