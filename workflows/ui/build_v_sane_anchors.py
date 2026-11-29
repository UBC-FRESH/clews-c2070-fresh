"""Build the BC/QC ``V_sane`` empirical anchor payloads and inspection plot.

The anchors are diagnostic cross-section fits to PSP (BC) and PEP (QC) plot
visits. They are deliberately domain-level: a BEC zone x species group fit is
not a tile-specific production curve. The builder maps each anchor to the
portal curves that its own sample supports, records the mapping method, and
leaves unmatched curves unmatched rather than inventing a tile link.

Usage::

    .venv/bin/python workflows/ui/build_v_sane_anchors.py
    .venv/bin/python workflows/ui/build_v_sane_anchors.py --check

Inputs are read from ``tmp/`` in the repository, falling back to the shared
workspace ``tmp/`` used by the diagnostic runs (the repo is
``<workspace>/clews-c2070-fresh``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SCHEMA_VERSION = "yield-curves/sane/1"
ARTIFACT = "ui_yield_curves_v_sane_bc_qc_v1"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
SANE_FILES = {"BC": "sane_bc.json", "QC": "sane_qc.json"}
AGES = tuple(range(1, 201))
AGE_START, AGE_END = AGES[0], AGES[-1]
BIN_WIDTH = 10

BC_SOURCE = "FAIB PSP"
QC_SOURCE = "QC PEP"
BC_AGE_DEFINITION = (
    "Leading-species site-tree total age (AGE_TOT3, fallback AGE_TOT1/AGE_TOT2); "
    "not a whole-stand age."
)
QC_AGE_DEFINITION = (
    "Ring count at the core reading height (nivlectage), visit-level median of "
    "live study trees in the upper DBH quartile; not total age and not a "
    "whole-stand age."
)
BC_BASIS = "total"
QC_BASIS = "total"
BC_BASIS_NOTE = (
    "Whole-stem live total (7.5 cm+), gross including stump, top, defect, "
    "veteran and ingrowth (VHA_WSV_LIV)."
)
QC_BASIS_NOTE = (
    "Total stem volume under bark from the Fortin/Schneider/Saucier (2013) "
    "taper: 0.15 m stump to 0 cm tip, tally trees >=5 cm DBH. Not the BC 7.5 cm "
    "whole-stem basis and not merchantable."
)
BC_FIT_FORM = "V(t) = b1 * exp(-b4*t) * (1 - exp(-b2*t))**b3"
QC_FIT_FORMS = {
    "rsyc4": "V(t) = b1 * exp(-b4*t) * (1 - exp(-b2*t))**b3",
    "femic5": (
        "V(t) = scale * a * max(t-shift,0)**b * exp(-a*max(t-shift,0)) "
        "* (1 - exp(-toe*t))"
    ),
}
CAVEAT = (
    "Diagnostic empirical cross-section fits to PSP/PEP observations. These are "
    "not production yield curves, not a managed AAC, and not a policy or supply "
    "claim. BC age is leading-species total age; QC age is core-height age. "
    "Domain-level fits are not tile-specific; a tile is only matched when its "
    "PSP/PEP sample supports the anchor."
)

BC_PORTAL_CONIFER_GROUPS = {"conifer_mixed", "fir", "larch", "pine", "spruce"}
QC_GROUP_MAP = {
    "spruce_fir": {"spruce", "fir"},
    "intolerant_hardwood": {"deciduous"},
    "cedar": set(),
}


class VSaneBuildError(SystemExit):
    """Raised when an input breaks the V_sane build contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise VSaneBuildError("build_v_sane_anchors: " + message)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _dump_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ) + "\n"


def _input_path(root: Path, relative: str) -> Path:
    """Resolve a diagnostic input in the repo or its shared workspace parent."""
    for base in (root, root.parent):
        candidate = base / relative
        if candidate.is_file():
            return candidate
    raise VSaneBuildError(
        "build_v_sane_anchors: missing input " + relative + " (checked repo and parent tmp/)"
    )


