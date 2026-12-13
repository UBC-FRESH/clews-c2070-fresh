#!/usr/bin/env python3
"""Derive a defensible harvest target for the BC tile and write its profile and targets.

The tile's placeholder profile spreads a model-derived allocation over
62,347.15324117 ha of geometric subcell area. The tile's post-constraint
modelled managed contributing area is 7,584.018218 ha, measured on the FAIB
spatial layer, so the placeholder's area basis is roughly 8.2x too high.
This script replaces the target; it does not tune the lane.

Every input is read from disk and carries a file:line citation in the report.
Nothing is recalled from memory and no AAC is invented.

Two quantities that used to share one argument are kept apart:

* ``harvest_event_yield_m3_per_ha`` -- m3 per hectare of a harvest event, the
  BC observed FSD volume/area ratio. It converts an annual volume into an
  annual harvest area.
* ``spatial_allocation_density_m3_per_ha_per_year`` -- m3 per hectare per year,
  the placeholder's own model-derived allocation divided by its geometric
  subcell area. It is already an annual rate and has no harvest-event meaning.

LICENCE: the FAIB THLB is Access Only -- explicitly not the Open Government
Licence. A licence/redistribution review is required before publishing raw or
derived extracts (spatial-thlb/SOURCE_METADATA.md:41-43). That caveat is written
onto every artifact this script produces.
"""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
WS4_ROOT = Path("/srv/shared-data/gep/ws4")

LANDBASE_REPORT = SCRATCH / "bc_landbase_report.json"
THLB_REPORT = SCRATCH / "bc_thlb_37_report.json"
FSD_REPORT = SCRATCH / "fsd_harvest_series.json"
TSA_AAC_CSV = WS4_ROOT / "fresh-tsa-portal/config/tsa_aac.csv"
SUPPLY_NODES = (
    REPO_ROOT
    / "data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv"
)

NODE_ID = "K1|BC|S12"
TSA_CODE = "25"
TSA_NAME = "Haida Gwaii"
FAIB_PROJECT = "tsa_25_2020"
FAIB_TSR_YEAR = 2020
FAIB_VERSION_ID = 57
YEARS = 200
PERIOD_YEARS = 10
ACCOUNT = "product.HarvestedVolume.managed.Total.CC"

PRIMARY_KEY = "primary_tsa25_aac"
SECONDARY_KEY = "secondary_bc_observed"
SENSITIVITY_KEY = "sensitivity_placeholder_intensity"
EXPECTED_KEYS = (PRIMARY_KEY, SECONDARY_KEY, SENSITIVITY_KEY)

# The N1G footprint is not on disk. Only its volume effect is documented, so the
# numerator is post-transfer and the denominator is a 2020 surface.
N1G_LABEL = (
    "TSA 25 adjusted-AAC allocation scenario using the 2020 FAIB "
    "contributing-area share; post-2021 tenure alignment unverified."
)

FAIB_LICENCE = (
    "FAIB THLB is Access Only -- NOT the Open Government Licence; a "
    "licence/redistribution review is required before publishing raw or derived "
    "extracts (spatial-thlb/SOURCE_METADATA.md:41-43)."
)


class DerivationError(RuntimeError):
    """Raised when a derivation input is missing, inconsistent or non-finite."""


