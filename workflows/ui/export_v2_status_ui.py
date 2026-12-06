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
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.ui import curve_quality_gate
from workflows.ui import export_qc_casebook_ui as qc_exporter
from workflows.ui import export_v2_casebook_snapshot as snapshot_exporter

OUTPUT_FILE = Path("ui/public/data/yield_curves/v2_status.json")
AUDIT_CSV = Path("tmp/v2_audit/v2_curve_audit.csv")
AUDIT_REPORT = Path("tmp/v2_audit/REPORT.md")
WS4_AUDITED = Path("tmp/ws4_v2_operational/cases_audited/summary.json")
WS4_RAW = Path("tmp/ws4_v2_operational/cases_raw/summary.json")
WS4_STATUS = Path("tmp/ws4_v2_operational/ws4_119m_status.json")
LOCAL_STATUS = Path("tmp/v2_missing_data/local_calibration_qc_pep_full/v2_status_local.json")
CASEBOOK_CSV = Path("tmp/bc_casebook/rotation_weighted_casebook.csv")
CASEBOOK_SUMMARY = Path("tmp/bc_casebook/rotation_weighted_summary.json")
CASEBOOK_FAMILIES = Path("tmp/bc_casebook/rotation_weighted_families.csv")
SNAPSHOT_FILE = Path("ui/public/data/yield_curves/v2_casebook_snapshot.json")
WS4_REPORT = Path("docs/ws4-v2-operational-119m.md")
WS4_SOURCE_MIX = Path("tmp/ws4_v2_operational/curve_source_mix.csv")

SCHEMA_VERSION = "yield-curves/v2-status/1"
ARTIFACT = "ui_yield_curves_v2_status_bc_qc_v1"
PROVINCES = ("BC", "QC")
AUDIT_BASIS = "v2_potential"
AUDIT_COMMIT = "d564bc6"
WS4_COMMIT = "f7f27c8"
V2_CORE_COMMIT = "f7a1540"

REVIEW_MAX_V2_TO_RAW = 2.0
REVIEW_MAX_V2_TO_OBSERVED = 1.5
MODEL_MISFIT_CURVES = {
    ("BC", 1023): (
        "model_misfit: F3 PSP cloud has 0 PICE.MAR points; displayed points are "
        "82% FD and the V_sane/v2 overlay uses the CWH spruce group"
    ),
}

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


def _read_casebook(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing BC casebook: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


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


def _curve_record(
    row: dict[str, str] | None,
    curve: dict[str, Any],
    province: str,
    observed_envelope: float | None,
) -> dict[str, Any]:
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
    if not disposition:
        return {
            "curve_uid": uid,
            "province": province,
            "coverage": "modelled",
            "disposition": "review_required",
            "reason_code": "audit_unavailable",
            "reason": "payload exists but no audit disposition; casebook or review required",
            "model_policy": str(row.get("model_operational_policy") or "") or None,
            "model_flags": _flag_list(row.get("model_flag_reasons")),
            "raw_v100": float((curve.get("raw") or [0.0] * 100)[99]),
            "v2_v100": float((curve.get("v2_potential") or [0.0] * 100)[99]),
            "qc_delay": None,
            "qc_delay_flag": None,
            "qc_hump": False,
        }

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

    model_flags = _flag_list(row.get("model_flag_reasons"))
    if disposition == "operational":
        v2_values = curve.get("v2_potential") or []
        raw_values = curve.get("raw") or []
        v2_max = max((float(value) for value in v2_values), default=0.0)
        raw_max = max((float(value) for value in raw_values), default=0.0)
        review_flag = any(
            flag in model_flags
            for flag in ("mature_ratio_extreme_data_supported", "cmai_value_high_review")
        )
        over_raw = raw_max <= 0.0 or v2_max > REVIEW_MAX_V2_TO_RAW * raw_max
        over_observed = (
            observed_envelope is not None
            and observed_envelope > 0.0
            and v2_max > REVIEW_MAX_V2_TO_OBSERVED * observed_envelope
        )
        if review_flag and (over_raw or over_observed):
            disposition = "review_required"
            if (province, uid) in MODEL_MISFIT_CURVES:
                reason_code = "model_misfit"
                reason = MODEL_MISFIT_CURVES[(province, uid)]
            else:
                reason_code = "review_scale_gate"
                reason = (
                    f"v2 maximum {v2_max:.1f} m3/ha exceeds the review gate "
                    f"({REVIEW_MAX_V2_TO_RAW:.1f}x raw maximum; "
                    f"observed envelope {observed_envelope if observed_envelope is not None else 'n/a'})"
                )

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
        "model_flags": model_flags,
        "raw_v100": float((curve.get("raw") or [0.0] * 100)[99]),
        "v2_v100": float((curve.get("v2_potential") or [0.0] * 100)[99]),
        "qc_delay": QC_DELAY_LABELS.get(qc_delay_flag),
        "qc_delay_flag": qc_delay_flag or None,
        "qc_hump": qc_hump,
    }


