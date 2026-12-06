"""Build the WS4 119 Mm3 diagnostic dataset from the v2 operational curves.

The v1 natural-only dataset is read-only.  This builder writes a diagnostic
dataset under ``tmp/ws4_v2_operational/dataset`` whose only changed table is
``curves.parquet``:

* age 0 -> 0 m3/ha for the 718 mapped WS4 curves;
* ages 1..200 -> the ``area_ha``-weighted mean of the v2 operational cell
  curves attached to the WS4 model;
* ages 201..600 -> the age-200 value, held flat;
* curve 1 is unreferenced in WS4 and is copied unchanged from v1.

Every other WS4 table is copied byte-for-byte.  The v1 dataset is hashed
before and after the build and must stay byte-identical.  This is a flagged
diagnostic: V100 is expected to move with the v2 operational curve mix and is
recorded as a delta, never claimed as preserved.  No official OSeCAN file,
frozen chain v5.1 artifact, or v1 dataset is modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = REPO_ROOT / "data"

TMP_ROOT = REPO_ROOT / "tmp/ws4_v2_operational"
DATASET_DIR = TMP_ROOT / "dataset"

V1_ROOT = DATA_ROOT / "derived/ws4/scanfi-national-990m-transformed-natural"
V1_DATASET = V1_ROOT / "dataset"
V1_CURVE_MAPPING = V1_ROOT / "curve_mapping.csv"
V1_BUILD_SUMMARY = V1_ROOT / "build_summary.json"

V2_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/tmp/rsyc_transform_v2")
V2_CURVES = V2_ROOT / "v2_operational_curves.csv"
V2_MANIFEST = V2_ROOT / "v2_operational_manifest.csv"
V2_AUDIT = Path(
    "/srv/shared-data/gep/jupyterhub16-projects/tmp/v2_audit/v2_curve_audit.csv"
)
V2_STATUS = REPO_ROOT / "ui/public/data/yield_curves/v2_status.json"
V2_LOCAL_STATUS = REPO_ROOT / "tmp/v2_local_calibration/v2_status_local.json"
V2_SCOPE_C_STATUS = (
    REPO_ROOT
    / "tmp/v2_missing_data/local_calibration_qc_pep_full/v2_status_local.json"
)
V2_MODEL_FLAGS = REPO_ROOT / "workflows/national/transform/config/v2_model_flags.json"
RSYC_LIBRARY = (
    DATA_ROOT
    / "derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv"
)

SOURCE_COMMIT = "263e661"
AUDIT_COMMIT = "d564bc6"
STATUS_COMMIT = "f452c26"
LOCAL_STATUS_COMMIT = "1885c0d"
SCOPE_C_STATUS_COMMIT = "82c72ea"
ARTIFACT = "ws4_v2_operational_dataset_v1"
ARTIFACT_VERSION = "1.2.0"

TRANSFORM_AGE_MIN = 1
TRANSFORM_AGE_MAX = 200
CURVE_AGE_MAX = 600
EXPECTED_WS4_CURVES = 719
EXPECTED_MAPPED_CURVES = 718
EXPECTED_OPERATIONAL_CELLS = 3948

POLICY_V2_ELSE_RAW = "v2_else_raw"
POLICY_V2_ELSE_WITHHELD = "v2_else_withheld"
POLICY_RAW = "raw"
POLICY_AUDITED = "v2_audited_else_raw"
POLICY_STRICT = "v2_strict_else_raw"
POLICY_LOCAL = "v2_local_else_raw"
POLICY_LOCAL_ONLY = "v2_local_only_else_raw"
POLICY_SCOPE_C = "v2_scope_c_else_raw"
POLICIES = (
    POLICY_V2_ELSE_RAW,
    POLICY_V2_ELSE_WITHHELD,
    POLICY_RAW,
    POLICY_AUDITED,
    POLICY_STRICT,
    POLICY_LOCAL,
    POLICY_LOCAL_ONLY,
    POLICY_SCOPE_C,
)

V2_SOURCE_VALUES = ("v2_core", "v2_transfer")
SELECTED_SOURCE_VALUES = ("v2_core", "v2_transfer", "raw_rsyc", "withheld")
DATASET_TABLES = (
    "accounts.parquet",
    "blocks.parquet",
    "curves.parquet",
    "features.parquet",
    "fragments.parquet",
    "groups.parquet",
    "messages.parquet",
    "products.parquet",
    "protoaccounts.parquet",
    "strata.parquet",
    "tracks.parquet",
    "treatments.parquet",
)

LABELS: dict[str, bool] = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "ws4_derived": True,
    "diagnostic_only": True,
    "national_yield_validated": False,
    "v1_status_experimental_no_fit": True,
    "v1_production_baseline": False,
    "v100_preserved": False,
    "v100_delta_recorded": True,
    "operational_curve_mix": True,
    "raw_rsyc_fallback": True,
    "official_osecan_changed": False,
    "chain_v51_unchanged": True,
    "v1_dataset_unchanged": True,
}


class Ws4V2OperationalDatasetError(RuntimeError):
    """Raised when the v2 operational diagnostic dataset fails a guardrail."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _finite_nonnegative(values: np.ndarray, label: str) -> None:
    if not np.isfinite(values).all():
        raise Ws4V2OperationalDatasetError(f"{label} has non-finite values")
    if (values < -1e-12).any():
        raise Ws4V2OperationalDatasetError(f"{label} has negative values")


def _file_hashes(root: Path, names: tuple[str, ...]) -> dict[str, str]:
    missing = [name for name in names if not (root / name).is_file()]
    if missing:
        raise Ws4V2OperationalDatasetError(
            f"missing dataset table(s) in {root}: {', '.join(missing)}"
        )
    return {name: _sha256(root / name) for name in names}


@dataclass(frozen=True)
class OperationalInputs:
    """Validated v2 operational manifest, curves, and v1 WS4 mapping."""

    manifest: pd.DataFrame
    curves: pd.DataFrame
    mapping: pd.DataFrame


