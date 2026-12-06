"""National RSYC v2 prototype: domains, SCANFI levels, and explicit flags.

This module extends the BC/QC v2 core to every natural RSYC curve in the
national library.  It is a **prototype**, not a validated national yield.  The
contract is deliberately fail-closed:

* every curve receives exactly one domain, or the explicit ``unknown``;
* BC/QC curves with a fitted v2 profile keep that profile;
* other curves use an explicit donor shape plus a SCANFI level multiplier;
* a curve without a defensible domain, shape, or level is flagged and emits no
  v2 volume;
* SCANFI-unsupported cells and unknown-ecozone sample rows are counted and
  flagged rather than silently ignored.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from workflows.national.transform import v2
from workflows.national.transform.domains import (
    DOMAIN_UNKNOWN,
    curve_domains,
    domain_counts,
    harmonise_group,
    validate_domain_map,
)

CONFIG_PATH = Path(__file__).with_name("config") / "national_v2.json"
WEIGHTS_PATH = (
    Path(__file__).resolve().parents[3]
    / "data/derived/national/assortments/rsyc_tile_production/tile_ecodistrict_weights.csv"
)
LIBRARY_PATH = (
    Path(__file__).resolve().parents[3]
    / "data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv"
)
CURVE_METADATA_PATH = (
    Path(__file__).resolve().parents[3]
    / "data/derived/national/rsyc_transform_natural_v1/curve_metadata.csv"
)
SAMPLE_PATH = (
    Path(__file__).resolve().parents[4]
    / "tmp/scanfi_national/scanfi_2025_national_sample.csv"
)
OUTPUT_DIR = Path(__file__).resolve().parents[4] / "tmp/rsyc_transform_v2"

AGES = np.arange(1, 251, dtype=float)
MANAGED_MARKERS = ("managed",)
QUALITY_OK = "ok"
QUALITY_THIN = "thin"
QUALITY_SCAFI_UNSUPPORTED = "scafi_unsupported"
QUALITY_NO_LEVEL = "no_level"
QUALITY_NO_DOMAIN = "no_domain"
QUALITY_NO_SHAPE = "no_shape"
QUALITY_CORE_MISSING = "core_profile_missing"

SOURCE_CORE = "v2_core"
SOURCE_TRANSFER = "v2_transfer"
SOURCE_FALLBACK = "v1_fallback"
V1_MAX_AGE = 200

PROTOTYPE_QUALITIES = frozenset(
    {
        QUALITY_OK,
        QUALITY_THIN,
        QUALITY_SCAFI_UNSUPPORTED,
        QUALITY_NO_LEVEL,
        QUALITY_NO_DOMAIN,
        QUALITY_NO_SHAPE,
        QUALITY_CORE_MISSING,
        "ok_donor",
        "managed_quarantined",
        "merchantable_quarantined",
        "source_qc_fail",
    }
)
REGRESSION_SCOPES = frozenset({"province", "ecozone", "domain", "key"})

_EXACT_BIN = re.compile(r"^(\d+)-(\d+)$")


class NationalV2Error(RuntimeError):
    """Raised when national inputs or configuration are not trustworthy."""


# ---------------------------------------------------------------------------
# Configuration and parsing
# ---------------------------------------------------------------------------


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load and structurally validate the national calibration config."""
    if not path.exists():
        raise NationalV2Error(f"national config not found: {path}")
    config = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "min_cell_n",
        "min_age_bins",
        "exact_cell_min_n",
        "exact_cell_min_age_bins",
        "level_scope_order",
        "ok_cell_n",
        "ok_age_bins",
        "mid_age_min",
        "mid_age_max",
        "v100_bin_lower",
        "v100_bin_upper",
        "scafi_support_share_ok",
        "pass_max_md_abs_log_error",
        "pass_max_abs_bias_log",
        "holdout_min_n",
        "passing_domains",
        "curve_species_groups",
        "scanfi_species_groups",
        "shape_donors",
        "core_provinces",
        "transfer_provinces",
        "core_precedence",
        "operational_sources",
        "regression_neutral_mdale_tol",
    }
    missing = required - set(config)
    if missing:
        raise NationalV2Error(f"national config missing keys: {sorted(missing)}")
    if config["min_cell_n"] < 1:
        raise NationalV2Error("min_cell_n must be positive")
    if config["mid_age_min"] > config["mid_age_max"]:
        raise NationalV2Error("mid-age range is inverted")
    core = frozenset(str(value) for value in config["core_provinces"])
    transfer = frozenset(str(value) for value in config["transfer_provinces"])
    if not core or not transfer:
        raise NationalV2Error("core and transfer province sets must be non-empty")
    if core & transfer:
        raise NationalV2Error(
            f"provinces cannot be both core and transfer: {sorted(core & transfer)}"
        )
    if set(config["operational_sources"]) != {
        SOURCE_CORE,
        SOURCE_TRANSFER,
        SOURCE_FALLBACK,
    }:
        raise NationalV2Error(
            "operational_sources must be exactly "
            f"{[SOURCE_CORE, SOURCE_TRANSFER, SOURCE_FALLBACK]}"
        )
    if config["core_precedence"] != "fitted_core_over_scafi":
        raise NationalV2Error(
            "core_precedence must be 'fitted_core_over_scafi'; "
            "a SCANFI level may never override a fitted BC/QC core profile"
        )
    return config


def _provinces(config: Mapping[str, Any], key: str) -> frozenset[str]:
    return frozenset(str(value) for value in config[key])


def is_core_province(province: str, config: Mapping[str, Any]) -> bool:
    """Return True when ``province`` is served by the validated v2 core."""
    return str(province) in _provinces(config, "core_provinces")


def is_core_key(
    province: str,
    domain: str,
    group: str,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: Mapping[str, Any],
) -> bool:
    """Return True only for a fitted BC/QC core domain x group profile."""
    if not is_core_province(province, config):
        return False
    profiles = models.get((str(province), str(domain), str(group)))
    return bool(profiles and "potential" in profiles)


def _core_profile(
    province: str,
    domain: str,
    group: str,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: Mapping[str, Any],
) -> v2.RatioProfile | None:
    if not is_core_key(province, domain, group, models, config):
        return None
    return models[(str(province), str(domain), str(group))]["potential"]


def core_key_mask(
    frame: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: Mapping[str, Any],
) -> np.ndarray:
    """Boolean mask for rows whose province/domain/group has a core profile."""
    provinces = frame["province"].astype(str).tolist()
    domains = frame["domain"].astype(str).tolist()
    groups = frame["group"].astype(str).tolist()
    return np.asarray(
        [
            is_core_key(province, domain, group, models, config)
            for province, domain, group in zip(provinces, domains, groups)
        ],
        dtype=bool,
    )


def _parse_flags(value: Any) -> frozenset[str]:
    return frozenset(
        part.strip() for part in str(value or "").split(";") if part.strip()
    )


def _unsupported_reason(flags: frozenset[str]) -> str:
    for flag in sorted(flags):
        if flag.startswith("unsupported_model"):
            return flag
    return ""


def _age_bounds(frame: pd.DataFrame) -> pd.DataFrame:
    parsed = frame["age_bin"].astype(str).str.extract(_EXACT_BIN)
    if parsed.isna().any(axis=None):
        bad = frame.loc[parsed.isna().any(axis=1), "age_bin"].unique()
        raise NationalV2Error(f"malformed age_bin values: {bad[:5].tolist()}")
    frame = frame.copy()
    frame["age_bin_lower"] = parsed[0].astype(int)
    frame["age_bin_upper"] = parsed[1].astype(int)
    frame["age_mid"] = (frame["age_bin_lower"] + frame["age_bin_upper"]) / 2.0
    if (frame["age_bin_upper"] <= frame["age_bin_lower"]).any():
        raise NationalV2Error("age_bin upper bound must exceed lower bound")
    return frame


