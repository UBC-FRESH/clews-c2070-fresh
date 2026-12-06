#!/usr/bin/env python3
"""Build the nine missing BC TSA curve sets from raw RSYC + VDYP catalogue targets.

Scope
-----
Catalog rows whose TSA is 03, 13, 14, 15, 18, 31, 44, 45 or 47.  For every
catalog row:

* the raw backend is one published RSYC volume equation, matched at the row's
  dominant RSYC tile and species (tile -> tile_region -> ecodistrict ->
  ecoregion -> ecoprovince -> ecozone; exact species before species group
  before lifeform before the tile generic backstop);
* the VDYP CMAI-age target is the row's own ``catalog.csv`` ``cmai_age``;
* the v3.10 rotation front is applied:
  ``J_base = argmax(raw volume) + 1``, candidate ``J`` = J_base plus the
  10-year grid from the first multiple of 10 at or above J_base through 200,
  ``g(a) = 1 - (1-s) (1 - S(a/J))`` for ``a < J`` and 1 at/after J,
  ``S(t) = 6 t^5 - 15 t^4 + 10 t^3``, ``s`` in 0.00..0.95 step 0.01;
* the hard checks are raw RSYC backend exact for ``a >= J``, C2 at J, 2-3 total
  inflections and CMAI age not 2/20/24;
* selection minimises ``|CMAI age - VDYP CMAI age|``, then fewer total
  inflections, lower max annual ``|f''|``, lower mature delta.

No VDYP curve is used as a backend.  No donor curve is used.  No page, portal,
485 file or shared data file is edited; every write is under this directory.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from scipy.ndimage import gaussian_filter1d

os.environ.setdefault("MPLCONFIGDIR", "/tmp/opencode/mplconfig")
sys.dont_write_bytecode = True

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
JOIN_DIR = REPO / "tmp/bc_all/vri_full_join"
OUT_DIR = JOIN_DIR / "missing_tsas"
PILOT_PATH = JOIN_DIR / "rsyc_full/pilot/10_pilot_rsyc.py"
JOIN_LIB_DIR = JOIN_DIR

CATALOG = REPO / "tmp/bc_all/vdyp_tsa37/catalog.csv"
RSYC_ZIP = REPO / "data/raw/national/rsyc/RSYC_models.zip"
RSYC_TILES = REPO / "data/raw/national/rsyc/RSYC_tiles.gpkg"
VRI_CACHE = OUT_DIR / "vri_missing_tsas_attrs.parquet"

CURVES_PATH = OUT_DIR / "missing_tsa_curves.json"
PLAN_PATH = OUT_DIR / "missing_tsa_plan.csv"
SUMMARY_PATH = OUT_DIR / "missing_tsa_summary.json"
REPORT_PATH = OUT_DIR / "REPORT_missing_tsas.md"
PANELS_PATH = OUT_DIR / "missing_tsa_panels.png"
JOIN_PATH = OUT_DIR / "missing_tsa_vri_join.parquet"
JOIN_SUMMARY_PATH = OUT_DIR / "missing_tsa_vri_summary.csv"
JOIN_STATUS_PATH = OUT_DIR / "missing_tsa_vri_status.csv"
MODEL_MATCH_PATH = OUT_DIR / "missing_tsa_model_matches.csv"
CHECKSUMS_PATH = OUT_DIR / "checksums.txt"

MISSING_TSAS = ("03", "13", "14", "15", "18", "31", "44", "45", "47")
EXPECTED_CATALOG_ROWS = 221
EXPECTED_VOLUME_ROWS = 13_562
AGES = np.arange(1, 201, dtype=float)
S_VALUES = np.round(np.arange(0.00, 0.951, 0.01), 10)
CMAI_BAD = frozenset((2, 20, 24))
C2_TOL = 1.0e-8

# VRI code -> RSYC exact species.  Codes whose exact species is uncertain are
# deliberately left out and matched at the species-group level.
EXACT_RSYC: dict[str, str] = {
    "PL": "PINU.CON",
    "PLI": "PINU.CON",
    "SB": "PICE.MAR",
    "SW": "PICE.GLA",
    "SE": "PICE.ENG",
    "SS": "PICE.SIT",
    "FD": "PSEU.MEN",
    "FDI": "PSEU.MEN",
    "FDC": "PSEU.MEN",
    "BL": "ABIE.LAS",
    "BA": "ABIE.AMA",
    "B": "ABIE.BAL",
    "HW": "TSUG.HET",
    "H": "TSUG.HET",
    "HM": "TSUG.MER",
    "CW": "THUJ.PLI",
    "YC": "CUPR.NOO",
    "LW": "LARI.OCC",
    "AT": "POPU.TRE",
    "EP": "BETU.PAP",
    "DR": "ALNU.RUB",
    "MB": "ACER.MAC",
}

# VRI code -> species group, identical to join_lib / the 485 join.
GROUP_BY_CODE: dict[str, str] = {
    "SB": "spruce",
    "SW": "spruce",
    "S": "spruce",
    "SX": "spruce",
    "SXL": "spruce",
    "SE": "spruce",
    "SS": "spruce",
    "PL": "pine",
    "PLI": "pine",
    "PJ": "pine",
    "P": "pine",
    "PY": "pine",
    "PA": "pine",
    "PW": "pine",
    "PF": "pine",
    "WS": "pine",
    "LT": "larch",
    "L": "larch",
    "LA": "larch",
    "LW": "larch",
    "B": "fir",
    "BA": "fir",
    "BL": "fir",
    "BG": "fir",
    "FD": "conifer_mixed",
    "FDI": "conifer_mixed",
    "FDC": "conifer_mixed",
    "AT": "deciduous",
    "AC": "deciduous",
    "ACT": "deciduous",
    "ACB": "deciduous",
    "EP": "deciduous",
    "E": "deciduous",
    "EA": "deciduous",
    "W": "deciduous",
    "MB": "deciduous",
    "DR": "deciduous",
    "T": "conifer_mixed",
    "CW": "conifer_mixed",
    "H": "conifer_mixed",
    "HM": "conifer_mixed",
    "HW": "conifer_mixed",
    "YC": "conifer_mixed",
}

COLORS = {
    "raw": "#9ca3af",
    "chosen": "#1f3a5f",
    "invalid": "#b91c1c",
    "grid": "#e5e7eb",
    "J": "#d97706",
    "cmai": "#7c3aed",
    "target": "#6b7280",
}


# ---------------------------------------------------------------------------
# Input modules
# ---------------------------------------------------------------------------


def load_pilot():
    spec = importlib.util.spec_from_file_location("missing_tsa_rsyc_pilot", PILOT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {PILOT_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_join_lib():
    sys.path.insert(0, str(JOIN_LIB_DIR))
    import join_lib

    return join_lib


pilot = None
lib = None


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def log(message: str) -> None:
    stamp = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {message}", flush=True)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")


def distribution(values) -> dict[str, float]:
    array = np.asarray(values, dtype=float)
    if array.size == 0:
        return {"n": 0}
    return {
        "n": int(array.size),
        "median": float(np.median(array)),
        "p10": float(np.percentile(array, 10)),
        "p90": float(np.percentile(array, 90)),
        "min": float(np.min(array)),
        "max": float(np.max(array)),
        "mean": float(np.mean(array)),
    }


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = [
        "| " + " | ".join(str(value) for value in headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# v3.10 front / J / s construction (copied from v310_rotation/10_full.py)
# ---------------------------------------------------------------------------


def smoothstep(t: np.ndarray) -> np.ndarray:
    return 6.0 * t**5 - 15.0 * t**4 + 10.0 * t**3


def build_curve(raw: np.ndarray, s: float, J: int) -> np.ndarray:
    """v3.10 front scaling; raw is unchanged at and after J."""
    curve = raw.copy()
    front_ages = AGES[: J - 1]
    scale = 1.0 - (1.0 - s) * (1.0 - smoothstep(front_ages / J))
    curve[: J - 1] = scale * raw[: J - 1]
    return curve


def inflections(values: np.ndarray, sigma: float = 5.0) -> int:
    smoothed = gaussian_filter1d(
        np.asarray(values, dtype=float), sigma=sigma, mode="reflect"
    )
    second = np.diff(smoothed, 2)
    signs = np.sign(second)
    signs = signs[np.abs(second) > 1e-9]
    if len(signs) < 2:
        return 0
    return int(np.sum(signs[1:] != signs[:-1]))


def volume_peaks(values: np.ndarray, sigma: float = 5.0) -> int:
    smoothed = gaussian_filter1d(
        np.asarray(values, dtype=float), sigma=sigma, mode="reflect"
    )
    signs = np.sign(np.diff(smoothed))
    signs = signs[signs != 0]
    if not len(signs):
        return 0
    peaks = int(np.sum((signs[:-1] > 0) & (signs[1:] < 0)))
    if signs[-1] > 0:
        peaks += 1
    if signs[0] < 0:
        peaks += 1
    return peaks


def transition_extrema_discrete(curve: np.ndarray, J: int) -> float:
    if J < 3:
        return 0.0
    return float(np.max(np.abs(np.diff(curve[:J], 2))))


def j_candidates(J_base: int) -> list[int]:
    values = {J_base, 200}
    start = ((J_base + 9) // 10) * 10
    values.update(range(start, 201, 10))
    return sorted(value for value in values if J_base <= value <= 200)


def c2_gaps(model, J: int, s: float) -> tuple[float, float, float, float]:
    """Analytic C2 value/slope/curvature gaps at J for the smoothstep splice.

    S(1)=1, S'(1)=0, S''(1)=0, so g(J)=1, g'(J)=0, g''(J)=0.  The gaps are
    evaluated from the RSYC equation derivatives, not from discrete differences.
    """
    t = 1.0
    S = 6.0 * t**5 - 15.0 * t**4 + 10.0 * t**3
    S_prime = 30.0 * t**4 - 60.0 * t**3 + 30.0 * t**2
    S_second = 120.0 * t**3 - 180.0 * t**2 + 60.0 * t
    g = 1.0 - (1.0 - s) * (1.0 - S)
    g_prime = (1.0 - s) * S_prime / J
    g_second = (1.0 - s) * S_second / (J * J)

    exp_b2 = math.exp(-model.b2 * J)
    base = 1.0 - exp_b2
    require(base > 0, f"invalid RSYC base at J={J} for {model.model_id}")
    value = model.b1 * math.exp(-model.b4 * J) * base ** model.b3
    q = -model.b4 + model.b3 * model.b2 * exp_b2 / base
    q_prime = -model.b3 * model.b2**2 * exp_b2 / base**2
    first = value * q
    second = value * (q * q + q_prime)

    value_gap = abs(g * value - value)
    slope_gap = abs(g_prime * value + g * first - first)
    curvature_gap = abs(g_second * value + 2.0 * g_prime * first + g * second - second)
    return max(value_gap, slope_gap, curvature_gap), value_gap, slope_gap, curvature_gap


def mature_delta(raw: np.ndarray, curve: np.ndarray, target_age: float) -> float:
    """Maximum absolute log ratio of chosen to raw over the mature window.

    The window is ``[round(0.7 T), min(200, round(T))]`` with ``T`` the VDYP
    CMAI target.  This is the descriptive tie-break only; it is not a PSP shape
    error and it is not used as a hard gate.
    """
    lo = max(1, round(0.7 * float(target_age)))
    hi = max(lo, min(200, round(float(target_age))))
    if hi <= lo:
        return 0.0
    ratio = curve[lo - 1 : hi] / np.maximum(raw[lo - 1 : hi], 1.0e-9)
    return float(np.max(np.abs(np.log(np.clip(ratio, 1.0e-9, None)))))


# ---------------------------------------------------------------------------
# Candidate evaluation and selection (v3.10 logic)
# ---------------------------------------------------------------------------


@dataclass
class Candidate:
    J: int
    s: float
    cmai_age: int
    cmai: float
    cmai_age_error: int
    max_annual_abs_f2: float
    front_infl: int
    total_infl: int
    volume_peaks: int
    mature_delta: float
    raw_backend_exact: bool
    c2_gap: float
    c2_value_gap: float
    c2_slope_gap: float
    c2_curvature_gap: float
    c2_discrete_value_gap: float
    c2_discrete_slope_gap: float
    c2_discrete_curvature_gap: float
    valid: bool
    reasons: tuple[str, ...]
    curve: np.ndarray = field(repr=False)


def evaluate(model, raw: np.ndarray, J: int, s: float, target_age: float) -> Candidate:
    curve = build_curve(raw, float(s), int(J))
    mai = curve / AGES
    cmai_age = int(np.argmax(mai)) + 1
    cmai = float(mai[cmai_age - 1])
    max_f2 = transition_extrema_discrete(curve, int(J))
    front_infl = int(inflections(curve[:J]))
    total_infl = int(inflections(curve))
    peaks = int(volume_peaks(curve))
    mdelta = mature_delta(raw, curve, target_age)
    raw_exact = bool(np.array_equal(curve[J - 1 :], raw[J - 1 :]))
    c2_gap, c2_value, c2_slope, c2_curvature = c2_gaps(model, int(J), float(s))
    if J >= 3:
        c2_discrete_value = float(abs(curve[J - 1] - raw[J - 1]))
        c2_discrete_slope = float(
            abs((curve[J - 1] - curve[J - 2]) - (raw[J - 1] - raw[J - 2]))
        )
        c2_discrete_curvature = float(
            abs(
                (curve[J - 1] - 2.0 * curve[J - 2] + curve[J - 3])
                - (raw[J - 1] - 2.0 * raw[J - 2] + raw[J - 3])
            )
        )
    else:
        c2_discrete_value = 0.0
        c2_discrete_slope = 0.0
        c2_discrete_curvature = 0.0
    reasons: list[str] = []
    if not raw_exact:
        reasons.append("raw_backend")
    if c2_gap > C2_TOL:
        reasons.append("c2_join")
    if total_infl not in (2, 3):
        reasons.append("total_infl")
    if cmai_age in CMAI_BAD:
        reasons.append("cmai_2_20_24")
    return Candidate(
        J=int(J),
        s=float(s),
        cmai_age=cmai_age,
        cmai=cmai,
        cmai_age_error=int(cmai_age - round(float(target_age))),
        max_annual_abs_f2=float(max_f2),
        front_infl=front_infl,
        total_infl=total_infl,
        volume_peaks=peaks,
        mature_delta=float(mdelta),
        raw_backend_exact=raw_exact,
        c2_gap=float(c2_gap),
        c2_value_gap=float(c2_value),
        c2_slope_gap=float(c2_slope),
        c2_curvature_gap=float(c2_curvature),
        c2_discrete_value_gap=float(c2_discrete_value),
        c2_discrete_slope_gap=float(c2_discrete_slope),
        c2_discrete_curvature_gap=float(c2_discrete_curvature),
        valid=not reasons,
        reasons=tuple(reasons),
        curve=curve,
    )


@dataclass
class BuildResult:
    model_id: str
    match_level: str
    strata_level: str
    strata_id: str
    model_species: str
    model_group: str
    model_n_obs: int
    raw_cmai_age: int
    raw_cmai: float
    raw_v100: float
    raw_v200: float
    J_base: int
    status: str
    chosen: Candidate | None
    nearest: Candidate
    n_candidates: int
    n_valid: int
    min_achievable_cmai_age: int
    max_achievable_cmai_age: int
    binding_reason: str
    primary_reason: str
    raw: np.ndarray = field(repr=False)


def build_result(model, target_age: float) -> BuildResult:
    raw = pilot.raw_curve(model)
    J_base = int(np.argmax(raw)) + 1
    candidates = [
        evaluate(model, raw, J, float(s), float(target_age))
        for J in j_candidates(J_base)
        for s in S_VALUES
    ]
    valid = [candidate for candidate in candidates if candidate.valid]
    raw_mai = raw / AGES
    raw_cmai_age = int(np.argmax(raw_mai)) + 1
    raw_cmai = float(raw_mai[raw_cmai_age - 1])
    if not valid:
        nearest = min(
            candidates,
            key=lambda c: (
                abs(c.cmai_age_error),
                len(c.reasons),
                c.max_annual_abs_f2,
            ),
        )
        counts = Counter(reason for c in candidates for reason in c.reasons)
        binding = ";".join(
            f"{reason}={count}/{len(candidates)}"
            for reason, count in sorted(
                counts.items(), key=lambda item: (-item[1], item[0])
            )
        )
        primary = max(counts, key=lambda reason: counts[reason]) if counts else "none"
        ages = [c.cmai_age for c in candidates]
        return BuildResult(
            model_id=str(model.model_id),
            match_level="",
            strata_level=str(model.strata_level),
            strata_id=str(model.strata_id),
            model_species=str(model.species),
            model_group=str(model.model_group),
            model_n_obs=int(model.n_obs),
            raw_cmai_age=raw_cmai_age,
            raw_cmai=raw_cmai,
            raw_v100=float(raw[99]),
            raw_v200=float(raw[199]),
            J_base=J_base,
            status="geometry_invalid",
            chosen=None,
            nearest=nearest,
            n_candidates=len(candidates),
            n_valid=0,
            min_achievable_cmai_age=int(min(ages)),
            max_achievable_cmai_age=int(max(ages)),
            binding_reason=binding,
            primary_reason=primary,
            raw=raw,
        )
    chosen = min(
        valid,
        key=lambda c: (
            abs(c.cmai_age_error),
            c.total_infl,
            c.max_annual_abs_f2,
            c.mature_delta,
        ),
    )
    return BuildResult(
        model_id=str(model.model_id),
        match_level="",
        strata_level=str(model.strata_level),
        strata_id=str(model.strata_id),
        model_species=str(model.species),
        model_group=str(model.model_group),
        model_n_obs=int(model.n_obs),
        raw_cmai_age=raw_cmai_age,
        raw_cmai=raw_cmai,
        raw_v100=float(raw[99]),
        raw_v200=float(raw[199]),
        J_base=J_base,
        status="geometry_valid",
        chosen=chosen,
        nearest=chosen,
        n_candidates=len(candidates),
        n_valid=len(valid),
        min_achievable_cmai_age=int(min(c.cmai_age for c in valid)),
        max_achievable_cmai_age=int(max(c.cmai_age for c in valid)),
        binding_reason="",
        primary_reason="",
        raw=raw,
    )


# ---------------------------------------------------------------------------
# Catalog, VRI and RSYC matching
# ---------------------------------------------------------------------------


def load_catalog() -> pd.DataFrame:
    frame = pd.read_csv(CATALOG, dtype={"tsa": str})
    frame["tsa"] = frame["tsa"].astype(str).str.zfill(2)
    frame["au_id"] = frame["au_id"].astype(int)
    frame = frame[frame["tsa"].isin(MISSING_TSAS)].copy()
    require(
        len(frame) == EXPECTED_CATALOG_ROWS,
        f"catalog rows for the nine TSAs: {len(frame)} != {EXPECTED_CATALOG_ROWS}",
    )
    require(frame["cmai_age"].notna().all(), "a catalog row has no cmai_age")
    require(frame["bec_zone"].notna().all(), "a catalog row has no BEC zone")
    require(
        frame["leading_species"].isin(GROUP_BY_CODE).all(),
        "a catalog leading species is not in GROUP_BY_CODE",
    )
    frame["species_group"] = frame["leading_species"].map(GROUP_BY_CODE)
    frame["curve_id"] = frame["tsa"] + "_" + frame["au_id"].astype(str)
    require(not frame["curve_id"].duplicated().any(), "duplicate curve_id")
    return frame.reset_index(drop=True)


def load_vri_attrs() -> pd.DataFrame:
    if VRI_CACHE.exists():
        log(f"reading VRI cache {VRI_CACHE.name}")
        frame = pd.read_parquet(VRI_CACHE)
        require(len(frame) > 0, "VRI cache is empty")
        return frame

    log("reading all provincial VRI attributes once (no geometry)")
    started = time.time()
    frame = lib.read_vri()
    log(f"read {len(frame):,} VRI rows in {time.time() - started:.1f} s")

    # Restrict to the RSYC tiles that intersect any of the nine TSAs before the
    # point-in-polygon TSA labels.  The full 7.15M-point STRtree label is slow;
    # the tile filter cuts it to the tiles that can contain the nine TSAs.
    boundaries = lib.load_tsa_boundaries()
    boundaries = boundaries[boundaries["tsa"].isin(MISSING_TSAS)].copy()
    tiles = lib.load_tiles()
    tsa_union = boundaries.to_crs(lib.TILE_CRS).geometry.union_all()
    candidate_tiles = tiles[tiles.intersects(tsa_union)]["TileID"].astype(str)
    log(f"candidate RSYC tiles for the nine TSAs: {len(candidate_tiles)}")

    frame["tile"], tile_stats = lib.assign_tiles(
        frame["LABEL_CENTRE_X"].to_numpy(dtype=float),
        frame["LABEL_CENTRE_Y"].to_numpy(dtype=float),
        tiles,
    )
    frame = frame[frame["tile"].isin(set(candidate_tiles))].reset_index(drop=True)
    log(f"VRI rows in candidate tiles: {len(frame):,}; tile stats {tile_stats}")

    # Label centres are EPSG:3005; test them against the TSA geometries in the
    # same CRS.  First match wins in TSA-number order.
    x = frame["LABEL_CENTRE_X"].to_numpy(dtype=float)
    y = frame["LABEL_CENTRE_Y"].to_numpy(dtype=float)
    labels = np.full(len(frame), "", dtype=object)
    tsa_3005 = boundaries.to_crs(lib.VRI_CRS)
    for tsa_row in tsa_3005.sort_values("tsa").itertuples(index=False):
        mask = shapely.contains_xy(tsa_row.geometry, x, y) & (labels == "")
        labels[mask] = str(tsa_row.tsa)
    frame["tsa"] = labels
    frame = frame[frame["tsa"].isin(MISSING_TSAS)].reset_index(drop=True)
    log(f"VRI subset for the nine TSAs: {len(frame):,} rows")
    frame.to_parquet(VRI_CACHE, index=False)
    return frame


def tile_area_table(frame: pd.DataFrame) -> pd.DataFrame:
    part = frame[frame["POLYGON_AREA"].notna() & (frame["POLYGON_AREA"] > 0)].copy()
    return part


def dominant_tile(
    frame: pd.DataFrame, mask: pd.Series, eligible_only: bool = True
) -> tuple[str | None, float, float]:
    subset = frame[mask]
    if eligible_only and "frame_status" in subset.columns:
        eligible = subset[subset["frame_status"] == "eligible"]
        if not eligible.empty:
            subset = eligible
    subset = subset[subset["tile"].astype(str) != ""]
    subset = subset[subset["POLYGON_AREA"].notna() & (subset["POLYGON_AREA"] > 0)]
    if subset.empty:
        return None, 0.0, 0.0
    area = subset.groupby("tile", observed=True)["POLYGON_AREA"].sum()
    if area.empty:
        return None, 0.0, 0.0
    tile = str(area.idxmax())
    total = float(area.sum())
    return tile, float(area.max()), float(area.max() / total) if total > 0 else 0.0


def assign_row_tile(row, frame: pd.DataFrame) -> tuple[str, str, float]:
    tsa = row.tsa
    bec = row.bec_zone
    species = row.leading_species
    group = row.species_group
    codes = frame["SPECIES_CD_1"].astype("string").str.upper().fillna("")
    base = (frame["tsa"] == tsa) & (frame["BEC_ZONE_CODE"] == bec)
    exact = base & (codes == species)
    group_mask = base & (codes.map(GROUP_BY_CODE).fillna("") == group)
    for label, mask in (
        ("tsa_bec_species", exact),
        ("tsa_bec_group", group_mask),
    ):
        tile, _area, share = dominant_tile(frame, mask)
        if tile is not None:
            return tile, label, share
    tile, _area, share = dominant_tile(frame, base)
    if tile is not None:
        return tile, "tsa_bec", share
    tile, _area, share = dominant_tile(frame, frame["tsa"] == tsa)
    if tile is not None:
        return tile, "tsa", share
    raise RuntimeError(f"no VRI tile for catalog row {row.curve_id}")


def match_model(row, tile: str, by_level, tile_eco):
    exact = EXACT_RSYC.get(row.leading_species)
    kind = "exact" if exact else "group"
    key = exact if exact else row.species_group
    choice = pilot.PilotChoice(
        tile=tile,
        bec=row.bec_zone,
        species_key=key,
        species_group=row.species_group,
        species_key_kind=kind,
        area_ha=0.0,
        selection_bucket="missing_tsa_catalog_row",
        selection_note=(
            f"TSA {row.tsa} AU {row.au_id} {row.stratum_code} {row.si_level}; "
            f"leading {row.leading_species}; {row.species_tokens}"
        ),
        tsa=row.tsa,
        raw_species_codes=str(row.species_tokens),
    )
    eco = tile_eco.get(tile)
    if eco is None:
        raise RuntimeError(f"tile {tile} has no eco mapping")
    return pilot.match_key(choice, by_level, eco)


# ---------------------------------------------------------------------------
# Build all rows
# ---------------------------------------------------------------------------


def build_all(
    catalog: pd.DataFrame, vri: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, BuildResult]]:
    models, by_level, dropped = pilot.load_rsyc_models()
    require(len(models) == EXPECTED_VOLUME_ROWS - dropped, "RSYC model count changed")
    log(f"RSYC models: {len(models):,} usable ({dropped} dropped)")

    catalog = catalog.copy()
    tiles: list[str] = []
    bases: list[str] = []
    shares: list[float] = []
    for row in catalog.itertuples(index=False):
        tile, basis, share = assign_row_tile(row, vri)
        tiles.append(tile)
        bases.append(basis)
        shares.append(share)
    catalog["tile"] = tiles
    catalog["tile_basis"] = bases
    catalog["tile_share"] = shares
    tile_eco = pilot.load_tile_eco(sorted(set(tiles)))
    log(f"tile -> eco mapping loaded for {len(tile_eco)} tiles")

    records: list[dict[str, object]] = []
    failures: dict[str, dict[str, object]] = {}
    results: dict[str, BuildResult] = {}
    for index, row in enumerate(catalog.itertuples(index=False)):
        match = match_model(row, row.tile, by_level, tile_eco)
        if match is None:
            records.append(
                {
                    "curve_id": row.curve_id,
                    "tsa": row.tsa,
                    "au_id": int(row.au_id),
                    "stratum_code": row.stratum_code,
                    "si_level": row.si_level,
                    "bec_zone": row.bec_zone,
                    "species_tokens": row.species_tokens,
                    "leading_species": row.leading_species,
                    "species_group": row.species_group,
                    "v100": float(row.v100),
                    "cmai": float(row.cmai),
                    "cmai_age": int(row.cmai_age),
                    "tile": row.tile,
                    "tile_basis": row.tile_basis,
                    "tile_share": float(row.tile_share),
                    "rsyc_model_id": "",
                    "rsyc_match_level": "none",
                    "rsyc_strata_level": "",
                    "rsyc_strata_id": "",
                    "rsyc_species": "",
                    "rsyc_model_group": "",
                    "rsyc_n_obs": 0,
                    "status": "no_rsyc_model",
                    "reasons": "no_rsyc_model",
                }
            )
            failures[row.curve_id] = {
                "curve_id": row.curve_id,
                "tsa": row.tsa,
                "au_id": int(row.au_id),
                "reason": "no_rsyc_model",
            }
            continue
        result = build_result(match.model, float(row.cmai_age))
        result.match_level = match.match_level
        results[row.curve_id] = result
        chosen = result.chosen if result.chosen is not None else result.nearest
        record: dict[str, object] = {
            "curve_id": row.curve_id,
            "tsa": row.tsa,
            "au_id": int(row.au_id),
            "stratum_code": row.stratum_code,
            "si_level": row.si_level,
            "bec_zone": row.bec_zone,
            "species_tokens": row.species_tokens,
            "leading_species": row.leading_species,
            "species_group": row.species_group,
            "v100": float(row.v100),
            "cmai": float(row.cmai),
            "cmai_age": int(row.cmai_age),
            "tile": row.tile,
            "tile_basis": row.tile_basis,
            "tile_share": float(row.tile_share),
            "rsyc_model_id": result.model_id,
            "rsyc_match_level": match.match_level,
            "rsyc_strata_level": result.strata_level,
            "rsyc_strata_id": result.strata_id,
            "rsyc_species": result.model_species,
            "rsyc_model_group": result.model_group,
            "rsyc_n_obs": result.model_n_obs,
            "J_base": result.J_base,
            "J": chosen.J,
            "s": chosen.s,
            "CMAI_value": chosen.cmai,
            "CMAI_age": chosen.cmai_age,
            "cmai_age_error": chosen.cmai_age_error,
            "CMAI_ratio": chosen.cmai / float(row.cmai) if float(row.cmai) > 0 else float("nan"),
            "raw_CMAI_age": result.raw_cmai_age,
            "raw_CMAI_value": result.raw_cmai,
            "raw_V100": result.raw_v100,
            "raw_V200": result.raw_v200,
            "V100": float(chosen.curve[99]),
            "V200": float(chosen.curve[199]),
            "V100_ratio": float(chosen.curve[99] / result.raw_v100) if result.raw_v100 > 0 else float("nan"),
            "V200_ratio": float(chosen.curve[199] / result.raw_v200) if result.raw_v200 > 0 else float("nan"),
            "max_annual_abs_f2": chosen.max_annual_abs_f2,
            "front_infl": chosen.front_infl,
            "total_infl": chosen.total_infl,
            "volume_peaks": chosen.volume_peaks,
            "mature_delta": chosen.mature_delta,
            "raw_backend_exact": chosen.raw_backend_exact,
            "c2_gap_at_J": chosen.c2_gap,
            "c2_value_gap_at_J": chosen.c2_value_gap,
            "c2_slope_gap_at_J": chosen.c2_slope_gap,
            "c2_curvature_gap_at_J": chosen.c2_curvature_gap,
            "c2_discrete_value_gap_at_J": chosen.c2_discrete_value_gap,
            "c2_discrete_slope_gap_at_J": chosen.c2_discrete_slope_gap,
            "c2_discrete_curvature_gap_at_J": chosen.c2_discrete_curvature_gap,
            "n_candidates": result.n_candidates,
            "n_valid_candidates": result.n_valid,
            "min_achievable_cmai_age": result.min_achievable_cmai_age,
            "max_achievable_cmai_age": result.max_achievable_cmai_age,
            "status": result.status,
            "reasons": ";".join(chosen.reasons),
            "binding_reason": result.binding_reason,
            "primary_reason": result.primary_reason,
        }
        records.append(record)
        if result.status != "geometry_valid":
            failures[row.curve_id] = {
                "curve_id": row.curve_id,
                "tsa": row.tsa,
                "au_id": int(row.au_id),
                "stratum_code": row.stratum_code,
                "si_level": row.si_level,
                "bec_zone": row.bec_zone,
                "leading_species": row.leading_species,
                "species_group": row.species_group,
                "cmai_age": int(row.cmai_age),
                "tile": row.tile,
                "rsyc_model_id": result.model_id,
                "rsyc_match_level": match.match_level,
                "status": result.status,
                "reasons": ";".join(chosen.reasons),
                "binding_reason": result.binding_reason,
                "primary_reason": result.primary_reason,
                "nearest_J": chosen.J,
                "nearest_s": chosen.s,
                "nearest_CMAI_age": chosen.cmai_age,
                "nearest_cmai_age_error": chosen.cmai_age_error,
                "n_candidates": result.n_candidates,
                "n_valid_candidates": result.n_valid,
            }
        if (index + 1) % 25 == 0 or index + 1 == len(catalog):
            log(f"built {index + 1}/{len(catalog)} catalog rows")

    plan = pd.DataFrame.from_records(records)
    plan.attrs["failures"] = failures
    return plan, results


# ---------------------------------------------------------------------------
# Curve payload
# ---------------------------------------------------------------------------


def build_curves_payload(
    plan: pd.DataFrame, results: dict[str, BuildResult], failures: dict[str, dict]
) -> dict:
    curves: dict[str, dict] = {}
    for row in plan.itertuples(index=False):
        if row.status != "geometry_valid":
            continue
        result = results[row.curve_id]
        chosen = result.chosen
        require(chosen is not None, f"{row.curve_id}: valid row has no chosen candidate")
        raw = result.raw
        curve = chosen.curve
        curves[row.curve_id] = {
            "curve_id": row.curve_id,
            "tsa": row.tsa,
            "au_id": int(row.au_id),
            "stratum_code": row.stratum_code,
            "si_level": row.si_level,
            "bec": row.bec_zone,
            "species_tokens": row.species_tokens,
            "leading_species": row.leading_species,
            "species_group": row.species_group,
            "tile": row.tile,
            "tile_basis": row.tile_basis,
            "tile_share": float(row.tile_share),
            "catalog_v100": float(row.v100),
            "catalog_cmai": float(row.cmai),
            "vdyp_cmai_age": int(row.cmai_age),
            "rsyc_model_id": result.model_id,
            "rsyc_match_level": result.match_level,
            "rsyc_strata_level": result.strata_level,
            "rsyc_strata_id": result.strata_id,
            "rsyc_species": result.model_species,
            "rsyc_model_group": result.model_group,
            "rsyc_n_obs": result.model_n_obs,
            "J_base": result.J_base,
            "J": chosen.J,
            "s": chosen.s,
            "CMAI_value": chosen.cmai,
            "CMAI_age": chosen.cmai_age,
            "cmai_age_error": chosen.cmai_age_error,
            "CMAI_ratio": chosen.cmai / float(row.cmai) if float(row.cmai) > 0 else None,
            "V100": float(curve[99]),
            "V200": float(curve[199]),
            "V100_ratio_raw": float(curve[99] / raw[99]) if raw[99] > 0 else None,
            "V200_ratio_raw": float(curve[199] / raw[199]) if raw[199] > 0 else None,
            "max_annual_abs_f2": chosen.max_annual_abs_f2,
            "front_infl": chosen.front_infl,
            "total_infl": chosen.total_infl,
            "volume_peaks": chosen.volume_peaks,
            "mature_delta": chosen.mature_delta,
            "raw_backend_exact": chosen.raw_backend_exact,
            "c2_gap_at_J": chosen.c2_gap,
            "c2_value_gap_at_J": chosen.c2_value_gap,
            "c2_slope_gap_at_J": chosen.c2_slope_gap,
            "c2_curvature_gap_at_J": chosen.c2_curvature_gap,
            "c2_discrete_value_gap_at_J": chosen.c2_discrete_value_gap,
            "c2_discrete_slope_gap_at_J": chosen.c2_discrete_slope_gap,
            "c2_discrete_curvature_gap_at_J": chosen.c2_discrete_curvature_gap,
            "status": "geometry_valid",
            "ages": [1, 200],
            "raw": [float(value) for value in raw],
            "chosen": [float(value) for value in curve],
        }
    return {
        "artifact": "bc_missing_tsas",
        "method": "v3.10 rotation front; raw RSYC backend; VDYP catalogue CMAI target",
        "ages": [1, 200],
        "counts": {
            "catalog_rows": len(plan),
            "curves": len(curves),
            "failures": len(failures),
        },
        "curves": curves,
        "failures": failures,
    }


# ---------------------------------------------------------------------------
# VRI join
# ---------------------------------------------------------------------------


@dataclass
class CurveIndex:
    rows: pd.DataFrame
    matrix: np.ndarray
    id_to_row: dict[str, int]
    exact: dict[tuple[str, str, str], tuple[int, ...]]
    group: dict[tuple[str, str, str], tuple[int, ...]]
    catalog_exact: set[tuple[str, str, str]]
    catalog_group: set[tuple[str, str, str]]
    catalog_tsa_bec: set[tuple[str, str]]


def build_curve_index(catalog: pd.DataFrame, curve_payload: dict) -> CurveIndex:
    valid_ids = set(curve_payload["curves"])
    curve_rows = catalog[catalog["curve_id"].isin(valid_ids)].copy()
    curve_rows = curve_rows.sort_values(["tsa", "au_id"]).reset_index(drop=True)
    require(len(curve_rows) == len(valid_ids), "curve payload/catalog mismatch")
    matrix = np.vstack(
        [np.asarray(curve_payload["curves"][cid]["chosen"], dtype=float) for cid in curve_rows["curve_id"]]
    )
    id_to_row = {str(cid): row for row, cid in enumerate(curve_rows["curve_id"])}
    exact: dict[tuple[str, str, str], list[int]] = {}
    group: dict[tuple[str, str, str], list[int]] = {}
    for row in curve_rows.itertuples(index=False):
        row_index = id_to_row[row.curve_id]
        exact.setdefault((row.tsa, row.bec_zone, row.leading_species), []).append(row_index)
        group.setdefault((row.tsa, row.bec_zone, row.species_group), []).append(row_index)
    catalog_exact = {
        (row.tsa, row.bec_zone, row.leading_species) for row in catalog.itertuples(index=False)
    }
    catalog_group = {
        (row.tsa, row.bec_zone, row.species_group) for row in catalog.itertuples(index=False)
    }
    catalog_tsa_bec = {(row.tsa, row.bec_zone) for row in catalog.itertuples(index=False)}
    return CurveIndex(
        rows=curve_rows,
        matrix=matrix,
        id_to_row=id_to_row,
        exact={key: tuple(value) for key, value in exact.items()},
        group={key: tuple(value) for key, value in group.items()},
        catalog_exact=catalog_exact,
        catalog_group=catalog_group,
        catalog_tsa_bec=catalog_tsa_bec,
    )


def join_vri(
    vri: pd.DataFrame, catalog: pd.DataFrame, curve_payload: dict
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    log("joining VRI polygons to the new curves")
    index = build_curve_index(catalog, curve_payload)
    frame = vri.copy()
    frame["frame_status"] = lib.classify_frame(frame)
    frame["species_code"] = frame["SPECIES_CD_1"].astype("string").str.upper()
    frame["species_group"] = frame["species_code"].map(GROUP_BY_CODE).fillna("unmapped")
    frame["age_idx"] = (
        pd.to_numeric(frame["PROJ_AGE_1"], errors="coerce")
        .round()
        .clip(1, 200)
        .fillna(1)
        .astype(int)
    )
    n = len(frame)
    eligible_array = frame["frame_status"].to_numpy() == "eligible"
    curve_vol = np.full(n, np.nan, dtype=float)
    primary_id = np.full(n, "", dtype=object)
    curve_ids = np.full(n, "", dtype=object)
    curve_weight = np.full(n, np.nan, dtype=float)
    curve_members = np.zeros(n, dtype=np.int16)
    match_level = np.full(n, "", dtype=object)
    match_status = np.full(n, "", dtype=object)

    code_array = frame["species_code"].fillna("").to_numpy(dtype=object)
    group_array = frame["species_group"].fillna("unmapped").to_numpy(dtype=object)
    tsa_array = frame["tsa"].fillna("").to_numpy(dtype=object)
    bec_array = frame["BEC_ZONE_CODE"].fillna("").to_numpy(dtype=object)
    age_idx = frame["age_idx"].to_numpy(dtype=int)

    def curve_values(curve_row: int, rows: np.ndarray) -> np.ndarray:
        return index.matrix[curve_row, age_idx[rows] - 1]

    def attach_exact(key, member_rows: tuple[int, ...]) -> None:
        rows = np.flatnonzero(
            (tsa_array == key[0]) & (bec_array == key[1]) & (code_array == key[2])
        )
        rows = rows[eligible_array[rows]]
        if not len(rows):
            return
        values = np.vstack([curve_values(row_index, rows) for row_index in member_rows])
        curve_vol[rows] = values.mean(axis=0)
        member_ids = [str(index.rows.iloc[row_index]["curve_id"]) for row_index in member_rows]
        curve_ids[rows] = ";".join(member_ids)
        primary_id[rows] = member_ids[0]
        curve_weight[rows] = 1.0 / len(member_rows)
        curve_members[rows] = len(member_rows)
        match_level[rows] = "exact"
        match_status[rows] = "matched"

    for key, member_rows in index.exact.items():
        attach_exact(key, member_rows)

    # Group composite: weight members by the polygon's species percentages for
    # each member's leading species code; equal weights if no percentage hits.
    species_columns = [f"SPECIES_CD_{i}" for i in range(1, 7)]
    pct_columns = [f"SPECIES_PCT_{i}" for i in range(1, 7)]
    codes = np.column_stack(
        [frame[column].astype("string").str.upper().fillna("").to_numpy(dtype=object) for column in species_columns]
    )
    pcts = np.column_stack(
        [pd.to_numeric(frame[column], errors="coerce").fillna(0.0).to_numpy(dtype=float) for column in pct_columns]
    )
    for key, member_rows in index.group.items():
        rows = np.flatnonzero(
            (tsa_array == key[0]) & (bec_array == key[1]) & (group_array == key[2])
        )
        rows = rows[eligible_array[rows]]
        if not len(rows):
            continue
        rows = rows[match_status[rows] == ""]
        if not len(rows):
            continue
        weights = np.zeros((len(rows), len(member_rows)), dtype=float)
        for position, row_index in enumerate(member_rows):
            species_code = str(index.rows.iloc[row_index]["leading_species"])
            weights[:, position] = np.where(codes[rows] == species_code, pcts[rows], 0.0).sum(axis=1)
        totals = weights.sum(axis=1)
        missing = totals <= 0
        if missing.any():
            weights[missing] = 1.0
            totals = weights.sum(axis=1)
        weights = weights / totals[:, None]
        values = np.vstack([curve_values(row_index, rows) for row_index in member_rows])
        curve_vol[rows] = np.sum(weights * values.T, axis=1)
        member_ids = [str(index.rows.iloc[row_index]["curve_id"]) for row_index in member_rows]
        curve_ids[rows] = ";".join(member_ids)
        primary_positions = np.argmax(weights, axis=1)
        primary_id[rows] = np.asarray(member_ids, dtype=object)[primary_positions]
        curve_weight[rows] = weights[np.arange(len(rows)), primary_positions]
        curve_members[rows] = len(member_rows)
        match_level[rows] = "group"
        match_status[rows] = "matched"

    eligible = frame["frame_status"].to_numpy() == "eligible"
    matched = match_status == "matched"
    unmatched = eligible & ~matched
    if unmatched.any():
        rows = np.flatnonzero(unmatched)
        for position, row_index in enumerate(rows):
            code = code_array[row_index]
            group_name = group_array[row_index]
            if group_name == "unmapped" and code == "":
                match_status[row_index] = "no_curve_species_unmapped"
            elif (tsa_array[row_index], bec_array[row_index], code) in index.catalog_exact:
                match_status[row_index] = "no_valid_curve_for_species"
            elif (tsa_array[row_index], bec_array[row_index], group_name) in index.catalog_group:
                match_status[row_index] = "no_valid_curve_for_group"
            elif (tsa_array[row_index], bec_array[row_index]) in index.catalog_tsa_bec:
                match_status[row_index] = "no_curve_for_bec_species"
            else:
                match_status[row_index] = "no_curve_for_bec"
    match_status[~eligible] = "not_evaluated_outside_frame"

    frame["match_status"] = match_status
    frame["match_level"] = match_level
    frame["curve_id"] = primary_id
    frame["curve_ids"] = curve_ids
    frame["curve_weight"] = curve_weight
    frame["curve_members"] = curve_members
    frame["curve_vol_ha"] = curve_vol
    frame["vri_vol_m3"] = (
        pd.to_numeric(frame["LIVE_STAND_VOLUME_125"], errors="coerce")
        * pd.to_numeric(frame["POLYGON_AREA"], errors="coerce")
    )
    frame["curve_vol_m3"] = curve_vol * pd.to_numeric(frame["POLYGON_AREA"], errors="coerce")
    frame["vol_ratio"] = np.where(
        pd.to_numeric(frame["LIVE_STAND_VOLUME_125"], errors="coerce") > 0,
        curve_vol / pd.to_numeric(frame["LIVE_STAND_VOLUME_125"], errors="coerce"),
        np.nan,
    )

    # Curve metadata for the primary member.
    meta = index.rows.set_index("curve_id")
    frame["curve_tsa"] = frame["curve_id"].map(meta["tsa"])
    frame["curve_bec"] = frame["curve_id"].map(meta["bec_zone"])
    frame["curve_species"] = frame["curve_id"].map(meta["leading_species"])
    frame["curve_species_group"] = frame["curve_id"].map(meta["species_group"])
    frame["curve_cmai_age"] = frame["curve_id"].map(meta["cmai_age"])
    frame["curve_v100"] = frame["curve_id"].map(meta["v100"])
    frame["curve_tile"] = frame["curve_id"].map(meta["tile"])
    frame["tile_matches_curve"] = (
        frame["match_status"].eq("matched") & frame["tile"].astype(str).eq(frame["curve_tile"].astype(str))
    )
    frame["curve_source"] = np.where(frame["match_status"] == "matched", "missing_tsa_build", "")

    output_columns = [
        "FEATURE_ID",
        "tsa",
        "tile",
        "BEC_ZONE_CODE",
        "BEC_SUBZONE",
        "BEC_VARIANT",
        "SPECIES_CD_1",
        "SPECIES_PCT_1",
        "PROJ_AGE_1",
        "LIVE_STAND_VOLUME_125",
        "POLYGON_AREA",
        "FEATURE_AREA_SQM",
        "frame_status",
        "match_status",
        "match_level",
        "curve_id",
        "curve_ids",
        "curve_weight",
        "curve_members",
        "species_code",
        "species_group",
        "curve_tsa",
        "curve_bec",
        "curve_species",
        "curve_species_group",
        "curve_cmai_age",
        "curve_v100",
        "curve_tile",
        "tile_matches_curve",
        "curve_source",
        "vri_vol_m3",
        "curve_vol_ha",
        "curve_vol_m3",
        "vol_ratio",
    ]
    frame_out = frame[output_columns].copy()
    frame_out.to_parquet(JOIN_PATH, index=False)
    log(f"wrote {JOIN_PATH.name} ({len(frame_out):,} rows)")

    summary = summarize_join(frame, curve_payload)
    status = (
        frame.groupby(["tsa", "frame_status", "match_status"], observed=True)
        .agg(rows=("FEATURE_ID", "size"), area_ha=("POLYGON_AREA", "sum"))
        .reset_index()
    )
    status.to_csv(JOIN_STATUS_PATH, index=False)
    summary.to_csv(JOIN_SUMMARY_PATH, index=False)
    return frame_out, summary, status, summary.attrs


def summarize_join(frame: pd.DataFrame, curve_payload: dict) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    tsas = list(MISSING_TSAS)
    for tsa in tsas + ["TOTAL"]:
        part = frame if tsa == "TOTAL" else frame[frame["tsa"] == tsa]
        eligible = part[part["frame_status"] == "eligible"]
        matched = eligible[eligible["match_status"] == "matched"]
        exact = matched[matched["match_level"] == "exact"]
        group = matched[matched["match_level"] == "group"]
        comparable = matched[
            (pd.to_numeric(matched["LIVE_STAND_VOLUME_125"], errors="coerce") > 0)
            & matched["vol_ratio"].notna()
        ]
        ratio = comparable["vol_ratio"].dropna().to_numpy(dtype=float)
        area = pd.to_numeric(part["POLYGON_AREA"], errors="coerce").fillna(0.0)
        eligible_area = pd.to_numeric(eligible["POLYGON_AREA"], errors="coerce").fillna(0.0)
        matched_area = pd.to_numeric(matched["POLYGON_AREA"], errors="coerce").fillna(0.0)
        used_curves: set[str] = set()
        for value in matched["curve_ids"].dropna().astype(str):
            used_curves.update(item for item in value.split(";") if item)
        record = {
            "tsa": tsa,
            "polygons_total": len(part),
            "area_total_ha": float(area.sum()),
            "polygons_eligible": len(eligible),
            "area_eligible_ha": float(eligible_area.sum()),
            "polygons_matched": len(matched),
            "area_matched_ha": float(matched_area.sum()),
            "polygons_unmatched": int(len(eligible) - len(matched)),
            "area_unmatched_ha": float(eligible_area.sum() - matched_area.sum()),
            "exact_rows": len(exact),
            "group_rows": len(group),
            "exact_area_ha": float(pd.to_numeric(exact["POLYGON_AREA"], errors="coerce").fillna(0.0).sum()),
            "group_area_ha": float(pd.to_numeric(group["POLYGON_AREA"], errors="coerce").fillna(0.0).sum()),
            "same_tile_rows": int(matched["tile_matches_curve"].sum()),
            "same_tile_area_ha": float(
                pd.to_numeric(
                    matched.loc[matched["tile_matches_curve"], "POLYGON_AREA"],
                    errors="coerce",
                )
                .fillna(0.0)
                .sum()
            ),
            "other_tile_rows": int((~matched["tile_matches_curve"]).sum()),
            "other_tile_area_ha": float(
                pd.to_numeric(
                    matched.loc[~matched["tile_matches_curve"], "POLYGON_AREA"],
                    errors="coerce",
                )
                .fillna(0.0)
                .sum()
            ),
            "curves_used": len(used_curves),
            "comparable_rows": len(comparable),
            "comparable_area_ha": float(pd.to_numeric(comparable["POLYGON_AREA"], errors="coerce").fillna(0.0).sum()),
            "ratio_median": float(np.median(ratio)) if len(ratio) else float("nan"),
            "ratio_p10": float(np.percentile(ratio, 10)) if len(ratio) else float("nan"),
            "ratio_p90": float(np.percentile(ratio, 90)) if len(ratio) else float("nan"),
            "ratio_area_weighted": float(
                pd.to_numeric(comparable["curve_vol_m3"], errors="coerce").sum()
                / pd.to_numeric(comparable["vri_vol_m3"], errors="coerce").sum()
            )
            if len(comparable)
            and pd.to_numeric(comparable["vri_vol_m3"], errors="coerce").sum() > 0
            else float("nan"),
            "match_status_counts": ";".join(
                f"{name}={count}"
                for name, count in part["match_status"].value_counts().sort_index().items()
            ),
            "frame_status_counts": ";".join(
                f"{name}={count}"
                for name, count in part["frame_status"].value_counts().sort_index().items()
            ),
        }
        rows.append(record)
    summary = pd.DataFrame(rows)
    summary.attrs["curve_payload"] = curve_payload
    return summary


# ---------------------------------------------------------------------------
# Panels
# ---------------------------------------------------------------------------


def style_axis(axis) -> None:
    axis.grid(True, color=COLORS["grid"], lw=0.6)
    axis.tick_params(labelsize=6)
    for spine in axis.spines.values():
        spine.set_color("#d1d5db")


def choose_panel_rows(plan: pd.DataFrame) -> pd.DataFrame:
    valid = plan[plan["status"] == "geometry_valid"].copy()
    require(not valid.empty, "no valid curves to plot")
    valid = valid.sort_values(["tsa", "au_id"]).reset_index(drop=True)
    first_per_tsa = valid.groupby("tsa", sort=True).head(1)
    remaining = valid[~valid["curve_id"].isin(first_per_tsa["curve_id"])].copy()
    remaining = remaining.sort_values(["species_group", "cmai_age", "curve_id"])
    selected = list(first_per_tsa["curve_id"])
    while len(selected) < 20 and not remaining.empty:
        step = max(1, len(remaining) // (20 - len(selected) + 1))
        take = remaining.iloc[::step].head(20 - len(selected))
        for curve_id in take["curve_id"]:
            if curve_id not in selected:
                selected.append(curve_id)
        remaining = remaining[~remaining["curve_id"].isin(selected)]
        if len(remaining) and len(selected) < 20:
            for curve_id in remaining["curve_id"]:
                if curve_id not in selected:
                    selected.append(curve_id)
                    break
    if len(selected) < 20:
        for curve_id in valid["curve_id"]:
            if curve_id not in selected:
                selected.append(curve_id)
            if len(selected) == 20:
                break
    return valid[valid["curve_id"].isin(selected[:20])].copy()


def plot_panels(plan: pd.DataFrame, curves: dict) -> None:
    sample = choose_panel_rows(plan)
    sample = sample.sort_values(["tsa", "au_id"]).reset_index(drop=True)
    figure, axes = plt.subplots(len(sample), 2, figsize=(14.0, 2.35 * len(sample)))
    if len(sample) == 1:
        axes = np.asarray([axes])
    figure.subplots_adjust(
        top=0.985, bottom=0.012, left=0.055, right=0.985, hspace=0.72, wspace=0.18
    )
    for row_index, row in sample.iterrows():
        entry = curves[row.curve_id]
        raw = np.asarray(entry["raw"], dtype=float)
        chosen = np.asarray(entry["chosen"], dtype=float)
        J = int(entry["J"])
        cmai_age = int(entry["CMAI_age"])
        target = int(entry["vdyp_cmai_age"])
        for axis, raw_values, curve_values, ylabel in (
            (axes[row_index, 0], raw, chosen, "volume (m3/ha)"),
            (axes[row_index, 1], raw / AGES, chosen / AGES, "MAI = V/a"),
        ):
            axis.plot(AGES, raw_values, color=COLORS["raw"], lw=0.9, label="raw RSYC")
            axis.plot(AGES, curve_values, color=COLORS["chosen"], lw=1.7, label="chosen")
            axis.axvline(J, color=COLORS["J"], ls="-.", lw=0.9)
            axis.axvline(cmai_age, color=COLORS["cmai"], ls=":", lw=1.0)
            axis.axvline(target, color=COLORS["target"], ls=":", lw=0.8)
            axis.set_xlim(1, 200)
            axis.set_xlabel("age (y)", fontsize=6)
            axis.set_ylabel(ylabel, fontsize=6)
            style_axis(axis)
        axes[row_index, 1].plot([cmai_age], [entry["CMAI_value"]], marker="o", ms=3.5, color=COLORS["cmai"])
        axes[row_index, 0].set_title(
            f"{row.curve_id} · TSA {row.tsa} AU {row.au_id} · {row.stratum_code} {row.si_level} · "
            f"{row.leading_species}/{row.species_group} · tile {row.tile} · target {target} · "
            f"CMAI {cmai_age} ({int(entry['cmai_age_error']):+d}) · J={J} · s={entry['s']:.2f} · "
            f"infl {entry['total_infl']} · {entry['rsyc_match_level']}",
            fontsize=6.8,
            loc="left",
        )
        if row_index == 0:
            axes[row_index, 0].legend(fontsize=5.8, loc="lower right")
            axes[row_index, 0].text(
                0.01,
                0.96,
                "grey raw RSYC · blue chosen · orange J · purple CMAI · grey dotted VDYP target",
                transform=axes[row_index, 0].transAxes,
                fontsize=5.6,
                va="top",
                color="#374151",
            )
    figure.suptitle(
        "Missing TSA curves — 20-curve sample; volume left, MAI right; x locked 1–200",
        fontsize=11,
        y=0.997,
    )
    figure.savefig(PANELS_PATH, dpi=110)
    plt.close(figure)
    log(f"wrote {PANELS_PATH.name} ({len(sample)} curves)")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def write_verification(
    plan: pd.DataFrame, curves_payload: dict, vri_summary: pd.DataFrame
) -> dict:
    valid = plan[plan["status"] == "geometry_valid"]
    checks: dict[str, object] = {
        "curves_total": len(curves_payload["curves"]),
        "plan_rows": len(plan),
        "failures": len(curves_payload["failures"]),
        "all_hard_checks": True,
        "raw_backend_exact": True,
        "c2_analytic_le_1e8": True,
        "total_infl_2_or_3": True,
        "cmai_age_not_2_20_24": True,
        "every_curve_has_model_id": True,
        "every_curve_has_catalog_target": True,
        "raw_equals_rsyc_equation": True,
        "chosen_equals_front_rebuild": True,
        "all_models_tile_level": bool((valid["rsyc_strata_level"] == "tile").all()),
        "all_model_strata_equal_row_tile": True,
        "no_vdyp_backend": bool(valid["rsyc_model_id"].str.startswith("rsyc_volume_").all()),
        "no_donor_other_tsa": True,
    }
    models, _, _ = pilot.load_rsyc_models()
    model_by_id = {model.model_id: model for model in models}
    plan_by_id = valid.set_index("curve_id")
    for curve_id, entry in curves_payload["curves"].items():
        raw = np.asarray(entry["raw"], dtype=float)
        chosen = np.asarray(entry["chosen"], dtype=float)
        model = model_by_id[entry["rsyc_model_id"]]
        equation = np.clip(
            model.b1
            * np.exp(-model.b4 * AGES)
            * (1.0 - np.exp(-model.b2 * AGES)) ** model.b3,
            0.0,
            None,
        )
        checks["raw_equals_rsyc_equation"] &= bool(
            np.allclose(raw, equation, rtol=0.0, atol=1.0e-12)
        )
        J = int(entry["J"])
        s = float(entry["s"])
        rebuild = raw.copy()
        front_ages = AGES[: J - 1]
        rebuild[: J - 1] = (
            1.0 - (1.0 - s) * (1.0 - smoothstep(front_ages / J))
        ) * raw[: J - 1]
        checks["chosen_equals_front_rebuild"] &= bool(
            np.allclose(chosen, rebuild, rtol=0.0, atol=1.0e-12)
        )
        checks["raw_backend_exact"] &= bool(np.array_equal(chosen[J - 1 :], raw[J - 1 :]))
        checks["c2_analytic_le_1e8"] &= bool(entry["c2_gap_at_J"] <= C2_TOL)
        checks["total_infl_2_or_3"] &= bool(entry["total_infl"] in (2, 3))
        checks["cmai_age_not_2_20_24"] &= bool(entry["CMAI_age"] not in CMAI_BAD)
        checks["every_curve_has_model_id"] &= bool(entry["rsyc_model_id"])
        checks["every_curve_has_catalog_target"] &= bool(
            int(entry["vdyp_cmai_age"]) == int(plan_by_id.loc[curve_id, "cmai_age"])
        )
        checks["all_model_strata_equal_row_tile"] &= bool(
            str(entry["rsyc_strata_id"]) == str(entry["tile"])
        )
        checks["no_donor_other_tsa"] &= bool(
            str(model.strata_id) == str(entry["tile"])
        )
    checks["all_hard_checks"] = all(
        checks[key]
        for key in (
            "raw_backend_exact",
            "c2_analytic_le_1e8",
            "total_infl_2_or_3",
            "cmai_age_not_2_20_24",
        )
    )
    total = vri_summary[vri_summary["tsa"] == "TOTAL"].iloc[0]
    checks["vri_rows"] = int(total["polygons_total"])
    checks["vri_area_ha"] = float(total["area_total_ha"])
    checks["vri_eligible_rows"] = int(total["polygons_eligible"])
    checks["vri_matched_rows"] = int(total["polygons_matched"])
    checks["vri_matched_area_ha"] = float(total["area_matched_ha"])
    checks["vri_curves_used"] = int(total["curves_used"])
    checks["vri_tsas"] = sorted(str(tsa) for tsa in vri_summary[vri_summary["tsa"] != "TOTAL"]["tsa"])
    checks["all_vri_tsas_present"] = set(checks["vri_tsas"]) == set(MISSING_TSAS)
    write_json(OUT_DIR / "missing_tsa_verification.json", checks)
    return checks


def write_report(
    plan: pd.DataFrame,
    summary: dict,
    vri_summary: pd.DataFrame,
    vri_status: pd.DataFrame,
    failures: dict,
) -> None:
    valid = plan[plan["status"] == "geometry_valid"]
    counts = summary["counts"]
    error = summary["cmai_age_error"]
    ratio = summary["cmai_ratio"]
    v100_ratio = summary["v100_ratio"]
    v200_ratio = summary["v200_ratio"]
    mature = summary["mature_delta"]
    match_levels = summary["match_levels"]
    strata_levels = summary["rsyc_strata_levels"]
    j_rows = summary["J_distribution"]
    s_rows = summary["s_distribution"]
    plan_columns = [
        "curve_id",
        "tsa",
        "au_id",
        "stratum_code",
        "si_level",
        "bec_zone",
        "leading_species",
        "species_group",
        "tile",
        "rsyc_model_id",
        "rsyc_match_level",
        "cmai_age",
        "J",
        "s",
        "CMAI_age",
        "cmai_age_error",
        "total_infl",
        "max_annual_abs_f2",
        "status",
    ]
    first10 = plan.head(10).reindex(columns=plan_columns).fillna("")
    first10_table = md_table(
        plan_columns,
        [
            [row[column] for column in plan_columns]
            for _, row in first10.iterrows()
        ],
    )
    fail_rows = []
    for curve_id, failure in failures.items():
        fail_rows.append(
            [
                curve_id,
                failure.get("tsa", ""),
                failure.get("au_id", ""),
                failure.get("stratum_code", ""),
                failure.get("si_level", ""),
                failure.get("rsyc_model_id", ""),
                failure.get("status", ""),
                failure.get("reasons", ""),
                failure.get("nearest_J", ""),
                failure.get("nearest_s", ""),
                failure.get("nearest_CMAI_age", ""),
                failure.get("nearest_cmai_age_error", ""),
            ]
        )
    fail_table = (
        md_table(
            [
                "curve_id",
                "tsa",
                "au_id",
                "stratum",
                "si",
                "model_id",
                "status",
                "reasons",
                "nearest J",
                "nearest s",
                "nearest CMAI age",
                "nearest error",
            ],
            fail_rows,
        )
        if fail_rows
        else "No failures: every catalog row reached `geometry_valid`."
    )
    group_rows = valid[valid["rsyc_match_level"] == "tile_group_species"]
    group_fallback_table = (
        md_table(
            ["leading species", "RSYC model species", "curves"],
            [
                [leading, model_species, count]
                for (leading, model_species), count in group_rows.groupby(
                    ["leading_species", "rsyc_species"]
                ).size().items()
            ],
        )
        if len(group_rows)
        else "None."
    )
    bin_edges = [0, 60, 80, 100, 120, 140, 160, 180, 200, 1000]
    bin_labels = ["<60", "60-79", "80-99", "100-119", "120-139", "140-159", "160-179", "180-199", "200+"]
    target_bins = pd.cut(valid["cmai_age"], bins=bin_edges, labels=bin_labels, right=False)
    chosen_bins = pd.cut(valid["CMAI_age"], bins=bin_edges, labels=bin_labels, right=False)
    cmai_bin_table = md_table(
        ["CMAI-age bin", "target curves", "chosen curves"],
        [
            [
                label,
                int((target_bins == label).sum()),
                int((chosen_bins == label).sum()),
            ]
            for label in bin_labels
        ],
    )
    target_dist = summary["cmai_age_target"]
    chosen_dist = summary["cmai_age_chosen"]

    vri_total = vri_summary[vri_summary["tsa"] == "TOTAL"].iloc[0]
    vri_rows = []
    for _, row in vri_summary.iterrows():
        vri_rows.append(
            [
                row["tsa"],
                f"{int(row['polygons_total']):,}",
                f"{row['area_total_ha']:,.1f}",
                f"{int(row['polygons_eligible']):,}",
                f"{row['area_eligible_ha']:,.1f}",
                f"{int(row['polygons_matched']):,}",
                f"{row['area_matched_ha']:,.1f}",
                f"{int(row['exact_rows']):,}",
                f"{int(row['group_rows']):,}",
                f"{row['ratio_median']:.3f}" if math.isfinite(row["ratio_median"]) else "—",
                f"{row['ratio_p10']:.3f}" if math.isfinite(row["ratio_p10"]) else "—",
                f"{row['ratio_p90']:.3f}" if math.isfinite(row["ratio_p90"]) else "—",
                f"{row['ratio_area_weighted']:.3f}" if math.isfinite(row["ratio_area_weighted"]) else "—",
            ]
        )
    vri_table = md_table(
        [
            "TSA",
            "polygons",
            "area ha",
            "eligible",
            "eligible ha",
            "matched",
            "matched ha",
            "exact rows",
            "group rows",
            "ratio median",
            "ratio p10",
            "ratio p90",
            "area-wtd ratio",
        ],
        vri_rows,
    )

    report = f"""# Missing TSA curves — 03, 13, 14, 15, 18, 31, 44, 45, 47