@dataclass(frozen=True)
class Derivation:
    """One fully computed derivation; pure data, no file handles."""

    key: str
    label: str
    basis: str
    note: str
    harvest_m3_per_year: float
    denominator_ha: float
    denominator_label: str
    tile_post_constraint_managed_contributing_area_ha: float
    tile_share_of_denominator: float
    target_m3_per_year: float
    profile_total_m3: float
    period_total_m3: float
    harvest_event_yield_m3_per_ha: float | None
    harvest_event_yield_label: str | None
    spatial_allocation_density_m3_per_ha_per_year: float | None
    spatial_allocation_density_label: str | None
    area_turnover_years_assuming_bc_harvest_yield: float | None
    area_turnover_note: str
    area_turnover_undefined_reason: str | None
    ratio_to_placeholder: float
    citations: tuple[str, ...]
    caveats: tuple[str, ...]


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise DerivationError(f"missing input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def read_aac(tsa_code: str) -> dict[str, object]:
    """Return the single published AAC row for one TSA, validated."""
    if not TSA_AAC_CSV.is_file():
        raise DerivationError(f"missing AAC table: {TSA_AAC_CSV}")
    matches: list[dict[str, object]] = []
    with TSA_AAC_CSV.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "tsa_code" not in reader.fieldnames:
            raise DerivationError(f"{TSA_AAC_CSV}: no tsa_code column")
        for line_number, row in enumerate(reader, start=2):
            if row["tsa_code"].strip().zfill(2) != tsa_code:
                continue
            matches.append(
                {
                    "file": str(TSA_AAC_CSV),
                    "line": line_number,
                    "tsa_code": row["tsa_code"].strip().zfill(2),
                    "tsa_name": row["tsa_name"].strip(),
                    "region": row["region"].strip(),
                    "aac_m3_per_year": float(row["aac_m3"]),
                    "effective_date": row["effective_date"].strip(),
                    "source_url": row["source_url"].strip(),
                }
            )
    if len(matches) != 1:
        raise DerivationError(
            f"expected exactly one AAC row for TSA {tsa_code} in {TSA_AAC_CSV}, "
            f"found {len(matches)}"
        )
    row = matches[0]
    try:
        date.fromisoformat(str(row["effective_date"]))
    except ValueError as error:
        raise DerivationError(
            f"{TSA_AAC_CSV}:{row['line']}: effective_date "
            f"{row['effective_date']!r} is not an ISO date"
        ) from error
    if not row["tsa_name"] or not row["source_url"]:
        raise DerivationError(
            f"{TSA_AAC_CSV}:{row['line']}: the AAC row carries no scope name or "
            "source URL, so its scope cannot be established"
        )
    require_finite("aac_m3_per_year", float(row["aac_m3_per_year"]))
    return row


def read_placeholder() -> dict[str, object]:
    """Return the placeholder node's model-derived allocation and its area basis."""
    if not SUPPLY_NODES.is_file():
        raise DerivationError(f"missing supply-node table: {SUPPLY_NODES}")
    with SUPPLY_NODES.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row["node_id"] == NODE_ID]
    if len(rows) != 1:
        raise DerivationError(f"expected one supply-node row for {NODE_ID}")
    node = rows[0]
    return {
        "file": str(SUPPLY_NODES.relative_to(REPO_ROOT)),
        "harvest_m3_per_year": float(node["harvest_m3"]),
        "area_basis": node["area_basis"],
        "evidence_label": node["evidence_label"],
        "sensitivity_only": node["sensitivity_only"],
        "geometric_subcell_area_ha": float(node["subcell_geometry_area_ha"]),
    }


def require_finite(name: str, value: object) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise DerivationError(f"{name} is not a number: {value!r}")
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise DerivationError(f"{name} is not finite: {value!r}")
    if number <= 0.0:
        raise DerivationError(f"{name} must be positive: {value!r}")
    return number


