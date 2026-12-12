#!/usr/bin/env python3
"""NFI/NFD-derived national land-base proxy from published harvest statistics.

The per-block land-base screen on the national block frame is a net-down of
current-condition and economic attributes, not a rotation-consistent land base.
This script derives an independent land-base proxy from published national
harvest statistics instead:

    implied_land_base(jurisdiction, rotation) = annual_harvest_area x rotation

Every number is read from a local file or is a cited published constant.  No
download is performed, no area is invented, and no product mix is converted to
area: the published statistics carry no area-by-product split, so that
conversion would require invented product-specific yields.

Outputs:

* ``notes/reports/p10.2-nfi-landbase-proxy.md`` — the durable report
* ``notes/reports/p10.2-nfi-landbase-proxy.json`` — the same numbers, machine
  readable
* ``notes/reports/p10.2-nfi-landbase-proxy-series.csv`` — the 2000-2024 series

Run::

    python scripts/national/build_nfi_landbase_proxy.py --data-root data
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = ROOT / "data"
DEFAULT_REPORT_DIR = ROOT / "notes/reports"

REPORT_NAME = "p10.2-nfi-landbase-proxy.md"
JSON_NAME = "p10.2-nfi-landbase-proxy.json"
SERIES_NAME = "p10.2-nfi-landbase-proxy-series.csv"

FSD_AREA_RELATIVE = "raw/nrcan_fsd/StatProfile_Management_harvest_EN.csv"
FSD_VOLUME_RELATIVE = "raw/nrcan_fsd/StatProfile_Management_volume_EN.csv"
NFI_AREA_RELATIVE = "raw/nfi/standard_reports/t1/ca_t4_for_area_en.csv"
BC_AAC_RELATIVE = "derived/national/clews/audit/bc_aac_trajectory_2011_2028.csv"
SCREEN_RELATIVE = "../notes/reports/p10.2-block-landbase-by-province.csv"

# The two land-base cases read from the published per-province land-base table.
SCREEN_CASE = "v3_core30"
PERMANENT_EXCLUSION_CASE = "permanent_exclusions"

FSD_AREA_COLUMN = "Area (hectares)"
FSD_VOLUME_COLUMN = "Volume (cubic metres)"
FSD_URL = (
    "https://raw.githubusercontent.com/NRCan/statisticalprofile-datasets/refs/"
    "heads/main/FSD-EN-datasets/"
)

# The rotations the implied land base is reported at.  No single rotation is
# presented as the answer; the sensitivity is the result.
ROTATIONS: tuple[int, ...] = (60, 80, 100, 120, 150, 200)

HEADLINE_YEAR = 2024

# A jurisdiction's implied m3/ha is flagged when it lies outside this band
# around the national value.  It is a reporting rule only: it flags, it never
# excludes, and it changes no number.
ANOMALY_BAND: tuple[float, float] = (0.5, 2.0)

# The band an implied rotation must fall inside to be called plausible.  It is
# the WS4 scheduler's own rotation window, which is also the published curve
# axis: no block of the estate has a raw MAI peak below 40 years (the lowest is
# 46) and the scheduler caps rotation at the 200-year end of the published
# curve.  A land base whose implied rotation is below the band would be
# harvested faster than any block in the estate grows; above the band it would
# not be a working forest at all.  The band flags, it never excludes, and it
# changes no number.
PLAUSIBLE_ROTATION_BAND: tuple[float, float] = (40.0, 200.0)

JURISDICTION_CODES: dict[str, str] = {
    "Alberta": "AB",
    "British Columbia": "BC",
    "Manitoba": "MB",
    "New Brunswick": "NB",
    "Newfoundland and Labrador": "NL",
    "Northwest Territories": "NT",
    "Nova Scotia": "NS",
    "Nunavut": "NU",
    "Ontario": "ON",
    "Prince Edward Island": "PE",
    "Quebec": "QC",
    "Saskatchewan": "SK",
    "Yukon": "YT",
    "Canada": "CAN",
}

# ---------------------------------------------------------------------------
# Cited published constants.  Every one is a cross-check or a comparison
# benchmark; none is used to invent an area.
# ---------------------------------------------------------------------------

# State of Canada's Forests 2025 (NRCan), 2023 national harvest.  Cross-check
# only: the primary series is the local NRCan FSD table.
SOF_2025_2023_AREA_HA = 669_812
SOF_2025_2023_VOLUME_M3 = 116_809_112
SOF_2025_2023_BY_JURISDICTION: dict[str, tuple[float, float]] = {
    "BC": (91_999, 38_954_242),
    "AB": (105_527, 18_575_011),
    "SK": (24_389, 4_386_016),
    "MB": (9_091, 1_265_329),
    "ON": (114_172, 13_127_684),
    "QC": (219_809, 26_974_340),
    "NB": (72_959, 9_337_803),
    "NS": (21_182, 2_360_519),
    "PE": (2_551, 359_990),
    "NL": (7_654, 1_432_371),
    "YT": (230, 22_692),
    "NT": (249, 27_455),
}
SOF_2025_URL = (
    "https://natural-resources.canada.ca/forest-forestry/state-forests/"
    "state-canadas-forests"
)

# NFD Table 5.2 "Area harvested by ownership, management and harvesting
# method", national, hectares.
NFD_OWNERSHIP_AREA_HA: dict[int, tuple[float, float]] = {
    2015: (738_316, 72_296),
    2016: (718_980, 74_856),
    2017: (726_398, 73_123),
    2018: (704_091, 92_860),
    2019: (677_572, 92_058),
    2020: (666_091, 78_750),
    2021: (642_010, 83_087),
    2022: (601_548, 73_270),
    2023: (598_289, 71_522),
}
NFD_TABLE_5_2_URL = (
    "https://open.canada.ca/data/en/dataset/95f1f37f-09b7-4aca-be10-074b3139df1f"
)

# NFD Table 5.1 "Net merchantable volume of roundwood harvested by ownership,
# category and species group", national, cubic metres, 2019.
NFD_PRODUCT_VOLUME_2019_M3: dict[str, float] = {
    "logs and bolts": 121_335_204,
    "pulpwood": 16_628_826,
    "other industrial roundwood": 1_868_326,
    "fuelwood and firewood": 2_336_335,
}
NFD_TABLE_5_1_URL = (
    "https://open.canada.ca/data/en/dataset/4148438c-1722-4c3b-a5fd-b64b5b8c768a"
)
NFD_LICENCE = "Open Government Licence - Canada"

# NFI forest land and ownership shares as published in the research that
# accompanied this task.  The local NFI standard-report table is reported
# alongside it; the two are different vintages and are not reconciled here.
NFI_FOREST_LAND_RESEARCHED_HA = 368_770_601
NFI_OWNERSHIP_SHARES: dict[str, float] = {
    "Provincial": 0.754,
    "Territorial": 0.130,
    "Private": 0.067,
    "Indigenous": 0.021,
    "Federal": 0.017,
}

# BC is the only jurisdiction with a published THLB.
BC_THLB_HA = 18_653_774

# The two areas the proxy is compared against.
SCREEN_V3_CORE30_ELIGIBLE_HA = 72_169_507.25
BLOCK_FRAME_GROSS_HA = 411_250_630.32


class LandbaseProxyError(ValueError):
    """Raised when an input violates the contract this calculation needs."""


@dataclass(frozen=True)
class HarvestSeries:
    """The FSD harvest area and volume series, keyed by year and jurisdiction."""

    area_ha: dict[tuple[int, str], float]
    volume_m3: dict[tuple[int, str], float]
    years: tuple[int, ...]
    jurisdictions: tuple[str, ...]

    def area(self, year: int, jurisdiction: str) -> float | None:
        return self.area_ha.get((year, jurisdiction))

    def volume(self, year: int, jurisdiction: str) -> float | None:
        return self.volume_m3.get((year, jurisdiction))


def _read_fsd_table(path: Path, column: str) -> dict[tuple[int, str], float]:
    """Parse one FSD statistical-profile table into year x jurisdiction values."""
    if not path.is_file():
        raise LandbaseProxyError(f"missing FSD table: {path}")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = sorted({"Year", "Jurisdiction", column} - set(reader.fieldnames or ()))
        if missing:
            raise LandbaseProxyError(f"{path}: missing required columns {missing}")
        values: dict[tuple[int, str], float] = {}
        for row in reader:
            key = (int(row["Year"]), str(row["Jurisdiction"]))
            if key in values:
                raise LandbaseProxyError(f"{path}: duplicate row for {key}")
            values[key] = float(row[column])
    if not values:
        raise LandbaseProxyError(f"{path}: no data rows")
    return values


def load_harvest_series(data_root: Path) -> HarvestSeries:
    """Load the local FSD harvest area and volume tables."""
    area = _read_fsd_table(data_root / FSD_AREA_RELATIVE, FSD_AREA_COLUMN)
    volume = _read_fsd_table(data_root / FSD_VOLUME_RELATIVE, FSD_VOLUME_COLUMN)
    if set(area) != set(volume):
        raise LandbaseProxyError("the FSD area and volume tables cover different keys")
    return HarvestSeries(
        area_ha=area,
        volume_m3=volume,
        years=tuple(sorted({year for year, _ in area})),
        jurisdictions=tuple(sorted({jurisdiction for _, jurisdiction in area})),
    )


def load_nfi_forest_land_ha(data_root: Path) -> dict[str, float]:
    """Load the local NFI standard-report area table, in hectares.

    The published table carries a title row above its header row, and its
    values are in thousands of hectares.
    """
    path = data_root / NFI_AREA_RELATIVE
    if not path.is_file():
        raise LandbaseProxyError(f"missing NFI area table: {path}")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = [row for row in csv.reader(handle) if row]
    header_index = next(
        (
            position
            for position, row in enumerate(rows)
            if row[0].strip() == "Forest land"
        ),
        None,
    )
    if header_index is None or header_index + 1 >= len(rows):
        raise LandbaseProxyError(f"{path}: no 'Forest land' header row with values")
    header = [name.strip() for name in rows[header_index]]
    values = [float(item) for item in rows[header_index + 1]]
    if len(header) != len(values):
        raise LandbaseProxyError(f"{path}: header and value row lengths differ")
    return {name: value * 1000.0 for name, value in zip(header, values, strict=True)}


def load_bc_aac(data_root: Path) -> dict[int, float]:
    """Load the repo-parsed BC TSA AAC path, summed over present TSA rows."""
    path = data_root / BC_AAC_RELATIVE
    if not path.is_file():
        raise LandbaseProxyError(f"missing BC AAC trajectory: {path}")
    totals: dict[int, float] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["present"].strip().lower() != "true":
                continue
            year = int(row["year"])
            totals[year] = totals.get(year, 0.0) + float(row["aac_m3"])
    if not totals:
        raise LandbaseProxyError(f"{path}: no present AAC rows")
    return totals


def load_screen_eligible_area(
    report_dir: Path, screen_case: str = SCREEN_CASE
) -> dict[str, float | None]:
    """Load the published per-province eligible area of one land-base case.

    A province the land base reports as blank keeps a ``None`` so the report can
    name it; a blank is never turned into zero.
    """
    path = report_dir / "p10.2-block-landbase-by-province.csv"
    if not path.is_file():
        raise LandbaseProxyError(f"missing land-base province table: {path}")
    eligible: dict[str, float | None] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["screen_case"] != screen_case:
                continue
            raw = row["eligible_area_ha"].strip()
            eligible[row["province"]] = None if raw in ("", "blank") else float(raw)
    if not eligible:
        raise LandbaseProxyError(f"{path}: no {screen_case} eligible rows")
    return eligible


def rotation_flag(implied_rotation_years: float | None) -> str:
    """Return the reporting flag of one jurisdiction's implied rotation."""
    if implied_rotation_years is None:
        return "not_computable"
    low, high = PLAUSIBLE_ROTATION_BAND
    if implied_rotation_years < low:
        return "below_plausible_band"
    if implied_rotation_years > high:
        return "above_plausible_band"
    return "within_plausible_band"


