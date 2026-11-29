"""Invert SCANFI 2025 aboveground biomass to Boudewyn v2b stem volume.

The SCANFI v2 30 m product supplies median stand age and live aboveground
biomass (t/ha), not volume.  This module maps the SCANFI species-top and
ecozone labels onto the published National Forest Inventory (NFI) parameter
keys, then inverts the validated Boudewyn et al. (2007) ``v2b`` model for
gross merchantable volume and Appendix 6 Table 14 for total live-tree volume.

The output is a model estimate.  It is not a measured volume and must be
labelled as an inversion in every downstream surface.

Species mapping
---------------
``broadleaf`` uses the published generic hardwood code ``GENH.SPP`` and
``otherConiferous`` uses the published generic conifer code ``GENC.SPP``.
``whiteRedPine`` cannot use ``PINU.STR`` or ``PINU.RES``: neither species is
present in the BC parameter tables.  The BC white-pine code present in every
BC ecozone is ``PINU.ALB`` (whitebark pine); it is used as the white/red pine
proxy and the assumption is recorded in the payload metadata.

Ecozone mapping
---------------
The NFI numeric ecozone codes are read from the RSYC ecostratification
GeoPackage, not hard-coded.  Names with no numeric code (``unknown``) are
excluded from the numeric payload and counted.

Non-monotone species/ecozone pairs
----------------------------------
A few published species/ecozone pairs have a shallow low-volume dip in the
capped ``v2b`` biomass curve.  The validated module rejects the whole pair
with ``check_monotonic=True``.  This module retries only those pairs with
``check_monotonic=False``, then verifies the bisection root against the input
biomass.  Every retry is counted and reported; a round-trip error above
``ROUND_TRIP_TOLERANCE`` is a failure, not a silent value.
"""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from workflows.national.biomass.nfi_v2b import (
    NFIModelError,
    _is_monotone,
    invert_agb_to_volume,
    invert_total_to_merchantable,
    load_parameters,
    parameter_manifest,
    v2b,
    vol_total_to_merchantable,
)

__all__ = [
    "AGE_MAX",
    "AGE_MIN",
    "INVERSION_BOUNDS",
    "ROUND_TRIP_TOLERANCE",
    "SPECIES_MAP",
    "SPECIES_MAP_NOTES",
    "EcozoneLookupError",
    "ScanfiInversionError",
    "age_bin_label",
    "build_inversion_rows",
    "invert_biomass",
    "load_ecozone_lookup",
    "parse_species_percentages",
    "read_sample_rows",
    "summarise_inversions",
    "validate_species_ecozone_support",
]

AGE_MIN = 1
AGE_MAX = 250
AGE_BIN_WIDTH = 10
INVERSION_BOUNDS = (0.0, 2000.0)
ROUND_TRIP_TOLERANCE = 1e-6
CAPS_SENSITIVITY_SEED = 20261128

SPECIES_MAP: dict[str, str] = {
    "balsamFir": "ABIE.BAL",
    "blackSpruce": "PICE.MAR",
    "douglasFir": "PSEU.MEN",
    "jackPine": "PINU.BAN",
    "lodgepolePine": "PINU.CON",
    "ponderosaPine": "PINU.PON",
    "tamarack": "LARI.LAR",
    "whiteRedPine": "PINU.ALB",
    "broadleaf": "GENH.SPP",
    "otherConiferous": "GENC.SPP",
}

SPECIES_MAP_NOTES: dict[str, str] = {
    "balsamFir": "Direct NFI balsam fir code.",
    "blackSpruce": "Direct NFI black spruce code.",
    "douglasFir": "Direct NFI Douglas-fir code.",
    "jackPine": "Direct NFI jack pine code.",
    "lodgepolePine": "Direct NFI lodgepole pine code.",
    "ponderosaPine": "Direct NFI ponderosa pine code.",
    "tamarack": "Direct NFI tamarack code.",
    "whiteRedPine": (
        "PINU.STR and PINU.RES are absent from the BC tables; PINU.ALB "
        "(whitebark pine) is the white-pine code present in every BC ecozone. "
        "In BC the SCANFI whiteRedPine class is treated as a white-pine proxy."
    ),
    "broadleaf": "Published generic hardwood code GENH.SPP; no species guess.",
    "otherConiferous": "Published generic conifer code GENC.SPP; no species guess.",
}


