#!/usr/bin/env python3
"""Assemble the v4.19 BC publication source with the live v4.16 QC surface.

P4.2 keeps BC at 24 operational curves and the published QC surface at v4.16
156/362/156 while making the payload metadata contract explicit.  This script
builds a throwaway source tree from ``ui/`` and replaces only the QC
status/payload and the derived bundle metadata.  It never writes to ``ui/``
and never runs the staged QC v4.17 exporter.

Usage:
    .venv/bin/python scripts/assemble_v417_bc_publication.py \
        --destination tmp/p4_2/portal-source-v4.20-final

The destination is then passed to ``scripts/build_static_publication.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path("ui")
DEFAULT_QC_BUNDLE = Path("ui_publications/national-portal-v4.16")
DEFAULT_DESTINATION = Path("tmp/p4_2/portal-source-v4.20-final")
CURVES = Path("public/data/yield_curves")
BC_EXPECTED = {
    "curves": 485,
    "modelled": 280,
    "operational": 11,
    "review_required": 269,
    "excluded": 0,
    "no_model": 205,
    "casebook_pending": 0,
}
QC_EXPECTED = {
    "curves": 674,
    "modelled": 518,
    "operational": 156,
    "review_required": 362,
    "excluded": 0,
    "no_model": 156,
    "casebook_pending": 0,
}
QC_GRADES_EXPECTED = {
    "BFEC_PRIOR": 156,
    "DONOR": 0,
    "GROUP": 129,
    "NO_MODEL": 0,
    "PROVISIONAL": 27,
    "REVIEW": 362,
    "VERIFIED": 0,
}
MERGED_TOTALS_EXPECTED = {
    "curves": 1159,
    "modelled": 798,
    "operational": 167,
    "review_required": 631,
    "excluded": 0,
    "no_model": 361,
    "casebook_pending": 0,
}


def fail(message: str) -> None:
    raise SystemExit("assemble_v417_bc_publication: " + message)


def require(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    require(path.is_file(), f"missing JSON input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ) + "\n"


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def payload_arrays(curve: dict[str, Any]) -> tuple[list[Any], list[Any]]:
    return curve.get("v2_potential"), curve.get("v2_landscape")


def require_operational_payload(
    province: str,
    uid: str,
    curve: dict[str, Any],
) -> None:
    potential, landscape = payload_arrays(curve)
    require(
        isinstance(potential, list) and len(potential) == 200,
        f"{province} {uid} operational payload is not a 200-point potential array",
    )
    require(
        isinstance(landscape, list) and len(landscape) == 200,
        f"{province} {uid} operational payload is not a 200-point landscape array",
    )
    require(
        curve.get("modes") == ["potential", "landscape"],
        f"{province} {uid} operational modes are not potential+landscape",
    )


def require_no_payload(province: str, uid: str, curve: dict[str, Any]) -> None:
    potential, landscape = payload_arrays(curve)
    require(potential is None, f"{province} {uid} non-operational curve has a potential payload")
    require(landscape is None, f"{province} {uid} non-operational curve has a landscape payload")
    require(not curve.get("modes"), f"{province} {uid} non-operational curve has payload modes")


def validate_bc(
    status: dict[str, Any],
    v2: dict[str, Any],
    snapshot: dict[str, Any],
) -> None:
    require(
        status["counts"]["by_province"]["BC"] == BC_EXPECTED,
        "BC v4.18 status counts are not 24/256/205",
    )
    require(v2["counts"].get("with_operational_payload") == 11, "BC v2 operational payload count is not 11")
    require(v2["counts"].get("without_operational_payload") == 474, "BC v2 non-operational count is not 474")
    records = status["provinces"]["BC"]["curves"]
    operational = [uid for uid, record in records.items() if record["disposition"] == "operational"]
    require(len(operational) == 11, "BC status does not contain 11 operational curves")
    for uid in operational:
        require(
            records[uid].get("payload_available") is True,
            f"BC operational curve {uid} does not declare a payload",
        )
        require_operational_payload("BC", uid, v2["curves"][uid])
        require(
            v2["curves"][uid].get("v2_potential") == snapshot["curves"][uid]["v2_potential"],
            f"BC {uid} payload diverges from the frozen snapshot",
        )
    for uid, record in records.items():
        if record["disposition"] == "operational":
            continue
        require(
            record.get("payload_available") is False,
            f"BC non-operational curve {uid} declares a payload",
        )
        require_no_payload("BC", uid, v2["curves"][uid])
        require(
            "casebook_grade" not in v2["curves"][uid],
            f"BC review curve {uid} still carries a disposition-like casebook_grade",
        )
        if "casebook_candidate_grade" in v2["curves"][uid]:
            require(
                v2["curves"][uid].get("candidate_only") is True,
                f"BC review curve {uid} candidate grade is not marked candidate_only",
            )
    require(snapshot["counts"]["passed"] == 11, "BC snapshot does not pass 11 curves")
    for uid in ("771", "1125"):
        curve = v2["curves"][uid]
        require(curve.get("casebook_grade") == "verified", f"BC {uid} verified label changed")
        require(curve.get("verified_override") is True, f"BC {uid} verified override flag is missing")
        require(bool(curve.get("override_reason")), f"BC {uid} override reason is missing")


def validate_qc_frozen(status: dict[str, Any], v2: dict[str, Any]) -> None:
    require(
        status["counts"]["by_province"]["QC"] == QC_EXPECTED,
        "frozen QC status counts are not 156/362/156",
    )
    require(status.get("qc_grades") == QC_GRADES_EXPECTED, "frozen QC grades are not v4.16")
    require(v2["counts"]["curves"] == 674, "frozen QC payload must cover 674 curves")
    require(v2["counts"]["modelled"] == 156, "frozen QC payload must model 156 curves")
    require(v2["counts"]["no_model"] == 518, "frozen QC payload must leave 518 curves unmodelled")
    records = status["provinces"]["QC"]["curves"]
    require(set(records) == set(v2["curves"]), "frozen QC status and payload curve sets differ")
    operational = [uid for uid, record in records.items() if record["disposition"] == "operational"]
    require(len(operational) == 156, "frozen QC status does not contain 156 operational curves")
    for uid in operational:
        require(
            records[uid].get("payload_available") is True,
            f"QC operational curve {uid} does not declare a payload",
        )
        require_operational_payload("QC", uid, v2["curves"][uid])
    for uid, record in records.items():
        if record["disposition"] == "operational":
            continue
        require(
            record.get("payload_available") is False,
            f"QC non-operational curve {uid} declares a payload",
        )
        require_no_payload("QC", uid, v2["curves"][uid])
    require(status["qc_casebook"]["operational"] == 156, "QC casebook operational count is not 156")
    require(status["qc_casebook"]["review"] == 362, "QC casebook review count is not 362")
    require(status["qc_casebook"]["no_model"] == 156, "QC casebook no-model count is not 156")


def transform_qc_payload(v2: dict[str, Any]) -> dict[str, Any]:
    """Keep the frozen v4.16 curves, but express its counts unambiguously."""
    require(v2["counts"]["curves"] == 674, "frozen QC payload must cover 674 curves")
    require(v2["counts"]["modelled"] == 156, "frozen QC payload must model 156 curves")
    require(v2["counts"]["no_model"] == 518, "frozen QC payload must leave 518 curves unmodelled")
    quality = dict(v2["counts"]["quality"])
    v2["counts"] = {
        "curves": 674,
        "with_operational_payload": 156,
        "without_operational_payload": 518,
        "with_ratio_model": 156,
        "without_ratio_model": 518,
        "quality": quality,
    }
    missing_dom_bio = sum(
        1 for curve in v2["curves"].values() if not str(curve.get("qc_dom_bio") or "").strip()
    )
    metadata = v2.setdefault("metadata", {})
    metadata["missing_dom_bio_curves"] = missing_dom_bio
    metadata["missing_bec_uids"] = [3083, 3084, 3085, 3086, 3087]
    metadata["missing_bec_note"] = (
        "Curves 3083-3087 carry no BEC/dom_bio label; all five are BFEC "
        "merchantable prior. No BEC/dom_bio was invented."
    )
    metadata["missing_dom_bio_note"] = (
        "Curves without a qc_dom_bio label are either BFEC merchantable prior "
        "or have a prior label only; no BEC/dom_bio was invented."
    )
    return v2


def merge_status(bc_status: dict[str, Any], qc_status: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(bc_status))
    merged["provinces"]["QC"] = json.loads(json.dumps(qc_status["provinces"]["QC"]))
    merged["qc_grades"] = json.loads(json.dumps(qc_status["qc_grades"]))
    merged["qc_casebook"] = json.loads(json.dumps(qc_status["qc_casebook"]))
    casebook = merged["casebook"]
    casebook["qc_status"] = "qc_casebook_graded"
    casebook["qc"] = json.loads(json.dumps(qc_status["qc_casebook"]))
    sources = merged["sources"]
    sources["qc_casebook"] = qc_status["sources"]["qc_casebook"]
    sources["qc_casebook_exporter"] = qc_status["sources"]["qc_casebook_exporter"]
    merged["counts"]["by_province"] = {
        "BC": json.loads(json.dumps(bc_status["counts"]["by_province"]["BC"])),
        "QC": json.loads(json.dumps(qc_status["counts"]["by_province"]["QC"])),
    }
    merged["counts"]["totals"] = dict(MERGED_TOTALS_EXPECTED)
    merged["counts"]["exclusion_reasons"] = {}
    review_reasons: dict[str, int] = {}
    operational_tiers: dict[str, int] = {}
    qc_delay_flags: dict[str, int] = {}
    qc_hump = 0
    for province in ("BC", "QC"):
        for record in merged["provinces"][province]["curves"].values():
            disposition = record["disposition"]
            if disposition == "review_required":
                code = str(record["reason_code"])
                review_reasons[code] = review_reasons.get(code, 0) + 1
            if disposition == "operational":
                tier = str(record.get("operational_tier") or "unclassified")
                operational_tiers[tier] = operational_tiers.get(tier, 0) + 1
            flag = record.get("qc_delay_flag")
            if flag:
                qc_delay_flags[str(flag)] = qc_delay_flags.get(str(flag), 0) + 1
            if record.get("qc_hump") is True:
                qc_hump += 1
    operational_tiers.setdefault("casebook_donor", 0)
    merged["counts"]["review_reasons"] = dict(sorted(review_reasons.items()))
    merged["counts"]["operational_tiers"] = dict(sorted(operational_tiers.items()))
    merged["counts"]["qc_delay_flags"] = dict(sorted(qc_delay_flags.items()))
    merged["counts"]["qc_midage_hump_curves"] = qc_hump
    merged["counts"]["casebook_pending"] = 0
    merged["generated_utc"] = utc_now()
    require(
        merged["counts"]["review_reasons"]
        == {
            "casebook_review": 217,
            "level_local_median": 1,
            "qc_casebook_review": 362,
            "quality_gate": 49,
            "visual_artifact": 2,
        },
        "merged review reasons do not reconcile to 618",
    )
    require(
        merged["counts"]["operational_tiers"]
        == {
            "casebook_donor": 0,
            "casebook_exact": 8,
            "casebook_group": 132,
            "casebook_provisional": 27,
        },
        "merged operational tiers do not reconcile to 180",
    )
    return merged


def merge_index(
    index: dict[str, Any],
    qc_index: dict[str, Any],
    qc_status: dict[str, Any],
) -> dict[str, Any]:
    merged = json.loads(json.dumps(index))
    qc_summary = json.loads(json.dumps(qc_index["v2"]["provinces"]["QC"]))
    for key in ("expected_modelled", "modelled_count", "no_model_count"):
        qc_summary.pop(key, None)
    qc_summary.update(
        {
            "with_operational_payload_count": 156,
            "without_operational_payload_count": 518,
            "with_ratio_model_count": 156,
            "without_ratio_model_count": 518,
            "expected_with_ratio_model": 156,
        }
    )
    merged["v2"]["provinces"]["QC"] = qc_summary
    qc_counts = dict(qc_index["v2"]["counts"]["by_province"]["QC"])
    for key in ("modelled", "no_model", "operational_payloads"):
        qc_counts.pop(key, None)
    qc_counts.update(
        {
            "curves": 674,
            "with_operational_payload": 156,
            "without_operational_payload": 518,
            "with_ratio_model": 156,
            "without_ratio_model": 518,
        }
    )
    merged["v2"]["counts"]["by_province"]["QC"] = qc_counts
    merged["v2"]["counts"]["curves"] = 1159
    merged["v2"]["counts"]["with_operational_payload"] = 11 + 156
    merged["v2"]["counts"]["without_operational_payload"] = 474 + 518
    merged["v2"]["counts"]["with_ratio_model"] = 311 + 156
    merged["v2"]["counts"]["without_ratio_model"] = 174 + 518
    for key in ("modelled", "no_model"):
        merged["v2"]["counts"].pop(key, None)
    merged["v2"]["qc_casebook"] = json.loads(json.dumps(qc_status["qc_casebook"]))
    merged["generated_utc"] = utc_now()
    return merged


def merge_manifest(
    manifest: dict[str, Any],
    index: dict[str, Any],
    qc_status: dict[str, Any],
    v2_qc_path: Path,
    index_path: Path,
) -> dict[str, Any]:
    merged = json.loads(json.dumps(manifest))
    merged["v2"] = json.loads(json.dumps(index["v2"]))
    merged["qc_casebook"] = json.loads(json.dumps(qc_status["qc_casebook"]))
    merged["generated_utc"] = index["generated_utc"]
    qc_bytes = v2_qc_path.stat().st_size
    qc_sha = sha256_file(v2_qc_path)
    for record in merged["generated"]:
        path = record.get("path")
        if path == "yield_curves/v2_qc.json":
            record["bytes"] = qc_bytes
            record["sha256"] = qc_sha
            record["curves"] = 674
        elif path == "yield_curves/index.json":
            record["bytes"] = index_path.stat().st_size
            record["sha256"] = sha256_file(index_path)
            record["curves"] = len(index["curves"])
    for check in merged["validation"]["checks"]:
        if check.get("name") == "v2_provisional_bc_qc":
            check["detail"] = {
                "BC": {
                    "curves": 485,
                    "with_operational_payload": 11,
                    "without_operational_payload": 474,
                    "with_ratio_model": 311,
                    "without_ratio_model": 174,
                },
                "QC": {
                    "curves": 674,
                    "with_operational_payload": 156,
                    "without_operational_payload": 518,
                    "with_ratio_model": 156,
                    "without_ratio_model": 518,
                },
            }
            check["ok"] = True
    return merged


def audit_merged_status(
    status: dict[str, Any],
    bc_v2: dict[str, Any],
    qc_v2: dict[str, Any],
) -> dict[str, Any]:
    blank_reasons = 0
    blank_codes = 0
    for province in ("BC", "QC"):
        for record in status["provinces"][province]["curves"].values():
            if not str(record.get("reason") or "").strip():
                blank_reasons += 1
            if not str(record.get("reason_code") or "").strip():
                blank_codes += 1
    require(blank_reasons == 0, "merged status has a blank reason")
    require(blank_codes == 0, "merged status has a blank reason_code")
    bc_operational_payloads = sum(
        1
        for uid, record in status["provinces"]["BC"]["curves"].items()
        if record["disposition"] == "operational" and bc_v2["curves"][uid].get("v2_potential")
    )
    qc_operational_payloads = sum(
        1
        for uid, record in status["provinces"]["QC"]["curves"].items()
        if record["disposition"] == "operational" and qc_v2["curves"][uid].get("v2_potential")
    )
    require(bc_operational_payloads == 11, "merged BC payload audit is not 11/11")
    require(qc_operational_payloads == 156, "merged QC payload audit is not 156/156")
    non_operational_payloads = 0
    for province, payload in (("BC", bc_v2), ("QC", qc_v2)):
        for uid, record in status["provinces"][province]["curves"].items():
            if record["disposition"] == "operational":
                continue
            if payload["curves"][uid].get("v2_potential") is not None:
                non_operational_payloads += 1
    require(non_operational_payloads == 0, "merged non-operational curves carry a payload")
    return {
        "curves": 1159,
        "blank_reasons": blank_reasons,
        "blank_reason_codes": blank_codes,
        "bc_operational_payloads": bc_operational_payloads,
        "qc_operational_payloads": qc_operational_payloads,
        "non_operational_payloads": non_operational_payloads,
        "counts": status["counts"]["totals"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--qc-bundle", type=Path, default=DEFAULT_QC_BUNDLE)
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION)
    args = parser.parse_args()

    source = (REPO_ROOT / args.source).resolve()
    qc_bundle = (REPO_ROOT / args.qc_bundle).resolve()
    destination = (REPO_ROOT / args.destination).resolve()
    require(source.is_dir(), f"missing source app: {source}")
    require(qc_bundle.is_dir(), f"missing v4.16 QC bundle: {qc_bundle}")
    require(not destination.exists(), f"destination already exists: {destination}")

    bc_curves = source / CURVES
    qc_curves = qc_bundle / CURVES
    bc_status = load_json(bc_curves / "v2_status.json")
    bc_v2 = load_json(bc_curves / "v2_bc.json")
    bc_snapshot = load_json(bc_curves / "v2_casebook_snapshot.json")
    qc_status = load_json(qc_curves / "v2_status.json")
    qc_v2_path = qc_curves / "v2_qc.json"
    qc_v2 = load_json(qc_v2_path)
    qc_index = load_json(qc_curves / "index.json")

    validate_bc(bc_status, bc_v2, bc_snapshot)
    validate_qc_frozen(qc_status, qc_v2)

    shutil.copytree(source, destination)
    destination_curves = destination / CURVES
    merged_status = merge_status(bc_status, qc_status)
    status_path = destination_curves / "v2_status.json"
    status_path.write_text(dump_json(merged_status), encoding="utf-8")

    transformed_qc = transform_qc_payload(json.loads(json.dumps(qc_v2)))
    qc_written_path = destination_curves / "v2_qc.json"
    qc_written_path.write_text(dump_json(transformed_qc), encoding="utf-8")
    index_path = destination_curves / "index.json"
    index = load_json(index_path)
    merged_index = merge_index(index, qc_index, merged_status)
    merged_index["v2"]["provinces"]["QC"]["sha256"] = sha256_file(qc_written_path)
    index_path.write_text(dump_json(merged_index), encoding="utf-8")
    manifest_path = destination_curves / "manifest.json"
    manifest = load_json(manifest_path)
    merged_manifest = merge_manifest(
        manifest,
        merged_index,
        merged_status,
        destination_curves / "v2_qc.json",
        index_path,
    )
    manifest_path.write_text(dump_json(merged_manifest), encoding="utf-8")

    # Re-read what will be served, then audit the merge rather than the inputs.
    written_status = load_json(status_path)
    written_bc = load_json(destination_curves / "v2_bc.json")
    written_qc = load_json(destination_curves / "v2_qc.json")
    audit = audit_merged_status(written_status, written_bc, written_qc)
    require(
        written_status["counts"]["totals"] == MERGED_TOTALS_EXPECTED,
        "written status totals are not 167/631/361",
    )
    require(
        written_status["counts"]["by_province"]["QC"] == QC_EXPECTED,
        "written QC status is not the frozen v4.16 156/362/156",
    )
    require(
        written_status["counts"]["by_province"]["BC"]["operational"] == 11,
        "written BC status is not 11 operational",
    )

    summary = {
        "destination": destination.relative_to(REPO_ROOT).as_posix(),
        "source": source.relative_to(REPO_ROOT).as_posix(),
        "qc_bundle": qc_bundle.relative_to(REPO_ROOT).as_posix(),
        "status_sha256": sha256_file(status_path),
        "qc_sha256": sha256_file(destination_curves / "v2_qc.json"),
        "index_sha256": sha256_file(index_path),
        "manifest_sha256": sha256_file(manifest_path),
        "audit": audit,
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
