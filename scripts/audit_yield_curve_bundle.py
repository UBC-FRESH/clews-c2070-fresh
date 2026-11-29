#!/usr/bin/env python3
"""Audit a published BC/QC v2 yield-curve bundle.

The audit is read-only.  It writes one row per curve (1,159 for the BC/QC
core) and fails closed when the status, grades, reasons, or payload contract
do not reconcile.

Usage:
    .venv/bin/python scripts/audit_yield_curve_bundle.py \
        --bundle ui_publications/national-portal-v4.17 \
        --out tmp/p4_1/p4_1_reason_audit.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = Path("ui_publications/national-portal-v4.17")
DEFAULT_OUT = Path("tmp/p4_1/p4_1_reason_audit.csv")
PROVINCES = ("BC", "QC")
BC_CASEBOOK_EXPECTED = {
    "operational": 55,
    "operational_local_median": 53,
    "operational_local_median_exact": 31,
    "operational_local_median_group": 22,
    "operational_donor": 2,
    "review": 225,
    "broken_no_model": 205,
}
QC_EXPECTED = {
    "operational": 156,
    "review_required": 362,
    "no_model": 156,
}
BC_EXPECTED = {
    "operational": 26,
    "review_required": 254,
    "no_model": 205,
}
TOTALS_EXPECTED = {
    "operational": 182,
    "review_required": 616,
    "no_model": 361,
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
        if record.get("grade") == "verified":
            counts["verified"] += 1
        elif record.get("unimodal"):
            counts["unimodal"] += 1
        elif record.get("anchor_diagnostic_only"):
            counts["anchor"] += 1
        elif record.get("operational_tier") == "casebook_group":
            counts["group"] += 1
        elif record.get("operational_tier") == "casebook_donor":
            counts["donor"] += 1
        elif record.get("grade") == "provisional":
            counts["provisional"] += 1
    expected = {
        "verified": 4,
        "provisional": 8,
        "group": 7,
        "unimodal": 2,
        "anchor": 5,
        "donor": 0,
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

    _require(status["counts"]["totals"] == {**TOTALS_EXPECTED, "curves": 1159, "modelled": 798, "excluded": 0, "casebook_pending": 0}, "status totals do not match 182/616/361")
    _require(status["counts"]["by_province"]["BC"] == {**BC_EXPECTED, "curves": 485, "modelled": 280, "excluded": 0, "casebook_pending": 0}, "BC status is not 26/254/205")
    _require(status["counts"]["by_province"]["QC"] == {**QC_EXPECTED, "curves": 674, "modelled": 518, "excluded": 0, "casebook_pending": 0}, "QC status is not 156/362/156")
    _require(status["qc_grades"] == {"BFEC_PRIOR": 156, "DONOR": 0, "GROUP": 129, "NO_MODEL": 0, "PROVISIONAL": 27, "REVIEW": 362, "VERIFIED": 0}, "QC grades are not v4.16")
    _require(status["casebook"]["after_tiers"] == BC_CASEBOOK_EXPECTED, "BC casebook panel counts do not match")
    _require(status["casebook"]["gate"]["passed"] == 26, "BC casebook gate pass is not 26")
    _require(status["casebook"]["gate"]["demoted"] == 37, "BC casebook gate demotions are not 37")
    _require(status["casebook"]["live_operational"] == 26, "BC live operational is not 26")
    _require(status["qc_casebook"]["operational"] == 156, "QC casebook operational is not 156")
    _require(status["qc_casebook"]["review"] == 362, "QC casebook review is not 362")
    _require(status["qc_casebook"]["no_model"] == 156, "QC casebook no-model is not 156")

    header_breakdown = _bc_header_breakdown(status["provinces"]["BC"]["curves"])
    rows: list[dict[str, Any]] = []
    blank_reasons = 0
    blank_codes = 0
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
    _require(operational_payloads == {"BC": 26, "QC": 156}, f"operational payload counts are {operational_payloads}")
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
        "qc_grades": status["qc_grades"],
        "raw_array_lengths": dict(raw_lengths),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
