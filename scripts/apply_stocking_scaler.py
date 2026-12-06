#!/usr/bin/env python3
"""Apply a per-polygon stocking scaler to the final BC RYSC yield layer.

Basis
-----
* ``LIVE_STAND_VOLUME_125`` is VRI **net merchantable 12.5 cm** volume (m3/ha):
  30 cm stump, 10 cm top DIB, net of BEC decay/waste/breakage.
* The final ``chosen`` curves are **total 7.5 cm whole-stem gross** volume
  (m3/ha), not merchantable volume.
* The curve total is converted to 12.5 cm net merchantable with the observed
  BC PSP basis ratio ``VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5)`` by species group
  and volume class (``workflows.national.biomass.merchantable_12_5``).  This
  is a measured conversion, not the Boudewyn Table 14 total-to-merchantable
  model: Table 14 expects the full live-tree total, while the curve is already
  a 7.5 cm whole-stem volume.  Gross and net are never compared directly.

Per polygon
-----------
1. Interpolate the current delivery ``chosen`` curve at the VRI age, clipped to
   1..200.
2. Convert that curve total to 12.5 cm net merchantable with the PSP ratio
   table (species group x whole-stem volume class).
3. ``stocking_factor = clip(VRI_merch / curve_merch_at_age, 0.0, 10.0)``.
   This is a stand-level level/stocking factor: it can lower or raise the
   whole curve toward the observed VRI level.  It may exceed 2 where the RSYC
   curve is below the observed VRI; the raw curve is not refit.  If the curve
   merchantable is <= 0 or VRI is missing/0, the factor is 0 and the polygon
   is flagged ``no_factor``.
4. ``scaled_total(a) = curve_total(a) * factor`` and
   ``scaled_merch(a) = curve_merch(a) * factor``.
5. Report the scaled volume at the VRI age and at the WS4 rotation age.  The
   WS4 rotation is the integer age of maximum mean annual increment on the
   chosen total curve, capped to 40..200, matching
   ``workflows/national/facilities/ws4_sustainable_119m.compute_rotation_table``.
   If no positive MAI exists, the curve CMAI age is used and the fallback is
   recorded.
6. Report area-weighted results for the full frame, the stocked subset
   (``BASAL_AREA >= 15`` and ``CROWN_CLOSURE >= 30``), the high-volume subset
   (``LIVE_STAND_VOLUME_125 >= 150``), and the sparse subset (``< 50``).

The current delivery curve is resolved from the polygon ``final_key`` through
the payload key table, so the scaler is applied to the same ``chosen`` array the
viewer shows.  The legacy ``curve_uid`` in the polygon join is retained for
audit but is not used to select the current curve; it belongs to the earlier
NEW-fit assignment.

Outputs (under ``tmp/bc_all/vri_full_join/stocking/``)
------------------------------------------------------
``scaled_polygon_join.parquet``
    One row per eligible VRI polygon with the factor, VRI/curve/scaled
    merchantable volumes, WS4 rotation, and flags.
``stocking_summary.json``
    Area-weighted factor distribution, cap/no-factor shares, unscaled and
    scaled estate volumes, VRI comparison, and by-TSA/BEC/species tables.
``stocking_curve_metadata.csv``
    Per-curve species, ecozone, merchantable-ecozone fallback, and rotation.
``REPORT_stocking.md``
    Human-readable method, distribution, volume change, and rankings.

``--publish`` also adds the key-level stocking metadata to both the UI and
national-portal payloads.  Curve arrays are never modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

POLYGON_JOIN = REPO / "tmp/bc_all/vri_full_join/final/final_polygon_join.parquet"
CURVES_PAYLOAD = REPO / "ui/public/data/yield_curves/final_bc_layer.json"
PORTAL_PAYLOAD = (
    REPO
    / "ui_publications/national-portal-v4.21/public/data/yield_curves/final_bc_layer.json"
)
UI_COVERAGE = REPO / "ui/public/bc_vri_final_coverage.json"
PORTAL_COVERAGE = (
    REPO / "ui_publications/national-portal-v4.21/public/bc_vri_final_coverage.json"
)
BASE_METRICS = REPO / "tmp/bc_all/v3/v310_delivery/v310_metrics.csv"
RSYC_ONSET = REPO / "tmp/rsyc_scanfi/rsyc_onset.csv"
MISSING_TSA_CURVES = (
    REPO / "tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_curves.json"
)
NO_SOURCE_CURVES = REPO / "tmp/bc_all/vri_full_join/assembly/no_source_build.json"

STOCKING_DIR = REPO / "tmp/bc_all/vri_full_join/stocking"
OUT_PARQUET = STOCKING_DIR / "scaled_polygon_join.parquet"
OUT_SUMMARY = STOCKING_DIR / "stocking_summary.json"
OUT_REPORT = STOCKING_DIR / "REPORT_stocking.md"
OUT_CURVE_METADATA = STOCKING_DIR / "stocking_curve_metadata.csv"

EXPECTED_ELIGIBLE_POLYGONS = 4_240_756
EXPECTED_ELIGIBLE_AREA_HA = 47_523_330.7
EXPECTED_KEYS = 1_647
AGES = np.arange(1, 201, dtype=float)
CURVE_POINTS = 200
ROTATION_MIN = 40
ROTATION_MAX = 200
FACTOR_CAP = 10.0
EPSILON = 1e-12

VRI_GDB = Path(
    "/srv/shared-data/gep/ws4/femic/external/femic-public-data/data/bc/vri/2025/"
    "VEG_COMP_LYR_R1_POLY_2025.gdb"
)
VRI_LAYER = "VEG_COMP_LYR_R1_POLY"
STOCKED_MIN_BASAL_AREA = 15.0
STOCKED_MIN_CROWN_CLOSURE = 30.0
HIGH_VOLUME_MIN = 150.0
SPARSE_VOLUME_MAX = 50.0
MERCH_BASIS = "psp_dwb_12_5_over_wsv_7_5"

ECOTONE_TO_CODE = {
    "Montane Cordillera": 14,
    "Pacific Maritime": 13,
    "Boreal Cordillera": 12,
    "Boreal Plains": 9,
    "Taiga Plains": 4,
}
PACIFIC_BEC = frozenset({"CWH", "MH", "CDF", "CMA"})
MONTANE_BEC = frozenset({"ESSF", "ICH", "IDF", "MS", "PP", "SBPS", "BG", "IMA"})
BOREAL_BEC = frozenset({"BWBS", "SWB"})
BOREAL_ECOTONES = frozenset({"Boreal Plains", "Boreal Cordillera", "Taiga Plains"})
GROUP_SPECIES = {
    "pine": "PINU.CON",
    "spruce": "PICE.GLA",
    "fir": "PSEU.MEN",
    "deciduous": "POPU.TRE",
    "larch": "LARI.LAR",
    "conifer_mixed": "GENC.SPP",
    "other_conifer": "GENC.SPP",
    "unmapped": "GENC.SPP",
    "other": "GENC.SPP",
}
SINGLE_SPECIES = {
    "generic": "GENC.SPP",
    "coniferous": "GENC.SPP",
    "broadleaf": "GENH.SPP",
}
NO_SOURCE_MODEL_PATTERN = re.compile(
    r"rsyc_volume_national_(?:tile|ecoprovince|ecoregion|ecodistrict)_"
    r"(generic|coniferous|broadleaf|[a-z]+_[a-z]+)_"
)

LOG_HANDLE = None


def log(message: str) -> None:
    stamp = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{stamp}] {message}"
    print(line, flush=True)
    if LOG_HANDLE is not None:
        LOG_HANDLE.write(line + "\n")
        LOG_HANDLE.flush()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc_now() -> str:
    return pd.Timestamp.now(tz="UTC").isoformat()


@dataclass(frozen=True, slots=True)
class CurveInfo:
    """One current delivery curve with its merchantable and rotation state."""

    curve_id: str
    uid: int
    species: str
    bec: str
    tile: str
    ecozone: str
    ecozone_code: int
    merch_group: str
    total: np.ndarray
    merch: np.ndarray
    cmai_age: int
    rotation_raw: int
    rotation_age: int
    rotation_source: str
    total_at_rotation: float
    merch_at_rotation: float


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(payload, dict), f"{path} is not a JSON object")
    return payload


def normalize_species(raw: object, group: object = "") -> str:
    """Return an NFI v2b species code for a curve/key species token."""

    text = str(raw).strip()
    if not text or text.lower() == "nan":
        text = str(group).strip()
    upper = text.upper()
    lower = upper.lower()
    if lower in SINGLE_SPECIES:
        return SINGLE_SPECIES[lower]
    if lower in GROUP_SPECIES:
        return GROUP_SPECIES[lower]
    if "." in upper:
        return upper
    if "_" in upper:
        return upper.replace("_", ".")
    return upper


def parse_no_source_model_species(model_id: str) -> str:
    match = NO_SOURCE_MODEL_PATTERN.search(str(model_id))
    require(
        match is not None,
        f"cannot parse a species token from no-source model_id {model_id!r}",
    )
    return normalize_species(match.group(1))


def ecozone_for_source(
    source: str,
    species: str,
    bec: str,
    tile: str,
    onset_ecozone: str | None,
    tile_ecozone: dict[str, str],
) -> str:
    """Resolve the curve's ecozone from its source record.

    The v3.10 base uses the recorded ``rsyc_onset.csv`` ecozone.  The 9-TSA,
    no-source, and local H4 curves use the source tile; a BEC override keeps
    high-elevation IMA/ESSF curves in the Montane Cordillera where a northern
    tile also touches the Boreal Plains.
    """

    if onset_ecozone is not None:
        require(
            onset_ecozone in ECOTONE_TO_CODE,
            f"unknown ecozone {onset_ecozone!r} for {source}",
        )
        return onset_ecozone
    if bec in PACIFIC_BEC:
        return "Pacific Maritime"
    if bec in MONTANE_BEC:
        return "Montane Cordillera"
    if bec == "SBS":
        if tile in tile_ecozone and tile_ecozone[tile] in BOREAL_ECOTONES:
            return tile_ecozone[tile]
        return "Montane Cordillera"
    if bec in BOREAL_BEC:
        if tile in tile_ecozone and tile_ecozone[tile] in BOREAL_ECOTONES:
            return tile_ecozone[tile]
        return "Boreal Plains"
    if bec == "BAFA":
        if tile in tile_ecozone and tile_ecozone[tile] in BOREAL_ECOTONES:
            return tile_ecozone[tile]
        return "Boreal Cordillera"
    if tile in tile_ecozone:
        return tile_ecozone[tile]
    require(False, f"no ecozone for {source} (tile {tile!r}, BEC {bec!r})")
    raise AssertionError("unreachable")


def build_merchantable_curve(
    total: np.ndarray,
    species: str,
) -> tuple[np.ndarray, str]:
    """Convert the 7.5 cm whole-stem curve to 12.5 cm net merchantable."""

    from workflows.national.biomass.merchantable_12_5 import (
        merchantable_group,
        ratio_for_volume,
    )

    merch_group = merchantable_group(species)
    merch = np.array(
        [
            ratio_for_volume(float(value), merch_group) * float(value)
            for value in total
        ],
        dtype=float,
    )
    require(
        np.isfinite(merch).all() and (merch >= 0.0).all(),
        f"non-finite/negative merchantable curve for {species} ({merch_group})",
    )
    require(
        np.all(merch <= total + 1e-7),
        f"merchantable exceeds total for {species} ({merch_group})",
    )
    return merch, merch_group


def compute_ws4_rotation(
    total: np.ndarray, cmai_age: int
) -> tuple[int, int, str]:
    """Return (raw max-MAI age, capped WS4 rotation, source label)."""

    mai = total / AGES
    if not np.isfinite(mai).all() or not (mai > 0).any():
        fallback = int(np.clip(int(cmai_age), 1, CURVE_POINTS))
        return fallback, fallback, "curve_cmai_fallback"
    raw = int(np.argmax(mai)) + 1
    capped = int(np.clip(raw, ROTATION_MIN, ROTATION_MAX))
    return raw, capped, "ws4_max_mai"


def load_curve_infos(payload: dict[str, Any]) -> dict[str, CurveInfo]:
    """Build merchantable curves and rotations for every current curve."""

    metrics = pd.read_csv(BASE_METRICS, dtype={"tsa": str, "tile": str})
    onset = pd.read_csv(RSYC_ONSET)
    require(onset["uid"].is_unique, "rsyc_onset uid is not unique")
    require(metrics["uid"].is_unique, "v310_metrics uid is not unique")
    base_by_uid = {int(row.uid): row for row in metrics.itertuples(index=False)}
    onset_by_uid = onset.set_index("uid")["ecozone"].to_dict()
    tile_values = onset.groupby("tile")["ecozone"].agg(lambda values: sorted(set(values)))
    require(
        tile_values.map(len).eq(1).all(),
        "rsyc_onset has a tile with more than one ecozone",
    )
    tile_ecozone = tile_values.map(lambda values: values[0]).to_dict()

    missing_tsa = read_json(MISSING_TSA_CURVES)["curves"]
    no_source = {
        str(record["curve_id"]): record
        for record in read_json(NO_SOURCE_CURVES)["curves"].values()
    }
    key_by_curve: dict[str, list[dict[str, Any]]] = {}
    for key in payload["keys"]:
        key_by_curve.setdefault(str(key["curve_id"]), []).append(key)

    infos: dict[str, CurveInfo] = {}
    for curve_id, curve in payload["curves"].items():
        total = np.asarray(curve["chosen"], dtype=float)
        require(
            total.shape == (CURVE_POINTS,) and np.isfinite(total).all(),
            f"curve {curve_id} is not {CURVE_POINTS} finite points",
        )
        require((total >= 0.0).all(), f"curve {curve_id} has negative total volume")
        cmai_age = int(curve["cmai_age"])

        if curve_id.isdigit():
            uid = int(curve_id)
            require(uid in base_by_uid, f"base curve {curve_id} is absent from metrics")
            row = base_by_uid[uid]
            species = normalize_species(row.species)
            bec = str(row.bec)
            tile = str(row.tile)
            source = f"v310_base_uid_{uid}"
            require(uid in onset_by_uid, f"base curve {curve_id} has no onset ecozone")
            ecozone = str(onset_by_uid[uid])
        elif curve_id in missing_tsa:
            record = missing_tsa[curve_id]
            species = normalize_species(record["rsyc_species"])
            bec = str(record["bec"])
            tile = str(record["tile"])
            source = f"nine_tsa_{curve_id}"
            ecozone = ecozone_for_source(
                source, species, bec, tile, None, tile_ecozone
            )
        elif curve_id in no_source:
            record = no_source[curve_id]
            species = parse_no_source_model_species(str(record["model_id"]))
            bec = str(record["bec"])
            tile = str(record["tile"])
            source = f"no_source_{curve_id}"
            ecozone = ecozone_for_source(
                source, species, bec, tile, None, tile_ecozone
            )
        else:
            keys = key_by_curve.get(curve_id, [])
            require(keys, f"curve {curve_id} has no metadata source and no key")
            key = keys[0]
            species = normalize_species(key["species"], key["species_group"])
            bec = str(key["bec"])
            tile = str(key["tile"])
            source = f"key_{key['key']}"
            ecozone = ecozone_for_source(
                source, species, bec, tile, None, tile_ecozone
            )

        require(
            ecozone in ECOTONE_TO_CODE,
            f"curve {curve_id} has unknown ecozone {ecozone!r}",
        )
        ecozone_code = ECOTONE_TO_CODE[ecozone]
        merch, merch_group = build_merchantable_curve(total, species)
        rotation_raw, rotation_age, rotation_source = compute_ws4_rotation(
            total, cmai_age
        )
        infos[curve_id] = CurveInfo(
            curve_id=curve_id,
            uid=int(curve["uid"]),
            species=species,
            bec=bec,
            tile=tile,
            ecozone=ecozone,
            ecozone_code=ecozone_code,
            merch_group=merch_group,
            total=total,
            merch=merch,
            cmai_age=cmai_age,
            rotation_raw=rotation_raw,
            rotation_age=rotation_age,
            rotation_source=rotation_source,
            total_at_rotation=float(np.interp(rotation_age, AGES, total)),
            merch_at_rotation=float(np.interp(rotation_age, AGES, merch)),
        )

    require(
        len(infos) == len(payload["curves"]),
        "curve metadata count does not match the payload",
    )
    log(
        f"built 12.5 cm net merchantable curves for {len(infos):,} curves "
        f"({len({info.merch_group for info in infos.values()})} species groups)"
    )
    return infos


def load_eligible_polygons(payload: dict[str, Any]) -> pd.DataFrame:
    """Read the eligible VRI frame and attach the current delivery curve."""

    key_curve = {str(key["key"]): str(key["curve_id"]) for key in payload["keys"]}
    require(len(key_curve) == EXPECTED_KEYS, "payload key table is not 1,647")
    columns = [
        "FEATURE_ID",
        "final_key",
        "tsa",
        "BEC_ZONE_CODE",
        "species_group",
        "SPECIES_CD_1",
        "POLYGON_AREA",
        "PROJ_AGE_1",
        "LIVE_STAND_VOLUME_125",
        "vri_vol_m3",
    ]
    frame = pq.read_table(POLYGON_JOIN, columns=columns).to_pandas()
    frame = frame[frame["final_key"].notna()].copy()
    require(
        len(frame) == EXPECTED_ELIGIBLE_POLYGONS,
        f"eligible polygon count {len(frame):,} != {EXPECTED_ELIGIBLE_POLYGONS:,}",
    )
    area = pd.to_numeric(frame["POLYGON_AREA"], errors="coerce")
    require(area.notna().all() and (area > 0.0).all(), "invalid eligible polygon area")
    require(
        abs(float(area.sum()) - EXPECTED_ELIGIBLE_AREA_HA) < 0.1,
        f"eligible area {float(area.sum()):,.1f} != {EXPECTED_ELIGIBLE_AREA_HA:,.1f}",
    )
    require(
        frame["FEATURE_ID"].is_unique,
        "eligible polygon FEATURE_ID is not unique",
    )
    frame["curve_id"] = frame["final_key"].astype(str).map(key_curve)
    require(frame["curve_id"].notna().all(), "an eligible polygon key has no curve")
    frame["area_ha"] = area.to_numpy(dtype=float)
    frame["vri_age"] = pd.to_numeric(frame["PROJ_AGE_1"], errors="coerce")
    frame["vri_merch_m3ha"] = pd.to_numeric(
        frame["LIVE_STAND_VOLUME_125"], errors="coerce"
    )
    require(frame["vri_age"].notna().all(), "an eligible polygon has no VRI age")
    frame = attach_stand_attributes(frame)
    log(
        f"eligible polygons: {len(frame):,} rows / {frame.area_ha.sum():,.1f} ha; "
        f"{frame.curve_id.nunique():,} current curves attached by final_key; "
        f"stocked {frame.stocked_subset.mean() * 100:.2f}% of polygons"
    )
    return frame


def attach_stand_attributes(frame: pd.DataFrame) -> pd.DataFrame:
    """Attach crown closure and basal area from the provincial VRI layer."""

    import pyogrio

    require(VRI_GDB.exists(), f"missing VRI layer: {VRI_GDB}")
    attributes = pyogrio.read_dataframe(
        VRI_GDB,
        layer=VRI_LAYER,
        columns=["FEATURE_ID", "CROWN_CLOSURE", "BASAL_AREA"],
        read_geometry=False,
    )
    require(
        attributes["FEATURE_ID"].is_unique,
        "VRI FEATURE_ID is not unique in the provincial layer",
    )
    merged = frame.merge(
        attributes,
        on="FEATURE_ID",
        how="left",
        validate="one_to_one",
        sort=False,
    )
    require(len(merged) == len(frame), "VRI attribute join changed the row count")
    merged["crown_closure_pct"] = pd.to_numeric(
        merged["CROWN_CLOSURE"], errors="coerce"
    )
    merged["basal_area_m2ha"] = pd.to_numeric(
        merged["BASAL_AREA"], errors="coerce"
    )
    merged["stocked_subset"] = (
        (merged["basal_area_m2ha"] >= STOCKED_MIN_BASAL_AREA)
        & (merged["crown_closure_pct"] >= STOCKED_MIN_CROWN_CLOSURE)
    )
    merged["high_volume_subset"] = merged["vri_merch_m3ha"] >= HIGH_VOLUME_MIN
    merged["sparse_subset"] = merged["vri_merch_m3ha"] < SPARSE_VOLUME_MAX
    return merged.drop(columns=["CROWN_CLOSURE", "BASAL_AREA"])


def build_polygon_scaler(
    frame: pd.DataFrame, infos: dict[str, CurveInfo]
) -> pd.DataFrame:
    """Apply the per-polygon factor to the current curve."""

    require(
        set(frame["curve_id"].unique()) <= set(infos),
        "an eligible polygon points at an unknown curve",
    )
    pieces: list[pd.DataFrame] = []
    for curve_id, group in frame.groupby("curve_id", sort=False, observed=True):
        info = infos[str(curve_id)]
        age = group["vri_age"].to_numpy(dtype=float)
        age_used = np.clip(age, 1.0, float(CURVE_POINTS))
        total_at_age = np.interp(age_used, AGES, info.total)
        merch_at_age = np.interp(age_used, AGES, info.merch)
        vri_merch = group["vri_merch_m3ha"].to_numpy(dtype=float)

        vri_missing = ~np.isfinite(vri_merch)
        vri_nonpositive = np.isfinite(vri_merch) & (vri_merch <= 0.0)
        curve_total_zero = (
            np.isfinite(vri_merch)
            & (vri_merch > 0.0)
            & (~np.isfinite(total_at_age) | (total_at_age <= 0.0))
        )
        curve_merch_zero = (
            np.isfinite(vri_merch)
            & (vri_merch > 0.0)
            & np.isfinite(total_at_age)
            & (total_at_age > 0.0)
            & (~np.isfinite(merch_at_age) | (merch_at_age <= 0.0))
        )
        no_factor = vri_missing | vri_nonpositive | curve_total_zero | curve_merch_zero

        raw_factor = np.divide(
            vri_merch,
            merch_at_age,
            out=np.zeros_like(vri_merch, dtype=float),
            where=(~no_factor) & (merch_at_age > 0.0),
        )
        factor = np.where(
            no_factor,
            0.0,
            np.clip(raw_factor, 0.0, FACTOR_CAP),
        )
        factor = np.where(np.isfinite(factor), factor, 0.0)
        capped = (~no_factor) & (factor >= FACTOR_CAP - EPSILON)

        flag = np.full(len(group), "applied", dtype=object)
        flag[vri_missing] = "no_factor_vri_missing"
        flag[vri_nonpositive] = "no_factor_vri_nonpositive"
        flag[curve_total_zero] = "no_factor_curve_total_zero"
        flag[curve_merch_zero] = "no_factor_curve_merch_zero"
        flag[capped] = "capped"

        scaled_total_at_age = total_at_age * factor
        scaled_merch_at_age = merch_at_age * factor
        scaled_total_at_rotation = info.total_at_rotation * factor
        scaled_merch_at_rotation = info.merch_at_rotation * factor

        pieces.append(
            pd.DataFrame(
                {
                    "FEATURE_ID": group["FEATURE_ID"].to_numpy(dtype=np.int64),
                    "final_key": group["final_key"].astype(str).to_numpy(),
                    "tsa": group["tsa"].astype(str).to_numpy(),
                    "bec": group["BEC_ZONE_CODE"].astype(str).to_numpy(),
                    "species_group": group["species_group"].astype(str).to_numpy(),
                    "vri_species": group["SPECIES_CD_1"].astype(str).to_numpy(),
                    "curve_id": np.full(len(group), str(curve_id), dtype=object),
                    "curve_uid": np.full(len(group), info.uid, dtype=np.int64),
                    "area_ha": group["area_ha"].to_numpy(dtype=float),
                    "vri_age": age,
                    "vri_age_used": age_used,
                    "vri_merch_m3ha": vri_merch,
                    "vri_vol_m3": group["vri_vol_m3"].to_numpy(dtype=float),
                    "crown_closure_pct": group["crown_closure_pct"].to_numpy(
                        dtype=float
                    ),
                    "basal_area_m2ha": group["basal_area_m2ha"].to_numpy(
                        dtype=float
                    ),
                    "stocked_subset": group["stocked_subset"].to_numpy(dtype=bool),
                    "high_volume_subset": group["high_volume_subset"].to_numpy(
                        dtype=bool
                    ),
                    "sparse_subset": group["sparse_subset"].to_numpy(dtype=bool),
                    "merch_group": np.full(
                        len(group), info.merch_group, dtype=object
                    ),
                    "curve_total_at_vri_age_m3ha": total_at_age,
                    "curve_merch_at_vri_age_m3ha": merch_at_age,
                    "curve_merch_fraction_at_vri_age": np.divide(
                        merch_at_age,
                        total_at_age,
                        out=np.zeros_like(merch_at_age, dtype=float),
                        where=total_at_age > 0.0,
                    ),
                    "stocking_factor": factor,
                    "scaled_total_at_vri_age_m3ha": scaled_total_at_age,
                    "scaled_merch_at_vri_age_m3ha": scaled_merch_at_age,
                    "ws4_rotation_age": np.full(
                        len(group), info.rotation_age, dtype=np.int64
                    ),
                    "curve_total_at_rotation_m3ha": np.full(
                        len(group), info.total_at_rotation, dtype=float
                    ),
                    "curve_merch_at_rotation_m3ha": np.full(
                        len(group), info.merch_at_rotation, dtype=float
                    ),
                    "scaled_total_at_rotation_m3ha": scaled_total_at_rotation,
                    "scaled_merch_at_rotation_m3ha": scaled_merch_at_rotation,
                    "stocking_flag": flag,
                    "no_factor": no_factor,
                    "factor_capped": capped,
                    "vri_age_clipped": (age < 1.0) | (age > float(CURVE_POINTS)),
                }
            )
        )

    result = pd.concat(pieces, ignore_index=True)
    result = result.sort_values("FEATURE_ID", kind="mergesort").reset_index(drop=True)
    require(
        len(result) == EXPECTED_ELIGIBLE_POLYGONS,
        "scaled polygon frame row count does not reconcile",
    )
    core = [
        "area_ha",
        "vri_age",
        "vri_age_used",
        "vri_merch_m3ha",
        "curve_total_at_vri_age_m3ha",
        "curve_merch_at_vri_age_m3ha",
        "curve_merch_fraction_at_vri_age",
        "stocking_factor",
        "scaled_total_at_vri_age_m3ha",
        "scaled_merch_at_vri_age_m3ha",
        "curve_total_at_rotation_m3ha",
        "curve_merch_at_rotation_m3ha",
        "scaled_total_at_rotation_m3ha",
        "scaled_merch_at_rotation_m3ha",
    ]
    require(
        np.isfinite(result[core].to_numpy(dtype=float)).all(),
        "scaled polygon frame contains non-finite core values",
    )
    require(
        float(result["stocking_factor"].min()) >= 0.0
        and float(result["stocking_factor"].max()) <= FACTOR_CAP + EPSILON,
        f"stocking factor is outside 0..{FACTOR_CAP:g}",
    )
    require(
        bool(
            (
                result["scaled_merch_at_vri_age_m3ha"]
                <= result["curve_merch_at_vri_age_m3ha"] * FACTOR_CAP + 1e-9
            ).all()
        ),
        f"scaled merchantable at VRI age exceeds {FACTOR_CAP:g}x unscaled",
    )
    require(
        bool(
            (
                result["scaled_merch_at_rotation_m3ha"]
                <= result["curve_merch_at_rotation_m3ha"] * FACTOR_CAP + 1e-9
            ).all()
        ),
        f"scaled merchantable at rotation exceeds {FACTOR_CAP:g}x unscaled",
    )
    require(
        bool(
            (
                result[
                    [
                        "scaled_total_at_vri_age_m3ha",
                        "scaled_merch_at_vri_age_m3ha",
                        "scaled_total_at_rotation_m3ha",
                        "scaled_merch_at_rotation_m3ha",
                    ]
                ]
                >= 0.0
            )
            .all()
            .all()
        ),
        "scaled arrays contain a negative value",
    )
    log(
        "polygon scaling: "
        f"factor mean {float((result.stocking_factor * result.area_ha).sum() / result.area_ha.sum()):.6f}, "
        f"min {result.stocking_factor.min():.6f}, max {result.stocking_factor.max():.6f}; "
        f"no_factor rows {int(result.no_factor.sum()):,}; "
        f"capped rows {int(result.factor_capped.sum()):,}"
    )
    return result


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    mask = np.isfinite(values) & np.isfinite(weights) & (weights > 0.0)
    if not mask.any():
        return math.nan
    values = values[mask]
    weights = weights[mask]
    order = np.argsort(values, kind="mergesort")
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    target = float(q) * float(cumulative[-1])
    index = int(np.searchsorted(cumulative, target, side="left"))
    return float(values[min(index, len(values) - 1)])


def weighted_stats(values: np.ndarray, weights: np.ndarray) -> dict[str, float]:
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    total_weight = float(weights.sum())
    require(total_weight > 0.0, "weighted statistics need positive area")
    return {
        "mean": float((values * weights).sum() / total_weight),
        "median": weighted_quantile(values, weights, 0.50),
        "p10": weighted_quantile(values, weights, 0.10),
        "p90": weighted_quantile(values, weights, 0.90),
        "min": float(values.min()),
        "max": float(values.max()),
    }


def unweighted_stats(values: np.ndarray) -> dict[str, float]:
    values = np.asarray(values, dtype=float)
    return {
        "mean": float(values.mean()),
        "median": float(np.quantile(values, 0.50)),
        "p10": float(np.quantile(values, 0.10)),
        "p90": float(np.quantile(values, 0.90)),
        "min": float(values.min()),
        "max": float(values.max()),
    }


def mask_share(mask: np.ndarray, area: np.ndarray) -> dict[str, Any]:
    """Return polygon and area shares for one boolean subset."""

    mask = np.asarray(mask, dtype=bool)
    total_area = float(area.sum())
    return {
        "polygons": int(mask.sum()),
        "polygon_pct": round(100.0 * float(mask.sum()) / len(mask), 6),
        "area_ha": round(float(area[mask].sum()), 4),
        "area_pct": round(100.0 * float(area[mask].sum()) / total_area, 6),
    }


def factor_histogram(values: np.ndarray, area: np.ndarray) -> list[dict[str, Any]]:
    edges = np.linspace(0.0, FACTOR_CAP, 11)
    index = np.clip(np.digitize(values, edges[1:-1], right=False), 0, 9)
    total_area = float(area.sum())
    rows = []
    for bin_index in range(10):
        mask = index == bin_index
        rows.append(
            {
                "bin": f"{edges[bin_index]:.1f}-{edges[bin_index + 1]:.1f}",
                "polygons": int(mask.sum()),
                "area_ha": round(float(area[mask].sum()), 4),
                "area_share_pct": round(
                    100.0 * float(area[mask].sum()) / total_area, 6
                ),
            }
        )
    return rows


def volume_block(
    area: np.ndarray,
    factor: np.ndarray,
    vri_merch: np.ndarray,
    curve_merch_at_vri: np.ndarray,
    curve_merch_at_rotation: np.ndarray,
) -> dict[str, Any]:
    vri_m3 = float((area * vri_merch).sum())
    unscaled_vri_m3 = float((area * curve_merch_at_vri).sum())
    scaled_vri_m3 = float((area * curve_merch_at_vri * factor).sum())
    unscaled_rotation_m3 = float((area * curve_merch_at_rotation).sum())
    scaled_rotation_m3 = float((area * curve_merch_at_rotation * factor).sum())
    require(
        scaled_vri_m3 <= FACTOR_CAP * unscaled_vri_m3 + 1e-6,
        f"scaled VRI volume exceeds {FACTOR_CAP:g}x unscaled",
    )
    require(
        scaled_rotation_m3 <= FACTOR_CAP * unscaled_rotation_m3 + 1e-6,
        f"scaled rotation volume exceeds {FACTOR_CAP:g}x unscaled",
    )
    return {
        "vri_merch_m3": vri_m3,
        "curve_merch_at_vri_age_unscaled_m3": unscaled_vri_m3,
        "curve_merch_at_vri_age_scaled_m3": scaled_vri_m3,
        "curve_merch_at_rotation_unscaled_m3": unscaled_rotation_m3,
        "curve_merch_at_rotation_scaled_m3": scaled_rotation_m3,
        "delta_at_vri_age_m3": scaled_vri_m3 - unscaled_vri_m3,
        "delta_at_rotation_m3": scaled_rotation_m3 - unscaled_rotation_m3,
        "scaled_over_unscaled_at_vri_age": (
            scaled_vri_m3 / unscaled_vri_m3 if unscaled_vri_m3 > 0.0 else None
        ),
        "scaled_over_unscaled_at_rotation": (
            scaled_rotation_m3 / unscaled_rotation_m3
            if unscaled_rotation_m3 > 0.0
            else None
        ),
        "unscaled_over_vri_at_vri_age": (
            unscaled_vri_m3 / vri_m3 if vri_m3 > 0.0 else None
        ),
        "scaled_over_vri_at_vri_age": (
            scaled_vri_m3 / vri_m3 if vri_m3 > 0.0 else None
        ),
        "unscaled_over_vri_at_rotation": (
            unscaled_rotation_m3 / vri_m3 if vri_m3 > 0.0 else None
        ),
        "scaled_over_vri_at_rotation": (
            scaled_rotation_m3 / vri_m3 if vri_m3 > 0.0 else None
        ),
    }


def subset_block(
    frame: pd.DataFrame, mask: np.ndarray, label: str
) -> dict[str, Any]:
    """Area-weighted factor and volume statistics for one polygon subset."""

    group = frame.loc[mask]
    area = group["area_ha"].to_numpy(dtype=float)
    factor = group["stocking_factor"].to_numpy(dtype=float)
    vri = group["vri_merch_m3ha"].to_numpy(dtype=float)
    curve_vri = group["curve_merch_at_vri_age_m3ha"].to_numpy(dtype=float)
    curve_rotation = group["curve_merch_at_rotation_m3ha"].to_numpy(dtype=float)
    stats = weighted_stats(factor, area)
    volumes = volume_block(area, factor, vri, curve_vri, curve_rotation)
    capped_area = float(
        area[group["factor_capped"].to_numpy(dtype=bool)].sum()
    )
    no_factor_area = float(area[group["no_factor"].to_numpy(dtype=bool)].sum())
    total_area = float(frame["area_ha"].sum())
    return {
        "label": label,
        "polygons": len(group),
        "area_ha": round(float(area.sum()), 4),
        "area_share_pct": round(100.0 * float(area.sum()) / total_area, 6),
        "factor_area_weighted_mean": round(stats["mean"], 6),
        "factor_area_weighted_median": round(stats["median"], 6),
        "factor_area_weighted_p10": round(stats["p10"], 6),
        "factor_area_weighted_p90": round(stats["p90"], 6),
        "capped_area_ha": round(capped_area, 4),
        "capped_area_pct": round(100.0 * capped_area / float(area.sum()), 6),
        "no_factor_area_ha": round(no_factor_area, 4),
        "no_factor_area_pct": round(
            100.0 * no_factor_area / float(area.sum()), 6
        ),
        "vri_merch_m3": round(volumes["vri_merch_m3"], 4),
        "curve_merch_at_vri_age_unscaled_m3": round(
            volumes["curve_merch_at_vri_age_unscaled_m3"], 4
        ),
        "curve_merch_at_vri_age_scaled_m3": round(
            volumes["curve_merch_at_vri_age_scaled_m3"], 4
        ),
        "delta_at_vri_age_m3": round(volumes["delta_at_vri_age_m3"], 4),
        "scaled_over_unscaled_at_vri_age": (
            round(volumes["scaled_over_unscaled_at_vri_age"], 6)
            if volumes["scaled_over_unscaled_at_vri_age"] is not None
            else None
        ),
        "unscaled_over_vri_at_vri_age": (
            round(volumes["unscaled_over_vri_at_vri_age"], 6)
            if volumes["unscaled_over_vri_at_vri_age"] is not None
            else None
        ),
        "scaled_over_vri_at_vri_age": (
            round(volumes["scaled_over_vri_at_vri_age"], 6)
            if volumes["scaled_over_vri_at_vri_age"] is not None
            else None
        ),
        "curve_merch_at_rotation_unscaled_m3": round(
            volumes["curve_merch_at_rotation_unscaled_m3"], 4
        ),
        "curve_merch_at_rotation_scaled_m3": round(
            volumes["curve_merch_at_rotation_scaled_m3"], 4
        ),
        "delta_at_rotation_m3": round(volumes["delta_at_rotation_m3"], 4),
        "unscaled_over_vri_at_rotation": (
            round(volumes["unscaled_over_vri_at_rotation"], 6)
            if volumes["unscaled_over_vri_at_rotation"] is not None
            else None
        ),
        "scaled_over_vri_at_rotation": (
            round(volumes["scaled_over_vri_at_rotation"], 6)
            if volumes["scaled_over_vri_at_rotation"] is not None
            else None
        ),
        "scaled_over_unscaled_at_rotation": (
            round(volumes["scaled_over_unscaled_at_rotation"], 6)
            if volumes["scaled_over_unscaled_at_rotation"] is not None
            else None
        ),
    }


def group_summary(frame: pd.DataFrame, column: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw_name, group in frame.groupby(column, observed=True, dropna=False, sort=False):
        name = str(raw_name)
        area = group["area_ha"].to_numpy(dtype=float)
        factor = group["stocking_factor"].to_numpy(dtype=float)
        vri = group["vri_merch_m3ha"].to_numpy(dtype=float)
        curve_vri = group["curve_merch_at_vri_age_m3ha"].to_numpy(dtype=float)
        curve_rotation = group["curve_merch_at_rotation_m3ha"].to_numpy(dtype=float)
        stats = weighted_stats(factor, area)
        volumes = volume_block(area, factor, vri, curve_vri, curve_rotation)
        capped_area = float(area[group["factor_capped"].to_numpy(dtype=bool)].sum())
        no_factor_area = float(area[group["no_factor"].to_numpy(dtype=bool)].sum())
        total_area = float(area.sum())
        above_two_area = float(area[factor > 2.0].sum())
        above_three_area = float(area[factor > 3.0].sum())
        rows.append(
            {
                column: name,
                "polygons": len(group),
                "area_ha": round(total_area, 4),
                "factor_area_weighted_mean": round(stats["mean"], 6),
                "factor_area_weighted_median": round(stats["median"], 6),
                "factor_area_weighted_p10": round(stats["p10"], 6),
                "factor_area_weighted_p90": round(stats["p90"], 6),
                "factor_area_gt2_pct": round(100.0 * above_two_area / total_area, 6),
                "factor_area_gt3_pct": round(
                    100.0 * above_three_area / total_area, 6
                ),
                "factor_unweighted_median": round(
                    float(np.median(factor)), 6
                ),
                "capped_area_ha": round(capped_area, 4),
                "capped_area_pct": round(100.0 * capped_area / total_area, 6),
                "no_factor_area_ha": round(no_factor_area, 4),
                "no_factor_area_pct": round(100.0 * no_factor_area / total_area, 6),
                "vri_merch_m3": round(volumes["vri_merch_m3"], 4),
                "curve_merch_at_vri_age_unscaled_m3": round(
                    volumes["curve_merch_at_vri_age_unscaled_m3"], 4
                ),
                "curve_merch_at_vri_age_scaled_m3": round(
                    volumes["curve_merch_at_vri_age_scaled_m3"], 4
                ),
                "delta_at_vri_age_m3": round(volumes["delta_at_vri_age_m3"], 4),
                "scaled_over_unscaled_at_vri_age": (
                    round(volumes["scaled_over_unscaled_at_vri_age"], 6)
                    if volumes["scaled_over_unscaled_at_vri_age"] is not None
                    else None
                ),
                "scaled_over_vri_at_vri_age": (
                    round(volumes["scaled_over_vri_at_vri_age"], 6)
                    if volumes["scaled_over_vri_at_vri_age"] is not None
                    else None
                ),
                "curve_merch_at_rotation_unscaled_m3": round(
                    volumes["curve_merch_at_rotation_unscaled_m3"], 4
                ),
                "curve_merch_at_rotation_scaled_m3": round(
                    volumes["curve_merch_at_rotation_scaled_m3"], 4
                ),
                "delta_at_rotation_m3": round(volumes["delta_at_rotation_m3"], 4),
                "scaled_over_unscaled_at_rotation": (
                    round(volumes["scaled_over_unscaled_at_rotation"], 6)
                    if volumes["scaled_over_unscaled_at_rotation"] is not None
                    else None
                ),
            }
        )
    rows.sort(key=lambda record: (-record["area_ha"], record[column]))
    return rows


def factor_monitoring_table(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Return area-weighted factor statistics by species group and BEC zone."""

    rows: list[dict[str, Any]] = []
    for (species_group, bec), group in frame.groupby(
        ["species_group", "bec"], observed=True, dropna=False, sort=False
    ):
        area = group["area_ha"].to_numpy(dtype=float)
        factor = group["stocking_factor"].to_numpy(dtype=float)
        stats = weighted_stats(factor, area)
        total_area = float(area.sum())
        rows.append(
            {
                "species_group": str(species_group),
                "bec": str(bec),
                "polygons": len(group),
                "area_ha": round(total_area, 4),
                "factor_area_weighted_mean": round(stats["mean"], 6),
                "factor_area_weighted_median": round(stats["median"], 6),
                "factor_area_weighted_p10": round(stats["p10"], 6),
                "factor_area_weighted_p90": round(stats["p90"], 6),
                "factor_area_gt2_pct": round(
                    100.0 * float(area[factor > 2.0].sum()) / total_area, 6
                ),
                "factor_area_gt3_pct": round(
                    100.0 * float(area[factor > 3.0].sum()) / total_area, 6
                ),
            }
        )
    rows.sort(key=lambda record: (-record["area_ha"], record["species_group"], record["bec"]))
    return rows