BC_SPECIES_TO_PSP = {
    "PSEU.MEN": "FD",
    "PINU.CON": "PL",
    "PINU.PON": "PY",
    "PINU.BAN": "PJ",
    "PICE.GLA": "SW",
    "PICE.MAR": "SB",
    "ABIE.BAL": "BA",
    "LARI.LAR": "LW",
}
PSP_GROUPS = {
    "BC": {
        "spruce_fir": ["spruce", "fir"],
        "deciduous": ["deciduous"],
        "conifer_mixed": ["conifer_mixed"],
        "pine": ["pine"],
        "larch": ["larch"],
    },
    "QC": {
        "spruce_fir": ["spruce_fir"],
        "deciduous": ["intolerant_hardwood", "tolerant_hardwood"],
        "larch": ["other_conifer"],
        "pine": ["pine"],
        "conifer_mixed": ["other_conifer"],
    },
}


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _mature_median(points: list[dict[str, Any]]) -> float | None:
    values = [
        float(point.get("volume_wsV", point.get("volume_total", 0.0)))
        for point in points
        if float(point.get("age", 0.0)) >= 100.0
    ]
    return _median(values) if len(values) >= 10 else None


def _applicability_context(root: Path) -> dict[str, Any]:
    bundle = root / "ui/public/data/yield_curves"
    index = _load_json(bundle / "index.json")
    psp = {
        code: _load_json(bundle / f"psp_{code.lower()}.json") for code in PROVINCES
    }
    sane = {
        code: _load_json(bundle / f"sane_{code.lower()}.json") for code in PROVINCES
    }
    cloud_fit = _load_json(bundle / "cloud_fit_bc.json")
    points: dict[tuple[str, str], list[dict[str, Any]]] = {}
    tiles: dict[tuple[str, str], dict[str, Any]] = {}
    for code, payload in psp.items():
        for point in payload.get("points", []):
            points.setdefault((code, point["tile_id"]), []).append(point)
        for tile in payload.get("tiles", []):
            tiles[(code, tile["tile_id"])] = tile
    anchors: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for code, payload in sane.items():
        for anchor in payload.get("anchors", []):
            for uid in (anchor.get("portal") or {}).get("matched_curve_uids") or []:
                anchors.setdefault((code, int(uid)), []).append(anchor)
    return {
        "index": {int(curve["curve_uid"]): curve for curve in index["curves"]},
        "points": points,
        "tiles": tiles,
        "anchors": anchors,
        "cloud_fit": cloud_fit.get("curves", {}),
    }


def _apply_applicability(
    records: dict[str, dict[str, dict[str, Any]]],
    context: dict[str, Any],
) -> None:
    for province, curves in records.items():
        for uid_text, record in curves.items():
            if record["disposition"] not in {"operational", "review_required"}:
                continue
            uid = int(uid_text)
            meta = context["index"].get(uid)
            _require(meta is not None, f"missing index metadata for {province} {uid}")
            candidates = context["anchors"].get((province, uid)) or []
            if not candidates:
                record.update({
                    "coverage": "no_model",
                    "disposition": "no_model",
                    "reason_code": "no_applicability_anchor",
                    "reason": "no V_sane applicability anchor matches this curve's stratum",
                })
                continue
            anchor = min(candidates, key=lambda item: int(item["portal"]["priority"]))
            tile_id = str(meta["tile_id"])
            tile_points = context["points"].get((province, tile_id), [])
            species_code = BC_SPECIES_TO_PSP.get(str(meta["species"])) if province == "BC" else None
            exact_points = [
                point for point in tile_points
                if species_code and point.get("species") == species_code
            ]
            group_names = PSP_GROUPS[province].get(str(meta.get("v2_group")), [])
            group_points = [
                point for point in tile_points
                if point.get("group") in group_names
            ]
            domain = str(anchor.get("domain") or "")
            bec_share = (
                sum(1 for point in tile_points if str(point.get("bec", "")).startswith(domain))
                / len(tile_points)
                if tile_points and domain
                else 0.0
            )
            cloud = context["cloud_fit"].get(str(uid)) or {}
            bec_match = cloud.get("bec_match")
            raw_v100 = float(record.get("raw_v100", 0.0))
            v2_v100 = float(record.get("v2_v100", 0.0))
            ratio = v2_v100 / raw_v100 if raw_v100 > 0 else 0.0
            psp_median = (
                _mature_median(exact_points)
                or _mature_median(group_points)
                or context["tiles"].get((province, tile_id), {}).get("mature_median_m3ha")
            )
            psp_pass = bool(
                psp_median
                and psp_median > 0
                and v2_v100 <= 2.0 * float(psp_median)
            )
            species_ok = len(exact_points) >= 5
            group_ok = len(group_points) >= 5
            bec_ok = (bec_match in {"high", "mixed"}) or (
                bec_match not in {"low"} and bec_share >= 0.5
            )
            has_review_flags = any(
                flag in record.get("model_flags", [])
                for flag in ("mature_ratio_extreme_data_supported", "cmai_value_high_review")
            )
            status = "operational"
            reason_code = "include_flagged"
            reason = "operational with review flags"
            if not species_ok and not group_ok:
                status = "review_required"
                reason_code = "model_misfit" if uid == 1023 else "no_matching_psp"
                reason = MODEL_MISFIT_CURVES.get(
                    (province, uid), "no PSP species or group match in the tile"
                )
            elif not species_ok:
                if not (0.8 <= ratio <= 1.25 and psp_pass):
                    status = "review_required"
                    reason_code = "group_fallback_gate"
                    reason = "species group fallback is outside the level or PSP gate"
            elif not bec_ok:
                status = "review_required"
                reason_code = "bec_mismatch"
                reason = "BEC match is low or unsupported for this curve"
            elif not (0.5 <= ratio <= 2.0) and not psp_pass:
                status = "review_required"
                reason_code = "level_gate"
                reason = "v2 V100 is outside the 0.5-2.0 raw-level plausibility gate"
            elif not psp_pass:
                status = "review_required"
                reason_code = "psp_tile_gate"
                reason = "PSP tile check does not support the v2 V100 level"
            elif has_review_flags:
                status = "review_required"
                reason_code = "review_flag"
                reason = "review flag remains unresolved by the PSP tile check"
            record.update({
                "coverage": "modelled",
                "disposition": status,
                "reason_code": reason_code,
                "reason": reason,
                "applicability": {
                    "anchor_id": anchor.get("anchor_id"),
                    "anchor_domain": anchor.get("domain"),
                    "anchor_group": anchor.get("group"),
                    "species_match": "exact" if species_ok else "group" if group_ok else "none",
                    "bec_match": bec_match or ("share:" + f"{bec_share:.2f}"),
                    "psp_points": len(tile_points),
                    "exact_species_points": len(exact_points),
                    "group_points": len(group_points),
                    "psp_median_m3ha": psp_median,
                    "v2_v100": v2_v100,
                    "raw_v100": raw_v100,
                    "v2_to_raw": ratio,
                    "psp_pass": psp_pass,
                },
            })


