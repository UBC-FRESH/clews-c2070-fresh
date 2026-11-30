#!/usr/bin/env python3
"""Audit a published BC/QC v2 yield-curve bundle.

The audit is read-only.  It writes one row per curve (1,159 for the BC/QC
core) and fails closed when the status, grades, reasons, or payload contract
do not reconcile.

Usage:
    .venv/bin/python scripts/audit_yield_curve_bundle.py \
        --bundle ui_publications/national-portal-v4.20 \
        --out tmp/opencode/p4_bc485_tsa37_reason_audit.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = Path("ui_publications/national-portal-v4.20")
DEFAULT_OUT = Path("tmp/opencode/p4_bc485_tsa37_reason_audit.csv")
PROVINCES = ("BC", "QC")
BC_CASEBOOK_EXPECTED = {
    "operational": 485,
    "verified": 4,
    "local_exact": 42,
    "local_group": 113,
    "donor": 70,
    "vdyp_tsa": 227,
    "vdyp_tsa_au": 24,
    "tail": 5,
    "review": 0,
    "broken_no_model": 0,
}
BC_EVIDENCE_EXPECTED = {
    "curves": 485,
    "verified": 4,
    "local_donor": 225,
    "local_exact": 42,
    "local_group": 113,
    "donor": 70,
    "prior_tsa": 251,
    "vdyp_tsa": 227,
    "vdyp_tsa_au": 24,
    "tail": 5,
}
QC_EXPECTED = {
    "operational": 156,
    "review_required": 362,
    "no_model": 156,
}
BC_EXPECTED = {
    "operational": 485,
    "review_required": 0,
    "no_model": 0,
}
TOTALS_EXPECTED = {
    "operational": 641,
    "review_required": 362,
    "no_model": 156,
}


class AuditError(SystemExit):
    """Raised when the bundle violates the published yield-curve contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError("audit_yield_curve_bundle: " + message)