def build_key_updates(
    frame: pd.DataFrame,
    payload: dict[str, Any],
    infos: dict[str, CurveInfo],
) -> dict[str, dict[str, Any]]:
    """Build the key-level payload fields from polygon factors."""

    payload_by_key = {str(key["key"]): key for key in payload["keys"]}
    updates: dict[str, dict[str, Any]] = {}
    for raw_key, group in frame.groupby("final_key", observed=True, sort=False):
        key = str(raw_key)
        record = payload_by_key.get(key)
        require(record is not None, f"polygon key {key} is absent from the payload")
        area = group["area_ha"].to_numpy(dtype=float)
        factor = group["stocking_factor"].to_numpy(dtype=float)
        stats = weighted_stats(factor, area)
        capped_area = float(area[group["factor_capped"].to_numpy(dtype=bool)].sum())
        no_factor_area = float(area[group["no_factor"].to_numpy(dtype=bool)].sum())
        total_area = float(area.sum())
        require(total_area > 0.0, f"key {key} has no area")

        curve = infos[str(record["curve_id"])]
        curve_at_vri = float(record["curve_volume_at_vri_age_m3ha"])
        merch_at_key_mean_age = float(
            np.interp(
                np.clip(float(record["vri_age_mean"]), 1.0, float(CURVE_POINTS)),
                AGES,
                curve.merch,
            )
        )
        updates[key] = {
            "stocking_factor": round(stats["mean"], 6),
            "stocking_factor_median": round(stats["median"], 6),
            "stocking_factor_p10": round(stats["p10"], 6),
            "stocking_factor_p90": round(stats["p90"], 6),
            "stocking_capped_share_pct": round(100.0 * capped_area / total_area, 6),
            "stocking_no_factor_share_pct": round(
                100.0 * no_factor_area / total_area, 6
            ),
            "scaled_curve_at_vri_age": round(curve_at_vri * stats["mean"], 4),
            "scaled_merch_at_vri_age": round(
                merch_at_key_mean_age * stats["mean"], 4
            ),
            "scaled_merch_at_rotation": round(
                curve.merch_at_rotation * stats["mean"], 4
            ),
            "ws4_rotation_age": int(curve.rotation_age),
        }
        require(
            float(updates[key]["scaled_curve_at_vri_age"])
            <= FACTOR_CAP * curve_at_vri + 1e-6,
            f"key {key} scaled curve exceeds {FACTOR_CAP:g}x the unscaled curve",
        )
    require(len(updates) == EXPECTED_KEYS, "key-level stocking table is not 1,647")
    return updates


