#!/usr/bin/env python3
"""Build the QC stem-only taper basis for the P9.3 curve comparison.

The script applies the Quebec Schneider (2013) fixed-effect stem taper to the
measured PEP tree list and computes, for every supported tree,

    total = taper.total_volume_m3(dbh_cm, height_m, stump_height_m=0.15)
    h9    = height where taper.diameter_inside_bark_cm(dbh_cm, height_m, h) = 9
    merch = taper.volume_between_m3(dbh_cm, height_m, 0.15, h9)

with ``0 <= merch <= total``.  Trees are weighted by
``expansion_factor_stems_ha`` and aggregated by species and P9.3 group:

    spruce_fir: EPB, EPN, EPR, SAB
    deciduous: BOP, PEG, PET
    conifer_mixed: THO (supporting only)
    pine/larch: no taper species in this tree list (not available)

The resulting ratio is

    ratio = sum(merch_m3 * expansion) / sum(total_m3 * expansion).

This is a **partial** QC basis: the taper is stem-only and under-bark, while QC
VRI ``vmb_ha`` includes branches and uses a 9.0 cm outside-bark top.  The
residual branch/bark difference remains and the conversion is not a full
like-for-like calibration.  No adjustment factor is applied to any curve.

Outputs
-------
``tmp/qc_yield/qc_taper_basis/tree_taper.csv``
``tmp/qc_yield/qc_taper_basis/species_ratios.csv``
``tmp/qc_yield/qc_taper_basis/summary.json``
``tmp/qc_yield/qc_taper_basis/REPORT.md``

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_taper_basis.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
TREE_LIST_PATH = (
    REPO_ROOT
    / "data/derived/national/bucking/qc_pep_validation_v0/tree_list.csv"
)
TAPER_REGISTRY_PATH = (
    REPO_ROOT
    / "workflows/national/bucking/rules/qc_schneider2013_taper.csv"
)
OUTPUT_DIR = REPO_ROOT / "tmp/qc_yield/qc_taper_basis"
STATUS = "qc_taper_stem_merch_9cm_partial"

GROUP_SPECIES = {
    "spruce_fir": ("EPB", "EPN", "EPR", "SAB"),
    "deciduous": ("BOP", "PEG", "PET"),
    "conifer_mixed": ("THO",),
}
SPECIES_GROUP = {
    species: group
    for group, species_list in GROUP_SPECIES.items()
    for species in species_list
}
SUPPORTING_GROUPS = ("pine", "larch")
BISECTION_ITERATIONS = 100
STUMP_HEIGHT_M = 0.15
TOP_DIAMETER_CM = 9.0

CAVEATS = [
    (
        "The Schneider 2013 taper is stem-only and under-bark; QC VRI "
        "vmb_ha includes branches and uses a 9.0 cm outside-bark top. The "
        "residual branch/bark difference remains."
    ),
    (
        "The VRI stump is 15 cm; the taper merchantable volume starts at "
        "0.15 m. The stump convention is aligned but the top-bark/branch "
        "difference is not."
    ),
    (
        "Pine and larch have no PEP taper species in this tree list; their "
        "taper-basis ratios are not available."
    ),
    (
        "This is a partial taper basis, not a full like-for-like calibration. "
        "No factor is applied to any curve and no lock is performed."
    ),
]


class TaperBasisError(RuntimeError):
    """Raised when the taper basis cannot be computed under its contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TaperBasisError(message)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _safe_total_volume(taper: Any, dbh_cm: float, height_m: float) -> tuple[float, str]:
    """Use total_volume_m3; retry with an epsilon endpoint on its rounding bug.

    ``Schneider2013Taper.volume_between_m3`` can evaluate its final Simpson
    ordinate a few ulps above ``height_m`` on some heights, which raises
    ``TaperRegistryError``.  The retry keeps the same taper/integration and
    moves the upper endpoint one ulp below the height; the omitted sliver is
    negligible and the fallback is counted in the summary.
    """
    from workflows.national.bucking.schneider2013 import TaperRegistryError

    try:
        return (
            float(
                taper.total_volume_m3(
                    dbh_cm, height_m, stump_height_m=STUMP_HEIGHT_M
                )
            ),
            "default",
        )
    except TaperRegistryError as error:
        if "height section" not in str(error):
            raise
        endpoint = math.nextafter(float(height_m), 0.0)
        return (
            float(
                taper.volume_between_m3(
                    dbh_cm,
                    height_m,
                    STUMP_HEIGHT_M,
                    endpoint,
                )
            ),
            "endpoint_epsilon_fallback",
        )


