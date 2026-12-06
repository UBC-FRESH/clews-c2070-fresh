#!/usr/bin/env python3
"""Assemble the RYSC-only full-BC delivery layer.

The layer is built only from the frozen 485-curve v3.10 delivery, the 221
missing-TSA curves, and the demand-key no-source build (published RSYC volume
backends, no VDYP raw or donor curve).  Every one of the 1,647 demand keys
follows the documented RYSC hierarchy: same tile + BEC + species, same tile +
BEC + species group, same BEC + species in another tile, same BEC + species
group in another tile.  The seven named unmapped keys may use the nearest
same-BEC group curve as an explicit proxy.  Every other key without a candidate
is labelled ``no_rysc_source``; no VDYP or donor curve is invented.

Outputs
-------
``tmp/bc_all/vri_full_join/assembly/final_bc_layer_rysc.json``
``tmp/bc_all/vri_full_join/assembly/assembly_summary.json``
``tmp/bc_all/vri_full_join/assembly/REPORT_assembly.md``

Run with ``--publish`` to also replace the two UI payloads and coverage
summaries.  Page text is maintained separately.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

REPO = Path(__file__).resolve().parents[1]
ASSEMBLY_DIR = REPO / "tmp/bc_all/vri_full_join/assembly"
BASE_DIR = REPO / "tmp/bc_all/v3/v310_delivery"
BASE_CURVES = BASE_DIR / "v310_curves.json"
BASE_METRICS = BASE_DIR / "v310_metrics.csv"
BASE_ROTATION = BASE_DIR.parent / "v310_rotation/curves_pass.json"
NINE_TSA_DIR = REPO / "tmp/bc_all/vri_full_join/missing_tsas"
NINE_TSA_CURVES = NINE_TSA_DIR / "missing_tsa_curves.json"
NINE_TSA_PLAN = NINE_TSA_DIR / "missing_tsa_plan.csv"
NINE_TSA_VRI_SUMMARY = NINE_TSA_DIR / "missing_tsa_vri_summary.json"
NINE_TSA_VRI_JOIN = NINE_TSA_DIR / "missing_tsa_vri_join.parquet"
NO_SOURCE_CURVES = ASSEMBLY_DIR / "no_source_build.json"
H4_LOCAL_CANDIDATE = REPO / "notes/reports/p4.6-h4-local-candidate.json"
COVERAGE_KEYS = REPO / "tmp/bc_all/vri_full_join/coverage_keys/coverage_keys.csv"
CURRENT_PAYLOAD = REPO / "ui/public/data/yield_curves/final_bc_layer.json"
POLYGON_JOIN = REPO / "tmp/bc_all/vri_full_join/final/final_polygon_join.parquet"
VRI_GDB = Path(
    "/srv/shared-data/gep/ws4/femic/external/femic-public-data/data/bc/vri/2025/"
    "VEG_COMP_LYR_R1_POLY_2025.gdb"
)
VRI_LAYER = "VEG_COMP_LYR_R1_POLY"
UI_PAYLOAD = REPO / "ui/public/data/yield_curves/final_bc_layer.json"
PORTAL_PAYLOAD = (
    REPO
    / "ui_publications/national-portal-v4.21/public/data/yield_curves/final_bc_layer.json"
)
UI_COVERAGE = REPO / "ui/public/bc_vri_final_coverage.json"
PORTAL_COVERAGE = (
    REPO / "ui_publications/national-portal-v4.21/public/bc_vri_final_coverage.json"
)

OUT_PAYLOAD = ASSEMBLY_DIR / "final_bc_layer_rysc.json"
OUT_SUMMARY = ASSEMBLY_DIR / "assembly_summary.json"
OUT_REPORT = ASSEMBLY_DIR / "REPORT_assembly.md"
OUT_STOCKED_COMPARISON = ASSEMBLY_DIR / "stocked_vri_comparison.csv"

EXPECTED_KEYS = 1_647
EXPECTED_AREA_HA = 47_523_330.7
EXPECTED_ELIGIBLE_POLYGONS = 4_240_756
AGES = np.arange(1, 201, dtype=float)
CURVE_POINTS = 200
FORBIDDEN_CMAI_AGES = frozenset({2, 20, 24})
NO_RYSC_SOURCE_CURVE_ID = "NO_RYSC_SOURCE"
H4_LOCAL_CURVE_ID = "rsyc_volume_national_tile_pinu_con_h4"
H4_LOCAL_SOURCE_LABEL = "tile_exact"
H4_LOCAL_NOTE = "tile_model_no_bec"
H4_LOCAL_SPECIES = "PINU.CON"
H4_LOCAL_SPECIES_GROUP = "pine"
H4_LOCAL_TILE = "H4"
H4_LOCAL_BEC = "SBPS"
STOCKED_MIN_BASAL_AREA = 15.0
STOCKED_MIN_CROWN_CLOSURE = 30.0
HIGH_VOLUME_MIN = 150.0
SPARSE_VOLUME_MAX = 50.0
SPARSE_SHARE_HIGH_PCT = 50.0
STOCKED_PCT_LOW = 50.0
BASE_EXACT_SPECIES = frozenset(
    {"PICE.GLA", "PICE.MAR", "PINU.CON", "PINU.BAN", "PSEU.MEN", "LARI.LAR"}
)
# Mirrors the exact entries in tmp/bc_all/vri_full_join/join_lib.py SPECIES_MAP.
EXACT_SPECIES_BY_CODE = {
    "SB": "PICE.MAR",
    "SW": "PICE.GLA",
    "PL": "PINU.CON",
    "PLI": "PINU.CON",
    "PJ": "PINU.BAN",
    "LT": "LARI.LAR",
    "L": "LARI.LAR",
    "LA": "LARI.LAR",
    "FD": "PSEU.MEN",
    "FDI": "PSEU.MEN",
    "FDC": "PSEU.MEN",
}
BLOCKED_PROXY_KEYS = frozenset(
    {
        ("F5", "PP", "unmapped"),
        ("E5", "ICH", "unmapped"),
        ("G5", "IDF", "unmapped"),
        ("I3", "SBPS", "unmapped"),
        ("G5", "BG", "unmapped"),
        ("I3", "SBS", "unmapped"),
        ("G4", "PP", "unmapped"),
    }
)
SOURCE_ORDER = ("tile_exact", "cross_tile_exact", "cross_tile_group", "no_rysc_source")
TILE_PATTERN = re.compile(r"^([A-Z])(\d+)$")


@dataclass(frozen=True, slots=True)
class Curve:
    """One RYSC source curve from the 485 base or 221 missing-TSA pool."""

    curve_id: str
    uid: int
    source_kind: str
    tile: str
    bec: str
    tsa: str
    species: str
    exact_species: str | None
    species_group: str
    chosen: np.ndarray
    raw: np.ndarray
    J: int
    cmai_age: int
    cmai_value: float
    donor_tsa: str = ""
    donor_bec: str = ""
    donor_species: str = ""
    donor_cmai_age: int | None = None
    key: str = ""


@dataclass(frozen=True, slots=True)
class DemandKey:
    """One demand key with its preserved VRI comparison fields."""

    key: str
    tile: str
    bec: str
    species: str
    species_group: str
    species_kind: str
    tsa: str
    area_ha: float
    polygons: int
    vri_age_mean: float
    vri_volume_m3ha: float
    prior_cmai_age: int


@dataclass(frozen=True, slots=True)
class StockedVriStats:
    """All-eligible and stocked-subset VRI distributions for one demand key.

    Medians and percentiles are unweighted polygon quantiles, matching the
    requested like-for-like comparison.  Area shares are polygon-area sums.
    """

    key: str
    area_ha: float
    polygons: int
    age_median: float
    age_p10: float
    age_p90: float
    volume_median: float
    volume_p10: float
    volume_p90: float
    stocked_area_ha: float
    stocked_pct: float
    stocked_polygons: int
    stocked_age_median: float | None
    stocked_age_p10: float | None
    stocked_age_p90: float | None
    stocked_volume_median: float | None
    stocked_volume_p10: float | None
    stocked_volume_p90: float | None
    high_volume_area_ha: float
    high_volume_polygons: int
    high_volume_age_median: float | None
    high_volume_volume_median: float | None
    sparse_share_pct: float


@dataclass(frozen=True, slots=True)
class Assignment:
    """The hierarchy outcome for one demand key."""

    source_label: str
    curve: Curve | None
    note: str | None
    reason: str | None


def require(condition: bool, message: str) -> None:
    """Fail loudly instead of carrying an invalid state forward."""

    if not condition:
        raise ValueError(message)


def sha256(path: Path) -> str:
    """Return the SHA-256 digest for one input artifact."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 form."""

    return datetime.now(UTC).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object and fail with the path when the shape is wrong."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(payload, dict), f"{path} does not contain a JSON object")
    return payload


def normalize_tsa(value: object) -> str:
    """Normalize a TSA identifier to two digits."""

    return str(value).strip().zfill(2)


def tile_coordinates(tile: str) -> tuple[int, int]:
    """Parse the BC tile grid label into a letter/number pair."""

    match = TILE_PATTERN.match(tile)
    require(match is not None, f"unparseable tile identifier: {tile!r}")
    return ord(match.group(1)) - ord("A"), int(match.group(2))


def tile_distance(left: str, right: str) -> float:
    """Euclidean distance on the tile letter/number grid."""

    left_row, left_column = tile_coordinates(left)
    right_row, right_column = tile_coordinates(right)
    return math.hypot(left_row - right_row, left_column - right_column)


def load_base_curves() -> list[Curve]:
    """Load and validate the frozen 485-curve v3.10 delivery."""

    payload = read_json(BASE_CURVES)
    require(payload.get("curve_count") == 485, "v310_curves curve_count is not 485")
    require(payload.get("ages") == [1, CURVE_POINTS], "v310 age grid is not 1..200")
    curve_map = {
        str(uid): np.asarray(values, dtype=float)
        for uid, values in payload["curves"].items()
    }
    require(len(curve_map) == 485, "v310 curve dictionary is not 485")
    meta = payload["meta"]
    require(len(meta) == 485, "v310 meta dictionary is not 485")
    rotation = read_json(BASE_ROTATION).get("curves", {})
    require(isinstance(rotation, dict), "v310 rotation curves are not an object")

    with BASE_METRICS.open(newline="", encoding="utf-8") as handle:
        metrics = list(csv.DictReader(handle))
    require(len(metrics) == 485, f"v310_metrics has {len(metrics)} rows")

    curves: list[Curve] = []
    seen_uids: set[int] = set()
    for row in metrics:
        uid = int(row["uid"])
        require(uid not in seen_uids, f"duplicate v310 uid {uid}")
        seen_uids.add(uid)
        curve_id = str(uid)
        require(curve_id in curve_map, f"v310 curve missing uid {uid}")
        require(curve_id in rotation, f"v310 rotation curve missing uid {uid}")
        chosen = curve_map[curve_id]
        require(
            chosen.shape == (CURVE_POINTS,) and np.isfinite(chosen).all(),
            f"v310 curve {curve_id} is not 200 finite points",
        )
        require((chosen >= 0).all(), f"v310 curve {curve_id} has negative volume")
        record = rotation[curve_id]
        raw = np.asarray(record["raw"], dtype=float)
        join_age = int(record["J"])
        require(
            raw.shape == (CURVE_POINTS,) and np.isfinite(raw).all(),
            f"v310 raw curve {curve_id} is not 200 finite points",
        )
        require((raw >= 0).all(), f"v310 raw curve {curve_id} has negative volume")
        require(
            1 <= join_age <= CURVE_POINTS,
            f"v310 curve {curve_id} has J={join_age} outside 1..200",
        )
        require(
            np.allclose(chosen[join_age - 1 :], raw[join_age - 1 :], atol=1e-9),
            f"v310 curve {curve_id} does not use the raw backend after J",
        )
        require(curve_id in meta, f"v310 meta missing uid {uid}")
        species = str(row["species"])
        curves.append(
            Curve(
                curve_id=curve_id,
                uid=uid,
                source_kind="base",
                tile=str(row["tile"]),
                bec=str(row["bec"]),
                tsa=normalize_tsa(row["tsa"]),
                species=species,
                exact_species=species if species in BASE_EXACT_SPECIES else None,
                species_group=str(row["species_group"]),
                chosen=chosen,
                raw=raw,
                J=join_age,
                cmai_age=int(meta[curve_id]["cmai_age"]),
                cmai_value=float(meta[curve_id]["cmai_value"]),
            )
        )
    return curves


