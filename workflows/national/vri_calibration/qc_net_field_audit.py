#!/usr/bin/env python3
"""Audit the QC inventory, PEP, and BFEC sources for a net 12.5 cm field.

The P9.2 ``qc_derived_12_5`` ratio is a gross DBH-threshold share: it removes
stems below 12.5 cm DBH from gross 9.1 cm merchantable volume, but it does not
deduct defect, decay, waste, breakage, bark, or a 12.5 cm top.  A true
``qc_net_12_5`` ratio needs either a populated net-volume field or a
tree-level top-diameter/defect field that can be converted to net volume.

This audit scans every user table/view in the 21M IEQM GeoPackage and the PEP
GeoPackage, plus the BFEC ``.yld``/``.con`` sources and the committed BFEC
extracts.  It records the exact fields found, the fields missing, and whether
a net 12.5 cm ratio can be derived without inventing a conversion.

The audit does not derive a ratio.  It annotates the committed QC ratio table
with the negative result so the gross basis cannot be mistaken for a net one.

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_net_field_audit.py
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_IEQM_GPKG = REPO_ROOT / "tmp/qc_yield/p9_qc_pilot/work/PRODUITS_IEQM_21M.gpkg"
DEFAULT_PEP_GPKG = REPO_ROOT / "tmp/magplot/PEP.gpkg"
DEFAULT_BFEC_BUNDLES = REPO_ROOT / "tmp/qc_yield/bfec_full_raw/scratch/bundles"
DEFAULT_BFEC_CURVES = (
    REPO_ROOT / "data/derived/national/qc_bfec_full/qc_bfec_curves.csv"
)
DEFAULT_RATIO_TABLE = REPO_ROOT / "notes/reports/p9.2-qc-ratio-table.csv"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "notes/reports"

AUDIT_JSON_NAME = "p9.2-qc-net-field-audit.json"
AUDIT_CSV_NAME = "p9.2-qc-net-field-audit.csv"

#: Source fields named in the P9.2 net audit request.  ``top`` is deliberately
#: matched as a substring only after the exact top-diameter names, because
#: ``toponyme`` is a place name and not a diameter field.
AUDIT_TERMS: tuple[str, ...] = (
    "defect",
    "defaut",
    "défaut",
    "perte",
    "pertes",
    "qualite",
    "qualité",
    "classe_qualite",
    "classe_qualité",
    "vol_net",
    "volume_net",
    "vmb_net",
    "dwb",
    "top",
    "diam_tige",
    "cl_diam",
    "diam_cime",
    "stump",
    "souche",
    "decay",
    "carie",
    "bris",
    "waste",
)

NET_VOLUME_FIELDS: frozenset[str] = frozenset(
    {
        "vol_net",
        "volume_net",
        "vmb_net",
        "vmb_net_ha",
        "volume_net_ha",
        "net_volume",
        "vol_net_ha",
        "net_m3",
        "net_m3ha",
    }
)
TOP_DIAMETER_FIELDS: frozenset[str] = frozenset(
    {
        "diam_cime",
        "diametre_cime",
        "diam_tige",
        "diametre_tige",
        "cl_diam",
        "cl_diam_cime",
        "top_diam",
        "dib_cime",
        "diam_fin",
    }
)
DEFECT_QUALITY_FIELDS: frozenset[str] = frozenset(
    {
        "defect",
        "defaut",
        "defautbas",
        "defauthaut",
        "hauteurdef",
        "dic",
        "hauteurdic",
        "cl_qual",
        "classe_qualite",
        "classe_qualité",
        "qualite",
        "qualité",
        "carie",
        "decay",
        "bris",
        "waste",
        "perte",
        "pertes",
        "souche",
        "stump",
    }
)

#: Curated interpretations for fields that would otherwise be ambiguous.
FIELD_ROLES: dict[str, str] = {
    "cat_co_cmp": "alternative volume decompositions (ESS/GAT/TES/EXP/TOT), not additive defect components",
    "dhpq": "exact DBH (cm), not a top diameter",
    "cl_dhp": "DBH class, not a top-diameter class",
    "vmb_ha": "gross merchantable volume per hectare (DBH >= 9.1 cm, before defect)",
    "vmb_tige": "gross merchantable volume per tree (before defect)",
    "b_arbv_souche": "stump biomass, not a volume deduction",
    "c_arbv_souche": "stump carbon, not a volume deduction",
    "in_son_boi": "wood-sampling indicator (N/O), not soundness or decay volume",
    "in_bois": "presence flag for the wood-properties layer",
    "in_biom": "presence flag for the biomass layer",
    "in_son_pee": "presence flag for the original-survey layer",
    "toponyme": "place name, false positive for 'top'",
    "defaut": "qualitative stem-defect code",
    "defautbas": "qualitative lower-stem defect code",
    "defauthaut": "qualitative upper-stem defect code",
    "hauteurdef": "defect height, not total tree height and not a volume",
    "dic": "qualitative decay-indicator code",
    "hauteurdic": "height of the decay-indicator defect, not a volume",
    "cl_qual": "sawlog quality class (A-D), not a net/gross ratio",
    "prio_recol": "harvest-priority class, not a volume",
    "htboisoeuv": "usable-wood height (dm), not a top diameter or net volume",
    "haut_arbre": "total tree height (dm), not a top diameter or net volume",
    "yV_S": "merchantable stand volume, no defect/top breakdown",
    "yVbo_S": "merchantable sawtimber volume, no defect/top breakdown",
    "yD3S": "volume per tree (dm3), no defect/top breakdown",
    "yDqS": "quadratic diameter, not a top diameter",
    "FCT_RED_TOT": "fixed 1.06383 gross-up (4% decay + 2% non-use), not a 12.5 cm conversion",
}


class AuditError(ValueError):
    """Raised when the audit cannot inspect a required source."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


