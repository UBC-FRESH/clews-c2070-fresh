"""Per-curve local and species/BEC calibration for v2 BC/QC total-volume curves.

The domain/group v2 ratio model is deliberately not transferred across species
or BEC boundaries.  This module replaces that weak fallback with four explicit
layers, evaluated in order for every BC/QC curve:

1. ``local_species_fit``
   Same tile, same NFI species (or a documented group where the source only
   publishes group-level species), same BEC/``dom_bio``, at least 20 points
   and four age bins.  A five-parameter whole-stem curve is fitted to the
   local binned medians; a PCHIP binned-median curve is used when the
   parametric fit is unstable.
2. ``local_level``
   Fewer local points (at least 10 points and two bins) but an existing v2
   domain/group shape.  The shape is retained and scaled so its V100 equals
   the local species-matched observed V100.
3. ``donor_species_bec``
   No usable local species points.  The anchor is fitted on the full PSP/PEP
   dataset for the same province x BEC/``dom_bio`` x species.  The donor is
   never a cross-species or cross-BEC substitute, and it is kept in review
   because it has no local validation.
4. ``no_model``
   No species/BEC-matched local or donor evidence.  No volume is emitted.

All inputs and outputs are total-volume.  Merchantable evidence is rejected at
the boundary, managed curves are quarantined, and the module never writes a
portal payload, WS4 state, OSeCAN result, chain input, or data-submodule file.

Usage:
    .venv/bin/python -m workflows.national.transform.local_calibration \
        --out-dir tmp/v2_local_calibration
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = Path(__file__).with_name("config") / "local_calibration.json"
DEFAULT_BUNDLE_DIR = REPO_ROOT / "ui" / "public" / "data" / "yield_curves"
DEFAULT_DOMAINS_PATH = Path(__file__).with_name("domains.json")
DEFAULT_TILE_LABEL_MAP = Path(__file__).with_name("config") / "tile_bec_dom_bio.json"
DEFAULT_BEFORE_STATUS = DEFAULT_BUNDLE_DIR / "v2_status.json"
DEFAULT_WS4_MIX = REPO_ROOT / "tmp" / "ws4_v2_operational" / "curve_source_mix.csv"
DEFAULT_OUT_DIR = REPO_ROOT / "tmp" / "v2_local_calibration"

AGES = np.arange(1, 201, dtype=float)
PROVINCES = ("BC", "QC")
STATUS_ARTIFACT = "ui_yield_curves_v2_status_local_v1"
STATUS_SCHEMA = "yield-curves/v2-local-status/1"
MODEL_BASIS = "total"
LN_20 = math.log(1.2)


class LocalCalibrationError(RuntimeError):
    """Raised when calibration inputs or fitted state are invalid."""


# ---------------------------------------------------------------------------
# Configuration and small typed inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SpeciesRule:
    """The documented species or group unit used to match PSP/PEP points."""

    key: str
    kind: str
    point_species: frozenset[str] = frozenset()
    point_groups: frozenset[str] = frozenset()


@dataclass(frozen=True)
class CalibrationConfig:
    thresholds: Mapping[str, float]
    species: Mapping[str, Mapping[str, Any]]
    tile_label_map: Path | None = None
    donor_tier: Mapping[str, Any] | None = None

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> CalibrationConfig:
        payload = _read_json(path)
        _require(payload.get("schema_version") == "v2-local-calibration/1", f"unsupported calibration config: {path}")
        thresholds = payload.get("thresholds")
        species = payload.get("species")
        if not isinstance(thresholds, dict) or not isinstance(species, dict):
            raise LocalCalibrationError(f"calibration config is missing thresholds or species: {path}")
        tile_label_map = payload.get("tile_label_map")
        if tile_label_map is not None:
            tile_label_map = Path(str(tile_label_map))
            if not tile_label_map.is_absolute():
                tile_label_map = path.parent / tile_label_map
        donor_tier = payload.get("donor_tier")
        if not isinstance(donor_tier, dict):
            raise LocalCalibrationError(f"calibration config is missing donor_tier: {path}")
        required_donor = {
            "min_n",
            "min_bins",
            "bias_max_log",
            "within_20_min",
            "require_quality_ok",
            "label_confidence",
            "local_level_ratio_max",
            "pre_registered",
        }
        missing_donor = required_donor - set(donor_tier)
        if missing_donor:
            raise LocalCalibrationError(
                f"calibration config donor_tier missing keys: {sorted(missing_donor)}"
            )
        if donor_tier.get("pre_registered") is not True:
            raise LocalCalibrationError("donor_tier must be marked pre_registered=true")
        parsed = {str(key): float(value) for key, value in thresholds.items()}
        required = {
            "age_bin_width",
            "min_bin_n",
            "local_fit_min_n",
            "local_fit_min_bins",
            "local_fit_min_span",
            "local_level_min_n",
            "local_level_min_bins",
            "donor_min_n",
            "donor_min_bins",
            "donor_min_span",
            "mature_age_min",
            "level_min_m3ha",
            "level_max_m3ha",
            "level_ratio_low",
            "level_ratio_high",
            "fit_r2_min",
            "fit_bias_max_log",
            "operational_bias_max_log",
            "operational_share_within_20",
            "operational_iqr_share",
            "zero_eval_min_age",
        }
        missing = required - set(parsed)
        if missing:
            raise LocalCalibrationError(f"calibration config missing thresholds: {sorted(missing)}")
        return cls(
            thresholds=parsed,
            species=species,
            tile_label_map=tile_label_map,
            donor_tier=donor_tier,
        )

    def value(self, key: str) -> float:
        return float(self.thresholds[key])


@dataclass(frozen=True)
class CurveInput:
    """One natural total-volume v2 curve, parsed at the input boundary."""

    uid: int
    province: str
    tile_id: str
    species: str
    species_group: str
    group: str
    domain: str
    quality: str
    bec: str
    species_rule: SpeciesRule | None
    raw: tuple[float, ...]
    potential: tuple[float, ...] | None
    landscape: tuple[float, ...] | None
    label_confidence: str = "unknown"

    @property
    def has_model_shape(self) -> bool:
        return self.potential is not None and self.landscape is not None


@dataclass(frozen=True)
class AnchorFit:
    """A local or species/BEC donor absolute total-volume fit."""

    anchor_id: str
    anchor_kind: str
    province: str
    bec: str
    species_key: str
    species_kind: str
    n_obs: int
    n_bins: int
    age_min: float
    age_max: float
    span: float
    method: str
    params: tuple[float, ...]
    bin_ages: tuple[float, ...]
    bin_medians: tuple[float, ...]
    bin_p25: tuple[float, ...]
    bin_p75: tuple[float, ...]
    bin_n: tuple[int, ...]
    r2_log: float
    bias_median_abs_log: float
    bias_mean_abs_log: float
    within_20_share: float
    within_iqr_share: float
    v100: float
    v100_observed: float | None
    quality_flag: str
    flags: tuple[str, ...]

    def volume(self, ages: np.ndarray | Sequence[float]) -> np.ndarray:
        values = np.atleast_1d(np.asarray(ages, dtype=float))
        if self.method == "5param":
            return _five_param(values, *self.params)
        if self.method == "binned_median":
            return _binned_volume(
                values,
                np.asarray(self.bin_ages, dtype=float),
                np.asarray(self.bin_medians, dtype=float),
            )
        raise LocalCalibrationError(f"unknown anchor method: {self.method}")


@dataclass
class Calibration:
    """Selection result for one curve before disposition classification."""

    curve: CurveInput
    kind: str
    reason: str
    anchor: AnchorFit | None = None
    volume_potential: np.ndarray | None = None
    volume_landscape: np.ndarray | None = None
    local_n: int = 0
    local_bins: int = 0
    donor_n: int = 0
    donor_bins: int = 0
    local_v100: float | None = None
    local_v100_p25: float | None = None
    local_v100_p75: float | None = None
    local_bins_frame: pd.DataFrame = field(default_factory=pd.DataFrame)
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class GateOutcome:
    coverage: str
    disposition: str
    reason_code: str
    reason: str
    species_match: bool
    bec_match: bool
    fit_quality: bool
    level_plausible: bool
    comparison: bool
    gate_failures: tuple[str, ...]
    v100: float | None
    v100_observed: float | None
    v100_ratio: float | None
    bias_median_abs_log: float | None
    bias_mean_abs_log: float | None
    within_20_share: float | None
    within_iqr_share: float | None
    n_compare_bins: int


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise LocalCalibrationError(f"missing input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise LocalCalibrationError("local_calibration: " + message)


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _dominant(values: Iterable[Any]) -> str:
    series = pd.Series([str(value) for value in values if pd.notna(value)])
    if series.empty:
        return ""
    return str(series.value_counts().index[0])


def _species_rule(
    province: str,
    species: str,
    species_group: str,
    config: CalibrationConfig,
) -> SpeciesRule | None:
    province_rules = config.species.get(province)
    if not isinstance(province_rules, Mapping):
        return None
    if province == "BC":
        exact = province_rules.get("exact", {})
        code = str(species)
        if code in exact:
            point_code = str(exact[code])
            return SpeciesRule(key=point_code, kind="species", point_species=frozenset({point_code}))
        fallback = province_rules.get("group_fallback", {})
        item = fallback.get(code)
        if not isinstance(item, Mapping):
            return None
        groups = frozenset(str(value) for value in item.get("point_groups", ()))
        return SpeciesRule(key=str(item["key"]), kind="group", point_groups=groups)
    group_map = province_rules.get("group_map", {})
    item = group_map.get(str(species_group))
    if not isinstance(item, list):
        item = group_map.get(str(species))
    if not isinstance(item, list) or not item:
        return None
    key = str(item[0])
    return SpeciesRule(key=key, kind="group", point_groups=frozenset(str(value) for value in item))


def load_tile_bec_maps(path: Path = DEFAULT_TILE_LABEL_MAP) -> dict[str, dict[str, str]]:
    """Read the committed tile-label map.

    The dedicated ``tile_bec_dom_bio`` artifact is preferred.  The legacy
    ``domains.json`` sections remain readable so callers can compare or replay
    an older run without a second parser.
    """
    payload = _read_json(path)
    schema = str(payload.get("schema_version", ""))
    if schema.startswith("tile-bec-dom-bio/"):
        bc: dict[str, str] = {}
        qc: dict[str, str] = {}
        for raw_tile, record in (payload.get("tiles") or {}).items():
            tile = str(raw_tile).upper()
            province = str(record.get("province", "")).upper()
            if province == "BC":
                label = str(record.get("bec_zone", "unknown")).upper()
                if label and label != "UNKNOWN":
                    bc[tile] = label
            elif province == "QC":
                label = str(record.get("dom_bio", "unknown"))
                if label and label.lower() != "unknown":
                    qc[tile] = label
        return {"BC": bc, "QC": qc}
    return {
        "BC": {str(key).upper(): str(value).upper() for key, value in payload.get("bc_tile_bec", {}).items()},
        "QC": {str(key).upper(): str(value) for key, value in payload.get("qc_tile_dom_bio", {}).items()},
    }


def load_tile_label_confidences(path: Path = DEFAULT_TILE_LABEL_MAP) -> dict[str, str]:
    """Return tile -> label confidence from the dedicated map artifact.

    Legacy ``domains.json`` has no per-tile confidence; callers receive an empty
    mapping and donor promotion is blocked by the pre-registered tier.
    """
    payload = _read_json(path)
    if not str(payload.get("schema_version", "")).startswith("tile-bec-dom-bio/"):
        return {}
    confidences: dict[str, str] = {}
    for raw_tile, record in (payload.get("tiles") or {}).items():
        confidence = str(record.get("confidence", "unknown")).lower()
        if confidence and confidence != "none":
            confidences[str(raw_tile).upper()] = confidence
    return confidences


def load_points(province: str, bundle_dir: Path = DEFAULT_BUNDLE_DIR) -> pd.DataFrame:
    """Load one province's committed observed PSP/PEP points."""
    payload = _read_json(bundle_dir / f"psp_{province.lower()}.json")
    points = pd.DataFrame(payload.get("points", []))
    required = {"tile_id", "group", "age"}
    missing = required - set(points.columns)
    if missing:
        raise LocalCalibrationError(f"{province} PSP/PEP points missing columns: {sorted(missing)}")
    if province == "BC":
        value_column = "volume_wsV"
        bec_column = "bec"
        points["bec_key"] = points[bec_column].astype(str).str.extract(r"^([A-Z]+)")[0]
    else:
        value_column = "volume_total"
        points["bec_key"] = points.get("dom_bio_name", "").astype(str)
    if value_column not in points.columns:
        raise LocalCalibrationError(f"{province} PSP/PEP points missing {value_column}")
    points = points.copy()
    points["value"] = pd.to_numeric(points[value_column], errors="coerce")
    points["age"] = pd.to_numeric(points["age"], errors="coerce")
    points["species"] = points.get("species", "").astype(str)
    points["group"] = points["group"].astype(str)
    points["tile_id"] = points["tile_id"].astype(str)
    points = points.dropna(subset=["age", "value"])
    points = points[points["value"] > 0]
    return points.reset_index(drop=True)