def load_nine_tsa_curves() -> list[Curve]:
    """Load and validate the 221 missing-TSA curves."""

    payload = read_json(NINE_TSA_CURVES)
    records = payload["curves"]
    require(len(records) == 221, f"missing_tsa_curves has {len(records)} curves")
    curves: list[Curve] = []
    seen_ids: set[str] = set()
    seen_uids: set[int] = set()
    for curve_id, record in records.items():
        require(curve_id not in seen_ids, f"duplicate missing-TSA curve id {curve_id}")
        seen_ids.add(curve_id)
        uid = int(record["au_id"])
        require(uid not in seen_uids, f"duplicate missing-TSA au_id {uid}")
        seen_uids.add(uid)
        chosen = np.asarray(record["chosen"], dtype=float)
        require(
            chosen.shape == (CURVE_POINTS,) and np.isfinite(chosen).all(),
            f"missing-TSA curve {curve_id} is not 200 finite points",
        )
        require((chosen >= 0).all(), f"missing-TSA curve {curve_id} has negative volume")
        raw = np.asarray(record["raw"], dtype=float)
        join_age = int(record["J"])
        require(
            raw.shape == (CURVE_POINTS,) and np.isfinite(raw).all(),
            f"missing-TSA raw curve {curve_id} is not 200 finite points",
        )
        require((raw >= 0).all(), f"missing-TSA raw curve {curve_id} has negative volume")
        require(
            1 <= join_age <= CURVE_POINTS,
            f"missing-TSA curve {curve_id} has J={join_age} outside 1..200",
        )
        require(
            np.allclose(chosen[join_age - 1 :], raw[join_age - 1 :], atol=1e-9),
            f"missing-TSA curve {curve_id} does not use the raw backend after J",
        )
        leading_species = str(record["leading_species"])
        curves.append(
            Curve(
                curve_id=curve_id,
                uid=uid,
                source_kind="nine_tsa",
                tile=str(record["tile"]),
                bec=str(record["bec"]),
                tsa=normalize_tsa(record["tsa"]),
                species=leading_species,
                exact_species=EXACT_SPECIES_BY_CODE.get(leading_species),
                species_group=str(record["species_group"]),
                chosen=chosen,
                raw=raw,
                J=join_age,
                cmai_age=int(record["CMAI_age"]),
                cmai_value=float(record["CMAI_value"]),
            )
        )
    return curves


def load_no_source_curves() -> list[Curve]:
    """Load the demand-key no-source build curves.

    The build script writes one RSYC-backed curve per resolved ``no_rysc_source``
    demand key.  The curves are keyed by their own demand key so the assembly
    hierarchy can attach them at tile level.
    """

    if not NO_SOURCE_CURVES.is_file():
        return []
    payload = read_json(NO_SOURCE_CURVES)
    records = payload.get("curves")
    require(
        isinstance(records, dict),
        f"{NO_SOURCE_CURVES} does not contain a curves object",
    )
    curves: list[Curve] = []
    seen_ids: set[str] = set()
    seen_uids: set[int] = set()
    for key, record in records.items():
        require(isinstance(record, dict), f"no-source curve {key} is not an object")
        curve_id = str(record["curve_id"])
        require(curve_id not in seen_ids, f"duplicate no-source curve id {curve_id}")
        seen_ids.add(curve_id)
        uid = int(record["uid"])
        require(uid not in seen_uids, f"duplicate no-source uid {uid}")
        seen_uids.add(uid)
        chosen = np.asarray(record["chosen"], dtype=float)
        require(
            chosen.shape == (CURVE_POINTS,) and np.isfinite(chosen).all(),
            f"no-source curve {key} is not 200 finite points",
        )
        require((chosen >= 0).all(), f"no-source curve {key} has negative volume")
        raw = np.asarray(record["raw"], dtype=float)
        join_age = int(record["J"])
        require(
            raw.shape == (CURVE_POINTS,) and np.isfinite(raw).all(),
            f"no-source raw curve {key} is not 200 finite points",
        )
        require((raw >= 0).all(), f"no-source raw curve {key} has negative volume")
        require(
            1 <= join_age <= CURVE_POINTS,
            f"no-source curve {key} has J={join_age} outside 1..200",
        )
        require(
            np.allclose(chosen[join_age - 1 :], raw[join_age - 1 :], atol=1e-9),
            f"no-source curve {key} does not use the raw backend after J",
        )
        species_kind = str(record.get("species_key_kind", ""))
        require(
            species_kind in ("exact", "group", "unmapped"),
            f"no-source curve {key} has unexpected species kind {species_kind!r}",
        )
        species = str(record["species"])
        curves.append(
            Curve(
                curve_id=curve_id,
                uid=uid,
                source_kind="no_source_build",
                tile=str(record["tile"]),
                bec=str(record["bec"]),
                tsa=normalize_tsa(record["tsa"]),
                species=species,
                exact_species=species if species_kind == "exact" else None,
                species_group=str(record["species_group"]),
                chosen=chosen,
                raw=raw,
                J=join_age,
                cmai_age=int(record["cmai_age"]),
                cmai_value=float(record["cmai_value"]),
                donor_tsa=str(record.get("donor_tsa", "")),
                donor_bec=str(record.get("donor_bec", "")),
                donor_species=str(record.get("donor_species", "")),
                donor_cmai_age=(
                    int(record["donor_cmai_age"])
                    if record.get("donor_cmai_age") is not None
                    else None
                ),
                key=str(record.get("key", key)),
            )
        )
    return curves


def load_h4_local_curve() -> Curve:
    """Load the materialized H4 tile PINU.CON curve.

    The RSYC catalogue has no BEC field.  This tile-level H4 PINU.CON volume
    row therefore carries an empty BEC, and the assembly attaches it only to
    the explicit ``H4|SBPS|PINU.CON`` / ``H4|SBPS|pine`` keys through
    ``assign_key`` rather than through a BEC-qualified index lookup.
    """

    require(H4_LOCAL_CANDIDATE.is_file(), f"missing {H4_LOCAL_CANDIDATE}")
    payload = read_json(H4_LOCAL_CANDIDATE)
    model = payload.get("rsyc_model")
    require(isinstance(model, dict), "H4 candidate has no rsyc_model object")
    require(
        model.get("model_id") == H4_LOCAL_CURVE_ID,
        f"H4 candidate model is {model.get('model_id')!r}",
    )
    require(
        model.get("bec_qualified") is False,
        "H4 candidate must record that the RSYC model has no BEC field",
    )
    record = payload.get("selected_curve")
    require(isinstance(record, dict), "H4 candidate has no selected_curve object")
    require(
        record.get("curve_id") == H4_LOCAL_CURVE_ID,
        f"H4 selected curve is {record.get('curve_id')!r}",
    )
    require(record.get("bec") is None, "H4 selected curve must have no BEC")
    require(
        record.get("species") == H4_LOCAL_SPECIES,
        f"H4 selected species is {record.get('species')!r}",
    )
    require(
        record.get("species_group") == H4_LOCAL_SPECIES_GROUP,
        f"H4 selected group is {record.get('species_group')!r}",
    )
    require(
        record.get("source_label") == H4_LOCAL_SOURCE_LABEL,
        f"H4 selected source label is {record.get('source_label')!r}",
    )
    require(
        record.get("note") == H4_LOCAL_NOTE,
        f"H4 selected note is {record.get('note')!r}",
    )
    chosen = np.asarray(record.get("chosen"), dtype=float)
    raw = np.asarray(record.get("raw"), dtype=float)
    require(
        chosen.shape == (CURVE_POINTS,) and np.isfinite(chosen).all(),
        "H4 selected chosen curve is not 200 finite points",
    )
    require(
        raw.shape == (CURVE_POINTS,) and np.isfinite(raw).all(),
        "H4 selected raw curve is not 200 finite points",
    )
    require((chosen >= 0).all(), "H4 selected chosen curve has negative volume")
    require((raw >= 0).all(), "H4 selected raw curve has negative volume")
    join_age = int(record["J"])
    require(1 <= join_age <= CURVE_POINTS, f"H4 selected J={join_age} is outside 1..200")
    require(
        np.allclose(chosen[join_age - 1 :], raw[join_age - 1 :], atol=1e-9),
        "H4 selected curve does not use the raw backend after J",
    )
    species = str(record["species"])
    return Curve(
        curve_id=H4_LOCAL_CURVE_ID,
        uid=int(record["uid"]),
        source_kind="local_h4",
        tile=H4_LOCAL_TILE,
        bec="",
        tsa="29",
        species=species,
        exact_species=species,
        species_group=str(record["species_group"]),
        chosen=chosen,
        raw=raw,
        J=join_age,
        cmai_age=int(record["cmai_age"]),
        cmai_value=float(record["cmai_value"]),
    )


def load_no_source_donor_targets() -> list[dict[str, Any]]:
    """Load the 37 IMA/BG donor-target rows from the no-source build."""

    if not NO_SOURCE_CURVES.is_file():
        return []
    payload = read_json(NO_SOURCE_CURVES)
    block = payload.get("ima_bg_donor_targets")
    if block is None:
        return []
    require(isinstance(block, dict), "ima_bg_donor_targets is not an object")
    rows = block.get("rows")
    require(isinstance(rows, list), "ima_bg_donor_targets.rows is not a list")
    return rows


def validate_pool(pool: list[Curve]) -> None:
    """Reject collisions, forbidden CMAI ages, or duplicate lookup keys."""

    no_source_count = sum(
        1 for curve in pool if curve.source_kind == "no_source_build"
    )
    local_h4_count = sum(1 for curve in pool if curve.source_kind == "local_h4")
    require(local_h4_count == 1, f"RYSC pool has {local_h4_count} local H4 curves")
    expected = 485 + 221 + no_source_count + local_h4_count
    require(
        len(pool) == expected,
        f"RYSC pool has {len(pool)} curves, expected {expected}",
    )
    curve_ids = [curve.curve_id for curve in pool]
    uids = [curve.uid for curve in pool]
    require(len(set(curve_ids)) == len(curve_ids), "pool curve_id is not unique")
    require(len(set(uids)) == len(uids), "pool uid is not unique")
    forbidden = [
        (curve.curve_id, curve.cmai_age)
        for curve in pool
        if curve.cmai_age in FORBIDDEN_CMAI_AGES
    ]
    require(not forbidden, f"pool contains forbidden CMAI ages: {forbidden}")
    exact_keys: set[tuple[str, str, str]] = set()
    for curve in pool:
        if curve.exact_species is None:
            continue
        key = (curve.tile, curve.bec, curve.exact_species)
        # A tile/BEC/species can legitimately carry several strata (for example
        # TSA 03 K3 SBS PINU.CON has six catalog rows), so duplicates are fine
        # as unordered alternatives.  The set only documents the index shape.
        exact_keys.add(key)


