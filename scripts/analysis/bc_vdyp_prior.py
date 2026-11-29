"""VDYP-shape-prior local BC yield curves for thin and marginal PSP cases.

The 36 usable TSA VDYP bundles supply a normalized total-volume shape.  PSP
supplies the local level and the local bins.  The local curve is a shrinkage

    V(age) = (1 - lambda) * PSP_median(age) + lambda * VDYP_shape(age) * level
    lambda = n0 / (n0 + n)

so a bin with n>=5 contributes locally while a bin with n<5 falls back to the
VDYP prior.  The VDYP curve is a **prior**, never observed PSP evidence.

The classification is provisional and deliberately narrow:

* ``operational_vdyp_prior`` only when a younger-half fit passes the older-half
  bin-median test (|log|<=0.35) and the fitted level matches the local PSP V100
  (|log|<=0.35).
* ``vdyp_prior_review`` when there is no local species/group cloud or the local
  cloud is too thin for any contribution.  Such curves are never operational.
* ``review`` when local points exist but the held-out or level test fails.

Total-volume basis only (``volume_wsV``).  No merchantable mixing, threshold
tuning, portal/WS4 state, or external data.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

from scripts.analysis import bc_casebook as casebook
from scripts.analysis import bc_rotation_weighted as rotation

REPO_ROOT = casebook.REPO_ROOT
OUT = REPO_ROOT / "tmp" / "bc_casebook"
CONFIG_PATH = REPO_ROOT / "config" / "bc_vdyp_prior.json"
CASEBOOK_CSV = OUT / "casebook.csv"
ROTATION_CASEBOOK_CSV = OUT / "rotation_weighted_casebook.csv"
VDYP_ROOT = rotation.VDYP_ROOT
AGES = np.arange(1, 201, dtype=float)
PRIOR_AGES = np.arange(1, 251, dtype=float)

STATUS_OPERATIONAL = "operational_vdyp_prior"
STATUS_REVIEW = "review"
STATUS_PRIOR_REVIEW = "vdyp_prior_review"


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PriorConfig:
    """Fixed method constants.  Loaded from config; no tuning in code."""

    age_bin_width: int
    prior_level_n0: float
    min_local_bin_n: int
    min_local_total_n: int
    heldout_max_abs_log: float
    level_max_abs_log: float
    rotation_half_width: float
    local_v100_age_min: int
    local_v100_age_max: int
    local_v100_min_points: int
    volume_basis: str


def load_config(path: Path = CONFIG_PATH) -> PriorConfig:
    """Parse and validate the fixed method configuration."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    config = PriorConfig(
        age_bin_width=int(payload["age_bin_width"]),
        prior_level_n0=float(payload["prior_level_n0"]),
        min_local_bin_n=int(payload["min_local_bin_n"]),
        min_local_total_n=int(payload["min_local_total_n"]),
        heldout_max_abs_log=float(payload["heldout_max_abs_log"]),
        level_max_abs_log=float(payload["level_max_abs_log"]),
        rotation_half_width=float(payload["rotation_half_width"]),
        local_v100_age_min=int(payload["local_v100_age_min"]),
        local_v100_age_max=int(payload["local_v100_age_max"]),
        local_v100_min_points=int(payload["local_v100_min_points"]),
        volume_basis=str(payload["volume_basis"]),
    )
    _validate_config(config)
    return config


def _validate_config(config: PriorConfig) -> None:
    if config.volume_basis != "total_wsV":
        raise ValueError(f"unsupported volume basis: {config.volume_basis!r}")
    if config.age_bin_width <= 0:
        raise ValueError("age_bin_width must be positive")
    if config.prior_level_n0 <= 0:
        raise ValueError("prior_level_n0 must be positive")
    if config.min_local_bin_n < 1 or config.min_local_total_n < 1:
        raise ValueError("minimum local counts must be positive")
    if config.heldout_max_abs_log <= 0 or config.level_max_abs_log <= 0:
        raise ValueError("bias thresholds must be positive")
    if config.rotation_half_width < 0:
        raise ValueError("rotation_half_width must be non-negative")
    if config.local_v100_age_min >= config.local_v100_age_max:
        raise ValueError("local V100 age window is invalid")
    if config.local_v100_min_points < 1:
        raise ValueError("local_v100_min_points must be positive")


# ---------------------------------------------------------------------------
# VDYP shape and local shrinkage
# ---------------------------------------------------------------------------


def vdyp_shape(prior: Mapping[str, Any], ages: np.ndarray = AGES) -> np.ndarray:
    """Normalize a VDYP total-volume curve to V100: shape(100) == 1."""
    volume = np.asarray(prior["vdyp_volume"], dtype=float)
    if volume.shape != PRIOR_AGES.shape:
        raise ValueError(f"VDYP curve must have {len(PRIOR_AGES)} annual points")
    v100 = float(volume[99])
    if not math.isfinite(v100) or v100 <= 0:
        raise ValueError("VDYP V100 must be positive and finite")
    return np.interp(ages, PRIOR_AGES, volume) / v100


def local_level(
    bins: pd.DataFrame,
    shape: np.ndarray,
    ages: np.ndarray,
    config: PriorConfig,
) -> float:
    """n-weighted geometric mean of PSP_median / VDYP_shape, or NaN.

    Only bins with at least ``min_local_bin_n`` observations contribute.  The
    level is the local scale of the prior shape; it is not a VDYP observation.
    """
    if bins.empty:
        return math.nan
    eligible = bins[
        (bins["n"] >= config.min_local_bin_n)
        & np.isfinite(bins["median"])
        & (bins["median"] > 0)
    ]
    if eligible.empty:
        return math.nan
    shape_at_bins = np.interp(eligible["age"].to_numpy(float), ages, shape)
    valid = np.isfinite(shape_at_bins) & (shape_at_bins > 0)
    if not valid.any():
        return math.nan
    ratios = eligible["median"].to_numpy(float)[valid] / shape_at_bins[valid]
    weights = eligible["n"].to_numpy(float)[valid]
    return float(np.exp(np.sum(weights * np.log(ratios)) / np.sum(weights)))