def implied_land_base(area_ha: float, rotation_years: float) -> float:
    """Return the land base a harvest area implies at one rotation."""
    if area_ha < 0.0:
        raise LandbaseProxyError(f"a harvest area cannot be negative ({area_ha!r})")
    if rotation_years <= 0.0:
        raise LandbaseProxyError(f"a rotation must be positive ({rotation_years!r})")
    return area_ha * rotation_years


def m3_per_ha(volume_m3: float, area_ha: float) -> float | None:
    """Return the implied volume per harvested hectare, or None without area."""
    if area_ha <= 0.0:
        return None
    return volume_m3 / area_ha


def anomaly_flag(ratio: float | None) -> str:
    """Return the reporting flag for one jurisdiction's m3/ha ratio."""
    if ratio is None:
        return "not_computable"
    low, high = ANOMALY_BAND
    if ratio < low:
        return "below_half_of_national"
    if ratio > high:
        return "above_twice_national"
    return "within_band"


def bc_calibration(
    thlb_ha: float,
    actual_area_ha: float,
    actual_volume_m3: float,
    aac_m3: float,
) -> dict[str, float]:
    """Return the BC implied rotation on actual harvest and on the AAC path."""
    actual_rotation = thlb_ha / actual_area_ha
    yield_m3_per_ha = actual_volume_m3 / actual_area_ha
    aac_implied_area_ha = aac_m3 / yield_m3_per_ha
    return {
        "thlb_ha": thlb_ha,
        "actual_harvest_area_ha": actual_area_ha,
        "actual_harvest_volume_m3": actual_volume_m3,
        "implied_m3_per_ha": yield_m3_per_ha,
        "aac_m3": aac_m3,
        "aac_implied_harvest_area_ha": aac_implied_area_ha,
        "implied_rotation_actual_years": actual_rotation,
        "implied_rotation_aac_years": thlb_ha / aac_implied_area_ha,
    }


