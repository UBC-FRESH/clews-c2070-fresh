#!/usr/bin/env python3
"""Build the 190 RYSC no-source demand keys from the published RSYC catalogue.

Scope
-----
Every key in ``assembly_summary.json`` labelled ``no_rysc_source``.  For each
key:

* select one published RSYC **volume** equation by the 485 cascade:
  tile -> tile_region -> ecodistrict -> ecoregion -> ecoprovince -> ecozone,
  with exact species before species group before lifeform, and the tile
  generic/coniferous/broadleaf backstop for unmapped species;
* set the CMAI-age target from ``catalog.csv``:
  same TSA/BEC/species -> same TSA/BEC group -> nearest TSA/BEC row
  (``donor_catalog_target``) -> raw RSYC CMAI age when it is at least 20,
  otherwise ``no_rsyc_target``;
* apply the v3.10/485 front, J and s construction and the four hard checks:
  raw RSYC backend exact at and after J, analytic C2 at J, 2-3 total
  inflections, and CMAI age not 2/20/24.

No VDYP curve is used as a backend.  No VDYP donor curve is used.  A VDYP
catalogue CMAI age is used only as a scalar target and is labelled
``donor_catalog_target`` when it comes from another species or TSA.

Outputs
-------
``tmp/bc_all/vri_full_join/assembly/no_source_build.json``
``tmp/bc_all/vri_full_join/assembly/no_source_build_report.md``
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parents[1]
ASSEMBLY_DIR = REPO / "tmp/bc_all/vri_full_join/assembly"
SUMMARY_PATH = ASSEMBLY_DIR / "assembly_summary.json"
NO_SOURCE_JSON = ASSEMBLY_DIR / "no_source_build.json"
NO_SOURCE_KEYS = ASSEMBLY_DIR / "no_source_keys.csv"
NO_SOURCE_DONOR_KEYS = ASSEMBLY_DIR / "no_source_donor_keys.csv"
NO_SOURCE_REPORT = ASSEMBLY_DIR / "no_source_build_report.md"
COVERAGE_KEYS = REPO / "tmp/bc_all/vri_full_join/coverage_keys/coverage_keys.csv"
CATALOG = REPO / "tmp/bc_all/vdyp_tsa37/catalog.csv"
PILOT_PATH = REPO / "tmp/bc_all/vri_full_join/rsyc_full/pilot/10_pilot_rsyc.py"
MISSING_PATH = REPO / "tmp/bc_all/vri_full_join/missing_tsas/10_build_missing_tsas.py"
JOIN_LIB_DIR = REPO / "tmp/bc_all/vri_full_join"
AGES = np.arange(1, 201, dtype=float)
UID_BASE = 9_000_000
IMA_BG_BECS = frozenset({"IMA", "BG"})
# Same-TSA donor BEC preference for the alpine and bunchgrass keys.  The first
# zone present in the donor TSA wins; the ladder below breaks ties when none of
# the preferred zones has a catalogue row.
DONOR_BEC_PREFERENCE: dict[str, tuple[str, ...]] = {
    "IMA": ("ESSF", "MH", "BWBS", "SBS"),
    "BG": ("BWBS", "SBS"),
}
BEC_ZONE_LADDER = (
    "IMA",
    "CMA",
    "ESSF",
    "MH",
    "MS",
    "BWBS",
    "SWB",
    "SBS",
    "SBPS",
    "ICH",
    "IDF",
    "PP",
    "BG",
    "CWH",
    "CDF",
)
BEC_ZONE_RANK = {zone: position for position, zone in enumerate(BEC_ZONE_LADDER)}
# Within the chosen donor BEC, try exact species, then the key's species group,
# then the nearest group in this ecological order.
GROUP_NEAREST_ORDER: dict[str, tuple[str, ...]] = {
    "fir": ("fir", "conifer_mixed", "spruce", "pine", "larch", "deciduous"),
    "spruce": ("spruce", "pine", "fir", "conifer_mixed", "larch", "deciduous"),
    "pine": ("pine", "conifer_mixed", "larch", "spruce", "fir", "deciduous"),
    "larch": ("larch", "pine", "conifer_mixed", "spruce", "fir", "deciduous"),
    "conifer_mixed": (
        "conifer_mixed",
        "fir",
        "spruce",
        "pine",
        "larch",
        "deciduous",
    ),
    "deciduous": (
        "deciduous",
        "conifer_mixed",
        "pine",
        "larch",
        "spruce",
        "fir",
    ),
    "unmapped": (
        "conifer_mixed",
        "pine",
        "spruce",
        "fir",
        "larch",
        "deciduous",
    ),
}
sys.path.insert(0, str(JOIN_LIB_DIR))


def require(condition: bool, message: str) -> None:
    """Fail loudly instead of carrying an invalid state forward."""

    if not condition:
        raise RuntimeError(message)


def utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 form."""

    return datetime.now(UTC).isoformat()


