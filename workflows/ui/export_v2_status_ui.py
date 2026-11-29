"""Export per-curve v2 audit dispositions for the provisional portal status view.

The status payload joins the committed BC/QC v2 curve payloads to the audited
``v2_potential`` curve table (``tmp/v2_audit/v2_curve_audit.csv``).  It exposes
one status record per curve: operational, excluded, or no-model.  Excluded
curves remain selectable in the portal; the record only changes the badge and
the status note.

The WS4 119 Mm3 strip is derived from the audited and raw diagnostic summaries
in ``tmp/ws4_v2_operational``.  It is a diagnostic, not a national yield.

Usage:
    .venv/bin/python workflows/ui/export_v2_status_ui.py
    .venv/bin/python workflows/ui/export_v2_status_ui.py --check
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_FILE = Path("ui/public/data/yield_curves/v2_status.json")
AUDIT_CSV = Path("tmp/v2_audit/v2_curve_audit.csv")
AUDIT_REPORT = Path("tmp/v2_audit/REPORT.md")
WS4_AUDITED = Path("tmp/ws4_v2_operational/cases_audited/summary.json")
WS4_RAW = Path("tmp/ws4_v2_operational/cases_raw/summary.json")
WS4_REPORT = Path("docs/ws4-v2-operational-119m.md")
WS4_SOURCE_MIX = Path("tmp/ws4_v2_operational/curve_source_mix.csv")

SCHEMA_VERSION = "yield-curves/v2-status/1"
ARTIFACT = "ui_yield_curves_v2_status_bc_qc_v1"
PROVINCES = ("BC", "QC")
AUDIT_BASIS = "v2_potential"
AUDIT_COMMIT = "d564bc6"
WS4_COMMIT = "f7f27c8"
V2_CORE_COMMIT = "f7a1540"

EXCLUSION_REASON_LABELS = {
    "invalid_zero_in_fitted_range": "zero v2 volume inside the fitted age range",
    "juvenile_ratio_extreme_harmful": "harmful juvenile suppression",
    "invalid_zero_extrapolated_rounding": "zero from extrapolated rounding before the fitted range",
    "all_zero_curve": "all v2 volumes are zero",
    "hard_unusable": "hard-unusable curve",
}
OPERATIONAL_REASON_LABELS = {
    "include": "operational",
    "include_flagged": "operational with review flags",
}
QC_DELAY_LABELS = {
    "qc_young_delay_supported": "supported",
    "qc_young_delay_exaggerated": "exaggerated",
}
LABELS = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "provisional": True,
    "national_yield": False,
    "v1_baseline": False,
    "v1_experimental_no_fit": True,
    "official_osecan_changed": False,
    "chain_changed": False,
    "data_changed": False,
}


class V2StatusExportError(SystemExit):
    """Raised when the portal status contract cannot be built."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise V2StatusExportError("export_v2_status_ui: " + message)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _resolve(root: Path, candidate: Path) -> Path:
    if candidate.is_absolute():
        return candidate
    direct = root / candidate
    if direct.is_file():
        return direct
    parent = root.parent / candidate
    if parent.is_file():
        return parent
    return direct