def series_rows(series: HarvestSeries) -> list[dict[str, Any]]:
    """Return one row per year and jurisdiction with the implied m3/ha."""
    rows: list[dict[str, Any]] = []
    for year in series.years:
        for jurisdiction in series.jurisdictions:
            area = series.area(year, jurisdiction)
            volume = series.volume(year, jurisdiction)
            rows.append(
                {
                    "year": year,
                    "jurisdiction": jurisdiction,
                    "code": JURISDICTION_CODES.get(jurisdiction, ""),
                    "area_ha": area,
                    "volume_m3": volume,
                    "implied_m3_per_ha": (
                        None if area is None or volume is None else m3_per_ha(volume, area)
                    ),
                }
            )
    return rows


def headline_table(series: HarvestSeries, year: int) -> list[dict[str, Any]]:
    """Return the headline-year per-jurisdiction implied land base and flags."""
    national_area = series.area(year, "Canada")
    national_volume = series.volume(year, "Canada")
    if national_area is None or national_volume is None:
        raise LandbaseProxyError(f"the FSD series has no Canada row for {year}")
    national_yield = m3_per_ha(national_volume, national_area)
    rows: list[dict[str, Any]] = []
    for jurisdiction in series.jurisdictions:
        area = series.area(year, jurisdiction)
        volume = series.volume(year, jurisdiction)
        yield_m3_per_ha = (
            None if area is None or volume is None else m3_per_ha(volume, area)
        )
        ratio = None if yield_m3_per_ha is None else yield_m3_per_ha / national_yield
        rows.append(
            {
                "jurisdiction": jurisdiction,
                "code": JURISDICTION_CODES.get(jurisdiction, ""),
                "area_ha": area,
                "volume_m3": volume,
                "implied_m3_per_ha": yield_m3_per_ha,
                "ratio_to_national": ratio,
                "anomaly_flag": anomaly_flag(ratio),
                "implied_land_base_ha": {
                    str(rotation): (
                        None if area is None else implied_land_base(area, rotation)
                    )
                    for rotation in ROTATIONS
                },
            }
        )
    return rows


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "not reported"
    return f"{float(value):,.{digits}f}"


def _land_base_row(label: str, area: Any) -> str:
    cells = " | ".join(
        _fmt(None if area is None else implied_land_base(area, rotation), 0)
        for rotation in ROTATIONS
    )
    return f"| {label} | {_fmt(area, 0)} | {cells} |"


