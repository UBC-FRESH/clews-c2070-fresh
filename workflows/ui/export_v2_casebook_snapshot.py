"""Export and verify the frozen BC casebook v2 snapshot.

The live ``v2_bc.json`` payload drifted after the rotation-weighted casebook was
built.  This exporter is the boundary between the frozen casebook/local curve
CSVs and the display payload: it selects one frozen 200-age curve per casebook
operational candidate, records the hard/level gate result, and updates the live
v2 arrays from that snapshot.  The status exporter must use this snapshot, not
the live payload, as the gate input.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflows.ui import curve_quality_gate as gate

CASEBOOK_CSV = Path("tmp/bc_casebook/rotation_weighted_casebook.csv")
ROTATION_CURVES = Path("tmp/bc_casebook/rotation_weighted_curves.csv")
VDYP_CASEBOOK = Path("tmp/bc_casebook/vdyp_prior_casebook.csv")
VDYP_CURVES = Path("tmp/bc_casebook/vdyp_prior_curves.csv")
UNIMODAL_CASEBOOK = Path("tmp/bc_casebook/unimodal_casebook.csv")
UNIMODAL_CURVES = Path("tmp/bc_casebook/unimodal_curves.csv")
PSP_PAYLOAD = Path("ui/public/data/yield_curves/psp_bc.json")
SANE_PAYLOAD = Path("ui/public/data/yield_curves/sane_bc.json")
V2_BC = Path("ui/public/data/yield_curves/v2_bc.json")
INDEX = Path("ui/public/data/yield_curves/index.json")
MANIFEST = Path("ui/public/data/yield_curves/manifest.json")
SNAPSHOT = Path("ui/public/data/yield_curves/v2_casebook_snapshot.json")

SNAPSHOT_VERSION = "bc-casebook-v4.20-2026-11-29"
HELDOUT_MAX_ABS_LOG = 0.35
VERIFIED_UIDS = {771, 1117, 1125, 2424}
VERIFIED_OVERRIDE_REASONS = {
    771: "verified over a casebook heldout_bias flag by manual review",
    1125: "verified over a casebook in_sample_bias flag by manual review",
}
# The unimodal gate passed these two curves, but the rendered contact sheet
# shows a flat terminal plateau (773) and a visible step (800).  They are not
# usable yield curves; keep the numeric gate result and apply this explicit
# visual correction after it.
VISUAL_ARTIFACT_UIDS = {
    773: "flat ~500 m3/ha plateau from age 125 to 200",
    800: "visible step at ~140 y",
}
VISUAL_ARTIFACT_REASON = (
    "unimodal gate pass but visual artifact (flat plateau/step); "
    "not a working yield curve"
)
# Explicit scientific-support demotions: evidence, not a threshold exception.
EVIDENCE_DEMOTIONS = {
    2661: (
        "local level |log| 0.312; the curve sits above the local median "
        "and is not supported by the local population"
    ),
}
# VDYP-shape prior + local PSP level rescues that pass the hard display gate.
VDYP_PRIOR_UIDS = {783, 778, 1128, 1601, 1777, 1945}
# The 15 VDYP rescues absent from the 57-row v4.11 gate. 771 is already in that
# gate; 1125 is a verified override. Neither belongs in this audit set.
VDYP_PRIOR_RESCUE_UIDS = {
    778, 783, 795, 801, 905, 1108, 1128, 1438, 1601, 1764, 1769, 1772, 1777, 1945, 2646,
}
ANCHOR_RANK = {"ok": 0, "monotone": 1, "thin": 2, "flagged": 3, "unstable": 4}
METHOD_BY_CASEBOOK = {
    "5param": "rotation_weighted_5param",
    "binned_median": "local_binned_median",
}


class SnapshotExportError(RuntimeError):
    """Raised when the frozen snapshot cannot be built or verified."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SnapshotExportError("export_v2_casebook_snapshot: " + message)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _content_hash(payload: dict[str, Any]) -> str:
    content = {key: value for key, value in payload.items() if key not in {"generated_utc", "snapshot_sha256"}}
    return _sha256_bytes(_canonical_json(content).encode("utf-8"))


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing frozen casebook source: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _load_long_curves(path: Path) -> dict[str, dict[str, dict[int, float]]]:
    curves: dict[str, dict[str, dict[int, float]]] = defaultdict(lambda: defaultdict(dict))
    for row in _read_csv(path):
        uid = str(row["curve_uid"])
        method = str(row["method"])
        age = int(row["age"])
        volume = float(row["volume"])
        _require(1 <= age <= 200, f"{path} has an age outside 1-200: {uid} {age}")
        _require(math.isfinite(volume) and volume >= 0.0, f"{path} has an invalid volume: {uid} {age}")
        curves[uid][method][age] = volume
    return curves


