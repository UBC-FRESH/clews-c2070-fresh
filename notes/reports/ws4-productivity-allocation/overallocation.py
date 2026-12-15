#!/usr/bin/env python3
"""Measure the over-allocation diagnosis: its structure and its scale sensitivity.

`scale_test.json` records that scaling every curve's volume by a constant leaves
every tile target untouched, because a constant multiplier cancels in
`piece_supply / TSA_supply`.  It does not record what that does to the
*absolute* statement `AAC / supply`, which is the statement the report makes
about Fort Nelson, Pacific, Nass and Sunshine Coast, and it does not record how
many of the tiles above `target / supply = 1` are there for a reason no
within-TSA reallocation can touch.  This script measures both, from the three
allocation artifacts committed beside it.

Read-only.  Writes only the JSON report it is asked for.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RUNS = (
    ("base", "allocation_pw.json"),
    ("scale_2.0", "allocation_pw_scale_2.0.json"),
    ("scale_0.5", "allocation_pw_scale_0.5.json"),
)
#: The tile the report explains, and the TSA it lies wholly inside.
EXPLAINED_TILE = "M6-BC-S22"
EXPLAINED_TSA = "08"
RICHEST_SHOWN = 5


class OverAllocationError(RuntimeError):
    """Raised when a run cannot be compared with the base run."""


def load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise OverAllocationError(f"missing artifact: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def over_allocated_tsas(allocation: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted(
        (
            {
                "tsa_code": code,
                "tsa_name": row["tsa_name"],
                "aac_m3_per_year": row["aac_m3_per_year"],
                "tsa_supply_m3_per_year": row["tsa_supply_m3_per_year"],
                "aac_over_supply": row["implied_harvest_fraction"],
                "tiles_with_a_piece": row["tiles_with_a_piece"],
            }
            for code, row in allocation["per_tsa"].items()
            if row["implied_harvest_fraction"] > 1.0
        ),
        key=lambda row: row["tsa_code"],
    )


def ratio(tile: dict[str, Any], field: str) -> float | None:
    supply = float(tile["tile_supply_m3_per_year"])
    if supply <= 0.0:
        return None
    return float(tile[field]) / supply


def tiles_above_one(allocation: dict[str, Any], field: str) -> list[str]:
    return sorted(
        tile["slug"]
        for tile in allocation["tiles"]
        if (ratio(tile, field) or 0.0) > 1.0
    )


def structure(allocation: dict[str, Any]) -> dict[str, Any]:
    """Split the tiles above 1 into the ones no reallocation can move and the rest."""
    over = {row["tsa_code"] for row in over_allocated_tsas(allocation)}
    by_slug = {tile["slug"]: tile for tile in allocation["tiles"]}
    weighted = tiles_above_one(allocation, "tile_target_m3_per_year")
    invariant = sorted(
        slug
        for slug in weighted
        if len(by_slug[slug]["tsa_codes"]) == 1
        and by_slug[slug]["tsa_codes"][0] in over
    )
    blended = sorted(set(weighted) - set(invariant))
    area_share = tiles_above_one(allocation, "area_share_target_m3_per_year")
    return {
        "over_allocated_tsas": over_allocated_tsas(allocation),
        "tiles_with_a_piece_in_an_over_allocated_tsa": sum(
            1 for tile in allocation["tiles"] if set(tile["tsa_codes"]) & over
        ),
        "productivity_weighted_tiles_above_one": len(weighted),
        "area_share_tiles_above_one": len(area_share),
        "invariant_tiles_above_one": invariant,
        "invariant_tiles_above_one_count": len(invariant),
        "blended_tiles_above_one": blended,
        "blended_tiles_above_one_count": len(blended),
        "above_one_only_under_area_share": sorted(set(area_share) - set(weighted)),
        "above_one_only_under_productivity_weighting": sorted(
            set(weighted) - set(area_share)
        ),
    }


def sampled_tiles(
    allocation: dict[str, Any], comparison: dict[str, Any]
) -> dict[str, Any]:
    """Report which of the run's sampled tiles sit wholly inside an over-allocated TSA."""
    over = {row["tsa_code"] for row in over_allocated_tsas(allocation)}
    by_slug = {tile["slug"]: tile for tile in allocation["tiles"]}
    sampled = sorted(row["slug"] for row in comparison["per_tile"])
    wholly_inside = sorted(
        slug
        for slug in sampled
        if len(by_slug[slug]["tsa_codes"]) == 1
        and by_slug[slug]["tsa_codes"][0] in over
    )
    return {
        "sampled_tiles": len(sampled),
        "sampled_tiles_wholly_inside_an_over_allocated_tsa": wholly_inside,
        "sampled_tiles_with_a_piece_in_an_over_allocated_tsa": sorted(
            slug for slug in sampled if set(by_slug[slug]["tsa_codes"]) & over
        ),
    }