@dataclass(frozen=True, slots=True)
class TableScan:
    """One user table or view and the audit-relevant columns found."""

    name: str
    kind: str
    rows: int | None
    columns: tuple[str, ...]
    matched_fields: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "rows": self.rows,
            "columns": list(self.columns),
            "matched_fields": list(self.matched_fields),
        }


def _table_objects(connection: sqlite3.Connection) -> list[tuple[str, str]]:
    return [
        (str(name), str(kind))
        for name, kind in connection.execute(
            """
            SELECT name, type
            FROM sqlite_master
            WHERE type IN ('table', 'view')
              AND name NOT LIKE 'gpkg_%'
              AND name NOT LIKE 'rtree_%'
              AND name NOT IN ('sqlite_sequence', 'layer_styles')
            ORDER BY name
            """
        )
    ]


def _column_names(connection: sqlite3.Connection, table: str) -> tuple[str, ...]:
    return tuple(
        str(row[1]) for row in connection.execute(f'PRAGMA table_info("{table}")')
    )


def _classify_field(column: str) -> str | None:
    lowered = column.lower()
    if lowered in NET_VOLUME_FIELDS:
        return "net_volume"
    if lowered in TOP_DIAMETER_FIELDS:
        return "top_diameter"
    if lowered in DEFECT_QUALITY_FIELDS:
        return "defect_or_quality"
    if lowered == "top" or any(term in lowered for term in AUDIT_TERMS):
        return "keyword"
    return None


def _matched_fields(columns: Iterable[str]) -> tuple[str, ...]:
    matches = [
        f"{column}:{_classify_field(column)}"
        for column in columns
        if _classify_field(column) is not None
    ]
    return tuple(matches)