def _apply_local_status(
    records: dict[str, dict[str, dict[str, Any]]],
    local: dict[str, Any],
) -> None:
    for province in PROVINCES:
        source = (local.get("curves") or {}).get(province) or {}
        _require(source, f"local status is missing {province} curves")
        for uid_text, local_record in source.items():
            record = records[province].get(str(uid_text))
            _require(record is not None, f"local status curve {province} {uid_text} is not in the v2 payload")
            local_disposition = local_record["disposition"]
            operational_tier = (
                "donor" if local_disposition == "operational_donor"
                else "local" if local_disposition == "operational"
                else None
            )
            record.update({
                "coverage": local_record["coverage"],
                "disposition": "operational" if local_disposition in {"operational", "operational_donor"} else local_disposition,
                "operational_tier": operational_tier,
                "reason_code": local_record["reason_code"],
                "reason": local_record["reason"],
                "calibration": local_record.get("calibration"),
                "anchor_id": local_record.get("anchor_id"),
                "local_bins": local_record.get("local_bins"),
                "local_n": local_record.get("local_n"),
                "donor_bins": local_record.get("donor_bins"),
                "donor_n": local_record.get("donor_n"),
                "v100_ratio": local_record.get("v100_ratio"),
                "bias_median_abs_log": local_record.get("bias_median_abs_log"),
                "fit_quality": local_record.get("fit_quality"),
                "level_plausible": local_record.get("level_plausible"),
                "within_20_share": local_record.get("within_20_share"),
                "within_iqr_share": local_record.get("within_iqr_share"),
            })


def _apply_snapshot_fields(record: dict[str, Any], snapshot_curve: dict[str, Any]) -> None:
    level = snapshot_curve.get("level") or {}
    record.update({
        "snapshot_method": snapshot_curve.get("method"),
        "snapshot_verified": bool(snapshot_curve.get("verified")),
        "snapshot_gate_pass": bool(snapshot_curve.get("gate_pass")),
        "level_status": level.get("status"),
        "level_bins": level.get("bins"),
        "level_median_abs_log": level.get("median_abs_log"),
        "level_iqr_share": level.get("iqr_share"),
        "v2_v100": snapshot_curve.get("v100"),
        "vdyp_prior": bool(snapshot_curve.get("vdyp_prior")),
        "vdyp_prior_label": snapshot_curve.get("vdyp_prior_label"),
        "vdyp_prior_reason": snapshot_curve.get("vdyp_prior_reason"),
        "vdyp_prior_heldout_median_abs_log": snapshot_curve.get("vdyp_prior_heldout_median_abs_log"),
        "unimodal": bool(snapshot_curve.get("unimodal")),
        "unimodal_label": snapshot_curve.get("unimodal_label"),
        "unimodal_reason": snapshot_curve.get("unimodal_reason"),
        "unimodal_heldout_median_abs_log": snapshot_curve.get("unimodal_heldout_median_abs_log"),
        "anchor_diagnostic_only": bool(snapshot_curve.get("anchor_diagnostic_only")),
        "heldout_older_half_median_abs_log": snapshot_curve.get("heldout_older_half_median_abs_log"),
    })
    override_reason = snapshot_exporter.VERIFIED_OVERRIDE_REASONS.get(
        int(record.get("curve_uid") or 0)
    )
    if override_reason and record.get("snapshot_verified"):
        record["verified_override"] = True
        record["override_reason"] = override_reason
    else:
        record.pop("verified_override", None)
        record.pop("override_reason", None)