def _height_at_nine_cm(
    taper: Any, dbh_cm: float, height_m: float
) -> tuple[float, float, str]:
    """Return ``(h9, merch_m3, status)`` for one taper tree."""
    diameter_at_1_3 = taper.diameter_inside_bark_cm(
        dbh_cm, height_m, 1.3
    )
    if diameter_at_1_3 <= TOP_DIAMETER_CM:
        return 1.3, 0.0, "below_9_at_1_3"

    low = 1.3
    high = float(height_m)
    for _ in range(BISECTION_ITERATIONS):
        middle = 0.5 * (low + high)
        if middle >= high:
            middle = math.nextafter(high, 0.0)
        diameter = taper.diameter_inside_bark_cm(
            dbh_cm, height_m, middle
        )
        if diameter > TOP_DIAMETER_CM:
            low = middle
        else:
            high = middle
    h9 = 0.5 * (low + high)
    if h9 >= height_m:
        h9 = math.nextafter(float(height_m), 0.0)
    merch = float(
        taper.volume_between_m3(
            dbh_cm,
            height_m,
            STUMP_HEIGHT_M,
            h9,
        )
    )
    return h9, merch, "bisection"


def _weighted_ratio(part: pd.DataFrame) -> float | None:
    total = float((part["total_m3"] * part["expansion_factor_stems_ha"]).sum())
    if total <= 0.0:
        return None
    merch = float(
        (part["merch_m3"] * part["expansion_factor_stems_ha"]).sum()
    )
    return merch / total


def _summary_row(
    part: pd.DataFrame,
    *,
    scope: str,
    group: str,
    species: str,
    note: str = "",
) -> dict[str, Any]:
    total_unweighted = float(part["total_m3"].sum())
    merch_unweighted = float(part["merch_m3"].sum())
    expansion = float(part["expansion_factor_stems_ha"].sum())
    total_weighted = float(
        (part["total_m3"] * part["expansion_factor_stems_ha"]).sum()
    )
    merch_weighted = float(
        (part["merch_m3"] * part["expansion_factor_stems_ha"]).sum()
    )
    return {
        "scope": scope,
        "group": group,
        "species": species,
        "n_trees": len(part),
        "dbh_min_cm": float(part["dbh_cm"].min()) if len(part) else None,
        "dbh_max_cm": float(part["dbh_cm"].max()) if len(part) else None,
        "height_min_m": float(part["height_m"].min()) if len(part) else None,
        "height_max_m": float(part["height_m"].max()) if len(part) else None,
        "expansion_stems_ha": expansion,
        "total_volume_m3_unweighted": total_unweighted,
        "merch_volume_m3_unweighted": merch_unweighted,
        "total_volume_m3_weighted": total_weighted,
        "merch_volume_m3_weighted": merch_weighted,
        "ratio": (
            merch_weighted / total_weighted if total_weighted > 0.0 else None
        ),
        "below_9_at_1_3_trees": int(
            (part["h9_status"] == "below_9_at_1_3").sum()
        ),
        "endpoint_epsilon_fallback_trees": int(
            (part["total_endpoint_status"] == "endpoint_epsilon_fallback").sum()
        ),
        "taper_ids": ";".join(sorted(part["taper_id"].unique())),
        "note": note,
    }


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def _number(value: float | None, digits: int = 4) -> str:
    if value is None or not np.isfinite(value):
        return "n/a"
    return f"{value:,.{digits}f}"


