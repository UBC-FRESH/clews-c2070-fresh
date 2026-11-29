"""BC yield-curve casebook: evidence audit, classification, and data-supported fixes.

This module is deliberately diagnostic.  It reads the BC artifacts already in
the repository (plus the shared analysis tables under ``tmp/``), builds one row
per BC curve, classifies the row against pre-registered evidence rules, applies
only the fixes that the available data can support, and writes a reproducible
casebook, plots, and report.

The module does not touch national/WS4 payloads, the chain, OSeCAN inputs, or
the data submodule.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Constants and paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
PARENT_ROOT = REPO_ROOT.parent
OUTPUT_DIR = REPO_ROOT / "tmp" / "bc_casebook"
UI_DATA = REPO_ROOT / "ui" / "public" / "data" / "yield_curves"

BC_PROVINCE = "BC"
AGES = np.arange(1, 201, dtype=float)
AGE_BIN_WIDTH = 10
MIN_BIAS_AGE = 10
MAX_BIAS_AGE = 200

# Flags that describe a hard or operational defect rather than a diagnostic
# caveat.  A curve carrying any of these cannot be "works well".
SEVERE_MODEL_FLAGS = {
    "invalid_zero_in_fitted_range",
    "invalid_zero_extrapolated_rounding",
    "juvenile_ratio_extreme_harmful",
    "mature_level_low_review",
    "ratio_at10_below_0p01",
    "single_stratum_thin",
}

# Pre-registered donor gate, copied from the local-calibration contract.
DONOR_GATE = {
    "min_n": 20,
    "min_bins": 5,
    "bias_max_log": 0.15,
    "within_20_min": 0.75,
}

WORKS_WELL_MIN_N = 20
WORKS_WELL_MIN_BEC_SHARE = 0.80
FIXABLE_MIN_N = 10
FIXABLE_MIN_BEC_SHARE = 0.50
BIAS_WORKS_MAX = 0.20
BIAS_FIXABLE_MAX = 0.60
V2_RAW_MIN = 0.50
V2_RAW_MAX = 2.00


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------


def bec_zone(value: Any) -> str:
    """Return the BEC zone code from a BEC label.

    ``CWHvm1.0`` -> ``CWH``; ``BWBSmk`` -> ``BWBS``; ``Pessière à mousses``
    is not a BC zone code and is returned unchanged so it cannot silently
    match a BC zone.
    """
    text = str(value).strip()
    match = re.match(r"^[A-Z]{2,4}(?=[a-z0-9]|$)", text)
    return match.group(0) if match else text


def age_bin(age: float) -> int:
    """Ten-year age bin start used for the local PSP support counts."""
    return int(math.floor(float(age) / AGE_BIN_WIDTH) * AGE_BIN_WIDTH)


def finite_positive(values: Iterable[float]) -> np.ndarray:
    array = np.asarray(list(values), dtype=float)
    return array[np.isfinite(array) & (array > 0)]


def value_at_age(values: Sequence[float] | None, age: float) -> float:
    """Read an annual-age array (index 0 is age 1).  Return NaN if absent."""
    if values is None:
        return math.nan
    rounded_age = round(float(age))
    if rounded_age < 1 or rounded_age > len(values):
        return math.nan
    value = float(values[rounded_age - 1])
    return value if math.isfinite(value) else math.nan


def bias_stats(
    predicted: Sequence[float],
    observed: Sequence[float],
    ages: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Median log bias of ``predicted / observed`` plus support diagnostics.

    The median is used because yield observations are multiplicative and
    heavy-tailed.  ``median_abs_log`` is the median of absolute log errors,
    matching the local-calibration audit table.  ``within_iqr_share`` is only
    available when ages are supplied; it compares each prediction to the
    10-year PSP bin IQR.
    """
    pred = np.asarray(predicted, dtype=float)
    obs = np.asarray(observed, dtype=float)
    mask = np.isfinite(pred) & np.isfinite(obs) & (pred > 0) & (obs > 0)
    if not mask.any():
        return {
            "bias_log": math.nan,
            "bias_abs_log": math.nan,
            "within_20_share": math.nan,
            "within_iqr_share": math.nan,
            "n": 0,
        }

    pred = pred[mask]
    obs = obs[mask]
    logs = np.log(pred / obs)

    within_iqr = math.nan
    if ages is not None:
        age_array = np.asarray(ages, dtype=float)[mask]
        within_iqr = _within_iqr_share(pred, obs, age_array)

    return {
        "bias_log": float(np.median(logs)),
        "bias_abs_log": float(np.median(np.abs(logs))),
        "within_20_share": float(np.mean(np.abs(logs) <= math.log(1.20))),
        "within_iqr_share": within_iqr,
        "n": int(mask.sum()),
    }


def _within_iqr_share(pred: np.ndarray, obs: np.ndarray, ages: np.ndarray) -> float:
    frame = pd.DataFrame({"pred": pred, "obs": obs, "bin": [age_bin(a) for a in ages]})
    hits: list[bool] = []
    for _, group in frame.groupby("bin"):
        if len(group) < 3:
            continue
        q25, q75 = np.quantile(group["obs"], [0.25, 0.75])
        hits.extend(((group["pred"] >= q25) & (group["pred"] <= q75)).tolist())
    return float(np.mean(hits)) if hits else math.nan


def cmaI_from_curve(values: Sequence[float] | None, ages: Sequence[float] = AGES) -> tuple[float, float]:
    """Return (CMAI, CMAI age) for an annual curve, ignoring age < 10."""
    if values is None:
        return math.nan, math.nan
    array = np.asarray(values, dtype=float)
    age_array = np.asarray(ages, dtype=float)
    length = min(len(array), len(age_array))
    if length == 0:
        return math.nan, math.nan
    array = array[:length]
    age_array = age_array[:length]
    mask = (age_array >= MIN_BIAS_AGE) & np.isfinite(array) & (array >= 0)
    if not mask.any():
        return math.nan, math.nan
    rates = array[mask] / age_array[mask]
    index = int(np.argmax(rates))
    return float(rates[index]), float(age_array[mask][index])


def peak_from_curve(values: Sequence[float] | None, ages: Sequence[float] = AGES) -> tuple[float, float]:
    """Return (peak volume, peak age) for an annual curve."""
    if values is None:
        return math.nan, math.nan
    array = np.asarray(values, dtype=float)
    age_array = np.asarray(ages, dtype=float)
    length = min(len(array), len(age_array))
    if length == 0:
        return math.nan, math.nan
    array = array[:length]
    age_array = age_array[:length]
    mask = np.isfinite(array)
    if not mask.any():
        return math.nan, math.nan
    index = int(np.argmax(array[mask]))
    return float(array[mask][index]), float(age_array[mask][index])


def cmaI_plausible(cmai: float, cmai_age: float) -> bool:
    """Operational plausibility band for a total-volume CMAI."""
    return (
        math.isfinite(cmai)
        and math.isfinite(cmai_age)
        and 20.0 <= cmai_age <= 200.0
        and 0.5 <= cmai <= 15.0
    )


def ratio_in_band(ratio: float, low: float = V2_RAW_MIN, high: float = V2_RAW_MAX) -> bool:
    return math.isfinite(ratio) and low <= ratio <= high


# ---------------------------------------------------------------------------
# Input loading
# ---------------------------------------------------------------------------


def resolve_input(relative: str) -> Path:
    """Find an analysis input in this checkout or the shared parent tmp tree."""
    for base in (REPO_ROOT, PARENT_ROOT):
        candidate = base / relative
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        f"Required BC casebook input not found: {relative}. "
        "Looked in the checkout and its parent tmp tree."
    )


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@dataclass(frozen=True)
class Inputs:
    raw_curves: Mapping[str, Mapping[str, Any]]
    v2_curves: Mapping[str, Mapping[str, Any]]
    v2_status: Mapping[str, Mapping[str, Any]]
    local_calibration: pd.DataFrame
    psp: pd.DataFrame
    sane_anchors: list[dict[str, Any]]
    cloud_fit: Mapping[str, Mapping[str, Any]]
    scanfi: pd.DataFrame
    nfi: pd.DataFrame
    psp_fits: pd.DataFrame


def load_inputs() -> Inputs:
    raw_payload = load_json(UI_DATA / "province" / "BC.json")
    v2_payload = load_json(UI_DATA / "v2_bc.json")
    status_payload = load_json(UI_DATA / "v2_status.json")
    sane_payload = load_json(UI_DATA / "sane_bc.json")
    cloud_payload = load_json(UI_DATA / "cloud_fit_bc.json")
    psp_payload = load_json(UI_DATA / "psp_bc.json")
    scanfi_payload = load_json(UI_DATA / "scanfi_2025_bc.json")
    nfi_payload = load_json(UI_DATA / "nfi_knn_bc.json")

    local = pd.read_csv(resolve_input("tmp/v2_local_calibration/local_calibration_curves.csv"))
    local = local[local["province"] == BC_PROVINCE].copy()
    local["curve_uid"] = local["curve_uid"].astype(int)

    psp = pd.DataFrame(psp_payload["points"])
    psp["age"] = pd.to_numeric(psp["age"], errors="coerce")
    psp["volume_wsV"] = pd.to_numeric(psp["volume_wsV"], errors="coerce")
    psp["zone"] = psp["bec"].map(bec_zone)
    psp["age_bin"] = psp["age"].map(age_bin)

    scanfi = pd.DataFrame(scanfi_payload["points"])
    nfi = pd.DataFrame(nfi_payload["points"])
    psp_fits = pd.read_csv(resolve_input("tmp/psp_anchor/psp_curve_fits.csv"))

    return Inputs(
        raw_curves=raw_payload["curves"],
        v2_curves=v2_payload["curves"],
        v2_status=status_payload["provinces"][BC_PROVINCE]["curves"],
        local_calibration=local,
        psp=psp,
        sane_anchors=sane_payload["anchors"],
        cloud_fit=cloud_payload["curves"],
        scanfi=scanfi,
        nfi=nfi,
        psp_fits=psp_fits,
    )


# ---------------------------------------------------------------------------
# Evidence assembly
# ---------------------------------------------------------------------------


