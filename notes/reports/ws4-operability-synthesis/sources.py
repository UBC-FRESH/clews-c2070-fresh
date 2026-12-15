"""Boundary parsers: the four province artifacts -> one trusted Unit record.

Each province measures a different construct.  Nothing here normalises one
province's figure into another's construct; the source's own label and its own
definition travel with the row.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

SCRATCH = Path("/tmp/opencode")

ON_JSON = SCRATCH / "on_fmu/ontario_fmu_operable_area.json"
ON_DENOMINATOR_DIR = SCRATCH / "on_fmu/results"
QC_JSON = SCRATCH / "qc_bfec/report/qc_bfec_operable_by_unit.json"
MB_JSON = SCRATCH / "mb_operable/fmu_operable_table.json"
BC_JSON = SCRATCH / "bc_scale/report.json"

# The national forest envelope, identical in all four artifacts.
ENVELOPE_DEFINITION = (
    "SCANFI treed pixel (landcover 5/6/7) minus CPCAD protected and conserved "
    "areas minus Map of Forest Management classes 20/31/32/33/40/50, inside the "
    "unit polygon.  NOT a THLB and NOT harvestable area."
)

# Canonical construct keys.  Each is a distinct legal/operational construct.
DEFINITION_KEYS = {
    "ON_FMP3_AVAILABLE": "Table FMP-3 'Available (ha)' total",
    "QC_THEME8_INC_NOT_LOCK": "Woodstock theme 8 INC, minus _LOCK rows",
    "MB_WSA_HARVESTABLE_FLB": "Wood supply analysis 'Harvestable Forest Land Base'",
    "MB_WSA_NET_HARVESTABLE": "Wood supply analysis 'Net harvestable Forest Landbase'",
    "MB_WSA_OPERABLE_FLB": "Wood supply analysis 'Operable Forest Landbase'",
    "MB_FML2_MANAGED_AREA": "FML 2 forest model Table 10.1 'Managed Area'",
    "BC_FAIB_THLB": "FAIB Provincial Timber Harvesting Land Base, thlb_fact-weighted",
}

# Coarser construct families, for the definition-versus-province question.
DEFINITION_FAMILY = {
    "ON_FMP3_AVAILABLE": "plan table: available for timber production",
    "QC_THEME8_INC_NOT_LOCK": "model theme: included in actions and tracking",
    "MB_WSA_HARVESTABLE_FLB": "wood supply netdown",
    "MB_WSA_NET_HARVESTABLE": "wood supply netdown",
    "MB_WSA_OPERABLE_FLB": "wood supply netdown",
    "MB_FML2_MANAGED_AREA": "plan table: managed area of the model",
    "BC_FAIB_THLB": "timber harvesting land base",
}


@dataclass(frozen=True)
class Unit:
    """One management unit, with the figure its own jurisdiction published."""

    province: str
    unit_code: str
    unit_name: str
    figure_ha: float
    envelope_ha: float
    ratio: float
    definition_key: str
    definition_label: str
    definition_text: str
    source_document: str
    source_table: str
    vintage: str
    survived_envelope_check: bool
    gross_area_ha: float
    treed_ha: float
    excluded_ha: float
    mf_class_ha: dict[str, float] = field(default_factory=dict)
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.province}-{self.unit_code}"

    @property
    def definition_family(self) -> str:
        return DEFINITION_FAMILY[self.definition_key]

    @property
    def envelope_share_of_gross(self) -> float:
        return self.envelope_ha / self.gross_area_ha


def _load(path: Path) -> object:
    if not path.exists():
        raise FileNotFoundError(f"required source artifact missing: {path}")
    return json.loads(path.read_text())


# --------------------------------------------------------------------------
# Ontario
# --------------------------------------------------------------------------

def parse_ontario() -> list[Unit]:
    rows = _load(ON_JSON)
    if not isinstance(rows, list) or len(rows) != 39:
        raise ValueError(f"Ontario artifact is not a 39-row list: {type(rows)}")
    units = []
    for row in rows:
        taken = row["figure_taken"]
        denominator = _load(ON_DENOMINATOR_DIR / f"denominator_{row['key']}.json")
        mf = {str(k): float(v) for k, v in denominator["whole"]["mf_class_ha"].items()}
        units.append(Unit(
            province="ON",
            unit_code=row["fmu_code"],
            unit_name=row["fmu_name"],
            figure_ha=float(taken["ha"]),
            envelope_ha=float(row["envelope_ha"]),
            ratio=float(row["ratio"]),
            definition_key="ON_FMP3_AVAILABLE",
            definition_label=taken["label"],
            definition_text=taken["definition"],
            source_document=f"{row['plan']['title']} - {taken['source_document']}",
            source_table=f"{taken['table']} (PDF p.{taken['pdf_page']}, printed p.{taken['printed_page']})",
            vintage=row["plan"]["plan_period"],
            survived_envelope_check=bool(row["ratio_within_envelope"]),
            gross_area_ha=float(row["unit_area_ha_equal_area"]),
            treed_ha=float(row["treed_ha"]),
            excluded_ha=float(row["excluded_ha"]),
            mf_class_ha=mf,
            extra={
                "licence_holder": row["licence_holder"],
                "approval_date": row["plan"]["approval_date"],
                "coverage_gap_ha": float(row["coverage_gap_ha"]),
                "coverage_gap_share": float(row["coverage_gap_share"]),
                "figures_rejected": len(row["figures_rejected"]),
                "rejected_exceeding_envelope": sum(
                    1 for f in row["figures_rejected"] if f["exceeds_envelope"]),
            },
        ))
    return units


# --------------------------------------------------------------------------
# Quebec
# --------------------------------------------------------------------------

def parse_quebec() -> list[Unit]:
    rows = _load(QC_JSON)
    if not isinstance(rows, list) or len(rows) != 54:
        raise ValueError(f"Quebec artifact is not a 54-row list: {type(rows)}")
    units = []
    for row in rows:
        # The figure taken is INC minus _LOCK for every unit.  Two units' figures
        # exceed the envelope, so the artifact records no accepted figure for
        # them; the ratio of the figure taken is still the measured quantity.
        figure = float(row["inclus_unlocked_area_ha"])
        units.append(Unit(
            province="QC",
            unit_code=row["unit"],
            unit_name=row["model_name"],
            figure_ha=figure,
            envelope_ha=float(row["envelope_ha"]),
            ratio=float(row["ratio_inclus_unlocked"]),
            definition_key="QC_THEME8_INC_NOT_LOCK",
            definition_label="Superficie InclusActions - theme 8 code INC, minus _LOCK rows",
            definition_text=("INC = 'Inclus aux actions et aux variables de suivi', "
                             "the model's own OSUPINC output Superficie InclusActions, "
                             "with the _LOCK rows removed"),
            source_document=f"Woodstock bundle {row['projet']} ({row['url']})",
            source_table="theme 8 Inclus/Exclus, AREAS section; OSUPINC declaration",
            vintage=row["periode_application"],
            survived_envelope_check=row["accepted_area_ha"] is not None,
            gross_area_ha=float(row["footprint_area_ha"]),
            treed_ha=float(row["treed_ha"]),
            excluded_ha=float(row["excluded_ha"]),
            mf_class_ha={},
            extra={
                "territoire": row["territoire"],
                "region": row["region"],
                "model_area_ha": row["model_area_ha"],
                "inclus_area_ha": row["inclus_area_ha"],
                "locked_area_ha": row["locked_area_ha"],
                "contrainte_forp_area_ha": row["contrainte_forp_area_ha"],
                "geometry_area_ha": row["geometry_area_ha"],
                "tile_count": row["tile_count"],
                "aac_m3_per_year": row["aac_m3_per_year"],
                "aac_per_inclus_ha_m3": row["aac_per_inclus_ha_m3"],
                "aac_basis": row["aac_basis"],
                "schedule_available": row["schedule_available"],
                "schedule_solver_status": row["schedule_solver_status"],
                "schedule_periods": row["schedule_periods"],
                "scheduled_harvest_area_ha_per_year": row["scheduled_harvest_area_ha_per_year"],
                "scheduled_harvest_fraction_per_year": row["scheduled_harvest_fraction_per_year"],
                "scheduled_harvest_per_inclus_ha": row["scheduled_harvest_per_inclus_ha"],
                "scheduled_harvest_per_envelope_ha": row["scheduled_harvest_per_envelope_ha"],
            },
        ))
    return units


# --------------------------------------------------------------------------
# Manitoba
# --------------------------------------------------------------------------

_MB_DEFINITION_KEY_BY_LABEL = {
    "Harvestable Forest Land Base (ha) - wood supply analysis": "MB_WSA_HARVESTABLE_FLB",
    "Net harvestable Forest Landbase (ha) - wood supply analysis": "MB_WSA_NET_HARVESTABLE",
    "Operable Forest Landbase (ha) - wood supply analysis": "MB_WSA_OPERABLE_FLB",
    "Managed Area (ha) - FML 2 forest model": "MB_FML2_MANAGED_AREA",
}


def parse_manitoba() -> list[Unit]:
    artifact = _load(MB_JSON)
    rows = artifact["units"]
    if len(rows) != 17:
        raise ValueError(f"Manitoba artifact is not a 17-unit table: {len(rows)}")
    units = []
    for row in rows:
        chosen = row["chosen"]
        label = chosen["label"]
        if label not in _MB_DEFINITION_KEY_BY_LABEL:
            raise ValueError(f"unmapped Manitoba definition label: {label!r}")
        units.append(Unit(
            province="MB",
            unit_code=str(row["fmus"][0]),
            unit_name=" / ".join(sorted({p["section_name"] for p in row["layer"]})),
            figure_ha=float(chosen["ha"]),
            envelope_ha=float(row["envelope_ha"]),
            ratio=float(row["ratio"]),
            definition_key=_MB_DEFINITION_KEY_BY_LABEL[label],
            definition_label=label,
            definition_text=chosen["source_definition"],
            source_document=chosen["document"],
            source_table=f"{chosen['table']} (PDF p.{chosen['pdf_page']}, printed p.{chosen['printed_page']})",
            vintage=chosen["document_date"],
            survived_envelope_check=not row["no_figure_survived"],
            gross_area_ha=float(row["unit_area_ha_equal_area"]),
            treed_ha=float(row["treed_ha"]),
            excluded_ha=float(row["excluded_ha"]),
            mf_class_ha={str(k): float(v) for k, v in row["mf_class_ha"].items()},
            extra={
                "unit_note": row.get("unit_note", ""),
                "fml": sorted({p["fml"] for p in row["layer"]}),
                "figures_rejected": len(row["rejected"]),
                "rejected_exceeding_envelope": sum(
                    1 for f in row["rejected"] if f["exceeds_envelope"]),
            },
        ))
    return units


# --------------------------------------------------------------------------
# British Columbia
# --------------------------------------------------------------------------

def parse_british_columbia() -> list[Unit]:
    shares = _load(BC_JSON)["task3_shares"]
    if len(shares) != 37:
        raise ValueError(f"BC artifact is not a 37-TSA table: {len(shares)}")
    units = []
    for code in sorted(shares):
        row = shares[code]
        units.append(Unit(
            province="BC",
            unit_code=code,
            unit_name=row["tsa_name"],
            figure_ha=float(row["published_thlb_ha"]),
            envelope_ha=float(row["envelope_ha"]),
            ratio=float(row["share_thlb_over_envelope"]),
            definition_key="BC_FAIB_THLB",
            definition_label="FAIB Provincial Timber Harvesting Land Base, thlb_fact-weighted",
            definition_text=("The FAIB per-TSA THLB polygons, area-weighted by the "
                             "thlb_fact field; the published per-TSA total is the sum "
                             "of the FAIB layer's thlb_area_ha"),
            source_document="FAIB THLB per-TSA layers, /srv/shared-data/gep/ws4/spatial-thlb/tsa*/metadata.json",
            source_table=f"projects {row['project_names']}, {row['rows']:,} rows, "
                         f"{row['thlb_fact_nonnull_rows']:,} with non-null thlb_fact",
            vintage=", ".join(str(y) for y in row["vintage_years"]) or "not stated",
            survived_envelope_check=float(row["share_thlb_over_envelope"]) <= 1.0,
            gross_area_ha=float(row["inside_tsa_ha"]),
            treed_ha=float(row["treed_ha"]),
            excluded_ha=float(row["excluded_ha"]),
            mf_class_ha={},
            extra={
                "project_count": row["project_count"],
                "thlb_rows": row["rows"],
                "thlb_fact_nonnull_rows": row["thlb_fact_nonnull_rows"],
                "thlb_fact_null_rows": row["rows"] - row["thlb_fact_nonnull_rows"],
                "aflb_fact_nonnull_rows": row["aflb_fact_nonnull_rows"],
                "notes": row["notes"],
                "faib_gross_ha": row["gross_ha"],
            },
        ))
    return units


def parse_all() -> list[Unit]:
    """Every measured unit across the four provinces, in a stable order."""
    units = parse_ontario() + parse_quebec() + parse_manitoba() + parse_british_columbia()
    if len(units) != 147:
        raise ValueError(f"expected 147 units, parsed {len(units)}")
    return units