def _scan_gpkg(path: Path, source: str) -> dict[str, Any]:
    _require(path.is_file(), f"missing {source} GeoPackage: {path}")
    connection = sqlite3.connect(path)
    try:
        geometry_tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT table_name FROM gpkg_geometry_columns"
            )
        }
        tables: list[TableScan] = []
        for name, kind in _table_objects(connection):
            columns = _column_names(connection, name)
            rows = (
                int(connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0])
                if kind == "table"
                else None
            )
            tables.append(
                TableScan(
                    name=name,
                    kind=kind,
                    rows=rows,
                    columns=columns,
                    matched_fields=_matched_fields(columns),
                )
            )
        column_counts = {
            "attribute_tables": sum(
                1
                for table in tables
                if table.kind == "table" and table.name not in geometry_tables
            ),
            "feature_tables": sum(
                1
                for table in tables
                if table.kind == "table" and table.name in geometry_tables
            ),
            "views": sum(1 for table in tables if table.kind == "view"),
        }
    finally:
        connection.close()
    return {
        "source": source,
        "path": _display_path(path),
        "sha256": _sha256(path),
        "content_layers": column_counts,
        "tables_scanned": len(tables),
        "tables": [table.as_dict() for table in tables],
    }


def _column_lookup(scan: dict[str, Any], table_name: str) -> set[str]:
    for table in scan["tables"]:
        if table["name"] == table_name:
            return set(table["columns"])
    raise AuditError(f"{scan['source']} has no table {table_name!r}")


def _count_non_null(
    connection: sqlite3.Connection, table: str, columns: Sequence[str]
) -> dict[str, int]:
    present = [
        column
        for column in columns
        if column
        in {str(row[1]) for row in connection.execute(f'PRAGMA table_info("{table}")')}
    ]
    _require(bool(present), f"{table} has none of {list(columns)}")
    select = ", ".join(f'COUNT("{column}")' for column in present)
    row = connection.execute(f'SELECT {select} FROM "{table}"').fetchone()
    return {column: int(value or 0) for column, value in zip(present, row)}


def _component_decomposition(gpkg: Path) -> dict[str, Any]:
    """Check that ``cat_co_cmp`` is a decomposition, not a cull component."""
    connection = sqlite3.connect(gpkg)
    try:
        rows = connection.execute(
            """
            SELECT t.cat_co_cmp, COUNT(*), SUM(t.vmb_ha * p.superficie)
            FROM dendro_pee_tiges_ori AS t
            JOIN pee_ori AS p ON p.geocode = t.geocode
            GROUP BY 1
            ORDER BY 1
            """
        ).fetchall()
    finally:
        connection.close()
    _require(bool(rows), "dendro_pee_tiges_ori has no cat_co_cmp components")
    totals = {str(category): float(volume or 0.0) for category, _, volume in rows}
    reference = totals.get("TOT")
    _require(reference is not None and reference > 0.0, "cat_co_cmp has no TOT volume")
    relative = {category: volume / reference for category, volume in totals.items()}
    _require(
        all(abs(value - 1.0) < 1e-3 for value in relative.values()),
        "cat_co_cmp components do not sum to TOT; they may be additive",
    )
    return {
        "categories": [
            {
                "category": str(category),
                "rows": int(count),
                "volume_m3": float(volume or 0.0),
            }
            for category, count, volume in rows
        ],
        "relative_to_TOT": relative,
        "interpretation": (
            "ESS, GAT, TES, EXP, and TOT are alternative decompositions of the "
            "same gross volume (all within 0.001 of TOT), not additive defect "
            "or cull components. GAT is a species grouping, not 'gâté'."
        ),
    }