class ScanfiInversionError(ValueError):
    """Raised when a SCANFI row cannot be parsed or inverted."""


class EcozoneLookupError(ValueError):
    """Raised when the RSYC ecozone lookup cannot be built safely."""


@dataclass(frozen=True)
class EcozoneLookup:
    """Name to NFI numeric ecozone code, with the source path recorded."""

    by_name: Mapping[str, int]
    source: str


@dataclass(frozen=True)
class InversionRow:
    """One successful pixel inversion with total and merchantable separated."""

    tile_id: str
    age: int
    biomass_t_ha: float
    vol_total: float
    vol_merch: float
    species_top: str
    species_code: str
    species_share: float
    mixed: bool
    ecozone: str
    ecozone_code: int
    x: float
    y: float
    row: int
    col: int
    monotonic_override: bool = False
    roundtrip_agb_error: float = 0.0


@dataclass(frozen=True)
class InversionSummary:
    """Counts and diagnostics for a full or subset inversion run."""

    rows: tuple[InversionRow, ...]
    input_rows: int
    unknown_ecozone: int
    unknown_ecozone_counts: Mapping[str, int]
    unmapped_species: int
    unmapped_species_counts: Mapping[str, int]
    malformed: int
    malformed_counts: Mapping[str, int]
    non_converged: int
    non_converged_counts: Mapping[str, int]
    total_non_converged: int
    total_non_converged_counts: Mapping[str, int]
    monotonic_override: int
    monotonic_override_pairs: Mapping[str, int]
    roundtrip_max_abs_rel_error: float
    roundtrip_median_abs_rel_error: float
    volume_ranges: Mapping[str, Mapping[str, float]]