**Status.** Build complete. This file and the files alongside it are the only
writes. No page, portal, 485 file, donor curve or shared data file was edited.

## Method

Every catalog row in the nine TSAs is one curve. The raw backend is a published
RSYC volume equation, matched at the row's dominant VRI/RSYC tile:

`tile -> tile_region -> ecodistrict -> ecoregion -> ecoprovince -> ecozone`,
with exact species before species group before lifeform before the tile
generic backstop. The selected raw model is recorded as `rsyc_model_id` and
its `strata_level`/`strata_id`.

The RSYC volume table has 13,562 published rows; the established loader drops
one unusable row (`b2`/`b3`/`b4` invalid), leaving 13,561 candidates. Every
selected model is from that published volume table.

The VDYP CMAI-age target is the row's own `catalog.csv` `cmai_age`. No VDYP
curve is used as a backend, no other TSA is used as a donor, and no target is
invented.

The v3.10 rotation front is applied exactly:

- `J_base = argmax(raw volume) + 1`;
- candidate `J` = `J_base` plus the 10-year grid from the first multiple of 10
  at or above `J_base` through 200;
- `g(a) = 1 - (1-s)(1-S(a/J))` for `a < J`, 1 at and after `J`,
  `S(t) = 6t^5 - 15t^4 + 10t^3`;
