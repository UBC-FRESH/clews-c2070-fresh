#!/usr/bin/env python3
"""List the FADM timber supply areas on disk and diff them against the 37 FAIB THLB layers.

The FADM TSA layer is the authoritative BC TSA list used by the tile scan
(OGL BC). Reading it here means the comparison against FAIB is derived from data
rather than asserted.

The layer keeps retired management units. Every feature carries a
``RETIREMENT_DATE``, and the four units that were reorganised out of existence
(19 Mid Coast, 21 North Coast, 33 Kingcome, 37 Strathcona) are still present as
retired polygons, while their replacements (46 GBR North, 47 GBR South,
48 North Island) are present as current units. Diffing TSA numbers alone
therefore reports four "missing" land bases that do not exist as current
management units. This script resolves the historical/current split from the
layer itself before diffing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pyogrio

FADM_TSA_GDB = Path(
    "/srv/shared-data/gep/ws4/femic/external/femic-public-data/data/bc/tsa/FADM_TSA.gdb"
)
FADM_TSA_LAYER = "WHSE_ADMIN_BOUNDARIES_FADM_TSA"
THLB_ROOT = Path("/srv/shared-data/gep/ws4/spatial-thlb")
SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
OUT_JSON = SCRATCH / "fadm_tsa_list.json"

# A TSA number denotes a current management unit only when it still carries an
# un-retired feature of substantive size. TSA 33 keeps one un-retired 32.19 ha
# sliver, which is not a current land base.
SUBSTANTIVE_FEATURE_HA = 1000.0


class FadmError(RuntimeError):
    """Raised when the FADM TSA list cannot be read."""


def resolve_column(frame, candidates: tuple[str, ...], what: str) -> str:
    column = next((name for name in candidates if name in frame.columns), None)
    if column is None:
        raise FadmError(f"no {what} column in {sorted(frame.columns)}")
    return column


def classify_units(frame) -> list[dict[str, object]]:
    """Return one row per TSA number with its current/historical resolution."""
    number_column = resolve_column(
        frame, ("TSA_NUMBER", "tsa_number", "TSANUMBER", "TSA_NO"), "TSA number"
    )
    name_column = next(
        (
            name
            for name in (
                "TSA_NUMBER_DESCRIPTION",
                "TSA_NAME",
                "tsa_name",
                "TSANAME",
            )
            if name in frame.columns
        ),
        None,
    )
    retirement_column = resolve_column(frame, ("RETIREMENT_DATE",), "retirement date")
    area_column = resolve_column(frame, ("FEATURE_AREA_SQM",), "feature area")

    rows: dict[str, dict[str, object]] = {}
    for record in frame.itertuples(index=False):
        code = str(getattr(record, number_column)).strip().zfill(2)
        area_ha = float(getattr(record, area_column)) / 10_000.0
        retired = getattr(record, retirement_column) is not None and str(
            getattr(record, retirement_column)
        ) not in ("NaT", "None", "")
        entry = rows.setdefault(
            code,
            {
                "tsa_code": code,
                "tsa_name": str(getattr(record, name_column)) if name_column else "",
                "features": 0,
                "unretired_features": 0,
                "total_feature_area_ha": 0.0,
                "unretired_feature_area_ha": 0.0,
                "largest_unretired_feature_ha": 0.0,
                "last_retirement_date": None,
            },
        )
        entry["features"] = int(entry["features"]) + 1
        entry["total_feature_area_ha"] = float(entry["total_feature_area_ha"]) + area_ha
        if retired:
            stamp = str(getattr(record, retirement_column))
            if entry["last_retirement_date"] is None or stamp > str(
                entry["last_retirement_date"]
            ):
                entry["last_retirement_date"] = stamp
            continue
        entry["unretired_features"] = int(entry["unretired_features"]) + 1
        entry["unretired_feature_area_ha"] = (
            float(entry["unretired_feature_area_ha"]) + area_ha
        )
        entry["largest_unretired_feature_ha"] = max(
            float(entry["largest_unretired_feature_ha"]), area_ha
        )

    for entry in rows.values():
        entry["is_current_management_unit"] = bool(
            float(entry["largest_unretired_feature_ha"]) >= SUBSTANTIVE_FEATURE_HA
        )
    return [rows[code] for code in sorted(rows)]


def faib_codes() -> list[str]:
    return sorted(
        path.parent.name.replace("tsa", "")
        for path in THLB_ROOT.glob("tsa*/tsa*_thlb.gdb")
        if path.parent.name[3:].isdigit()
    )


def main() -> int:
    if not FADM_TSA_GDB.exists():
        raise FadmError(f"missing the FADM TSA geodatabase: {FADM_TSA_GDB}")
    frame = pyogrio.read_dataframe(
        FADM_TSA_GDB, layer=FADM_TSA_LAYER, read_geometry=False
    )

    units = classify_units(frame)
    current = [row for row in units if row["is_current_management_unit"]]
    historical = [row for row in units if not row["is_current_management_unit"]]
    faib = faib_codes()

    current_codes = [str(row["tsa_code"]) for row in current]
    historical_codes = [str(row["tsa_code"]) for row in historical]
    missing_current = [code for code in current_codes if code not in faib]
    historical_absent = [code for code in historical_codes if code not in faib]
    extra = [code for code in faib if code not in current_codes]

    report = {
        "fadm_gdb": str(FADM_TSA_GDB),
        "fadm_layer": FADM_TSA_LAYER,
        "fadm_licence": "Open Government Licence - British Columbia (metadata/source-inventory.csv:40)",
        "resolution_rule": (
            "a TSA number is a current management unit iff it carries at least one "
            f"un-retired feature of >= {SUBSTANTIVE_FEATURE_HA:.0f} ha; the FADM "
            "layer retains retired units, so the identifier set alone is not a "
            "list of current land bases"
        ),
        "fadm_tsa_count_all": len(units),
        "fadm_current_unit_count": len(current),
        "fadm_historical_unit_count": len(historical),
        "fadm_current_unit_codes": current_codes,
        "fadm_historical_unit_codes": historical_codes,
        "faib_thlb_count": len(faib),
        "faib_thlb_codes": faib,
        "current_units_missing_from_faib": missing_current,
        "historical_units_absent_from_faib": historical_absent,
        "historical_units_absent_from_faib_detail": {
            str(row["tsa_code"]): {
                "tsa_name": row["tsa_name"],
                "features": row["features"],
                "unretired_features": row["unretired_features"],
                "largest_unretired_feature_ha": row["largest_unretired_feature_ha"],
                "last_retirement_date": row["last_retirement_date"],
            }
            for row in historical
            if str(row["tsa_code"]) in historical_absent
        },
        "in_faib_not_a_current_unit": extra,
        "units": units,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except FadmError as error:
        print(f"FADM FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
