"""National Forest Inventory volume-to-biomass conversion (Boudewyn et al. 2007).

This module is an independent Python port of the published equations, not a
translation of the R reference source.  It is data-driven: all coefficients are
read from the NFI parameter CSVs under ``parameters/``.

The default ``caps=True`` applies the Table 7 proportion bounds followed by
renormalization, matching the current R reference implementation.  Set
``caps=False`` to reproduce the legacy web servlet's uncapped Table 6
proportions.  The choice is explicit and recorded in the returned metadata
where relevant.

Volumes are gross merchantable volume (net merchantable in British Columbia),
in cubic metres per hectare.  Biomass is oven-dry tonnes per hectare.  The
model output is live above-ground tree biomass; dead-tree biomass (Table 3a)
is not part of this API.
"""

from __future__ import annotations

import csv
import hashlib
import itertools
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

__all__ = [
    "NFIModelError",
    "NFIParameterError",
    "invert_agb_to_volume",
    "invert_total_to_merchantable",
    "load_parameters",
    "parameter_manifest",
    "v2b",
    "vol_total_to_merchantable",
]

DEFAULT_PARAMETER_DIR = Path(__file__).resolve().parent / "parameters"

PROVINCES = frozenset(
    {"AB", "BC", "MB", "NB", "NL", "NT", "NS", "NU", "ON", "PE", "QC", "SK", "YT"}
)

PARAMETER_FILES = {
    "B3": "appendix2_table3.csv",
    "B4": "appendix2_table4.csv",
    "B5": "appendix2_table5.csv",
    "B6_vol": "appendix2_table6.csv",
    "B7_vol": "appendix2_table7.csv",
    "B14": "appendix6_table14.csv",
}

PARAMETER_COLUMNS = {
    "B3": ("juris_id", "ecozone", "genus", "species", "variety", "a", "b"),
    "B4": (
        "juris_id",
        "ecozone",
        "genus",
        "species",
        "variety",
        "a",
        "b",
        "k",
        "cap",
    ),
    "B5": ("juris_id", "ecozone", "genus", "a", "b", "k", "cap"),
    "B6_vol": (
        "juris_id",
        "ecozone",
        "genus",
        "species",
        "variety",
        "a1",
        "a2",
        "a3",
        "b1",
        "b2",
        "b3",
        "c1",
        "c2",
        "c3",
    ),
    "B7_vol": (
        "juris_id",
        "ecozone",
        "genus",
        "species",
        "variety",
        "p_sw_low",
        "p_sb_low",
        "p_br_low",
        "p_fl_low",
        "p_sw_high",
        "p_sb_high",
        "p_br_high",
        "p_fl_high",
    ),
    "B14": (
        "juris_id",
        "ecozone",
        "canfi_genus",
        "a",
        "b",
        "c",
        "k",
        "volmin",
    ),
}

SPECIES_KEY = ("juris_id", "ecozone", "genus", "species", "variety")
GENUS_KEY = ("juris_id", "ecozone", "genus")
SPECIES_PATTERN = r"^[A-Z]{4}\.(?:[A-Z]{3}|SPP)(?:\.[A-Z]{3})?$"


class NFIParameterError(ValueError):
    """Raised when the parameter tables are missing, malformed, or ambiguous."""


class NFIModelError(ValueError):
    """Raised when an input cannot be mapped to a valid published model."""


@dataclass(frozen=True)
class ParameterSet:
    """Loaded NFI coefficient tables indexed by their model keys."""

    tables: Mapping[str, Mapping[tuple, Mapping[str, Any]]]
    canfi_genus_to_genus: Mapping[str, str]


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if value == "" or value.upper() == "NA":
        return None
    return value


def _number(value: str | None, *, table: str, row: int, column: str) -> float:
    cleaned = _clean(value)
    if cleaned is None:
        raise NFIParameterError(
            f"{table} row {row}: missing numeric value for {column!r}"
        )
    try:
        number = float(cleaned)
    except ValueError as exc:
        raise NFIParameterError(
            f"{table} row {row}: invalid numeric value for {column!r}: {value!r}"
        ) from exc
    if not math.isfinite(number):
        raise NFIParameterError(
            f"{table} row {row}: non-finite numeric value for {column!r}: {value!r}"
        )
    return number