def sha256(path: Path) -> str:
    """Return the SHA-256 digest of one input artifact."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: object) -> None:
    """Write a JSON file with stable indentation."""

    path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")


def load_module(name: str, path: Path):
    """Import a sibling build module from its path."""

    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    """Render a compact GitHub-flavoured Markdown table."""

    lines = [
        "| " + " | ".join(str(value) for value in headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


@dataclass(frozen=True)
class Target:
    """Resolved CMAI-age target for one demand key."""

    source: str
    age: int | None
    rows: pd.DataFrame
    donor_tsa: str = ""
    note: str = ""
    donor_bec: str = ""
    donor_species: str = ""
    donor_cmai_age: int | None = None
    donor_au_id: int | None = None
    match_level: str = ""


KEY_COLUMNS = [
    "key",
    "tile",
    "bec",
    "species",
    "species_group",
    "species_key_kind",
    "tsa",
    "area_ha",
    "polygons",
    "raw_species_codes",
]


def load_demand_keys(pilot) -> pd.DataFrame:
    """Load the frozen 190 no-source keys with their TSA and species metadata.

    The first run reads the keys from ``assembly_summary.json`` and freezes
    them to ``no_source_keys.csv``.  Later runs read the frozen list, so the
    build stays reproducible after the assembly summary no longer contains the
    keys it has already resolved.
    """

    if NO_SOURCE_KEYS.is_file():
        keys = pd.read_csv(
            NO_SOURCE_KEYS, dtype={"tile": str, "tsa": str}
        )
        require(len(keys) == 190, f"frozen key list has {len(keys)} rows")
    else:
        summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
        no_source = pd.DataFrame(summary["no_source"])
        require(
            len(no_source) == 190,
            f"assembly no_source has {len(no_source)} keys",
        )
        no_source = no_source.drop(columns=["species_group"])

        coverage = pd.read_csv(
            COVERAGE_KEYS, dtype={"tile": str, "tsa": str}
        )
        coverage["tsa"] = coverage["tsa"].astype(str).str.zfill(2)
        columns = [
            "tile",
            "bec_zone",
            "species_key",
            "tsa",
            "species_key_kind",
            "species_group",
            "raw_species_codes",
        ]
        keys = no_source.merge(
            coverage[columns],
            left_on=["tile", "bec", "species"],
            right_on=["tile", "bec_zone", "species_key"],
            how="left",
            validate="one_to_one",
        )
        require(keys["tsa"].notna().all(), "a no-source key has no TSA")
        keys = keys[KEY_COLUMNS].copy()
        keys.to_csv(NO_SOURCE_KEYS, index=False)

    require(
        keys["species_key_kind"].isin(["exact", "group", "unmapped"]).all(),
        "unexpected species key kind",
    )
    require(
        keys["species_group"].isin(set(pilot.LIFE_GROUP) | {"unmapped"}).all(),
        "unexpected species group",
    )
    require(len(keys) == 190, "no-source key list changed the row count")
    return keys.reset_index(drop=True)


def load_catalog(missing) -> pd.DataFrame:
    """Load the VDYP catalogue and attach exact-species and group crosswalks."""

    import join_lib

    catalog = pd.read_csv(CATALOG, dtype={"tsa": str})
    catalog["tsa"] = catalog["tsa"].astype(str).str.zfill(2)
    require(catalog["cmai_age"].notna().all(), "a catalog row has no cmai_age")
    require(catalog["bec_zone"].notna().all(), "a catalog row has no BEC zone")

    exact = dict(join_lib.EXACT_BY_CODE)
    exact.update(missing.EXACT_RSYC)
    catalog["exact_species"] = catalog["leading_species"].map(exact)
    catalog["species_group"] = catalog["leading_species"].map(join_lib.GROUP_BY_CODE)
    require(
        catalog["species_group"].notna().all(),
        "a catalog leading species has no group",
    )
    return catalog


def load_tsa_centroids() -> dict[str, tuple[float, float]]:
    """Return one representative point per TSA in BC Albers (EPSG:3005)."""

    import join_lib

    boundaries = join_lib.load_tsa_boundaries().to_crs("EPSG:3005")
    points = boundaries.geometry.representative_point()
    return {
        str(tsa).zfill(2): (float(point.x), float(point.y))
        for tsa, point in zip(boundaries["tsa"], points)
    }


def nearest_tsa(
    tsa: str, candidates: list[str], centroids: dict[str, tuple[float, float]]
) -> str:
    """Return the nearest candidate TSA to the key's TSA on the BC grid."""

    ordered = sorted(set(candidates))
    require(ordered, "cannot choose a nearest TSA from an empty list")
    if tsa not in centroids:
        return ordered[0]
    x, y = centroids[tsa]
    return min(
        ordered,
        key=lambda candidate: (
            math.hypot(centroids[candidate][0] - x, centroids[candidate][1] - y),
            candidate,
        ),
    )