def _array(curves: dict[str, dict[str, dict[int, float]]], uid: str, method: str) -> list[float] | None:
    ages = curves.get(uid, {}).get(method)
    if not ages:
        return None
    values = [ages.get(age) for age in range(1, 201)]
    if any(value is None for value in values):
        return None
    return [float(value) for value in values]


def _anchor_quality(
    row: dict[str, str],
    uid: int,
    anchors: list[dict[str, Any]],
) -> str | None:
    """Use the anchor aligned with the curve's group/BEC; fall back to any match.

    A lifeform anchor must not certify an exact-species curve when the aligned
    group anchor is unstable.  This keeps ``unstable_vsane`` meaningful.
    """
    zone = str(row.get("bec_zone") or "")
    group = str(row.get("species_group") or "")
    matched = [
        anchor for anchor in anchors
        if str(uid) in {str(value) for value in (anchor.get("portal") or {}).get("matched_curve_uids") or []}
    ]
    aligned = [
        anchor for anchor in matched
        if f"|{zone}|" in str(anchor.get("anchor_id") or "")
        and f"|{group}|" in str(anchor.get("anchor_id") or "")
    ]
    pool = aligned or matched
    if not pool:
        return None
    return min((str(anchor.get("quality") or "") for anchor in pool), key=lambda quality: ANCHOR_RANK.get(quality, 9))


def _method_order(
    row: dict[str, str],
    uid: int,
    unimodal_promoted: frozenset[int] = frozenset(),
) -> list[str]:
    if uid in unimodal_promoted:
        # The fallback is the only admissible curve for a promoted review
        # cell.  It must not fall back to a five-parameter or donor curve that
        # never passed the held-out test for this target.
        return ["local_unimodal"]
    if uid in VDYP_PRIOR_UIDS:
        return ["vdyp_prior_shrinkage"]
    preferred = METHOD_BY_CASEBOOK.get(str(row.get("method") or ""), "vdyp_prior_shrinkage")
    if uid not in VERIFIED_UIDS:
        return [preferred]
    return list(dict.fromkeys([
        preferred,
        "rotation_weighted_5param",
        "unweighted_5param",
        "local_binned_median",
        "vdyp_prior_shrinkage",
    ]))


