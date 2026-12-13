#!/usr/bin/env python3
"""Write the base-case profile CSV and the targets YAML for the tile lane.

PROVENANCE — read this before using the numbers.

No published 200-year base-case harvest profile exists for this tile or for the
national tiled-30m pilot. The tile's own ``schedules/cc_10pct.csv`` is a
deterministic year-zero systematic sample of 10% of eligible BLOCK COUNT
(``build_scanfi_estate_pilot.build_schedule``), not a volume profile.

The only stated harvest quantity attached to this node is the RSYC-allocated
node harvest in
``data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv``
(``harvest_m3``, ``area_basis = rsyc_allocated_area_proportional_to_geometric_subcell_area``,
``evidence_label = model_estimate``).

This script holds that scalar FLAT for 200 years to produce the 200 annual rows
the portal scheduler needs. Holding a stated scalar flat is a modelling
assumption, not a published base case and not an AAC. The profile is labelled
as such in the CSV and in the targets notes.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
SUPPLY_NODES = (
    REPO_ROOT
    / "data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv"
)
SCRATCH = Path("/tmp/opencode/scanfi-tile-cpcad")
DEFAULT_NODE_ID = "I17|MB|S31"

YEARS = 200
PERIOD_YEARS = 10
ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
PROFILE_NOTE = (
    "RSYC-allocated node harvest held flat; NOT a published base case and NOT an AAC"
)


class ProfileError(RuntimeError):
    """Raised when the stated-source profile cannot be built."""


def main() -> int:
    node_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_NODE_ID
    with SUPPLY_NODES.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row["node_id"] == node_id]
    if len(rows) != 1:
        raise ProfileError(f"expected one row for {node_id}, found {len(rows)}")
    node = rows[0]
    annual_m3 = float(node["harvest_m3"])
    if annual_m3 <= 0.0:
        raise ProfileError(f"non-positive harvest_m3 for {node_id}: {annual_m3}")

    SCRATCH.mkdir(parents=True, exist_ok=True)
    profile_path = SCRATCH / "profile.csv"
    with profile_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["offset", "annual_m3"])
        for offset in range(YEARS):
            writer.writerow([offset, repr(annual_m3)])

    periods = YEARS // PERIOD_YEARS
    period_total = annual_m3 * PERIOD_YEARS
    targets = {
        "targets": [
            {
                "account": ACCOUNT,
                "period": period,
                "year": period * PERIOD_YEARS,
                "period_width": PERIOD_YEARS,
                "flow": "",
                "minimum": period_total,
                "maximum": None,
                "min_weight": 1.0,
                "max_weight": 1.0,
                "normalization": "none",
                "priority": 1,
                "active": True,
                "notes": PROFILE_NOTE,
            }
            for period in range(1, periods + 1)
        ]
    }
    (SCRATCH / "targets.yaml").write_text(
        json.dumps(targets, indent=2) + "\n", encoding="utf-8"
    )

    report = {
        "node_id": node_id,
        "profile_path": str(profile_path),
        "targets_path": str(SCRATCH / "targets.yaml"),
        "stated_source": str(SUPPLY_NODES.relative_to(REPO_ROOT)),
        "stated_source_column": "harvest_m3",
        "stated_source_value_m3_per_year": annual_m3,
        "stated_source_area_basis": node["area_basis"],
        "stated_source_evidence_label": node["evidence_label"],
        "is_published_base_case": False,
        "is_aac": False,
        "derivation": (
            "stated RSYC-allocated node harvest held flat for 200 years; "
            "a modelling assumption used only to exercise the lane"
        ),
        "annual_rows": YEARS,
        "periods": periods,
        "period_total_m3": period_total,
        "profile_total_m3": annual_m3 * YEARS,
        "target_account": ACCOUNT,
    }
    (SCRATCH / "profile_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProfileError as error:
        print(f"PROFILE FAILED: {error}")
        raise SystemExit(1)
