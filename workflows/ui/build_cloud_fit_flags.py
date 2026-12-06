"""Build the compact BC per-curve cloud-fit / BEC-match display flags.

The analysis in ``tmp/v2_cloud_fit/`` compares each modelled v2 curve with its
own tile x species PSP cloud. This builder does not change the v2 model. It
turns the analysis table into a small display payload so the portal can show
``BEC match``, ``species match`` and ``tile fit`` without hard-coded curves.

Usage::

    .venv/bin/python workflows/ui/build_cloud_fit_flags.py
    .venv/bin/python workflows/ui/build_cloud_fit_flags.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SCHEMA_VERSION = "yield-curves/cloud-fit/1"
ARTIFACT = "ui_yield_curves_cloud_fit_bc_v1"
FILE_NAME = "cloud_fit_bc.json"
AGES = (1, 200)
GOOD_ABS_BIAS = 0.20
GOOD_IN_IQR = 0.60
MIXED_ABS_BIAS = 0.35
MIXED_IN_IQR = 0.25
MATURE_WORST_RATIO_HIGH = 2.0
MATURE_WORST_RATIO_LOW = 0.5
MATURE_BANDS = {"mature_101_160", "old_>160"}

BC_GROUP_TO_PSP = {
    "conifer_mixed": ["conifer_mixed"],
    "spruce_fir": ["spruce", "fir"],
    "pine": ["pine"],
    "larch": ["larch"],
    "deciduous": ["deciduous"],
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
GROUP_CODES = {"BROADLEAF", "CONIFEROUS"}


class CloudFitBuildError(SystemExit):
    """Raised when the cloud-fit inputs break the display contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CloudFitBuildError("build_cloud_fit_flags: " + message)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ) + "\n"


def _input_path(root: Path, relative: str) -> Path:
    for base in (root, root.parent):
        candidate = base / relative
        if candidate.is_file():
            return candidate
    raise CloudFitBuildError(
        "build_cloud_fit_flags: missing input " + relative + " (checked repo and parent tmp/)"
    )


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _quality_bucket(share: float) -> str:
    if share >= 0.8:
        return "high"
    if share >= 0.5:
        return "mixed"
    return "low"


def _tile_fit(primary: pd.DataFrame) -> tuple[str, dict[str, Any]]:
    if primary.empty:
        return "not_assessed", {
            "reason": "insufficient PSP visits for the primary comparison",
            "n_bins": 0,
            "n_points": 0,
        }
    absolute = np.abs(primary["v2_potential_log_bias"].to_numpy(dtype=float))
    mature = primary[primary["age_band"].isin(MATURE_BANDS)]
    ratios = mature["v2_potential_ratio"].to_numpy(dtype=float)
    worst = bool(
        len(ratios)
        and (
            np.any(ratios > MATURE_WORST_RATIO_HIGH)
            or np.any(ratios < MATURE_WORST_RATIO_LOW)
        )
    )
    median_abs = float(np.median(absolute))
    in_iqr = float(primary["v2_potential_in_iqr"].astype(bool).mean())
    if worst:
        grade = "poor"
        reason = "v2 is >2x or <0.5x the tile median at mature ages"
    elif median_abs <= GOOD_ABS_BIAS and in_iqr >= GOOD_IN_IQR:
        grade = "good"
        reason = "median |log bias| <= 0.20 and >=60% of bins inside the PSP IQR"
    elif median_abs <= MIXED_ABS_BIAS and in_iqr >= MIXED_IN_IQR:
        grade = "mixed"
        reason = "intermediate bias or IQR coverage"
    else:
        grade = "poor"
        reason = "median |log bias| > 0.35 or <25% of bins inside the PSP IQR"
    return grade, {
        "reason": reason,
        "n_bins": int(len(primary)),
        "n_points": int(primary["n_points"].sum()),
        "median_abs_log_bias": round(median_abs, 4),
        "median_log_bias": round(float(np.median(primary["v2_potential_log_bias"])), 4),
        "in_iqr_share": round(in_iqr, 4),
        "mature_worst_case": worst,
        "mature_ratio_max": round(float(np.max(ratios)), 4) if len(ratios) else None,
        "mature_ratio_min": round(float(np.min(ratios)), 4) if len(ratios) else None,
        "age_min": int(primary["age_center"].min()),
        "age_max": int(primary["age_center"].max()),
    }


