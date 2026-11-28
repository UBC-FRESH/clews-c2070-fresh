"""Build the corrected national 990-m WS4 dataset on natural-only curves.

The original ``scanfi-national-990m`` dataset is read-only.  This builder copies
its twelve tables into ``scanfi-national-990m-transformed-natural`` and replaces
only the yield values in ``curves.parquet`` with the natural 5-parameter RSYC
transform:

* age 0 -> 0 m3/ha;
* ages 1..200 -> the natural transformed RSYC volume for the curve's model;
* ages 201..600 -> the age-200 value, held flat.

Managed tracks, thinned tracks, and natural tracks share the same curve in the
original WS4 model, so they also share the same natural curve here.  There is no
planting response.  The 718 referenced models are mapped one-to-one from WS4
curve ids to natural ``model_id`` values; curve 1 is unreferenced and unchanged.

No managed-basis curve volume is used.  The original dataset, old transformed
dataset, frozen chain v5.1, official OSeCAN, and UI are not changed.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from workflows.national.facilities import ws4_transformed_dataset as base

REPO_ROOT = base.REPO_ROOT
DATA_ROOT = base.DATA_ROOT

NATURAL_LIBRARY_DIR = DATA_ROOT / "derived/national/rsyc_transform_natural_v1"
NATURAL_CURVES = NATURAL_LIBRARY_DIR / "transformed_curves.csv"
NATURAL_METADATA = NATURAL_LIBRARY_DIR / "curve_metadata.csv"

NATURAL_ROOT = DATA_ROOT / "derived/ws4/scanfi-national-990m-transformed-natural"
NATURAL_DATASET = NATURAL_ROOT / "dataset"

ARTIFACT = "ws4_transformed_natural_dataset_v1"
ARTIFACT_VERSION = "1.0.0"
V100_TOLERANCE = base.V100_TOLERANCE

LABELS: dict[str, bool] = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "ws4_derived": True,
    "transformed_curves": True,
    "natural_5param_only": True,
    "managed_basis_quarantined": True,
    "original_dataset_unchanged": True,
    "official_osecan_changed": False,
    "chain_v51_unchanged": True,
}


class Ws4TransformedNaturalDatasetError(RuntimeError):
    """Raised when the natural-only WS4 dataset fails a guardrail."""


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _sha256(path: Path) -> str:
    return base._sha256(path)


def _relative(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def _load_inputs() -> base.TransformInputs:
    inputs = base.load_transform_inputs(
        transformed_curves=NATURAL_CURVES,
        curve_metadata=NATURAL_METADATA,
        library=base.RSYC_LIBRARY,
    )
    metadata = pd.read_csv(
        NATURAL_METADATA,
        usecols=["curve_uid", "transform_style", "source_transform_style"],
    )
    if not metadata["transform_style"].eq("natural_5param").all():
        raise Ws4TransformedNaturalDatasetError(
            "natural metadata contains a non-natural transform_style"
        )
    if not metadata["source_transform_style"].isin(
        ("managed_extended", "natural_5param")
    ).all():
        raise Ws4TransformedNaturalDatasetError(
            "natural metadata has an unexpected source transform style"
        )
    return inputs


def _update_manifest(
    dataset_dir: Path,
    *,
    mapping: pd.DataFrame,
    inputs: base.TransformInputs,
    checks: pd.DataFrame,
    source_manifest_sha256: str,
    source_hash_summary: dict[str, str],
) -> None:
    path = dataset_dir / "manifest.json"
    manifest = _read_json(path)
    manifest.setdefault("metadata", {})
    manifest["metadata"]["transformed_curves"] = {
        "artifact": "national_rsyc_transform_natural_v1",
        "transformed_curves_path": _relative(NATURAL_CURVES),
        "transformed_curves_sha256": _sha256(NATURAL_CURVES),
        "curve_metadata_path": _relative(NATURAL_METADATA),
        "curve_metadata_sha256": _sha256(NATURAL_METADATA),
        "method": (
            "forest-area-weighted mean of natural 5-parameter transformed cell "
            "curves per model"
        ),
        "natural_only": True,
        "managed_basis_quarantined": True,
        "ws4_curves_mapped": len(mapping),
        "models_mapped": int(mapping["model_id"].nunique()),
        "transformed_cell_curves": len(inputs.metadata),
        "v100_max_abs_error_m3_ha": float(checks["abs_error_m3_ha"].max()),
        "ages": {
            "0": "0 m3/ha",
            "1_200": "natural transformed RSYC volume",
            "201_600": "held at the age-200 natural transformed volume",
        },
        "source_manifest_sha256": source_manifest_sha256,
        "source_hashes": source_hash_summary,
    }
    options = manifest.setdefault("options", {})
    options["curve_basis"] = (
        "RSYC natural 5-parameter transform; forest-area-weighted model group curve"
    )
    options["managed_track_policy"] = (
        "managed tracks share the natural curve; no planting response"
    )
    manifest["metadata"]["original_dataset_unchanged"] = True
    manifest["metadata"]["old_transformed_dataset_unchanged"] = True
    manifest["metadata"]["official_osecan_changed"] = False
    manifest["metadata"]["chain_v51_unchanged"] = True
    _write_json(path, manifest)


def build(
    *,
    source_dataset: Path = base.ORIGINAL_DATASET,
    target_dataset: Path = NATURAL_DATASET,
    force: bool = False,
) -> dict[str, Any]:
    """Build the natural-only dataset and write its patch manifest."""
    if not source_dataset.is_dir():
        raise Ws4TransformedNaturalDatasetError(
            f"original dataset is missing: {source_dataset}"
        )
    if target_dataset.exists():
        if not force:
            raise Ws4TransformedNaturalDatasetError(
                f"target dataset already exists: {target_dataset}; use --force"
            )
        import shutil

        shutil.rmtree(target_dataset)

    source_hashes = {
        name: _sha256(source_dataset / name)
        for name in (*base.DATASET_TABLES, "manifest.json")
    }
    old_hashes = {
        name: _sha256(base.TRANSFORMED_DATASET / name)
        for name in (*base.DATASET_TABLES, "manifest.json")
    }
    inputs = _load_inputs()
    model_curves = base.build_model_curves(
        transformed_curves=NATURAL_CURVES, inputs=inputs
    )
    mapping = base.map_ws4_curves(source_dataset, model_curves)
    if len(mapping) != 718:
        raise Ws4TransformedNaturalDatasetError(
            f"expected 718 mapped WS4 curves, found {len(mapping)}"
        )
    if mapping["curve_id"].duplicated().any():
        raise Ws4TransformedNaturalDatasetError("duplicate WS4 curve_id mapping")
    if mapping["model_id"].duplicated().any():
        raise Ws4TransformedNaturalDatasetError("duplicate WS4 model_id mapping")

    original_curves = pd.read_parquet(
        source_dataset / "curves.parquet", columns=["curve_id", "x", "y"]
    )
    checks = base.check_original_v100(original_curves, mapping, model_curves)
    patched = base.patch_curves(original_curves, mapping, model_curves)

    base._copy_dataset(source_dataset, target_dataset)
    patched.to_parquet(target_dataset / "curves.parquet", index=False)
    _update_manifest(
        target_dataset,
        mapping=mapping,
        inputs=inputs,
        checks=checks,
        source_manifest_sha256=source_hashes["manifest.json"],
        source_hash_summary={
            "original_dataset": source_hashes,
            "old_transformed_dataset": old_hashes,
        },
    )

    validate = subprocess.run(
        [str(base.WS4_BIN), "validate", "--dataset", str(target_dataset)],
        capture_output=True,
        text=True,
        check=False,
    )
    if validate.returncode != 0:
        raise Ws4TransformedNaturalDatasetError(
            "ws4 validate failed on the natural dataset: "
            f"{validate.stdout.strip()} {validate.stderr.strip()}"
        )

    source_styles = pd.read_csv(
        NATURAL_METADATA,
        usecols=["curve_uid", "source_transform_style"],
    ).set_index("curve_uid")["source_transform_style"]
    mapping_out = mapping.copy()
    mapping_out["provinces"] = mapping_out["provinces"].map(
        lambda values: ";".join(values)
    )
    mapping_out = mapping_out.merge(
        checks, on=["curve_id", "model_id"], how="left", validate="one_to_one"
    )
    mapping_out["source_series"] = mapping_out["model_id"].map(
        inputs.metadata.groupby("model_id").size()
    )
    source_managed = pd.Series(
        inputs.metadata.index.map(source_styles),
        index=inputs.metadata.index,
    ).eq("managed_extended")
    mapping_out["source_managed_cells"] = mapping_out["model_id"].map(
        inputs.metadata.assign(managed=source_managed)
        .groupby("model_id")["managed"]
        .sum()
    )
    mapping_out["model_total_area_ha"] = mapping_out["model_id"].map(
        inputs.weights.groupby(inputs.metadata["model_id"]).sum()
    )
    mapping_out.to_csv(NATURAL_ROOT / "curve_mapping.csv", index=False)

    output_hashes = {
        name: _sha256(target_dataset / name)
        for name in (*base.DATASET_TABLES, "manifest.json")
    }
    unreferenced = sorted(
        set(original_curves["curve_id"].unique())
        - set(mapping["curve_id"].astype(np.int64))
    )
    summary = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": "pass",
        "labels": LABELS,
        "source_dataset": _relative(source_dataset),
        "target_dataset": _relative(target_dataset),
        "source_hashes": source_hashes,
        "output_hashes": output_hashes,
        "transform_inputs": {
            "transformed_curves": _relative(NATURAL_CURVES),
            "transformed_curves_sha256": _sha256(NATURAL_CURVES),
            "curve_metadata": _relative(NATURAL_METADATA),
            "curve_metadata_sha256": _sha256(NATURAL_METADATA),
            "rsyc_library": _relative(base.RSYC_LIBRARY),
            "rsyc_library_sha256": _sha256(base.RSYC_LIBRARY),
            "curve_basis": "natural_5param_only",
        },
        "mapping": {
            "ws4_curves_in_dataset": int(original_curves["curve_id"].nunique()),
            "ws4_curves_mapped": len(mapping),
            "models_mapped": int(mapping["model_id"].nunique()),
            "tracks_mapped": int(mapping["track_count"].sum()),
            "curve_model_conflicts": 0,
            "missing_models": 0,
            "unreferenced_curves": [
                {"curve_id": int(value), "note": "unreferenced; left unchanged"}
                for value in unreferenced
            ],
            "transformed_cell_curves": len(inputs.metadata),
            "source_managed_cells_rebuilt": int(
                (source_styles == "managed_extended").sum()
            ),
            "aggregation": (
                "forest-area-weighted mean of natural 5-parameter cell curves"
            ),
        },
        "v100": {
            "tolerance_m3_ha": V100_TOLERANCE,
            "max_abs_error_m3_ha": float(checks["abs_error_m3_ha"].max()),
            "curves_checked": len(checks),
        },
        "ws4_validate": validate.stdout.strip(),
        "managed_track_policy": (
            "managed tracks use the same natural curve as natural tracks; no "
            "planting response"
        ),
        "unreferenced_curve_policy": (
            "Curve 1 is not referenced by any Yield.Total feature; it remains "
            "the original constant 1.0 m3/ha curve so its V100 is trivially preserved."
        ),
    }
    _write_json(NATURAL_ROOT / "build_summary.json", summary)
    patch_manifest = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": summary["generated_utc"],
        "labels": LABELS,
        "source": {
            "dataset": _relative(source_dataset),
            "hashes_before": source_hashes,
        },
        "old_transformed_dataset": {
            "dataset": _relative(base.TRANSFORMED_DATASET),
            "hashes": old_hashes,
        },
        "target": {
            "dataset": _relative(target_dataset),
            "hashes_after": output_hashes,
        },
        "mapping": summary["mapping"],
        "v100": summary["v100"],
        "ws4_validate": summary["ws4_validate"],
    }
    _write_json(NATURAL_ROOT / "patch_manifest.json", patch_manifest)
    return summary


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="replace the target")
    args = parser.parse_args()
    print(json.dumps(build(force=args.force), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