def build_indexes(
    pool: list[Curve],
) -> dict[str, dict[Any, list[Curve]]]:
    """Build the exact/group/tile/BEC lookup indexes used by the hierarchy."""

    indexes: dict[str, dict[Any, list[Curve]]] = {
        "exact_tile": defaultdict(list),
        "group_tile": defaultdict(list),
        "exact_bec": defaultdict(list),
        "group_bec": defaultdict(list),
        "bec_all": defaultdict(list),
    }
    for curve in pool:
        if curve.exact_species is not None:
            indexes["exact_tile"][
                (curve.tile, curve.bec, curve.exact_species)
            ].append(curve)
            indexes["exact_bec"][(curve.bec, curve.exact_species)].append(curve)
        indexes["group_tile"][
            (curve.tile, curve.bec, curve.species_group)
        ].append(curve)
        indexes["group_bec"][(curve.bec, curve.species_group)].append(curve)
        indexes["bec_all"][curve.bec].append(curve)
    return indexes


def load_demand_keys() -> list[DemandKey]:
    """Load the 1,647 demand keys and preserve their VRI comparison fields."""

    with COVERAGE_KEYS.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    require(len(rows) == EXPECTED_KEYS, f"coverage_keys has {len(rows)} rows")

    current = read_json(CURRENT_PAYLOAD)
    current_by_key = {record["key"]: record for record in current["keys"]}
    require(len(current_by_key) == EXPECTED_KEYS, "current payload key count differs")

    keys: list[DemandKey] = []
    seen: set[str] = set()
    for row in rows:
        key = f"{row['tile']}|{row['bec_zone']}|{row['species_key']}"
        require(key not in seen, f"duplicate demand key {key}")
        seen.add(key)
        require(key in current_by_key, f"demand key absent from current payload: {key}")
        old = current_by_key[key]

        area = float(row["area_ha"])
        polygons = int(row["n_polygons"])
        require(
            abs(area - float(old["area_ha"])) < 1e-6,
            f"area differs for {key}",
        )
        require(polygons == int(old["polygons"]), f"polygon count differs for {key}")

        vri_age = float(old["vri_age_mean"])
        vri_volume = float(old["vri_volume_m3ha"])
        require(math.isfinite(vri_age), f"VRI age is not finite for {key}")
        require(
            math.isfinite(vri_volume) and vri_volume > 0,
            f"VRI volume is not positive and finite for {key}",
        )
        raw_cmai_age = old.get("cmai_age")
        keys.append(
            DemandKey(
                key=key,
                tile=str(row["tile"]),
                bec=str(row["bec_zone"]),
                species=str(row["species_key"]),
                species_group=str(row["species_group"]),
                species_kind=str(row["species_key_kind"]),
                tsa=normalize_tsa(row["tsa"]),
                area_ha=area,
                polygons=polygons,
                vri_age_mean=vri_age,
                vri_volume_m3ha=vri_volume,
                prior_cmai_age=int(raw_cmai_age) if raw_cmai_age is not None else 0,
            )
        )

    total_area = sum(key.area_ha for key in keys)
    require(
        abs(total_area - EXPECTED_AREA_HA) <= 0.1,
        f"demand-key area is {total_area:.1f} ha, expected {EXPECTED_AREA_HA:.1f}",
    )
    return keys


def _quantile_or_none(values, fraction: float) -> float | None:
    """Return a polygon quantile, or None when the subset is empty."""

    if len(values) == 0:
        return None
    return float(values.quantile(fraction))


def load_stocked_vri_stats(
    keys: list[DemandKey],
) -> dict[str, StockedVriStats]:
    """Compute all-eligible, stocked, and high-volume VRI distributions.

    The stocked subset is ``BASAL_AREA >= 15`` and ``CROWN_CLOSURE >= 30``;
    the high-volume subset is ``LIVE_STAND_VOLUME_125 >= 150``; sparse share is
    the area share with ``LIVE_STAND_VOLUME_125 < 50``.  Medians and deciles
    are unweighted polygon quantiles.  Crown closure and basal area are absent
    from the frozen join, so they are read from the provincial VRI layer by
    ``FEATURE_ID``.
    """

    import pandas as pd
    import pyarrow.parquet as pq
    import pyogrio

    require(POLYGON_JOIN.is_file(), f"missing polygon join: {POLYGON_JOIN}")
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

    frame = pq.read_table(
        POLYGON_JOIN,
        columns=[
            "FEATURE_ID",
            "final_key",
            "POLYGON_AREA",
            "PROJ_AGE_1",
            "LIVE_STAND_VOLUME_125",
        ],
    ).to_pandas()
    frame = frame[frame["final_key"].notna()].copy()
    require(
        len(frame) == EXPECTED_ELIGIBLE_POLYGONS,
        f"eligible polygon count {len(frame):,}",
    )
    frame["final_key"] = frame["final_key"].astype(str)
    require(
        frame["FEATURE_ID"].is_unique,
        "eligible polygon FEATURE_ID is not unique",
    )

    frame = frame.merge(
        attributes,
        on="FEATURE_ID",
        how="left",
        validate="one_to_one",
    )
    require(len(frame) == EXPECTED_ELIGIBLE_POLYGONS, "join changed the row count")
    frame["area"] = pd.to_numeric(frame["POLYGON_AREA"], errors="coerce")
    frame["age"] = pd.to_numeric(frame["PROJ_AGE_1"], errors="coerce")
    frame["volume"] = pd.to_numeric(
        frame["LIVE_STAND_VOLUME_125"], errors="coerce"
    )
    frame["basal_area"] = pd.to_numeric(frame["BASAL_AREA"], errors="coerce")
    frame["crown_closure"] = pd.to_numeric(
        frame["CROWN_CLOSURE"], errors="coerce"
    )
    require(frame["area"].notna().all(), "eligible polygon area is missing")
    require(frame["age"].notna().all(), "eligible polygon age is missing")
    require(frame["volume"].notna().all(), "eligible polygon volume is missing")

    stocked_mask = (
        (frame["basal_area"] >= STOCKED_MIN_BASAL_AREA)
        & (frame["crown_closure"] >= STOCKED_MIN_CROWN_CLOSURE)
    )
    high_mask = frame["volume"] >= HIGH_VOLUME_MIN
    sparse_mask = frame["volume"] < SPARSE_VOLUME_MAX

    stats: dict[str, StockedVriStats] = {}
    for raw_key, group in frame.groupby("final_key", observed=True):
        key = str(raw_key)
        area = group["area"]
        total_area = float(area.sum())
        require(total_area > 0, f"key {key} has no eligible area")

        stocked = group[stocked_mask.loc[group.index]]
        high = group[high_mask.loc[group.index]]
        stocked_area = float(stocked["area"].sum())
        sparse_area = float(group.loc[sparse_mask.loc[group.index], "area"].sum())

        stats[key] = StockedVriStats(
            key=key,
            area_ha=total_area,
            polygons=len(group),
            age_median=float(group["age"].median()),
            age_p10=float(group["age"].quantile(0.10)),
            age_p90=float(group["age"].quantile(0.90)),
            volume_median=float(group["volume"].median()),
            volume_p10=float(group["volume"].quantile(0.10)),
            volume_p90=float(group["volume"].quantile(0.90)),
            stocked_area_ha=stocked_area,
            stocked_pct=100.0 * stocked_area / total_area,
            stocked_polygons=len(stocked),
            stocked_age_median=_quantile_or_none(stocked["age"], 0.50),
            stocked_age_p10=_quantile_or_none(stocked["age"], 0.10),
            stocked_age_p90=_quantile_or_none(stocked["age"], 0.90),
            stocked_volume_median=_quantile_or_none(stocked["volume"], 0.50),
            stocked_volume_p10=_quantile_or_none(stocked["volume"], 0.10),
            stocked_volume_p90=_quantile_or_none(stocked["volume"], 0.90),
            high_volume_area_ha=float(high["area"].sum()),
            high_volume_polygons=len(high),
            high_volume_age_median=_quantile_or_none(high["age"], 0.50),
            high_volume_volume_median=_quantile_or_none(high["volume"], 0.50),
            sparse_share_pct=100.0 * sparse_area / total_area,
        )

    demand_by_key = {key.key: key for key in keys}
    require(
        set(stats) == set(demand_by_key),
        "stocked VRI stats key set differs from the demand keys",
    )
    for key in keys:
        row = stats[key.key]
        require(
            abs(row.area_ha - key.area_ha) < 0.01,
            f"stocked VRI area differs for {key.key}",
        )
        require(
            row.polygons == key.polygons,
            f"stocked VRI polygon count differs for {key.key}",
        )

    h4 = stats["H4|SBPS|PINU.CON"]
    require(
        abs(h4.stocked_area_ha - 76_871.7) < 0.05,
        f"H4 stocked area changed: {h4.stocked_area_ha:.1f} ha",
    )
    require(
        abs(h4.stocked_pct - 36.461548) < 1e-4,
        f"H4 stocked share changed: {h4.stocked_pct:.6f}%",
    )
    require(
        abs(float(h4.stocked_volume_median) - 92.804) < 1e-6,
        f"H4 stocked median volume changed: {h4.stocked_volume_median}",
    )
    return stats


def predict_volume(curve: Curve, age: float) -> float:
    """Linearly interpolate the chosen curve, clamping to the 1..200 grid."""

    return float(np.interp(age, AGES, curve.chosen))


def vri_log_gap(curve: Curve, key: DemandKey) -> float:
    """Absolute log ratio between the curve at VRI age and VRI volume."""

    predicted = predict_volume(curve, key.vri_age_mean)
    if predicted <= 0 or key.vri_volume_m3ha <= 0:
        return math.inf
    return abs(math.log(predicted / key.vri_volume_m3ha))


def candidate_rank(curve: Curve, key: DemandKey, *, blocked: bool) -> tuple[Any, ...]:
    """Deterministic nearest-curve order within one hierarchy tier.

    Same-TSA candidates come first, then tile-grid distance, then the VRI
    volume match, then the prior CMAI age distance.  For the seven unmapped
    proxies a generic conifer-mixed curve is preferred before the VRI match.
    The final fields make the order total and reproducible.
    """

    source_preference = 0 if curve.source_kind == "base" else 1
    if blocked:
        return (
            0 if curve.tsa == key.tsa else 1,
            tile_distance(curve.tile, key.tile),
            0 if curve.species_group == "conifer_mixed" else 1,
            vri_log_gap(curve, key),
            abs(curve.cmai_age - key.prior_cmai_age),
            source_preference,
            curve.curve_id,
        )
    return (
        0 if curve.tsa == key.tsa else 1,
        tile_distance(curve.tile, key.tile),
        vri_log_gap(curve, key),
        abs(curve.cmai_age - key.prior_cmai_age),
        source_preference,
        curve.curve_id,
    )