def _point_source_counts(points: pd.DataFrame, province: str) -> dict[str, int]:
    """Return point counts by source for the status payload."""
    fallback = "psp_bc" if province == "BC" else "qc_pep_sample"
    if "source" not in points.columns:
        return {fallback: len(points)}
    counts = {
        str(source): int(count)
        for source, count in points["source"].value_counts().items()
    }
    counts["total"] = len(points)
    return dict(sorted(counts.items()))


def _curve_bec(
    province: str,
    tile_id: str,
    maps: Mapping[str, Mapping[str, str]],
    points: pd.DataFrame,
) -> str:
    mapped = maps.get(province, {}).get(tile_id.upper())
    if mapped:
        return mapped
    tile_points = points[points["tile_id"].astype(str).str.upper() == tile_id.upper()]
    return _dominant(tile_points["bec_key"])


def load_curves(
    province: str,
    bundle_dir: Path = DEFAULT_BUNDLE_DIR,
    maps: Mapping[str, Mapping[str, str]] | None = None,
    points: pd.DataFrame | None = None,
    config: CalibrationConfig | None = None,
    label_confidences: Mapping[str, str] | None = None,
) -> list[CurveInput]:
    """Parse one province's v2 payload into trusted curve records."""
    config = config or CalibrationConfig.load()
    maps = maps or load_tile_bec_maps()
    label_confidences = label_confidences or {}
    points = points if points is not None else load_points(province, bundle_dir)
    payload = _read_json(bundle_dir / f"v2_{province.lower()}.json")
    _require(payload.get("province") == province, f"{province} v2 payload identity mismatch")
    curves: list[CurveInput] = []
    for key, item in (payload.get("curves") or {}).items():
        basis = str(item.get("basis", MODEL_BASIS))
        if basis != MODEL_BASIS:
            raise LocalCalibrationError(
                f"{province} curve {item.get('curve_uid')} has basis {basis!r}; "
                "local calibration only accepts total-volume curves"
            )
        raw = tuple(float(value) for value in item.get("raw") or ())
        potential = item.get("v2_potential")
        landscape = item.get("v2_landscape")
        curve = CurveInput(
            uid=int(item["curve_uid"]),
            province=province,
            tile_id=str(item.get("tile_id", "")).upper(),
            species=str(item.get("species", "")),
            species_group=str(item.get("species_group", "")),
            group=str(item.get("group", "")),
            domain=str(item.get("domain", "")),
            quality=str(item.get("quality", "")),
            bec=_curve_bec(province, str(item.get("tile_id", "")), maps, points),
            species_rule=_species_rule(
                province,
                str(item.get("species", "")),
                str(item.get("species_group", "")),
                config,
            ),
            raw=raw,
            potential=tuple(float(value) for value in potential) if potential is not None else None,
            landscape=tuple(float(value) for value in landscape) if landscape is not None else None,
            label_confidence=str(
                label_confidences.get(str(item.get("tile_id", "")).upper(), "unknown")
            ).lower(),
        )
        _require(len(curve.raw) == len(AGES), f"{province} {curve.uid} raw curve has {len(curve.raw)} ages, expected {len(AGES)}")
        curve_uid = int(key)
        _require(curve.uid == curve_uid, f"{province} payload key {key} does not match curve uid {curve.uid}")
        curves.append(curve)
    return curves


# ---------------------------------------------------------------------------
# Age bins, curves, and anchor fitting
# ---------------------------------------------------------------------------


def build_bins(points: pd.DataFrame, config: CalibrationConfig) -> pd.DataFrame:
    """Ten-year median bins with n, p25 and p75; thin bins are dropped."""
    if points.empty:
        return pd.DataFrame(
            columns=["bin_start", "n", "median_age", "median", "p25", "p75"]
        )
    width = config.value("age_bin_width")
    frame = points.copy()
    frame["bin_start"] = (np.floor(frame["age"] / width) * width).astype(int)
    rows: list[dict[str, float]] = []
    for start, chunk in frame.groupby("bin_start", sort=True):
        values = chunk["value"].to_numpy(dtype=float)
        rows.append(
            {
                "bin_start": float(start),
                "n": float(len(values)),
                "median_age": float(np.median(chunk["age"].to_numpy(dtype=float))),
                "median": float(np.median(values)),
                "p25": float(np.percentile(values, 25)),
                "p75": float(np.percentile(values, 75)),
            }
        )
    bins = pd.DataFrame(rows)
    return bins[bins["n"] >= config.value("min_bin_n")].reset_index(drop=True)


def _five_param(t: np.ndarray, b1: float, b2: float, b3: float, b4: float) -> np.ndarray:
    values = np.asarray(t, dtype=float)
    growth = np.power(np.maximum(1.0 - np.exp(-b2 * values), 0.0), b3)
    return b1 * np.exp(-b4 * values) * growth


def _b1_ceiling(volumes: np.ndarray) -> float:
    return float(min(max(3000.0, 4.0 * float(np.max(volumes))), 20000.0))


def _fit_five_param(
    ages: np.ndarray,
    volumes: np.ndarray,
    weights: np.ndarray,
) -> tuple[tuple[float, ...] | None, float, tuple[str, ...]]:
    """Weighted log-space 5-parameter fit to binned medians."""
    if len(ages) < 4:
        return None, float("-inf"), ("too_few_bins",)
    ceiling = _b1_ceiling(volumes)
    lower = np.array([1e-6, 1e-6, 0.05, 1e-12])
    upper = np.array([ceiling, 1.0, 20.0, 0.5])
    starts = [
        np.array([max(float(volumes.max()) * 1.2, 10.0), 0.03, 1.2, 1e-4]),
        np.array([max(float(volumes.max()), 10.0), 0.015, 2.0, 1e-6]),
        np.array([min(max(float(volumes.max()) * 1.5, 10.0), ceiling * 0.9), 0.05, 0.8, 5e-4]),
    ]
    target = np.log(volumes)
    sqrt_w = np.sqrt(weights)

    def residual(params: np.ndarray) -> np.ndarray:
        predicted = np.log(np.maximum(_five_param(ages, *params), 1e-9))
        return (predicted - target) * sqrt_w

    best = None
    for start in starts:
        clipped = np.clip(start, lower * 1.0001, upper * 0.9999)
        try:
            result = least_squares(
                residual,
                clipped,
                bounds=(lower, upper),
                max_nfev=2000,
                method="trf",
            )
        except (ValueError, np.linalg.LinAlgError):
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        return None, float("-inf"), ("fit_failed",)

    params = tuple(float(value) for value in best.x)
    predicted = np.log(np.maximum(_five_param(ages, *params), 1e-9))
    sse = float(np.sum(weights * (predicted - target) ** 2))
    mean = float(np.average(target, weights=weights))
    sst = float(np.sum(weights * (target - mean) ** 2))
    r2 = 1.0 - sse / sst if sst > 0 else float("-inf")
    flags: list[str] = []
    if params[0] >= ceiling * 0.97:
        flags.append("b1_at_upper_bound")
    if params[1] <= 1e-5:
        flags.append("b2_near_zero")
    if params[2] >= 19.0:
        flags.append("b3_at_upper_bound")
    if params[3] <= 1e-10:
        flags.append("b4_monotone")
    return params, float(r2), tuple(flags)


def _binned_volume(ages: np.ndarray, bin_ages: np.ndarray, bin_medians: np.ndarray) -> np.ndarray:
    """PCHIP interpolation of log bin medians, flat outside the observed range."""
    if len(bin_ages) == 0:
        raise LocalCalibrationError("cannot evaluate an empty binned curve")
    order = np.argsort(bin_ages)
    x = np.asarray(bin_ages, dtype=float)[order]
    y = np.log(np.maximum(np.asarray(bin_medians, dtype=float)[order], 1e-9))
    values = np.atleast_1d(np.asarray(ages, dtype=float))
    if len(x) == 1:
        return np.exp(np.full(len(values), y[0]))
    interpolator = PchipInterpolator(x, y, extrapolate=False)
    out = interpolator(np.clip(values, x[0], x[-1]))
    if len(x) >= 2:
        # Below the first observed bin, use the local log-log slope through
        # the first two bins rather than holding a mature median flat at age 1.
        slope = (y[1] - y[0]) / (math.log(x[1]) - math.log(x[0]))
        slope = float(np.clip(slope, 1.0, 3.0))
        below = y[0] + slope * (np.log(np.maximum(values, 1e-6)) - math.log(x[0]))
        out = np.where(values < x[0], below, out)
    else:
        out = np.where(values < x[0], y[0], out)
    out = np.where(values > x[-1], y[-1], out)
    return np.exp(np.asarray(out, dtype=float))