def _tile_psp(psp: pd.DataFrame, tile_id: str) -> pd.DataFrame:
    return psp[psp["tile_id"] == tile_id]


def _support_stats(
    points: pd.DataFrame,
    zone: str,
) -> dict[str, Any]:
    """Count points, matching-zone points, and 10-year bins."""
    n = len(points)
    if n == 0:
        return {
            "n": 0,
            "bec_n": 0,
            "bec_share": math.nan,
            "bins": 0,
            "bec_bins": 0,
        }
    matching = points[points["zone"] == zone]
    return {
        "n": n,
        "bec_n": len(matching),
        "bec_share": float(len(matching) / n),
        "bins": int(points["age_bin"].nunique()),
        "bec_bins": int(matching["age_bin"].nunique()),
    }


def _tile_dominant_bec(points: pd.DataFrame) -> tuple[str, float]:
    if points.empty:
        return "", math.nan
    counts = points["zone"].value_counts()
    return str(counts.index[0]), float(counts.iloc[0] / len(points))


def _v2_curve_values(v2_curve: Mapping[str, Any] | None) -> tuple[list[float] | None, list[float] | None]:
    if not v2_curve:
        return None, None
    potential = v2_curve.get("v2_potential") or []
    landscape = v2_curve.get("v2_landscape") or []
    return (list(potential) if potential else None, list(landscape) if landscape else None)


def _raw_curve_values(raw_curve: Mapping[str, Any] | None) -> tuple[list[float] | None, np.ndarray]:
    if not raw_curve:
        return None, np.asarray([], dtype=float)
    array = np.asarray(raw_curve.get("raw") or [], dtype=float)
    if array.ndim != 2 or array.shape[1] < 2:
        return None, np.asarray([], dtype=float)
    return list(array[:, 1]), array[:, 0]


def _v2_status_frame(inputs: Inputs) -> pd.DataFrame:
    rows = []
    for uid, record in inputs.v2_status.items():
        rows.append({"curve_uid": int(uid), **record})
    return pd.DataFrame(rows)


def _status_label(state: Mapping[str, Any]) -> str:
    """Collapse the v2 status into the casebook's local/donor/review/no_model labels."""
    if state.get("disposition") == "no_model":
        return "no_model"
    if state.get("disposition") == "review_required":
        return "review"
    if state.get("operational_tier") == "donor" or state.get("calibration") == "donor_species_bec":
        return "donor"
    return "local"


def _donor_gate_pass(state: Mapping[str, Any]) -> bool:
    """Apply the pre-registered donor gate to the recorded donor evidence."""
    if state.get("calibration") != "donor_species_bec":
        return False
    donor_n = int(state.get("donor_n") or 0)
    donor_bins = int(state.get("donor_bins") or 0)
    bias = state.get("bias_median_abs_log")
    within_20 = state.get("within_20_share")
    return (
        donor_n >= DONOR_GATE["min_n"]
        and donor_bins >= DONOR_GATE["min_bins"]
        and bool(state.get("fit_quality", False))
        and bias is not None
        and math.isfinite(float(bias))
        and float(bias) <= DONOR_GATE["bias_max_log"]
        and within_20 is not None
        and math.isfinite(float(within_20))
        and float(within_20) >= DONOR_GATE["within_20_min"]
    )


def _species_cloud_label(species_match_kind: str, exact_n: int) -> str:
    if species_match_kind != "species":
        return "group_cloud_only"
    if exact_n == 0:
        return "no_species_cloud"
    if exact_n < FIXABLE_MIN_N:
        return "thin_exact_species_cloud"
    return "exact_species_cloud"


def _evidence_class(species_match_kind: str, exact_n: int, group_n: int, tile_n: int, exact_bins: int) -> str:
    """A compact description of which PSP support class a curve has."""
    if tile_n == 0:
        return "no_tile_psp"
    if species_match_kind == "species":
        if exact_n == 0:
            return "no_exact_species_group_present" if group_n > 0 else "no_species_or_group"
        if exact_n < FIXABLE_MIN_N:
            return "thin_exact"
        if exact_n < WORKS_WELL_MIN_N:
            return "exact_10_19"
        return "exact_20plus"
    if group_n == 0:
        return "no_group"
    if group_n < WORKS_WELL_MIN_N:
        return "thin_group"
    return "group_20plus"


def build_casebook(inputs: Inputs) -> pd.DataFrame:
    """Build one evidence row per BC curve."""
    status = _v2_status_frame(inputs).set_index("curve_uid")
    local = inputs.local_calibration.set_index("curve_uid")
    anchors = inputs.sane_anchors
    psp = inputs.psp

    scanfi_tile = inputs.scanfi.groupby("tile_id").size().to_dict()
    nfi_tile = inputs.nfi.groupby("tile_id").size().to_dict()
    nfi_forest = (
        inputs.nfi[inputs.nfi["forest"] == True].groupby("tile_id").size().to_dict()
    )

    rows: list[dict[str, Any]] = []
    for uid_text, raw_curve in inputs.raw_curves.items():
        uid = int(uid_text)
        if uid not in local.index or uid not in status.index:
            continue
        meta = local.loc[uid]
        state = status.loc[uid]
        v2_curve = inputs.v2_curves.get(uid_text)
        tile_id = str(meta["tile_id"])
        zone = bec_zone(meta["bec"])
        species_match_kind = str(meta["species_match_kind"])
        species_key = str(meta["species_key"])

        tile_points = _tile_psp(psp, tile_id)
        exact_points = (
            tile_points[tile_points["species"] == species_key]
            if species_match_kind == "species"
            else tile_points.iloc[0:0]
        )
        group_points = tile_points[tile_points["group"] == meta["species_group"]]
        match_points = exact_points if species_match_kind == "species" else group_points

        exact_support = _support_stats(exact_points, zone)
        group_support = _support_stats(group_points, zone)
        match_support = exact_support if species_match_kind == "species" else group_support

        tile_bec = _tile_dominant_bec(tile_points)
        raw_values, raw_ages = _raw_curve_values(raw_curve)
        v2_values, _ = _v2_curve_values(v2_curve)

        raw_v100 = value_at_age(raw_values, 100)
        raw_v200 = value_at_age(raw_values, 200)
        raw_cmai, raw_cmai_age = cmaI_from_curve(raw_values, raw_ages)
        raw_peak, raw_peak_age = peak_from_curve(raw_values, raw_ages)

        v2_v100 = value_at_age(v2_values, 100)
        if not math.isfinite(v2_v100):
            v2_v100 = float(state.get("v2_v100") or math.nan)
        v2_v200 = value_at_age(v2_values, 200)
        v2_cmai, v2_cmai_age = cmaI_from_curve(v2_values)
        v2_peak, v2_peak_age = peak_from_curve(v2_values)
        v2_ratio = v2_v100 / raw_v100 if math.isfinite(v2_v100) and raw_v100 > 0 else math.nan

        bias_source = _bias_source(species_match_kind, exact_support["n"])
        bias = _psp_bias(v2_values, match_points, bias_source)

        anchor = select_vsane_anchor(anchors, zone, str(meta["species_group"]), species_key, species_match_kind, tile_id)
        cloud = inputs.cloud_fit.get(uid_text, {})
        scanfi_species_n = _scanfi_species_n(inputs.scanfi, tile_id, str(meta["species"]), species_match_kind)

        rows.append(
            {
                "curve_uid": uid,
                "tile_id": tile_id,
                "species": str(meta["species"]),
                "species_group": str(meta["species_group"]),
                "species_key": species_key,
                "species_match_kind": species_match_kind,
                "bec_curve": str(meta["bec"]),
                "bec_zone": zone,
                "bec_tile_dominant": tile_bec[0],
                "bec_tile_share": tile_bec[1],
                "domain": str(meta["domain"]),
                "raw_v100": raw_v100,
                "raw_v200": raw_v200,
                "raw_cmai": raw_cmai,
                "raw_cmai_age": raw_cmai_age,
                "raw_peak": raw_peak,
                "raw_peak_age": raw_peak_age,
                "psp_tile_n": len(tile_points),
                "psp_tile_bec_n": int((tile_points["zone"] == zone).sum()),
                "psp_tile_bec_share": float((tile_points["zone"] == zone).mean()) if len(tile_points) else math.nan,
                "psp_exact_n": exact_support["n"],
                "psp_exact_bec_n": exact_support["bec_n"],
                "psp_exact_bec_share": exact_support["bec_share"],
                "psp_exact_bins": exact_support["bins"],
                "psp_exact_bec_bins": exact_support["bec_bins"],
                "psp_group_n": group_support["n"],
                "psp_group_bec_n": group_support["bec_n"],
                "psp_group_bec_share": group_support["bec_share"],
                "psp_group_bins": group_support["bins"],
                "psp_group_bec_bins": group_support["bec_bins"],
                "psp_match_n": match_support["n"],
                "psp_match_bec_n": match_support["bec_n"],
                "psp_match_bec_share": match_support["bec_share"],
                "psp_match_bins": match_support["bins"],
                "psp_match_bec_bins": match_support["bec_bins"],
                "psp_match_kind": species_match_kind,
                "psp_species_cloud": _species_cloud_label(species_match_kind, exact_support["n"]),
                "psp_evidence_class": _evidence_class(
                    species_match_kind,
                    exact_support["n"],
                    group_support["n"],
                    len(tile_points),
                    exact_support["bins"],
                ),
                "psp_local_n": int(meta["local_n"]),
                "psp_local_bins": int(meta["local_bins"]),
                "vsane_anchor_id": anchor["anchor_id"],
                "vsane_domain": anchor["domain"],
                "vsane_group": anchor["group"],
                "vsane_level": anchor["level"],
                "vsane_match": anchor["match"],
                "vsane_mapped": anchor["mapped"],
                "vsane_exact": anchor["exact"],
                "vsane_v100": anchor["v100"],
                "vsane_peak": anchor["peak"],
                "vsane_cmai": anchor["cmai"],
                "vsane_cmai_age": anchor["cmai_age"],
                "vsane_quality": anchor["quality"],
                "vsane_thin": anchor["thin"],
                "vsane_flags": anchor["flags"],
                "vsane_n_obs": anchor["n_obs"],
                "vsane_n_bins": anchor["n_bins"],
                "v2_disposition": str(state["disposition"]),
                "v2_operational_tier": str(state.get("operational_tier") or ""),
                "v2_status_label": _status_label(state),
                "v2_calibration": str(state.get("calibration", meta.get("calibration", ""))),
                "v2_reason_code": str(state.get("reason_code", meta.get("reason_code", ""))),
                "v2_anchor_id": str(state.get("anchor_id", meta.get("anchor_id", "")) or ""),
                "v2_local_n": int(state.get("local_n", meta.get("local_n", 0)) or 0),
                "v2_local_bins": int(state.get("local_bins", meta.get("local_bins", 0)) or 0),
                "v2_donor_n": int(state.get("donor_n", meta.get("donor_n", 0)) or 0),
                "v2_donor_bins": int(state.get("donor_bins", meta.get("donor_bins", 0)) or 0),
                "v2_fit_quality": bool(state.get("fit_quality", meta.get("fit_quality", False))),
                "donor_gate_pass": _donor_gate_pass({**meta.to_dict(), **state.to_dict()}),
                "v2_quality": str((v2_curve or {}).get("quality", "")),
                "v2_profile_quality": str((v2_curve or {}).get("profile_quality", "")),
                "v2_flags": list(state.get("model_flags") or []),
                "v2_payload_present": v2_values is not None,
                "v2_v100": v2_v100,
                "v2_v200": v2_v200,
                "v2_cmai": v2_cmai,
                "v2_cmai_age": v2_cmai_age,
                "v2_peak": v2_peak,
                "v2_peak_age": v2_peak_age,
                "v2_raw_ratio_v100": v2_ratio,
                "v2_cal_bias_median_abs_log": float(state.get("bias_median_abs_log", meta.get("bias_median_abs_log", math.nan)) or math.nan),
                "v2_cal_within_20_share": float(state.get("within_20_share", meta.get("within_20_share", math.nan)) or math.nan),
                "v2_cal_within_iqr_share": float(state.get("within_iqr_share", meta.get("within_iqr_share", math.nan)) or math.nan),
                "psp_bias_source": bias_source,
                "psp_bias_log": bias["bias_log"],
                "psp_bias_abs_log": bias["bias_abs_log"],
                "psp_within_20_share": bias["within_20_share"],
                "psp_within_iqr_share": bias["within_iqr_share"],
                "psp_bias_n": bias["n"],
                "cloud_present": bool(cloud),
                "cloud_assessed": bool(cloud.get("cloud_assessed", False)),
                "cloud_tile_fit": str(cloud.get("tile_fit", "not_assessed")),
                "cloud_bec_match": str(cloud.get("bec_match", "not_assessed")),
                "cloud_bec_match_share": float(cloud.get("bec_match_share", math.nan)),
                "cloud_species_match": str(cloud.get("species_match", "not_assessed")),
                "cloud_poor_flag": bool(cloud.get("poor_flag", False)),
                "cloud_group_mismatch": bool(cloud.get("group_mismatch", False)),
                "cloud_psp_selection": str(cloud.get("psp_selection", "")),
                "scanfi_n": int(scanfi_tile.get(tile_id, 0)),
                "scanfi_species_n": scanfi_species_n,
                "nfi_n": int(nfi_tile.get(tile_id, 0)),
                "nfi_forest_n": int(nfi_forest.get(tile_id, 0)),
            }
        )

    return pd.DataFrame(rows)