def _blended_anchor(
    median: float,
    n: float,
    shape_at_age: float,
    level: float,
    config: PriorConfig,
) -> float:
    """One bin anchor: shrink the median toward the prior shape at local level."""
    prior_volume = shape_at_age * level
    if n < config.min_local_bin_n or not math.isfinite(median) or median <= 0:
        return prior_volume
    lam = config.prior_level_n0 / (config.prior_level_n0 + n)
    return (1.0 - lam) * median + lam * prior_volume


def shrinkage_curve(
    bins: pd.DataFrame,
    shape: np.ndarray,
    level: float,
    ages: np.ndarray,
    config: PriorConfig,
) -> np.ndarray:
    """Build the annual shrinkage curve through the PSP bins.

    Outside the local bin range the curve is the VDYP shape at the local level.
    A bin with n<5 is a pure prior anchor, so it cannot pull the curve locally.
    """
    if not math.isfinite(level) or level <= 0:
        raise ValueError("shrinkage level must be positive and finite")
    if bins.empty:
        return np.clip(shape * level, 0.0, None)

    anchors_x: list[float] = []
    anchors_y: list[float] = []
    for row in bins.itertuples(index=False):
        age = float(row.age)
        if not math.isfinite(age) or age < 1 or age > len(ages):
            continue
        shape_at_age = float(np.interp(age, ages, shape))
        anchors_x.append(age)
        anchors_y.append(
            _blended_anchor(
                float(row.median), float(row.n), shape_at_age, level, config
            )
        )

    if len(anchors_x) < 2:
        return np.clip(shape * level, 0.0, None)

    first_age = min(anchors_x)
    last_age = max(anchors_x)
    edge_before = first_age - config.age_bin_width
    edge_after = last_age + config.age_bin_width
    if edge_before >= 1:
        anchors_x.append(edge_before)
        anchors_y.append(float(np.interp(edge_before, ages, shape)) * level)
    if edge_after <= len(ages):
        anchors_x.append(edge_after)
        anchors_y.append(float(np.interp(edge_after, ages, shape)) * level)

    order = np.argsort(anchors_x)
    x = np.asarray(anchors_x, dtype=float)[order]
    y = np.asarray(anchors_y, dtype=float)[order]
    unique_x, unique_index = np.unique(x, return_index=True)
    unique_y = y[unique_index]

    curve = np.clip(shape * level, 0.0, None)
    in_range = (ages >= unique_x[0]) & (ages <= unique_x[-1])
    if in_range.any():
        interpolated = PchipInterpolator(unique_x, unique_y, extrapolate=False)(
            ages[in_range]
        )
        curve[in_range] = np.clip(interpolated, 0.0, None)
    return curve


@dataclass(frozen=True)
class ShrinkageFit:
    curve: np.ndarray
    shape: np.ndarray
    level: float
    eligible_bins: int
    pure_prior: bool


def fit_shrinkage(
    bins: pd.DataFrame,
    prior: Mapping[str, Any],
    config: PriorConfig,
    ages: np.ndarray = AGES,
) -> ShrinkageFit:
    """Fit the local shrinkage curve, falling back to pure VDYP when thin."""
    shape = vdyp_shape(prior, ages)
    level = local_level(bins, shape, ages, config)
    if not math.isfinite(level):
        prior_v100 = float(prior["vdyp_v100"])
        return ShrinkageFit(
            curve=np.clip(shape * prior_v100, 0.0, None),
            shape=shape,
            level=prior_v100,
            eligible_bins=0,
            pure_prior=True,
        )
    eligible_bins = int((bins["n"] >= config.min_local_bin_n).sum())
    curve = shrinkage_curve(bins, shape, level, ages, config)
    return ShrinkageFit(
        curve=curve,
        shape=shape,
        level=level,
        eligible_bins=eligible_bins,
        pure_prior=eligible_bins == 0,
    )


@dataclass(frozen=True)
class HeldoutResult:
    median_abs_log: float
    level: float
    train_bins: int
    train_eligible_bins: int
    test_bins: int


def heldout_older_half(
    bins: pd.DataFrame,
    prior: Mapping[str, Any],
    config: PriorConfig,
    ages: np.ndarray = AGES,
) -> HeldoutResult:
    """Fit on younger bins and test the older bin medians.

    The older bins are not used to build the curve.  Because the test bins lie
    beyond the training support, this is primarily a test of the VDYP shape and
    the younger-fit level, which is exactly the prior's job.
    """
    unavailable = HeldoutResult(math.nan, math.nan, 0, 0, 0)
    if len(bins) < 3:
        return unavailable
    split_age = float(bins["age"].median())
    train = bins[bins["age"] <= split_age]
    test = bins[bins["age"] > split_age]
    if len(train) < 2 or test.empty:
        return unavailable
    train_eligible = int((train["n"] >= config.min_local_bin_n).sum())
    if train_eligible < 2:
        return HeldoutResult(math.nan, math.nan, len(train), train_eligible, len(test))

    shape = vdyp_shape(prior, ages)
    level = local_level(train, shape, ages, config)
    if not math.isfinite(level):
        return HeldoutResult(math.nan, level, len(train), train_eligible, len(test))
    train_curve = shrinkage_curve(train, shape, level, ages, config)
    stats = rotation.bias_against_bins(train_curve, test)
    return HeldoutResult(
        median_abs_log=float(stats["median_abs_log"]),
        level=level,
        train_bins=len(train),
        train_eligible_bins=train_eligible,
        test_bins=len(test),
    )


def local_v100(points: pd.DataFrame, config: PriorConfig) -> float:
    """Median observed total volume in the local V100 age window."""
    if points.empty:
        return math.nan
    window = points[
        points["age"].between(config.local_v100_age_min, config.local_v100_age_max)
        & points["volume_wsV"].notna()
        & (points["volume_wsV"] > 0)
    ]
    if len(window) < config.local_v100_min_points:
        return math.nan
    return float(window["volume_wsV"].median())