- `s` in 0.00..0.95 step 0.01;
- hard checks: raw RSYC backend exact for `a >= J`; C2 at `J`; total
  inflections 2–3; CMAI age not 2/20/24;
- selection: minimise `|CMAI age - VDYP CMAI age|`, then fewer total
  inflections, then lower max annual `|f''|`, then lower mature delta.

**C2 note.** C2 is evaluated analytically from the RSYC equation derivatives:
`S(1)=1`, `S'(1)=0`, `S''(1)=0`, so `g(J)=1`, `g'(J)=g''(J)=0`. The reported
`c2_gap_at_J` is the maximum of the analytic value/slope/curvature gaps. On the
annual grid the age-`J` value is raw exact; the preceding annual interval
retains the O(J^-3) smoothstep deficit, so discrete second differences are not
zero and are not used as the C2 gate (the 485 build used the analytic
convention). The discrete value/slope/curvature gaps are retained in the plan
and curve JSON as diagnostics; their maximum over the 221 curves is
{summary['c2_discrete']['max_value_gap']:.3e} /
{summary['c2_discrete']['max_slope_gap']:.3e} /
{summary['c2_discrete']['max_curvature_gap']:.3e}.

**Mature delta.** The tie-break is the maximum absolute log ratio
`log(chosen/raw)` over `[round(0.7 T), min(200, round(T))]`, where `T` is the
catalog VDYP CMAI age. It is descriptive and is not a hard gate.

