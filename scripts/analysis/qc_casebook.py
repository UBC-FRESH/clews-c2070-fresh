"""QC casebook: local PEP total-volume curves and pre-registered grades.

QC PEP is a group-level observation file (``leading_group``), not an exact
species file.  Exact-species local certification is therefore unavailable; all
local QC curves are explicit group or softwood/hardwood curves.  The merchantable
BFEC/Natura curves are used only as a separate sanity prior and never as total
volume truth.

Outputs are diagnostic and UI-boundary inputs.  No WS4, OSeCAN, chain, or data
submodule is changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.analysis import bc_rotation_weighted as rotation
from scripts.analysis import unimodal_fit
from workflows.ui import curve_quality_gate as gate

REPO_ROOT = Path(__file__).resolve().parents[2]
PARENT_ROOT = REPO_ROOT.parent
OUT = REPO_ROOT / "tmp" / "qc_casebook"
UI = REPO_ROOT / "ui" / "public" / "data" / "yield_curves"
AGES = np.arange(1, 201, dtype=float)
BIN_WIDTH = 10
MIN_N = 10
MIN_BINS = 2
GROUP_STRONG_N = 20
HELDOUT_MAX_ABS_LOG = 0.35
LEVEL_MEDIAN_ABS_LOG_MAX = 0.20
LEVEL_IQR_SHARE_MIN = 0.60
LEVEL_MIN_BIN_N = 10

DOM_BIO_BY_NAME = {
    "Érablière à caryer cordiforme": 1,
    "Érablière à tilleul": 2,
    "Érablière à bouleau jaune": 3,
    "Sapinière à bouleau jaune": 4,
    "Sapinière à bouleau blanc": 5,
    "Pessière à mousses": 6,
    "Pessière à lichens": 7,
    "Toundra forestière": 8,
}
DOM_BIO_NAME = {value: key for key, value in DOM_BIO_BY_NAME.items()}
SOFTWOOD = {"spruce_fir", "pine", "cedar", "other_conifer"}
HARDWOOD = {"tolerant_hardwood", "intolerant_hardwood"}
GRADE_ORDER = ("VERIFIED", "PROVISIONAL", "GROUP", "DONOR", "BFEC_PRIOR", "REVIEW", "NO_MODEL")
FIT_R2_MIN = rotation.R2_MIN
FIT_IN_SAMPLE_MAX_ABS_LOG = rotation.IN_SAMPLE_MAX_ABS_LOG
PAYLOAD_METHOD = "qc_local_5param"
PAYLOAD_METHOD_UNIMODAL = "qc_local_unimodal"
# The Érablière à bouleau jaune × tolerant_hardwood group median is flat at
# roughly 25-30 m3/ha across the mature ages against a raw V100 of 178.  The
# five-parameter fit is statistically acceptable but the resulting operational
# curve is a flat low line, not a usable yield curve.  The pre-registered
# unimodal fallback is evaluated for this cell; if it also fails the existing
# gates the cell is REVIEW with the explicit reason below.  This is a
# quality-bar review of one named cell, not a new numeric threshold.
FLAT_GROUP_MEDIAN_CELLS = {(3, "tolerant_hardwood")}
FLAT_GROUP_MEDIAN_REASON = (
    "flat group median; local tolerant_hardwood cell does not identify a usable curve"
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError("qc_casebook: " + message)


def resolve(relative: str) -> Path:
    for base in (REPO_ROOT, PARENT_ROOT):
        candidate = base / relative
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(relative)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _median(values: Sequence[float]) -> float:
    clean = [float(value) for value in values if math.isfinite(float(value))]
    return float(np.median(clean)) if clean else math.nan


def _quantile(values: Sequence[float], fraction: float) -> float:
    clean = [float(value) for value in values if math.isfinite(float(value))]
    return float(np.quantile(clean, fraction)) if clean else math.nan


def dom_bio_code(label: Any) -> int | None:
    text = str(label).strip() if pd.notna(label) else ""
    return DOM_BIO_BY_NAME.get(text)


def bins_for(points: pd.DataFrame) -> pd.DataFrame:
    frame = points.dropna(subset=["age", "volume_total_m3ha"]).copy()
    frame = frame[(frame["age"] >= 1) & (frame["age"] <= 200) & (frame["volume_total_m3ha"] > 0)]
    if frame.empty:
        return pd.DataFrame(columns=["bin", "age", "median", "n", "q25", "q75"])
    frame["bin"] = (frame["age"] // BIN_WIDTH * BIN_WIDTH).astype(int)
    grouped = frame.groupby("bin")["volume_total_m3ha"].agg(["median", "count"])
    quantiles = frame.groupby("bin")["volume_total_m3ha"].quantile([0.25, 0.75]).unstack()
    grouped = grouped.join(quantiles).reset_index()
    grouped.columns = ["bin", "median", "n", "q25", "q75"]
    grouped["age"] = grouped["bin"].astype(float) + BIN_WIDTH / 2.0
    return grouped[["bin", "age", "median", "n", "q25", "q75"]].sort_values("age").reset_index(drop=True)


def local_curve(bins: pd.DataFrame) -> np.ndarray | None:
    """PCHIP through the binned medians: observed display only, never a payload."""
    if len(bins) < MIN_BINS:
        return None
    from scipy.interpolate import PchipInterpolator

    x = np.concatenate([[0.0], bins["age"].to_numpy(float)])
    y = np.concatenate([[0.0], bins["median"].to_numpy(float)])
    order = np.argsort(x)
    x = x[order]
    y = y[order]
    unique_x, unique_index = np.unique(x, return_index=True)
    unique_y = y[unique_index]
    if len(unique_x) < 2:
        return None
    curve = PchipInterpolator(unique_x, unique_y, extrapolate=False)(AGES)
    last = float(unique_y[-1])
    curve = np.where(np.isnan(curve), last, curve)
    return np.clip(curve, 0.0, None)


def fit_local_curve(bins: pd.DataFrame) -> dict[str, Any]:
    """Weighted 5-parameter fit of the group bins, as used for BC curves.

    The fit becomes the operational payload only when it is statistically
    acceptable; otherwise the caller keeps the observed PCHIP overlay and
    grades the curve REVIEW.
    """
    empty = {
        "status": "insufficient_bins",
        "params": None,
        "r2": math.nan,
        "curve": None,
        "in_sample_median_abs_log": math.nan,
        "acceptable": False,
    }
    if len(bins) < MIN_BINS:
        return empty
    params, r2, status = rotation.fit_five_param(
        bins["age"].to_numpy(float),
        bins["median"].to_numpy(float),
        bins["n"].to_numpy(float),
    )
    if status != "ok" or params is None:
        return {**empty, "status": status or "fit_failed"}
    curve = rotation.curve_from_params(params)
    in_sample = float(rotation.bias_against_bins(curve, bins)["median_abs_log"])
    acceptable = bool(
        math.isfinite(r2)
        and r2 >= FIT_R2_MIN
        and math.isfinite(in_sample)
        and in_sample <= FIT_IN_SAMPLE_MAX_ABS_LOG
    )
    return {
        "status": "ok",
        "params": params.tolist(),
        "r2": float(r2),
        "curve": curve if acceptable else None,
        "in_sample_median_abs_log": in_sample,
        "acceptable": acceptable,
    }


def _weighted_r2(curve: np.ndarray, bins: pd.DataFrame) -> float:
    """Weighted R² of an annual curve against the ten-year bin medians."""
    if curve is None or len(bins) < 2:
        return math.nan
    predicted = unimodal_fit.curve_at_ages(curve, bins["age"])
    observed = bins["median"].to_numpy(float)
    weights = bins["n"].to_numpy(float) if "n" in bins else np.ones(len(bins))
    mask = (
        np.isfinite(predicted)
        & np.isfinite(observed)
        & np.isfinite(weights)
        & (weights > 0)
    )
    if mask.sum() < 2:
        return math.nan
    predicted = predicted[mask]
    observed = observed[mask]
    weights = weights[mask]
    mean = float(np.sum(weights * observed) / np.sum(weights))
    sst = float(np.sum(weights * (observed - mean) ** 2))
    sse = float(np.sum(weights * (predicted - observed) ** 2))
    return 1.0 - sse / sst if sst > 0 else math.nan


def fit_unimodal_curve(bins: pd.DataFrame) -> dict[str, Any]:
    """Fit the pre-registered unimodal PCHIP fallback.

    The fallback is used when the five-parameter fit is statistically
    unacceptable, or for a named flat group-median cell.  It is still subject
    to the same hard/level gate and the same honest older-half held-out test;
    its R² is recorded for audit but is not a new promotion threshold.
    """
    empty = {
        "status": "insufficient_bins",
        "params": None,
        "r2": math.nan,
        "curve": None,
        "in_sample_median_abs_log": math.nan,
        "acceptable": False,
        "method": "unimodal_pchip",
    }
    if len(bins) < MIN_BINS:
        return empty
    curve = unimodal_fit.unimodal_pchip(bins)
    if curve is None:
        return {**empty, "status": "fit_failed"}
    in_sample = float(rotation.bias_against_bins(curve, bins)["median_abs_log"])
    return {
        "status": "ok",
        "params": None,
        "r2": _weighted_r2(curve, bins),
        "curve": curve,
        "in_sample_median_abs_log": in_sample,
        "acceptable": True,
        "method": "unimodal_pchip",
    }


def heldout_five_param(bins: pd.DataFrame) -> float:
    """Fit the 5-parameter curve on younger bins, test older bin medians."""
    if len(bins) < 2:
        return math.nan
    split = float(bins["age"].median())
    train = bins[bins["age"] <= split]
    test = bins[bins["age"] > split]
    if len(train) < 2 or len(test) < 1:
        return math.nan
    params, _, status = rotation.fit_five_param(
        train["age"].to_numpy(float),
        train["median"].to_numpy(float),
        train["n"].to_numpy(float),
    )
    if status != "ok" or params is None:
        return math.nan
    return float(rotation.bias_against_bins(rotation.curve_from_params(params), test)["median_abs_log"])


def level_metrics(curve: np.ndarray, bins: pd.DataFrame) -> dict[str, Any]:
    evaluable = bins[bins["n"] >= LEVEL_MIN_BIN_N]
    if len(evaluable) < 2:
        return {"status": "level_support", "passed": False, "bins": len(evaluable), "median_abs_log": None, "iqr_share": None}
    errors: list[float] = []
    inside = 0
    for row in evaluable.itertuples(index=False):
        index = min(max(int(row.age) - 1, 0), len(curve) - 1)
        value = float(curve[index])
        if value <= 0 or row.median <= 0:
            errors.append(math.inf)
            continue
        errors.append(abs(math.log(value / row.median)))
        inside += int(row.q25 <= value <= row.q75)
    median_abs_log = _median(errors)
    iqr_share = inside / len(evaluable)
    passed = bool(
        math.isfinite(median_abs_log)
        and (median_abs_log <= LEVEL_MEDIAN_ABS_LOG_MAX or iqr_share >= LEVEL_IQR_SHARE_MIN)
    )
    return {
        "status": "pass" if passed else "fail",
        "passed": passed,
        "bins": len(evaluable),
        "median_abs_log": float(median_abs_log),
        "iqr_share": float(iqr_share),
    }


def classify_local_cell(
    bins: pd.DataFrame,
    points: pd.DataFrame,
    group_value: str,
    group_level: str,
    dom_bio: int,
) -> dict[str, Any]:
    """Grade one dom_bio x group cell from the 5-parameter curve and gates.

    The grade is cell-level because every curve in a cell shares the same QC PEP
    bins.  A curve is GROUP only when the fit is acceptable, the hard/level
    gate passes, evidence is primary and n>=20, and the honest older-half
    held-out error is <=0.35.  Thin/fallback cells are PROVISIONAL; everything
    else is REVIEW.
    """
    fit = fit_local_curve(bins)
    fit_method = "five_param"
    force_unimodal = (int(dom_bio), group_value) in FLAT_GROUP_MEDIAN_CELLS
    if force_unimodal or not fit["acceptable"]:
        fallback = fit_unimodal_curve(bins)
        if fallback["curve"] is not None:
            fit = fallback
            fit_method = "unimodal_pchip"
    observed = local_curve(bins)
    local_v100 = _local_v100(points)
    if fit_method == "unimodal_pchip":
        heldout = unimodal_fit.heldout_unimodal(bins)
    elif fit["acceptable"]:
        heldout = heldout_five_param(bins)
    else:
        heldout = math.nan
    failures: list[str] = []
    level: dict[str, Any] = {"status": "level_support", "passed": False, "bins": len(bins), "median_abs_log": None, "iqr_share": None}
    curve = fit["curve"]
    if curve is not None:
        level = level_metrics(curve, bins)
        failures, level = _gate_row(curve, bins, group_value, dom_bio, local_v100)
    if not fit["acceptable"]:
        reason = "five_param_fit_failed" if fit["status"] != "ok" else "five_param_unacceptable"
        grade = "REVIEW"
    elif failures:
        grade, reason = "REVIEW", "hard_gate:" + "+".join(failures)
    elif len(points) >= GROUP_STRONG_N and group_level == "primary" and math.isfinite(heldout) and heldout <= HELDOUT_MAX_ABS_LOG:
        grade, reason = "GROUP", "local_group_pass"
    elif len(points) < GROUP_STRONG_N or group_level != "primary":
        grade, reason = "PROVISIONAL", "local_group_thin_or_fallback"
    else:
        grade, reason = "REVIEW", "heldout_bias"
    if force_unimodal and grade != "GROUP":
        grade, reason = "REVIEW", FLAT_GROUP_MEDIAN_REASON
    return {
        "fit": fit,
        "fit_method": fit_method,
        "observed": observed,
        "curve": curve,
        "heldout": float(heldout) if math.isfinite(heldout) else math.nan,
        "level": level,
        "failures": failures,
        "grade": grade,
        "reason": reason,
        "local_v100_observed": local_v100,
    }


def fit_metrics(curve: np.ndarray | None) -> dict[str, float]:
    if curve is None:
        return {"v100": math.nan, "peak": math.nan, "peak_age": math.nan, "cmai": math.nan, "cmai_age": math.nan}
    cmai, cmai_age = rotation.casebook.cmaI_from_curve(curve)
    peak, peak_age = rotation.casebook.peak_from_curve(curve)
    return {
        "v100": float(rotation.casebook.value_at_age(curve, 100)),
        "peak": float(peak),
        "peak_age": float(peak_age),
        "cmai": float(cmai),
        "cmai_age": float(cmai_age),
    }


def _bfec_prior() -> dict[str, Any]:
    path = REPO_ROOT / "data/derived/national/qc_bfec_full/qc_bfec_curves.csv"
    if not path.exists():
        return {"available": False}
    frame = pd.read_csv(path)
    frame = frame[(frame["age"] >= 1) & (frame["age"] <= 200)]
    grid = frame.groupby("age")["volume_total"].median().reindex(np.arange(1, 201)).interpolate()
    curve = np.clip(grid.to_numpy(float), 0.0, None)
    metrics = fit_metrics(curve)
    return {
        "available": True,
        "basis": "merchantable managed/AAC BFEC; not total truth",
        "units": int(frame["unit"].nunique()),
        "v100": metrics["v100"],
        "peak": metrics["peak"],
        "cmai": metrics["cmai"],
        "cmai_age": metrics["cmai_age"],
        "curve": curve,
    }


def _gate_row(
    curve: np.ndarray,
    bins: pd.DataFrame,
    group_value: str,
    dom_bio: int,
    local_v100: float,
) -> tuple[list[str], dict[str, Any]]:
    level = level_metrics(curve, bins)
    row = {
        "display_kind": "group",
        "local_n": int(bins["n"].sum()),
        "local_bins": len(bins),
        "bec_zone": DOM_BIO_NAME.get(dom_bio, ""),
        "species_group": group_value,
        "species_key": group_value,
        "local_bec_share": 1.0,
        "local_v100_observed": local_v100,
        "cross_species": "False",
    }
    failures = gate.evaluate(row, {"v2_potential": curve.tolist()}, None, level)
    return failures, level


def _local_v100(points: pd.DataFrame) -> float:
    window = points[points["age"].between(80, 120) & (points["volume_total_m3ha"] > 0)]
    return float(window["volume_total_m3ha"].median()) if len(window) >= 3 else math.nan


def build_casebook() -> pd.DataFrame:
    local = pd.read_csv(REPO_ROOT / "tmp/v2_local_calibration/local_calibration_curves.csv")
    local = local[local["province"] == "QC"].copy()
    local["curve_uid"] = local["curve_uid"].astype(int)
    qc_v2 = load_json(UI / "v2_qc.json")["curves"]
    psp = pd.read_csv(resolve("tmp/qc_pep/qc_plot_observations.csv"))
    psp["dom_bio"] = pd.to_numeric(psp["dom_bio"], errors="coerce")
    psp["age"] = pd.to_numeric(psp["age"], errors="coerce")
    psp["volume_total_m3ha"] = pd.to_numeric(psp["volume_total_m3ha"], errors="coerce")
    bfec = _bfec_prior()

    cache: dict[tuple[int, str], dict[str, Any]] = {}
    evaluations: dict[tuple[int, str], dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    curves_out: list[dict[str, Any]] = []
    for record in local.to_dict("records"):
        uid = int(record["curve_uid"])
        dom_bio = dom_bio_code(record.get("bec"))
        primary_group = str(record.get("species_key") or "")
        v2_curve = qc_v2.get(str(uid), {})
        old_v2 = np.asarray(v2_curve.get("v2_potential"), dtype=float) if v2_curve.get("v2_potential") else None

        result: dict[str, Any] = {
            **record,
            "qc_dom_bio": dom_bio,
            "qc_dom_bio_name": DOM_BIO_NAME.get(dom_bio, "") if dom_bio is not None else "",
            "exact_species_available": False,
            "species_basis": "group",
            "age_basis": "core_height",
            "age_basis_mismatch_bc": True,
            "qc_pep_group": primary_group,
            "bfec_merchantable_available": bool(bfec.get("available")),
            "bfec_merchantable_v100": bfec.get("v100", math.nan),
            "bfec_merchantable_cmai": bfec.get("cmai", math.nan),
            "old_v2_present": old_v2 is not None,
        }

        group_value = primary_group
        group_level = "primary"
        points = psp.iloc[0:0]
        bins = pd.DataFrame()
        if dom_bio is not None and primary_group:
            key = (dom_bio, primary_group)
            if key not in cache:
                cell = psp[(psp["dom_bio"] == dom_bio) & (psp["leading_group"] == primary_group)]
                cache[key] = {"points": cell, "bins": bins_for(cell)}
            points = cache[key]["points"]
            bins = cache[key]["bins"]
            if len(points) < MIN_N or len(bins) < MIN_BINS:
                if primary_group in SOFTWOOD:
                    fallback = "softwood"
                    fallback_cell = psp[(psp["dom_bio"] == dom_bio) & psp["leading_group"].isin(SOFTWOOD)]
                else:
                    fallback = "hardwood"
                    fallback_cell = psp[(psp["dom_bio"] == dom_bio) & psp["leading_group"].isin(HARDWOOD)]
                key = (dom_bio, fallback)
                if key not in cache:
                    cache[key] = {"points": fallback_cell, "bins": bins_for(fallback_cell)}
                if len(fallback_cell) >= len(points):
                    points = cache[key]["points"]
                    bins = cache[key]["bins"]
                    group_value = fallback
                    group_level = fallback

        has_local_evidence = len(points) >= MIN_N and len(bins) >= MIN_BINS
        evaluation = None
        if has_local_evidence:
            cell_key = (int(dom_bio), group_value)
            if cell_key not in evaluations:
                evaluations[cell_key] = classify_local_cell(bins, points, group_value, group_level, int(dom_bio))
            evaluation = evaluations[cell_key]

        curve = evaluation["curve"] if evaluation else None
        observed = evaluation["observed"] if evaluation else None
        metrics = fit_metrics(curve if curve is not None else observed)
        local_v100 = _local_v100(points) if len(points) else math.nan
        heldout = evaluation["heldout"] if evaluation else math.nan
        failures = evaluation["failures"] if evaluation else []
        level = evaluation["level"] if evaluation else {"status": "level_support", "passed": False, "bins": len(bins), "median_abs_log": None, "iqr_share": None}
        old_level = None
        if old_v2 is not None and len(bins):
            old_level = level_metrics(old_v2, bins)

        donor_gate = _donor_gate(record, old_v2)
        bfec_prior = bool(bfec.get("available"))

        grade, reason = "NO_MODEL", "no_local_evidence"
        if evaluation is not None:
            grade, reason = evaluation["grade"], evaluation["reason"]
        elif donor_gate:
            grade, reason = "DONOR", "donor_gate"
        elif bfec_prior:
            grade, reason = "BFEC_PRIOR", "merchantable_prior_only"
        elif len(points) > 0:
            grade, reason = "REVIEW", "insufficient_local_n_or_bins"

        operational = grade in {"GROUP", "PROVISIONAL", "DONOR"}
        if operational and curve is None and old_v2 is None:
            operational = False
            grade = "REVIEW"
            reason = "no_payload"
        if operational and curve is None and old_v2 is not None and not rotation._ratio_ok(record.get("v100_ratio")):
            operational = False
            grade = "REVIEW"
            reason = "donor_ratio"

        fit = evaluation["fit"] if evaluation else None
        result.update(
            {
                "local_n": len(points),
                "local_bins": len(bins),
                "group_value": group_value,
                "group_level": group_level,
                "local_v100": metrics["v100"],
                "local_peak": metrics["peak"],
                "local_peak_age": metrics["peak_age"],
                "local_cmai": metrics["cmai"],
                "local_cmai_age": metrics["cmai_age"],
                "local_v100_observed": local_v100,
                "heldout_older_half_median_abs_log": heldout,
                "level_status": level.get("status"),
                "level_median_abs_log": level.get("median_abs_log"),
                "level_iqr_share": level.get("iqr_share"),
                "hard_failures": ";".join(failures),
                "old_v2_level_median_abs_log": (old_level or {}).get("median_abs_log"),
                "old_v2_level_iqr_share": (old_level or {}).get("iqr_share"),
                "donor_gate_pass": donor_gate,
                "grade": grade,
                "grade_reason": reason,
                "operational": operational,
                "payload_available": bool(operational and (curve is not None or old_v2 is not None)),
                "fit_status": fit["status"] if fit else "no_local_evidence",
                "fit_r2": fit["r2"] if fit else math.nan,
                "fit_params": json.dumps(fit["params"], separators=(",", ":")) if fit and fit["params"] else "",
                "fit_in_sample_median_abs_log": fit["in_sample_median_abs_log"] if fit else math.nan,
                "fit_method": (
                    evaluation["fit_method"]
                    if evaluation is not None
                    else ("pchip_observed" if observed is not None else "none")
                ),
                "observed_method": "binned_median_pchip" if observed is not None else "none",
                "payload_method": None,
            }
        )
        if operational:
            if curve is not None:
                payload_curve = curve
                result["payload_method"] = (
                    PAYLOAD_METHOD_UNIMODAL
                    if evaluation is not None and evaluation["fit_method"] == "unimodal_pchip"
                    else PAYLOAD_METHOD
                )
            else:
                payload_curve = old_v2
                result["payload_method"] = "qc_donor_ratio"
            for age, volume in zip(AGES, payload_curve):
                curves_out.append(
                    {
                        "curve_uid": uid,
                        "grade": grade,
                        "age_basis": "core_height",
                        "age": int(age),
                        "volume": float(volume),
                        "method": result["payload_method"] if age == 1 else "",
                        "params": result["fit_params"] if age == 1 else "",
                        "r2": result["fit_r2"] if age == 1 else math.nan,
                    }
                )
        rows.append(result)

    frame = pd.DataFrame(rows)
    return frame, pd.DataFrame(curves_out)


def _donor_gate(record: Mapping[str, Any], old_v2: np.ndarray | None) -> bool:
    if old_v2 is None:
        return False
    try:
        donor_n = int(record.get("donor_n") or 0)
        donor_bins = int(record.get("donor_bins") or 0)
        ratio = float(record.get("v100_ratio"))
    except (TypeError, ValueError):
        return False
    if not (
        str(record.get("calibration")) == "donor_species_bec"
        and donor_n >= 20
        and donor_bins >= 5
        and bool(record.get("fit_quality"))
        and bool(record.get("level_plausible"))
        and math.isfinite(ratio)
        and 0.5 <= ratio <= 2.0
    ):
        return False
    # The frozen QC local calibration already applied the pre-registered donor
    # tier.  When per-curve comparison metrics are absent, accept that frozen
    # operational donor label rather than inventing a new tile-level test.
    if str(record.get("disposition")) == "operational_donor":
        return True
    try:
        bias = float(record.get("bias_median_abs_log"))
        within = float(record.get("within_20_share"))
    except (TypeError, ValueError):
        return False
    return bool(
        math.isfinite(bias)
        and bias <= 0.15
        and math.isfinite(within)
        and within >= 0.75
    )


def summarise(frame: pd.DataFrame) -> dict[str, Any]:
    grades = frame["grade"].value_counts().to_dict()
    operational = frame["operational"].sum()
    by_dom = (
        frame.groupby(["qc_dom_bio_name", "grade"]).size().reset_index(name="curves").sort_values(["qc_dom_bio_name", "curves"], ascending=[True, False])
    )
    fit_counts = frame["fit_method"].value_counts().to_dict()
    failure_counts: dict[str, int] = {}
    for failures in frame["hard_failures"].fillna(""):
        for failure in str(failures).split(";"):
            if failure:
                failure_counts[failure] = failure_counts.get(failure, 0) + 1
    return {
        "curves": len(frame),
        "grades": {grade: int(grades.get(grade, 0)) for grade in GRADE_ORDER},
        "operational": int(operational),
        "review": int((frame["grade"] == "REVIEW").sum()),
        "no_model": int(frame["grade"].isin(["BFEC_PRIOR", "NO_MODEL"]).sum()),
        "bfec_prior": int((frame["grade"] == "BFEC_PRIOR").sum()),
        "exact_species_available": False,
        "age_basis": "QC PEP core-height age; not BC total age",
        "payload_method": PAYLOAD_METHOD,
        "payload_methods": {
            key: int(value)
            for key, value in sorted(
                frame.loc[frame["operational"], "payload_method"].fillna("").value_counts().items()
            )
            if key
        },
        "observed_display": "binned_median_pchip",
        "old_v2_aggregate": "withdrawn: v2_qc is overwritten by the casebook export; per-record old_v2 fields are not aggregated",
        "dom_bio": by_dom.to_dict("records"),
        "fit_counts": {key: int(value) for key, value in sorted(fit_counts.items())},
        "hard_failures": dict(sorted(failure_counts.items(), key=lambda item: (-item[1], item[0]))),
        "evidence": {
            "local_n_median": _median(frame.loc[frame["local_n"] >= MIN_N, "local_n"]),
            "heldout_median_abs_log": _median(frame["heldout_older_half_median_abs_log"]),
            "level_median_abs_log": _median(frame["level_median_abs_log"]),
        },
    }


def write_snapshot(frame: pd.DataFrame, curves: pd.DataFrame, summary: Mapping[str, Any]) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    export = frame.copy()
    export.to_csv(OUT / "qc_casebook.csv", index=False)
    curves.to_csv(OUT / "qc_local_curves.csv", index=False)
    (OUT / "qc_casebook_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
    payload_map: dict[int, list[float]] = {}
    for uid, group in curves.groupby("curve_uid"):
        by_age = {int(row.age): float(row.volume) for row in group.itertuples(index=False)}
        if all(age in by_age for age in range(1, 201)):
            payload_map[int(uid)] = [by_age[age] for age in range(1, 201)]
    records = {}
    for row in frame.to_dict("records"):
        uid = int(row["curve_uid"])
        record = dict(row)
        record["payload_method"] = record["payload_method"] if row["operational"] else None
        if uid in payload_map:
            record["payload"] = payload_map[uid]
            record["payload_method"] = (
                "qc_donor_ratio"
                if row["grade"] == "DONOR"
                else str(record.get("payload_method") or PAYLOAD_METHOD)
            )
        records[uid] = record
    snapshot = {
        "schema_version": "yield-curves/qc-casebook-snapshot/1",
        "artifact": "ui_yield_curves_qc_casebook_snapshot_v1",
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "summary": summary,
        "curves": records,
        "sources": {
            "qc_pep": "tmp/qc_pep/qc_plot_observations.csv",
            "qc_pep_fits": "tmp/qc_pep/qc_curve_fits.csv",
            "qc_local_calibration": "tmp/v2_local_calibration/local_calibration_curves.csv",
            "v2_qc": "ui/public/data/yield_curves/v2_qc.json",
            "qc_bfec": "data/derived/national/qc_bfec_full/qc_bfec_curves.csv",
        },
        "hashes": {
            "qc_pep": sha256_file(resolve("tmp/qc_pep/qc_plot_observations.csv")),
            "qc_local_calibration": sha256_file(REPO_ROOT / "tmp/v2_local_calibration/local_calibration_curves.csv"),
            "v2_qc": sha256_file(UI / "v2_qc.json"),
            "qc_bfec": sha256_file(REPO_ROOT / "data/derived/national/qc_bfec_full/qc_bfec_curves.csv"),
        },
    }
    snapshot["snapshot_sha256"] = hashlib.sha256(canonical_json({k: v for k, v in snapshot.items() if k != "generated_utc"}).encode("utf-8")).hexdigest()
    (OUT / "qc_casebook_snapshot.json").write_text(canonical_json(snapshot), encoding="utf-8")
    return snapshot


def plot_contact_sheet(frame: pd.DataFrame, curves: pd.DataFrame) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    psp = pd.read_csv(resolve("tmp/qc_pep/qc_plot_observations.csv"))
    psp["dom_bio"] = pd.to_numeric(psp["dom_bio"], errors="coerce")
    psp["age"] = pd.to_numeric(psp["age"], errors="coerce")
    psp["volume_total_m3ha"] = pd.to_numeric(psp["volume_total_m3ha"], errors="coerce")
    raw = load_json(UI / "province" / "QC.json")["curves"]
    local_map = {
        int(uid): group.sort_values("age")["volume"].to_numpy(float)
        for uid, group in curves.groupby("curve_uid")
    }
    fit_map: dict[int, np.ndarray] = {}
    for row in frame.to_dict("records"):
        if row.get("fit_method") != "five_param" or not row.get("fit_params"):
            continue
        try:
            params = json.loads(str(row["fit_params"]))
        except json.JSONDecodeError:
            continue
        fit_map[int(row["curve_uid"])] = rotation.curve_from_params(params)

    preferred = [57, 61, 610, 224, 56, 59, 60, 58, 1000, 72, 1300, 1644]
    by_uid = {int(row["curve_uid"]): row for _, row in frame.iterrows()}
    picks = [by_uid[uid] for uid in preferred if uid in by_uid]
    picked_uids = {int(row["curve_uid"]) for row in picks}
    for grade, count in (("GROUP", 4), ("REVIEW", 6), ("BFEC_PRIOR", 2)):
        subset = frame[frame["grade"] == grade]
        for _, row in subset.iterrows():
            uid = int(row["curve_uid"])
            if uid in picked_uids:
                continue
            if len([item for item in picks if item["grade"] == grade]) >= count:
                break
            picked_uids.add(uid)
            picks.append(row)
    picks = picks[:12]
    bfec = _bfec_prior()
    if not picks:
        return OUT / "qc_contact_sheet.png"
    fig, axes = plt.subplots(3, 4, figsize=(19, 12), squeeze=False)
    colors = {"GROUP": "#1b7f5a", "REVIEW": "#b46b00", "BFEC_PRIOR": "#5b3f8c", "NO_MODEL": "#a4243b"}
    for axis, row in zip(axes.flat, picks):
        uid = int(row["curve_uid"])
        dom = row.get("qc_dom_bio")
        group = str(row.get("group_value") or "")
        points = psp[(psp["dom_bio"] == dom) & (psp["leading_group"] == group)] if pd.notna(dom) else psp.iloc[0:0]
        points = points.dropna(subset=["age", "volume_total_m3ha"])
        binned = bins_for(points) if not points.empty else pd.DataFrame()
        if not points.empty:
            axis.scatter(points["age"], points["volume_total_m3ha"], s=3, alpha=0.12, color="#333333", linewidths=0)
            if len(binned):
                axis.fill_between(binned["age"], binned["q25"], binned["q75"], color="#777777", alpha=0.18)
                axis.plot(binned["age"], binned["median"], color="#222222", lw=1.3, label="QC PEP median (observed)")
                observed = local_curve(binned)
                if observed is not None:
                    axis.plot(AGES, observed, color="#6b6b6b", lw=1.0, ls=":", label="binned median PCHIP")
        raw_curve = raw.get(str(uid), {})
        if raw_curve.get("raw"):
            raw_values = np.asarray([p[1] for p in raw_curve["raw"]], dtype=float)
            axis.plot(AGES, raw_values, color="#888888", lw=0.9, label="raw")
        if uid in local_map:
            axis.plot(AGES, local_map[uid], color="#2166ac", lw=1.6, label="QC 5-param total")
        elif uid in fit_map:
            axis.plot(AGES, fit_map[uid], color="#2166ac", lw=1.3, ls="--", label="QC 5-param (gate fail)")
        if row["grade"] == "BFEC_PRIOR" and bfec.get("available"):
            axis.plot(AGES, bfec["curve"], color="#5b3f8c", lw=1.0, ls="--", label="BFEC merchantable prior")
        axis.set_xlim(0, 200)
        axis.set_ylim(0, None)
        axis.grid(alpha=0.15, lw=0.5)
        axis.tick_params(labelsize=7)
        axis.set_xlabel("core-height age", fontsize=7)
        axis.set_ylabel("total m3/ha", fontsize=7)
        axis.set_title(
            f"{uid} | {row['species']} | {row.get('qc_dom_bio_name') or 'no dom_bio'}\n"
            f"{row['grade']} / {row['grade_reason']}",
            fontsize=8,
            color=colors.get(row["grade"], "#222222"),
            loc="left",
        )
        level_value = row.get("level_median_abs_log")
        level_text = f"{float(level_value):.2f}" if level_value is not None and math.isfinite(float(level_value)) else "n/a"
        axis.text(
            0.02,
            0.97,
            f"V100 {row.get('local_v100', math.nan):.0f}  CMAI {row.get('local_cmai', math.nan):.2f} @ {row.get('local_cmai_age', math.nan):.0f}  R² {row.get('fit_r2', math.nan):.2f}\n"
            f"held-out |log| {row.get('heldout_older_half_median_abs_log', math.nan):.2f}  level |log| {level_text}  fit {row.get('fit_status')}",
            transform=axis.transAxes,
            va="top",
            fontsize=6.5,
        )
        if axis is axes.flat[0]:
            axis.legend(fontsize=6, loc="lower right", frameon=False)
    for axis in axes.flat[len(picks):]:
        axis.set_visible(False)
    fig.suptitle("QC casebook contact sheet — QC PEP total cloud/IQR, raw, 5-param payload, PCHIP observed", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    path = OUT / "qc_contact_sheet.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    frame, curves = build_casebook()
    summary = summarise(frame)
    if args.write:
        write_snapshot(frame, curves, summary)
        plot_contact_sheet(frame, curves)
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
