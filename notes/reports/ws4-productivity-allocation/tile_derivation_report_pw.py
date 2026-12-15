#!/usr/bin/env python3
"""Write the ``derivation_report.json`` that ``verdict_derived.py`` consumes.

This is the proven ``/tmp/opencode/bc_province/tile_derivation_report.py`` with
the basis key changed to the productivity-weighted one; every check it performs
is unchanged.  It runs AFTER the lane, because the standing yield it reports comes
from the lane's own seed replay of the compiled dataset.

Read-only against every source.  Writes only under the tile's scratch directory.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

BASIS_KEY = "envelope_bc_productivity"
YEARS = 200
PERIOD_YEARS = 10


class DerivationReportError(RuntimeError):
    """Raised when the verdict's derivation input cannot be assembled."""


def build(scratch: Path, run_id: str) -> dict[str, Any]:
    derived = json.loads((scratch / f"derivation_{BASIS_KEY}.json").read_text())
    node_id = derived["node_id"]
    target = float(derived["result"]["target_m3_per_year"])
    period_total = float(derived["result"]["period_total_m3"])
    profile_total = float(derived["result"]["profile_total_m3"])
    if abs(period_total - target * PERIOD_YEARS) > 1e-6:
        raise DerivationReportError("period total is not target x period width")
    if abs(profile_total - target * YEARS) > 1e-6:
        raise DerivationReportError("profile total is not target x horizon")

    placeholder = derived["placeholder"]
    ratio = target / placeholder["value_m3_per_year"]

    seed_path = scratch / "lanes" / BASIS_KEY / run_id / "seed.summary.json"
    if not seed_path.is_file():
        raise DerivationReportError(f"missing the lane's seed summary: {seed_path}")
    seed = json.loads(seed_path.read_text())
    fragments_report = json.loads((scratch / "fragments_report.json").read_text())
    managed_ha = float(fragments_report["split"]["managed_contributing_ha"])
    standing_m3 = float(seed["initial_managed_standing_m3"])
    yield_m3_per_ha = standing_m3 / managed_ha
    if yield_m3_per_ha <= 0.0:
        raise DerivationReportError(f"non-positive standing yield: {yield_m3_per_ha}")
    numerator_ha = float(derived["numerator"]["tile_harvestable_ha"])
    turnover_years = numerator_ha / (target / yield_m3_per_ha)

    entry = {
        "key": BASIS_KEY,
        "label": derived["label"],
        "basis": derived["basis"],
        "target_m3_per_year": target,
        "period_total_m3": period_total,
        "profile_total_m3": profile_total,
        "profile_path": derived["outputs"]["profile"],
        "targets_path": derived["outputs"]["targets"],
        "ratio_to_placeholder": ratio,
        "placeholder": placeholder,
        "area_turnover_years_assuming_bc_harvest_yield": turnover_years,
        "area_turnover_note": (
            "the tile's implied rotation at its own allocated target: the tile's "
            "harvestable basis (envelope x the jurisdiction share, per TSA piece) "
            "divided by (target / standing volume per harvestable hectare). The yield "
            "is the tile's own initial managed standing stock over its managed "
            f"contributing area, {yield_m3_per_ha:.6f} m3/ha, taken from the lane's "
            "seed replay of the compiled dataset"
        ),
        "standing_yield_m3_per_ha": yield_m3_per_ha,
        "is_published_base_case": False,
        "is_aac": False,
        "is_supply_estimate": False,
        "numerator_ha": numerator_ha,
        "denominator_ha": numerator_ha,
        "tile_share_of_denominator": 1.0,
        "aac_m3_per_year": float(
            derived["pieces"][sorted(derived["pieces"])[0]]["aac_m3_per_year"]
        ),
        "aac_citation": derived["pieces"][sorted(derived["pieces"])[0]]["aac_citation"],
        "aac_effective_date": derived["pieces"][sorted(derived["pieces"])[0]][
            "aac_effective_date"
        ],
        "pieces": derived["pieces"],
        "harvestable_share": derived["share"],
        "caveats": derived["caveats"],
    }

    report = {
        "faib_licence": (
            "NOT APPLICABLE: this lane reads no FAIB surface. Each TSA's harvestable "
            "share numerator is that TSA's FAIB published THLB, read from "
            "/tmp/opencode/bc_scale/report.json task3_shares; its denominator is the "
            "national envelope measured over the same TSA on the resolved built "
            "basis this run allocates on."
        ),
        "derivations": [entry],
    }
    (scratch / "derivation_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return entry


def main() -> int:
    if len(sys.argv) != 3:
        raise DerivationReportError(
            "usage: tile_derivation_report_pw.py <scratch-dir> <run-id>"
        )
    entry = build(Path(sys.argv[1]), sys.argv[2])
    print(
        json.dumps(
            {
                "key": entry["key"],
                "target_m3_per_year": entry["target_m3_per_year"],
                "standing_yield_m3_per_ha": entry["standing_yield_m3_per_ha"],
                "area_turnover_years": entry[
                    "area_turnover_years_assuming_bc_harvest_yield"
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DerivationReportError as error:
        print(f"DERIVATION REPORT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