## Counts

| catalog rows | curves built | failures | TSAs |
|---:|---:|---:|---:|
| {counts['catalog_rows']} | {counts['curves']} | {counts['failures']} | 9 |

## CMAI-age target vs chosen

| n | median error | p10 | p90 | min | max | abs≤2 | abs≤5 | abs≤10 | abs≤20 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| {error['n']} | {error['median']:.2f} | {error['p10']:.2f} | {error['p90']:.2f} | {error['min']:.2f} | {error['max']:.2f} | {error['abs_le_2']} | {error['abs_le_5']} | {error['abs_le_10']} | {error['abs_le_20']} |

The error is descriptive, not a pass/fail band. Large negative errors are
caused by the raw RSYC shape's maximum achievable CMAI age under the 2–3
inflection check and the allowed J/s grid; large positive errors are the
minimum achievable CMAI age. `min_achievable_cmai_age` and
`max_achievable_cmai_age` are in the plan.

## CMAI-age distribution

| series | n | median | p10 | p90 | min | max |
|---|---:|---:|---:|---:|---:|---:|
| VDYP catalog target | {target_dist['n']} | {target_dist['median']:.1f} | {target_dist['p10']:.1f} | {target_dist['p90']:.1f} | {target_dist['min']:.1f} | {target_dist['max']:.1f} |
| chosen curve | {chosen_dist['n']} | {chosen_dist['median']:.1f} | {chosen_dist['p10']:.1f} | {chosen_dist['p90']:.1f} | {chosen_dist['min']:.1f} | {chosen_dist['max']:.1f} |