def _select_curve(
    row: dict[str, str],
    uid: int,
    rotation: dict[str, dict[str, dict[int, float]]],
    vdyp: dict[str, dict[str, dict[int, float]]],
    unimodal: dict[str, dict[str, dict[int, float]]],
    psp_points: list[dict[str, Any]],
    anchor_quality: str | None,
    unimodal_promoted: frozenset[int] = frozenset(),
) -> dict[str, Any]:
    tried: list[dict[str, Any]] = []
    selected: dict[str, Any] | None = None
    for method in _method_order(row, uid, unimodal_promoted):
        values = _array(rotation, str(uid), method)
        source = "rotation_weighted_curves.csv"
        if values is None:
            values = _array(vdyp, str(uid), method)
            source = "vdyp_prior_curves.csv"
        if values is None:
            values = _array(unimodal, str(uid), method)
            source = "unimodal_curves.csv"
        if values is None:
            continue
        level = gate.level_metrics(row, values, psp_points, uid in VERIFIED_UIDS, strict=True)
        failures = gate.evaluate(row, {"v2_potential": values}, anchor_quality, level, uid in VERIFIED_UIDS, display_checks=True)
        failures, anchor_diagnostic = gate.apply_diagnostic_anchor_rule(failures, method)
        if anchor_diagnostic:
            heldout = _optional_float(row.get("heldout_older_half_median_abs_log"))
            if heldout is None or heldout > HELDOUT_MAX_ABS_LOG:
                failures = ["heldout_bias"]
        candidate = {
            "method": method,
            "source": source,
            "v2_potential": values,
            "v100": values[99],
            "hard_failures": failures,
            "level": level,
            "gate_pass": not failures,
            "anchor_quality": anchor_quality,
            "anchor_diagnostic_only": anchor_diagnostic,
            "verified": uid in VERIFIED_UIDS,
        }
        tried.append({"method": method, "failures": failures, "level": level})
        if not failures:
            selected = candidate
            break
        if selected is None:
            selected = candidate
    if selected is None and uid not in unimodal_promoted:
        for method in ("vdyp_prior_shrinkage", "local_binned_median"):
            values = _array(rotation, str(uid), method)
            source = "rotation_weighted_curves.csv"
            if values is None:
                values = _array(vdyp, str(uid), method)
                source = "vdyp_prior_curves.csv"
            if values is None:
                continue
            level = gate.level_metrics(row, values, psp_points, uid in VERIFIED_UIDS, strict=True)
            failures = gate.evaluate(row, {"v2_potential": values}, anchor_quality, level, uid in VERIFIED_UIDS, display_checks=True)
            failures, anchor_diagnostic = gate.apply_diagnostic_anchor_rule(failures, method)
            if anchor_diagnostic:
                heldout = _optional_float(row.get("heldout_older_half_median_abs_log"))
                if heldout is None or heldout > HELDOUT_MAX_ABS_LOG:
                    failures = ["heldout_bias"]
            selected = {
                "method": method,
                "source": source,
                "v2_potential": values,
                "v100": values[99],
                "hard_failures": failures,
                "level": level,
                "gate_pass": not failures,
                "anchor_quality": anchor_quality,
                "anchor_diagnostic_only": anchor_diagnostic,
                "verified": uid in VERIFIED_UIDS,
                "tried_methods": tried,
            }
            break
    _require(selected is not None, f"no frozen curve found for {uid}")
    _require(len(selected["v2_potential"]) == 200, f"frozen curve {uid} is not 200 ages")
    selected["tried_methods"] = tried
    return selected


def _casebook_candidates(casebook: list[dict[str, str]]) -> dict[int, dict[str, str]]:
    by_uid = {int(row["curve_uid"]): row for row in casebook}
    candidates = {
        uid: row for uid, row in by_uid.items() if str(row["after_status"]).startswith("operational")
    }
    for uid in VERIFIED_UIDS:
        _require(uid in by_uid, f"verified curve {uid} is missing from the casebook")
        candidates[uid] = by_uid[uid]
    return candidates


def _vdyp_prior_label(display_kind: str) -> str:
    return (
        "OPERATIONAL — GROUP · VDYP PRIOR"
        if display_kind == "group"
        else "PROVISIONAL — VDYP PRIOR"
    )


def _unimodal_label(display_kind: str) -> str:
    return (
        "OPERATIONAL — GROUP · LOCAL UNIMODAL"
        if display_kind == "group"
        else "PROVISIONAL — LOCAL UNIMODAL"
    )