def _comparison(
    volume: np.ndarray,
    bins: pd.DataFrame,
) -> dict[str, float]:
    """Compare a curve with independent binned observations."""
    if bins.empty:
        return {
            "n_compare_bins": 0.0,
            "bias_median_abs_log": math.nan,
            "bias_mean_abs_log": math.nan,
            "within_20_share": math.nan,
            "within_iqr_share": math.nan,
        }
    ages = bins["median_age"].to_numpy(dtype=float)
    medians = bins["median"].to_numpy(dtype=float)
    values = np.asarray(volume, dtype=float)
    in_range = ages <= float(len(values))
    predicted = values[np.clip(np.rint(ages).astype(int) - 1, 0, len(values) - 1)]
    mask = in_range & np.isfinite(predicted) & np.isfinite(medians) & (predicted > 0) & (medians > 0)
    if not mask.any():
        return {
            "n_compare_bins": 0.0,
            "bias_median_abs_log": math.nan,
            "bias_mean_abs_log": math.nan,
            "within_20_share": math.nan,
            "within_iqr_share": math.nan,
        }
    ratios = predicted[mask] / medians[mask]
    log_abs = np.abs(np.log(ratios))
    lower = bins["p25"].to_numpy(dtype=float)[mask]
    upper = bins["p75"].to_numpy(dtype=float)[mask]
    # Bins built from identical points have zero-width IQR; allow a tiny
    # relative tolerance so floating-point round-off is not a gate failure.
    within_iqr = (predicted[mask] >= lower * (1.0 - 1e-6)) & (
        predicted[mask] <= upper * (1.0 + 1e-6)
    )
    return {
        "n_compare_bins": float(mask.sum()),
        "bias_median_abs_log": float(np.median(log_abs)),
        "bias_mean_abs_log": float(np.mean(log_abs)),
        "within_20_share": float(np.mean(log_abs <= LN_20)),
        "within_iqr_share": float(np.mean(within_iqr)),
    }


def _level_at_100(bins: pd.DataFrame, config: CalibrationConfig) -> tuple[float | None, float | None, float | None]:
    if bins.empty:
        return None, None, None
    ages = bins["median_age"].to_numpy(dtype=float)
    if ages.max() < config.value("mature_age_min") or ages.min() > 120.0:
        return None, None, None
    levels = []
    for column in ("median", "p25", "p75"):
        logs = np.log(np.maximum(bins[column].to_numpy(dtype=float), 1e-9))
        levels.append(float(np.exp(np.interp(100.0, ages, logs))))
    return levels[0], levels[1], levels[2]


def _anchor_quality(anchor: AnchorFit, config: CalibrationConfig, *, local: bool) -> str:
    min_n = config.value("local_fit_min_n") if local else config.value("donor_min_n")
    min_bins = config.value("local_fit_min_bins") if local else config.value("donor_min_bins")
    min_span = config.value("local_fit_min_span") if local else config.value("donor_min_span")
    benign = {"b4_monotone", "binned_median_fallback"}
    flags = [flag for flag in anchor.flags if flag not in benign]
    if anchor.n_obs < min_n:
        flags.append("below_min_n")
    if anchor.n_bins < min_bins:
        flags.append("below_min_bins")
    if anchor.span < min_span:
        flags.append("below_min_span")
    if anchor.method == "5param":
        if anchor.r2_log < config.value("fit_r2_min"):
            flags.append("low_r2")
        if {"b1_at_upper_bound", "b2_near_zero", "b3_at_upper_bound"} & set(anchor.flags):
            flags.append("unstable_parameters")
    elif anchor.n_bins < 5:
        flags.append("thin_binned_median")
    if not math.isfinite(anchor.bias_median_abs_log):
        flags.append("comparison_unavailable")
    elif anchor.bias_median_abs_log > config.value("fit_bias_max_log"):
        flags.append("bin_bias_too_large")
    if anchor.v100_observed is None:
        flags.append("level_unidentified")
    return "ok" if not flags else "+".join(dict.fromkeys(flags))


def fit_anchor(
    points: pd.DataFrame,
    *,
    anchor_id: str,
    anchor_kind: str,
    province: str,
    bec: str,
    species_key: str,
    species_kind: str,
    config: CalibrationConfig,
    local: bool,
    tile_id: str = "",
) -> AnchorFit | None:
    """Fit one local or donor anchor from species/BEC-matched points."""
    if points.empty:
        return None
    bins = build_bins(points, config)
    if len(bins) == 0:
        return None
    ages = bins["median_age"].to_numpy(dtype=float)
    volumes = bins["median"].to_numpy(dtype=float)
    weights = bins["n"].to_numpy(dtype=float)
    params, r2, fit_flags = _fit_five_param(ages, volumes, weights)
    method = "5param"
    flags = list(fit_flags)
    if params is None or ({"b1_at_upper_bound", "b2_near_zero", "b3_at_upper_bound"} & set(fit_flags)) or r2 < config.value("fit_r2_min"):
        method = "binned_median"
        params = ()
        r2 = float("nan")
        flags = [flag for flag in flags if flag not in {"b1_at_upper_bound", "b2_near_zero", "b3_at_upper_bound"}] + [
            "binned_median_fallback"
        ]
    if method == "binned_median":
        fitted = _binned_volume(AGES, ages, volumes)
    else:
        fitted = _five_param(AGES, *params)
    v100 = float(fitted[99])
    v100_observed, _, _ = _level_at_100(bins, config)
    bin_metrics = _comparison(fitted, bins)
    anchor = AnchorFit(
        anchor_id=anchor_id,
        anchor_kind=anchor_kind,
        province=province,
        bec=bec,
        species_key=species_key,
        species_kind=species_kind,
        n_obs=len(points),
        n_bins=len(bins),
        age_min=float(ages.min()),
        age_max=float(ages.max()),
        span=float(ages.max() - ages.min()),
        method=method,
        params=tuple(float(value) for value in params),
        bin_ages=tuple(float(value) for value in ages),
        bin_medians=tuple(float(value) for value in volumes),
        bin_p25=tuple(float(value) for value in bins["p25"]),
        bin_p75=tuple(float(value) for value in bins["p75"]),
        bin_n=tuple(int(value) for value in bins["n"]),
        r2_log=float(r2) if math.isfinite(r2) else math.nan,
        bias_median_abs_log=float(bin_metrics["bias_median_abs_log"]),
        bias_mean_abs_log=float(bin_metrics["bias_mean_abs_log"]),
        within_20_share=float(bin_metrics["within_20_share"]),
        within_iqr_share=float(bin_metrics["within_iqr_share"]),
        v100=v100,
        v100_observed=v100_observed,
        quality_flag="pending",
        flags=tuple(flags),
    )
    quality = _anchor_quality(anchor, config, local=local)
    return AnchorFit(**{**anchor.__dict__, "quality_flag": quality})


def _match_species(points: pd.DataFrame, rule: SpeciesRule) -> pd.Series:
    if rule.point_species:
        return points["species"].astype(str).isin(rule.point_species)
    if rule.point_groups:
        return points["group"].astype(str).isin(rule.point_groups)
    return pd.Series(False, index=points.index)


def _local_points(points: pd.DataFrame, curve: CurveInput) -> pd.DataFrame:
    if curve.species_rule is None or not curve.bec:
        return points.iloc[0:0]
    mask = (
        (points["tile_id"].astype(str).str.upper() == curve.tile_id)
        & (points["bec_key"].astype(str) == curve.bec)
        & _match_species(points, curve.species_rule)
    )
    return points[mask]


def _donor_points(points: pd.DataFrame, curve: CurveInput) -> pd.DataFrame:
    if curve.species_rule is None or not curve.bec:
        return points.iloc[0:0]
    mask = (
        (points["bec_key"].astype(str) == curve.bec)
        & _match_species(points, curve.species_rule)
    )
    return points[mask]


# ---------------------------------------------------------------------------
# Calibration selection
# ---------------------------------------------------------------------------


def select_calibration(
    curve: CurveInput,
    points: pd.DataFrame,
    config: CalibrationConfig,
    *,
    anchor_cache: dict[str, AnchorFit] | None = None,
) -> Calibration:
    """Apply the local-fit -> local-level -> donor -> no-model order."""
    if curve.species_rule is None:
        return Calibration(curve=curve, kind="no_model", reason="unsupported_species")
    if not curve.bec:
        return Calibration(curve=curve, kind="no_model", reason="missing_bec")

    cache = anchor_cache if anchor_cache is not None else {}
    local_frame = _local_points(points, curve)
    local_bins = build_bins(local_frame, config)
    local_n = len(local_frame)
    n_local_bins = len(local_bins)

    if local_n >= config.value("local_fit_min_n") and n_local_bins >= config.value("local_fit_min_bins"):
        key = f"local|{curve.province}|{curve.tile_id}|{curve.species_rule.key}|{curve.bec}"
        anchor = cache.get(key)
        if anchor is None:
            anchor = fit_anchor(
                local_frame,
                anchor_id=key,
                anchor_kind="local",
                province=curve.province,
                bec=curve.bec,
                species_key=curve.species_rule.key,
                species_kind=curve.species_rule.kind,
                config=config,
                local=True,
                tile_id=curve.tile_id,
            )
            if anchor is not None:
                cache[key] = anchor
        if anchor is not None:
            volume = anchor.volume(AGES)
            return Calibration(
                curve=curve,
                kind="local_species_fit",
                reason="local_species_fit",
                anchor=anchor,
                volume_potential=volume,
                volume_landscape=volume.copy(),
                local_n=local_n,
                local_bins=n_local_bins,
                local_v100=anchor.v100_observed,
                local_bins_frame=local_bins,
                flags=anchor.flags,
            )

    local_v100, local_p25, local_p75 = _level_at_100(local_bins, config)
    if (
        local_n >= config.value("local_level_min_n")
        and n_local_bins >= config.value("local_level_min_bins")
        and curve.has_model_shape
        and local_v100 is not None
        and _finite(local_v100)
        and local_v100 > 0
    ):
        potential = np.asarray(curve.potential, dtype=float)
        landscape = np.asarray(curve.landscape, dtype=float)
        current_v100 = float(potential[99])
        if _finite(current_v100) and current_v100 > 0 and not _curve_defect(curve.raw, potential, config):
            factor = float(local_v100) / current_v100
            scaled_potential = potential * factor
            scaled_landscape = landscape * factor
            if not _curve_defect(curve.raw, scaled_potential, config):
                return Calibration(
                    curve=curve,
                    kind="local_level",
                    reason="local_level",
                    volume_potential=scaled_potential,
                    volume_landscape=scaled_landscape,
                    local_n=local_n,
                    local_bins=n_local_bins,
                    local_v100=float(local_v100),
                    local_v100_p25=local_p25,
                    local_v100_p75=local_p75,
                    local_bins_frame=local_bins,
                    flags=("local_level_scale",),
                )

    donor_frame = _donor_points(points, curve)
    donor_bins = build_bins(donor_frame, config)
    donor_n = len(donor_frame)
    n_donor_bins = len(donor_bins)
    if donor_n >= config.value("donor_min_n") and n_donor_bins >= config.value("donor_min_bins"):
        key = f"donor|{curve.province}|{curve.bec}|{curve.species_rule.key}"
        anchor = cache.get(key)
        if anchor is None:
            anchor = fit_anchor(
                donor_frame,
                anchor_id=key,
                anchor_kind="donor",
                province=curve.province,
                bec=curve.bec,
                species_key=curve.species_rule.key,
                species_kind=curve.species_rule.kind,
                config=config,
                local=False,
            )
            if anchor is not None:
                cache[key] = anchor
        if anchor is not None and anchor.n_bins >= config.value("donor_min_bins"):
            volume = anchor.volume(AGES)
            return Calibration(
                curve=curve,
                kind="donor_species_bec",
                reason="donor_species_bec",
                anchor=anchor,
                volume_potential=volume,
                volume_landscape=volume.copy(),
                local_n=local_n,
                local_bins=n_local_bins,
                donor_n=donor_n,
                donor_bins=n_donor_bins,
                local_v100=local_v100,
                local_bins_frame=local_bins,
                flags=tuple(dict.fromkeys((*anchor.flags, "donor_species_bec"))),
            )

    reason = "no_species_points" if local_n == 0 else "insufficient_local_points"
    return Calibration(
        curve=curve,
        kind="no_model",
        reason=reason,
        local_n=local_n,
        local_bins=n_local_bins,
        donor_n=donor_n,
        donor_bins=n_donor_bins,
        local_bins_frame=local_bins,
    )