def _load_json(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _read_audit(path: Path) -> dict[tuple[str, int], dict[str, str]]:
    _require(path.is_file(), f"missing audit table: {path}")
    rows: dict[tuple[str, int], dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("basis") != AUDIT_BASIS:
                continue
            province = str(row.get("province") or "")
            if province not in PROVINCES:
                continue
            uid = int(row["curve_uid"])
            key = (province, uid)
            _require(key not in rows, f"duplicate audit row for {province} {uid}")
            rows[key] = row
    _require(rows, f"audit table has no {AUDIT_BASIS} BC/QC rows")
    return rows


def _flag_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [part for part in str(value).split("+") if part and part != "none"]


def _curve_record(row: dict[str, str] | None, curve: dict[str, Any], province: str) -> dict[str, Any]:
    uid = int(curve["curve_uid"])
    if curve.get("quality") == "no_ratio_model":
        return {
            "curve_uid": uid,
            "province": province,
            "coverage": "no_model",
            "disposition": "no_model",
            "reason_code": "no_ratio_model",
            "reason": "no stable v2 model for this domain and group; no v2 volume is emitted",
            "model_policy": None,
            "model_flags": [],
            "qc_delay": None,
            "qc_delay_flag": None,
            "qc_hump": False,
        }

    _require(row is not None, f"modelled curve {province} {uid} has no audit row")
    eligible = str(row.get("operational_eligible") or "").strip()
    eligible_value = float(eligible) if eligible else None
    if eligible_value == 1.0:
        disposition = "operational"
    elif eligible_value == 0.0:
        disposition = "excluded"
    else:
        disposition = ""
    _require(disposition, f"curve {province} {uid} has no operational-eligible value")

    raw_reason = str(row.get("disposition_reason") or "").strip()
    if raw_reason.startswith("model_excluded:"):
        reason_code = raw_reason.split(":", 1)[1]
    elif raw_reason.startswith("hard_unusable:"):
        reason_code = "hard_unusable"
    elif raw_reason:
        reason_code = raw_reason
    else:
        reason_code = str(row.get("disposition") or "include_flagged")

    if disposition == "excluded":
        reason = EXCLUSION_REASON_LABELS.get(reason_code, reason_code.replace("_", " "))
    else:
        reason = OPERATIONAL_REASON_LABELS.get(reason_code, "operational with review flags")

    qc_delay_flag = str(row.get("qc_young_delay_class") or "")
    if qc_delay_flag not in QC_DELAY_LABELS:
        qc_delay_flag = ""
    qc_hump = str(row.get("qc_shape_class") or "") == "qc_midage_hump_flattened"

    return {
        "curve_uid": uid,
        "province": province,
        "coverage": "modelled",
        "disposition": disposition,
        "reason_code": reason_code,
        "reason": reason,
        "model_policy": str(row.get("model_operational_policy") or "") or None,
        "model_flags": _flag_list(row.get("model_flag_reasons")),
        "qc_delay": QC_DELAY_LABELS.get(qc_delay_flag),
        "qc_delay_flag": qc_delay_flag or None,
        "qc_hump": qc_hump,
    }


def _counts(records: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    totals = {"curves": 0, "modelled": 0, "operational": 0, "excluded": 0, "no_model": 0}
    by_province: dict[str, dict[str, int]] = {}
    reasons: dict[str, int] = {}
    qc_delay: dict[str, int] = {}
    qc_hump = 0
    for province in PROVINCES:
        bucket = {"curves": 0, "modelled": 0, "operational": 0, "excluded": 0, "no_model": 0}
        for record in records[province].values():
            bucket["curves"] += 1
            totals["curves"] += 1
            if record["coverage"] == "no_model":
                bucket["no_model"] += 1
                totals["no_model"] += 1
                continue
            bucket["modelled"] += 1
            totals["modelled"] += 1
            bucket[record["disposition"]] += 1
            totals[record["disposition"]] += 1
            if record["disposition"] == "excluded":
                reasons[record["reason_code"]] = reasons.get(record["reason_code"], 0) + 1
            if record["qc_delay_flag"]:
                qc_delay[record["qc_delay_flag"]] = qc_delay.get(record["qc_delay_flag"], 0) + 1
            if record["qc_hump"]:
                qc_hump += 1
        by_province[province] = bucket
    _require(
        totals["curves"] == totals["modelled"] + totals["no_model"],
        "v2 status curve counts do not conserve",
    )
    _require(
        totals["modelled"] == totals["operational"] + totals["excluded"],
        "v2 status modelled counts do not conserve",
    )
    return {
        "totals": totals,
        "by_province": by_province,
        "exclusion_reasons": dict(sorted(reasons.items())),
        "qc_delay_flags": dict(sorted(qc_delay.items())),
        "qc_midage_hump_curves": qc_hump,
    }


def _warning(message: str) -> None:
    raise V2StatusExportError("export_v2_status_ui: " + message)


def _pct_change(audited: float, raw: float) -> float:
    _require(math.isfinite(raw) and raw != 0.0, "raw WS4 baseline is zero; percent change is undefined")
    return (audited - raw) / raw * 100.0


def _operational_area_share(mix: dict[str, Any]) -> float:
    sources = mix["sources"]
    return float(sources["v2_core"]["area_share"]) + float(sources["v2_transfer"]["area_share"])


def _ws4_status(
    audited: dict[str, Any],
    raw: dict[str, Any],
    report_text: str,
    counts: dict[str, Any],
) -> dict[str, Any]:
    _require("National holdout failed" in report_text, "WS4 report no longer records a failed national holdout")
    mix = audited["dataset"]["mix"]
    sustainable = audited["sustainable"]["schedule"]
    raw_sustainable = raw["sustainable"]["schedule"]
    operable = audited["operable"]["schedule"]
    raw_operable = raw["operable"]["schedule"]
    max_operable = audited["operable"]["max_sustainable"]["max_operable_harvest_m3"]
    raw_max_operable = raw["operable"]["max_sustainable"]["max_operable_harvest_m3"]
    osecan = audited["osecan"]

    osecan_sustainable = osecan["sustainable"]["cases"]["119m"]
    osecan_operable = osecan["operable"]["cases"]["119m"]
    _require(osecan_sustainable["positions"] == 7, "sustainable OSeCAN case must carry seven positions")
    _require(osecan_operable["positions"] == 7, "operable OSeCAN case must carry seven positions")

    totals = counts["totals"]
    return {
        "status": "diagnostic",
        "not_national_yield": True,
        "national_holdout": "failed",
        "global_area_share_v2": _operational_area_share(mix["global"]),
        "ws4_mapped_area_share_v2": _operational_area_share(mix["ws4_mapped"]),
        "sustainable_delta_pct": _pct_change(
            float(sustainable["annual_mean_m3"]), float(raw_sustainable["annual_mean_m3"])
        ),
        "operable_delta_pct": _pct_change(
            float(operable["annual_mean_m3"]), float(raw_operable["annual_mean_m3"])
        ),
        "shortfall_delta_pct": _pct_change(
            float(operable["period_shortfall_m3"]), float(raw_operable["period_shortfall_m3"])
        ),
        "max_operable_delta_pct": _pct_change(float(max_operable), float(raw_max_operable)),
        "osecan": {
            "sustainable_primary_matches": int(osecan_sustainable["primary_matches"]),
            "sustainable_positions": int(osecan_sustainable["positions"]),
            "operable_primary_matches": int(osecan_operable["primary_matches"]),
            "operable_positions": int(osecan_operable["positions"]),
            "operable_secondary_matches": int(osecan_operable["secondary_matches"]),
            "official_unchanged": bool(osecan["sustainable"]["official_unchanged"]),
        },
        "operational_curves": totals["operational"],
        "excluded_curves": totals["excluded"],
        "no_model_curves": totals["no_model"],
        "v1_status": "experimental_no_fit_not_baseline",
        "references": {
            "report": WS4_REPORT.as_posix(),
            "audit_report": AUDIT_REPORT.as_posix(),
            "audit_table": AUDIT_CSV.as_posix(),
            "source_mix": WS4_SOURCE_MIX.as_posix(),
            "model_flags": "workflows/national/transform/config/v2_model_flags.json",
        },
        "commits": {
            "audit": AUDIT_COMMIT,
            "ws4": WS4_COMMIT,
            "v2_core": V2_CORE_COMMIT,
        },
    }


def build_status(
    root: Path,
    audit_csv: Path | None = None,
    ws4_audited: Path | None = None,
    ws4_raw: Path | None = None,
    ws4_report: Path | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    audit_path = _resolve(root, audit_csv or AUDIT_CSV)
    audited_path = _resolve(root, ws4_audited or WS4_AUDITED)
    raw_path = _resolve(root, ws4_raw or WS4_RAW)
    report_path = _resolve(root, ws4_report or WS4_REPORT)
    _require(report_path.is_file(), f"missing WS4 report: {report_path}")

    audit = _read_audit(audit_path)
    records: dict[str, dict[str, dict[str, Any]]] = {}
    provinces: dict[str, Any] = {}
    expected_curves: dict[str, int] = {}

    for province in PROVINCES:
        payload_path = root / "ui/public/data/yield_curves" / f"v2_{province.lower()}.json"
        payload = _load_json(payload_path)
        _require(payload.get("schema_version") == "yield-curves/v2/1", f"{province} v2 schema mismatch")
        _require(payload.get("province") == province, f"{province} v2 payload identity mismatch")
        curves = payload.get("curves") or {}
        _require(curves, f"{province} v2 payload has no curves")
        expected_curves[province] = len(curves)
        records[province] = {}
        for uid_text, curve in curves.items():
            uid = int(curve["curve_uid"])
            _require(uid == int(uid_text), f"{province} curve uid mismatch: {uid_text}")
            row = audit.get((province, uid))
            records[province][str(uid)] = _curve_record(row, curve, province)
        provinces[province] = {
            "label": payload.get("province_label") or province,
            "curves": len(curves),
            "modelled": int(payload["counts"]["modelled"]),
            "no_model": int(payload["counts"]["no_model"]),
        }

    counts = _counts(records)
    for province in PROVINCES:
        expected = provinces[province]
        observed = counts["by_province"][province]
        _require(observed["curves"] == expected["curves"], f"{province} curve count changed")
        _require(observed["modelled"] == expected["modelled"], f"{province} modelled count changed")
        _require(observed["no_model"] == expected["no_model"], f"{province} no-model count changed")
        _require(observed["operational"] + observed["excluded"] == observed["modelled"],
                 f"{province} operational/excluded counts do not sum to modelled")
    _require(counts["totals"]["operational"] > 0, "no operational v2 curves")
    _require(counts["totals"]["excluded"] > 0, "no excluded v2 curves")

    audited = _load_json(audited_path)
    raw = _load_json(raw_path)
    report_text = report_path.read_text(encoding="utf-8")
    ws4 = _ws4_status(audited, raw, report_text, counts)
    _require(ws4["operational_curves"] == counts["totals"]["operational"], "WS4 operational count mismatch")
    _require(ws4["excluded_curves"] == counts["totals"]["excluded"], "WS4 excluded count mismatch")

    return {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "provisional": True,
        "province_order": list(PROVINCES),
        "counts": counts,
        "ws4_119m": ws4,
        "labels": LABELS,
        "sources": {
            "v2_payloads": {
                province: f"yield_curves/v2_{province.lower()}.json" for province in PROVINCES
            },
            "audit_table": AUDIT_CSV.as_posix(),
            "ws4_audited": WS4_AUDITED.as_posix(),
            "ws4_raw": WS4_RAW.as_posix(),
        },
        "provinces": {
            province: {
                "label": provinces[province]["label"],
                "curves": records[province],
            }
            for province in PROVINCES
        },
    }


def write_status(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_dump_json(payload), encoding="utf-8")


def check_status(path: Path, fresh: dict[str, Any]) -> dict[str, Any]:
    _require(path.is_file(), f"missing exported status payload: {path}")
    committed = json.loads(path.read_text(encoding="utf-8"))
    fresh_core = {key: value for key, value in fresh.items() if key != "generated_utc"}
    committed_core = {key: value for key, value in committed.items() if key != "generated_utc"}
    _require(committed_core == fresh_core, "exported v2 status payload is stale")
    _require(
        _sha256_bytes(path.read_bytes()) == _sha256_bytes(_dump_json(committed).encode("utf-8")),
        "exported v2 status payload is not in canonical form",
    )
    return {
        "ok": True,
        "path": str(path),
        "counts": committed["counts"]["totals"],
        "sha256": _sha256_bytes(path.read_bytes()),
    }


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Repository root")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / OUTPUT_FILE, help="Status output path")
    parser.add_argument("--audit-csv", type=Path, default=None, help="Audit table override")
    parser.add_argument("--ws4-audited", type=Path, default=None, help="Audited WS4 summary override")
    parser.add_argument("--ws4-raw", type=Path, default=None, help="Raw WS4 summary override")
    parser.add_argument("--check", action="store_true", help="Verify the committed payload is current")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.root.resolve()
    payload = build_status(
        root,
        audit_csv=args.audit_csv,
        ws4_audited=args.ws4_audited,
        ws4_raw=args.ws4_raw,
    )
    out = args.out if args.out.is_absolute() else root / args.out
    if args.check:
        result = check_status(out, payload)
    else:
        write_status(out, payload)
        result = {
            "ok": True,
            "path": str(out),
            "counts": payload["counts"]["totals"],
            "sha256": _sha256_bytes(out.read_bytes()),
        }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
