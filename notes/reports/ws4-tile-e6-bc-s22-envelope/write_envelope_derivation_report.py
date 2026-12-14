#!/usr/bin/env python3
"""Write the ``derivation_report.json`` that ``verdict_derived.py`` consumes.

``verdict_derived.py`` is the lane's fixed, hash-bound verdict: it reads a
derivations list keyed by basis and refuses to describe a run whose inputs do not
hash to what the run recorded.  This script builds that file from the derivation
this lane actually produced, so the verdict is bound to the numbers that were
derived rather than to a hand-written summary.

The placeholder comparator is the RSYC-allocated node harvest for the same tile,
an independent allocation (geometric subcell area, not the envelope).  It is
reported as a ratio only; it is not a target and not a published base case.

``verdict_derived.py`` is unchanged, so the report carries the key it reads,
``faib_licence``.  This lane reads no FAIB surface; the value says so.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRATCH = Path("/tmp/opencode/tsa13-tile-envelope")
PROVEN_TILE_DIR = Path("/tmp/opencode/tsa13-tile-bc")
BASIS_KEY = "envelope_tsa13_share"
YEARS = 200
PERIOD_YEARS = 10

sys.path.insert(0, str(PROVEN_TILE_DIR))
sys.path.insert(0, str(SCRATCH))
import write_derivation_report as proven_report  # noqa: E402


class DerivationReportError(RuntimeError):
    """Raised when the verdict's derivation input cannot be assembled."""


def main() -> int:
    derived = json.loads((SCRATCH / f"derivation_{BASIS_KEY}.json").read_text())
    node_id = derived["node_id"]
    target = float(derived["result"]["target_m3_per_year"])
    period_total = float(derived["result"]["period_total_m3"])
    profile_total = float(derived["result"]["profile_total_m3"])
    if abs(period_total - target * PERIOD_YEARS) > 1e-6:
        raise DerivationReportError("period total is not target x period width")
    if abs(profile_total - target * YEARS) > 1e-6:
        raise DerivationReportError("profile total is not target x horizon")

    placeholder = proven_report.placeholder_m3_per_year(node_id)
    ratio = target / placeholder["value_m3_per_year"]

    numerator_ha = float(derived["numerator"]["tile_harvestable_ha"])
    denominator_ha = float(derived["denominator"]["value_ha"])
    aac = float(derived["aac"]["aac_m3_per_year"])

    # Implied rotation of the TSA's harvestable land at its own AAC, using the
    # tile's own standing volume per harvestable hectare as the yield.  The
    # standing stock comes from the lane's seed, which replays the simulator's
    # rules on the compiled dataset.
    lane_dir = SCRATCH / "lanes" / BASIS_KEY
    run_ids = sorted(path.name for path in lane_dir.iterdir() if path.is_dir())
    if not run_ids:
        raise DerivationReportError(f"no lane run under {lane_dir}")
    seed = json.loads((lane_dir / run_ids[-1] / "seed.summary.json").read_text())
    fragments_report = json.loads((SCRATCH / "fragments_report.json").read_text())
    managed_ha = float(fragments_report["split"]["managed_contributing_ha"])
    standing_m3 = float(seed["initial_managed_standing_m3"])
    yield_m3_per_ha = standing_m3 / managed_ha
    if yield_m3_per_ha <= 0.0:
        raise DerivationReportError(f"non-positive standing yield: {yield_m3_per_ha}")
    turnover_years = denominator_ha / (aac / yield_m3_per_ha)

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
            "the TSA's implied rotation at its own AAC: the published THLB "
            "(the TSA's harvestable area) divided by (AAC / standing volume per "
            "harvestable hectare). The yield is the tile's own initial managed "
            "standing stock over its managed contributing area, "
            f"{yield_m3_per_ha:.6f} m3/ha, taken from the lane's seed replay of the "
            "compiled dataset"
        ),
        "standing_yield_m3_per_ha": yield_m3_per_ha,
        "is_published_base_case": False,
        "is_aac": False,
        "numerator_ha": numerator_ha,
        "denominator_ha": denominator_ha,
        "tile_share_of_denominator": numerator_ha / denominator_ha,
        "aac_m3_per_year": aac,
        "aac_citation": derived["aac"]["citation"],
        "aac_effective_date": derived["aac"]["effective_date"],
        "harvestable_share": derived["share"],
        "comparison_to_faib_lane": derived["comparison_to_faib_lane"],
        "caveats": derived["caveats"],
    }

    report = {
        "faib_licence": (
            "NOT APPLICABLE: this lane reads no FAIB surface. The harvestable "
            "share's numerator is BC's published THLB for TSA 13, stated in the "
            "2024 AAC rationale ("
            f"{derived['share']['published_thlb_citation']}); its denominator is "
            "the national envelope measured over the same TSA ("
            f"{derived['share']['tsa_envelope_citation']})."
        ),
        "derivations": [entry],
    }
    (SCRATCH / "derivation_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DerivationReportError as error:
        print(f"DERIVATION REPORT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