# ---------------------------------------------------------------------------
# Strict applicability gate
# ---------------------------------------------------------------------------


def _curve_defect(raw: Sequence[float], volume: np.ndarray, config: CalibrationConfig) -> str:
    values = np.asarray(volume, dtype=float)
    raw_values = np.asarray(raw, dtype=float)
    if values.shape != raw_values.shape:
        return "length_mismatch"
    if not np.isfinite(values).all():
        return "non_finite"
    ages = np.arange(1, len(values) + 1, dtype=float)
    zero_eval_min = config.value("zero_eval_min_age")
    zero_mask = (ages >= zero_eval_min) & (values <= 0) & (raw_values > 0)
    if zero_mask.any():
        return "invalid_zero_in_fitted_range"
    return ""


def _level_plausible(v100: float | None, observed: float | None, config: CalibrationConfig) -> bool:
    if v100 is None or observed is None or not _finite(v100) or not _finite(observed):
        return False
    if not (config.value("level_min_m3ha") <= v100 <= config.value("level_max_m3ha")):
        return False
    if observed <= 0:
        return False
    ratio = v100 / observed
    return config.value("level_ratio_low") <= ratio <= config.value("level_ratio_high")


def _donor_tier_failures(
    calibration: Calibration,
    config: CalibrationConfig,
) -> tuple[str, ...]:
    """Return pre-registered operational-donor gate failures.

    Thresholds are fixed in ``config.donor_tier`` and must not be tuned after
    seeing results.  A donor that passes remains a stratum-level donor; it is
    not a local fit and its bias is not in-sample for the tile.
    """
    tier = config.donor_tier or {}
    anchor = calibration.anchor
    curve = calibration.curve
    if anchor is None:
        return ("donor_anchor_missing",)
    failures: list[str] = []
    if anchor.province != curve.province:
        failures.append("donor_province_mismatch")
    if anchor.bec != curve.bec:
        failures.append("donor_bec_mismatch")
    if curve.species_rule is None or anchor.species_key != curve.species_rule.key:
        failures.append("donor_species_mismatch")
    if anchor.n_obs < float(tier["min_n"]):
        failures.append("donor_min_n")
    if anchor.n_bins < float(tier["min_bins"]):
        failures.append("donor_min_bins")
    if (
        not math.isfinite(anchor.bias_median_abs_log)
        or anchor.bias_median_abs_log > float(tier["bias_max_log"])
    ):
        failures.append("donor_bias")
    if (
        not math.isfinite(anchor.within_20_share)
        or anchor.within_20_share < float(tier["within_20_min"])
    ):
        failures.append("donor_within_20")
    if bool(tier["require_quality_ok"]) and anchor.quality_flag != "ok":
        failures.append("donor_quality")
    allowed_confidence = {str(value).lower() for value in tier["label_confidence"]}
    if str(curve.label_confidence).lower() not in allowed_confidence:
        failures.append("label_confidence")
    local_v100 = calibration.local_v100
    if (
        calibration.local_n > 0
        and local_v100 is not None
        and _finite(local_v100)
        and local_v100 > 0
        and _finite(anchor.v100)
        and anchor.v100 > 0
    ):
        ratio = float(anchor.v100 / local_v100)
        limit = float(tier["local_level_ratio_max"])
        if ratio > limit or ratio < 1.0 / limit:
            failures.append("local_level_contradiction")
    return tuple(failures)


def evaluate_gate(calibration: Calibration, config: CalibrationConfig) -> GateOutcome:
    """Classify one calibrated curve with the strict five-check gate."""
    if calibration.kind == "no_model" or calibration.volume_potential is None:
        return GateOutcome(
            coverage="no_model",
            disposition="no_model",
            reason_code=calibration.reason,
            reason=_no_model_reason(calibration.reason),
            species_match=False,
            bec_match=False,
            fit_quality=False,
            level_plausible=False,
            comparison=False,
            gate_failures=("no_model",),
            v100=None,
            v100_observed=None,
            v100_ratio=None,
            bias_median_abs_log=None,
            bias_mean_abs_log=None,
            within_20_share=None,
            within_iqr_share=None,
            n_compare_bins=0,
        )

    curve = calibration.curve
    volume = np.asarray(calibration.volume_potential, dtype=float)
    v100 = float(volume[99])
    observed = calibration.local_v100
    comparison_bins = calibration.local_bins_frame
    metrics = _comparison(volume, comparison_bins)
    if (
        calibration.kind in {"local_species_fit", "donor_species_bec"}
        and calibration.anchor is not None
        and observed is None
    ):
        observed = calibration.anchor.v100_observed
    ratio = float(v100 / observed) if observed and _finite(observed) and observed > 0 else None

    defect = _curve_defect(curve.raw, volume, config)
    if defect:
        return GateOutcome(
            coverage="modelled",
            disposition="excluded",
            reason_code=defect,
            reason=_exclusion_reason(defect),
            species_match=True,
            bec_match=True,
            fit_quality=bool(calibration.anchor and calibration.anchor.quality_flag == "ok"),
            level_plausible=False,
            comparison=False,
            gate_failures=(defect,),
            v100=v100,
            v100_observed=observed,
            v100_ratio=ratio,
            bias_median_abs_log=float(metrics["bias_median_abs_log"]),
            bias_mean_abs_log=float(metrics["bias_mean_abs_log"]),
            within_20_share=float(metrics["within_20_share"]),
            within_iqr_share=float(metrics["within_iqr_share"]),
            n_compare_bins=int(metrics["n_compare_bins"]),
        )

    if calibration.kind == "local_species_fit":
        fit_quality = bool(calibration.anchor and calibration.anchor.quality_flag == "ok")
    elif calibration.kind == "local_level":
        fit_quality = (
            calibration.local_n >= config.value("local_level_min_n")
            and calibration.local_bins >= config.value("local_level_min_bins")
            and observed is not None
        )
    else:
        fit_quality = bool(calibration.anchor and calibration.anchor.quality_flag == "ok")

    level_ok = _level_plausible(v100, observed, config)
    comparison_ok = (
        int(metrics["n_compare_bins"]) >= 2
        and _finite(metrics["bias_median_abs_log"])
        and float(metrics["bias_median_abs_log"]) <= config.value("fit_bias_max_log")
    )
    strict_comparison = (
        comparison_ok
        and float(metrics["bias_median_abs_log"]) <= config.value("operational_bias_max_log")
        and float(metrics["within_20_share"]) >= config.value("operational_share_within_20")
        and float(metrics["within_iqr_share"]) >= config.value("operational_iqr_share")
    )
    raw_v100 = float(curve.raw[99]) if len(curve.raw) >= 100 else 0.0
    raw_ratio_ok = raw_v100 > 0 and 0.05 <= v100 / raw_v100 <= 20.0

    failures: list[str] = []
    if not fit_quality:
        failures.append("fit_quality")
    if not level_ok:
        failures.append("level_plausibility")
    if not comparison_ok:
        failures.append("psp_pep_comparison")
    if not raw_ratio_ok:
        failures.append("raw_level_sanity")

    if calibration.kind == "donor_species_bec":
        tier_failures = _donor_tier_failures(calibration, config)
        if fit_quality and not tier_failures:
            return GateOutcome(
                coverage="modelled",
                disposition="operational_donor",
                reason_code="donor_species_bec_validated",
                reason=(
                    "same province x BEC x species donor passes the pre-registered "
                    "operational tier; donor bias is out-of-sample at the stratum, "
                    "not a tile-level local validation"
                ),
                species_match=True,
                bec_match=True,
                fit_quality=True,
                level_plausible=level_ok,
                comparison=True,
                gate_failures=(),
                v100=v100,
                v100_observed=observed,
                v100_ratio=ratio,
                bias_median_abs_log=float(metrics["bias_median_abs_log"]),
                bias_mean_abs_log=float(metrics["bias_mean_abs_log"]),
                within_20_share=float(metrics["within_20_share"]),
                within_iqr_share=float(metrics["within_iqr_share"]),
                n_compare_bins=int(metrics["n_compare_bins"]),
            )
        reason_code = "donor_fit_quality" if not fit_quality else "donor_tier_gate"
        return GateOutcome(
            coverage="modelled",
            disposition="review_required",
            reason_code=reason_code,
            reason=(
                "species/BEC donor is matched but its bins fail the fit-quality gate"
                if not fit_quality
                else "species/BEC donor is matched but fails the pre-registered operational tier"
            ),
            species_match=True,
            bec_match=True,
            fit_quality=fit_quality,
            level_plausible=level_ok,
            comparison=comparison_ok,
            gate_failures=tier_failures or ("donor_requires_local_validation",),
            v100=v100,
            v100_observed=observed,
            v100_ratio=ratio,
            bias_median_abs_log=float(metrics["bias_median_abs_log"]),
            bias_mean_abs_log=float(metrics["bias_mean_abs_log"]),
            within_20_share=float(metrics["within_20_share"]),
            within_iqr_share=float(metrics["within_iqr_share"]),
            n_compare_bins=int(metrics["n_compare_bins"]),
        )

    if not failures and strict_comparison:
        return GateOutcome(
            coverage="modelled",
            disposition="operational",
            reason_code="local_species_fit" if calibration.kind == "local_species_fit" else "local_level",
            reason=(
                "local species/BEC fit passes the strict applicability gate"
                if calibration.kind == "local_species_fit"
                else "local level correction passes the strict applicability gate"
            ),
            species_match=True,
            bec_match=True,
            fit_quality=True,
            level_plausible=True,
            comparison=True,
            gate_failures=(),
            v100=v100,
            v100_observed=observed,
            v100_ratio=ratio,
            bias_median_abs_log=float(metrics["bias_median_abs_log"]),
            bias_mean_abs_log=float(metrics["bias_mean_abs_log"]),
            within_20_share=float(metrics["within_20_share"]),
            within_iqr_share=float(metrics["within_iqr_share"]),
            n_compare_bins=int(metrics["n_compare_bins"]),
        )

    reason_code = failures[0] if failures else "strict_comparison_gate"
    return GateOutcome(
        coverage="modelled",
        disposition="review_required",
        reason_code=reason_code,
        reason=_review_reason(reason_code),
        species_match=True,
        bec_match=True,
        fit_quality=fit_quality,
        level_plausible=level_ok,
        comparison=comparison_ok,
        gate_failures=tuple(failures or ("strict_comparison_gate",)),
        v100=v100,
        v100_observed=observed,
        v100_ratio=ratio,
        bias_median_abs_log=float(metrics["bias_median_abs_log"]),
        bias_mean_abs_log=float(metrics["bias_mean_abs_log"]),
        within_20_share=float(metrics["within_20_share"]),
        within_iqr_share=float(metrics["within_iqr_share"]),
        n_compare_bins=int(metrics["n_compare_bins"]),
    )