def build_summary(
    frame: pd.DataFrame,
    payload: dict[str, Any],
    infos: dict[str, CurveInfo],
    curve_arrays_unchanged: bool | None,
) -> dict[str, Any]:
    area = frame["area_ha"].to_numpy(dtype=float)
    factor = frame["stocking_factor"].to_numpy(dtype=float)
    vri = frame["vri_merch_m3ha"].to_numpy(dtype=float)
    curve_vri = frame["curve_merch_at_vri_age_m3ha"].to_numpy(dtype=float)
    curve_rotation = frame["curve_merch_at_rotation_m3ha"].to_numpy(dtype=float)
    total_area = float(area.sum())
    volumes = volume_block(area, factor, vri, curve_vri, curve_rotation)

    capped = frame["factor_capped"].to_numpy(dtype=bool)
    no_factor = frame["no_factor"].to_numpy(dtype=bool)
    below_1 = (~no_factor) & (factor < 1.0 - EPSILON)
    above_1 = (~no_factor) & (factor > 1.0 + EPSILON)
    above_2 = (~no_factor) & (factor > 2.0 + EPSILON)
    above_3 = (~no_factor) & (factor > 3.0 + EPSILON)
    at_1 = (~no_factor) & ~below_1 & ~above_1
    clipped = frame["vri_age_clipped"].to_numpy(dtype=bool)
    stocked = frame["stocked_subset"].to_numpy(dtype=bool)
    high_volume = frame["high_volume_subset"].to_numpy(dtype=bool)
    sparse = frame["sparse_subset"].to_numpy(dtype=bool)
    flag_counts = (
        frame.groupby("stocking_flag", observed=True)
        .agg(polygons=("FEATURE_ID", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
    )
    flag_rows = [
        {
            "flag": str(row.stocking_flag),
            "polygons": int(row.polygons),
            "area_ha": round(float(row.area_ha), 4),
            "area_share_pct": round(100.0 * float(row.area_ha) / total_area, 6),
        }
        for row in flag_counts.itertuples(index=False)
    ]

    rotation_values = np.array(
        [info.rotation_age for info in infos.values()], dtype=int
    )
    rotation_raw = np.array(
        [info.rotation_raw for info in infos.values()], dtype=int
    )
    rotation_fallback = sum(
        1 for info in infos.values() if info.rotation_source == "curve_cmai_fallback"
    )
    rotation_capped_low = int((rotation_raw < ROTATION_MIN).sum())
    rotation_capped_high = int((rotation_raw > ROTATION_MAX).sum())

    vri_join_m3 = float(
        pd.to_numeric(frame["vri_vol_m3"], errors="coerce").sum()
    )
    vri_calc_m3 = float((area * vri).sum())

    checks = {
        "eligible_polygons_4240756": len(frame) == EXPECTED_ELIGIBLE_POLYGONS,
        "eligible_area_47523330_7": abs(total_area - EXPECTED_ELIGIBLE_AREA_HA) < 0.1,
        "no_nan_core": bool(
            np.isfinite(
                frame[
                    [
                        "area_ha",
                        "vri_age",
                        "vri_age_used",
                        "vri_merch_m3ha",
                        "curve_total_at_vri_age_m3ha",
                        "curve_merch_at_vri_age_m3ha",
                        "stocking_factor",
                        "scaled_total_at_vri_age_m3ha",
                        "scaled_merch_at_vri_age_m3ha",
                        "curve_merch_at_rotation_m3ha",
                        "scaled_merch_at_rotation_m3ha",
                    ]
                ].to_numpy(dtype=float)
            ).all()
        ),
        "factor_range_0_10": bool(
            frame["stocking_factor"].min() >= 0.0
            and frame["stocking_factor"].max() <= FACTOR_CAP + EPSILON
        ),
        "scaled_nonnegative": bool(
            (
                frame[
                    [
                        "scaled_total_at_vri_age_m3ha",
                        "scaled_merch_at_vri_age_m3ha",
                        "scaled_total_at_rotation_m3ha",
                        "scaled_merch_at_rotation_m3ha",
                    ]
                ]
                >= 0.0
            )
            .all()
            .all()
        ),
        "scaled_le_cap_times_unscaled_at_vri_age": volumes[
            "curve_merch_at_vri_age_scaled_m3"
        ]
        <= FACTOR_CAP * volumes["curve_merch_at_vri_age_unscaled_m3"] + 1e-6,
        "scaled_le_cap_times_unscaled_at_rotation": volumes[
            "curve_merch_at_rotation_scaled_m3"
        ]
        <= FACTOR_CAP * volumes["curve_merch_at_rotation_unscaled_m3"] + 1e-6,
        "all_keys_covered": set(frame["final_key"].astype(str))
        == {str(key["key"]) for key in payload["keys"]},
        "all_curves_covered": set(frame["curve_id"].astype(str)) <= set(infos),
        "vri_volume_reconciles": abs(vri_join_m3 - vri_calc_m3) <= 1.0,
        "curve_arrays_unchanged": curve_arrays_unchanged,
    }
    require(
        all(value is not False for value in checks.values()),
        "a stocking summary check failed: "
        + ", ".join(name for name, value in checks.items() if value is False),
    )

    return {
        "artifact": "bc_vri_stocking_scaler",
        "schema_version": "1.0",
        "generated_utc": utc_now(),
        "inputs": {
            str(path.relative_to(REPO)): sha256_file(path)
            for path in (
                POLYGON_JOIN,
                CURVES_PAYLOAD,
                BASE_METRICS,
                RSYC_ONSET,
                MISSING_TSA_CURVES,
                NO_SOURCE_CURVES,
            )
        },
        "outputs": {
            "scaled_polygon_join": str(OUT_PARQUET.relative_to(REPO)),
            "stocking_summary": str(OUT_SUMMARY.relative_to(REPO)),
            "stocking_curve_metadata": str(OUT_CURVE_METADATA.relative_to(REPO)),
            "report": str(OUT_REPORT.relative_to(REPO)),
        },
        "method": {
            "vri_volume": (
                "LIVE_STAND_VOLUME_125, VRI net merchantable 12.5 cm, m3/ha"
            ),
            "curve_volume": (
                "final_bc_layer.json chosen curve, total 7.5 cm whole-stem "
                "gross, m3/ha"
            ),
            "merchantable_conversion": (
                "observed BC PSP ratio VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5) "
                "by species group and whole-stem volume class via "
                "workflows.national.biomass.merchantable_12_5; "
                "12.5 cm net, 30 cm stump, 10 cm top DIB, BEC decay/waste"
            ),
            "merchantable_basis": MERCH_BASIS,
            "merchantable_ratio_source": (
                "FAIB compiled PSP, 23,956 visits; "
                "parameters/psp_merchantable_12_5_ratio.csv"
            ),
            "stocking_factor": (
                f"clip(VRI_merch / curve_merch_at_vri_age, 0.0, {FACTOR_CAP:g})"
            ),
            "factor_role": "stand_level_level_factor",
            "cap": FACTOR_CAP,
            "age_clip_years": [1, CURVE_POINTS],
            "interpolation": "linear on the 200 annual chosen curve points",
            "no_factor_rule": (
                "curve_merch <= 0 or VRI missing/0 -> factor 0 and no_factor flag"
            ),
            "rotation": (
                "WS4 integer age of maximum mean annual increment on the chosen "
                "total curve, capped to 40..200; fallback to curve CMAI when no "
                "positive MAI exists"
            ),
            "curve_assignment": (
                "eligible final_key -> current final_bc_layer.json key -> chosen "
                "curve; the legacy polygon-join curve_uid is not used for the "
                "current delivery"
            ),
            "payload_factor": (
                "key-level stocking_factor is the area-weighted mean polygon "
                "factor; estate volumes are computed per polygon in the parquet"
            ),
        },
        "coverage": {
            "eligible_polygons": len(frame),
            "eligible_area_ha": round(total_area, 4),
            "keys": int(frame["final_key"].nunique()),
            "curves": len(infos),
            "curve_merchantable_conversion_failures": 0,
            "merchantable_basis": MERCH_BASIS,
            "merchantable_groups": sorted(
                {info.merch_group for info in infos.values()}
            ),
            "stocked_area_ha": round(float(area[stocked].sum()), 4),
            "stocked_area_pct": round(
                100.0 * float(area[stocked].sum()) / total_area, 6
            ),
            "high_volume_area_ha": round(float(area[high_volume].sum()), 4),
            "high_volume_area_pct": round(
                100.0 * float(area[high_volume].sum()) / total_area, 6
            ),
            "vri_age_clipped_polygons": int(clipped.sum()),
            "vri_age_clipped_area_ha": round(float(area[clipped].sum()), 4),
        },
        "factor": {
            "area_weighted": {
                key: round(value, 6)
                for key, value in weighted_stats(factor, area).items()
            },
            "unweighted": {
                key: round(value, 6)
                for key, value in unweighted_stats(factor).items()
            },
            "cap": FACTOR_CAP,
            "at_cap": mask_share(capped, area),
            "below_1": mask_share(below_1, area),
            "at_1": mask_share(at_1, area),
            "above_1": mask_share(above_1, area),
            "above_2": mask_share(above_2, area),
            "above_3": mask_share(above_3, area),
            "no_factor": mask_share(no_factor, area),
            "flags": flag_rows,
            "histogram": factor_histogram(factor, area),
        },
        "volumes_m3": {key: round(value, 4) for key, value in volumes.items()},
        "subsets": {
            "all": subset_block(
                frame, np.ones(len(frame), dtype=bool), "all eligible polygons"
            ),
            "stocked_cc30_ba15": subset_block(
                frame, stocked, "BASAL_AREA >= 15 and CROWN_CLOSURE >= 30"
            ),
            "high_volume_vri_ge_150": subset_block(
                frame, high_volume, "LIVE_STAND_VOLUME_125 >= 150"
            ),
            "sparse_vri_lt_50": subset_block(
                frame, sparse, "LIVE_STAND_VOLUME_125 < 50"
            ),
        },
        "rotation": {
            "definition": (
                "integer age of maximum MAI (chosen total / age), capped 40..200"
            ),
            "curves": len(rotation_values),
            "median_years": int(np.median(rotation_values)),
            "p10_years": int(np.quantile(rotation_values, 0.10)),
            "p90_years": int(np.quantile(rotation_values, 0.90)),
            "min_years": int(rotation_values.min()),
            "max_years": int(rotation_values.max()),
            "capped_low_curves": rotation_capped_low,
            "capped_high_curves": rotation_capped_high,
            "cmai_fallback_curves": rotation_fallback,
        },
        "by_tsa": group_summary(frame, "tsa"),
        "by_bec": group_summary(frame, "bec"),
        "by_species": group_summary(frame, "species_group"),
        "by_vri_species": group_summary(frame, "vri_species"),
        "factor_monitoring": {
            "definition": (
                "area-weighted stocking-factor distribution by species_group and "
                "BEC zone; share_gt2/gt3 is the share of eligible area with a "
                "factor above 2/3; factor bounded 0-10"
            ),
            "rows": factor_monitoring_table(frame),
        },
        "checks": checks,
        "vri_volume_reconciliation": {
            "join_vri_vol_m3": round(vri_join_m3, 4),
            "calculated_vri_vol_m3": round(vri_calc_m3, 4),
            "difference_m3": round(vri_join_m3 - vri_calc_m3, 6),
        },
    }


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(str(header) for header in headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def mm3(value: float) -> str:
    return f"{value / 1e6:,.3f}"


def ranking_rows(
    rows: list[dict[str, Any]],
    field: str,
    *,
    count: int = 5,
    reverse: bool = False,
) -> list[dict[str, Any]]:
    ordered = sorted(
        rows,
        key=lambda record: (
            record[field] if record[field] is not None else -math.inf,
            -record["area_ha"],
        ),
        reverse=reverse,
    )
    return ordered[:count]


def build_report(summary: dict[str, Any]) -> str:
    factor = summary["factor"]
    volumes = summary["volumes_m3"]
    area_weighted = factor["area_weighted"]
    capped = factor["at_cap"]
    below_one = factor["below_1"]
    above_one = factor["above_1"]
    above_two = factor["above_2"]
    above_three = factor["above_3"]
    at_one = factor["at_1"]
    no_factor = factor["no_factor"]
    rotation = summary["rotation"]

    histogram_rows = [
        [
            row["bin"],
            f"{row['polygons']:,}",
            f"{row['area_ha']:,.1f}",
            f"{row['area_share_pct']:.4f}%",
        ]
        for row in factor["histogram"]
    ]
    flag_rows = [
        [
            f"`{row['flag']}`",
            f"{row['polygons']:,}",
            f"{row['area_ha']:,.1f}",
            f"{row['area_share_pct']:.4f}%",
        ]
        for row in factor["flags"]
    ]
    subset_rows = [
        [
            row["label"],
            f"{row['area_ha']:,.1f}",
            f"{row['vri_merch_m3'] / 1e6:,.3f}",
            f"{row['curve_merch_at_vri_age_unscaled_m3'] / 1e6:,.3f}",
            f"{row['curve_merch_at_vri_age_scaled_m3'] / 1e6:,.3f}",
            f"{row['unscaled_over_vri_at_vri_age']:.4f}",
            f"{row['scaled_over_vri_at_vri_age']:.4f}",
            f"{row['unscaled_over_vri_at_rotation']:.4f}",
            f"{row['scaled_over_vri_at_rotation']:.4f}",
            f"{row['factor_area_weighted_mean']:.4f}",
            f"{row['capped_area_pct']:.2f}%",
        ]
        for row in summary["subsets"].values()
    ]

    def group_table(rows: list[dict[str, Any]], label: str) -> list[str]:
        headers = [
            label,
            "area_ha",
            "factor mean",
            "median",
            "p10",
            "p90",
            "capped %",
            "no-factor %",
            "scaled/unscaled",
            "delta Mm3",
        ]
        body = [
            [
                f"`{row[label]}`",
                f"{row['area_ha']:,.1f}",
                f"{row['factor_area_weighted_mean']:.4f}",
                f"{row['factor_area_weighted_median']:.4f}",
                f"{row['factor_area_weighted_p10']:.4f}",
                f"{row['factor_area_weighted_p90']:.4f}",
                f"{row['capped_area_pct']:.2f}%",
                f"{row['no_factor_area_pct']:.2f}%",
                (
                    f"{row['scaled_over_unscaled_at_vri_age']:.4f}"
                    if row["scaled_over_unscaled_at_vri_age"] is not None
                    else "—"
                ),
                f"{row['delta_at_vri_age_m3'] / 1e6:,.3f}",
            ]
            for row in rows
        ]
        return [markdown_table(headers, body), ""]

    def ranking_section(
        rows: list[dict[str, Any]], label: str, title: str
    ) -> list[str]:
        lowest = ranking_rows(rows, "factor_area_weighted_mean", count=5)
        highest = ranking_rows(
            rows, "factor_area_weighted_mean", count=5, reverse=True
        )
        return [
            f"### {title}",
            "",
            f"Lowest area-weighted mean factor ({label}):",
            "",
            *group_table(lowest, label),
            f"Highest area-weighted mean factor ({label}):",
            "",
            *group_table(highest, label),
        ]

    lines = [
        "# Per-polygon stocking scaler — final BC RYSC layer",
        "",
        f"Generated {summary['generated_utc']}.",
        "",
        "## Status",
        "",
        (
            f"The scaler covers **{summary['coverage']['eligible_polygons']:,} "
            f"eligible polygons / {summary['coverage']['eligible_area_ha']:,.1f} ha** "
            f"across **{summary['coverage']['keys']:,} keys** and "
            f"**{summary['coverage']['curves']:,} current curves** "
            "(the 597-curve RYSC assembly plus the local H4 tile PINU.CON "
            "curve). No curve was refit and no VDYP curve was used. The curve "
            "arrays are unchanged; the scaled values are a separate per-polygon "
            "application."
        ),
        "",
        "## Basis and method",
        "",
        (
            "VRI `LIVE_STAND_VOLUME_125` is **net merchantable 12.5 cm** volume "
            "(m3/ha): 30 cm stump, 10 cm top DIB, net of BEC decay/waste/"
            "breakage. The final `chosen` curves are **total 7.5 cm whole-stem "
            "gross** volume (m3/ha). The curve total is converted to curve "
            "merchantable at the polygon VRI age with the observed BC PSP basis "
            "ratio `VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5)`, by species group and "
            "whole-stem volume class. The ratio is a measured basis conversion, "
            "not the Boudewyn et al. (2007) Table 14 model: Table 14 expects the "
            "full live-tree total, while the curve is already a 7.5 cm "
            "whole-stem volume. The implementation is "
            "`workflows.national.biomass.merchantable_12_5`; the table is "
            "`parameters/psp_merchantable_12_5_ratio.csv`."
        ),
        "",
        (
            "For each eligible polygon: (1) linearly interpolate the current "
            "delivery `chosen` curve at the VRI age, clipped to 1–200; "
            "(2) convert that total to 12.5 cm net merchantable with the PSP "
            "ratio table; "
            "(3) compute `stocking_factor = clip(VRI_merch / "
            f"curve_merch_at_age, 0.0, {FACTOR_CAP:g})`; (4) apply the factor to "
            "the whole curve, `scaled_total(a) = curve_total(a) * factor` and "
            "`scaled_merch(a) = curve_merch(a) * factor`; (5) report the scaled "
            "volume at the VRI age and at the WS4 rotation age; (6) report the "
            "full frame, stocked, high-volume, and sparse subsets."
        ),
        "",
        (
            "The factor is a stand-level level/stocking factor, bounded 0.0 to "
            f"{FACTOR_CAP:g}. It can adjust the curve down toward a below-potential "
            "observed stand or up toward a VRI level above the curve potential; "
            "it can exceed 2 where the RSYC curve is below the observed VRI. The "
            "raw curve remains the fully stocked potential and is not refit. If "
            "the curve merchantable is <= 0, or VRI is missing/0, the factor is 0 "
            "and the polygon is flagged `no_factor`."
        ),
        "",
        "### Curve species and ecozone",
        "",
        (
            "The base 485-curve pool uses its own `v310_metrics.csv` species and "
            "the recorded `rsyc_onset.csv` ecozone metadata. The 9-TSA, "
            "no-source, and local H4 curves use the source tile/BEC record; "
            "high-elevation IMA/ESSF is held in the Montane Cordillera where a "
            "northern tile also touches the Boreal Plains. The merchantable "
            "conversion is genus/group based, so the old Table 14 ecozone donor "
            "fallback no longer applies. "
            f"Merchantable groups used: **{', '.join(summary['coverage']['merchantable_groups'])}**."
        ),
        "",
        (
            "The current delivery curve is resolved from each polygon's "
            "`final_key` through `final_bc_layer.json`; this is the same "
            "`chosen` array the review page shows. The legacy `curve_uid` in the "
            "polygon join belongs to the earlier NEW-fit assignment and is "
            "retained only for audit."
        ),
        "",
        "### WS4 rotation",
        "",
        (
            "The WS4 rotation is the integer age of maximum mean annual "
            "increment on the chosen **total** curve (volume / age), capped to "
            "40–200. This mirrors "
            "`workflows/national/facilities/ws4_sustainable_119m."
            "compute_rotation_table`. A uniform stocking factor does not change "
            "the argmax age. If a curve has no positive MAI, the curve CMAI age "
            "is used and recorded as `curve_cmai_fallback`."
        ),
        "",
        markdown_table(
            ["rotation item", "value"],
            [
                ["curves", f"{rotation['curves']:,}"],
                ["median age", f"{rotation['median_years']} yr"],
                ["p10 / p90", f"{rotation['p10_years']} / {rotation['p90_years']} yr"],
                ["range", f"{rotation['min_years']}–{rotation['max_years']} yr"],
                ["capped low at 40", f"{rotation['capped_low_curves']:,}"],
                ["capped high at 200", f"{rotation['capped_high_curves']:,}"],
                ["CMAI fallback", f"{rotation['cmai_fallback_curves']:,}"],
            ],
        ),
        "",
        "## Factor distribution",
        "",
        markdown_table(
            ["statistic", "area-weighted", "unweighted"],
            [
                [
                    "mean",
                    f"{area_weighted['mean']:.6f}",
                    f"{factor['unweighted']['mean']:.6f}",
                ],
                [
                    "median",
                    f"{area_weighted['median']:.6f}",
                    f"{factor['unweighted']['median']:.6f}",
                ],
                [
                    "p10",
                    f"{area_weighted['p10']:.6f}",
                    f"{factor['unweighted']['p10']:.6f}",
                ],
                [
                    "p90",
                    f"{area_weighted['p90']:.6f}",
                    f"{factor['unweighted']['p90']:.6f}",
                ],
                [
                    "min",
                    f"{area_weighted['min']:.6f}",
                    f"{factor['unweighted']['min']:.6f}",
                ],
                [
                    "max",
                    f"{area_weighted['max']:.6f}",
                    f"{factor['unweighted']['max']:.6f}",
                ],
            ],
        ),
        "",
        markdown_table(
            ["factor share", "polygons", "area_ha", "area share"],
            [
                [
                    f"at {FACTOR_CAP:g} cap",
                    f"{capped['polygons']:,}",
                    f"{capped['area_ha']:,.1f}",
                    f"{capped['area_pct']:.4f}%",
                ],
                [
                    "above 3.0",
                    f"{above_three['polygons']:,}",
                    f"{above_three['area_ha']:,.1f}",
                    f"{above_three['area_pct']:.4f}%",
                ],
                [
                    "above 2.0",
                    f"{above_two['polygons']:,}",
                    f"{above_two['area_ha']:,.1f}",
                    f"{above_two['area_pct']:.4f}%",
                ],
                [
                    "above 1.0",
                    f"{above_one['polygons']:,}",
                    f"{above_one['area_ha']:,.1f}",
                    f"{above_one['area_pct']:.4f}%",
                ],
                [
                    "below 1.0",
                    f"{below_one['polygons']:,}",
                    f"{below_one['area_ha']:,.1f}",
                    f"{below_one['area_pct']:.4f}%",
                ],
                [
                    "exactly 1.0",
                    f"{at_one['polygons']:,}",
                    f"{at_one['area_ha']:,.1f}",
                    f"{at_one['area_pct']:.4f}%",
                ],
                [
                    "no factor",
                    f"{no_factor['polygons']:,}",
                    f"{no_factor['area_ha']:,.1f}",
                    f"{no_factor['area_pct']:.4f}%",
                ],
            ],
        ),
        "",
        markdown_table(
            ["factor bin", "polygons", "area_ha", "area share"], histogram_rows
        ),
        "",
        markdown_table(
            ["flag", "polygons", "area_ha", "area share"], flag_rows
        ),
        "",
        "## Factor >2 monitoring by species group and BEC",
        "",
        (
            "Area-weighted factor distribution over the 4,240,756 eligible "
            "polygons. `>2` and `>3` are shares of eligible area, not polygon "
            "counts. Option A accepts factors above 2 as explicit calibration; "
            "this table monitors where the tail sits rather than treating it as "
            "a defect."
        ),
        "",
        markdown_table(
            [
                "species group",
                "BEC",
                "area_ha",
                "polygons",
                "mean",
                "median",
                "p10",
                "p90",
                ">2 %",
                ">3 %",
            ],
            [
                [
                    row["species_group"],
                    row["bec"],
                    f"{row['area_ha']:,.1f}",
                    f"{row['polygons']:,}",
                    f"{row['factor_area_weighted_mean']:.4f}",
                    f"{row['factor_area_weighted_median']:.4f}",
                    f"{row['factor_area_weighted_p10']:.4f}",
                    f"{row['factor_area_weighted_p90']:.4f}",
                    f"{row['factor_area_gt2_pct']:.4f}",
                    f"{row['factor_area_gt3_pct']:.4f}",
                ]
                for row in summary["factor_monitoring"]["rows"]
            ],
        ),
        "",
        "## Estate merchantable volume",
        "",
        (
            "All volumes are merchantable volume (m3). Unscaled is the current "
            "curve at the polygon VRI age or WS4 rotation age; scaled applies "
            "the per-polygon factor. VRI is the observed net merchantable 12.5 "
            "cm volume."
        ),
        "",
        markdown_table(
            ["volume", "m3", "Mm3"],
            [
                ["VRI net merchantable", f"{volumes['vri_merch_m3']:,.1f}", mm3(volumes["vri_merch_m3"])],
                [
                    "curve at VRI age, unscaled",
                    f"{volumes['curve_merch_at_vri_age_unscaled_m3']:,.1f}",
                    mm3(volumes["curve_merch_at_vri_age_unscaled_m3"]),
                ],
                [
                    "curve at VRI age, scaled",
                    f"{volumes['curve_merch_at_vri_age_scaled_m3']:,.1f}",
                    mm3(volumes["curve_merch_at_vri_age_scaled_m3"]),
                ],
                [
                    "change at VRI age",
                    f"{volumes['delta_at_vri_age_m3']:,.1f}",
                    mm3(volumes["delta_at_vri_age_m3"]),
                ],
                [
                    "curve at WS4 rotation, unscaled",
                    f"{volumes['curve_merch_at_rotation_unscaled_m3']:,.1f}",
                    mm3(volumes["curve_merch_at_rotation_unscaled_m3"]),
                ],
                [
                    "curve at WS4 rotation, scaled",
                    f"{volumes['curve_merch_at_rotation_scaled_m3']:,.1f}",
                    mm3(volumes["curve_merch_at_rotation_scaled_m3"]),
                ],
                [
                    "change at WS4 rotation",
                    f"{volumes['delta_at_rotation_m3']:,.1f}",
                    mm3(volumes["delta_at_rotation_m3"]),
                ],
            ],
        ),
        "",
        markdown_table(
            ["comparison", "at VRI age", "at WS4 rotation"],
            [
                [
                    "scaled / unscaled",
                    f"{volumes['scaled_over_unscaled_at_vri_age']:.4f}",
                    f"{volumes['scaled_over_unscaled_at_rotation']:.4f}",
                ],
                [
                    "unscaled / VRI",
                    f"{volumes['unscaled_over_vri_at_vri_age']:.4f}",
                    f"{volumes['unscaled_over_vri_at_rotation']:.4f}",
                ],
                [
                    "scaled / VRI",
                    f"{volumes['scaled_over_vri_at_vri_age']:.4f}",
                    f"{volumes['scaled_over_vri_at_rotation']:.4f}",
                ],
            ],
        ),
        "",
        (
            f"Exact change at the VRI age: **{volumes['delta_at_vri_age_m3']:,.1f} m3 "
            f"({mm3(volumes['delta_at_vri_age_m3'])} Mm3), "
            f"{100.0 * (volumes['scaled_over_unscaled_at_vri_age'] - 1.0):.4f}%** "
            "relative to the unscaled curve. "
            f"Exact change at the WS4 rotation: **{volumes['delta_at_rotation_m3']:,.1f} m3 "
            f"({mm3(volumes['delta_at_rotation_m3'])} Mm3), "
            f"{100.0 * (volumes['scaled_over_unscaled_at_rotation'] - 1.0):.4f}%**."
        ),
        "",
        "## Subset comparison",
        "",
        (
            "The stocked subset is `BASAL_AREA >= 15 m2/ha` and "
            "`CROWN_CLOSURE >= 30%`; the high-volume subset is "
            "`LIVE_STAND_VOLUME_125 >= 150 m3/ha`; the sparse subset is "
            "`< 50 m3/ha`. All values are area-weighted polygon aggregates."
        ),
        "",
        markdown_table(
            [
                "subset",
                "area_ha",
                "VRI Mm3",
                "curve Mm3",
                "scaled Mm3",
                "unscaled/VRI @VRI",
                "scaled/VRI @VRI",
                "unscaled/VRI @WS4",
                "scaled/VRI @WS4",
                "factor mean",
                "capped %",
            ],
            subset_rows,
        ),
        "",
        "## Rankings by TSA, BEC, and species",
        "",
        *ranking_section(summary["by_tsa"], "tsa", "TSA"),
        *ranking_section(summary["by_bec"], "bec", "BEC zone"),
        *ranking_section(summary["by_species"], "species_group", "Species group"),
        "## Verification",
        "",
        markdown_table(
            ["check", "result"],
            [
                [name, "PASS" if value else ("not run" if value is None else "FAIL")]
                for name, value in summary["checks"].items()
            ],
        ),
        "",
        (
            "Eligible rows: "
            f"**{summary['coverage']['eligible_polygons']:,}**; area: "
            f"**{summary['coverage']['eligible_area_ha']:,.1f} ha**; keys: "
            f"**{summary['coverage']['keys']:,}**; curves: "
            f"**{summary['coverage']['curves']:,}**. "
            "The VRI volume reconciles to the join "
            f"(difference {summary['vri_volume_reconciliation']['difference_m3']:,.6f} m3)."
        ),
        "",
        "## Caveats",
        "",
        (
            "- The factor is a stocking correction, not an independent inventory "
            "audit. It assumes the VRI 12.5 cm net merchantable volume and the "
            "PSP-observed 12.5 cm net / 7.5 cm whole-stem ratio are the right "
            "common basis."
        ),
        (
            f"- The {no_factor['polygons']:,} no-factor polygons "
            f"({no_factor['area_pct']:.4f}% of area) have missing/zero VRI or a "
            "zero curve total at the VRI age; the specified rule sets their "
            "factor and scaled volume to 0."
        ),
        (
            "- The factor is a stand-level level/stocking adjustment bounded "
            f"0.0–{FACTOR_CAP:g}, not an independent inventory audit. Values "
            "below 1 lower the curve toward a below-potential stand; values "
            "above 1 raise it toward a VRI level above the curve potential. The "
            "raw curve remains the fully stocked potential and is not refit."
        ),
        (
            "- Factors above 2 mean the RSYC curve merchantable at the VRI age is "
            "less than half the observed VRI merchantable. That is a curve-level "
            "gap, not a stocking effect: the scaler is matching the observed "
            "level without changing the curve shape or refitting the raw curve."
        ),
        (
            f"- A factor at the {FACTOR_CAP:g} cap means the observed VRI "
            f"merchantable is at least {FACTOR_CAP:g} times the curve "
            "merchantable at the VRI age; the curve is not raised further by "
            "design."
        ),
        (
            "- The local H4 tile PINU.CON curve has no BEC field. It is used only "
            "for the explicit H4/SBPS pine key and is scaled with the same rule."
        ),
        (
            f"- {summary['coverage']['vri_age_clipped_polygons']:,} polygons / "
            f"{summary['coverage']['vri_age_clipped_area_ha']:,.1f} ha have a VRI "
            "age outside 1–200 and are evaluated at the nearest curve endpoint."
        ),
        (
            "- No curve array was edited. The raw and chosen arrays in both "
            "payload copies are byte-for-byte value-identical before and after "
            "the stocking metadata is attached."
        ),
        "",
        "## Artifacts",
        "",
        f"- `{summary['outputs']['scaled_polygon_join']}`",
        f"- `{summary['outputs']['stocking_summary']}`",
        f"- `{summary['outputs']['stocking_curve_metadata']}`",
        f"- `{summary['outputs']['report']}`",
        "",
    ]
    return "\n".join(lines)


def write_curve_metadata(infos: dict[str, CurveInfo]) -> None:
    rows = []
    for info in sorted(infos.values(), key=lambda record: record.curve_id):
        rows.append(
            {
                "curve_id": info.curve_id,
                "uid": info.uid,
                "species": info.species,
                "bec": info.bec,
                "tile": info.tile,
                "ecozone": info.ecozone,
                "ecozone_code": info.ecozone_code,
                "merch_group": info.merch_group,
                "merch_basis": MERCH_BASIS,
                "cmai_age": info.cmai_age,
                "rotation_raw": info.rotation_raw,
                "rotation_age": info.rotation_age,
                "rotation_source": info.rotation_source,
                "curve_max_total_m3ha": round(float(info.total.max()), 6),
                "curve_max_merch_m3ha": round(float(info.merch.max()), 6),
                "total_at_rotation_m3ha": round(info.total_at_rotation, 6),
                "merch_at_rotation_m3ha": round(info.merch_at_rotation, 6),
            }
        )
    pd.DataFrame(rows).to_csv(OUT_CURVE_METADATA, index=False)


def curve_signature(curve: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(curve, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def publish_payload(
    payload: dict[str, Any], updates: dict[str, dict[str, Any]]
) -> bool:
    """Attach stocking metadata to both payloads without touching curves."""

    before = {
        str(curve_id): curve_signature(curve)
        for curve_id, curve in payload["curves"].items()
    }
    for key in payload["keys"]:
        key_name = str(key["key"])
        require(key_name in updates, f"payload key {key_name} has no stocking update")
        key.update(updates[key_name])
    payload["stocking"] = {
        "basis": MERCH_BASIS,
        "vri_volume_basis": "merch_12_5_net",
        "curve_volume_basis": "total_7_5_whole_stem_gross",
        "conversion": (
            "observed BC PSP VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5) "
            "by species group and volume class"
        ),
        "ratio_source": (
            "workflows/national/biomass/parameters/"
            "psp_merchantable_12_5_ratio.csv"
        ),
        "factor": (
            f"clip(VRI_merch_12_5_net / curve_merch_12_5_net_at_vri_age, 0, "
            f"{FACTOR_CAP:g})"
        ),
        "factor_role": "stand_level_level_factor",
        "factor_cap": FACTOR_CAP,
    }
    encoded = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    for target in (CURVES_PAYLOAD, PORTAL_PAYLOAD):
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(encoded, encoding="utf-8")
        os.replace(temporary, target)
    require(
        CURVES_PAYLOAD.read_bytes() == PORTAL_PAYLOAD.read_bytes(),
        "UI and portal payloads differ after publication",
    )
    reread = read_json(CURVES_PAYLOAD)
    after = {
        str(curve_id): curve_signature(curve)
        for curve_id, curve in reread["curves"].items()
    }
    require(before == after, "a curve array changed during publication")
    require(len(reread["keys"]) == EXPECTED_KEYS, "published key count changed")
    require(
        reread.get("stocking", {}).get("basis") == MERCH_BASIS,
        "published payload lacks the 12.5 cm net stocking basis",
    )
    for key in reread["keys"]:
        for field in (
            "stocking_factor",
            "scaled_curve_at_vri_age",
            "scaled_merch_at_rotation",
            "ws4_rotation_age",
        ):
            require(field in key, f"published key {key['key']} lacks {field}")
    log(
        f"published stocking metadata to both payloads "
        f"({CURVES_PAYLOAD.stat().st_size:,} bytes); curve arrays unchanged"
    )
    return True


def publish_coverage(summary: dict[str, Any]) -> None:
    """Attach the stocking summary to both coverage payloads."""

    block = {
        "basis": MERCH_BASIS,
        "factor": (
            f"clip(VRI_merch_12_5_net / curve_merch_12_5_net_at_vri_age, 0, "
            f"{FACTOR_CAP:g})"
        ),
        "factor_role": "stand_level_level_factor",
        "factor_cap": FACTOR_CAP,
        "generated_utc": summary["generated_utc"],
        "coverage": summary["coverage"],
        "factor_area_weighted": summary["factor"]["area_weighted"],
        "at_cap": summary["factor"]["at_cap"],
        "below_1": summary["factor"]["below_1"],
        "at_1": summary["factor"]["at_1"],
        "above_1": summary["factor"]["above_1"],
        "above_2": summary["factor"]["above_2"],
        "above_3": summary["factor"]["above_3"],
        "no_factor": summary["factor"]["no_factor"],
        "volumes_m3": summary["volumes_m3"],
        "subsets": summary["subsets"],
        "checks": summary["checks"],
    }
    for target in (UI_COVERAGE, PORTAL_COVERAGE):
        require(target.is_file(), f"missing coverage payload: {target}")
        payload = read_json(target)
        payload["generated_utc"] = summary["generated_utc"]
        payload["stocking_scaler"] = block
        encoded = json.dumps(payload, indent=2, allow_nan=False) + "\n"
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(encoded, encoding="utf-8")
        os.replace(temporary, target)
    require(
        UI_COVERAGE.read_bytes() == PORTAL_COVERAGE.read_bytes(),
        "UI and portal coverage payloads differ after publication",
    )
    log(
        "published stocking summary to both coverage payloads "
        f"({UI_COVERAGE.stat().st_size:,} bytes)"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--publish",
        action="store_true",
        help="attach key-level stocking fields to the UI and portal payloads",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    started = time.time()
    args = parse_args(argv)
    STOCKING_DIR.mkdir(parents=True, exist_ok=True)

    payload = read_json(CURVES_PAYLOAD)
    require(len(payload["keys"]) == EXPECTED_KEYS, "payload key count is not 1,647")
    require(
        all(str(key["key"]) for key in payload["keys"]),
        "payload has a blank key",
    )
    log(
        f"payload: {len(payload['keys']):,} keys / "
        f"{len(payload['curves']):,} curves"
    )

    infos = load_curve_infos(payload)
    frame = load_eligible_polygons(payload)
    scaled = build_polygon_scaler(frame, infos)
    del frame

    updates = build_key_updates(scaled, payload, infos)
    curve_arrays_unchanged = publish_payload(payload, updates) if args.publish else None
    summary = build_summary(scaled, payload, infos, curve_arrays_unchanged)

    log("writing scaled polygon join")
    scaled.to_parquet(OUT_PARQUET, index=False, compression="zstd")
    write_curve_metadata(infos)
    OUT_SUMMARY.write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    OUT_REPORT.write_text(build_report(summary), encoding="utf-8")
    if args.publish:
        publish_coverage(summary)

    volumes = summary["volumes_m3"]
    factor = summary["factor"]
    log(
        f"wrote {OUT_PARQUET} ({OUT_PARQUET.stat().st_size:,} bytes, "
        f"{len(scaled):,} rows)"
    )
    log(f"wrote {OUT_SUMMARY} ({OUT_SUMMARY.stat().st_size:,} bytes)")
    log(f"wrote {OUT_REPORT} ({OUT_REPORT.stat().st_size:,} bytes)")
    log(
        "factor: area-weighted mean "
        f"{factor['area_weighted']['mean']:.6f}, median "
        f"{factor['area_weighted']['median']:.6f}, p10 "
        f"{factor['area_weighted']['p10']:.6f}, p90 "
        f"{factor['area_weighted']['p90']:.6f}; above 1.0 "
        f"{factor['above_1']['area_pct']:.4f}% of area; above 2.0 "
        f"{factor['above_2']['area_pct']:.4f}% of area; above 3.0 "
        f"{factor['above_3']['area_pct']:.4f}% of area; at {FACTOR_CAP:g} cap "
        f"{factor['at_cap']['area_pct']:.4f}% of area; no-factor "
        f"{factor['no_factor']['area_pct']:.4f}% of area"
    )
    log(
        "merchantable volume: VRI "
        f"{volumes['vri_merch_m3'] / 1e6:,.3f} Mm3; curve at VRI age unscaled "
        f"{volumes['curve_merch_at_vri_age_unscaled_m3'] / 1e6:,.3f} Mm3; scaled "
        f"{volumes['curve_merch_at_vri_age_scaled_m3'] / 1e6:,.3f} Mm3 "
        f"({volumes['delta_at_vri_age_m3'] / 1e6:+,.3f} Mm3); rotation unscaled "
        f"{volumes['curve_merch_at_rotation_unscaled_m3'] / 1e6:,.3f} Mm3; scaled "
        f"{volumes['curve_merch_at_rotation_scaled_m3'] / 1e6:,.3f} Mm3 "
        f"({volumes['delta_at_rotation_m3'] / 1e6:+,.3f} Mm3)"
    )
    log(f"done in {time.time() - started:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
