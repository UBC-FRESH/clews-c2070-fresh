#!/usr/bin/env python3
"""Audit v2 BC/QC total-volume curves against raw RSYC and observed CMAI ranges.

Read-only analysis.  No model, portal, WS4, OSeCAN, chain or data-submodule
changes are made.  v1 is an unfitted, hand-made experimental transform and is
labelled ``experimental_no_fit`` everywhere.  It is descriptive only and is
never a benchmark, pass gate, or validation target for v2.  v2 quality is
judged against raw RSYC and observed PSP/PEP data.

Inputs:
  ui/public/data/yield_curves/v2_bc.json, v2_qc.json
  ui/public/data/yield_curves/province/BC.json, QC.json   (v1 experimental)
  ../tmp/psp_anchor/psp_curve_fits.csv
  ../tmp/qc_pep/qc_curve_fits.csv, ../tmp/qc_pep/qc_ratio_by_age.csv
  workflows/national/transform/config/v2_models.json       (model table)

Outputs (written to the parent workspace's tmp/v2_audit/, uncommitted):
  v2_curve_audit.csv     one row per curve x basis
  v2_audit_summary.csv   flags by province/domain/group/basis
  v2_cmai_audit.png      CMAI distributions and flagged curves
  REPORT.md              counts, QC shape answer, worst cases, fix list

All curves are total volume; merchantable and total bases are never mixed.
CMAI is V(age)/age, with the reported CMAI being its maximum over ages 1-200.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.switch_backend("Agg")

CLEWS = Path(__file__).resolve().parents[3]
ROOT = CLEWS.parent
V2_DIR = CLEWS / "ui" / "public" / "data" / "yield_curves"
PROV_DIR = V2_DIR / "province"
PSP_FITS = ROOT / "tmp" / "psp_anchor" / "psp_curve_fits.csv"
QC_FITS = ROOT / "tmp" / "qc_pep" / "qc_curve_fits.csv"
QC_RATIO = ROOT / "tmp" / "qc_pep" / "qc_ratio_by_age.csv"
MODEL_FLAGS = CLEWS / "workflows" / "national" / "transform" / "config" / "v2_model_flags.json"
OUT = ROOT / "tmp" / "v2_audit"

AGES = np.arange(1, 201, dtype=float)
PROVINCES = ("BC", "QC")
BASES = (
    ("raw", "raw_rsyc"),
    ("v1", "experimental_no_fit"),
    ("v2_potential", "v2_potential_model"),
    ("v2_landscape", "v2_landscape_model"),
)
V2_BASES = ("v2_potential", "v2_landscape")

# Flag columns requested by the audit brief.  Additional diagnostic flags are
# kept separate so the requested counts stay comparable across runs.
CORE_FLAGS = (
    "cmai_age_lt10",
    "cmai_age_gt200",
    "cmai_value_low",
    "cmai_value_high",
    "volume_nonpositive",
    "ratio_extreme",
    "shape_identical",
    "regen_delay",
    "old_age_collapse",
    "extrapolated",
    "no_model",
)
EXTRA_FLAGS = (
    "volume_nonpositive_core",
    "ratio_extreme_mature",
    "regen_delay_loose",
    "cmai_age_outside_obs",
    "cmai_value_outside_obs",
    "zero_at_age10",
    "ratio_at10_lt_0p01",
    "shape_corr_low",
    "peak_age_ge_200",
    "anchor_mismatch",
    "anchor_mismatch_beyond_rounding",
    "anchor_age_not_100",
    "anchor_ratio_field_mismatch",
    "beyond_model_age_max",
    "before_model_age_min",
)

# Curve-level dispositions.  The audit-definition ``unusable_v2`` is kept for
# comparability with the first report; ``hard_unusable`` is the stricter
# operational definition that does not treat a data-supported mature ratio
# extreme as automatically broken.
ZERO_CLASSES = (
    "none",
    "valid_zero_at_age1",
    "invalid_zero_in_fitted_range",
    "invalid_zero_extrapolated_rounding",
    "all_zero_curve",
)
JUVENILE_RATIO_CLASSES = (
    "none",
    "juvenile_ratio_extreme_harmless",
    "juvenile_ratio_extreme_harmful",
)
MATURE_RATIO_CLASSES = (
    "none",
    "mature_ratio_extreme_data_supported",
    "mature_ratio_extreme_unsupported",
)
QC_DELAY_CLASSES = (
    "not_applicable",
    "qc_young_delay_supported",
    "qc_young_delay_exaggerated",
)
QC_SHAPE_CLASSES = ("none", "qc_midage_hump_flattened")
DISPOSITIONS = (
    "no_model",
    "include",
    "include_flagged",
    "review_required",
    "exclude_operational",
)
REVIEW_FLAGS = ("mature_ratio_extreme_data_supported", "cmai_value_high_review")
REVIEW_V2_TO_RAW_MAX = 2.0
OPERATIONAL_POLICIES = ("all_curves", "per_curve", "exclude_all_curves")
RATIO_HARMFUL_FLOOR = 0.01
RATIO_HARMFUL_RAW_VOLUME = 20.0


# ---------------------------------------------------------------------------
# Loading and parsing
# ---------------------------------------------------------------------------

def read_json(path: Path):
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_payload(province: str) -> dict:
    payload = read_json(V2_DIR / f"v2_{province.lower()}.json")
    curves = payload["curves"]
    if not isinstance(curves, dict):
        raise TypeError(f"{province}: curves must be a mapping, got {type(curves)}")
    return curves


def load_v1(province: str) -> dict:
    curves = read_json(PROV_DIR / f"{province}.json")["curves"]
    out = {}
    for uid, rec in curves.items():
        transformed = rec.get("transformed")
        if not transformed:
            raise ValueError(f"{province}/{uid}: missing v1 transformed array")
        ages = [int(pair[0]) for pair in transformed]
        if ages != list(range(1, 201)):
            raise ValueError(f"{province}/{uid}: v1 ages are not 1..200")
        out[str(uid)] = np.asarray([float(pair[1]) for pair in transformed])
    return out


def as_array(value):
    if value is None:
        return None
    arr = np.asarray(value, dtype=float)
    if arr.size != AGES.size:
        raise ValueError(f"expected {AGES.size} ages, got {arr.size}")
    return arr


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def value_at(arr: np.ndarray, age: int) -> float:
    if age < 1 or age > arr.size:
        return float("nan")
    return float(arr[age - 1])


def normalized_shape_corr(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson r of V(age)/V100 between two curves."""
    if a is None or b is None:
        return float("nan")
    valid = np.isfinite(a) & np.isfinite(b)
    if valid.sum() < 10 or a.size < 100 or b.size < 100:
        return float("nan")
    a100, b100 = a[99], b[99]
    if not np.isfinite(a100) or not np.isfinite(b100) or a100 <= 0 or b100 <= 0:
        return float("nan")
    na = a[valid] / a100
    nb = b[valid] / b100
    if np.std(na) == 0 or np.std(nb) == 0:
        return float("nan")
    return float(np.corrcoef(na, nb)[0, 1])


def ratio_metrics(arr: np.ndarray, raw: np.ndarray) -> dict:
    if raw is None:
        return {}
    valid = np.isfinite(arr) & np.isfinite(raw) & (raw > 0)
    ratio = np.full(arr.size, np.nan, dtype=float)
    ratio[valid] = arr[valid] / raw[valid]
    finite = np.isfinite(ratio)
    if not finite.any():
        return {"ratio_min": float("nan"), "ratio_max": float("nan")}
    i_max = int(np.nanargmax(ratio))
    i_min = int(np.nanargmin(ratio))
    mature = ratio[49:200]
    mature_finite = mature[np.isfinite(mature)]
    return {
        "ratio_20": value_at(ratio, 20),
        "ratio_50": value_at(ratio, 50),
        "ratio_100": value_at(ratio, 100),
        "ratio_150": value_at(ratio, 150),
        "ratio_200": value_at(ratio, 200),
        "ratio_10": value_at(ratio, 10),
        "ratio_min": float(np.nanmin(ratio)),
        "ratio_max": float(np.nanmax(ratio)),
        "ratio_range": float(np.nanmax(ratio) - np.nanmin(ratio)),
        "ratio_max_age": float(AGES[i_max]),
        "ratio_min_age": float(AGES[i_min]),
        "ratio_extreme": int((np.nanmax(ratio) > 2.0) or (np.nanmin(ratio) < 0.2)),
        "ratio_extreme_mature": int(
            mature_finite.size > 0
            and ((mature_finite > 2.0).any() or (mature_finite < 0.2).any())
        ),
    }


def anchor_check(raw: np.ndarray, arr, stated_ratio) -> dict:
    """Compare the published 1-decimal arrays' V100 ratio with the model anchor.

    The payload is rounded to one decimal, so the literal 1e-6 test cannot be
    expected to pass.  A conservative rounding tolerance is returned alongside
    the raw error so the report can separate a real anchor failure from
    display rounding.
    """
    if arr is None or raw is None or stated_ratio is None:
        return {
            "v2_over_raw_100": float("nan"),
            "anchor_error": float("nan"),
            "anchor_tolerance": float("nan"),
        }
    raw100 = float(raw[99])
    v100 = float(arr[99])
    if not np.isfinite(raw100) or raw100 <= 0 or not np.isfinite(v100):
        return {
            "v2_over_raw_100": float("nan"),
            "anchor_error": float("nan"),
            "anchor_tolerance": float("nan"),
        }
    observed = v100 / raw100
    error = abs(observed - float(stated_ratio))
    tolerance = 1e-6 + 0.05 * (1.0 + abs(float(stated_ratio))) / raw100
    return {
        "v2_over_raw_100": observed,
        "anchor_error": error,
        "anchor_tolerance": tolerance,
    }


def compute_metrics(arr, raw, basis: str, meta: dict, v1_arr) -> dict:
    row = {}
    if arr is None:
        for key in (
            "v10", "v20", "v50", "v100", "v150", "v200",
            "peak_volume", "peak_age", "cmai_peak", "cmai_age",
            "cmai_at_2", "cmai_at_5", "cmai_at_10",
            "vol_min", "vol_max", "vol_mean", "negative_count", "zero_count",
            "nan_count", "shape_r_vs_raw", "shape_r_vs_v1",
        ):
            row[key] = float("nan")
        row["negative_count"] = 0
        row["zero_count"] = 0
        row["nan_count"] = int(AGES.size)
        row["has_negative"] = 0
        row["has_nan"] = 1
        row["nonpositive_core_count"] = 0
        row["ratio_extreme"] = 0
        row["ratio_extreme_mature"] = 0
        return row

    arr = np.asarray(arr, dtype=float)
    finite = np.isfinite(arr)
    work = np.where(finite, arr, np.nan)
    ages = AGES[: arr.size]

    row["negative_count"] = int((arr < 0).sum())
    row["zero_count"] = int((arr == 0).sum())
    row["nan_count"] = int((~finite).sum())
    row["has_negative"] = int(row["negative_count"] > 0)
    row["has_nan"] = int(row["nan_count"] > 0)
    row["vol_min"] = float(np.nanmin(work)) if finite.any() else float("nan")
    row["vol_max"] = float(np.nanmax(work)) if finite.any() else float("nan")
    row["vol_mean"] = float(np.nanmean(work)) if finite.any() else float("nan")

    for age, key in (
        (10, "v10"), (20, "v20"), (50, "v50"),
        (100, "v100"), (150, "v150"), (200, "v200"),
    ):
        row[key] = value_at(work, age)

    if finite.any():
        peak_idx = int(np.nanargmax(work))
        row["peak_volume"] = float(work[peak_idx])
        row["peak_age"] = float(ages[peak_idx])

        cmai = work / ages
        cmai_idx = int(np.nanargmax(cmai))
        row["cmai_peak"] = float(cmai[cmai_idx])
        row["cmai_age"] = float(ages[cmai_idx])
    else:
        row["peak_volume"] = float("nan")
        row["peak_age"] = float("nan")
        row["cmai_peak"] = float("nan")
        row["cmai_age"] = float("nan")

    row["cmai_at_2"] = value_at(work, 2) / 2 if arr.size >= 2 else float("nan")
    row["cmai_at_5"] = value_at(work, 5) / 5 if arr.size >= 5 else float("nan")
    row["cmai_at_10"] = value_at(work, 10) / 10 if arr.size >= 10 else float("nan")

    row["shape_r_vs_raw"] = (
        1.0 if basis == "raw" else normalized_shape_corr(arr, raw)
    )
    row["shape_r_vs_v1"] = (
        normalized_shape_corr(arr, v1_arr) if v1_arr is not None else float("nan")
    )

    age_range = meta.get("model_age_range")
    if basis in V2_BASES and age_range:
        age_min, age_max = int(age_range[0]), int(age_range[1])
        core = arr[max(0, age_min - 1):min(arr.size, age_max)]
        row["nonpositive_core_count"] = int(np.isfinite(core).any() and (core <= 0).any())
    else:
        row["nonpositive_core_count"] = int(row["negative_count"] + row["zero_count"] > 0)

    if basis in V2_BASES:
        row.update(ratio_metrics(arr, raw))
    return row