def resolve_target(
    key: dict,
    raw_cmai_age: int | None,
    catalog: pd.DataFrame,
    centroids: dict[str, tuple[float, float]],
) -> Target:
    """Apply the documented catalogue-target hierarchy for one demand key."""

    same_place = catalog[
        (catalog["tsa"] == key["tsa"]) & (catalog["bec_zone"] == key["bec"])
    ]
    if key["species_key_kind"] == "exact":
        exact_rows = same_place[same_place["exact_species"] == key["species"]]
        if len(exact_rows):
            return Target(
                "same_tsa_bec_species",
                _median_age(exact_rows),
                exact_rows,
                key["tsa"],
                f"TSA {key['tsa']} {key['bec']} exact {key['species']}",
            )

    if key["species_key_kind"] in ("exact", "group"):
        group_rows = same_place[same_place["species_group"] == key["species_group"]]
        if len(group_rows):
            return Target(
                "same_tsa_bec_group",
                _median_age(group_rows),
                group_rows,
                key["tsa"],
                f"TSA {key['tsa']} {key['bec']} group {key['species_group']}",
            )

    if len(same_place):
        return Target(
            "donor_catalog_target",
            _median_age(same_place),
            same_place,
            key["tsa"],
            f"same TSA/BEC donor rows: {_age_list(same_place)}",
        )

    same_bec = catalog[catalog["bec_zone"] == key["bec"]]
    if len(same_bec):
        donor_tsa = nearest_tsa(
            key["tsa"], same_bec["tsa"].unique().tolist(), centroids
        )
        donor_rows = same_bec[same_bec["tsa"] == donor_tsa]
        return Target(
            "donor_catalog_target",
            _median_age(donor_rows),
            donor_rows,
            donor_tsa,
            f"nearest TSA {donor_tsa} same BEC {key['bec']}: {_age_list(donor_rows)}",
        )

    if raw_cmai_age is not None and raw_cmai_age >= 20:
        return Target(
            "raw_rsyc",
            int(raw_cmai_age),
            catalog.iloc[0:0],
            "",
            f"no catalog row for BEC {key['bec']}; raw RSYC CMAI {raw_cmai_age}",
        )
    return Target(
        "no_rsyc_target",
        None,
        catalog.iloc[0:0],
        "",
        (
            f"no catalog row for BEC {key['bec']} and raw RSYC CMAI "
            f"{raw_cmai_age} < 20"
            if raw_cmai_age is not None
            else f"no catalog row for BEC {key['bec']} and no model"
        ),
    )


def _median_age(rows: pd.DataFrame) -> int:
    """Return the rounded median catalog CMAI age of a row set."""

    return round(float(rows["cmai_age"].median()))


def _age_list(rows: pd.DataFrame) -> str:
    """Return the sorted unique catalog CMAI ages of a row set."""

    ages = sorted({int(value) for value in rows["cmai_age"]})
    return "/".join(str(age) for age in ages)


def load_donor_target_keys(keys: pd.DataFrame) -> set[str]:
    """Return the frozen IMA/BG keys that use the donor-catalog target policy.

    The list is frozen on first run from ``assembly_summary.json`` so the build
    stays reproducible after the assembly no longer contains the keys it has
    resolved.  Only keys that are still ``no_rysc_source`` when the list is
    frozen are included; the four IMA spruce keys that the assembly already
    resolves cross-tile keep their existing assignment.
    """

    if NO_SOURCE_DONOR_KEYS.is_file():
        frame = pd.read_csv(
            NO_SOURCE_DONOR_KEYS, dtype={"tile": str, "tsa": str}
        )
        donor_keys = set(frame["key"])
    else:
        summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
        donor_keys = {
            row["key"]
            for row in summary.get("no_source", [])
            if row.get("bec") in IMA_BG_BECS
        }
        require(donor_keys, "assembly summary has no IMA/BG no-source keys")
        keys[keys["key"].isin(donor_keys)].to_csv(
            NO_SOURCE_DONOR_KEYS, index=False
        )

    known = keys.set_index("key")
    missing_keys = sorted(donor_keys - set(known.index))
    require(not missing_keys, f"donor target keys absent from the frozen list: {missing_keys}")
    wrong_bec = sorted(
        key_id
        for key_id in donor_keys
        if known.loc[key_id, "bec"] not in IMA_BG_BECS
    )
    require(not wrong_bec, f"donor target keys are not IMA/BG: {wrong_bec}")
    return donor_keys


def load_tile_centroids() -> dict[str, tuple[float, float]]:
    """Return one representative point per RSYC tile in BC Albers (EPSG:3005)."""

    import join_lib

    tiles = join_lib.load_tiles().to_crs("EPSG:3005")
    points = tiles.geometry.representative_point()
    return {
        str(tile): (float(point.x), float(point.y))
        for tile, point in zip(tiles["TileID"], points)
    }


def donor_tsa_for_key(
    key: dict,
    catalog: pd.DataFrame,
    centroids: dict[str, tuple[float, float]],
    tile_centroids: dict[str, tuple[float, float]],
) -> str:
    """Return the same TSA, or the nearest catalog TSA when the key has none."""

    catalog_tsas = set(catalog["tsa"])
    key_tsa = str(key["tsa"]).zfill(2)
    if key_tsa in catalog_tsas:
        return key_tsa

    tile = str(key["tile"])
    require(tile in tile_centroids, f"no tile centroid for {key['key']}")
    x, y = tile_centroids[tile]
    candidates = [tsa for tsa in catalog_tsas if tsa in centroids]
    require(candidates, "no catalog TSA has a boundary centroid")
    return min(
        candidates,
        key=lambda tsa: (
            math.hypot(centroids[tsa][0] - x, centroids[tsa][1] - y),
            tsa,
        ),
    )


