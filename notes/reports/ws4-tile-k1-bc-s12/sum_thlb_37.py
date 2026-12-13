#!/usr/bin/env python3
"""Sum thlb_area_ha across the 37 FAIB per-TSA THLB geodatabases.

FAIB provenance and licence are Access Only -- NOT the Open Government Licence
(spatial-thlb/SOURCE_METADATA.md:41-43). This script writes scratch output only.

Reads geometry-free attribute tables, so it never materialises a polygon and the
sum is over the published per-feature ``thlb_area_ha`` field rather than a
recomputed area. That is deliberate: ``thlb_area_ha`` is the FAIB field the tile
land base is measured against, so summing it keeps the BC denominator on the same
surface as the tile numerator.

Aggregation semantics, stated rather than assumed: every published feature row in
every project/version group is added. ``is_active`` is NOT a single-current-version
flag -- TSA 46 carries three (project_name, tsr_report_year, thlb_version_id)
groups and TSA 47 carries four, all with ``is_active=1``
(spatial-thlb/SOURCE_METADATA.md:102-103). The resulting total is therefore a sum
of published rows, not a validated non-overlapping provincial area, and rows with
a null ``thlb_area_ha`` contribute nothing. Both facts are reported.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pyogrio

THLB_ROOT = Path("/srv/shared-data/gep/ws4/spatial-thlb")
SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
OUT_CSV = SCRATCH / "bc_thlb_37_summary.csv"
REPORT_JSON = SCRATCH / "bc_thlb_37_report.json"

IDENTITY_COLUMNS = [
    "project_name",
    "tsr_report_year",
    "thlb_version_id",
    "is_active",
]
VALUE_COLUMN = "thlb_area_ha"

EXPECTED_TSA_COUNT = 37
TSA25 = "25"


class ThlbError(RuntimeError):
    """Raised when the 37-TSA THLB sum cannot be trusted."""


def gdb_path(tsa_code: str) -> Path:
    return THLB_ROOT / f"tsa{tsa_code}" / f"tsa{tsa_code}_thlb.gdb"


def summarise(tsa_code: str) -> dict[str, object]:
    """Return one TSA's identity groups, null counts and published THLB total."""
    path = gdb_path(tsa_code)
    if not path.is_dir():
        raise ThlbError(f"no FAIB THLB geodatabase for TSA {tsa_code}: {path}")
    layer = f"tsa{tsa_code}_thlb"
    columns = IDENTITY_COLUMNS + [VALUE_COLUMN]
    frame = pyogrio.read_dataframe(path, layer=layer, columns=columns, read_geometry=False)
    missing = [name for name in columns if name not in frame.columns]
    if missing:
        raise ThlbError(f"{path}: layer {layer} is missing {missing}")

    series = frame[VALUE_COLUMN]
    non_null = series.notna()
    total = float(series[non_null].sum())

    groups: list[dict[str, object]] = []
    for keys, block in frame.groupby(IDENTITY_COLUMNS, dropna=False, sort=True):
        identity = dict(zip(IDENTITY_COLUMNS, keys))
        block_values = block[VALUE_COLUMN]
        groups.append(
            {
                **{
                    name: (None if value != value else value)
                    for name, value in identity.items()
                },
                "rows": int(len(block)),
                "rows_null_thlb_area_ha": int(block_values.isna().sum()),
                "thlb_area_ha": float(block_values[block_values.notna()].sum()),
            }
        )

    return {
        "tsa_code": tsa_code,
        "gdb": str(path),
        "layer": layer,
        "rows": int(len(frame)),
        "rows_with_thlb_area_ha": int(non_null.sum()),
        "rows_null_thlb_area_ha": int((~non_null).sum()),
        "thlb_area_ha": total,
        "identity_group_count": len(groups),
        "identity_groups": groups,
        "has_multiple_identity_groups": len(groups) > 1,
    }


def main() -> int:
    present = sorted(
        path.name[3:]
        for path in THLB_ROOT.iterdir()
        if path.is_dir() and path.name.startswith("tsa") and path.name[3:].isdigit()
    )
    if len(present) != EXPECTED_TSA_COUNT:
        raise ThlbError(
            f"expected {EXPECTED_TSA_COUNT} TSA THLB directories, found {len(present)}"
        )

    rows = [summarise(code) for code in present]
    rows.sort(key=lambda row: str(row["tsa_code"]))

    bc_total = float(sum(float(row["thlb_area_ha"]) for row in rows))
    tsa25 = next(row for row in rows if row["tsa_code"] == TSA25)
    if tsa25["has_multiple_identity_groups"]:
        raise ThlbError(
            "TSA 25 carries more than one project/version group; the tile "
            "denominator would no longer be a single surface"
        )

    multi_group = [
        {
            "tsa_code": row["tsa_code"],
            "identity_group_count": row["identity_group_count"],
            "identity_groups": row["identity_groups"],
        }
        for row in rows
        if row["has_multiple_identity_groups"]
    ]
    null_rows = [
        {
            "tsa_code": row["tsa_code"],
            "rows_null_thlb_area_ha": row["rows_null_thlb_area_ha"],
            "rows": row["rows"],
        }
        for row in rows
        if int(row["rows_null_thlb_area_ha"]) > 0
    ]

    csv_columns = [
        "tsa_code",
        "gdb",
        "layer",
        "rows",
        "rows_with_thlb_area_ha",
        "rows_null_thlb_area_ha",
        "thlb_area_ha",
        "identity_group_count",
        "has_multiple_identity_groups",
    ]
    with OUT_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=csv_columns, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    report = {
        "thlb_root": str(THLB_ROOT),
        "licence": "Access Only -- NOT the Open Government Licence; a licence/redistribution review is required before publishing raw or derived extracts (spatial-thlb/SOURCE_METADATA.md:41-43)",
        "denominator_field": "thlb_area_ha (summed per FAIB feature, geometry not read)",
        "aggregation_semantics": (
            "every published feature row of every (project_name, tsr_report_year, "
            "thlb_version_id, is_active) group is summed; rows with a null "
            "thlb_area_ha contribute nothing; no geometry is read and no overlap "
            "between groups is resolved"
        ),
        "is_validated_non_overlapping_provincial_area": False,
        "not_validated_because": (
            "is_active is not a single-current-version flag: "
            f"{len(multi_group)} TSAs carry multiple project/version groups with "
            "is_active=1 (spatial-thlb/SOURCE_METADATA.md:102-103)"
        ),
        "tsa_count_present": len(rows),
        "tsa_codes_present": present,
        "tsas_with_multiple_identity_groups": multi_group,
        "tsas_with_null_thlb_area_ha_rows": null_rows,
        "bc_thlb_ha_37_gdb": bc_total,
        "tsa25": tsa25,
    }
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ThlbError as error:
        print(f"THLB SUM FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