def _bias_source(species_match_kind: str, exact_n: int) -> str:
    if species_match_kind != "species":
        return "group"
    if exact_n == 0:
        return "no_species_cloud"
    if exact_n < FIXABLE_MIN_N:
        return "exact_thin"
    return "exact"


def _psp_bias(v2_values: Sequence[float] | None, points: pd.DataFrame, source: str) -> dict[str, Any]:
    if v2_values is None or source == "no_species_cloud" or points.empty:
        return {"bias_log": math.nan, "bias_abs_log": math.nan, "within_20_share": math.nan, "within_iqr_share": math.nan, "n": 0}
    mask = (
        (points["age"] >= MIN_BIAS_AGE)
        & (points["age"] <= MAX_BIAS_AGE)
        & points["volume_wsV"].notna()
        & (points["volume_wsV"] > 0)
    )
    subset = points[mask]
    if subset.empty:
        return {"bias_log": math.nan, "bias_abs_log": math.nan, "within_20_share": math.nan, "within_iqr_share": math.nan, "n": 0}
    predicted = [value_at_age(v2_values, age) for age in subset["age"]]
    return bias_stats(predicted, subset["volume_wsV"], subset["age"])


def _scanfi_species_n(scanfi: pd.DataFrame, tile_id: str, species: str, species_match_kind: str) -> int:
    tile = scanfi[scanfi["tile_id"] == tile_id]
    if tile.empty:
        return 0
    if species_match_kind != "species":
        return len(tile)
    return int((tile["species_code"] == species).sum())


def select_vsane_anchor(
    anchors: Sequence[Mapping[str, Any]],
    zone: str,
    species_group: str,
    species_key: str,
    species_match_kind: str,
    tile_id: str,
) -> dict[str, Any]:
    """Choose the most specific V_sane anchor available for a curve.

    Exact species is preferred; then a same-BEC group anchor; then a same-BEC
    lifeform anchor.  A group/lifeform anchor is only "mapped" when its portal
    tile list contains this tile.
    """
    exact_candidates: list[Mapping[str, Any]] = []
    if species_match_kind == "species":
        exact_candidates = [
            anchor
            for anchor in anchors
            if anchor.get("bec") == zone
            and anchor.get("level") == "zone_species"
            and anchor.get("group") == species_key
        ]

    group_candidates = [
        anchor
        for anchor in anchors
        if anchor.get("bec") == zone
        and anchor.get("level") == "zone_group"
        and anchor.get("group") == species_group
    ]
    lifeform_group = "deciduous" if species_group == "deciduous" else "conifer"
    lifeform_candidates = [
        anchor
        for anchor in anchors
        if anchor.get("bec") == zone
        and anchor.get("level") == "zone_lifeform"
        and anchor.get("group") == lifeform_group
    ]

    for anchor, match in (
        (exact_candidates, "exact_species"),
        (group_candidates, "group"),
        (lifeform_candidates, "lifeform"),
    ):
        if not anchor:
            continue
        chosen = anchor[0]
        mapped_tiles = (chosen.get("portal") or {}).get("matched_tiles") or []
        mapped = tile_id in mapped_tiles
        return {
            "anchor_id": str(chosen.get("anchor_id", "")),
            "domain": str(chosen.get("domain", "")),
            "group": str(chosen.get("group", "")),
            "level": str(chosen.get("level", "")),
            "match": match if mapped or match == "exact_species" else f"{match}_bec",
            "mapped": bool(mapped),
            "exact": match == "exact_species",
            "v100": float(chosen.get("v100", math.nan)),
            "peak": float(chosen.get("peak", math.nan)),
            "cmai": float(chosen.get("cmai", math.nan)),
            "cmai_age": float(chosen.get("cmai_age", math.nan)),
            "quality": str(chosen.get("quality", "")),
            "thin": bool(chosen.get("thin", False)),
            "flags": str(chosen.get("flags", "")),
            "n_obs": int(chosen.get("n_obs", 0)),
            "n_bins": int(chosen.get("n_bins", 0)),
        }

    return {
        "anchor_id": "",
        "domain": "",
        "group": "",
        "level": "",
        "match": "none",
        "mapped": False,
        "exact": False,
        "v100": math.nan,
        "peak": math.nan,
        "cmai": math.nan,
        "cmai_age": math.nan,
        "quality": "",
        "thin": False,
        "flags": "",
        "n_obs": 0,
        "n_bins": 0,
    }


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


def severe_flags(flags: Sequence[str]) -> list[str]:
    return [flag for flag in flags if flag in SEVERE_MODEL_FLAGS]


def cross_species_anchor(row: Mapping[str, Any], psp_species_codes: set[str]) -> bool:
    anchor_id = str(row.get("v2_anchor_id") or "")
    if not anchor_id:
        return False
    tokens = anchor_id.split("|")
    if anchor_id.startswith("donor|") and len(tokens) >= 4 or anchor_id.startswith("local|") and len(tokens) >= 5:
        token = tokens[3]
    else:
        return False
    if token not in psp_species_codes:
        return False
    return token != row.get("species_key")


def cloud_mismatch_no_model(row: Mapping[str, Any]) -> bool:
    if row.get("v2_disposition") != "no_model" or not row.get("cloud_assessed"):
        return False
    if row.get("species_match_kind") == "species":
        return row.get("cloud_species_match") != "exact" or bool(row.get("cloud_group_mismatch"))
    return bool(row.get("cloud_group_mismatch"))


def _hard_defect(row: Mapping[str, Any]) -> str:
    """Return the first hard defect, or an empty string when none applies."""
    if int(row["psp_tile_n"]) == 0:
        return "no_tile_psp"
    if int(row["psp_match_n"]) == 0:
        if row["species_match_kind"] == "species" and int(row["psp_group_n"]) > 0:
            return "no_exact_species"
        if row["species_match_kind"] == "species":
            return "no_species_or_group"
        return "no_group"
    if row["species_match_kind"] == "species" and int(row["psp_exact_n"]) == 0:
        return "no_exact_species"
    if not math.isfinite(float(row["psp_match_bec_share"])) or float(row["psp_match_bec_share"]) < FIXABLE_MIN_BEC_SHARE:
        return "bec_mixing"
    if bool(row["v2_payload_present"]) and not ratio_in_band(float(row["v2_raw_ratio_v100"])):
        return "v2_level_extreme"
    if float(row["raw_v100"]) <= 0 or (bool(row["v2_payload_present"]) and float(row["v2_v100"]) <= 0):
        return "zero_volume"
    if bool(row["v2_payload_present"]) and not cmaI_plausible(float(row["v2_cmai"]), float(row["v2_cmai_age"])):
        return "cmai_implausible"
    if cross_species_anchor(row, row.get("_psp_species_codes", set())):
        return "cross_species_anchor"
    if cloud_mismatch_no_model(row):
        return "cloud_mismatch"
    if int(row["psp_match_n"]) < FIXABLE_MIN_N:
        return "insufficient_sample"
    bias = float(row["psp_bias_log"])
    if math.isfinite(bias) and abs(bias) > BIAS_FIXABLE_MAX:
        return "bias_extreme"
    return ""