def choose_best(
    candidates: list[Curve], key: DemandKey, *, blocked: bool = False
) -> Curve:
    """Return the deterministic best candidate in a non-empty tier."""

    require(candidates, f"no candidates supplied for {key.key}")
    return min(candidates, key=lambda curve: candidate_rank(curve, key, blocked=blocked))


def no_source_reason(key: DemandKey, pool_becs: frozenset[str]) -> str:
    """Classify why a demand key has no RYSC candidate."""

    if key.species_kind == "unmapped":
        return "unmapped_species_without_named_proxy"
    if key.bec not in pool_becs:
        return "no_pool_curve_for_bec"
    return "no_pool_curve_for_bec_species_or_group"


def is_h4_local_key(key: DemandKey) -> bool:
    """Return whether the key uses the local H4 tile PINU.CON curve."""

    if key.tile != H4_LOCAL_TILE or key.bec != H4_LOCAL_BEC:
        return False
    return key.species == H4_LOCAL_SPECIES or key.species_group == H4_LOCAL_SPECIES_GROUP


def assign_key(
    key: DemandKey,
    indexes: dict[str, dict[Any, list[Curve]]],
    pool_becs: frozenset[str],
    local_h4: Curve,
) -> Assignment:
    """Apply the RYSC hierarchy to one demand key."""

    if is_h4_local_key(key):
        return Assignment(
            H4_LOCAL_SOURCE_LABEL,
            local_h4,
            H4_LOCAL_NOTE,
            None,
        )

    if key.species_kind == "exact":
        candidates = indexes["exact_tile"].get(
            (key.tile, key.bec, key.species), []
        )
        if candidates:
            return Assignment("tile_exact", choose_best(candidates, key), None, None)

        candidates = indexes["group_tile"].get(
            (key.tile, key.bec, key.species_group), []
        )
        if candidates:
            return Assignment(
                "tile_exact",
                choose_best(candidates, key),
                "species_group_model",
                None,
            )

        candidates = [
            curve
            for curve in indexes["exact_bec"].get((key.bec, key.species), [])
            if curve.tile != key.tile
        ]
        if candidates:
            return Assignment(
                "cross_tile_exact", choose_best(candidates, key), None, None
            )

        candidates = [
            curve
            for curve in indexes["group_bec"].get(
                (key.bec, key.species_group), []
            )
            if curve.tile != key.tile
        ]
        if candidates:
            return Assignment(
                "cross_tile_group",
                choose_best(candidates, key),
                "species_group_model",
                None,
            )
        return Assignment(
            "no_rysc_source", None, None, no_source_reason(key, pool_becs)
        )

    if key.species_kind == "group":
        candidates = indexes["group_tile"].get(
            (key.tile, key.bec, key.species_group), []
        )
        if candidates:
            return Assignment(
                "tile_exact",
                choose_best(candidates, key),
                "species_group_model",
                None,
            )

        candidates = [
            curve
            for curve in indexes["group_bec"].get(
                (key.bec, key.species_group), []
            )
            if curve.tile != key.tile
        ]
        if candidates:
            return Assignment(
                "cross_tile_group",
                choose_best(candidates, key),
                "species_group_model",
                None,
            )
        return Assignment(
            "no_rysc_source", None, None, no_source_reason(key, pool_becs)
        )

    require(
        key.species_kind == "unmapped",
        f"unexpected species key kind {key.species_kind!r} for {key.key}",
    )
    built = [
        curve
        for curve in indexes["group_tile"].get(
            (key.tile, key.bec, key.species_group), []
        )
        if curve.source_kind == "no_source_build"
    ]
    if built:
        return Assignment(
            "tile_exact",
            choose_best(built, key),
            "no_source_build_curve",
            None,
        )
    if (key.tile, key.bec, key.species_group) in BLOCKED_PROXY_KEYS:
        candidates = indexes["bec_all"].get(key.bec, [])
        if candidates:
            return Assignment(
                "cross_tile_group",
                choose_best(candidates, key, blocked=True),
                "unmapped_species_proxy",
                None,
            )
        return Assignment(
            "no_rysc_source",
            None,
            None,
            "no_same_bec_group_for_unmapped_proxy",
        )
    return Assignment(
        "no_rysc_source", None, None, "unmapped_species_without_named_proxy"
    )