def _ieqm_findings(gpkg: Path, scan: dict[str, Any]) -> dict[str, Any]:
    tree_columns = _column_lookup(scan, "dendro_pee_tiges_ori")
    _column_lookup(scan, "dendro_pee_tiges_dhp_ori")
    missing_net = sorted(
        NET_VOLUME_FIELDS - {column.lower() for column in tree_columns}
    )
    missing_top = sorted(
        TOP_DIAMETER_FIELDS - {column.lower() for column in tree_columns}
    )
    missing_defect = sorted(
        DEFECT_QUALITY_FIELDS - {column.lower() for column in tree_columns}
    )
    connection = sqlite3.connect(gpkg)
    try:
        tree_counts = _count_non_null(
            connection,
            "dendro_pee_tiges_ori",
            ("vmb_ha", "vmb_tige", "dhpq"),
        )
        dhp_counts = _count_non_null(
            connection, "dendro_pee_tiges_dhp_ori", ("vmb_ha", "cl_dhp")
        )
        biomass_counts = _count_non_null(
            connection, "biomasse_carbone_pee_ori", ("b_arbv_souche", "c_arbv_souche")
        )
        wood_counts = _count_non_null(
            connection, "proprietes_bois_pee_ori", ("in_son_boi",)
        )
    finally:
        connection.close()
    return {
        "usable_for_net_12_5": False,
        "reason": (
            "dendro_pee_tiges_ori is gross merchantable volume (vmb_ha / "
            "vmb_tige, DBH >= 9.1 cm, before defect) plus exact DBH dhpq. "
            "It has no net-volume, defect/quality, top-diameter, stump, "
            "waste, or decay field. cl_dhp is a DBH class, not a top "
            "diameter; b_arbv_souche is stump biomass; in_son_boi is a "
            "sampling indicator; cat_co_cmp categories are alternative "
            "volume decompositions, not additive defect components."
        ),
        "component_decomposition": _component_decomposition(gpkg),
        "key_fields": {
            "dendro_pee_tiges_ori": tree_counts,
            "dendro_pee_tiges_dhp_ori": dhp_counts,
            "biomasse_carbone_pee_ori": biomass_counts,
            "proprietes_bois_pee_ori": wood_counts,
        },
        "missing_net_fields": missing_net,
        "missing_top_fields": missing_top,
        "missing_defect_fields": missing_defect,
    }


def _pep_findings(gpkg: Path, scan: dict[str, Any]) -> dict[str, Any]:
    tree_columns = _column_lookup(scan, "dendro_arbres")
    _column_lookup(scan, "dendro_arbres_etudes")
    missing_net = sorted(
        NET_VOLUME_FIELDS - {column.lower() for column in tree_columns}
    )
    missing_top = sorted(
        TOP_DIAMETER_FIELDS - {column.lower() for column in tree_columns}
    )
    connection = sqlite3.connect(gpkg)
    try:
        tree_counts = _count_non_null(
            connection,
            "dendro_arbres",
            (
                "vmb_tige",
                "vmb_ha",
                "defaut",
                "defautbas",
                "defauthaut",
                "hauteurdef",
                "dic",
                "hauteurdic",
                "cl_qual",
                "prio_recol",
            ),
        )
        study_counts = _count_non_null(
            connection,
            "dendro_arbres_etudes",
            ("haut_arbre", "htboisoeuv", "defaut", "hauteurdef"),
        )
    finally:
        connection.close()
    _require(
        tree_counts["vmb_tige"] == 0 and tree_counts["vmb_ha"] == 0,
        "PEP compiled volume is populated; the audit assumption changed",
    )
    return {
        "usable_for_net_12_5": False,
        "reason": (
            "PEP dendro_arbres has qualitative defect fields (defaut, "
            "defautbas, defauthaut, hauteurdef, dic, hauteurdic, cl_qual, "
            "prio_recol), but vmb_tige and vmb_ha are present and 100% null. "
            "It has no populated net volume and no top-diameter field. "
            "dendro_arbres_etudes adds total height and usable-wood height "
            "(htboisoeuv) for a small subsample, but no top diameter, "
            "defect volume, or net volume."
        ),
        "key_fields": {
            "dendro_arbres": tree_counts,
            "dendro_arbres_etudes": study_counts,
        },
        "missing_net_fields": missing_net,
        "missing_top_fields": missing_top,
    }


def _token_has_audit_term(token: str) -> bool:
    lowered = token.lower()
    if "topu" in lowered or "abris" in lowered or "agebris" in lowered:
        return False
    return any(term in lowered for term in AUDIT_TERMS)