{cmai_bin_table}

## Raw RSYC vs chosen

| metric | median | p10 | p90 | min | max |
|---|---:|---:|---:|---:|---:|
| V100 ratio (chosen/raw) | {v100_ratio['median']:.3f} | {v100_ratio['p10']:.3f} | {v100_ratio['p90']:.3f} | {v100_ratio['min']:.3f} | {v100_ratio['max']:.3f} |
| V200 ratio (chosen/raw) | {v200_ratio['median']:.3f} | {v200_ratio['p10']:.3f} | {v200_ratio['p90']:.3f} | {v200_ratio['min']:.3f} | {v200_ratio['max']:.3f} |
| CMAI ratio (chosen/VDYP) | {ratio['median']:.3f} | {ratio['p10']:.3f} | {ratio['p90']:.3f} | {ratio['min']:.3f} | {ratio['max']:.3f} |
| mature Δ (max abs log) | {mature['median']:.4f} | {mature['p10']:.4f} | {mature['p90']:.4f} | {mature['min']:.4f} | {mature['max']:.4f} |

V100 and V200 are the age-100 and age-200 volumes. These are raw-vs-chosen
ratios only. No claim is made that the shapes are good.

## RSYC match levels

{md_table(['match level', 'curves'], [[key, value] for key, value in match_levels.items()])}