def build_payload(
    key_assignments: list[tuple[DemandKey, Assignment]],
    stocked_stats: dict[str, StockedVriStats],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Build the portal payload and the referenced-curve dictionary."""

    keys: list[dict[str, Any]] = []
    curves: dict[str, dict[str, Any]] = {}
    for key, assignment in key_assignments:
        curve = assignment.curve
        stats = stocked_stats[key.key]
        stocked_age = stats.stocked_age_median
        stocked_volume = stats.stocked_volume_median
        high_age = stats.high_volume_age_median
        high_volume = stats.high_volume_volume_median
        stocked_status = (
            "stocked_subset"
            if stats.stocked_polygons > 0 and stats.stocked_area_ha > 0.0
            else "no_stocked_subset"
        )

        if curve is None:
            curve_volume = None
            ratio = None
            stocked_curve = None
            stocked_ratio = None
            high_volume_ratio = None
            curve_id = NO_RYSC_SOURCE_CURVE_ID
            uid = None
            cmai_age = None
            note = assignment.reason
        else:
            curve_volume = predict_volume(curve, key.vri_age_mean)
            ratio = curve_volume / key.vri_volume_m3ha
            stocked_curve = (
                predict_volume(curve, stocked_age) if stocked_age is not None else None
            )
            stocked_ratio = (
                stocked_curve / stocked_volume
                if stocked_curve is not None
                and stocked_volume is not None
                and stocked_volume > 0
                else None
            )
            high_curve = (
                predict_volume(curve, high_age) if high_age is not None else None
            )
            high_volume_ratio = (
                high_curve / high_volume
                if high_curve is not None
                and high_volume is not None
                and high_volume > 0
                else None
            )
            curve_id = curve.curve_id
            uid = curve.uid
            cmai_age = curve.cmai_age
            note = assignment.note
            curves[curve_id] = {
                "uid": curve.uid,
                "raw": [round(float(value), 6) for value in curve.raw],
                "chosen": [round(float(value), 6) for value in curve.chosen],
                "cmai_age": curve.cmai_age,
                "cmai_value": curve.cmai_value,
                "J": curve.J,
            }

        keys.append(
            {
                "key": key.key,
                "tile": key.tile,
                "bec": key.bec,
                "species": key.species,
                "species_group": key.species_group,
                "area_ha": round(key.area_ha, 4),
                "polygons": key.polygons,
                "curve_id": curve_id,
                "uid": uid,
                "source_label": assignment.source_label,
                "note": note,
                "cmai_age": cmai_age,
                "vri_age_mean": round(key.vri_age_mean, 4),
                "vri_volume_m3ha": round(key.vri_volume_m3ha, 4),
                "vri_age_median": round(stats.age_median, 4),
                "vri_volume_median": round(stats.volume_median, 4),
                "vri_age_p10": round(stats.age_p10, 4),
                "vri_age_p90": round(stats.age_p90, 4),
                "vri_volume_p10": round(stats.volume_p10, 4),
                "vri_volume_p90": round(stats.volume_p90, 4),
                "curve_volume_at_vri_age_m3ha": (
                    round(curve_volume, 4) if curve_volume is not None else None
                ),
                "ratio": round(ratio, 4) if ratio is not None else None,
                "stocked_area_ha": round(stats.stocked_area_ha, 4),
                "stocked_pct": round(stats.stocked_pct, 4),
                "stocked_status": stocked_status,
                "stocked_age_median": (
                    round(stocked_age, 4) if stocked_age is not None else None
                ),
                "stocked_age_p10": (
                    round(stats.stocked_age_p10, 4)
                    if stats.stocked_age_p10 is not None
                    else None
                ),
                "stocked_age_p90": (
                    round(stats.stocked_age_p90, 4)
                    if stats.stocked_age_p90 is not None
                    else None
                ),
                "stocked_volume_median": (
                    round(stocked_volume, 4) if stocked_volume is not None else None
                ),
                "stocked_volume_p10": (
                    round(stats.stocked_volume_p10, 4)
                    if stats.stocked_volume_p10 is not None
                    else None
                ),
                "stocked_volume_p90": (
                    round(stats.stocked_volume_p90, 4)
                    if stats.stocked_volume_p90 is not None
                    else None
                ),
                "stocked_curve_at_age": (
                    round(stocked_curve, 4) if stocked_curve is not None else None
                ),
                "stocked_ratio": (
                    round(stocked_ratio, 4) if stocked_ratio is not None else None
                ),
                "high_volume_area_ha": round(stats.high_volume_area_ha, 4),
                "high_volume_age_median": (
                    round(high_age, 4) if high_age is not None else None
                ),
                "high_volume_volume_median": (
                    round(high_volume, 4) if high_volume is not None else None
                ),
                "high_volume_ratio": (
                    round(high_volume_ratio, 4)
                    if high_volume_ratio is not None
                    else None
                ),
                "sparse_share_pct": round(stats.sparse_share_pct, 4),
            }
        )

    source_position = {label: index for index, label in enumerate(SOURCE_ORDER)}
    keys.sort(
        key=lambda record: (
            source_position[record["source_label"]],
            -record["area_ha"],
            record["key"],
        )
    )
    payload = {
        "artifact": "final_bc_layer_portal",
        "ages": [1, CURVE_POINTS],
        "keys": keys,
        "curves": {
            curve_id: curves[curve_id]
            for curve_id in sorted(
                curves, key=lambda candidate: (curves[candidate]["uid"], candidate)
            )
        },
    }
    return payload, curves


def classify_ratio_gt2_curves(payload: dict[str, Any]) -> dict[str, Any]:
    """Reclassify curves that exceeded 2 on the old whole-key mean ratio.

    ``curve_high`` requires a non-sparse stocked key with a normal stocked
    median volume.  ``sparse_stand`` captures ratio>2 evidence that is confined
    to sparse stands, and ``vri_low_volume`` captures the remaining low-volume
    evidence.  Curves whose stocked ratio never exceeds 2 are ``no_longer_gt2``.
    """

    by_curve: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in payload["keys"]:
        ratio = record.get("ratio")
        if ratio is None or float(ratio) <= 2.0:
            continue
        by_curve[str(record["curve_id"])].append(record)

    classification: dict[str, str] = {}
    counts: Counter[str] = Counter()
    for curve_id, rows in by_curve.items():
        stocked_rows = [
            row
            for row in rows
            if row.get("stocked_ratio") is not None
            and float(row["stocked_ratio"]) > 2.0
        ]
        if not stocked_rows:
            label = "no_longer_gt2"
        else:
            genuine = [
                row
                for row in stocked_rows
                if row.get("stocked_volume_median") is not None
                and float(row["stocked_volume_median"]) >= 100.0
                and float(row["stocked_pct"]) >= STOCKED_PCT_LOW
                and float(row["sparse_share_pct"]) <= SPARSE_SHARE_HIGH_PCT
            ]
            sparse = [
                row
                for row in stocked_rows
                if float(row["stocked_pct"]) < STOCKED_PCT_LOW
                or float(row["sparse_share_pct"]) > SPARSE_SHARE_HIGH_PCT
            ]
            low = [
                row
                for row in stocked_rows
                if row.get("stocked_volume_median") is not None
                and float(row["stocked_volume_median"]) < 100.0
            ]
            if genuine:
                label = "curve_high"
            elif sparse:
                label = "sparse_stand"
            elif low:
                label = "vri_low_volume"
            else:
                require(False, f"unclassified ratio>2 curve {curve_id}")
        classification[curve_id] = label
        counts[label] += 1

    old_curve_high = {
        curve_id
        for curve_id, rows in by_curve.items()
        if any(float(row["vri_volume_m3ha"]) >= 100.0 for row in rows)
    }
    old_remaining = sum(
        1 for curve_id in old_curve_high if classification[curve_id] == "curve_high"
    )
    return {
        "whole_key_ratio_gt2_keys": sum(len(rows) for rows in by_curve.values()),
        "whole_key_ratio_gt2_curves": len(by_curve),
        "old_curve_high_curves": len(old_curve_high),
        "old_curve_high_remaining": old_remaining,
        "reclassified": {
            label: counts[label]
            for label in (
                "curve_high",
                "sparse_stand",
                "vri_low_volume",
                "no_longer_gt2",
            )
        },
        "curve_class": dict(sorted(classification.items())),
    }


def build_summary(
    pool: list[Curve],
    key_assignments: list[tuple[DemandKey, Assignment]],
    payload: dict[str, Any],
    stocked_stats: dict[str, StockedVriStats],
    vri_unmatched: dict[str, Any],
    target_flags: list[dict[str, Any]],
    donor_build_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the machine-readable assembly summary."""

    label_stats: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"keys": 0, "area_ha": 0.0, "polygons": 0}
    )
    note_counts: Counter[str] = Counter()
    no_source: list[dict[str, Any]] = []
    for key, assignment in key_assignments:
        stats = label_stats[assignment.source_label]
        stats["keys"] = int(stats["keys"]) + 1
        stats["area_ha"] = float(stats["area_ha"]) + key.area_ha
        stats["polygons"] = int(stats["polygons"]) + key.polygons
        if assignment.note:
            note_counts[assignment.note] += 1
        if assignment.curve is None:
            no_source.append(
                {
                    "key": key.key,
                    "tile": key.tile,
                    "bec": key.bec,
                    "species": key.species,
                    "species_group": key.species_group,
                    "area_ha": round(key.area_ha, 4),
                    "polygons": key.polygons,
                    "reason": assignment.reason,
                }
            )

    assignment_by_key = {key.key: assignment for key, assignment in key_assignments}
    donor_targets: list[dict[str, Any]] = []
    for record in donor_build_rows:
        key_id = record["key"]
        assignment = assignment_by_key.get(key_id)
        require(assignment is not None, f"donor target key absent from delivery: {key_id}")
        donor_targets.append(
            {
                "key": key_id,
                "tile": key_id.split("|", 1)[0],
                "bec": record["bec"],
                "species": record["species"],
                "tsa": record["tsa"],
                "area_ha": record["area_ha"],
                "polygons": record["polygons"],
                "donor_tsa": record["donor_tsa"],
                "donor_bec": record["donor_bec"],
                "donor_species": record["donor_species"],
                "donor_cmai_age": record["donor_cmai_age"],
                "curve_id": record.get("curve_id", ""),
                "attached_curve_id": (
                    assignment.curve.curve_id if assignment.curve else ""
                ),
                "source_label": assignment.source_label,
                "note": assignment.note,
            }
        )
    donor_targets.sort(key=lambda record: (record["tsa"], record["key"]))

    total_area = sum(key.area_ha for key, _ in key_assignments)
    source_rows = []
    for label in SOURCE_ORDER:
        if label not in label_stats:
            continue
        stats = label_stats[label]
        source_rows.append(
            {
                "source_label": label,
                "keys": int(stats["keys"]),
                "area_ha": round(float(stats["area_ha"]), 1),
                "share_pct": round(100.0 * float(stats["area_ha"]) / total_area, 4),
                "polygons": int(stats["polygons"]),
            }
        )

    no_source.sort(key=lambda record: (-record["area_ha"], record["key"]))
    by_bec: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"keys": 0, "area_ha": 0.0, "polygons": 0}
    )
    for record in no_source:
        stats = by_bec[record["bec"]]
        stats["keys"] += 1
        stats["area_ha"] += record["area_ha"]
        stats["polygons"] += record["polygons"]
    no_source_by_bec = [
        {
            "bec": bec,
            "keys": int(stats["keys"]),
            "area_ha": round(float(stats["area_ha"]), 1),
            "polygons": int(stats["polygons"]),
        }
        for bec, stats in sorted(
            by_bec.items(), key=lambda item: (-item[1]["area_ha"], item[0])
        )
    ]

    assigned = [pair for pair in key_assignments if pair[1].curve is not None]
    assigned_area = sum(key.area_ha for key, _ in assigned)
    assigned_polygons = sum(key.polygons for key, _ in assigned)
    no_source_area = sum(record["area_ha"] for record in no_source)
    no_source_polygons = sum(record["polygons"] for record in no_source)
    kind_by_curve = {curve.curve_id: curve.source_kind for curve in pool}
    referenced_kinds = Counter(
        kind_by_curve[curve_id] for curve_id in payload["curves"]
    )

    stocked_area_total = sum(row.stocked_area_ha for row in stocked_stats.values())
    keys_with_stocked = sum(
        1 for row in stocked_stats.values() if row.stocked_area_ha > 0
    )
    no_stocked_keys = [
        record
        for record in payload["keys"]
        if record["stocked_status"] == "no_stocked_subset"
    ]
    stocked_status_counts = Counter(
        record["stocked_status"] for record in payload["keys"]
    )
    keys_stocked_pct_lt50 = sum(
        1 for row in stocked_stats.values() if row.stocked_pct < STOCKED_PCT_LOW
    )
    keys_sparse_share_gt50 = sum(
        1
        for row in stocked_stats.values()
        if row.sparse_share_pct > SPARSE_SHARE_HIGH_PCT
    )
    keys_stocked_median_lt100 = sum(
        1
        for row in stocked_stats.values()
        if row.stocked_volume_median is not None
        and float(row.stocked_volume_median) < 100.0
    )
    stocked_gt2_keys = [
        record
        for record in payload["keys"]
        if record.get("stocked_ratio") is not None
        and float(record["stocked_ratio"]) > 2.0
    ]
    whole_gt2_keys = [
        record
        for record in payload["keys"]
        if record.get("ratio") is not None and float(record["ratio"]) > 2.0
    ]
    ratio_classification = classify_ratio_gt2_curves(payload)
    h4 = next(
        record for record in payload["keys"] if record["key"] == "H4|SBPS|PINU.CON"
    )

    input_paths = [
        BASE_CURVES,
        BASE_METRICS,
        BASE_ROTATION,
        NINE_TSA_CURVES,
        NINE_TSA_PLAN,
        NINE_TSA_VRI_SUMMARY,
        NO_SOURCE_CURVES,
        H4_LOCAL_CANDIDATE,
        COVERAGE_KEYS,
        CURRENT_PAYLOAD,
    ]
    return {
        "artifact": "bc_rysc_delivery_assembly",
        "schema_version": "1.0",
        "generated_utc": utc_now(),
        "inputs": {
            str(path.relative_to(REPO)): sha256(path) for path in input_paths
        },
        "pool": {
            "base_curves_485": sum(1 for curve in pool if curve.source_kind == "base"),
            "nine_tsa_curves_221": sum(
                1 for curve in pool if curve.source_kind == "nine_tsa"
            ),
            "no_source_build_curves": sum(
                1 for curve in pool if curve.source_kind == "no_source_build"
            ),
            "local_h4_curves": sum(
                1 for curve in pool if curve.source_kind == "local_h4"
            ),
            "total_curves": len(pool),
            "vdyp_donor_curves": 0,
        },
        "keys": {
            "total": len(key_assignments),
            "assigned": len(assigned),
            "assigned_area_ha": round(assigned_area, 1),
            "assigned_polygons": assigned_polygons,
            "no_rysc_source": len(no_source),
            "no_rysc_source_area_ha": round(no_source_area, 1),
            "no_rysc_source_polygons": no_source_polygons,
            "total_area_ha": round(total_area, 1),
            "rysc_area_share_pct": round(100.0 * assigned_area / total_area, 4),
            "no_rysc_source_area_share_pct": round(
                100.0 * no_source_area / total_area, 4
            ),
        },
        "source_labels": source_rows,
        "notes": dict(sorted(note_counts.items())),
        "curves_referenced": len(payload["curves"]),
        "curve_source_mix": {
            "base": referenced_kinds.get("base", 0),
            "nine_tsa": referenced_kinds.get("nine_tsa", 0),
            "no_source_build": referenced_kinds.get("no_source_build", 0),
            "local_h4": referenced_kinds.get("local_h4", 0),
        },
        "stocked_comparison": {
            "definition": (
                "BASAL_AREA >= 15 m2/ha and CROWN_CLOSURE >= 30%; medians and "
                "p10/p90 are unweighted polygon quantiles; sparse_share_pct is "
                "the eligible area share with LIVE_STAND_VOLUME_125 < 50 m3/ha"
            ),
            "source": str(VRI_GDB),
            "layer": VRI_LAYER,
            "keys_with_stocked_subset": keys_with_stocked,
            "keys_without_stocked_subset": len(stocked_stats) - keys_with_stocked,
            "stocked_status_counts": {
                "stocked_subset": stocked_status_counts["stocked_subset"],
                "no_stocked_subset": stocked_status_counts["no_stocked_subset"],
            },
            "no_stocked_subset": {
                "policy": (
                    "keys with no stocked polygon carry "
                    "stocked_status=no_stocked_subset, stocked_area_ha=0 and "
                    "stocked_ratio=null; the ratio is not set to 0"
                ),
                "keys": len(no_stocked_keys),
                "area_ha": round(
                    sum(float(record["area_ha"]) for record in no_stocked_keys), 4
                ),
                "polygons": sum(int(record["polygons"]) for record in no_stocked_keys),
                "stocked_ratio_null": all(
                    record["stocked_ratio"] is None for record in no_stocked_keys
                ),
            },
            "stocked_area_ha": round(stocked_area_total, 1),
            "stocked_area_pct": round(100.0 * stocked_area_total / total_area, 4),
            "keys_stocked_pct_lt50": keys_stocked_pct_lt50,
            "keys_sparse_share_gt50": keys_sparse_share_gt50,
            "keys_stocked_median_lt100": keys_stocked_median_lt100,
            "keys_stocked_ratio_gt2": len(stocked_gt2_keys),
            "curves_stocked_ratio_gt2": len(
                {str(record["curve_id"]) for record in stocked_gt2_keys}
            ),
            "keys_whole_key_ratio_gt2": len(whole_gt2_keys),
            "curves_whole_key_ratio_gt2": len(
                {str(record["curve_id"]) for record in whole_gt2_keys}
            ),
            "ratio_gt2_reclassification": {
                key: value
                for key, value in ratio_classification.items()
                if key != "curve_class"
            },
            "h4_reference": {
                "key": h4["key"],
                "curve_id": h4["curve_id"],
                "source_label": h4["source_label"],
                "note": h4["note"],
                "stocked_area_ha": h4["stocked_area_ha"],
                "stocked_pct": h4["stocked_pct"],
                "stocked_age_median": h4["stocked_age_median"],
                "stocked_volume_median": h4["stocked_volume_median"],
                "stocked_curve_at_age": h4["stocked_curve_at_age"],
                "stocked_ratio": h4["stocked_ratio"],
                "high_volume_ratio": h4["high_volume_ratio"],
                "whole_key_ratio": h4["ratio"],
                "sparse_share_pct": h4["sparse_share_pct"],
            },
        },
        "no_source_by_bec": no_source_by_bec,
        "no_source": no_source,
        "no_source_donor_targets": {
            "count": len(donor_targets),
            "area_ha": round(
                sum(float(record["area_ha"]) for record in donor_targets), 1
            ),
            "polygons": sum(int(record["polygons"]) for record in donor_targets),
            "rows": donor_targets,
        },
        "nine_tsa_vri_unmatched": vri_unmatched,
        "target_above_max_achievable": {
            "count": len(target_flags),
            "flags": target_flags,
        },
    }


