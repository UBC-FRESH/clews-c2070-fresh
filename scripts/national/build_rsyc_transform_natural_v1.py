"""Build a natural-only 5-parameter RSYC transform library.

The original ``national_rsyc_transform_v1`` library mixes BC natural donors with
QC managed AAC donors.  The managed curves are a net merchantable basis and are
quarantined for total-volume use.  This builder recomputes every RSYC cell with
a BC natural donor only, reusing the already-fitted donor classes from
``transform_parameters.csv``.  It does not refit donors and does not modify the
original library.

Every curve preserves its raw RSYC volume at age 100 (or raw peak when V100 is
not meaningful).  The model-level WS4 curve is the forest-area-weighted mean of
these cell curves.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.national import build_rsyc_transform_v1 as legacy

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = REPO_ROOT / "data"
SOURCE_DIR = DATA_ROOT / "derived/national/rsyc_transform_v1"
OUT_DIR = DATA_ROOT / "derived/national/rsyc_transform_natural_v1"
SOURCE_METADATA = SOURCE_DIR / "curve_metadata.csv"
SOURCE_PARAMETERS = SOURCE_DIR / "transform_parameters.csv"

ARTIFACT = "national_rsyc_transform_natural_v1"
ARTIFACT_VERSION = "1.0.0"
NATURAL_POLICY = ("BC", "natural_only_policy")
V100_TOLERANCE = 0.01


class NaturalTransformError(RuntimeError):
    """Raised when the natural-only transform fails a guardrail."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def load_natural_donors(path: Path = SOURCE_PARAMETERS) -> list[legacy.DonorClass]:
    """Reconstruct the fitted BC natural donor classes from the v1 table."""
    frame = pd.read_csv(path)
    natural = frame[frame["style"] == "natural_5param"].copy()
    if natural.empty:
        raise NaturalTransformError(f"no natural donors in {path}")
    donors: list[legacy.DonorClass] = []
    for row in natural.itertuples(index=False):
        extras = json.loads(row.decline_extras) if row.decline_extras else []
        donors.append(
            legacy.DonorClass(
                class_id=str(row.class_id),
                donor_province=str(row.donor_province),
                style=str(row.style),
                scope=str(row.scope),
                scope_value=str(row.scope_value),
                group=str(row.group),
                level=int(row.level),
                n_donors=int(row.n_donors),
                params={
                    "s": float(row.s),
                    "T": float(row.T),
                    "alpha": float(row.alpha),
                    "r": float(row.r),
                },
                decline_kind=str(row.decline_kind),
                decline_d=float(row.decline_d),
                decline_start_age=float(row.decline_start_age),
                decline_flat_age=float(row.decline_flat_age),
                decline_extras=[float(value) for value in extras],
                fit_r2_median=float(row.fit_r2_median),
                member_ids=str(row.member_ids).split(";") if row.member_ids else [],
                applied_window_counts=(
                    json.loads(row.applied_window_counts)
                    if isinstance(row.applied_window_counts, str)
                    and row.applied_window_counts
                    else {}
                ),
            )
        )
    return sorted(donors, key=lambda donor: donor.class_id)


def build_records() -> tuple[list[dict], pd.DataFrame, pd.DataFrame]:
    """Return natural-only records, the library and the source metadata."""
    library = legacy.load_library()
    tile_ecology = legacy.load_tile_ecology(library)
    legacy.ECOPREVINCE_ECOZONE.update(
        legacy.build_ecoprovince_ecozone_map(library)
    )
    registry = legacy.DonorRegistry(load_natural_donors(), [])
    source = pd.read_csv(
        SOURCE_METADATA,
        usecols=["curve_uid", "transform_style", "transform_class"],
    ).set_index("curve_uid")
    if len(source) != len(library):
        raise NaturalTransformError(
            "source metadata and RSYC library row counts differ"
        )
    tile_lookup = tile_ecology.set_index("tile_id")
    records: list[dict] = []
    for _, row in library.iterrows():
        tile = tile_lookup.loc[row["tile_id"]]
        record = legacy.make_transform_row(
            row,
            tile,
            registry,
            policy_override=NATURAL_POLICY,
        )
        status, reasons = legacy.qc_gate(record)
        record["qc_status"] = status
        record["qc_reasons"] = reasons
        record["usable"] = status != "fail"
        record["source_transform_style"] = str(
            source.loc[int(row["curve_uid"]), "transform_style"]
        )
        record["source_transform_class"] = str(
            source.loc[int(row["curve_uid"]), "transform_class"]
        )
        records.append(record)
    legacy.apply_cmai_bands(records)
    failed = [record for record in records if not record["usable"]]
    if failed:
        examples = "; ".join(
            f"{record['curve_uid']}:{record['qc_reasons']}" for record in failed[:5]
        )
        raise NaturalTransformError(
            f"{len(failed)} natural curves failed the QC gate: {examples}"
        )
    return records, library, source