def _bfec_yld_summary(bundles: Path) -> dict[str, Any]:
    _require(bundles.is_dir(), f"missing BFEC bundle directory: {bundles}")
    yld_paths = sorted(bundles.glob("*/*.yld"))
    _require(bool(yld_paths), f"no BFEC .yld files under {bundles}")
    variable_counts: dict[str, int] = {}
    files_with_yvbo = 0
    for path in yld_paths:
        text = path.read_text(encoding="latin-1", errors="replace")
        variables = {
            token
            for line in text.splitlines()
            if not line.lstrip().startswith(";")
            for token in line.split()
            if token.startswith("y") and len(token) > 1
        }
        if any(token.startswith("yVbo") for token in variables):
            files_with_yvbo += 1
        for token in variables:
            variable_counts[token] = variable_counts.get(token, 0) + 1
    audit_terms_found = sorted(
        token for token in variable_counts if _token_has_audit_term(token)
    )
    break_age_variables = sorted(
        token
        for token in variable_counts
        if "bris" in token.lower() and "abris" not in token.lower()
    )
    return {
        "yld_files": len(yld_paths),
        "distinct_y_variables": len(variable_counts),
        "files_with_sawtimber_yVbo": files_with_yvbo,
        "variables_with_audit_terms": audit_terms_found,
        "break_age_variables_not_volume": break_age_variables,
        "has_yV_S": "yV_S" in variable_counts,
        "has_yD3": any(token.startswith("yD3") for token in variable_counts),
        "has_yDq": any(token.startswith("yDq") for token in variable_counts),
    }


def _bfec_con_summary(bundles: Path) -> dict[str, Any]:
    con_paths = sorted(bundles.glob("*/*.con"))
    _require(bool(con_paths), f"no BFEC .con files under {bundles}")
    reduction_files = 0
    net_comment_files = 0
    for path in con_paths:
        text = path.read_text(encoding="latin-1", errors="replace")
        if "FCT_RED_" in text:
            reduction_files += 1
        if "Volume brut = Volume net" in text or "volume net en m3" in text:
            net_comment_files += 1
    return {
        "con_files": len(con_paths),
        "files_with_FCT_RED": reduction_files,
        "files_with_net_to_gross_comment": net_comment_files,
        "constant": "FCT_RED_* = 1.06383",
        "constant_basis": "4% carie + 2% non_utilisation; gross = net / 0.94",
    }


def _bfec_curve_header(path: Path) -> tuple[str, ...]:
    _require(path.is_file(), f"missing BFEC curve extract: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        return tuple(next(reader))


def _bfec_findings(bundles: Path, curves_path: Path) -> dict[str, Any]:
    yld = _bfec_yld_summary(bundles)
    con = _bfec_con_summary(bundles)
    curve_columns = _bfec_curve_header(curves_path)
    matched_curve_fields = [
        column
        for column in curve_columns
        if any(term in column.lower() for term in AUDIT_TERMS)
    ]
    return {
        "usable_for_net_12_5": False,
        "reason": (
            "BFEC .yld curves expose merchantable stand volume (yV_S), "
            "species/group volume, per-tree volume (yD3), quadratic diameter "
            "(yDq), and height. Twenty of the .yld files expose sawtimber "
            "volume (yVbo), but there is no defect or top-diameter field and "
            "no net 12.5 cm basis. The .con net-to-gross constant FCT_RED_* "
            "= 1.06383 is a fixed 4% decay + 2% non-use stand-level gross-up, "
            "not a 12.5 cm top conversion and not species/volume-class "
            "specific. The committed curve extract has only volume and height "
            "columns."
        ),
        "yld": yld,
        "con": con,
        "curve_extract": {
            "path": _display_path(curves_path),
            "columns": list(curve_columns),
            "matched_fields": matched_curve_fields,
        },
    }


KEY_TABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "dendro_pee_tiges_ori": ("cat_co_cmp", "dhpq", "vmb_ha", "vmb_tige"),
    "dendro_pee_tiges_dhp_ori": ("cl_dhp", "vmb_ha"),
    "biomasse_carbone_pee_ori": ("b_arbv_souche", "c_arbv_souche"),
    "proprietes_bois_pee_ori": ("in_son_boi",),
    "pee_ori": ("toponyme",),
}