def _bec_match(rows: pd.DataFrame) -> tuple[str, float, dict[str, Any]]:
    if rows.empty:
        return "not_assessed", 0.0, {"n_points": 0, "n_bins": 0}
    usable = rows[rows["n_points"] > 0].copy()
    if usable.empty:
        return "not_assessed", 0.0, {"n_points": 0, "n_bins": 0}
    weights = usable["n_points"].to_numpy(dtype=float)
    shares = usable["bec_match_share_bin"].to_numpy(dtype=float)
    share = float(np.average(shares, weights=weights))
    return _quality_bucket(share), round(share, 4), {
        "n_points": int(weights.sum()),
        "n_bins": int(len(usable)),
    }


def _species_match(rows: pd.DataFrame, v2_species: str) -> str:
    if not rows.empty:
        match_types = set(rows["match_type"].astype(str))
        if "exact" in match_types:
            return "exact"
        return "group"
    return "group" if v2_species in GROUP_CODES else ("exact" if v2_species in BC_SPECIES_TO_PSP else "group")


def _record(
    curve_uid: int,
    meta: dict[str, Any],
    v2_curve: dict[str, Any],
    portal_rows: pd.DataFrame,
    fit_rows: pd.DataFrame,
) -> dict[str, Any]:
    v2_group = str(v2_curve.get("group") or "")
    v2_species = str(v2_curve.get("species") or "")
    index_group = str(meta.get("species_group") or "")
    index_species = str(meta.get("species") or "")
    psp_groups = BC_GROUP_TO_PSP.get(v2_group, [])
    psp_species = BC_SPECIES_TO_PSP.get(v2_species)
    species_match = _species_match(fit_rows, v2_species)
    primary = fit_rows[fit_rows["v2_primary"].map(_bool)] if not fit_rows.empty else fit_rows
    tile_grade, tile_detail = _tile_fit(primary)
    bec_rows = primary if not primary.empty else fit_rows
    bec_grade, bec_share, bec_detail = _bec_match(bec_rows)
    matched = {
        "curve_uid": curve_uid,
        "tile_id": str(meta.get("tile_id") or ""),
        "index_group": index_group,
        "index_species": index_species,
        "v2_group": v2_group,
        "v2_species": v2_species,
        "group_agrees": index_group == v2_group,
        "group_mismatch": index_group != v2_group,
        "psp_groups": psp_groups,
        "psp_species": psp_species,
        "psp_selection": "v2_species_exact" if psp_species else "v2_group",
        "species_match": species_match,
        "bec_match": bec_grade,
        "bec_match_share": bec_share,
        "bec_detail": bec_detail,
        "tile_fit": tile_grade,
        "tile_fit_detail": tile_detail,
        "poor_flag": tile_grade == "poor",
        "cloud_assessed": not primary.empty,
        "cloud_rows": int(len(fit_rows)),
        "portal_rows": int(len(portal_rows)),
        "portal_selection": (
            str(portal_rows.iloc[0]["selection"]) if len(portal_rows) else ""
        ),
    }
    return matched