def derive(
    *,
    key: str,
    label: str,
    basis: str,
    note: str,
    harvest_m3_per_yr: float,
    denominator_ha: float,
    denominator_label: str,
    tile_ha: float,
    placeholder_m3: float,
    harvest_event_yield_m3_per_ha: float | None,
    harvest_event_yield_label: str | None,
    spatial_allocation_density_m3_per_ha_per_year: float | None,
    spatial_allocation_density_label: str | None,
    turnover_note: str | None,
    citations: tuple[str, ...],
    caveats: tuple[str, ...],
) -> Derivation:
    """Compute one derivation. Pure: no file access, no mutation, no printing."""
    harvest = require_finite(f"{key}.harvest_m3_per_yr", harvest_m3_per_yr)
    denominator = require_finite(f"{key}.denominator_ha", denominator_ha)
    tile = require_finite(f"{key}.tile_ha", tile_ha)
    placeholder = require_finite(f"{key}.placeholder_m3", placeholder_m3)
    if harvest_event_yield_m3_per_ha is None and (
        spatial_allocation_density_m3_per_ha_per_year is None
    ):
        raise DerivationError(f"{key}: neither conversion quantity was supplied")

    target = harvest * (tile / denominator)
    require_finite(f"{key}.target", target)

    turnover: float | None = None
    undefined_reason: str | None = None
    if harvest_event_yield_m3_per_ha is not None:
        yield_m3_per_ha = require_finite(
            f"{key}.harvest_event_yield_m3_per_ha", harvest_event_yield_m3_per_ha
        )
        if not turnover_note:
            raise DerivationError(
                f"{key}: a computed turnover must carry the algebra that produced it"
            )
        harvest_area_ha_per_yr = target / yield_m3_per_ha
        turnover = tile / harvest_area_ha_per_yr
    else:
        require_finite(
            f"{key}.spatial_allocation_density_m3_per_ha_per_year",
            spatial_allocation_density_m3_per_ha_per_year,
        )
        undefined_reason = (
            "undefined, not degenerate: the only conversion quantity available for "
            "this basis is a spatial allocation density in m3/(ha*yr), which is not "
            "a harvest-event yield in m3/ha, so dividing an annual rate by it does "
            "not produce a turnover time"
        )
        turnover_note = (
            "not computed: a turnover time needs a harvest-event yield in m3/ha; "
            "this basis supplies only an annual allocation density"
        )

    return Derivation(
        key=key,
        label=label,
        basis=basis,
        note=note,
        harvest_m3_per_year=harvest,
        denominator_ha=denominator,
        denominator_label=denominator_label,
        tile_post_constraint_managed_contributing_area_ha=tile,
        tile_share_of_denominator=tile / denominator,
        target_m3_per_year=target,
        profile_total_m3=target * YEARS,
        period_total_m3=target * PERIOD_YEARS,
        harvest_event_yield_m3_per_ha=harvest_event_yield_m3_per_ha,
        harvest_event_yield_label=harvest_event_yield_label,
        spatial_allocation_density_m3_per_ha_per_year=(
            spatial_allocation_density_m3_per_ha_per_year
        ),
        spatial_allocation_density_label=spatial_allocation_density_label,
        area_turnover_years_assuming_bc_harvest_yield=turnover,
        area_turnover_note=turnover_note,
        area_turnover_undefined_reason=undefined_reason,
        ratio_to_placeholder=target / placeholder,
        citations=tuple(citations),
        caveats=tuple(caveats),
    )


def validate_result_set(derivations: list[Derivation]) -> None:
    """Reject an incomplete or inconsistent set before anything is written."""
    keys = [item.key for item in derivations]
    if len(set(keys)) != len(keys):
        raise DerivationError(f"duplicate derivation keys: {keys}")
    missing = set(EXPECTED_KEYS) - set(keys)
    if missing:
        raise DerivationError(f"missing derivations: {sorted(missing)}")
    if not any(item.key == PRIMARY_KEY for item in derivations):
        raise DerivationError(f"no {PRIMARY_KEY} derivation")
    for item in derivations:
        if not item.label or not item.basis or not item.note:
            raise DerivationError(f"{item.key}: label, basis and note must be set")
        if not item.area_turnover_note:
            raise DerivationError(f"{item.key}: area_turnover_note must be set")
        if not item.citations:
            raise DerivationError(f"{item.key}: no citations")
        if not item.caveats:
            raise DerivationError(f"{item.key}: no caveats")
        require_finite(f"{item.key}.target_m3_per_year", item.target_m3_per_year)
        require_finite(f"{item.key}.profile_total_m3", item.profile_total_m3)
        if item.area_turnover_years_assuming_bc_harvest_yield is None:
            if item.area_turnover_undefined_reason is None:
                raise DerivationError(
                    f"{item.key}: a null turnover needs an undefined reason"
                )
        else:
            require_finite(
                f"{item.key}.area_turnover_years_assuming_bc_harvest_yield",
                item.area_turnover_years_assuming_bc_harvest_yield,
            )