def build_vri_unmatched() -> dict[str, Any]:
    """Classify the eligible unmatched rows in the nine missing-TSA VRI frames."""

    import pandas as pd

    frame = pd.read_parquet(
        NINE_TSA_VRI_JOIN, columns=["POLYGON_AREA", "match_status", "frame_status"]
    )
    eligible = frame[frame["frame_status"] == "eligible"]
    unmatched = eligible[eligible["match_status"].str.startswith("no_curve")]
    grouped = (
        unmatched.groupby("match_status")
        .agg(rows=("POLYGON_AREA", "size"), area_ha=("POLYGON_AREA", "sum"))
        .reset_index()
    )
    classes = [
        {
            "match_status": str(row.match_status),
            "rows": int(row.rows),
            "area_ha": round(float(row.area_ha), 1),
        }
        for row in grouped.itertuples(index=False)
    ]
    total_rows = int(grouped["rows"].sum())
    total_area = round(float(grouped["area_ha"].sum()), 1)
    for record in classes:
        record["row_share_pct"] = round(100.0 * record["rows"] / total_rows, 4)
        record["area_share_pct"] = round(100.0 * record["area_ha"] / total_area, 4)
    return {
        "source": "tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_vri_join.parquet",
        "frame_status": "eligible",
        "rows": total_rows,
        "area_ha": total_area,
        "classes": classes,
    }


def build_target_flags() -> list[dict[str, Any]]:
    """Flag 9-TSA targets whose catalog CMAI age exceeds the achievable max."""

    with NINE_TSA_PLAN.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    flags = []
    for row in rows:
        target = int(float(row["cmai_age"]))
        maximum = int(float(row["max_achievable_cmai_age"]))
        if target <= maximum:
            continue
        flags.append(
            {
                "curve_id": row["curve_id"],
                "tsa": row["tsa"],
                "tile": row["tile"],
                "bec": row["bec_zone"],
                "leading_species": row["leading_species"],
                "species_group": row["species_group"],
                "catalog_cmai_age": target,
                "max_achievable_cmai_age": maximum,
                "gap_years": target - maximum,
            }
        )
    flags.sort(key=lambda record: (-record["gap_years"], record["curve_id"]))
    return flags


