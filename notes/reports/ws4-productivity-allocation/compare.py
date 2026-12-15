#!/usr/bin/env python3
"""Compare the area-share and productivity-weighted allocations on the same sample.

Every figure in the comparison comes from an artifact a run produced.  The supply
denominator is the SAME quantity for both allocations -- the tile's own
sustainable supply, which does not depend on how the AAC was allocated -- so the
target / supply ratio is directly comparable across the two columns.

Read-only.  Writes only the JSON report it is asked for.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

AREA_SHARE_REPORT = Path("/tmp/opencode/bc_province/sample_report.json")
PW_REPORT = Path("/tmp/opencode/pw/sample_report.json")
SUPPLY_38 = Path("/tmp/opencode/pw/supply_38.json")
OUT = Path("/tmp/opencode/pw/comparison.json")


class CompareError(RuntimeError):
    """Raised when the two runs cannot be compared."""


def load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise CompareError(f"missing artifact: {path}")
    return json.loads(path.read_text())


def weighted_share(row: dict[str, Any]) -> float:
    pieces = row["pieces"]
    weights = [float(piece["piece_envelope_ha"]) for piece in pieces.values()]
    values = [float(piece["share"]) for piece in pieces.values()]
    return float(np.average(values, weights=weights))


def summarize(rows: list[dict[str, Any]], supply: dict[str, float]) -> dict[str, Any]:
    targets = np.array([float(row["target_m3_per_year"]) for row in rows])
    supplies = np.array([supply[row["slug"]] for row in rows])
    ratios = targets / supplies
    margins = np.array([float(row["margin_pct_of_floor"]) for row in rows])
    shares = np.array([weighted_share(row) for row in rows])
    return {
        "tiles": len(rows),
        "tiles_meeting_target": int(sum(1 for row in rows if row["met_its_target"])),
        "tiles_holding_the_floor": int(
            sum(1 for row in rows if row["standing_floor_ok"])
        ),
        "tiles_seed_feasible": int(sum(1 for row in rows if row["seed_feasible"])),
        "tiles_verdict_verified": int(sum(1 for row in rows if row["verdict_verified"])),
        "target_over_supply_min": float(ratios.min()),
        "target_over_supply_median": float(np.median(ratios)),
        "target_over_supply_max": float(ratios.max()),
        "tiles_with_target_over_supply_above_one": int(np.count_nonzero(ratios > 1.0)),
        "correlation_margin_with_target_over_supply": float(
            np.corrcoef(ratios, margins)[0, 1]
        ),
        "correlation_margin_with_tsa_share": float(np.corrcoef(shares, margins)[0, 1]),
        "correlation_target_over_supply_with_share": float(
            np.corrcoef(shares, ratios)[0, 1]
        ),
    }


def main() -> int:
    area_share = load(AREA_SHARE_REPORT)
    pw = load(PW_REPORT)
    supply_rows = load(SUPPLY_38)["tiles"]
    supply = {row["slug"]: float(row["supply_m3_per_year"]) for row in supply_rows}

    area_rows = {row["slug"]: row for row in area_share["tiles"]}
    pw_rows = {row["slug"]: row for row in pw["tiles"]}
    if set(area_rows) != set(pw_rows):
        raise CompareError("the two reports do not cover the same tiles")

    slugs = sorted(area_rows)
    per_tile: list[dict[str, Any]] = []
    for slug in slugs:
        before = area_rows[slug]
        after = pw_rows[slug]
        per_tile.append(
            {
                "slug": slug,
                "supply_m3_per_year": supply[slug],
                "area_share": {
                    "target_m3_per_year": float(before["target_m3_per_year"]),
                    "target_over_supply": float(before["target_m3_per_year"]) / supply[slug],
                    "met_its_target": bool(before["met_its_target"]),
                    "periods_met_by_simulator": int(before["periods_met_by_simulator"]),
                    "periods_met_of": int(before["periods_met_of"]),
                    "standing_floor_ok": bool(before["standing_floor_ok"]),
                    "margin_pct_of_floor": float(before["margin_pct_of_floor"]),
                    "seed_feasible": bool(before["seed_feasible"]),
                    "realized_over_target": float(before["realized_over_target"]),
                    "verdict_verified": bool(before["verdict_verified"]),
                    "exit_codes": before["exit_codes"],
                },
                "productivity_weighted": {
                    "target_m3_per_year": float(after["target_m3_per_year"]),
                    "target_over_supply": float(after["target_m3_per_year"]) / supply[slug],
                    "met_its_target": bool(after["met_its_target"]),
                    "periods_met_by_simulator": int(after["periods_met_by_simulator"]),
                    "periods_met_of": int(after["periods_met_of"]),
                    "standing_floor_ok": bool(after["standing_floor_ok"]),
                    "margin_pct_of_floor": float(after["margin_pct_of_floor"]),
                    "seed_feasible": bool(after["seed_feasible"]),
                    "realized_over_target": float(after["realized_over_target"]),
                    "verdict_verified": bool(after["verdict_verified"]),
                    "exit_codes": after["exit_codes"],
                },
            }
        )

    report = {
        "artifact": "bc_province_allocation_comparison_v1",
        "supply_note": (
            "the supply denominator is the tile's own sustainable supply, measured "
            "from its compiled dataset; it does not depend on the allocation, so the "
            "two columns are directly comparable"
        ),
        "area_share": summarize([area_rows[slug] for slug in slugs], supply),
        "productivity_weighted": summarize([pw_rows[slug] for slug in slugs], supply),
        "per_tile": per_tile,
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_tile"}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CompareError as error:
        print(f"COMPARE FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
