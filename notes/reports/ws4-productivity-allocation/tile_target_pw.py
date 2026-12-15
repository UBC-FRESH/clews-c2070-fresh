#!/usr/bin/env python3
"""Derive one tile's productivity-weighted target as its allocation of the AACs.

    tile_target = sum over the tile's TSA pieces of
                  AAC_TSA x (piece_supply / TSA_supply)

where the supply is the long-run regulated yield of the tile's own managed
development types, measured from the committed tile dataset by
``extract_tile_supply.py`` and allocated by ``allocate_pw.py``.

The result is a share of published TSA figures.  It is NOT an AAC, NOT a
published base case and NOT a supply estimate, and every artifact this script
writes is labelled that way.

Read-only against every source.  Writes only under the tile's scratch directory.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

PROVINCE_DIR = Path("/tmp/opencode/bc_province")
ALLOCATION = Path("/tmp/opencode/pw/allocation_pw.json")
SUPPLY_NODES = Path(
    "/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/"
    "national/facilities/supply_node_50km_v1/supply_nodes_50km.csv"
)

BASIS_KEY = "envelope_bc_productivity"
YEARS = 200
PERIOD_YEARS = 10
ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
BASIS = (
    "national envelope with per-TSA jurisdiction-supplied harvestable shares, "
    "allocated by each tile's sustainable supply"
)
#: The share cancels to within float round-off over a multi-million-hectare
#: denominator; anything larger means the two forms of the allocation disagree.
CANCEL_ABS_TOLERANCE_M3 = 1e-6


class TargetError(RuntimeError):
    """Raised when the target cannot be derived from the stated inputs."""


def placeholder_m3_per_year(node_id: str) -> dict[str, Any]:
    """Return the RSYC-allocated node harvest used as an independent comparator."""
    with SUPPLY_NODES.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row["node_id"] == node_id]
    if len(rows) != 1:
        raise TargetError(f"expected one supply node row for {node_id}")
    row = rows[0]
    return {
        "value_m3_per_year": float(row["harvest_m3"]),
        "area_basis": row["area_basis"],
        "evidence_label": row["evidence_label"],
        "source": str(SUPPLY_NODES),
    }


def build(scratch: Path, slug: str) -> dict[str, Any]:
    """Derive and write one tile's profile, targets and derivation record."""
    if not ALLOCATION.is_file():
        raise TargetError(f"missing the allocation: {ALLOCATION}; run allocate_pw.py")
    allocation = json.loads(ALLOCATION.read_text())
    per_tsa = allocation["per_tsa"]
    tile_row = next((row for row in allocation["tiles"] if row["slug"] == slug), None)
    if tile_row is None:
        raise TargetError(f"{slug}: no row in the allocation")

    landbase = json.loads((scratch / "envelope_landbase_report.json").read_text())
    fragments_report = json.loads((scratch / "fragments_report.json").read_text())
    node_id = landbase["node_id"]
    if landbase["land_base"]["is_thlb"] or landbase["land_base"]["is_harvestable_area"]:
        raise TargetError("the land-base report claims the envelope is a THLB")

    tile_envelope_ha = float(landbase["tile"]["envelope_ha"])
    if tile_envelope_ha <= 0.0:
        raise TargetError(f"non-positive tile envelope: {tile_envelope_ha!r}")

    pieces_out: dict[str, Any] = {}
    target = 0.0
    tile_harvestable_ha = 0.0
    tile_supply = 0.0
    for code, piece in sorted(tile_row["pieces"].items()):
        tsa = per_tsa[code]
        piece_supply = float(piece["piece_supply_m3_per_year"])
        piece_target = float(piece["target_m3_per_year"])
        recomputed = float(tsa["aac_m3_per_year"]) * piece_supply / float(
            tsa["tsa_supply_m3_per_year"]
        )
        if abs(recomputed - piece_target) > CANCEL_ABS_TOLERANCE_M3:
            raise TargetError(
                f"{slug}/{code}: the supply share does not reproduce the target: "
                f"{piece_target!r} vs {recomputed!r}"
            )
        target += piece_target
        tile_harvestable_ha += float(piece["piece_harvestable_ha"])
        tile_supply += piece_supply
        pieces_out[code] = {
            "tsa_name": tsa["tsa_name"],
            "region": tsa["region"],
            "aac_m3_per_year": tsa["aac_m3_per_year"],
            "aac_citation": tsa["aac_citation"],
            "aac_effective_date": tsa["aac_effective_date"],
            "share": tsa["share"],
            "share_citation": tsa["share_citation"],
            "published_thlb_ha": tsa["published_thlb_ha"],
            "published_thlb_citation": tsa["published_thlb_citation"],
            "piece_envelope_ha": float(piece["piece_envelope_ha"]),
            "piece_harvestable_ha": float(piece["piece_harvestable_ha"]),
            "piece_managed_contributing_ha": float(
                piece["piece_managed_contributing_ha"]
            ),
            "piece_supply_m3_per_year": piece_supply,
            "tsa_supply_m3_per_year": float(tsa["tsa_supply_m3_per_year"]),
            "piece_share_of_tsa_supply": float(piece["piece_share_of_tsa_supply"]),
            "tsa_implied_harvest_fraction": float(tsa["implied_harvest_fraction"]),
            "target_m3_per_year": piece_target,
            "area_share_target_m3_per_year": float(
                piece["area_share_target_m3_per_year"]
            ),
            "model_managed_contributing_ha": float(
                fragments_report["per_tsa_built"][code]["managed_contributing_ha"]
            ),
        }

    if not np.isfinite(target) or target <= 0.0:
        raise TargetError(f"derived target is not a positive finite number: {target!r}")
    if abs(target - float(tile_row["tile_target_m3_per_year"])) > CANCEL_ABS_TOLERANCE_M3:
        raise TargetError(
            f"{slug}: the derived target {target!r} does not reproduce the "
            f"allocation's {tile_row['tile_target_m3_per_year']!r}"
        )

    note = (
        f"BC published per-TSA allowable annual cuts allocated to tile {slug} by its "
        "share of its TSA's sustainable supply; NOT an AAC, NOT a published base "
        "case and NOT a supply estimate"
    )

    profile_path = scratch / f"profile_{BASIS_KEY}.csv"
    with profile_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["offset", "annual_m3"])
        for offset in range(YEARS):
            writer.writerow([offset, repr(target)])

    periods = YEARS // PERIOD_YEARS
    period_total = target * PERIOD_YEARS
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
                "notes": note,
            }
            for period in range(1, periods + 1)
        ]
    }
    targets_path = scratch / f"targets_{BASIS_KEY}.yaml"
    targets_path.write_text(json.dumps(targets, indent=2) + "\n", encoding="utf-8")

    model_managed_ha = float(fragments_report["split"]["managed_contributing_ha"])
    envelope_native_ha = float(landbase["tile"]["envelope_native_ha"])
    placeholder = placeholder_m3_per_year(node_id)

    report = {
        "node_id": node_id,
        "slug": slug,
        "basis_key": BASIS_KEY,
        "basis": BASIS,
        "formula": (
            "tile_target = sum over the tile's TSA pieces of AAC_TSA x "
            "(piece_supply / TSA_supply); piece_supply = sum over managed "
            "development types of (area_dt / rotation_dt) x V_dt(rotation_dt)"
        ),
        "is_published_base_case": False,
        "is_aac": False,
        "is_supply_estimate": False,
        "label": note,
        "share": {
            "is_jurisdiction_supplied_input": True,
            "is_derived_from_the_envelope": False,
            "formula": "FAIB published THLB for the TSA / that TSA's envelope",
            "uniformity_caveat": (
                "one share is applied uniformly across each whole TSA, so the spatial "
                "pattern of harvestability inside the TSA is not represented"
            ),
        },
        "pieces": pieces_out,
        "numerator": {
            "what": "tile envelope x the jurisdiction share, per TSA piece",
            "tile_envelope_ha": tile_envelope_ha,
            "tile_envelope_measured_by": "tile_landbase.py",
            "tile_envelope_equal_area_crs": landbase["land_base"]["equal_area_crs"],
            "tile_harvestable_ha": tile_harvestable_ha,
            "tile_envelope_native_ha": envelope_native_ha,
            "tile_harvestable_native_ha": envelope_native_ha
            * float(per_tsa[sorted(pieces_out)[0]]["share"]),
            "model_managed_contributing_ha": model_managed_ha,
            "model_managed_note": (
                "the ws4 instance can only harvest from the committed forest "
                "fragments, so its managed contributing area is the envelope on "
                "that universe x the share"
            ),
            "model_minus_target_basis_ha": model_managed_ha - tile_harvestable_ha,
        },
        "supply": {
            "what": (
                "the long-run regulated yield of the tile's own managed development "
                "types: sum over development types of (area / rotation) x V(rotation)"
            ),
            "tile_supply_m3_per_year": tile_supply,
            "minimum_harvest_age": allocation["minimum_harvest_age"],
            "rotation_note": (
                "the rotation of each development type is its curve's CMAI age "
                "floored at the declared minimum harvest age"
            ),
            "development_types": tile_row["development_types"],
        },
        "result": {
            "target_m3_per_year": target,
            "period_total_m3": period_total,
            "profile_total_m3": target * YEARS,
            "periods": periods,
            "years": YEARS,
            "target_account": ACCOUNT,
            "target_over_tile_supply": target / tile_supply if tile_supply > 0.0 else None,
            "area_share_target_m3_per_year": float(
                tile_row["area_share_target_m3_per_year"]
            ),
        },
        "placeholder": placeholder,
        "caveats": [
            "The tile's number is a share of published TSA figures, not an AAC and "
            "not a published base case.",
            "The envelope is NOT a THLB and NOT harvestable area; the harvestable "
            "figure is envelope x a jurisdiction-supplied share.",
            "One share is applied uniformly across each whole TSA, so the spatial "
            "pattern of harvestability inside the TSA is not represented; measured "
            "at Kootenay Lake the true per-tile share varies 8.06x within one TSA.",
            "The curves are RSYC national tile curves, not BC's VDYP curves, so the "
            "absolute level of the supply is suspect; the allocation needs only the "
            "relative productivity between tiles within a TSA to be right.",
            "The allocation is unpartitioned: an AAC partition (for example a limit "
            "on the volume from the old portion of a THLB) is not reproduced here.",
        ],
        "outputs": {
            "profile": str(profile_path),
            "targets": str(targets_path),
        },
    }
    (scratch / f"derivation_{BASIS_KEY}.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    if len(sys.argv) != 3:
        raise TargetError("usage: tile_target_pw.py <scratch-dir> <slug>")
    report = build(Path(sys.argv[1]), sys.argv[2])
    print(
        json.dumps(
            {
                "node_id": report["node_id"],
                "target_m3_per_year": report["result"]["target_m3_per_year"],
                "tile_supply_m3_per_year": report["supply"]["tile_supply_m3_per_year"],
                "pieces": sorted(report["pieces"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except TargetError as error:
        print(f"TARGET FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
