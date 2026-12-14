#!/usr/bin/env python3
"""Shares, sanity checks and the audit table for the four measured units.

Reads the measurement artifacts written by measure_unit.py and
measure_gap_envelope.py and the BC six-TSA summary, and writes
/tmp/opencode/nonbc_landbase/report.json.  Nothing here measures anything: it
only divides published hectares by measured envelope hectares and checks the
two constraints that caught the earlier errors.

The envelope is NOT a THLB and NOT harvestable area.  It is the national
forest envelope (SCANFI treed minus CPCAD minus Map of Forest Management
classes 20/31/32/33/40/50) inside the unit polygon.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

OUT_DIR = Path("/tmp/opencode/nonbc_landbase")
RESULTS_DIR = OUT_DIR / "results"
BC_SUMMARY = Path("/tmp/opencode/tsa6_bias/summary.json")
ONTARIO_FRI_SUMMARY = OUT_DIR / "docs/on_fri_summary_fmudetails.csv"


def ontario_open_data_areas() -> dict[str, dict[str, float]]:
    """GIS_Ha and CFHa per Ontario management unit, from the open FRI summary.

    CFHa is the only per-unit area in Ontario's open data that looks like a land
    base.  Its definition is not given in the published data dictionary, so it is
    carried here as an alternative numerator to be tested, never as the answer.
    """
    if not ONTARIO_FRI_SUMMARY.is_file():
        return {}
    rows = list(csv.DictReader(ONTARIO_FRI_SUMMARY.open()))
    return {
        str(row["muno"]): {
            "GIS_Ha": float(row["GIS_Ha"]),
            "CFHa": float(row["CFHa"]),
        }
        for row in rows
    }


def load(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text())


def bc_reciprocals() -> dict[str, float]:
    """BC's measured envelope/THLB ratios, inverted to THLB/envelope."""
    summary = load(BC_SUMMARY)
    if summary is None:
        return {}
    return {
        record["name"]: 1.0 / record["managed_over_published_thlb"]
        for record in summary["per_tsa"].values()
    }


def gap_envelope_ha(gap: dict[str, Any] | None) -> float:
    """Envelope hectares in the part of the unit the tile model does not reach.

    An empty gap result is a valid state, not a missing measurement: the tile
    model covers the whole unit, so there is nothing outside it to measure and
    the gap is zero.  A gap that reports parts but carries no envelope is a
    broken artifact and must never be read as zero.
    """
    if gap is None:
        return 0.0
    result = gap["result"]
    if not result:
        return 0.0
    if "envelope_ha" not in result:
        raise SystemExit(
            f"gap artifact for {gap.get('unit')} reports {gap.get('parts')} parts "
            "but carries no envelope_ha"
        )
    return float(result["envelope_ha"])