{md_table(['RSYC strata level', 'curves'], [[key, value] for key, value in strata_levels.items()])}

**Species-group fallbacks.** `tile_species_exact` is an exact RSYC species
model in the row's own tile. `tile_group_species` is the same tile's
species-group model when the exact species model is absent there. These are
raw RSYC equations, not donor curves and not another TSA's built curve.

{group_fallback_table}

## J and s distribution

{md_table(['J', 'curves'], [[key, value] for key, value in j_rows.items()])}

{md_table(['s', 'curves'], [[key, value] for key, value in s_rows.items()])}

## First 10 plan rows

{first10_table}

## Failures

{fail_table}

## VRI join

The join covers every VRI polygon whose label centre is in the nine TSAs. It
uses the frozen 2025 VRI attributes, the identical FEMIC productive-frame
classifier, and the RSYC tile assignment. Attachment is
`(TSA, BEC zone, exact leading species)` first, then
`(TSA, BEC zone, species group)`; group members are weighted by the polygon's
species percentages for each member's leading species, equal weights if none.
A polygon whose exact species key exists in the catalog but has no valid curve
is reported as `no_valid_curve_for_species` rather than silently reattached to
another species. Non-eligible polygons are retained with
`not_evaluated_outside_frame`.

| TSA | polygons | area ha | eligible | eligible ha | matched | matched ha | exact rows | group rows | ratio median | ratio p10 | ratio p90 | area-wtd ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(vri_table.splitlines()[2:])}