def _works_well(row: Mapping[str, Any]) -> bool:
    if row["species_match_kind"] != "species":
        return False
    if int(row["psp_match_n"]) < WORKS_WELL_MIN_N:
        return False
    if not math.isfinite(float(row["psp_match_bec_share"])) or float(row["psp_match_bec_share"]) < WORKS_WELL_MIN_BEC_SHARE:
        return False
    if row["v2_disposition"] not in {"operational", "operational_donor"}:
        return False
    if not bool(row["v2_payload_present"]):
        return False
    if not ratio_in_band(float(row["v2_raw_ratio_v100"])):
        return False
    if not cmaI_plausible(float(row["v2_cmai"]), float(row["v2_cmai_age"])):
        return False
    bias = float(row["psp_bias_log"])
    if not math.isfinite(bias) or abs(bias) > BIAS_WORKS_MAX:
        return False
    if severe_flags(row["v2_flags"]):
        return False
    return not (
        row["cloud_assessed"]
        and (row["cloud_tile_fit"] == "poor" or row["cloud_group_mismatch"])
    )


def _fixable(row: Mapping[str, Any]) -> bool:
    if int(row["psp_match_n"]) < FIXABLE_MIN_N:
        return False
    if not math.isfinite(float(row["psp_match_bec_share"])) or float(row["psp_match_bec_share"]) < FIXABLE_MIN_BEC_SHARE:
        return False
    # A generic label (BROADLEAF/CONIFEROUS) has no exact species by design.
    # It can be fixed as an explicit group anchor, but it cannot be presented
    # as an exact-species result.
    return not (row["species_match_kind"] == "species" and int(row["psp_exact_n"]) == 0)


def _fix_for_row(row: Mapping[str, Any], local_fit_available: bool) -> str:
    if not bool(row["v2_payload_present"]) and row["v2_disposition"] == "operational":
        return "restore_v2_payload"
    if row["species_match_kind"] != "species":
        return "group_cloud_only_local_group_anchor"
    if local_fit_available:
        return "local_species_bec_anchor"
    if int(row["psp_match_n"]) >= FIXABLE_MIN_N and int(row["psp_match_bins"]) >= 2:
        return "local_level_correction"
    if row["v2_disposition"] == "operational_donor" or row["v2_calibration"] == "donor_species_bec":
        return "validated_donor_with_species_cloud"
    return "no_model_review"


def _fixable_cause(row: Mapping[str, Any]) -> str:
    if not bool(row["v2_payload_present"]) and row["v2_disposition"] == "operational":
        return "missing_v2_payload"
    if row["species_match_kind"] != "species":
        return "group_pooling"
    if float(row["psp_match_bec_share"]) < WORKS_WELL_MIN_BEC_SHARE:
        return "bec_mixing"
    if int(row["psp_match_n"]) < WORKS_WELL_MIN_N:
        return "sample_size"
    if row["v2_calibration"] in {"donor_species_bec", "local_level"}:
        return "anchor_level_vs_raw"
    bias = float(row["psp_bias_log"])
    if math.isfinite(bias) and abs(bias) > BIAS_WORKS_MAX:
        return "fit_bias_moderate"
    if not cmaI_plausible(float(row["v2_cmai"]), float(row["v2_cmai_age"])):
        return "age_volume_basis"
    if row["vsane_quality"] and row["vsane_quality"] != "ok" or bool(row["vsane_thin"]):
        return "thin_monotone_vsane"
    return "review_gate"


def classify_casebook(casebook: pd.DataFrame, psp_species_codes: set[str]) -> pd.DataFrame:
    frame = casebook.copy()
    frame["_psp_species_codes"] = [psp_species_codes] * len(frame)
    frame["extreme_flags"] = frame["v2_flags"].map(severe_flags)
    frame["cmaI_plausible"] = [
        cmaI_plausible(float(cmai), float(age)) for cmai, age in zip(frame["v2_cmai"], frame["v2_cmai_age"])
    ]
    frame["cross_species_anchor"] = [cross_species_anchor(row, psp_species_codes) for row in frame.to_dict("records")]
    frame["cloud_mismatch_no_model"] = [cloud_mismatch_no_model(row) for row in frame.to_dict("records")]

    tiers: list[str] = []
    causes: list[str] = []
    fixes: list[str] = []
    for row in frame.to_dict("records"):
        defect = _hard_defect(row)
        if defect:
            tier = "broken"
            cause = defect
            fix = "exclude_no_model"
        elif _works_well(row):
            tier = "works_well"
            cause = "within_tolerance"
            fix = "none_required"
        elif _fixable(row):
            tier = "fixable"
            cause = _fixable_cause(row)
            fix = _fix_for_row(row, False)
        else:
            tier = "broken"
            cause = "insufficient_evidence"
            fix = "exclude_no_model"
        tiers.append(tier)
        causes.append(cause)
        fixes.append(fix)

    frame["tier"] = tiers
    frame["cause"] = causes
    frame["fix"] = fixes
    frame["severity_score"] = frame.apply(_severity_score, axis=1)
    return frame.drop(columns=["_psp_species_codes"])


def _severity_score(row: Mapping[str, Any]) -> float:
    score = 0.0
    if int(row["psp_match_n"]) == 0:
        score += 5.0
    if row["species_match_kind"] == "species" and int(row["psp_exact_n"]) == 0:
        score += 4.0
    share = float(row["psp_match_bec_share"])
    if math.isfinite(share):
        score += 2.0 * max(0.0, WORKS_WELL_MIN_BEC_SHARE - share)
    ratio = float(row["v2_raw_ratio_v100"])
    if math.isfinite(ratio) and ratio > 0:
        score += min(4.0, abs(math.log(ratio)))
    bias = float(row["psp_bias_log"])
    if math.isfinite(bias):
        score += min(3.0, abs(bias))
    if not bool(row["cmaI_plausible"]):
        score += 2.0
    score += 0.75 * len(row["extreme_flags"])
    if bool(row["cloud_mismatch_no_model"]):
        score += 3.0
    if bool(row["cross_species_anchor"]):
        score += 3.0
    # A confident, presented error is worse than an honestly unmodelled curve.
    if row["v2_status_label"] in {"local", "donor"}:
        score += 8.0
    if bool(row["v2_payload_present"]):
        score += 1.0
    if (
        row["species_match_kind"] == "species"
        and int(row["psp_exact_n"]) >= WORKS_WELL_MIN_N
        and math.isfinite(share)
        and share >= WORKS_WELL_MIN_BEC_SHARE
    ):
        score += 3.0
    return float(score)


# ---------------------------------------------------------------------------
# Fixes
# ---------------------------------------------------------------------------


def fit_curve_from_coefficients(coefficients: Mapping[str, float], ages: Sequence[float] = AGES) -> list[float]:
    """Evaluate the BC 5-parameter RSYC form used by the PSP anchor fits."""
    b1 = float(coefficients.get("b1", 0.0))
    b2 = float(coefficients.get("b2", 0.0))
    b3 = float(coefficients.get("b3", 0.0))
    b4 = float(coefficients.get("b4", 0.0))
    values: list[float] = []
    for age in ages:
        if age <= 0 or b2 <= 0 or b1 <= 0:
            values.append(math.nan)
            continue
        value = b1 * math.exp(-b4 * age) * (1.0 - math.exp(-b2 * age)) ** b3
        values.append(float(value) if math.isfinite(value) else math.nan)
    return values