def write_profile(path: Path, annual_m3: float) -> None:
    """Write the two-column profile the scheduler requires.

    The scheduler reads exactly ``offset,annual_m3``, so the profile cannot carry
    a notes column; provenance lives in the manifest instead.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["offset", "annual_m3"])
        for offset in range(YEARS):
            writer.writerow([offset, repr(annual_m3)])


def write_targets(path: Path, annual_m3: float, note: str) -> None:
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
                "notes": note,
            }
            for period in range(1, periods + 1)
        ]
    }
    path.write_text(json.dumps(targets, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    landbase = read_json(LANDBASE_REPORT)
    thlb = read_json(THLB_REPORT)
    fsd = read_json(FSD_REPORT)

    if landbase.get("node_id") != NODE_ID:
        raise DerivationError(
            f"{LANDBASE_REPORT}: node_id {landbase.get('node_id')!r} is not {NODE_ID!r}"
        )
    if str(landbase.get("tsa_code", "")).zfill(2) != TSA_CODE:
        raise DerivationError(
            f"{LANDBASE_REPORT}: tsa_code {landbase.get('tsa_code')!r} is not {TSA_CODE!r}"
        )
    faib = landbase["primary_land_base"]["thlb"]
    if faib["project_name"] != [FAIB_PROJECT]:
        raise DerivationError(
            f"{LANDBASE_REPORT}: FAIB project {faib['project_name']} is not "
            f"[{FAIB_PROJECT!r}]"
        )
    if faib["tsr_report_year"] != [FAIB_TSR_YEAR] or faib["thlb_version_id"] != [
        FAIB_VERSION_ID
    ]:
        raise DerivationError(
            f"{LANDBASE_REPORT}: FAIB vintage {faib['tsr_report_year']}/"
            f"{faib['thlb_version_id']} is not {FAIB_TSR_YEAR}/{FAIB_VERSION_ID}"
        )

    tsa25 = thlb["tsa25"]
    if str(tsa25["tsa_code"]).zfill(2) != TSA_CODE:
        raise DerivationError(f"{THLB_REPORT}: tsa25 entry is not TSA {TSA_CODE}")
    groups = tsa25["identity_groups"]
    if len(groups) != 1:
        raise DerivationError(
            f"{THLB_REPORT}: TSA 25 has {len(groups)} identity groups; the tile "
            "denominator must be a single published surface"
        )
    group = groups[0]
    if (
        group["project_name"] != FAIB_PROJECT
        or group["tsr_report_year"] != FAIB_TSR_YEAR
        or group["thlb_version_id"] != FAIB_VERSION_ID
    ):
        raise DerivationError(
            f"{THLB_REPORT}: TSA 25 identity {group} is not "
            f"{FAIB_PROJECT}/{FAIB_TSR_YEAR}/v{FAIB_VERSION_ID}"
        )
    if int(tsa25["rows_null_thlb_area_ha"]) != 0:
        raise DerivationError(
            f"{THLB_REPORT}: TSA 25 carries {tsa25['rows_null_thlb_area_ha']} null "
            "thlb_area_ha rows"
        )

    tile_ha = require_finite(
        "tile_post_constraint_managed_contributing_area_ha",
        float(landbase["split"]["managed_contributing_ha"]),
    )
    tsa25_faib_ha = require_finite(
        "tsa25_faib_spatial_contributing_area_ha", float(tsa25["thlb_area_ha"])
    )
    bc_faib_ha = require_finite("bc_faib_ha_37_gdb", float(thlb["bc_thlb_ha_37_gdb"]))

    aac = read_aac(TSA_CODE)
    if str(aac["tsa_name"]) != TSA_NAME:
        raise DerivationError(
            f"{TSA_AAC_CSV}:{aac['line']}: TSA {TSA_CODE} is named "
            f"{aac['tsa_name']!r}, expected {TSA_NAME!r}"
        )

    placeholder = read_placeholder()
    placeholder_m3 = require_finite(
        "placeholder_m3", float(placeholder["harvest_m3_per_year"])
    )
    placeholder_area_ha = require_finite(
        "placeholder_geometric_subcell_area_ha",
        float(placeholder["geometric_subcell_area_ha"]),
    )
    placeholder_density = placeholder_m3 / placeholder_area_ha

    bc_volume_mean = require_finite(
        "bc_volume_mean_2019_2024", float(fsd["bc_volume_m3_mean_2019_2024"])
    )
    bc_area_mean = require_finite(
        "bc_area_mean_2019_2024", float(fsd["bc_area_ha_mean_2019_2024"])
    )
    bc_yield = bc_volume_mean / bc_area_mean

    aac_citation = (
        f"{aac['file']}:{aac['line']} -- tsa_code {aac['tsa_code']} "
        f"{aac['tsa_name']} aac_m3={aac['aac_m3_per_year']:.0f} "
        f"effective {aac['effective_date']}"
    )
    faib_citation = (
        "spatial-thlb/tsa25/metadata.json -- project tsa_25_2020, tsr_report_year "
        "2020, thlb_version_id 57, thlb_ha 88098.7; recomputed from "
        "tsa25_thlb.gdb by sum_thlb_37.py"
    )
    tile_citation = (
        "bc_landbase_report.json split.managed_contributing_ha -- thlb_fact "
        "weighted after hard constraints, on the FAIB tsa_25_2020 surface"
    )
    fsd_citation = (
        "data/raw/nrcan_fsd/StatProfile_Management_volume_EN.csv and "
        "StatProfile_Management_harvest_EN.csv, 2019-2024 mean, British Columbia"
    )
    licence_caveat = (
        "The NRCan FSD CSVs carry no licence anywhere in the repo: no "
        "PROVENANCE.csv in data/raw/nrcan_fsd/, no metadata/source-inventory.csv "
        "row, and data/derived/national/harvest_basis/manifest.json records only "
        "a URL, a sha256 and a byte count."
    )
    n1g_caveat = (
        "POST-2021 TENURE ALIGNMENT UNVERIFIED: the AAC effective 2021-09-28 "
        "(272,061 m3/yr) is post-transfer and the FAIB denominator is the 2020 "
        "surface tsa_25_2020 v57, which is pre-transfer. First Nations Woodland "
        "Licence N1G is not on disk as a footprint, so no hectare can be removed "
        "from either side. The reconciled form would be 272061 x (T-r)/(D-R)."
    )
    n1g_direction = (
        "Direction of the possible error, without a magnitude: if the transferred "
        "area sits disproportionately outside the tile window the current target "
        "is too low; if it sits disproportionately inside the tile window the "
        "current target is too high; if it is proportionate to the FAIB spatial "
        "contributing area the target is unchanged."
    )

    derivations = [
        derive(
            key=PRIMARY_KEY,
            label=N1G_LABEL,
            basis=(
                "TSA 25 adjusted AAC (effective 2021-09-28) x (tile post-constraint "
                "modelled managed contributing area / TSA 25 FAIB spatial "
                "contributing area); both areas measured on the same tsa_25_2020 "
                "FAIB surface"
            ),
            note=(
                f"CONDITIONAL SCENARIO. {N1G_LABEL} Derived from the published TSA 25 "
                "adjusted AAC allocated by the FAIB spatial contributing-area "
                "share. is_published_base_case: false. is_aac: false -- the tile's "
                f"number is a share of a TSA figure, not an AAC itself. {n1g_direction} "
                f"{FAIB_LICENCE}"
            ),
            harvest_m3_per_yr=float(aac["aac_m3_per_year"]),
            denominator_ha=tsa25_faib_ha,
            denominator_label=(
                "TSA 25 FAIB spatial contributing area (tsa25_thlb.gdb, "
                "tsa_25_2020 v57)"
            ),
            tile_ha=tile_ha,
            placeholder_m3=placeholder_m3,
            harvest_event_yield_m3_per_ha=bc_yield,
            harvest_event_yield_label=(
                "BC observed harvest-event yield, 2019-2024 mean (FSD volume / FSD "
                "area); the AAC carries no area component, so BC's observed yield "
                "is the converter used for the area-turnover proxy"
            ),
            spatial_allocation_density_m3_per_ha_per_year=None,
            spatial_allocation_density_label=None,
            turnover_note=(
                "TSA-wide conditional proxy, not this tile's rotation: substituting "
                "target = AAC x (tile area / TSA area) gives turnover = "
                "TSA area x yield / AAC, so the tile area cancels and every tile in "
                "the TSA would receive the same number regardless of age structure, "
                "yield curves or species"
            ),
            citations=[aac_citation, faib_citation, tile_citation, fsd_citation],
            caveats=[
                FAIB_LICENCE,
                licence_caveat,
                n1g_caveat,
                n1g_direction,
                (
                    "Vintage: the AAC is effective 2021-09-28 and the FAIB surface "
                    "is tsa_25_2020 (TSR year 2020, version 57); the catalogue warns "
                    "the THLB area may not match the area the Chief Forester used in "
                    "the AAC determination (SOURCE_METADATA.md:55-58)."
                ),
                (
                    "The published TSR THLB benchmark for TSA 25 is 91,091 ha "
                    "(thlb_netdown.recipe.yaml:20) against the FAIB layer's "
                    "88,098.700 ha, a -3.285% difference "
                    "(SOURCE_METADATA.md:135). The FAIB layer is used as the "
                    "denominator because the numerator is measured on it."
                ),
            ],
        ),
        derive(
            key=SECONDARY_KEY,
            label=(
                "SECONDARY (b): BC observed harvest allocated by FAIB spatial "
                "contributing-area share"
            ),
            basis=(
                "BC observed harvest volume (2019-2024 mean) x (tile post-constraint "
                "modelled managed contributing area / BC FAIB spatial contributing "
                "area from the 37 FAIB geodatabases)"
            ),
            note=(
                "DERIVED TARGET (secondary). Derived from observed BC harvest "
                "volume allocated by the FAIB spatial contributing-area share. "
                "is_published_base_case: false. is_aac: false. The 37-layer "
                "denominator is a sum of published rows, not a validated "
                "non-overlapping provincial area. "
                f"{FAIB_LICENCE}"
            ),
            harvest_m3_per_yr=bc_volume_mean,
            denominator_ha=bc_faib_ha,
            denominator_label=(
                "BC FAIB spatial contributing area, sum of thlb_area_ha over 37 "
                "FAIB gdbs (not a validated non-overlapping provincial area)"
            ),
            tile_ha=tile_ha,
            placeholder_m3=placeholder_m3,
            harvest_event_yield_m3_per_ha=bc_yield,
            harvest_event_yield_label=(
                "BC observed harvest-event yield, 2019-2024 mean"
            ),
            spatial_allocation_density_m3_per_ha_per_year=None,
            spatial_allocation_density_label=None,
            turnover_note=(
                "BC-wide conditional proxy, not this tile's rotation: substituting "
                "target = BC observed harvest volume x (tile area / BC contributing "
                "area) gives turnover = BC contributing area x observed "
                "harvest-event yield / BC observed annual harvest volume, which "
                "simplifies to provincial contributing area / mean annual harvested "
                "area, so the tile area cancels and every tile in BC would receive "
                "the same number regardless of age structure, yield curves or species"
            ),
            citations=[fsd_citation, tile_citation, faib_citation],
            caveats=[
                FAIB_LICENCE,
                licence_caveat,
                (
                    "NOT A VALIDATED NON-OVERLAPPING PROVINCIAL AREA: TSA 12, 46 and "
                    "47 carry more than one (project_name, tsr_report_year, "
                    "thlb_version_id) group with is_active=1 "
                    "(SOURCE_METADATA.md:102-103), so the 37-layer sum adds published "
                    "rows without resolving overlap between groups."
                ),
                (
                    "NULL ROWS EXCLUDED, NOT ZERO-FILLED: TSA 16 has 47,655 null "
                    "thlb_area_ha rows, TSA 18 has 50,016 and TSA 23 has 15,901; "
                    "they contribute nothing to the sum."
                ),
                (
                    "LOWER BOUND DENOMINATOR: the FAIB dataset excludes most "
                    "area-based tenures (TFLs, woodlots, community forest "
                    "agreements, First Nation Woodland Licences) "
                    "(SOURCE_METADATA.md:60-62). Allocating all BC harvest volume "
                    "onto an undercounted area biases the per-hectare intensity "
                    "HIGH; the magnitude is unknown."
                ),
                (
                    "BC harvest fell from 54,292,867 m3 in 2019 to 38,876,568 m3 "
                    "in 2024, so the 2019-2024 mean sits above the 2024 level."
                ),
            ],
        ),
        derive(
            key=SENSITIVITY_KEY,
            label=(
                "SENSITIVITY ONLY (not a fix): the placeholder's own model-derived "
                "allocation density applied to the tile's area"
            ),
            basis=(
                "the placeholder's model-derived allocation divided by its own "
                "geometric subcell area, applied to the tile's post-constraint "
                "modelled managed contributing area"
            ),
            note=(
                "SENSITIVITY ONLY -- NOT OBSERVED-HARVEST-DERIVED AND NOT A FIX. "
                "This basis is the placeholder's model-derived allocation density, "
                "not observed or published harvest. is_published_base_case: false. "
                "is_aac: false. "
                f"{FAIB_LICENCE}"
            ),
            harvest_m3_per_yr=placeholder_density * tile_ha,
            denominator_ha=tile_ha,
            denominator_label=(
                "tile post-constraint modelled managed contributing area "
                "(density x area)"
            ),
            tile_ha=tile_ha,
            placeholder_m3=placeholder_m3,
            harvest_event_yield_m3_per_ha=None,
            harvest_event_yield_label=None,
            spatial_allocation_density_m3_per_ha_per_year=placeholder_density,
            spatial_allocation_density_label=(
                "the placeholder's own model-derived allocation density "
                f"({placeholder_m3} m3/yr over {placeholder_area_ha} ha of geometric "
                "subcell area)"
            ),
            turnover_note=None,
            citations=[
                f"{placeholder['file']} -- harvest_m3={placeholder_m3}, "
                f"area_basis={placeholder['area_basis']}, "
                f"evidence_label={placeholder['evidence_label']}, "
                f"subcell_geometry_area_ha={placeholder_area_ha}",
                tile_citation,
            ],
            caveats=[
                FAIB_LICENCE,
                (
                    "NOT A FIX AND NOT OBSERVED-HARVEST-DERIVED: the numerator is a "
                    "model-derived allocation (the source labels it model_estimate "
                    "and sensitivity_only), not observed harvest, and must not be "
                    "presented as the replacement target."
                ),
                (
                    "The area-turnover figure is undefined rather than degenerate: "
                    "the only conversion quantity here is an allocation density in "
                    "m3/(ha*yr), not a harvest-event yield in m3/ha."
                ),
            ],
        ),
    ]

    validate_result_set(derivations)

    entries: list[dict[str, object]] = []
    for item in derivations:
        profile_path = SCRATCH / f"profile_{item.key}.csv"
        targets_path = SCRATCH / f"targets_{item.key}.yaml"
        write_profile(profile_path, item.target_m3_per_year)
        write_targets(targets_path, item.target_m3_per_year, item.note)
        entry = asdict(item)
        entry["is_published_base_case"] = False
        entry["is_aac"] = False
        entry["profile_path"] = str(profile_path)
        entry["targets_path"] = str(targets_path)
        entry["profile_shape"] = (
            "flat: the single derived annual rate is held constant for 200 years"
        )
        entry["profile_shape_reason"] = (
            "the scheduler requires a 200-year annual series and no age-class or "
            "regeneration trajectory exists for this tile to shape it with; the "
            "tsa25-tsr-instance official run likewise holds a constant annual "
            "target (output/ws4_schedule_summary_official.json:7)"
        )
        entry["profile_note_column"] = (
            "absent by design: the scheduler reads exactly offset,annual_m3, so the "
            "profile CSV cannot carry a caveat; provenance is in the manifest"
        )
        entries.append(entry)

    report = {
        "node_id": NODE_ID,
        "tsa_code": TSA_CODE,
        "faib_licence": FAIB_LICENCE,
        "all_derivations_are_published_base_case": False,
        "all_derivations_are_aac": False,
        "tenure_alignment": {
            "status": "unverified",
            "licence": "N1G",
            "footprint_on_disk": False,
            "volume_side_on_disk": True,
            "pre_transfer_aac_m3_per_year": 398000.0,
            "pre_transfer_effective_date": "2020-10-27",
            "pre_transfer_citation": (
                "fresh-tsa-portal/data/tsr_reference/tsa-25/HG_MU_ra_2020.txt:167 -- "
                "'the new AAC for TSA 25 is 398 000 cubic metres'"
            ),
            "post_transfer_aac_m3_per_year": aac["aac_m3_per_year"],
            "post_transfer_effective_date": aac["effective_date"],
            "denominator_surface": "tsa_25_2020 v57 (2020, pre-transfer)",
            "searched": [
                "the repository and /srv/shared-data/gep/ws4/ for N1G",
                "the HectaresBC archive data_layers (no FNWL or woodland-licence "
                "layer exists; only adminunits_tfl, coal/mineral/placer/PNG tenure "
                "and ownership layers)",
                "the FAIB spatial-thlb SOURCE_METADATA.md and SOURCE_REGISTRY.json "
                "(the only FNWL entry is TSA 38's N2L exclusion)",
                "the TSA 25 TSR candidate facts (2,076 facts; no 2021 AAC "
                "determination document and no N1G fact)",
                "every managed-licence geodatabase on disk (only a TSA 26 Cariboo "
                "smoke download exists; it does not cover Haida Gwaii)",
            ],
            "reconciled_form": "272061 x (T - r) / (D - R)",
            "direction_of_possible_error": n1g_direction,
            "label": N1G_LABEL,
        },
        "placeholder": {
            "harvest_m3_per_year": placeholder_m3,
            "numerator_kind": "model-derived allocation",
            "area_basis": placeholder["area_basis"],
            "evidence_label": placeholder["evidence_label"],
            "sensitivity_only": placeholder["sensitivity_only"],
            "geometric_subcell_area_ha": placeholder_area_ha,
            "area_basis_error_factor_vs_tile_area": placeholder_area_ha / tile_ha,
            "volume_ratio_placeholder_over_primary": placeholder_m3
            / next(item for item in derivations if item.key == PRIMARY_KEY)
            .target_m3_per_year,
            "source": placeholder["file"],
        },
        "inputs": {
            "tile_post_constraint_managed_contributing_area_ha": tile_ha,
            "tsa25_faib_spatial_contributing_area_ha": tsa25_faib_ha,
            "bc_faib_ha_37_gdb": bc_faib_ha,
            "tsa25_published_aac_m3_per_year": aac["aac_m3_per_year"],
            "tsa25_aac_effective_date": aac["effective_date"],
            "bc_volume_m3_2019_2024_mean": bc_volume_mean,
            "bc_area_ha_2019_2024_mean": bc_area_mean,
            "bc_observed_harvest_event_yield_m3_per_ha_2019_2024_mean": bc_yield,
            "bc_volume_m3_2024": fsd["bc_volume_m3_2024"],
            "bc_area_ha_2024": fsd["bc_area_ha_2024"],
            "bc_observed_harvest_event_yield_m3_per_ha_2024": fsd[
                "bc_observed_intensity_m3_per_ha_2024"
            ],
        },
        "derivations": entries,
    }
    out = SCRATCH / "derivation_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DerivationError as error:
        print(f"DERIVATION FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