def _apply_casebook(
    records: dict[str, dict[str, dict[str, Any]]],
    rows: list[dict[str, str]],
    snapshot_curves: dict[str, dict[str, Any]],
) -> None:
    bc = {str(row["curve_uid"]): row for row in rows}
    _require(len(bc) == 485, "BC casebook must cover 485 curves")
    for uid_text, record in records["BC"].items():
        row = bc.get(str(uid_text))
        _require(row is not None, f"BC casebook is missing curve {uid_text}")
        snapshot_curve = snapshot_curves.get(str(uid_text))
        uid = int(uid_text)
        if snapshot_curve and snapshot_curve.get("evidence_demotion_reason"):
            record.update({
                "coverage": "modelled",
                "disposition": "review_required",
                "operational_tier": None,
                "grade": None,
                "reason_code": "level_local_median",
                "reason": "not scientifically supported: "
                + str(snapshot_curve["evidence_demotion_reason"]),
                "payload_available": False,
                "casebook_tier": "review",
                "casebook_cause": "level_high_local_median",
                "vdyp_prior": False,
                "unimodal": False,
            })
            _apply_snapshot_fields(record, snapshot_curve)
            continue
        if snapshot_curve and snapshot_curve.get("visual_artifact"):
            record.update({
                "coverage": "modelled",
                "disposition": "review_required",
                "operational_tier": None,
                "grade": None,
                "reason_code": "visual_artifact",
                "reason": snapshot_curve["visual_artifact_reason"],
                "payload_available": False,
                "casebook_tier": "review",
                "casebook_cause": snapshot_curve.get("visual_artifact_note"),
                "casebook_fix": snapshot_curve.get("method"),
                "vdyp_prior": False,
                "unimodal": True,
                "v2_raw_ratio_v100": row.get("v2_raw_ratio_v100") or None,
                "level_family": row.get("current_level_family") or None,
            })
            _apply_snapshot_fields(record, snapshot_curve)
            continue
        verified = uid in snapshot_exporter.VERIFIED_UIDS
        is_vdyp_prior = uid in snapshot_exporter.VDYP_PRIOR_UIDS
        is_unimodal = bool(snapshot_curve and snapshot_curve.get("unimodal"))
        if is_vdyp_prior:
            _require(snapshot_curve is not None, f"snapshot is missing VDYP-prior candidate {uid_text}")
            tier = str(snapshot_curve["casebook_status"])
        elif is_unimodal:
            _require(snapshot_curve is not None, f"snapshot is missing unimodal candidate {uid_text}")
            tier = str(snapshot_curve["casebook_status"])
        else:
            tier = "operational_local_median_exact" if verified else row["after_status"]
        payload = bool(snapshot_curve and snapshot_curve.get("v2_potential"))
        if tier.startswith("operational"):
            _require(snapshot_curve is not None, f"snapshot is missing operational candidate {uid_text}")
            _require(payload, f"snapshot candidate {uid_text} has no v2 payload")
            failures = curve_quality_gate.evaluate(
                row,
                {"v2_potential": snapshot_curve["v2_potential"]},
                snapshot_curve.get("anchor_quality"),
                snapshot_curve.get("level"),
                verified,
                display_checks=True,
            )
            failures, anchor_diagnostic = curve_quality_gate.apply_diagnostic_anchor_rule(
                failures, snapshot_curve.get("method")
            )
            if anchor_diagnostic:
                heldout = snapshot_curve.get("heldout_older_half_median_abs_log")
                if heldout is None:
                    heldout = row.get("heldout_older_half_median_abs_log")
                try:
                    heldout_value = float(heldout)
                except (TypeError, ValueError):
                    heldout_value = float("nan")
                if not math.isfinite(heldout_value) or heldout_value > 0.35:
                    failures = ["heldout_bias"]
            if failures:
                record.update({
                    "coverage": "modelled",
                    "disposition": "review_required",
                    "operational_tier": None,
                    "grade": None,
                    "reason_code": "quality_gate",
                    "reason": "hard quality gate: " + "+".join(failures),
                    "payload_available": False,
                })
                _apply_snapshot_fields(record, snapshot_curve)
                continue
            display = str(row.get("display_kind") or "")
            heldout = (
                snapshot_curve.get("unimodal_heldout_median_abs_log")
                if is_unimodal
                else snapshot_curve.get("vdyp_prior_heldout_median_abs_log")
            )
            if is_vdyp_prior:
                operational_tier = "casebook_group" if display == "group" else "casebook_exact"
                grade = "group" if display == "group" else "provisional"
                reason_code = (
                    "casebook_vdyp_prior_group" if display == "group"
                    else "casebook_vdyp_prior"
                )
                reason = (
                    "VDYP-shape prior + local PSP level; held-out older-half pass"
                    + (f" (median |log| {heldout:.3f})" if heldout is not None else "")
                    + "; not exact-species observed evidence"
                )
            elif is_unimodal:
                operational_tier = "casebook_group" if display == "group" else "casebook_exact"
                grade = "group" if display == "group" else "provisional"
                reason_code = (
                    "casebook_unimodal_group" if display == "group"
                    else "casebook_unimodal"
                )
                heldout_note = (
                    f" (median |log| {heldout:.3f})" if heldout is not None else ""
                )
                reason = (
                    "local unimodal PCHIP fallback; single-peak shape and held-out "
                    f"older-half pass{heldout_note}; "
                    + (
                        "group evidence, not exact-species validation"
                        if display == "group"
                        else "provisional exact-species casebook curve"
                    )
                )
            elif tier == "operational_donor":
                operational_tier = "casebook_donor"
                grade = "donor"
                reason_code = "casebook_donor"
                reason = "validated donor; out-of-sample at the stratum, not tile-local validation"
            elif display == "group":
                operational_tier = "casebook_group"
                grade = "group"
                reason_code = "casebook_group"
                reason = "local group median; explicit group display, not exact-species validation"
            else:
                operational_tier = "casebook_exact"
                grade = "verified" if verified else "provisional"
                reason_code = "casebook_verified" if verified else "casebook_provisional"
                reason = "verified exact-species casebook curve" if verified else "provisional exact-species casebook curve"
            if snapshot_curve.get("anchor_diagnostic_only"):
                reason += (
                    "; unstable V_sane anchor is diagnostic only because the payload "
                    "method does not use it"
                )
            record.update({
                "coverage": "modelled",
                "disposition": "operational",
                "operational_tier": operational_tier,
                "grade": grade,
                "reason_code": reason_code,
                "reason": reason,
                "payload_available": payload,
            })
        elif tier == "review":
            record.update({
                "coverage": "modelled",
                "disposition": "review_required",
                "operational_tier": None,
                "reason_code": "casebook_review",
                "reason": "casebook review: " + str(row.get("after_reason") or "gate"),
                "payload_available": False,
            })
        else:
            record.update({
                "coverage": "no_model",
                "disposition": "no_model",
                "operational_tier": None,
                "reason_code": "casebook_broken",
                "reason": "casebook broken: " + str(row.get("after_reason") or "unsupported"),
                "payload_available": False,
            })
        record.update({
            "casebook_tier": (
                snapshot_curve["casebook_status"]
                if (is_vdyp_prior or is_unimodal) and snapshot_curve
                else row["after_status"]
            ),
            "casebook_cause": (
                snapshot_curve.get("vdyp_prior_reason")
                if is_vdyp_prior and snapshot_curve
                else snapshot_curve.get("unimodal_reason")
                if is_unimodal and snapshot_curve
                else row.get("after_reason") or None
            ),
            "casebook_fix": (
                snapshot_curve.get("method")
                if is_unimodal and snapshot_curve
                else row.get("method") or None
            ),
            "v2_raw_ratio_v100": row.get("v2_raw_ratio_v100") or None,
            "level_family": row.get("current_level_family") or None,
            "vdyp_prior": is_vdyp_prior,
            "unimodal": is_unimodal,
        })
        if snapshot_curve is not None:
            _apply_snapshot_fields(record, snapshot_curve)
    for record in records["QC"].values():
        record.update({
            "coverage": "casebook_pending",
            "disposition": "casebook_pending",
            "operational_tier": None,
            "reason_code": "casebook_pending",
            "reason": "QC casebook audit pending; 302 prior operational labels are not re-asserted",
            "payload_available": float(record.get("v2_v100") or 0.0) > 0.0,
        })


