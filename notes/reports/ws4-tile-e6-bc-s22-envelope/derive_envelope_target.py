#!/usr/bin/env python3
"""Derive the tile's harvest target as a share of the TSA's published AAC.

    tile_target = TSA_AAC x (tile_harvestable_ha / TSA_harvestable_ha)

where

    tile_harvestable_ha = tile_envelope_ha x share
    TSA_harvestable_ha  = the published THLB, 168,501 ha
    share               = TSA_harvestable_ha / TSA_envelope_ha

The share CANCELS in this ratio: the target is the published AAC allocated by
the tile's share of the TSA's ENVELOPE, not by any harvestability pattern inside
the TSA.  That is stated here rather than implied, because the harvestable share
does no work in the allocation at all.

The result is a share of a TSA figure.  It is NOT an AAC and NOT a published
base case, and every artifact it writes is labelled that way.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

SCRATCH = Path("/tmp/opencode/tsa13-tile-envelope")
PROVEN_TILE_DIR = Path("/tmp/opencode/tsa13-tile-bc")
BASIS_KEY = "envelope_tsa13_share"

sys.path.insert(0, str(PROVEN_TILE_DIR))
sys.path.insert(0, str(SCRATCH))
import derive_tsa13_target as proven_target  # noqa: E402  - read_aac, the cited AAC row
import harvestable_share as share_module  # noqa: E402

YEARS = 200
PERIOD_YEARS = 10
ACCOUNT = "product.HarvestedVolume.managed.Total.CC"

#: The FAIB-THLB-based build of the SAME tile, which this lane is compared
#: against.  The comparison is the validation: the national envelope plus a
#: jurisdiction share should reproduce the published land base.
FAIB_LANE_REPORT = PROVEN_TILE_DIR / "fragments_report.json"

BASIS = "national envelope with TSA 13 jurisdiction-supplied harvestable share"


class TargetError(RuntimeError):
    """Raised when the target cannot be derived from the stated inputs."""


def faib_managed_contributing_ha() -> tuple[float, str]:
    """Return the FAIB lane's managed contributing area for the same tile."""
    if not FAIB_LANE_REPORT.is_file():
        raise TargetError(f"missing the FAIB lane's report: {FAIB_LANE_REPORT}")
    lines = FAIB_LANE_REPORT.read_text(encoding="utf-8").splitlines()
    report = json.loads("\n".join(lines))
    value = float(report["split"]["managed_contributing_ha"])
    hits = [
        number
        for number, line in enumerate(lines, start=1)
        if line.strip().startswith('"managed_contributing_ha":')
    ]
    if len(hits) != 1:
        raise TargetError(
            f"{FAIB_LANE_REPORT}: expected one managed_contributing_ha line, "
            f"found {len(hits)}"
        )
    return value, f"{FAIB_LANE_REPORT}:{hits[0]}"