def _read_csv(path: Path, table: str) -> list[dict[str, str]]:
    if not path.is_file():
        raise NFIParameterError(f"missing {table} parameter file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = tuple(reader.fieldnames or ())
        missing = sorted(set(PARAMETER_COLUMNS[table]).difference(fieldnames))
        if missing:
            raise NFIParameterError(
                f"{table} parameter file {path.name} missing columns: "
                f"{', '.join(missing)}"
            )
        return [
            {key: _clean(value) for key, value in row.items()}
            for row in reader
        ]


def _index_table(
    rows: Iterable[Mapping[str, str]],
    key_columns: tuple[str, ...],
    table: str,
) -> dict[tuple, Mapping[str, str]]:
    indexed: dict[tuple, Mapping[str, str]] = {}
    metadata = {
        "component",
        "source_table",
        "ecozone_name_en",
        "ecozone_name_fr",
        "canfi_species",
        "canfi_genus",
    }
    for row_number, row in enumerate(rows, start=2):
        key = tuple(row.get(column) for column in key_columns)
        if key not in indexed:
            indexed[key] = row
            continue
        stored = {k: v for k, v in indexed[key].items() if k not in metadata}
        current = {k: v for k, v in row.items() if k not in metadata}
        if stored != current:
            indexed[key] = {"__ambiguous__": "true", "_rows": [indexed[key], row]}
    return indexed


@lru_cache(maxsize=8)
def _load_parameters_cached(parameter_dir: str) -> ParameterSet:
    root = Path(parameter_dir)
    b5_rows = _read_csv(root / PARAMETER_FILES["B5"], "B5")
    canfi_to_genus = {
        row["canfi_genus"]: row["genus"]
        for row in b5_rows
        if row.get("canfi_genus") and row.get("genus")
    }

    b14_rows = _read_csv(root / PARAMETER_FILES["B14"], "B14")
    for row in b14_rows:
        if not row.get("genus"):
            row["genus"] = canfi_to_genus.get(row.get("canfi_genus"))

    tables: dict[str, Mapping[tuple, Mapping[str, str]]] = {
        "B3": _index_table(
            _read_csv(root / PARAMETER_FILES["B3"], "B3"), SPECIES_KEY, "B3"
        ),
        "B4": _index_table(
            _read_csv(root / PARAMETER_FILES["B4"], "B4"), SPECIES_KEY, "B4"
        ),
        "B5": _index_table(b5_rows, GENUS_KEY, "B5"),
        "B6_vol": _index_table(
            _read_csv(root / PARAMETER_FILES["B6_vol"], "B6_vol"),
            SPECIES_KEY,
            "B6_vol",
        ),
        "B7_vol": _index_table(
            _read_csv(root / PARAMETER_FILES["B7_vol"], "B7_vol"),
            SPECIES_KEY,
            "B7_vol",
        ),
        "B14": _index_table(b14_rows, GENUS_KEY, "B14"),
    }
    return ParameterSet(tables=tables, canfi_genus_to_genus=canfi_to_genus)


def load_parameters(parameter_dir: str | Path | None = None) -> ParameterSet:
    """Load and index the NFI coefficient tables.

    Parameters
    ----------
    parameter_dir:
        Directory containing the CSV files named in :data:`PARAMETER_FILES`.
        Defaults to the package's ``parameters/`` directory.
    """
    root = DEFAULT_PARAMETER_DIR if parameter_dir is None else Path(parameter_dir)
    return _load_parameters_cached(str(root.resolve()))


def parameter_manifest(
    parameter_dir: str | Path | None = None,
) -> dict[str, dict[str, int | str]]:
    """Return row counts and SHA-256 digests for the parameter CSVs."""
    root = DEFAULT_PARAMETER_DIR if parameter_dir is None else Path(parameter_dir)
    manifest: dict[str, dict[str, int | str]] = {}
    for table, filename in PARAMETER_FILES.items():
        path = root / filename
        if not path.is_file():
            raise NFIParameterError(f"missing {table} parameter file: {path}")
        with path.open("rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            row_count = sum(1 for _ in csv.DictReader(handle))
        manifest[table] = {
            "file": filename,
            "rows": row_count,
            "sha256": digest,
        }
    return manifest


def _standardize_species_code(code: str) -> str:
    text = re.sub(r"[^A-Z0-9.]", "", str(code).strip().upper())
    if re.fullmatch(r"[A-Z]{7}", text):
        text = f"{text[:4]}.{text[4:]}"
    elif re.fullmatch(r"[A-Z]{10}", text):
        text = f"{text[:4]}.{text[4:7]}.{text[7:]}"
    if not re.fullmatch(SPECIES_PATTERN, text):
        raise NFIModelError(
            f"unrecognized species code {code!r}; expected an NFI code such as "
            "'PICE.GLA', 'PICE.SPP', or 'PICE.MAR.AAA'"
        )
    return text


def _standardize_jurisdiction(jurisdiction: str) -> str:
    code = str(jurisdiction).strip().upper()
    if code not in PROVINCES:
        raise NFIModelError(
            f"unknown jurisdiction {jurisdiction!r}; expected one of "
            f"{', '.join(sorted(PROVINCES))}"
        )
    return code


def _standardize_ecozone(ecozone: int | str) -> str:
    try:
        code = int(ecozone)
    except (TypeError, ValueError) as exc:
        raise NFIModelError(
            f"ecozone must be an integer from 1 to 15, got {ecozone!r}"
        ) from exc
    if code not in range(1, 16):
        raise NFIModelError(f"ecozone must be from 1 to 15, got {code}")
    return str(code)


def _model_key(
    species: str, jurisdiction: str, ecozone: int | str
) -> tuple[str, str, str, str, str | None]:
    species_nfi = _standardize_species_code(species)
    jur = _standardize_jurisdiction(jurisdiction)
    eco = _standardize_ecozone(ecozone)
    parts = species_nfi.split(".")
    genus, spp = parts[0], parts[1]
    variety = parts[2] if len(parts) > 2 else None
    return jur, eco, genus, spp, variety


def _fetch_species(
    parameters: ParameterSet,
    table: str,
    genus: str,
    species: str,
    variety: str | None,
    jurisdiction: str,
    ecozone: str,
) -> Mapping[str, Any]:
    for key in (
        (jurisdiction, ecozone, genus, species, variety),
        (jurisdiction, ecozone, genus, species, None),
    ):
        row = parameters.tables[table].get(key)
        if row is None:
            continue
        if row.get("__ambiguous__"):
            raise NFIParameterError(
                f"ambiguous {table} parameters for {genus}.{species} in "
                f"{jurisdiction}/ecozone {ecozone}: multiple CANFI species codes "
                "carry different coefficients"
            )
        return row
    raise NFIModelError(
        f"no {table} parameters for {genus}.{species}"
        + (f".{variety}" if variety else "")
        + f" in {jurisdiction}/ecozone {ecozone}"
    )


def _fetch_genus(
    parameters: ParameterSet,
    table: str,
    genus: str,
    jurisdiction: str,
    ecozone: str,
) -> Mapping[str, Any] | None:
    row = parameters.tables[table].get((jurisdiction, ecozone, genus))
    if row is not None and row.get("__ambiguous__"):
        raise NFIParameterError(
            f"ambiguous {table} parameters for genus {genus} in "
            f"{jurisdiction}/ecozone {ecozone}"
        )
    return row


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def _pow_nonnegative(value: float, exponent: float) -> float:
    if value == 0.0:
        if exponent < 0.0:
            return math.inf
        if exponent == 0.0:
            return 1.0
        return 0.0
    return value**exponent


def _stem_biomass(
    volume: float,
    species: str,
    jurisdiction: str,
    ecozone: int | str,
) -> dict[str, Any]:
    parameters = load_parameters()
    jur, eco, genus, spp, variety = _model_key(species, jurisdiction, ecozone)
    p3 = _fetch_species(parameters, "B3", genus, spp, variety, jur, eco)
    p4 = _fetch_species(parameters, "B4", genus, spp, variety, jur, eco)

    b_m = _number(p3["a"], table="B3", row=0, column="a") * _pow_nonnegative(
        volume, _number(p3["b"], table="B3", row=0, column="b")
    )
    factor_nm = _number(p4["k"], table="B4", row=0, column="k") + _number(
        p4["a"], table="B4", row=0, column="a"
    ) * _pow_nonnegative(b_m, _number(p4["b"], table="B4", row=0, column="b"))
    cap_nm = _number(p4["cap"], table="B4", row=0, column="cap")
    factor_nm = min(factor_nm, cap_nm)
    b_nm = factor_nm * b_m
    b_n = b_nm - b_m

    p5 = _fetch_genus(parameters, "B5", genus, jur, eco)
    has_sapling = p5 is not None and all(
        p5.get(column) is not None for column in ("a", "b", "k")
    )
    if has_sapling:
        factor_s = _number(p5["k"], table="B5", row=0, column="k") + _number(
            p5["a"], table="B5", row=0, column="a"
        ) * _pow_nonnegative(
            b_nm, _number(p5["b"], table="B5", row=0, column="b")
        )
        cap_s = _number(p5["cap"], table="B5", row=0, column="cap")
        factor_s = min(factor_s, cap_s)
        b_s = factor_s * b_nm - b_nm
    else:
        factor_s = None
        b_s = 0.0

    return {
        "b_m": b_m,
        "b_n": b_n,
        "b_nm": b_nm,
        "b_s": b_s,
        "f_nm": factor_nm,
        "f_s": factor_s,
        "has_sapling": has_sapling,
        "b_stem_total": b_nm + b_s,
    }


def _component_proportions(
    volume: float,
    species: str,
    jurisdiction: str,
    ecozone: int | str,
    *,
    caps: bool,
) -> dict[str, float]:
    parameters = load_parameters()
    jur, eco, genus, spp, variety = _model_key(species, jurisdiction, ecozone)
    p6 = _fetch_species(parameters, "B6_vol", genus, spp, variety, jur, eco)
    log_volume = math.log(volume + 5.0)

    exp_a = math.exp(
        _number(p6["a1"], table="B6", row=0, column="a1")
        + _number(p6["a2"], table="B6", row=0, column="a2") * volume
        + _number(p6["a3"], table="B6", row=0, column="a3") * log_volume
    )
    exp_b = math.exp(
        _number(p6["b1"], table="B6", row=0, column="b1")
        + _number(p6["b2"], table="B6", row=0, column="b2") * volume
        + _number(p6["b3"], table="B6", row=0, column="b3") * log_volume
    )
    exp_c = math.exp(
        _number(p6["c1"], table="B6", row=0, column="c1")
        + _number(p6["c2"], table="B6", row=0, column="c2") * volume
        + _number(p6["c3"], table="B6", row=0, column="c3") * log_volume
    )
    denominator = 1.0 + exp_a + exp_b + exp_c
    proportions = {
        "p_sw": 1.0 / denominator,
        "p_sb": exp_a / denominator,
        "p_br": exp_b / denominator,
        "p_fl": exp_c / denominator,
    }

    if not caps:
        return proportions

    p7 = _fetch_species(parameters, "B7_vol", genus, spp, variety, jur, eco)
    bounds = {
        "p_sw": ("p_sw_low", "p_sw_high"),
        "p_sb": ("p_sb_low", "p_sb_high"),
        "p_br": ("p_br_low", "p_br_high"),
        "p_fl": ("p_fl_low", "p_fl_high"),
    }
    for component, (low_column, high_column) in bounds.items():
        low = _number(p7[low_column], table="B7", row=0, column=low_column)
        high = _number(p7[high_column], table="B7", row=0, column=high_column)
        proportions[component] = _clamp(proportions[component], low, high)
    total = sum(proportions.values())
    return {component: value / total for component, value in proportions.items()}


def v2b(
    vol_merchantable: float,
    species: str,
    jurisdiction: str,
    ecozone: int | str,
    *,
    caps: bool = True,
    include_props: bool = False,
    include_intermediates: bool = False,
) -> dict[str, Any]:
    """Convert gross merchantable volume to live above-ground biomass.

    Parameters
    ----------
    vol_merchantable:
        Gross merchantable volume (net merchantable in BC), m3/ha.
    species:
        NFI species code, for example ``"PSEU.MEN"`` or ``"PINU.CON"``.
    jurisdiction:
        Two-letter province/territory code.
    ecozone:
        Integer ecozone code from 1 to 15.
    caps:
        If true (default), clamp component proportions to the Table 7 bounds
        and renormalize.  If false, return the raw Table 6 proportions, which
        reproduces the legacy web servlet.  This is a model-choice switch.
    include_props:
        Include ``p_sw``, ``p_sb``, ``p_br``, and ``p_fl`` in the result.
    include_intermediates:
        Include stem-biomass intermediates and expansion factors.

    Returns
    -------
    dict
        ``b_total``, ``b_bark``, ``b_branches``, ``b_foliage`` and optional
        proportions/intermediates.  ``b_total`` is live above-ground biomass.
    """
    try:
        volume = float(vol_merchantable)
    except (TypeError, ValueError) as exc:
        raise NFIModelError(
            f"vol_merchantable must be numeric, got {vol_merchantable!r}"
        ) from exc
    if not math.isfinite(volume):
        raise NFIModelError(
            f"vol_merchantable must be finite, got {vol_merchantable!r}"
        )
    if volume < 0.0:
        raise NFIModelError(
            f"vol_merchantable must be non-negative, got {vol_merchantable!r}"
        )

    stem = _stem_biomass(volume, species, jurisdiction, ecozone)
    proportions = _component_proportions(
        volume, species, jurisdiction, ecozone, caps=caps
    )
    b_total = stem["b_stem_total"] / proportions["p_sw"]
    result: dict[str, Any] = {
        "b_total": b_total,
        "b_bark": b_total * proportions["p_sb"],
        "b_branches": b_total * proportions["p_br"],
        "b_foliage": b_total * proportions["p_fl"],
    }
    if include_props:
        result.update(proportions)
    if include_intermediates:
        result.update(stem)
    return result


def _table14_row(
    species: str, jurisdiction: str, ecozone: int | str
) -> Mapping[str, Any]:
    parameters = load_parameters()
    jur, eco, genus, _spp, _variety = _model_key(species, jurisdiction, ecozone)
    row = _fetch_genus(parameters, "B14", genus, jur, eco)
    if row is None:
        raise NFIModelError(
            f"no B14 total-to-merchantable parameters for genus {genus} in "
            f"{jur}/ecozone {eco}"
        )
    return row


def vol_total_to_merchantable(
    vol_total: float,
    species: str,
    jurisdiction: str,
    ecozone: int | str,
    *,
    include_props: bool = False,
) -> dict[str, float]:
    """Convert total live-tree volume to gross merchantable volume.

    Implements Appendix 6 / Table 14 of Boudewyn et al. (2007).
    """
    try:
        volume = float(vol_total)
    except (TypeError, ValueError) as exc:
        raise NFIModelError(f"vol_total must be numeric, got {vol_total!r}") from exc
    if not math.isfinite(volume) or volume < 0.0:
        raise NFIModelError(
            f"vol_total must be finite and non-negative, got {vol_total!r}"
        )

    row = _table14_row(species, jurisdiction, ecozone)
    proportion = _number(row["k"], table="B14", row=0, column="k") + _number(
        row["a"], table="B14", row=0, column="a"
    ) * (
        1.0
        - math.exp(
            _number(row["b"], table="B14", row=0, column="b") * volume
        )
    ) ** _number(row["c"], table="B14", row=0, column="c")
    proportion = _clamp(proportion, 0.0, 1.0)
    result = {"vol_merchantable": proportion * volume}
    if include_props:
        result["prop_merch"] = proportion
    return result


def _bisect(
    function,
    target: float,
    lower: float,
    upper: float,
    *,
    tolerance: float,
    max_iterations: int,
) -> tuple[float, int, bool]:
    f_lower = function(lower)
    f_upper = function(upper)
    if target < f_lower - tolerance or target > f_upper + tolerance:
        raise NFIModelError(
            f"target {target:g} is outside the bracket [{lower:g}, {upper:g}] "
            f"with model values [{f_lower:g}, {f_upper:g}]"
        )
    for iteration in range(1, max_iterations + 1):
        midpoint = 0.5 * (lower + upper)
        value = function(midpoint)
        if (
            abs(value - target) <= tolerance * max(1.0, abs(target))
            or upper - lower <= tolerance * max(1.0, upper)
        ):
            return midpoint, iteration, True
        if value < target:
            lower = midpoint
        else:
            upper = midpoint
    return 0.5 * (lower + upper), max_iterations, False


def _is_monotone(function, lower: float, upper: float, samples: int = 257) -> bool:
    values = [
        function(lower + (upper - lower) * index / (samples - 1))
        for index in range(samples)
    ]
    for left, right in itertools.pairwise(values):
        if right < left - 1e-9 * max(1.0, abs(left)):
            return False
    return True


def invert_agb_to_volume(
    agb: float,
    species: str,
    jurisdiction: str,
    ecozone: int | str,
    *,
    caps: bool = True,
    lower: float = 0.0,
    upper: float = 2000.0,
    tolerance: float = 1e-12,
    max_iterations: int = 200,
    check_monotonic: bool = True,
) -> dict[str, Any]:
    """Invert live above-ground biomass for gross merchantable volume.

    Returns ``vol_merchantable``, ``value_check``, ``converged``,
    ``monotonic``, ``iterations``, and ``error``.  On failure the volume is
    ``nan`` and ``converged`` is false; no extrapolated value is returned.
    """
    try:
        target = float(agb)
    except (TypeError, ValueError) as exc:
        raise NFIModelError(f"agb must be numeric, got {agb!r}") from exc
    if not math.isfinite(target) or target < 0.0:
        raise NFIModelError(f"agb must be finite and non-negative, got {agb!r}")
    if not (0.0 <= lower < upper):
        raise NFIModelError(f"invalid search bounds: [{lower}, {upper}]")

    if target == 0.0:
        return {
            "vol_merchantable": 0.0,
            "value_check": 0.0,
            "converged": True,
            "monotonic": True,
            "iterations": 0,
            "error": "",
        }

    def biomass(volume: float) -> float:
        return v2b(
            volume, species, jurisdiction, ecozone, caps=caps
        )["b_total"]

    monotonic = False
    try:
        monotonic = _is_monotone(biomass, lower, upper) if check_monotonic else True
        if not monotonic:
            raise NFIModelError("AGB is not monotone over the search bounds")
        volume, iterations, converged = _bisect(
            biomass,
            target,
            lower,
            upper,
            tolerance=tolerance,
            max_iterations=max_iterations,
        )
    except NFIModelError as exc:
        return {
            "vol_merchantable": float("nan"),
            "value_check": float("nan"),
            "converged": False,
            "monotonic": monotonic,
            "iterations": 0,
            "error": str(exc),
        }

    return {
        "vol_merchantable": volume,
        "value_check": biomass(volume),
        "converged": converged,
        "monotonic": monotonic,
        "iterations": iterations,
        "error": "" if converged else "bisection did not converge",
    }


def invert_total_to_merchantable(
    vol_merchantable: float,
    species: str,
    jurisdiction: str,
    ecozone: int | str,
    *,
    lower: float = 0.0,
    upper: float = 2000.0,
    tolerance: float = 1e-12,
    max_iterations: int = 200,
    check_monotonic: bool = True,
) -> dict[str, Any]:
    """Invert gross merchantable volume for total live-tree volume."""
    try:
        target = float(vol_merchantable)
    except (TypeError, ValueError) as exc:
        raise NFIModelError(
            f"vol_merchantable must be numeric, got {vol_merchantable!r}"
        ) from exc
    if not math.isfinite(target) or target < 0.0:
        raise NFIModelError(
            f"vol_merchantable must be finite and non-negative, got "
            f"{vol_merchantable!r}"
        )
    if not (0.0 <= lower < upper):
        raise NFIModelError(f"invalid search bounds: [{lower}, {upper}]")

    if target == 0.0:
        return {
            "vol_total": 0.0,
            "value_check": 0.0,
            "converged": True,
            "monotonic": True,
            "iterations": 0,
            "error": "",
        }

    def merchantable(volume: float) -> float:
        return vol_total_to_merchantable(
            volume, species, jurisdiction, ecozone
        )["vol_merchantable"]

    monotonic = False
    try:
        monotonic = (
            _is_monotone(merchantable, lower, upper) if check_monotonic else True
        )
        if not monotonic:
            raise NFIModelError(
                "merchantable volume is not monotone over the search bounds"
            )
        volume, iterations, converged = _bisect(
            merchantable,
            target,
            lower,
            upper,
            tolerance=tolerance,
            max_iterations=max_iterations,
        )
    except NFIModelError as exc:
        return {
            "vol_total": float("nan"),
            "value_check": float("nan"),
            "converged": False,
            "monotonic": monotonic,
            "iterations": 0,
            "error": str(exc),
        }

    return {
        "vol_total": volume,
        "value_check": merchantable(volume),
        "converged": converged,
        "monotonic": monotonic,
        "iterations": iterations,
        "error": "" if converged else "bisection did not converge",
    }