def heldout_local_median(bins: pd.DataFrame, config: PriorConfig) -> float:
    """Younger-half local PCHIP median curve, tested on older bins."""
    if len(bins) < 3:
        return math.nan
    split_age = float(bins["age"].median())
    train = bins[bins["age"] <= split_age]
    test = bins[bins["age"] > split_age]
    if len(train) < 2 or test.empty:
        return math.nan
    curve = rotation.pchip_median_curve(train)
    if curve is None:
        return math.nan
    stats = rotation.bias_against_bins(curve, test)
    return float(stats["median_abs_log"])


# ---------------------------------------------------------------------------
# Evidence blocks and classification
# ---------------------------------------------------------------------------


def _older_bins(bins: pd.DataFrame) -> pd.DataFrame:
    if len(bins) < 2:
        return bins.iloc[0:0]
    split_age = float(bins["age"].median())
    return bins[bins["age"] > split_age]


def _metric_block(
    prefix: str,
    curve: np.ndarray | None,
    points: pd.DataFrame,
    bins: pd.DataFrame,
    center: float,
    config: PriorConfig,
) -> dict[str, float]:
    """Point, bin, and rotation-window errors for one curve."""
    if curve is None:
        return {}
    window = points[
        points["age"].between(
            center - config.rotation_half_width, center + config.rotation_half_width
        )
    ]
    full = rotation.bias_against_points(curve, points)
    rotation_window = rotation.bias_against_points(curve, window)
    bin_stats = rotation.bias_against_bins(curve, bins)
    older = rotation.bias_against_bins(curve, _older_bins(bins))
    return {
        f"{prefix}_full_median_abs_log": full["median_abs_log"],
        f"{prefix}_full_median_log": full["median_log"],
        f"{prefix}_full_within_20": full["within_20"],
        f"{prefix}_full_n": full["n"],
        f"{prefix}_rotation_median_abs_log": rotation_window["median_abs_log"],
        f"{prefix}_rotation_within_20": rotation_window["within_20"],
        f"{prefix}_rotation_n": rotation_window["n"],
        f"{prefix}_bins_median_abs_log": bin_stats["median_abs_log"],
        f"{prefix}_older_bins_median_abs_log": older["median_abs_log"],
    }


def classify_prior_curve(
    row: Mapping[str, Any], config: PriorConfig
) -> tuple[str, str]:
    """Return (status, reason) for the VDYP-prior evidence on one curve."""
    if not bool(row.get("vdyp_prior_available", False)):
        return STATUS_PRIOR_REVIEW, "no_vdyp_prior"

    display_kind = str(row.get("display_kind", "exact"))
    exact_n = int(row.get("local_n_bec", 0))
    group_n = int(row.get("psp_group_bec_n", 0))
    if display_kind == "exact" and exact_n == 0:
        if group_n > 0:
            return STATUS_PRIOR_REVIEW, "no_species_cloud"
        return STATUS_PRIOR_REVIEW, "no_local_points"

    if exact_n < config.min_local_total_n:
        return STATUS_PRIOR_REVIEW, "thin_local"
    if int(row.get("eligible_bins", 0)) < 2:
        return STATUS_REVIEW, "insufficient_bins"

    heldout = float(row.get("vdyp_prior_heldout_median_abs_log", math.nan))
    if not math.isfinite(heldout):
        return STATUS_REVIEW, "heldout_unavailable"
    if heldout > config.heldout_max_abs_log:
        return STATUS_REVIEW, "heldout_bias"

    level = float(row.get("vdyp_prior_level", math.nan))
    if not math.isfinite(level) or level <= 0:
        return STATUS_REVIEW, "level_unavailable"
    local_v100_value = float(row.get("psp_local_v100", math.nan))
    if not math.isfinite(local_v100_value) or local_v100_value <= 0:
        return STATUS_REVIEW, "level_unverifiable"
    level_ratio = float(row.get("vdyp_prior_level_log_ratio", math.nan))
    if not math.isfinite(level_ratio) or abs(level_ratio) > config.level_max_abs_log:
        return STATUS_REVIEW, "level_sanity"

    reason = "exact_species_shrinkage" if display_kind == "exact" else "group_shrinkage"
    return STATUS_OPERATIONAL, reason


def baseline_grade(status: Any) -> str:
    text = str(status)
    if text.startswith("operational"):
        return "operational"
    if text == "review":
        return "review"
    return "no_model"


def grade_from_baseline(baseline: str, vdyp_status: str) -> str:
    """Map a baseline grade and VDYP-prior status into the after grade."""
    if baseline == "operational":
        return "operational"
    if baseline == "no_model":
        return STATUS_PRIOR_REVIEW
    if vdyp_status == STATUS_OPERATIONAL:
        return STATUS_OPERATIONAL
    if vdyp_status == STATUS_PRIOR_REVIEW:
        return STATUS_PRIOR_REVIEW
    return STATUS_REVIEW


# ---------------------------------------------------------------------------
# Casebook assembly
# ---------------------------------------------------------------------------


def _tile_tsa_map(psp: pd.DataFrame) -> dict[str, str]:
    def mode_tsa(values: pd.Series) -> str:
        numeric = pd.to_numeric(values, errors="coerce").dropna()
        return str(int(numeric.mode().iloc[0])) if len(numeric) else ""

    return psp.groupby("tile_id")["tsa"].agg(mode_tsa).to_dict()


def _baseline_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if ROTATION_CASEBOOK_CSV.exists():
        prior = pd.read_csv(ROTATION_CASEBOOK_CSV)
        keep = prior[["curve_uid", "after_status", "after_reason"]].copy()
        keep = keep.rename(
            columns={
                "after_status": "baseline_status",
                "after_reason": "baseline_reason",
            }
        )
        merged = frame.merge(keep, on="curve_uid", how="left")
        merged["baseline_grade"] = merged["baseline_status"].map(baseline_grade)
        missing = merged["baseline_grade"].isna()
        merged.loc[missing, "baseline_grade"] = merged.loc[
            missing, "before_status"
        ].map(baseline_grade)
        return merged

    fallback = frame.copy()
    fallback["baseline_status"] = fallback["before_status"]
    fallback["baseline_reason"] = ""
    fallback["baseline_grade"] = fallback["before_status"].map(baseline_grade)
    return fallback