def _load(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing bundle payload: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _array_length(curve: dict[str, Any], field: str) -> int:
    values = curve.get(field)
    return len(values) if isinstance(values, list) else 0


def _payload_check(record: dict[str, Any], curve: dict[str, Any]) -> str:
    potential = _array_length(curve, "v2_potential")
    landscape = _array_length(curve, "v2_landscape")
    operational = record["disposition"] == "operational"
    if operational:
        _require(
            potential == 200 and landscape == 200,
            f"{record['province']} {record['curve_uid']} operational payload is not 200x2",
        )
        _require(
            curve.get("modes") == ["potential", "landscape"],
            f"{record['province']} {record['curve_uid']} operational modes are incomplete",
        )
        return "operational_200x2"
    _require(potential == 0 and landscape == 0, f"{record['province']} {record['curve_uid']} non-operational payload")
    _require(not curve.get("modes"), f"{record['province']} {record['curve_uid']} non-operational modes")
    return "none"


def _bc_header_breakdown(records: dict[str, dict[str, Any]]) -> dict[str, int]:
    counts = Counter()
    for record in records.values():
        if record.get("disposition") != "operational":
            continue
        grade = str(record.get("evidence_grade") or record.get("grade") or "OPERATIONAL").upper()
        counts[grade] += 1
    expected = {
        "VERIFIED": 4,
        "LOCAL_EXACT": 42,
        "LOCAL_GROUP": 113,
        "DONOR": 70,
        "VDYP_TSA": 227,
        "VDYP_TSA_AU": 24,
        "TAIL_LIMIT": 5,
    }
    observed = {name: int(counts.get(name, 0)) for name in expected}
    _require(observed == expected, f"BC header breakdown is {observed}, expected {expected}")
    return expected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    bundle = (REPO_ROOT / args.bundle).resolve()
    out = args.out if args.out.is_absolute() else REPO_ROOT / args.out
    curves_dir = bundle / "public/data/yield_curves"
    status = _load(curves_dir / "v2_status.json")
    payloads = {province: _load(curves_dir / f"v2_{province.lower()}.json") for province in PROVINCES}

    _require(status["counts"]["totals"] == {**TOTALS_EXPECTED, "curves": 1159, "modelled": 1003, "excluded": 0, "casebook_pending": 0}, "status totals do not match 641/362/156")
    _require(status["counts"]["by_province"]["BC"] == {**BC_EXPECTED, "curves": 485, "modelled": 485, "excluded": 0, "casebook_pending": 0}, "BC status is not 485/0/0")
    _require(status["counts"]["by_province"]["QC"] == {**QC_EXPECTED, "curves": 674, "modelled": 518, "excluded": 0, "casebook_pending": 0}, "QC status is not 156/362/156")
    _require(status["qc_grades"] == {"BFEC_PRIOR": 156, "DONOR": 0, "GROUP": 129, "NO_MODEL": 0, "PROVISIONAL": 27, "REVIEW": 362, "VERIFIED": 0}, "QC grades are not v4.16")
    _require(status["casebook"]["after_tiers"] == BC_CASEBOOK_EXPECTED, "BC casebook panel counts do not match")
    _require(status["casebook"]["evidence_breakdown"] == BC_EVIDENCE_EXPECTED, "BC evidence breakdown is not the 37-TSA contract")
    _require(status["casebook"]["source"] == "tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.json", "BC casebook source is not the 37-TSA rematch")
    _require(status["casebook"]["source_sheets"] == 25, "BC casebook source sheet count is not 25")
    _require(status["casebook"]["tiers"] == {"VERIFIED": 4, "LOCAL_EXACT": 42, "LOCAL_GROUP": 113,
                                               "DONOR": 70, "VDYP_TSA": 227, "VDYP_TSA_AU": 24,
                                               "TAIL_LIMIT": 5}, "BC casebook grade counts are not the 37-TSA contract")
    _require(status["casebook"]["gate"]["passed"] == 485, "BC casebook gate pass is not 485")
    _require(status["casebook"]["gate"]["demoted"] == 0, "BC casebook gate demotions are not 0")
    _require(status["casebook"]["live_operational"] == 485, "BC live operational is not 485")
    _require(status["qc_casebook"]["operational"] == 156, "QC casebook operational is not 156")
    _require(status["qc_casebook"]["review"] == 362, "QC casebook review is not 362")
    _require(status["qc_casebook"]["no_model"] == 156, "QC casebook no-model is not 156")

    source = _load(curves_dir / "v2_bc_485.json")
    _require(source["summary"]["curves"] == 485, "BC 485 source snapshot curve count is not 485")
    _require(source["summary"].get("missing") == 0, "BC 485 source snapshot reports missing curves")
    _require(len(source["summary"].get("sheet_paths") or []) == 25, "BC 485 source snapshot does not reference 25 sheets")

    header_breakdown = _bc_header_breakdown(status["provinces"]["BC"]["curves"])
    rows: list[dict[str, Any]] = []
    blank_reasons = 0
    blank_codes = 0
    blank_evidence = 0
    blank_limits = 0
    operational_payloads = Counter()
    non_operational_payloads = 0
    raw_lengths: Counter[int] = Counter()
    for province in PROVINCES:
        records = status["provinces"][province]["curves"]
        payload = payloads[province]["curves"]
        _require(set(records) == set(payload), f"{province} status and payload curve sets differ")
        for uid, record in records.items():
            curve = payload[uid]
            reason = str(record.get("reason") or "")
            reason_code = str(record.get("reason_code") or "")
            if not reason.strip():
                blank_reasons += 1
            if not reason_code.strip():
                blank_codes += 1
            if province == "BC" and not str(record.get("evidence") or "").strip():
                blank_evidence += 1
            if province == "BC" and not str(record.get("limit_reason") or "").strip():
                blank_limits += 1
            check = _payload_check(record, curve)
            if check == "operational_200x2":
                operational_payloads[province] += 1
            if record["disposition"] != "operational" and check != "none":
                non_operational_payloads += 1
            raw_lengths[_array_length(curve, "raw")] += 1
            rows.append(
                {
                    "province": province,
                    "curve_uid": int(uid),
                    "species": curve.get("species") or "",
                    "bec": curve.get("bec_zone") or curve.get("bec") or "",
                    "tile": curve.get("tile_id") or curve.get("tile") or "",
                    "disposition": record["disposition"],
                    "grade": record.get("grade") or "",
                    "operational_tier": record.get("operational_tier") or "",
                    "reason_code": reason_code,
                    "reason": reason,
                    "coverage": record.get("coverage") or "",
                    "payload_available": bool(record.get("payload_available")),
                    "unimodal": bool(record.get("unimodal")),
                    "anchor_diagnostic_only": bool(record.get("anchor_diagnostic_only")),
                    "vdyp_prior": bool(record.get("vdyp_prior")),
                    "casebook_tier": record.get("casebook_tier") or "",
                    "casebook_cause": record.get("casebook_cause") or "",
                    "payload_check": check,
                    "v2_modes": "+".join(curve.get("modes") or []),
                    "v2_raw_n": _array_length(curve, "raw"),
                    "v2_potential_n": _array_length(curve, "v2_potential"),
                    "v2_landscape_n": _array_length(curve, "v2_landscape"),
                }
            )
    _require(len(rows) == 1159, f"audit has {len(rows)} rows, expected 1159")
    _require(blank_reasons == 0, f"audit found {blank_reasons} blank reasons")
    _require(blank_codes == 0, f"audit found {blank_codes} blank reason codes")
    _require(blank_evidence == 0, f"audit found {blank_evidence} blank BC evidence fields")
    _require(blank_limits == 0, f"audit found {blank_limits} blank BC limit fields")
    _require(operational_payloads == {"BC": 485, "QC": 156}, f"operational payload counts are {operational_payloads}")
    _require(non_operational_payloads == 0, "non-operational records carry payloads")
    _require(raw_lengths == {200: 1159}, f"raw reference arrays are not all 200 points: {raw_lengths}")

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "bundle": bundle.relative_to(REPO_ROOT).as_posix(),
        "out": out.relative_to(REPO_ROOT).as_posix() if out.is_relative_to(REPO_ROOT) else str(out),
        "rows": len(rows),
        "blank_reasons": blank_reasons,
        "blank_reason_codes": blank_codes,
        "blank_bc_evidence": blank_evidence,
        "blank_bc_limits": blank_limits,
        "counts": {
            "totals": status["counts"]["totals"],
            "BC": status["counts"]["by_province"]["BC"],
            "QC": status["counts"]["by_province"]["QC"],
        },
        "operational_payloads": dict(operational_payloads),
        "non_operational_payloads": non_operational_payloads,
        "bc_header_breakdown": header_breakdown,
        "bc_casebook_panel": {
            **status["casebook"]["after_tiers"],
            "gate_passed": status["casebook"]["gate"]["passed"],
            "gate_demoted": status["casebook"]["gate"]["demoted"],
        },
        "bc_source": status["casebook"]["source"],
        "bc_source_sheets": status["casebook"]["source_sheets"],
        "qc_grades": status["qc_grades"],
        "raw_array_lengths": dict(raw_lengths),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