def age_bin_label(age: int) -> str:
    """Return the 10-year SCANFI age-bin label for an integer age."""
    if not AGE_MIN <= age <= AGE_MAX:
        raise ScanfiInversionError(f"age outside {AGE_MIN}-{AGE_MAX}: {age}")
    start = AGE_MIN + ((age - AGE_MIN) // AGE_BIN_WIDTH) * AGE_BIN_WIDTH
    end = min(start + AGE_BIN_WIDTH - 1, AGE_MAX)
    return f"{start}-{end}"


def parse_species_percentages(raw: str) -> dict[str, float]:
    """Parse the SCANFI species JSON into a validated percentage mapping."""
    try:
        values = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as error:
        raise ScanfiInversionError(f"invalid species_pct JSON: {raw!r}") from error
    if not isinstance(values, dict) or not values:
        raise ScanfiInversionError("species_pct must be a non-empty object")
    parsed: dict[str, float] = {}
    for name, value in values.items():
        try:
            share = float(value)
        except (TypeError, ValueError) as error:
            raise ScanfiInversionError(
                f"non-numeric species share for {name!r}: {value!r}"
            ) from error
        if not math.isfinite(share) or share < 0.0 or share > 100.0:
            raise ScanfiInversionError(
                f"species share outside 0-100 for {name!r}: {value!r}"
            )
        parsed[str(name)] = share
    total = sum(parsed.values())
    if abs(total - 100.0) > 0.2:
        raise ScanfiInversionError(
            f"species shares sum to {total:.3f}, expected 100.0"
        )
    return parsed


def load_ecozone_lookup(path: Path) -> EcozoneLookup:
    """Build the NFI numeric ecozone lookup from the RSYC ecostrat GeoPackage."""
    if not path.is_file():
        raise EcozoneLookupError(f"missing RSYC ecostrat GeoPackage: {path}")
    import geopandas as gpd

    frame = gpd.read_file(path, layer="ecozones")
    required = {"ecozone", "ecozone_id"}
    missing = required.difference(frame.columns)
    if missing:
        raise EcozoneLookupError(
            f"RSYC ecozones layer missing columns: {', '.join(sorted(missing))}"
        )
    by_name: dict[str, int] = {}
    for name, raw_id in zip(frame["ecozone"], frame["ecozone_id"]):
        if not isinstance(name, str) or not name.strip():
            raise EcozoneLookupError("RSYC ecozones layer has a blank name")
        try:
            code = int(raw_id)
        except (TypeError, ValueError) as error:
            raise EcozoneLookupError(
                f"RSYC ecozone {name!r} has a non-numeric id {raw_id!r}"
            ) from error
        if not 1 <= code <= 15:
            raise EcozoneLookupError(
                f"RSYC ecozone {name!r} id {code} is outside 1-15"
            )
        existing = by_name.get(name)
        if existing is not None and existing != code:
            raise EcozoneLookupError(
                f"RSYC ecozone {name!r} maps to both {existing} and {code}"
            )
        by_name[name] = code
    if len(by_name) < 10:
        raise EcozoneLookupError(
            f"RSYC ecozone lookup has only {len(by_name)} names"
        )
    return EcozoneLookup(by_name=by_name, source=str(path))


def validate_species_ecozone_support(
    species_codes: Iterable[str],
    ecozone_codes: Iterable[int],
    jurisdiction: str = "BC",
) -> None:
    """Fail closed if any mapped species/ecozone pair lacks a published model."""
    parameters = load_parameters()
    for species in sorted(set(species_codes)):
        for ecozone in sorted(set(ecozone_codes)):
            for table in ("B3", "B4", "B6_vol", "B7_vol"):
                parts = species.split(".")
                genus, spp = parts[0], parts[1]
                variety = parts[2] if len(parts) > 2 else None
                keys = (
                    (jurisdiction, str(ecozone), genus, spp, variety),
                    (jurisdiction, str(ecozone), genus, spp, None),
                )
                if not any(key in parameters.tables[table] for key in keys):
                    raise ScanfiInversionError(
                        f"no {table} parameters for {species} in "
                        f"{jurisdiction}/ecozone {ecozone}"
                    )


@lru_cache(maxsize=None)
def _pair_is_monotone(
    species: str, ecozone: int, caps: bool, jurisdiction: str
) -> bool:
    """Scan the published biomass curve once per species/ecozone/caps pair."""

    def biomass(volume: float) -> float:
        return v2b(volume, species, jurisdiction, ecozone, caps=caps)["b_total"]

    return _is_monotone(biomass, INVERSION_BOUNDS[0], INVERSION_BOUNDS[1])


@lru_cache(maxsize=None)
def _merchantable_inversion(
    agb: float, species: str, ecozone: int, caps: bool, jurisdiction: str
) -> tuple[float, float, bool, bool, bool, str]:
    """Cached merchantable inversion.

    Returns ``(vol_merch, value_check, converged, monotonic, override, error)``.
    The pair scan runs once; only a non-monotone pair is recorded as an
    override.  The bisection itself uses the module's ``check_monotonic=False``
    path after that scan, and the caller still verifies the AGB round trip.
    """
    try:
        monotonic = _pair_is_monotone(species, ecozone, caps, jurisdiction)
    except NFIModelError as error:
        return (math.nan, math.nan, False, False, False, str(error))
    try:
        result = invert_agb_to_volume(
            agb,
            species,
            jurisdiction,
            ecozone,
            caps=caps,
            lower=INVERSION_BOUNDS[0],
            upper=INVERSION_BOUNDS[1],
            check_monotonic=False,
        )
    except NFIModelError as error:
        return (math.nan, math.nan, False, monotonic, not monotonic, str(error))
    return (
        float(result["vol_merchantable"]),
        float(result["value_check"]),
        bool(result["converged"]),
        monotonic,
        not monotonic,
        result["error"],
    )


@lru_cache(maxsize=None)
def _total_pair_is_monotone(
    species: str, ecozone: int, jurisdiction: str
) -> bool:
    """Scan the Table 14 merchantable proportion once per genus/ecozone."""

    def merchantable(volume: float) -> float:
        return vol_total_to_merchantable(
            volume, species, jurisdiction, ecozone
        )["vol_merchantable"]

    return _is_monotone(merchantable, INVERSION_BOUNDS[0], INVERSION_BOUNDS[1])


@lru_cache(maxsize=None)
def _total_inversion(
    vol_merch: float, species: str, ecozone: int, jurisdiction: str
) -> tuple[float, float, bool, str]:
    """Cached total-volume inversion for a merchantable volume."""
    try:
        monotonic = _total_pair_is_monotone(species, ecozone, jurisdiction)
    except NFIModelError as error:
        return (math.nan, math.nan, False, str(error))
    if not monotonic:
        return (
            math.nan,
            math.nan,
            False,
            "total-to-merchantable proportion is not monotone",
        )
    try:
        result = invert_total_to_merchantable(
            vol_merch,
            species,
            jurisdiction,
            ecozone,
            lower=INVERSION_BOUNDS[0],
            upper=INVERSION_BOUNDS[1],
            check_monotonic=False,
        )
    except NFIModelError as error:
        return (math.nan, math.nan, False, str(error))
    return (
        float(result["vol_total"]),
        float(result["value_check"]),
        bool(result["converged"]),
        result["error"],
    )


def invert_biomass(
    agb: float,
    species: str,
    ecozone: int,
    *,
    caps: bool = True,
    jurisdiction: str = "BC",
) -> dict[str, Any]:
    """Invert one biomass value to merchantable and total volume.

    Returns ``vol_merch``, ``vol_total``, ``converged``, ``monotonic``,
    ``monotonic_override``, ``roundtrip_agb``, ``roundtrip_agb_error`` and
    ``error``.  A failed inversion returns ``nan`` volumes with
    ``converged=False``; it never extrapolates.
    """
    try:
        target = float(agb)
    except (TypeError, ValueError) as error:
        raise ScanfiInversionError(f"biomass must be numeric, got {agb!r}") from error
    if not math.isfinite(target) or target < 0.0:
        raise ScanfiInversionError(
            f"biomass must be finite and non-negative, got {agb!r}"
        )
    vol_merch, value_check, converged, monotonic, override, error = (
        _merchantable_inversion(target, species, ecozone, caps, jurisdiction)
    )
    if not converged or not math.isfinite(vol_merch):
        return {
            "vol_merch": math.nan,
            "vol_total": math.nan,
            "converged": False,
            "monotonic": monotonic,
            "monotonic_override": override,
            "roundtrip_agb": math.nan,
            "roundtrip_agb_error": math.nan,
            "error": error or "merchantable inversion did not converge",
        }
    roundtrip_error = abs(value_check - target) / max(target, 1e-12)
    if not math.isfinite(roundtrip_error) or roundtrip_error > ROUND_TRIP_TOLERANCE:
        return {
            "vol_merch": math.nan,
            "vol_total": math.nan,
            "converged": False,
            "monotonic": monotonic,
            "monotonic_override": override,
            "roundtrip_agb": value_check,
            "roundtrip_agb_error": roundtrip_error,
            "error": (
                f"merchantable round-trip AGB error {roundtrip_error:.3e} exceeds "
                f"{ROUND_TRIP_TOLERANCE:.1e}"
            ),
        }
    vol_total, total_check, total_converged, total_error = _total_inversion(
        vol_merch, species, ecozone, jurisdiction
    )
    if not total_converged or not math.isfinite(vol_total):
        return {
            "vol_merch": math.nan,
            "vol_total": math.nan,
            "converged": False,
            "monotonic": monotonic,
            "monotonic_override": override,
            "roundtrip_agb": value_check,
            "roundtrip_agb_error": roundtrip_error,
            "error": total_error or "total-volume inversion did not converge",
        }
    if abs(total_check - vol_merch) > ROUND_TRIP_TOLERANCE * max(vol_merch, 1.0):
        return {
            "vol_merch": math.nan,
            "vol_total": math.nan,
            "converged": False,
            "monotonic": monotonic,
            "monotonic_override": override,
            "roundtrip_agb": value_check,
            "roundtrip_agb_error": roundtrip_error,
            "error": "total-to-merchantable round trip failed",
        }
    return {
        "vol_merch": vol_merch,
        "vol_total": vol_total,
        "converged": True,
        "monotonic": monotonic,
        "monotonic_override": override,
        "roundtrip_agb": value_check,
        "roundtrip_agb_error": roundtrip_error,
        "error": "",
    }


def _share_and_mixed(species_pct: Mapping[str, float], top: str) -> tuple[float, bool]:
    if top not in species_pct:
        raise ScanfiInversionError(f"top species {top!r} is absent from species_pct")
    share = float(species_pct[top])
    if share <= 0.0:
        raise ScanfiInversionError(f"top species {top!r} has share {share}")
    return share, share < 50.0


def _optional_float(row: Mapping[str, str], field: str, context: str) -> float:
    try:
        value = float(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise ScanfiInversionError(f"{context}: invalid {field}") from error
    if not math.isfinite(value):
        raise ScanfiInversionError(f"{context}: non-finite {field}")
    return value


def _optional_int(row: Mapping[str, str], field: str, context: str) -> int:
    try:
        value = int(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise ScanfiInversionError(f"{context}: invalid {field}") from error
    return value


def build_inversion_rows(
    rows: Iterable[Mapping[str, str]],
    ecozone_lookup: EcozoneLookup,
    *,
    caps: bool = True,
    strict: bool = True,
    jurisdiction: str = "BC",
) -> InversionSummary:
    """Invert a SCANFI sample and return rows plus explicit exclusion counts.

    ``strict`` fails on malformed rows or an unmapped species.  Unknown
    ecozones are always excluded and counted, never guessed.
    """
    parsed_rows: list[InversionRow] = []
    input_rows = 0
    unknown_ecozone = 0
    unknown_ecozone_counts: dict[str, int] = {}
    unmapped_species = 0
    unmapped_species_counts: dict[str, int] = {}
    malformed = 0
    malformed_counts: dict[str, int] = {}
    non_converged = 0
    non_converged_counts: dict[str, int] = {}
    total_non_converged = 0
    total_non_converged_counts: dict[str, int] = {}
    monotonic_override = 0
    monotonic_override_pairs: dict[str, int] = {}
    roundtrip_errors: list[float] = []
    merch_values: list[float] = []
    total_values: list[float] = []

    for index, row in enumerate(rows, start=2):
        input_rows += 1
        context = f"row {index}"
        try:
            tile_id = str(row["tile_id"]).strip()
            if not tile_id:
                raise ScanfiInversionError(f"{context}: blank tile_id")
            age = _optional_int(row, "age", context)
            age_bin_label(age)
            biomass = _optional_float(row, "biomass_t_ha", context)
            if biomass <= 0.0:
                raise ScanfiInversionError(f"{context}: biomass must be positive")
            species_top = str(row["species_top"]).strip()
            ecozone = str(row["ecozone"]).strip()
            x = _optional_float(row, "x", context)
            y = _optional_float(row, "y", context)
            source_row = _optional_int(row, "row", context)
            source_col = _optional_int(row, "col", context)
            species_pct = parse_species_percentages(row["species_pct"])
            share, mixed = _share_and_mixed(species_pct, species_top)
        except (KeyError, ScanfiInversionError) as error:
            malformed += 1
            malformed_counts[str(error)] = malformed_counts.get(str(error), 0) + 1
            if strict:
                raise ScanfiInversionError(f"{context}: {error}") from error
            continue

        ecozone_code = ecozone_lookup.by_name.get(ecozone)
        if ecozone_code is None:
            unknown_ecozone += 1
            unknown_ecozone_counts[ecozone] = (
                unknown_ecozone_counts.get(ecozone, 0) + 1
            )
            continue
        species_code = SPECIES_MAP.get(species_top)
        if species_code is None:
            unmapped_species += 1
            unmapped_species_counts[species_top] = (
                unmapped_species_counts.get(species_top, 0) + 1
            )
            if strict:
                raise ScanfiInversionError(
                    f"{context}: no NFI species mapping for {species_top!r}"
                )
            continue

        inverted = invert_biomass(
            biomass,
            species_code,
            ecozone_code,
            caps=caps,
            jurisdiction=jurisdiction,
        )
        pair = f"{species_code}@ecozone{ecozone_code}"
        if not inverted["converged"]:
            if math.isfinite(inverted["roundtrip_agb"]):
                total_non_converged += 1
                total_non_converged_counts[pair] = (
                    total_non_converged_counts.get(pair, 0) + 1
                )
            else:
                non_converged += 1
                non_converged_counts[pair] = (
                    non_converged_counts.get(pair, 0) + 1
                )
            continue
        if inverted["monotonic_override"]:
            monotonic_override += 1
            monotonic_override_pairs[pair] = (
                monotonic_override_pairs.get(pair, 0) + 1
            )
        roundtrip_errors.append(float(inverted["roundtrip_agb_error"]))
        merch_values.append(float(inverted["vol_merch"]))
        total_values.append(float(inverted["vol_total"]))
        parsed_rows.append(
            InversionRow(
                tile_id=tile_id,
                age=age,
                biomass_t_ha=biomass,
                vol_total=float(inverted["vol_total"]),
                vol_merch=float(inverted["vol_merch"]),
                species_top=species_top,
                species_code=species_code,
                species_share=share,
                mixed=mixed,
                ecozone=ecozone,
                ecozone_code=ecozone_code,
                x=x,
                y=y,
                row=source_row,
                col=source_col,
                monotonic_override=bool(inverted["monotonic_override"]),
                roundtrip_agb_error=float(inverted["roundtrip_agb_error"]),
            )
        )

    if not parsed_rows:
        raise ScanfiInversionError("no SCANFI rows survived inversion")

    def range_record(values: list[float]) -> dict[str, float]:
        ordered = sorted(values)
        return {
            "min": ordered[0],
            "p05": ordered[int(0.05 * (len(ordered) - 1))],
            "median": ordered[len(ordered) // 2],
            "p95": ordered[int(0.95 * (len(ordered) - 1))],
            "max": ordered[-1],
        }

    ordered_errors = sorted(roundtrip_errors)
    return InversionSummary(
        rows=tuple(parsed_rows),
        input_rows=input_rows,
        unknown_ecozone=unknown_ecozone,
        unknown_ecozone_counts=unknown_ecozone_counts,
        unmapped_species=unmapped_species,
        unmapped_species_counts=unmapped_species_counts,
        malformed=malformed,
        malformed_counts=malformed_counts,
        non_converged=non_converged,
        non_converged_counts=non_converged_counts,
        total_non_converged=total_non_converged,
        total_non_converged_counts=total_non_converged_counts,
        monotonic_override=monotonic_override,
        monotonic_override_pairs=monotonic_override_pairs,
        roundtrip_max_abs_rel_error=ordered_errors[-1],
        roundtrip_median_abs_rel_error=ordered_errors[len(ordered_errors) // 2],
        volume_ranges={
            "vol_merch": range_record(merch_values),
            "vol_total": range_record(total_values),
        },
    )


def summarise_inversions(summary: InversionSummary) -> dict[str, Any]:
    """Return the JSON-safe inversion diagnostics used by the exporter."""
    return {
        "input_rows": summary.input_rows,
        "payload_rows": len(summary.rows),
        "converged": len(summary.rows),
        "non_converged": summary.non_converged,
        "non_converged_by_pair": dict(sorted(summary.non_converged_counts.items())),
        "total_non_converged": summary.total_non_converged,
        "total_non_converged_by_pair": dict(
            sorted(summary.total_non_converged_counts.items())
        ),
        "unknown_ecozone": summary.unknown_ecozone,
        "unknown_ecozone_counts": dict(sorted(summary.unknown_ecozone_counts.items())),
        "unmapped_species": summary.unmapped_species,
        "unmapped_species_counts": dict(
            sorted(summary.unmapped_species_counts.items())
        ),
        "malformed": summary.malformed,
        "malformed_counts": dict(sorted(summary.malformed_counts.items())),
        "monotonic_override": summary.monotonic_override,
        "monotonic_override_by_pair": dict(
            sorted(summary.monotonic_override_pairs.items())
        ),
        "round_trip_agb": {
            "max_abs_rel_error": summary.roundtrip_max_abs_rel_error,
            "median_abs_rel_error": summary.roundtrip_median_abs_rel_error,
            "tolerance": ROUND_TRIP_TOLERANCE,
        },
        "volume_ranges_m3ha": summary.volume_ranges,
    }


def read_sample_rows(path: Path) -> list[dict[str, str]]:
    """Read the SCANFI sample CSV with a fail-closed header check."""
    if not path.is_file():
        raise ScanfiInversionError(f"missing SCANFI sample: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {
            "tile_id",
            "age",
            "biomass_t_ha",
            "species_top",
            "species_pct",
            "ecozone",
            "x",
            "y",
            "row",
            "col",
        }
        missing = required.difference(reader.fieldnames or ())
        if missing:
            raise ScanfiInversionError(
                f"SCANFI sample missing columns: {', '.join(sorted(missing))}"
            )
        return list(reader)


def parameter_hashes() -> dict[str, dict[str, Any]]:
    """Return the published parameter manifest without re-reading every file."""
    return {
        table: dict(record)
        for table, record in parameter_manifest().items()
    }
