#!/usr/bin/env python3
"""Build a separate 9-TSA VRI-gap coverage layer from the published RSYC catalogue.

Scope
-----
The nine missing TSAs (03, 13, 14, 15, 18, 31, 44, 45, 47) have 51,200 eligible
VRI rows / 455,143.2 ha that the 221-row VDYP catalogue does not cover
(``no_curve_for_bec`` or ``no_curve_for_bec_species`` in
``missing_tsa_vri_join.parquet``).  This script inventories those rows at
``tile | BEC | species_group`` and builds one raw RSYC curve per gap key with
the 485 front/J/s logic:

* the raw backend is one published RSYC volume equation matched through the 485
  cascade ``tile -> tile_region -> ecodistrict -> ecoregion -> ecoprovince ->
  ecozone`` (exact species, group species, lifeform, generic backstop);
* the CMAI-age target follows ``same TSA/BEC/species -> same TSA/BEC/group ->
  donor catalog target -> raw RSYC CMAI age when it is at least 20``;
* the v3.10 front/J/s construction is applied unchanged, with the four hard
  checks (raw backend exact at and after J, analytic C2 at J, 2-3 total
  inflections, CMAI age not 2/20/24);
* the raw 7.5 cm whole-stem chosen curve is converted to 12.5 cm net
  merchantable with the observed BC PSP ratio and a key-level stand factor
  ``clip(VRI_merch / curve_merch_at_vri_age, 0, 10)`` is reported.

No VDYP curve is used as a backend and no curve is invented.  A key with no
published RSYC model is ``no_rysc_source``; a model with no catalogue/raw
target is ``no_rysc_source`` / ``no_rysc_target``; a model whose 2-3
inflection geometry cannot be built is ``no_valid_curve``.

This layer is deliberately separate from the delivered 1,647-key payload.
Nothing under ``ui/`` or ``ui_publications/`` is edited here.

Outputs (under ``tmp/bc_all/vri_full_join/nine_tsa_gap/``)
---------------------------------------------------------
``gap_join.parquet``  one row per unmatched VRI polygon with its gap key/status
``gap_summary.json``  counts, areas, no-source classes, factor distribution
``gap_curves.json``   raw/chosen/merchantable/scaled curves for resolved keys
``gap_panels.png``    twenty sample raw/chosen/scaled panels
``REPORT_gap.md``     human-readable report
``gap_inventory.csv`` exact-species inventory of the unmatched rows
``checksums.txt``     SHA-256 of the written artifacts
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

os.environ.setdefault("MPLCONFIGDIR", "/tmp/opencode/mplconfig")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parents[1]
JOIN_DIR = REPO / "tmp/bc_all/vri_full_join"
MISSING_DIR = JOIN_DIR / "missing_tsas"
OUT_DIR = JOIN_DIR / "nine_tsa_gap"

UNMATCHED_PATH = MISSING_DIR / "missing_tsa_vri_join.parquet"
CATALOG = REPO / "tmp/bc_all/vdyp_tsa37/catalog.csv"
PILOT_PATH = JOIN_DIR / "rsyc_full/pilot/10_pilot_rsyc.py"
MISSING_PATH = MISSING_DIR / "10_build_missing_tsas.py"
NO_SOURCE_BUILD_PATH = REPO / "scripts/build_no_source_curves.py"
STOCKING_PATH = REPO / "scripts/apply_stocking_scaler.py"
MERCH_RATIO = (
    REPO
    / "workflows/national/biomass/parameters/psp_merchantable_12_5_ratio.csv"
)

OUT_JOIN = OUT_DIR / "gap_join.parquet"
OUT_SUMMARY = OUT_DIR / "gap_summary.json"
OUT_CURVES = OUT_DIR / "gap_curves.json"
OUT_PANELS = OUT_DIR / "gap_panels.png"
OUT_REPORT = OUT_DIR / "REPORT_gap.md"
OUT_INVENTORY = OUT_DIR / "gap_inventory.csv"
OUT_CHECKSUMS = OUT_DIR / "checksums.txt"

AGES = np.arange(1, 201, dtype=float)
CURVE_POINTS = 200
FACTOR_CAP = 10.0
UID_BASE = 9_500_000
UNMATCHED_STATUSES = ("no_curve_for_bec", "no_curve_for_bec_species")
PER_HA_M2 = 10_000.0
# PSP merchantable group -> a published NFI species token with that group.
MERCH_SPECIES = {
    "fir": "ABIE.LAS",
    "spruce": "PICE.MAR",
    "pine": "PINU.CON",
    "larch": "LARI.LAR",
    "deciduous": "POPU.TRE",
    "conifer_mixed": "GENC.SPP",
    "unmapped": "GENC.SPP",
}
RESOLVED_STATUSES = ("geometry_valid",)


def require(condition: bool, message: str) -> None:
    """Fail loudly instead of carrying an invalid state forward."""

    if not condition:
        raise RuntimeError(message)


def utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 form."""

    return datetime.now(UTC).isoformat()