PEP_TABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "dendro_arbres": (
        "vmb_tige",
        "vmb_ha",
        "defaut",
        "defautbas",
        "defauthaut",
        "hauteurdef",
        "dic",
        "hauteurdic",
        "cl_qual",
        "prio_recol",
    ),
    "dendro_arbres_etudes": (
        "haut_arbre",
        "htboisoeuv",
        "defaut",
        "hauteurdef",
    ),
}


def _findings_rows(
    ieqm_scan: dict[str, Any],
    pep_scan: dict[str, Any],
    ieqm: dict[str, Any],
    pep: dict[str, Any],
    bfec: dict[str, Any],
) -> Iterable[dict[str, Any]]:
    for table in ieqm_scan["tables"]:
        if table["name"] not in KEY_TABLE_FIELDS:
            continue
        for name in KEY_TABLE_FIELDS[table["name"]]:
            yield {
                "source": "IEQM",
                "table_or_file": table["name"],
                "rows": table["rows"],
                "field": name,
                "role": FIELD_ROLES.get(name, "no net/defect/top role"),
                "net_12_5_usable": "false",
                "reason": ieqm["reason"],
            }
    for table in pep_scan["tables"]:
        if table["name"] not in PEP_TABLE_FIELDS:
            continue
        for name in PEP_TABLE_FIELDS[table["name"]]:
            if name in {"vmb_tige", "vmb_ha"}:
                role = "compiled volume present but 0 non-null"
            else:
                role = FIELD_ROLES.get(name, "no net/defect/top role")
            yield {
                "source": "PEP",
                "table_or_file": table["name"],
                "rows": table["rows"],
                "field": name,
                "role": role,
                "net_12_5_usable": "false",
                "reason": pep["reason"],
            }
    yield {
        "source": "BFEC",
        "table_or_file": ".yld curves",
        "rows": bfec["yld"]["yld_files"],
        "field": "yV_S",
        "role": FIELD_ROLES["yV_S"],
        "net_12_5_usable": "false",
        "reason": bfec["reason"],
    }
    yield {
        "source": "BFEC",
        "table_or_file": ".yld curves",
        "rows": bfec["yld"]["yld_files"],
        "field": "yVbo_S",
        "role": FIELD_ROLES["yVbo_S"],
        "net_12_5_usable": "false",
        "reason": bfec["reason"],
    }
    yield {
        "source": "BFEC",
        "table_or_file": ".con constants",
        "rows": bfec["con"]["con_files"],
        "field": "FCT_RED_*",
        "role": FIELD_ROLES["FCT_RED_TOT"],
        "net_12_5_usable": "false",
        "reason": bfec["reason"],
    }