def _build_report(summary: dict[str, Any]) -> str:
    group_rows = [
        [
            row["group"],
            row["n_trees"],
            _number(row["dbh_min_cm"], 1),
            _number(row["dbh_max_cm"], 1),
            _number(row["height_min_m"], 1),
            _number(row["height_max_m"], 1),
            _number(row["total_volume_m3_weighted"], 1),
            _number(row["merch_volume_m3_weighted"], 1),
            _number(row["ratio"], 6),
        ]
        for row in summary["group_ratios"].values()
    ]
    species_rows = [
        [
            row["species"],
            row["group"],
            row["n_trees"],
            _number(row["dbh_min_cm"], 1),
            _number(row["dbh_max_cm"], 1),
            _number(row["height_min_m"], 1),
            _number(row["height_max_m"], 1),
            _number(row["total_volume_m3_weighted"], 1),
            _number(row["merch_volume_m3_weighted"], 1),
            _number(row["ratio"], 6),
            row["note"],
        ]
        for row in summary["species_ratios"].values()
    ]
    caveat_lines = "\n".join(f"- {caveat}" for caveat in summary["caveats"])
    return "\n".join(
        [
            "# QC taper basis (partial)",
            "",
            f"Status: **{summary['status']}**",
            f"Generated: {summary['generated_at']}",
            "",
            "## Method",
            "",
            (
                "Measured PEP trees with a registered Quebec Schneider (2013) "
                "taper are converted with `total_volume_m3(dbh, height, "
                "stump_height_m=0.15)`, a bisection for the under-bark 9.0 cm "
                "top, and `volume_between_m3(dbh, height, 0.15, h9)`. "
                "Expansion weights `expansion_factor_stems_ha` are applied."
            ),
            "",
            (
                f"Trees: **{summary['tree_counts']['trees_total']:,}** total; "
                f"**{summary['tree_counts']['trees_tapered']:,}** tapered; "
                f"**{summary['tree_counts']['below_9_at_1_3']:,}** below 9 cm "
                "under-bark at 1.3 m (merch = 0); "
                f"**{summary['tree_counts']['endpoint_epsilon_fallback']:,}** "
                "used the endpoint-epsilon total-volume retry."
            ),
            "",
            "## Group ratios",
            "",
            _markdown_table(
                [
                    "group",
                    "trees",
                    "dbh min",
                    "dbh max",
                    "height min",
                    "height max",
                    "total m3 (weighted)",
                    "merch m3 (weighted)",
                    "ratio",
                ],
                group_rows,
            ),
            "",
            (
                "Pine and larch have no PEP taper species in this tree list "
                "and are reported as not available."
            ),
            "",
            "## Species ratios",
            "",
            _markdown_table(
                [
                    "species",
                    "group",
                    "trees",
                    "dbh min",
                    "dbh max",
                    "height min",
                    "height max",
                    "total m3 (weighted)",
                    "merch m3 (weighted)",
                    "ratio",
                    "note",
                ],
                species_rows,
            ),
            "",
            "## Caveats",
            "",
            caveat_lines,
            "",
            "## Artifacts",
            "",
            "- `tmp/qc_yield/qc_taper_basis/tree_taper.csv`",
            "- `tmp/qc_yield/qc_taper_basis/species_ratios.csv`",
            "- `tmp/qc_yield/qc_taper_basis/summary.json`",
            "- `tmp/qc_yield/qc_taper_basis/REPORT.md`",
            "",
        ]
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree-list", type=Path, default=TREE_LIST_PATH)
    parser.add_argument(
        "--taper-registry", type=Path, default=TAPER_REGISTRY_PATH
    )
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    tree_list_path = args.tree_list.resolve()
    registry_path = args.taper_registry.resolve()
    output_dir = args.output_dir.resolve()
    from workflows.national.bucking.schneider2013 import (
        TaperRegistryError,
        load_taper_registry,
    )

    tree_list = pd.read_csv(tree_list_path)
    required = {
        "tree_id",
        "site_id",
        "visit_id",
        "species",
        "species_group",
        "dbh_cm",
        "height_m",
        "expansion_factor_stems_ha",
    }
    missing = required - set(tree_list.columns)
    _require(not missing, f"tree list lacks columns {sorted(missing)}")
    _require(len(tree_list) > 0, "tree list is empty")
    _require(
        tree_list["tree_id"].nunique() == len(tree_list),
        "tree list tree_id is not unique",
    )
    for column in ("dbh_cm", "height_m", "expansion_factor_stems_ha"):
        values = pd.to_numeric(tree_list[column], errors="coerce")
        _require(
            values.notna().all() and np.isfinite(values).all(),
            f"tree list {column} is missing or non-finite",
        )
    _require(
        (tree_list["expansion_factor_stems_ha"] > 0.0).all(),
        "tree list expansion weight is not positive",
    )
    tree_list["species"] = tree_list["species"].astype(str).str.strip().str.upper()

    registry = load_taper_registry(registry_path)
    tree_hash = _sha256(tree_list_path)
    registry_hash = _sha256(registry_path)
    rows: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for record in tree_list.itertuples(index=False):
        species = str(record.species).upper()
        group = SPECIES_GROUP.get(species)
        if group is None:
            skipped.append(
                {
                    "tree_id": str(record.tree_id),
                    "species": species,
                    "reason": "no P9.3 group mapping",
                }
            )
            continue
        try:
            taper = registry.resolve("QC", species)
        except TaperRegistryError as error:
            skipped.append(
                {
                    "tree_id": str(record.tree_id),
                    "species": species,
                    "reason": str(error),
                }
            )
            continue
        total, total_status = _safe_total_volume(
            taper, float(record.dbh_cm), float(record.height_m)
        )
        _require(total > 0.0, f"tree {record.tree_id}: total volume is not positive")
        h9, merch, h9_status = _height_at_nine_cm(
            taper, float(record.dbh_cm), float(record.height_m)
        )
        _require(
            0.0 <= merch <= total + 1e-12,
            f"tree {record.tree_id}: merch {merch} outside [0, total {total}]",
        )
        rows.append(
            {
                "tree_id": str(record.tree_id),
                "site_id": str(record.site_id),
                "visit_id": str(record.visit_id),
                "species": species,
                "species_group": str(record.species_group),
                "p9_group": group,
                "dbh_cm": float(record.dbh_cm),
                "height_m": float(record.height_m),
                "expansion_factor_stems_ha": float(
                    record.expansion_factor_stems_ha
                ),
                "taper_id": taper.taper_id,
                "total_m3": total,
                "h9_m": h9,
                "merch_m3": merch,
                "merch_total_ratio": merch / total,
                "diameter_at_1_3_cm": taper.diameter_inside_bark_cm(
                    float(record.dbh_cm), float(record.height_m), 1.3
                ),
                "diameter_at_h9_cm": taper.diameter_inside_bark_cm(
                    float(record.dbh_cm), float(record.height_m), h9
                ),
                "h9_status": h9_status,
                "total_endpoint_status": total_status,
            }
        )

    frame = pd.DataFrame(rows)
    _require(not frame.empty, "no trees were tapered")
    _require(
        len(frame) + len(skipped) == len(tree_list),
        "tree accounting does not reconcile",
    )

    species_rows: list[dict[str, Any]] = []
    for species in sorted(frame["species"].unique()):
        part = frame.loc[frame["species"] == species]
        species_rows.append(
            _summary_row(
                part,
                scope="species",
                group=str(part["p9_group"].iloc[0]),
                species=species,
            )
        )
    group_rows: list[dict[str, Any]] = []
    for group in GROUP_SPECIES:
        part = frame.loc[frame["p9_group"] == group]
        _require(not part.empty, f"no taper trees for group {group}")
        group_rows.append(
            _summary_row(
                part,
                scope="group",
                group=group,
                species=";".join(sorted(part["species"].unique())),
            )
        )
    for group in SUPPORTING_GROUPS:
        group_rows.append(
            {
                "scope": "group",
                "group": group,
                "species": "",
                "n_trees": 0,
                "dbh_min_cm": None,
                "dbh_max_cm": None,
                "height_min_m": None,
                "height_max_m": None,
                "expansion_stems_ha": 0.0,
                "total_volume_m3_unweighted": 0.0,
                "merch_volume_m3_unweighted": 0.0,
                "total_volume_m3_weighted": 0.0,
                "merch_volume_m3_weighted": 0.0,
                "ratio": None,
                "below_9_at_1_3_trees": 0,
                "endpoint_epsilon_fallback_trees": 0,
                "taper_ids": "",
                "note": "not_available: no PEP taper species in tree list",
            }
        )
    overall_row = _summary_row(
        frame,
        scope="overall",
        group="all_supported",
        species=";".join(sorted(frame["species"].unique())),
    )

    species_table = pd.DataFrame(species_rows)
    group_table = pd.DataFrame(group_rows)
    ratio_table = pd.concat(
        [species_table, group_table, pd.DataFrame([overall_row])],
        ignore_index=True,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    tree_path = output_dir / "tree_taper.csv"
    species_path = output_dir / "species_ratios.csv"
    frame.to_csv(tree_path, index=False, float_format="%.12g")
    ratio_table.to_csv(species_path, index=False, float_format="%.12g")

    group_ratios = {
        row["group"]: {
            **row,
            "status": (
                STATUS if row["ratio"] is not None else "not_available"
            ),
        }
        for row in group_rows
    }
    summary = {
        "artifact": "qc_taper_basis_v1",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": STATUS,
        "inputs": {
            "tree_list": {
                "path": _display_path(tree_list_path),
                "sha256": tree_hash,
                "bytes": tree_list_path.stat().st_size,
            },
            "taper_registry": {
                "path": _display_path(registry_path),
                "sha256": registry_hash,
                "bytes": registry_path.stat().st_size,
            },
        },
        "method": {
            "total": (
                "taper.total_volume_m3(dbh_cm, height_m, "
                "stump_height_m=0.15)"
            ),
            "h9": (
                "bisection on taper.diameter_inside_bark_cm to 9.0 cm "
                "between 1.3 m and total height"
            ),
            "merch": (
                "taper.volume_between_m3(dbh_cm, height_m, 0.15, h9)"
            ),
            "weight": "expansion_factor_stems_ha",
            "ratio": "sum(merch_m3 * expansion) / sum(total_m3 * expansion)",
            "below_9_at_1_3_rule": (
                "If the under-bark diameter at 1.3 m is <= 9.0 cm, h9 is "
                "1.3 m and merch is 0 (no under-bark 9 cm stem section)."
            ),
            "endpoint_epsilon_retry": (
                "If total_volume_m3 raises the height-section endpoint "
                "rounding error, total is integrated to one ulp below height."
            ),
        },
        "tree_counts": {
            "trees_total": len(tree_list),
            "trees_tapered": len(frame),
            "trees_skipped": len(skipped),
            "below_9_at_1_3": int(
                (frame["h9_status"] == "below_9_at_1_3").sum()
            ),
            "endpoint_epsilon_fallback": int(
                (frame["total_endpoint_status"] == "endpoint_epsilon_fallback").sum()
            ),
            "dbh_min_cm": float(frame["dbh_cm"].min()),
            "dbh_max_cm": float(frame["dbh_cm"].max()),
            "height_min_m": float(frame["height_m"].min()),
            "height_max_m": float(frame["height_m"].max()),
        },
        "group_ratios": group_ratios,
        "species_ratios": {
            row["species"]: row for row in species_rows
        },
        "overall": overall_row,
        "caveats": CAVEATS,
        "checks": {
            "all_trees_accounted": len(frame) + len(skipped) == len(tree_list),
            "merch_between_zero_and_total": True,
            "no_curve_factor_applied": True,
            "status": STATUS,
        },
        "artifacts": {
            "tree_taper": _display_path(tree_path),
            "species_ratios": _display_path(species_path),
            "summary": _display_path(output_dir / "summary.json"),
            "report": _display_path(output_dir / "REPORT.md"),
        },
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "REPORT.md").write_text(
        _build_report(summary), encoding="utf-8"
    )

    print(
        f"trees_total={len(tree_list):,} tapered={len(frame):,} "
        f"skipped={len(skipped):,} below_9_at_1_3="
        f"{summary['tree_counts']['below_9_at_1_3']:,} "
        f"endpoint_fallback="
        f"{summary['tree_counts']['endpoint_epsilon_fallback']:,}"
    )
    for group in ("spruce_fir", "deciduous", "conifer_mixed", "pine", "larch"):
        item = group_ratios[group]
        print(
            f"{group}: ratio={_number(item['ratio'], 6)} "
            f"trees={item['n_trees']:,} status={item['status']}"
        )
    print(f"outputs: {output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
