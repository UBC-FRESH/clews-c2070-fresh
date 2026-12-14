#!/usr/bin/env python3
"""Aggregate the per-tile national envelope results into the jurisdiction report.

Reads only the checkpointed per-tile JSON written by measure_national.py plus
the committed tile summaries, and writes report.json + report.md under
/tmp/opencode/national_envelope.  Read-only against every source.
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import box

sys.path.insert(0, "/tmp/opencode/national_envelope")
import measure_national as mn  # noqa: E402

OUT_DIR = Path("/tmp/opencode/national_envelope")
RESULTS_DIR = OUT_DIR / "results"
FAILURES_DIR = OUT_DIR / "failures"
REPO_NFI = (
    Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
    / "data/raw/nfi/standard_reports/t1"
)

NORTHERN_JURISDICTIONS = ("YT", "NT", "NL", "QC", "MB", "ON", "SK", "AB")
LATITUDE_BANDS = (
    ("<50N", -90.0, 50.0),
    ("50-55N", 50.0, 55.0),
    ("55-60N", 55.0, 60.0),
    ("60-65N", 60.0, 65.0),
    ("65-70N", 65.0, 70.0),
    (">=70N", 70.0, 90.0),
)

SUM_FIELDS = (
    "treed_ha",
    "treed_native_ha",
    "tile_forest_ha",
    "tile_forest_native_ha",
    "cpcad_only_ha",
    "mf20_only_ha",
    "mf_other_only_ha",
    "both_ha",
    "excluded_ha",
    "envelope_ha",
    "cpcad_inside_ha",
    "mf_excluded_inside_ha",
    "class13_ha",
    "class13_treed_ha",
    "class11_ha",
    "class12_ha",
    "class11_treed_ha",
    "class12_treed_ha",
    "subcell_area_ha_equal_area",
    "subcell_area_ha_3978",
    "committed_subcell_geometry_area_ha",
    "inside_area_ha",
    "treed_pixels",
    "tile_forest_pixels",
    "inside_pixels",
    "window_pixels",
    "cpcad_features_in_window",
    "contains_xy_disagree",
    "contains_xy_sample",
    "mf_background_inside_ha",
    "mf_water_inside_ha",
)
COUNT_FIELDS = (
    "treed_pixels",
    "tile_forest_pixels",
    "inside_pixels",
    "window_pixels",
    "cpcad_features_in_window",
    "contains_xy_disagree",
    "contains_xy_sample",
)


def load_results() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    results = []
    for path in sorted(RESULTS_DIR.glob("*.json")):
        payload = json.loads(path.read_text())
        if payload.get("slug") == path.stem:
            results.append(payload)
    failures = []
    for path in sorted(FAILURES_DIR.glob("*.json")):
        failures.append(json.loads(path.read_text()))
    return results, failures


def node_latitude(slug: str) -> float:
    summary = json.loads(
        (mn.TILED_ROOT / slug / "inventory_summary.json").read_text()
    )
    return float(summary["node"]["lat"])


def empty_bucket() -> dict[str, Any]:
    bucket: dict[str, Any] = {field: 0.0 for field in SUM_FIELDS}
    bucket["tiles"] = 0
    bucket["mf_class_ha"] = defaultdict(float)
    bucket["mf_class_treed_ha"] = defaultdict(float)
    bucket["max_window_area_rel_diff"] = 0.0
    bucket["window_mismatch_tiles"] = []
    bucket["max_abs_partition_gap_ha"] = 0.0
    return bucket


def add(bucket: dict[str, Any], record: dict[str, Any]) -> None:
    bucket["tiles"] += 1
    for field in SUM_FIELDS:
        bucket[field] += float(record[field])
    for code, value in record["mf_class_ha"].items():
        bucket["mf_class_ha"][code] += float(value)
    for code, value in record["mf_class_treed_ha"].items():
        bucket["mf_class_treed_ha"][code] += float(value)
    bucket["max_window_area_rel_diff"] = max(
        bucket["max_window_area_rel_diff"], float(record["window_area_rel_diff"])
    )
    if not record["window_matches_builder"]:
        bucket["window_mismatch_tiles"].append(record["slug"])
    cells = (
        record["cpcad_only_ha"]
        + record["mf20_only_ha"]
        + record["mf_other_only_ha"]
        + record["both_ha"]
    )
    bucket["max_abs_partition_gap_ha"] = max(
        bucket["max_abs_partition_gap_ha"], abs(cells - record["excluded_ha"])
    )


def ratios(bucket: dict[str, Any]) -> dict[str, Any]:
    treed = bucket["treed_ha"]
    subcell = bucket["subcell_area_ha_equal_area"]
    return {
        "envelope_over_treed": bucket["envelope_ha"] / treed if treed else float("nan"),
        "envelope_over_subcell": (
            bucket["envelope_ha"] / subcell if subcell else float("nan")
        ),
        "treed_over_subcell": treed / subcell if subcell else float("nan"),
        "class13_over_treed": (
            bucket["class13_treed_ha"] / treed if treed else float("nan")
        ),
        "class13_over_classified": (
            bucket["class13_ha"]
            / (subcell - bucket["mf_background_inside_ha"] - bucket["mf_water_inside_ha"])
            if subcell
            else float("nan")
        ),
        "excluded_over_treed": (
            bucket["excluded_ha"] / treed if treed else float("nan")
        ),
    }


def gfw_coverage(by_province: dict[str, Any]) -> dict[str, Any]:
    """Where the GFW 2016 forest-tenure layer has polygons, by province."""
    if not mn.GFW_TENURES.is_file():
        return {"available": False}
    frame = gpd.read_file(mn.GFW_TENURES)
    provinces = gpd.read_file(mn.PROVINCE_GEOJSON).to_crs(frame.crs)
    out: dict[str, Any] = {
        "available": True,
        "crs": frame.crs.to_string()[:60],
        "features": int(len(frame)),
        "by_province": {},
    }
    for code, name in mn.PROVINCES.items():
        match = provinces[provinces["shapeName"].astype(str) == name]
        if match.empty:
            continue
        province = shapely.make_valid(match.iloc[0].geometry)
        hits = frame.sindex.query(province, predicate="intersects")
        clipped = shapely.intersection(frame.geometry.to_numpy()[hits], province)
        clipped = clipped[~shapely.is_empty(clipped)]
        # Tenure polygons stack (a parcel can carry several tenure types), so the
        # covered area is the union, not the sum.
        area_ha = (
            float(shapely.area(shapely.unary_union(clipped)) / 10_000.0)
            if clipped.size
            else 0.0
        )
        built_ha = float(by_province.get(code, {}).get("subcell_area_ha_equal_area", 0.0))
        out["by_province"][code] = {
            "features_intersecting": int(hits.size),
            "tenure_area_ha": area_ha,
            "province_area_ha": float(province.area / 10_000.0),
            "tenure_share_of_province": (
                area_ha / float(province.area / 10_000.0)
                if province.area
                else float("nan")
            ),
            "built_subcell_area_ha": built_ha,
            "tenure_area_over_built_subcell_area": (
                area_ha / built_ha if built_ha else float("nan")
            ),
        }
    return out


def published_comparison(by_province: dict[str, Any]) -> dict[str, Any]:
    """Compare against the on-disk national 990-m SCANFI forest areas."""
    if not mn.NATIONAL_990M_SUMMARY.is_file():
        return {"available": False}
    payload = json.loads(mn.NATIONAL_990M_SUMMARY.read_text())
    published = {
        str(row["province"]): float(row["area_ha"])
        for row in payload.get("province_distribution", [])
    }
    rows = {}
    for code, bucket in by_province.items():
        reference = published.get(code)
        rows[code] = {
            "tiled_30m_tile_forest_native_ha": bucket["tile_forest_native_ha"],
            "tiled_30m_tile_forest_equal_area_ha": bucket["tile_forest_ha"],
            "tiled_30m_treed_equal_area_ha": bucket["treed_ha"],
            "national_990m_forest_area_ha": reference,
            "tile_forest_native_over_990m": (
                bucket["tile_forest_native_ha"] / reference
                if reference
                else float("nan")
            ),
            "equal_area_over_native": (
                bucket["tile_forest_ha"] / bucket["tile_forest_native_ha"]
                if bucket["tile_forest_native_ha"]
                else float("nan")
            ),
        }
    total_990m = float(payload["counts"]["included_forest_area_ha"])
    built_provinces = set(by_province)
    comparable_990m = sum(
        value for code, value in published.items() if code in built_provinces
    )
    national_native = sum(
        bucket["tile_forest_native_ha"] for bucket in by_province.values()
    )
    return {
        "available": True,
        "source": str(mn.NATIONAL_990M_SUMMARY),
        "basis": (
            "national 990-m SCANFI build: counts.included_forest_area_ha and "
            "province_distribution[].area_ha, native 30-m pixel area (0.09 ha), "
            "not equal-area"
        ),
        "national_990m_forest_area_ha": total_990m,
        "national_990m_forest_area_ha_built_provinces_only": comparable_990m,
        "tiled_30m_tile_forest_native_ha_built_provinces": national_native,
        "tiled_over_990m_built_provinces": (
            national_native / comparable_990m if comparable_990m else float("nan")
        ),
        "by_province": rows,
    }


def published_nfi() -> dict[str, Any]:
    """NFI standard-report forest area, read straight off disk."""
    table_4_0 = REPO_NFI / "ca_t4_for_area_en.csv"
    table_4_4 = REPO_NFI / "mf2_t4_for_area_en.csv"
    if not (table_4_0.is_file() and table_4_4.is_file()):
        return {"available": False}

    lines = table_4_0.read_text().splitlines()
    header = [cell.strip() for cell in lines[1].split(",")]
    values = [cell.strip() for cell in lines[2].split(",")]
    national = {
        key: float(value) * 1000.0 for key, value in zip(header, values, strict=True)
    }

    rows: dict[str, dict[str, float]] = {}
    lines44 = table_4_4.read_text().splitlines()
    header44 = [cell.strip() for cell in lines44[1].split(",")]
    for line in lines44[2:]:
        cells = [cell.strip() for cell in line.split(",")]
        rows[cells[0]] = {
            key: float(value) * 1000.0
            for key, value in zip(header44[1:], cells[1:], strict=True)
        }
    return {
        "available": True,
        "source_table_4_0": f"{table_4_0}:2-3",
        "source_table_4_4": f"{table_4_4}:2-13",
        "national": national,
        "by_managed_forest_class": rows,
    }


def main() -> int:
    results, failures = load_results()
    if not results:
        print("no results")
        return 1

    by_province: dict[str, Any] = defaultdict(empty_bucket)
    by_band: dict[str, Any] = defaultdict(empty_bucket)
    national = empty_bucket()
    latitudes: dict[str, float] = {}

    for record in results:
        slug = record["slug"]
        province = record["province"]
        add(by_province[province], record)
        add(national, record)
        lat = node_latitude(slug)
        latitudes[slug] = lat
        for name, low, high in LATITUDE_BANDS:
            if low <= lat < high:
                add(by_band[name], record)
                break

    order = sorted(by_province)
    report: dict[str, Any] = {
        "artifact": "national_forest_envelope_report_v1",
        "tiles_measured": len(results),
        "tiles_failed": len(failures),
        "equal_area_crs": mn.EQUAL_AREA_CRS,
        "equal_area_crs_check": mn.EQUAL_AREA_CRS_CHECK,
        "sources": mn.SOURCES,
        "national": {
            **{field: national[field] for field in SUM_FIELDS},
            "tiles": national["tiles"],
            "ratios": ratios(national),
            "mf_class_ha": dict(sorted(national["mf_class_ha"].items())),
            "mf_class_treed_ha": dict(sorted(national["mf_class_treed_ha"].items())),
            "max_window_area_rel_diff": national["max_window_area_rel_diff"],
            "max_abs_partition_gap_ha": national["max_abs_partition_gap_ha"],
            "window_mismatch_tiles": national["window_mismatch_tiles"],
        },
        "by_province": {
            code: {
                **{field: by_province[code][field] for field in SUM_FIELDS},
                "tiles": by_province[code]["tiles"],
                "ratios": ratios(by_province[code]),
                "mf_class_ha": dict(sorted(by_province[code]["mf_class_ha"].items())),
                "mf_class_treed_ha": dict(
                    sorted(by_province[code]["mf_class_treed_ha"].items())
                ),
                "max_abs_partition_gap_ha": by_province[code][
                    "max_abs_partition_gap_ha"
                ],
            }
            for code in order
        },
        "by_latitude_band": {
            name: {
                **{field: by_band[name][field] for field in SUM_FIELDS},
                "tiles": by_band[name]["tiles"],
                "ratios": ratios(by_band[name]),
                "mf_class_ha": dict(sorted(by_band[name]["mf_class_ha"].items())),
                "mf_class_treed_ha": dict(
                    sorted(by_band[name]["mf_class_treed_ha"].items())
                ),
            }
            for name, _low, _high in LATITUDE_BANDS
            if name in by_band
        },
        "failures": failures,
        "published_comparison": published_comparison(by_province),
        "published_nfi": published_nfi(),
        "gfw_tenure_coverage": gfw_coverage(by_province),
    }
    (OUT_DIR / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True))
    print(f"wrote {OUT_DIR / 'report.json'} from {len(results)} tiles")

    for code in order:
        bucket = by_province[code]
        r = ratios(bucket)
        print(
            f"{code} tiles={bucket['tiles']:4d} treed={bucket['treed_ha']/1e6:8.2f}M "
            f"env={bucket['envelope_ha']/1e6:8.2f}M "
            f"env/treed={r['envelope_over_treed']:.3f} "
            f"c13/treed={r['class13_over_treed']:.3f}"
        )
    print(
        f"TOTAL tiles={national['tiles']} treed={national['treed_ha']/1e6:.2f}M "
        f"env={national['envelope_ha']/1e6:.2f}M "
        f"env/treed={ratios(national)['envelope_over_treed']:.3f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