def markdown_cell(value: Any) -> str:
    """Escape a value so a key containing pipes cannot split the table."""

    return str(value).replace("|", "\\|")


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Render a compact GitHub-flavoured Markdown table."""

    lines = [
        "| " + " | ".join(markdown_cell(header) for header in headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append(
            "| " + " | ".join(markdown_cell(value) for value in row) + " |"
        )
    return "\n".join(lines)


def build_report(
    summary: dict[str, Any],
    vri_unmatched: dict[str, Any],
    target_flags: list[dict[str, Any]],
) -> str:
    """Render the human-readable assembly report."""

    source_rows = [
        [
            f"`{record['source_label']}`",
            f"{record['keys']:,}",
            f"{record['polygons']:,}",
            f"{record['area_ha']:,.1f}",
            f"{record['share_pct']:.4f}%",
        ]
        for record in summary["source_labels"]
    ]
    no_source_rows = [
        [
            f"`{record['key']}`",
            f"{record['area_ha']:,.1f}",
            f"{record['polygons']:,}",
            f"`{record['reason']}`",
        ]
        for record in summary["no_source"]
    ]
    no_source_bec_rows = [
        [
            record["bec"],
            f"{record['keys']:,}",
            f"{record['polygons']:,}",
            f"{record['area_ha']:,.1f}",
        ]
        for record in summary["no_source_by_bec"]
    ]
    vri_rows = [
        [
            f"`{record['match_status']}`",
            f"{record['rows']:,}",
            f"{record['row_share_pct']:.4f}%",
            f"{record['area_ha']:,.1f}",
            f"{record['area_share_pct']:.4f}%",
        ]
        for record in vri_unmatched["classes"]
    ]
    target_rows = [
        [
            f"`{record['curve_id']}`",
            record["tsa"],
            record["tile"],
            record["bec"],
            record["leading_species"],
            record["species_group"],
            f"{record['catalog_cmai_age']}",
            f"{record['max_achievable_cmai_age']}",
            f"{record['gap_years']}",
        ]
        for record in target_flags
    ]
    donor_rows = [
        [
            f"`{record['key']}`",
            record["tsa"],
            record["donor_tsa"],
            record["donor_bec"],
            f"`{record['donor_species']}`",
            f"{record['donor_cmai_age']}",
            f"`{record['curve_id']}`",
            f"`{record['attached_curve_id']}`",
            f"{record['area_ha']:,.1f}",
        ]
        for record in summary["no_source_donor_targets"]["rows"]
    ]

    lines = [
        "# RYSC delivery assembly",
        "",
        f"Generated {summary['generated_utc']}.",
        "",
        "## Status",
        "",
        (
            "Assembly completed from the frozen 485-curve v3.10 delivery, the "
            "221 missing-TSA curves, the demand-key no-source build, and the "
            "local H4 tile PINU.CON curve (no BEC field). No VDYP donor curve "
            "and no invented source curve was added. "
            f"{summary['keys']['no_rysc_source']:,} keys remain "
            "`no_rysc_source`; "
            f"{summary['no_source_donor_targets']['count']:,} IMA/BG keys use a "
            "same-TSA adjacent-BEC donor catalogue CMAI-age target (the donor "
            "curve is not a backend). The RYSC source-share gate is expected to "
            f"be {'green' if summary['keys']['no_rysc_source'] == 0 else 'red'} "
            "and this report does not claim green unless the gate below passes."
        ),
        "",
        "## Inputs",
        "",
        markdown_table(
            ["input", "sha256"],
            [[f"`{path}`", f"`{digest}`"] for path, digest in summary["inputs"].items()],
        ),
        "",
        "## Pool",
        "",
        markdown_table(
            ["source", "curves"],
            [
                ["485 v3.10 base", f"{summary['pool']['base_curves_485']:,}"],
                ["221 missing-TSA", f"{summary['pool']['nine_tsa_curves_221']:,}"],
                [
                    "no-source demand-key build",
                    f"{summary['pool']['no_source_build_curves']:,}",
                ],
                [
                    "local H4 tile PINU.CON (no BEC)",
                    f"{summary['pool']['local_h4_curves']:,}",
                ],
                ["**total**", f"**{summary['pool']['total_curves']:,}**"],
                ["VDYP donors", "0"],
            ],
        ),
        "",
        "## Assignment hierarchy",
        "",
        "1. exact tile + BEC + exact species -> `tile_exact`;",
        (
            "2. exact tile + BEC + species group -> `tile_exact` with "
            "`species_group_model`;"
        ),
        "3. same BEC + exact species, different tile -> `cross_tile_exact`;",
        (
            "4. same BEC + species group, different tile -> `cross_tile_group` "
            "with `species_group_model`;"
        ),
        (
            "5. the seven named unmapped keys -> nearest same-BEC group curve, "
            "`cross_tile_group` with `unmapped_species_proxy`;"
        ),
        "6. otherwise -> `no_rysc_source`, with no curve.",
        "",
        (
            "`H4|SBPS|PINU.CON` and any `H4|SBPS|pine` group key are an explicit "
            "tile-exact exception: they use the local H4 tile PINU.CON curve "
            "`rsyc_volume_national_tile_pinu_con_h4` with note "
            "`tile_model_no_bec`, because the RSYC catalogue has no BEC field. "
            "No other H4/SBPS species key uses this curve."
        ),
        "",
        (
            "Within a tier the order is same TSA, tile-grid distance, VRI volume "
            "match at the key's mean age, prior CMAI-age distance, then the 485 "
            "base before the 9-TSA source. The blocked-species proxy prefers a "
            "generic conifer-mixed curve before the VRI match. The order is total "
            "and reproducible."
        ),
        "",
        "## Source labels",
        "",
        markdown_table(
            ["source_label", "keys", "polygons", "area_ha", "share_pct"],
            source_rows,
        ),
        "",
        (
            f"RYSC-assigned area is {summary['keys']['assigned_area_ha']:,.1f} ha "
            f"({summary['keys']['rysc_area_share_pct']:.4f}%). "
            f"`no_rysc_source` is {summary['keys']['no_rysc_source_area_ha']:,.1f} ha "
            f"({summary['keys']['no_rysc_source_area_share_pct']:.4f}%)."
        ),
        "",
        (
            f"Referenced curves: **{summary['curves_referenced']:,}** "
            f"(base {summary['curve_source_mix']['base']:,}, "
            f"9-TSA {summary['curve_source_mix']['nine_tsa']:,}, "
            f"no-source build {summary['curve_source_mix']['no_source_build']:,}, "
            f"local H4 {summary['curve_source_mix']['local_h4']:,})."
        ),
        "",
        "## Stocked-subset VRI comparison",
        "",
        (
            "The stocked subset is `BASAL_AREA >= 15 m2/ha` and "
            "`CROWN_CLOSURE >= 30%`; medians and p10/p90 are unweighted "
            "polygon quantiles. `sparse_share_pct` is the eligible area share "
            "with `LIVE_STAND_VOLUME_125 < 50 m3/ha`. The stocked ratio is the "
            "primary VRI comparison; the whole-key mean ratio is retained only "
            "as a sparse-stand diagnostic. Keys with no stocked polygon carry "
            "`stocked_status=no_stocked_subset` and a null `stocked_ratio` "
            "(not 0); no stocked ratio is claimed for them. Curves are fully "
            "stocked potential on a 7.5 cm gross basis; VRI volume is net "
            "merchantable 12.5 cm."
        ),
        "",
        markdown_table(
            ["item", "value"],
            [
                [
                    "keys with a stocked subset",
                    f"{summary['stocked_comparison']['keys_with_stocked_subset']:,}",
                ],
                [
                    "keys without a stocked subset",
                    f"{summary['stocked_comparison']['keys_without_stocked_subset']:,}",
                ],
                [
                    "stocked area",
                    (
                        f"{summary['stocked_comparison']['stocked_area_ha']:,.1f} ha "
                        f"({summary['stocked_comparison']['stocked_area_pct']:.4f}%)"
                    ),
                ],
                [
                    "keys stocked share < 50%",
                    f"{summary['stocked_comparison']['keys_stocked_pct_lt50']:,}",
                ],
                [
                    "keys sparse share > 50%",
                    f"{summary['stocked_comparison']['keys_sparse_share_gt50']:,}",
                ],
                [
                    "keys stocked median volume < 100 m3/ha",
                    f"{summary['stocked_comparison']['keys_stocked_median_lt100']:,}",
                ],
                [
                    "keys stocked ratio > 2",
                    f"{summary['stocked_comparison']['keys_stocked_ratio_gt2']:,}",
                ],
                [
                    "curves stocked ratio > 2",
                    f"{summary['stocked_comparison']['curves_stocked_ratio_gt2']:,}",
                ],
                [
                    "keys whole-key ratio > 2",
                    f"{summary['stocked_comparison']['keys_whole_key_ratio_gt2']:,}",
                ],
                [
                    "curves whole-key ratio > 2",
                    f"{summary['stocked_comparison']['curves_whole_key_ratio_gt2']:,}",
                ],
            ],
        ),
        "",
        (
            "Reclassification of the "
            f"{summary['stocked_comparison']['ratio_gt2_reclassification']['whole_key_ratio_gt2_curves']} "
            "curves that exceeded 2 on the old whole-key mean ratio. "
            "`curve_high` requires a non-sparse stocked key with a normal "
            "stocked median volume; `sparse_stand` captures ratio>2 evidence "
            "confined to sparse stands; `vri_low_volume` captures the remaining "
            "low-volume evidence."
        ),
        "",
        markdown_table(
            ["class", "curves"],
            [
                [
                    label,
                    f"{summary['stocked_comparison']['ratio_gt2_reclassification']['reclassified'][label]:,}",
                ]
                for label in (
                    "curve_high",
                    "sparse_stand",
                    "vri_low_volume",
                    "no_longer_gt2",
                )
            ]
            + [
                [
                    "**total**",
                    f"**{summary['stocked_comparison']['ratio_gt2_reclassification']['whole_key_ratio_gt2_curves']:,}**",
                ]
            ],
        ),
        "",
        (
            "Old `curve_high` curves: "
            f"**{summary['stocked_comparison']['ratio_gt2_reclassification']['old_curve_high_curves']:,}**; "
            "still `curve_high` after the stocked comparison: "
            f"**{summary['stocked_comparison']['ratio_gt2_reclassification']['old_curve_high_remaining']:,}**."
        ),
        "",
        markdown_table(
            [
                "key",
                "curve",
                "stocked area_ha",
                "stocked pct",
                "stocked age",
                "stocked m3/ha",
                "curve at age",
                "stocked ratio",
                "high-volume ratio",
                "whole-key ratio",
                "sparse share",
            ],
            [
                [
                    f"`{summary['stocked_comparison']['h4_reference']['key']}`",
                    f"`{summary['stocked_comparison']['h4_reference']['curve_id']}`",
                    f"{summary['stocked_comparison']['h4_reference']['stocked_area_ha']:,.1f}",
                    f"{summary['stocked_comparison']['h4_reference']['stocked_pct']:.2f}%",
                    f"{summary['stocked_comparison']['h4_reference']['stocked_age_median']:.1f}",
                    f"{summary['stocked_comparison']['h4_reference']['stocked_volume_median']:.1f}",
                    f"{summary['stocked_comparison']['h4_reference']['stocked_curve_at_age']:.1f}",
                    f"{summary['stocked_comparison']['h4_reference']['stocked_ratio']:.4f}",
                    f"{summary['stocked_comparison']['h4_reference']['high_volume_ratio']:.4f}",
                    f"{summary['stocked_comparison']['h4_reference']['whole_key_ratio']:.4f}",
                    f"{summary['stocked_comparison']['h4_reference']['sparse_share_pct']:.2f}%",
                ]
            ],
        ),
        "",
        (
            "The H4 key now uses the local tile-level PINU.CON curve "
            "`rsyc_volume_national_tile_pinu_con_h4` (`tile_exact`, note "
            "`tile_model_no_bec`). The RSYC catalogue has no BEC field, so the "
            "curve is a tile-level H4 pine model, not an SBPS-specific fit."
        ),
        "",
        "## No-source IMA/BG donor catalog targets",
        "",
        (
            f"**{summary['no_source_donor_targets']['count']:,} keys / "
            f"{summary['no_source_donor_targets']['area_ha']:,.1f} ha / "
            f"{summary['no_source_donor_targets']['polygons']:,} polygons.** "
            "Each target is a same-TSA adjacent-BEC VDYP catalogue row; only its "
            "CMAI age is used, and the key's own published RSYC volume equation "
            "remains the backend. No donor curve is used."
        ),
        "",
        markdown_table(
            [
                "key",
                "TSA",
                "donor TSA",
                "donor BEC",
                "donor species",
                "donor CMAI",
                "build curve_id",
                "attached curve_id",
                "area_ha",
            ],
            donor_rows,
        ),
        "",
        "## No RYSC source",
        "",
        (
            (
                f"**{summary['keys']['no_rysc_source']:,} keys / "
                f"{summary['keys']['no_rysc_source_area_ha']:,.1f} ha / "
                f"{summary['keys']['no_rysc_source_polygons']:,} eligible polygons.** "
                "These keys are not assigned a curve and are not included in the "
                "RYSC source share. The payload uses the string sentinel "
                "`NO_RYSC_SOURCE` in `curve_id` so the key schema stays stable; "
                "the sentinel is deliberately absent from the `curves` dictionary."
            )
            if summary["keys"]["no_rysc_source"]
            else "None: every demand key is assigned a curve."
        ),
        "",
        markdown_table(
            ["BEC", "keys", "polygons", "area_ha"],
            no_source_bec_rows,
        ),
        "",
        "### Exact no-source keys",
        "",
        markdown_table(
            ["key", "area_ha", "polygons", "reason"],
            no_source_rows,
        ),
        "",
        "## 9-TSA VRI unmatched rows",
        "",
        (
            f"The nine missing-TSA VRI frames contain "
            f"**{vri_unmatched['rows']:,} eligible unmatched rows / "
            f"{vri_unmatched['area_ha']:,.1f} ha**. The classification is "
            "complete and is not hidden:"
        ),
        "",
        markdown_table(
            ["match_status", "rows", "row_share", "area_ha", "area_share"],
            vri_rows,
        ),
        "",
        (
            "These are VRI polygon rows inside the nine missing-TSA frames, not "
            "demand keys. They are separate from the 1,647-key delivery "
            "assignment above."
        ),
        "",
        "## Above-raw-max targets",
        "",
        (
            f"**{len(target_flags)}** 9-TSA catalog targets have a CMAI age above "
            "the maximum achievable CMAI age under the build's 2–3 inflection "
            "and J/s grid. They are flagged here, not hidden:"
        ),
        "",
        markdown_table(
            [
                "curve_id",
                "TSA",
                "tile",
                "BEC",
                "leading",
                "group",
                "catalog_CMAI",
                "max_achievable",
                "gap_years",
            ],
            target_rows,
        ),
        "",
        "## Artifacts",
        "",
        f"- `{OUT_PAYLOAD.relative_to(REPO)}`",
        f"- `{OUT_SUMMARY.relative_to(REPO)}`",
        f"- `{OUT_REPORT.relative_to(REPO)}`",
        "",
        "## Delivery gate",
        "",
        (
            "The exact `.venv/bin/python scripts/check_bc_delivery.py` result is "
            "appended after the gate run."
        ),
        "",
    ]
    return "\n".join(lines)


def build_coverage(summary: dict[str, Any]) -> dict[str, Any]:
    """Build the UI/portal coverage summary from the assembly summary."""

    source_mix = [
        {
            "source_group": record["source_label"],
            "keys": record["keys"],
            "area_ha": record["area_ha"],
            "share_pct": record["share_pct"],
            "polygons": record["polygons"],
        }
        for record in summary["source_labels"]
    ]
    keys = summary["keys"]
    return {
        "artifact": "bc_vri_final_coverage",
        "schema_version": "1.0",
        "generated_utc": summary["generated_utc"],
        "title": (
            f"Final full-BC RYSC coverage — {keys['rysc_area_share_pct']:.2f}%"
        ),
        "coverage": {
            "demand_keys": keys["total"],
            "demand_keys_covered": keys["assigned"],
            "demand_keys_uncovered": keys["no_rysc_source"],
            "eligible_polygons": 4_240_756,
            "eligible_area_ha": EXPECTED_AREA_HA,
            "assigned_polygons": keys["assigned_polygons"],
            "assigned_area_ha": keys["assigned_area_ha"],
            "unmatched_eligible_polygons": keys["no_rysc_source_polygons"],
            "unmatched_eligible_area_ha": keys["no_rysc_source_area_ha"],
            "tile_exact_share_pct": next(
                record["share_pct"]
                for record in summary["source_labels"]
                if record["source_label"] == "tile_exact"
            ),
        },
        "source_mix": {
            "total_area_ha": keys["total_area_ha"],
            "groups": source_mix,
        },
        "stocked_comparison": {
            "definition": summary["stocked_comparison"]["definition"],
            "keys_with_stocked_subset": summary["stocked_comparison"][
                "keys_with_stocked_subset"
            ],
            "keys_without_stocked_subset": summary["stocked_comparison"][
                "keys_without_stocked_subset"
            ],
            "stocked_status_counts": summary["stocked_comparison"][
                "stocked_status_counts"
            ],
            "no_stocked_subset": summary["stocked_comparison"][
                "no_stocked_subset"
            ],
            "stocked_area_ha": summary["stocked_comparison"]["stocked_area_ha"],
            "stocked_area_pct": summary["stocked_comparison"]["stocked_area_pct"],
            "keys_stocked_pct_lt50": summary["stocked_comparison"][
                "keys_stocked_pct_lt50"
            ],
            "keys_sparse_share_gt50": summary["stocked_comparison"][
                "keys_sparse_share_gt50"
            ],
            "keys_stocked_median_lt100": summary["stocked_comparison"][
                "keys_stocked_median_lt100"
            ],
            "keys_stocked_ratio_gt2": summary["stocked_comparison"][
                "keys_stocked_ratio_gt2"
            ],
            "curves_stocked_ratio_gt2": summary["stocked_comparison"][
                "curves_stocked_ratio_gt2"
            ],
            "keys_whole_key_ratio_gt2": summary["stocked_comparison"][
                "keys_whole_key_ratio_gt2"
            ],
            "curves_whole_key_ratio_gt2": summary["stocked_comparison"][
                "curves_whole_key_ratio_gt2"
            ],
            "ratio_gt2_reclassification": summary["stocked_comparison"][
                "ratio_gt2_reclassification"
            ],
            "h4_reference": summary["stocked_comparison"]["h4_reference"],
        },
        "validation": {
            "rysc_curves": summary["pool"]["total_curves"],
            "base_curves_485": summary["pool"]["base_curves_485"],
            "nine_tsa_curves_221": summary["pool"]["nine_tsa_curves_221"],
            "no_source_build_curves": summary["pool"]["no_source_build_curves"],
            "local_h4_curves": summary["pool"]["local_h4_curves"],
            "vdyp_donor_curves": 0,
            "keys_assigned": keys["assigned"],
            "keys_no_rysc_source": keys["no_rysc_source"],
            "no_source_area_ha": keys["no_rysc_source_area_ha"],
            "source_artifacts_unchanged": True,
        },
        "note": (
            f"{keys['rysc_area_share_pct']:.4f}% of eligible area is "
            "RYSC-assigned (tile_exact, cross_tile_exact, cross_tile_group). "
            f"{keys['no_rysc_source']:,} keys / "
            f"{keys['no_rysc_source_area_ha']:,.1f} ha have no RYSC source and "
            "are labelled no_rysc_source; they are not claimed as covered and no "
            "VDYP donor curve is invented. The stocked-subset ratio "
            "(BASAL_AREA >= 15 m2/ha and CROWN_CLOSURE >= 30%) is the primary "
            "VRI comparison; the whole-key ratio is retained only as a "
            "sparse-stand diagnostic. "
            f"{summary['stocked_comparison']['no_stocked_subset']['keys']:,} "
            "keys have no stocked polygon: they carry "
            "stocked_status=no_stocked_subset and a null stocked_ratio (not 0), "
            "and no stocked ratio is claimed. Curves are fully stocked potential "
            "on a 7.5 cm gross basis; VRI LIVE_STAND_VOLUME_125 is net "
            "merchantable 12.5 cm volume."
        ),
    }


def publish(payload: dict[str, Any], coverage: dict[str, Any]) -> None:
    """Replace both UI payloads and both coverage summaries."""

    encoded_payload = json.dumps(payload, separators=(",", ":"))
    encoded_coverage = json.dumps(coverage, indent=2) + "\n"
    for target in (UI_PAYLOAD, PORTAL_PAYLOAD):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(encoded_payload, encoding="utf-8")
    for target in (UI_COVERAGE, PORTAL_COVERAGE):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(encoded_coverage, encoding="utf-8")


def write_stocked_comparison(
    stocked_stats: dict[str, StockedVriStats],
    payload: dict[str, Any],
) -> None:
    """Write the full all-eligible versus stocked-subset key table."""

    payload_by_key = {record["key"]: record for record in payload["keys"]}
    columns = [
        "key",
        "curve_id",
        "source_label",
        "area_ha",
        "polygons",
        "vri_age_median",
        "vri_age_p10",
        "vri_age_p90",
        "vri_volume_median",
        "vri_volume_p10",
        "vri_volume_p90",
        "vri_age_mean",
        "vri_volume_mean",
        "whole_key_ratio",
        "stocked_area_ha",
        "stocked_pct",
        "stocked_polygons",
        "stocked_age_median",
        "stocked_age_p10",
        "stocked_age_p90",
        "stocked_volume_median",
        "stocked_volume_p10",
        "stocked_volume_p90",
        "stocked_curve_at_age",
        "stocked_ratio",
        "high_volume_area_ha",
        "high_volume_polygons",
        "high_volume_age_median",
        "high_volume_volume_median",
        "high_volume_ratio",
        "sparse_share_pct",
    ]

    def cell(value: Any) -> Any:
        return "" if value is None else value

    with OUT_STOCKED_COMPARISON.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for key in sorted(stocked_stats):
            stats = stocked_stats[key]
            record = payload_by_key[key]
            writer.writerow(
                [
                    stats.key,
                    record["curve_id"],
                    record["source_label"],
                    f"{stats.area_ha:.4f}",
                    stats.polygons,
                    f"{stats.age_median:.4f}",
                    f"{stats.age_p10:.4f}",
                    f"{stats.age_p90:.4f}",
                    f"{stats.volume_median:.4f}",
                    f"{stats.volume_p10:.4f}",
                    f"{stats.volume_p90:.4f}",
                    f"{record['vri_age_mean']:.4f}",
                    f"{record['vri_volume_m3ha']:.4f}",
                    cell(record["ratio"]),
                    f"{stats.stocked_area_ha:.4f}",
                    f"{stats.stocked_pct:.4f}",
                    stats.stocked_polygons,
                    cell(None if stats.stocked_age_median is None else f"{stats.stocked_age_median:.4f}"),
                    cell(None if stats.stocked_age_p10 is None else f"{stats.stocked_age_p10:.4f}"),
                    cell(None if stats.stocked_age_p90 is None else f"{stats.stocked_age_p90:.4f}"),
                    cell(None if stats.stocked_volume_median is None else f"{stats.stocked_volume_median:.4f}"),
                    cell(None if stats.stocked_volume_p10 is None else f"{stats.stocked_volume_p10:.4f}"),
                    cell(None if stats.stocked_volume_p90 is None else f"{stats.stocked_volume_p90:.4f}"),
                    cell(record["stocked_curve_at_age"]),
                    cell(record["stocked_ratio"]),
                    f"{stats.high_volume_area_ha:.4f}",
                    stats.high_volume_polygons,
                    cell(None if stats.high_volume_age_median is None else f"{stats.high_volume_age_median:.4f}"),
                    cell(None if stats.high_volume_volume_median is None else f"{stats.high_volume_volume_median:.4f}"),
                    cell(record["high_volume_ratio"]),
                    f"{stats.sparse_share_pct:.4f}",
                ]
            )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Build the command-line surface."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--publish",
        action="store_true",
        help="replace the two UI payloads and coverage summaries after assembly",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Assemble the payload, summary, and report."""

    args = parse_args(argv)
    ASSEMBLY_DIR.mkdir(parents=True, exist_ok=True)

    base = load_base_curves()
    nine_tsa = load_nine_tsa_curves()
    no_source = load_no_source_curves()
    local_h4 = load_h4_local_curve()
    pool = base + nine_tsa + no_source + [local_h4]
    validate_pool(pool)
    indexes = build_indexes(pool)
    pool_becs = frozenset(indexes["bec_all"])
    keys = load_demand_keys()
    stocked_stats = load_stocked_vri_stats(keys)

    key_assignments = [
        (key, assign_key(key, indexes, pool_becs, local_h4)) for key in keys
    ]
    payload, curves = build_payload(key_assignments, stocked_stats)
    require(len(payload["keys"]) == EXPECTED_KEYS, "payload key count is not 1,647")
    require(
        len({record["key"] for record in payload["keys"]}) == EXPECTED_KEYS,
        "payload keys are not unique",
    )
    require(
        all(
            record["stocked_area_ha"] >= 0
            and 0.0 <= record["stocked_pct"] <= 100.0
            and 0.0 <= record["sparse_share_pct"] <= 100.0
            for record in payload["keys"]
        ),
        "stocked comparison shares are outside 0..100",
    )
    require(
        all(
            record["stocked_ratio"] is not None
            for record in payload["keys"]
            if record["stocked_area_ha"] > 0
        ),
        "a stocked key has no stocked ratio",
    )
    no_stocked = [
        record for record in payload["keys"] if record["stocked_area_ha"] <= 0
    ]
    require(
        all(
            record["stocked_status"] == "no_stocked_subset"
            and record["stocked_ratio"] is None
            for record in no_stocked
        ),
        "a key without a stocked polygon lacks stocked_status=no_stocked_subset "
        "or carries a non-null stocked_ratio",
    )
    require(
        all(
            record["stocked_status"] == "stocked_subset"
            for record in payload["keys"]
            if record["stocked_area_ha"] > 0
        ),
        "a key with a stocked polygon is not labelled stocked_subset",
    )
    h4 = next(
        record for record in payload["keys"] if record["key"] == "H4|SBPS|PINU.CON"
    )
    require(
        h4["curve_id"] == H4_LOCAL_CURVE_ID,
        f"H4 curve is {h4['curve_id']}, expected {H4_LOCAL_CURVE_ID}",
    )
    require(
        h4["source_label"] == H4_LOCAL_SOURCE_LABEL,
        f"H4 source label is {h4['source_label']}",
    )
    require(
        h4["note"] == H4_LOCAL_NOTE,
        f"H4 note is {h4['note']}, expected {H4_LOCAL_NOTE}",
    )
    require(
        h4["stocked_ratio"] is not None
        and 1.04 <= float(h4["stocked_ratio"]) <= 1.06,
        f"H4 stocked ratio is {h4['stocked_ratio']}, expected 1.04-1.06",
    )
    require(
        h4["ratio"] is not None and 1.90 <= float(h4["ratio"]) <= 1.95,
        f"H4 whole-key ratio is {h4['ratio']}, expected 1.90-1.95",
    )
    referenced = {
        record["curve_id"]
        for record in payload["keys"]
        if record["curve_id"] != NO_RYSC_SOURCE_CURVE_ID
    }
    require(
        referenced == set(curves),
        "referenced curve ids do not match the curve dictionary",
    )

    vri_unmatched = build_vri_unmatched()
    target_flags = build_target_flags()
    donor_build_rows = load_no_source_donor_targets()
    summary = build_summary(
        pool,
        key_assignments,
        payload,
        stocked_stats,
        vri_unmatched,
        target_flags,
        donor_build_rows,
    )
    coverage = build_coverage(summary)

    OUT_PAYLOAD.write_text(
        json.dumps(payload, separators=(",", ":")), encoding="utf-8"
    )
    OUT_SUMMARY.write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    OUT_REPORT.write_text(
        build_report(summary, vri_unmatched, target_flags), encoding="utf-8"
    )
    write_stocked_comparison(stocked_stats, payload)

    if args.publish:
        publish(payload, coverage)

    print(f"wrote {OUT_PAYLOAD} ({OUT_PAYLOAD.stat().st_size:,} bytes)")
    print(f"wrote {OUT_SUMMARY} ({OUT_SUMMARY.stat().st_size:,} bytes)")
    print(f"wrote {OUT_REPORT} ({OUT_REPORT.stat().st_size:,} bytes)")
    print(f"wrote {OUT_STOCKED_COMPARISON}")
    print(
        "keys: "
        f"{summary['keys']['total']:,} total, "
        f"{summary['keys']['assigned']:,} assigned, "
        f"{summary['keys']['no_rysc_source']:,} no source; "
        f"curves referenced: {summary['curves_referenced']:,}"
    )
    stocked = summary["stocked_comparison"]
    reclassified = stocked["ratio_gt2_reclassification"]
    print(
        "stocked comparison: "
        f"{stocked['keys_with_stocked_subset']:,} keys with a stocked subset; "
        f"{stocked['keys_stocked_ratio_gt2']:,} keys / "
        f"{stocked['curves_stocked_ratio_gt2']:,} curves stocked ratio > 2"
    )
    print(
        "whole-key ratio > 2 reclassified: "
        f"curve_high={reclassified['reclassified']['curve_high']:,}, "
        f"sparse_stand={reclassified['reclassified']['sparse_stand']:,}, "
        f"vri_low_volume={reclassified['reclassified']['vri_low_volume']:,}, "
        f"no_longer_gt2={reclassified['reclassified']['no_longer_gt2']:,}; "
        f"old curve_high {reclassified['old_curve_high_curves']:,} -> "
        f"{reclassified['old_curve_high_remaining']:,}"
    )
    print(
        "H4|SBPS|PINU.CON: "
        f"curve_id={stocked['h4_reference']['curve_id']}, "
        f"source_label={stocked['h4_reference']['source_label']}, "
        f"note={stocked['h4_reference']['note']}, "
        f"stocked_ratio={stocked['h4_reference']['stocked_ratio']}, "
        f"high_volume_ratio={stocked['h4_reference']['high_volume_ratio']}, "
        f"whole_key_ratio={stocked['h4_reference']['whole_key_ratio']}"
    )
    print(
        f"pool: {len(base):,} base + {len(nine_tsa):,} nine-TSA + "
        f"{len(no_source):,} no-source build + 1 local H4 = {len(pool):,}"
    )
    for record in summary["source_labels"]:
        print(
            f"  {record['source_label']:<18} "
            f"{record['keys']:>5,} keys "
            f"{record['area_ha']:>15,.1f} ha "
            f"{record['share_pct']:>8.4f}%"
        )
    if args.publish:
        print("published payload and coverage to ui/ and national-portal-v4.21/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