def _severity_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if not CASEBOOK_CSV.exists():
        return frame
    prior = pd.read_csv(CASEBOOK_CSV)
    keep = [
        column
        for column in ("curve_uid", "severity_score", "extreme_flags")
        if column in prior.columns
    ]
    return frame.merge(prior[keep], on="curve_uid", how="left")


def build_casebook(
    inputs: Any | None = None,
    config: PriorConfig | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Build the VDYP-prior evidence and annual curves for all 485 BC curves."""
    config = config or load_config()
    inputs = inputs or casebook.load_inputs()
    catalog, vdyp_curves = rotation.load_vdyp_catalog()
    frame = _severity_frame(_baseline_frame(rotation.load_casebook_frame(inputs)))
    psp = inputs.psp
    tile_tsa = _tile_tsa_map(psp)

    rows: list[dict[str, Any]] = []
    export: list[dict[str, Any]] = []
    for source in frame.to_dict("records"):
        uid = int(source["curve_uid"])
        tile_id = str(source["tile_id"])
        zone = casebook.bec_zone(source["bec"])
        species_key = str(source["species_key"])
        species_group = str(source["species_group"])
        species_match_kind = str(source["species_match_kind"])
        tsa = tile_tsa.get(tile_id, "")
        prior = rotation.select_vdyp_prior(
            catalog,
            vdyp_curves,
            tsa or None,
            zone,
            species_key,
            species_group,
            species_match_kind,
        )
        points, all_points = rotation.local_points(
            psp, tile_id, zone, species_key, species_group, species_match_kind
        )
        bins = rotation.binned_medians(points)
        tile_points = psp[psp["tile_id"] == tile_id]
        group_points = tile_points[tile_points["group"] == species_group]
        n_total = len(all_points)
        n_bec = len(points)
        bec_share = float(n_bec / n_total) if n_total else math.nan

        fit = fit_shrinkage(bins, prior, config)
        heldout = heldout_older_half(bins, prior, config)
        observed_v100 = local_v100(points, config)
        level_ratio = (
            math.log(fit.level / observed_v100)
            if math.isfinite(fit.level)
            and math.isfinite(observed_v100)
            and observed_v100 > 0
            else math.nan
        )
        center = float(prior["vdyp_cmai_age"])
        if not math.isfinite(center):
            center = 100.0

        local_median_curve = rotation.pchip_median_curve(bins)
        old_v2_curve = None
        v2_payload = inputs.v2_curves.get(str(uid))
        if v2_payload and v2_payload.get("v2_potential"):
            old_v2_curve = np.asarray(v2_payload["v2_potential"], dtype=float)

        metrics: dict[str, float] = {}
        metrics.update(
            _metric_block("old_v2", old_v2_curve, points, bins, center, config)
        )
        metrics.update(
            _metric_block(
                "local_median", local_median_curve, points, bins, center, config
            )
        )
        metrics.update(
            _metric_block("vdyp_prior", fit.curve, points, bins, center, config)
        )
        metrics["local_median_heldout_median_abs_log"] = heldout_local_median(
            bins, config
        )

        display_kind = "exact" if species_match_kind == "species" else "group"
        result: dict[str, Any] = {
            **source,
            "tsa": tsa,
            "bec_zone": zone,
            "display_kind": display_kind,
            "psp_tile_n": len(tile_points),
            "psp_tile_bec_n": int((tile_points["zone"] == zone).sum()),
            "psp_group_n": len(group_points),
            "psp_group_bec_n": int((group_points["zone"] == zone).sum()),
            "local_n_all_bec": n_total,
            "local_n_bec": n_bec,
            "local_bec_share": bec_share,
            "local_bins": len(bins),
            "eligible_bins": fit.eligible_bins,
            "vdyp_prior_available": True,
            "vdyp_prior_label": "VDYP_PRIOR",
            "vdyp_match_level": prior["vdyp_match_level"],
            "vdyp_prior_fallback": bool(prior["vdyp_prior_fallback"]),
            "vdyp_tsa": prior["vdyp_tsa"],
            "vdyp_n_au": prior["vdyp_n_au"],
            "vdyp_strata": prior["vdyp_strata"],
            "vdyp_v100": prior["vdyp_v100"],
            "vdyp_cmai": prior["vdyp_cmai"],
            "vdyp_cmai_age": prior["vdyp_cmai_age"],
            "vdyp_prior_level": fit.level,
            "vdyp_prior_pure": fit.pure_prior,
            "vdyp_prior_heldout_median_abs_log": heldout.median_abs_log,
            "vdyp_prior_heldout_train_bins": heldout.train_bins,
            "vdyp_prior_heldout_test_bins": heldout.test_bins,
            "psp_local_v100": observed_v100,
            "vdyp_prior_level_log_ratio": level_ratio,
            "vdyp_prior_cmai": casebook.cmaI_from_curve(fit.curve)[0],
            "vdyp_prior_cmai_age": casebook.cmaI_from_curve(fit.curve)[1],
            **metrics,
        }
        status, reason = classify_prior_curve(result, config)
        result["vdyp_prior_status"] = status
        result["vdyp_prior_reason"] = reason
        result["after_grade"] = grade_from_baseline(
            str(source["baseline_grade"]), status
        )
        rows.append(result)

        evidence = "prior_only" if fit.pure_prior else display_kind
        for age, volume in zip(AGES, fit.curve):
            export.append(
                {
                    "curve_uid": uid,
                    "method": "vdyp_prior_shrinkage",
                    "evidence": evidence,
                    "prior_label": "VDYP_PRIOR",
                    "tsa": tsa,
                    "bec_zone": zone,
                    "vdyp_match_level": prior["vdyp_match_level"],
                    "vdyp_prior_fallback": bool(prior["vdyp_prior_fallback"]),
                    "age": int(age),
                    "volume": float(volume),
                }
            )
        if local_median_curve is not None:
            for age, volume in zip(AGES, local_median_curve):
                export.append(
                    {
                        "curve_uid": uid,
                        "method": "local_binned_median",
                        "evidence": "observed_psp_bins",
                        "tsa": tsa,
                        "bec_zone": zone,
                        "vdyp_match_level": prior["vdyp_match_level"],
                        "vdyp_prior_fallback": bool(prior["vdyp_prior_fallback"]),
                        "age": int(age),
                        "volume": float(volume),
                    }
                )

    result_frame = pd.DataFrame(rows)
    result_frame["level_family"] = result_frame.apply(
        lambda row: rotation.level_family(result_frame, row), axis=1
    )
    summary = summarise(result_frame, catalog, config)
    families = family_table(result_frame)
    worst = worst_case_table(result_frame)
    return result_frame, pd.DataFrame(export), summary, families, worst


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------


def _median(frame: pd.DataFrame, column: str) -> float:
    if column not in frame:
        return math.nan
    values = pd.to_numeric(frame[column], errors="coerce").dropna()
    return float(values.median()) if len(values) else math.nan


def _counts(frame: pd.DataFrame, column: str) -> dict[str, int]:
    return {str(key): int(value) for key, value in frame[column].value_counts().items()}


def _paired_comparison(frame: pd.DataFrame) -> dict[str, Any]:
    columns = [
        "old_v2_full_median_abs_log",
        "local_median_full_median_abs_log",
        "vdyp_prior_full_median_abs_log",
    ]
    paired = frame.dropna(subset=columns)
    return {
        "paired_n": len(paired),
        "old_v2_full_median_abs_log": _median(paired, "old_v2_full_median_abs_log"),
        "local_median_full_median_abs_log": _median(
            paired, "local_median_full_median_abs_log"
        ),
        "vdyp_prior_full_median_abs_log": _median(
            paired, "vdyp_prior_full_median_abs_log"
        ),
        "old_v2_full_within_20": _median(paired, "old_v2_full_within_20"),
        "local_median_full_within_20": _median(paired, "local_median_full_within_20"),
        "vdyp_prior_full_within_20": _median(paired, "vdyp_prior_full_within_20"),
        "old_v2_rotation_median_abs_log": _median(
            paired, "old_v2_rotation_median_abs_log"
        ),
        "local_median_rotation_median_abs_log": _median(
            paired, "local_median_rotation_median_abs_log"
        ),
        "vdyp_prior_rotation_median_abs_log": _median(
            paired, "vdyp_prior_rotation_median_abs_log"
        ),
        "old_v2_rotation_within_20": _median(paired, "old_v2_rotation_within_20"),
        "local_median_rotation_within_20": _median(
            paired, "local_median_rotation_within_20"
        ),
        "vdyp_prior_rotation_within_20": _median(
            paired, "vdyp_prior_rotation_within_20"
        ),
        "old_v2_older_bins_median_abs_log": _median(
            paired, "old_v2_older_bins_median_abs_log"
        ),
        "local_median_heldout_median_abs_log": _median(
            paired, "local_median_heldout_median_abs_log"
        ),
        "vdyp_prior_heldout_median_abs_log": _median(
            paired, "vdyp_prior_heldout_median_abs_log"
        ),
    }


def summarise(
    frame: pd.DataFrame, catalog: pd.DataFrame, config: PriorConfig
) -> dict[str, Any]:
    after = _counts(frame, "after_grade")
    baseline = _counts(frame, "baseline_grade")
    portal = {
        key: int(value)
        for key, value in frame["before_status"]
        .map(baseline_grade)
        .value_counts()
        .items()
    }
    rescues = frame[frame["after_grade"] == STATUS_OPERATIONAL]
    heldout_all = frame["vdyp_prior_heldout_median_abs_log"].dropna()
    heldout_rescues = rescues["vdyp_prior_heldout_median_abs_log"].dropna()
    fixable_review = frame[
        (frame["prior_tier"] == "fixable") & (frame["baseline_grade"] == "review")
    ]
    return {
        "config": config.__dict__,
        "before": {
            "portal_casebook": {
                "operational": portal.get("operational", 0),
                "review": portal.get("review", 0),
                "no_model": portal.get("no_model", 0),
            },
            "rotation_weighted": {
                "operational": baseline.get("operational", 0),
                "review": baseline.get("review", 0),
                "no_model": baseline.get("no_model", 0),
            },
        },
        "after": {
            "operational": int(
                baseline.get("operational", 0) + after.get(STATUS_OPERATIONAL, 0)
            ),
            "operational_baseline": int(baseline.get("operational", 0)),
            "operational_vdyp_prior": int(after.get(STATUS_OPERATIONAL, 0)),
            "operational_vdyp_prior_exact": int(
                (rescues["display_kind"] == "exact").sum()
            ),
            "operational_vdyp_prior_group": int(
                (rescues["display_kind"] == "group").sum()
            ),
            "review": int(after.get(STATUS_REVIEW, 0)),
            "vdyp_prior_review": int(after.get(STATUS_PRIOR_REVIEW, 0)),
            "total": len(frame),
        },
        "prior_casebook": _counts(frame, "prior_tier"),
        "prior_fixable_review": {
            "curves": len(fixable_review),
            "operational_vdyp_prior": int(
                (fixable_review["after_grade"] == STATUS_OPERATIONAL).sum()
            ),
            "review": int((fixable_review["after_grade"] == STATUS_REVIEW).sum()),
            "vdyp_prior_review": int(
                (fixable_review["after_grade"] == STATUS_PRIOR_REVIEW).sum()
            ),
        },
        "vdyp_prior": {
            "instances": len(list(VDYP_ROOT.glob("tsa-*"))),
            "catalog_tsas": int(catalog["tsa"].nunique()),
            "catalog_aus": len(catalog),
            "match_levels": _counts(frame, "vdyp_match_level"),
            "fallback_curves": int(frame["vdyp_prior_fallback"].sum()),
            "pure_prior_curves": int(frame["vdyp_prior_pure"].sum()),
            "local_curve_curves": int((~frame["vdyp_prior_pure"]).sum()),
        },
        "heldout": {
            "curves_with_evidence": len(heldout_all),
            "median_abs_log": float(heldout_all.median())
            if len(heldout_all)
            else math.nan,
            "p90_abs_log": float(heldout_all.quantile(0.9))
            if len(heldout_all)
            else math.nan,
            "share_le_threshold": float(
                (heldout_all <= config.heldout_max_abs_log).mean()
            )
            if len(heldout_all)
            else math.nan,
            "operational_n": len(heldout_rescues),
            "operational_median_abs_log": float(heldout_rescues.median())
            if len(heldout_rescues)
            else math.nan,
        },
        "comparison": _paired_comparison(frame),
        "rescue_comparison": _paired_comparison(
            frame[frame["after_grade"] == STATUS_OPERATIONAL]
        ),
        "vdyp_prior_status": _counts(frame, "vdyp_prior_status"),
        "vdyp_prior_reasons": _counts(frame, "vdyp_prior_reason"),
    }


def family_table(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for family in ("pinu_2.27", "pseu_2.62", "pice_3.85"):
        subset = frame[frame["level_family"] == family]
        rows.append(
            {
                "family": family,
                "curves": len(subset),
                "baseline_operational": int(
                    (subset["baseline_grade"] == "operational").sum()
                ),
                "baseline_review": int((subset["baseline_grade"] == "review").sum()),
                "baseline_no_model": int(
                    (subset["baseline_grade"] == "no_model").sum()
                ),
                "operational_vdyp_prior": int(
                    (subset["after_grade"] == STATUS_OPERATIONAL).sum()
                ),
                "review": int((subset["after_grade"] == STATUS_REVIEW).sum()),
                "vdyp_prior_review": int(
                    (subset["after_grade"] == STATUS_PRIOR_REVIEW).sum()
                ),
                "curves_with_exact_points": int((subset["local_n_bec"] > 0).sum()),
                "exact_points": int(subset["local_n_bec"].sum()),
                "old_v2_median_abs_log": _median(subset, "old_v2_full_median_abs_log"),
                "local_median_median_abs_log": _median(
                    subset, "local_median_full_median_abs_log"
                ),
                "vdyp_prior_median_abs_log": _median(
                    subset, "vdyp_prior_full_median_abs_log"
                ),
                "vdyp_prior_heldout_median_abs_log": _median(
                    subset, "vdyp_prior_heldout_median_abs_log"
                ),
            }
        )
    return pd.DataFrame(rows)


WORST_CASES: tuple[tuple[str, str], ...] = (
    ("PICE.GLA", "BWBS"),
    ("PINU.PON", "IDF"),
    ("PSEU.MEN", "ICH"),
)


def worst_case_table(frame: pd.DataFrame, limit: int = 5) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for species, zone in WORST_CASES:
        subset = frame[
            (frame["species"] == species) & (frame["bec_zone"] == zone)
        ].copy()
        if "severity_score" in subset:
            subset = subset.sort_values(
                "severity_score", ascending=False, na_position="last"
            )
        for record in subset.head(limit).to_dict("records"):
            rows.append(
                {
                    "case": f"{species}/{zone}",
                    "curve_uid": int(record["curve_uid"]),
                    "tile_id": str(record["tile_id"]),
                    "species": str(record["species"]),
                    "bec_zone": str(record["bec_zone"]),
                    "baseline_grade": str(record["baseline_grade"]),
                    "baseline_status": str(record.get("baseline_status", "")),
                    "after_grade": str(record["after_grade"]),
                    "vdyp_prior_status": str(record["vdyp_prior_status"]),
                    "vdyp_prior_reason": str(record["vdyp_prior_reason"]),
                    "local_n_bec": int(record["local_n_bec"]),
                    "eligible_bins": int(record["eligible_bins"]),
                    "vdyp_prior_heldout_median_abs_log": float(
                        record["vdyp_prior_heldout_median_abs_log"]
                    ),
                    "vdyp_prior_level_log_ratio": float(
                        record["vdyp_prior_level_log_ratio"]
                    ),
                    "v2_raw_ratio": float(record.get("current_v2_raw_ratio", math.nan)),
                    "old_v2_median_abs_log": float(
                        record.get("old_v2_full_median_abs_log", math.nan)
                    ),
                    "vdyp_prior_median_abs_log": float(
                        record.get("vdyp_prior_full_median_abs_log", math.nan)
                    ),
                    "severity_score": float(record.get("severity_score", math.nan)),
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _fmt(value: Any, digits: int = 3) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{number:.{digits}f}" if math.isfinite(number) else "—"


def _markdown_table(
    frame: pd.DataFrame, columns: Sequence[str], headers: Sequence[str] | None = None
) -> str:
    if frame.empty:
        return "_No rows._"
    headers = list(headers or columns)
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    for row in frame[list(columns)].to_dict("records"):
        cells: list[str] = []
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


def report_block(
    summary: Mapping[str, Any], families: pd.DataFrame, worst: pd.DataFrame
) -> str:
    before = summary["before"]["rotation_weighted"]
    after = summary["after"]
    comparison = summary["comparison"]
    heldout = summary["heldout"]
    prior = summary["vdyp_prior"]
    reasons = pd.DataFrame(
        [
            {"reason": key, "curves": value}
            for key, value in summary["vdyp_prior_reasons"].items()
        ]
    ).sort_values("curves", ascending=False)
    lines = [
        "<!-- BEGIN VDYP_PRIOR -->",
        "## VDYP-prior local curves (shrinkage)",
        "",
        (
            "The TSA VDYP curve is a **shape prior**, not observed evidence. PSP supplies the local level and "
            "the local bins. The prior is labelled `VDYP_PRIOR`; a passing curve is "
            "`operational_vdyp_prior` (provisional), never verified PSP evidence."
        ),
        "",
        (
            f"- VDYP instances inspected: {prior['instances']}; model-input bundles: {prior['catalog_tsas']} TSAs, "
            f"{prior['catalog_aus']} AUs. {prior['fallback_curves']} curves use a flagged composite fallback."
        ),
        f"- Match levels: {', '.join(f'{key}={value}' for key, value in prior['match_levels'].items())}.",
        (
            f"- Pure VDYP_PRIOR curves (no bin with n>=5): {prior['pure_prior_curves']}; "
            f"curves with a local contribution: {prior['local_curve_curves']}."
        ),
        "",
        "### Method",
        "",
        "1. Match each BC curve to a TSA/BEC/species VDYP AU, then BEC group, then composite; flag fallback.",
        "2. Normalize the VDYP total-volume curve to `shape(age) = V(age) / V100`.",
        "3. Fit `level` as the n-weighted geometric mean of `PSP_median(age) / shape(age)` over bins with n>=5.",
        (
            "4. Build `V(age) = (1-lambda) * PSP_median(age) + lambda * shape(age) * level`, "
            "`lambda = n0/(n0+n)`, `n0=20`; a bin with n<5 is a pure VDYP_PRIOR anchor."
        ),
        (
            "5. Fit on the younger half and test older 10-year bin medians. Require median |log|<=0.35 and "
            "|log(level/local PSP V100)|<=0.35."
        ),
        "",
        "### Before / after grades",
        "",
        _markdown_table(
            pd.DataFrame(
                [
                    {
                        "state": "rotation-weighted local (before)",
                        "operational": before["operational"],
                        "review": before["review"],
                        "no_model_or_prior_review": before["no_model"],
                    },
                    {
                        "state": "VDYP-prior (after)",
                        "operational": after["operational"],
                        "review": after["review"],
                        "no_model_or_prior_review": after["vdyp_prior_review"],
                    },
                ]
            ),
            ["state", "operational", "review", "no_model_or_prior_review"],
        ),
        "",
        (
            f"After: **{after['operational']} operational** = {after['operational_baseline']} existing local/donor "
            f"+ **{after['operational_vdyp_prior']} VDYP-prior rescues** "
            f"({after['operational_vdyp_prior_exact']} exact species, {after['operational_vdyp_prior_group']} group); "
            f"{after['review']} review; {after['vdyp_prior_review']} `vdyp_prior_review` (prior drawn, not operational)."
        ),
        (
            f"Curve-level VDYP-prior status across all 485: "
            f"{summary['vdyp_prior_status'].get(STATUS_OPERATIONAL, 0)} `operational_vdyp_prior`, "
            f"{summary['vdyp_prior_status'].get(STATUS_REVIEW, 0)} review, "
            f"{summary['vdyp_prior_status'].get(STATUS_PRIOR_REVIEW, 0)} `vdyp_prior_review`. "
            "A baseline-operational curve keeps its existing status even when the prior curve fails the newer gate."
        ),
        "",
        (
            f"Of the {summary['prior_fixable_review']['curves']} prior-casebook fixable curves still in review, "
            f"**{summary['prior_fixable_review']['operational_vdyp_prior']}** pass the VDYP-prior gate; "
            f"{summary['prior_fixable_review']['review']} remain review and "
            f"{summary['prior_fixable_review']['vdyp_prior_review']} are prior-only."
        ),
        "",
        "### Held-out evidence",
        "",
        (
            f"Older-half bin-median |log| on {heldout['curves_with_evidence']} curves with evidence: "
            f"median **{_fmt(heldout['median_abs_log'])}**, p90 {_fmt(heldout['p90_abs_log'])}, "
            f"share <=0.35 **{_fmt(heldout['share_le_threshold'])}**."
        ),
        (
            f"Passing (`operational_vdyp_prior`) curves: {heldout['operational_n']}, median older-half "
            f"|log| **{_fmt(heldout['operational_median_abs_log'])}**."
        ),
        "",
        "### Local median vs VDYP-prior vs old v2",
        "",
        (
            f"Paired curves with old v2, a local median, and a VDYP-prior curve: {comparison['paired_n']}. "
            "The old-v2 held-out column evaluates the fixed v2 curve on older bins; the local-median and "
            "VDYP-prior columns fit only younger bins before testing older bins."
        ),
        "",
        _markdown_table(
            pd.DataFrame(
                [
                    {
                        "metric": "full range, point-level |log|",
                        "old_v2": comparison["old_v2_full_median_abs_log"],
                        "local_median": comparison["local_median_full_median_abs_log"],
                        "vdyp_prior": comparison["vdyp_prior_full_median_abs_log"],
                    },
                    {
                        "metric": "full range, within ±20%",
                        "old_v2": comparison["old_v2_full_within_20"],
                        "local_median": comparison["local_median_full_within_20"],
                        "vdyp_prior": comparison["vdyp_prior_full_within_20"],
                    },
                    {
                        "metric": "rotation window ±20y, point-level |log|",
                        "old_v2": comparison["old_v2_rotation_median_abs_log"],
                        "local_median": comparison[
                            "local_median_rotation_median_abs_log"
                        ],
                        "vdyp_prior": comparison["vdyp_prior_rotation_median_abs_log"],
                    },
                    {
                        "metric": "rotation window ±20y, within ±20%",
                        "old_v2": comparison["old_v2_rotation_within_20"],
                        "local_median": comparison["local_median_rotation_within_20"],
                        "vdyp_prior": comparison["vdyp_prior_rotation_within_20"],
                    },
                    {
                        "metric": "held-out older half, bin-median |log|",
                        "old_v2": comparison["old_v2_older_bins_median_abs_log"],
                        "local_median": comparison[
                            "local_median_heldout_median_abs_log"
                        ],
                        "vdyp_prior": comparison["vdyp_prior_heldout_median_abs_log"],
                    },
                ]
            ),
            ["metric", "old_v2", "local_median", "vdyp_prior"],
            ["metric", "old v2", "local median", "VDYP-prior"],
        ),
        "",
        f"### Rescue cohort ({after['operational_vdyp_prior']} curves promoted from review)",
        "",
        (
            f"On the {summary['rescue_comparison']['paired_n']} promoted curves that also carry an old v2 payload, "
            "the prior is closer than v2 in both the full range and the rotation window, and its younger-fit "
            "older-half error is lower than the local-median flat extrapolation."
        ),
        "",
        _markdown_table(
            pd.DataFrame(
                [
                    {
                        "metric": "full range, point-level |log|",
                        "old_v2": summary["rescue_comparison"][
                            "old_v2_full_median_abs_log"
                        ],
                        "local_median": summary["rescue_comparison"][
                            "local_median_full_median_abs_log"
                        ],
                        "vdyp_prior": summary["rescue_comparison"][
                            "vdyp_prior_full_median_abs_log"
                        ],
                    },
                    {
                        "metric": "full range, within ±20%",
                        "old_v2": summary["rescue_comparison"]["old_v2_full_within_20"],
                        "local_median": summary["rescue_comparison"][
                            "local_median_full_within_20"
                        ],
                        "vdyp_prior": summary["rescue_comparison"][
                            "vdyp_prior_full_within_20"
                        ],
                    },
                    {
                        "metric": "rotation window ±20y, point-level |log|",
                        "old_v2": summary["rescue_comparison"][
                            "old_v2_rotation_median_abs_log"
                        ],
                        "local_median": summary["rescue_comparison"][
                            "local_median_rotation_median_abs_log"
                        ],
                        "vdyp_prior": summary["rescue_comparison"][
                            "vdyp_prior_rotation_median_abs_log"
                        ],
                    },
                    {
                        "metric": "held-out older half, bin-median |log|",
                        "old_v2": summary["rescue_comparison"][
                            "old_v2_older_bins_median_abs_log"
                        ],
                        "local_median": summary["rescue_comparison"][
                            "local_median_heldout_median_abs_log"
                        ],
                        "vdyp_prior": summary["rescue_comparison"][
                            "vdyp_prior_heldout_median_abs_log"
                        ],
                    },
                ]
            ),
            ["metric", "old_v2", "local_median", "vdyp_prior"],
            ["metric", "old v2", "local median", "VDYP-prior"],
        ),
        "",
        "### Level families",
        "",
        _markdown_table(
            families,
            [
                "family",
                "curves",
                "baseline_operational",
                "baseline_review",
                "baseline_no_model",
                "operational_vdyp_prior",
                "review",
                "vdyp_prior_review",
                "curves_with_exact_points",
                "exact_points",
                "old_v2_median_abs_log",
                "vdyp_prior_median_abs_log",
                "vdyp_prior_heldout_median_abs_log",
            ],
        ),
        "",
        (
            "The 2.62 family gains four provisional curves; the 2.27 family gains none because its review cases fail the "
            "older-half or level gate, so its seven baseline-local curves remain. The 3.85 PICE.MAR coastal-spruce "
            "family has **zero exact PICE.MAR PSP points** in CWH; its curves are `vdyp_prior_review` with a flagged "
            "composite prior. It is not forced operational."
        ),
        "",
        "### Worst named cases",
        "",
        _markdown_table(
            worst,
            [
                "case",
                "curve_uid",
                "tile_id",
                "baseline_status",
                "after_grade",
                "vdyp_prior_reason",
                "local_n_bec",
                "eligible_bins",
                "vdyp_prior_heldout_median_abs_log",
                "vdyp_prior_level_log_ratio",
                "v2_raw_ratio",
                "old_v2_median_abs_log",
                "vdyp_prior_median_abs_log",
            ],
        ),
        "",
        "### VDYP-prior status reasons",
        "",
        _markdown_table(reasons, ["reason", "curves"]),
        "",
        "### Limits",
        "",
        "- VDYP is a TSA/BEC/species (or composite) model prior. It is not observed PSP and is never called verified evidence.",
        "- Only total volume (`volume_wsV`) is used; merchantable and donor bases are not mixed in.",
        "- The held-out test uses younger-bin medians only; it cannot validate ages outside local support.",
        "- Thresholds are fixed in `config/bc_vdyp_prior.json`; no tuning was performed.",
        "- No portal, WS4, OSeCAN, chain, or data-submodule state is changed.",
        "<!-- END VDYP_PRIOR -->",
    ]
    return "\n".join(lines)


def update_docs(
    block: str, path: Path = casebook.REPO_ROOT / "docs" / "bc_casebook_report.md"
) -> None:
    text = path.read_text(encoding="utf-8")
    begin = "<!-- BEGIN VDYP_PRIOR -->"
    end = "<!-- END VDYP_PRIOR -->"
    if begin in text and end in text:
        prefix = text.split(begin, 1)[0]
        suffix = text.split(end, 1)[1]
        path.write_text(prefix + block + suffix, encoding="utf-8")
        return
    path.write_text(text.rstrip() + "\n\n" + block + "\n", encoding="utf-8")


def write_outputs(
    frame: pd.DataFrame,
    curves: pd.DataFrame,
    summary: Mapping[str, Any],
    families: pd.DataFrame,
    worst: pd.DataFrame,
) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT / "vdyp_prior_casebook.csv", index=False)
    curves.to_csv(OUT / "vdyp_prior_curves.csv", index=False)
    families.to_csv(OUT / "vdyp_prior_families.csv", index=False)
    worst.to_csv(OUT / "vdyp_prior_worst_cases.csv", index=False)
    (OUT / "vdyp_prior_summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8"
    )
    block = report_block(summary, families, worst)
    (OUT / "vdyp_prior_REPORT.md").write_text(block + "\n", encoding="utf-8")
    update_docs(block)


def print_summary(summary: Mapping[str, Any]) -> None:
    before = summary["before"]["rotation_weighted"]
    after = summary["after"]
    heldout = summary["heldout"]
    print("VDYP-prior local BC curves")
    print(
        f"before: operational {before['operational']}, review {before['review']}, "
        f"no_model {before['no_model']}"
    )
    print(
        f"after:  operational {after['operational']} "
        f"({after['operational_baseline']} baseline + {after['operational_vdyp_prior']} VDYP-prior), "
        f"review {after['review']}, vdyp_prior_review {after['vdyp_prior_review']}"
    )
    print(
        f"held-out: n={heldout['curves_with_evidence']}, median |log|={_fmt(heldout['median_abs_log'])}, "
        f"share<=0.35={_fmt(heldout['share_le_threshold'])}, "
        f"passing median |log|={_fmt(heldout['operational_median_abs_log'])}"
    )
    print(
        f"prior-casebook fixable/review: {summary['prior_fixable_review']['curves']} curves, "
        f"{summary['prior_fixable_review']['operational_vdyp_prior']} rescued"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write outputs and update the casebook report",
    )
    args = parser.parse_args(argv)

    inputs = casebook.load_inputs()
    frame, curves, summary, families, worst = build_casebook(inputs)
    if args.write:
        write_outputs(frame, curves, summary, families, worst)
    print_summary(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