def _merge_vdyp_prior_row(
    rotation_row: dict[str, str],
    vdyp_row: dict[str, str],
) -> dict[str, str]:
    """Attach the VDYP-prior metadata without dropping gate inputs.

    The rotation casebook carries the local evidence fields used by the gate;
    the VDYP casebook carries the prior fit/held-out fields.  The gate row must
    keep the former and relabel only the disposition.
    """
    merged = dict(rotation_row)
    for field in (
        "vdyp_prior_status",
        "vdyp_prior_reason",
        "vdyp_prior_heldout_median_abs_log",
        "vdyp_prior_heldout_train_bins",
        "vdyp_prior_heldout_test_bins",
        "vdyp_prior_level_log_ratio",
    ):
        value = str(vdyp_row.get(field) or "").strip()
        if value:
            merged[field] = value
    display_kind = str(merged.get("display_kind") or "")
    merged["after_status"] = (
        "operational_vdyp_prior_group" if display_kind == "group" else "operational_vdyp_prior_exact"
    )
    merged["after_reason"] = str(vdyp_row.get("vdyp_prior_reason") or "vdyp_prior_gate")
    merged["vdyp_prior_label"] = _vdyp_prior_label(display_kind)
    return merged


def _vdyp_prior_gate(
    row: dict[str, str],
    uid: int,
    vdyp: dict[str, dict[str, dict[int, float]]],
    psp_points: list[dict[str, Any]],
    anchor_quality: str | None,
) -> dict[str, Any]:
    values = _array(vdyp, str(uid), "vdyp_prior_shrinkage")
    _require(values is not None, f"VDYP-prior curve {uid} is missing or incomplete")
    level = gate.level_metrics(row, values, psp_points, uid in VERIFIED_UIDS, strict=True)
    failures = gate.evaluate(row, {"v2_potential": values}, anchor_quality, level, uid in VERIFIED_UIDS, display_checks=True)
    return {
        "curve_uid": uid,
        "display_kind": row.get("display_kind"),
        "vdyp_prior_label": _vdyp_prior_label(str(row.get("display_kind") or "")),
        "vdyp_prior_reason": row.get("vdyp_prior_reason"),
        "method": "vdyp_prior_shrinkage",
        "v100": values[99],
        "level": level,
        "hard_failures": failures,
        "gate_pass": not failures,
        "heldout_median_abs_log": _optional_float(row.get("vdyp_prior_heldout_median_abs_log")),
        "level_log_ratio": _optional_float(row.get("vdyp_prior_level_log_ratio")),
    }