def donor_bec_order(key_bec: str, available: list[str]) -> list[str]:
    """Order the donor TSA's BEC zones by the documented IMA/BG preference."""

    preferred = [
        zone for zone in DONOR_BEC_PREFERENCE[key_bec] if zone in available
    ]
    selected = set(preferred)
    fallback = sorted(
        (zone for zone in available if zone not in selected),
        key=lambda zone: (
            abs(BEC_ZONE_RANK.get(zone, 99) - BEC_ZONE_RANK[key_bec]),
            zone,
        ),
    )
    return preferred + fallback


def select_donor_row(rows: pd.DataFrame) -> dict:
    """Pick the donor row nearest the median CMAI age, ties by catalogue AU id."""

    median_age = float(rows["cmai_age"].median())
    candidates = rows.to_dict(orient="records")
    return min(
        candidates,
        key=lambda row: (
            abs(int(row["cmai_age"]) - median_age),
            int(row["au_id"]),
        ),
    )


def donor_species_rows(key: dict, rows: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Apply exact species -> group -> nearest group inside one donor BEC."""

    if key["species_key_kind"] == "exact":
        exact = rows[rows["exact_species"] == key["species"]]
        if len(exact):
            return exact, "donor_species"

    group = str(key["species_group"])
    grouped = rows[rows["species_group"] == group]
    if len(grouped):
        return grouped, "donor_group"

    for candidate in GROUP_NEAREST_ORDER.get(group, GROUP_NEAREST_ORDER["unmapped"]):
        grouped = rows[rows["species_group"] == candidate]
        if len(grouped):
            return grouped, f"donor_nearest_group:{candidate}"
    return rows.iloc[0:0], "no_donor_match"


def resolve_ima_bg_donor_target(
    key: dict,
    catalog: pd.DataFrame,
    centroids: dict[str, tuple[float, float]],
    tile_centroids: dict[str, tuple[float, float]],
) -> Target:
    """Resolve one IMA/BG key to a same-TSA adjacent-BEC catalogue target.

    The donor curve is never used as a backend: the donor row supplies only the
    scalar CMAI-age target for the key's own published RSYC volume equation.
    """

    donor_tsa = donor_tsa_for_key(key, catalog, centroids, tile_centroids)
    same_tsa = catalog[catalog["tsa"] == donor_tsa]
    zones = sorted(str(zone) for zone in same_tsa["bec_zone"].unique())
    bec_order = donor_bec_order(str(key["bec"]), zones)
    require(bec_order, f"no donor BEC row in TSA {donor_tsa}")

    donor_bec = bec_order[0]
    rows = same_tsa[same_tsa["bec_zone"] == donor_bec]
    matched, match_level = donor_species_rows(key, rows)
    if not len(matched):
        return Target(
            "no_rysc_target",
            None,
            rows.iloc[0:0],
            donor_tsa,
            f"no species or group row in TSA {donor_tsa} {donor_bec}",
            donor_bec=donor_bec,
            match_level=match_level,
        )

    donor = select_donor_row(matched)
    age = int(donor["cmai_age"])
    return Target(
        "donor_catalog_target",
        age,
        matched,
        donor_tsa,
        (
            f"TSA {donor_tsa} adjacent BEC {donor_bec} "
            f"{match_level} {donor['leading_species']} AU {donor['au_id']} "
            f"CMAI {age}; ages {_age_list(matched)}"
        ),
        donor_bec=donor_bec,
        donor_species=str(donor["leading_species"]),
        donor_cmai_age=age,
        donor_au_id=int(donor["au_id"]),
        match_level=match_level,
    )


def match_model(
    key: dict, by_level, tile_eco, pilot
) -> tuple[object | None, str, str]:
    """Apply the 485 RSYC strata/species cascade to one demand key."""

    group = key["species_group"]
    unmapped = key["species_key_kind"] == "unmapped"
    group_species = None if unmapped else pilot.GROUP_SPECIES.get(group)
    lifeform = None if unmapped else pilot.LIFE_GROUP.get(group)
    eco = tile_eco[key["tile"]]
    levels = (
        ("tile", "tile", key["tile"]),
        ("tile_region", "tile_region", key["tile"]),
        ("ecodistrict", "ecodistrict", eco.ecodistrict),
        ("ecoregion", "ecoregion", eco.ecoregion),
        ("ecoprovince", "ecoprovince", eco.ecoprovince),
        ("ecozone", "ecozone", eco.ecozone),
    )

    for level_name, strata_level, strata_id in levels:
        rows = by_level.get(strata_level, {}).get(strata_id, [])
        if not rows:
            continue
        tier = ""
        found = []
        if key["species_key_kind"] == "exact":
            found = [model for model in rows if model.species == key["species"]]
            tier = "species_exact"
        if not found and group_species:
            found = [model for model in rows if model.species in group_species]
            tier = "group_species"
        if not found and lifeform:
            found = [model for model in rows if model.species == lifeform]
            tier = "lifeform"
        if not found and unmapped:
            for species in ("generic", "coniferous", "broadleaf"):
                found = [model for model in rows if model.species == species]
                if found:
                    tier = species
                    break
        if found:
            return _pick(found), f"{level_name}_{tier}", strata_id

    tile_rows = by_level.get("tile", {}).get(key["tile"], [])
    generic = [model for model in tile_rows if model.species == "generic"]
    if generic:
        return _pick(generic), "tile_generic_backstop", key["tile"]
    return None, "no_rsyc_model", ""


def _pick(models: list) -> object:
    """Pick the published model with the most observations, ties by model_id."""

    return min(models, key=lambda model: (-model.n_obs, model.model_id))


def build_all(
    keys: pd.DataFrame,
    catalog: pd.DataFrame,
    models: list,
    by_level: dict,
    tile_eco: dict,
    centroids: dict[str, tuple[float, float]],
    tile_centroids: dict[str, tuple[float, float]],
    donor_keys: set[str],
    pilot,
    missing,
) -> tuple[dict[str, dict], dict[str, dict]]:
    """Build one curve per demand key and return records plus curve payload."""

    records: dict[str, dict] = {}
    curves: dict[str, dict] = {}
    for position, key in enumerate(keys.to_dict(orient="records"), start=1):
        key_id = key["key"]
        model, match_level, strata_id = match_model(key, by_level, tile_eco, pilot)
        base_record: dict[str, object] = {
            "key": key_id,
            "tile": key["tile"],
            "bec": key["bec"],
            "species": key["species"],
            "species_group": key["species_group"],
            "species_key_kind": key["species_key_kind"],
            "tsa": key["tsa"],
            "area_ha": float(key["area_ha"]),
            "polygons": int(key["polygons"]),
            "raw_species_codes": str(key["raw_species_codes"]),
        }
        if model is None:
            records[key_id] = {
                **base_record,
                "status": "no_rsyc_source",
                "failure_reason": "no_rsyc_model",
                "target_source": "no_catalog_no_model",
            }
            continue

        raw = pilot.raw_curve(model)
        raw_mai = raw / AGES
        raw_cmai_age = int(np.argmax(raw_mai)) + 1
        raw_cmai = float(raw_mai[raw_cmai_age - 1])
        if key_id in donor_keys:
            target = resolve_ima_bg_donor_target(
                key, catalog, centroids, tile_centroids
            )
        else:
            target = resolve_target(key, raw_cmai_age, catalog, centroids)
        model_record = {
            "model_id": str(model.model_id),
            "strata_level": str(model.strata_level),
            "strata_id": str(strata_id or model.strata_id),
            "model_species": str(model.species),
            "model_group": str(model.model_group),
            "n_obs": int(model.n_obs),
            "match_level": match_level,
        }
        target_record = {
            "target_source": target.source,
            "target_cmai_age": target.age,
            "target_n_rows": len(target.rows),
            "target_tsa": target.donor_tsa or key["tsa"],
            "target_bec": key["bec"],
            "target_ages": _age_list(target.rows) if len(target.rows) else "",
            "target_note": target.note,
        }
        if target.donor_bec:
            target_record.update(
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
            records[key_id] = {
                **base_record,
                **model_record,
                **target_record,
                "raw_cmai_age": raw_cmai_age,
                "raw_cmai_value": raw_cmai,
                "J_base": int(np.argmax(raw)) + 1,
                "status": "no_rsyc_source",
                "failure_reason": "no_rsyc_target",
            }
            continue

        result = missing.build_result(model, float(target.age))
        if result.chosen is None:
            nearest = result.nearest
            records[key_id] = {
                **base_record,
                **model_record,
                **target_record,
                "raw_cmai_age": raw_cmai_age,
                "raw_cmai_value": raw_cmai,
                "J_base": result.J_base,
                "status": "no_rsyc_source",
                "failure_reason": result.primary_reason or "geometry_invalid",
                "binding_reason": result.binding_reason,
                "nearest_J": nearest.J,
                "nearest_s": nearest.s,
                "nearest_CMAI_age": nearest.cmai_age,
                "nearest_reasons": ";".join(nearest.reasons),
            }
            continue

        chosen = result.chosen
        curve_id = f"nosrc_{position:03d}"
        record = {
            **base_record,
            **model_record,
            **target_record,
            "raw_cmai_age": raw_cmai_age,
            "raw_cmai_value": raw_cmai,
            "J_base": int(result.J_base),
            "J": int(chosen.J),
            "s": float(chosen.s),
            "CMAI_age": int(chosen.cmai_age),
            "CMAI_value": float(chosen.cmai),
            "cmai_age_error": int(chosen.cmai_age_error),
            "checks": {
                "raw_backend_exact": bool(chosen.raw_backend_exact),
                "c2_gap_at_J": float(chosen.c2_gap),
                "c2_ok": bool(chosen.c2_gap <= missing.C2_TOL),
                "total_infl": int(chosen.total_infl),
                "total_infl_ok": bool(chosen.total_infl in (2, 3)),
                "cmai_age": int(chosen.cmai_age),
                "cmai_age_ok": bool(chosen.cmai_age not in missing.CMAI_BAD),
                "all_four_checks": bool(chosen.valid),
            },
            "status": "geometry_valid",
            "failure_reason": "",
        }
        records[key_id] = record
        curves[key_id] = {
            "curve_id": curve_id,
            "uid": UID_BASE + position,
            "key": key_id,
            "tile": key["tile"],
            "bec": key["bec"],
            "tsa": key["tsa"],
            "species": key["species"],
            "species_group": key["species_group"],
            "species_key_kind": key["species_key_kind"],
            "area_ha": float(key["area_ha"]),
            "model_id": str(model.model_id),
            "strata_level": str(model.strata_level),
            "strata_id": str(strata_id or model.strata_id),
            "match_level": match_level,
            "target_source": target.source,
            "target_cmai_age": int(target.age),
            "raw_cmai_age": raw_cmai_age,
            "J": int(chosen.J),
            "s": float(chosen.s),
            "cmai_age": int(chosen.cmai_age),
            "cmai_value": float(chosen.cmai),
            "raw": [float(value) for value in raw],
            "chosen": [float(value) for value in chosen.curve],
        }
        if target.donor_bec:
            curves[key_id].update(
                {
                    "donor_tsa": target.donor_tsa,
                    "donor_bec": target.donor_bec,
                    "donor_species": target.donor_species,
                    "donor_cmai_age": target.donor_cmai_age,
                    "donor_au_id": target.donor_au_id,
                    "donor_match_level": target.match_level,
                }
            )
        if position % 20 == 0 or position == len(keys):
            print(f"built {position}/{len(keys)} demand keys", flush=True)
    return records, curves


def build_summary(records: dict[str, dict], curves: dict[str, dict]) -> dict:
    """Summarise resolved keys, areas, target sources, and check failures."""

    def stats(rows: list[dict]) -> dict[str, object]:
        return {
            "keys": len(rows),
            "area_ha": round(sum(float(row["area_ha"]) for row in rows), 4),
            "polygons": sum(int(row["polygons"]) for row in rows),
        }

    all_rows = list(records.values())
    resolved = [row for row in all_rows if row["status"] == "geometry_valid"]
    unresolved = [row for row in all_rows if row["status"] != "geometry_valid"]
    target_rows = defaultdict(list)
    for row in all_rows:
        target_rows[str(row.get("target_source", ""))].append(row)
    match_counts = Counter(row.get("match_level", "") for row in resolved)
    strata_counts = Counter(row.get("strata_level", "") for row in resolved)
    species_counts = Counter(row.get("model_species", "") for row in resolved)
    failure_counts = Counter(row.get("failure_reason", "") for row in unresolved)
    donor_rows = [
        {
            "key": row["key"],
            "tile": row["tile"],
            "tsa": row["tsa"],
            "bec": row["bec"],
            "species": row["species"],
            "area_ha": row["area_ha"],
            "polygons": row["polygons"],
            "donor_tsa": row["donor_tsa"],
            "donor_bec": row["donor_bec"],
            "donor_species": row["donor_species"],
            "donor_cmai_age": row["donor_cmai_age"],
            "donor_au_id": row["donor_au_id"],
            "donor_match_level": row["donor_match_level"],
            "curve_id": curves.get(row["key"], {}).get("curve_id", ""),
            "status": row["status"],
            "failure_reason": row.get("failure_reason", ""),
        }
        for row in all_rows
        if row.get("donor_bec")
    ]
    donor_rows.sort(
        key=lambda row: (
            row["tsa"],
            row["key"],
        )
    )
    return {
        "artifact": "bc_no_source_build",
        "schema_version": "1.0",
        "generated_utc": utc_now(),
        "counts": {
            "no_source_keys": len(all_rows),
            "resolved": len(resolved),
            "unresolved": len(unresolved),
            "resolved_area_ha": round(
                sum(float(row["area_ha"]) for row in resolved), 4
            ),
            "unresolved_area_ha": round(
                sum(float(row["area_ha"]) for row in unresolved), 4
            ),
            "resolved_polygons": sum(int(row["polygons"]) for row in resolved),
            "unresolved_polygons": sum(int(row["polygons"]) for row in unresolved),
        },
        "target_sources": {
            source: stats(rows) for source, rows in sorted(target_rows.items())
        },
        "match_levels": dict(sorted(match_counts.items())),
        "strata_levels": dict(sorted(strata_counts.items())),
        "model_species": dict(sorted(species_counts.items())),
        "check_failures": dict(sorted(failure_counts.items())),
        "curves": len(curves),
        "ima_bg_donor_targets": {
            "keys": len(donor_rows),
            "area_ha": round(
                sum(float(row["area_ha"]) for row in donor_rows), 4
            ),
            "polygons": sum(int(row["polygons"]) for row in donor_rows),
            "rows": donor_rows,
        },
        "unresolved": [
            {
                "key": row["key"],
                "tile": row["tile"],
                "bec": row["bec"],
                "species": row["species"],
                "tsa": row["tsa"],
                "area_ha": row["area_ha"],
                "polygons": row["polygons"],
                "reason": row["failure_reason"],
                "binding_reason": row.get("binding_reason", ""),
                "nearest_CMAI_age": row.get("nearest_CMAI_age"),
                "nearest_reasons": row.get("nearest_reasons", ""),
            }
            for row in sorted(
                unresolved, key=lambda item: (-float(item["area_ha"]), item["key"])
            )
        ],
    }


def build_report(summary: dict, records: dict[str, dict]) -> str:
    """Render the human-readable build report."""

    target_rows = [
        [
            f"`{source}`",
            stats["keys"],
            f"{stats['area_ha']:,.1f}",
            stats["polygons"],
        ]
        for source, stats in summary["target_sources"].items()
    ]
    match_rows = [
        [f"`{level}`", count] for level, count in summary["match_levels"].items()
    ]
    strata_rows = [
        [f"`{level}`", count] for level, count in summary["strata_levels"].items()
    ]
    species_rows = [
        [f"`{species}`", count] for species, count in summary["model_species"].items()
    ]
    failure_rows = [
        [
            f"`{row['key']}`",
            row["tsa"],
            f"{row['area_ha']:,.1f}",
            f"`{row['reason']}`",
            row["binding_reason"],
        ]
        for row in summary["unresolved"]
    ]
    donor_target_rows = [
        [
            f"`{row['key']}`",
            row["donor_tsa"],
            row["donor_bec"],
            f"`{row['donor_species']}`",
            row["donor_cmai_age"],
            f"`{row['donor_match_level']}`",
            f"`{row['curve_id']}`",
            f"{row['area_ha']:,.1f}",
        ]
        for row in summary["ima_bg_donor_targets"]["rows"]
    ]
    resolved_rows = [
        [
            f"`{row['key']}`",
            row["tsa"],
            f"{row['area_ha']:,.1f}",
            f"`{row['target_source']}`",
            row["target_cmai_age"],
            f"`{row['model_id']}`",
            f"`{row['strata_level']}`",
            f"`{row['match_level']}`",
            row["J"],
            f"{row['s']:.2f}",
            row["CMAI_age"],
        ]
        for row in sorted(
            records.values(),
            key=lambda item: (item["tsa"], item["tile"], item["bec"], item["species"]),
        )
        if row["status"] == "geometry_valid"
    ]
    counts = summary["counts"]
    return f"""# RYSC no-source demand-key build

**Status.** {counts['resolved']} of {counts['no_source_keys']} keys resolved at
their own target; {counts['unresolved']} marked `no_rysc_source`. An
unresolved key can still be attached later by the assembly's cross-tile
species-group tier (same BEC + group in another tile); the final delivery
count is in `REPORT_assembly.md`. The backend is always a published RSYC
volume equation. No VDYP raw curve and no VDYP donor curve is used.

## Method

Each key is matched to one published RSYC volume model by the 485 cascade:
`tile -> tile_region -> ecodistrict -> ecoregion -> ecoprovince -> ecozone`,
with exact species before species group before lifeform. Unmapped demand keys
use the generic/coniferous/broadleaf fallback. Within a tier the model with the
most observations wins, ties by `model_id`. The key list is frozen in
`no_source_keys.csv` on first run, so later reruns use the same 190 keys after
the assembly summary has dropped the resolved ones.

The CMAI-age target follows this order:

1. same TSA/BEC exact species row in `catalog.csv`
   (`same_tsa_bec_species`; median when several SI/stratum rows exist);
2. same TSA/BEC species group (`same_tsa_bec_group`);
3. nearest TSA/BEC catalog row (`donor_catalog_target`; same TSA/BEC when it
   exists, otherwise the nearest same-BEC TSA on the BC Albers grid);
4. no catalog row at all: the raw RSYC CMAI age when it is at least 20
   (`raw_rsyc`), otherwise `no_rysc_target`.

The frozen IMA/BG keys use a specific donor-catalogue target because IMA and BG
have no catalogue rows. The donor is a row in the same TSA at the nearest BEC
with a catalogue row: IMA prefers ESSF/MH/BWBS/SBS and BG prefers BWBS/SBS,
then the nearest zone on the documented BEC ladder. The donor species follows
exact species -> species group -> nearest group. The key that has no TSA
(`OUTSIDE`) uses the nearest catalogue TSA to its RSYC tile centroid, and the
resolved donor TSA is recorded. Only the donor's CMAI age is used as the target;
the backend remains the key's own published RSYC volume equation.

The 485 front/J/s logic is applied unchanged: `J_base = argmax(raw volume)+1`,
candidate `J` on the 10-year grid, `s` in 0.00..0.95, smoothstep front below
`J`, raw exact at and after `J`. Selection minimises `|CMAI age - target|`,
then fewer total inflections, lower max annual `|f''|`, lower mature delta.
The four hard checks are: raw backend exact at and after `J`; analytic C2 at
`J`; 2-3 total inflections; CMAI age not 2/20/24.

## Counts

| no-source keys | resolved | unresolved | resolved ha | unresolved ha | curves |
|---:|---:|---:|---:|---:|---:|
| {counts['no_source_keys']} | {counts['resolved']} | {counts['unresolved']} | {counts['resolved_area_ha']:,.1f} | {counts['unresolved_area_ha']:,.1f} | {summary['curves']} |

## Target sources

{md_table(['target_source', 'keys', 'area_ha', 'polygons'], target_rows)}

## IMA/BG donor catalog targets

**{summary['ima_bg_donor_targets']['keys']} keys / {summary['ima_bg_donor_targets']['area_ha']:,.1f} ha / {summary['ima_bg_donor_targets']['polygons']:,} polygons.** Each row is a same-TSA adjacent-BEC VDYP catalogue row; only its CMAI age is the target and the key's own RSYC equation remains the backend. No donor curve is used.

{md_table(['key', 'donor TSA', 'donor BEC', 'donor species', 'donor CMAI', 'match', 'curve', 'area_ha'], donor_target_rows) if donor_target_rows else 'None: no IMA/BG donor target rows.'}

## RSYC match levels (resolved)

{md_table(['match level', 'curves'], match_rows)}

## RSYC strata levels (resolved)

{md_table(['strata level', 'curves'], strata_rows)}

## Model species (resolved)

{md_table(['model species', 'curves'], species_rows)}

## Unresolved keys

{md_table(['key', 'TSA', 'area_ha', 'reason', 'binding'], failure_rows) if failure_rows else 'None: every no-source key reached `geometry_valid`.'}

## Resolved keys

{md_table(['key', 'TSA', 'area_ha', 'target source', 'target CMAI', 'model_id', 'strata', 'match', 'J', 's', 'CMAI'], resolved_rows)}

## Verification

- Every emitted curve has `raw_backend_exact`, analytic C2 <= 1e-8,
  total inflections 2-3 and CMAI age not 2/20/24.
- Every emitted curve has a non-empty RSYC `model_id`, `strata_level` and
  `n_obs`.
- No VDYP curve is used as a backend and no VDYP donor curve is used.
- The curve payload is `no_source_build.json`; the assembly script merges its
  `curves` dictionary into the RYSC pool.
"""


def main() -> int:
    """Build the curves, write the JSON evidence, and write the report."""

    pilot = load_module("no_source_pilot", PILOT_PATH)
    missing = load_module("no_source_missing_build", MISSING_PATH)
    missing.pilot = pilot

    keys = load_demand_keys(pilot)
    catalog = load_catalog(missing)
    centroids = load_tsa_centroids()
    tile_centroids = load_tile_centroids()
    donor_keys = load_donor_target_keys(keys)
    models, by_level, dropped = pilot.load_rsyc_models()
    require(len(models) == 13_561, f"RSYC usable volume models: {len(models)}")
    tile_eco = pilot.load_tile_eco(sorted(keys["tile"].unique()))
    print(
        f"keys={len(keys)} catalog_rows={len(catalog)} models={len(models)} "
        f"dropped={dropped} tiles={len(tile_eco)} donor_keys={len(donor_keys)}",
        flush=True,
    )

    records, curves = build_all(
        keys,
        catalog,
        models,
        by_level,
        tile_eco,
        centroids,
        tile_centroids,
        donor_keys,
        pilot,
        missing,
    )
    summary = build_summary(records, curves)

    inputs = {
        str(path.relative_to(REPO)): sha256(path)
        for path in (
            SUMMARY_PATH,
            NO_SOURCE_KEYS,
            NO_SOURCE_DONOR_KEYS,
            COVERAGE_KEYS,
            CATALOG,
            PILOT_PATH,
            MISSING_PATH,
        )
    }
    payload = {
        **summary,
        "inputs": inputs,
        "keys": records,
        "curves": curves,
    }
    write_json(NO_SOURCE_JSON, payload)
    NO_SOURCE_REPORT.write_text(build_report(summary, records), encoding="utf-8")

    counts = summary["counts"]
    print(
        f"resolved={counts['resolved']} unresolved={counts['unresolved']} "
        f"area_resolved={counts['resolved_area_ha']:,.1f} "
        f"area_unresolved={counts['unresolved_area_ha']:,.1f}"
    )
    for source, stats in summary["target_sources"].items():
        print(
            f"  {source:<26} {stats['keys']:>4} keys "
            f"{stats['area_ha']:>12,.1f} ha"
        )
    if summary["unresolved"]:
        for row in summary["unresolved"]:
            print(
                f"UNRESOLVED {row['key']}: {row['reason']} "
                f"({row['area_ha']:,.1f} ha)"
            )
    print(f"wrote {NO_SOURCE_JSON}")
    print(f"wrote {NO_SOURCE_REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