def supply_per_managed_hectare(tile: dict[str, Any]) -> float:
    area = float(tile["managed_contributing_ha"])
    if area <= 0.0:
        raise OverAllocationError(f"{tile['slug']}: no managed contributing area")
    return float(tile["tile_supply_m3_per_year"]) / area


def explained_tile(allocation: dict[str, Any]) -> dict[str, Any]:
    """Rank the tiles lying wholly inside one TSA by supply per managed hectare."""
    rows = sorted(
        (
            (supply_per_managed_hectare(tile), tile["slug"])
            for tile in allocation["tiles"]
            if tile["tsa_codes"] == [EXPLAINED_TSA]
            and float(tile["managed_contributing_ha"]) > 0.0
        ),
        reverse=True,
    )
    ranks = {slug: rank for rank, (_, slug) in enumerate(rows, start=1)}
    if EXPLAINED_TILE not in ranks:
        raise OverAllocationError(f"{EXPLAINED_TILE} does not lie wholly inside {EXPLAINED_TSA}")
    return {
        "slug": EXPLAINED_TILE,
        "tsa_code": EXPLAINED_TSA,
        "tsa_name": allocation["per_tsa"][EXPLAINED_TSA]["tsa_name"],
        "tsa_supply_per_managed_hectare_m3_per_year": allocation["per_tsa"][
            EXPLAINED_TSA
        ]["tsa_supply_per_managed_hectare_m3_per_year"],
        "tiles_wholly_inside_the_tsa": len(rows),
        "supply_per_managed_hectare_m3_per_year": dict(
            (slug, value) for value, slug in rows
        )[EXPLAINED_TILE],
        "rank_within_the_tsa": ranks[EXPLAINED_TILE],
        "richest": [
            {
                "rank": rank,
                "slug": slug,
                "supply_per_managed_hectare_m3_per_year": value,
            }
            for rank, (value, slug) in enumerate(rows[:RICHEST_SHOWN], start=1)
        ],
    }


def measure(name: str, path: Path, base: dict[str, Any]) -> dict[str, Any]:
    allocation = load(path)
    if len(allocation["tiles"]) != len(base["tiles"]):
        raise OverAllocationError(
            f"{path}: {len(allocation['tiles'])} tiles, base has {len(base['tiles'])}"
        )
    base_targets = {
        tile["slug"]: tile["tile_target_m3_per_year"] for tile in base["tiles"]
    }
    worst = max(
        (
            abs(tile["tile_target_m3_per_year"] - base_targets[tile["slug"]]),
            tile["slug"],
        )
        for tile in allocation["tiles"]
    )
    return {
        "run": name,
        "artifact": path.name,
        "curve_scale_applied": allocation["curve_scale_applied"],
        "tiles": allocation["totals"]["tiles"],
        "tsas": allocation["totals"]["tsas"],
        "total_supply_m3_per_year": allocation["totals"]["total_supply_m3_per_year"],
        "allocated_total_m3_per_year": allocation["totals"]["allocated_total_m3_per_year"],
        "max_abs_target_difference_m3_per_year": worst[0],
        "worst_target_difference_tile": worst[1],
        "over_allocated_tsa_count": len(over_allocated_tsas(allocation)),
        "tiles_with_target_over_supply_above_one": len(
            tiles_above_one(allocation, "tile_target_m3_per_year")
        ),
    }


def main() -> int:
    if len(sys.argv) != 2:
        raise OverAllocationError("usage: overallocation.py <out.json>")
    base = load(HERE / RUNS[0][1])
    document = {
        "artifact": "bc_province_overallocation_v1",
        "note": (
            "a constant curve multiplier cancels in piece_supply / TSA_supply, so "
            "every tile target is invariant; AAC / supply is an absolute-level "
            "statement and is not"
        ),
        "structure": structure(base),
        "sampled": sampled_tiles(base, load(HERE / "comparison.json")),
        "explained_tile": explained_tile(base),
        "runs": [measure(name, HERE / path, base) for name, path in RUNS],
    }
    out = Path(sys.argv[1])
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OverAllocationError as error:
        print(f"OVERALLOCATION FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