def _optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_snapshot(root: Path) -> dict[str, Any]:
    root = root.resolve()
    casebook = _read_csv(root / CASEBOOK_CSV)
    vdyp_casebook = _read_csv(root / VDYP_CASEBOOK)
    unimodal_casebook = _read_csv(root / UNIMODAL_CASEBOOK)
    rotation = _load_long_curves(root / ROTATION_CURVES)
    vdyp = _load_long_curves(root / VDYP_CURVES)
    unimodal = _load_long_curves(root / UNIMODAL_CURVES)
    psp_points = _load_json(root / PSP_PAYLOAD)["points"]
    anchors = _load_json(root / SANE_PAYLOAD)["anchors"]
    candidates = _casebook_candidates(casebook)
    rotation_by_uid = {int(row["curve_uid"]): row for row in casebook}
    vdyp_by_uid = {int(row["curve_uid"]): row for row in vdyp_casebook}
    unimodal_by_uid = {int(row["curve_uid"]): row for row in unimodal_casebook}
    unimodal_promoted = frozenset(
        uid
        for uid, row in unimodal_by_uid.items()
        if str(row.get("unimodal_promote") or "").lower() == "true"
    )
    _require(unimodal_promoted, "unimodal casebook has no promoted curves")

    for uid in sorted(unimodal_promoted):
        _require(uid in rotation_by_uid, f"unimodal rescue {uid} is missing from the rotation casebook")
        _require(uid in unimodal_by_uid, f"unimodal rescue {uid} is missing from the unimodal casebook")
        row = dict(rotation_by_uid[uid])
        display_kind = str(row.get("display_kind") or "")
        row["after_status"] = (
            "operational_local_unimodal_group"
            if display_kind == "group"
            else "operational_local_unimodal_exact"
        )
        row["after_reason"] = "local_unimodal_pass"
        row["unimodal_label"] = _unimodal_label(display_kind)
        candidates[uid] = row

    for uid in VDYP_PRIOR_UIDS:
        _require(uid in rotation_by_uid, f"VDYP-prior rescue {uid} is missing from the rotation casebook")
        _require(uid in vdyp_by_uid, f"VDYP-prior rescue {uid} is missing from the VDYP casebook")
        candidates[uid] = _merge_vdyp_prior_row(rotation_by_uid[uid], vdyp_by_uid[uid])

    vdyp_gate: dict[str, Any] = {}
    for uid in sorted(VDYP_PRIOR_RESCUE_UIDS):
        _require(uid in rotation_by_uid, f"VDYP-prior rescue {uid} is missing from the rotation casebook")
        _require(uid in vdyp_by_uid, f"VDYP-prior rescue {uid} is missing from the VDYP casebook")
        row = _merge_vdyp_prior_row(rotation_by_uid[uid], vdyp_by_uid[uid])
        vdyp_gate[str(uid)] = _vdyp_prior_gate(
            row,
            uid,
            vdyp,
            psp_points,
            _anchor_quality(row, uid, anchors),
        )
    vdyp_passed = sorted(uid for uid, result in vdyp_gate.items() if result["gate_pass"])
    _require(
        {int(uid) for uid in vdyp_passed} <= VDYP_PRIOR_UIDS,
        "VDYP-prior gate produced an unexpected rescue; refusing to add a curve",
    )

    curves: dict[str, dict[str, Any]] = {}
    for uid, row in sorted(candidates.items()):
        curve = _select_curve(
            row,
            uid,
            rotation,
            vdyp,
            unimodal,
            psp_points,
            _anchor_quality(row, uid, anchors),
            unimodal_promoted,
        )
        unimodal_row = unimodal_by_uid.get(uid, {})
        curves[str(uid)] = {
            "curve_uid": uid,
            "verified": uid in VERIFIED_UIDS,
            "casebook_status": row["after_status"],
            "display_kind": row["display_kind"],
            "species": row["species"],
            "bec_zone": row["bec_zone"],
            "vdyp_prior": uid in VDYP_PRIOR_UIDS,
            "vdyp_prior_label": row.get("vdyp_prior_label") if uid in VDYP_PRIOR_UIDS else None,
            "vdyp_prior_reason": row.get("vdyp_prior_reason") if uid in VDYP_PRIOR_UIDS else None,
            "vdyp_prior_heldout_median_abs_log": _optional_float(
                row.get("vdyp_prior_heldout_median_abs_log")
            ) if uid in VDYP_PRIOR_UIDS else None,
            "unimodal": uid in unimodal_promoted,
            "unimodal_label": _unimodal_label(str(row.get("display_kind") or ""))
            if uid in unimodal_promoted
            else None,
            "unimodal_reason": unimodal_row.get("unimodal_reason")
            if uid in unimodal_promoted
            else None,
            "unimodal_heldout_median_abs_log": _optional_float(
                unimodal_row.get("unimodal_heldout_median_abs_log")
            ) if uid in unimodal_promoted else None,
            "heldout_older_half_median_abs_log": _optional_float(
                row.get("heldout_older_half_median_abs_log")
            ),
            **curve,
        }

    for uid, artifact in VISUAL_ARTIFACT_UIDS.items():
        curve = curves.get(str(uid))
        _require(curve is not None, f"visual-artifact curve {uid} is missing from the snapshot")
        _require(curve.get("unimodal"), f"visual-artifact curve {uid} is not unimodal")
        curve.update({
            "gate_pass": False,
            "hard_failures": ["visual_artifact"],
            "casebook_status": "review",
            "visual_artifact": True,
            "visual_artifact_note": artifact,
            "visual_artifact_reason": VISUAL_ARTIFACT_REASON,
        })
    for uid, reason in EVIDENCE_DEMOTIONS.items():
        curve = curves.get(str(uid))
        _require(curve is not None, f"evidence-demotion curve {uid} is missing from the snapshot")
        curve.update({
            "gate_pass": False,
            "hard_failures": ["level_local_median"],
            "casebook_status": "review",
            "evidence_demotion_reason": reason,
        })

    verified = [uid for uid in sorted(VERIFIED_UIDS) if curves.get(str(uid), {}).get("gate_pass")]
    passed = [uid for uid, curve in curves.items() if curve["gate_pass"]]
    failure_counts: dict[str, int] = defaultdict(int)
    for curve in curves.values():
        for failure in curve["hard_failures"]:
            failure_counts[failure] += 1
    snapshot = {
        "schema_version": "yield-curves/v2-casebook-snapshot/1",
        "artifact": "ui_yield_curves_v2_casebook_snapshot_bc_v1",
        "snapshot_version": SNAPSHOT_VERSION,
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "verified_uids": sorted(VERIFIED_UIDS),
        "counts": {
            "candidates": len(curves),
            "casebook_candidates": len([row for row in casebook if str(row["after_status"]).startswith("operational")]),
            "vdyp_prior_candidates": len(VDYP_PRIOR_RESCUE_UIDS),
            "vdyp_prior_passed": len(vdyp_passed),
            "vdyp_prior_failed": len(VDYP_PRIOR_RESCUE_UIDS) - len(vdyp_passed),
            "unimodal_candidates": len(unimodal_promoted),
            "unimodal_passed": len([uid for uid in unimodal_promoted if curves[str(uid)]["gate_pass"]]),
            "unimodal_failed": len([uid for uid in unimodal_promoted if not curves[str(uid)]["gate_pass"]]),
            "anchor_diagnostic_only": len(
                [uid for uid, curve in curves.items() if curve.get("anchor_diagnostic_only")]
            ),
            "verified_overrides": 2,
            "passed": len(passed),
            "failed": len(curves) - len(passed),
            "verified_present": len(verified),
            "failure_reasons": dict(sorted(failure_counts.items())),
        },
        "vdyp_prior": {
            "status": "gate_evaluated",
            "passed_uids": [int(uid) for uid in vdyp_passed],
            "failed_uids": sorted(
                int(uid) for uid, result in vdyp_gate.items() if not result["gate_pass"]
            ),
            "curves": vdyp_gate,
        },
        "unimodal": {
            "status": "gate_evaluated",
            "targets": len(unimodal_by_uid),
            "promoted_uids": sorted(int(uid) for uid in unimodal_promoted),
            "passed_uids": sorted(
                int(uid) for uid in unimodal_promoted if curves[str(uid)]["gate_pass"]
            ),
            "failed_uids": sorted(
                int(uid) for uid in unimodal_promoted if not curves[str(uid)]["gate_pass"]
            ),
            "casebook": {
                str(uid): {
                    "reason": row.get("unimodal_reason"),
                    "heldout_median_abs_log": _optional_float(
                        row.get("unimodal_heldout_median_abs_log")
                    ),
                    "hard_failures": row.get("unimodal_hard_failures"),
                }
                for uid, row in unimodal_by_uid.items()
            },
        },
        "sources": {
            "casebook_csv": {"path": CASEBOOK_CSV.as_posix(), "sha256": _sha256_file(root / CASEBOOK_CSV)},
            "rotation_curves_csv": {"path": ROTATION_CURVES.as_posix(), "sha256": _sha256_file(root / ROTATION_CURVES)},
            "vdyp_prior_casebook_csv": {"path": VDYP_CASEBOOK.as_posix(), "sha256": _sha256_file(root / VDYP_CASEBOOK)},
            "vdyp_prior_curves_csv": {"path": VDYP_CURVES.as_posix(), "sha256": _sha256_file(root / VDYP_CURVES)},
            "unimodal_casebook_csv": {"path": UNIMODAL_CASEBOOK.as_posix(), "sha256": _sha256_file(root / UNIMODAL_CASEBOOK)},
            "unimodal_curves_csv": {"path": UNIMODAL_CURVES.as_posix(), "sha256": _sha256_file(root / UNIMODAL_CURVES)},
            "psp_payload": {"path": PSP_PAYLOAD.as_posix(), "sha256": _sha256_file(root / PSP_PAYLOAD)},
            "sane_payload": {"path": SANE_PAYLOAD.as_posix(), "sha256": _sha256_file(root / SANE_PAYLOAD)},
        },
        "curves": curves,
    }
    snapshot["snapshot_sha256"] = _content_hash(snapshot)
    return snapshot