def unit_report(key: str) -> dict[str, Any]:
    payload = load(RESULTS_DIR / f"{key}.json")
    if payload is None:
        raise SystemExit(f"missing measurement for {key}")
    gap = load(OUT_DIR / f"gap_{key}.json")
    whole = load(OUT_DIR / f"whole_{key}.json")

    totals = payload["totals"]
    published = payload["published"]
    envelope_tile = totals["envelope_ha"]
    gap_envelope = gap_envelope_ha(gap)
    envelope_tile_plus_gap = envelope_tile + gap_envelope
    # The direct whole-polygon measurement covers 100% of the unit polygon by
    # construction, so it is the denominator.  The tile-model sum (plus the
    # measured gap, where the tile model does not reach) is the cross-check that
    # the national footprint reproduces it.
    envelope_full = (
        float(whole["result"]["envelope_ha"]) if whole else envelope_tile_plus_gap
    )
    land_base = published["chosen_ha"]
    share_tile = land_base / envelope_tile if envelope_tile else float("nan")
    share_full = land_base / envelope_full if envelope_full else float("nan")

    report = {
        "key": key,
        "unit_name": payload["unit_name"],
        "jurisdiction": payload["jurisdiction"],
        "land_base_ha": land_base,
        "land_base_label": published["chosen_label"],
        "land_base_source": published["chosen_source"],
        "envelope_ha_tile_model": envelope_tile,
        "envelope_ha_coverage_gap": gap_envelope,
        "envelope_ha_tile_plus_gap": envelope_tile_plus_gap,
        "envelope_ha_full_unit": envelope_full,
        "envelope_ha_full_unit_method": (
            "direct whole-polygon measurement in one window"
            if whole
            else "tile-model sum plus measured coverage gap"
        ),
        "coverage_of_unit_polygon": payload["coverage_of_unit_polygon"],
        "share_tile_model": share_tile,
        "share_full_unit": share_full,
        "land_base_within_envelope": land_base <= envelope_full,
        "treed_ha": totals["treed_ha"],
        "excluded_ha": totals["excluded_ha"],
        "unit_area_ha_equal_area": payload["boundary"]["unit_area_ha_equal_area"],
        "tiles_measured": totals["tiles_measured"],
        "reuse_check": payload["reuse_check"],
        "other_published_figures": published["other_figures"],
        "alternative_shares": {},
    }
    for label, value in published["other_figures"].items():
        if not isinstance(value, (int, float)):
            continue
        if value <= 0:
            continue
        report["alternative_shares"][label] = {
            "ha": float(value),
            "share_over_full_envelope": float(value) / envelope_full,
            "exceeds_envelope": float(value) > envelope_full,
        }
    open_areas = ontario_open_data_areas().get(str(payload["unit_code"]))
    if open_areas is not None:
        report["ontario_open_data_areas"] = {
            name: {
                "ha": value,
                "share_over_full_envelope": value / envelope_full,
                "exceeds_envelope": value > envelope_full,
            }
            for name, value in open_areas.items()
        }
    if whole is not None:
        report["whole_unit_crosscheck"] = {
            "envelope_ha_whole_window": whole["result"]["envelope_ha"],
            "rel_diff_vs_tile_plus_gap": (
                whole["result"]["envelope_ha"] - envelope_tile_plus_gap
            )
            / envelope_tile_plus_gap,
        }
    return report


def main() -> int:
    keys = ("ON-644", "ON-490", "MB-801", "MB-67")
    units = {key: unit_report(key) for key in keys}
    reciprocals = bc_reciprocals()
    report = {
        "artifact": "nonbc_harvestable_share_probe",
        "definition": (
            "share = published land base available for timber production (or the "
            "closest published analogue) / national forest envelope inside the unit "
            "polygon.  The envelope is not a THLB and not harvestable area."
        ),
        "units": units,
        "bc_reciprocal_shares_thlb_over_envelope": reciprocals,
        "bc_range": (
            [min(reciprocals.values()), max(reciprocals.values())]
            if reciprocals
            else None
        ),
        "all_land_bases_within_envelope": all(
            unit["land_base_within_envelope"] for unit in units.values()
        ),
    }
    path = OUT_DIR / "report.json"
    path.write_text(json.dumps(report, indent=1, sort_keys=True))

    print(f"{'unit':10s} {'land base ha':>14s} {'envelope ha':>14s} {'share':>8s}")
    for key, unit in units.items():
        print(
            f"{key:10s} {unit['land_base_ha']:>14,.0f} "
            f"{unit['envelope_ha_full_unit']:>14,.0f} {unit['share_full_unit']:>8.4f}"
        )
    print("\nBC THLB/envelope reciprocals:", json.dumps(reciprocals, indent=1))
    print("\nall land bases within envelope:", report["all_land_bases_within_envelope"])
    for key, unit in units.items():
        if "whole_unit_crosscheck" in unit:
            print(
                f"{key} whole-window cross-check rel diff "
                f"{unit['whole_unit_crosscheck']['rel_diff_vs_tile_plus_gap']:.3e}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