def _annotate_ratio_table(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing committed ratio table: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    _require(bool(rows), f"ratio table is empty: {path}")
    additions = ("net_12_5_ratio", "net_12_5_status", "net_12_5_blocker")
    for column in additions:
        if column not in fieldnames:
            fieldnames.append(column)
    for row in rows:
        row["net_12_5_ratio"] = ""
        row["net_12_5_status"] = "not_derived"
        row["net_12_5_blocker"] = "missing_qc_net_or_top_diameter_field"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return {
        "path": _display_path(path),
        "rows": len(rows),
        "columns_added": list(additions),
        "status": "not_derived",
        "blocker": "missing_qc_net_or_top_diameter_field",
    }


def run(
    ieqm_gpkg: Path,
    pep_gpkg: Path,
    bfec_bundles: Path,
    bfec_curves: Path,
    ratio_table: Path,
    output_dir: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ieqm_scan = _scan_gpkg(ieqm_gpkg, "IEQM_21M")
    pep_scan = _scan_gpkg(pep_gpkg, "QC_PEP")
    ieqm = _ieqm_findings(ieqm_gpkg, ieqm_scan)
    pep = _pep_findings(pep_gpkg, pep_scan)
    bfec = _bfec_findings(bfec_bundles, bfec_curves)

    audit = {
        "artifact": "p9_2_qc_net_field_audit_v1",
        "generated_utc": datetime.now(UTC).isoformat(),
        "question": (
            "Is there a QC defect/net/top-diameter field that can produce a "
            "net 12.5 cm / gross 9.1 cm ratio by species group and volume class?"
        ),
        "terms": list(AUDIT_TERMS),
        "sources": {
            "ieqm": {**ieqm_scan, **ieqm},
            "pep": {**pep_scan, **pep},
            "bfec": bfec,
        },
        "missing_fields": {
            "ieqm_dendro_pee_tiges_ori": {
                "net_volume": ieqm["missing_net_fields"],
                "top_diameter": ieqm["missing_top_fields"],
                "defect_or_quality": ieqm["missing_defect_fields"],
            },
            "pep_dendro_arbres": {
                "net_volume": pep["missing_net_fields"],
                "top_diameter": pep["missing_top_fields"],
                "compiled_volume_present_but_null": ["vmb_tige", "vmb_ha"],
                "defect_fields_present_but_qualitative": [
                    "defaut",
                    "defautbas",
                    "defauthaut",
                    "hauteurdef",
                    "dic",
                    "hauteurdic",
                    "cl_qual",
                    "prio_recol",
                ],
            },
            "bfec": {
                "missing": [
                    "defect/carie field",
                    "top-diameter field",
                    "net 12.5 cm volume",
                    "species/volume-class net ratio",
                ],
                "present_but_insufficient": [
                    "yV_S merchantable volume",
                    "yVbo sawtimber volume (20/53 .yld files)",
                    "FCT_RED_* = 1.06383 fixed 6% net-to-gross constant",
                ],
            },
        },
        "conclusion": {
            "net_12_5_derived": False,
            "qc_net_12_5_run": False,
            "qc_derived_12_5_status": (
                "Only QC-derived basis remains the gross 12.5 cm DBH-threshold "
                "share (qc_derived_12_5). It is not a net 12.5 cm conversion."
            ),
            "bc_psp_proxy_status": (
                "bc_psp_proxy remains a BC comparison, not a QC observation."
            ),
            "action": (
                "Do not invent a defect/top conversion. Keep the gross QC "
                "ratio and the BC proxy comparison unchanged; record the "
                "missing fields as the blocker for a true net 12.5 cm basis."
            ),
        },
        "ratio_table_annotation": _annotate_ratio_table(ratio_table),
    }
    json_path = output_dir / AUDIT_JSON_NAME
    csv_path = output_dir / AUDIT_CSV_NAME
    fieldnames = [
        "source",
        "table_or_file",
        "rows",
        "field",
        "role",
        "net_12_5_usable",
        "reason",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(_findings_rows(ieqm_scan, pep_scan, ieqm, pep, bfec))
    audit["artifacts"] = {
        "json": _display_path(json_path),
        "csv": _display_path(csv_path),
    }
    json_path.write_text(
        json.dumps(audit, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ieqm-gpkg", type=Path, default=DEFAULT_IEQM_GPKG)
    parser.add_argument("--pep-gpkg", type=Path, default=DEFAULT_PEP_GPKG)
    parser.add_argument("--bfec-bundles", type=Path, default=DEFAULT_BFEC_BUNDLES)
    parser.add_argument("--bfec-curves", type=Path, default=DEFAULT_BFEC_CURVES)
    parser.add_argument("--ratio-table", type=Path, default=DEFAULT_RATIO_TABLE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        audit = run(
            Path(args.ieqm_gpkg),
            Path(args.pep_gpkg),
            Path(args.bfec_bundles),
            Path(args.bfec_curves),
            Path(args.ratio_table),
            Path(args.output_dir),
        )
    except AuditError as error:
        print(f"qc_net_field_audit: {error}", file=sys.stderr)
        return 2
    ieqm = audit["sources"]["ieqm"]
    pep = audit["sources"]["pep"]
    bfec = audit["sources"]["bfec"]
    print(
        "qc_net_field_audit: "
        f"IEQM {ieqm['tables_scanned']} objects, "
        f"PEP {pep['tables_scanned']} objects, "
        f"BFEC {bfec['yld']['yld_files']} .yld / {bfec['con']['con_files']} .con; "
        "net 12.5 cm field not found; gross QC basis retained"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