def main() -> int:
    landbase = json.loads((SCRATCH / "envelope_landbase_report.json").read_text())
    fragments_report = json.loads((SCRATCH / "fragments_report.json").read_text())
    node_id = landbase["node_id"]
    share = share_module.harvestable_share()

    tile_envelope_ha = float(landbase["tile"]["envelope_ha"])
    if tile_envelope_ha <= 0.0:
        raise TargetError(f"non-positive tile envelope: {tile_envelope_ha!r}")
    if landbase["land_base"]["is_thlb"] or landbase["land_base"]["is_harvestable_area"]:
        raise TargetError("the land-base report claims the envelope is a THLB")

    tile_harvestable_ha = tile_envelope_ha * share.share
    if not np.isfinite(tile_harvestable_ha) or tile_harvestable_ha <= 0.0:
        raise TargetError(
            f"tile harvestable area is not a positive finite number: "
            f"{tile_harvestable_ha!r}"
        )

    aac = proven_target.read_aac(share.tsa_code)
    target = aac["aac_m3_per_year"] * (tile_harvestable_ha / share.published_thlb_ha)
    if not np.isfinite(target) or target <= 0.0:
        raise TargetError(f"derived target is not a positive finite number: {target}")

    # The share must cancel exactly, or the two forms of the allocation disagree
    # and the stated formula is not the one that was computed.
    cancelled = aac["aac_m3_per_year"] * (tile_envelope_ha / share.tsa_envelope_ha)
    if abs(cancelled - target) > 1e-6:
        raise TargetError(
            f"the share does not cancel: {target!r} vs {cancelled!r}"
        )

    aac_age_years = (
        date(2026, 12, 14) - date.fromisoformat(aac["effective_date"])
    ).days / 365.25

    note = (
        "TSA 13 (Kootenay Lake) published AAC allocated to the tile by its share of "
        "the national forest envelope; the harvestable share is a "
        "jurisdiction-supplied input and cancels in the allocation; NOT an AAC and "
        "NOT a published base case"
    )

    profile_path = SCRATCH / f"profile_{BASIS_KEY}.csv"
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
    targets_path = SCRATCH / f"targets_{BASIS_KEY}.yaml"
    targets_path.write_text(json.dumps(targets, indent=2) + "\n", encoding="utf-8")

    faib_ha, faib_citation = faib_managed_contributing_ha()
    model_managed_ha = float(fragments_report["split"]["managed_contributing_ha"])
    envelope_native_ha = float(landbase["tile"]["envelope_native_ha"])

    report = {
        "node_id": node_id,
        "tsa_code": share.tsa_code,
        "tsa_name": aac["tsa_name"],
        "basis_key": BASIS_KEY,
        "basis": BASIS,
        "formula": (
            "tile_target = TSA_AAC x (tile_harvestable_ha / TSA_harvestable_ha); "
            "tile_harvestable_ha = tile_envelope_ha x share; the share cancels"
        ),
        "is_published_base_case": False,
        "is_aac": False,
        "label": note,
        "share": {
            "is_jurisdiction_supplied_input": True,
            "is_derived_from_the_envelope": False,
            "value": share.share,
            "formula": "published THLB / TSA envelope",
            "published_thlb_ha": share.published_thlb_ha,
            "published_thlb_citation": share.thlb_citation,
            "tsa_envelope_ha": share.tsa_envelope_ha,
            "tsa_envelope_citation": share.envelope_citation,
            "uniformity_caveat": (
                "one share is applied uniformly across the whole TSA, so the spatial "
                "pattern of harvestability inside the TSA is not represented"
            ),
        },
        "numerator": {
            "what": "tile envelope x the jurisdiction share",
            "tile_envelope_ha": tile_envelope_ha,
            "tile_envelope_measured_by": "build_envelope_landbase.py",
            "tile_envelope_equal_area_crs": landbase["land_base"]["equal_area_crs"],
            "tile_harvestable_ha": tile_harvestable_ha,
            "tile_envelope_native_ha": envelope_native_ha,
            "tile_harvestable_native_ha": envelope_native_ha * share.share,
            "model_managed_contributing_ha": model_managed_ha,
            "model_managed_note": (
                "the ws4 instance can only harvest from the committed forest "
                "fragments, so its managed contributing area is the envelope on "
                "that universe x the share; the target's numerator is the tile "
                "envelope over every treed pixel, which is the basis the TSA "
                "denominator is measured on"
            ),
            "model_minus_target_basis_ha": model_managed_ha - tile_harvestable_ha,
        },
        "denominator": {
            "what": "TSA 13 harvestable area, i.e. BC's published THLB",
            "value_ha": share.published_thlb_ha,
            "citation": share.thlb_citation,
            "is_thlb": True,
        },
        "aac": {
            **aac,
            "age_years": round(aac_age_years, 3),
            "vintage_caveat": (
                "the AAC in force is a 2024 determination; the 2024 rationale is the "
                "document both the AAC and the published THLB come from"
            ),
        },
        "result": {
            "tile_share_of_tsa_envelope": tile_envelope_ha / share.tsa_envelope_ha,
            "tile_share_of_tsa_harvestable": (
                tile_harvestable_ha / share.published_thlb_ha
            ),
            "shares_are_equal": True,
            "target_m3_per_year": target,
            "period_total_m3": period_total,
            "profile_total_m3": target * YEARS,
            "periods": periods,
            "target_account": ACCOUNT,
        },
        "comparison_to_faib_lane": {
            "what": (
                "the same tile built on the FAIB THLB, whose managed contributing "
                "area is the published land base measured directly"
            ),
            "faib_managed_contributing_ha": faib_ha,
            "faib_citation": faib_citation,
            "envelope_times_share_ha": tile_harvestable_ha,
            "difference_ha": tile_harvestable_ha - faib_ha,
            "difference_rel": tile_harvestable_ha / faib_ha - 1.0,
            "note": (
                "the envelope figure is an equal-area per-pixel shoelace and the "
                "FAIB figure is native 0.09 ha/pixel x thlb_fact, so the two also "
                "differ by the area convention; the native-convention envelope x "
                "share is reported alongside"
            ),
            "envelope_times_share_native_ha": envelope_native_ha * share.share,
        },
        "caveats": [
            "The tile's number is a share of a TSA figure, not an AAC and not a "
            "published base case.",
            "The envelope is NOT a THLB and NOT harvestable area; the harvestable "
            "figure is envelope x a jurisdiction-supplied share.",
            "One share is applied uniformly across the whole TSA, so the spatial "
            "pattern of harvestability inside the TSA is not represented.",
            "The harvestable share comes from BC's published THLB, which is exactly "
            "the input that does not exist for the other twelve jurisdictions.",
            "The AAC carries a partition: no more than 25,300 m3 of the 550,000 m3 "
            "may be harvested from the portion of the THLB that is old "
            "(13ts_ra_2024.txt:1574-1588). The tile target is an unpartitioned "
            "share and does not reproduce that partition.",
        ],
        "outputs": {
            "profile": str(profile_path),
            "targets": str(targets_path),
        },
    }
    (SCRATCH / f"derivation_{BASIS_KEY}.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (TargetError, share_module.ShareError) as error:
        print(f"TARGET FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