def flag_row(row: dict, meta: dict, basis: str) -> dict:
    flags = {f"flag_{name}": 0 for name in CORE_FLAGS + EXTRA_FLAGS}
    is_v2 = basis in V2_BASES
    cmai_peak = row.get("cmai_peak", float("nan"))
    no_model = is_v2 and not np.isfinite(cmai_peak)

    if no_model:
        flags["flag_no_model"] = 1
        for name in CORE_FLAGS + EXTRA_FLAGS:
            if name not in ("no_model",):
                flags[f"flag_{name}"] = 0
        return flags

    def truth(value):
        return bool(np.isfinite(value))

    cmai_age = row.get("cmai_age", float("nan"))
    peak_volume = row.get("peak_volume", float("nan"))
    v200 = row.get("v200", float("nan"))

    flags["flag_cmai_age_lt10"] = int(truth(cmai_age) and cmai_age < 10)
    flags["flag_cmai_age_gt200"] = int(truth(cmai_age) and cmai_age > 200)
    flags["flag_cmai_value_low"] = int(truth(cmai_peak) and cmai_peak < 0.5)
    flags["flag_cmai_value_high"] = int(truth(cmai_peak) and cmai_peak > 12.0)
    flags["flag_volume_nonpositive"] = int(
        row.get("negative_count", 0) + row.get("zero_count", 0) > 0
    )

    if is_v2:
        flags["flag_volume_nonpositive_core"] = int(
            row.get("nonpositive_core_count", 0) > 0
        )
        flags["flag_ratio_extreme"] = int(row.get("ratio_extreme", 0))
        flags["flag_ratio_extreme_mature"] = int(row.get("ratio_extreme_mature", 0))
        flags["flag_extrapolated"] = int(bool(meta.get("extrapolated")))
        age_range = meta.get("model_age_range")
        if age_range:
            flags["flag_beyond_model_age_max"] = int(int(age_range[1]) < 200)
            flags["flag_before_model_age_min"] = int(int(age_range[0]) > 1)
        flags["flag_zero_at_age10"] = int(
            truth(row.get("v10", float("nan"))) and row["v10"] <= 0
        )
        flags["flag_ratio_at10_lt_0p01"] = int(
            truth(row.get("ratio_10", float("nan"))) and row["ratio_10"] < 0.01
        )
        flags["flag_shape_identical"] = int(
            truth(row.get("shape_r_vs_raw", float("nan")))
            and row["shape_r_vs_raw"] > 0.995
            and truth(row.get("ratio_range", float("nan")))
            and row["ratio_range"] < 0.1
        )
        flags["flag_regen_delay"] = int(
            truth(row.get("ratio_20", float("nan")))
            and truth(row.get("ratio_100", float("nan")))
            and row["ratio_20"] < 0.5
            and row["ratio_100"] > 0.9
        )
        flags["flag_regen_delay_loose"] = int(
            truth(row.get("ratio_20", float("nan")))
            and truth(row.get("ratio_100", float("nan")))
            and row["ratio_20"] < 0.5
            and row["ratio_20"] < 0.5 * row["ratio_100"]
        )
        flags["flag_old_age_collapse"] = int(
            truth(v200) and truth(peak_volume) and v200 < 0.4 * peak_volume
        )
        flags["flag_shape_corr_low"] = int(
            truth(row.get("shape_r_vs_raw", float("nan")))
            and row["shape_r_vs_raw"] < 0.95
        )
        flags["flag_peak_age_ge_200"] = int(
            truth(row.get("peak_age", float("nan"))) and row["peak_age"] >= 200
        )
    return flags


# ---------------------------------------------------------------------------
# Observed CMAI ranges (total volume only)
# ---------------------------------------------------------------------------

BC_GROUP_MAP = {
    "pine": ["pine"],
    "spruce_fir": ["spruce", "fir"],
    "conifer_mixed": ["conifer_mixed"],
    "deciduous": ["deciduous"],
    "larch": ["larch"],
}
QC_GROUP_MAP = {
    "spruce_fir": ["spruce_fir"],
    "deciduous": ["intolerant_hardwood"],  # proxy: tolerant hardwood has no usable PEP fit
    "conifer_mixed": ["cedar"],            # proxy: no usable cedar fit -> range unavailable
}


def build_observed_ranges() -> dict:
    ranges = {}
    psp = pd.read_csv(PSP_FITS)
    psp = psp[
        (psp["is_primary"])
        & (psp["volume_basis"] == "total")
        & (psp["fit_level"] == "zone_group")
    ]
    for group, keys in BC_GROUP_MAP.items():
        sub = psp[psp["group_key"].isin(keys)].copy()
        if sub.empty:
            continue
        # The fitted table reports CMAI at 50/100/150 and at volume
        # culmination, not the maximum V/age over the whole fit.  The audit
        # brief uses V/age maximum, so take the maximum of those four
        # reported points and the age at which it occurs.
        value_matrix = sub[["cmai_50", "cmai_100", "cmai_150", "cmai_culmination"]].to_numpy(float)
        age_matrix = np.column_stack([
            np.full(len(sub), 50.0),
            np.full(len(sub), 100.0),
            np.full(len(sub), 150.0),
            sub["culmination_age"].to_numpy(float),
        ])
        best = np.nanargmax(value_matrix, axis=1)
        cmai = np.take_along_axis(value_matrix, best[:, None], axis=1).ravel()
        ages = np.take_along_axis(age_matrix, best[:, None], axis=1).ravel()
        ranges[("BC", group)] = {
            "cmai_age_min": float(np.nanmin(ages)),
            "cmai_age_max": float(np.nanmax(ages)),
            "cmai_age_p10": float(np.nanpercentile(ages, 10)),
            "cmai_age_p90": float(np.nanpercentile(ages, 90)),
            "cmai_value_min": float(np.nanmin(cmai)),
            "cmai_value_max": float(np.nanmax(cmai)),
            "cmai_value_p10": float(np.nanpercentile(cmai, 10)),
            "cmai_value_p90": float(np.nanpercentile(cmai, 90)),
            "n": len(sub),
            "source": "PSP anchor zone_group primary total (CMAI max of 50/100/150/culmination)",
            "note": "CMAI is V/age maximum over the reported points, not CMAI at culmination; unstable/monotone fits included",
        }

    qc = pd.read_csv(QC_FITS)
    qc = qc[
        (qc["is_primary"])
        & (qc["basis"] == "total")
        & (qc["usable"])
    ]
    for group, keys in QC_GROUP_MAP.items():
        sub = qc[qc["species_group"].isin(keys)]
        if sub.empty:
            continue
        ages = sub["cmai_age"].to_numpy(float)
        cmai = sub["cmai"].to_numpy(float)
        note = "QC PEP group/dom_bio/zone_veg usable total fits"
        if group == "deciduous":
            note += "; intolerant_hardwood used as deciduous proxy"
        if group == "conifer_mixed":
            note += "; cedar proxy, no usable cedar fit"
        ranges[("QC", group)] = {
            "cmai_age_min": float(np.nanmin(ages)),
            "cmai_age_max": float(np.nanmax(ages)),
            "cmai_age_p10": float(np.nanpercentile(ages, 10)),
            "cmai_age_p90": float(np.nanpercentile(ages, 90)),
            "cmai_value_min": float(np.nanmin(cmai)),
            "cmai_value_max": float(np.nanmax(cmai)),
            "cmai_value_p10": float(np.nanpercentile(cmai, 10)),
            "cmai_value_p90": float(np.nanpercentile(cmai, 90)),
            "n": len(sub),
            "source": "QC PEP usable total fits",
            "note": note,
        }
    return ranges


# ---------------------------------------------------------------------------
# QC model-ratio comparison
# ---------------------------------------------------------------------------

QC_DOMAIN_TO_ECO = {
    "boreal_moss": ["Pessière à mousses"],
    "boreal_lichen": ["Pessière à lichens"],
    "boreal_mixedwood_white": ["Sapinière à bouleau blanc"],
    "boreal_mixedwood_yellow": ["Sapinière à bouleau jaune"],
    "temperate_hardwood": ["Érablière à bouleau jaune", "Érablière à tilleul"],
}


