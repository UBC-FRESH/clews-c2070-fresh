"""Jurisdiction-aware wrapper around the validated BC SCANFI inversion.

``workflows/national/biomass/scanfi_inversion.py`` hardcodes British Columbia
in five places:

* ``validate_species_ecozone_support`` (key ``("BC", ecozone, ...)``)
* ``_pair_is_monotone`` (``v2b(..., "BC", ...)``)
* ``_merchantable_inversion`` (``invert_agb_to_volume(..., "BC", ...)``)
* ``_total_pair_is_monotone`` (``vol_total_to_merchantable(..., "BC", ...)``)
* ``_total_inversion`` (``invert_total_to_merchantable(..., "BC", ...)``)

This module mirrors those five functions with an explicit jurisdiction
argument.  The model equations, search bounds, tolerance, and round-trip
checks are imported from the validated modules; no coefficient or equation is
reimplemented here.

Two behaviours are deliberate:

* Every input row produces an output annotation, including failures.  The
  caller can therefore keep all sampled pixels in the CSV and flag the ones
  that could not be inverted.
* A species/ecozone/jurisdiction combination without a complete published
  parameter set is flagged.  A substitution is never silent: it is allowed
  only when the original code has a missing table, the donor appears in a
  fixed documented candidate list, and the donor itself has a complete
  published model in the same jurisdiction and ecozone.  Every such row
  carries an explicit ``donor_model:<requested>-><donor>`` flag.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from workflows.national.biomass.nfi_v2b import (
    PROVINCES,
    NFIModelError,
    _is_monotone,
    invert_agb_to_volume,
    invert_total_to_merchantable,
    load_parameters,
    parameter_manifest,
    v2b,
    vol_total_to_merchantable,
)
from workflows.national.biomass.scanfi_inversion import (
    INVERSION_BOUNDS,
    ROUND_TRIP_TOLERANCE,
    SPECIES_MAP,
    EcozoneLookup,
    ScanfiInversionError,
    age_bin_label,
    parse_species_percentages,
)

__all__ = [
    "DONOR_ASSUMPTIONS",
    "DONOR_CANDIDATES",
    "MODEL_TABLES",
    "ModelResolution",
    "ModelSupport",
    "SampleRow",
    "invert_biomass_national",
    "invert_sample_rows",
    "model_support",
    "model_support_matrix",
    "resolve_species_model",
]

MODEL_TABLES: tuple[str, ...] = ("B3", "B4", "B6_vol", "B7_vol")

# Fixed, documented donor order.  Only consulted when the requested code has a
# *missing* (not ambiguous) published table.  The first donor with a complete
# B3/B4/B6/B7/B14 set in the same jurisdiction and ecozone is used, and the
# substitution is always flagged.  Species-specific codes fall back only within
# their own genus (the SPP aggregate); generic classes may use the documented
# broadleaf or conifer proxy list.
DONOR_CANDIDATES: dict[str, tuple[str, ...]] = {
    "GENH.SPP": (
        "POPU.SPP",
        "BETU.SPP",
        "ACER.SPP",
        "ALNU.SPP",
        "FAGU.SPP",
        "QUER.SPP",
        "MALU.SPP",
        "ULMU.SPP",
        "OSTR.SPP",
        "CARP.SPP",
        "FRAX.SPP",
        "SORB.SPP",
    ),
    "GENC.SPP": (
        "PICE.SPP",
        "ABIE.SPP",
        "PINU.SPP",
        "PSEU.SPP",
        "LARI.SPP",
        "THUJ.SPP",
        "TSUG.SPP",
    ),
    "ABIE.BAL": ("ABIE.SPP",),
    "PICE.MAR": ("PICE.SPP",),
    "LARI.LAR": ("LARI.SPP",),
    "PINU.BAN": ("PINU.SPP",),
    "PINU.CON": ("PINU.SPP",),
    "PINU.PON": ("PINU.SPP",),
    "PINU.ALB": ("PINU.SPP",),
    "PSEU.MEN": ("PSEU.SPP",),
}

DONOR_ASSUMPTIONS: dict[str, str] = {
    "GENH.SPP": (
        "Generic SCANFI broadleaf. Donor order is POPU (trembling aspen, the "
        "most widespread Canadian hardwood) then BETU, ACER, ALNU, FAGU, "
        "QUER, MALU, ULMU, OSTR, CARP, FRAX, SORB. The donor is a hardwood "
        "proxy for volume shape, not a species identification."
    ),
    "GENC.SPP": (
        "Generic SCANFI other conifer. Donor order is PICE (the most "
        "widespread Canadian conifer) then ABIE, PINU, PSEU, LARI, THUJ, "
        "TSUG. The donor is a conifer proxy for volume shape, not a species "
        "identification."
    ),
    "PICE.MAR": "Same-genus PICE.SPP aggregate donor.",
    "LARI.LAR": "Same-genus LARI.SPP aggregate donor.",
    "PINU.BAN": "Same-genus PINU.SPP aggregate donor.",
    "PINU.CON": "Same-genus PINU.SPP aggregate donor.",
    "PINU.PON": "Same-genus PINU.SPP aggregate donor.",
    "PINU.ALB": "Same-genus PINU.SPP aggregate donor.",
    "ABIE.BAL": "Same-genus ABIE.SPP aggregate donor.",
    "PSEU.MEN": "Same-genus PSEU.SPP aggregate donor.",
}


@dataclass(frozen=True)
class ModelResolution:
    """The effective published model for one requested species code."""

    support: ModelSupport
    effective_code: str
    donor_code: str | None

    @property
    def is_donor(self) -> bool:
        return self.donor_code is not None


@dataclass(frozen=True)
class ModelSupport:
    """Whether a jurisdiction/ecozone/species triple has a complete model."""

    supported: bool
    reason: str


@dataclass(frozen=True)
class SampleRow:
    """One parsed SCANFI sample row, before inversion annotation."""

    province: str
    tile_id: str
    age: int
    biomass_t_ha: float
    species_top: str
    species_pct_raw: str | None
    species_pct: Mapping[str, float] | None
    ecozone: str
    ecozone_code: int | None
    x: float
    y: float
    row: int
    col: int
    age_bin: str


def _split_species_code(species_code: str) -> tuple[str, str, str | None]:
    parts = str(species_code).strip().upper().split(".")
    if len(parts) not in (2, 3) or not all(parts):
        raise ScanfiInversionError(
            f"unrecognized NFI species code {species_code!r}"
        )
    return parts[0], parts[1], parts[2] if len(parts) == 3 else None


@lru_cache(maxsize=None)
def model_support(
    province: str, ecozone: int, species_code: str
) -> ModelSupport:
    """Return whether all published parameter tables cover the triple.

    Mirrors ``_fetch_species`` plus the Table 14 genus lookup.  A missing or
    ambiguous table is reported, never substituted.
    """
    jurisdiction = str(province).strip().upper()
    if jurisdiction not in PROVINCES:
        return ModelSupport(False, "unknown_jurisdiction")
    if not 1 <= int(ecozone) <= 15:
        return ModelSupport(False, "ecozone_out_of_range")
    genus, species, variety = _split_species_code(species_code)
    tables = load_parameters().tables

    for table in MODEL_TABLES:
        keys = (
            (jurisdiction, str(int(ecozone)), genus, species, variety),
            (jurisdiction, str(int(ecozone)), genus, species, None),
        )
        row = None
        for key in keys:
            candidate = tables[table].get(key)
            if candidate is not None:
                row = candidate
                break
        if row is None:
            return ModelSupport(False, f"missing_{table}")
        if row.get("__ambiguous__"):
            return ModelSupport(False, f"ambiguous_{table}")

    b14 = tables["B14"].get((jurisdiction, str(int(ecozone)), genus))
    if b14 is None:
        return ModelSupport(False, "missing_B14")
    if b14.get("__ambiguous__"):
        return ModelSupport(False, "ambiguous_B14")
    return ModelSupport(True, "")


def model_support_matrix(
    provinces: Iterable[str], ecozones: Iterable[int]
) -> dict[str, dict[str, dict[str, bool]]]:
    """Return the complete species support matrix for reporting."""
    matrix: dict[str, dict[str, dict[str, bool]]] = {}
    for province in sorted({str(value).upper() for value in provinces}):
        matrix[province] = {}
        for ecozone in sorted({int(value) for value in ecozones}):
            matrix[province][str(ecozone)] = {
                species: model_support(province, ecozone, code).supported
                for species, code in sorted(SPECIES_MAP.items())
            }
    return matrix


@lru_cache(maxsize=None)
def resolve_species_model(
    province: str, ecozone: int, species_code: str
) -> ModelResolution:
    """Resolve the requested model, or a documented donor, without guessing.

    A donor is considered only when the requested code has a *missing* table.
    Ambiguous tables, unknown jurisdictions, and out-of-range ecozones are
    never rescued by a donor.  The donor must be the first complete candidate
    in :data:`DONOR_CANDIDATES` for the same jurisdiction and ecozone.
    """
    support = model_support(province, ecozone, species_code)
    requested = str(species_code).strip().upper()
    if support.supported:
        return ModelResolution(support=support, effective_code=requested, donor_code=None)
    if not support.reason.startswith("missing_"):
        return ModelResolution(support=support, effective_code=requested, donor_code=None)
    for donor in DONOR_CANDIDATES.get(requested, ()):
        if donor == requested:
            continue
        donor_support = model_support(province, ecozone, donor)
        if donor_support.supported:
            return ModelResolution(
                support=ModelSupport(True, f"donor:{support.reason}"),
                effective_code=donor,
                donor_code=donor,
            )
    return ModelResolution(support=support, effective_code=requested, donor_code=None)


@lru_cache(maxsize=None)
def _pair_is_monotone(
    species_code: str, province: str, ecozone: int, caps: bool
) -> bool:
    def biomass(volume: float) -> float:
        return v2b(
            volume, species_code, province, ecozone, caps=caps
        )["b_total"]

    return _is_monotone(biomass, INVERSION_BOUNDS[0], INVERSION_BOUNDS[1])


@lru_cache(maxsize=None)
def _merchantable_inversion(
    agb: float, species_code: str, province: str, ecozone: int, caps: bool
) -> tuple[float, float, bool, bool, bool, str]:
    monotonic = _pair_is_monotone(species_code, province, ecozone, caps)
    try:
        result = invert_agb_to_volume(
            agb,
            species_code,
            province,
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
    species_code: str, province: str, ecozone: int
) -> bool:
    def merchantable(volume: float) -> float:
        return vol_total_to_merchantable(
            volume, species_code, province, ecozone
        )["vol_merchantable"]

    return _is_monotone(
        merchantable, INVERSION_BOUNDS[0], INVERSION_BOUNDS[1]
    )


@lru_cache(maxsize=None)
def _total_inversion(
    vol_merch: float, species_code: str, province: str, ecozone: int
) -> tuple[float, float, bool, str]:
    if not _total_pair_is_monotone(species_code, province, ecozone):
        return (
            math.nan,
            math.nan,
            False,
            "total-to-merchantable proportion is not monotone",
        )
    try:
        result = invert_total_to_merchantable(
            vol_merch,
            species_code,
            province,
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


def invert_biomass_national(
    agb: float,
    species_code: str,
    province: str,
    ecozone: int,
    *,
    caps: bool = True,
) -> dict[str, Any]:
    """Invert one biomass value with an explicit jurisdiction.

    Identical arithmetic to ``scanfi_inversion.invert_biomass``; only the
    jurisdiction key changes.  A failed inversion returns ``nan`` volumes.
    """
    try:
        target = float(agb)
    except (TypeError, ValueError) as error:
        raise ScanfiInversionError(
            f"biomass must be numeric, got {agb!r}"
        ) from error
    if not math.isfinite(target) or target < 0.0:
        raise ScanfiInversionError(
            f"biomass must be finite and non-negative, got {agb!r}"
        )
    jurisdiction = str(province).strip().upper()
    vol_merch, value_check, converged, monotonic, override, error = (
        _merchantable_inversion(target, species_code, jurisdiction, int(ecozone), caps)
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
        vol_merch, species_code, jurisdiction, int(ecozone)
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


def _required_text(row: Mapping[str, Any], field: str, context: str) -> str:
    value = row.get(field)
    if value is None:
        raise ScanfiInversionError(f"{context}: missing {field}")
    text = str(value).strip()
    if not text:
        raise ScanfiInversionError(f"{context}: blank {field}")
    return text


def _number(row: Mapping[str, Any], field: str, context: str) -> float:
    try:
        value = float(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise ScanfiInversionError(f"{context}: invalid {field}") from error
    if not math.isfinite(value):
        raise ScanfiInversionError(f"{context}: non-finite {field}")
    return value


def _integer(row: Mapping[str, Any], field: str, context: str) -> int:
    value = _number(row, field, context)
    if not value.is_integer():
        raise ScanfiInversionError(f"{context}: non-integer {field}")
    return int(value)


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    return text or None


def _share_and_mixed(
    species_pct: Mapping[str, float], species_top: str
) -> tuple[float, bool]:
    if species_top not in species_pct:
        raise ScanfiInversionError(
            f"top species {species_top!r} is absent from species_pct"
        )
    share = float(species_pct[species_top])
    if not math.isfinite(share) or share <= 0.0:
        raise ScanfiInversionError(
            f"top species {species_top!r} has non-positive share {share}"
        )
    return share, share < 50.0


def _parse_sample_row(
    row: Mapping[str, Any],
    context: str,
    ecozone_lookup: EcozoneLookup,
) -> SampleRow:
    province = _required_text(row, "province", context).upper()
    tile_id = _required_text(row, "tile_id", context)
    age = _integer(row, "age", context)
    expected_bin = age_bin_label(age)
    age_bin = _required_text(row, "age_bin", context)
    if age_bin != expected_bin:
        raise ScanfiInversionError(
            f"{context}: age_bin {age_bin!r} does not match age {age} "
            f"({expected_bin!r})"
        )
    biomass = _number(row, "biomass_t_ha", context)
    if biomass <= 0.0:
        raise ScanfiInversionError(f"{context}: biomass must be positive")
    species_top = _required_text(row, "species_top", context)
    species_pct_raw = _optional_text(row.get("species_pct"))
    species_pct = (
        parse_species_percentages(species_pct_raw)
        if species_pct_raw is not None
        else None
    )
    if species_top == "species_unknown":
        if species_pct is not None:
            raise ScanfiInversionError(
                f"{context}: species_unknown must not carry percentages"
            )
    elif species_pct is None:
        raise ScanfiInversionError(
            f"{context}: missing species_pct for {species_top!r}"
        )

    ecozone = _required_text(row, "ecozone", context)
    ecozone_code = ecozone_lookup.by_name.get(ecozone)
    declared_code = _optional_text(row.get("ecozone_code"))
    if declared_code is not None:
        try:
            declared = int(float(declared_code))
        except ValueError as error:
            raise ScanfiInversionError(
                f"{context}: invalid ecozone_code {declared_code!r}"
            ) from error
        if declared != ecozone_code:
            raise ScanfiInversionError(
                f"{context}: ecozone_code {declared} disagrees with "
                f"{ecozone!r} -> {ecozone_code}"
            )

    return SampleRow(
        province=province,
        tile_id=tile_id,
        age=age,
        biomass_t_ha=biomass,
        species_top=species_top,
        species_pct_raw=species_pct_raw,
        species_pct=species_pct,
        ecozone=ecozone,
        ecozone_code=ecozone_code,
        x=_number(row, "x", context),
        y=_number(row, "y", context),
        row=_integer(row, "row", context),
        col=_integer(row, "col", context),
        age_bin=age_bin,
    )


def _blank_result(parsed: SampleRow, flags: list[str], error: str) -> dict[str, Any]:
    return {
        "province": parsed.province,
        "tile_id": parsed.tile_id,
        "row": parsed.row,
        "col": parsed.col,
        "species_code": None,
        "requested_species_code": None,
        "donor_species_code": None,
        "species_share": None,
        "mixed": False,
        "model_support": None,
        "vol_merch": None,
        "vol_total": None,
        "flags": ";".join(flags),
        "roundtrip_agb_error": None,
        "inversion_error": error,
    }


def _annotate_row(parsed: SampleRow, *, caps: bool) -> dict[str, Any]:
    if parsed.species_top == "species_unknown" or parsed.species_pct is None:
        return _blank_result(parsed, ["species_unknown"], "")

    if parsed.province not in PROVINCES:
        return _blank_result(
            parsed,
            ["unknown_jurisdiction"],
            f"unknown jurisdiction {parsed.province!r}",
        )
    if parsed.ecozone_code is None:
        return _blank_result(
            parsed,
            ["ecozone_unknown"],
            f"no NFI ecozone code for {parsed.ecozone!r}",
        )
    species_code = SPECIES_MAP.get(parsed.species_top)
    if species_code is None:
        return _blank_result(
            parsed,
            ["unmapped_species"],
            f"no NFI species mapping for {parsed.species_top!r}",
        )

    resolution = resolve_species_model(
        parsed.province, int(parsed.ecozone_code), species_code
    )
    if not resolution.support.supported:
        return _blank_result(
            parsed,
            [f"unsupported_model:{resolution.support.reason}"],
            (
                f"no complete published model for {species_code} in "
                f"{parsed.province}/ecozone {parsed.ecozone_code} "
                f"({resolution.support.reason}); no supported donor"
            ),
        )
    effective_code = resolution.effective_code
    donor_code = resolution.donor_code

    share, mixed = _share_and_mixed(parsed.species_pct, parsed.species_top)
    inverted = invert_biomass_national(
        parsed.biomass_t_ha,
        effective_code,
        parsed.province,
        int(parsed.ecozone_code),
        caps=caps,
    )
    identity = {
        "province": parsed.province,
        "tile_id": parsed.tile_id,
        "row": parsed.row,
        "col": parsed.col,
        "species_code": effective_code,
        "requested_species_code": species_code,
        "donor_species_code": donor_code,
        "species_share": share,
        "mixed": mixed,
    }
    if not inverted["converged"]:
        return {
            **identity,
            "model_support": "donor" if donor_code else "supported",
            "vol_merch": None,
            "vol_total": None,
            "flags": (
                f"donor_model:{species_code}->{donor_code};non_converged"
                if donor_code
                else "non_converged"
            ),
            "roundtrip_agb_error": (
                float(inverted["roundtrip_agb_error"])
                if math.isfinite(float(inverted["roundtrip_agb_error"]))
                else None
            ),
            "inversion_error": str(inverted["error"]),
        }

    vol_merch = float(inverted["vol_merch"])
    vol_total = float(inverted["vol_total"])
    upper = INVERSION_BOUNDS[1] + 1e-6
    if not (
        math.isfinite(vol_merch)
        and math.isfinite(vol_total)
        and 0.0 <= vol_merch <= upper
        and 0.0 <= vol_total <= upper
        and vol_merch <= vol_total + 1e-9
    ):
        return {
            **identity,
            "model_support": "donor" if donor_code else "supported",
            "vol_merch": None,
            "vol_total": None,
            "flags": (
                f"donor_model:{species_code}->{donor_code};volume_bounds_violation"
                if donor_code
                else "volume_bounds_violation"
            ),
            "roundtrip_agb_error": float(inverted["roundtrip_agb_error"]),
            "inversion_error": (
                f"inverted volumes outside {INVERSION_BOUNDS}: "
                f"merch={vol_merch}, total={vol_total}"
            ),
        }

    flags = ["ok"]
    if donor_code:
        flags.append(f"donor_model:{species_code}->{donor_code}")
    if inverted["monotonic_override"]:
        flags.append("monotonic_override")
    if mixed:
        flags.append("mixed_stand")
    return {
        **identity,
        "model_support": "donor" if donor_code else "supported",
        "vol_merch": vol_merch,
        "vol_total": vol_total,
        "flags": ";".join(flags),
        "roundtrip_agb_error": float(inverted["roundtrip_agb_error"]),
        "inversion_error": "",
    }


def _flag_category(flag: str) -> str:
    return flag.split(":", 1)[0]


def _range_record(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "min": ordered[0],
        "p05": ordered[int(0.05 * (len(ordered) - 1))],
        "median": ordered[len(ordered) // 2],
        "p95": ordered[int(0.95 * (len(ordered) - 1))],
        "max": ordered[-1],
    }


def invert_sample_rows(
    rows: Iterable[Mapping[str, Any]],
    ecozone_lookup: EcozoneLookup,
    *,
    caps: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Annotate every SCANFI sample row with volumes and explicit flags.

    Unlike the BC-only ``build_inversion_rows``, this function does not drop
    failed rows: the CSV keeps the pixel and marks why no volume exists.
    """
    annotations: list[dict[str, Any]] = []
    flag_counts: dict[str, int] = {}
    flag_combination_counts: dict[str, int] = {}
    unsupported_by_species: dict[str, int] = {}
    unsupported_by_province_ecozone: dict[str, int] = {}
    unsupported_by_reason: dict[str, int] = {}
    non_converged_by_pair: dict[str, int] = {}
    monotonic_override_by_pair: dict[str, int] = {}
    donor_by_code: dict[str, int] = {}
    species_code_counts: dict[str, int] = {}
    roundtrip_errors: list[float] = []
    merch_values: list[float] = []
    total_values: list[float] = []
    input_rows = 0
    inverted_rows = 0
    donor_rows = 0

    for index, row in enumerate(rows, start=2):
        input_rows += 1
        context = f"row {index}"
        parsed = _parse_sample_row(row, context, ecozone_lookup)
        annotation = _annotate_row(parsed, caps=caps)
        annotations.append(annotation)
        flags = [flag for flag in annotation["flags"].split(";") if flag]
        for flag in flags:
            category = _flag_category(flag)
            flag_counts[category] = flag_counts.get(category, 0) + 1
        combination = ";".join(flags)
        flag_combination_counts[combination] = (
            flag_combination_counts.get(combination, 0) + 1
        )
        donor_flag = next(
            (flag for flag in flags if flag.startswith("donor_model:")), None
        )
        if donor_flag is not None:
            donor_rows += 1
            donor_by_code[donor_flag] = donor_by_code.get(donor_flag, 0) + 1

        if "ok" not in flags:
            if any(flag.startswith("unsupported_model") for flag in flags):
                species = parsed.species_top
                unsupported_by_species[species] = (
                    unsupported_by_species.get(species, 0) + 1
                )
                reason_flag = next(
                    flag for flag in flags if flag.startswith("unsupported_model")
                )
                unsupported_by_reason[reason_flag] = (
                    unsupported_by_reason.get(reason_flag, 0) + 1
                )
                pair = f"{parsed.province}|{parsed.ecozone}|{species}"
                unsupported_by_province_ecozone[pair] = (
                    unsupported_by_province_ecozone.get(pair, 0) + 1
                )
            elif "non_converged" in flags:
                pair = (
                    f"{annotation['species_code']}@"
                    f"{parsed.province}/ecozone{parsed.ecozone_code}"
                )
                non_converged_by_pair[pair] = (
                    non_converged_by_pair.get(pair, 0) + 1
                )
            continue

        inverted_rows += 1
        if "monotonic_override" in flags:
            pair = (
                f"{annotation['species_code']}@"
                f"{parsed.province}/ecozone{parsed.ecozone_code}"
            )
            monotonic_override_by_pair[pair] = (
                monotonic_override_by_pair.get(pair, 0) + 1
            )
        code = str(annotation["species_code"])
        species_code_counts[code] = species_code_counts.get(code, 0) + 1
        roundtrip_errors.append(float(annotation["roundtrip_agb_error"]))
        merch_values.append(float(annotation["vol_merch"]))
        total_values.append(float(annotation["vol_total"]))

    ordered_errors = sorted(roundtrip_errors)
    summary: dict[str, Any] = {
        "input_rows": input_rows,
        "inverted_rows": inverted_rows,
        "failed_rows": input_rows - inverted_rows,
        "donor_rows": donor_rows,
        "donor_by_code": dict(sorted(donor_by_code.items())),
        "flag_counts": dict(sorted(flag_counts.items())),
        "flag_combination_counts": dict(
            sorted(flag_combination_counts.items())
        ),
        "unsupported_by_species": dict(sorted(unsupported_by_species.items())),
        "unsupported_by_reason": dict(sorted(unsupported_by_reason.items())),
        "unsupported_by_province_ecozone": dict(
            sorted(unsupported_by_province_ecozone.items())
        ),
        "non_converged_by_pair": dict(sorted(non_converged_by_pair.items())),
        "monotonic_override_by_pair": dict(
            sorted(monotonic_override_by_pair.items())
        ),
        "species_code_counts": dict(sorted(species_code_counts.items())),
        "round_trip_agb": {
            "max_abs_rel_error": ordered_errors[-1] if ordered_errors else None,
            "median_abs_rel_error": (
                ordered_errors[len(ordered_errors) // 2]
                if ordered_errors
                else None
            ),
            "tolerance": ROUND_TRIP_TOLERANCE,
        },
        "volume_ranges_m3ha": {
            "vol_merch": _range_record(merch_values) if merch_values else None,
            "vol_total": _range_record(total_values) if total_values else None,
        },
        "caps": caps,
        "parameter_manifest": parameter_manifest(),
    }
    return annotations, summary