def write_metadata(records: list[dict], path: Path) -> None:
    """Write one row per natural curve with source provenance and basis gates."""
    rows: list[dict[str, Any]] = []
    for record in records:
        transformed = np.asarray(record["transformed"], dtype=float)
        basis_mismatch = False
        rows.append(
            {
                "curve_uid": record["curve_uid"],
                "model_id": record["model_id"],
                "tile_id": record["tile_id"],
                "province": record["province"],
                "species": record["species"],
                "species_kind": record["species_kind"],
                "species_group": record["species_group"],
                "broad_group": record["broad_group"],
                "tile_ecozone": record["tile_ecozone"],
                "tile_ecoprovince": record["tile_ecoprovince"],
                "transform_class": record["transform_class"],
                "transform_style": record["transform_style"],
                "donor_province": record["donor_province"],
                "donor_class_id": record["donor_class_id"],
                "donor_distance": record["donor_distance"],
                "donor_rule": record["donor_rule"],
                "policy_rule": record["policy_rule"],
                "donor_n": record["donor_n"],
                "donor_fit_r2_median": record["donor_fit_r2_median"],
                "s": record["s"],
                "T": record["T"],
                "alpha": record["alpha"],
                "r": record["r"],
                "join_age": record["join_age"],
                "decline_kind": record["decline_kind"],
                "decline_d": record["decline_d"],
                "decline_start_age": record["decline_start_age"],
                "decline_flat_age": record["decline_flat_age"],
                "decline_extras": record["decline_extras"],
                "level_basis": record["level_basis"],
                "k": record["k"],
                "raw_v100": record["raw_v100"],
                "raw_peak": record["raw_peak"],
                "v100_transformed": (
                    float(transformed[99])
                    if record["level_basis"] == "v100"
                    else float(transformed[np.argmax(transformed)])
                ),
                "cmai_raw": record["cmai_raw"],
                "cmai_age_raw": record["cmai_age_raw"],
                "cmai_transformed": record["cmai_transformed"],
                "cmai_age_transformed": record["cmai_age_transformed"],
                "peak_age_transformed": record["peak_age_transformed"],
                "mapped_age_200": record["mapped_age_200"],
                "qc_status": record["qc_status"],
                "usable": bool(record["usable"]),
                "qc_reasons": record["qc_reasons"],
                "source_transform_style": record["source_transform_style"],
                "source_transform_class": record["source_transform_class"],
                "basis_mismatch": basis_mismatch,
                "usable_total_volume": bool(record["usable"]),
                "comparable_total_volume": bool(record["usable"]),
                "basis_mismatch_reason": "",
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")


def _v100_checks(records: list[dict]) -> dict[str, Any]:
    errors = []
    for record in records:
        transformed = np.asarray(record["transformed"], dtype=float)
        if record["level_basis"] == "v100":
            actual = float(transformed[99])
            target = float(record["raw_v100"])
        else:
            actual = float(np.max(transformed))
            target = float(record["raw_peak"])
        errors.append(abs(actual - target))
    maximum = float(max(errors))
    if maximum > V100_TOLERANCE:
        raise NaturalTransformError(f"V100 preservation error is {maximum!r}")
    return {
        "tolerance_m3_ha": V100_TOLERANCE,
        "max_abs_error_m3_ha": maximum,
        "curves_checked": len(errors),
    }


def _cmai_summary(records: list[dict]) -> dict[str, Any]:
    frame = pd.DataFrame(
        [
            {
                "broad_group": record["broad_group"],
                "province": record["province"],
                "cmai_transformed": record["cmai_transformed"],
                "cmai_age_transformed": record["cmai_age_transformed"],
                "cmai_raw": record["cmai_raw"],
                "cmai_age_raw": record["cmai_age_raw"],
            }
            for record in records
        ]
    )
    summary: dict[str, Any] = {"overall": {}, "by_broad_group": {}}
    for column in ("cmai_transformed", "cmai_age_transformed"):
        summary["overall"][column] = {
            "min": float(frame[column].min()),
            "median": float(frame[column].median()),
            "mean": float(frame[column].mean()),
            "max": float(frame[column].max()),
        }
    for group, subset in frame.groupby("broad_group"):
        summary["by_broad_group"][group] = {
            "n": len(subset),
            "cmai_transformed_median": float(subset["cmai_transformed"].median()),
            "cmai_age_transformed_median": float(
                subset["cmai_age_transformed"].median()
            ),
            "cmai_raw_median": float(subset["cmai_raw"].median()),
            "cmai_age_raw_median": float(subset["cmai_age_raw"].median()),
        }
    return summary


def build() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records, library, source = build_records()
    v100 = _v100_checks(records)
    cmai_table = legacy.build_cmai_distribution(records)
    qc_summary = legacy.build_qc_summary(records)
    donors = load_natural_donors()
    parameter_rows = pd.read_csv(SOURCE_PARAMETERS)
    parameter_rows = parameter_rows[
        parameter_rows["style"] == "natural_5param"
    ].copy()
    parameter_rows.to_csv(OUT_DIR / "transform_parameters.csv", index=False)
    qc_summary.to_csv(OUT_DIR / "qc_summary.csv", index=False)
    cmai_table.to_csv(OUT_DIR / "cmai_distribution.csv", index=False)
    legacy.write_curves_csv(records, OUT_DIR / "transformed_curves.csv")
    write_metadata(records, OUT_DIR / "curve_metadata.csv")

    status_counts = (
        pd.Series([record["qc_status"] for record in records])
        .value_counts()
        .to_dict()
    )
    summary: dict[str, Any] = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": "pass",
        "labels": {
            "model_estimate": True,
            "observed": False,
            "policy_grade": False,
            "national_claim": False,
            "natural_5param_only": True,
            "managed_basis_quarantined": True,
            "official_osecan_changed": False,
            "chain_v51_unchanged": True,
        },
        "method": {
            "transform_family": (
                "V(x)=k*RSYC((x-s)/alpha) with ramp toe; natural BC donor, "
                "no post-peak decline"
            ),
            "policy": "BC natural donor for every cell",
            "level_policy": (
                "preserve raw RSYC V100, or raw peak when V100 is not meaningful"
            ),
            "donor_k_policy": (
                "donor k discarded; k solved per receiver for level preservation"
            ),
            "source": "reuses fitted BC natural classes from national_rsyc_transform_v1",
        },
        "inputs": {
            "rsyc_library": str(legacy.LIBRARY.relative_to(REPO_ROOT)),
            "rsyc_library_sha256": _sha256(legacy.LIBRARY),
            "source_parameters": str(SOURCE_PARAMETERS.relative_to(REPO_ROOT)),
            "source_parameters_sha256": _sha256(SOURCE_PARAMETERS),
            "source_metadata": str(SOURCE_METADATA.relative_to(REPO_ROOT)),
            "source_metadata_sha256": _sha256(SOURCE_METADATA),
        },
        "counts": {
            "curves": len(records),
            "rows": int(len(records) * len(legacy.AGES_LONG)),
            "provinces": int(library["province"].nunique()),
            "species": int(library["species"].nunique()),
            "donor_classes": len(donors),
            "source_managed_cells_rebuilt": int(
                (source["transform_style"] == "managed_extended").sum()
            ),
            "source_natural_cells_reused": int(
                (source["transform_style"] == "natural_5param").sum()
            ),
            "usable_curves": int(sum(record["usable"] for record in records)),
        },
        "qc": {
            "status_counts": {key: int(value) for key, value in status_counts.items()},
            "failed_curves": 0,
            "usable_total_volume": int(
                sum(record["usable"] for record in records)
            ),
        },
        "v100": v100,
        "cmai": _cmai_summary(records),
        "donor_classes": [
            {
                "class_id": donor.class_id,
                "scope": donor.scope,
                "scope_value": donor.scope_value,
                "group": donor.group,
                "n_donors": donor.n_donors,
                "s": donor.params["s"],
                "T": donor.params["T"],
                "alpha": donor.params["alpha"],
                "r": donor.params["r"],
                "fit_r2_median": donor.fit_r2_median,
            }
            for donor in donors
        ],
        "basis_policy": {
            "managed_extended": "quarantined; not rebuilt",
            "natural_5param": "used for every cell in this release",
        },
    }
    _write_json(OUT_DIR / "summary.json", summary)

    lines = [
        "# National RSYC natural 5-parameter transform v1",
        "",
        f"Generated: {summary['generated_utc']}",
        "",
        "## Status",
        "",
        (
            "This artifact recomputes all 3,948 RSYC cells with BC natural "
            "5-parameter donors only. It reuses the fitted donor classes from "
            "`national_rsyc_transform_v1` and does not refit or delete the managed "
            "curves. Every curve preserves raw RSYC V100 (or raw peak when V100 is "
            "not meaningful). Labels: `model_estimate=true`, `observed=false`, "
            "`policy_grade=false`, `national_claim=false`, "
            "`natural_5param_only=true`, `managed_basis_quarantined=true`."
        ),
        "",
        "## Counts",
        "",
        f"- Curves: {summary['counts']['curves']:,}",
        f"- Rows: {summary['counts']['rows']:,}",
        (
            f"- Provinces / species: {summary['counts']['provinces']} / "
            f"{summary['counts']['species']}"
        ),
        (
            f"- Source managed cells rebuilt with natural donors: "
            f"{summary['counts']['source_managed_cells_rebuilt']:,}"
        ),
        (
            f"- Source natural cells recomputed with the same natural policy: "
            f"{summary['counts']['source_natural_cells_reused']:,}"
        ),
        (
            f"- QC pass / flag / fail: {status_counts.get('pass', 0):,} / "
            f"{status_counts.get('flag', 0):,} / {status_counts.get('fail', 0):,}"
        ),
        f"- V100 max absolute error: {v100['max_abs_error_m3_ha']:.6f} m3/ha",
        "",
        "## CMAI",
        "",
        "| Group | n | Raw CMAI median | Raw CMAI age median | Natural CMAI median | Natural CMAI age median |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for group, values in summary["cmai"]["by_broad_group"].items():
        lines.append(
            f"| {group} | {values['n']:,} | {values['cmai_raw_median']:.3f} | "
            f"{values['cmai_age_raw_median']:.0f} | "
            f"{values['cmai_transformed_median']:.3f} | "
            f"{values['cmai_age_transformed_median']:.0f} |"
        )
    lines.extend(
        [
            "",
            (
                "Overall natural CMAI median: "
                f"{summary['cmai']['overall']['cmai_transformed']['median']:.3f} "
                "m3/ha/yr at age "
                f"{summary['cmai']['overall']['cmai_age_transformed']['median']:.0f}. "
                "The low overall median is driven by northern low-productivity "
                "curves; area-weighted, BC, and productive-subset medians are "
                "reported by the corrected WS4 artifact."
            ),
            "",
            "## Reproduction",
            "",
            "Build: `python -m scripts.national.build_rsyc_transform_natural_v1`.",
            (
                "Consume `usable_total_volume=true` rows; all rows in this artifact "
                "are natural and usable."
            ),
        ]
    )
    (OUT_DIR / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    files = (
        "transformed_curves.csv",
        "curve_metadata.csv",
        "transform_parameters.csv",
        "qc_summary.csv",
        "cmai_distribution.csv",
        "summary.json",
        "report.md",
    )
    manifest = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": summary["generated_utc"],
        "status": summary["status"],
        "labels": summary["labels"],
        "inputs": summary["inputs"],
        "outputs": {
            name: {
                "bytes": int((OUT_DIR / name).stat().st_size),
                "sha256": _sha256(OUT_DIR / name),
            }
            for name in files
        },
        "record_counts": summary["counts"],
        "qc_status_counts": summary["qc"]["status_counts"],
        "v100": summary["v100"],
    }
    _write_json(OUT_DIR / "manifest.json", manifest)
    return summary


def main() -> None:
    print(json.dumps(build(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