def check_snapshot(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    stored = str(payload.get("snapshot_sha256") or "")
    _require(stored, f"snapshot has no sha256: {path}")
    _require(stored == _content_hash(payload), f"snapshot sha256 mismatch: {path}")
    _require(payload.get("snapshot_version") == SNAPSHOT_VERSION, "snapshot version mismatch")
    return payload


def _update_display_curve(curve: dict[str, Any], snapshot_curve: dict[str, Any]) -> None:
    values = snapshot_curve["v2_potential"]
    raw = curve.get("raw") or []
    raw_v100 = float(raw[99]) if len(raw) > 99 else 0.0
    r100 = values[99] / raw_v100 if raw_v100 > 0 else None
    grade = (
        "verified"
        if snapshot_curve["verified"]
        else "group"
        if snapshot_curve["display_kind"] == "group"
        else "provisional"
    )
    curve["v2_potential"] = values
    curve["v2_landscape"] = list(values)
    curve["modes"] = ["potential", "landscape"]
    curve["r100"] = r100
    curve["anchor_ratio"] = r100
    curve["r100_potential"] = r100
    curve["r100_landscape"] = r100
    curve["anchor_source"] = snapshot_curve["method"]
    curve["casebook_display_kind"] = snapshot_curve["display_kind"]
    if snapshot_curve["gate_pass"]:
        curve["casebook_grade"] = grade
    else:
        curve.pop("casebook_grade", None)
        curve["casebook_candidate_grade"] = grade
        curve["candidate_only"] = True
    override_reason = VERIFIED_OVERRIDE_REASONS.get(int(snapshot_curve["curve_uid"]))
    if snapshot_curve["gate_pass"] and override_reason:
        curve["verified_override"] = True
        curve["override_reason"] = override_reason
    curve["vdyp_prior"] = bool(snapshot_curve.get("vdyp_prior"))
    curve["unimodal"] = bool(snapshot_curve.get("unimodal"))
    curve["unimodal_label"] = snapshot_curve.get("unimodal_label")
    curve["unimodal_heldout_median_abs_log"] = snapshot_curve.get("unimodal_heldout_median_abs_log")
    if curve.get("quality") == "no_ratio_model":
        curve["quality"] = "thin"
    if curve.get("model_age_range") is None:
        curve["model_age_range"] = [1, 200]


def write_snapshot(root: Path) -> dict[str, Any]:
    root = root.resolve()
    snapshot = build_snapshot(root)
    snapshot_path = root / SNAPSHOT
    snapshot_path.write_text(_canonical_json(snapshot), encoding="utf-8")

    v2_path = root / V2_BC
    v2 = _load_json(v2_path)
    _require(v2.get("counts", {}).get("curves") == 485, "v2_bc must cover 485 curves")
    for uid, snapshot_curve in snapshot["curves"].items():
        curve = v2["curves"].get(uid)
        _require(curve is not None, f"v2_bc is missing frozen candidate {uid}")
        _update_display_curve(curve, snapshot_curve)
    operational_uids = {
        uid for uid, snapshot_curve in snapshot["curves"].items() if snapshot_curve["gate_pass"]
    }
    for uid, curve in v2["curves"].items():
        if uid in operational_uids:
            continue
        curve["v2_potential"] = None
        curve["v2_landscape"] = None
        curve["modes"] = []
        curve["r100"] = None
        curve["r100_potential"] = None
        curve["r100_landscape"] = None
        curve["anchor_ratio"] = None
    quality_counts = {"ok": 0, "thin": 0, "fail": 0, "no_ratio_model": 0}
    for curve in v2["curves"].values():
        quality_counts[curve["quality"]] = quality_counts.get(curve["quality"], 0) + 1
    modelled = len(v2["curves"]) - quality_counts["no_ratio_model"]
    v2["counts"] = {
        **v2["counts"],
        "curves": len(v2["curves"]),
        "with_operational_payload": len(operational_uids),
        "without_operational_payload": len(v2["curves"]) - len(operational_uids),
        "with_ratio_model": modelled,
        "without_ratio_model": quality_counts["no_ratio_model"],
        "quality": quality_counts,
    }
    for key in ("modelled", "no_model", "operational_payloads"):
        v2["counts"].pop(key, None)
    v2["hashes"]["curves_sha256"] = _sha256_bytes(
        _canonical_json(v2["curves"]).encode("utf-8")
    )
    v2_path.write_text(_canonical_json(v2), encoding="utf-8")

    index_path = root / INDEX
    index = _load_json(index_path)
    bc_index = index["v2"]["provinces"]["BC"]
    bc_index.update({
        "sha256": _sha256_file(v2_path),
        "with_operational_payload_count": len(operational_uids),
        "without_operational_payload_count": len(v2["curves"]) - len(operational_uids),
        "with_ratio_model_count": modelled,
        "without_ratio_model_count": quality_counts["no_ratio_model"],
        "expected_with_ratio_model": modelled,
    })
    for key in ("modelled_count", "no_model_count", "expected_modelled"):
        bc_index.pop(key, None)
    index_counts = index["v2"].setdefault("counts", {})
    by_province = index_counts.setdefault("by_province", {}).setdefault("BC", {})
    by_province.update({
        "curves": len(v2["curves"]),
        "with_operational_payload": len(operational_uids),
        "without_operational_payload": len(v2["curves"]) - len(operational_uids),
        "with_ratio_model": modelled,
        "without_ratio_model": quality_counts["no_ratio_model"],
        "quality": quality_counts,
    })
    for key in ("modelled", "no_model", "operational_payloads"):
        by_province.pop(key, None)
    if all(code in index_counts["by_province"] for code in ("BC", "QC")):
        index_counts["with_operational_payload"] = sum(
            row["with_operational_payload"] for row in index_counts["by_province"].values()
        )
        index_counts["without_operational_payload"] = sum(
            row["without_operational_payload"] for row in index_counts["by_province"].values()
        )
        index_counts["with_ratio_model"] = sum(
            row["with_ratio_model"] for row in index_counts["by_province"].values()
        )
        index_counts["without_ratio_model"] = sum(
            row["without_ratio_model"] for row in index_counts["by_province"].values()
        )
        index_counts["curves"] = sum(
            row["curves"] for row in index_counts["by_province"].values()
        )
        for key in ("modelled", "no_model"):
            index_counts.pop(key, None)
    index_path.write_text(_canonical_json(index), encoding="utf-8")

    manifest_path = root / MANIFEST
    manifest = _load_json(manifest_path)
    manifest["v2"] = index["v2"]
    for record in manifest["generated"]:
        if record["path"] == "yield_curves/v2_bc.json":
            record["sha256"] = _sha256_file(v2_path)
            record["bytes"] = v2_path.stat().st_size
            record["curves"] = len(v2["curves"])
        elif record["path"] == "yield_curves/index.json":
            record["sha256"] = _sha256_file(index_path)
            record["bytes"] = index_path.stat().st_size
    manifest_path.write_text(_canonical_json(manifest), encoding="utf-8")

    checked = check_snapshot(snapshot_path)
    _require(checked["counts"]["verified_present"] == 4, "all four verified curves must pass")
    return checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    root = args.repo.resolve()
    snapshot = check_snapshot(root / SNAPSHOT) if args.check else write_snapshot(root)
    print(json.dumps({
        "snapshot": SNAPSHOT.as_posix(),
        "snapshot_sha256": snapshot["snapshot_sha256"],
        "counts": snapshot["counts"],
        "verified": snapshot["verified_uids"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