def age_bin_label_for_age(age: int) -> str:
    """Return the SCANFI 10-year bin label for ages 1-250."""
    value = int(age)
    if not 1 <= value <= 250:
        raise NationalV2Error(f"age outside 1-250: {age}")
    lower = ((value - 1) // 10) * 10 + 1
    upper = min(lower + 9, 250)
    return f"{lower}-{upper}"


def load_scanfi_sample(
    path: Path = SAMPLE_PATH, config: dict[str, Any] | None = None
) -> pd.DataFrame:
    """Parse the national SCANFI sample, preserving every exclusion reason."""
    config = config or load_config()
    if not path.exists():
        raise NationalV2Error(f"SCANFI national sample not found: {path}")
    frame = pd.read_csv(path, low_memory=False)
    required = {
        "province",
        "ecozone",
        "tile_id",
        "age",
        "age_bin",
        "biomass_t_ha",
        "species_top",
        "vol_merch",
        "vol_total",
        "flags",
    }
    missing = required - set(frame.columns)
    if missing:
        raise NationalV2Error(f"SCANFI sample missing columns: {sorted(missing)}")
    frame = frame.copy()
    frame["flags_set"] = frame["flags"].map(_parse_flags)
    frame["inverted"] = frame["flags_set"].map(
        lambda flags: "ok" in flags and "non_converged" not in flags
    )
    frame["unsupported"] = frame["flags_set"].map(
        lambda flags: any(flag.startswith("unsupported_model") for flag in flags)
    )
    frame["unknown_ecozone"] = frame["ecozone"].astype(str).eq("unknown")
    frame["non_converged"] = frame["flags_set"].map(
        lambda flags: "non_converged" in flags
    )
    frame["mixed_stand"] = frame["flags_set"].map(
        lambda flags: "mixed_stand" in flags
    )
    frame["donor"] = frame["flags_set"].map(
        lambda flags: any(flag.startswith("donor_model:") for flag in flags)
    )
    frame["donor_flag"] = frame["flags_set"].map(
        lambda flags: next(
            (flag for flag in sorted(flags) if flag.startswith("donor_model:")),
            "",
        )
    )
    frame["unsupported_reason"] = frame["flags_set"].map(_unsupported_reason)
    native_map = {
        str(key): str(value)
        for key, value in config["scanfi_species_groups"].items()
    }
    frame["group_native"] = frame["species_top"].astype(str).map(native_map)
    frame["group_known"] = frame["group_native"].notna()
    frame["group_native"] = frame["group_native"].fillna("unknown")
    frame["group"] = frame["group_native"].map(harmonise_group)
    frame = _age_bounds(frame)
    frame["tile_id"] = frame["tile_id"].astype(str)
    frame["province"] = frame["province"].astype(str)
    frame["ecozone"] = frame["ecozone"].astype(str)
    return frame.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tile ecology and curves
# ---------------------------------------------------------------------------


def load_tile_ecology(
    weights_path: Path = WEIGHTS_PATH,
    sample: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build a deterministic tile -> dominant ecozone/ecoprovince map.

    Dominance is the largest summed intersection area in the RSYC ecostrat
    weights.  Ties are broken by ecozone name and then ecoprovince name.  The
    SCANFI sample is an optional independent cross-check; it never overrides
    the ecostrat result.
    """
    if not weights_path.exists():
        raise NationalV2Error(f"tile ecology weights not found: {weights_path}")
    frame = pd.read_csv(weights_path)
    required = {"tile_id", "ecozone", "ecoprovince", "intersection_area_ha"}
    missing = required - set(frame.columns)
    if missing:
        raise NationalV2Error(f"tile weights missing columns: {sorted(missing)}")
    frame = frame.copy()
    frame["tile_id"] = frame["tile_id"].astype(str)
    frame["intersection_area_ha"] = pd.to_numeric(
        frame["intersection_area_ha"], errors="coerce"
    ).fillna(0.0)
    frame = frame[frame["intersection_area_ha"] > 0].copy()
    if frame.empty:
        raise NationalV2Error("tile weights contain no positive intersection area")
    totals = (
        frame.groupby("tile_id", as_index=False)["intersection_area_ha"]
        .sum()
        .rename(columns={"intersection_area_ha": "tile_area_sum_ha"})
    )
    grouped = (
        frame.groupby(["tile_id", "ecozone", "ecoprovince"], as_index=False)[
            "intersection_area_ha"
        ]
        .sum()
        .sort_values(
            ["tile_id", "intersection_area_ha", "ecozone", "ecoprovince"],
            ascending=[True, False, True, True],
        )
        .drop_duplicates("tile_id", keep="first")
        .rename(
            columns={
                "ecozone": "tile_ecozone",
                "ecoprovince": "tile_ecoprovince",
                "intersection_area_ha": "dominant_area_ha",
            }
        )
    )
    grouped = grouped.merge(totals, on="tile_id", how="left")
    grouped["dominant_share"] = (
        grouped["dominant_area_ha"] / grouped["tile_area_sum_ha"].replace(0, np.nan)
    )
    if sample is not None:
        valid = sample[
            sample["ecozone"].notna() & sample["ecozone"].astype(str).ne("unknown")
        ].copy()
        sample_dominant = (
            valid.groupby(["tile_id", "ecozone"], as_index=False)
            .size()
            .rename(columns={"ecozone": "sample_ecozone", "size": "sample_rows"})
            .sort_values(
                ["tile_id", "sample_rows", "sample_ecozone"],
                ascending=[True, False, True],
            )
            .drop_duplicates("tile_id", keep="first")
        )
        grouped = grouped.merge(sample_dominant, on="tile_id", how="left")
        grouped["sample_agrees"] = (
            grouped["tile_ecozone"].astype(str)
            == grouped["sample_ecozone"].astype(str)
        )
    else:
        grouped["sample_ecozone"] = pd.NA
        grouped["sample_rows"] = 0
        grouped["sample_agrees"] = False
    return grouped.reset_index(drop=True)


def attach_tile_ecology(
    frame: pd.DataFrame, tile_ecology: pd.DataFrame
) -> pd.DataFrame:
    """Merge tile ecology onto a curve or sample table without a BC default."""
    frame = frame.copy()
    frame["tile_id"] = frame["tile_id"].astype(str)
    ecology = tile_ecology[
        [
            "tile_id",
            "tile_ecozone",
            "tile_ecoprovince",
            "dominant_share",
            "sample_ecozone",
            "sample_agrees",
        ]
    ].copy()
    merged = frame.merge(ecology, on="tile_id", how="left")
    merged["tile_ecology_missing"] = merged["tile_ecozone"].isna()
    merged["tile_ecozone"] = merged["tile_ecozone"].fillna(DOMAIN_UNKNOWN)
    merged["tile_ecoprovince"] = merged["tile_ecoprovince"].fillna(DOMAIN_UNKNOWN)
    return merged


def attach_sample_domains(
    sample: pd.DataFrame, tile_ecology: pd.DataFrame
) -> pd.DataFrame:
    """Assign each SCANFI row a domain from its own ecozone and tile labels."""
    frame = attach_tile_ecology(sample, tile_ecology)
    # The sample ecozone is the pixel label; the tile ecology supplies the
    # ecoprovince fallback and the comparable tile map.
    frame["tile_ecoprovince"] = frame["tile_ecoprovince"].fillna(DOMAIN_UNKNOWN)
    frame["tile_ecozone"] = frame["ecozone"].astype(str)
    frame["species_group"] = frame["group_native"]
    frame["domain"] = curve_domains(
        frame,
        species_col="species_top",
        group_col="species_group",
        bec_col=None,
        dom_bio_col=None,
        ecozone_col="tile_ecozone",
        ecoprovince_col="tile_ecoprovince",
    )
    validate_domain_map(frame, "domain")
    return frame


def prepare_curves(
    library: pd.DataFrame,
    tile_ecology: pd.DataFrame,
    config: dict[str, Any],
    curve_metadata: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Attach ecology, species group, domain, and source QC to raw RSYC curves."""
    required = {
        "tile_id",
        "province",
        "species",
        "model_id",
        "b1",
        "b2",
        "b3",
        "b4",
    }
    missing = required - set(library.columns)
    if missing:
        raise NationalV2Error(f"RSYC library missing columns: {sorted(missing)}")
    frame = attach_tile_ecology(library, tile_ecology)
    if "curve_uid" not in frame.columns:
        frame["curve_uid"] = np.arange(len(frame), dtype=int)
    if "basis" in frame.columns:
        frame["basis"] = frame["basis"].fillna("total").astype(str)
    else:
        frame["basis"] = "total"
    if "status" in frame.columns:
        frame["usable"] = frame["status"].astype(str).eq("ok")
    elif "usable" in frame.columns:
        frame["usable"] = frame["usable"].fillna(False).astype(bool)
    else:
        frame["usable"] = True
    if curve_metadata is not None:
        side = curve_metadata[
            ["curve_uid", "transform_style", "qc_status", "usable"]
        ].copy()
        side = side.rename(columns={"usable": "metadata_usable"})
        frame = frame.merge(side, on="curve_uid", how="left")
        frame["transform_style"] = frame["transform_style"].fillna("rsyc_raw")
        frame["usable"] = frame["usable"] & frame["metadata_usable"].fillna(True)
    else:
        frame["transform_style"] = "rsyc_raw"
    frame["managed"] = frame["transform_style"].astype(str).str.lower().map(
        lambda value: any(marker in value for marker in MANAGED_MARKERS)
    )
    species_map = {
        str(key): str(value)
        for key, value in config["curve_species_groups"].items()
    }
    frame["species"] = frame["species"].astype(str)
    frame["species_group_native"] = frame["species"].map(species_map)
    frame["species_group_known"] = frame["species_group_native"].notna()
    frame["species_group_native"] = frame["species_group_native"].fillna("unknown")
    frame["group"] = frame["species_group_native"].map(harmonise_group)
    frame["species_group"] = frame["species_group_native"]
    frame["domain"] = curve_domains(
        frame,
        species_col="species",
        group_col="species_group",
        bec_col="bec_zone",
        dom_bio_col="dom_bio",
        ecozone_col="tile_ecozone",
        ecoprovince_col="tile_ecoprovince",
    )
    validate_domain_map(frame, "domain")
    return frame.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Raw RSYC reference tables
# ---------------------------------------------------------------------------


def _curve_matrix(
    curves: pd.DataFrame, ages: np.ndarray | Sequence[float]
) -> np.ndarray:
    values = np.asarray(ages, dtype=float)
    return np.vstack(
        [
            v2.raw_volume(
                float(row.b1), float(row.b2), float(row.b3), float(row.b4), values
            )
            for row in curves.itertuples(index=False)
        ]
    )


def raw_reference_at_ages(
    curves: pd.DataFrame,
    ages: np.ndarray | Sequence[float] = AGES,
    key_columns: Sequence[str] = ("tile_id", "group"),
) -> pd.DataFrame:
    """Median raw RSYC volume by key and exact age, without filling gaps."""
    values = np.asarray(ages, dtype=float)
    if curves.empty:
        raise NationalV2Error("cannot build a raw reference from no curves")
    matrix = _curve_matrix(curves, values)
    keys = curves[list(key_columns)].reset_index(drop=True)
    frames: list[pd.DataFrame] = []
    for key, positions in keys.groupby(list(key_columns), sort=True).groups.items():
        key_tuple = key if isinstance(key, tuple) else (key,)
        indices = np.asarray(list(positions), dtype=int)
        median = np.median(matrix[indices], axis=0)
        payload = {name: value for name, value in zip(key_columns, key_tuple)}
        payload["age"] = values
        payload["volume_raw"] = median
        frames.append(pd.DataFrame(payload))
    return pd.concat(frames, ignore_index=True)


def raw_reference_at_age_bins(
    curves: pd.DataFrame,
    age_bins: pd.DataFrame,
    key_columns: Sequence[str] = ("province", "domain", "group"),
) -> pd.DataFrame:
    """Median raw RSYC volume by key and 10-year age bin midpoint."""
    if curves.empty:
        raise NationalV2Error("cannot build a raw reference from no curves")
    bins = age_bins[["age_bin", "age_mid"]].drop_duplicates().sort_values("age_mid")
    matrix = _curve_matrix(curves, bins["age_mid"].to_numpy(dtype=float))
    keys = curves[list(key_columns)].reset_index(drop=True)
    frames: list[pd.DataFrame] = []
    for key, positions in keys.groupby(list(key_columns), sort=True).groups.items():
        key_tuple = key if isinstance(key, tuple) else (key,)
        indices = np.asarray(list(positions), dtype=int)
        median = np.median(matrix[indices], axis=0)
        payload = {name: value for name, value in zip(key_columns, key_tuple)}
        payload["age_bin"] = bins["age_bin"].to_numpy()
        payload["age_mid"] = bins["age_mid"].to_numpy()
        payload["volume_raw"] = median
        payload["raw_curves"] = len(indices)
        payload["raw_tiles"] = int(
            curves.iloc[indices]["tile_id"].nunique()
        )
        frames.append(pd.DataFrame(payload))
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Shape donors and level calibration
# ---------------------------------------------------------------------------


def _parse_donor_key(value: str) -> tuple[str, str, str]:
    parts = str(value).split("|")
    if len(parts) != 3:
        raise NationalV2Error(f"bad shape donor key: {value!r}")
    return parts[0], parts[1], parts[2]


def shape_for_key(
    province: str,
    domain: str,
    group: str,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Return the fitted or explicit donor shape for one curve key.

    A fitted BC/QC core profile always wins.  Otherwise the config must name
    a donor; there is no provincial or generic default.  Transfer provinces
    never reach their own key because only BC/QC have fitted core profiles.
    """
    own_key = (str(province), str(domain), str(group))
    if is_core_key(province, domain, group, models, config):
        profile = _core_profile(province, domain, group, models, config)
        if profile is None:  # pragma: no cover - guarded by is_core_key
            raise NationalV2Error(f"missing core profile for {'|'.join(own_key)}")
        return {
            "profile": profile,
            "shape_source": "fitted_v2",
            "shape_key": "|".join(own_key),
            "shape_donor": "",
            "shape_validation": "pass" if profile.quality_flag != "no_model" else "fail",
            "shape_note": profile.uncertainty,
        }
    donor_value = (
        config.get("shape_donors", {}).get(str(domain), {}).get(str(group))
    )
    if not donor_value:
        return None
    donor_key = _parse_donor_key(str(donor_value))
    if donor_key not in models or "potential" not in models[donor_key]:
        return None
    donor_domain = donor_key[1]
    passing = frozenset(str(value) for value in config["passing_domains"])
    return {
        "profile": models[donor_key]["potential"],
        "shape_source": "donor",
        "shape_key": "|".join(donor_key),
        "shape_donor": "|".join(donor_key),
        "shape_validation": "pass" if donor_domain in passing else "fail",
        "shape_note": "explicit donor shape",
    }


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    keep = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    if not keep.any():
        return math.nan
    values = values[keep]
    weights = weights[keep]
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    cutoff = 0.5 * cumulative[-1]
    index = int(np.searchsorted(cumulative, cutoff, side="left"))
    return float(values[min(index, len(values) - 1)])


def _weighted_quantile(
    values: np.ndarray, weights: np.ndarray, quantile: float
) -> float:
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    keep = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    if not keep.any():
        return math.nan
    values = values[keep]
    weights = weights[keep]
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    cutoff = quantile * cumulative[-1]
    index = int(np.searchsorted(cumulative, cutoff, side="left"))
    return float(values[min(index, len(values) - 1)])


def _weighted_sigma(values: np.ndarray, weights: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    keep = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    if not keep.any():
        return math.nan
    values = values[keep]
    weights = weights[keep]
    mean = np.average(values, weights=weights)
    return float(np.sqrt(np.average((values - mean) ** 2, weights=weights)))


def build_exact_cells(sample: pd.DataFrame) -> pd.DataFrame:
    """Count every province x ecozone x group x age cell, including exclusions."""
    frame = sample.copy()
    frame["med_total"] = frame["vol_total"].where(frame["inverted"])
    frame["med_merch"] = frame["vol_merch"].where(frame["inverted"])
    grouped = (
        frame.groupby(
            ["province", "ecozone", "domain", "group", "age_bin"],
            dropna=False,
            as_index=False,
        )
        .agg(
            n_total=("inverted", "size"),
            n_inverted=("inverted", "sum"),
            n_unsupported=("unsupported", "sum"),
            n_unknown_ecozone=("unknown_ecozone", "sum"),
            n_non_converged=("non_converged", "sum"),
            n_mixed_stand=("mixed_stand", "sum"),
            med_total=("med_total", "median"),
            med_merch=("med_merch", "median"),
            q25_total=("med_total", lambda values: values.quantile(0.25)),
            q75_total=("med_total", lambda values: values.quantile(0.75)),
            unsupported_reason=("unsupported_reason", "first"),
        )
        .reset_index(drop=True)
    )
    grouped["group_known"] = grouped["group"].astype(str).ne("unknown")
    grouped["n_ge_20"] = grouped["n_inverted"] >= 20

    def flag(row: pd.Series) -> str:
        if int(row["n_unknown_ecozone"]) > 0:
            return "unknown_ecozone"
        if int(row["n_inverted"]) == 0 and int(row["n_unsupported"]) > 0:
            return QUALITY_SCAFI_UNSUPPORTED
        if int(row["n_inverted"]) == 0 and int(row["n_non_converged"]) > 0:
            return "non_converged"
        if str(row["domain"]) == DOMAIN_UNKNOWN:
            return QUALITY_NO_DOMAIN
        if not bool(row["group_known"]):
            return "group_unknown"
        if int(row["n_inverted"]) < 20:
            return "thin_cell"
        return "ok_cell"

    grouped["quality_flag"] = grouped.apply(flag, axis=1)
    grouped["record_type"] = "exact_cell"
    grouped["n_ge_20_relaxed_note"] = (
        "Exact cells are province x ecozone x group x 10-year age cells. "
        "n>=20 is evaluated directly; cells below 20 are reported and may "
        "fall back to a broader level scope."
    )
    return grouped


def _support_table(sample: pd.DataFrame, keys: Sequence[str]) -> pd.DataFrame:
    grouped = (
        sample.groupby(list(keys), dropna=False, as_index=False)
        .agg(
            n_total=("inverted", "size"),
            n_inverted=("inverted", "sum"),
            n_unsupported=("unsupported", "sum"),
            n_unknown_ecozone=("unknown_ecozone", "sum"),
            n_non_converged=("non_converged", "sum"),
        )
        .reset_index(drop=True)
    )
    grouped["scafi_support_share"] = grouped["n_inverted"] / grouped[
        "n_total"
    ].replace(0, np.nan)
    return grouped


def _scanfi_bin_cells(
    sample: pd.DataFrame,
    keys: Sequence[str],
    config: dict[str, Any],
    curves: pd.DataFrame,
    raw_key_columns: Sequence[str],
) -> pd.DataFrame:
    mid = sample[
        sample["inverted"]
        & ~sample["unknown_ecozone"]
        & sample["domain"].astype(str).ne(DOMAIN_UNKNOWN)
        & sample["group_known"]
        & sample["age_mid"].between(
            float(config["mid_age_min"]), float(config["mid_age_max"])
        )
    ].copy()
    if mid.empty:
        return pd.DataFrame(
            columns=list(keys)
            + [
                "age_bin",
                "age_mid",
                "age_bin_lower",
                "age_bin_upper",
                "n_inverted",
                "med_total",
                "med_merch",
            ]
        )
    cells = (
        mid.groupby(
            list(keys) + ["age_bin", "age_mid", "age_bin_lower", "age_bin_upper"],
            as_index=False,
        )
        .agg(
            n_inverted=("vol_total", "size"),
            med_total=("vol_total", "median"),
            med_merch=("vol_merch", "median"),
        )
        .reset_index(drop=True)
    )
    raw = raw_reference_at_age_bins(
        curves, cells[["age_bin", "age_mid"]], key_columns=raw_key_columns
    )
    cells = cells.merge(raw, on=list(raw_key_columns) + ["age_bin", "age_mid"], how="left")
    return cells


def _attach_shape(
    cells: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
    *,
    province_col: str | None,
) -> pd.DataFrame:
    cells = cells.copy()
    if cells.empty:
        cells["shape_ratio"] = pd.Series(dtype=float)
        cells["shape_source"] = pd.Series(dtype=str)
        cells["shape_key"] = pd.Series(dtype=str)
        cells["shape_donor"] = pd.Series(dtype=str)
        cells["shape_validation"] = pd.Series(dtype=str)
        cells["reference_volume"] = pd.Series(dtype=float)
        cells["ratio_total"] = pd.Series(dtype=float)
        cells["ratio_merch"] = pd.Series(dtype=float)
        cells["log_ratio_total"] = pd.Series(dtype=float)
        return cells
    shape_ratios: list[float] = []
    sources: list[str] = []
    keys: list[str] = []
    donors: list[str] = []
    validations: list[str] = []
    for row in cells.itertuples(index=False):
        province = str(getattr(row, province_col)) if province_col else ""
        shape = shape_for_key(province, str(row.domain), str(row.group), models, config)
        if shape is None:
            shape_ratios.append(math.nan)
            sources.append(QUALITY_NO_SHAPE)
            keys.append("")
            donors.append("")
            validations.append("missing")
            continue
        profile = shape["profile"]
        shape_ratios.append(float(profile.eval_ratio([float(row.age_mid)])[0]))
        sources.append(str(shape["shape_source"]))
        keys.append(str(shape["shape_key"]))
        donors.append(str(shape["shape_donor"]))
        validations.append(str(shape["shape_validation"]))
    cells["shape_ratio"] = shape_ratios
    cells["shape_source"] = sources
    cells["shape_key"] = keys
    cells["shape_donor"] = donors
    cells["shape_validation"] = validations
    cells["reference_volume"] = cells["volume_raw"] * cells["shape_ratio"]
    cells["ratio_total"] = cells["med_total"] / cells["reference_volume"]
    cells["ratio_merch"] = cells["med_merch"] / cells["reference_volume"]
    cells["log_ratio_total"] = np.log(
        cells["ratio_total"].where(cells["ratio_total"] > 0)
    )
    return cells


def _fit_scope(
    cells: pd.DataFrame,
    support: pd.DataFrame,
    keys: Sequence[str],
    scope: str,
    config: dict[str, Any],
    *,
    exact_cell: bool = False,
) -> pd.DataFrame:
    valid = cells[
        np.isfinite(cells["log_ratio_total"].to_numpy(dtype=float))
        & (cells["n_inverted"] > 0)
    ].copy()
    records: list[dict[str, Any]] = []
    support_by_key = {
        tuple(row[key] for key in keys): row
        for _, row in support.iterrows()
    }
    grouped = valid.groupby(list(keys), sort=True) if not valid.empty else None
    seen: set[tuple[Any, ...]] = set()
    if grouped is not None:
        for key, group in grouped:
            key_tuple = key if isinstance(key, tuple) else (key,)
            seen.add(key_tuple)
            weights = group["n_inverted"].to_numpy(dtype=float)
            logs = group["log_ratio_total"].to_numpy(dtype=float)
            support_row = support_by_key.get(key_tuple)
            n_total = int(support_row["n_total"]) if support_row is not None else 0
            n_inverted = int(support_row["n_inverted"]) if support_row is not None else 0
            n_unsupported = (
                int(support_row["n_unsupported"]) if support_row is not None else 0
            )
            n_unknown = (
                int(support_row["n_unknown_ecozone"]) if support_row is not None else 0
            )
            n_nonconverged = (
                int(support_row["n_non_converged"]) if support_row is not None else 0
            )
            support_share = (
                float(support_row["scafi_support_share"])
                if support_row is not None
                else math.nan
            )
            n_rows = int(np.sum(weights))
            n_bins = len(group)
            quality = _level_quality(
                n_rows=n_rows,
                n_bins=n_bins,
                n_inverted=n_inverted,
                support_share=support_share,
                config=config,
                min_bins=1 if exact_cell else None,
                exact_cell=exact_cell,
            )
            v100 = group[
                (group["age_bin_lower"] == int(config["v100_bin_lower"]))
                | (group["age_mid"] >= 91.0) & (group["age_mid"] <= 100.0)
            ]
            multiplier = float(np.exp(_weighted_median(logs, weights)))
            multiplier_lo = float(np.exp(_weighted_quantile(logs, weights, 0.1)))
            multiplier_hi = float(np.exp(_weighted_quantile(logs, weights, 0.9)))
            v100_multiplier = (
                float(
                    np.exp(
                        _weighted_median(
                            np.log(v100["ratio_total"].to_numpy(dtype=float)),
                            v100["n_inverted"].to_numpy(dtype=float),
                        )
                    )
                )
                if not v100.empty
                else math.nan
            )
            if quality in {QUALITY_SCAFI_UNSUPPORTED, QUALITY_NO_LEVEL}:
                multiplier = math.nan
                multiplier_lo = math.nan
                multiplier_hi = math.nan
                v100_multiplier = math.nan
            payload = {name: value for name, value in zip(keys, key_tuple)}
            payload.update(
                {
                    "record_type": "level_multiplier",
                    "level_scope": scope,
                    "level_key": "|".join(str(value) for value in key_tuple),
                    "n_rows": n_rows,
                    "n_bins": n_bins,
                    "n_total": n_total,
                    "n_unsupported": n_unsupported,
                    "n_unknown_ecozone": n_unknown,
                    "n_non_converged": n_nonconverged,
                    "scafi_support_share": support_share,
                    "level_multiplier": multiplier,
                    "level_lo": multiplier_lo,
                    "level_hi": multiplier_hi,
                    "level_sigma_log": _weighted_sigma(logs, weights),
                    "v100_multiplier": v100_multiplier,
                    "v100_n": int(v100["n_inverted"].sum()) if not v100.empty else 0,
                    "age_bin_min": int(group["age_bin_lower"].min()),
                    "age_bin_max": int(group["age_bin_upper"].max()),
                    "quality_flag": quality,
                }
            )
            records.append(payload)
    for key_tuple, support_row in support_by_key.items():
        if key_tuple in seen:
            continue
        n_inverted = int(support_row["n_inverted"])
        n_unsupported = int(support_row["n_unsupported"])
        payload = {name: value for name, value in zip(keys, key_tuple)}
        payload.update(
            {
                "record_type": "level_multiplier",
                "level_scope": scope,
                "level_key": "|".join(str(value) for value in key_tuple),
                "n_rows": 0,
                "n_bins": 0,
                "n_total": int(support_row["n_total"]),
                "n_unsupported": n_unsupported,
                "n_unknown_ecozone": int(support_row["n_unknown_ecozone"]),
                "n_non_converged": int(support_row["n_non_converged"]),
                "scafi_support_share": float(support_row["scafi_support_share"]),
                "level_multiplier": math.nan,
                "level_lo": math.nan,
                "level_hi": math.nan,
                "level_sigma_log": math.nan,
                "v100_multiplier": math.nan,
                "v100_n": 0,
                "age_bin_min": math.nan,
                "age_bin_max": math.nan,
                "quality_flag": (
                    QUALITY_SCAFI_UNSUPPORTED
                    if n_unsupported > 0 and n_inverted == 0
                    else QUALITY_NO_LEVEL
                ),
            }
        )
        records.append(payload)
    return pd.DataFrame(records)


def _level_quality(
    *,
    n_rows: int,
    n_bins: int,
    n_inverted: int,
    support_share: float,
    config: dict[str, Any],
    min_bins: int | None = None,
    exact_cell: bool = False,
) -> str:
    if n_inverted == 0:
        return QUALITY_SCAFI_UNSUPPORTED
    required_n = (
        int(config["exact_cell_min_n"])
        if exact_cell
        else int(config["min_cell_n"])
    )
    required_bins = (
        int(config["exact_cell_min_age_bins"])
        if exact_cell
        else (
            int(config["min_age_bins"]) if min_bins is None else min_bins
        )
    )
    if n_rows < required_n or n_bins < required_bins:
        if math.isfinite(support_share) and support_share < 0.5:
            return QUALITY_SCAFI_UNSUPPORTED
        return QUALITY_NO_LEVEL
    if exact_cell:
        if n_rows >= int(config["ok_cell_n"]) and (
            not math.isfinite(support_share)
            or support_share >= float(config["scafi_support_share_ok"])
        ):
            return QUALITY_OK
        return QUALITY_THIN
    if (
        n_rows >= int(config["ok_cell_n"])
        and n_bins >= int(config["ok_age_bins"])
        and (
            not math.isfinite(support_share)
            or support_share >= float(config["scafi_support_share_ok"])
        )
    ):
        return QUALITY_OK
    return QUALITY_THIN


def fit_level_multipliers(
    sample: pd.DataFrame,
    curves: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit exact-cell, province-domain, and national-domain level multipliers.

    Scope order is province x ecozone x group x 10-year age cell (n>=20),
    then province x domain x group, then national domain x group.  The broad
    scopes keep the historical behaviour; the exact scope is new and is used
    only where the denser sample actually supports it.

    Level fitting is restricted to transfer provinces.  BC/QC are core
    provinces: their curves keep the fitted core profile and neither
    contribute to nor receive a SCANFI level multiplier.
    """
    transfer = _provinces(config, "transfer_provinces")
    fit_sample = sample[sample["province"].astype(str).isin(transfer)].copy()
    if fit_sample.empty:
        raise NationalV2Error(
            "no SCANFI rows in the configured transfer provinces; "
            "refusing to fit a level multiplier from core provinces"
        )
    exact_cells = _scanfi_bin_cells(
        fit_sample,
        keys=["province", "ecozone", "domain", "group"],
        config=config,
        curves=curves,
        raw_key_columns=["province", "domain", "group"],
    )
    exact_cells = _attach_shape(
        exact_cells, models, config, province_col="province"
    )
    province_cells = _scanfi_bin_cells(
        fit_sample,
        keys=["province", "domain", "group"],
        config=config,
        curves=curves,
        raw_key_columns=["province", "domain", "group"],
    )
    province_cells = _attach_shape(
        province_cells, models, config, province_col="province"
    )
    national_cells = _scanfi_bin_cells(
        fit_sample,
        keys=["domain", "group"],
        config=config,
        curves=curves,
        raw_key_columns=["domain", "group"],
    )
    national_cells = _attach_shape(
        national_cells, models, config, province_col=None
    )
    exact_support = _support_table(
        fit_sample, ["province", "ecozone", "domain", "group", "age_bin"]
    )
    province_support = _support_table(
        fit_sample, ["province", "domain", "group"]
    )
    national_support = _support_table(fit_sample, ["domain", "group"])
    exact_fits = _fit_scope(
        exact_cells,
        exact_support,
        ["province", "ecozone", "domain", "group", "age_bin"],
        "exact_cell",
        config,
        exact_cell=True,
    )
    province_fits = _fit_scope(
        province_cells,
        province_support,
        ["province", "domain", "group"],
        "province_domain",
        config,
    )
    national_fits = _fit_scope(
        national_cells,
        national_support,
        ["domain", "group"],
        "national_domain",
        config,
    )
    fits = pd.concat(
        [exact_fits, province_fits, national_fits], ignore_index=True
    )
    return fits, pd.concat(
        [
            exact_cells.assign(level_scope="exact_cell"),
            province_cells.assign(level_scope="province_domain"),
            national_cells.assign(level_scope="national_domain"),
        ],
        ignore_index=True,
    )


def select_levels(
    curves: pd.DataFrame,
    fits: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
) -> pd.DataFrame:
    """Choose one calibration row per curve key, never a silent fallback.

    In core provinces the fitted core profile is the only level source.  A
    BC/QC key without a core profile is recorded as ``core_profile_missing``
    and receives no SCANFI level, even if a national-domain fit exists.
    """
    keys = (
        curves[["province", "domain", "group"]]
        .drop_duplicates()
        .sort_values(["province", "domain", "group"])
        .reset_index(drop=True)
    )
    fits = fits.copy()
    fit_index: dict[tuple[str, str, str, str], Any] = {}
    for row in fits.itertuples(index=False):
        province_value = getattr(row, "province", "")
        province_key = "" if pd.isna(province_value) else str(province_value)
        fit_index[
            (
                str(row.level_scope),
                province_key,
                str(row.domain),
                str(row.group),
            )
        ] = row
    rows: list[dict[str, Any]] = []
    for key in keys.itertuples(index=False):
        province = str(key.province)
        domain = str(key.domain)
        group = str(key.group)
        own = is_core_key(province, domain, group, models, config)
        if is_core_province(province, config):
            if own:
                rows.append(
                    {
                        "province": province,
                        "domain": domain,
                        "group": group,
                        "level_scope": "fitted_v2",
                        "level_key": f"{province}|{domain}|{group}",
                        "level_multiplier": 1.0,
                        "level_lo": 1.0,
                        "level_hi": 1.0,
                        "level_sigma_log": 0.0,
                        "level_n_rows": 0,
                        "level_n_bins": 0,
                        "level_quality": "core",
                        "scafi_support_share": math.nan,
                        "v100_multiplier": math.nan,
                        "applies_to": "check_only",
                    }
                )
            else:
                rows.append(
                    {
                        "province": province,
                        "domain": domain,
                        "group": group,
                        "level_scope": "none",
                        "level_key": "",
                        "level_multiplier": math.nan,
                        "level_lo": math.nan,
                        "level_hi": math.nan,
                        "level_sigma_log": math.nan,
                        "level_n_rows": 0,
                        "level_n_bins": 0,
                        "level_quality": QUALITY_CORE_MISSING,
                        "scafi_support_share": math.nan,
                        "v100_multiplier": math.nan,
                        "applies_to": "excluded_core_province",
                    }
                )
            continue
        chosen: Any = None
        fallback: Any = None
        for scope, row_province in (
            ("province_domain", province),
            ("national_domain", ""),
        ):
            candidate = fit_index.get((scope, row_province, domain, group))
            if candidate is None:
                continue
            if str(candidate.quality_flag) in {QUALITY_OK, QUALITY_THIN}:
                chosen = candidate
                break
            if str(candidate.quality_flag) == QUALITY_SCAFI_UNSUPPORTED:
                fallback = candidate
        if chosen is None:
            chosen = fallback
        if chosen is None:
            rows.append(
                {
                    "province": province,
                    "domain": domain,
                    "group": group,
                    "level_scope": "none",
                    "level_key": "",
                    "level_multiplier": math.nan,
                    "level_lo": math.nan,
                    "level_hi": math.nan,
                    "level_sigma_log": math.nan,
                    "level_n_rows": 0,
                    "level_n_bins": 0,
                    "level_quality": QUALITY_NO_LEVEL,
                    "scafi_support_share": math.nan,
                    "v100_multiplier": math.nan,
                    "applies_to": "check_only" if own else "applied",
                }
            )
            continue
        rows.append(
            {
                "province": province,
                "domain": domain,
                "group": group,
                "level_scope": str(chosen.level_scope),
                "level_key": str(chosen.level_key),
                "level_multiplier": float(chosen.level_multiplier),
                "level_lo": float(chosen.level_lo),
                "level_hi": float(chosen.level_hi),
                "level_sigma_log": float(chosen.level_sigma_log),
                "level_n_rows": int(chosen.n_rows),
                "level_n_bins": int(chosen.n_bins),
                "level_quality": str(chosen.quality_flag),
                "scafi_support_share": float(chosen.scafi_support_share),
                "v100_multiplier": float(chosen.v100_multiplier),
                "applies_to": "check_only" if own else "applied",
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Prototype application
# ---------------------------------------------------------------------------


def _check_flag(level: Mapping[str, Any]) -> str:
    multiplier = level.get("level_multiplier", math.nan)
    lo = level.get("level_lo", math.nan)
    hi = level.get("level_hi", math.nan)
    quality = str(level.get("level_quality", QUALITY_NO_LEVEL))
    if quality == QUALITY_NO_LEVEL or not np.isfinite(float(multiplier)):
        return "unavailable"
    if quality == QUALITY_SCAFI_UNSUPPORTED:
        return "unsupported"
    if np.isfinite(float(lo)) and np.isfinite(float(hi)) and float(lo) <= 1.0 <= float(hi):
        return "pass"
    return "warn"


def apply_national_v2(
    curves: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    levels: pd.DataFrame,
    config: dict[str, Any],
    ages: np.ndarray | Sequence[float] = AGES,
    exact_levels: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply one explicit shape and level to every natural RSYC curve.

    ``levels`` supplies the scalar province-domain / national-domain fallback.
    ``exact_levels`` optionally supplies passing province x ecozone x group x
    10-year age cells; those override the scalar fallback for the age bins
    where they exist.  Mixing exact and fallback bins is reported explicitly.
    """
    age_values = np.asarray(ages, dtype=float)
    level_index = {
        (str(row.province), str(row.domain), str(row.group)): row
        for row in levels.itertuples(index=False)
    }
    exact_index: dict[tuple[str, str, str, str, str], Any] = {}
    if exact_levels is not None and not exact_levels.empty:
        for row in exact_levels.itertuples(index=False):
            if str(getattr(row, "level_scope", "")) != "exact_cell":
                continue
            if str(getattr(row, "quality_flag", "")) not in {
                QUALITY_OK,
                QUALITY_THIN,
            }:
                continue
            multiplier = float(getattr(row, "level_multiplier", math.nan))
            if not math.isfinite(multiplier) or multiplier <= 0.0:
                continue
            exact_index[
                (
                    str(row.province),
                    str(row.ecozone),
                    str(row.domain),
                    str(row.group),
                    str(row.age_bin),
                )
            ] = row
    age_bin_labels = [age_bin_label_for_age(int(age)) for age in age_values]
    metadata_rows: list[dict[str, Any]] = []
    curve_frames: list[pd.DataFrame] = []
    for row in curves.itertuples(index=False):
        base: dict[str, Any] = {
            "curve_uid": int(row.curve_uid),
            "model_id": str(row.model_id),
            "tile_id": str(row.tile_id),
            "province": str(row.province),
            "species": str(row.species),
            "species_group": str(row.group),
            "group": str(row.group),
            "domain": str(row.domain),
            "tile_ecozone": str(getattr(row, "tile_ecozone", "") or ""),
            "tile_ecoprovince": str(getattr(row, "tile_ecoprovince", "") or ""),
            "shape_source": "",
            "shape_key": "",
            "shape_donor": "",
            "shape_validation": "",
            "level_scope": "",
            "level_key": "",
            "level_multiplier": math.nan,
            "level_lo": math.nan,
            "level_hi": math.nan,
            "level_sigma_log": math.nan,
            "level_n_rows": 0,
            "level_n_bins": 0,
            "level_quality": "",
            "level_multiplier_min": math.nan,
            "level_multiplier_max": math.nan,
            "exact_cell_ages": 0,
            "exact_cell_bins": 0,
            "exact_cell_n_rows": 0,
            "scafi_support_share": math.nan,
            "scafi_check_ratio": math.nan,
            "scafi_check_flag": "unavailable",
            "age_min": math.nan,
            "age_max": math.nan,
            "output_age_min": int(age_values.min()),
            "output_age_max": int(age_values.max()),
            "quality_flag": "",
            "uncertainty": "",
            "notes": "",
        }
        if str(row.basis) != "total":
            base["quality_flag"] = "merchantable_quarantined"
            metadata_rows.append(base)
            continue
        if bool(row.managed):
            base["quality_flag"] = "managed_quarantined"
            metadata_rows.append(base)
            continue
        if not bool(row.usable):
            base["quality_flag"] = "source_qc_fail"
            metadata_rows.append(base)
            continue
        if str(row.domain) == DOMAIN_UNKNOWN:
            base["quality_flag"] = QUALITY_NO_DOMAIN
            base["notes"] = "no deterministic domain match"
            metadata_rows.append(base)
            continue
        if not bool(row.species_group_known):
            base["quality_flag"] = QUALITY_NO_SHAPE
            base["notes"] = f"unmapped species label {row.species!r}"
            metadata_rows.append(base)
            continue
        shape = shape_for_key(
            str(row.province), str(row.domain), str(row.group), models, config
        )
        if shape is None:
            base["quality_flag"] = QUALITY_NO_SHAPE
            base["notes"] = "no fitted profile and no configured donor shape"
            metadata_rows.append(base)
            continue
        if (
            is_core_province(str(row.province), config)
            and str(shape["shape_source"]) != "fitted_v2"
        ):
            base["shape_source"] = str(shape["shape_source"])
            base["shape_key"] = str(shape["shape_key"])
            base["shape_donor"] = str(shape["shape_donor"])
            base["quality_flag"] = QUALITY_CORE_MISSING
            base["notes"] = (
                "BC/QC core profile unavailable for this domain x group; "
                "SCANFI transfer levels are not applied in core provinces"
            )
            metadata_rows.append(base)
            continue
        level = level_index.get((str(row.province), str(row.domain), str(row.group)))
        profile = shape["profile"]
        base.update(
            {
                "shape_source": str(shape["shape_source"]),
                "shape_key": str(shape["shape_key"]),
                "shape_donor": str(shape["shape_donor"]),
                "shape_validation": str(shape["shape_validation"]),
                "age_min": int(profile.age_min),
                "age_max": int(profile.age_max),
            }
        )
        if level is not None:
            base.update(
                {
                    "level_scope": str(level.level_scope),
                    "level_key": str(level.level_key),
                    "level_multiplier": float(level.level_multiplier),
                    "level_lo": float(level.level_lo),
                    "level_hi": float(level.level_hi),
                    "level_sigma_log": float(level.level_sigma_log),
                    "level_n_rows": int(level.level_n_rows),
                    "level_n_bins": int(level.level_n_bins),
                    "level_quality": str(level.level_quality),
                    "scafi_support_share": float(level.scafi_support_share),
                }
            )
        exact_multipliers = np.full(len(age_values), math.nan, dtype=float)
        exact_rows: dict[str, Any] = {}
        curve_ecozone = str(getattr(row, "tile_ecozone", "") or "")
        for position, label in enumerate(age_bin_labels):
            candidate = exact_index.get(
                (
                    str(row.province),
                    curve_ecozone,
                    str(row.domain),
                    str(row.group),
                    str(label),
                )
            )
            if candidate is not None:
                exact_multipliers[position] = float(candidate.level_multiplier)
                exact_rows[str(label)] = candidate
        exact_bins = int(np.isfinite(exact_multipliers).sum())
        exact_cell_bins = {
            label
            for position, label in enumerate(age_bin_labels)
            if np.isfinite(exact_multipliers[position])
        }
        base["exact_cell_ages"] = exact_bins
        base["exact_cell_bins"] = len(exact_cell_bins)
        base["exact_cell_n_rows"] = int(
            sum(int(getattr(candidate, "n_rows", 0)) for candidate in exact_rows.values())
        )
        if exact_bins:
            base["level_multiplier_min"] = float(np.nanmin(exact_multipliers))
            base["level_multiplier_max"] = float(np.nanmax(exact_multipliers))
        if shape["shape_source"] == "fitted_v2":
            profile_quality = str(profile.quality_flag)
            quality = QUALITY_OK if profile_quality in {"ok", "ok_donor"} else QUALITY_THIN
            base["quality_flag"] = quality
            base["level_multiplier"] = 1.0
            base["level_lo"] = 1.0
            base["level_hi"] = 1.0
            base["level_sigma_log"] = 0.0
            base["level_scope"] = "fitted_v2"
            base["level_key"] = str(shape["shape_key"])
            base["level_quality"] = profile_quality
            base["exact_cell_ages"] = 0
            base["exact_cell_bins"] = 0
            base["exact_cell_n_rows"] = 0
            base["uncertainty"] = str(profile.uncertainty)
            base["scafi_check_ratio"] = (
                float(level.level_multiplier) if level is not None else math.nan
            )
            base["scafi_check_flag"] = (
                _check_flag(
                    {
                        "level_multiplier": level.level_multiplier,
                        "level_lo": level.level_lo,
                        "level_hi": level.level_hi,
                        "level_quality": level.level_quality,
                    }
                )
                if level is not None
                else "unavailable"
            )
            if base["scafi_check_flag"] == "warn":
                base["quality_flag"] = QUALITY_THIN
                base["notes"] = "SCANFI V100/mid-age check outside fitted band"
            else:
                base["notes"] = "fitted BC/QC v2 ratio retained; SCANFI is a check"
        else:
            scalar_available = (
                level is not None
                and str(level.level_quality) in {QUALITY_OK, QUALITY_THIN}
                and np.isfinite(float(level.level_multiplier))
            )
            exact_complete = exact_bins == len(age_values)
            if level is None and not exact_complete:
                base["quality_flag"] = QUALITY_NO_LEVEL
                base["notes"] = "no SCANFI level cell for this key"
            elif (
                not exact_complete
                and str(level.level_quality) == QUALITY_SCAFI_UNSUPPORTED
            ):
                base["quality_flag"] = QUALITY_SCAFI_UNSUPPORTED
                base["notes"] = "SCANFI v2b inversion unsupported for this key"
            elif (
                not exact_complete
                and str(level.level_quality) == QUALITY_NO_LEVEL
            ):
                base["quality_flag"] = QUALITY_NO_LEVEL
                base["notes"] = "no SCANFI level cell with n>=20 and >=2 age bins"
            elif not exact_complete and not scalar_available:
                base["quality_flag"] = QUALITY_NO_LEVEL
                base["notes"] = "non-finite SCANFI level multiplier"
            else:
                base["quality_flag"] = QUALITY_THIN
                if exact_bins and exact_bins < len(age_values):
                    base["level_scope"] = (
                        f"exact_cell+{base['level_scope']}"
                        if base["level_scope"]
                        else "exact_cell+fallback"
                    )
                    base["notes"] = (
                        "donor shape is a proxy; exact 10-year cells override "
                        f"the scalar fallback in {exact_bins}/{len(age_values)} "
                        "ages"
                    )
                elif exact_complete:
                    base["level_scope"] = "exact_cell"
                    base["level_key"] = (
                        f"{row.province}|{curve_ecozone}|{row.domain}|"
                        f"{row.group}|all-bins"
                    )
                    base["level_quality"] = QUALITY_OK
                    base["level_multiplier"] = float(
                        np.median(exact_multipliers)
                    )
                    base["level_lo"] = float(np.nanmin(exact_multipliers))
                    base["level_hi"] = float(np.nanmax(exact_multipliers))
                    base["level_sigma_log"] = float(
                        np.std(np.log(exact_multipliers))
                    )
                    base["notes"] = (
                        "donor shape is a proxy; every age uses an exact "
                        "province x ecozone x group x 10-year cell"
                    )
                else:
                    base["notes"] = (
                        "donor shape is a proxy; SCANFI level calibrated at "
                        f"{level.level_scope}"
                    )
                base["uncertainty"] = (
                    "donor_shape+scafi_level; "
                    f"level log sigma={float(base['level_sigma_log']):.3f}"
                    if np.isfinite(float(base["level_sigma_log"]))
                    else "donor_shape+scafi_level"
                )
        if base["quality_flag"] not in {QUALITY_OK, QUALITY_THIN}:
            metadata_rows.append(base)
            continue
        ratio = profile.eval_ratio(age_values)
        raw = v2.raw_volume(
            float(row.b1),
            float(row.b2),
            float(row.b3),
            float(row.b4),
            age_values,
        )
        level_multiplier = (
            np.ones(len(age_values), dtype=float)
            if shape["shape_source"] == "fitted_v2"
            else np.where(
                np.isfinite(exact_multipliers),
                exact_multipliers,
                float(base["level_multiplier"]),
            )
        )
        level_is_exact = (
            np.zeros(len(age_values), dtype=bool)
            if shape["shape_source"] == "fitted_v2"
            else np.isfinite(exact_multipliers)
        )
        band_lo, band_hi = profile.eval_band(age_values)
        extrapolated = profile.extrapolation_mask(age_values)
        volume_v2 = raw * ratio * level_multiplier
        metadata_rows.append(base)
        curve_frames.append(
            pd.DataFrame(
                {
                    "curve_uid": int(row.curve_uid),
                    "model_id": str(row.model_id),
                    "tile_id": str(row.tile_id),
                    "province": str(row.province),
                    "species": str(row.species),
                    "group": str(row.group),
                    "domain": str(row.domain),
                    "shape_source": str(shape["shape_source"]),
                    "shape_key": str(shape["shape_key"]),
                    "level_scope": str(base["level_scope"]),
                    "level_multiplier": level_multiplier,
                    "level_is_exact": level_is_exact,
                    "quality_flag": str(base["quality_flag"]),
                    "age": age_values.astype(int),
                    "volume_raw": raw,
                    "shape_ratio": ratio,
                    "ratio_lo": band_lo * level_multiplier,
                    "ratio_hi": band_hi * level_multiplier,
                    "volume_v2": volume_v2,
                    "extrapolated": extrapolated,
                }
            )
        )
    metadata = pd.DataFrame(metadata_rows)
    curves_out = (
        pd.concat(curve_frames, ignore_index=True)
        if curve_frames
        else pd.DataFrame(
            columns=[
                "curve_uid",
                "model_id",
                "tile_id",
                "province",
                "species",
                "group",
                "domain",
                "shape_source",
                "shape_key",
                "level_scope",
                "level_multiplier",
                "quality_flag",
                "age",
                "volume_raw",
                "shape_ratio",
                "volume_v2",
            ]
        )
    )
    return metadata, curves_out


# ---------------------------------------------------------------------------
# Operational source selection
# ---------------------------------------------------------------------------


def _validate_regression_flags(regression_flags: pd.DataFrame | None) -> pd.DataFrame:
    columns = ["scope", "unit"]
    if regression_flags is None or regression_flags.empty:
        return pd.DataFrame(columns=columns)
    missing = set(columns) - set(regression_flags.columns)
    if missing:
        raise NationalV2Error(
            f"regression flags missing columns: {sorted(missing)}"
        )
    flags = regression_flags[columns].copy()
    flags["scope"] = flags["scope"].astype(str)
    flags["unit"] = flags["unit"].astype(str)
    unknown = sorted(set(flags["scope"]) - REGRESSION_SCOPES)
    if unknown:
        raise NationalV2Error(f"unknown regression flag scopes: {unknown}")
    if (flags["unit"].str.strip() == "").any():
        raise NationalV2Error("regression flags contain an empty unit")
    return flags.drop_duplicates().reset_index(drop=True)


def _regression_matches(
    province: str,
    domain: str,
    group: str,
    ecozone: str,
    flags: pd.DataFrame,
) -> list[str]:
    matches: list[str] = []
    for row in flags.itertuples(index=False):
        scope = str(row.scope)
        unit = str(row.unit)
        if scope == "province" and province == unit:
            matches.append(f"province={unit}")
        elif scope == "ecozone" and ecozone == unit:
            matches.append(f"ecozone={unit}")
        elif scope == "domain" and domain == unit:
            matches.append(f"domain={unit}")
        elif scope == "key" and f"{province}|{domain}|{group}" == unit:
            matches.append(f"key={unit}")
    return matches


def _quality_reason(quality: str) -> str:
    return {
        QUALITY_SCAFI_UNSUPPORTED: "SCANFI v2b inversion unsupported for this key",
        QUALITY_NO_LEVEL: "no SCANFI level cell at n>=20 and >=2 age bins",
        QUALITY_NO_DOMAIN: "no deterministic domain match",
        QUALITY_NO_SHAPE: "no fitted profile and no configured donor shape",
        QUALITY_CORE_MISSING: "BC/QC core profile unavailable",
        "ok_donor": "fitted core profile uses the labelled QC group donor",
        "managed_quarantined": "managed-basis curve quarantined",
        "merchantable_quarantined": "merchantable-basis curve quarantined",
        "source_qc_fail": "source curve failed its QC gate",
    }.get(quality, "unsupported quality flag")


def select_operational_sources(
    prototype: pd.DataFrame,
    curves: pd.DataFrame,
    config: dict[str, Any],
    regression_flags: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Assign exactly one operational source to every curve.

    ``v2_core`` is only a fitted BC/QC core profile.  ``v2_transfer`` is a
    transfer-province curve with a donor shape and a usable SCANFI level in a
    province/ecozone/domain that is not marked as a v2 regression.  Everything
    else is an explicit ``v1_fallback`` with a reason; there is no silent
    default.
    """
    if "area_ha" not in curves.columns:
        raise NationalV2Error(
            "curves must carry area_ha to report estate coverage"
        )
    flags = _validate_regression_flags(regression_flags)
    side = curves[
        ["curve_uid", "area_ha", "tile_ecozone"]
    ].copy()
    if side["curve_uid"].duplicated().any():
        raise NationalV2Error("curves contain duplicate curve_uid values")
    frame = prototype.merge(side, on="curve_uid", how="left", validate="one_to_one")
    if frame["area_ha"].isna().any():
        missing = int(frame["area_ha"].isna().sum())
        raise NationalV2Error(
            f"{missing} prototype curves have no matching area_ha"
        )
    core_provinces = _provinces(config, "core_provinces")
    transfer_provinces = _provinces(config, "transfer_provinces")
    rows: list[dict[str, Any]] = []
    for row in frame.itertuples(index=False):
        province = str(row.province)
        domain = str(row.domain)
        group = str(row.group)
        ecozone = str(getattr(row, "tile_ecozone", "") or "")
        quality = str(row.quality_flag)
        if quality not in PROTOTYPE_QUALITIES:
            raise NationalV2Error(
                f"curve {row.curve_uid} has an unknown quality flag {quality!r}"
            )
        if province not in core_provinces and province not in transfer_provinces:
            raise NationalV2Error(
                f"curve {row.curve_uid} province {province!r} is neither core "
                "nor transfer in the national config"
            )
        # ``shape_for_key`` sets ``fitted_v2`` only for an own BC/QC core
        # profile, so the prototype's shape_source is authoritative here.
        core = bool(getattr(row, "shape_source", "") == "fitted_v2") and (
            province in core_provinces
        )
        if core:
            source = SOURCE_CORE
            reason = (
                "validated BC/QC core profile retained; "
                "no SCANFI level applied"
            )
            regression = ""
        elif province in core_provinces:
            source = SOURCE_FALLBACK
            reason = (
                "BC/QC core profile unavailable for this domain x group; "
                "SCANFI transfer levels apply only to transfer provinces"
            )
            regression = ""
        elif quality not in {QUALITY_OK, QUALITY_THIN}:
            source = SOURCE_FALLBACK
            reason = f"{quality}: {_quality_reason(quality)}"
            regression = ""
        else:
            matches = _regression_matches(
                province, domain, group, ecozone, flags
            )
            multiplier = float(row.level_multiplier)
            if matches:
                source = SOURCE_FALLBACK
                reason = "v2_regression: " + "; ".join(matches)
                regression = ";".join(matches)
            elif str(row.shape_source) == "donor" and math.isfinite(multiplier):
                source = SOURCE_TRANSFER
                reason = (
                    "national domain shape + SCANFI level; "
                    "holdout improving or neutral"
                )
                regression = ""
            else:
                source = SOURCE_FALLBACK
                reason = "shape_or_level_not_operational"
                regression = ""
        rows.append(
            {
                "curve_uid": int(row.curve_uid),
                "model_id": str(row.model_id),
                "tile_id": str(row.tile_id),
                "province": province,
                "tile_ecozone": ecozone,
                "domain": domain,
                "group": group,
                "area_ha": float(row.area_ha),
                "source": source,
                "reason": reason,
                "regression_flag": regression,
                "quality_flag": quality,
                "level_scope": str(row.level_scope),
                "level_multiplier": float(row.level_multiplier),
                "shape_source": str(row.shape_source),
                "operational_age_min": 1,
                "operational_age_max": V1_MAX_AGE,
            }
        )
    manifest = pd.DataFrame(rows)
    if manifest["source"].isna().any():
        raise NationalV2Error("operational selection produced an empty source")
    return manifest.sort_values("curve_uid").reset_index(drop=True)


def operational_coverage(manifest: pd.DataFrame) -> pd.DataFrame:
    """Curve and estate shares for each operational source."""
    if "source" not in manifest.columns:
        raise NationalV2Error("operational manifest has no source column")
    total_curves = len(manifest)
    total_area = float(manifest["area_ha"].sum())
    grouped = (
        manifest.groupby("source", as_index=False)
        .agg(curves=("curve_uid", "size"), area_ha=("area_ha", "sum"))
        .sort_values("source")
        .reset_index(drop=True)
    )
    grouped["curve_share"] = grouped["curves"] / total_curves
    grouped["area_share"] = (
        grouped["area_ha"] / total_area if total_area > 0 else math.nan
    )
    return grouped


# ---------------------------------------------------------------------------
# Holdout validation
# ---------------------------------------------------------------------------


def _validation_shape(
    province: str,
    domain: str,
    group: str,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
) -> v2.RatioProfile | None:
    """Return the shape used to evaluate a curve in the national holdout.

    The fitted BC/QC core profile is always primary for its own key.  A
    configured donor is used only for transfer provinces (or, defensively,
    for a core province whose key has no fitted profile).
    """
    core = _core_profile(province, domain, group, models, config)
    if core is not None:
        return core
    donor = config.get("shape_donors", {}).get(str(domain), {}).get(str(group))
    if not donor:
        return None
    key = _parse_donor_key(str(donor))
    profiles = models.get(key)
    return profiles["potential"] if profiles and "potential" in profiles else None


def _fit_holdout_levels(
    sample: pd.DataFrame,
    curves: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
) -> dict[tuple[str, str], dict[str, float]]:
    # SCANFI-derived levels are a transfer-province instrument only.  BC/QC
    # curves keep their fitted core profiles and never receive a SCANFI level.
    transfer = _provinces(config, "transfer_provinces")
    sample = sample[sample["province"].astype(str).isin(transfer)].copy()
    cells = _scanfi_bin_cells(
        sample,
        keys=["domain", "group"],
        config=config,
        curves=curves,
        raw_key_columns=["domain", "group"],
    )
    if cells.empty:
        return {}
    shape_ratios: list[float] = []
    for row in cells.itertuples(index=False):
        profile = _validation_shape(
            str(getattr(row, "province", "")),
            str(row.domain),
            str(row.group),
            models,
            config,
        )
        shape_ratios.append(
            float(profile.eval_ratio([float(row.age_mid)])[0])
            if profile is not None
            else math.nan
        )
    cells["shape_ratio"] = shape_ratios
    cells["reference_volume"] = cells["volume_raw"] * cells["shape_ratio"]
    cells["ratio_total"] = cells["med_total"] / cells["reference_volume"]
    cells["log_ratio_total"] = np.log(
        cells["ratio_total"].where(cells["ratio_total"] > 0)
    )
    results: dict[tuple[str, str], dict[str, float]] = {}
    for (domain, group), frame in cells.groupby(["domain", "group"], sort=True):
        valid = frame[np.isfinite(frame["log_ratio_total"])]
        if valid.empty:
            continue
        weights = valid["n_inverted"].to_numpy(dtype=float)
        logs = valid["log_ratio_total"].to_numpy(dtype=float)
        n_rows = int(weights.sum())
        if n_rows < int(config["min_cell_n"]) or len(valid) < int(
            config["min_age_bins"]
        ):
            continue
        results[(str(domain), str(group))] = {
            "level_multiplier": float(np.exp(_weighted_median(logs, weights))),
            "level_lo": float(np.exp(_weighted_quantile(logs, weights, 0.1))),
            "level_hi": float(np.exp(_weighted_quantile(logs, weights, 0.9))),
            "n_rows": float(n_rows),
            "n_bins": float(len(valid)),
        }
    return results


def _raw_lookup(
    curves: pd.DataFrame, sample: pd.DataFrame
) -> pd.DataFrame:
    """Median raw volume at each sample row's exact age, with explicit fallback."""
    tile_group = raw_reference_at_ages(curves, AGES, ("tile_id", "group"))
    province_domain_group = raw_reference_at_ages(
        curves, AGES, ("province", "domain", "group")
    )
    domain_group = raw_reference_at_ages(curves, AGES, ("domain", "group"))
    frame = sample.copy()
    frame["age"] = pd.to_numeric(frame["age"], errors="coerce")
    frame = frame[frame["age"].between(float(AGES.min()), float(AGES.max()))].copy()
    frame["age"] = frame["age"].astype(float)
    merged = frame.merge(
        tile_group.rename(columns={"volume_raw": "raw_tile_group"}),
        on=["tile_id", "group", "age"],
        how="left",
    )
    merged = merged.merge(
        province_domain_group.rename(columns={"volume_raw": "raw_province_domain_group"}),
        on=["province", "domain", "group", "age"],
        how="left",
    )
    merged = merged.merge(
        domain_group.rename(columns={"volume_raw": "raw_domain_group"}),
        on=["domain", "group", "age"],
        how="left",
    )
    merged["volume_raw"] = (
        merged["raw_tile_group"]
        .fillna(merged["raw_province_domain_group"])
        .fillna(merged["raw_domain_group"])
    )
    merged["reference_source"] = np.select(
        [
            merged["raw_tile_group"].notna(),
            merged["raw_province_domain_group"].notna(),
            merged["raw_domain_group"].notna(),
        ],
        ["tile_group", "province_domain_group", "domain_group"],
        default="none",
    )
    return merged


def _metrics(frame: pd.DataFrame) -> dict[str, Any]:
    ratio = frame["predicted"] / frame["observed"]
    valid = ratio[np.isfinite(ratio) & (ratio > 0)]
    logs = np.log(valid.to_numpy(dtype=float))
    if logs.size == 0:
        return {
            "n_rows": 0,
            "median_ratio": math.nan,
            "median_abs_log_error": math.nan,
            "p90_abs_log_error": math.nan,
            "within_1_5": math.nan,
            "bias_log": math.nan,
        }
    return {
        "n_rows": int(logs.size),
        "median_ratio": float(np.exp(np.median(logs))),
        "median_abs_log_error": float(np.median(np.abs(logs))),
        "p90_abs_log_error": float(np.quantile(np.abs(logs), 0.9)),
        "within_1_5": float(np.mean(np.abs(logs) <= math.log(1.5))),
        "bias_log": float(np.median(logs)),
    }


def validate_holdout(
    sample: pd.DataFrame,
    curves: pd.DataFrame,
    models: Mapping[tuple[str, str, str], Mapping[str, v2.RatioProfile]],
    config: dict[str, Any],
) -> pd.DataFrame:
    """Leave-one-province-out and leave-one-ecozone-out level validation."""
    inverted = sample[
        sample["inverted"]
        & ~sample["unknown_ecozone"]
        & sample["domain"].astype(str).ne(DOMAIN_UNKNOWN)
        & sample["group_known"]
    ].copy()
    if inverted.empty:
        raise NationalV2Error("no inverted sample rows for holdout validation")
    reference = _raw_lookup(curves, inverted)
    reference = reference[reference["reference_source"].ne("none")].copy()
    reference["shape_ratio"] = [
        (
            float(
                profile.eval_ratio([float(age)])[0]
            )
            if profile is not None
            else math.nan
        )
        for profile, age in zip(
            [
                _validation_shape(
                    str(province),
                    str(domain),
                    str(group),
                    models,
                    config,
                )
                for province, domain, group in zip(
                    reference["province"],
                    reference["domain"],
                    reference["group"],
                )
            ],
            reference["age"],
        )
    ]
    reference = reference[
        np.isfinite(reference["shape_ratio"]) & np.isfinite(reference["volume_raw"])
    ].copy()
    records: list[dict[str, Any]] = []
    for validation_type, unit_column in (
        ("leave_one_province_out", "province"),
        ("leave_one_ecozone_out", "ecozone"),
    ):
        for unit in sorted(reference[unit_column].astype(str).unique()):
            train = reference[reference[unit_column].astype(str) != unit]
            test = reference[reference[unit_column].astype(str) == unit]
            if test.empty:
                continue
            levels = _fit_holdout_levels(train, curves, models, config)
            test = test.copy()
            core = core_key_mask(test, models, config)
            core_province = test["province"].astype(str).map(
                lambda value: is_core_province(value, config)
            )
            test["level_multiplier"] = [
                1.0
                if bool(core_value)
                else (
                    levels.get((str(domain), str(group)), {}).get(
                        "level_multiplier", math.nan
                    )
                    if not bool(core_province_value)
                    else math.nan
                )
                for core_value, core_province_value, domain, group in zip(
                    core,
                    core_province,
                    test["domain"],
                    test["group"],
                )
            ]
            test["is_core"] = core
            test["predicted"] = (
                test["volume_raw"]
                * test["shape_ratio"]
                * test["level_multiplier"]
            )
            test["observed"] = pd.to_numeric(test["vol_total"], errors="coerce")
            usable = test[
                np.isfinite(test["predicted"])
                & (test["predicted"] > 0)
                & np.isfinite(test["observed"])
                & (test["observed"] > 0)
            ]
            if usable.empty:
                records.append(
                    {
                        "validation_type": validation_type,
                        "holdout_unit": unit,
                        "domain": "all",
                        "n_rows": 0,
                        "median_ratio": math.nan,
                        "median_abs_log_error": math.nan,
                        "p90_abs_log_error": math.nan,
                        "within_1_5": math.nan,
                        "bias_log": math.nan,
                        "pass_fail": "insufficient",
                        "reason": "no usable rows after shape/level matching",
                    }
                )
                continue
            for domain in sorted(usable["domain"].astype(str).unique()):
                subset = usable[usable["domain"].astype(str) == domain]
                metrics = _metrics(subset)
                records.append(
                    _validation_record(
                        validation_type,
                        unit,
                        domain,
                        metrics,
                        config,
                    )
                )
            records.append(
                _validation_record(
                    validation_type,
                    unit,
                    "all",
                    _metrics(usable),
                    config,
                )
            )
    return pd.DataFrame(records)


def _validation_record(
    validation_type: str,
    unit: str,
    domain: str,
    metrics: Mapping[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    n_rows = int(metrics["n_rows"])
    if n_rows < int(config["holdout_min_n"]):
        verdict = "insufficient"
        reason = f"n={n_rows} below {config['holdout_min_n']}"
    elif (
        float(metrics["median_abs_log_error"])
        <= float(config["pass_max_md_abs_log_error"])
        and abs(float(metrics["bias_log"]))
        <= float(config["pass_max_abs_bias_log"])
    ):
        verdict = "pass"
        reason = "median absolute log error and bias within gate"
    else:
        verdict = "fail"
        reason = "median absolute log error or bias above gate"
    return {
        "validation_type": validation_type,
        "holdout_unit": unit,
        "domain": domain,
        **metrics,
        "pass_fail": verdict,
        "reason": reason,
    }


# ---------------------------------------------------------------------------
# Reporting and CLI
# ---------------------------------------------------------------------------


def national_domain_table(curves: pd.DataFrame) -> pd.DataFrame:
    """Curve and tile counts for every province x domain, including unknowns."""
    frames: list[pd.DataFrame] = []
    for province, group in curves.groupby("province", sort=True):
        counts = domain_counts(group)
        counts.insert(0, "province", province)
        frames.append(counts)
    if not frames:
        return pd.DataFrame(
            columns=["province", "domain", "curves", "tiles", "share", "is_unknown"]
        )
    grouped = pd.concat(frames, ignore_index=True)
    grouped["is_unknown"] = grouped["domain"].astype(str).eq(DOMAIN_UNKNOWN)
    return grouped.sort_values(
        ["province", "curves", "domain"], ascending=[True, False, True]
    ).reset_index(drop=True)


def _write_plot(
    domain_table: pd.DataFrame,
    fits: pd.DataFrame,
    prototype: pd.DataFrame,
    validation: pd.DataFrame,
    path: Path,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(1, 4, figsize=(24, 7))
    top = (
        domain_table.groupby("domain", as_index=False)["curves"]
        .sum()
        .sort_values("curves", ascending=False)
        .head(12)
    )
    axes[0].barh(top["domain"][::-1], top["curves"][::-1], color="#336b55")
    axes[0].set_title("Natural RSYC curves by domain")
    axes[0].set_xlabel("curves")
    axes[0].tick_params(axis="y", labelsize=8)

    applied = fits[
        fits["level_scope"].isin(
            ["exact_cell", "province_domain", "national_domain"]
        )
        & fits["quality_flag"].isin([QUALITY_OK, QUALITY_THIN])
        & np.isfinite(fits["level_multiplier"])
        & fits["level_multiplier"].gt(0)
    ].copy()
    exact_applied = applied[applied["level_scope"].eq("exact_cell")].sort_values(
        "n_rows", ascending=False
    )
    broad = applied[~applied["level_scope"].eq("exact_cell")].sort_values(
        "n_rows", ascending=False
    )
    level_plot = pd.concat([exact_applied.head(12), broad.head(8)], ignore_index=True)
    labels = [
        f"{'E ' if row.level_scope == 'exact_cell' else ''}"
        f"{row.domain}:{row.group}"
        for row in level_plot.itertuples(index=False)
    ]
    y = np.arange(len(level_plot))
    colors = [
        "#9b4d2e" if scope == "exact_cell" else "#c9a227"
        for scope in level_plot["level_scope"]
    ]
    axes[1].errorbar(
        level_plot["level_multiplier"],
        y,
        xerr=[
            level_plot["level_multiplier"] - level_plot["level_lo"],
            level_plot["level_hi"] - level_plot["level_multiplier"],
        ],
        fmt="none",
        ecolor="#777777",
        capsize=2,
    )
    axes[1].scatter(
        level_plot["level_multiplier"], y, c=colors, s=28, zorder=3
    )
    axes[1].axvline(1.0, color="#444444", linestyle="--", linewidth=1)
    axes[1].set_yticks(y)
    axes[1].set_yticklabels(labels, fontsize=7)
    axes[1].set_title("Passing level multipliers\n(red=exact cell, gold=broad)")
    axes[1].set_xlabel("multiplier")

    quality = prototype["quality_flag"].value_counts()
    order = [
        QUALITY_OK,
        QUALITY_THIN,
        QUALITY_SCAFI_UNSUPPORTED,
        QUALITY_NO_LEVEL,
        QUALITY_NO_DOMAIN,
        QUALITY_NO_SHAPE,
    ]
    values = [int(quality.get(flag, 0)) for flag in order]
    axes[2].barh(order[::-1], values[::-1], color="#336b55")
    axes[2].set_title("Curve coverage flags")
    axes[2].set_xlabel("curves")

    lopo = validation[
        validation["validation_type"].eq("leave_one_province_out")
        & validation["domain"].eq("all")
    ].sort_values("holdout_unit")
    colors = [
        "#336b55" if verdict == "pass" else "#a33a2a"
        for verdict in lopo["pass_fail"]
    ]
    axes[3].bar(lopo["holdout_unit"], lopo["median_abs_log_error"], color=colors)
    axes[3].axhline(
        math.log(1.5), color="#444444", linestyle="--", linewidth=1
    )
    axes[3].set_title("Leave-one-province-out MdALE")
    axes[3].set_ylabel("median |log(v2/SCANFI)|")
    axes[3].tick_params(axis="x", labelrotation=45, labelsize=8)
    figure.tight_layout()
    figure.savefig(path, dpi=160)
    plt.close(figure)


def write_report(
    path: Path,
    *,
    sample: pd.DataFrame,
    curves: pd.DataFrame,
    domain_table: pd.DataFrame,
    calibration: pd.DataFrame,
    levels: pd.DataFrame,
    prototype: pd.DataFrame,
    validation: pd.DataFrame,
) -> None:
    exact = calibration[calibration["record_type"].eq("exact_cell")]
    fits = calibration[calibration["record_type"].eq("level_multiplier")]
    quality = prototype["quality_flag"].value_counts().to_dict()
    lopo = validation[
        validation["validation_type"].eq("leave_one_province_out")
        & validation["domain"].eq("all")
    ]
    loeo = validation[
        validation["validation_type"].eq("leave_one_ecozone_out")
        & validation["domain"].eq("all")
    ]
    lines: list[str] = []
    lines.append("# RSYC v2 national prototype: domains, SCANFI levels and explicit flags")
    lines.append("")
    lines.append("**Status: prototype, not a validated national yield.** This is not")
    lines.append("WS4, a portal payload, an AAC claim, or a supply-chain input. Managed")
    lines.append("curves remain quarantined. No portal/WS4/OSeCAN/chain/data-submodule")
    lines.append("file was changed.")
    lines.append("")
    lines.append("## 1. Bottom line")
    lines.append("")
    lines.append(
        f"- Natural RSYC curves mapped: **{len(curves):,}** across "
        f"**{curves['tile_id'].nunique():,}** tiles."
    )
    lines.append(
        f"- Explicit `unknown` domains: **{int(curves['domain'].eq(DOMAIN_UNKNOWN).sum()):,}**."
    )
    lines.append(
        f"- SCANFI sample: **{len(sample):,}** pixels; **{int(sample['inverted'].sum()):,}** "
        f"inverted; **{int(sample['donor'].sum()):,}** donor model rows; "
        f"**{int(sample['unsupported'].sum()):,}** unsupported; "
        f"**{int(sample['unknown_ecozone'].sum()):,}** unknown ecozone; "
        f"**{int(sample['non_converged'].sum()):,}** non-converged."
    )
    lines.append(
        f"- Exact province x ecozone x group x 10-year cells with n>=20: "
        f"**{int(exact['n_ge_20'].sum()):,}** (all provinces, diagnostics). "
        "Passing exact level cells eligible for transfer: "
        f"**{int(fits[fits['level_scope'].eq('exact_cell')]['quality_flag'].isin([QUALITY_OK, QUALITY_THIN]).sum()):,}**."
    )
    exact_used = prototype["exact_cell_ages"].gt(0)
    lines.append(
        f"- Curves using at least one exact-cell level: "
        f"**{int(exact_used.sum()):,}** "
        f"({int(prototype['level_scope'].astype(str).str.startswith('exact_cell').sum()):,} "
        "with an exact-cell scope, including mixed exact+fallback)."
    )
    lines.append(
        f"- v2 coverage: **{quality.get(QUALITY_OK, 0):,} ok**, "
        f"**{quality.get(QUALITY_THIN, 0):,} thin**, "
        f"**{quality.get(QUALITY_SCAFI_UNSUPPORTED, 0):,} scafi_unsupported**, "
        f"**{quality.get(QUALITY_NO_LEVEL, 0):,} no_level**, "
        f"**{quality.get(QUALITY_NO_DOMAIN, 0):,} no_domain**, "
        f"**{quality.get(QUALITY_NO_SHAPE, 0):,} no_shape**, "
        f"**{quality.get(QUALITY_CORE_MISSING, 0):,} core_profile_missing**."
    )
    lines.append(
        "- Holdout verdicts are explicit and failures are allowed; see section 5."
    )
    lines.append("")
    lines.append("## 2. Domain map")
    lines.append("")
    lines.append("| Province | Curves | Unknown | Dominant domains |")
    lines.append("|---|---:|---:|---|")
    for province, group in domain_table.groupby("province", sort=True):
        known = group[
            ~group["is_unknown"] & group["curves"].gt(0)
        ].sort_values("curves", ascending=False)
        dominant = ", ".join(
            f"{row.domain} ({int(row.curves)})" for row in known.head(4).itertuples()
        )
        unknown = int(group.loc[group["is_unknown"], "curves"].sum())
        lines.append(
            f"| {province} | {int(group['curves'].sum())} | {unknown} | {dominant} |"
        )
    lines.append("")
    lines.append("Full counts are in `national_domains.csv`.")
    lines.append("")
    lines.append("## 3. SCANFI level calibration")
    lines.append("")
    lines.append(
        "Exact cells are reported in `scafi_level_calibration.csv` with "
        "`record_type=exact_cell`, including unsupported and unknown-ecozone "
        "counts. Multiplier rows use `record_type=level_multiplier`."
    )
    lines.append("")
    applied = fits[fits["quality_flag"].isin([QUALITY_OK, QUALITY_THIN])]
    exact_applied = applied[applied["level_scope"].eq("exact_cell")]
    lines.append(
        f"Passing multiplier cells: **{len(applied):,}** "
        f"(exact-cell: {len(exact_applied):,}; "
        f"province-domain: {int(applied['level_scope'].eq('province_domain').sum()):,}; "
        f"national-domain: {int(applied['level_scope'].eq('national_domain').sum()):,})."
    )
    lines.append("")
    lines.append(
        "Scope order is exact province x ecozone x group x 10-year age cell "
        "(n>=20), then province x domain x group, then national domain x group. "
        "Exact cells override the scalar fallback only for their own age bin; "
        "mixed curves are flagged `exact_cell+...`."
    )
    lines.append("")
    lines.append("| Scope | Province | Domain | Group | n rows | bins | multiplier | 10-90% | quality |")
    lines.append("|---|---|---|---|---:|---:|---:|---|---|")
    top = applied.sort_values("n_rows", ascending=False).head(25)
    for row in top.itertuples(index=False):
        province_value = getattr(row, "province", "")
        province = (
            "national"
            if pd.isna(province_value) or str(province_value).strip() == ""
            else str(province_value)
        )
        lines.append(
            f"| {row.level_scope} | {province} | {row.domain} | {row.group} | "
            f"{int(row.n_rows)} | {int(row.n_bins)} | {row.level_multiplier:.3f} | "
            f"{row.level_lo:.3f}-{row.level_hi:.3f} | {row.quality_flag} |"
        )
    lines.append("")
    unsupported = fits[fits["quality_flag"].eq(QUALITY_SCAFI_UNSUPPORTED)]
    lines.append(
        f"SCANFI-unsupported level keys: **{len(unsupported):,}**; no multiplier is "
        "forced for these keys. Unknown-ecozone rows remain explicit in the exact-cell table."
    )
    lines.append("")
    lines.append("## 4. Prototype application")
    lines.append("")
    lines.append(
        "`v2_national_prototype.csv` is the curve-level metadata; "
        "`v2_national_curves.csv` is the curve x age prototype grid. A curve receives "
        "a volume only when its quality flag is `ok` or `thin`."
    )
    lines.append("")
    donor_counts = (
        sample[sample["donor"]]["donor_flag"].value_counts().sort_index()
    )
    if len(donor_counts):
        lines.append("### Donor model substitutions in the SCANFI sample")
        lines.append("")
        lines.append("| Donor flag | Rows |")
        lines.append("|---|---:|")
        for flag, count in donor_counts.items():
            lines.append(f"| `{flag}` | {int(count):,} |")
        lines.append("")
        lines.append(
            "A donor is used only when the requested code has a missing table "
            "and the first documented same-province/ecozone donor has a complete "
            "B3/B4/B6/B7/B14 set. Ambiguous tables and keys with no supported "
            "donor remain unsupported."
        )
        lines.append("")
    lines.append("| Quality flag | Curves |")
    lines.append("|---|---:|")
    for flag, count in sorted(quality.items(), key=lambda item: -item[1]):
        lines.append(f"| {flag} | {count:,} |")
    lines.append("")
    lines.append("## 5. Holdout validation")
    lines.append("")
    lines.append(
        "Each fold refits a national domain x group level on the remaining "
        "transfer-province rows and applies the configured donor shape to "
        "held-out transfer SCANFI rows. BC/QC rows retain their fitted core "
        "profile and receive no SCANFI level, so these metrics test "
        "shape+level transfer in the transfer provinces while keeping the "
        "validated BC/QC core primary."
    )
    lines.append("")
    for label, frame in (
        ("Leave-one-province-out", lopo),
        ("Leave-one-ecozone-out", loeo),
    ):
        passed = int(frame["pass_fail"].eq("pass").sum())
        failed = int(frame["pass_fail"].eq("fail").sum())
        insufficient = int(frame["pass_fail"].eq("insufficient").sum())
        lines.append(
            f"- {label}: **{passed} pass**, **{failed} fail**, "
            f"**{insufficient} insufficient**."
        )
    lines.append("")
    lines.append("| Type | Unit | n | MdALE | bias | within 1.5x | verdict |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for row in pd.concat([lopo, loeo]).sort_values(
        ["validation_type", "holdout_unit"]
    ).itertuples(index=False):
        if row.pass_fail == "insufficient":
            lines.append(
                f"| {row.validation_type} | {row.holdout_unit} | {row.n_rows} | "
                f"— | — | — | {row.pass_fail} |"
            )
            continue
        lines.append(
            f"| {row.validation_type} | {row.holdout_unit} | {row.n_rows} | "
            f"{row.median_abs_log_error:.3f} | {row.bias_log:.3f} | "
            f"{row.within_1_5:.2f} | {row.pass_fail} |"
        )
    lines.append("")
    lines.append("## 6. Limitations")
    lines.append("")
    lines.append("- This is a prototype. It is not a validated national yield and must")
    lines.append("  not be used for AAC, supply, or investment claims.")
    lines.append("- The SCANFI national sample is a stratified sample, not a census;")
    lines.append("  exact-cell levels exist only where the dense sample reaches n>=20.")
    lines.append("- Exact-cell levels are 10-year step functions. A curve that mixes")
    lines.append("  exact and scalar fallback bins is flagged, not smoothed.")
    lines.append("- New national domains use explicit BC/QC donor shapes because no")
    lines.append("  local plot-fitted shape exists. Donor-shape rows are always `thin`.")
    lines.append("- BC/QC curves keep the fitted core profile; SCANFI levels are")
    lines.append("  fitted and applied only in transfer provinces. A BC/QC curve")
    lines.append("  without a core profile is `core_profile_missing` and emits no")
    lines.append("  v2 volume rather than borrowing a SCANFI level.")
    lines.append(
        f"- SCANFI v2b inversion remains unsupported for "
        f"{int(sample['unsupported'].sum()):,} sample rows after donor "
        "resolution; those keys emit no v2 volume and stay flagged."
    )
    lines.append("- Holdout failure is reported, not tuned away.")
    lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_national(
    *,
    sample_path: Path = SAMPLE_PATH,
    weights_path: Path = WEIGHTS_PATH,
    library_path: Path = LIBRARY_PATH,
    curve_metadata_path: Path = CURVE_METADATA_PATH,
    output_dir: Path = OUTPUT_DIR,
    config: dict[str, Any] | None = None,
) -> dict[str, pd.DataFrame]:
    """Run the full prototype and write the requested deliverables."""
    config = config or load_config()
    output_dir.mkdir(parents=True, exist_ok=True)
    sample = load_scanfi_sample(sample_path, config)
    tile_ecology = load_tile_ecology(weights_path, sample)
    sample = attach_sample_domains(sample, tile_ecology)
    library = pd.read_csv(library_path, low_memory=False)
    curve_metadata = (
        pd.read_csv(curve_metadata_path, low_memory=False)
        if curve_metadata_path.exists()
        else None
    )
    curves = prepare_curves(library, tile_ecology, config, curve_metadata)
    models = v2.load_models()
    exact = build_exact_cells(sample)
    transfer_provinces = _provinces(config, "transfer_provinces")
    exact["level_fit_eligible"] = exact["province"].astype(str).isin(
        transfer_provinces
    )
    exact["level_fit_note"] = np.where(
        exact["level_fit_eligible"],
        "",
        "core province: exact cell counted for diagnostics, no SCANFI level fitted",
    )
    fits, calibration_cells = fit_level_multipliers(sample, curves, models, config)
    levels = select_levels(curves, fits, models, config)
    exact_levels = fits[fits["level_scope"].eq("exact_cell")].copy()
    metadata, prototype_curves = apply_national_v2(
        curves,
        models,
        levels,
        config,
        exact_levels=exact_levels,
    )
    validation = validate_holdout(sample, curves, models, config)
    domain_table = national_domain_table(curves)
    calibration = pd.concat(
        [
            exact,
            fits.assign(record_type="level_multiplier"),
            calibration_cells.assign(record_type="calibration_cell"),
        ],
        ignore_index=True,
        sort=False,
    )
    exact.to_csv(output_dir / "national_domains_exact_cells.csv", index=False)
    domain_table.to_csv(output_dir / "national_domains.csv", index=False)
    calibration.to_csv(output_dir / "scafi_level_calibration.csv", index=False)
    metadata.to_csv(output_dir / "v2_national_prototype.csv", index=False)
    prototype_curves.to_csv(output_dir / "v2_national_curves.csv", index=False)
    levels.to_csv(output_dir / "national_level_selection.csv", index=False)
    validation.to_csv(output_dir / "national_validation.csv", index=False)
    _write_plot(
        domain_table,
        fits,
        metadata,
        validation,
        output_dir / "v2_national_prototype.png",
    )
    write_report(
        output_dir / "REPORT_NATIONAL.md",
        sample=sample,
        curves=curves,
        domain_table=domain_table,
        calibration=calibration,
        levels=levels,
        prototype=metadata,
        validation=validation,
    )
    return {
        "sample": sample,
        "curves": curves,
        "domains": domain_table,
        "calibration": calibration,
        "levels": levels,
        "prototype": metadata,
        "prototype_curves": prototype_curves,
        "validation": validation,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the national RSYC v2 prototype."
    )
    parser.add_argument("--sample", type=Path, default=SAMPLE_PATH)
    parser.add_argument("--weights", type=Path, default=WEIGHTS_PATH)
    parser.add_argument("--library", type=Path, default=LIBRARY_PATH)
    parser.add_argument("--curve-metadata", type=Path, default=CURVE_METADATA_PATH)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(list(argv) if argv is not None else None)
    result = run_national(
        sample_path=args.sample,
        weights_path=args.weights,
        library_path=args.library,
        curve_metadata_path=args.curve_metadata,
        output_dir=args.output_dir,
    )
    print(
        f"wrote national prototype for {len(result['prototype']):,} curves "
        f"to {args.output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "AGES",
    "CONFIG_PATH",
    "CURVE_METADATA_PATH",
    "LIBRARY_PATH",
    "SAMPLE_PATH",
    "SOURCE_CORE",
    "SOURCE_FALLBACK",
    "SOURCE_TRANSFER",
    "WEIGHTS_PATH",
    "NationalV2Error",
    "apply_national_v2",
    "attach_sample_domains",
    "attach_tile_ecology",
    "build_exact_cells",
    "core_key_mask",
    "fit_level_multipliers",
    "is_core_key",
    "is_core_province",
    "load_config",
    "load_scanfi_sample",
    "load_tile_ecology",
    "national_domain_table",
    "operational_coverage",
    "prepare_curves",
    "raw_reference_at_age_bins",
    "raw_reference_at_ages",
    "run_national",
    "select_levels",
    "select_operational_sources",
    "shape_for_key",
    "validate_holdout",
    "write_report",
]