def render_report(payload: Mapping[str, Any]) -> str:
    """Render the durable markdown report."""
    headline = payload["headline"]
    year = payload["headline_year"]
    national = payload["national"]
    calibration = payload["bc_calibration"]
    lines: list[str] = [
        "# P10.2 NFI/NFD-derived national land-base proxy",
        "",
        "| field | value |",
        "| --- | --- |",
        "| Task | P10.2 (#45), child of P10 (#43) |",
        "| Branch | `feature/p10-national-estate-supply-grade` |",
        "| Build | `scripts/national/build_nfi_landbase_proxy.py` |",
        "| Status | evidence and calculation only; the existing land-base filter and its artifacts are **not modified** |",
        "| Evidence label | `published_statistics_derivation`; `national_claim = false`, `policy_grade = false`, `supply_total_published = false`, `legal_thlb = false` |",
        "",
        "## 1. What this is and what it is not",
        "",
        "The per-block land-base screen on the national block frame is a net-down of",
        "**current-condition and economic attributes** (age, height, biomass, crown",
        "closure, 2020 burn status, road distance, slope). Those are not permanent",
        "exclusions, and accessibility is a scheduling question that belongs to the",
        "road construction / maintenance / haul cost logic, not to a pre-emptive",
        "screen. This report therefore derives an independent land-base proxy from",
        "**published national harvest statistics**:",
        "",
        "```",
        "implied_land_base(jurisdiction, rotation) = annual_harvest_area x rotation",
        "```",
        "",
        "It is a rotation-consistency check on the screen, not a replacement for a",
        "legal THLB. No area is invented, no net-down is invented, no product mix is",
        "converted to area, and no single rotation is presented as the answer.",
        "",
        "## 2. Sources, licences, vintages and coverage gaps",
        "",
        "| source | role | vintage | licence | gap |",
        "| --- | --- | --- | --- | --- |",
        (
            f"| NRCan Forest Statistics Database statistical profiles, "
            f"`data/raw/nrcan_fsd/StatProfile_Management_harvest_EN.csv` "
            f"({FSD_URL}StatProfile_Management_harvest_EN.csv) | **primary** harvest "
            f"area | 2000-2024, 344 data rows, 14 jurisdictions | **NO LICENCE "
            f"RECORDED ANYWHERE IN THE REPOSITORY** | Nunavut is present only "
            f"2000-2018; six rows are absent for 2019-2024 and are reported as "
            f"absent, never as zero |"
        ),
        (
            f"| NRCan FSD statistical profiles, "
            f"`data/raw/nrcan_fsd/StatProfile_Management_volume_EN.csv` "
            f"({FSD_URL}StatProfile_Management_volume_EN.csv) | **primary** harvest "
            f"volume | 2000-2024, 344 data rows | **NO LICENCE RECORDED ANYWHERE IN "
            f"THE REPOSITORY** | same Nunavut gap |"
        ),
        (
            "| NFI standard reports, `data/raw/nfi/standard_reports/t1/"
            "ca_t4_for_area_en.csv` | forest-land benchmark | report period `t1`, "
            "first remeasurement 2007-2017; **no year column** | NFI non-commercial "
            "reproduction notice; recorded in `metadata/source-inventory.csv` as "
            "`needs_license_review` | `ca_t12_forown_area_en.csv` (forest area by "
            "ownership, the only NFI route to a private-land screen) is **NOT "
            "downloaded** |"
        ),
        (
            f"| NFD Table 5.2 area harvested by ownership, management and harvesting "
            f"method ({NFD_TABLE_5_2_URL}) | crown vs private area | 2015-2023 in the "
            f"researched compilation | {NFD_LICENCE} | the Open Canada CSV ends at "
            f"**2019** despite 2024 metadata |"
        ),
        (
            f"| NFD Table 5.1 net merchantable volume by ownership, category and "
            f"species group ({NFD_TABLE_5_1_URL}) | product mix | 2019 | "
            f"{NFD_LICENCE} | the Open Canada CSV ends at **2019**; **no "
            f"area-by-product split is published** |"
        ),
        (
            f"| State of Canada's Forests 2025 ({SOF_2025_URL}) | **cross-check "
            f"only** | 2023 | NRCan publication | a different vintage from the FSD "
            f"series; the difference is reported in §7 |"
        ),
        (
            "| BC THLB | the only jurisdiction with a published THLB | as cited in "
            "`notes/adr/0011-p10-g2-land-base.md` | access-restricted (BC legal TSR "
            "THLB) | documented as containing area that \"may never be harvested\", so "
            "the BC-implied rotation is an **upper bound** |"
        ),
        (
            "| `notes/reports/p10.2-block-landbase-by-province.csv` | the screen's "
            "published per-province eligible area | P10.2 build | repo artifact | "
            "read only; this task does not modify the filter or its artifacts |"
        ),
        "",
        "### 2.1 Licence gap that must be resolved before this basis is used",
        "",
        "**There is no licence recorded anywhere in the repository for the NRCan FSD",
        "`StatProfile_*` CSVs.** There is no `metadata/source-inventory.csv` row for",
        "them, no `PROVENANCE.csv` in `data/raw/nrcan_fsd/`, and",
        "`data/derived/national/harvest_basis/manifest.json` records only URL,",
        "sha256 and bytes. No licence is invented here. Because this data would",
        "become the basis of the land base, the gap is recorded prominently and must",
        "be closed by a source review before the basis is used for anything",
        "publishable.",
        "",
        "### 2.2 No NFI harvest table exists",
        "",
        "The NFI standard reports contain **no harvest table at all**. The NFI tables",
        "that are local are seven CSVs under `data/raw/nfi/standard_reports/t1/`,",
        "report period 2007-2017 remeasurement, with no year column. The only",
        "harvest-area source in the repository is the FSD statistical profile.",
        "",
        "## 3. The harvest series, 2000-2024",
        "",
        f"Headline year **{year}**. The full series is in `{SERIES_NAME}`.",
        "",
        "| year | Canada area (ha) | Canada volume (m3) | implied m3/ha |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in payload["national_series"]:
        lines.append(
            f"| {row['year']} | {_fmt(row['area_ha'], 0)} | "
            f"{_fmt(row['volume_m3'], 0)} | {_fmt(row['implied_m3_per_ha'])} |"
        )
    lines.extend(
        [
            "",
            (
                f"**Headline {year}: {national['area_ha']:,.0f} ha harvested and "
                f"{national['volume_m3']:,.0f} m3, an implied "
                f"{national['implied_m3_per_ha']:.2f} m3/ha.**"
            ),
            "",
            "Nunavut has no FSD row for 2019-2024. It is reported as absent, never as",
            "zero, and it is excluded from every sum rather than filled.",
            "",
            f"## 4. Implied land base across rotations, {year}",
            "",
            "Implied land base = annual harvest area x rotation. The rotations are a",
            "**sensitivity range**; none of them is the answer.",
            "",
            "| jurisdiction | area harvested (ha) | "
            + " | ".join(f"{rotation} yr (ha)" for rotation in ROTATIONS)
            + " |",
            "| --- | ---: | " + " | ".join("---:" for _ in ROTATIONS) + " |",
        ]
    )
    for row in headline:
        if row["jurisdiction"] == "Canada":
            continue
        lines.append(_land_base_row(f"{row['code']} {row['jurisdiction']}", row["area_ha"]))
    lines.append(_land_base_row("**CAN Canada**", national["area_ha"]))
    lines.extend(
        [
            "",
            "## 5. Implied volume per harvested hectare, and anomaly flags",
            "",
            (
                f"National {year} implied yield is "
                f"**{national['implied_m3_per_ha']:.2f} m3/ha**. A jurisdiction is "
                f"flagged when its implied yield lies outside "
                f"{ANOMALY_BAND[0]:g}x-{ANOMALY_BAND[1]:g}x the national value. The "
                "band is a reporting rule only: it flags, it never excludes, and it "
                "changes no number."
            ),
            "",
            "| jurisdiction | area (ha) | volume (m3) | implied m3/ha | ratio to national | flag |",
            "| --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for row in headline:
        lines.append(
            f"| {row['code']} {row['jurisdiction']} | {_fmt(row['area_ha'], 0)} | "
            f"{_fmt(row['volume_m3'], 0)} | {_fmt(row['implied_m3_per_ha'])} | "
            f"{_fmt(row['ratio_to_national'], 3)} | `{row['anomaly_flag']}` |"
        )
    lines.extend(
        [
            "",
            "Flagged jurisdictions and what the flag means:",
            "",
        ]
    )
    for row in headline:
        if row["anomaly_flag"] in ("within_band", "not_computable"):
            continue
        lines.append(
            f"- **{row['code']}** — {_fmt(row['implied_m3_per_ha'])} m3/ha, "
            f"{_fmt(row['ratio_to_national'], 3)}x the national value "
            f"(`{row['anomaly_flag']}`)."
        )
    lines.extend(
        [
            "",
            "A high implied yield does not mean a jurisdiction harvests a smaller land",
            "base than its area suggests; it means its published harvest volume per",
            "harvested hectare is high, which is a property of the published",
            "statistics and of what the statistical profile counts as harvested area.",
            "No yield is adjusted and no area is corrected.",
            "",
            "## 6. BC calibration",
            "",
            "BC is the only jurisdiction with a published THLB, so it is the only",
            "direct calibration available.",
            "",
            "| quantity | value |",
            "| --- | ---: |",
            f"| BC THLB (ha) | {calibration['thlb_ha']:,.0f} |",
            f"| BC {year} harvest area (ha) | {calibration['actual_harvest_area_ha']:,.0f} |",
            f"| BC {year} harvest volume (m3) | {calibration['actual_harvest_volume_m3']:,.0f} |",
            f"| BC implied m3/ha | {calibration['implied_m3_per_ha']:,.2f} |",
            f"| BC AAC, repo-parsed TSA path (m3/yr) | {calibration['aac_m3']:,.0f} |",
            f"| BC AAC-implied harvest area (ha) | {calibration['aac_implied_harvest_area_ha']:,.0f} |",
            f"| **implied rotation on actual harvest (years)** | **{calibration['implied_rotation_actual_years']:,.2f}** |",
            f"| **implied rotation on the AAC-implied area (years)** | **{calibration['implied_rotation_aac_years']:,.2f}** |",
            "",
            "Both are reported. **BC's THLB is documented as containing area that",
            "\"may never be harvested\", so the BC-implied rotation is an upper",
            "bound**, not a rotation estimate. The AAC-implied area divides the",
            "repo-parsed BC TSA AAC path by BC's own implied m3/ha; it is an",
            "accounting conversion of a volume ceiling into an area, not an observed",
            "harvest area.",
            "",
            "### 6.1 BC-calibrated national land base",
            "",
            "Applying the BC-implied rotation to the national harvest area gives a",
            "BC-calibrated national land base, reported as a range from the two",
            "rotations above.",
            "",
            "| basis | rotation (years) | national land base (ha) |",
            "| --- | ---: | ---: |",
        ]
    )
    for row in payload["bc_calibrated_national"]:
        lines.append(
            f"| {row['basis']} | {row['rotation_years']:,.2f} | "
            f"{row['national_land_base_ha']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "## 7. Vintage reconciliation against the State of Canada's Forests 2023 snapshot",
            "",
            "The 2023 State of Canada's Forests figures are a **cross-check only**.",
            "They are a different vintage from the FSD series and the two do not agree.",
            "",
            "| quantity | SoF 2025, 2023 | FSD series, 2023 | difference |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for row in payload["vintage_reconciliation"]:
        lines.append(
            f"| {row['quantity']} | {_fmt(row['sof_2025'], 0)} | "
            f"{_fmt(row['fsd'], 0)} | {_fmt(row['difference'], 0)} |"
        )
    lines.extend(
        [
            "",
            "Per-jurisdiction differences are in the JSON output. The FSD series is",
            "used as the primary basis because it is local, complete for 2000-2024,",
            "and is the series the repository's own harvest basis already uses.",
            "",
            "## 8. Comparison against the screen and the published benchmarks",
            "",
            (
                "| quantity | area (ha) | implied rotation on the "
                f"{year} national harvest area (years) |"
            ),
            "| --- | ---: | ---: |",
        ]
    )
    for row in payload["comparison"]:
        lines.append(
            f"| {row['label']} | {_fmt(row['area_ha'], 2)} | "
            f"{_fmt(row['implied_rotation_years'], 2)} |"
        )
    lines.extend(
        [
            "",
            (
                f"**The screen's {SCREEN_V3_CORE30_ELIGIBLE_HA:,.2f} ha "
                f"`v3_core30` figure implies a rotation of "
                f"{payload['screen_implied_rotation_years']:,.2f} years** on the "
                f"{year} national harvest area. That is a statement about internal "
                "consistency,"
            ),
            "not a judgement that the screen is wrong: the screen is a",
            "current-condition net-down, and this proxy is a rotation identity. They",
            "answer different questions, and the report keeps both.",
            "",
            "### 8.1 Per-jurisdiction implied rotation of the screen's eligible area",
            "",
            "The screen's published per-province `v3_core30` eligible area divided by",
            f"that jurisdiction's {year} FSD harvest area. A jurisdiction with no FSD",
            "row, or a blank screen area, is reported as such and never filled.",
            "",
            "| jurisdiction | screen eligible area (ha) | harvest area (ha) | implied rotation (years) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for row in payload["screen_by_jurisdiction"]:
        lines.append(
            f"| {row['code']} | {_fmt(row['eligible_area_ha'], 2)} | "
            f"{_fmt(row['harvest_area_ha'], 0)} | "
            f"{_fmt(row['implied_rotation_years'], 2)} |"
        )
    lines.extend(
        [
            "",
            "### 8.2 Per-jurisdiction implied rotation of the `permanent_exclusions` land base",
            "",
            "The land base of record (maintainer decision of 2026-12-12, issue #45)",
            "applies **only permanent exclusions**: forested (SCANFI treed, land-cover",
            "classes 5/6/7) minus CPCAD protected areas minus private and non-tenured",
            "land. No age, height, biomass, crown closure, burn, road distance or",
            "slope screen is applied to it, and access is left unpriced.",
            "",
            (
                f"**Plausible band: {PLAUSIBLE_ROTATION_BAND[0]:.0f}-"
                f"{PLAUSIBLE_ROTATION_BAND[1]:.0f} years.** It is the WS4 "
                "scheduler's own"
            ),
            "rotation window and the published curve axis: no block of the estate has",
            "a raw MAI peak below 40 years (the lowest is 46) and the scheduler caps",
            "rotation at the 200-year end of the published 1-200 curve. A land base",
            "whose implied rotation is below the band would be harvested faster than",
            "any block in the estate grows; above the band it would not be a working",
            "forest. The band flags, it never excludes, and it changes no number.",
            "",
            "**No rotation is adopted.** The implied rotation is a sensitivity",
            "diagnostic on the land base and the published harvest area; the report",
            "presents a range across rotations and adopts none of them.",
            "",
            "| jurisdiction | eligible area (ha) | harvest area (ha) | implied rotation (years) | flag |",
            "| --- | ---: | ---: | ---: | --- |",
        ]
    )
    for row in payload["permanent_exclusion_by_jurisdiction"]:
        lines.append(
            f"| {row['code']} | {_fmt(row['eligible_area_ha'], 2)} | "
            f"{_fmt(row['harvest_area_ha'], 0)} | "
            f"{_fmt(row['implied_rotation_years'], 2)} | `{row['rotation_flag']}` |"
        )
    flagged = [
        row
        for row in payload["permanent_exclusion_by_jurisdiction"]
        if row["rotation_flag"]
        in ("below_plausible_band", "above_plausible_band", "not_computable")
    ]
    lines.extend(
        [
            "",
            "Flagged jurisdictions:",
            "",
        ]
    )
    for row in flagged:
        if row["implied_rotation_years"] is None:
            reason = (
                "no accepted 2016 tenure source, so the eligible area is blank"
                if row["eligible_area_ha"] is None
                else f"no FSD harvest-area row for {year}"
            )
            lines.append(
                f"- **{row['code']}** — implied rotation not computable "
                f"(`not_computable`): {reason}."
            )
            continue
        lines.append(
            f"- **{row['code']}** — implied rotation "
            f"{_fmt(row['implied_rotation_years'], 2)} years "
            f"(`{row['rotation_flag']}`)."
        )
    if not flagged:
        lines.append("- none")
    lines.extend(
        [
            "",
            "A jurisdiction with no accepted 2016 tenure source (NU, PE) carries a",
            "blank eligible area, so its implied rotation is not computable and is",
            "never zero-filled. Nunavut also has no FSD row for the headline year.",
            "",
            "### 8.3 The private-land exclusion is tenure-derived, not ownership-derived",
            "",
            "**There is no ownership or private-land layer anywhere in the",
            "repository.** Private land falls out of the land base only as a side",
            "effect of the 2016 tenure union, so the exclusion is tenure-derived and",
            "not ownership-derived. `ca_t12_forown_area_en.csv` — the only NFI route",
            "to an ownership screen — is **not downloaded**. The 2016 tenure",
            "compilation carries licence `unknown_public`; NL (4.7 % of SCANFI forest)",
            "and NT (1.9 %) coverage is fragmentary and BC is an upper bound. The",
            "CPCAD exclusion is conservative because it removes IUCN VI areas that may",
            "permit forestry.",
            "",
        ]
    )
    lines.extend(
        [
            "",
            "## 9. Product mix cannot be converted to area",
            "",
            "NFD Table 5.1 publishes net merchantable volume of roundwood harvested by",
            "category, nationally, for 2019:",
            "",
            "| category | volume (m3) |",
            "| --- | ---: |",
        ]
    )
    for category, volume in payload["product_volume_2019_m3"].items():
        lines.append(f"| {category} | {volume:,.0f} |")
    lines.extend(
        [
            f"| **total** | **{payload['product_volume_2019_total_m3']:,.0f}** |",
            "",
            "**No area-by-product split is published.** The product mix therefore",
            "cannot be converted to area without assuming product-specific yields per",
            "hectare, and no such yield is published. That conversion is **not** made",
            "here: doing so would be an invented species/product weight, which this",
            "phase forbids. The product table is reported as volume only.",
            "",
            "## 10. Crown vs private area harvested, and NFI ownership",
            "",
            "NFD Table 5.2, national area harvested by ownership:",
            "",
            "| year | crown (ha) | private (ha) | sum (ha) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for row in payload["ownership_area"]:
        lines.append(
            f"| {row['year']} | {row['crown_ha']:,.0f} | {row['private_ha']:,.0f} | "
            f"{row['sum_ha']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "The 2023 crown + private sum differs from the 2023 national area in the",
            "SoF 2025 snapshot by the amount shown in §7; that is a rounding",
            "difference in the published tables, and it is reported rather than",
            "corrected.",
            "",
            "NFI forest land and ownership shares:",
            "",
            "| quantity | value |",
            "| --- | ---: |",
            f"| NFI forest land, researched figure (ha) | {NFI_FOREST_LAND_RESEARCHED_HA:,.0f} |",
            (
                f"| NFI forest land, local `ca_t4_for_area_en.csv` (ha) | "
                f"{payload['nfi_local_forest_land_ha']:,.0f} |"
            ),
            (
                f"| published ownership shares sum | "
                f"{payload['nfi_ownership_share_sum']:.4f} |"
            ),
            f"| unattributed share | {payload['nfi_ownership_share_unattributed']:.4f} |",
            "",
            "The two forest-land figures are **different vintages** and are not",
            "reconciled here; both are reported. The published ownership shares do not",
            "sum to 1, so the unattributed share is reported rather than assigned.",
            "`ca_t12_forown_area_en.csv` — the only NFI route to a private-land screen",
            "— is **not downloaded**, so no NFI-derived private-land area exists.",
            "",
            "## 11. What this does not establish",
            "",
            "- It does not establish a legal THLB anywhere. `usable_open = 0`",
            "  jurisdictions in the 13-jurisdiction inventory; BC's THLB is",
            "  access-restricted.",
            "- It does not replace the per-block land-base filter, and it does not",
            "  modify it or its artifacts.",
            "- It does not publish a national supply total.",
            "- It does not convert the product mix to area.",
            "- It does not resolve the FSD licence gap.",
            "",
            "## 12. Outputs",
            "",
            f"- `{REPORT_NAME}`",
            f"- `{JSON_NAME}`",
            f"- `{SERIES_NAME}`",
            "",
        ]
    )
    return "\n".join(lines)


def build_payload(data_root: Path, report_dir: Path) -> dict[str, Any]:
    """Compute every number the report and the JSON output carry."""
    series = load_harvest_series(data_root)
    year = HEADLINE_YEAR
    if year not in series.years:
        raise LandbaseProxyError(f"the FSD series has no {year} rows")

    national_area = series.area(year, "Canada")
    national_volume = series.volume(year, "Canada")
    if national_area is None or national_volume is None:
        raise LandbaseProxyError(f"the FSD series has no Canada row for {year}")
    national_yield = m3_per_ha(national_volume, national_area)
    if national_yield is None:
        raise LandbaseProxyError("the national implied yield is not computable")

    headline = headline_table(series, year)
    nfi_local = load_nfi_forest_land_ha(data_root)
    nfi_local_forest_land_ha = nfi_local["Forest land"]
    bc_aac = load_bc_aac(data_root)
    if year not in bc_aac:
        raise LandbaseProxyError(f"the BC AAC path has no {year} row")

    bc_area = series.area(year, "British Columbia")
    bc_volume = series.volume(year, "British Columbia")
    if bc_area is None or bc_volume is None:
        raise LandbaseProxyError(f"the FSD series has no British Columbia row for {year}")
    calibration = bc_calibration(BC_THLB_HA, bc_area, bc_volume, bc_aac[year])

    bc_calibrated_national = [
        {
            "basis": "BC THLB / BC actual harvest area",
            "rotation_years": calibration["implied_rotation_actual_years"],
            "national_land_base_ha": implied_land_base(
                national_area, calibration["implied_rotation_actual_years"]
            ),
        },
        {
            "basis": "BC THLB / BC AAC-implied harvest area",
            "rotation_years": calibration["implied_rotation_aac_years"],
            "national_land_base_ha": implied_land_base(
                national_area, calibration["implied_rotation_aac_years"]
            ),
        },
    ]

    fsd_2023_area = series.area(2023, "Canada")
    fsd_2023_volume = series.volume(2023, "Canada")
    if fsd_2023_area is None or fsd_2023_volume is None:
        raise LandbaseProxyError("the FSD series has no Canada row for 2023")
    vintage = [
        {
            "quantity": "national harvest area (ha)",
            "sof_2025": SOF_2025_2023_AREA_HA,
            "fsd": fsd_2023_area,
            "difference": SOF_2025_2023_AREA_HA - fsd_2023_area,
        },
        {
            "quantity": "national harvest volume (m3)",
            "sof_2025": SOF_2025_2023_VOLUME_M3,
            "fsd": fsd_2023_volume,
            "difference": SOF_2025_2023_VOLUME_M3 - fsd_2023_volume,
        },
    ]
    sof_sum_area = sum(area for area, _ in SOF_2025_2023_BY_JURISDICTION.values())
    sof_sum_volume = sum(volume for _, volume in SOF_2025_2023_BY_JURISDICTION.values())
    vintage.append(
        {
            "quantity": "SoF 2025 per-jurisdiction area sum vs its own national area (ha)",
            "sof_2025": sof_sum_area,
            "fsd": SOF_2025_2023_AREA_HA,
            "difference": sof_sum_area - SOF_2025_2023_AREA_HA,
        }
    )
    vintage.append(
        {
            "quantity": "SoF 2025 per-jurisdiction volume sum vs its own national volume (m3)",
            "sof_2025": sof_sum_volume,
            "fsd": SOF_2025_2023_VOLUME_M3,
            "difference": sof_sum_volume - SOF_2025_2023_VOLUME_M3,
        }
    )
    crown_2023, private_2023 = NFD_OWNERSHIP_AREA_HA[2023]
    vintage.append(
        {
            "quantity": "NFD Table 5.2 2023 crown + private vs SoF 2025 2023 national area (ha)",
            "sof_2025": SOF_2025_2023_AREA_HA,
            "fsd": crown_2023 + private_2023,
            "difference": SOF_2025_2023_AREA_HA - (crown_2023 + private_2023),
        }
    )

    permanent_eligible = load_screen_eligible_area(
        report_dir, PERMANENT_EXCLUSION_CASE
    )
    permanent_by_jurisdiction: list[dict[str, Any]] = []
    for code, eligible in sorted(permanent_eligible.items()):
        jurisdiction = next(
            (name for name, value in JURISDICTION_CODES.items() if value == code), None
        )
        area = None if jurisdiction is None else series.area(year, jurisdiction)
        implied = None if not area or eligible is None else eligible / area
        permanent_by_jurisdiction.append(
            {
                "code": code,
                "eligible_area_ha": eligible,
                "harvest_area_ha": area,
                "implied_rotation_years": implied,
                "rotation_flag": rotation_flag(implied),
            }
        )
    permanent_national_ha = sum(
        value for value in permanent_eligible.values() if value is not None
    )
    permanent_covered = sorted(
        code for code, value in permanent_eligible.items() if value is not None
    )

    comparison = [
        {
            "label": "screen `v3_core30` eligible area",
            "area_ha": SCREEN_V3_CORE30_ELIGIBLE_HA,
            "implied_rotation_years": SCREEN_V3_CORE30_ELIGIBLE_HA / national_area,
        },
        {
            "label": "`permanent_exclusions` eligible area",
            "area_ha": permanent_national_ha,
            "implied_rotation_years": permanent_national_ha / national_area,
        },
        {
            "label": "block-frame gross treed area",
            "area_ha": BLOCK_FRAME_GROSS_HA,
            "implied_rotation_years": BLOCK_FRAME_GROSS_HA / national_area,
        },
        {
            "label": "NFI forest land, researched figure",
            "area_ha": NFI_FOREST_LAND_RESEARCHED_HA,
            "implied_rotation_years": NFI_FOREST_LAND_RESEARCHED_HA / national_area,
        },
        {
            "label": "NFI forest land, local `ca_t4_for_area_en.csv`",
            "area_ha": nfi_local_forest_land_ha,
            "implied_rotation_years": nfi_local_forest_land_ha / national_area,
        },
    ]
    for row in bc_calibrated_national:
        comparison.append(
            {
                "label": f"BC-calibrated national land base ({row['basis']})",
                "area_ha": row["national_land_base_ha"],
                "implied_rotation_years": row["rotation_years"],
            }
        )
    for rotation in ROTATIONS:
        comparison.append(
            {
                "label": f"implied land base at {rotation} years",
                "area_ha": implied_land_base(national_area, rotation),
                "implied_rotation_years": float(rotation),
            }
        )

    screen_eligible = load_screen_eligible_area(report_dir, SCREEN_CASE)
    screen_by_jurisdiction: list[dict[str, Any]] = []
    for code, eligible in sorted(screen_eligible.items()):
        jurisdiction = next(
            (name for name, value in JURISDICTION_CODES.items() if value == code), None
        )
        area = None if jurisdiction is None else series.area(year, jurisdiction)
        screen_by_jurisdiction.append(
            {
                "code": code,
                "eligible_area_ha": eligible,
                "harvest_area_ha": area,
                "implied_rotation_years": (
                    None if not area or eligible is None else eligible / area
                ),
            }
        )


    ownership_area = [
        {
            "year": year_value,
            "crown_ha": crown,
            "private_ha": private,
            "sum_ha": crown + private,
        }
        for year_value, (crown, private) in sorted(NFD_OWNERSHIP_AREA_HA.items())
    ]
    share_sum = sum(NFI_OWNERSHIP_SHARES.values())

    return {
        "headline_year": year,
        "rotations": list(ROTATIONS),
        "anomaly_band": list(ANOMALY_BAND),
        "national": {
            "area_ha": national_area,
            "volume_m3": national_volume,
            "implied_m3_per_ha": national_yield,
        },
        "headline": headline,
        "national_series": [
            row for row in series_rows(series) if row["jurisdiction"] == "Canada"
        ],
        "series": series_rows(series),
        "bc_calibration": calibration,
        "bc_calibrated_national": bc_calibrated_national,
        "vintage_reconciliation": vintage,
        "comparison": comparison,
        "screen_implied_rotation_years": SCREEN_V3_CORE30_ELIGIBLE_HA / national_area,
        "screen_by_jurisdiction": screen_by_jurisdiction,
        "permanent_exclusion_case": PERMANENT_EXCLUSION_CASE,
        "permanent_exclusion_national_ha": permanent_national_ha,
        "permanent_exclusion_covered_jurisdictions": permanent_covered,
        "permanent_exclusion_implied_rotation_years": (
            permanent_national_ha / national_area
        ),
        "plausible_rotation_band": list(PLAUSIBLE_ROTATION_BAND),
        "permanent_exclusion_by_jurisdiction": permanent_by_jurisdiction,
        "product_volume_2019_m3": NFD_PRODUCT_VOLUME_2019_M3,
        "product_volume_2019_total_m3": sum(NFD_PRODUCT_VOLUME_2019_M3.values()),
        "ownership_area": ownership_area,
        "nfi_local_forest_land_ha": nfi_local_forest_land_ha,
        "nfi_local_area_table_ha": nfi_local,
        "nfi_forest_land_researched_ha": NFI_FOREST_LAND_RESEARCHED_HA,
        "nfi_ownership_shares": NFI_OWNERSHIP_SHARES,
        "nfi_ownership_share_sum": share_sum,
        "nfi_ownership_share_unattributed": 1.0 - share_sum,
        "sof_2025_2023_by_jurisdiction": {
            code: {"area_ha": area, "volume_m3": volume}
            for code, (area, volume) in SOF_2025_2023_BY_JURISDICTION.items()
        },
        "evidence_label": "published_statistics_derivation",
        "national_claim": False,
        "policy_grade": False,
        "supply_total_published": False,
        "legal_thlb": False,
    }


def write_outputs(payload: Mapping[str, Any], report_dir: Path) -> dict[str, str]:
    """Write the durable report, the JSON payload and the series CSV."""
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / REPORT_NAME
    json_path = report_dir / JSON_NAME
    series_path = report_dir / SERIES_NAME
    report_path.write_text(render_report(payload), encoding="utf-8")
    json_path.write_text(
        json.dumps(payload, indent=2, sort_keys=False, default=str) + "\n",
        encoding="utf-8",
    )
    rows: Sequence[Mapping[str, Any]] = payload["series"]
    with series_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return {
        "report": str(report_path),
        "json": str(json_path),
        "series": str(series_path),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root",
        type=Path,
        default=DEFAULT_DATA_ROOT,
        help=f"data root holding the local inputs (default {DEFAULT_DATA_ROOT})",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=DEFAULT_REPORT_DIR,
        help=f"directory for the durable report (default {DEFAULT_REPORT_DIR})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    payload = build_payload(Path(args.data_root), Path(args.report_dir))
    paths = write_outputs(payload, Path(args.report_dir))
    national = payload["national"]
    print(
        f"{payload['headline_year']} Canada: {national['area_ha']:,.0f} ha, "
        f"{national['volume_m3']:,.0f} m3, "
        f"{national['implied_m3_per_ha']:.2f} m3/ha"
    )
    print(
        "screen v3_core30 implied rotation: "
        f"{payload['screen_implied_rotation_years']:.2f} years"
    )
    for row in payload["bc_calibrated_national"]:
        print(
            f"BC-calibrated national land base ({row['basis']}): "
            f"{row['national_land_base_ha']:,.0f} ha at "
            f"{row['rotation_years']:.2f} years"
        )
    for name, path in paths.items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