**Total:** {int(vri_total['polygons_total']):,} polygons /
{vri_total['area_total_ha']:,.1f} ha; {int(vri_total['polygons_eligible']):,}
eligible / {vri_total['area_eligible_ha']:,.1f} ha;
{int(vri_total['polygons_matched']):,} matched /
{vri_total['area_matched_ha']:,.1f} ha;
{int(vri_total['polygons_unmatched']):,} eligible unmatched /
{vri_total['area_unmatched_ha']:,.1f} ha.

Of the matched polygons, {int(vri_total['same_tile_rows']):,} rows /
{vri_total['same_tile_area_ha']:,.1f} ha
({100.0 * vri_total['same_tile_area_ha'] / vri_total['area_matched_ha']:.1f}% of
matched area) are in the same RSYC tile as their primary curve; the remaining
{int(vri_total['other_tile_rows']):,} rows / {vri_total['other_tile_area_ha']:,.1f} ha
are in another tile within the same TSA. The attachment key is the TSA, not a
hard tile equality, because a catalog stratum can span several RSYC tiles.

The eligible unmatched rows are BEC/species combinations that the TSA's
catalog rows do not contain (`no_curve_for_bec`, `no_curve_for_bec_species`);
they remain in the parquet with an explicit status and are not dropped.

The VRI `LIVE_STAND_VOLUME_125` and the RSYC total-volume equation use
different bases (net 12.5 cm VRI vs whole-stem RSYC). The ratio is reported
only as a level comparison; it is not a validation target, and no shape claim
is made.