def _counts(records: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    totals = {
        "curves": 0,
        "modelled": 0,
        "operational": 0,
        "review_required": 0,
        "excluded": 0,
        "no_model": 0,
        "casebook_pending": 0,
    }
    operational_tiers = {}
    by_province: dict[str, dict[str, int]] = {}
    reasons: dict[str, int] = {}
    review_reasons: dict[str, int] = {}
    qc_delay: dict[str, int] = {}
    qc_hump = 0
    for province in PROVINCES:
        bucket = {
            "curves": 0,
            "modelled": 0,
            "operational": 0,
            "review_required": 0,
            "excluded": 0,
            "no_model": 0,
            "casebook_pending": 0,
        }
        for record in records[province].values():
            bucket["curves"] += 1
            totals["curves"] += 1
            if record["coverage"] == "no_model":
                bucket["no_model"] += 1
                totals["no_model"] += 1
                continue
            if record["coverage"] == "casebook_pending":
                bucket["casebook_pending"] += 1
                totals["casebook_pending"] += 1
                continue
            bucket["modelled"] += 1
            totals["modelled"] += 1
            bucket[record["disposition"]] += 1
            totals[record["disposition"]] += 1
            if record["disposition"] == "excluded":
                reasons[record["reason_code"]] = reasons.get(record["reason_code"], 0) + 1
            if record["disposition"] == "operational":
                tier_name = record.get("operational_tier") or "unclassified"
                operational_tiers[tier_name] = operational_tiers.get(tier_name, 0) + 1
            if record["disposition"] == "review_required":
                review_reasons[record["reason_code"]] = (
                    review_reasons.get(record["reason_code"], 0) + 1
                )
            if record["qc_delay_flag"]:
                qc_delay[record["qc_delay_flag"]] = qc_delay.get(record["qc_delay_flag"], 0) + 1
            if record["qc_hump"]:
                qc_hump += 1
        by_province[province] = bucket
    _require(
        totals["curves"] == totals["modelled"] + totals["no_model"] + totals["casebook_pending"],
        "v2 status curve counts do not conserve",
    )
    _require(
        totals["modelled"]
        == totals["operational"] + totals["review_required"] + totals["excluded"],
        "v2 status modelled counts do not conserve",
    )
    return {
        "totals": totals,
        "by_province": by_province,
        "exclusion_reasons": dict(sorted(reasons.items())),
        "review_reasons": dict(sorted(review_reasons.items())),
        "operational_tiers": dict(sorted(operational_tiers.items())),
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
    strict: dict[str, Any],
    raw: dict[str, Any],
    report_text: str,
    counts: dict[str, Any],
) -> dict[str, Any]:
    _require(
        "National holdout failed" in report_text or "National holdout still failed" in report_text or "national holdout failure" in report_text,
        "WS4 report no longer records a failed national holdout",
    )
    _require(
        strict.get("status") == "diagnostic_available",
        "strict WS4 status is not diagnostic_available",
    )
    _require(strict.get("rerun_required") is False, "strict WS4 status still requires a rerun")
    _require(strict.get("v1_used") is False, "strict WS4 status must not use v1")
    _require(
        strict.get("operational_curves") == counts["totals"]["operational"],
        "WS4 operational count mismatch",
    )
    raw_schedule = raw["sustainable"]["schedule"]
    raw_operable = raw["operable"]["schedule"]
    raw_max = raw["operable"]["max_sustainable"]["max_operable_harvest_m3"]
    strict_sustainable = strict["sustainable_119m"]["annual_mean_m3"]
    strict_operable = strict["operable_119m"]["annual_mean_m3"]
    strict_shortfall = strict["operable_119m"]["period_shortfall_m3"]
    strict_max = (strict.get("operable_max") or strict["operable_119m"])["max_operable_harvest_m3"]
    mix = strict["source_mix"]
    osecan = strict["osecan"]
    if "sustainable_primary_matches" in osecan:
        osecan_sustainable = {
            "primary_matches": osecan["sustainable_primary_matches"],
            "positions": 7,
        }
        osecan_operable = {
            "primary_matches": osecan["operable_primary_matches"],
            "positions": 7,
            "secondary_matches": osecan["operable_secondary_matches"],
        }
    else:
        osecan_sustainable = osecan["sustainable"]["cases"]["119m"]
        osecan_operable = osecan["operable"]["cases"]["119m"]
    return {
        "status": "diagnostic_available",
        "rerun_required": False,
        "reason": strict.get("reason"),
        "national_holdout": strict.get("national_holdout"),
        "v1_used": False,
        "not_national_yield": True,
        "operational_curves": counts["totals"]["operational"],
        "operational_local_curves": int(strict.get("operational_local_curves", 0)),
        "operational_donor_curves": int(strict.get("operational_donor_curves", 0)),
        "review_required_curves": counts["totals"]["review_required"],
        "excluded_curves": counts["totals"]["excluded"],
        "no_model_curves": counts["totals"]["no_model"],
        "source_mix": {
            "ws4_v2_area_share": float(mix["ws4_v2_area_share"]),
            "ws4_bcqc_core_v2_area_share": float(mix["ws4_bcqc_core_area_share"]),
            "ws4_transfer_area_share": float(mix["ws4_transfer_area_share"]),
            "ws4_raw_area_share": 1.0 - float(mix["ws4_v2_area_share"]),
            "global_v2_area_share": float(mix["global_v2_area_share"]),
            "operational_bcqc_share_of_mapped": float(mix["reported_bcqc_operational_share_of_mapped"]),
            "operational_share_of_national_ws4": float(mix["reported_operational_share_of_national_ws4"]),
        },
        "scope": strict.get("scope"),
        "qc_pep_regressions": strict.get("qc_pep_regressions"),
        "remaining_no_model": strict.get("remaining_no_model"),
        "sustainable_delta_pct": _pct_change(float(strict_sustainable), float(raw_schedule["annual_mean_m3"])),
        "operable_delta_pct": _pct_change(float(strict_operable), float(raw_operable["annual_mean_m3"])),
        "shortfall_delta_pct": _pct_change(float(strict_shortfall), float(raw_operable["period_shortfall_m3"])),
        "max_operable_delta_pct": _pct_change(float(strict_max), float(raw_max)),
        "fit_evidence": strict.get("fit_evidence"),
        "osecan": {
            "sustainable_primary_matches": int(osecan_sustainable["primary_matches"]),
            "sustainable_positions": int(osecan_sustainable["positions"]),
            "operable_primary_matches": int(osecan_operable["primary_matches"]),
            "operable_positions": int(osecan_operable["positions"]),
            "operable_secondary_matches": int(osecan_operable["secondary_matches"]),
            "official_unchanged": True,
        },
        "references": {
            "report": WS4_REPORT.as_posix(),
            "audit_report": AUDIT_REPORT.as_posix(),
            "audit_table": AUDIT_CSV.as_posix(),
            "source_mix": WS4_SOURCE_MIX.as_posix(),
            "model_flags": "workflows/national/transform/config/v2_model_flags.json",
        },
        "commits": {
            "audit": AUDIT_COMMIT,
            "ws4": "6cc1baf",
            "v2_core": V2_CORE_COMMIT,
        },
    }


def build_status(
    root: Path,
    audit_csv: Path | None = None,
    ws4_audited: Path | None = None,
    ws4_raw: Path | None = None,
    ws4_report: Path | None = None,
    ws4_status: Path | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    audit_path = _resolve(root, audit_csv or AUDIT_CSV)
    report_path = _resolve(root, ws4_report or WS4_REPORT)
    casebook_path = _resolve(root, CASEBOOK_CSV)
    casebook_summary_path = _resolve(root, CASEBOOK_SUMMARY)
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
        sane = _load_json(root / "ui/public/data/yield_curves" / f"sane_{province.lower()}.json")
        envelopes: dict[int, float] = {}
        for anchor in sane.get("anchors", []):
            v100 = anchor.get("v100")
            if not isinstance(v100, (int, float)):
                continue
            for matched in (anchor.get("portal") or {}).get("matched_curve_uids") or []:
                key = int(matched)
                envelopes[key] = max(envelopes.get(key, 0.0), float(v100))
        curves = payload.get("curves") or {}
        _require(curves, f"{province} v2 payload has no curves")
        expected_curves[province] = len(curves)
        records[province] = {}
        for uid_text, curve in curves.items():
            uid = int(curve["curve_uid"])
            _require(uid == int(uid_text), f"{province} curve uid mismatch: {uid_text}")
            row = audit.get((province, uid))
            records[province][str(uid)] = _curve_record(
                row, curve, province, envelopes.get(uid)
            )
        provinces[province] = {
            "label": payload.get("province_label") or province,
            "curves": len(curves),
            "with_operational_payload": int(payload["counts"]["with_operational_payload"]),
            "without_operational_payload": int(payload["counts"]["without_operational_payload"]),
        }

    casebook_rows = _read_casebook(casebook_path)
    casebook_summary = _load_json(casebook_summary_path)
    casebook_families = _read_casebook(_resolve(root, CASEBOOK_FAMILIES))
    snapshot = snapshot_exporter.check_snapshot(root / SNAPSHOT_FILE)
    _apply_casebook(records, casebook_rows, snapshot["curves"])
    counts = _counts(records)
    _require(
        counts["totals"]["operational"] == snapshot["counts"]["passed"],
        "status operational count does not match the frozen snapshot",
    )
    for province in PROVINCES:
        expected = provinces[province]
        observed = counts["by_province"][province]
        _require(observed["curves"] == expected["curves"], f"{province} curve count changed")
        _require(
            observed["operational"] + observed["review_required"] + observed["excluded"]
            == observed["modelled"],
            f"{province} operational/review/excluded counts do not sum to modelled",
        )
    _require(counts["totals"]["operational"] > 0, "no operational v2 curves")

    casebook_ws4 = {
        "status": "not_rerun_for_casebook",
        "rerun_required": True,
        "reason": "WS4 119 Mm3 was not rerun for the BC casebook scope; the prior scope C 465-curve result is stale and is not reused",
        "prior_scope": "C_qc_pep_full",
        "prior_status": "stale_not_reused",
        "national_holdout": "failed",
        "v1_used": False,
        "references": {
            "report": WS4_REPORT.as_posix(),
            "casebook": "docs/bc_casebook_report.md",
            "casebook_csv": "tmp/bc_casebook/rotation_weighted_casebook.csv",
        },
        "commits": {"ws4": "6cc1baf", "casebook": "3817ae8"},
    }

    gate = {
        "candidates": int(snapshot["counts"]["candidates"]),
        "casebook_candidates": int(snapshot["counts"]["casebook_candidates"]),
        "verified_overrides": int(snapshot["counts"]["verified_overrides"]),
        "verified_override_uids": sorted(snapshot_exporter.VERIFIED_OVERRIDE_REASONS),
        "verified_override_reasons": {
            str(uid): reason
            for uid, reason in sorted(snapshot_exporter.VERIFIED_OVERRIDE_REASONS.items())
        },
        "passed": int(snapshot["counts"]["passed"]),
        "demoted": int(snapshot["counts"]["failed"]),
        "verified_present": int(snapshot["counts"]["verified_present"]),
        "failures": dict(sorted((snapshot["counts"].get("failure_reasons") or {}).items())),
        "thresholds": {
            "jump_fraction_max": curve_quality_gate.JUMP_FRACTION_MAX,
            "jump_abs_max_m3": curve_quality_gate.JUMP_ABS_MAX,
            "peak_prominence_fraction": curve_quality_gate.PEAK_PROMINENCE_FRACTION,
            "plateau_fraction": curve_quality_gate.PLATEAU_FRACTION,
            "plateau_min_ages": curve_quality_gate.PLATEAU_MIN_AGES,
            "plateau_drop_fraction": curve_quality_gate.PLATEAU_DROP_FRACTION,
            "cmai_age": [curve_quality_gate.CMAI_AGE_MIN, curve_quality_gate.CMAI_AGE_MAX],
            "cmai_value": [curve_quality_gate.CMAI_VALUE_MIN, curve_quality_gate.CMAI_VALUE_MAX],
            "peak_age": [curve_quality_gate.PEAK_AGE_MIN, curve_quality_gate.PEAK_AGE_MAX],
            "peak_to_v100": [curve_quality_gate.PEAK_TO_V100_MIN, curve_quality_gate.PEAK_TO_V100_MAX],
            "level_ratio": [curve_quality_gate.LEVEL_RATIO_MIN, curve_quality_gate.LEVEL_RATIO_MAX],
            "level_median_abs_log_max": curve_quality_gate.LEVEL_MEDIAN_ABS_LOG_MAX,
            "level_iqr_share_min": curve_quality_gate.LEVEL_IQR_SHARE_MIN,
            "level_min_bin_n": curve_quality_gate.LEVEL_MIN_BIN_N,
            "level_min_bins": curve_quality_gate.LEVEL_MIN_BINS,
        },
        "table": "tmp/bc_casebook/v418_hard_gate.csv",
        "contact_sheet": "tmp/bc_casebook/v418_operational_contact_sheet.png",
        "vdyp_prior": {
            "candidates": int(snapshot["counts"]["vdyp_prior_candidates"]),
            "passed": int(snapshot["counts"]["vdyp_prior_passed"]),
            "failed": int(snapshot["counts"]["vdyp_prior_failed"]),
            "pass_uids": snapshot["vdyp_prior"]["passed_uids"],
            "fail_uids": snapshot["vdyp_prior"]["failed_uids"],
        },
        "unimodal": {
            "candidates": int(snapshot["counts"]["unimodal_candidates"]),
            "passed": int(snapshot["counts"]["unimodal_passed"]),
            "failed": int(snapshot["counts"]["unimodal_failed"]),
            "pass_uids": snapshot["unimodal"]["passed_uids"],
            "fail_uids": snapshot["unimodal"]["failed_uids"],
            "targets": int(snapshot["unimodal"]["targets"]),
            "label": "PROVISIONAL — LOCAL UNIMODAL / OPERATIONAL — GROUP · LOCAL UNIMODAL",
        },
        "snapshot": {
            "path": SNAPSHOT_FILE.as_posix(),
            "version": snapshot["snapshot_version"],
            "sha256": snapshot["snapshot_sha256"],
            "verified_uids": snapshot["verified_uids"],
        },
    }

    bc_operational = [
        record for record in records["BC"].values() if record["disposition"] == "operational"
    ]
    live_tiers = {
        "operational": len(bc_operational),
        "verified": sum(1 for record in bc_operational if record["grade"] == "verified"),
        "provisional_exact": sum(
            1 for record in bc_operational
            if record["grade"] == "provisional"
        ),
        "group": sum(
            1 for record in bc_operational
            if record.get("operational_tier") == "casebook_group"
        ),
        "donor": sum(
            1 for record in bc_operational
            if record.get("operational_tier") == "casebook_donor"
        ),
        "vdyp_prior": sum(1 for record in bc_operational if record.get("vdyp_prior")),
        "unimodal": sum(1 for record in bc_operational if record.get("unimodal")),
    }
    vdyp_casebook_summary = dict(casebook_summary.get("vdyp_prior") or {})
    vdyp_casebook_summary.update({
        "gate": gate["vdyp_prior"],
        "labels": {
            "exact": "PROVISIONAL — VDYP PRIOR",
            "group": "OPERATIONAL — GROUP · VDYP PRIOR",
        },
        "reason": (
            "VDYP-shape prior + local PSP level, held-out older-half pass; "
            "not exact-species observed evidence"
        ),
    })
    unimodal_casebook_summary = {
        "status": "gate_evaluated",
        "targets": int(snapshot["unimodal"]["targets"]),
        "gate": gate["unimodal"],
        "labels": {
            "exact": "PROVISIONAL — LOCAL UNIMODAL",
            "group": "OPERATIONAL — GROUP · LOCAL UNIMODAL",
        },
        "reason": (
            "local unimodal PCHIP fallback; single peak by construction and "
            "held-out older-half pass; group/local evidence, not exact-species validation"
        ),
    }

    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "provisional": True,
        "province_order": list(PROVINCES),
        "counts": counts,
        "ws4_119m": casebook_ws4,
        "casebook": {
            "status": "BC rotation-weighted casebook",
            "commit": "3817ae8",
            "report": "docs/bc_casebook_report.md",
            "csv": "tmp/bc_casebook/rotation_weighted_casebook.csv",
            "before_tiers": casebook_summary.get("before"),
            "after_tiers": casebook_summary.get("after"),
            "after_reasons": casebook_summary.get("after_reasons"),
            "weighted_vs_unweighted": casebook_summary.get("weighted_vs_unweighted"),
            "fit_metrics": casebook_summary.get("fit_metrics"),
            "vdyp_prior": vdyp_casebook_summary,
            "unimodal": unimodal_casebook_summary,
            "live_operational": live_tiers["operational"],
            "live_tiers": live_tiers,
            "level_families": casebook_families,
            "gate": gate,
            "snapshot": gate["snapshot"],
            "qc_status": "casebook_pending",
            "p0_p5": [
                "P0 operational => v2 payload; no_model => no v2 line",
                "P1 exact local median; group display is explicit",
                "P2 quarantine 2.27 / 2.62 / 3.85 level families",
                "P3 held-out older-half |log| 0.308 caveat",
                "P4 rotation weighting tied with unweighted",
                "P5 donor is out-of-sample, not tile validation",
            ],
        },
        "labels": LABELS,
        "sources": {
            "v2_payloads": {
                province: f"yield_curves/v2_{province.lower()}.json" for province in PROVINCES
            },
            "audit_table": AUDIT_CSV.as_posix(),
            "ws4_audited": WS4_AUDITED.as_posix(),
            "ws4_raw": WS4_RAW.as_posix(),
            "casebook": CASEBOOK_CSV.as_posix(),
            "quality_gate": "workflows/ui/curve_quality_gate.py",
            "quality_gate_snapshot": SNAPSHOT_FILE.as_posix(),
            "quality_gate_table": gate["table"],
            "casebook_families": CASEBOOK_FAMILIES.as_posix(),
        },
        "provinces": {
            province: {
                "label": provinces[province]["label"],
                "curves": records[province],
            }
            for province in PROVINCES
        },
    }
    qc_snapshot_path = root / "tmp/qc_casebook/qc_casebook_snapshot.json"
    if qc_snapshot_path.is_file():
        payload = qc_exporter.update_status(payload, _load_json(qc_snapshot_path))
    return payload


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
