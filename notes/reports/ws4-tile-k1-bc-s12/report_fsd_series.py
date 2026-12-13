#!/usr/bin/env python3
"""Report the NRCan FSD harvest area and volume series for British Columbia and Canada.

Reads the two StatProfile CSVs under ``data/raw/nrcan_fsd/`` and reports the full
series, the 2024 value and the 2019-2024 mean for both the area and the volume
file, plus the implied observed harvest intensity (volume / area).

LICENCE GAP: no licence is recorded anywhere in the repo for these CSVs. There is
no ``PROVENANCE.csv`` in ``data/raw/nrcan_fsd/``, no ``metadata/source-inventory.csv``
row, and ``data/derived/national/harvest_basis/manifest.json`` carries only a URL,
a sha256 and a byte count. This script records that gap; it does not invent a
licence.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
AREA_CSV = REPO_ROOT / "data/raw/nrcan_fsd/StatProfile_Management_harvest_EN.csv"
VOLUME_CSV = REPO_ROOT / "data/raw/nrcan_fsd/StatProfile_Management_volume_EN.csv"
SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
OUT_JSON = SCRATCH / "fsd_harvest_series.json"

PROVINCE = "British Columbia"
NATION = "Canada"
MEAN_YEARS = range(2019, 2025)


class FsdError(RuntimeError):
    """Raised when the FSD series cannot be read as documented."""


def read_series(path: Path, value_column: str) -> dict[str, dict[int, float]]:
    """Return {jurisdiction: {year: value}} from one StatProfile CSV.

    A (jurisdiction, year) pair must appear exactly once. The previous dict
    assignment silently kept whichever duplicate came last, which would make the
    reported mean depend on row order rather than on the data.
    """
    if not path.is_file():
        raise FsdError(f"missing FSD file: {path}")
    series: dict[str, dict[int, float]] = {}
    seen: set[tuple[str, int]] = set()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or value_column not in reader.fieldnames:
            raise FsdError(f"{path}: expected a {value_column!r} column")
        for line_number, row in enumerate(reader, start=2):
            jurisdiction = row["Jurisdiction"].strip()
            year = int(row["Year"])
            if (jurisdiction, year) in seen:
                raise FsdError(
                    f"{path}:{line_number}: duplicate record for "
                    f"({jurisdiction!r}, {year}); the series must be unique per "
                    "jurisdiction and year"
                )
            seen.add((jurisdiction, year))
            series.setdefault(jurisdiction, {})[year] = float(row[value_column])
    if PROVINCE not in series or NATION not in series:
        raise FsdError(f"{path}: missing {PROVINCE} or {NATION} rows")
    return series


def mean_over(series: dict[int, float], years: range) -> float:
    missing = [year for year in years if year not in series]
    if missing:
        raise FsdError(f"missing years {missing} in the FSD series")
    return sum(series[year] for year in years) / len(years)


def main() -> int:
    area = read_series(AREA_CSV, "Area (hectares)")
    volume = read_series(VOLUME_CSV, "Volume (cubic metres)")

    report: dict[str, object] = {
        "licence_gap": {
            "statement": (
                "No licence is recorded anywhere in the repo for these NRCan FSD "
                "CSVs. No PROVENANCE.csv exists in data/raw/nrcan_fsd/, no "
                "metadata/source-inventory.csv row exists for them, and "
                "data/derived/national/harvest_basis/manifest.json records only a "
                "URL, a sha256 and a byte count."
            ),
            "licence_recorded": None,
        },
        "sources": {
            "area": str(AREA_CSV.relative_to(REPO_ROOT)),
            "volume": str(VOLUME_CSV.relative_to(REPO_ROOT)),
        },
        "years": sorted(area[PROVINCE]),
    }

    for label, series, unit in (
        ("area", area, "ha"),
        ("volume", volume, "m3"),
    ):
        province = series[PROVINCE]
        nation = series[NATION]
        report[f"bc_{label}_series"] = {
            str(year): province[year] for year in sorted(province)
        }
        report[f"canada_{label}_series"] = {
            str(year): nation[year] for year in sorted(nation)
        }
        report[f"bc_{label}_{unit}_2024"] = province[2024]
        report[f"canada_{label}_{unit}_2024"] = nation[2024]
        report[f"bc_{label}_{unit}_mean_2019_2024"] = mean_over(province, MEAN_YEARS)
        report[f"canada_{label}_{unit}_mean_2019_2024"] = mean_over(nation, MEAN_YEARS)

    bc_area_mean = float(report["bc_area_ha_mean_2019_2024"])
    bc_volume_mean = float(report["bc_volume_m3_mean_2019_2024"])
    bc_area_2024 = float(report["bc_area_ha_2024"])
    bc_volume_2024 = float(report["bc_volume_m3_2024"])
    report["bc_observed_intensity_m3_per_ha_mean_2019_2024"] = bc_volume_mean / bc_area_mean
    report["bc_observed_intensity_m3_per_ha_2024"] = bc_volume_2024 / bc_area_2024

    OUT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except FsdError as error:
        print(f"FSD FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