def load_inputs() -> OperationalInputs:
    """Load and parse the v2 operational set and the v1 WS4 curve mapping."""
    mapping = pd.read_csv(V1_CURVE_MAPPING, usecols=["curve_id", "model_id"])
    if mapping["curve_id"].duplicated().any():
        raise Ws4V2OperationalDatasetError("duplicate WS4 curve_id in curve mapping")
    if mapping["model_id"].duplicated().any():
        raise Ws4V2OperationalDatasetError("duplicate WS4 model_id in curve mapping")

    manifest = pd.read_csv(V2_MANIFEST)
    required_manifest = {
        "curve_uid",
        "model_id",
        "area_ha",
        "source",
        "regression_flag",
        "quality_flag",
        "level_scope",
    }
    missing = required_manifest - set(manifest.columns)
    if missing:
        raise Ws4V2OperationalDatasetError(
            f"v2 manifest is missing column(s): {sorted(missing)}"
        )
    if manifest["curve_uid"].duplicated().any():
        raise Ws4V2OperationalDatasetError("duplicate curve_uid in v2 manifest")
    area = pd.to_numeric(manifest["area_ha"], errors="raise").to_numpy(dtype=float)
    _finite_nonnegative(area, "v2 manifest area_ha")
    if not (area > 0.0).all():
        raise Ws4V2OperationalDatasetError("v2 manifest has non-positive area_ha")
    if not manifest["source"].isin((*V2_SOURCE_VALUES, "v1_fallback")).all():
        unexpected = sorted(
            set(manifest["source"]) - {*V2_SOURCE_VALUES, "v1_fallback"}
        )
        raise Ws4V2OperationalDatasetError(
            f"v2 manifest has unexpected source value(s): {unexpected}"
        )
    if manifest["model_id"].isna().any():
        raise Ws4V2OperationalDatasetError("v2 manifest has a missing model_id")

    curves = pd.read_csv(
        V2_CURVES, usecols=["curve_uid", "age", "volume_m3ha", "source"]
    )
    curves["age"] = pd.to_numeric(curves["age"], errors="raise").astype(np.int64)
    volume = pd.to_numeric(curves["volume_m3ha"], errors="raise").to_numpy(dtype=float)
    _finite_nonnegative(volume, "v2 operational volume")
    if curves.duplicated(["curve_uid", "age"]).any():
        raise Ws4V2OperationalDatasetError("duplicate v2 operational curve/age row")
    expected_ages = np.arange(TRANSFORM_AGE_MIN, TRANSFORM_AGE_MAX + 1)
    coverage = curves.groupby("curve_uid")["age"].agg(["min", "max", "size"])
    if not (
        coverage["min"].eq(TRANSFORM_AGE_MIN).all()
        and coverage["max"].eq(TRANSFORM_AGE_MAX).all()
        and coverage["size"].eq(expected_ages.size).all()
    ):
        raise Ws4V2OperationalDatasetError(
            "v2 operational curves do not cover ages 1..200 exactly"
        )
    if set(curves["curve_uid"]) != set(manifest["curve_uid"]):
        raise Ws4V2OperationalDatasetError(
            "v2 operational curve_uids and manifest curve_uids differ"
        )
    if len(manifest) != EXPECTED_OPERATIONAL_CELLS:
        raise Ws4V2OperationalDatasetError(
            f"v2 manifest has {len(manifest)} cells, expected "
            f"{EXPECTED_OPERATIONAL_CELLS}"
        )

    missing_models = sorted(set(mapping["model_id"]) - set(manifest["model_id"]))
    if missing_models:
        raise Ws4V2OperationalDatasetError(
            "WS4 model_id is missing from the v2 manifest: "
            + ", ".join(missing_models[:5])
        )
    if len(mapping) != EXPECTED_MAPPED_CURVES:
        raise Ws4V2OperationalDatasetError(
            f"v1 curve mapping has {len(mapping)} WS4 curves, expected "
            f"{EXPECTED_MAPPED_CURVES}"
        )
    return OperationalInputs(manifest=manifest, curves=curves, mapping=mapping)


def load_raw_curves(manifest: pd.DataFrame) -> pd.DataFrame:
    """Return raw RSYC volume by cell and age 1..200.

    The raw curve is the fitted RSYC yield model itself:
    ``b1 * exp(-b4*age) * (1 - exp(-b2*age))**b3``.  It is not the
    experimental v1 transform and it is not the v2 operational curve.
    """
    library = pd.read_csv(RSYC_LIBRARY)
    if len(library) != EXPECTED_OPERATIONAL_CELLS:
        raise Ws4V2OperationalDatasetError(
            f"RSYC library has {len(library)} rows, expected "
            f"{EXPECTED_OPERATIONAL_CELLS}"
        )
    library = library.copy()
    library["curve_uid"] = np.arange(len(library), dtype=np.int64)
    required = {"curve_uid", "model_id", "b1", "b2", "b3", "b4", "status"}
    if not required <= set(library.columns):
        raise Ws4V2OperationalDatasetError(
            f"RSYC library is missing column(s): {sorted(required - set(library.columns))}"
        )
    if not library["status"].astype(str).eq("ok").all():
        raise Ws4V2OperationalDatasetError("RSYC library has non-ok rows")
    merged = manifest[["curve_uid", "model_id"]].merge(
        library[
            [
                "curve_uid",
                "model_id",
                "b1",
                "b2",
                "b3",
                "b4",
                "volume_m3ha_age100",
            ]
        ],
        on="curve_uid",
        how="left",
        validate="one_to_one",
        suffixes=("", "_library"),
    )
    if merged["model_id_library"].isna().any():
        raise Ws4V2OperationalDatasetError(
            "raw RSYC library is missing an operational curve_uid"
        )
    if (
        not merged["model_id"]
        .astype(str)
        .eq(merged["model_id_library"].astype(str))
        .all()
    ):
        raise Ws4V2OperationalDatasetError(
            "operational curve_uid is not aligned with the raw RSYC library"
        )
    coefficients = merged[["b1", "b2", "b3", "b4"]].to_numpy(dtype=float)
    if not np.isfinite(coefficients).all():
        raise Ws4V2OperationalDatasetError("raw RSYC coefficients are non-finite")
    if not (coefficients[:, :3] > 0.0).all():
        raise Ws4V2OperationalDatasetError("raw RSYC has non-positive b1/b2/b3")

    ages = np.arange(TRANSFORM_AGE_MIN, TRANSFORM_AGE_MAX + 1, dtype=float)
    b1, b2, b3, b4 = (coefficients[:, index : index + 1] for index in range(4))
    volume = b1 * np.exp(-b4 * ages) * np.power(1.0 - np.exp(-b2 * ages), b3)
    _finite_nonnegative(volume, "raw RSYC volume")
    v100 = volume[:, int(np.flatnonzero(ages == 100.0)[0])]
    published = pd.to_numeric(merged["volume_m3ha_age100"], errors="raise").to_numpy(
        dtype=float
    )
    if not np.allclose(v100, published, rtol=1e-6, atol=1e-9):
        raise Ws4V2OperationalDatasetError(
            "raw RSYC formula does not reproduce the published age-100 volume"
        )
    return pd.DataFrame(
        {
            "curve_uid": np.repeat(
                merged["curve_uid"].to_numpy(dtype=np.int64), ages.size
            ),
            "age": np.tile(ages.astype(np.int64), len(merged)),
            "raw_volume_m3ha": volume.reshape(-1),
        }
    )


def load_audit_dispositions(path: Path = V2_AUDIT) -> pd.DataFrame:
    """Load the BC/QC v2_potential audit dispositions."""
    if not path.is_file():
        raise Ws4V2OperationalDatasetError(f"v2 curve audit is missing: {path}")
    audit = pd.read_csv(path, low_memory=False)
    required = {
        "curve_uid",
        "basis",
        "province",
        "disposition",
        "operational_eligible",
        "disposition_reason",
        "model_operational_policy",
    }
    missing = required - set(audit.columns)
    if missing:
        raise Ws4V2OperationalDatasetError(
            f"v2 audit is missing column(s): {sorted(missing)}"
        )
    audit = audit[audit["basis"] == "v2_potential"].copy()
    if len(audit) != 1159 or audit["curve_uid"].nunique() != 1159:
        raise Ws4V2OperationalDatasetError(
            "v2_potential audit does not cover 1,159 unique BC/QC curves"
        )
    if not set(audit["province"]).issubset({"BC", "QC"}):
        raise Ws4V2OperationalDatasetError("v2 audit contains a non-BC/QC province")
    counts = audit["disposition"].value_counts(dropna=False).to_dict()
    if int(counts.get("include_flagged", 0)) != 273:
        raise Ws4V2OperationalDatasetError(
            f"v2 audit has {counts.get('include_flagged', 0)} operational curves, "
            "expected 273"
        )
    if int(counts.get("exclude_operational", 0)) != 214:
        raise Ws4V2OperationalDatasetError(
            f"v2 audit has {counts.get('exclude_operational', 0)} excluded curves, "
            "expected 214"
        )
    return audit[
        [
            "curve_uid",
            "province",
            "disposition",
            "operational_eligible",
            "disposition_reason",
            "model_operational_policy",
        ]
    ].reset_index(drop=True)


