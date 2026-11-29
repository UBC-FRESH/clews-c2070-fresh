"""Deterministic ecological domains for the RSYC v2 transform.

The module deliberately has no implicit fallback: a curve that cannot be
matched from province, BEC zone, QC ``dom_bio``, province x ecozone,
ecozone/ecoprovince and species group is assigned the explicit ``unknown``
domain.  All rules live in ``domains.json`` so the mapping is reviewable and
reproducible.

Resolution order
----------------
1. BEC zone (BC) or QC ``dom_bio`` name, when supplied.
2. Province x ecozone rule for the national domains (for example NB Atlantic
   Maritime conifer -> ``atlantic``).
3. Ecozone / ecoprovince fallback for tiles without a BEC/``dom_bio`` label.
4. ``unknown``.

Boreal zones are split by species group: a deciduous-leading curve in the
legacy BC/QC Boreal Plains/Cordillera domain is ``boreal_mixedwood``;
conifer-leading curves stay in ``boreal_spruce_fir``.  The new national boreal
Shield domains keep species group as a separate axis so their level can be
calibrated by group.  Coastal CWH/CDF/MH is always ``coastal``, including its
deciduous curves, because the BC coastal hardwood evidence is a coastal
population rather than a temperate-hardwood population.  Atlantic Maritime
deciduous curves map to ``temperate_hardwood`` and conifer curves to
``atlantic`` outside Quebec.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

CONFIG_PATH = Path(__file__).with_name("domains.json")

DOMAIN_UNKNOWN = "unknown"


class DomainError(RuntimeError):
    """Raised when a domain assignment is ambiguous or malformed."""


@dataclass(frozen=True)
class Domain:
    """One reviewable domain definition."""

    domain_id: str
    description: str
    bec_zones: tuple[str, ...]
    qc_dom_bio: tuple[str, ...]
    ecozones: tuple[str, ...]
    ecoprovinces: tuple[str, ...]


def _load_config(path: Path = CONFIG_PATH) -> dict:
    if not path.exists():
        raise DomainError(f"domain config not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


_CONFIG = _load_config()

DOMAINS: tuple[Domain, ...] = tuple(
    Domain(
        domain_id=item["id"],
        description=item["description"],
        bec_zones=tuple(item.get("bec_zones", ())),
        qc_dom_bio=tuple(item.get("qc_dom_bio", ())),
        ecozones=tuple(item.get("ecozones", ())),
        ecoprovinces=tuple(item.get("ecoprovinces", ())),
    )
    for item in _CONFIG["domains"]
)
DOMAIN_IDS: tuple[str, ...] = tuple(domain.domain_id for domain in DOMAINS)
BOREAL_DOMAINS: frozenset[str] = frozenset(_CONFIG["boreal_domains"])
BOREAL_CONIFER_DOMAINS: frozenset[str] = frozenset(
    _CONFIG["boreal_conifer_domains"]
)
BOREAL_MIXEDWOOD_GROUP = "deciduous"

def _normalise_key(value: str) -> str:
    return " ".join(str(value).strip().lower().replace("_", " ").split())


_BEC_RULES: dict[str, str] = {
    str(key).upper(): str(value) for key, value in _CONFIG["bec_zone_rules"].items()
}
_QC_DOM_BIO_RULES: dict[str, str] = {
    _normalise_key(key): str(value)
    for key, value in _CONFIG["qc_dom_bio_rules"].items()
}
_ECOZONE_RULES: dict[str, str] = {
    _normalise_key(key): str(value) for key, value in _CONFIG["ecozone_rules"].items()
}
_ECOPROVINCE_RULES: dict[str, str] = {
    _normalise_key(key): str(value)
    for key, value in _CONFIG["ecoprovince_rules"].items()
}
_PROVINCE_ECOZONE_RULES: dict[tuple[str, str], str] = {
    (str(key).split("|", 1)[0].strip().upper(), _normalise_key(str(key).split("|", 1)[1])): str(value)
    for key, value in _CONFIG["province_ecozone_rules"].items()
}
_GROUP_ALIASES: dict[str, str] = {
    _normalise_key(key): str(value)
    for key, value in _CONFIG["species_group_aliases"].items()
}
_BC_TILE_BEC: dict[str, str] = {
    str(key): str(value).upper() for key, value in _CONFIG["bc_tile_bec"].items()
}
_QC_TILE_DOM_BIO: dict[str, str] = {
    str(key): str(value) for key, value in _CONFIG["qc_tile_dom_bio"].items()
}

_KNOWN_DOMAINS = frozenset(DOMAIN_IDS)
if DOMAIN_UNKNOWN not in _KNOWN_DOMAINS:
    raise DomainError("config must define the explicit 'unknown' domain")
_rule_targets = (
    set(_BEC_RULES.values())
    | set(_QC_DOM_BIO_RULES.values())
    | set(_ECOZONE_RULES.values())
    | set(_ECOPROVINCE_RULES.values())
    | set(_PROVINCE_ECOZONE_RULES.values())
)
if _rule_targets - _KNOWN_DOMAINS:
    raise DomainError(f"rules point at undefined domains: {_rule_targets - _KNOWN_DOMAINS}")


def harmonise_group(species_group: str | None) -> str:
    """Map native BC/QC species-group labels to the v2 group vocabulary."""
    if species_group is None:
        return "unknown"
    key = _normalise_key(species_group)
    mapped = _GROUP_ALIASES.get(key)
    if mapped is None:
        return key.replace(" ", "_")
    return mapped


def _apply_species_split(domain: str, species_group: str | None) -> str:
    """Apply the explicit species-dependent domain splits.

    The coastal split is deliberately species-driven, not BEC-driven: CWH
    spruce and CWH fir have different V100 levels and must not share a ratio
    profile.  Non-spruce/fir coastal groups stay in the generic ``coastal``
    domain.  Atlantic Maritime is split into its deciduous hardwood and
    conifer components so that the QC hardwood model is not applied to
    Acadian conifer curves.
    """
    if domain == "atlantic" and harmonise_group(species_group) == "deciduous":
        return "temperate_hardwood"
    if domain != "coastal":
        return domain
    native = str(species_group or "").strip().lower()
    if native in {"spruce", "pice.gla", "pice.mar"} or native.startswith("pice."):
        return "coastal_spruce"
    if native in {"fir", "abie.bal", "abies"} or native.startswith("abie."):
        return "coastal_fir"
    return domain


def _domain_for_bec(bec_zone: str, group: str) -> str | None:
    domain = _BEC_RULES.get(str(bec_zone).strip().upper())
    if domain is None:
        return None
    if domain in BOREAL_CONIFER_DOMAINS and group == BOREAL_MIXEDWOOD_GROUP:
        return "boreal_mixedwood"
    return domain


def _domain_for_dom_bio(dom_bio: str, group: str) -> str | None:
    domain = _QC_DOM_BIO_RULES.get(_normalise_key(dom_bio))
    if domain is None:
        return None
    if domain in BOREAL_CONIFER_DOMAINS and group == BOREAL_MIXEDWOOD_GROUP:
        return "boreal_mixedwood"
    return domain


def _domain_for_province_ecozone(
    province: str, ecozone: str, group: str
) -> str | None:
    domain = _PROVINCE_ECOZONE_RULES.get(
        (str(province).strip().upper(), _normalise_key(ecozone))
    )
    if domain is None:
        return None
    if domain in BOREAL_CONIFER_DOMAINS and group == BOREAL_MIXEDWOOD_GROUP:
        return "boreal_mixedwood"
    return domain


def _domain_for_ecozone(ecozone: str, ecoprovince: str | None, group: str) -> str | None:
    domain = _ECOZONE_RULES.get(_normalise_key(ecozone))
    if domain is None and ecoprovince is not None:
        domain = _ECOPROVINCE_RULES.get(_normalise_key(ecoprovince))
    if domain is None:
        return None
    if domain in BOREAL_CONIFER_DOMAINS and group == BOREAL_MIXEDWOOD_GROUP:
        return "boreal_mixedwood"
    return domain


def assign_domain(
    *,
    province: str | None = None,
    bec_zone: str | None = None,
    dom_bio: str | None = None,
    ecozone: str | None = None,
    ecoprovince: str | None = None,
    species_group: str | None = None,
) -> str:
    """Return exactly one domain id for a curve, or the explicit ``unknown``.

    A BEC zone and a QC ``dom_bio`` that disagree raise :class:`DomainError`
    rather than silently preferring one source.  Province is used only through
    explicit province x ecozone rules; it never invents a default when no
    ecological label is present.
    """
    group = harmonise_group(species_group)
    candidates: list[tuple[str, str]] = []
    if bec_zone is not None and str(bec_zone).strip():
        domain = _domain_for_bec(str(bec_zone), group)
        if domain is not None:
            candidates.append(
                ("bec_zone", _apply_species_split(domain, species_group))
            )
    if dom_bio is not None and str(dom_bio).strip():
        domain = _domain_for_dom_bio(str(dom_bio), group)
        if domain is not None:
            candidates.append(
                ("dom_bio", _apply_species_split(domain, species_group))
            )
    if not candidates and ecozone is not None and str(ecozone).strip():
        province_domain = None
        if province is not None and str(province).strip():
            province_domain = _domain_for_province_ecozone(
                str(province), str(ecozone), group
            )
        if province_domain is not None:
            candidates.append(
                ("province_ecozone", _apply_species_split(province_domain, species_group))
            )
        else:
            domain = _domain_for_ecozone(str(ecozone), ecoprovince, group)
            if domain is not None:
                candidates.append(
                    ("ecozone", _apply_species_split(domain, species_group))
                )
    if not candidates:
        return DOMAIN_UNKNOWN
    distinct = {domain for _, domain in candidates}
    if len(distinct) > 1:
        details = ", ".join(f"{source}={domain}" for source, domain in candidates)
        raise DomainError(f"conflicting domain evidence: {details}")
    return distinct.pop()


def curve_domains(
    curves: pd.DataFrame,
    *,
    province_col: str = "province",
    species_col: str = "species",
    group_col: str = "species_group",
    bec_col: str | None = "bec_zone",
    dom_bio_col: str | None = "dom_bio",
    ecozone_col: str = "tile_ecozone",
    ecoprovince_col: str = "tile_ecoprovince",
) -> pd.Series:
    """Assign domains to a curve table, row by row, without fallback.

    BC curves without a BEC label use the committed dominant-BEC tile map
    derived from the BC PSP plot evidence.  QC curves without a ``dom_bio``
    label use the committed dominant-``dom_bio`` tile map derived from the QC
    PEP plot evidence.  If neither is available the ecozone/ecoprovince rule
    applies; otherwise the result is ``unknown``.
    """
    def _column(name: str | None) -> str | None:
        return name if name is not None and name in curves.columns else None

    bec_col = _column(bec_col)
    dom_bio_col = _column(dom_bio_col)
    ecozone_col = _column(ecozone_col) or ""
    ecoprovince_col = _column(ecoprovince_col) or ""
    group_col = _column(group_col) or ""
    province_col = _column(province_col) or ""
    records: list[str] = []
    for row in curves.itertuples(index=False):
        province = str(getattr(row, province_col)) if province_col else ""
        tile_id = str(getattr(row, "tile_id", ""))
        bec_zone = getattr(row, bec_col) if bec_col else None
        dom_bio = getattr(row, dom_bio_col) if dom_bio_col else None
        if province == "BC" and (bec_zone is None or pd.isna(bec_zone)):
            bec_zone = _BC_TILE_BEC.get(tile_id)
        if province == "QC" and (dom_bio is None or pd.isna(dom_bio)):
            dom_bio = _QC_TILE_DOM_BIO.get(tile_id)
        ecozone = getattr(row, ecozone_col) if ecozone_col else None
        ecoprovince = getattr(row, ecoprovince_col) if ecoprovince_col else None
        group = getattr(row, group_col) if group_col else None
        records.append(
            assign_domain(
                province=province,
                bec_zone=None if pd.isna(bec_zone) else str(bec_zone),
                dom_bio=None if pd.isna(dom_bio) else str(dom_bio),
                ecozone=None if pd.isna(ecozone) else str(ecozone),
                ecoprovince=None if pd.isna(ecoprovince) else str(ecoprovince),
                species_group=None if pd.isna(group) else str(group),
            )
        )
    return pd.Series(records, index=curves.index, name="domain")


def domain_counts(curves: pd.DataFrame, domain_col: str = "domain") -> pd.DataFrame:
    """Count curves and unique tiles by domain, including ``unknown``."""
    if domain_col not in curves.columns:
        raise DomainError(f"missing domain column: {domain_col}")
    frame = curves.copy()
    if "tile_id" not in frame.columns:
        frame["tile_id"] = frame.index.astype(str)
    counts = (
        frame.groupby(domain_col, dropna=False)
        .agg(curves=("tile_id", "size"), tiles=("tile_id", "nunique"))
        .reindex(list(DOMAIN_IDS))
        .fillna(0)
        .astype(int)
        .rename_axis("domain")
        .reset_index()
    )
    counts["share"] = counts["curves"] / max(int(counts["curves"].sum()), 1)
    return counts


def unmatched_curves(curves: pd.DataFrame, domain_col: str = "domain") -> pd.DataFrame:
    """Return the rows explicitly assigned to ``unknown``."""
    if domain_col not in curves.columns:
        raise DomainError(f"missing domain column: {domain_col}")
    return curves[curves[domain_col] == DOMAIN_UNKNOWN].copy()


def validate_domain_map(curves: pd.DataFrame, domain_col: str = "domain") -> None:
    """Fail fast if any curve has no domain or an undefined domain id."""
    if domain_col not in curves.columns:
        raise DomainError(f"missing domain column: {domain_col}")
    values = set(curves[domain_col].dropna().astype(str))
    unknown_ids = values - _KNOWN_DOMAINS
    if unknown_ids:
        raise DomainError(f"undefined domain ids: {sorted(unknown_ids)}")
    if curves[domain_col].isna().any():
        raise DomainError("null domain assignment")


def iter_domains() -> Iterable[Domain]:
    """Iterate the configured domains in report order."""
    return iter(DOMAINS)