def _number(value: Any, field: str, context: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise VSaneBuildError(f"{context}: non-numeric {field}") from error
    _require(math.isfinite(number), f"{context}: non-finite {field}")
    return number


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _five_param(age: np.ndarray, b1: float, b2: float, b3: float, b4: float) -> np.ndarray:
    age = np.asarray(age, dtype=float)
    return (
        b1
        * np.exp(-b4 * age)
        * np.power(np.maximum(1.0 - np.exp(-b2 * age), 0.0), b3)
    )


def _femic5(
    age: np.ndarray, scale: float, a: float, b: float, shift: float, toe: float
) -> np.ndarray:
    age = np.asarray(age, dtype=float)
    delta = np.maximum(age - shift, 0.0)
    return (
        scale
        * a
        * np.power(delta, b)
        * np.exp(-a * delta)
        * (1.0 - np.exp(-toe * age))
    )


def _evaluate(model: str, params: dict[str, float], ages: np.ndarray) -> np.ndarray:
    if model in {"rsyc4", "rsyc5"}:
        values = _five_param(
            ages,
            params["b1"],
            params["b2"],
            params["b3"],
            params["b4"],
        )
    elif model == "femic5":
        values = _femic5(
            ages,
            params["scale"],
            params["a"],
            params["b"],
            params["shift"],
            params["toe"],
        )
    else:
        raise VSaneBuildError(f"unknown V_sane model {model}")
    return np.maximum(values, 0.0)


def _metrics(values: np.ndarray) -> dict[str, Any]:
    ages = np.arange(AGE_START, AGE_END + 1, dtype=float)
    volume = np.asarray(values, dtype=float)
    cma = volume / ages
    peak_index = int(np.argmax(volume))
    cmai_index = int(np.argmax(cma))
    return {
        "v100": round(float(volume[99]), 2),
        "peak": round(float(volume[peak_index]), 2),
        "peak_age": peak_index + AGE_START,
        "cmai": round(float(cma[cmai_index]), 3),
        "cmai_age": cmai_index + AGE_START,
        "v_at_cmai": round(float(volume[cmai_index]), 2),
        "cmai_at_edge": bool(cmai_index in {0, len(ages) - 1}),
        "peak_at_edge": bool(peak_index in {0, len(ages) - 1}),
    }


def _rounded_values(values: np.ndarray) -> list[float]:
    return [round(float(value), 1) for value in values]


def _bin_rows(frame: pd.DataFrame, *, used_min_n: int = 10) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    working = frame.copy()
    working["age_bin"] = (working["age"].to_numpy(dtype=float) // BIN_WIDTH * BIN_WIDTH).astype(int)
    rows: list[dict[str, Any]] = []
    for bin_start, part in working.groupby("age_bin", sort=True):
        volume = part["volume"].to_numpy(dtype=float)
        volume = volume[np.isfinite(volume)]
        if len(volume) == 0:
            continue
        rows.append(
            {
                "age": round(float(np.median(part["age"].to_numpy(dtype=float))), 1),
                "median": round(float(np.median(volume)), 1),
                "p25": round(float(np.percentile(volume, 25)), 1),
                "p75": round(float(np.percentile(volume, 75)), 1),
                "iqr": round(float(np.percentile(volume, 75) - np.percentile(volume, 25)), 1),
                "n": int(len(volume)),
                "bin_start": int(bin_start),
                "bin_end": int(bin_start + BIN_WIDTH),
                "used_in_fit": bool(len(volume) >= used_min_n),
            }
        )
    return rows


def _psp_observed_bins(bins: pd.DataFrame, anchor: pd.Series) -> list[dict[str, Any]]:
    subset = bins[
        (bins["fit_level"].astype(str) == str(anchor["fit_level"]))
        & (bins["bec_zone"].astype(str) == str(anchor["bec_zone"]))
        & (bins["group_key"].astype(str) == str(anchor["group_key"]))
        & (bins["volume_basis"].astype(str) == "total")
    ].copy()
    subset["age"] = pd.to_numeric(subset["median_age"], errors="coerce")
    subset["volume"] = pd.to_numeric(subset["median_volume"], errors="coerce")
    subset = subset[subset["age"].notna() & subset["volume"].notna()]
    rows: list[dict[str, Any]] = []
    for row in subset.sort_values("bin_start").itertuples(index=False):
        rows.append(
            {
                "age": round(float(row.age), 1),
                "median": round(float(row.volume), 1),
                "p25": round(float(row.p25_volume), 1),
                "p75": round(float(row.p75_volume), 1),
                "iqr": round(float(row.p75_volume - row.p25_volume), 1),
                "n": int(row.n),
                "bin_start": int(row.bin_start),
                "bin_end": int(row.bin_end),
                # The PSP bins are already binned; honour the source fit flag.
                "used_in_fit": bool(row.used_in_fit),
            }
        )
    return rows


def _qc_fit_frame(obs: pd.DataFrame) -> pd.DataFrame:
    working = obs.copy()
    working["harvest_any_plot"] = (
        working.groupby("plot_id")["harvest_flag"].transform("max").fillna(False)
    )
    working["age"] = pd.to_numeric(working["age"], errors="coerce")
    working["volume"] = pd.to_numeric(working["volume_total_m3ha"], errors="coerce")
    eligible = (
        working["leading_group"].isin({"spruce_fir", "intolerant_hardwood", "cedar"})
        & (pd.to_numeric(working["group_share"], errors="coerce") >= 0.5)
        & (pd.to_numeric(working["taper_ba_share"], errors="coerce") >= 0.8)
        & (~working["harvest_any_plot"].astype(bool))
        & working["age"].between(5, 250, inclusive="both")
        & working["volume"].notna()
        & (working["volume"] > 0)
    )
    return working.loc[eligible].copy()


def _qc_observed_bins(obs: pd.DataFrame, anchor: pd.Series) -> list[dict[str, Any]]:
    level = str(anchor["eco_level"])
    group = str(anchor["species_group"])
    name = str(anchor["eco_name"])
    subset = obs[obs["leading_group"].astype(str) == group]
    if level == "dom_bio":
        subset = subset[subset["dom_bio_name"].astype(str) == name]
    elif level == "zone_veg":
        subset = subset[subset["zone_veg_name"].astype(str) == name]
    subset = subset[["age", "volume"]].dropna()
    rows = _bin_rows(subset)
    fit_min = _number(anchor["fit_age_min"], "fit_age_min", str(anchor["model"]))
    fit_max = _number(anchor["fit_age_max"], "fit_age_max", str(anchor["model"]))
    for row in rows:
        row["used_in_fit"] = bool(row["used_in_fit"] and fit_min <= row["age"] <= fit_max)
    return rows


def _parse_params(value: Any, context: str) -> dict[str, float]:
    try:
        raw = json.loads(str(value))
    except json.JSONDecodeError as error:
        raise VSaneBuildError(f"{context}: invalid params_json") from error
    _require(isinstance(raw, dict) and raw, f"{context}: empty params_json")
    return {str(key): float(number) for key, number in raw.items()}


def _tile_zone_evidence(obs: pd.DataFrame) -> tuple[dict[str, str], dict[str, float], dict[str, int]]:
    eligible = obs[
        obs["in_bc_tile"].astype(str).str.lower().eq("true")
        & obs["bec_zone"].notna()
        & obs["tile_id"].notna()
    ].copy()
    counts = (
        eligible.groupby(["tile_id", "bec_zone"], as_index=False)
        .size()
        .rename(columns={"size": "n"})
    )
    totals = counts.groupby("tile_id")["n"].sum().to_dict()
    primary: dict[str, str] = {}
    share: dict[str, float] = {}
    sample: dict[str, int] = {}
    for tile_id, part in counts.groupby("tile_id"):
        best = part.sort_values(["n", "bec_zone"], ascending=[False, True]).iloc[0]
        primary[str(tile_id)] = str(best["bec_zone"])
        share[str(tile_id)] = round(float(best["n"]) / float(totals[tile_id]), 4)
        sample[str(tile_id)] = int(totals[tile_id])
    return primary, share, sample


def _bc_portal_map(index: dict[str, Any], obs: pd.DataFrame) -> dict[str, Any]:
    primary, share, sample = _tile_zone_evidence(obs)
    by_tile_group: dict[tuple[str, str], list[int]] = defaultdict(list)
    by_tile_group_species: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for curve in index["curves"]:
        if curve.get("province") != "BC":
            continue
        tile = str(curve["tile_id"])
        group = str(curve["species_group"])
        species = str(curve["species"])
        by_tile_group[(tile, group)].append(int(curve["curve_uid"]))
        by_tile_group_species[(tile, group, species)].append(int(curve["curve_uid"]))

    exact_species: dict[str, set[str]] = defaultdict(set)
    eligible = obs[
        obs["in_bc_tile"].astype(str).str.lower().eq("true")
        & obs["leading_species"].notna()
        & obs["rsyc_species_exact"].notna()
    ]
    for row in eligible[["leading_species", "rsyc_species_exact"]].drop_duplicates().itertuples(index=False):
        exact_species[str(row.leading_species)].add(str(row.rsyc_species_exact))

    return {
        "primary": primary,
        "share": share,
        "sample": sample,
        "by_tile_group": by_tile_group,
        "by_tile_group_species": by_tile_group_species,
        "exact_species": exact_species,
    }


def _bc_match(anchor: pd.Series, portal: dict[str, Any]) -> dict[str, Any]:
    level = str(anchor["fit_level"])
    bec = str(anchor["bec_zone"])
    group = str(anchor["group_key"])
    uids: set[int] = set()
    tiles: set[str] = set()
    groups: set[str] = set()
    if level == "zone_group":
        groups.add(group)
        for tile, primary_bec in portal["primary"].items():
            if primary_bec != bec:
                continue
            matched = portal["by_tile_group"].get((tile, group), [])
            if matched:
                uids.update(matched)
                tiles.add(tile)
    elif level == "zone_species":
        species = portal["exact_species"].get(group, set())
        if not species:
            return {"matched_curve_uids": [], "matched_tiles": [], "portal_groups": [], "ui_mapping": False, "priority": 9}
        for tile, primary_bec in portal["primary"].items():
            if primary_bec != bec:
                continue
            for species_code in species:
                for uid in portal["by_tile_group_species"].get((tile, group, species_code), []):
                    uids.add(uid)
                    tiles.add(tile)
                    groups.add(group)
    elif level == "zone_lifeform":
        wanted = BC_PORTAL_CONIFER_GROUPS if group == "conifer" else {"deciduous"}
        groups.update(wanted)
        for tile, primary_bec in portal["primary"].items():
            if primary_bec != bec:
                continue
            for portal_group in wanted:
                matched = portal["by_tile_group"].get((tile, portal_group), [])
                if matched:
                    uids.update(matched)
                    tiles.add(tile)
    else:
        return {"matched_curve_uids": [], "matched_tiles": [], "portal_groups": [], "ui_mapping": False, "priority": 9}
    priority = {"zone_species": 1, "zone_group": 2, "zone_lifeform": 3}.get(level, 9)
    return {
        "matched_curve_uids": sorted(uids),
        "matched_tiles": sorted(tiles),
        "portal_groups": sorted(groups),
        "ui_mapping": bool(uids),
        "priority": priority,
    }


def _qc_match(anchor: pd.Series, index: dict[str, Any]) -> dict[str, Any]:
    if str(anchor["eco_level"]) != "group":
        return {"matched_curve_uids": [], "matched_tiles": [], "portal_groups": [], "ui_mapping": False, "priority": 9}
    group = str(anchor["species_group"])
    portal_groups = QC_GROUP_MAP.get(group, set())
    if not portal_groups:
        return {"matched_curve_uids": [], "matched_tiles": [], "portal_groups": [], "ui_mapping": False, "priority": 9}
    uids = []
    tiles = set()
    for curve in index["curves"]:
        if curve.get("province") != "QC":
            continue
        if str(curve.get("species_group")) in portal_groups:
            uids.append(int(curve["curve_uid"]))
            tiles.add(str(curve["tile_id"]))
    return {
        "matched_curve_uids": sorted(uids),
        "matched_tiles": sorted(tiles),
        "portal_groups": sorted(portal_groups),
        "ui_mapping": bool(uids),
        "priority": 2,
    }


def _quality_bc(row: pd.Series) -> tuple[str, bool, bool]:
    quality = str(row.get("quality_class", row.get("status", "unstable")) or "unstable")
    thin = (
        int(row["n_obs"]) < 300
        or int(row["n_bins_used"]) < 8
        or "thin" in str(row.get("flags", ""))
    )
    failed = quality == "fit_failed" or not math.isfinite(float(row["b1"]))
    return quality, bool(thin), bool(failed)


def _quality_qc(row: pd.Series) -> tuple[str, bool, bool]:
    flags = str(row.get("flags", ""))
    thin = any(token in flags for token in ("thin_group", "thin_n", "few_bins", "low_r2"))
    if not _bool(row.get("usable", False)):
        quality = "flagged"
    elif thin:
        quality = "thin"
    else:
        quality = "ok"
    failed = "not_converged" in flags
    return quality, bool(thin), bool(failed)


def _anchor_record(
    *,
    province: str,
    source: str,
    anchor_id: str,
    level: str,
    domain: str,
    group: str,
    model: str,
    params: dict[str, float],
    values: np.ndarray,
    observed: list[dict[str, Any]],
    quality: str,
    thin: bool,
    failed: bool,
    flags: Any,
    n_obs: int,
    n_bins: int,
    r2: float,
    fit_age_min: float,
    fit_age_max: float,
    age_definition: str,
    basis_note: str,
    mapping: dict[str, Any],
) -> dict[str, Any]:
    metrics = _metrics(values)
    peak_identified = not failed and quality not in {"monotone"}
    if province == "BC":
        peak_identified = peak_identified and _bool(params.get("_culmination_identified", True))
    else:
        peak_identified = peak_identified and not any(
            token in str(flags) for token in ("peak_beyond_data", "peak_at_grid_edge")
        )
    return {
        "anchor_id": anchor_id,
        "level": level,
        "domain": domain,
        "group": group,
        "bec": domain if province == "BC" else None,
        "model": model,
        "coefficients": {key: round(float(value), 8) for key, value in params.items() if not key.startswith("_")},
        "ages": list(AGES),
        "v_sane": _rounded_values(values),
        "observed": observed,
        "observed_count": len(observed),
        "v100": metrics["v100"],
        "peak": metrics["peak"],
        "peak_age": metrics["peak_age"],
        "peak_identified": bool(peak_identified),
        "cmai": metrics["cmai"],
        "cmai_age": metrics["cmai_age"],
        "v_at_cmai": metrics["v_at_cmai"],
        "cmai_at_edge": metrics["cmai_at_edge"],
        "peak_at_edge": metrics["peak_at_edge"],
        "r2": round(float(r2), 6),
        "n_obs": int(n_obs),
        "n_bins": int(n_bins),
        "quality": quality,
        "thin": bool(thin),
        "failed": bool(failed),
        "line_style": "solid" if quality == "ok" and not thin and not failed else "dashed",
        "flags": str(flags) if flags is not None else "",
        "source": source,
        "age_definition": age_definition,
        "volume_basis": "total",
        "basis_note": basis_note,
        "fit_age_min": round(float(fit_age_min), 1),
        "fit_age_max": round(float(fit_age_max), 1),
        "domain_level": True,
        "portal": mapping,
    }


def _build_bc_anchors(root: Path, index: dict[str, Any]) -> list[dict[str, Any]]:
    fits = pd.read_csv(_input_path(root, "tmp/psp_anchor/psp_curve_fits.csv"))
    bins = pd.read_csv(_input_path(root, "tmp/psp_anchor/psp_age_bins.csv"))
    obs = pd.read_csv(
        _input_path(root, "tmp/psp_plot_observations.csv"), low_memory=False
    )
    portal = _bc_portal_map(index, obs)
    selected = fits[
        (fits["fit_method"].astype(str) == "binned_5param")
        & (fits["is_primary"].map(_bool))
        & (fits["volume_basis"].astype(str) == "total")
    ].copy()
    _require(len(selected) == 71, f"PSP primary total fits changed: {len(selected)}")
    anchors: list[dict[str, Any]] = []
    for _, row in selected.iterrows():
        params = {
            "b1": _number(row["b1"], "b1", str(row["fit_id"])),
            "b2": _number(row["b2"], "b2", str(row["fit_id"])),
            "b3": _number(row["b3"], "b3", str(row["fit_id"])),
            "b4": _number(row["b4"], "b4", str(row["fit_id"])),
        }
        values = _evaluate("rsyc5", params, np.arange(1, 201, dtype=float))
        quality, thin, failed = _quality_bc(row)
        params["_culmination_identified"] = _bool(row.get("culmination_identified", False))
        mapping = _bc_match(row, portal)
        anchor_id = (
            f"BC|{row['fit_level']}|{row['bec_zone']}|{row['group_key']}|total"
        )
        anchors.append(
            _anchor_record(
                province="BC",
                source=BC_SOURCE,
                anchor_id=anchor_id,
                level=str(row["fit_level"]),
                domain=str(row["bec_zone"]),
                group=str(row["group_key"]),
                model="rsyc5",
                params=params,
                values=values,
                observed=_psp_observed_bins(bins, row),
                quality=quality,
                thin=thin,
                failed=failed,
                flags=row.get("flags", ""),
                n_obs=int(row["n_obs"]),
                n_bins=int(row["n_bins_used"]),
                r2=_number(row["r2_bins_weighted"], "r2", str(row["fit_id"])),
                fit_age_min=_number(row["bin_age_min"], "bin_age_min", str(row["fit_id"])),
                fit_age_max=_number(row["bin_age_max"], "bin_age_max", str(row["fit_id"])),
                age_definition=BC_AGE_DEFINITION,
                basis_note=BC_BASIS_NOTE,
                mapping=mapping,
            )
        )
    _require(len({anchor["anchor_id"] for anchor in anchors}) == len(anchors), "duplicate BC anchor id")
    return anchors


def _build_qc_anchors(root: Path, index: dict[str, Any]) -> list[dict[str, Any]]:
    fits = pd.read_csv(_input_path(root, "tmp/qc_pep/qc_curve_fits.csv"))
    obs = _qc_fit_frame(
        pd.read_csv(_input_path(root, "tmp/qc_pep/qc_plot_observations.csv"), low_memory=False)
    )
    selected = fits[
        (fits["is_primary"].map(_bool)) & (fits["basis"].astype(str) == "total")
    ].copy()
    _require(len(selected) == 19, f"QC primary total fits changed: {len(selected)}")
    anchors: list[dict[str, Any]] = []
    for _, row in selected.iterrows():
        model = str(row["model"])
        params = _parse_params(row["params_json"], str(row["species_group"]))
        values = _evaluate(model, params, np.arange(1, 201, dtype=float))
        quality, thin, failed = _quality_qc(row)
        mapping = _qc_match(row, index)
        anchor_id = (
            f"QC|{row['eco_level']}|{row['species_group']}|{row['eco_name']}|total"
        )
        anchors.append(
            _anchor_record(
                province="QC",
                source=QC_SOURCE,
                anchor_id=anchor_id,
                level=str(row["eco_level"]),
                domain=str(row["eco_name"]),
                group=str(row["species_group"]),
                model=model,
                params=params,
                values=values,
                observed=_qc_observed_bins(obs, row),
                quality=quality,
                thin=thin,
                failed=failed,
                flags=row.get("flags", ""),
                n_obs=int(row["n_obs"]),
                n_bins=int(row["n_bins"]),
                r2=_number(row["r2"], "r2", str(row["eco_name"])),
                fit_age_min=_number(row["fit_age_min"], "fit_age_min", str(row["eco_name"])),
                fit_age_max=_number(row["fit_age_max"], "fit_age_max", str(row["eco_name"])),
                age_definition=QC_AGE_DEFINITION,
                basis_note=QC_BASIS_NOTE,
                mapping=mapping,
            )
        )
    _require(len({anchor["anchor_id"] for anchor in anchors}) == len(anchors), "duplicate QC anchor id")
    return anchors


def _build_payload(
    province: str, anchors: list[dict[str, Any]], source: str, inventory: dict[str, Any]
) -> dict[str, Any]:
    mapped = set()
    for anchor in anchors:
        mapped.update(anchor["portal"]["matched_curve_uids"])
    quality_counts = Counter(anchor["quality"] for anchor in anchors)
    generated = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "province": province,
        "province_label": {"BC": "British Columbia", "QC": "Quebec"}[province],
        "generated_utc": generated,
        "source": source,
        "count": len(anchors),
        "ages": [AGE_START, AGE_END],
        "age_definition": BC_AGE_DEFINITION if province == "BC" else QC_AGE_DEFINITION,
        "volume_basis": "total",
        "basis_note": BC_BASIS_NOTE if province == "BC" else QC_BASIS_NOTE,
        "labels": {
            "observed": True,
            "model_estimate": True,
            "policy_grade": False,
            "national_claim": False,
            "not_production": True,
        },
        "metadata": {
            "status": "diagnostic empirical cross-section fit; not a production curve",
            "not_production": True,
            "fit_form": BC_FIT_FORM if province == "BC" else QC_FIT_FORMS,
            "mapping_method": (
                "BC: tile dominant BEC zone from PSP visit counts; anchor remains "
                "domain-level. QC: province-wide group fit mapped to portal species "
                "groups. No tile-specific claim."
            ),
            "source_files": (
                [
                    "tmp/psp_anchor/psp_curve_fits.csv",
                    "tmp/psp_anchor/psp_age_bins.csv",
                    "tmp/psp_plot_observations.csv",
                ]
                if province == "BC"
                else [
                    "tmp/qc_pep/qc_curve_fits.csv",
                    "tmp/qc_pep/qc_pai_by_age.csv",
                    "tmp/qc_pep/qc_plot_observations.csv",
                ]
            ),
            "inventory": inventory,
            "quality_counts": dict(sorted(quality_counts.items())),
            "mapped_curve_count": len(mapped),
            "observed_bin_count": sum(len(anchor["observed"]) for anchor in anchors),
            "anchor_levels": dict(sorted(Counter(anchor["level"] for anchor in anchors).items())),
            "caveats": [
                CAVEAT,
                "Thin, monotone, unstable and flagged fits are retained with their "
                "status and drawn dashed; they are not recommended as anchors.",
                "QC total is under-bark taper volume; BC total is gross 7.5 cm+ "
                "whole-stem volume. The two bases are not interchangeable.",
                "A domain-level anchor is not a tile-specific curve; mapping uses the "
                "tile's dominant BEC/PEP sample and can be absent.",
            ],
        },
        "anchors": anchors,
    }


def build_payloads(root: Path, out_dir: Path) -> dict[str, dict[str, Any]]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    index_path = out_dir / "index.json"
    _require(index_path.is_file(), f"missing portal index: {index_path}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    _require(index.get("province") is None, "portal index unexpectedly carries a province")
    psp_inventory = {
        "candidate_subsets": 159,
        "accepted_primary_total": 71,
        "excluded_subsets": 88,
        "status_counts": {"ok": 13, "monotone": 23, "unstable": 35},
        "source": BC_SOURCE,
    }
    qc_inventory = {
        "primary_total_fits": 19,
        "group_total_fits": 3,
        "source": QC_SOURCE,
        "merchantable_published": False,
    }
    return {
        "BC": _build_payload("BC", _build_bc_anchors(root, index), BC_SOURCE, psp_inventory),
        "QC": _build_payload("QC", _build_qc_anchors(root, index), QC_SOURCE, qc_inventory),
    }


def payload_summary(payload: dict[str, Any], filename: str, sha256: str) -> dict[str, Any]:
    anchors = payload["anchors"]
    mapped = set()
    for anchor in anchors:
        mapped.update(anchor["portal"]["matched_curve_uids"])
    quality = Counter(anchor["quality"] for anchor in anchors)
    return {
        "province": payload["province"],
        "schema_version": payload["schema_version"],
        "artifact": payload["artifact"],
        "path": f"yield_curves/{filename}",
        "count": payload["count"],
        "anchor_count": len(anchors),
        "mapped_curve_count": len(mapped),
        "observed_bin_count": sum(len(anchor["observed"]) for anchor in anchors),
        "quality_counts": dict(sorted(quality.items())),
        "source": payload["source"],
        "age_definition": payload["age_definition"],
        "volume_basis": payload["volume_basis"],
        "note": payload["metadata"]["status"],
        "caveat": CAVEAT,
        "sha256": sha256,
    }


def _write_plot(payloads: dict[str, dict[str, Any]], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    selected = [
        ("BC", "zone_group", "IDF", "conifer_mixed"),
        ("BC", "zone_group", "ICH", "conifer_mixed"),
        ("BC", "zone_group", "SBS", "pine"),
        ("BC", "zone_group", "CWH", "conifer_mixed"),
        ("QC", "group", "ALL", "spruce_fir"),
        ("QC", "group", "ALL", "intolerant_hardwood"),
        ("QC", "group", "ALL", "cedar"),
    ]

    def find_anchor(province: str, level: str, domain: str, group: str) -> dict[str, Any]:
        for anchor in payloads[province]["anchors"]:
            if anchor["level"] == level and anchor["group"] == group and (
                anchor["domain"] == domain
            ):
                return anchor
        raise VSaneBuildError(f"missing static-plot anchor {province}/{level}/{domain}/{group}")

    fig, axes = plt.subplots(2, 4, figsize=(17.0, 9.2), constrained_layout=True)
    flat = axes.ravel()
    for ax, (province, level, domain, group) in zip(flat, selected):
        anchor = find_anchor(province, level, domain, group)
        ages = np.asarray(anchor["ages"], dtype=float)
        volume = np.asarray(anchor["v_sane"], dtype=float)
        observed = anchor["observed"]
        obs_age = np.asarray([row["age"] for row in observed], dtype=float)
        obs_med = np.asarray([row["median"] for row in observed], dtype=float)
        obs_p25 = np.asarray([row["p25"] for row in observed], dtype=float)
        obs_p75 = np.asarray([row["p75"] for row in observed], dtype=float)
        observed_mask = np.asarray([row["n"] >= 3 for row in observed], dtype=bool)
        if observed_mask.any():
            ax.errorbar(
                obs_age[observed_mask],
                obs_med[observed_mask],
                yerr=[
                    obs_med[observed_mask] - obs_p25[observed_mask],
                    obs_p75[observed_mask] - obs_med[observed_mask],
                ],
                fmt="o",
                ms=2.8,
                color="#8a8f89",
                ecolor="#b9bdb7",
                elinewidth=1.0,
                capsize=0,
                alpha=0.9,
                zorder=2,
                label="Observed 10-yr median / IQR",
            )
        line_style = "-" if anchor["line_style"] == "solid" else "--"
        ax.plot(ages, volume, color="#0b0b0b", lw=2.6, ls=line_style, zorder=4, label="Fitted V_sane")
        v100_age = 100
        ax.scatter(
            [v100_age],
            [anchor["v100"]],
            s=24,
            marker="o",
            facecolor="#f6f1e4",
            edgecolor="#0b0b0b",
            linewidth=1.1,
            zorder=6,
        )
        if anchor["peak_identified"]:
            ax.scatter(
                [anchor["peak_age"]],
                [anchor["peak"]],
                s=34,
                marker="D",
                color="#b34a22",
                edgecolor="white",
                linewidth=0.7,
                zorder=7,
            )
        ax.scatter(
            [anchor["cmai_age"]],
            [anchor["v_at_cmai"]],
            s=42,
            marker="^",
            color="#1f5d8a",
            edgecolor="white",
            linewidth=0.7,
            zorder=7,
        )
        ax.axvline(anchor["cmai_age"], color="#1f5d8a", lw=0.7, ls=":", alpha=0.55, zorder=1)
        if anchor["peak_identified"]:
            ax.axvline(anchor["peak_age"], color="#b34a22", lw=0.7, ls=":", alpha=0.45, zorder=1)

        domain_label = "ALL" if province == "QC" else anchor["domain"]
        title = f"{province} · {domain_label} · {anchor['group']}"
        ax.set_title(title, loc="left", fontsize=11, fontweight="bold", pad=6)
        ax.set_xlim(0, 205)
        ymax = max(
            10.0,
            float(np.nanmax(volume)),
            float(np.nanmax(obs_p75)) if len(obs_p75) else 0.0,
        )
        ax.set_ylim(0, ymax * 1.12)
        ax.grid(axis="y", color="#dddddd", lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=8.2, colors="#435347")
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        for spine in ("left", "bottom"):
            ax.spines[spine].set_color("#b8a57e")

        quality = anchor["quality"].upper()
        style = "solid" if anchor["line_style"] == "solid" else "dashed"
        peak_text = (
            "n/i"
            if not anchor["peak_identified"]
            else f"{anchor['peak']:.1f} @ {anchor['peak_age']} yr"
        )
        note = (
            f"V100 {anchor['v100']:.1f} m³/ha\n"
            f"Peak {peak_text}\n"
            f"CMAI {anchor['cmai']:.2f} m³/ha/yr @ {anchor['cmai_age']} yr\n"
            f"R² {anchor['r2']:.3f} · n {anchor['n_obs']:,}\n"
            f"{anchor['source']} · {quality} · {style}"
        )
        ax.text(
            0.985,
            0.03,
            note,
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=7.2,
            color="#2f3d34",
            bbox=dict(boxstyle="round,pad=0.32", facecolor="#fbf6e9", edgecolor="#d8cbb0", lw=0.6),
            zorder=9,
        )

    # Eighth cell: legend and reading notes so the panel grid stays balanced.
    legend_ax = flat[7]
    legend_ax.axis("off")
    legend_ax.text(
        0.02,
        0.98,
        "Reading the panels",
        transform=legend_ax.transAxes,
        va="top",
        fontsize=11,
        fontweight="bold",
    )
    legend_ax.text(
        0.02,
        0.88,
        "○  V100 (age 100)\n"
        "◇  fitted peak (only when identified)\n"
        "△  CMAI (maximum volume / age)\n"
        "●  observed 10-year median; bars are IQR\n"
        "—  fitted V_sane; dashed = thin/flagged",
        transform=legend_ax.transAxes,
        va="top",
        fontsize=8.4,
        linespacing=1.55,
        color="#2f3d34",
    )
    legend_ax.text(
        0.02,
        0.52,
        "BC = FAIB PSP cross-section; age is leading-species total age.\n"
        "QC = PEP cross-section; age is core-height age.\n"
        "These are empirical domain-level fits, not production curves.\n"
        "Thin, monotone and unstable fits are retained and flagged.",
        transform=legend_ax.transAxes,
        va="top",
        fontsize=7.8,
        linespacing=1.55,
        color="#5a665d",
    )
    for ax in flat:
        if ax is legend_ax:
            continue
        ax.set_xlabel("Age (years)", fontsize=8.4, color="#435347")
        ax.set_ylabel("Total volume (m³/ha)", fontsize=8.4, color="#435347")

    fig.suptitle(
        "V_sane empirical anchors — BC PSP / QC PEP cross-sections",
        fontsize=15,
        fontweight="bold",
        x=0.012,
        ha="left",
    )
    fig.text(
        0.988,
        0.012,
        "Diagnostic only · not a production curve, AAC, or policy claim",
        ha="right",
        va="bottom",
        fontsize=8.2,
        color="#7f2d18",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=190, facecolor="white")
    plt.close(fig)


def _anchor_table(payloads: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| province | level | domain | group | model | quality | thin | n | V100 | peak | peak age | CMAI | CMAI age | R2 | mapped curves |",
        "|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for province in ("BC", "QC"):
        for anchor in payloads[province]["anchors"]:
            peak = "not identified" if not anchor["peak_identified"] else f"{anchor['peak']:.1f}"
            lines.append(
                "| "
                + " | ".join(
                    [
                        province,
                        anchor["level"],
                        anchor["domain"],
                        anchor["group"],
                        anchor["model"],
                        anchor["quality"] + (" · thin" if anchor["thin"] else ""),
                        "yes" if anchor["thin"] else "no",
                        f"{anchor['n_obs']:,}",
                        f"{anchor['v100']:.1f}",
                        peak,
                        str(anchor["peak_age"]) if anchor["peak_identified"] else "—",
                        f"{anchor['cmai']:.2f}",
                        str(anchor["cmai_age"]),
                        f"{anchor['r2']:.3f}",
                        str(len(anchor["portal"]["matched_curve_uids"])),
                    ]
                )
                + " |"
            )
    return "\n".join(lines)


def _write_report(
    payloads: dict[str, dict[str, Any]],
    summaries: dict[str, dict[str, Any]],
    report_path: Path,
    plot_path: Path,
) -> None:
    key = [
        ("BC", "zone_group", "IDF", "conifer_mixed"),
        ("BC", "zone_group", "ICH", "conifer_mixed"),
        ("BC", "zone_group", "SBS", "pine"),
        ("BC", "zone_group", "CWH", "conifer_mixed"),
        ("QC", "group", "ALL", "spruce_fir"),
        ("QC", "group", "ALL", "intolerant_hardwood"),
        ("QC", "group", "ALL", "cedar"),
    ]
    key_rows = []
    for province, level, domain, group in key:
        anchor = next(
            item
            for item in payloads[province]["anchors"]
            if item["level"] == level and item["domain"] == domain and item["group"] == group
        )
        key_rows.append(
            f"| {province} | {anchor['domain']} | {anchor['group']} | {anchor['model']} | "
            f"{anchor['quality']}{' · thin' if anchor['thin'] else ''} | {anchor['n_obs']:,} | "
            f"{anchor['v100']:.1f} | {anchor['peak']:.1f} @ {anchor['peak_age']} | "
            f"{anchor['cmai']:.2f} @ {anchor['cmai_age']} | {anchor['r2']:.3f} | "
            f"{len(anchor['portal']['matched_curve_uids'])} |"
        )
    bc_mapped = summaries["BC"]["mapped_curve_count"]
    qc_mapped = summaries["QC"]["mapped_curve_count"]
    body = f"""# V_sane empirical anchor curves (BC PSP / QC PEP)

**Status:** diagnostic empirical cross-section fits. **Not production yield
curves, not a managed AAC, and not a policy or supply claim.**

## What was added

- `ui/public/data/yield_curves/sane_bc.json` (`{summaries['BC']['count']}` anchors, `{summaries['BC']['sha256'][:16]}…`)
- `ui/public/data/yield_curves/sane_qc.json` (`{summaries['QC']['count']}` anchors, `{summaries['QC']['sha256'][:16]}…`)
- `{plot_path.as_posix()}` — 7-panel inspection plot (4 BC + 3 QC)
- A BC/QC-only **V_sane anchor** toggle in the yield-curve explorer (default OFF)

The payloads carry ages 1–200, the fitted `v_sane` array, observed 10-year
binned medians with IQR and n, V100, peak and CMAI with ages, R², n, quality,
source, age definition, volume basis, and domain-level portal mapping.

## Key anchors

| province | domain | group | model | quality | n | V100 | peak m³/ha @ yr | CMAI m³/ha/yr @ yr | R² | mapped curves |
|---|---|---|---|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(key_rows)}

The four BC panels are the well-sampled zone × group fits; CWH
`conifer_mixed` is monotone and its peak is not identified. The QC group fits
are province-wide (domain `ALL`); cedar is thin/flagged and drawn dashed.

## Mapping

- BC anchors are **domain-level** BEC zone × group fits. A portal curve is
  matched only when its tile's dominant BEC zone (from PSP visit counts) is
  the anchor zone and its species group matches. The tile is not presented as
  the fit domain.
- QC `spruce_fir` maps to portal `spruce` + `fir`; `intolerant_hardwood` maps
  to `deciduous`; `cedar` has no matching portal group and is exposed as a
  domain-level curve only. `dom_bio` and `zone_veg` fits are domain-level and
  intentionally unmapped.
- A selected curve with no matching anchor shows `No V_sane anchor for this curve`.

## Caveats

- These are **cross-section** fits to PSP/PEP visits, not remeasured growth
  trajectories. Age scatter, species mixing, and multi-cohort stands remain.
- BC age is leading-species total age; QC age is core-height age. The two are
  not the same age definition.
- BC total is gross 7.5 cm+ whole-stem volume; QC total is under-bark taper
  volume (0.15 m stump, 0 cm tip). Do not compare the two bases as if equal.
- Individual 5-parameter coefficients are weakly identified (`b1` and shape
  terms trade off); V100 and the plateau are the stable quantities.
- `ok` means the fit converged with acceptable bin R² and no bound; it does
  **not** mean validated. `monotone`, `unstable`, `thin`, and `flagged` are
  retained and visibly flagged/dashed.
- Domain-level anchors are not tile-specific and do not replace v2/raw/v1.

## Full anchor table

{_anchor_table(payloads)}

## Reproduction

```bash
.venv/bin/python workflows/ui/build_v_sane_anchors.py
.venv/bin/python workflows/ui/export_yield_curves_ui.py
.venv/bin/python -m pytest -q tests/test_ui_v_sane_anchors.py
```
"""
    report_path.write_text(body, encoding="utf-8")


def write_bundle(root: Path, out_dir: Path) -> dict[str, dict[str, Any]]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    payloads = build_payloads(root, out_dir)
    summaries: dict[str, dict[str, Any]] = {}
    for province, filename in SANE_FILES.items():
        text = _dump_json(payloads[province])
        payload_bytes = text.encode("utf-8")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / filename).write_text(text, encoding="utf-8")
        sha = _sha256(payload_bytes)
        summaries[province] = payload_summary(payloads[province], filename, sha)

    artifact_dir = root / "tmp/v_sane_anchors"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    plot_path = artifact_dir / "v_sane_anchors.png"
    _write_plot(payloads, plot_path)
    # Keep a shared-workspace copy next to the diagnostic inputs for convenience.
    if root.parent != root:
        shared = root.parent / "tmp/v_sane_anchors"
        shared.mkdir(parents=True, exist_ok=True)
        shutil.copy2(plot_path, shared / plot_path.name)
    (artifact_dir / "payload_summary.json").write_text(
        json.dumps(summaries, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _write_report(payloads, summaries, root / "REPORT.md", plot_path.relative_to(root))
    (artifact_dir / "REPORT.md").write_text(
        (root / "REPORT.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return summaries


def check_bundle(root: Path, out_dir: Path) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    payloads = build_payloads(root, out_dir)
    result: dict[str, Any] = {"ok": True, "provinces": {}}
    for province, filename in SANE_FILES.items():
        path = out_dir / filename
        _require(path.is_file(), f"missing committed V_sane payload: {path}")
        committed_bytes = path.read_bytes()
        committed = json.loads(committed_bytes.decode("utf-8"))
        fresh = payloads[province]
        committed_core = {key: value for key, value in committed.items() if key != "generated_utc"}
        fresh_core = {key: value for key, value in fresh.items() if key != "generated_utc"}
        _require(committed_core == fresh_core, f"V_sane {province} payload is stale versus its sources")
        result["provinces"][province] = {
            "anchors": fresh["count"],
            "sha256": _sha256(committed_bytes),
        }
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--check", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_dir = args.out or (args.root / OUTPUT_DIR)
    if args.check:
        print(json.dumps(check_bundle(args.root, out_dir), indent=2))
        return 0
    summaries = write_bundle(args.root, out_dir)
    print(json.dumps(summaries, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