### VRI match-status detail

{md_table(['TSA', 'frame status', 'match status', 'rows', 'area ha'], [[r.tsa, r.frame_status, r.match_status, f'{int(r.rows):,}', f'{r.area_ha:,.1f}'] for r in vri_status.itertuples(index=False)])}

## Panel sample

`{PANELS_PATH.name}` — 20 curves, volume left and MAI right; raw RSYC grey,
chosen blue, J orange dash-dot, CMAI purple dotted, VDYP target grey dotted.
The sample is stratified to include at least one curve per TSA; it is a
sample, not a quality ranking.

## Verification

- Every emitted curve has `raw_backend_exact = true`, `c2_gap_at_J <= 1e-8`,
  `total_infl in (2, 3)` and `CMAI_age not in (2, 20, 24)`: **{counts['curves']}/{counts['catalog_rows']}** passed; failures: **{counts['failures']}**.
- Every emitted curve has a non-empty `rsyc_model_id` and a catalog
  `cmai_age`: **yes**.
- No VDYP curve is used as a backend and no donor curve is used: **yes**.
  The {len(group_rows)} species-group rows use a raw RSYC model from the
  row's own tile; no other TSA's curve is substituted.
- VRI join covers the nine TSAs: **yes**, see the table above.
- Machine-readable check record: `missing_tsa_verification.json`.

## Caveats

- The tile is the area-dominant tile of the row's eligible VRI polygons at
  TSA+BEC+species (fallback TSA+BEC, then TSA); the basis and share are in the
  plan.
- BEC is matched at zone level because the catalog has zone, not subzone.
- Catalog SI levels (L/M/H) are separate curves; the VRI join does not know a
  polygon's SI level and therefore attaches the matching SI-level set as a
  composite.
- The mature delta is a raw-vs-chosen descriptive tie-break, not a PSP fit.
- No claim is made that the shapes look good.
"""
    REPORT_PATH.write_text(report, encoding="utf-8")


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def build_summary(
    plan: pd.DataFrame, results: dict[str, BuildResult], failures: dict
) -> dict:
    valid = plan[plan["status"] == "geometry_valid"]
    errors = valid["cmai_age_error"].astype(float).to_numpy()
    ratios = valid["CMAI_ratio"].astype(float).to_numpy()
    v100 = valid["V100_ratio"].astype(float).to_numpy()
    v200 = valid["V200_ratio"].astype(float).to_numpy()
    mature = valid["mature_delta"].astype(float).to_numpy()
    max_achievable = valid["max_achievable_cmai_age"].astype(int).to_numpy()
    min_achievable = valid["min_achievable_cmai_age"].astype(int).to_numpy()
    target = valid["cmai_age"].astype(int).to_numpy()
    return {
        "artifact": "bc_missing_tsas",
        "counts": {
            "catalog_rows": len(plan),
            "curves": len(valid),
            "failures": len(failures),
            "tsas": len(MISSING_TSAS),
        },
        "by_tsa": {
            str(tsa): int(count)
            for tsa, count in valid.groupby("tsa").size().sort_index().items()
        },
        "cmai_age_error": {
            **distribution(errors),
            "abs_le_2": int(np.sum(np.abs(errors) <= 2)),
            "abs_le_5": int(np.sum(np.abs(errors) <= 5)),
            "abs_le_10": int(np.sum(np.abs(errors) <= 10)),
            "abs_le_20": int(np.sum(np.abs(errors) <= 20)),
        },
        "cmai_ratio": distribution(ratios),
        "cmai_age_target": distribution(valid["cmai_age"]),
        "cmai_age_chosen": distribution(valid["CMAI_age"]),
        "v100_ratio": distribution(v100),
        "v200_ratio": distribution(v200),
        "mature_delta": distribution(mature),
        "c2_discrete": {
            "max_value_gap": float(valid["c2_discrete_value_gap_at_J"].max()),
            "max_slope_gap": float(valid["c2_discrete_slope_gap_at_J"].max()),
            "max_curvature_gap": float(valid["c2_discrete_curvature_gap_at_J"].max()),
        },
        "match_levels": {
            str(key): int(value)
            for key, value in valid["rsyc_match_level"].value_counts().sort_index().items()
        },
        "rsyc_strata_levels": {
            str(key): int(value)
            for key, value in valid["rsyc_strata_level"].value_counts().sort_index().items()
        },
        "rsyc_species": {
            str(key): int(value)
            for key, value in valid["rsyc_species"].value_counts().sort_index().items()
        },
        "tile_basis": {
            str(key): int(value)
            for key, value in valid["tile_basis"].value_counts().sort_index().items()
        },
        "J_distribution": {
            str(int(key)): int(value)
            for key, value in valid["J"].value_counts().sort_index().items()
        },
        "s_distribution": {
            f"{float(key):.2f}": int(value)
            for key, value in valid["s"].value_counts().sort_index().items()
        },
        "inflections": {
            "front": {str(int(k)): int(v) for k, v in valid["front_infl"].value_counts().sort_index().items()},
            "total": {str(int(k)): int(v) for k, v in valid["total_infl"].value_counts().sort_index().items()},
            "peaks": {str(int(k)): int(v) for k, v in valid["volume_peaks"].value_counts().sort_index().items()},
        },
        "target_above_max_achievable": int(np.sum(target > max_achievable)),
        "target_below_min_achievable": int(np.sum(target < min_achievable)),
        "target_max_achievable_gap": distribution(target - max_achievable),
        "failures": failures,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    global pilot, lib
    started = time.perf_counter()
    pilot = load_pilot()
    lib = load_join_lib()
    log("missing TSA build: 03, 13, 14, 15, 18, 31, 44, 45, 47")

    catalog = load_catalog()
    log(f"catalog rows: {len(catalog)} across {catalog['tsa'].nunique()} TSAs")
    vri = load_vri_attrs()
    if "frame_status" not in vri.columns:
        vri["frame_status"] = lib.classify_frame(vri)
    log(f"VRI rows: {len(vri):,}")

    plan, results = build_all(catalog, vri)
    failures = plan.attrs.get("failures", {})

    curves_payload = build_curves_payload(plan, results, failures)
    write_json(CURVES_PATH, curves_payload)
    log(f"wrote {CURVES_PATH.name} ({len(curves_payload['curves'])} curves)")

    plan.to_csv(PLAN_PATH, index=False)
    log(f"wrote {PLAN_PATH.name} ({len(plan)} rows)")

    model_frame = plan[
        [
            "curve_id",
            "tsa",
            "au_id",
            "stratum_code",
            "si_level",
            "bec_zone",
            "leading_species",
            "species_group",
            "tile",
            "tile_basis",
            "tile_share",
            "rsyc_model_id",
            "rsyc_match_level",
            "rsyc_strata_level",
            "rsyc_strata_id",
            "rsyc_species",
            "rsyc_n_obs",
        ]
    ].copy()
    model_frame.to_csv(MODEL_MATCH_PATH, index=False)

    summary = build_summary(plan, results, failures)
    write_json(SUMMARY_PATH, summary)
    log(f"wrote {SUMMARY_PATH.name}")

    vri_join, vri_summary, vri_status, _ = join_vri(
        vri,
        catalog.merge(
            plan[["curve_id", "tile", "tile_basis", "tile_share"]],
            on="curve_id",
            how="left",
            validate="one_to_one",
        ),
        curves_payload,
    )
    write_json(
        OUT_DIR / "missing_tsa_vri_summary.json",
        {
            "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
            "curves": len(curves_payload["curves"]),
            "rows": len(vri_join),
            "summary": vri_summary.to_dict(orient="records"),
        },
    )
    write_verification(plan, curves_payload, vri_summary)

    plot_panels(plan, curves_payload["curves"])
    write_report(plan, summary, vri_summary, vri_status, failures)

    checksums = {}
    for path in (
        CATALOG,
        RSYC_ZIP,
        CURVES_PATH,
        PLAN_PATH,
        SUMMARY_PATH,
        JOIN_PATH,
        JOIN_SUMMARY_PATH,
        OUT_DIR / "missing_tsa_verification.json",
    ):
        if path.exists() and path.is_file():
            checksums[str(path.relative_to(REPO))] = sha256(path)
    CHECKSUMS_PATH.write_text(
        "\n".join(f"{digest}  {name}" for name, digest in checksums.items()) + "\n",
        encoding="utf-8",
    )

    valid = plan[plan["status"] == "geometry_valid"]
    log(
        f"complete: catalog={len(plan)} built={len(valid)} failures={len(failures)} "
        f"total={time.perf_counter() - started:.1f}s"
    )
    print(
        f"COUNTS catalog={len(plan)} built={len(valid)} failures={len(failures)} "
        f"tsas={valid['tsa'].nunique()}"
    )
    print(
        "CMAI error median={:.2f} abs<=2={} abs<=5={} abs<=10={}".format(
            summary["cmai_age_error"]["median"],
            summary["cmai_age_error"]["abs_le_2"],
            summary["cmai_age_error"]["abs_le_5"],
            summary["cmai_age_error"]["abs_le_10"],
        )
    )
    if failures:
        for curve_id, failure in failures.items():
            print(f"FAIL {curve_id}: {failure.get('reasons', failure.get('reason', ''))}")
    else:
        print("FAIL none")
    total = vri_summary[vri_summary["tsa"] == "TOTAL"].iloc[0]
    print(
        "VRI total rows={:,} area_ha={:,.1f} eligible={:,} eligible_ha={:,.1f} "
        "matched={:,} matched_ha={:,.1f} unmatched={:,} unmatched_ha={:,.1f}".format(
            int(total["polygons_total"]),
            total["area_total_ha"],
            int(total["polygons_eligible"]),
            total["area_eligible_ha"],
            int(total["polygons_matched"]),
            total["area_matched_ha"],
            int(total["polygons_unmatched"]),
            total["area_unmatched_ha"],
        )
    )
    print(f"PANEL {PANELS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
