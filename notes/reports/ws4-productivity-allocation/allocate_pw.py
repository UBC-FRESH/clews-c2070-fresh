#!/usr/bin/env python3
"""Allocate BC's published per-TSA AACs by each tile's sustainable supply.

    tile_target = sum over the tile's TSA pieces of
                  AAC_TSA x (piece_supply / TSA_supply)

    piece_supply = sum over managed development types of
                   (area_dt / rotation_dt) x V_dt(rotation_dt)

    rotation_dt  = that curve's CMAI age floored at the recipe's declared
                   minimum harvest age

Every tile in a TSA therefore carries the same FRACTION of what it can
sustainably produce, rather than the same volume per hectare.  The area carries
the jurisdiction share of the TSA the fragment falls in, exactly as the lane's
fragments table builds it, so within one TSA that share cancels again and the
allocation is proportional to the volume the tile's land base can grow to the
rotation age.

Nothing here is a THLB, nothing here is harvestable area, and the target is an
allocation of published AACs, not a supply estimate and not an AAC.

Read-only against every source.  Writes only the allocation JSON it is asked for.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

PROVINCE_DIR = Path("/tmp/opencode/bc_province")
SUPPLY_DIR = Path("/tmp/opencode/pw/supply")
AREA_SHARE_ALLOCATION = PROVINCE_DIR / "allocation.json"
MINIMUM_HARVEST_AGE = 40


class AllocationError(RuntimeError):
    """Raised when the productivity-weighted allocation cannot be built."""


def cmai_rotation(xs: np.ndarray, ys: np.ndarray) -> dict[str, Any]:
    """Return the CMAI age, the floored rotation and the volume at the rotation."""
    if xs.size == 0:
        raise AllocationError("an empty curve")
    ages = np.arange(int(xs.min()), int(xs.max()) + 1, dtype=np.float64)
    volume = np.interp(ages, xs, ys)
    positive = ages >= 1.0
    mai = np.zeros_like(volume)
    mai[positive] = volume[positive] / ages[positive]
    best = int(np.argmax(mai[positive]))
    cmai_age = int(ages[positive][best])
    rotation = max(cmai_age, MINIMUM_HARVEST_AGE)
    return {
        "cmai_age": cmai_age,
        "mai_at_cmai_age_m3_per_ha_per_year": float(mai[positive][best]),
        "floor_bound": bool(cmai_age < MINIMUM_HARVEST_AGE),
        "rotation_age": rotation,
        "volume_at_rotation_m3_per_ha": float(np.interp(rotation, xs, ys)),
    }


def tile_supply(record: dict[str, Any], curve_scale: float = 1.0) -> dict[str, Any]:
    """Return one tile's per-piece and total sustainable supply."""
    if int(record["minimum_harvest_age"]) != MINIMUM_HARVEST_AGE:
        raise AllocationError(
            f"{record['slug']}: minimum harvest age "
            f"{record['minimum_harvest_age']} is not {MINIMUM_HARVEST_AGE}"
        )
    points = record["curve_points"]
    per_piece: dict[str, float] = {}
    per_piece_area: dict[str, float] = {}
    development_types: list[dict[str, Any]] = []
    for curve_key in sorted(record["curves"]):
        entry = record["curves"][curve_key]
        xs = np.asarray(points[curve_key]["x"], dtype=np.float64)
        ys = np.asarray(points[curve_key]["y"], dtype=np.float64) * curve_scale
        rotation = cmai_rotation(xs, ys)
        supply_per_ha = rotation["volume_at_rotation_m3_per_ha"] / rotation[
            "rotation_age"
        ]
        for code, area_ha in sorted(entry["area_ha_by_tsa"].items()):
            per_piece[code] = per_piece.get(code, 0.0) + area_ha * supply_per_ha
            per_piece_area[code] = per_piece_area.get(code, 0.0) + float(area_ha)
        development_types.append(
            {
                "curve_key": curve_key,
                "area_ha": float(entry["area_ha"]),
                **rotation,
                "supply_m3_per_year": float(entry["area_ha"]) * supply_per_ha,
            }
        )
    return {
        "slug": record["slug"],
        "node_id": record["node_id"],
        "tsa_codes": sorted(record["tsa_codes"]),
        "tile_envelope_ha": float(record["tile_envelope_ha"]),
        "managed_contributing_ha": float(record["managed_contributing_ha"]),
        "piece_supply_m3_per_year": per_piece,
        "piece_managed_contributing_ha": per_piece_area,
        "supply_m3_per_year": float(sum(per_piece.values())),
        "development_types": development_types,
    }