def load_strict_status(path: Path = V2_STATUS) -> pd.DataFrame:
    """Load the v4.2 BC/QC applicability status records."""
    if not path.is_file():
        raise Ws4V2OperationalDatasetError(f"v2 status file is missing: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for province, block in payload["provinces"].items():
        for curve_uid, record in block["curves"].items():
            rows.append(
                {
                    "curve_uid": int(curve_uid),
                    "province": str(province),
                    "disposition": str(record["disposition"]),
                    "reason_code": record.get("reason_code"),
                    "coverage": record.get("coverage"),
                }
            )
    status = pd.DataFrame(rows)
    if len(status) != 1159 or status["curve_uid"].nunique() != 1159:
        raise Ws4V2OperationalDatasetError(
            "v2 status does not cover 1,159 unique BC/QC curves"
        )
    counts = status["disposition"].value_counts(dropna=False).to_dict()
    expected = {
        "operational": 98,
        "review_required": 142,
        "excluded": 214,
        "no_model": 705,
    }
    for disposition, count in expected.items():
        if int(counts.get(disposition, 0)) != count:
            raise Ws4V2OperationalDatasetError(
                f"v2 status has {counts.get(disposition, 0)} {disposition} curves, "
                f"expected {count}"
            )
    operational = status[status["disposition"] == "operational"]
    by_province = operational.groupby("province").size().to_dict()
    if by_province != {"BC": 26, "QC": 72}:
        raise Ws4V2OperationalDatasetError(
            f"strict operational province counts are {by_province}, "
            "expected BC=26, QC=72"
        )
    uid_1023 = status[status["curve_uid"] == 1023]
    if (
        len(uid_1023) != 1
        or uid_1023.iloc[0]["disposition"] != "review_required"
        or uid_1023.iloc[0]["reason_code"] != "model_misfit"
    ):
        raise Ws4V2OperationalDatasetError(
            "expected curve_uid 1023 to be review_required/model_misfit"
        )
    return status.reset_index(drop=True)


def load_local_status(path: Path = V2_LOCAL_STATUS) -> pd.DataFrame:
    """Load the local-calibrated BC/QC applicability records."""
    if not path.is_file():
        raise Ws4V2OperationalDatasetError(f"local v2 status is missing: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for province, curves in payload["curves"].items():
        for curve_uid, record in curves.items():
            rows.append(
                {
                    "curve_uid": int(curve_uid),
                    "province": str(province),
                    "disposition": str(record["disposition"]),
                    "reason_code": record.get("reason_code"),
                    "coverage": record.get("coverage"),
                }
            )
    status = pd.DataFrame(rows)
    if len(status) != 1159 or status["curve_uid"].nunique() != 1159:
        raise Ws4V2OperationalDatasetError(
            "local v2 status does not cover 1,159 unique BC/QC curves"
        )
    counts = status["disposition"].value_counts(dropna=False).to_dict()
    expected = {
        "operational": 194,
        "operational_donor": 252,
        "review_required": 207,
        "no_model": 506,
        "excluded": 0,
    }
    for disposition, count in expected.items():
        if int(counts.get(disposition, 0)) != count:
            raise Ws4V2OperationalDatasetError(
                f"local v2 status has {counts.get(disposition, 0)} "
                f"{disposition} curves, expected {count}"
            )
    unexpected = set(counts) - set(expected)
    if unexpected:
        raise Ws4V2OperationalDatasetError(
            f"local v2 status has unexpected dispositions: {sorted(unexpected)}"
        )
    status["operational_eligible"] = status["disposition"].isin(
        {"operational", "operational_donor"}
    )
    operational = status[status["operational_eligible"]]
    by_province = operational.groupby("province").size().to_dict()
    if by_province != {"BC": 163, "QC": 283}:
        raise Ws4V2OperationalDatasetError(
            f"local operational province counts are {by_province}, "
            "expected BC=163, QC=283"
        )
    uid_1023 = status[status["curve_uid"] == 1023]
    if (
        len(uid_1023) != 1
        or uid_1023.iloc[0]["disposition"] != "no_model"
        or uid_1023.iloc[0]["reason_code"] != "no_species_points"
    ):
        raise Ws4V2OperationalDatasetError(
            "expected curve_uid 1023 to be no_model/no_species_points"
        )
    return status.reset_index(drop=True)


def load_scope_c_status(path: Path = V2_SCOPE_C_STATUS) -> pd.DataFrame:
    """Load the scope-C QC PEP full local-calibration status records."""
    if not path.is_file():
        raise Ws4V2OperationalDatasetError(f"scope-C v2 status is missing: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for province, curves in payload["curves"].items():
        for curve_uid, record in curves.items():
            rows.append(
                {
                    "curve_uid": int(curve_uid),
                    "province": str(province),
                    "disposition": str(record["disposition"]),
                    "reason_code": record.get("reason_code"),
                    "coverage": record.get("coverage"),
                }
            )
    status = pd.DataFrame(rows)
    if len(status) != 1159 or status["curve_uid"].nunique() != 1159:
        raise Ws4V2OperationalDatasetError(
            "scope-C v2 status does not cover 1,159 unique BC/QC curves"
        )
    counts = status["disposition"].value_counts(dropna=False).to_dict()
    expected = {
        "operational": 255,
        "operational_donor": 210,
        "review_required": 240,
        "no_model": 454,
        "excluded": 0,
    }
    for disposition, count in expected.items():
        if int(counts.get(disposition, 0)) != count:
            raise Ws4V2OperationalDatasetError(
                f"scope-C v2 status has {counts.get(disposition, 0)} "
                f"{disposition} curves, expected {count}"
            )
    unexpected = set(counts) - set(expected)
    if unexpected:
        raise Ws4V2OperationalDatasetError(
            f"scope-C v2 status has unexpected dispositions: {sorted(unexpected)}"
        )
    status["operational_eligible"] = status["disposition"].isin(
        {"operational", "operational_donor"}
    )
    operational = status[status["operational_eligible"]]
    by_province = operational.groupby("province").size().to_dict()
    if by_province != {"BC": 163, "QC": 302}:
        raise Ws4V2OperationalDatasetError(
            f"scope-C operational province counts are {by_province}, "
            "expected BC=163, QC=302"
        )
    uid_1023 = status[status["curve_uid"] == 1023]
    if (
        len(uid_1023) != 1
        or uid_1023.iloc[0]["disposition"] != "no_model"
        or uid_1023.iloc[0]["reason_code"] != "no_species_points"
    ):
        raise Ws4V2OperationalDatasetError(
            "expected curve_uid 1023 to be no_model/no_species_points"
        )
    return status.reset_index(drop=True)


def _eligible_for_v2(
    manifest: pd.DataFrame,
    audit: pd.DataFrame | None = None,
    strict_status: pd.DataFrame | None = None,
) -> pd.Series:
    """Return the fitted, non-regression, supported v2 cell mask.

    When an audit is supplied, BC/QC cells must also be in the audited
    operational subset.  When a strict status table is supplied, BC/QC cells
    must be exactly ``operational``.  Transfer-province cells keep their own
    existing no-regression/no-unsupported rules.
    """
    eligible = (
        manifest["source"].isin(V2_SOURCE_VALUES)
        & manifest["regression_flag"].isna()
        & manifest["quality_flag"].astype(str).ne("scafi_unsupported")
    )
    gate = strict_status if strict_status is not None else audit
    if gate is None:
        return eligible
    gate_columns = ["curve_uid", "disposition"]
    if "operational_eligible" in gate.columns:
        gate_columns.append("operational_eligible")
    merged = manifest[["curve_uid", "province"]].merge(
        gate[gate_columns],
        on="curve_uid",
        how="left",
        validate="one_to_one",
    )
    bcqc = manifest["province"].isin(["BC", "QC"]).to_numpy(dtype=bool)
    bcqc_v2 = bcqc & manifest["source"].isin(V2_SOURCE_VALUES).to_numpy(dtype=bool)
    if bcqc_v2.any() and merged.loc[bcqc_v2, "disposition"].isna().any():
        raise Ws4V2OperationalDatasetError(
            "a BC/QC v2 operational cell is missing a status disposition"
        )
    if "operational_eligible" in merged.columns:
        audit_ok = merged["operational_eligible"].fillna(False).to_numpy(dtype=bool)
    else:
        required = "operational" if strict_status is not None else "include_flagged"
        audit_ok = merged["disposition"].eq(required).to_numpy(dtype=bool)
    return pd.Series(
        np.where(bcqc, eligible.to_numpy(dtype=bool) & audit_ok, eligible),
        index=manifest.index,
    )


def selected_cell_curves(
    inputs: OperationalInputs,
    raw_curves: pd.DataFrame,
    policy: str,
    audit: pd.DataFrame | None = None,
    strict_status: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return one chosen volume row per operational cell and age.

    ``selected_source`` records which curve supplied the volume.  Cells with
    no v2 eligibility fall back to raw RSYC (or are withheld when the policy
    is ``v2_else_withheld``).  The experimental v1 transform is never used.
    """
    if policy not in POLICIES:
        raise Ws4V2OperationalDatasetError(f"unknown source policy: {policy}")
    if policy == POLICY_AUDITED and audit is None:
        raise Ws4V2OperationalDatasetError(
            "the audited policy requires audit dispositions"
        )
    if policy == POLICY_STRICT and strict_status is None:
        raise Ws4V2OperationalDatasetError(
            "the strict policy requires v4.2 status dispositions"
        )
    if policy in {POLICY_LOCAL, POLICY_LOCAL_ONLY} and strict_status is None:
        raise Ws4V2OperationalDatasetError(
            "the local policy requires local-calibrated status dispositions"
        )
    if policy == POLICY_SCOPE_C and strict_status is None:
        raise Ws4V2OperationalDatasetError(
            "scope C requires the QC PEP full status dispositions"
        )
    base = inputs.manifest[
        [
            "curve_uid",
            "area_ha",
            "source",
            "regression_flag",
            "quality_flag",
        ]
    ].copy()
    eligible = _eligible_for_v2(inputs.manifest, audit, strict_status)
    if policy == POLICY_RAW:
        eligible = pd.Series(False, index=inputs.manifest.index)
    base["v2_eligible"] = eligible.to_numpy()

    v2 = inputs.curves.rename(columns={"volume_m3ha": "v2_volume_m3ha"})
    raw = raw_curves.rename(columns={"raw_volume_m3ha": "raw_volume_m3ha"})
    frame = base.merge(
        v2[["curve_uid", "age", "v2_volume_m3ha"]],
        on="curve_uid",
        how="left",
    ).merge(
        raw[["curve_uid", "age", "raw_volume_m3ha"]],
        on=["curve_uid", "age"],
        how="left",
    )
    if len(frame) != len(inputs.manifest) * TRANSFORM_AGE_MAX:
        raise Ws4V2OperationalDatasetError(
            "operational cell grid is incomplete after adding raw RSYC"
        )
    use_v2 = frame["v2_eligible"].to_numpy(dtype=bool)
    raw_volume = frame["raw_volume_m3ha"].to_numpy(dtype=float)
    withheld = (~use_v2) & ~np.isfinite(raw_volume)
    if policy == POLICY_V2_ELSE_WITHHELD:
        withheld = ~use_v2
    frame["withheld"] = withheld
    frame["selected_source"] = np.select(
        [use_v2, withheld],
        [frame["source"].astype(str), "withheld"],
        default="raw_rsyc",
    )
    selected_volume = np.where(
        use_v2,
        frame["v2_volume_m3ha"].to_numpy(dtype=float),
        raw_volume,
    )
    selected_volume = np.where(withheld, np.nan, selected_volume)
    frame["volume_m3ha"] = selected_volume
    return frame[
        [
            "curve_uid",
            "area_ha",
            "source",
            "regression_flag",
            "quality_flag",
            "selected_source",
            "withheld",
            "age",
            "volume_m3ha",
        ]
    ]


def _operational_links(inputs: OperationalInputs) -> pd.DataFrame:
    """Return one row per WS4 curve_id x operational curve_uid."""
    links = inputs.mapping.merge(
        inputs.manifest[
            [
                "model_id",
                "curve_uid",
                "area_ha",
                "source",
                "regression_flag",
                "quality_flag",
                "level_scope",
            ]
        ],
        on="model_id",
        how="inner",
        validate="one_to_many",
    )
    if links.empty:
        raise Ws4V2OperationalDatasetError("WS4 mapping produced no operational rows")
    if links.duplicated(["curve_id", "curve_uid"]).any():
        raise Ws4V2OperationalDatasetError(
            "WS4 curve mapping links a curve_uid more than once"
        )
    area = pd.to_numeric(links["area_ha"], errors="raise").to_numpy(dtype=float)
    _finite_nonnegative(area, "WS4 operational link area_ha")
    if not (area > 0.0).all():
        raise Ws4V2OperationalDatasetError("WS4 operational link has zero area")
    return links


def aggregate_model_curves(
    inputs: OperationalInputs, selected: pd.DataFrame
) -> pd.DataFrame:
    """Aggregate selected cell curves to WS4 curve_id by area weight."""
    links = _operational_links(inputs)
    merged = links[["curve_id", "curve_uid", "area_ha"]].merge(
        selected[["curve_uid", "age", "volume_m3ha", "withheld"]],
        on="curve_uid",
        how="inner",
    )
    if len(merged) != len(links) * TRANSFORM_AGE_MAX:
        raise Ws4V2OperationalDatasetError(
            "selected operational curve rows are incomplete after the WS4 join"
        )
    merged = merged[~merged["withheld"].astype(bool)].copy()
    merged["weighted_volume"] = pd.to_numeric(
        merged["volume_m3ha"], errors="raise"
    ) * pd.to_numeric(merged["area_ha"], errors="raise")
    grouped = merged.groupby(["curve_id", "age"], as_index=False).agg(
        weighted_volume=("weighted_volume", "sum"),
        weight=("area_ha", "sum"),
    )
    expected_rows = len(inputs.mapping) * TRANSFORM_AGE_MAX
    if len(grouped) != expected_rows:
        raise Ws4V2OperationalDatasetError(
            f"aggregated curve grid has {len(grouped)} rows, expected "
            f"{expected_rows}; withheld curves are not supported by the scheduler"
        )
    grouped["volume_m3ha"] = grouped["weighted_volume"] / grouped["weight"]
    model_curves = grouped.pivot(
        index="curve_id", columns="age", values="volume_m3ha"
    ).sort_index()
    if model_curves.shape[1] != TRANSFORM_AGE_MAX:
        raise Ws4V2OperationalDatasetError(
            "aggregated curve age coverage is incomplete"
        )
    if model_curves.isna().any().any():
        raise Ws4V2OperationalDatasetError("aggregated curve has NaN volume")
    _finite_nonnegative(
        model_curves.to_numpy(dtype=float), "aggregated WS4 operational volume"
    )
    return model_curves


def _source_shares(links: pd.DataFrame) -> pd.DataFrame:
    """Return area-weighted selected-source shares per WS4 curve."""
    totals = links.groupby("curve_id")["area_ha"].sum().rename("area_ha")
    source_area = (
        links.groupby(["curve_id", "selected_source"])["area_ha"]
        .sum()
        .unstack(fill_value=0.0)
    )
    for source in SELECTED_SOURCE_VALUES:
        if source not in source_area.columns:
            source_area[source] = 0.0
    source_area = source_area[list(SELECTED_SOURCE_VALUES)]
    shares = source_area.div(totals, axis=0)

    rows: list[dict[str, Any]] = []
    for curve_id, group in links.groupby("curve_id", sort=True):
        area = float(group["area_ha"].sum())
        row: dict[str, Any] = {
            "curve_id": int(curve_id),
            "model_id": str(group["model_id"].iloc[0]),
            "area_ha": area,
            "n_curve_uids": int(group["curve_uid"].nunique()),
        }
        for source in SELECTED_SOURCE_VALUES:
            share = float(shares.loc[curve_id, source])
            row[f"{source}_share"] = share
            row[f"{source}_area_ha"] = share * area
        present = [
            source for source in SELECTED_SOURCE_VALUES if row[f"{source}_share"] > 0.0
        ]
        row["dominant_source"] = max(present, key=lambda source: row[f"{source}_share"])
        row["mixed_source"] = len(present) > 1

        regression = group["regression_flag"].notna()
        quality = group["quality_flag"].astype(str)
        row["regression_area_share"] = float(
            group.loc[regression, "area_ha"].sum() / area
        )
        for flag_name, mask in (
            ("no_level", quality.eq("no_level")),
            ("scafi_unsupported", quality.eq("scafi_unsupported")),
            ("thin", quality.eq("thin")),
            ("core_profile_missing", quality.eq("core_profile_missing")),
            ("ok", quality.eq("ok")),
        ):
            row[f"{flag_name}_area_share"] = float(
                group.loc[mask, "area_ha"].sum() / area
            )
        rows.append(row)
    return pd.DataFrame(rows).sort_values("curve_id", kind="mergesort")


def _mix_summary(frame: pd.DataFrame, label: str) -> dict[str, Any]:
    total_area = float(frame["area_ha"].sum())
    sources: dict[str, Any] = {}
    for source in SELECTED_SOURCE_VALUES:
        selected = frame[frame["selected_source"] == source]
        area = float(selected["area_ha"].sum())
        sources[source] = {
            "curve_uids": int(selected["curve_uid"].nunique()),
            "rows": len(selected),
            "area_ha": area,
            "area_share": area / total_area if total_area else 0.0,
        }
    return {
        "label": label,
        "curve_uids": int(frame["curve_uid"].nunique()),
        "rows": len(frame),
        "area_ha": total_area,
        "sources": sources,
    }


def _flag_summary(frame: pd.DataFrame) -> dict[str, Any]:
    total_area = float(frame["area_ha"].sum())
    quality = frame["quality_flag"].astype(str)
    regression = frame["regression_flag"].notna()
    replaced = frame["selected_source"].eq("raw_rsyc")
    return {
        "rows": len(frame),
        "area_ha": total_area,
        "regression_rows": int(regression.sum()),
        "regression_area_ha": float(frame.loc[regression, "area_ha"].sum()),
        "regression_area_share": float(
            frame.loc[regression, "area_ha"].sum() / total_area
        ),
        "regression_flags": {
            str(flag): {
                "rows": len(group),
                "area_ha": float(group["area_ha"].sum()),
            }
            for flag, group in frame[regression].groupby("regression_flag")
        },
        "no_level_rows": int(quality.eq("no_level").sum()),
        "no_level_area_ha": float(frame.loc[quality.eq("no_level"), "area_ha"].sum()),
        "unsupported_rows": int(quality.eq("scafi_unsupported").sum()),
        "unsupported_area_ha": float(
            frame.loc[quality.eq("scafi_unsupported"), "area_ha"].sum()
        ),
        "replaced_by_raw_rows": int(replaced.sum()),
        "replaced_by_raw_area_ha": float(frame.loc[replaced, "area_ha"].sum()),
        "quality_flags": {
            str(flag): {
                "rows": len(group),
                "area_ha": float(group["area_ha"].sum()),
            }
            for flag, group in frame.groupby("quality_flag")
        },
        "level_scope_counts": {
            str(scope): len(group)
            for scope, group in frame.groupby("level_scope", dropna=False)
        },
    }


def v100_delta_table(
    v1_curves: pd.DataFrame,
    corrected_curves: pd.DataFrame,
    raw_curves: pd.DataFrame,
    mapping: pd.DataFrame,
) -> pd.DataFrame:
    """Return per-curve V100 deltas against raw RSYC and experimental v1."""
    v100_rows = v1_curves.loc[v1_curves["x"] == 100.0, ["curve_id", "y"]]
    if v100_rows["curve_id"].duplicated().any():
        raise Ws4V2OperationalDatasetError("v1 curves have duplicate age-100 rows")
    v1_v100 = v100_rows.set_index("curve_id")["y"]
    mapped = set(mapping["curve_id"])
    rows: list[dict[str, Any]] = []
    for curve_id in sorted(v1_curves["curve_id"].unique()):
        curve_id = int(curve_id)
        v1_value = float(v1_v100.loc[curve_id])
        if curve_id in mapped:
            corrected = float(corrected_curves.loc[curve_id, 100])
            raw = float(raw_curves.loc[curve_id, 100])
            mapped_flag = True
        else:
            corrected = v1_value
            raw = v1_value
            mapped_flag = False
        rows.append(
            {
                "curve_id": curve_id,
                "mapped": mapped_flag,
                "v1_experimental_v100_m3_ha": v1_value,
                "raw_rsyc_v100_m3_ha": raw,
                "corrected_v100_m3_ha": corrected,
                "delta_vs_v1_m3_ha": corrected - v1_value,
                "abs_delta_vs_v1_m3_ha": abs(corrected - v1_value),
                "delta_vs_v1_pct": (
                    (corrected - v1_value) / v1_value * 100.0 if v1_value else 0.0
                ),
                "delta_vs_raw_m3_ha": corrected - raw,
                "abs_delta_vs_raw_m3_ha": abs(corrected - raw),
                "delta_vs_raw_pct": ((corrected - raw) / raw * 100.0 if raw else 0.0),
            }
        )
    return pd.DataFrame(rows).sort_values("curve_id", kind="mergesort")


def build_curves(
    v1_curves: pd.DataFrame,
    model_curves: pd.DataFrame,
    mapping: pd.DataFrame,
) -> pd.DataFrame:
    """Return the 719-curve, 0..600 age table with only mapped curves changed."""
    v1 = v1_curves.copy()
    v1["age"] = pd.to_numeric(v1["x"], errors="raise").round().astype(np.int64)
    if not np.isclose(
        v1["x"].to_numpy(dtype=float),
        v1["age"].to_numpy(dtype=float),
        rtol=0.0,
        atol=1e-9,
    ).all():
        raise Ws4V2OperationalDatasetError("v1 curve x is not integral age")
    if v1.duplicated(["curve_id", "age"]).any():
        raise Ws4V2OperationalDatasetError("v1 curves have a duplicate curve/age row")
    ages = np.arange(0, CURVE_AGE_MAX + 1)
    if not (v1.groupby("curve_id").size() == ages.size).all():
        raise Ws4V2OperationalDatasetError(
            f"v1 curves do not cover ages 0..{CURVE_AGE_MAX} exactly"
        )
    v1_ids = np.sort(v1["curve_id"].unique())
    if len(v1_ids) != EXPECTED_WS4_CURVES:
        raise Ws4V2OperationalDatasetError(
            f"v1 dataset has {len(v1_ids)} curves, expected {EXPECTED_WS4_CURVES}"
        )
    mapped_ids = np.sort(mapping["curve_id"].to_numpy(dtype=np.int64))
    if len(mapped_ids) != EXPECTED_MAPPED_CURVES:
        raise Ws4V2OperationalDatasetError("mapped WS4 curve count is not 718")
    unmapped_ids = np.setdiff1d(v1_ids, mapped_ids, assume_unique=True)
    if not np.array_equal(unmapped_ids, np.array([1])):
        raise Ws4V2OperationalDatasetError(
            f"expected curve 1 to be the only unmapped curve, got {unmapped_ids}"
        )

    model_ages = np.arange(TRANSFORM_AGE_MIN, TRANSFORM_AGE_MAX + 1)
    values = model_curves.reindex(index=mapped_ids, columns=model_ages)
    if values.isna().any().any():
        raise Ws4V2OperationalDatasetError("mapped curves are missing ages 1..200")
    held = values.to_numpy(dtype=float)
    hold_200 = np.repeat(held[:, -1:], CURVE_AGE_MAX - TRANSFORM_AGE_MAX, axis=1)
    full_values = np.concatenate([np.zeros((held.shape[0], 1)), held, hold_200], axis=1)
    mapped_frame = pd.DataFrame(
        {
            "curve_id": np.repeat(mapped_ids, ages.size),
            "x": np.tile(ages.astype(float), mapped_ids.size),
            "y": full_values.reshape(-1),
        }
    )
    unchanged = v1[v1["curve_id"].isin(unmapped_ids)][["curve_id", "x", "y"]].copy()
    curves = pd.concat([mapped_frame, unchanged], ignore_index=True)
    curves = curves.sort_values(["curve_id", "x"], kind="mergesort").reset_index(
        drop=True
    )
    curves["curve_id"] = curves["curve_id"].astype(np.int64)
    curves["x"] = curves["x"].astype(float)
    curves["y"] = curves["y"].astype(float)

    if curves.duplicated(["curve_id", "x"]).any():
        raise Ws4V2OperationalDatasetError("v2 curves have a duplicate curve/age row")
    if curves["curve_id"].nunique() != EXPECTED_WS4_CURVES:
        raise Ws4V2OperationalDatasetError("v2 curve_id set is incomplete")
    if not (curves.groupby("curve_id").size() == ages.size).all():
        raise Ws4V2OperationalDatasetError("v2 curves do not cover ages 0..600")
    _finite_nonnegative(curves["y"].to_numpy(dtype=float), "v2 curve volume")
    mapped_rows = curves[curves["curve_id"].isin(mapped_ids)]
    zero_at_age_zero = mapped_rows.loc[mapped_rows["x"] == 0.0, "y"]
    if not np.allclose(zero_at_age_zero.to_numpy(dtype=float), 0.0, atol=1e-12):
        raise Ws4V2OperationalDatasetError("mapped v2 curves do not start at zero")
    age_200 = mapped_rows.loc[mapped_rows["x"] == 200.0].set_index("curve_id")["y"]
    age_201 = mapped_rows.loc[mapped_rows["x"] == 201.0].set_index("curve_id")["y"]
    if not np.allclose(
        age_201.to_numpy(dtype=float), age_200.to_numpy(dtype=float), atol=1e-12
    ):
        raise Ws4V2OperationalDatasetError("v2 curves do not hold the age-200 value")
    return curves


def _update_manifest(
    *,
    curves: pd.DataFrame,
    summary: dict[str, Any],
    target_dataset: Path,
) -> None:
    path = target_dataset / "manifest.json"
    manifest = json.loads((V1_DATASET / "manifest.json").read_text(encoding="utf-8"))
    manifest["artifact"] = ARTIFACT
    manifest["artifact_version"] = ARTIFACT_VERSION
    manifest["generated_utc"] = summary["generated_utc"]
    manifest["status"] = "diagnostic"
    manifest["labels"] = LABELS
    manifest["target_dataset"] = _relative(target_dataset)
    manifest["parent_v1_dataset"] = _relative(V1_DATASET)
    manifest.setdefault("metadata", {})
    manifest["metadata"]["operational_curves"] = summary["operational_curves"]
    manifest["metadata"]["source_policy"] = summary["policy"]
    manifest["metadata"]["audit"] = summary.get("audit")
    manifest["metadata"]["strict_status"] = summary.get("strict_status")
    manifest["metadata"]["local_status"] = summary.get("local_status")
    manifest["metadata"]["raw_rsyc"] = summary["raw_rsyc"]
    manifest["metadata"]["v100_delta"] = summary["v100_delta"]
    manifest["metadata"]["source_mix"] = summary["mix"]
    manifest["metadata"]["flags"] = summary["flags"]
    manifest["metadata"]["diagnostic_only"] = True
    manifest["metadata"]["national_yield_validated"] = False
    manifest["metadata"]["v1_status"] = "experimental_no_fit"
    manifest["metadata"]["v1_production_baseline"] = False
    manifest["metadata"]["v100_preserved"] = False
    manifest["metadata"]["v100_delta_recorded"] = True
    manifest["metadata"]["v1_dataset_unchanged"] = True
    manifest["metadata"]["official_osecan_changed"] = False
    manifest["metadata"]["chain_v51_unchanged"] = True
    options = manifest.setdefault("options", {})
    options["curve_basis"] = (
        f"{summary['policy']['name']}: {summary['policy']['description']}"
    )
    options["curve_source_commit"] = SOURCE_COMMIT
    options["v1_status"] = "experimental_no_fit"
    options["managed_track_policy"] = (
        "managed tracks share the model curve; no planting response"
    )
    manifest["output_hashes"] = {
        name: _sha256(target_dataset / name) for name in DATASET_TABLES
    }
    _write_json(path, manifest)
    _ = curves


def _write_dataset(
    *,
    curves: pd.DataFrame,
    summary: dict[str, Any],
    force: bool,
    target_dataset: Path,
) -> dict[str, str]:
    if target_dataset.exists():
        if not force:
            raise Ws4V2OperationalDatasetError(
                f"dataset already exists: {target_dataset}; use --force"
            )
        shutil.rmtree(target_dataset)
    target_dataset.mkdir(parents=True)
    for name in DATASET_TABLES:
        if name == "curves.parquet":
            continue
        shutil.copy2(V1_DATASET / name, target_dataset / name)
    curves.to_parquet(target_dataset / "curves.parquet", index=False)
    _update_manifest(curves=curves, summary=summary, target_dataset=target_dataset)
    return _file_hashes(target_dataset, DATASET_TABLES)


def _v1_snapshot() -> dict[str, str]:
    hashes = _file_hashes(V1_DATASET, DATASET_TABLES)
    for path in (V1_DATASET / "manifest.json", V1_CURVE_MAPPING, V1_BUILD_SUMMARY):
        if not path.is_file():
            raise Ws4V2OperationalDatasetError(f"missing v1 input: {path}")
        hashes[_relative(path)] = _sha256(path)
    return hashes


def _v100_delta_stats(
    table: pd.DataFrame, abs_column: str, pct_column: str, value_column: str
) -> dict[str, Any]:
    mapped = table[table["mapped"]]
    abs_delta = mapped[abs_column]
    worst = mapped.loc[abs_delta.idxmax()]
    return {
        "n_curves": len(mapped),
        "max_abs_delta_m3_ha": float(abs_delta.max()),
        "mean_abs_delta_m3_ha": float(abs_delta.mean()),
        "median_abs_delta_m3_ha": float(abs_delta.median()),
        "curves_over_0_01_m3_ha": int((abs_delta > 0.01).sum()),
        "curves_over_0_1_m3_ha": int((abs_delta > 0.1).sum()),
        "max_abs_delta_pct": float(mapped[pct_column].abs().max()),
        "worst_curve_id": int(worst["curve_id"]),
        "worst_corrected_v100_m3_ha": float(worst[value_column]),
        "preserved": False,
    }


def _v100_summary(table: pd.DataFrame) -> dict[str, Any]:
    return {
        "v1_experimental": {
            **_v100_delta_stats(
                table,
                "abs_delta_vs_v1_m3_ha",
                "delta_vs_v1_pct",
                "v1_experimental_v100_m3_ha",
            ),
            "note": (
                "v1 is an unfitted experimental transform (experimental_no_fit), "
                "not a production curve or valid fallback/baseline"
            ),
        },
        "raw_rsyc": {
            **_v100_delta_stats(
                table,
                "abs_delta_vs_raw_m3_ha",
                "delta_vs_raw_pct",
                "raw_rsyc_v100_m3_ha",
            ),
            "note": (
                "primary diagnostic V100 comparison; V100 is not preserved by "
                "the corrected v2/raw policy"
            ),
        },
        "v1_status": "experimental_no_fit",
        "v1_production_baseline": False,
        "preserved": False,
    }


def _policy_description(policy: str) -> str:
    if policy == POLICY_V2_ELSE_RAW:
        return (
            "v2_core/v2_transfer where fitted and not regression-flagged; "
            "raw RSYC otherwise"
        )
    if policy == POLICY_V2_ELSE_WITHHELD:
        return (
            "v2_core/v2_transfer where fitted and not regression-flagged; "
            "withhold the cell/curve otherwise"
        )
    if policy == POLICY_RAW:
        return "raw RSYC for every operational cell"
    if policy == POLICY_AUDITED:
        return (
            "v2_operational for the 273 audited BC/QC curves and for "
            "transfer-province curves that pass their own rules; raw RSYC "
            "for every excluded/no-level/regression/unsupported curve"
        )
    if policy == POLICY_STRICT:
        return (
            "v2_operational only for the 98 strict v4.2 BC/QC curves and for "
            "transfer-province curves that pass their own rules; raw RSYC "
            "for review_required, excluded, no_model, no-level, regression, "
            "and unsupported curves"
        )
    if policy == POLICY_LOCAL_ONLY:
        return (
            "v2_operational only for the 194 local-calibrated BC/QC curves "
            "and for transfer-province curves that pass their own rules; raw "
            "RSYC for validated donors, weak-donor review_required, no_model, "
            "no-level, regression, and unsupported curves"
        )
    if policy == POLICY_LOCAL:
        return (
            "v2_operational only for the 194 local-calibrated plus 252 "
            "pre-registered validated-donor BC/QC curves and for "
            "transfer-province curves that pass their own rules; raw RSYC "
            "for weak-donor review_required, no_model, no-level, regression, "
            "and unsupported curves"
        )
    if policy == POLICY_SCOPE_C:
        return (
            "scope C: v2_operational only for the 465 local-calibrated and "
            "validated-donor BC/QC curves and for transfer-province curves "
            "that pass their own rules; raw RSYC for review_required, "
            "no_model, no-level, regression, and unsupported curves"
        )
    raise Ws4V2OperationalDatasetError(f"unknown source policy: {policy}")


def build(
    *,
    force: bool = False,
    policy: str = POLICY_V2_ELSE_RAW,
    target_dataset: Path = DATASET_DIR,
    audit_path: Path = V2_AUDIT,
    status_path: Path = V2_STATUS,
    local_status_path: Path = V2_LOCAL_STATUS,
    scope_c_status_path: Path = V2_SCOPE_C_STATUS,
) -> dict[str, Any]:
    """Build the diagnostic dataset and return its build summary."""
    if policy not in POLICIES:
        raise Ws4V2OperationalDatasetError(f"unknown source policy: {policy}")
    target_dataset = target_dataset.resolve()
    if target_dataset == V1_DATASET.resolve():
        raise Ws4V2OperationalDatasetError("refusing to overwrite the v1 dataset")
    v1_before = _v1_snapshot()
    v1_curves = pd.read_parquet(V1_DATASET / "curves.parquet")
    if list(v1_curves.columns) != ["curve_id", "x", "y"]:
        raise Ws4V2OperationalDatasetError(
            f"unexpected v1 curves columns: {list(v1_curves.columns)}"
        )
    inputs = load_inputs()
    audit = load_audit_dispositions(audit_path) if policy == POLICY_AUDITED else None
    strict_status = None
    status_commit = STATUS_COMMIT
    status_source = status_path
    if policy == POLICY_STRICT:
        strict_status = load_strict_status(status_path)
    elif policy in {POLICY_LOCAL, POLICY_LOCAL_ONLY}:
        strict_status = load_local_status(local_status_path)
        if policy == POLICY_LOCAL_ONLY:
            strict_status["operational_eligible"] = strict_status["disposition"].eq(
                "operational"
            )
        status_commit = LOCAL_STATUS_COMMIT
        status_source = local_status_path
    elif policy == POLICY_SCOPE_C:
        strict_status = load_scope_c_status(scope_c_status_path)
        status_commit = SCOPE_C_STATUS_COMMIT
        status_source = scope_c_status_path
    raw_curves = load_raw_curves(inputs.manifest)
    selected = selected_cell_curves(inputs, raw_curves, policy, audit, strict_status)
    model_curves = aggregate_model_curves(inputs, selected)
    raw_selected = selected_cell_curves(inputs, raw_curves, POLICY_RAW)
    raw_model_curves = aggregate_model_curves(inputs, raw_selected)
    curves = build_curves(v1_curves, model_curves, inputs.mapping)

    cell_choice = selected.groupby("curve_uid", as_index=False).agg(
        selected_source=("selected_source", "first"),
        withheld=("withheld", "first"),
    )
    choice = inputs.manifest.merge(
        cell_choice, on="curve_uid", how="left", validate="one_to_one"
    )
    links = _operational_links(inputs).merge(
        cell_choice, on="curve_uid", how="left", validate="many_to_one"
    )
    if links["selected_source"].isna().any():
        raise Ws4V2OperationalDatasetError("an operational cell has no selected source")
    audit_summary: dict[str, Any] | None = None
    if audit is not None:
        audit_join = inputs.manifest[["curve_uid", "province", "area_ha"]].merge(
            audit[["curve_uid", "disposition", "disposition_reason"]],
            on="curve_uid",
            how="inner",
            validate="one_to_one",
        )
        included = audit_join[audit_join["disposition"] == "include_flagged"]
        excluded = audit_join[audit_join["disposition"] == "exclude_operational"]
        audit_summary = {
            "path": str(audit_path),
            "sha256": _sha256(audit_path),
            "commit": AUDIT_COMMIT,
            "basis": "v2_potential",
            "operational_curves": len(included),
            "excluded_curves": len(excluded),
            "operational_by_province": {
                str(province): len(group)
                for province, group in included.groupby("province")
            },
            "excluded_by_province": {
                str(province): len(group)
                for province, group in excluded.groupby("province")
            },
            "operational_area_ha": float(included["area_ha"].sum()),
            "excluded_area_ha": float(excluded["area_ha"].sum()),
            "excluded_reasons": {
                str(reason): len(group)
                for reason, group in excluded.groupby("disposition_reason")
            },
        }
    status_summary: dict[str, Any] | None = None
    if strict_status is not None:
        status_join = inputs.manifest[["curve_uid", "province", "area_ha"]].merge(
            strict_status[["curve_uid", "disposition", "reason_code"]],
            on="curve_uid",
            how="inner",
            validate="one_to_one",
        )
        local = policy in {POLICY_LOCAL, POLICY_LOCAL_ONLY, POLICY_SCOPE_C}
        if policy == POLICY_SCOPE_C:
            basis = "scope_c_qc_pep_full"
        elif local:
            basis = "v2_local_calibration"
        else:
            basis = "v4.2_strict"
        status_summary = {
            "path": str(status_source),
            "sha256": _sha256(status_source),
            "commit": status_commit,
            "basis": basis,
            "counts": {
                str(disposition): len(group)
                for disposition, group in status_join.groupby("disposition")
            },
            "by_province": {
                str(province): {
                    str(disposition): len(group)
                    for disposition, group in province_group.groupby("disposition")
                }
                for province, province_group in status_join.groupby("province")
            },
            "area_ha": {
                str(disposition): float(group["area_ha"].sum())
                for disposition, group in status_join.groupby("disposition")
            },
            "reason_codes": {
                str(reason): len(group)
                for reason, group in status_join[
                    status_join["disposition"] == "review_required"
                ].groupby("reason_code")
            },
            "uid_1023": (
                {
                    "disposition": "no_model",
                    "reason_code": "no_species_points",
                    "note": "no same-tile, same-species, same-BEC PSP/PEP points",
                }
                if local
                else {
                    "disposition": "review_required",
                    "reason_code": "model_misfit",
                    "note": "F3 PSP cloud has 0 PICE.MAR points",
                }
            ),
        }
    source_mix = _source_shares(links)
    v100_table = v100_delta_table(
        v1_curves, model_curves, raw_model_curves, inputs.mapping
    )

    global_mix = _mix_summary(choice, "global_3948_cells")
    mapped_mix = _mix_summary(links, "ws4_mapped_2723_cells")
    curve_mix = {
        "curves_with_v2_core": int((source_mix["v2_core_share"] > 0.0).sum()),
        "curves_with_v2_transfer": int((source_mix["v2_transfer_share"] > 0.0).sum()),
        "curves_with_raw_rsyc": int((source_mix["raw_rsyc_share"] > 0.0).sum()),
        "curves_with_withheld": int((source_mix["withheld_share"] > 0.0).sum()),
        "curves_with_any_v2": int(
            (
                (source_mix["v2_core_share"] > 0.0)
                | (source_mix["v2_transfer_share"] > 0.0)
            ).sum()
        ),
        "pure_v2_core": int((source_mix["v2_core_share"] == 1.0).sum()),
        "pure_raw_rsyc": int((source_mix["raw_rsyc_share"] == 1.0).sum()),
        "mixed_source_curves": int(source_mix["mixed_source"].sum()),
        "n_curves": len(source_mix),
    }
    mix = {
        "global": global_mix,
        "ws4_mapped": mapped_mix,
        "ws4_curves": curve_mix,
    }
    flags = {
        "global": _flag_summary(choice),
        "ws4_mapped": _flag_summary(links),
    }
    v100_summary = _v100_summary(v100_table)

    withheld_curves = sorted(
        int(curve_id)
        for curve_id, group in source_mix.groupby("curve_id")
        if float(group["withheld_share"].iloc[0]) >= 1.0
    )
    generated = datetime.now(UTC).isoformat(timespec="seconds")
    summary: dict[str, Any] = {
        "artifact": ARTIFACT,
        "artifact_version": ARTIFACT_VERSION,
        "generated_utc": generated,
        "status": "diagnostic",
        "labels": LABELS,
        "source_commit": SOURCE_COMMIT,
        "parent_v1_dataset": _relative(V1_DATASET),
        "target_dataset": _relative(target_dataset),
        "policy": {
            "name": policy,
            "description": _policy_description(policy),
            "v2_eligible_sources": list(V2_SOURCE_VALUES),
            "v2_requires_no_regression": True,
            "v2_requires_supported_quality": True,
            "fallback": (
                "raw_rsyc" if policy != POLICY_V2_ELSE_WITHHELD else "withheld"
            ),
            "v1_used": False,
            "v1_status": "experimental_no_fit",
            "v1_production_baseline": False,
        },
        "audit": audit_summary,
        "strict_status": status_summary if policy not in {POLICY_LOCAL, POLICY_SCOPE_C} else None,
        "local_status": status_summary if policy in {POLICY_LOCAL, POLICY_SCOPE_C} else None,
        "raw_rsyc": {
            "path": str(RSYC_LIBRARY),
            "sha256": _sha256(RSYC_LIBRARY),
            "formula": "b1 * exp(-b4*age) * (1 - exp(-b2*age))**b3",
            "cells": int(inputs.manifest["curve_uid"].nunique()),
            "cells_used": int((selected["selected_source"] == "raw_rsyc").sum()),
        },
        "operational_curves": {
            "artifact": "v2_operational_curves",
            "source_commit": SOURCE_COMMIT,
            "curves_path": str(V2_CURVES),
            "curves_sha256": _sha256(V2_CURVES),
            "manifest_path": str(V2_MANIFEST),
            "manifest_sha256": _sha256(V2_MANIFEST),
            "ws4_curves_in_dataset": EXPECTED_WS4_CURVES,
            "ws4_curves_mapped": EXPECTED_MAPPED_CURVES,
            "models_mapped": int(inputs.mapping["model_id"].nunique()),
            "operational_cell_curves": len(inputs.manifest),
            "ws4_mapped_cell_curves": len(links),
            "v2_cell_curves": int(
                (selected["selected_source"].isin(V2_SOURCE_VALUES)).sum()
            ),
            "raw_rsyc_cell_curves": int(
                (selected["selected_source"] == "raw_rsyc").sum()
            ),
            "withheld_cell_curves": int(
                (selected["selected_source"] == "withheld").sum()
            ),
            "withheld_ws4_curves": withheld_curves,
            "aggregation": (
                f"{_policy_description(policy)}; then area_ha-weighted mean per "
                "WS4 model_id and curve_id"
            ),
            "ages": {
                "0": "0 m3/ha for mapped curves; curve 1 unchanged",
                "1_200": "selected v2 operational or raw RSYC area-weighted volume",
                "201_600": "held at the age-200 value",
            },
            "unreferenced_curves": [
                {"curve_id": 1, "note": "unreferenced; copied unchanged from v1"}
            ],
        },
        "mix": mix,
        "flags": flags,
        "v100_delta": v100_summary,
        "checks": {
            "curve_count": int(curves["curve_id"].nunique()),
            "curves_per_age_grid": int(curves.groupby("curve_id").size().min()),
            "duplicate_curve_age_rows": int(curves.duplicated(["curve_id", "x"]).sum()),
            "age_min": float(curves["x"].min()),
            "age_max": float(curves["x"].max()),
            "mapped_age_zero_zero": True,
            "mapped_201_600_held": True,
            "nonfinite_volume_rows": int(
                (~np.isfinite(curves["y"].to_numpy(dtype=float))).sum()
            ),
            "negative_volume_rows": int((curves["y"] < -1e-12).sum()),
        },
    }

    target_dataset.parent.mkdir(parents=True, exist_ok=True)
    _write_dataset(
        curves=curves,
        summary=summary,
        force=force,
        target_dataset=target_dataset,
    )

    v1_after = _v1_snapshot()
    v1_unchanged = v1_before == v1_after
    if not v1_unchanged:
        changed = sorted(
            key for key in v1_before if v1_before.get(key) != v1_after.get(key)
        )
        raise Ws4V2OperationalDatasetError(
            "v1 dataset changed during the build: " + ", ".join(changed)
        )
    summary["v1_hashes_before"] = v1_before
    summary["v1_hashes_after"] = v1_after
    summary["v1_dataset_unchanged"] = True
    summary["v1_dataset_path"] = _relative(V1_DATASET)
    summary["output_hashes"] = {
        name: _sha256(target_dataset / name) for name in DATASET_TABLES
    }

    source_mix.to_csv(target_dataset.parent / "curve_source_mix.csv", index=False)
    v100_table.to_csv(target_dataset.parent / "curve_v100_delta.csv", index=False)
    _write_json(target_dataset.parent / "build_summary.json", summary)
    _write_json(target_dataset / "build_summary.json", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the WS4 119 Mm3 v2 operational diagnostic dataset"
    )
    parser.add_argument(
        "--force", action="store_true", help="replace an existing target dataset"
    )
    parser.add_argument(
        "--policy",
        choices=POLICIES,
        default=POLICY_V2_ELSE_RAW,
        help="operational source policy",
    )
    parser.add_argument(
        "--target-dataset",
        type=Path,
        default=DATASET_DIR,
        help="output dataset directory",
    )
    parser.add_argument(
        "--audit-path",
        type=Path,
        default=V2_AUDIT,
        help="v2 curve audit CSV",
    )
    parser.add_argument(
        "--status-path",
        type=Path,
        default=V2_STATUS,
        help="v4.2 strict applicability status JSON",
    )
    parser.add_argument(
        "--local-status-path",
        type=Path,
        default=V2_LOCAL_STATUS,
        help="local-calibrated status JSON",
    )
    parser.add_argument(
        "--scope-c-status-path",
        type=Path,
        default=V2_SCOPE_C_STATUS,
        help="scope-C QC PEP full status JSON",
    )
    args = parser.parse_args()
    summary = build(
        force=args.force,
        policy=args.policy,
        target_dataset=args.target_dataset,
        audit_path=args.audit_path,
        status_path=args.status_path,
        local_status_path=args.local_status_path,
        scope_c_status_path=args.scope_c_status_path,
    )
    print(
        json.dumps(
            {
                "status": summary["status"],
                "policy": summary["policy"],
                "target_dataset": summary["target_dataset"],
                "v100_delta": summary["v100_delta"],
                "mix": summary["mix"],
                "v1_dataset_unchanged": summary["v1_dataset_unchanged"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