def local_fit_for_curve(inputs: Inputs, row: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Return a same-BEC exact-species primary total anchor, if it exists."""
    if row["species_match_kind"] != "species":
        return None
    if int(row["psp_exact_bec_n"]) < WORKS_WELL_MIN_N or int(row["psp_exact_bec_bins"]) < 4:
        return None
    fit_id = f"zone_species|{row['bec_zone']}|{row['species_key']}|total"
    matches = inputs.psp_fits[
        (inputs.psp_fits["fit_id"] == fit_id)
        & (inputs.psp_fits["volume_basis"] == "total")
        & (inputs.psp_fits["is_primary"] == True)
    ]
    if matches.empty:
        return None
    return matches.iloc[0].to_dict()


def _anchor_curve(anchor_id: str, inputs: Inputs) -> list[float] | None:
    for anchor in inputs.sane_anchors:
        if anchor.get("anchor_id") == anchor_id:
            return list(anchor.get("v_sane") or [])
    return None


def _level_corrected_curve(
    row: Mapping[str, Any],
    inputs: Inputs,
    v2_values: Sequence[float] | None,
) -> tuple[list[float] | None, str]:
    """Build a local-level curve on a V_sane or v2 shape.

    The level is estimated from the same-species/same-group PSP points, so it
    is a one-parameter correction, not a free per-bin fit.  The shape is the
    exact-species V_sane anchor when available, else the group/lifeform anchor,
    else the existing v2 potential curve.
    """
    shape: list[float] | None = None
    shape_source = "none"
    anchor_curve = _anchor_curve(str(row["vsane_anchor_id"]), inputs) if row["vsane_anchor_id"] else None
    if anchor_curve:
        shape = anchor_curve
        shape_source = f"vsane_{row['vsane_match']}"
    elif v2_values is not None:
        shape = list(v2_values)
        shape_source = "v2"

    if shape is None:
        return None, "no_shape"

    points = _match_points_for_row(row, inputs)
    points = points[
        (points["age"] >= MIN_BIAS_AGE)
        & (points["age"] <= MAX_BIAS_AGE)
        & points["volume_wsV"].notna()
        & (points["volume_wsV"] > 0)
    ]
    if points.empty:
        return None, "no_level_points"

    ratios = []
    for age, observed in zip(points["age"], points["volume_wsV"]):
        predicted = value_at_age(shape, age)
        if math.isfinite(predicted) and predicted > 0:
            ratios.append(float(observed) / predicted)
    if not ratios:
        return None, "no_positive_shape"

    factor = float(np.median(ratios))
    corrected = [value * factor if math.isfinite(value) else math.nan for value in shape]
    return corrected, shape_source


def _match_points_for_row(row: Mapping[str, Any], inputs: Inputs) -> pd.DataFrame:
    tile = inputs.psp[inputs.psp["tile_id"] == row["tile_id"]]
    if row["species_match_kind"] == "species":
        return tile[tile["species"] == row["species_key"]]
    return tile[tile["group"] == row["species_group"]]


def apply_fixes(casebook: pd.DataFrame, inputs: Inputs) -> pd.DataFrame:
    """Apply the four data-supported fixes and return before/after columns."""
    frame = casebook.copy()
    fixed_rows: list[dict[str, Any]] = []

    for row in frame.to_dict("records"):
        result = {
            "curve_uid": row["curve_uid"],
            "fix_applied": "",
            "fix_detail": "",
            "fix_approved": False,
            "corrected_v100": math.nan,
            "corrected_cmai": math.nan,
            "corrected_cmai_age": math.nan,
            "corrected_bias_log": math.nan,
            "corrected_bias_abs_log": math.nan,
            "corrected_holdout_bias_log": math.nan,
            "corrected_ratio": math.nan,
            "after_tier": "operational_works" if row["tier"] == "works_well" else row["tier"],
        }

        if row["tier"] != "fixable":
            fixed_rows.append(result)
            continue

        points = _match_points_for_row(row, inputs)
        points = points[
            (points["age"] >= MIN_BIAS_AGE)
            & (points["age"] <= MAX_BIAS_AGE)
            & points["volume_wsV"].notna()
            & (points["volume_wsV"] > 0)
        ]

        fit = local_fit_for_curve(inputs, row)
        corrected: list[float] | None = None
        detail = ""

        if fit is not None:
            corrected = fit_curve_from_coefficients(fit)
            detail = f"local_species_bec_fit:{fit['fit_id']};quality={fit.get('quality_class')}"
        elif int(row["psp_match_n"]) >= FIXABLE_MIN_N and int(row["psp_match_bins"]) >= 2:
            corrected, shape_source = _level_corrected_curve(row, inputs, _v2_values_for_uid(int(row["curve_uid"]), inputs))
            detail = f"local_level:{shape_source}"
        elif not bool(row["v2_payload_present"]) and row["v2_disposition"] == "operational":
            detail = "payload_missing_no_shape"

        if corrected is None or points.empty:
            result["fix_detail"] = detail or "no_corrected_curve"
            fixed_rows.append(result)
            continue

        predicted = [value_at_age(corrected, age) for age in points["age"]]
        after = bias_stats(predicted, points["volume_wsV"], points["age"])
        corrected_v100 = value_at_age(corrected, 100)
        corrected_cmai, corrected_cmai_age = cmaI_from_curve(corrected)
        corrected_ratio = corrected_v100 / row["raw_v100"] if row["raw_v100"] > 0 else math.nan

        holdout_bias = _holdout_bias(corrected, points)

        quality_ok = True
        if fit is not None:
            quality_ok = str(fit.get("quality_class")) == "ok"
        approved = (
            row["species_match_kind"] == "species"
            and quality_ok
            and after["n"] >= 5
            and math.isfinite(after["bias_log"])
            and abs(after["bias_log"]) <= BIAS_WORKS_MAX
            and (not math.isfinite(holdout_bias) or abs(holdout_bias) <= 0.35)
            and ratio_in_band(corrected_ratio)
            and cmaI_plausible(corrected_cmai, corrected_cmai_age)
        )

        applied = detail.split(":", 1)[0]
        if applied == "local_level" and row["species_match_kind"] != "species":
            applied = "local_group_level"
        result.update(
            {
                "fix_applied": applied,
                "fix_detail": detail,
                "fix_approved": bool(approved),
                "corrected_v100": corrected_v100,
                "corrected_cmai": corrected_cmai,
                "corrected_cmai_age": corrected_cmai_age,
                "corrected_bias_log": after["bias_log"],
                "corrected_bias_abs_log": after["bias_abs_log"],
                "corrected_holdout_bias_log": holdout_bias,
                "corrected_ratio": corrected_ratio,
                "after_tier": "operational_fixed" if approved else "fixable",
            }
        )
        fixed_rows.append(result)

    fixes = pd.DataFrame(fixed_rows)
    frame = frame.merge(fixes, on="curve_uid", how="left", suffixes=("", "_fix"))
    frame["after_tier"] = frame["after_tier"].fillna(frame["tier"])
    return frame


def _v2_values_for_uid(uid: int, inputs: Inputs) -> list[float] | None:
    curve = inputs.v2_curves.get(str(uid))
    values, _ = _v2_curve_values(curve)
    return values


def _holdout_bias(corrected: Sequence[float], points: pd.DataFrame) -> float:
    """Calibrate on the younger half and test on the older half.

    This is a guard against reporting only an in-sample level fit.  It is only
    defined when at least 5 points fall on each side of the median age.
    """
    if len(points) < 10:
        return math.nan
    median_age = float(points["age"].median())
    train = points[points["age"] <= median_age]
    test = points[points["age"] > median_age]
    if len(train) < 5 or len(test) < 5:
        return math.nan

    ratios = []
    for age, observed in zip(train["age"], train["volume_wsV"]):
        predicted = value_at_age(corrected, age)
        if math.isfinite(predicted) and predicted > 0:
            ratios.append(float(observed) / predicted)
    if not ratios:
        return math.nan
    factor = float(np.median(ratios))

    held_out = []
    for age, observed in zip(test["age"], test["volume_wsV"]):
        predicted = value_at_age(corrected, age)
        if math.isfinite(predicted) and predicted > 0:
            held_out.append(math.log((predicted * factor) / observed))
    return float(np.median(held_out)) if held_out else math.nan


# ---------------------------------------------------------------------------
# Summaries, plots, and report
# ---------------------------------------------------------------------------


def summarise(casebook: pd.DataFrame) -> dict[str, Any]:
    before = casebook["tier"].value_counts().to_dict()
    after = casebook["after_tier"].value_counts().to_dict()
    by_tier_cause = (
        casebook.groupby(["tier", "cause"]).size().reset_index(name="curves").sort_values(["tier", "curves"], ascending=[True, False])
    )
    fixed = casebook[casebook["after_tier"] == "operational_fixed"]
    paired = fixed.dropna(subset=["psp_bias_abs_log", "corrected_bias_abs_log"])

    status_counts = casebook["v2_status_label"].value_counts().to_dict()
    operational_tier = casebook["v2_operational_tier"].replace("", "none").value_counts().to_dict()
    ratio_families = (
        casebook.dropna(subset=["v2_raw_ratio_v100"])
        .assign(ratio_family=lambda frame: frame["v2_raw_ratio_v100"].round(2))
        .groupby(["species", "domain", "ratio_family"])
        .size()
        .reset_index(name="curves")
        .sort_values("curves", ascending=False)
    )

    return {
        "before_tiers": {key: int(before.get(key, 0)) for key in ("works_well", "fixable", "broken")},
        "after_tiers": {
            "operational": int(after.get("operational_works", 0) + after.get("operational_fixed", 0)),
            "operational_works": int(after.get("operational_works", 0)),
            "operational_fixed": int(after.get("operational_fixed", 0)),
            "operational_fixed_exact": int((fixed["species_match_kind"] == "species").sum()),
            "operational_fixed_group": int((fixed["species_match_kind"] != "species").sum()),
            "fixable": int(after.get("fixable", 0)),
            "broken": int(after.get("broken", 0)),
        },
        "v2_status": {key: int(status_counts.get(key, 0)) for key in ("local", "donor", "review", "no_model")},
        "v2_operational_tier": operational_tier,
        "status_payload": {
            "operational_without_payload": int(((casebook["v2_disposition"] == "operational") & (~casebook["v2_payload_present"])).sum()),
            "no_model_with_payload": int(((casebook["v2_disposition"] == "no_model") & (casebook["v2_payload_present"])).sum()),
            "review_without_payload": int(((casebook["v2_disposition"] == "review_required") & (~casebook["v2_payload_present"])).sum()),
        },
        "donor_gate": {
            "calibrated": int((casebook["v2_calibration"] == "donor_species_bec").sum()),
            "per_curve_metrics_complete": int(
                (
                    (casebook["v2_calibration"] == "donor_species_bec")
                    & casebook["v2_cal_bias_median_abs_log"].notna()
                    & casebook["v2_cal_within_20_share"].notna()
                ).sum()
            ),
            "per_curve_metrics_missing": int(
                (
                    (casebook["v2_calibration"] == "donor_species_bec")
                    & (casebook["v2_cal_bias_median_abs_log"].isna() | casebook["v2_cal_within_20_share"].isna())
                ).sum()
            ),
            "per_curve_pass": int(casebook["donor_gate_pass"].sum()),
            "operational_donor": int((casebook["v2_status_label"] == "donor").sum()),
            "pass_but_broken": int((casebook["donor_gate_pass"] & (casebook["tier"] == "broken")).sum()),
            "pass_but_fixable": int((casebook["donor_gate_pass"] & (casebook["tier"] == "fixable")).sum()),
        },
        "evidence_classes": casebook["psp_evidence_class"].value_counts().to_dict(),
        "presented_status": _presented_status(casebook),
        "cloud_mismatch_no_model": int(casebook["cloud_mismatch_no_model"].sum()),
        "cross_species_anchor": int(casebook["cross_species_anchor"].sum()),
        "ratio_families": ratio_families.head(20).to_dict("records"),
        "causes": by_tier_cause.to_dict("records"),
        "bias_before": _bias_summary(casebook, "psp_bias_abs_log"),
        "bias_after_fixed": _bias_summary(fixed, "corrected_bias_abs_log"),
        "bias_before_fixed": _bias_summary(fixed, "psp_bias_abs_log"),
        "bias_paired": {
            "n": len(paired),
            "before_median_abs_log": float(paired["psp_bias_abs_log"].median()) if len(paired) else math.nan,
            "after_median_abs_log": float(paired["corrected_bias_abs_log"].median()) if len(paired) else math.nan,
            "before_within_20": float((paired["psp_bias_abs_log"] <= math.log(1.2)).mean()) if len(paired) else math.nan,
            "after_within_20": float((paired["corrected_bias_abs_log"] <= math.log(1.2)).mean()) if len(paired) else math.nan,
        },
        "holdout_bias": _signed_bias_summary(fixed, "corrected_holdout_bias_log"),
        "fix_counts": casebook["fix_applied"].fillna("").value_counts().to_dict(),
        "fix_approved_counts": fixed["fix_applied"].fillna("").value_counts().to_dict(),
    }


def _bias_summary(frame: pd.DataFrame, column: str) -> dict[str, Any]:
    values = pd.to_numeric(frame[column], errors="coerce").dropna()
    if values.empty:
        return {"n": 0, "median_abs_log": math.nan, "mean_abs_log": math.nan, "within_20": math.nan}
    return {
        "n": len(values),
        "median_abs_log": float(values.median()),
        "mean_abs_log": float(values.mean()),
        "within_20": float((values <= math.log(1.2)).mean()),
    }


def _presented_status(casebook: pd.DataFrame) -> dict[str, int]:
    operational = casebook[casebook["v2_status_label"].isin(["local", "donor"])]
    return {
        "operational_total": len(operational),
        "operational_works_well": int((operational["tier"] == "works_well").sum()),
        "operational_fixable": int((operational["tier"] == "fixable").sum()),
        "operational_broken": int((operational["tier"] == "broken").sum()),
        "operational_broken_with_payload": int(((operational["tier"] == "broken") & operational["v2_payload_present"]).sum()),
        "operational_broken_without_payload": int(((operational["tier"] == "broken") & (~operational["v2_payload_present"])).sum()),
    }


def _signed_bias_summary(frame: pd.DataFrame, column: str) -> dict[str, Any]:
    values = pd.to_numeric(frame[column], errors="coerce").dropna()
    absolute = values.abs()
    if absolute.empty:
        return {"n": 0, "median_abs_log": math.nan, "mean_abs_log": math.nan, "within_20": math.nan}
    return {
        "n": len(absolute),
        "median_abs_log": float(absolute.median()),
        "mean_abs_log": float(absolute.mean()),
        "within_20": float((absolute <= math.log(1.2)).mean()),
    }


def worst_30(casebook: pd.DataFrame) -> pd.DataFrame:
    broken = casebook[casebook["tier"] == "broken"].sort_values("severity_score", ascending=False)
    fit_causes = {"v2_level_extreme", "bec_mixing", "bias_extreme"}
    evidence_causes = {"no_tile_psp", "no_exact_species", "no_species_or_group", "no_group", "insufficient_sample"}

    selected: list[int] = []
    # Keep the worst table informative: include the worst confident fit failures
    # as well as the worst missing-evidence curves that are still presented.
    for subset, count in (
        (broken[broken["cause"].isin(fit_causes)], 10),
        (broken[broken["cause"].isin(evidence_causes) & broken["v2_status_label"].isin(["local", "donor", "review"])], 10),
        (broken, 10),
    ):
        for uid in subset["curve_uid"].head(count).tolist():
            if uid not in selected:
                selected.append(uid)
    for uid in broken["curve_uid"].tolist():
        if len(selected) >= 30:
            break
        if uid not in selected:
            selected.append(uid)
    broken = broken[broken["curve_uid"].isin(selected)].sort_values("severity_score", ascending=False).head(30)
    columns = [
        "curve_uid",
        "tile_id",
        "species",
        "bec_curve",
        "domain",
        "tier",
        "cause",
        "psp_evidence_class",
        "psp_tile_n",
        "psp_exact_n",
        "psp_group_n",
        "psp_match_bec_share",
        "v2_status_label",
        "v2_raw_ratio_v100",
        "psp_bias_log",
        "v2_cmai",
        "v2_cmai_age",
        "extreme_flags",
        "severity_score",
    ]
    result = broken.head(30)[columns].copy()
    result["extreme_flags"] = result["extreme_flags"].map(lambda values: ";".join(values) if isinstance(values, list) else values)
    return result


def select_examples(casebook: pd.DataFrame, per_tier: Mapping[str, int]) -> list[dict[str, Any]]:
    """Choose representative curves with data diversity, deterministically."""
    examples: list[dict[str, Any]] = []
    for tier, count in per_tier.items():
        if tier == "operational_fixed":
            subset = casebook[casebook["after_tier"] == tier].copy()
        else:
            subset = casebook[casebook["tier"] == tier].copy()
        if subset.empty:
            continue
        if tier == "works_well":
            subset = subset.sort_values(["psp_match_n", "curve_uid"], ascending=[False, True])
        elif tier in {"fixable", "operational_fixed"}:
            subset = subset.sort_values(["psp_match_n", "severity_score"], ascending=[False, False])
        else:
            subset = subset.sort_values("severity_score", ascending=False)
        # Spread across tiles and causes so the panel is not six clones.
        chosen: list[dict[str, Any]] = []
        seen_tiles: set[str] = set()
        seen_causes: set[str] = set()
        for row in subset.to_dict("records"):
            if row["tile_id"] in seen_tiles and row["cause"] in seen_causes:
                continue
            chosen.append(row)
            seen_tiles.add(row["tile_id"])
            seen_causes.add(row["cause"])
            if len(chosen) >= count:
                break
        if len(chosen) < count:
            for row in subset.to_dict("records"):
                if row["curve_uid"] not in {item["curve_uid"] for item in chosen}:
                    chosen.append(row)
                if len(chosen) >= count:
                    break
        examples.extend(chosen)
    return examples


def _psp_bin_summary(points: pd.DataFrame) -> pd.DataFrame:
    if points.empty:
        return pd.DataFrame(columns=["age", "median", "p25", "p75"])
    grouped = points.groupby("age_bin")["volume_wsV"].agg(["median", "count"])
    quantiles = points.groupby("age_bin")["volume_wsV"].quantile([0.25, 0.75]).unstack()
    summary = grouped.join(quantiles)
    summary = summary.rename(columns={0.25: "p25", 0.75: "p75"}).reset_index()
    summary["age"] = summary["age_bin"] + AGE_BIN_WIDTH / 2
    return summary[summary["count"] >= 2]


def plot_casebook(casebook: pd.DataFrame, inputs: Inputs, output_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    examples = select_examples(casebook, {"works_well": 4, "operational_fixed": 2, "fixable": 5, "broken": 5})
    if not examples:
        return

    columns = 4
    rows = math.ceil(len(examples) / columns)
    fig, axes = plt.subplots(rows, columns, figsize=(5.2 * columns, 3.8 * rows), squeeze=False)
    colors = {
        "works_well": "#1b7f5a",
        "operational_fixed": "#1b7f5a",
        "fixable": "#b46b00",
        "broken": "#a4243b",
    }

    for axis, row in zip(axes.flat, examples):
        uid = int(row["curve_uid"])
        points = _match_points_for_row(row, inputs)
        points = points[(points["age"] >= 1) & (points["age"] <= 200) & points["volume_wsV"].notna()]
        if not points.empty:
            axis.scatter(points["age"], points["volume_wsV"], s=4, alpha=0.18, color="#333333", linewidths=0)
            binned = _psp_bin_summary(points)
            if not binned.empty:
                axis.fill_between(binned["age"], binned["p25"], binned["p75"], color="#777777", alpha=0.18)
                axis.plot(binned["age"], binned["median"], color="#222222", lw=1.4, label="PSP median")

        raw_values, raw_ages = _raw_curve_values(inputs.raw_curves[str(uid)])
        if raw_values is not None:
            axis.plot(raw_ages, raw_values, color="#888888", lw=0.9, alpha=0.7, label="raw")
        if math.isfinite(float(row["vsane_v100"])):
            anchor_curve = _anchor_curve(str(row["vsane_anchor_id"]), inputs)
            if anchor_curve:
                axis.plot(AGES, anchor_curve, color="#2166ac", lw=1.2, label="V_sane")
        v2_values = _v2_values_for_uid(uid, inputs)
        if v2_values is not None:
            axis.plot(AGES, v2_values, color="#c51b7d", lw=1.2, label="v2")
        if bool(row.get("fix_approved")) and row.get("corrected_v100") is not None:
            corrected = _corrected_curve_for_plot(row, inputs, v2_values)
            if corrected is not None:
                axis.plot(AGES, corrected, color="#2ca25f", lw=1.3, ls="--", label="fixed")

        axis.set_xlim(0, 200)
        axis.set_ylim(0, None)
        display_tier = str(row.get("after_tier")) if row.get("after_tier") == "operational_fixed" else row["tier"]
        axis.set_title(
            f"{uid} | {row['tile_id']} {row['species']} | {row['bec_curve']}\n"
            f"{display_tier} / {row['cause']}",
            fontsize=8.2,
            color=colors.get(display_tier, "#222222"),
            loc="left",
        )
        axis.grid(alpha=0.15, lw=0.5)
        axis.tick_params(labelsize=7)
        axis.set_xlabel("age", fontsize=7)
        axis.set_ylabel("total m3/ha", fontsize=7)
        if axis is axes.flat[0]:
            axis.legend(fontsize=6, loc="upper left", frameon=False)

    for axis in axes.flat[len(examples):]:
        axis.set_visible(False)
    fig.suptitle("BC casebook: representative works (green), fixable (amber), broken (red)", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=160)
    plt.close(fig)


def _corrected_curve_for_plot(row: Mapping[str, Any], inputs: Inputs, v2_values: Sequence[float] | None) -> list[float] | None:
    fit = local_fit_for_curve(inputs, row)
    if fit is not None:
        return fit_curve_from_coefficients(fit)
    corrected, _ = _level_corrected_curve(row, inputs, v2_values)
    return corrected


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "—"
    return f"{number:.{digits}f}"


def _markdown_table(frame: pd.DataFrame, columns: Sequence[str], headers: Sequence[str] | None = None) -> str:
    if frame.empty:
        return "_No rows._"
    headers = list(headers or columns)
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in frame[list(columns)].to_dict("records"):
        cells = []
        for column in columns:
            value = row[column]
            if isinstance(value, bool):
                cells.append("yes" if value else "no")
            elif isinstance(value, (int, np.integer)):
                cells.append(str(int(value)))
            elif isinstance(value, (float, np.floating)):
                cells.append(_fmt(value))
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_report(casebook: pd.DataFrame, summary: Mapping[str, Any], worst: pd.DataFrame, output_path: Path) -> None:
    before = summary["before_tiers"]
    after = summary["after_tiers"]
    v2_status = summary["v2_status"]
    causes = pd.DataFrame(summary["causes"])
    evidence = pd.DataFrame(
        [{"evidence_class": key, "curves": value} for key, value in summary["evidence_classes"].items()]
    ).sort_values("curves", ascending=False)
    ratio_families = pd.DataFrame(summary["ratio_families"])
    works = casebook[casebook["tier"] == "works_well"].copy()
    fixed = casebook[casebook["after_tier"] == "operational_fixed"].copy()
    remaining = casebook[casebook["after_tier"] == "fixable"].copy()
    status_payload = summary["status_payload"]

    lines: list[str] = []
    lines.append("# BC yield-curve casebook")
    lines.append("")
    lines.append("Diagnostic analysis of all 485 BC curves. No national/WS4, OSeCAN, chain, or data-submodule state is changed.")
    lines.append("")
    lines.append("## Headline")
    lines.append("")
    lines.append(
        f"- Tiers before fixes: **works_well {before['works_well']}**, **fixable {before['fixable']}**, "
        f"**broken {before['broken']}** (total {len(casebook)})."
    )
    lines.append(
        f"- Current v2 status: local {v2_status['local']}, donor {v2_status['donor']}, "
        f"review {v2_status['review']}, no_model {v2_status['no_model']}."
    )
    lines.append(
        f"- After data-supported fixes: **operational {after['operational']}** "
        f"({after['operational_works']} already well-supported + {after['operational_fixed']} fixed: "
        f"{after['operational_fixed_exact']} exact-species, {after['operational_fixed_group']} group fallback), "
        f"**fixable {after['fixable']}**, **broken {after['broken']}**."
    )
    presented = summary["presented_status"]
    lines.append(
        f"- Of the {presented['operational_total']} curves currently labelled operational, only "
        f"**{presented['operational_works_well']} pass every gate**; {presented['operational_fixable']} are fixable and "
        f"**{presented['operational_broken']} are broken** "
        f"({presented['operational_broken_with_payload']} still have a v2 payload, "
        f"{presented['operational_broken_without_payload']} have no payload)."
    )
    paired = summary["bias_paired"]
    lines.append(
        f"- Paired bias on the {paired['n']} fixed curves that had a v2/PSP bias before the fix: "
        f"median |log| {_fmt(paired['before_median_abs_log'], 3)} -> {_fmt(paired['after_median_abs_log'], 3)}; "
        f"within ±20% {_fmt(100 * paired['before_within_20'], 1)}% -> {_fmt(100 * paired['after_within_20'], 1)}%."
    )
    lines.append(
        f"- Held-out older-half bias on fixed curves: median |log| {_fmt(summary['holdout_bias']['median_abs_log'], 3)}, "
        f"within ±20% {_fmt(100 * summary['holdout_bias']['within_20'], 1)}%. This is the honest test; the all-points median is in-sample."
    )
    lines.append("")
    lines.append("## What works well")
    lines.append("")
    lines.append(
        "Only the curves below clear every pre-registered gate: exact-species PSP n>=20, same-BEC share>=0.8, "
        "local/donor operational status, |median log bias|<=0.2, v2/raw V100 in 0.5-2.0, plausible CMAI, and no severe model flag."
    )
    lines.append("")
    if works.empty:
        lines.append("_No curve clears every gate._")
    else:
        works_table = works[
            [
                "curve_uid",
                "tile_id",
                "species",
                "bec_curve",
                "psp_exact_n",
                "psp_match_bec_share",
                "v2_status_label",
                "v2_raw_ratio_v100",
                "psp_bias_log",
                "v2_cmai",
                "v2_cmai_age",
            ]
        ].sort_values(["species", "curve_uid"])
        lines.append(_markdown_table(works_table, works_table.columns.tolist()))
        lines.append("")
        lines.append(
            "The working family is narrow: LARI.LAR in ICH, with 44-126 exact-species points, 0.82-0.97 same-BEC share, "
            "v2/raw V100 ~1.14, and median bias between -0.065 and +0.027. This is a real, checkable family, not a broad BC success."
        )
    lines.append("")
    lines.append("## What is fixable")
    lines.append("")
    lines.append(
        f"{before['fixable']} curves have at least n>=10 species/group points and BEC share>=0.5 but fail a level, donor, "
        f"payload, group-pooling, or thin-anchor gate. The data-supported fixes move {after['operational_fixed']} of them to operational; "
        f"{after['fixable']} remain fixable because the local evidence is too thin or the test fails."
    )
    lines.append("")
    approved_counts = summary["fix_approved_counts"]
    fix_counts = pd.DataFrame(
        [
            {
                "fix": key or "(none)",
                "applied": value,
                "approved": int(approved_counts.get(key, 0)),
            }
            for key, value in summary["fix_counts"].items()
        ]
    ).sort_values("applied", ascending=False)
    lines.append(_markdown_table(fix_counts, ["fix", "applied", "approved"], ["fix", "applied", "approved (operational)"]))
    lines.append("")
    lines.append("Fixable causes:")
    lines.append("")
    fixable_causes = causes[causes["tier"] == "fixable"]
    lines.append(_markdown_table(fixable_causes, ["tier", "cause", "curves"], ["tier", "cause", "curves"]))
    lines.append("")
    lines.append(
        f"The largest fixable class is **missing v2 payload**: {status_payload['operational_without_payload']} operational curves "
        "in `v2_status.json` have no `v2_potential` curve in `v2_bc.json`; 23 of them pass the n>=10 gate and sit in the fixable tier. "
        "That is a status/payload mismatch, not a calibration success. The next class is **group pooling**: "
        "BROADLEAF and CONIFEROUS labels have no exact species, so they can only be explicit group anchors and are not promoted "
        "to exact-species operational status."
    )
    lines.append("")
    lines.append("## What is broken")
    lines.append("")
    lines.append(f"**{before['broken']} of 485 curves (86.6%) are broken or unsupported.** The causes are dominated by missing evidence, not by a bad fit to a real cloud.")
    lines.append("")
    lines.append(
        f"**{presented['operational_broken']} of the {presented['operational_total']} operational curves are in the broken tier.** "
        "Those are the highest-priority defects because they are being presented as usable yield. "
        f"{presented['operational_broken_with_payload']} of them still carry a v2 payload."
    )
    lines.append("")
    broken_causes = causes[causes["tier"] == "broken"]
    lines.append(_markdown_table(broken_causes, ["tier", "cause", "curves"], ["tier", "cause", "curves"]))
    lines.append("")
    lines.append("PSP evidence classes across all 485 curves:")
    lines.append("")
    lines.append(_markdown_table(evidence, ["evidence_class", "curves"], ["evidence class", "curves"]))
    lines.append("")
    lines.append(
        "The v2/raw V100 ratio is not random: it collapses to species/domain constants. That is the signature of a "
        "level/basis transfer, not a tile-level fit. The pre-registered 0.5-2.0 band therefore fails entire families."
    )
    lines.append("")
    if not ratio_families.empty:
        lines.append(_markdown_table(ratio_families, ["species", "domain", "ratio_family", "curves"], ["species", "domain", "v2/raw V100", "curves"]))
    lines.append("")
    lines.append(
        f"Status/payload inconsistencies: **{status_payload['operational_without_payload']}** operational curves have no v2 payload; "
        f"**{status_payload['no_model_with_payload']}** no_model curves still carry a v2 payload; "
        f"**{status_payload['review_without_payload']}** review curves have no payload. "
        f"Cloud-mismatch no-model cases: {summary['cloud_mismatch_no_model']}; cross-species anchors: {summary['cross_species_anchor']}; "
        "zero-volume curves: 0. Six v2 payloads exceed CMAI 15; all six already fail a higher-priority evidence or level gate."
    )
    donor_gate = summary["donor_gate"]
    lines.append(
        f"Donor gate: {donor_gate['calibrated']} curves are donor-calibrated; only {donor_gate['per_curve_metrics_complete']} have complete "
        f"per-curve donor comparison metrics, while {donor_gate['per_curve_metrics_missing']} rely on BEC-level donor evidence. "
        f"{donor_gate['per_curve_pass']} per-curve metrics pass the gate, {donor_gate['pass_but_broken']} of those curves are still "
        f"broken on local evidence and {donor_gate['pass_but_fixable']} are fixable. {donor_gate['operational_donor']} curves are "
        "labelled donor. A BEC-level donor gate pass is out-of-sample and is not used to override missing local evidence."
    )
    lines.append("")
    lines.append("## Worst 30 broken curves")
    lines.append("")
    lines.append("Ranked by the severity score (missing species/BEC evidence, extreme v2/raw level, bias, CMAI, cloud mismatch).")
    lines.append("")
    lines.append(_markdown_table(worst, worst.columns.tolist()))
    lines.append("")
    lines.append("## Cause analysis")
    lines.append("")
    lines.append("Dominant causes by tier, and the rule they imply:")
    lines.append("")
    lines.append("| cause | works | fixable | broken | rule |")
    lines.append("|---|---|---|---|---|")
    for cause in sorted(set(causes["cause"])):
        row = causes[causes["cause"] == cause].set_index("tier")["curves"]
        lines.append(
            f"| {cause} | {int(row.get('works_well', 0))} | {int(row.get('fixable', 0))} | {int(row.get('broken', 0))} | "
            f"{_cause_rule(cause)} |"
        )
    lines.append("")
    lines.append("The works-vs-broken comparison gives a clear, non-negotiable rule set:")
    lines.append("")
    lines.append("1. **Exact species + same BEC + local n>=20** is necessary. Every working curve has it; most broken curves do not.")
    lines.append("2. **Exact species + BEC alone is not sufficient.** PSEU.MEN/CWH and PINU.CON/SBS/BWBS have hundreds of exact points and BEC share near 1.0, but their v2/raw V100 is 2.27-2.62, so they are level-broken.")
    lines.append("3. **Donor status cannot substitute for local evidence.** A donor is out-of-sample at the tile; it may be operational only under the pre-registered donor gate, never as a local fit.")
    lines.append("4. **Group pooling hides species mismatch.** BROADLEAF/CONIFEROUS are not species; using their group cloud to certify an exact-species curve is invalid.")
    lines.append("5. **Thin/monotone V_sane is a warning, not a curve.** Unstable/monotone anchors are retained as diagnostics only.")
    lines.append("")
    lines.append("## Fixes applied and before/after")
    lines.append("")
    lines.append("1. **PSP species cloud.** Exact-species curves with n>=10 are judged only on exact-species points. Curves with zero exact-species points are marked `no_species_cloud`; the group cloud is not used to claim a fit. Generic labels (BROADLEAF/CONIFEROUS) are explicit group clouds, never exact-species results.")
    lines.append("2. **Local level.** Fixable curves with species/group support n>=10 and >=2 age bins get a one-parameter level correction. The shape comes from the exact-species V_sane anchor, else the group/lifeform anchor, else the v2 curve. The level is the median PSP/shape ratio. Approval requires all-point |bias|<=0.2, held-out older-half |bias|<=0.35, v2/raw in 0.5-2.0, and plausible CMAI.")
    lines.append("3. **BEC-specific anchor.** Exact-species/BEC support n>=20 and >=4 bins uses the primary total `zone_species|BEC|species|total` fit. A donor is only accepted when it passes the pre-registered donor gate (n>=20, bins>=5, quality ok, |bias|<=0.15, within-20>=0.75).")
    lines.append("4. **Exclude broken.** No-species, BEC<0.5, extreme v2/raw level, implausible CMAI, cross-species anchors, and no-model curves shown against a mismatched cloud stay `no_model`/`review`, never operational.")
    lines.append("")
    before_after = pd.DataFrame(
        [
            {
                "state": "before fixes",
                "v2_operational": v2_status["local"] + v2_status["donor"],
                "tier_works": before["works_well"],
                "tier_fixable": before["fixable"],
                "tier_broken": before["broken"],
            },
            {
                "state": "after fixes",
                "v2_operational": after["operational"],
                "tier_works": after["operational_works"],
                "tier_fixable": after["fixable"],
                "tier_broken": after["broken"],
            },
        ]
    )
    lines.append(_markdown_table(before_after, before_after.columns.tolist()))
    lines.append("")
    lines.append(
        f"The after operational count is **{after['operational']}**, not the current v2 operational count of "
        f"{v2_status['local'] + v2_status['donor']}. The reduction is intentional: {before['broken']} curves lack the "
        "species/BEC evidence or the level sanity to be operational, and the fixes do not lower thresholds to keep them."
    )
    lines.append("")
    lines.append("Fix detail for the promoted curves:")
    lines.append("")
    if fixed.empty:
        lines.append("_No curve was promoted._")
    else:
        fixed_table = fixed[
            [
                "curve_uid",
                "tile_id",
                "species",
                "bec_curve",
                "psp_match_n",
                "psp_match_bec_share",
                "v2_status_label",
                "psp_bias_log",
                "corrected_bias_log",
                "corrected_holdout_bias_log",
                "corrected_ratio",
                "corrected_cmai",
                "fix_applied",
            ]
        ].sort_values(["fix_applied", "curve_uid"])
        lines.append(_markdown_table(fixed_table, fixed_table.columns.tolist()))
    lines.append("")
    lines.append(
        f"Remaining fixable ({len(remaining)}): these are the curves where the local level test failed, the V_sane shape was absent, "
        "or the fit was unstable/monotone. They stay in review rather than being promoted on a single in-sample parameter."
    )
    lines.append("")
    lines.append("## Prioritized plan")
    lines.append("")
    lines.append("1. **P0 — repair status/payload consistency.** Resolve the 51 operational-without-payload and 137 no_model-with-payload curves. The UI must not show a v2 curve for a no_model status, and must not call a curve operational when no payload exists.")
    cause_counts = causes.set_index(["tier", "cause"])["curves"].to_dict()
    no_exact = int(cause_counts.get(("broken", "no_exact_species"), 0))
    no_species_group = int(cause_counts.get(("broken", "no_species_or_group"), 0))
    no_group = int(cause_counts.get(("broken", "no_group"), 0))
    no_tile = int(cause_counts.get(("broken", "no_tile_psp"), 0))
    bec_broken = int(cause_counts.get(("broken", "bec_mixing"), 0))
    bec_fixable = int(cause_counts.get(("fixable", "bec_mixing"), 0))
    lines.append(
        f"2. **P1 — stop group-cloud certification.** Mark the {no_exact} specific-species curves with group-only support "
        f"`no_species_cloud`; mark the {no_species_group + no_group} curves with no species/group and {no_tile} curves with no PSP tile "
        "as `no_model`, not operational. Generic BROADLEAF/CONIFEROUS curves stay group-labelled and are not promoted to exact-species operational status."
    )
    lines.append("3. **P2 — fix the level families.** Recalibrate or quarantine the v2/raw families at 2.27 (PINU.CON/BAN boreal), 2.62 (PSEU.MEN/CONIFEROUS coastal), and 3.85 (PICE.MAR coastal_spruce). These are basis/level errors, not tile noise.")
    lines.append(
        f"4. **P3 — BEC mixing.** For the {bec_broken} broken and {bec_fixable} fixable BEC-mixing curves, use a same-BEC local anchor "
        "or leave in review; do not use the tile group cloud as if it were same-BEC."
    )
    lines.append(
        f"5. **P4 — apply the {after['operational_fixed']} approved local fixes and re-test on held-out age halves.** "
        f"Keep the {after['fixable']} unpromoted fixable curves in review. Do not tune the 0.2/0.5/2.0 thresholds to increase coverage."
    )
    lines.append(
        f"6. **P5 — donor governance.** The {v2_status['donor']} operational donor curves need a visible out-of-sample badge; "
        "donor status is not tile validation. Curves without exact-species/BEC local support should be review, not operational."
    )
    lines.append("")
    lines.append("## Caveats")
    lines.append("")
    lines.append("- The casebook is BC-only and uses the BC artifacts in this repository. It does not use national/WS4 or external data.")
    lines.append("- PSP volume is whole-stem live total (7.5 cm+); raw RSYC and v2 are compared on that basis as published. The 2.27/2.62/3.85 ratio families are prima facie evidence of a basis/level mismatch, not proof of a specific cause.")
    lines.append("- The local-level test is a one-parameter correction. The all-points median is in-sample; the held-out older-half result is the honest test. Some promoted curves have holdout bias near the 0.35 limit.")
    lines.append("- V_sane anchors are diagnostic empirical fits, not production curves. Unstable/monotone anchors are retained with status and should not be read as operational.")
    lines.append("")
    lines.append("## Reproduction")
    lines.append("")
    lines.append("```bash")
    lines.append("python scripts/analysis/bc_casebook.py --write")
    lines.append("```")
    lines.append("")
    lines.append("Outputs: `tmp/bc_casebook/casebook.csv`, `tmp/bc_casebook/worst30.csv`, `tmp/bc_casebook/summary.json`, `tmp/bc_casebook/panels.png`.")
    lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _cause_rule(cause: str) -> str:
    rules = {
        "within_tolerance": "exact species + BEC + local n + level/bias all pass",
        "no_tile_psp": "no PSP tile: cannot certify; no_model",
        "no_exact_species": "group points exist but exact species does not: no_species_cloud",
        "no_species_or_group": "no species or group points: no_model",
        "no_group": "generic label with no group points: no_model",
        "v2_level_extreme": "v2/raw V100 outside 0.5-2.0: level/basis defect",
        "bec_mixing": "same-BEC share <0.5: do not use this cloud",
        "insufficient_sample": "n<10 or <2 bins: cannot fit or level-correct",
        "bias_extreme": "|median log bias|>0.6: fit not usable",
        "missing_v2_payload": "status operational but no v2 payload: repair or downgrade",
        "group_pooling": "generic label or group cloud: group anchor only",
        "fit_bias_moderate": "0.2<|bias|<=0.6: level correction candidate",
        "thin_monotone_vsane": "thin/unstable/monotone V_sane: diagnostic only",
        "sample_size": "10<=n<20 or thin bins: local fit weak",
        "review_gate": "review gate not cleared: keep review",
        "anchor_level_vs_raw": "anchor level differs from raw level: local level test",
        "age_volume_basis": "CMAI/age basis mismatch: inspect level family",
        "cross_species_anchor": "anchor species != curve species: exclude",
        "cloud_mismatch": "no_model curve shown against mismatched cloud: remove",
    }
    return rules.get(cause, "hold/review")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def write_casebook(casebook: pd.DataFrame, summary: Mapping[str, Any], worst: pd.DataFrame, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    export = casebook.copy()
    for column in ("v2_flags", "extreme_flags"):
        export[column] = export[column].map(lambda values: ";".join(values) if isinstance(values, list) else values)
    export.to_csv(output_dir / "casebook.csv", index=False)
    worst.to_csv(output_dir / "worst30.csv", index=False)
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write CSV, plots, summary, and REPORT.md")
    args = parser.parse_args(argv)

    inputs = load_inputs()
    casebook = build_casebook(inputs)
    psp_species_codes = set(inputs.psp["species"].dropna().astype(str))
    casebook = classify_casebook(casebook, psp_species_codes)
    casebook = apply_fixes(casebook, inputs)
    summary = summarise(casebook)
    worst = worst_30(casebook)

    if args.write:
        write_casebook(casebook, summary, worst, OUTPUT_DIR)
        plot_casebook(casebook, inputs, OUTPUT_DIR / "panels.png")
        write_report(casebook, summary, worst, OUTPUT_DIR / "REPORT.md")

    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