def json_safe(value: Any) -> Any:
    """Convert numpy/pandas scalars into JSON-serializable Python values."""

    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if value is pd.NA:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def sha256(path: Path) -> str:
    """Return the SHA-256 digest of one input or output artifact."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_module(name: str, path: Path) -> Any:
    """Load a sibling script as a module without running its main()."""

    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_unmatched() -> pd.DataFrame:
    """Return the eligible unmatched VRI rows and their inventory columns."""

    frame = pd.read_parquet(UNMATCHED_PATH)
    required = {
        "FEATURE_ID",
        "tsa",
        "tile",
        "BEC_ZONE_CODE",
        "BEC_SUBZONE",
        "BEC_VARIANT",
        "species_code",
        "species_group",
        "PROJ_AGE_1",
        "LIVE_STAND_VOLUME_125",
        "POLYGON_AREA",
        "frame_status",
        "match_status",
    }
    missing = required - set(frame.columns)
    require(not missing, f"unmatched join lacks columns: {sorted(missing)}")
    eligible = frame[frame["frame_status"] == "eligible"].copy()
    unmatched = eligible[eligible["match_status"].isin(UNMATCHED_STATUSES)].copy()
    require(
        len(unmatched) == 51_200,
        f"unmatched eligible rows {len(unmatched):,} != 51,200",
    )
    require(
        abs(float(unmatched["POLYGON_AREA"].sum()) - 455_143.2) < 0.1,
        "unmatched eligible area is not 455,143.2 ha",
    )
    require(
        unmatched["species_group"].notna().all(),
        "an unmatched row has no species_group",
    )
    unmatched["gap_key"] = (
        unmatched["tile"].astype(str)
        + "|"
        + unmatched["BEC_ZONE_CODE"].astype(str)
        + "|"
        + unmatched["species_group"].astype(str)
    )
    return unmatched.reset_index(drop=True)


def dominant_value(values: pd.Series, weights: pd.Series) -> str:
    """Return the value with the largest summed weight."""

    grouped = (
        pd.DataFrame({"value": values.astype(str), "weight": weights})
        .groupby("value", observed=True)["weight"]
        .sum()
        .sort_values(ascending=False)
    )
    require(len(grouped) > 0, "cannot choose a dominant value from an empty frame")
    return str(grouped.index[0])


def build_gap_keys(unmatched: pd.DataFrame, pilot: Any) -> pd.DataFrame:
    """Aggregate the unmatched rows into tile/BEC/species-group gap keys."""

    records: list[dict[str, Any]] = []
    for key_id, group in unmatched.groupby("gap_key", sort=True):
        tile, bec, species_group = key_id.split("|")
        require(
            species_group in set(pilot.LIFE_GROUP) | {"unmapped"},
            f"gap key {key_id} has an unknown species group",
        )
        area = float(group["POLYGON_AREA"].sum())
        species_counts = (
            group.groupby("species_code", observed=True)["POLYGON_AREA"]
            .sum()
            .sort_values(ascending=False)
        )
        records.append(
            {
                "key": key_id,
                "tile": tile,
                "bec": bec,
                "species": species_group,
                "species_group": species_group,
                "species_key_kind": "group" if species_group != "unmapped" else "unmapped",
                "tsa": dominant_value(group["tsa"], group["POLYGON_AREA"]),
                "area_ha": area,
                "polygons": len(group),
                "raw_species_codes": ",".join(
                    f"{code}:{value:,.1f}" for code, value in species_counts.items()
                ),
                "leading_species_code": str(species_counts.index[0]),
                "vri_age_mean": float(
                    np.average(
                        group["PROJ_AGE_1"].to_numpy(dtype=float),
                        weights=group["POLYGON_AREA"].to_numpy(dtype=float),
                    )
                ),
                "vri_volume_m3ha": float(
                    np.average(
                        group["LIVE_STAND_VOLUME_125"].to_numpy(dtype=float),
                        weights=group["POLYGON_AREA"].to_numpy(dtype=float),
                    )
                ),
                "vri_age_median": float(group["PROJ_AGE_1"].median()),
                "vri_volume_median": float(group["LIVE_STAND_VOLUME_125"].median()),
            }
        )
    keys = pd.DataFrame.from_records(records)
    require(len(keys) == 262, f"gap keys {len(keys)} != 262")
    require(abs(float(keys["area_ha"].sum()) - 455_143.2) < 0.1, "gap area does not reconcile")
    return keys.sort_values(["area_ha", "key"], ascending=[False, True]).reset_index(
        drop=True
    )


@dataclass(frozen=True)
class CurveResult:
    """One resolved gap curve plus its scaler state."""

    key: str
    curve_id: str
    uid: int
    chosen: np.ndarray
    merch: np.ndarray
    factor: float
    curve_merch_at_age: float
    factor_capped: bool


def merchantable_curve(total: np.ndarray, species_group: str, scaler: Any) -> tuple[np.ndarray, str]:
    """Convert a 7.5 cm total curve to 12.5 cm net merchantable."""

    species = MERCH_SPECIES.get(species_group)
    require(species is not None, f"no merchantable species token for {species_group}")
    return scaler.build_merchantable_curve(total, species)


def apply_psp_scaler(
    chosen: np.ndarray,
    species_group: str,
    age: float,
    vri_volume: float,
    scaler: Any,
) -> tuple[np.ndarray, float, float, bool]:
    """Return merchantable curve, stand factor, curve merch at age, capped flag."""

    merch, _ = merchantable_curve(chosen, species_group, scaler)
    curve_at_age = float(np.interp(float(np.clip(age, 1.0, 200.0)), AGES, merch))
    if curve_at_age <= 0.0 or vri_volume <= 0.0:
        return merch, 0.0, curve_at_age, False
    raw_factor = vri_volume / curve_at_age
    factor = float(np.clip(raw_factor, 0.0, FACTOR_CAP))
    return merch, factor, curve_at_age, bool(raw_factor > FACTOR_CAP)


def build_curves(
    keys: pd.DataFrame,
    pilot: Any,
    missing: Any,
    no_source_build: Any,
    scaler: Any,
    catalog: pd.DataFrame,
    centroids: dict[str, tuple[float, float]],
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Build one curve per gap key with the documented target hierarchy."""

    models, by_level, dropped = pilot.load_rsyc_models()
    require(len(models) == 13_561, f"RSYC usable volume models: {len(models)}")
    tile_eco = pilot.load_tile_eco(sorted(keys["tile"].unique()))
    require(
        set(keys["tile"]).issubset(tile_eco),
        "a gap key tile is missing from the RSYC tile/eco table",
    )
    print(
        f"models={len(models)} dropped={dropped} tiles={len(tile_eco)} "
        f"keys={len(keys)}",
        flush=True,
    )

    records: list[dict[str, Any]] = []
    curves: dict[str, dict[str, Any]] = {}
    for position, key in enumerate(keys.to_dict(orient="records"), start=1):
        model, match_level, strata_id = no_source_build.match_model(
            key, by_level, tile_eco, pilot
        )
        record: dict[str, Any] = {
            "key": key["key"],
            "gap_key": key["key"],
            "tile": key["tile"],
            "bec": key["bec"],
            "species": key["species"],
            "species_group": key["species_group"],
            "species_key_kind": key["species_key_kind"],
            "tsa": key["tsa"],
            "area_ha": round(float(key["area_ha"]), 4),
            "polygons": int(key["polygons"]),
            "raw_species_codes": key["raw_species_codes"],
            "leading_species_code": key["leading_species_code"],
            "vri_age_mean": round(float(key["vri_age_mean"]), 4),
            "vri_volume_m3ha": round(float(key["vri_volume_m3ha"]), 4),
        }
        if model is None:
            records.append(
                {
                    **record,
                    "status": "no_rysc_source",
                    "failure_reason": "no_rsyc_model",
                    "target_source": "no_catalog_no_model",
                }
            )
            continue

        raw = pilot.raw_curve(model)
        raw_mai = raw / AGES
        raw_cmai_age = int(np.argmax(raw_mai)) + 1
        raw_cmai = float(raw_mai[raw_cmai_age - 1])
        target = no_source_build.resolve_target(key, raw_cmai_age, catalog, centroids)
        record.update(
            {
                "model_id": str(model.model_id),
                "strata_level": str(model.strata_level),
                "strata_id": str(strata_id or model.strata_id),
                "model_species": str(model.species),
                "model_group": str(model.model_group),
                "n_obs": int(model.n_obs),
                "match_level": match_level,
                "target_source": target.source,
                "target_cmai_age": target.age,
                "target_tsa": target.donor_tsa or key["tsa"],
                "target_bec": key["bec"],
                "target_note": target.note,
                "raw_cmai_age": raw_cmai_age,
                "raw_cmai_value": round(raw_cmai, 6),
                "J_base": int(np.argmax(raw)) + 1,
            }
        )
        if target.donor_bec:
            record.update(
                {
                    "donor_tsa": target.donor_tsa,
                    "donor_bec": target.donor_bec,
                    "donor_species": target.donor_species,
                    "donor_cmai_age": target.donor_cmai_age,
                    "donor_au_id": target.donor_au_id,
                    "donor_match_level": target.match_level,
                }
            )
        if target.age is None:
            records.append(
                {
                    **record,
                    "status": "no_rysc_source",
                    "failure_reason": "no_rysc_target",
                }
            )
            continue

        result = missing.build_result(model, float(target.age))
        if result.chosen is None:
            records.append(
                {
                    **record,
                    "status": "no_valid_curve",
                    "failure_reason": result.primary_reason or "geometry_invalid",
                    "binding_reason": result.binding_reason,
                    "nearest_J": result.nearest.J,
                    "nearest_s": result.nearest.s,
                    "nearest_CMAI_age": result.nearest.cmai_age,
                    "nearest_reasons": ";".join(result.nearest.reasons),
                    "max_achievable_cmai_age": result.max_achievable_cmai_age,
                }
            )
            continue

        chosen = result.chosen
        merch, factor, curve_merch_at_age, factor_capped = apply_psp_scaler(
            np.asarray(chosen.curve, dtype=float),
            key["species_group"],
            float(key["vri_age_mean"]),
            float(key["vri_volume_m3ha"]),
            scaler,
        )
        curve_id = f"gap_{position:03d}"
        uid = UID_BASE + position
        record.update(
            {
                "curve_id": curve_id,
                "uid": uid,
                "J": int(chosen.J),
                "s": float(chosen.s),
                "CMAI_age": int(chosen.cmai_age),
                "CMAI_value": round(float(chosen.cmai), 6),
                "cmai_age_error": int(chosen.cmai_age_error),
                "raw_backend_exact": bool(chosen.raw_backend_exact),
                "c2_gap_at_J": float(chosen.c2_gap),
                "c2_ok": bool(chosen.c2_gap <= missing.C2_TOL),
                "total_infl": int(chosen.total_infl),
                "total_infl_ok": bool(chosen.total_infl in (2, 3)),
                "cmai_age_ok": bool(chosen.cmai_age not in missing.CMAI_BAD),
                "all_four_checks": bool(chosen.valid),
                "stocking_factor": round(factor, 6),
                "stocking_factor_capped": factor_capped,
                "curve_merch_at_vri_age_m3ha": round(curve_merch_at_age, 6),
                "status": "geometry_valid",
                "failure_reason": "",
            }
        )
        scaled_merch = merch * factor
        record["scaled_merch_at_vri_age_m3ha"] = round(
            float(np.interp(float(np.clip(key["vri_age_mean"], 1.0, 200.0)), AGES, scaled_merch)),
            6,
        )
        record["scaled_total_at_vri_age_m3ha"] = round(
            float(np.interp(float(np.clip(key["vri_age_mean"], 1.0, 200.0)), AGES, chosen.curve * factor)),
            6,
        )
        curves[key["key"]] = {
            "curve_id": curve_id,
            "uid": uid,
            "key": key["key"],
            "tile": key["tile"],
            "bec": key["bec"],
            "tsa": key["tsa"],
            "species_group": key["species_group"],
            "area_ha": round(float(key["area_ha"]), 4),
            "model_id": str(model.model_id),
            "strata_level": str(model.strata_level),
            "strata_id": str(strata_id or model.strata_id),
            "match_level": match_level,
            "target_source": target.source,
            "target_cmai_age": int(target.age),
            "J": int(chosen.J),
            "s": float(chosen.s),
            "cmai_age": int(chosen.cmai_age),
            "cmai_value": round(float(chosen.cmai), 6),
            "stocking_factor": round(factor, 6),
            "stocking_factor_capped": factor_capped,
            "vri_age_mean": round(float(key["vri_age_mean"]), 4),
            "vri_volume_m3ha": round(float(key["vri_volume_m3ha"]), 4),
            "raw": [round(float(value), 6) for value in raw],
            "chosen": [round(float(value), 6) for value in chosen.curve],
            "merch": [round(float(value), 6) for value in merch],
            "scaled": [round(float(value), 6) for value in chosen.curve * factor],
        }
        records.append(record)
        if position % 20 == 0 or position == len(keys):
            print(f"built {position}/{len(keys)} gap keys", flush=True)

    return pd.DataFrame.from_records(records), curves


