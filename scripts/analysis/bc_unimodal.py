"""Pre-registered unimodal local fallback for the v4.16 BC review curves.

The target set is frozen in ``config/bc_local_unimodal.json``: the 44 hard-gate
review curves and the 34 heldout_bias review curves from the v4.16 status.  The
fit uses the same tile/BEC/species or group PSP points and ten-year bin medians
as the rotation-weighted casebook.  It is gated with the unchanged
``curve_quality_gate.evaluate`` and ``level_metrics`` thresholds, and an
older-half held-out test (median |log| <= 0.35) is required before a curve can
be promoted.

Outputs are diagnostic inputs for the frozen BC snapshot exporter.  No WS4,
OSeCAN, chain, or data-submodule state is changed.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.analysis import bc_casebook as casebook
from scripts.analysis import bc_rotation_weighted as rotation
from scripts.analysis import unimodal_fit
from workflows.ui import curve_quality_gate as gate
from workflows.ui.export_v2_casebook_snapshot import _anchor_quality

REPO_ROOT = casebook.REPO_ROOT
OUT = REPO_ROOT / "tmp" / "bc_casebook"
CONFIG_PATH = REPO_ROOT / "config" / "bc_local_unimodal.json"
ROTATION_CASEBOOK = OUT / "rotation_weighted_casebook.csv"
VDYP_CASEBOOK = OUT / "vdyp_prior_casebook.csv"
PSP_PAYLOAD = REPO_ROOT / "ui/public/data/yield_curves/psp_bc.json"
SANE_PAYLOAD = REPO_ROOT / "ui/public/data/yield_curves/sane_bc.json"
AGES = unimodal_fit.AGES
METHOD = "local_unimodal"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError("bc_unimodal: " + message)


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    _require(payload.get("method") == "bc_local_unimodal", "unexpected fallback method")
    _require(payload.get("fit") == "unimodal_pchip", "unexpected fallback fit")
    targets = payload.get("targets") or {}
    hard = [int(value) for value in targets.get("hard_gate_review") or []]
    held = [int(value) for value in targets.get("heldout_review") or []]
    _require(len(hard) == 44, f"expected 44 hard-gate targets, got {len(hard)}")
    _require(len(held) == 34, f"expected 34 held-out targets, got {len(held)}")
    _require(not set(hard) & set(held), "hard-gate and held-out target sets overlap")
    _require(len(set(hard) | set(held)) == 78, "target union must contain 78 distinct curves")
    payload["hard_gate_review"] = hard
    payload["heldout_review"] = held
    return payload


def _load_psp() -> pd.DataFrame:
    points = pd.DataFrame(json.loads(PSP_PAYLOAD.read_text(encoding="utf-8"))["points"])
    points["age"] = pd.to_numeric(points["age"], errors="coerce")
    points["volume_wsV"] = pd.to_numeric(points["volume_wsV"], errors="coerce")
    return points


def _load_anchors() -> list[dict[str, Any]]:
    return json.loads(SANE_PAYLOAD.read_text(encoding="utf-8"))["anchors"]


def _gate_row(row: Mapping[str, Any]) -> dict[str, str]:
    return {key: "" if value is None else str(value) for key, value in row.items()}


def _local_points(
    psp: pd.DataFrame,
    row: Mapping[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    zone = casebook.bec_zone(row["bec"])
    return rotation.local_points(
        psp,
        str(row["tile_id"]),
        zone,
        str(row["species_key"]),
        str(row["species_group"]),
        str(row["species_match_kind"]),
    )


def evaluate_target(
    uid: int,
    row: Mapping[str, Any],
    psp: pd.DataFrame,
    psp_points: list[dict[str, Any]],
    anchors: list[dict[str, Any]],
    vdyp_row: Mapping[str, Any] | None,
    config: Mapping[str, Any],
    source: str,
) -> tuple[dict[str, Any], np.ndarray | None]:
    zone = casebook.bec_zone(row["bec"])
    points, _ = _local_points(psp, row)
    bins = rotation.binned_medians(points)
    base: dict[str, Any] = {
        "curve_uid": uid,
        "source": source,
        "method": METHOD,
        "tile_id": str(row["tile_id"]),
        "species": str(row["species"]),
        "species_group": str(row["species_group"]),
        "species_key": str(row["species_key"]),
        "bec_zone": zone,
        "display_kind": "exact" if str(row["species_match_kind"]) == "species" else "group",
        "local_n": len(points),
        "local_bins": len(bins),
        "vdyp_prior_available": bool(vdyp_row and vdyp_row.get("vdyp_prior_available")),
        "vdyp_match_level": str(vdyp_row.get("vdyp_match_level") or "") if vdyp_row else "",
    }
    if len(points) < int(config["min_local_n"]):
        return {
            **base,
            "unimodal_status": "insufficient_local_n",
            "unimodal_gate_pass": False,
            "unimodal_promote": False,
            "unimodal_reason": "insufficient_local_n",
            "unimodal_hard_failures": "insufficient_local_n",
        }, None
    if len(bins) < int(config["min_local_bins"]):
        return {
            **base,
            "unimodal_status": "insufficient_bins",
            "unimodal_gate_pass": False,
            "unimodal_promote": False,
            "unimodal_reason": "insufficient_bins",
            "unimodal_hard_failures": "insufficient_bins",
        }, None
    curve = unimodal_fit.unimodal_pchip(bins)
    if curve is None:
        return {
            **base,
            "unimodal_status": "fit_failed",
            "unimodal_gate_pass": False,
            "unimodal_promote": False,
            "unimodal_reason": "fit_failed",
            "unimodal_hard_failures": "fit_failed",
        }, None

    row_strings = _gate_row(row)
    row_strings.update(
        {
            "bec_zone": zone,
            "display_kind": base["display_kind"],
            "local_n": str(len(points)),
            "local_bins": str(len(bins)),
            "local_bec_share": str(row.get("local_bec_share", 1.0) or 1.0),
            "local_v100_observed": str(row.get("local_v100_observed", math.nan)),
            "cross_species": "False",
            "calibration_reason": str(row.get("calibration_reason") or ""),
        }
    )
    anchor_quality = _anchor_quality(row_strings, uid, anchors)
    level = gate.level_metrics(row_strings, curve.tolist(), psp_points)
    failures = gate.evaluate(row_strings, {"v2_potential": curve.tolist()}, anchor_quality, level)
    heldout = unimodal_fit.heldout_unimodal(bins)
    metrics = rotation.fit_metrics(curve)
    in_sample = unimodal_fit.median_abs_log_bias(curve, bins)
    reason = ""
    promote = False
    if failures:
        reason = "hard_gate:" + "+".join(failures)
    elif not math.isfinite(heldout) or heldout > float(config["heldout_max_abs_log"]):
        reason = "heldout_bias"
    elif source == "heldout_review" and not base["vdyp_prior_available"]:
        reason = "vdyp_prior_unavailable"
    else:
        promote = True
        reason = "local_unimodal_pass"
    return (
        {
            **base,
            "unimodal_status": "ok",
            "unimodal_gate_pass": not failures,
            "unimodal_promote": promote,
            "unimodal_reason": reason,
            "unimodal_hard_failures": "+".join(failures),
            "unimodal_heldout_median_abs_log": heldout,
            "unimodal_in_sample_median_abs_log": in_sample,
            "unimodal_level_status": level.get("status"),
            "unimodal_level_median_abs_log": level.get("median_abs_log"),
            "unimodal_level_iqr_share": level.get("iqr_share"),
            "unimodal_level_bins": level.get("bins"),
            "unimodal_anchor_quality": anchor_quality or "",
            "unimodal_v100": metrics["v100"],
            "unimodal_v200": metrics["v200"],
            "unimodal_peak": metrics["peak"],
            "unimodal_peak_age": metrics["peak_age"],
            "unimodal_cmai": metrics["cmai"],
            "unimodal_cmai_age": metrics["cmai_age"],
        },
        curve,
    )


def build_casebook(
    config: Mapping[str, Any] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    config = config or load_config()
    inputs = casebook.load_inputs()
    psp = inputs.psp
    psp_points = json.loads(PSP_PAYLOAD.read_text(encoding="utf-8"))["points"]
    anchors = _load_anchors()
    rotation_frame = pd.read_csv(ROTATION_CASEBOOK).set_index("curve_uid")
    vdyp_frame = pd.read_csv(VDYP_CASEBOOK).set_index("curve_uid") if VDYP_CASEBOOK.exists() else pd.DataFrame()

    rows: list[dict[str, Any]] = []
    curves_out: list[dict[str, Any]] = []
    for source_key, source_name in (("hard_gate_review", "hard_gate_review"), ("heldout_review", "heldout_review")):
        for uid in config[source_key]:
            _require(int(uid) in rotation_frame.index, f"target {uid} is missing from the rotation casebook")
            row = rotation_frame.loc[int(uid)].to_dict()
            vdyp_row = vdyp_frame.loc[int(uid)].to_dict() if int(uid) in vdyp_frame.index else None
            result, curve = evaluate_target(
                int(uid),
                row,
                psp,
                psp_points,
                anchors,
                vdyp_row,
                config,
                source_name,
            )
            rows.append(result)
            if curve is not None:
                for age, volume in zip(AGES, curve):
                    curves_out.append(
                        {
                            "curve_uid": int(uid),
                            "method": METHOD,
                            "age": int(age),
                            "volume": float(volume),
                        }
                    )
    frame = pd.DataFrame(rows).sort_values("curve_uid").reset_index(drop=True)
    curves = pd.DataFrame(curves_out)
    promoted = sorted(int(uid) for uid in frame.loc[frame["unimodal_promote"], "curve_uid"])
    failed = frame[~frame["unimodal_promote"]]
    reason_counts: dict[str, int] = {}
    for reason in failed["unimodal_reason"].fillna(""):
        reason_counts[str(reason)] = reason_counts.get(str(reason), 0) + 1
    summary = {
        "method": METHOD,
        "fit": "unimodal_pchip",
        "targets": len(frame),
        "hard_gate_targets": int((frame["source"] == "hard_gate_review").sum()),
        "heldout_targets": int((frame["source"] == "heldout_review").sum()),
        "promoted": len(promoted),
        "promoted_uids": promoted,
        "failed": int(len(failed)),
        "failed_by_reason": dict(sorted(reason_counts.items(), key=lambda item: (-item[1], item[0]))),
        "failed_uids": sorted(int(uid) for uid in failed["curve_uid"]),
        "by_source": {
            source: {
                "targets": int((frame["source"] == source).sum()),
                "promoted": int(((frame["source"] == source) & frame["unimodal_promote"]).sum()),
            }
            for source in ("hard_gate_review", "heldout_review")
        },
        "hard_gate_failures": {
            key: int(value)
            for key, value in Counter(
                failure
                for failures in frame["unimodal_hard_failures"].fillna("")
                for failure in str(failures).split("+")
                if failure
            ).most_common()
        },
    }
    return frame, curves, summary


def write_outputs(frame: pd.DataFrame, curves: pd.DataFrame, summary: Mapping[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT / "unimodal_casebook.csv", index=False)
    curves.to_csv(OUT / "unimodal_curves.csv", index=False)
    (OUT / "unimodal_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    frame, curves, summary = build_casebook()
    if args.write:
        write_outputs(frame, curves, summary)
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