def qc_model_ratio_table(qc_curves: dict) -> pd.DataFrame:
    ratio_obs = pd.read_csv(QC_RATIO)
    ratio_obs = ratio_obs[
        (ratio_obs["eco_level"] == "dom_bio")
        & (ratio_obs["qc_curve_model"] == "femic5")
        & (ratio_obs["age"].isin([20, 50, 100]))
    ]
    rows = []
    groups = {}
    for rec in qc_curves.values():
        if rec.get("v2_potential") is None:
            continue
        key = (rec["domain"], rec["group"])
        groups.setdefault(key, []).append(rec)
    for (domain, group), recs in sorted(groups.items()):
        eco_names = QC_DOMAIN_TO_ECO.get(domain)
        if not eco_names:
            continue
        obs = ratio_obs[
            (ratio_obs["species_group"] == group)
            & (ratio_obs["eco_name"].isin(eco_names))
        ]
        if obs.empty:
            continue
        ratios = []
        for rec in recs:
            raw = np.asarray(rec["raw"], float)
            v2 = np.asarray(rec["v2_potential"], float)
            ratios.append(v2 / raw)
        med = np.median(np.asarray(ratios), axis=0)
        for age in (20, 50, 100):
            o = obs[obs["age"] == age]
            rows.append({
                "domain": domain,
                "group": group,
                "n_curves": len(recs),
                "age": age,
                "model_ratio": float(med[age - 1]),
                "ratio_fit": float(o["ratio_fit"].median()),
                "ratio_obs_median": float(o["ratio_obs_median"].median()),
                "fit_usable": bool(o["fit_usable"].all()),
                "obs_eco": ", ".join(sorted(o["eco_name"].unique())),
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Curve disposition classification
# ---------------------------------------------------------------------------


def load_model_flags(path: Path = MODEL_FLAGS) -> dict[tuple[str, str, str], dict]:
    """Load the committed model-level disposition flags.

    The flags are a separate config file so a refit of ``v2_models.json`` does
    not silently carry stale judgments.  Every modelled key must be listed.
    """
    payload = read_json(path)
    if payload.get("artifact") != "rsyc_transform_v2_model_flags":
        raise ValueError(f"unexpected v2 model flag artifact in {path}")
    flags = {}
    for item in payload["models"]:
        key = (str(item["province"]), str(item["domain"]), str(item["group"]))
        if key in flags:
            raise ValueError(f"duplicate v2 model flag key: {key}")
        policy = str(item["operational_policy"])
        if policy not in OPERATIONAL_POLICIES:
            raise ValueError(f"{key}: unknown operational policy {policy!r}")
        flags[key] = item
    return flags


def _age_span(ages: np.ndarray) -> str:
    if len(ages) == 0:
        return ""
    low, high = int(ages.min()), int(ages.max())
    return str(low) if low == high else f"{low}-{high}"


def classify_v2_curve(
    rec: dict,
    arr: np.ndarray,
    raw: np.ndarray,
    *,
    province: str,
    metrics: dict,
    model_flags: dict[tuple[str, str, str], dict],
) -> dict:
    """Classify one modelled v2 curve with a reason and a disposition.

    The classification is deliberately data-driven: every threshold is applied
    to the published arrays or to the committed model-level evidence.  It does
    not change a model or tune a curve to pass an audit.
    """
    key = (str(province), str(rec.get("domain")), str(rec.get("group")))
    model_flag = model_flags.get(key, {})
    model_reasons = [str(value) for value in model_flag.get("reasons", [])]
    policy = str(model_flag.get("operational_policy", "per_curve"))
    amin, amax = rec.get("model_age_range") or [1, 200]
    amin, amax = int(amin), int(amax)

    arr = np.asarray(arr, dtype=float)
    raw = np.asarray(raw, dtype=float)
    ratio = np.divide(
        arr,
        raw,
        out=np.full_like(arr, np.nan, dtype=float),
        where=raw > 0.0,
    )

    zero_mask = arr <= 0.0
    zero_class = "none"
    zero_detail = ""
    zero_count = int(zero_mask.sum())
    if zero_count == len(arr):
        zero_class = "all_zero_curve"
        zero_detail = "every published v2 volume is zero"
    elif zero_count:
        zero_ages = AGES[zero_mask]
        inside = bool(((zero_ages >= amin) & (zero_ages <= amax)).any())
        if inside:
            zero_class = "invalid_zero_in_fitted_range"
        elif raw[0] <= 0.0:
            zero_class = "valid_zero_at_age1"
        else:
            zero_class = "invalid_zero_extrapolated_rounding"
        first_age = int(zero_ages.min())
        first_index = first_age - 1
        zero_detail = (
            f"{zero_count} zeros at ages {_age_span(zero_ages)}; "
            f"model range {amin}-{amax}; raw={raw[first_index]:.3f}, "
            f"ratio={ratio[first_index]:.3g} at age {first_age}"
        )

    extreme_mask = (ratio < 0.2) | (ratio > 2.0)
    juvenile_extreme = extreme_mask & (AGES < 50)
    mature_extreme = extreme_mask & (AGES >= 50)
    ratio_min = float(np.nanmin(ratio)) if np.isfinite(ratio).any() else float("nan")
    ratio_max = float(np.nanmax(ratio)) if np.isfinite(ratio).any() else float("nan")
    ratio_min_age = (
        int(AGES[int(np.nanargmin(ratio))]) if np.isfinite(ratio).any() else None
    )
    ratio_max_age = (
        int(AGES[int(np.nanargmax(ratio))]) if np.isfinite(ratio).any() else None
    )
    harmful_mask = (
        (ratio < RATIO_HARMFUL_FLOOR)
        & (raw >= RATIO_HARMFUL_RAW_VOLUME)
        & np.isfinite(ratio)
    )
    harmful_ages = AGES[harmful_mask]

    juvenile_class = "none"
    if juvenile_extreme.any():
        if harmful_mask.any() and harmful_ages.min() < 50:
            juvenile_class = "juvenile_ratio_extreme_harmful"
        else:
            juvenile_class = "juvenile_ratio_extreme_harmless"

    mature_class = "none"
    if mature_extreme.any():
        if "mature_ratio_extreme_data_supported" in model_reasons:
            mature_class = "mature_ratio_extreme_data_supported"
        else:
            mature_class = "mature_ratio_extreme_unsupported"

    hard_reasons = []
    if zero_class in {"invalid_zero_in_fitted_range", "all_zero_curve"}:
        hard_reasons.append(zero_class)
    if not np.isfinite(metrics.get("cmai_peak", float("nan"))):
        hard_reasons.append("nonfinite_cmai")
    if int(metrics.get("flag_cmai_age_lt10", 0) or 0):
        hard_reasons.append("cmai_age_lt10")
    if int(metrics.get("flag_old_age_collapse", 0) or 0):
        hard_reasons.append("old_age_collapse")

    if "qc_young_delay_exaggerated" in model_reasons:
        qc_delay = "qc_young_delay_exaggerated"
    elif "qc_young_delay_supported" in model_reasons:
        qc_delay = "qc_young_delay_supported"
    else:
        qc_delay = "not_applicable"
    qc_shape = (
        "qc_midage_hump_flattened"
        if "qc_midage_hump_flattened" in model_reasons
        else "none"
    )

    operational_eligible = True
    disposition_reason = ""
    if policy == "exclude_all_curves":
        operational_eligible = False
        disposition_reason = "model_excluded:" + (
            model_reasons[0] if model_reasons else "no_reason"
        )
    elif zero_class in {
        "invalid_zero_in_fitted_range",
        "invalid_zero_extrapolated_rounding",
        "all_zero_curve",
    }:
        operational_eligible = False
        disposition_reason = zero_class
    elif juvenile_class == "juvenile_ratio_extreme_harmful":
        operational_eligible = False
        disposition_reason = "juvenile_ratio_extreme_harmful"
    elif hard_reasons:
        operational_eligible = False
        disposition_reason = "hard_unusable:" + "+".join(hard_reasons)

    flagged = bool(
        model_reasons
        or juvenile_class != "none"
        or mature_class != "none"
        or qc_delay != "not_applicable"
        or qc_shape != "none"
        or hard_reasons
    )
    if not operational_eligible:
        disposition = "exclude_operational"
    elif flagged:
        disposition = "include_flagged"
    else:
        disposition = "include"

    if disposition in {"include", "include_flagged"} and any(
        flag in model_reasons for flag in REVIEW_FLAGS
    ):
        v2_max = float(np.nanmax(arr)) if np.isfinite(arr).any() else 0.0
        raw_max = float(np.nanmax(raw)) if np.isfinite(raw).any() else 0.0
        if raw_max <= 0.0 or v2_max > REVIEW_V2_TO_RAW_MAX * raw_max:
            operational_eligible = False
            disposition = "review_required"
            disposition_reason = "review_required:v2_max_exceeds_2x_raw"

    return {
        "zero_class": zero_class,
        "zero_count_payload": zero_count,
        "zero_detail": zero_detail,
        "ratio_min": ratio_min,
        "ratio_min_age": ratio_min_age,
        "ratio_max": ratio_max,
        "ratio_max_age": ratio_max_age,
        "ratio_extreme_count": int(extreme_mask.sum()),
        "ratio_extreme_ages": _age_span(AGES[extreme_mask]),
        "juvenile_ratio_class": juvenile_class,
        "mature_ratio_class": mature_class,
        "harmful_ratio_ages": _age_span(harmful_ages),
        "hard_unusable": int(bool(hard_reasons)),
        "hard_unusable_reasons": "+".join(hard_reasons),
        "qc_young_delay_class": qc_delay,
        "qc_shape_class": qc_shape,
        "model_operational_policy": policy,
        "model_flag_reasons": "+".join(model_reasons),
        "operational_eligible": int(operational_eligible),
        "disposition": disposition,
        "disposition_reason": disposition_reason,
    }


# ---------------------------------------------------------------------------
# Audit table
# ---------------------------------------------------------------------------

def build_audit_table() -> tuple[pd.DataFrame, dict]:
    observed = build_observed_ranges()
    model_flags = load_model_flags()
    frames = []
    for province in PROVINCES:
        curves = load_payload(province)
        v1_map = load_v1(province)
        for uid in sorted(curves, key=lambda x: int(x)):
            rec = curves[uid]
            raw = as_array(rec.get("raw"))
            v1_arr = v1_map.get(uid)
            if raw is None:
                raise ValueError(f"{province}/{uid}: raw array missing")
            bases = {
                "raw": raw,
                "v1": v1_arr,
                "v2_potential": as_array(rec.get("v2_potential")),
                "v2_landscape": as_array(rec.get("v2_landscape")),
            }
            anchor_p = anchor_check(raw, bases["v2_potential"], rec.get("r100_potential"))
            anchor_l = anchor_check(raw, bases["v2_landscape"], rec.get("r100_landscape"))
            anchor_age_ok = int(rec.get("anchor_age") == 100)
            anchor_ratio_field_ok = int(
                rec.get("anchor_ratio") is not None
                and rec.get("r100_potential") is not None
                and abs(float(rec["anchor_ratio"]) - float(rec["r100_potential"])) <= 1e-12
            )
            raw_metrics = compute_metrics(raw, raw, "raw", rec, v1_arr)
            obs = observed.get((province, rec["group"]))
            for basis, status in BASES:
                arr = bases[basis]
                metrics = compute_metrics(arr, raw, basis, rec, v1_arr)
                flags = flag_row(metrics, rec, basis)
                row = {
                    "curve_uid": int(uid),
                    "province": province,
                    "domain": rec.get("domain"),
                    "group": rec.get("group"),
                    "species": rec.get("species"),
                    "species_group": rec.get("species_group"),
                    "model_id": rec.get("model_id"),
                    "quality": rec.get("quality"),
                    "profile_quality": rec.get("profile_quality"),
                    "extrapolated": bool(rec.get("extrapolated")),
                    "model_age_min": (rec.get("model_age_range") or [None, None])[0],
                    "model_age_max": (rec.get("model_age_range") or [None, None])[1],
                    "r100": rec.get("r100"),
                    "r100_potential": rec.get("r100_potential"),
                    "r100_landscape": rec.get("r100_landscape"),
                    "anchor_age": rec.get("anchor_age"),
                    "anchor_ratio": rec.get("anchor_ratio"),
                    "anchor_source": rec.get("anchor_source"),
                    "basis": basis,
                    "basis_status": status,
                    "v1_experimental_no_fit": int(basis == "v1"),
                    "is_model_estimate": int(basis in V2_BASES and arr is not None),
                }
                row.update(metrics)
                row["cmai_age_shift_vs_raw"] = (
                    metrics.get("cmai_age", np.nan) - raw_metrics["cmai_age"]
                )
                row["cmai_value_shift_vs_raw"] = (
                    metrics.get("cmai_peak", np.nan) - raw_metrics["cmai_peak"]
                )
                row["peak_age_shift_vs_raw"] = (
                    metrics.get("peak_age", np.nan) - raw_metrics["peak_age"]
                )
                row.update(flags)
                if basis in V2_BASES and arr is not None:
                    row.update(
                        classify_v2_curve(
                            rec,
                            arr,
                            raw,
                            province=province,
                            metrics={**metrics, **flags},
                            model_flags=model_flags,
                        )
                    )
                anchor_metrics = (
                    anchor_p if basis == "v2_potential"
                    else anchor_l if basis == "v2_landscape"
                    else {"v2_over_raw_100": float("nan"),
                          "anchor_error": float("nan"),
                          "anchor_tolerance": float("nan")}
                )
                row["anchor_mode"] = (
                    "potential" if basis == "v2_potential"
                    else "landscape" if basis == "v2_landscape"
                    else ""
                )
                row["r100_stated"] = (
                    rec.get("r100_potential") if basis == "v2_potential"
                    else rec.get("r100_landscape") if basis == "v2_landscape"
                    else np.nan
                )
                row.update(anchor_metrics)
                row["flag_anchor_mismatch"] = int(
                    basis in V2_BASES
                    and np.isfinite(row["anchor_error"])
                    and row["anchor_error"] > 1e-6
                )
                row["flag_anchor_mismatch_beyond_rounding"] = int(
                    basis in V2_BASES
                    and np.isfinite(row["anchor_error"])
                    and np.isfinite(row["anchor_tolerance"])
                    and row["anchor_error"] > row["anchor_tolerance"]
                )
                row["flag_anchor_age_not_100"] = int(
                    basis in V2_BASES and not anchor_age_ok
                )
                row["flag_anchor_ratio_field_mismatch"] = int(
                    basis in V2_BASES and not anchor_ratio_field_ok
                )

                if obs is not None:
                    for key in (
                        "cmai_age_min", "cmai_age_max", "cmai_age_p10",
                        "cmai_age_p90", "cmai_value_min", "cmai_value_max",
                        "cmai_value_p10", "cmai_value_p90", "n", "source", "note",
                    ):
                        row[f"obs_{key}"] = obs[key]
                    age = metrics.get("cmai_age", np.nan)
                    val = metrics.get("cmai_peak", np.nan)
                    row["flag_cmai_age_outside_obs"] = int(
                        np.isfinite(age)
                        and (age < obs["cmai_age_min"] or age > obs["cmai_age_max"])
                    )
                    row["flag_cmai_value_outside_obs"] = int(
                        np.isfinite(val)
                        and (val < obs["cmai_value_min"] or val > obs["cmai_value_max"])
                    )
                else:
                    for key in (
                        "cmai_age_min", "cmai_age_max", "cmai_age_p10",
                        "cmai_age_p90", "cmai_value_min", "cmai_value_max",
                        "cmai_value_p10", "cmai_value_p90", "n", "source", "note",
                    ):
                        row[f"obs_{key}"] = np.nan
                    row["obs_n"] = 0
                    row["obs_source"] = ""
                    row["obs_note"] = ""
                    row["flag_cmai_age_outside_obs"] = np.nan
                    row["flag_cmai_value_outside_obs"] = np.nan

                # "Hard unusable" deliberately excludes the juvenile ratio<0.2
                # flag: almost every delayed curve has that, and it is a
                # warning about the first decades, not a broken mature curve.
                hard_core = (
                    flags["flag_no_model"]
                    or flags["flag_volume_nonpositive_core"]
                    or flags["flag_ratio_extreme_mature"]
                    or flags["flag_cmai_age_lt10"]
                    or flags["flag_old_age_collapse"]
                    or not np.isfinite(metrics.get("cmai_peak", np.nan))
                )
                hard_any_age = (
                    flags["flag_no_model"]
                    or flags["flag_volume_nonpositive"]
                    or flags["flag_ratio_extreme_mature"]
                    or flags["flag_cmai_age_lt10"]
                    or flags["flag_old_age_collapse"]
                    or not np.isfinite(metrics.get("cmai_peak", np.nan))
                )
                row["unusable_v2"] = int(
                    basis in V2_BASES and arr is not None and hard_core
                )
                row["unusable_v2_any_age"] = int(
                    basis in V2_BASES and arr is not None and hard_any_age
                )
                row["unusable_no_model"] = int(flags["flag_no_model"])
                row["unusable_nonpositive"] = int(
                    basis in V2_BASES and flags["flag_volume_nonpositive"]
                )
                row["unusable_ratio_any"] = int(
                    basis in V2_BASES and flags["flag_ratio_extreme"]
                )
                row["unusable_ratio_mature"] = int(
                    basis in V2_BASES and flags["flag_ratio_extreme_mature"]
                )
                row["unusable_cmai_high"] = int(
                    basis in V2_BASES and flags["flag_cmai_value_high"]
                )
                row["unusable_cmai_early"] = int(
                    basis in V2_BASES and flags["flag_cmai_age_lt10"]
                )
                row["unusable_obs_outlier"] = int(
                    basis in V2_BASES
                    and (
                        (isinstance(row.get("flag_cmai_age_outside_obs"), (int, np.integer))
                         and row["flag_cmai_age_outside_obs"] == 1)
                        or (isinstance(row.get("flag_cmai_value_outside_obs"), (int, np.integer))
                            and row["flag_cmai_value_outside_obs"] == 1)
                    )
                )
                frames.append(row)
    df = pd.DataFrame(frames)
    return df, observed


# ---------------------------------------------------------------------------
# Summary table
# ---------------------------------------------------------------------------

def summarize_audit(df: pd.DataFrame) -> pd.DataFrame:
    flag_cols = [f"flag_{name}" for name in CORE_FLAGS + EXTRA_FLAGS]
    group_cols = ["province", "domain", "group", "basis"]
    rows = []
    for keys, g in df.groupby(group_cols, dropna=False, sort=True):
        province, domain, group, basis = keys
        rec = {
            "province": province,
            "domain": domain,
            "group": group,
            "basis": basis,
            "n_curves": int(g["curve_uid"].nunique()),
            "n_rows": len(g),
            "n_available": int(g["cmai_peak"].notna().sum()),
            "n_no_model": int(g["flag_no_model"].sum()),
            "n_unusable_v2": int(g["unusable_v2"].sum()),
            "n_unusable_v2_any_age": int(g["unusable_v2_any_age"].sum()),
            "mean_cmai_age": float(g["cmai_age"].mean()),
            "median_cmai_age": float(g["cmai_age"].median()),
            "mean_cmai_value": float(g["cmai_peak"].mean()),
            "median_cmai_value": float(g["cmai_peak"].median()),
            "mean_shape_r_vs_raw": float(g["shape_r_vs_raw"].mean()),
            "median_ratio_20": float(g["ratio_20"].median()),
            "median_ratio_100": float(g["ratio_100"].median()),
        }
        for col in flag_cols:
            rec[col.replace("flag_", "n_")] = int(g[col].fillna(0).sum())
        rec["n_operational_eligible"] = (
            int(g["operational_eligible"].fillna(0).sum())
            if basis in V2_BASES
            else 0
        )
        rec["n_operational_excluded"] = (
            int((1 - g["operational_eligible"]).fillna(0).sum())
            if basis in V2_BASES
            else 0
        )
        rows.append(rec)

    base = pd.DataFrame(rows)
    # Domain and province aggregates, explicitly labelled.
    aggregates = []
    for (province, domain), g in base.groupby(["province", "domain"], dropna=False):
        rec = {
            "province": province, "domain": domain, "group": "ALL",
            "basis": "ALL",
            "n_curves": int(df[(df.province == province) & (df.domain == domain)]["curve_uid"].nunique()),
        }
        v2p = g[g.basis == "v2_potential"]
        rec["n_available"] = int(v2p["n_available"].sum())
        rec["n_no_model"] = int(v2p["n_no_model"].sum())
        rec["n_unusable_v2"] = int(v2p["n_unusable_v2"].sum())
        rec["n_unusable_v2_any_age"] = int(v2p["n_unusable_v2_any_age"].sum())
        rec["n_operational_eligible"] = int(
            v2p["n_operational_eligible"].sum()
        ) if not v2p.empty else 0
        rec["n_operational_excluded"] = int(
            v2p["n_operational_excluded"].sum()
        ) if not v2p.empty else 0
        for col in ("mean_cmai_age", "median_cmai_age", "mean_cmai_value",
                    "median_cmai_value", "mean_shape_r_vs_raw",
                    "median_ratio_20", "median_ratio_100"):
            rec[col] = float(v2p[col].mean()) if not v2p.empty else np.nan
        for name in CORE_FLAGS + EXTRA_FLAGS:
            rec[f"n_{name}"] = int(v2p[f"n_{name}"].sum()) if not v2p.empty else 0
        rec["n_rows"] = len(df[(df.province == province) & (df.domain == domain)])
        aggregates.append(rec)
    province_aggs = []
    for province in PROVINCES:
        sub = base[base.province == province]
        v2p = sub[sub.basis == "v2_potential"]
        rec = {
            "province": province, "domain": "ALL", "group": "ALL",
            "basis": "ALL",
            "n_curves": int(df[df.province == province]["curve_uid"].nunique()),
            "n_rows": len(df[df.province == province]),
            "n_available": int(v2p["n_available"].sum()),
            "n_no_model": int(v2p["n_no_model"].sum()),
            "n_unusable_v2": int(v2p["n_unusable_v2"].sum()),
            "n_unusable_v2_any_age": int(v2p["n_unusable_v2_any_age"].sum()),
            "n_operational_eligible": int(v2p["n_operational_eligible"].sum()),
            "n_operational_excluded": int(v2p["n_operational_excluded"].sum()),
        }
        for col in ("mean_cmai_age", "median_cmai_age", "mean_cmai_value",
                    "median_cmai_value", "mean_shape_r_vs_raw",
                    "median_ratio_20", "median_ratio_100"):
            rec[col] = float(v2p[col].mean()) if not v2p.empty else np.nan
        for name in CORE_FLAGS + EXTRA_FLAGS:
            rec[f"n_{name}"] = int(v2p[f"n_{name}"].sum()) if not v2p.empty else 0
        province_aggs.append(rec)
    out = pd.concat([base, pd.DataFrame(aggregates), pd.DataFrame(province_aggs)], ignore_index=True)
    out = out.sort_values(["province", "domain", "group", "basis"]).reset_index(drop=True)
    return out


# ---------------------------------------------------------------------------
# Disposition summaries
# ---------------------------------------------------------------------------


def modelled_v2(df: pd.DataFrame) -> pd.DataFrame:
    """Rows for curves that actually carry a v2 array."""
    return df[(df.basis == "v2_potential") & (df["is_model_estimate"] == 1)].copy()


def disposition_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    modelled = modelled_v2(df)
    for province in PROVINCES:
        sub = modelled[modelled.province == province]
        rows.append(
            {
                "province": province,
                "modelled": len(sub),
                "zero_any_age": int((sub["zero_class"] != "none").sum()),
                "zero_in_fitted_range": int(
                    (sub["zero_class"] == "invalid_zero_in_fitted_range").sum()
                ),
                "zero_extrapolated_rounding": int(
                    (sub["zero_class"] == "invalid_zero_extrapolated_rounding").sum()
                ),
                "valid_zero_at_age1": int(
                    (sub["zero_class"] == "valid_zero_at_age1").sum()
                ),
                "all_zero_curve": int((sub["zero_class"] == "all_zero_curve").sum()),
                "hard_unusable_audit": int(sub["unusable_v2"].sum()),
                "hard_unusable_strict": int(sub["hard_unusable"].sum()),
                "ratio_extreme_any": int((sub["ratio_extreme_count"] > 0).sum()),
                "juvenile_extreme_harmless": int(
                    (sub["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmless").sum()
                ),
                "juvenile_extreme_harmful": int(
                    (sub["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmful").sum()
                ),
                "mature_ratio_extreme_data_supported": int(
                    (sub["mature_ratio_class"] == "mature_ratio_extreme_data_supported").sum()
                ),
                "mature_ratio_extreme_unsupported": int(
                    (sub["mature_ratio_class"] == "mature_ratio_extreme_unsupported").sum()
                ),
                "qc_young_delay_supported": int(
                    (sub["qc_young_delay_class"] == "qc_young_delay_supported").sum()
                ),
                "qc_young_delay_exaggerated": int(
                    (sub["qc_young_delay_class"] == "qc_young_delay_exaggerated").sum()
                ),
                "qc_midage_hump_flattened": int(
                    (sub["qc_shape_class"] == "qc_midage_hump_flattened").sum()
                ),
                "operational_eligible": int(sub["operational_eligible"].sum()),
                "operational_excluded": int((1 - sub["operational_eligible"]).sum()),
                "include": int((sub["disposition"] == "include").sum()),
                "include_flagged": int((sub["disposition"] == "include_flagged").sum()),
                "exclude_operational": int(
                    (sub["disposition"] == "exclude_operational").sum()
                ),
            }
        )
    return pd.DataFrame(rows)


def disposition_by_model(df: pd.DataFrame) -> pd.DataFrame:
    modelled = modelled_v2(df)
    rows = []
    for (province, domain, group), g in modelled.groupby(
        ["province", "domain", "group"], dropna=False, sort=True
    ):
        rows.append(
            {
                "province": province,
                "domain": domain,
                "group": group,
                "modelled": len(g),
                "zero_in_fitted_range": int(
                    (g["zero_class"] == "invalid_zero_in_fitted_range").sum()
                ),
                "zero_extrapolated_rounding": int(
                    (g["zero_class"] == "invalid_zero_extrapolated_rounding").sum()
                ),
                "juvenile_extreme_harmful": int(
                    (g["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmful").sum()
                ),
                "juvenile_extreme_harmless": int(
                    (g["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmless").sum()
                ),
                "mature_ratio_extreme": int(
                    (g["mature_ratio_class"] != "none").sum()
                ),
                "qc_young_delay_supported": int(
                    (g["qc_young_delay_class"] == "qc_young_delay_supported").sum()
                ),
                "qc_young_delay_exaggerated": int(
                    (g["qc_young_delay_class"] == "qc_young_delay_exaggerated").sum()
                ),
                "qc_midage_hump_flattened": int(
                    (g["qc_shape_class"] == "qc_midage_hump_flattened").sum()
                ),
                "operational_eligible": int(g["operational_eligible"].sum()),
                "operational_excluded": int((1 - g["operational_eligible"]).sum()),
                "disposition": (
                    "exclude_operational"
                    if int((1 - g["operational_eligible"]).sum())
                    else "include_flagged"
                ),
                "policy": str(g["model_operational_policy"].iloc[0]),
                "reasons": str(g["model_flag_reasons"].iloc[0]),
            }
        )
    return pd.DataFrame(rows)


def before_after_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Before (all modelled) versus after (operational-eligible) counts."""
    modelled = modelled_v2(df)
    operational = modelled[modelled["operational_eligible"] == 1]

    def count(frame: pd.DataFrame, mask) -> int:
        return int(mask(frame).sum()) if len(frame) else 0

    metrics = [
        (
            "modelled / operational curves",
            lambda f: pd.Series(True, index=f.index),
        ),
        (
            "zero-volume (any age)",
            lambda f: f["zero_class"] != "none",
        ),
        (
            "zero inside fitted range",
            lambda f: f["zero_class"] == "invalid_zero_in_fitted_range",
        ),
        (
            "hard-unusable (audit definition)",
            lambda f: f["unusable_v2"] == 1,
        ),
        (
            "hard-unusable (strict: zero in fit only)",
            lambda f: f["hard_unusable"] == 1,
        ),
        (
            "ratio extreme (any age)",
            lambda f: f["ratio_extreme_count"] > 0,
        ),
        (
            "juvenile ratio extreme harmful",
            lambda f: f["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmful",
        ),
        (
            "juvenile ratio extreme harmless",
            lambda f: f["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmless",
        ),
        (
            "mature ratio extreme (data-supported)",
            lambda f: f["mature_ratio_class"] == "mature_ratio_extreme_data_supported",
        ),
        (
            "QC young delay supported",
            lambda f: f["qc_young_delay_class"] == "qc_young_delay_supported",
        ),
        (
            "QC young delay exaggerated",
            lambda f: f["qc_young_delay_class"] == "qc_young_delay_exaggerated",
        ),
        (
            "QC mid-age hump flattened",
            lambda f: f["qc_shape_class"] == "qc_midage_hump_flattened",
        ),
    ]
    rows = []
    for label, mask in metrics:
        row = {"metric": label}
        for province in PROVINCES:
            before = modelled[modelled.province == province]
            after = operational[operational.province == province]
            row[f"{province} before"] = count(before, mask)
            row[f"{province} after"] = count(after, mask)
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Worst cases and report helpers
# ---------------------------------------------------------------------------

def worst_cases(df: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    v2 = df[(df.basis == "v2_potential") & (df.cmai_peak.notna())].copy()
    selected = []
    seen = set()

    def add(frame, driver):
        for _, row in frame.iterrows():
            uid = int(row["curve_uid"])
            if uid in seen:
                continue
            seen.add(uid)
            out = row.copy()
            out["driver"] = driver
            selected.append(out)

    add(v2.sort_values("cmai_peak", ascending=False).head(8), "highest CMAI value")
    add(v2.sort_values("cmai_age", ascending=False).head(8), "oldest CMAI age")
    add(v2.sort_values("peak_age", ascending=False).head(8), "latest peak age")
    if len(selected) < n:
        add(v2.sort_values(["cmai_peak", "peak_age"], ascending=False), "fallback")
    out = pd.DataFrame(selected[:n]).copy()
    out["uid"] = out["curve_uid"].astype(int)
    return out


def md_table(df: pd.DataFrame, columns=None, floatfmt=".2f", max_rows=None) -> str:
    if columns is None:
        columns = list(df.columns)
    frame = df.loc[:, columns].copy()
    if max_rows is not None:
        frame = frame.head(max_rows)
    header = "| " + " | ".join(str(c) for c in columns) + " |"
    sep = "|" + "|".join(["---"] * len(columns)) + "|"
    lines = [header, sep]
    for _, row in frame.iterrows():
        cells = []
        for col in columns:
            value = row[col]
            if isinstance(value, (float, np.floating)):
                if not np.isfinite(value):
                    cells.append("")
                else:
                    cells.append(format(float(value), floatfmt))
            elif isinstance(value, (int, np.integer)):
                cells.append(str(int(value)))
            else:
                cells.append(str(value).replace("|", "/"))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Plot
# ---------------------------------------------------------------------------

def make_plot(df: pd.DataFrame, path: Path):
    fig, axes = plt.subplots(2, 3, figsize=(18, 11))
    fig.suptitle("v2 BC/QC total-volume audit: CMAI sanity", fontsize=16, y=0.995)

    colors = {"BC": "#1f4e79", "QC": "#c55a11"}
    short_labels = {
        "raw": "raw",
        "v1": "v1*",
        "v2_potential": "v2 pot",
        "v2_landscape": "v2 land",
    }

    # 1) CMAI age by province/basis
    ax = axes[0, 0]
    positions = []
    labels = []
    data = []
    pos = 1
    for province in PROVINCES:
        for basis in ("raw", "v1", "v2_potential", "v2_landscape"):
            vals = df[(df.province == province) & (df.basis == basis)]["cmai_age"].dropna()
            if vals.empty:
                continue
            data.append(vals.values)
            positions.append(pos)
            labels.append(f"{province}\n{short_labels[basis]}")
            pos += 1
        pos += 0.5
    bp = ax.boxplot(data, positions=positions, widths=0.6, patch_artist=True, showfliers=False)
    for i, patch in enumerate(bp["boxes"]):
        province = "BC" if positions[i] < 5 else "QC"
        patch.set_facecolor(colors[province])
        patch.set_alpha(0.35 if "v2" not in labels[i] else 0.75)
    ax.set_xticks(positions)
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_yscale("log")
    ax.set_ylabel("CMAI age (years, log scale)")
    ax.set_title("CMAI age by basis (V/age maximum)")
    ax.grid(axis="y", alpha=0.25)

    # 2) CMAI value by province/basis
    ax = axes[0, 1]
    data = []
    positions = []
    labels = []
    pos = 1
    for province in PROVINCES:
        for basis in ("raw", "v1", "v2_potential", "v2_landscape"):
            vals = df[(df.province == province) & (df.basis == basis)]["cmai_peak"].dropna()
            if vals.empty:
                continue
            data.append(vals.values)
            positions.append(pos)
            labels.append(f"{province}\n{short_labels[basis]}")
            pos += 1
        pos += 0.5
    bp = ax.boxplot(data, positions=positions, widths=0.6, patch_artist=True, showfliers=False)
    for i, patch in enumerate(bp["boxes"]):
        province = "BC" if positions[i] < 5 else "QC"
        patch.set_facecolor(colors[province])
        patch.set_alpha(0.35 if "v2" not in labels[i] else 0.75)
    ax.set_xticks(positions)
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_yscale("log")
    ax.axhline(12, color="red", ls="--", lw=1.0, label="high >12")
    ax.axhline(0.5, color="purple", ls=":", lw=1.0, label="low <0.5")
    ax.set_ylabel("CMAI value (m3/ha/yr, log scale)")
    ax.set_title("CMAI value by basis (total volume)")
    ax.legend(fontsize=7, loc="upper right")
    ax.grid(axis="y", alpha=0.25)

    # 3) v2 potential CMAI scatter
    ax = axes[0, 2]
    v2 = df[(df.basis == "v2_potential") & (df.cmai_peak.notna())]
    for province in PROVINCES:
        sub = v2[v2.province == province]
        ax.scatter(sub["cmai_age"], sub["cmai_peak"], s=18, alpha=0.65,
                   c=colors[province], label=province, edgecolors="none")
    high = v2[v2["flag_cmai_value_high"] == 1]
    low = v2[v2["flag_cmai_value_low"] == 1]
    late = v2[(v2["flag_cmai_age_outside_obs"] == 1) | (v2["flag_cmai_value_outside_obs"] == 1)]
    ax.scatter(high["cmai_age"], high["cmai_peak"], s=55, facecolors="none",
               edgecolors="red", linewidths=1.2, label="CMAI >12")
    ax.scatter(low["cmai_age"], low["cmai_peak"], s=55, facecolors="none",
               edgecolors="purple", linewidths=1.2, label="CMAI <0.5")
    ax.scatter(late["cmai_age"], late["cmai_peak"], s=45, marker="x",
               c="black", linewidths=1.0, label="outside observed group range")
    for _, row in v2.sort_values("cmai_peak", ascending=False).head(5).iterrows():
        ax.annotate(str(int(row["curve_uid"])), (row["cmai_age"], row["cmai_peak"]),
                    fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.axhline(12, color="red", ls="--", lw=0.8)
    ax.axhline(0.5, color="purple", ls=":", lw=0.8)
    ax.set_xlabel("CMAI age (years)")
    ax.set_ylabel("CMAI value (m3/ha/yr)")
    ax.set_title("v2 potential: CMAI age vs value")
    ax.legend(fontsize=7, loc="upper right")
    ax.grid(alpha=0.25)

    # 4) v2 potential ratio profile
    ax = axes[1, 0]
    for province in PROVINCES:
        sub = df[(df.province == province) & (df.basis == "v2_potential")
                 & (df["ratio_max"].notna())]
        if sub.empty:
            continue
        # Compact profile from the stored diagnostic ages.
        ages = [10, 20, 50, 100, 150, 200]
        vals = [sub[f"ratio_{age}"].median() for age in ages]
        q25 = [sub[f"ratio_{age}"].quantile(0.25) for age in ages]
        q75 = [sub[f"ratio_{age}"].quantile(0.75) for age in ages]
        ax.plot(ages, vals, marker="o", color=colors[province], label=f"{province} median")
        ax.fill_between(ages, q25, q75, color=colors[province], alpha=0.15)
    ax.axhline(1.0, color="black", lw=0.8)
    ax.axhline(0.5, color="purple", ls=":", lw=0.8)
    ax.axhline(2.0, color="red", ls="--", lw=0.8)
    ax.set_xlabel("Age (years)")
    ax.set_ylabel("v2 / raw ratio")
    ax.set_title("v2 potential ratio to raw RSYC (median, IQR)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)

    # 5) normalized shape correlation
    ax = axes[1, 1]
    for province in PROVINCES:
        vals = df[(df.province == province) & (df.basis == "v2_potential")]["shape_r_vs_raw"].dropna()
        ax.hist(vals, bins=np.linspace(0.84, 1.0, 33), alpha=0.55,
                color=colors[province], label=f"{province} (n={len(vals)})")
    ax.axvline(0.995, color="red", ls="--", lw=1.0, label="0.995")
    ax.set_xlabel("Pearson r of normalized shape vs raw")
    ax.set_ylabel("Curves")
    ax.set_title("v2 shape correlation with raw RSYC")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)

    # 6) requested flag counts (v2 potential)
    ax = axes[1, 2]
    v2 = df[df.basis == "v2_potential"]
    flag_names = [
        "no_model", "volume_nonpositive", "ratio_extreme",
        "ratio_extreme_mature", "cmai_value_high", "cmai_value_low",
        "regen_delay", "regen_delay_loose", "old_age_collapse",
        "cmai_age_lt10", "cmai_age_outside_obs", "cmai_value_outside_obs",
    ]
    width = 0.38
    y = np.arange(len(flag_names))
    bc_counts = [int(v2[v2.province == "BC"][f"flag_{name}"].fillna(0).sum()) for name in flag_names]
    qc_counts = [int(v2[v2.province == "QC"][f"flag_{name}"].fillna(0).sum()) for name in flag_names]
    ax.barh(y - width / 2, bc_counts, height=width, color=colors["BC"], label="BC")
    ax.barh(y + width / 2, qc_counts, height=width, color=colors["QC"], label="QC")
    ax.set_yticks(y)
    ax.set_yticklabels(flag_names, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Curves (v2 potential)")
    ax.set_title("Requested nonsense flags")
    ax.legend(fontsize=8)
    ax.grid(axis="x", alpha=0.25)

    fig.text(0.01, 0.005,
             "v1* = experimental transform with no fitted basis; descriptive only, not a benchmark or pass gate.",
             fontsize=8, color="#444444")
    fig.tight_layout(rect=[0, 0.015, 1, 0.98])
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def build_report(df: pd.DataFrame, summary: pd.DataFrame, qc_ratio: pd.DataFrame,
                 observed: dict, worst: pd.DataFrame, path: Path):
    v2p = df[df.basis == "v2_potential"].copy()
    bc = v2p[v2p.province == "BC"]
    qc = v2p[v2p.province == "QC"]
    modelled_bc = bc[bc.cmai_peak.notna()]
    modelled_qc = qc[qc.cmai_peak.notna()]
    by_model = disposition_by_model(df)
    before_after = before_after_summary(df)
    operational = modelled_v2(df)[modelled_v2(df)["operational_eligible"] == 1]

    def count(frame, flag):
        return int(frame[f"flag_{flag}"].fillna(0).sum())

    def q(frame, col, qq):
        return float(frame[col].quantile(qq))

    qc_shape_mean = float(modelled_qc["shape_r_vs_raw"].mean())
    qc_shape_median = float(modelled_qc["shape_r_vs_raw"].median())
    qc_r995 = int((modelled_qc["shape_r_vs_raw"] > 0.995).sum())
    qc_identical = count(modelled_qc, "shape_identical")
    qc_regen = count(modelled_qc, "regen_delay")
    qc_regen_loose = count(modelled_qc, "regen_delay_loose")
    qc_r20_low = int((modelled_qc["ratio_20"] < 0.5).sum())
    qc_r20_lt_half_r100 = int((modelled_qc["ratio_20"] < 0.5 * modelled_qc["ratio_100"]).sum())

    prov_counts = pd.DataFrame({
        "metric": [
            "curves", "modelled", "no_model", "CMAI age <10", "CMAI age >200",
            "CMAI value <0.5", "CMAI value >12", "volume <=0 (any age)",
            "volume <=0 within model ages", "ratio extreme (any age)",
            "ratio extreme mature (50-200)", "shape identical", "regen delay strict",
            "regen delay loose", "old-age collapse", "peak still rising at age 200",
            "extrapolated", "beyond fitted age max", "before fitted age min",
            "anchor mismatch (strict 1e-6)",
            "anchor mismatch beyond rounding", "CMAI age outside observed",
            "CMAI value outside observed", "CMAI below observed min",
            "CMAI above observed max", "hard-unusable modelled (within fitted ages)",
            "hard-unusable modelled (any age)",
        ],
        "BC": [
            len(bc), len(modelled_bc), count(bc, "no_model"),
            count(modelled_bc, "cmai_age_lt10"), count(modelled_bc, "cmai_age_gt200"),
            count(modelled_bc, "cmai_value_low"), count(modelled_bc, "cmai_value_high"),
            count(modelled_bc, "volume_nonpositive"), count(modelled_bc, "volume_nonpositive_core"),
            count(modelled_bc, "ratio_extreme"), count(modelled_bc, "ratio_extreme_mature"),
            count(modelled_bc, "shape_identical"), count(modelled_bc, "regen_delay"),
            count(modelled_bc, "regen_delay_loose"), count(modelled_bc, "old_age_collapse"),
            count(modelled_bc, "peak_age_ge_200"),
            count(modelled_bc, "extrapolated"),
            count(modelled_bc, "beyond_model_age_max"),
            count(modelled_bc, "before_model_age_min"),
            count(modelled_bc, "anchor_mismatch"),
            count(modelled_bc, "anchor_mismatch_beyond_rounding"),
            count(modelled_bc, "cmai_age_outside_obs"),
            count(modelled_bc, "cmai_value_outside_obs"),
            int((modelled_bc["cmai_peak"] < modelled_bc["obs_cmai_value_min"]).sum()),
            int((modelled_bc["cmai_peak"] > modelled_bc["obs_cmai_value_max"]).sum()),
            int(modelled_bc["unusable_v2"].sum()),
            int(modelled_bc["unusable_v2_any_age"].sum()),
        ],
        "QC": [
            len(qc), len(modelled_qc), count(qc, "no_model"),
            count(modelled_qc, "cmai_age_lt10"), count(modelled_qc, "cmai_age_gt200"),
            count(modelled_qc, "cmai_value_low"), count(modelled_qc, "cmai_value_high"),
            count(modelled_qc, "volume_nonpositive"), count(modelled_qc, "volume_nonpositive_core"),
            count(modelled_qc, "ratio_extreme"), count(modelled_qc, "ratio_extreme_mature"),
            count(modelled_qc, "shape_identical"), count(modelled_qc, "regen_delay"),
            count(modelled_qc, "regen_delay_loose"), count(modelled_qc, "old_age_collapse"),
            count(modelled_qc, "peak_age_ge_200"),
            count(modelled_qc, "extrapolated"),
            count(modelled_qc, "beyond_model_age_max"),
            count(modelled_qc, "before_model_age_min"),
            count(modelled_qc, "anchor_mismatch"),
            count(modelled_qc, "anchor_mismatch_beyond_rounding"),
            count(modelled_qc, "cmai_age_outside_obs"),
            count(modelled_qc, "cmai_value_outside_obs"),
            int((modelled_qc["cmai_peak"] < modelled_qc["obs_cmai_value_min"]).sum()),
            int((modelled_qc["cmai_peak"] > modelled_qc["obs_cmai_value_max"]).sum()),
            int(modelled_qc["unusable_v2"].sum()),
            int(modelled_qc["unusable_v2_any_age"].sum()),
        ],
    })

    age_summary = pd.DataFrame({
        "basis": ["raw", "v1 (experimental)", "v2 potential", "v2 landscape"],
        "BC median": [
            float(df[(df.province == "BC") & (df.basis == b)]["cmai_age"].median())
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
        "BC p5-p95": [
            f"{q(df[(df.province=='BC')&(df.basis==b)], 'cmai_age', .05):.1f}-"
            f"{q(df[(df.province=='BC')&(df.basis==b)], 'cmai_age', .95):.1f}"
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
        "QC median": [
            float(df[(df.province == "QC") & (df.basis == b)]["cmai_age"].median())
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
        "QC p5-p95": [
            f"{q(df[(df.province=='QC')&(df.basis==b)], 'cmai_age', .05):.1f}-"
            f"{q(df[(df.province=='QC')&(df.basis==b)], 'cmai_age', .95):.1f}"
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
    })

    value_summary = pd.DataFrame({
        "basis": ["raw", "v1 (experimental)", "v2 potential", "v2 landscape"],
        "BC median": [
            float(df[(df.province == "BC") & (df.basis == b)]["cmai_peak"].median())
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
        "BC p5-p95": [
            f"{q(df[(df.province=='BC')&(df.basis==b)], 'cmai_peak', .05):.2f}-"
            f"{q(df[(df.province=='BC')&(df.basis==b)], 'cmai_peak', .95):.2f}"
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
        "QC median": [
            float(df[(df.province == "QC") & (df.basis == b)]["cmai_peak"].median())
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
        "QC p5-p95": [
            f"{q(df[(df.province=='QC')&(df.basis==b)], 'cmai_peak', .05):.2f}-"
            f"{q(df[(df.province=='QC')&(df.basis==b)], 'cmai_peak', .95):.2f}"
            for b in ("raw", "v1", "v2_potential", "v2_landscape")
        ],
    })

    worst_view = worst.copy()
    worst_view["observed CMAI range"] = worst_view.apply(
        lambda r: (
            f"{r['obs_cmai_age_min']:.0f}-{r['obs_cmai_age_max']:.0f} yr; "
            f"{r['obs_cmai_value_min']:.2f}-{r['obs_cmai_value_max']:.2f}"
            if np.isfinite(r.get("obs_cmai_age_min", np.nan)) else "no group range"
        ),
        axis=1,
    )
    worst_view["flags"] = worst_view.apply(
        lambda r: ",".join(
            name for name in CORE_FLAGS if int(r.get(f"flag_{name}", 0) or 0) == 1
        ) or "-",
        axis=1,
    )

    # Domain/group v2 table for the nonsense section
    dom = summary[(summary.basis == "v2_potential") & (summary.group != "ALL")].copy()
    dom = dom.sort_values(["province", "domain", "group"])
    dom_view = dom[[
        "province", "domain", "group", "n_curves", "n_available", "n_no_model",
        "n_volume_nonpositive", "n_ratio_extreme", "n_ratio_extreme_mature",
        "n_cmai_value_high", "n_cmai_value_low", "n_regen_delay_loose",
        "n_cmai_age_outside_obs", "n_cmai_value_outside_obs", "n_unusable_v2",
        "median_cmai_age", "median_cmai_value",
    ]].copy()
    for col in ("median_cmai_age", "median_cmai_value"):
        dom_view[col] = dom_view[col].round(2)

    qc_ratio_view = qc_ratio.copy()
    for col in ("model_ratio", "ratio_fit", "ratio_obs_median"):
        qc_ratio_view[col] = qc_ratio_view[col].round(3)

    early = pd.DataFrame({
        "province": PROVINCES,
        "v2 CMAI@2 median": [
            float(v2p[(v2p.province == p) & v2p.cmai_peak.notna()]["cmai_at_2"].median())
            for p in PROVINCES
        ],
        "v2 CMAI@5 median": [
            float(v2p[(v2p.province == p) & v2p.cmai_peak.notna()]["cmai_at_5"].median())
            for p in PROVINCES
        ],
        "v2 CMAI@10 median": [
            float(v2p[(v2p.province == p) & v2p.cmai_peak.notna()]["cmai_at_10"].median())
            for p in PROVINCES
        ],
        "v2 V10 <= 0": [
            int(((v2p.province == p) & (v2p.cmai_peak.notna())
                 & (v2p.v10 <= 0)).sum()) for p in PROVINCES
        ],
        "ratio@10 median": [
            float(v2p[(v2p.province == p) & v2p.cmai_peak.notna()]["ratio_10"].median())
            for p in PROVINCES
        ],
        "ratio@10 <0.01": [
            int(((v2p.province == p) & v2p.cmai_peak.notna()
                 & (v2p.ratio_10 < 0.01)).sum()) for p in PROVINCES
        ],
        "v2 min volume": [
            float(v2p[(v2p.province == p) & v2p.cmai_peak.notna()]["vol_min"].min())
            for p in PROVINCES
        ],
    })

    anchor_rows = []
    for province in PROVINCES:
        sub = v2p[(v2p.province == province) & v2p.cmai_peak.notna()]
        sub_l = df[(df.province == province) & (df.basis == "v2_landscape")
                   & df.cmai_peak.notna()]
        if sub.empty:
            continue
        worst = sub.loc[sub["anchor_error"].idxmax()]
        worst_l = sub_l.loc[sub_l["anchor_error"].idxmax()]
        unique = sub.drop_duplicates("curve_uid")
        anchor_rows.append({
            "province": province,
            "modelled": len(sub),
            "anchor_age_100": int((unique["anchor_age"] == 100).sum()),
            "strict_mismatch_potential": int((sub["flag_anchor_mismatch"] == 1).sum()),
            "strict_mismatch_landscape": int((sub_l["flag_anchor_mismatch"] == 1).sum()),
            "beyond_rounding_potential": int((sub["flag_anchor_mismatch_beyond_rounding"] == 1).sum()),
            "beyond_rounding_landscape": int((sub_l["flag_anchor_mismatch_beyond_rounding"] == 1).sum()),
            "worst_error_potential": float(worst["anchor_error"]),
            "worst_uid": int(worst["curve_uid"]),
            "worst_domain": worst["domain"],
            "worst_group": worst["group"],
            "worst_error_landscape": float(worst_l["anchor_error"]),
            "worst_uid_landscape": int(worst_l["curve_uid"]),
            "worst_domain_landscape": worst_l["domain"],
            "r100_potential_ne_landscape": int(
                (np.abs(unique["r100_potential"] - unique["r100_landscape"]) > 1e-12).sum()
            ),
            "anchor_ratio_field_mismatch": int(
                (unique["flag_anchor_ratio_field_mismatch"] == 1).sum()
            ),
        })
    anchor_summary = pd.DataFrame(anchor_rows)

    obs_group_rows = []
    for (province, group), obs in sorted(observed.items()):
        sub = v2p[(v2p.province == province) & (v2p.group == group)
                  & v2p.cmai_peak.notna()]
        if sub.empty:
            continue
        age_out = int(((sub["cmai_age"] < obs["cmai_age_min"])
                       | (sub["cmai_age"] > obs["cmai_age_max"])).sum())
        val_out = int(((sub["cmai_peak"] < obs["cmai_value_min"])
                       | (sub["cmai_peak"] > obs["cmai_value_max"])).sum())
        obs_group_rows.append({
            "province": province,
            "group": group,
            "n_v2": len(sub),
            "obs_n": obs["n"],
            "obs_age_min": obs["cmai_age_min"],
            "obs_age_max": obs["cmai_age_max"],
            "obs_value_min": obs["cmai_value_min"],
            "obs_value_max": obs["cmai_value_max"],
            "v2_age_outside": age_out,
            "v2_value_outside": val_out,
            "obs_source": obs["source"],
        })
    obs_group = pd.DataFrame(obs_group_rows)

    outlier = v2p[(v2p.cmai_peak.notna()) & (v2p.obs_cmai_age_min.notna())].copy()
    outlier["age_dist"] = np.maximum.reduce([
        np.zeros(len(outlier)),
        outlier["obs_cmai_age_min"] - outlier["cmai_age"],
        outlier["cmai_age"] - outlier["obs_cmai_age_max"],
    ])
    # Larch/anchor fits with a degenerate 250-year observed age range are not
    # informative for age distance; keep them in the table but do not let the
    # censored 250-year boundary dominate the outlier ranking.
    degenerate = (outlier["obs_cmai_age_max"] - outlier["obs_cmai_age_min"]) < 5
    outlier.loc[degenerate, "age_dist"] = 0.0
    outlier["value_dist"] = np.maximum.reduce([
        np.zeros(len(outlier)),
        outlier["obs_cmai_value_min"] - outlier["cmai_peak"],
        outlier["cmai_peak"] - outlier["obs_cmai_value_max"],
    ])
    outlier["value_dist_rel"] = outlier["value_dist"] / outlier["obs_cmai_value_max"]
    outlier["outlier_score"] = outlier["age_dist"] / 50.0 + outlier["value_dist_rel"]
    outlier_view = pd.concat([
        outlier[outlier.province == "BC"].sort_values("outlier_score", ascending=False).head(10),
        outlier[outlier.province == "QC"].sort_values("outlier_score", ascending=False).head(10),
    ]).copy()
    outlier_view["observed CMAI range"] = outlier_view.apply(
        lambda r: (f"{r['obs_cmai_age_min']:.0f}-{r['obs_cmai_age_max']:.0f} yr; "
                   f"{r['obs_cmai_value_min']:.2f}-{r['obs_cmai_value_max']:.2f}"),
        axis=1,
    )

    # Unusable reason breakdown, only modelled v2 curves.
    reasons = []
    for province in PROVINCES:
        sub = v2p[(v2p.province == province) & (v2p.cmai_peak.notna())]
        reasons.append({
            "province": province,
            "modelled": len(sub),
            "no_model": count(v2p[v2p.province == province], "no_model"),
            "nonpositive_volume": count(sub, "volume_nonpositive"),
            "nonpositive_within_model_ages": count(sub, "volume_nonpositive_core"),
            "ratio_extreme_any": count(sub, "ratio_extreme"),
            "ratio_extreme_mature": count(sub, "ratio_extreme_mature"),
            "anchor_mismatch": count(sub, "anchor_mismatch"),
            "anchor_mismatch_beyond_rounding": count(sub, "anchor_mismatch_beyond_rounding"),
            "cmai_value_high": count(sub, "cmai_value_high"),
            "cmai_value_low": count(sub, "cmai_value_low"),
            "cmai_age_lt10": count(sub, "cmai_age_lt10"),
            "old_age_collapse": count(sub, "old_age_collapse"),
            "outside_observed": int(((sub["flag_cmai_age_outside_obs"] == 1)
                                     | (sub["flag_cmai_value_outside_obs"] == 1)).sum()),
            "hard_unusable": int(sub["unusable_v2"].sum()),
            "hard_unusable_any_age": int(sub["unusable_v2_any_age"].sum()),
        })
    reasons = pd.DataFrame(reasons)

    # Fix list is derived from the audit, never from v1 agreement.
    report = f"""# v2 BC/QC curve audit — nonsense and CMAI sanity

**Status:** audit of the v2 provisional BC/QC total-volume curves.
No portal, WS4, OSeCAN, chain or `data` submodule file was changed. Model
coefficients and the V100 anchor are unchanged; the dispositions are committed
config (`v2_model_flags.json`) only.
**Date:** 2026-11-29

## 1. What was audited

- **1,159 curves** (BC 485, QC 674), four bases each:
  `raw` RSYC, `v1`, `v2_potential`, `v2_landscape`.
- **Total volume only.** Merchantable and total curves are not mixed.
- CMAI is the same definition used by the fitted curves:
  `CMAI(age) = V(age) / age`; the reported CMAI is the maximum over ages 1-200.
- Observed comparison ranges are **total-volume primary fits only**:
  BC PSP `zone_group` fits and QC PEP usable group/`dom_bio`/`zone_veg` fits.
  QC `deciduous` uses `intolerant_hardwood` as a proxy; QC `conifer_mixed`
  has no usable cedar fit and is therefore not compared.
- **v1 is `experimental_no_fit`.** It is an unfitted, hand-made experimental
  transform, not a validated baseline, gold standard, or pass gate. It has no
  fitted basis and therefore cannot validate v2. The v2-vs-v1 shape
  correlation in the CSV is descriptive only (mean normalized r: BC
  {float(v2p[(v2p.province=='BC')&v2p.cmai_peak.notna()]['shape_r_vs_v1'].mean()):.3f},
  QC {float(v2p[(v2p.province=='QC')&v2p.cmai_peak.notna()]['shape_r_vs_v1'].mean()):.3f});
  it is not used in any flag or quality judgment. Every quality judgment below
  is against raw RSYC and the observed PSP/PEP data.

## 2. Headline counts

{md_table(prov_counts, ["metric", "BC", "QC"])}

### 2.1 V100 anchor verification

{md_table(anchor_summary, ["province", "modelled", "anchor_age_100",
                           "strict_mismatch_potential", "strict_mismatch_landscape",
                           "beyond_rounding_potential", "beyond_rounding_landscape",
                           "worst_error_potential", "worst_uid", "worst_domain",
                           "worst_error_landscape", "worst_uid_landscape",
                           "worst_domain_landscape",
                           "r100_potential_ne_landscape", "anchor_ratio_field_mismatch"],
                     floatfmt=".6f")}

The literal 1e-6 test fails for **all** modelled curves
(BC 297/297, QC 190/190) because the published arrays are rounded to one
decimal. The worst potential-mode error is
**{anchor_summary['worst_error_potential'].max():.6f}**, on curve
**{anchor_summary.loc[anchor_summary['worst_error_potential'].idxmax(), 'worst_uid']}**
({anchor_summary.loc[anchor_summary['worst_error_potential'].idxmax(), 'worst_domain']});
the landscape worst is
**{anchor_summary['worst_error_landscape'].max():.6f}** on curve
**{anchor_summary.loc[anchor_summary['worst_error_landscape'].idxmax(), 'worst_uid_landscape']}**
({anchor_summary.loc[anchor_summary['worst_error_landscape'].idxmax(), 'worst_domain_landscape']}).
Every error is inside the conservative rounding tolerance
`0.05 x (1 + R100) / raw_V100`; the beyond-rounding count is **0**. So the
anchor is enforced to payload precision, but exact 1e-6 equality cannot be
proven from the published one-decimal arrays. `anchor_age` is 100 for every
modelled curve and `anchor_ratio` equals `r100_potential` for every curve.
`r100_potential` differs from `r100_landscape` on 20 BC and 40 QC curves,
which is the expected landscape `gamma` adjustment, not an anchor failure.

The `volume_nonpositive` count is dominated by exact zeros in the first
10-20 years of the v2 arrays (the UI payload rounds sub-0.05 values to zero).
It is not a negative-volume bug, but it is a real presentation/nonsense
problem because a zero is displayed as a valid yield. Raw RSYC is never zero
at age 1 in the modelled set, so there is no `valid_zero_at_age1` case here;
the zero is always a v2 ratio underflow. The `volume_nonpositive within model
ages` row shows how many survive inside the fitted age range. Section 6 gives
the per-curve disposition and the operational-set counts.

## 3. QC shape answer: RSYC level-shifted with a regen delay?

**Yes, that is what the model does, but “identical” is the wrong word.**
For the 190 modelled QC curves:

- Mean normalized shape correlation vs raw: **{qc_shape_mean:.4f}**
  (median **{qc_shape_median:.4f}**; min **{modelled_qc['shape_r_vs_raw'].min():.4f}**,
  max **{modelled_qc['shape_r_vs_raw'].max():.4f}**).
- Curves with normalized r > 0.995: **{qc_r995}/190**.
- Curves meeting the strict `shape_identical` definition
  (r > 0.995 **and** ratio range < 0.1): **{qc_identical}/190**.
  QC ratio ranges are {modelled_qc['ratio_range'].min():.2f}-{modelled_qc['ratio_range'].max():.2f}
  (median {modelled_qc['ratio_range'].median():.2f}); no curve is flat within 0.1.
- Curves meeting the strict `regen_delay` definition
  (ratio@20 < 0.5 and ratio@100 > 0.9): **{qc_regen}/190**.
- Curves with ratio@20 < 0.5: **{qc_r20_low}/190**.
- Curves with ratio@20 < 0.5 x ratio@100: **{qc_r20_lt_half_r100}/190**.
- Loose regen-delay flag (ratio@20 < 0.5 and < 0.5 x ratio@100):
  **{qc_regen_loose}/190**.

QC ratio medians are ratio@20 = **{modelled_qc['ratio_20'].median():.3f}**,
ratio@50 = **{modelled_qc['ratio_50'].median():.3f}**,
ratio@100 = **{modelled_qc['ratio_100'].median():.3f}**,
ratio@200 = **{modelled_qc['ratio_200'].median():.3f}**.
So the typical QC curve is 60-65% lower than raw at age 20 and then flattens
near its V100 anchor. That is a level shift plus a juvenile delay, not a
shape-identical copy. The high normalized r simply reflects that the ratio is
a smooth monotone function of age; it does not mean the ratio is flat.

The strict `regen_delay` count (11) undercounts the visual delay because most
QC models have R100 below 0.9. The ratio@20 / ratio@100 test is the better
statistic: it catches {qc_r20_lt_half_r100}/190 curves. BC shows the same
juvenile delay even more often (201/297 strict), but BC also has the separate
mature-level problem described below.

### 3.1 Is the delay supported by the QC ratio data?

{md_table(qc_ratio_view, ["domain", "group", "n_curves", "age", "model_ratio",
                          "ratio_fit", "ratio_obs_median", "fit_usable", "obs_eco"])}

The v2 ratio is not an independent estimate: the model is
`v2 = raw x ratio(age)`, with a monotone log-ratio spline anchored at V100.
At ages 50-100 the v2 ratio usually matches `ratio_fit` closely, and those
levels are consistent with the observed V100 ratios. At age 20 the picture is
mixed:

- `boreal_moss` follows the fitted ratio (0.174) but the observed plot median
  is 0.525, so the juvenile delay is **not** supported by the observed median.
- `boreal_lichen` uses its 50-year knot constant back to age 20 (0.13), which
  is close to the observed median 0.115 and is more sensible than the
  fitted ratio 0.008.
- `boreal_mixedwood_white` spruce-fir and `boreal_mixedwood_yellow` spruce-fir
  match the observed ratio at age 20, but at age 50 the monotone spline has
  already flattened near the V100 anchor (0.79 and 0.71 respectively) while
  the observed median is higher (0.93 and 0.83). This is the monotone-spline
  artifact: the observed ratio is hump-shaped, but a monotone spline cannot
  rise and then fall, so it chooses a lower flat plateau.
- `temperate_hardwood` spruce-fir is less well supported (model ratio 0.53
  at age 20 vs observed median 0.78; the `dom_bio` fit is not marked usable),
  while the temperate deciduous model tracks the observed ratio better.

**Conclusion:** the lower level is supported by the observed V100 ratios.
The juvenile delay is partly supported, but the v2 ratio at age 20 is often
below the observed median (notably `boreal_moss`), and the monotone spline
removes the mid-age hump in white/yellow spruce-fir. The zero v2 volumes at
ages 10-20 are a model artifact, not an observed signal.

## 4. CMAI sanity

### 4.1 CMAI age

{md_table(age_summary, ["basis", "BC median", "BC p5-p95", "QC median", "QC p5-p95"])}

### 4.2 CMAI value

{md_table(value_summary, ["basis", "BC median", "BC p5-p95", "QC median", "QC p5-p95"])}

- v2 potential CMAI age range: BC **{modelled_bc['cmai_age'].min():.0f}-{modelled_bc['cmai_age'].max():.0f}**,
  QC **{modelled_qc['cmai_age'].min():.0f}-{modelled_qc['cmai_age'].max():.0f}**.
  No v2 curve has CMAI age <10 or >200.
- v2 CMAI value range: BC **{modelled_bc['cmai_peak'].min():.2f}-{modelled_bc['cmai_peak'].max():.2f}**,
  QC **{modelled_qc['cmai_peak'].min():.2f}-{modelled_qc['cmai_peak'].max():.2f}**.
- CMAI value <0.5: BC {count(modelled_bc, 'cmai_value_low')}, QC {count(modelled_qc, 'cmai_value_low')}.
- CMAI value >12: BC {count(modelled_bc, 'cmai_value_high')}, QC {count(modelled_qc, 'cmai_value_high')}.
- Peak volume is still rising at age 200 for **{count(modelled_bc, 'peak_age_ge_200')} BC**
  and **{count(modelled_qc, 'peak_age_ge_200')} QC** modelled curves. There is
  no old-age collapse (0 curves), but many curves have no volume culmination
  inside the 200-year window. That is a monotone-model symptom, not a
  validated old-growth shape.
- Descriptive shifts vs raw: BC median CMAI age +{modelled_bc['cmai_age_shift_vs_raw'].median():.0f} yr,
  CMAI value {modelled_bc['cmai_value_shift_vs_raw'].median():+.2f},
  peak age +{modelled_bc['peak_age_shift_vs_raw'].median():.0f} yr;
  QC CMAI age +{modelled_qc['cmai_age_shift_vs_raw'].median():.0f} yr,
  CMAI value {modelled_qc['cmai_value_shift_vs_raw'].median():+.2f},
  peak age {modelled_qc['peak_age_shift_vs_raw'].median():+.0f} yr.
  The raw CMAI age is a juvenile artifact, so the age shift is not a quality
  metric; the value shift shows the QC level reduction clearly.
- Raw RSYC CMAI age <10: BC {count(df[(df.province=='BC')&(df.basis=='raw')], 'cmai_age_lt10')}/485,
  QC {count(df[(df.province=='QC')&(df.basis=='raw')], 'cmai_age_lt10')}/674.
  This is a raw-curve juvenile artifact (non-zero volume at age 1), not a v2
  failure. Raw CMAI is therefore not a benchmark; the v2 shift vs raw is
  descriptive.

**BC:** v2 CMAI ages are 27-92 years (median
{modelled_bc['cmai_age'].median():.0f}) against observed CMAI-max ages of
50-150 years. {count(modelled_bc, 'cmai_age_outside_obs')} curves fall
outside; the main groups are coastal deciduous at 27-28, dry/moist pine at
42-47, and moist larch at 60-63 versus the observed 50. The observed age grid
is coarse (only the 50/100/150/culmination points), so treat these as a
screen, not as independent errors.

The highest v2 values are `coastal_spruce` (median
{modelled_bc[modelled_bc.domain=='coastal_spruce']['cmai_peak'].median():.1f},
max {modelled_bc[modelled_bc.domain=='coastal_spruce']['cmai_peak'].max():.1f}),
`coastal` conifer-mixed (up to
{modelled_bc[(modelled_bc.domain=='coastal')&(modelled_bc.group=='conifer_mixed')]['cmai_peak'].max():.1f}),
`boreal_spruce_fir` pine (up to
{modelled_bc[(modelled_bc.domain=='boreal_spruce_fir')&(modelled_bc.group=='pine')]['cmai_peak'].max():.1f})
and one coastal deciduous curve
({modelled_bc[(modelled_bc.domain=='coastal')&(modelled_bc.group=='deciduous')]['cmai_peak'].max():.1f}).
Against observed CMAI maxima these are about 1.2-1.7x, not 2-4x:
spruce/fir observed max 17.84, conifer-mixed 11.55, pine 5.21, deciduous
8.39. Coastal CWH CMAI can legitimately exceed 12 (observed CWH spruce 17.8,
fir 11.2), so the `>12` flag is a screen, not proof of nonsense. The real
concern is the combination of high R100, an early CMAI and a volume peak at
age 200: for `coastal_spruce`, V100 1764 vs observed CWH spruce V100 1435
(about 1.23x), CMAI 22 at age 46 vs observed CMAI 17.8 at age 50. That is a
level/shape review issue, not a 3x coding error.

BC is not uniformly high. 89 of 297 curves are below the observed group
minimum, mostly `boreal_spruce_fir|spruce_fir` (median 2.11 vs observed
minimum 2.91; 61 curves) and `boreal_spruce_fir|pine` (17 curves). The
distribution therefore has both a low tail (under-prediction in the boreal
spruce/fir domain) and a high tail (coastal/high-R100), not one global level
bias.

**QC:** v2 CMAI ages (median {modelled_qc['cmai_age'].median():.0f};
range {modelled_qc['cmai_age'].min():.0f}-{modelled_qc['cmai_age'].max():.0f})
are mostly consistent with the usable PEP group fits (roughly 34-104 years),
although {count(modelled_qc, 'cmai_age_outside_obs')} curves fall outside the
observed group age range, mostly on the young side.
CMAI values are mostly 0.6-3.5; 46 curves are above the observed group
maximum and 13 are below the observed minimum (the observed spruce-fir range
is 0.39-2.51; the deciduous proxy range is 2.57-2.63). The low tail is
`boreal_lichen` (CMAI 0.24-0.46) plus one `boreal_moss` curve (0.44). The
lichen values are low but close to the observed lichen fit 0.395; this is
plausible low-productivity boreal lichen, not a coding error. The single
`boreal_moss` curve is below the observed moss fit (1.11) and should be
reviewed separately. Flag both, do not force them upward.

### 4.3 Early-artifact check: CMAI at ages 2, 5 and 10

{md_table(early, ["province", "v2 CMAI@2 median", "v2 CMAI@5 median",
                  "v2 CMAI@10 median", "v2 V10 <= 0", "ratio@10 median",
                  "ratio@10 <0.01", "v2 min volume"])}

The juvenile CMAI is near zero for both provinces because the v2 ratio spline
is driven to zero (or to the rounding floor) before the first fitted knot.
61/297 BC and 71/190 QC modelled curves have v2 V10 <= 0. This is an
early-artifact, not a CMAI culmination: the v2 CMAI maximum still occurs at
25-95 years. It is nevertheless a user-facing nonsense value and should be
truncated or floored.

### 4.4 Observed group ranges and outliers

{md_table(obs_group, ["province", "group", "n_v2", "obs_n", "obs_age_min",
                      "obs_age_max", "obs_value_min", "obs_value_max",
                      "v2_age_outside", "v2_value_outside", "obs_source"])}

BC observed CMAI-max ages are 50-150 years; 71 of 297 v2 curves fall outside,
mostly coastal deciduous at 27-28 and dry/moist pine at 42-47. This is not a
blanket “all BC curves are too young” result: most BC v2 CMAI ages fall inside
the observed 50-150 window. The observed age grid is coarse (50/100/150 plus
culmination), so treat the 71 as a screen for the juvenile end of the curve.

Top 10 outliers per province by distance outside the observed age/value box:

{md_table(outlier_view, ["curve_uid", "province", "domain", "group", "cmai_age",
                         "cmai_peak", "observed CMAI range", "age_dist",
                         "value_dist", "outlier_score"])}

Larch observed CMAI age is 50 for both fits (a degenerate age range), so age
distance is suppressed there; its value comparison remains. The substantive
BC outliers are the young coastal deciduous curves and the high boreal-pine
curves; the QC outliers are mostly above the observed spruce-fir level.

### 4.5 Worst cases

The table is the union of the top CMAI values, oldest CMAI ages and latest
peak ages; the `driver` column says why the curve is listed.

{md_table(worst_view, ["uid", "province", "domain", "group", "model_age_min", "model_age_max",
                       "r100", "cmai_age", "cmai_peak", "peak_age", "peak_volume",
                       "observed CMAI range", "flags", "driver"])}

Read the BC high-value rows as **model-level level-shift/early-growth
problems**, not as curve-specific noise: all curves in a domain/group share
one R100 and one ratio spline, so the same extreme CMAI repeats across every
tile in that model. The fix is at the model/domain level. The QC
`boreal_lichen` rows are low-productivity outliers rather than high-yield
nonsense: their CMAI 0.24-0.29 is below the observed 0.395 but the same order
of magnitude. The QC rows whose peak age is 200 are monotone extrapolations,
not observed old-growth culmination; they should be truncated or labelled.

## 5. Nonsense list

### 5.1 By province

{md_table(reasons, ["province", "modelled", "no_model", "nonpositive_volume",
                    "nonpositive_within_model_ages", "ratio_extreme_any",
                    "ratio_extreme_mature", "anchor_mismatch",
                    "anchor_mismatch_beyond_rounding", "cmai_value_high",
                    "cmai_value_low", "cmai_age_lt10", "old_age_collapse",
                    "outside_observed", "hard_unusable", "hard_unusable_any_age"])}

**Hard-unusable definition (modelled v2 only):** non-positive volume within
the fitted age range, mature ratio extreme (<0.2 or >2.0 at ages 50-200),
CMAI age <10, old-age collapse, or non-finite CMAI. It excludes the juvenile
ratio<0.2 flag because almost every delayed curve has that, and it excludes
the `CMAI >12` threshold because observed CWH spruce/fir CMAI maxima reach
17.8; high values are a review flag, not automatically nonsense. The
`any_age` column additionally counts zeros outside the fitted age range (the
BC 1-9 extrapolation). `no_model` is counted separately and is never called a
bad curve. `outside_observed` is also separate because the observed ranges
are coarse and censored.

**Stricter operational definition (used in section 6):** hard-unusable is only
an invalid zero inside the fitted range (or an all-zero curve, non-finite
CMAI, CMAI age <10, or old-age collapse). A mature ratio outside [0.2, 2.0] is
not automatically hard-unusable because R100 equals the observed stable fit
for every such model. That reclassifies the audit-definition 176 BC / 77 QC
hard-unusable count to 61 BC / 71 QC strict hard-unusable; the 117 BC / 6 QC
mature-extreme curves become explicit `mature_ratio_extreme_data_supported`
review flags.

Reason decomposition of the audit-definition counts:

- **BC 176** = 61 zero-inside-fit + 117 mature ratio extreme - 2 overlap.
  The zero-inside-fit domains are `boreal_spruce_fir|spruce_fir` (25),
  `dry_interior|conifer_mixed` (10), `dry_interior|pine` (9),
  `moist_interior|spruce_fir` (15) and `coastal_fir|spruce_fir` (2). The
  mature-extreme domains are `boreal_spruce_fir|pine` (61),
  `coastal|conifer_mixed` (40), `coastal_spruce|spruce_fir` (14) and
  `coastal_fir|spruce_fir` (2).
- **QC 77** = 71 zero-inside-fit + 6 mature ratio extreme - 0 overlap.
  The zeros are `boreal_mixedwood_white|deciduous` (11),
  `boreal_mixedwood_yellow|spruce_fir` (13),
  `temperate_hardwood|deciduous` (13) and
  `temperate_hardwood|spruce_fir` (34). The mature extreme is
  `boreal_lichen|spruce_fir` (6, all below 0.2 because R100 is 0.46).

### 5.2 By domain and group (v2 potential)

{md_table(dom_view, ["province", "domain", "group", "n_curves", "n_available",
                     "n_no_model", "n_volume_nonpositive", "n_ratio_extreme",
                     "n_ratio_extreme_mature", "n_cmai_value_high",
                     "n_cmai_value_low", "n_regen_delay_loose",
                     "n_cmai_age_outside_obs", "n_cmai_value_outside_obs",
                     "n_unusable_v2", "median_cmai_age", "median_cmai_value"])}

- **BC:** 297/485 modelled. The main nonsense is the mature level in the
  high-R100 coastal and boreal-pine models, plus extreme juvenile ratios and
  zero v2 volumes in `moist_interior` spruce-fir/conifer-mixed and
  `boreal_spruce_fir` spruce-fir.
- **QC:** 190/674 modelled; 484 no-model. The modelled curves are mostly
  plausible in level and CMAI age. The main issues are juvenile zeros/extreme
  ratios, 109 curves extrapolated past their fitted maximum age (model max
  110-190 but the payload goes to 200), and 6 `boreal_lichen` curves below
  0.5 m3/ha/yr.
- **No-model:** BC 188, QC 484. These are not “bad v2 curves”; they are
  explicit coverage gaps (`no_ratio_model`). They must stay visibly no-model
  and must not be backfilled silently.

## 6. Curve dispositions and operational set

Every modelled curve now carries a reason and a disposition. The full
per-curve list is in `v2_curve_audit.csv` (`zero_class`,
`juvenile_ratio_class`, `mature_ratio_class`, `hard_unusable`,
`qc_young_delay_class`, `qc_shape_class`, `operational_eligible`,
`disposition`, `disposition_reason`). The model-level policy is committed in
`workflows/national/transform/config/v2_model_flags.json`; it is referenced
from `v2_models.json` but does not change any fitted coefficient or the V100
anchor.

### 6.1 Before and after

“Before” is all modelled v2 curves. “After” is the operational-eligible subset
after the explicit exclusions below. No curve was deleted from the provisional
payload; excluded curves remain published as flagged provisional curves.

{md_table(before_after, ["metric", "BC before", "BC after", "QC before", "QC after"])}

Operational set: **{len(operational[operational.province=='BC'])} BC** and
**{len(operational[operational.province=='QC'])} QC** curves
({len(operational)} of {len(modelled_v2(df))} modelled). The other modelled
curves stay in the provisional display with `disposition=exclude_operational`
and a reason; they are not silently dropped and their v2 arrays are unchanged.

### 6.2 Model-level policy and reasons

`all_curves` means the model is allowed and a curve-level rule may still
exclude; `per_curve` means the model is allowed but every curve is screened;
`exclude_all_curves` means no curve using this model is operational until the
model is refit. `flag` reasons are review flags, not production validation.

{md_table(by_model, ["province", "domain", "group", "modelled",
                     "zero_in_fitted_range", "zero_extrapolated_rounding",
                     "juvenile_extreme_harmful", "juvenile_extreme_harmless",
                     "mature_ratio_extreme", "qc_young_delay_supported",
                     "qc_young_delay_exaggerated", "qc_midage_hump_flattened",
                     "operational_eligible", "operational_excluded", "policy",
                     "reasons"])}

### 6.3 Zero-volume answer

Raw RSYC is **never zero at age 1** in the 487 modelled curves. No curve is
all-zero. {int((modelled_v2(df)['zero_class'] != 'none').sum())} curves have at
least one published zero; {int((modelled_v2(df)['zero_class'] == 'invalid_zero_in_fitted_range').sum())}
have a zero inside the fitted age range and
{int((modelled_v2(df)['zero_class'] == 'invalid_zero_extrapolated_rounding').sum())}
have zeros only before the model minimum age (ages 1-9, or age 1 for QC models
with minimum 20/50). Every one is a v2 ratio underflow: the fitted ratio at the
first fitted age is about 1e-6 to 1e-4, and the one-decimal payload rounds the
product to 0.0. The defect is not a zero raw curve and not a negative-volume
bug.

**No young-age ratio floor was added.** The observed age-10 ratios are
themselves 1e-6 to 1e-4 (including the literal QC `-13.8155` sentinel), so the
data do not support a floor large enough to remove the display zero; such a
floor would be invented. The defensible fix is exclusion/truncation, which is
what the operational disposition does.

### 6.4 Ratio-extreme answer

{int((modelled_v2(df)['ratio_extreme_count'] > 0).sum())} modelled curves have
at least one ratio outside [0.2, 2.0]. They split into three cases:

- **Harmful juvenile suppression:** {int((modelled_v2(df)['juvenile_ratio_class'] == 'juvenile_ratio_extreme_harmful').sum())}
  curves have v2/raw < 0.01 at an age where raw volume is at least 20 m3/ha.
  This is not “raw near zero”; a material raw volume is suppressed to near
  zero. These curves are excluded from the operational set.
- **Harmless juvenile delay:** {int((modelled_v2(df)['juvenile_ratio_class'] == 'juvenile_ratio_extreme_harmless').sum())}
  curves have a ratio below 0.2 but a material v2 volume at the extreme (ratio
  >= 0.01). The delay is consistent with the observed juvenile ratio and is
  flagged, not excluded.
- **Mature level review:** {int((modelled_v2(df)['mature_ratio_class'] == 'mature_ratio_extreme_data_supported').sum())}
  curves have a mature ratio outside [0.2, 2.0], but R100 equals the observed
  stable PSP/PEP fit at age 100. BC coastal and boreal-pine R100 values are
  2.3-3.8; the high CMAI is about 1.2-1.7x the observed group maximum, not a
  3x coding error. QC `boreal_lichen` is below 0.2 because the observed lichen
  R100 is 0.46 and the domain is genuinely low-productivity. These are
  review flags, not automatic nonsense, and are not capped.

### 6.5 QC shape and delay

- Mean normalized shape r vs raw: **{qc_shape_mean:.4f}** (median
  {qc_shape_median:.4f}); no QC curve meets the strict shape-identical test.
- Young delay supported: **{int((modelled_v2(df)['qc_young_delay_class'] == 'qc_young_delay_supported').sum())}**
  modelled QC curves (`boreal_lichen`, white spruce-fir, and the donor
  deciduous model). The age-20 ratio matches the observed median within about
  25%.
- Young delay exaggerated: **{int((modelled_v2(df)['qc_young_delay_class'] == 'qc_young_delay_exaggerated').sum())}**
  modelled QC curves. `boreal_moss` is the clear case: model ratio 0.174 at
  age 20 vs observed median 0.525. `temperate_hardwood|spruce_fir` is also
  below the observed level but is excluded for the zero defect and is marked
  `fit_thin_unusable`.
- Mid-age hump flattened: **{int((modelled_v2(df)['qc_shape_class'] == 'qc_midage_hump_flattened').sum())}**
  modelled QC curves, in white and yellow spruce-fir. The monotone spline
  under-predicts the observed age-50 ratio (white: 0.79 vs 0.93; yellow: 0.71
  vs 0.83). This is a model-shape limitation, not a reason to tune the audit;
  the curves are flagged and the yellow model is excluded for its zero defect.

The lower QC level is supported by observed V100 ratios. The juvenile delay is
only partly supported: supported in `boreal_lichen` and white spruce-fir,
exaggerated in `boreal_moss`, and flattened at mid-age in white/yellow
spruce-fir. No model was refitted to make these counts smaller.

### 6.6 Anchor rounding

`anchor_age` is 100 and `anchor_ratio` equals `r100_potential` for every
modelled curve. The strict 1e-6 test still fails for all 487 modelled curves
only because the UI payload is rounded to one decimal; the beyond-rounding
count is 0 under `0.05 x (1 + R100) / raw_V100`. The anchor is enforced to
payload precision. Do not change the anchor and do not refit because the
literal 1e-6 test fails on the rounded arrays.

## 7. Fix recommendation before v4.0

No silent patch. Each item needs a model refit or an explicit display/quality
flag, followed by validation against observed PSP/PEP data.

1. **P0 — juvenile ratio underflow and age truncation.** The monotone ratio
   spline produces ratios below 0.01 (and exact zero payload values) at ages
   10-20 for `BC|moist_interior|spruce_fir`, `BC|moist_interior|conifer_mixed`,
   `BC|dry_interior|conifer_mixed`, `BC|boreal_spruce_fir|spruce_fir` and
   several QC moss/mixedwood models. Refit with a lower-age constraint that is
   supported by observations, or truncate the published curve at the fitted age
   minimum. **No floor was added here**: the observed age-10 ratios are
   themselves 1e-6 to 1e-4, so a display-clearing floor would be invented. The
   explicit fix in this audit is the operational exclusion of curves with a
   zero or a harmful juvenile suppression; the provisional payload still shows
   them with a flag. This is the largest user-facing nonsense in the payload
   (121 BC and 77 QC modelled curves have at least one zero; 61 BC and 71 QC
   have a zero inside the fitted ages).
2. **P1 — BC level errors, high and low: review, do not blindly cap.** The
   `coastal_spruce` (R100 3.85, CMAI up to 22), `coastal` conifer-mixed
   (R100 2.62, CMAI up to 17),
   `boreal_spruce_fir` pine (R100 2.27, CMAI up to 9) and one coastal
   deciduous curve (CMAI 12.05, R100 1.16) are about 1.2-1.7x the observed
   group CMAI maxima, not 2-4x. `coastal_fir` has a high R100 but its CMAI
   8.5 is inside the observed spruce/fir range, so it is not a high-CMAI
   case. Coastal CWH CMAI can exceed 12, so the `>12`
   flag alone is not a failure. The clearest concern is
   `boreal_spruce_fir|pine` (9.0 vs observed pine max 5.21, 1.7x); for the
   coastal curves check V100 and CMAI age against the CWH fits rather than
   applying a blanket cap. The same review must cover the low tail: 61
   `boreal_spruce_fir|spruce_fir` curves have median CMAI 2.11 vs observed
   minimum 2.91, and 17 boreal pine curves are below 3.55. If the
   species/domain evidence does not support the high or low end, split or
   re-anchor that model; otherwise publish it with a species-specific flag.
3. **P1 — monotone-spline mid-age bias.** In QC white and yellow spruce-fir
   the observed ratio is hump-shaped (e.g. white spruce observed 0.96 at age
   50 vs model 0.79). A monotone spline cannot represent the hump. Refit with
   a shape that allows a mid-age maximum, or split the ratio model at the
   hump; do not accept the flat plateau as validated.
4. **P1 — extrapolation beyond fitted age.** 109/190 QC modelled curves have
   `model_age_max` below 200 (110-190) but the payload extends to 200.
   Every modelled curve also starts before its fitted age minimum: BC models
   start at age 10 and QC at 10/20/50, while arrays start at 1. Either extend the fit with
   observed support or truncate the published domain and label the rest
   `extrapolated`. The current `extrapolated` flag is true for every modelled
   curve, so it does not discriminate.
5. **P1 — QC no-model coverage.** 484/674 QC curves have no ratio model
   (72%). Keep them explicit no-model; do not reuse a neighbouring subdomain
   donor. If coverage is a v4 goal, fit the missing groups (pine, larch,
   deciduous moss/lichen/yellow) or publish the gap.
6. **P1 — QC boreal lichen low tail.** 6 curves have CMAI 0.24-0.46, below
   the 0.5 flag. This is plausible low-productivity lichen (observed fit
   0.395) but the tile holdout fails (0.496). Keep the model flagged, not
   silently smoothed.
7. **P2 — raw RSYC juvenile artifact.** Raw CMAI age <10 in 345/485 BC and
   383/674 QC curves because raw volume is already large at age 1. Fix the raw
   curve age origin or explicitly start CMAI at age 10; do not use raw CMAI as
   a v2 benchmark.
8. **P2 — v1.** Remove v1 from any comparison gate. It is
   `experimental_no_fit`; v2-vs-v1 correlation is descriptive only.
9. **P2 — anchor test precision.** The literal 1e-6 anchor test cannot pass
   on the one-decimal UI payload: all 487 modelled curves mismatch, but none
   exceeds the rounding tolerance. Publish enough precision for the anchor
   check, or run the 1e-6 test on the unrounded model output in the build
   pipeline. Do not refit merely because the rounded payload fails 1e-6.

## 8. Caveats

- Observed CMAI ranges are from fitted curves, not independent plot CMAI.
  BC PSP CMAI is the maximum of the reported 50/100/150/culmination values;
  the age grid is coarse and includes unstable/monotone fits. The true
  observed V/age maximum could lie between those points. Using
  `cmai_culmination` instead would overstate the gap substantially (CWH
  spruce is 6.76 at culmination but 17.84 at age 50), which is why the audit
  uses the V/age maximum.
- QC `deciduous` comparison uses `intolerant_hardwood` as a proxy; QC
  `conifer_mixed` has no usable observed fit.
- The PSP/QC PAI-by-age files are increment observations, not V/age CMAI;
  they were used only as context and do not define the CMAI ranges here.
- All v2 curves are total volume. Merchantable curves were not audited and
  must not be compared with these numbers.
- The v2 payload rounds to one decimal, so sub-0.05 m3/ha values appear as
  zero. The audit treats those as non-positive display values, which is the
  correct user-facing behavior even if the underlying model value is tiny.

## 9. Outputs

- `v2_curve_audit.csv` — one row per curve x basis (4,636 rows), including
  `zero_class`, `juvenile_ratio_class`, `mature_ratio_class`, `hard_unusable`,
  `qc_young_delay_class`, `qc_shape_class`, `operational_eligible`,
  `disposition` and `disposition_reason`.
- `v2_audit_summary.csv` — flags by province/domain/group/basis plus
  domain and province aggregates and operational counts.
- `v2_cmai_audit.png` — CMAI age/value distributions, v2 scatter, ratio
  profile, shape correlation and flag counts.
- `workflows/national/transform/audit_v2_curves.py` — reusable audit script
  (the CSV/PNG/report above remain uncommitted under `tmp/v2_audit/`).
- `workflows/national/transform/config/v2_model_flags.json` — committed
  per-model disposition, policy, reasons and evidence.

## 10. Bottom line

- QC v2 is **not** shape-identical to RSYC: 0/190 meet the strict definition.
  It is a lower, delayed RSYC: mean normalized shape r {qc_shape_mean:.3f},
  ratio@20 median {modelled_qc['ratio_20'].median():.2f},
  ratio@100 median {modelled_qc['ratio_100'].median():.2f}.
- The lower level is largely supported by observed V100 ratios; the juvenile
  delay is only partly supported and is exaggerated at age 20 in
  `boreal_moss`.
- BC is not uniformly high: 89/297 curves are below the observed group
  minimum (mostly boreal spruce/fir), while the high end is 1.2-1.7x the
  observed group CMAI maxima, not 2-4x. 23 curves exceed 12 m3/ha/yr (max
  22), but observed CWH spruce/fir CMAI can exceed 12; the clearest high
  concern is `boreal_spruce_fir|pine` (1.7x). Widespread juvenile zero
  volumes remain the bigger user-facing defect.
- 484 QC and 188 BC curves are explicit no-model; they are not usable v2
  curves and must not be silently backfilled.
- The V100 anchor is correct in the model fields (`anchor_age` 100,
  `anchor_ratio` = `r100_potential`) and matches the published arrays within
  one-decimal rounding; the strict 1e-6 test fails for all 487 modelled
  curves only because of that rounding, with 0 beyond the rounding tolerance.
- The operational subset is **{len(operational[operational.province=='BC'])} BC**
  and **{len(operational[operational.province=='QC'])} QC** curves. It contains
  0 zero-volume curves, 0 strict hard-unusable curves, and 0 harmful juvenile
  suppressions. Ratio extremes that remain are either harmless juvenile delays
  or data-supported mature levels, and are explicitly flagged.
- v2 is clean enough for a **provisional** portal display of the operational
  subset with the flags above. It is **not** production or national validation:
  the BC mature level, QC mid-age hump, QC no-model coverage (484/674), and the
  extrapolation beyond fitted ages remain open.
"""
    path.write_text(report, encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df, observed = build_audit_table()
    qc_curves = load_payload("QC")
    qc_ratio = qc_model_ratio_table(qc_curves)
    summary = summarize_audit(df)
    worst = worst_cases(df, 20)

    audit_path = OUT / "v2_curve_audit.csv"
    summary_path = OUT / "v2_audit_summary.csv"
    plot_path = OUT / "v2_cmai_audit.png"
    report_path = OUT / "REPORT.md"

    df.to_csv(audit_path, index=False)
    summary.to_csv(summary_path, index=False)
    make_plot(df, plot_path)
    build_report(df, summary, qc_ratio, observed, worst, report_path)

    v2p = df[df.basis == "v2_potential"]
    print("\n=== QC shape summary (v2 potential) ===")
    qc = v2p[(v2p.province == "QC") & v2p.cmai_peak.notna()]
    print(f"modelled QC curves: {len(qc)}")
    print(f"mean normalized shape r vs raw: {qc['shape_r_vs_raw'].mean():.4f}")
    print(f"median normalized shape r: {qc['shape_r_vs_raw'].median():.4f}")
    print(f"r>0.995: {(qc['shape_r_vs_raw']>0.995).sum()}/{len(qc)}")
    print(f"shape_identical (r>0.995 and ratio range<0.1): {int(qc['flag_shape_identical'].sum())}/{len(qc)}")
    print(f"regen_delay strict: {int(qc['flag_regen_delay'].sum())}/{len(qc)}")
    print(f"regen_delay loose: {int(qc['flag_regen_delay_loose'].sum())}/{len(qc)}")
    print(f"ratio@20<0.5: {(qc['ratio_20']<0.5).sum()}/{len(qc)}")
    print("ratio median @20/50/100/200: "
          f"{qc['ratio_20'].median():.3f}/{qc['ratio_50'].median():.3f}/"
          f"{qc['ratio_100'].median():.3f}/{qc['ratio_200'].median():.3f}")

    print("\n=== v2 CMAI summary ===")
    for province in PROVINCES:
        sub = v2p[(v2p.province == province) & v2p.cmai_peak.notna()]
        print(f"{province}: n={len(sub)} CMAI age median={sub['cmai_age'].median():.0f} "
              f"range={sub['cmai_age'].min():.0f}-{sub['cmai_age'].max():.0f}; "
              f"CMAI value median={sub['cmai_peak'].median():.2f} "
              f"range={sub['cmai_peak'].min():.2f}-{sub['cmai_peak'].max():.2f}; "
              f"no_model={int(v2p[(v2p.province==province)]['flag_no_model'].sum())}")

    print("\n=== Top v2 flags ===")
    for province in PROVINCES:
        sub = v2p[v2p.province == province]
        print(f"\n{province}:")
        for name in CORE_FLAGS:
            n = int(sub[f"flag_{name}"].fillna(0).sum())
            if n:
                print(f"  {name}: {n}")
        print(f"  anchor_mismatch (strict 1e-6): {int(sub['flag_anchor_mismatch'].fillna(0).sum())}")
        print(f"  anchor_mismatch_beyond_rounding: {int(sub['flag_anchor_mismatch_beyond_rounding'].fillna(0).sum())}")

    print("\n=== Curve dispositions (v2 potential, modelled) ===")
    print(disposition_summary(df).to_string(index=False))
    print("\n=== Before / after operational set ===")
    print(before_after_summary(df).to_string(index=False))

    print(f"\nWrote {audit_path} ({len(df)} rows)")
    print(f"Wrote {summary_path} ({len(summary)} rows)")
    print(f"Wrote {plot_path}")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