def _no_model_reason(code: str) -> str:
    return {
        "unsupported_species": "no documented species or group crosswalk for this curve",
        "missing_bec": "no BEC/dom_bio label for this tile; no species/BEC anchor can be matched",
        "no_species_points": "no same-tile, same-species, same-BEC PSP/PEP points",
        "insufficient_local_points": "too few local species/BEC points for a fit or a level correction",
    }.get(code, "no species/BEC-matched local or donor calibration")


def _exclusion_reason(code: str) -> str:
    return {
        "invalid_zero_in_fitted_range": "calibrated curve has a zero inside the fitted age range",
        "juvenile_ratio_extreme_harmful": "calibrated juvenile ratio suppresses a material raw volume",
        "non_finite": "calibrated curve has non-finite volume",
        "length_mismatch": "calibrated curve does not cover the v2 age axis",
    }.get(code, code.replace("_", " "))


def _review_reason(code: str) -> str:
    return {
        "fit_quality": "local or donor bins fail the fit-quality gate",
        "level_plausibility": "calibrated V100 is outside the observed level-plausibility band",
        "psp_pep_comparison": "calibrated curve is outside the PSP/PEP bin comparison gate",
        "raw_level_sanity": "calibrated V100 is an implausible multiple of raw RSYC V100",
        "strict_comparison_gate": "valid calibration but outside the strict operational comparison band",
        "donor_species_bec": "species/BEC donor has no local validation",
        "donor_tier_gate": "species/BEC donor fails the pre-registered operational tier",
        "donor_fit_quality": "species/BEC donor fails the fit-quality gate",
    }.get(code, code.replace("_", " "))


# ---------------------------------------------------------------------------
# Run assembly, coverage, and reporting
# ---------------------------------------------------------------------------