def main() -> int:
    if len(sys.argv) not in (2, 3):
        raise AllocationError(
            "usage: allocate_pw.py <allocation_pw.json> [<curve-scale>]"
        )
    #: A constant multiplier applied to every curve's volume, used only to test
    #: whether the allocation depends on the absolute level of the curves.
    curve_scale = float(sys.argv[2]) if len(sys.argv) == 3 else 1.0
    if not np.isfinite(curve_scale) or curve_scale <= 0.0:
        raise AllocationError(f"curve scale must be positive and finite: {curve_scale!r}")

    area_share = json.loads(AREA_SHARE_ALLOCATION.read_text())
    per_tsa_in = area_share["per_tsa"]
    area_share_tiles = {row["slug"]: row for row in area_share["tiles"]}

    slugs = [row["slug"] for row in area_share["tiles"]]
    missing = [
        slug for slug in slugs if not (SUPPLY_DIR / f"{slug}.json").is_file()
    ]
    if missing:
        raise AllocationError(
            f"{len(missing)} tiles have no measured supply, e.g. {missing[:5]}"
        )

    tiles = [
        tile_supply(json.loads((SUPPLY_DIR / f"{slug}.json").read_text()), curve_scale)
        for slug in slugs
    ]

    tsa_supply: dict[str, float] = {code: 0.0 for code in per_tsa_in}
    tsa_managed_ha: dict[str, float] = {code: 0.0 for code in per_tsa_in}
    tsa_tiles: dict[str, int] = {code: 0 for code in per_tsa_in}
    for tile in tiles:
        for code, supply in tile["piece_supply_m3_per_year"].items():
            if code not in tsa_supply:
                raise AllocationError(f"{tile['slug']}: unknown TSA code {code!r}")
            tsa_supply[code] += supply
            tsa_managed_ha[code] += tile["piece_managed_contributing_ha"][code]
            tsa_tiles[code] += 1

    for code, supply in sorted(tsa_supply.items()):
        if supply <= 0.0:
            raise AllocationError(
                f"TSA {code}: no positive sustainable supply over its built tiles, "
                "so the AAC cannot be allocated by productivity"
            )

    per_tsa: dict[str, Any] = {}
    for code in sorted(per_tsa_in):
        row = per_tsa_in[code]
        aac = float(row["aac_m3_per_year"])
        supply = tsa_supply[code]
        per_tsa[code] = {
            "tsa_code": code,
            "tsa_name": row["tsa_name"],
            "region": row["region"],
            "aac_m3_per_year": aac,
            "aac_citation": row["aac_citation"],
            "aac_effective_date": row["aac_effective_date"],
            "share": float(row["share"]),
            "share_citation": row["share_citation"],
            "published_thlb_ha": row["published_thlb_ha"],
            "published_thlb_citation": row["published_thlb_citation"],
            "resolved_tsa_envelope_ha": row["resolved_tsa_envelope_ha"],
            "tiles_with_a_piece": tsa_tiles[code],
            "tsa_supply_m3_per_year": supply,
            "tsa_managed_contributing_ha": tsa_managed_ha[code],
            "tsa_supply_per_managed_hectare_m3_per_year": (
                supply / tsa_managed_ha[code] if tsa_managed_ha[code] > 0.0 else None
            ),
            "implied_harvest_fraction": aac / supply,
        }

    out_tiles: list[dict[str, Any]] = []
    allocated_total = 0.0
    per_tsa_allocated = {code: 0.0 for code in per_tsa_in}
    for tile in tiles:
        pieces: dict[str, Any] = {}
        tile_target = 0.0
        for code in sorted(tile["piece_supply_m3_per_year"]):
            piece_supply = tile["piece_supply_m3_per_year"][code]
            aac = float(per_tsa_in[code]["aac_m3_per_year"])
            target = aac * piece_supply / tsa_supply[code]
            tile_target += target
            per_tsa_allocated[code] += target
            reference = area_share_tiles[tile["slug"]]["pieces"].get(code, {})
            pieces[code] = {
                "piece_envelope_ha": float(reference.get("piece_envelope_ha", 0.0)),
                "piece_harvestable_ha": float(reference.get("piece_harvestable_ha", 0.0)),
                "piece_managed_contributing_ha": tile["piece_managed_contributing_ha"][
                    code
                ],
                "piece_supply_m3_per_year": piece_supply,
                "piece_share_of_tsa_supply": piece_supply / tsa_supply[code],
                "target_m3_per_year": target,
                "area_share_target_m3_per_year": float(
                    reference.get("target_m3_per_year", 0.0)
                ),
            }
        allocated_total += tile_target
        out_tiles.append(
            {
                "slug": tile["slug"],
                "node_id": tile["node_id"],
                "tsa_codes": tile["tsa_codes"],
                "tile_envelope_ha": tile["tile_envelope_ha"],
                "managed_contributing_ha": tile["managed_contributing_ha"],
                "tile_supply_m3_per_year": tile["supply_m3_per_year"],
                "tile_target_m3_per_year": tile_target,
                "target_over_supply": (
                    tile_target / tile["supply_m3_per_year"]
                    if tile["supply_m3_per_year"] > 0.0
                    else None
                ),
                "area_share_target_m3_per_year": float(
                    area_share_tiles[tile["slug"]]["tile_target_m3_per_year"]
                ),
                "pieces": pieces,
                "development_types": tile["development_types"],
            }
        )

    aac_total = float(sum(float(row["aac_m3_per_year"]) for row in per_tsa_in.values()))
    allocation = {
        "artifact": "bc_province_productivity_allocation_v1",
        "formula": (
            "tile_target = sum over the tile's TSA pieces of AAC_TSA x "
            "(piece_supply / TSA_supply); piece_supply = sum over managed "
            "development types of (area_dt / rotation_dt) x V_dt(rotation_dt); "
            "rotation_dt = that curve's CMAI age floored at the declared minimum "
            "harvest age"
        ),
        "label": (
            "BC published per-TSA allowable annual cuts allocated to each tile by "
            "that tile's share of its TSA's sustainable supply; NOT an AAC, NOT a "
            "published base case and NOT a supply estimate"
        ),
        "is_aac": False,
        "is_published_base_case": False,
        "is_supply_estimate": False,
        "envelope_is_thlb": False,
        "envelope_is_harvestable_area": False,
        "minimum_harvest_age": MINIMUM_HARVEST_AGE,
        "curve_scale_applied": curve_scale,
        "share_cancels_within_a_tsa": True,
        "share_cancels_note": (
            "the jurisdiction share is applied inside the area, so within one TSA "
            "it cancels again: the allocation is proportional to the volume each "
            "tile's land base can grow to the rotation age"
        ),
        "per_tsa": per_tsa,
        "tiles": out_tiles,
        "totals": {
            "tiles": len(out_tiles),
            "tsas": len(per_tsa),
            "aac_total_m3_per_year": aac_total,
            "allocated_total_m3_per_year": allocated_total,
            "allocated_minus_aac_m3_per_year": allocated_total - aac_total,
            "allocated_equals_sum_of_37_aacs": abs(allocated_total - aac_total) <= 1e-6,
            "total_supply_m3_per_year": float(sum(tsa_supply.values())),
            "total_managed_contributing_ha": float(sum(tsa_managed_ha.values())),
            "bc_envelope_ha": area_share["totals"]["bc_envelope_ha"],
        },
    }
    out = Path(sys.argv[1])
    out.write_text(json.dumps(allocation, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "tiles": len(out_tiles),
                "tsas": len(per_tsa),
                "allocated_total_m3_per_year": allocated_total,
                "aac_total_m3_per_year": aac_total,
                "allocated_minus_aac_m3_per_year": allocated_total - aac_total,
                "total_supply_m3_per_year": allocation["totals"][
                    "total_supply_m3_per_year"
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AllocationError as error:
        print(f"ALLOCATION FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
