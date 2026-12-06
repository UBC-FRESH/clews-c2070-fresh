"""Export the frozen QC casebook into the live v2 payload and status.

The QC snapshot is the only source of QC grades and payloads.  BC records and
the BC v4.11 status are preserved.  Merchantable BFEC/Natura is a prior only and
never becomes a total-volume v2 payload.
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

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SNAPSHOT = Path("tmp/qc_casebook/qc_casebook_snapshot.json")
V2_QC = Path("ui/public/data/yield_curves/v2_qc.json")
V2_STATUS = Path("ui/public/data/yield_curves/v2_status.json")
INDEX = Path("ui/public/data/yield_curves/index.json")
MANIFEST = Path("ui/public/data/yield_curves/manifest.json")


class ExportError(RuntimeError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ExportError("export_qc_casebook_ui: " + message)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"


def _finite_or_none(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _load(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(_canonical(payload), encoding="utf-8")


def _payload_from_snapshot(curve: dict[str, Any]) -> list[float] | None:
    payload = curve.get("payload")
    if isinstance(payload, list) and len(payload) == 200 and all(
        isinstance(value, (int, float)) and math.isfinite(float(value)) and float(value) >= 0
        for value in payload
    ):
        return [float(value) for value in payload]
    return None


def update_v2_qc(v2: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    records = snapshot["curves"]
    grades = snapshot["summary"]["grades"]
    quality = {"ok": 0, "thin": 0, "fail": 0, "no_ratio_model": 0}
    for uid, curve in v2["curves"].items():
        record = records.get(str(uid))
        _require(record is not None, f"QC snapshot missing {uid}")
        grade = str(record["grade"])
        payload = _payload_from_snapshot(record) if record.get("operational") else None
        raw = curve.get("raw") or []
        raw_v100 = float(raw[99]) if len(raw) > 99 else 0.0
        if payload is not None:
            v100 = payload[99]
            ratio = v100 / raw_v100 if raw_v100 > 0 else None
            curve["v2_potential"] = payload
            curve["v2_landscape"] = list(payload)
            curve["modes"] = ["potential", "landscape"]
            curve["r100"] = ratio
            curve["anchor_ratio"] = ratio
            curve["r100_potential"] = ratio
            curve["r100_landscape"] = ratio
            curve["anchor_age"] = 100
            curve["anchor_source"] = str(record.get("payload_method") or "qc_local_5param")
            curve["model_age_range"] = [1, 200]
            curve["profile_quality"] = "thin" if grade == "PROVISIONAL" else "ok"
            curve["quality"] = curve["profile_quality"]
            curve["extrapolated"] = False
            quality[curve["quality"]] += 1
        else:
            curve["v2_potential"] = None
            curve["v2_landscape"] = None
            curve["modes"] = []
            curve["r100"] = None
            curve["anchor_ratio"] = None
            curve["r100_potential"] = None
            curve["r100_landscape"] = None
            curve["anchor_source"] = ""
            curve["model_age_range"] = None
            curve["profile_quality"] = "no_ratio_model"
            curve["quality"] = "no_ratio_model"
            curve["extrapolated"] = False
            quality["no_ratio_model"] += 1
        curve["casebook_grade"] = grade.lower()
        curve["casebook_tier"] = grade
        curve["casebook_basis"] = "group" if grade in {"GROUP", "PROVISIONAL"} else str(record.get("species_basis") or "group")
        curve["casebook_group"] = record.get("group_value")
        curve["casebook_reason"] = record.get("grade_reason")
        curve["qc_fit_method"] = record.get("fit_method")
        curve["qc_fit_r2"] = record.get("fit_r2")
        curve["age_basis"] = "qc_pep_core_height"
        curve["age_basis_mismatch_bc"] = True
        curve["qc_dom_bio"] = record.get("qc_dom_bio_name")
        curve["qc_local_n"] = record.get("local_n")
        curve["qc_local_bins"] = record.get("local_bins")
        curve["qc_local_cmai"] = record.get("local_cmai")
        curve["qc_local_cmai_age"] = record.get("local_cmai_age")
        curve["qc_heldout_median_abs_log"] = record.get("heldout_older_half_median_abs_log")
        curve["bfec_merchantable_prior"] = grade == "BFEC_PRIOR"
        for key, value in list(curve.items()):
            curve[key] = _finite_or_none(value)
    modelled = int(snapshot["summary"]["operational"])
    def _has_dom_bio(record: dict[str, Any]) -> bool:
        value = record.get("qc_dom_bio_name")
        return isinstance(value, str) and bool(value.strip())

    def _has_bec(record: dict[str, Any]) -> bool:
        value = record.get("bec")
        return isinstance(value, str) and bool(value.strip()) and value.strip().lower() != "nan"

    missing_dom_bio = sum(1 for record in records.values() if not _has_dom_bio(record))
    missing_bec = sorted(
        int(uid)
        for uid, record in records.items()
        if not _has_dom_bio(record) and not _has_bec(record)
    )
    v2["counts"] = {
        "curves": 674,
        "with_operational_payload": modelled,
        "without_operational_payload": 674 - modelled,
        "with_ratio_model": modelled,
        "without_ratio_model": 674 - modelled,
        "quality": quality,
    }
    metadata = v2.setdefault("metadata", {})
    metadata["missing_dom_bio_curves"] = missing_dom_bio
    metadata["missing_bec_uids"] = missing_bec
    metadata["missing_bec_note"] = (
        "Curves without a BEC/dom_bio label are all BFEC merchantable prior; "
        "no BEC/dom_bio was invented."
    )
    metadata["missing_dom_bio_note"] = (
        "Curves without a qc_dom_bio label are either BFEC merchantable prior "
        "or have a prior label only; no BEC/dom_bio was invented."
    )
    domain_rows = []
    by_domain: dict[str, dict[str, Any]] = {}
    for uid, curve in v2["curves"].items():
        record = records[str(uid)]
        domain = str(curve.get("domain") or "unknown")
        bucket = by_domain.setdefault(
            domain,
            {"domain": domain, "curves": 0, "modelled": 0, "no_model": 0, "models": [], "quality": {"ok": 0, "thin": 0, "fail": 0, "no_ratio_model": 0}},
        )
        bucket["curves"] += 1
        if record.get("operational"):
            bucket["modelled"] += 1
        else:
            bucket["no_model"] += 1
        bucket["quality"][curve["quality"]] += 1
        model = str(curve.get("model_id") or "")
        if model and model not in bucket["models"]:
            bucket["models"].append(model)
    for bucket in by_domain.values():
        bucket["models"] = sorted(bucket["models"])
    domain_rows = sorted(by_domain.values(), key=lambda item: item["domain"])
    v2["domains"]["summary"] = domain_rows
    v2["metadata"] = dict(v2.get("metadata") or {})
    v2["metadata"]["qc_casebook"] = {
        "status": "qc_casebook_graded",
        "exact_species_available": False,
        "age_basis": "QC PEP core-height age; not BC total age",
        "grades": grades,
        "note": "QC local curves are group/softwood/hardwood; no exact-species verification is claimed. BFEC is merchantable prior only.",
    }
    v2["generated_utc"] = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return v2


def _qc_record(record: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    grade = str(record["grade"])
    base = dict(old)
    base.update(
        {
            "casebook_tier": grade,
            "casebook_cause": record.get("grade_reason"),
            "casebook_fix": record.get("payload_method"),
            "age_basis": "qc_pep_core_height",
            "age_basis_mismatch_bc": True,
            "bfec_merchantable_prior": grade == "BFEC_PRIOR",
            "qc_dom_bio": record.get("qc_dom_bio_name"),
            "qc_group": record.get("group_value"),
            "qc_fit_method": record.get("fit_method"),
            "qc_fit_r2": record.get("fit_r2"),
            "model_flags": [],
            "model_policy": None,
            "qc_delay": None,
            "qc_delay_flag": None,
            "qc_hump": False,
            "qc_local_n": record.get("local_n"),
            "qc_local_bins": record.get("local_bins"),
            "qc_cmai": record.get("local_cmai"),
            "qc_cmai_age": record.get("local_cmai_age"),
            "qc_heldout_median_abs_log": record.get("heldout_older_half_median_abs_log"),
            "qc_additional_biomass": False,
        }
    )
    if grade in {"GROUP", "PROVISIONAL", "DONOR"}:
        tier = {"GROUP": "casebook_group", "PROVISIONAL": "casebook_provisional", "DONOR": "casebook_donor"}[grade]
        base.update(
            {
                "coverage": "modelled",
                "disposition": "operational",
                "operational_tier": tier,
                "grade": grade.lower(),
                "reason_code": "qc_casebook_" + grade.lower(),
                "reason": {
                    "GROUP": "QC local group median passed the hard/level gate; explicit group display, not exact-species verification",
                    "PROVISIONAL": "QC local group median passed with thin/held-out or fallback evidence; provisional",
                    "DONOR": "QC donor gate passed; out-of-sample at the stratum, not tile validation",
                }[grade],
                "payload_available": True,
            }
        )
    elif grade == "REVIEW":
        base.update(
            {
                "coverage": "modelled",
                "disposition": "review_required",
                "operational_tier": None,
                "grade": "review",
                "reason_code": "qc_casebook_review",
                "reason": "QC casebook review: " + str(record.get("grade_reason") or "gate"),
                "payload_available": False,
            }
        )
    elif grade == "BFEC_PRIOR":
        base.update(
            {
                "coverage": "no_model",
                "disposition": "no_model",
                "operational_tier": None,
                "grade": "bfec_prior",
                "reason_code": "bfec_merchantable_prior",
                "reason": "BFEC/Natura merchantable prior only; not total-volume certified and no total v2 payload",
                "payload_available": False,
            }
        )
    else:
        base.update(
            {
                "coverage": "no_model",
                "disposition": "no_model",
                "operational_tier": None,
                "grade": "no_model",
                "reason_code": "qc_no_model",
                "reason": "QC no local group evidence and no passing donor/payload",
                "payload_available": False,
            }
        )
    return {key: _finite_or_none(value) for key, value in base.items()}


def update_status(status: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    records = snapshot["curves"]
    qc_records = status["provinces"]["QC"]["curves"]
    _require(len(qc_records) == 674, "QC status must cover 674 curves")
    for uid, old in qc_records.items():
        record = records.get(str(uid))
        _require(record is not None, f"QC snapshot missing status {uid}")
        qc_records[uid] = _qc_record(record, old)
    grades = snapshot["summary"]["grades"]
    operational = int(snapshot["summary"]["operational"])
    review = int(snapshot["summary"]["review"])
    no_model = int(snapshot["summary"]["no_model"])
    status["counts"]["by_province"]["QC"] = {
        "curves": 674,
        "modelled": operational + review,
        "operational": operational,
        "review_required": review,
        "excluded": 0,
        "no_model": no_model,
        "casebook_pending": 0,
    }
    bc = status["counts"]["by_province"]["BC"]
    status["counts"]["totals"] = {
        "curves": int(bc["curves"]) + 674,
        "modelled": int(bc["modelled"]) + operational + review,
        "operational": int(bc["operational"]) + operational,
        "review_required": int(bc["review_required"]) + review,
        "excluded": 0,
        "no_model": int(bc["no_model"]) + no_model,
        "casebook_pending": 0,
    }
    status["counts"]["casebook_pending"] = 0
    tiers: dict[str, int] = {}
    for record in status["provinces"]["BC"]["curves"].values():
        if record.get("disposition") == "operational":
            tier = str(record.get("operational_tier") or "unclassified")
            tiers[tier] = tiers.get(tier, 0) + 1
    tiers["casebook_group"] = tiers.get("casebook_group", 0) + int(grades.get("GROUP", 0))
    tiers["casebook_provisional"] = tiers.get("casebook_provisional", 0) + int(grades.get("PROVISIONAL", 0))
    tiers["casebook_donor"] = tiers.get("casebook_donor", 0) + int(grades.get("DONOR", 0))
    status["counts"]["operational_tiers"] = dict(sorted(tiers.items()))
    review_reasons: dict[str, int] = {}
    for record in status["provinces"]["BC"]["curves"].values():
        if record.get("disposition") == "review_required":
            code = str(record.get("reason_code") or "review")
            review_reasons[code] = review_reasons.get(code, 0) + 1
    review_reasons["qc_casebook_review"] = int(grades.get("REVIEW", 0))
    status["counts"]["review_reasons"] = dict(sorted(review_reasons.items()))
    status["qc_grades"] = {key: int(value) for key, value in grades.items()}
    status["qc_casebook"] = {
        "status": "qc_casebook_graded",
        "snapshot": str(SNAPSHOT),
        "snapshot_sha256": snapshot.get("snapshot_sha256"),
        "exact_species_available": False,
        "age_basis": "QC PEP core-height age; not BC total age",
        "payload_method": snapshot["summary"].get("payload_method", "qc_local_5param"),
        "observed_display": snapshot["summary"].get("observed_display", "binned_median_pchip"),
        "bfec_basis": "merchantable managed/AAC; prior only, never total truth",
        "grades": {key: int(value) for key, value in grades.items()},
        "operational": operational,
        "review": review,
        "no_model": no_model,
    }
    if isinstance(status.get("provinces"), dict) and "QC" in status["provinces"]:
        status["provinces"]["QC"]["modelled"] = operational + review
        status["provinces"]["QC"]["no_model"] = no_model
    casebook = dict(status.get("casebook") or {})
    casebook["qc_status"] = "qc_casebook_graded"
    casebook["qc"] = status["qc_casebook"]
    status["casebook"] = casebook
    sources = dict(status.get("sources") or {})
    sources["qc_casebook"] = str(SNAPSHOT)
    sources["qc_casebook_exporter"] = "workflows/ui/export_qc_casebook_ui.py"
    status["sources"] = sources
    status["generated_utc"] = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return status


def _update_bundle_index(index: dict[str, Any], v2: dict[str, Any], status: dict[str, Any]) -> dict[str, Any]:
    index["v2"]["counts"]["by_province"]["QC"] = v2["counts"]
    bc_counts = index["v2"]["counts"]["by_province"]["BC"]
    index["v2"]["counts"]["curves"] = int(bc_counts["curves"]) + 674
    index["v2"]["counts"]["with_operational_payload"] = int(
        bc_counts["with_operational_payload"]
    ) + int(v2["counts"]["with_operational_payload"])
    index["v2"]["counts"]["without_operational_payload"] = int(
        bc_counts["without_operational_payload"]
    ) + int(v2["counts"]["without_operational_payload"])
    index["v2"]["counts"]["with_ratio_model"] = int(
        bc_counts["with_ratio_model"]
    ) + int(v2["counts"]["with_ratio_model"])
    index["v2"]["counts"]["without_ratio_model"] = int(
        bc_counts["without_ratio_model"]
    ) + int(v2["counts"]["without_ratio_model"])
    qc = index["v2"]["provinces"]["QC"]
    qc["expected_with_ratio_model"] = int(v2["counts"]["with_ratio_model"])
    qc["with_operational_payload_count"] = int(v2["counts"]["with_operational_payload"])
    qc["without_operational_payload_count"] = int(
        v2["counts"]["without_operational_payload"]
    )
    qc["with_ratio_model_count"] = int(v2["counts"]["with_ratio_model"])
    qc["without_ratio_model_count"] = int(v2["counts"]["without_ratio_model"])
    for key in ("expected_modelled", "modelled_count", "no_model_count"):
        qc.pop(key, None)
    qc["sha256"] = _sha256_file(ROOT / V2_QC)
    index["v2"]["qc_casebook"] = status.get("qc_casebook")
    return index


def _update_manifest(manifest: dict[str, Any], index: dict[str, Any], status: dict[str, Any]) -> dict[str, Any]:
    manifest["v2"] = index["v2"]
    manifest["generated_utc"] = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for record in manifest.get("generated", []):
        path = record.get("path")
        if path == "yield_curves/v2_qc.json":
            record["sha256"] = _sha256_file(ROOT / V2_QC)
            record["bytes"] = (ROOT / V2_QC).stat().st_size
            record["curves"] = 674
        elif path == "yield_curves/v2_status.json":
            record["sha256"] = _sha256_file(ROOT / V2_STATUS)
            record["bytes"] = (ROOT / V2_STATUS).stat().st_size
        elif path == "yield_curves/index.json":
            record["sha256"] = _sha256_file(ROOT / INDEX)
            record["bytes"] = (ROOT / INDEX).stat().st_size
            record["curves"] = len(index.get("curves", []))
    manifest["qc_casebook"] = status.get("qc_casebook")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    snapshot = _load(ROOT / SNAPSHOT)
    _require(snapshot.get("summary", {}).get("curves") == 674, "QC snapshot must cover 674 curves")
    v2 = update_v2_qc(_load(ROOT / V2_QC), snapshot)
    status = update_status(_load(ROOT / V2_STATUS), snapshot)
    if args.check:
        print(json.dumps({"qc": status["qc_casebook"], "counts": status["counts"]["by_province"]["QC"]}, indent=2))
        return 0
    _write(ROOT / V2_QC, v2)
    _write(ROOT / V2_STATUS, status)
    index = _update_bundle_index(_load(ROOT / INDEX), v2, status)
    _write(ROOT / INDEX, index)
    manifest = _update_manifest(_load(ROOT / MANIFEST), index, status)
    _write(ROOT / MANIFEST, manifest)
    print(json.dumps({"qc": status["qc_casebook"], "counts": status["counts"]["by_province"]["QC"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