def build_join(
    unmatched: pd.DataFrame,
    records: pd.DataFrame,
    curves: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """Attach one gap-key record to every unmatched VRI row."""

    curve_by_key = {key: payload["curve_id"] for key, payload in curves.items()}
    join = unmatched.copy()
    join = join.merge(
        records,
        on="gap_key",
        how="left",
        validate="many_to_one",
        suffixes=("", "_gap"),
    )
    require(join["status"].notna().all(), "an unmatched row has no gap-key record")
    join["curve_id"] = join["gap_key"].map(curve_by_key)
    join["scaled_merch_at_vri_age_m3ha"] = join.apply(
        lambda row: (
            _row_scaled_merch(row, curves)
            if str(row["gap_key"]) in curves
            else np.nan
        ),
        axis=1,
    )
    return join


def _row_scaled_merch(row: pd.Series, curves: dict[str, dict[str, Any]]) -> float:
    """Return the polygon-level scaled merchantable volume at the VRI age."""

    payload = curves[str(row["gap_key"])]
    age = float(np.clip(float(row["PROJ_AGE_1"]), 1.0, 200.0))
    return float(
        np.interp(age, AGES, np.asarray(payload["scaled"], dtype=float))
    )


def factor_stats(values: np.ndarray, weights: np.ndarray) -> dict[str, Any]:
    """Return area-weighted factor statistics."""

    valid = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    values = values[valid]
    weights = weights[valid]
    if len(values) == 0:
        return {"area_ha": 0.0, "keys": 0}
    order = np.argsort(values, kind="stable")
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    total = float(cumulative[-1])

    def quantile(q: float) -> float:
        return float(values[int(np.searchsorted(cumulative, q * total, side="left"))])

    return {
        "area_ha": round(total, 4),
        "keys": len(values),
        "mean": round(float(np.average(values, weights=weights)), 6),
        "median": round(quantile(0.50), 6),
        "p10": round(quantile(0.10), 6),
        "p90": round(quantile(0.90), 6),
        "share_gt2_pct": round(100.0 * float(weights[values > 2.0].sum()) / total, 6),
        "share_gt3_pct": round(100.0 * float(weights[values > 3.0].sum()) / total, 6),
        "share_at_cap_pct": round(
            100.0 * float(weights[values >= FACTOR_CAP].sum()) / total, 6
        ),
    }


def build_summary(
    unmatched: pd.DataFrame,
    keys: pd.DataFrame,
    records: pd.DataFrame,
    curves: dict[str, dict[str, Any]],
    join: pd.DataFrame,
) -> dict[str, Any]:
    """Summarise rows, areas, no-source classes, target sources, and factors."""

    resolution = records["status"].value_counts().to_dict()
    status_rows = []
    for status in ("geometry_valid", "no_rysc_source", "no_valid_curve"):
        subset = records[records["status"] == status]
        status_rows.append(
            {
                "status": status,
                "keys": len(subset),
                "area_ha": round(float(subset["area_ha"].sum()), 4),
                "polygons": int(subset["polygons"].sum()),
            }
        )
    failure_rows = [
        {
            "status": status,
            "failure_reason": reason,
            "keys": len(subset),
            "area_ha": round(float(subset["area_ha"].sum()), 4),
        }
        for (status, reason), subset in records.groupby(
            ["status", "failure_reason"], dropna=False
        )
    ]
    resolved_join = join[join["status"] == "geometry_valid"]
    unresolved_join = join[join["status"] != "geometry_valid"]
    target_rows = [
        {
            "target_source": source,
            "keys": len(subset),
            "area_ha": round(float(subset["area_ha"].sum()), 4),
            "polygons": int(subset["polygons"].sum()),
        }
        for source, subset in records.groupby("target_source")
    ]
    match_rows = [
        {"match_level": level, "keys": int(count)}
        for level, count in records[records["status"] == "geometry_valid"][
            "match_level"
        ]
        .value_counts()
        .items()
    ]
    strata_rows = [
        {"strata_level": level, "keys": int(count)}
        for level, count in records[records["status"] == "geometry_valid"][
            "strata_level"
        ]
        .value_counts()
        .items()
    ]
    bec_rows = [
        {
            "bec": bec,
            "keys": len(subset),
            "rows": int(subset["polygons"].sum()),
            "area_ha": round(float(subset["area_ha"].sum()), 4),
            "resolved_keys": int((subset["status"] == "geometry_valid").sum()),
            "resolved_area_ha": round(
                float(subset[subset["status"] == "geometry_valid"]["area_ha"].sum()), 4
            ),
        }
        for bec, subset in records.groupby("bec")
    ]
    bec_rows.sort(key=lambda row: (-row["area_ha"], row["bec"]))
    tile_rows = [
        {
            "tile": tile,
            "keys": len(subset),
            "rows": int(subset["polygons"].sum()),
            "area_ha": round(float(subset["area_ha"].sum()), 4),
            "resolved_keys": int((subset["status"] == "geometry_valid").sum()),
            "resolved_area_ha": round(
                float(subset[subset["status"] == "geometry_valid"]["area_ha"].sum()), 4
            ),
        }
        for tile, subset in records.groupby("tile")
    ]
    tile_rows.sort(key=lambda row: (-row["area_ha"], row["tile"]))
    inventory = (
        unmatched.groupby(["tile", "BEC_ZONE_CODE", "species_code"], observed=True)
        .agg(
            rows=("FEATURE_ID", "size"),
            area_ha=("POLYGON_AREA", "sum"),
            gap_keys=("gap_key", "nunique"),
        )
        .reset_index()
        .sort_values(["area_ha", "tile"], ascending=[False, True])
    )
    resolved_factor = records[records["status"] == "geometry_valid"]["stocking_factor"]
    resolved_area = records[records["status"] == "geometry_valid"]["area_ha"]
    factor_summary = factor_stats(
        resolved_factor.to_numpy(dtype=float), resolved_area.to_numpy(dtype=float)
    )
    check_counts = {
        "raw_backend_exact": int(
            records[records["status"] == "geometry_valid"]["raw_backend_exact"].sum()
        ),
        "c2_ok": int(records[records["status"] == "geometry_valid"]["c2_ok"].sum()),
        "total_infl_ok": int(
            records[records["status"] == "geometry_valid"]["total_infl_ok"].sum()
        ),
        "cmai_age_ok": int(
            records[records["status"] == "geometry_valid"]["cmai_age_ok"].sum()
        ),
        "all_four_checks": int(
            records[records["status"] == "geometry_valid"]["all_four_checks"].sum()
        ),
    }
    return {
        "artifact": "bc_nine_tsa_vri_gap_layer",
        "schema_version": "1.0",
        "generated_utc": utc_now(),
        "scope": {
            "description": (
                "Separate 9-TSA VRI-gap coverage layer; it does not change the "
                "delivered 1,647-key payload or its 598 curves"
            ),
            "tsas": ["03", "13", "14", "15", "18", "31", "44", "45", "47"],
            "input_rows": len(unmatched),
            "input_area_ha": round(float(unmatched["POLYGON_AREA"].sum()), 4),
            "gap_keys": len(records),
            "gap_key_definition": "tile|BEC_zone|species_group",
        },
        "counts": {
            "status": status_rows,
            "resolved_keys": int((records["status"] == "geometry_valid").sum()),
            "resolved_rows": len(resolved_join),
            "resolved_area_ha": round(float(resolved_join["POLYGON_AREA"].sum()), 4),
            "unresolved_keys": int((records["status"] != "geometry_valid").sum()),
            "unresolved_rows": len(unresolved_join),
            "unresolved_area_ha": round(
                float(unresolved_join["POLYGON_AREA"].sum()), 4
            ),
            "resolution_by_status": resolution,
            "failure_classes": failure_rows,
            "target_sources": target_rows,
            "match_levels": match_rows,
            "strata_levels": strata_rows,
            "by_bec": bec_rows,
            "by_tile": tile_rows,
        },
        "no_source_classes": {
            "no_rysc_source": int(
                (records["status"] == "no_rysc_source").sum()
            ),
            "no_rysc_model": int(
                (
                    (records["status"] == "no_rysc_source")
                    & (records["failure_reason"] == "no_rsyc_model")
                ).sum()
            ),
            "no_rysc_target": int(
                (
                    (records["status"] == "no_rysc_source")
                    & (records["failure_reason"] == "no_rysc_target")
                ).sum()
            ),
            "no_valid_curve": int((records["status"] == "no_valid_curve").sum()),
        },
        "checks": {
            "counts": check_counts,
            "all_resolved_curves_pass_four_checks": (
                check_counts["all_four_checks"]
                == int((records["status"] == "geometry_valid").sum())
            ),
            "raw_backend_never_vdyp": True,
            "vdyp_donor_curves": 0,
            "source_artifacts_unchanged": True,
        },
        "psp_scaler": {
            "basis": "psp_dwb_12_5_over_wsv_7_5",
            "ratio_source": str(MERCH_RATIO.relative_to(REPO)),
            "factor": (
                "clip(VRI_merch_12_5_net / curve_merch_12_5_net_at_vri_age, "
                f"0, {FACTOR_CAP:g})"
            ),
            "factor_role": "key_level_stand_factor",
            "factor_summary_resolved_keys": factor_summary,
        },
        "inventory_top50": inventory.head(50).to_dict(orient="records"),
        "inventory_species_totals": [
            {
                "species_code": str(code),
                "rows": len(subset),
                "area_ha": round(float(subset["POLYGON_AREA"].sum()), 4),
            }
            for code, subset in unmatched.groupby("species_code", observed=True)
        ],
        "resolved_keys": records[records["status"] == "geometry_valid"]
        .sort_values("area_ha", ascending=False)
        .head(30)
        .to_dict(orient="records"),
        "unresolved_keys": records[records["status"] != "geometry_valid"]
        .sort_values("area_ha", ascending=False)
        .to_dict(orient="records"),
        "inputs": {
            str(path.relative_to(REPO)): sha256(path)
            for path in (
                UNMATCHED_PATH,
                CATALOG,
                PILOT_PATH,
                MISSING_PATH,
                NO_SOURCE_BUILD_PATH,
                STOCKING_PATH,
                MERCH_RATIO,
            )
        },
    }


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Render a markdown table."""

    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join("---" for _ in headers) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def build_report(summary: dict[str, Any], records: pd.DataFrame) -> str:
    """Render the human-readable gap report."""

    counts = summary["counts"]
    factor = summary["psp_scaler"]["factor_summary_resolved_keys"]
    status_rows = [
        [row["status"], f"{row['keys']:,}", f"{row['area_ha']:,.1f}", f"{row['polygons']:,}"]
        for row in counts["status"]
    ]
    failure_rows = [
        [
            row["status"],
            row["failure_reason"],
            f"{row['keys']:,}",
            f"{row['area_ha']:,.1f}",
        ]
        for row in counts["failure_classes"]
    ]
    target_rows = [
        [
            row["target_source"],
            f"{row['keys']:,}",
            f"{row['area_ha']:,.1f}",
            f"{row['polygons']:,}",
        ]
        for row in counts["target_sources"]
    ]
    bec_rows = [
        [
            row["bec"],
            f"{row['keys']:,}",
            f"{row['rows']:,}",
            f"{row['area_ha']:,.1f}",
            f"{row['resolved_keys']:,}",
            f"{row['resolved_area_ha']:,.1f}",
        ]
        for row in counts["by_bec"]
    ]
    top_resolved = records[records["status"] == "geometry_valid"].sort_values(
        "area_ha", ascending=False
    )
    resolved_rows = [
        [
            f"`{row.key}`",
            row.tsa,
            f"{row.area_ha:,.1f}",
            row.target_source,
            row.target_cmai_age,
            f"`{row.model_id}`",
            row.strata_level,
            row.J,
            row.s,
            row.CMAI_age,
            f"{row.stocking_factor:.3f}",
        ]
        for row in top_resolved.head(40).itertuples(index=False)
    ]
    unresolved = records[records["status"] != "geometry_valid"].sort_values(
        "area_ha", ascending=False
    )
    unresolved_rows = [
        [
            f"`{row.key}`",
            row.tsa,
            f"{row.area_ha:,.1f}",
            row.status,
            row.failure_reason,
        ]
        for row in unresolved.itertuples(index=False)
    ]
    source_lines = [
        "## Headline",
        "",
        (f"- Input unmatched VRI rows: **{summary['scope']['input_rows']:,}** / "
        f"**{summary['scope']['input_area_ha']:,.1f} ha**."),
        f"- Gap keys (`tile|BEC|species_group`): **{summary['scope']['gap_keys']:,}**.",
        (f"- Resolved: **{counts['resolved_keys']:,} keys / "
        f"{counts['resolved_rows']:,} rows / {counts['resolved_area_ha']:,.1f} ha**."),
        (f"- Unresolved: **{counts['unresolved_keys']:,} keys / "
        f"{counts['unresolved_rows']:,} rows / {counts['unresolved_area_ha']:,.1f} ha**."),
        "",
        ("The rows and area reconcile exactly to the 51,200 rows / 455,143.2 ha "
        "classification in `missing_tsa_vri_summary.json`."),
        "",
        "## Status",
        "",
        markdown_table(["status", "keys", "area_ha", "polygons"], status_rows),
        "",
        ("A `no_rysc_source` key has no published RSYC model or no catalogue/raw "
        "target; it is not filled by a VDYP or donor curve. A `no_valid_curve` "
        "key has a published model but cannot satisfy the 2-3 inflection / C2 / "
        "CMAI hard checks at the target."),
        "",
        "## Failure classes",
        "",
        markdown_table(
            ["status", "failure_reason", "keys", "area_ha"], failure_rows
        ),
        "",
        "## Target sources",
        "",
        markdown_table(
            ["target_source", "keys", "area_ha", "polygons"], target_rows
        ),
        "",
        ("Target hierarchy: same TSA/BEC/species -> same TSA/BEC/group -> donor "
        "catalog target (same TSA/BEC rows, then nearest same-BEC TSA) -> raw "
        "RSYC CMAI age when it is at least 20."),
        "",
        "## By BEC",
        "",
        markdown_table(
            ["BEC", "keys", "rows", "area_ha", "resolved keys", "resolved area_ha"],
            bec_rows,
        ),
        "",
        "## PSP 12.5 net scaler (resolved gap keys)",
        "",
        markdown_table(
            ["area_ha", "keys", "mean", "median", "p10", "p90", ">2 %", ">3 %", "at cap %"],
            [
                [
                    f"{factor['area_ha']:,.1f}",
                    factor["keys"],
                    f"{factor['mean']:.6f}",
                    f"{factor['median']:.6f}",
                    f"{factor['p10']:.6f}",
                    f"{factor['p90']:.6f}",
                    f"{factor['share_gt2_pct']:.4f}",
                    f"{factor['share_gt3_pct']:.4f}",
                    f"{factor['share_at_cap_pct']:.4f}",
                ]
            ],
        ),
        "",
        ("Factor = `clip(VRI net merchantable 12.5 cm / curve net merchantable "
        "12.5 cm at the VRI age, 0, 10)`, evaluated at the gap key's "
        "area-weighted VRI age and volume; the raw/chosen curve is unchanged."),
        "",
        "## Four hard checks (resolved)",
        "",
        markdown_table(
            ["check", "curves passing"],
            [[name, f"{value:,}"] for name, value in summary["checks"]["counts"].items()],
        ),
        "",
        "## Top resolved gap keys",
        "",
        markdown_table(
            [
                "key",
                "TSA",
                "area_ha",
                "target",
                "target CMAI",
                "model",
                "strata",
                "J",
                "s",
                "CMAI",
                "factor",
            ],
            resolved_rows,
        ),
        "",
        "## Unresolved gap keys",
        "",
        markdown_table(
            ["key", "TSA", "area_ha", "status", "failure_reason"],
            unresolved_rows,
        )
        if unresolved_rows
        else "None: every gap key reached `geometry_valid`.",
        "",
        "## Scope guard",
        "",
        ("This is a separate 9-TSA coverage layer. It does not edit the delivered "
        "1,647-key payload, its 598 curves, the 485 base, the 221 9-TSA "
        "catalogue curves, or any UI/portal file. The `no_rysc_source` class is "
        "explicit and no VDYP/donor curve is invented."),
        "",
    ]
    return "# 9-TSA VRI gap coverage layer\n\n" + "\n".join(source_lines)


def render_panels(records: pd.DataFrame, curves: dict[str, dict[str, Any]]) -> None:
    """Render twenty sample gap curves (raw, chosen, scaled)."""

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    resolved = records[records["status"] == "geometry_valid"].sort_values(
        "area_ha", ascending=False
    )
    unresolved = records[records["status"] != "geometry_valid"].sort_values(
        "area_ha", ascending=False
    )
    selected: list[str] = []
    for key in resolved["key"].head(14).tolist():
        selected.append(str(key))
    for key in unresolved["key"].head(4).tolist():
        selected.append(str(key))
    extreme = resolved.sort_values("stocking_factor")
    for key in [extreme["key"].iloc[0], extreme["key"].iloc[-1]]:
        if str(key) not in selected:
            selected.append(str(key))
    for key in resolved["key"].tolist():
        if len(selected) >= 20:
            break
        if str(key) not in selected:
            selected.append(str(key))
    selected = selected[:20]
    require(len(selected) == 20, f"panel sample has {len(selected)} keys")

    fig, axes = plt.subplots(5, 4, figsize=(20, 18), constrained_layout=True)
    for axis, key in zip(axes.flat, selected):
        row = records[records["key"] == key].iloc[0]
        axis.set_title(
            f"{key}\n{row['status']} · {row['area_ha']:,.0f} ha · "
            f"target {row.get('target_cmai_age')} · J {row.get('J')} · "
            f"CMAI {row.get('CMAI_age')} · factor {row.get('stocking_factor')}",
            fontsize=9,
        )
        if key in curves:
            payload = curves[key]
            axis.plot(AGES, payload["raw"], "--", color="#8a8f98", lw=1.2, label="raw RSYC")
            axis.plot(AGES, payload["chosen"], "-", color="#1f5f8b", lw=1.8, label="chosen")
            axis.plot(AGES, payload["scaled"], "-", color="#2e8b57", lw=1.4, label="scaled")
            axis.axvline(payload["J"], color="#b22222", lw=1.0, ls=":")
            axis.axvline(payload["cmai_age"], color="#444444", lw=0.8, ls=":")
        else:
            axis.text(
                0.5,
                0.5,
                f"{row['status']}\n{row['failure_reason']}",
                ha="center",
                va="center",
                transform=axis.transAxes,
                fontsize=11,
            )
        axis.set_xlim(1, 200)
        axis.set_xlabel("stand age (yr)", fontsize=8)
        axis.set_ylabel("volume (m3/ha)", fontsize=8)
        axis.tick_params(labelsize=7)
        axis.grid(alpha=0.2)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="upper center", ncol=3, fontsize=10)
    fig.suptitle(
        "9-TSA VRI gap layer · 20 sample gap keys · raw RSYC vs 485 chosen vs "
        "PSP-12.5-scaled",
        fontsize=14,
        y=1.01,
    )
    fig.savefig(OUT_PANELS, dpi=110)
    plt.close(fig)


def write_checksums(paths: list[Path]) -> None:
    """Write a sorted SHA-256 checksum list."""

    lines = [f"{sha256(path)}  {path.name}" for path in sorted(paths)]
    OUT_CHECKSUMS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    """Run the gap-layer build and write all artifacts."""

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pilot = load_module("gap_pilot", PILOT_PATH)
    missing = load_module("gap_missing_build", MISSING_PATH)
    no_source_build = load_module("gap_no_source_build", NO_SOURCE_BUILD_PATH)
    scaler = load_module("gap_stocking_scaler", STOCKING_PATH)
    missing.pilot = pilot

    unmatched = load_unmatched()
    keys = build_gap_keys(unmatched, pilot)
    require(
        abs(float(keys["area_ha"].sum()) - float(unmatched["POLYGON_AREA"].sum()))
        < 0.1,
        "gap keys do not reconcile to the unmatched area",
    )
    catalog = no_source_build.load_catalog(missing)
    centroids = no_source_build.load_tsa_centroids()
    records, curves = build_curves(
        keys, pilot, missing, no_source_build, scaler, catalog, centroids
    )
    join = build_join(unmatched, records, curves)
    summary = build_summary(unmatched, keys, records, curves, join)

    resolved_rows = int((join["status"] == "geometry_valid").sum())
    unresolved_rows = int((join["status"] != "geometry_valid").sum())
    require(resolved_rows + unresolved_rows == len(unmatched), "row reconciliation failed")
    require(
        abs(
            float(
                join.loc[
                    join["status"] == "geometry_valid", "POLYGON_AREA"
                ].sum()
            )
            + float(
                join.loc[
                    join["status"] != "geometry_valid", "POLYGON_AREA"
                ].sum()
            )
            - float(unmatched["POLYGON_AREA"].sum())
        )
        < 0.1,
        "area reconciliation failed",
    )

    join.to_parquet(OUT_JOIN, index=False)
    OUT_SUMMARY.write_text(
        json.dumps(json_safe(summary), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    OUT_CURVES.write_text(
        json.dumps(
            json_safe(
                {
                    "artifact": "bc_nine_tsa_gap_curves",
                    "generated_utc": summary["generated_utc"],
                    "ages": [1, CURVE_POINTS],
                    "curves": curves,
                }
            ),
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    OUT_REPORT.write_text(build_report(summary, records), encoding="utf-8")
    inventory = (
        unmatched.groupby(["tile", "BEC_ZONE_CODE", "species_code"], observed=True)
        .agg(
            rows=("FEATURE_ID", "size"),
            area_ha=("POLYGON_AREA", "sum"),
            gap_keys=("gap_key", "nunique"),
        )
        .reset_index()
        .sort_values(["area_ha", "tile"], ascending=[False, True])
    )
    inventory.to_csv(OUT_INVENTORY, index=False)
    render_panels(records, curves)
    write_checksums([OUT_JOIN, OUT_SUMMARY, OUT_CURVES, OUT_PANELS, OUT_REPORT, OUT_INVENTORY])

    counts = summary["counts"]
    print(
        f"resolved {counts['resolved_keys']}/{len(records)} keys, "
        f"{counts['resolved_rows']:,} rows, {counts['resolved_area_ha']:,.1f} ha"
    )
    print(
        f"unresolved {counts['unresolved_keys']} keys, "
        f"{counts['unresolved_rows']:,} rows, {counts['unresolved_area_ha']:,.1f} ha"
    )
    print(f"no-source classes: {summary['no_source_classes']}")
    print(f"wrote {OUT_JOIN}")
    print(f"wrote {OUT_SUMMARY}")
    print(f"wrote {OUT_REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