def build_payload(root: Path, out_dir: Path) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    index = json.loads((out_dir / "index.json").read_text(encoding="utf-8"))
    v2 = json.loads((out_dir / "v2_bc.json").read_text(encoding="utf-8"))
    portal = pd.read_csv(_input_path(root, "tmp/v2_cloud_fit/cloud_fit_portal.csv"))
    fits = pd.read_csv(_input_path(root, "tmp/v2_cloud_fit/cloud_fit.csv"))
    _require(portal["curve_uid"].nunique() == 116, "cloud-fit portal curve count changed")
    _require(portal.groupby("curve_uid").group_agrees.first().eq(False).sum() == 38, "group-mismatch curve count changed")

    meta_by_uid = {
        int(curve["curve_uid"]): curve
        for curve in index["curves"]
        if curve.get("province") == "BC"
    }
    records: dict[str, dict[str, Any]] = {}
    for uid, group in portal.groupby("curve_uid", sort=True):
        curve_uid = int(uid)
        _require(curve_uid in meta_by_uid, f"portal curve {curve_uid} is missing from the index")
        v2_curve = v2["curves"].get(str(curve_uid))
        _require(v2_curve is not None, f"portal curve {curve_uid} is missing from v2")
        fit_rows = fits[fits["curve_uid"] == curve_uid]
        records[str(curve_uid)] = _record(
            curve_uid, meta_by_uid[curve_uid], v2_curve, group, fit_rows
        )

    tile_counts = Counter(record["tile_fit"] for record in records.values())
    bec_counts = Counter(record["bec_match"] for record in records.values())
    species_counts = Counter(record["species_match"] for record in records.values())
    mismatch = [record for record in records.values() if record["group_mismatch"]]
    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "province": "BC",
        "province_label": "British Columbia",
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "source": "tmp/v2_cloud_fit/cloud_fit.csv + cloud_fit_portal.csv",
        "ages": list(AGES),
        "count": len(records),
        "metadata": {
            "status": "display diagnostic only; the v2 model was not changed",
            "not_a_model_change": True,
            "thresholds": {
                "bec_high_share": 0.8,
                "bec_mixed_share": 0.5,
                "tile_good_median_abs_log_bias": GOOD_ABS_BIAS,
                "tile_good_in_iqr_share": GOOD_IN_IQR,
                "tile_mixed_median_abs_log_bias": MIXED_ABS_BIAS,
                "tile_mixed_in_iqr_share": MIXED_IN_IQR,
                "mature_worst_ratio_high": MATURE_WORST_RATIO_HIGH,
                "mature_worst_ratio_low": MATURE_WORST_RATIO_LOW,
            },
            "psp_selection_note": (
                "PSP points are filtered by the v2 model group/species first; the "
                "index species_group is only a fallback. The tile-fit flag is not a "
                "model-fit verdict and does not change v2."
            ),
            "counts": {
                "curves": len(records),
                "assessed": sum(record["cloud_assessed"] for record in records.values()),
                "group_mismatch": len(mismatch),
                "tile_fit": dict(sorted(tile_counts.items())),
                "bec_match": dict(sorted(bec_counts.items())),
                "species_match": dict(sorted(species_counts.items())),
                "poor": sum(record["poor_flag"] for record in records.values()),
            },
        },
        "curves": dict(sorted(records.items(), key=lambda item: int(item[0]))),
    }
    return payload


def write_bundle(root: Path, out_dir: Path) -> dict[str, Any]:
    payload = build_payload(root, out_dir)
    text = _dump_json(payload)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / FILE_NAME).write_text(text, encoding="utf-8")
    return {
        "path": f"yield_curves/{FILE_NAME}",
        "count": payload["count"],
        "sha256": _sha256(text.encode("utf-8")),
        "counts": payload["metadata"]["counts"],
    }


def check_bundle(root: Path, out_dir: Path) -> dict[str, Any]:
    fresh = build_payload(root.resolve(), out_dir.resolve())
    path = out_dir.resolve() / FILE_NAME
    _require(path.is_file(), f"missing committed cloud-fit payload: {path}")
    committed = json.loads(path.read_text(encoding="utf-8"))
    committed_core = {key: value for key, value in committed.items() if key != "generated_utc"}
    fresh_core = {key: value for key, value in fresh.items() if key != "generated_utc"}
    _require(committed_core == fresh_core, "cloud-fit payload is stale versus its sources")
    return {
        "ok": True,
        "count": fresh["count"],
        "counts": fresh["metadata"]["counts"],
        "sha256": _sha256(path.read_bytes()),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--check", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_dir = args.out or (args.root / "ui/public/data/yield_curves")
    if args.check:
        print(json.dumps(check_bundle(args.root, out_dir), indent=2))
        return 0
    print(json.dumps(write_bundle(args.root, out_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