def run_calibration(
    *,
    bundle_dir: Path = DEFAULT_BUNDLE_DIR,
    config_path: Path = CONFIG_PATH,
    domains_path: Path | None = None,
    before_status_path: Path = DEFAULT_BEFORE_STATUS,
    ws4_mix_path: Path = DEFAULT_WS4_MIX,
    extra_points: Mapping[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Calibrate every BC/QC curve and build the diagnostic status payload.

    ``extra_points`` optionally maps a province to additional observed points
    with the same contract as ``load_points``.  Extra sources are deduplicated
    against the committed bundle on ``plot_id`` x ``visit``; the committed
    row wins.  Default runs are unchanged.
    """
    config = CalibrationConfig.load(config_path)
    label_map_path = domains_path or config.tile_label_map or DEFAULT_TILE_LABEL_MAP
    maps = load_tile_bec_maps(label_map_path)
    label_confidences = load_tile_label_confidences(label_map_path)
    before = _before_counts(before_status_path)
    anchor_cache: dict[str, AnchorFit] = {}
    rows: list[dict[str, Any]] = []
    comparison_rows: list[dict[str, Any]] = []
    anchors: dict[str, AnchorFit] = {}
    records: dict[str, dict[str, dict[str, Any]]] = {province: {} for province in PROVINCES}
    point_sources: dict[str, dict[str, int]] = {}

    for province in PROVINCES:
        points = load_points(province, bundle_dir)
        point_sources[province] = _point_source_counts(points, province)
        extra = (extra_points or {}).get(province)
        if extra is not None and not extra.empty:
            from workflows.national.transform.open_plot_points import (
                merge_point_sources,
            )

            base_source = "psp_bc" if province == "BC" else "qc_pep_sample"
            points, point_sources[province] = merge_point_sources(
                points,
                extra,
                base_source=base_source,
            )
        curves = load_curves(
            province,
            bundle_dir,
            maps,
            points,
            config,
            label_confidences=label_confidences,
        )
        for curve in curves:
            calibration = select_calibration(curve, points, config, anchor_cache=anchor_cache)
            gate = evaluate_gate(calibration, config)
            before_record = before["records"].get((province, curve.uid), {})
            local_bins = calibration.local_bins_frame
            before_volume = np.asarray(curve.potential, dtype=float) if curve.potential is not None else None
            after_volume = (
                np.asarray(calibration.volume_potential, dtype=float)
                if calibration.volume_potential is not None
                else None
            )
            if len(local_bins) >= 2 and calibration.local_n >= 10:
                for band, low, high in (("young", 0, 40), ("mid", 41, 80), ("mature", 81, 10_000)):
                    band_bins = local_bins[
                        (local_bins["median_age"] >= low) & (local_bins["median_age"] <= high)
                    ]
                    if band_bins.empty:
                        continue
                    before_band = (
                        _comparison(before_volume, band_bins)
                        if before_volume is not None
                        else _empty_metrics()
                    )
                    after_band = (
                        _comparison(after_volume, band_bins)
                        if after_volume is not None
                        else _empty_metrics()
                    )
                    comparison_rows.append(
                        {
                            "province": province,
                            "curve_uid": curve.uid,
                            "domain": curve.domain,
                            "species_group": curve.species_group,
                            "age_band": band,
                            "before_bias_median_abs_log": before_band["bias_median_abs_log"],
                            "after_bias_median_abs_log": after_band["bias_median_abs_log"],
                            "before_bias_mean_abs_log": before_band["bias_mean_abs_log"],
                            "after_bias_mean_abs_log": after_band["bias_mean_abs_log"],
                            "before_within_20_share": before_band["within_20_share"],
                            "after_within_20_share": after_band["within_20_share"],
                            "before_within_iqr_share": before_band["within_iqr_share"],
                            "after_within_iqr_share": after_band["within_iqr_share"],
                            "disposition_after": gate.disposition,
                        }
                    )
            if calibration.anchor is not None:
                anchors[calibration.anchor.anchor_id] = calibration.anchor
            rows.append(
                {
                    "province": province,
                    "curve_uid": curve.uid,
                    "tile_id": curve.tile_id,
                    "species": curve.species,
                    "species_group": curve.species_group,
                    "group": curve.group,
                    "domain": curve.domain,
                    "bec": curve.bec,
                    "label_confidence": curve.label_confidence,
                    "species_key": curve.species_rule.key if curve.species_rule else "",
                    "species_match_kind": curve.species_rule.kind if curve.species_rule else "none",
                    "calibration": calibration.kind,
                    "calibration_reason": calibration.reason,
                    "method": calibration.anchor.method if calibration.anchor else ("scaled_domain_shape" if calibration.kind == "local_level" else ""),
                    "coverage": gate.coverage,
                    "disposition": gate.disposition,
                    "reason_code": gate.reason_code,
                    "reason": gate.reason,
                    "local_n": calibration.local_n,
                    "local_bins": calibration.local_bins,
                    "donor_n": calibration.donor_n,
                    "donor_bins": calibration.donor_bins,
                    "species_match": gate.species_match,
                    "bec_match": gate.bec_match,
                    "fit_quality": gate.fit_quality,
                    "level_plausible": gate.level_plausible,
                    "comparison": gate.comparison,
                    "gate_failures": "+".join(gate.gate_failures),
                    "raw_v100": float(curve.raw[99]) if len(curve.raw) >= 100 else math.nan,
                    "v100": gate.v100,
                    "local_or_donor_v100": gate.v100_observed,
                    "v100_ratio": gate.v100_ratio,
                    "bias_median_abs_log": gate.bias_median_abs_log,
                    "bias_mean_abs_log": gate.bias_mean_abs_log,
                    "within_20_share": gate.within_20_share,
                    "within_iqr_share": gate.within_iqr_share,
                    "n_compare_bins": gate.n_compare_bins,
                    "before_disposition": before_record.get("disposition", "unknown"),
                    "before_reason_code": before_record.get("reason_code", ""),
                    "anchor_id": calibration.anchor.anchor_id if calibration.anchor else "",
                }
            )
            records[province][str(curve.uid)] = _status_record(curve, calibration, gate, before_record)

    frame = pd.DataFrame(rows).sort_values(["province", "curve_uid"]).reset_index(drop=True)
    comparison = pd.DataFrame(comparison_rows)
    anchor_frame = _anchor_table(anchors)
    counts = summarise_records(frame)
    coverage = _coverage_ws4(frame, ws4_mix_path)
    transitions = _transitions(frame)
    metrics = _fit_summary(comparison, frame)
    donor_evidence = _donor_summary(anchor_frame, frame)
    status = {
        "schema_version": STATUS_SCHEMA,
        "artifact": STATUS_ARTIFACT,
        "generated_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "provisional": True,
        "labels": {
            "model_estimate": True,
            "observed": False,
            "policy_grade": False,
            "national_claim": False,
            "national_yield": False,
            "provisional": True,
        },
        "before": {key: value for key, value in before.items() if key != "records"},
        "after": counts,
        "counts": counts,
        "transitions": transitions,
        "remaining": _remaining_table(frame),
        "donor_tier": dict(config.donor_tier or {}),
        "point_sources": point_sources,
        "fit_metrics": metrics,
        "donor_evidence": donor_evidence,
        "coverage_ws4": coverage,
        "uid_1023": _uid_record(frame, records, 1023),
        "curves": records,
    }
    return {
        "status": status,
        "frame": frame,
        "comparison": comparison,
        "anchors": anchor_frame,
        "report": _render_report(status),
    }


def _empty_metrics() -> dict[str, float]:
    return {
        "n_compare_bins": 0.0,
        "bias_median_abs_log": math.nan,
        "bias_mean_abs_log": math.nan,
        "within_20_share": math.nan,
        "within_iqr_share": math.nan,
    }


def _status_record(
    curve: CurveInput,
    calibration: Calibration,
    gate: GateOutcome,
    before_record: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "curve_uid": curve.uid,
        "province": curve.province,
        "tile_id": curve.tile_id,
        "species": curve.species,
        "species_group": curve.species_group,
        "group": curve.group,
        "domain": curve.domain,
        "bec": curve.bec,
        "label_confidence": curve.label_confidence,
        "coverage": gate.coverage,
        "disposition": gate.disposition,
        "reason_code": gate.reason_code,
        "reason": gate.reason,
        "calibration": calibration.kind,
        "method": calibration.anchor.method if calibration.anchor else ("scaled_domain_shape" if calibration.kind == "local_level" else ""),
        "species_match": gate.species_match,
        "bec_match": gate.bec_match,
        "fit_quality": gate.fit_quality,
        "level_plausible": gate.level_plausible,
        "comparison": gate.comparison,
        "local_n": calibration.local_n,
        "local_bins": calibration.local_bins,
        "donor_n": calibration.donor_n,
        "donor_bins": calibration.donor_bins,
        "v100": gate.v100,
        "v100_observed": gate.v100_observed,
        "v100_ratio": gate.v100_ratio,
        "bias_median_abs_log": gate.bias_median_abs_log,
        "within_20_share": gate.within_20_share,
        "within_iqr_share": gate.within_iqr_share,
        "before_disposition": before_record.get("disposition", "unknown"),
        "before_reason_code": before_record.get("reason_code", ""),
        "anchor_id": calibration.anchor.anchor_id if calibration.anchor else "",
    }


def _before_counts(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"totals": {}, "by_province": {}, "reasons": {}, "records": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    counts = payload.get("counts", {})
    records: dict[tuple[str, int], dict[str, Any]] = {}
    for province in PROVINCES:
        for uid, record in (payload.get("provinces", {}).get(province, {}).get("curves", {}) or {}).items():
            records[(province, int(uid))] = dict(record)
    return {
        "totals": counts.get("totals", {}),
        "by_province": counts.get("by_province", {}),
        "reasons": {
            "review": counts.get("review_reasons", {}),
            "exclusion": counts.get("exclusion_reasons", {}),
        },
        "records": records,
    }


def summarise_records(frame: pd.DataFrame) -> dict[str, Any]:
    def counts(part: pd.DataFrame) -> dict[str, int]:
        operational_local = int((part["disposition"] == "operational").sum())
        operational_donor = int((part["disposition"] == "operational_donor").sum())
        return {
            "curves": len(part),
            "modelled": int((part["coverage"] == "modelled").sum()),
            "operational": operational_local + operational_donor,
            "operational_local": operational_local,
            "operational_donor": operational_donor,
            "review_required": int((part["disposition"] == "review_required").sum()),
            "excluded": int((part["disposition"] == "excluded").sum()),
            "no_model": int((part["disposition"] == "no_model").sum()),
        }

    totals = counts(frame)
    by_province = {
        province: counts(frame[frame["province"] == province]) for province in PROVINCES
    }
    reasons: dict[str, dict[str, int]] = {
        "review": {},
        "exclusion": {},
        "no_model": {},
        "operational_local": {},
        "operational_donor": {},
    }
    for _, row in frame.iterrows():
        bucket = {
            "operational": "operational_local",
            "operational_donor": "operational_donor",
            "review_required": "review",
            "excluded": "exclusion",
            "no_model": "no_model",
        }.get(row["disposition"])
        if bucket:
            reasons[bucket][row["reason_code"]] = (
                reasons[bucket].get(row["reason_code"], 0) + 1
            )
    _require(
        totals["curves"] == totals["modelled"] + totals["no_model"],
        "curve counts do not conserve",
    )
    _require(
        totals["modelled"]
        == totals["operational"] + totals["review_required"] + totals["excluded"],
        "modelled counts do not conserve",
    )
    _require(
        totals["operational"]
        == totals["operational_local"] + totals["operational_donor"],
        "operational tier counts do not conserve",
    )
    return {
        "totals": totals,
        "by_province": by_province,
        "reasons": {key: dict(sorted(value.items())) for key, value in reasons.items()},
    }


def _coverage_ws4(frame: pd.DataFrame, mix_path: Path) -> dict[str, Any]:
    if not mix_path.exists():
        return {"available": False, "reason": f"missing WS4 mix: {mix_path}"}
    mix = pd.read_csv(mix_path)
    required = {"model_id", "area_ha"}
    if not required.issubset(mix.columns):
        return {"available": False, "reason": "WS4 mix missing model_id/area_ha"}
    mix = mix.drop_duplicates("model_id").copy()
    mix["tile"] = mix["model_id"].astype(str).str.extract(r"_([a-z]\d+)$")[0].str.upper()
    mix["lifeform"] = mix["model_id"].astype(str).str.extract(
        r"rsyc_volume_national_tile_(broadleaf|coniferous|generic)_"
    )[0]
    areas: dict[tuple[str, str], float] = {}
    for row in mix.itertuples(index=False):
        if isinstance(row.tile, str) and isinstance(row.lifeform, str):
            areas[(row.tile, row.lifeform)] = float(row.area_ha)

    def area_for(tile: str, lifeform: str) -> float | None:
        return areas.get((tile, lifeform), areas.get((tile, "generic")))

    frame = frame.copy()
    frame["lifeform"] = np.where(frame["group"] == "deciduous", "broadleaf", "coniferous")
    frame["area_row"] = [
        area_for(str(tile), str(lifeform)) for tile, lifeform in zip(frame["tile_id"], frame["lifeform"])
    ]
    mapped = frame[frame["area_row"].notna()].copy()
    shares = mapped.groupby(["tile_id", "lifeform"]).size().rename("n_curves")
    mapped = mapped.join(shares, on=["tile_id", "lifeform"])
    mapped["area_ha"] = mapped["area_row"] / mapped["n_curves"]
    total_area = float(mapped["area_ha"].sum())
    area_by_disposition = {
        disposition: float(mapped.loc[mapped["disposition"] == disposition, "area_ha"].sum())
        for disposition in (
            "operational",
            "operational_donor",
            "review_required",
            "excluded",
            "no_model",
        )
    }
    before_area_by_disposition = {
        disposition: float(mapped.loc[mapped["before_disposition"] == disposition, "area_ha"].sum())
        for disposition in ("operational", "review_required", "excluded", "no_model")
    }
    operational_area = area_by_disposition["operational"] + area_by_disposition["operational_donor"]
    national_area = float(mix["area_ha"].sum())
    return {
        "available": True,
        "method": "v2 curve area allocated equally within its WS4 tile x lifeform model row; generic row used when no lifeform row exists",
        "mapped_curves": len(mapped),
        "unmapped_curves": int(len(frame) - len(mapped)),
        "mapped_area_ha": total_area,
        "national_ws4_area_ha": national_area,
        "area_ha": area_by_disposition,
        "before_area_ha": before_area_by_disposition,
        "operational_local_area_ha": area_by_disposition["operational"],
        "operational_donor_area_ha": area_by_disposition["operational_donor"],
        "before_operational_share_of_mapped": before_area_by_disposition["operational"] / total_area if total_area else math.nan,
        "operational_share_of_mapped": operational_area / total_area if total_area else math.nan,
        "operational_local_share_of_mapped": area_by_disposition["operational"] / total_area if total_area else math.nan,
        "operational_donor_share_of_mapped": area_by_disposition["operational_donor"] / total_area if total_area else math.nan,
        "before_modelled_share_of_mapped": (total_area - before_area_by_disposition["no_model"]) / total_area if total_area else math.nan,
        "modelled_share_of_mapped": (total_area - area_by_disposition["no_model"]) / total_area if total_area else math.nan,
        "before_operational_share_of_national": before_area_by_disposition["operational"] / national_area if national_area else math.nan,
        "operational_share_of_national": operational_area / national_area if national_area else math.nan,
        "note": "WS4 was not rerun; this is area accounting on the existing WS4 model map.",
    }


def _transitions(frame: pd.DataFrame) -> dict[str, Any]:
    table = pd.crosstab(frame["before_disposition"], frame["disposition"])
    rows = []
    for before in table.index:
        for after in table.columns:
            count = int(table.loc[before, after])
            if count:
                rows.append({"before": str(before), "after": str(after), "curves": count})
    became = frame[
        frame["disposition"].isin({"operational", "operational_donor"})
        & (frame["before_disposition"] != "operational")
    ]
    by_calibration = became.groupby(["province", "domain", "group", "calibration"]).size().reset_index(name="curves")
    by_origin = (
        became.groupby(["before_disposition", "province", "domain", "group", "calibration"])
        .size()
        .reset_index(name="curves")
        .rename(columns={"before_disposition": "before"})
    )
    return {
        "table": rows,
        "became_operational": len(became),
        "became_operational_by_stratum": by_calibration.sort_values("curves", ascending=False).to_dict(orient="records"),
        "became_operational_from": by_origin.sort_values("curves", ascending=False).to_dict(orient="records"),
    }


def _remaining_table(frame: pd.DataFrame) -> list[dict[str, Any]]:
    remaining = frame[frame["disposition"].isin(["review_required", "no_model"])]
    grouped = (
        remaining.groupby(["disposition", "province", "domain", "group", "reason_code"])
        .size()
        .reset_index(name="curves")
        .sort_values(["disposition", "curves"], ascending=[True, False])
    )
    return grouped.to_dict(orient="records")


def _fit_summary(comparison: pd.DataFrame, frame: pd.DataFrame) -> dict[str, Any]:
    operational = frame[frame["disposition"] == "operational"]
    if comparison.empty:
        return {"available": False, "reason": "no curves with at least two local bins"}
    merged = comparison.merge(
        operational[["province", "curve_uid"]],
        on=["province", "curve_uid"],
        how="inner",
    )
    if merged.empty:
        return {"available": False, "reason": "no operational curves with local bins"}

    def aggregate(part: pd.DataFrame) -> dict[str, Any]:
        return {
            "curves": int(part[["province", "curve_uid"]].drop_duplicates().shape[0]),
            "bin_observations": len(part),
            "before_bias_median_abs_log": float(part["before_bias_median_abs_log"].median()),
            "before_bias_mean_abs_log": float(part["before_bias_mean_abs_log"].mean()),
            "after_bias_median_abs_log": float(part["after_bias_median_abs_log"].median()),
            "after_bias_mean_abs_log": float(part["after_bias_mean_abs_log"].mean()),
            "before_within_20_share": float(part["before_within_20_share"].mean()),
            "after_within_20_share": float(part["after_within_20_share"].mean()),
            "before_within_iqr_share": float(part["before_within_iqr_share"].mean()),
            "after_within_iqr_share": float(part["after_within_iqr_share"].mean()),
        }

    def by(column: str) -> list[dict[str, Any]]:
        rows = []
        for key, part in merged.groupby(column, dropna=False):
            record = {"key": str(key), **aggregate(part)}
            rows.append(record)
        return sorted(rows, key=lambda item: item["key"])

    return {
        "available": True,
        "overall": aggregate(merged),
        "by_age_band": by("age_band"),
        "by_domain": by("domain"),
        "by_species_group": by("species_group"),
        "note": "Local-fit bias is in-sample against the same bins used to fit and covers only the operational_local after set. Donor evidence is reported separately in donor_evidence; a donor fit is against the donor's own PSP/PEP bins, is out-of-sample at the stratum, and is not tile-level local validation.",
    }


def _donor_summary(anchors: pd.DataFrame, frame: pd.DataFrame) -> dict[str, Any]:
    """Summarise donor-only evidence separately from the local fit table."""
    donor_curves = frame[frame["calibration"] == "donor_species_bec"].copy()
    if donor_curves.empty:
        return {"available": False, "reason": "no donor_species_bec curves"}
    if anchors.empty:
        return {"available": False, "reason": "no donor anchors"}
    columns = [
        "anchor_id",
        "n_obs",
        "n_bins",
        "bias_median_abs_log",
        "bias_mean_abs_log",
        "within_20_share",
        "within_iqr_share",
        "quality_flag",
        "flags",
    ]
    anchor_metrics = anchors[columns].rename(
        columns={
            "n_obs": "anchor_n_obs",
            "n_bins": "anchor_n_bins",
            "bias_median_abs_log": "anchor_bias_median_abs_log",
            "bias_mean_abs_log": "anchor_bias_mean_abs_log",
            "within_20_share": "anchor_within_20_share",
            "within_iqr_share": "anchor_within_iqr_share",
            "quality_flag": "anchor_quality_flag",
            "flags": "anchor_flags",
        }
    )
    merged = donor_curves.merge(anchor_metrics, on="anchor_id", how="left")

    def aggregate(part: pd.DataFrame) -> dict[str, Any]:
        return {
            "curves": len(part),
            "donor_points": int(part["donor_n"].median()),
            "donor_bins": int(part["donor_bins"].median()),
            "anchors": int(part["anchor_id"].nunique()),
            "bias_median_abs_log": float(part["anchor_bias_median_abs_log"].median()),
            "bias_mean_abs_log": float(part["anchor_bias_mean_abs_log"].mean()),
            "within_20_share": float(part["anchor_within_20_share"].mean()),
            "within_iqr_share": float(part["anchor_within_iqr_share"].mean()),
            "share_quality_ok": float((part["anchor_quality_flag"] == "ok").mean()),
        }

    def by(column: str) -> list[dict[str, Any]]:
        rows = []
        for key, part in merged.groupby(column, dropna=False):
            rows.append({"key": str(key), **aggregate(part)})
        return sorted(rows, key=lambda item: item["key"])

    return {
        "available": True,
        "overall": aggregate(merged),
        "by_province": by("province"),
        "by_bec": by("bec"),
        "by_species_key": by("species_key"),
        "by_disposition": by("disposition"),
        "note": "Donor bias is measured against the donor's own PSP/PEP bins. It is out-of-sample at the stratum and is not tile-level local validation; a donor is either review_required or operational_donor under the pre-registered tier.",
    }


def _uid_record(frame: pd.DataFrame, records: Mapping[str, Mapping[str, Any]], uid: int) -> dict[str, Any]:
    row = frame[frame["curve_uid"] == uid]
    if row.empty:
        return {"curve_uid": uid, "found": False}
    item = row.iloc[0].to_dict()
    item["found"] = True
    item["status_record"] = records.get(str(item["province"]), {}).get(str(uid), {})
    return item


def _anchor_table(anchors: Mapping[str, AnchorFit]) -> pd.DataFrame:
    rows = []
    for anchor in sorted(anchors.values(), key=lambda item: item.anchor_id):
        rows.append(
            {
                "anchor_id": anchor.anchor_id,
                "anchor_kind": anchor.anchor_kind,
                "province": anchor.province,
                "bec": anchor.bec,
                "species_key": anchor.species_key,
                "species_kind": anchor.species_kind,
                "n_obs": anchor.n_obs,
                "n_bins": anchor.n_bins,
                "age_min": anchor.age_min,
                "age_max": anchor.age_max,
                "span": anchor.span,
                "method": anchor.method,
                "r2_log": anchor.r2_log,
                "bias_median_abs_log": anchor.bias_median_abs_log,
                "bias_mean_abs_log": anchor.bias_mean_abs_log,
                "within_20_share": anchor.within_20_share,
                "within_iqr_share": anchor.within_iqr_share,
                "v100": anchor.v100,
                "v100_observed": anchor.v100_observed,
                "quality_flag": anchor.quality_flag,
                "flags": "+".join(anchor.flags),
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------


def _md_table(rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> str:
    if not rows:
        return "_No rows._"
    header = "| " + " | ".join(columns) + " |"
    divider = "|" + "|".join("---" for _ in columns) + "|"
    lines = [header, divider]
    for row in rows:
        values = []
        for column in columns:
            value = row.get(column, "")
            if isinstance(value, float):
                values.append("" if not math.isfinite(value) else f"{value:.3f}")
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def _render_report(status: Mapping[str, Any]) -> str:
    after = status["after"]
    before = status["before"]
    totals = after["totals"]
    before_totals = before.get("totals", {})
    lines: list[str] = [
        "# v2 local / species-BEC calibration",
        "",
        (
            "Diagnostic only. Total-volume natural curves; managed curves are quarantined. "
            "No portal, WS4, OSeCAN, chain, or data-submodule state is changed."
        ),
        "",
        "## Before and after dispositions",
        "",
        _md_table(
            [
                {
                    "set": "before (previous local status)",
                    "operational": before_totals.get("operational", ""),
                    "operational_local": "",
                    "operational_donor": "",
                    "review": before_totals.get("review_required", ""),
                    "excluded": before_totals.get("excluded", ""),
                    "no_model": before_totals.get("no_model", ""),
                    "curves": before_totals.get("curves", ""),
                },
                {
                    "set": "after (local calibration)",
                    "operational": totals["operational"],
                    "operational_local": totals["operational_local"],
                    "operational_donor": totals["operational_donor"],
                    "review": totals["review_required"],
                    "excluded": totals["excluded"],
                    "no_model": totals["no_model"],
                    "curves": totals["curves"],
                },
            ],
            [
                "set",
                "operational",
                "operational_local",
                "operational_donor",
                "review",
                "excluded",
                "no_model",
                "curves",
            ],
        ),
        "",
        "### By province",
        "",
        _md_table(
            [
                {
                    "province": province,
                    "before_operational": before.get("by_province", {}).get(province, {}).get("operational", ""),
                    "after_operational": after["by_province"][province]["operational"],
                    "after_operational_local": after["by_province"][province]["operational_local"],
                    "after_operational_donor": after["by_province"][province]["operational_donor"],
                    "after_review": after["by_province"][province]["review_required"],
                    "after_excluded": after["by_province"][province]["excluded"],
                    "after_no_model": after["by_province"][province]["no_model"],
                    "curves": after["by_province"][province]["curves"],
                }
                for province in PROVINCES
            ],
            [
                "province",
                "before_operational",
                "after_operational",
                "after_operational_local",
                "after_operational_donor",
                "after_review",
                "after_excluded",
                "after_no_model",
                "curves",
            ],
        ),
        "",
    ]
    sources = status.get("point_sources") or {}
    if any(len(source_counts) > 2 for source_counts in sources.values()):
        lines.extend(
            [
                "### Calibration point sources",
                "",
                _md_table(
                    [
                        {"province": province, "source": source, "points": count}
                        for province, counts in sources.items()
                        for source, count in counts.items()
                    ],
                    ["province", "source", "points"],
                ),
                "",
                (
                    "Additional sources are deduplicated against the committed bundle on "
                    "`plot_id` x `visit`; the committed row wins, so no observation is "
                    "counted twice."
                ),
                "",
            ]
        )
    lines.extend(
        [
        "### Why curves left the old review/excluded set",
        "",
        _md_table(status["transitions"]["table"], ["before", "after", "curves"]),
        "",
        "### Operational gains from the old review/excluded sets",
        "",
        _md_table(
            [
                row
                for row in status["transitions"]["became_operational_from"]
                if row["before"] in {"review_required", "excluded"}
            ][:30],
            ["before", "province", "domain", "group", "calibration", "curves"],
        ),
        "",
        "### All operational gains by stratum",
        "",
        _md_table(
            status["transitions"]["became_operational_by_stratum"][:30],
            ["province", "domain", "group", "calibration", "curves"],
        ),
        "",
        (
            "The operational-gain rows are the curves that were `review_required`, "
            "`excluded`, or `no_model` in the old status and now pass the local fit and "
            "strict gate. Previously excluded curves that became operational are those "
            "where a species/BEC local fit replaced the old underflowing domain ratio; "
            "old excluded curves without species/BEC evidence become `no_model` rather "
            "than remaining falsely excluded. The after set has zero hard-defect "
            "exclusions because every surviving calibrated curve is finite and positive "
            "through the fitted age range."
        ),
        "",
        "## Fit evidence",
        "",
        ]
    )
    metrics = status["fit_metrics"]
    if metrics.get("available"):
        overall = metrics["overall"]
        lines.extend(
            [
                _md_table(
                    [
                        {
                            "measure": "median |log(v2/bin)|",
                            "before": overall["before_bias_median_abs_log"],
                            "after": overall["after_bias_median_abs_log"],
                        },
                        {
                            "measure": "mean |log(v2/bin)|",
                            "before": overall["before_bias_mean_abs_log"],
                            "after": overall["after_bias_mean_abs_log"],
                        },
                        {
                            "measure": "share within +/-20%",
                            "before": overall["before_within_20_share"],
                            "after": overall["after_within_20_share"],
                        },
                        {
                            "measure": "share within bin IQR",
                            "before": overall["before_within_iqr_share"],
                            "after": overall["after_within_iqr_share"],
                        },
                    ],
                    ["measure", "before", "after"],
                ),
                "",
                "### By age band",
                "",
                _md_table(
                    [
                        {
                            "age_band": row["key"],
                            "curves": row["curves"],
                            "before_median": row["before_bias_median_abs_log"],
                            "after_median": row["after_bias_median_abs_log"],
                            "before_mean": row["before_bias_mean_abs_log"],
                            "after_mean": row["after_bias_mean_abs_log"],
                            "before_within_20": row["before_within_20_share"],
                            "after_within_20": row["after_within_20_share"],
                        }
                        for row in metrics["by_age_band"]
                    ],
                    [
                        "age_band",
                        "curves",
                        "before_median",
                        "after_median",
                        "before_mean",
                        "after_mean",
                        "before_within_20",
                        "after_within_20",
                    ],
                ),
                "",
                "### By domain",
                "",
                _md_table(
                    [
                        {
                            "domain": row["key"],
                            "curves": row["curves"],
                            "before_median": row["before_bias_median_abs_log"],
                            "after_median": row["after_bias_median_abs_log"],
                            "after_within_20": row["after_within_20_share"],
                        }
                        for row in metrics["by_domain"]
                    ],
                    ["domain", "curves", "before_median", "after_median", "after_within_20"],
                ),
                "",
                "### By species group",
                "",
                _md_table(
                    [
                        {
                            "species_group": row["key"],
                            "curves": row["curves"],
                            "before_median": row["before_bias_median_abs_log"],
                            "after_median": row["after_bias_median_abs_log"],
                            "after_within_20": row["after_within_20_share"],
                        }
                        for row in metrics["by_species_group"]
                    ],
                    ["species_group", "curves", "before_median", "after_median", "after_within_20"],
                ),
                "",
                metrics["note"],
            ]
        )
    else:
        lines.append(f"_Fit metrics unavailable: {metrics.get('reason', 'unknown')}._")

    donor = status.get("donor_evidence", {})
    lines.extend(["", "## Donor / out-of-sample evidence", ""])
    if donor.get("available"):
        overall = donor["overall"]
        lines.extend(
            [
                _md_table(
                    [
                        {
                            "curves": overall["curves"],
                            "anchors": overall["anchors"],
                            "median_donor_points": overall["donor_points"],
                            "median_donor_bins": overall["donor_bins"],
                            "bias_median_abs_log": overall["bias_median_abs_log"],
                            "bias_mean_abs_log": overall["bias_mean_abs_log"],
                            "within_20_share": overall["within_20_share"],
                            "share_quality_ok": overall["share_quality_ok"],
                        }
                    ],
                    [
                        "curves",
                        "anchors",
                        "median_donor_points",
                        "median_donor_bins",
                        "bias_median_abs_log",
                        "bias_mean_abs_log",
                        "within_20_share",
                        "share_quality_ok",
                    ],
                ),
                "",
                "### By province",
                "",
                _md_table(
                    [
                        {
                            "province": row["key"],
                            "curves": row["curves"],
                            "anchors": row["anchors"],
                            "bias_median": row["bias_median_abs_log"],
                            "bias_mean": row["bias_mean_abs_log"],
                            "within_20": row["within_20_share"],
                            "quality_ok": row["share_quality_ok"],
                        }
                        for row in donor["by_province"]
                    ],
                    ["province", "curves", "anchors", "bias_median", "bias_mean", "within_20", "quality_ok"],
                ),
                "",
                "### By BEC / dom_bio (top 20 by curves)",
                "",
                _md_table(
                    [
                        {
                            "bec": row["key"],
                            "curves": row["curves"],
                            "anchors": row["anchors"],
                            "bias_median": row["bias_median_abs_log"],
                            "bias_mean": row["bias_mean_abs_log"],
                            "within_20": row["within_20_share"],
                            "quality_ok": row["share_quality_ok"],
                        }
                        for row in sorted(donor["by_bec"], key=lambda item: -item["curves"])[:20]
                    ],
                    ["bec", "curves", "anchors", "bias_median", "bias_mean", "within_20", "quality_ok"],
                ),
                "",
                donor["note"],
            ]
        )
    else:
        lines.append(f"_Donor evidence unavailable: {donor.get('reason', 'unknown')}._")

    coverage = status["coverage_ws4"]
    lines.extend(["", "## Coverage against the existing WS4 model map", ""])
    if coverage.get("available"):
        lines.extend(
            [
                (
                    f"- Mapped BC/QC curves: {coverage['mapped_curves']} "
                    f"({coverage['unmapped_curves']} without a WS4 tile match)."
                ),
                (
                    f"- Operational share of WS4-mapped area: {coverage['before_operational_share_of_mapped']:.4f} "
                    f"before -> {coverage['operational_share_of_mapped']:.4f} after."
                ),
                (
                    f"- Modelled (operational + review + excluded) share: "
                    f"{coverage['before_modelled_share_of_mapped']:.4f} before -> "
                    f"{coverage['modelled_share_of_mapped']:.4f} after."
                ),
                (
                    f"- Operational share of the full national WS4 area: "
                    f"{coverage['before_operational_share_of_national']:.4f} before -> "
                    f"{coverage['operational_share_of_national']:.4f} after."
                ),
                f"- Method: {coverage['method']}.",
                f"- {coverage['note']}",
            ]
        )
    else:
        lines.append(f"_Coverage unavailable: {coverage.get('reason', 'unknown')}._")

    uid = status["uid_1023"]
    lines.extend(["", "## UID 1023 disposition", ""])
    if uid.get("found"):
        lines.append(
            f"- {uid['province']} {uid['tile_id']} {uid['species']} ({uid['group']}): "
            f"**{uid['disposition']}** / `{uid['reason_code']}`; calibration "
            f"`{uid['calibration']}`; local points {uid['local_n']}, local bins "
            f"{uid['local_bins']}, donor points {uid['donor_n']}."
        )
        lines.append(
            "- The F3 tile has zero PICE.MAR (SB) PSP points. No group-level spruce or "
            "fir anchor is applied across that species gap."
        )
    else:
        lines.append("- UID 1023 not present in the calibration table.")

    remaining = status["after"]["reasons"]
    lines.extend(
        [
            "",
            "## Remaining gaps",
            "",
            "### No model",
            "",
            _md_table(
                [{"reason": key, "curves": value} for key, value in remaining["no_model"].items()],
                ["reason", "curves"],
            ),
            "",
            "### Review required",
            "",
            _md_table(
                [{"reason": key, "curves": value} for key, value in remaining["review"].items()],
                ["reason", "curves"],
            ),
            "",
            "### Excluded",
            "",
            _md_table(
                [{"reason": key, "curves": value} for key, value in remaining["exclusion"].items()],
                ["reason", "curves"],
            ),
            "",
            "### Remaining no-model/review strata",
            "",
            _md_table(
                status["remaining"][:80],
                ["disposition", "province", "domain", "group", "reason_code", "curves"],
            ),
            "",
            "The full per-curve list is in `local_calibration_curves.csv`.",
            "",
            "## Honest limits",
            "",
            (
                "- Local fits are empirical cross-sections; they are not a managed AAC, a "
                "production yield, or a policy claim."
            ),
            (
                "- A local fit is in-sample against the bins used to fit it. The independent "
                "evidence is the donor/local-level comparison and the BEC/species match, not "
                "the local-fit residual alone."
            ),
            (
                "- BC uses leading-species total age; QC PEP age is dominant-tree age at core "
                "height. The QC local fits therefore inherit the existing QC age-convention "
                "caveat and are kept behind the same strict gate."
            ),
            (
                "- Where local species/BEC points are absent, the curve stays `no_model` or "
                "`review_required`; coverage is not inflated by applying a group anchor across "
                "a species or BEC boundary."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _json_safe(value: Any) -> Any:
    """Convert numpy scalars and non-finite floats into JSON-safe values."""
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def write_outputs(result: Mapping[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "v2_status_local.json").write_text(
        json.dumps(_json_safe(result["status"]), indent=2, allow_nan=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    result["frame"].to_csv(out_dir / "local_calibration_curves.csv", index=False)
    result["anchors"].to_csv(out_dir / "local_calibration_anchors.csv", index=False)
    result["comparison"].to_csv(out_dir / "local_calibration_fit_comparison.csv", index=False)
    (out_dir / "REPORT.md").write_text(result["report"], encoding="utf-8")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-dir", type=Path, default=DEFAULT_BUNDLE_DIR)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument(
        "--domains",
        type=Path,
        default=None,
        help="legacy domains.json or dedicated tile_bec_dom_bio.json; defaults to the calibration config tile_label_map",
    )
    parser.add_argument("--before-status", type=Path, default=DEFAULT_BEFORE_STATUS)
    parser.add_argument("--ws4-mix", type=Path, default=DEFAULT_WS4_MIX)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--bc-non-psp-dir",
        type=Path,
        default=None,
        help="BC FAIB non-PSP publish_province directory; adds open BC total-volume points",
    )
    parser.add_argument(
        "--qc-pep-full-csv",
        type=Path,
        default=None,
        help="complete QC PEP observation CSV; replaces the 12-per-stratum UI sample",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    extra_points: dict[str, pd.DataFrame] = {}
    if args.bc_non_psp_dir is not None:
        from workflows.national.transform.open_plot_points import load_bc_non_psp_points

        raw_dir = args.bc_non_psp_dir
        if (raw_dir / "publish_province").is_dir():
            raw_dir = raw_dir / "publish_province"
        extra_points["BC"], summary = load_bc_non_psp_points(raw_dir=raw_dir)
        print(f"BC non-PSP points: {summary.as_dict()}")
    if args.qc_pep_full_csv is not None:
        from workflows.national.transform.open_plot_points import (
            load_qc_pep_full_points,
        )

        extra_points["QC"], summary = load_qc_pep_full_points(pep_csv=args.qc_pep_full_csv)
        print(f"QC PEP full points: {summary.as_dict()}")
    result = run_calibration(
        bundle_dir=args.bundle_dir,
        config_path=args.config,
        domains_path=args.domains,
        before_status_path=args.before_status,
        ws4_mix_path=args.ws4_mix,
        extra_points=extra_points or None,
    )
    write_outputs(result, args.out_dir)
    totals = result["status"]["after"]["totals"]
    print(
        "v2 local calibration: "
        + ", ".join(
            f"{key}={totals[key]}"
            for key in (
                "curves",
                "operational",
                "operational_local",
                "operational_donor",
                "review_required",
                "excluded",
                "no_model",
            )
        )
    )
    print(f"wrote {args.out_dir / 'v2_status_local.json'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
