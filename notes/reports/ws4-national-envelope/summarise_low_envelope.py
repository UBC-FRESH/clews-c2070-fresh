#!/usr/bin/env python3
"""Derive the per-tile facts the national report cites that report.json omits.

report_national.py aggregates by province and latitude band; three claims in
REPORT.md are per-tile and would otherwise be unverifiable once the 8.8 MB
per-tile results/ directory is left uncommitted:

  * the collapse set - tiles whose envelope is under 5 % of their treed area;
  * the worst tile of the shapely.contains_xy disagreement sample;
  * the equal-area area of a nominal "50 km" subcell at its extremes.

This script reads only the checkpointed per-tile JSON written by
measure_national.py plus the committed tile summaries (for node latitude), and
writes low_envelope_summary.json.  Read-only against every source.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
OUT_DIR = Path("/tmp/opencode/national_envelope")
RESULTS_DIR = OUT_DIR / "results"
TILED_ROOT = REPO / "data/derived/ws4/tiled-30m"

COLLAPSE_THRESHOLD = 0.05
NEGLIGIBLE_ENVELOPE_HA = 100.0
NOMINAL_SUBCELL_HA = 250_000.0
WORST_TILE_COUNT = 10
# The two full subcells REPORT.md names when it describes the conformal defect:
# the YT subcell at 68.4 N and the only full NS subcell.
NAMED_SUBCELL_SLUGS = ("U6-YT-S21", "D32-NS-S12")


class SummaryError(RuntimeError):
    """Raised when a per-tile record cannot support a cited claim."""


def load_results() -> list[dict[str, Any]]:
    if not RESULTS_DIR.is_dir():
        raise SummaryError(f"{RESULTS_DIR}: no per-tile results directory")
    records = []
    for path in sorted(RESULTS_DIR.glob("*.json")):
        payload = json.loads(path.read_text())
        if payload.get("slug") != path.stem:
            continue
        records.append(payload)
    if not records:
        raise SummaryError(f"{RESULTS_DIR}: no per-tile records")
    return records


def node_latitude(slug: str) -> float:
    summary = json.loads((TILED_ROOT / slug / "inventory_summary.json").read_text())
    return float(summary["node"]["lat"])


def is_collapsed(record: dict[str, Any]) -> bool:
    treed_ha = float(record["treed_ha"])
    if treed_ha <= 0.0:
        return False
    return float(record["envelope_ha"]) / treed_ha < COLLAPSE_THRESHOLD


def is_full_subcell(record: dict[str, Any]) -> bool:
    committed = float(record["committed_subcell_geometry_area_ha"])
    return abs(committed - NOMINAL_SUBCELL_HA) < 1e-3


def collapsed_row(record: dict[str, Any]) -> dict[str, Any]:
    treed_ha = float(record["treed_ha"])
    envelope_ha = float(record["envelope_ha"])
    classes = record["mf_class_treed_ha"]
    return {
        "slug": record["slug"],
        "province": record["province"],
        "treed_ha": treed_ha,
        "envelope_ha": envelope_ha,
        "envelope_over_treed": envelope_ha / treed_ha,
        "class20_treed_ha": float(classes.get("20", 0.0)),
        "class50_treed_ha": float(classes.get("50", 0.0)),
        "class13_treed_ha": float(classes.get("13", 0.0)),
    }


def sum_field(rows: list[dict[str, Any]], field: str) -> float:
    return float(sum(row[field] for row in rows))


def collapse_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [collapsed_row(record) for record in records if is_collapsed(record)]
    by_province: dict[str, dict[str, Any]] = {}
    for row in rows:
        bucket = by_province.setdefault(
            row["province"], {"tiles": 0, "treed_ha": 0.0, "envelope_ha": 0.0}
        )
        bucket["tiles"] += 1
        bucket["treed_ha"] += row["treed_ha"]
        bucket["envelope_ha"] += row["envelope_ha"]

    negligible = sorted(
        (row for row in rows if row["envelope_ha"] < NEGLIGIBLE_ENVELOPE_HA),
        key=lambda row: -row["treed_ha"],
    )
    return {
        "threshold_envelope_over_treed": COLLAPSE_THRESHOLD,
        "tiles_total": len(records),
        "tiles_below_threshold": len(rows),
        "share_of_tiles": len(rows) / len(records),
        "treed_ha": sum_field(rows, "treed_ha"),
        "envelope_ha": sum_field(rows, "envelope_ha"),
        "class20_treed_ha": sum_field(rows, "class20_treed_ha"),
        "class50_treed_ha": sum_field(rows, "class50_treed_ha"),
        "class13_treed_ha": sum_field(rows, "class13_treed_ha"),
        "by_province": dict(sorted(by_province.items())),
        "worst_by_treed_ha": [
            {
                "slug": row["slug"],
                "treed_ha": row["treed_ha"],
                "envelope_ha": row["envelope_ha"],
            }
            for row in negligible[:WORST_TILE_COUNT]
        ],
        "tiles": rows,
    }


def contains_xy_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    worst = max(records, key=lambda record: int(record["contains_xy_disagree"]))
    return {
        "sample_total": int(sum(int(r["contains_xy_sample"]) for r in records)),
        "disagree_total": int(sum(int(r["contains_xy_disagree"]) for r in records)),
        "max_disagree_in_one_tile": int(worst["contains_xy_disagree"]),
        "max_disagree_slug": worst["slug"],
        "max_disagree_sample": int(worst["contains_xy_sample"]),
    }


def subcell_row(record: dict[str, Any]) -> dict[str, Any]:
    equal_area = float(record["subcell_area_ha_equal_area"])
    return {
        "slug": record["slug"],
        "province": record["province"],
        "lat": node_latitude(record["slug"]),
        "committed_subcell_geometry_area_ha": float(
            record["committed_subcell_geometry_area_ha"]
        ),
        "subcell_area_ha_equal_area": equal_area,
        "equal_area_over_conformal": equal_area
        / float(record["committed_subcell_geometry_area_ha"]),
    }


def named_subcell_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_slug = {record["slug"]: record for record in records}
    rows = []
    for slug in NAMED_SUBCELL_SLUGS:
        record = by_slug.get(slug)
        if record is None:
            raise SummaryError(f"{slug}: no per-tile record for a named subcell")
        if not is_full_subcell(record):
            raise SummaryError(f"{slug}: named subcell is not a full 250,000 ha subcell")
        rows.append(subcell_row(record))
    return rows


def subcell_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    full = [record for record in records if is_full_subcell(record)]
    if not full:
        raise SummaryError("no tile carries a full 250,000 ha committed subcell")
    rows = [subcell_row(record) for record in full]
    largest = max(rows, key=lambda row: row["subcell_area_ha_equal_area"])
    smallest = min(rows, key=lambda row: row["subcell_area_ha_equal_area"])
    return {
        "nominal_subcell_ha": NOMINAL_SUBCELL_HA,
        "full_subcell_tiles": len(rows),
        "largest": largest,
        "smallest": smallest,
        "named": named_subcell_rows(records),
    }


def main() -> int:
    records = load_results()
    payload = {
        "artifact": "national_envelope_low_envelope_summary_v1",
        "derived_from": str(RESULTS_DIR),
        "tiles": len(records),
        "collapse": collapse_summary(records),
        "contains_xy": contains_xy_summary(records),
        "subcell_equal_area": subcell_summary(records),
    }
    path = OUT_DIR / "low_envelope_summary.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True))
    print(f"wrote {path} from {len(records)} tiles")
    collapse = payload["collapse"]
    print(
        f"collapse tiles={collapse['tiles_below_threshold']} "
        f"treed={collapse['treed_ha'] / 1e6:.2f}M "
        f"envelope={collapse['envelope_ha'] / 1e6:.2f}M "
        f"class20={collapse['class20_treed_ha'] / 1e6:.2f}M "
        f"class50={collapse['class50_treed_ha'] / 1e6:.2f}M"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
