"""Model and CMAI-target resolution for the ecodistrict composition layer.

Model resolution uses the published RSYC backbone ladder restricted to the
ecological hierarchy:

``ecodistrict -> ecoregion -> ecoprovince -> ecozone``

Exact-species curves are exhausted across those levels before any model-group
curve is considered, and the generic curve is last.  Tile and tile-region
models are never consulted.  Target resolution uses the tile front-end CMAI
ages for the same species group and ecozone; it never invents a provincial
target.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ..assortments.rsyc_backbone import (
    GROUP_TARGETS,
    SPECIES_GROUP,
    select_curve,
)
from ..rsyc_front_end.inputs import median_target, reject_reason, valid_target
from .inputs import AreaCell, TilePrior

ECOLOGICAL_LEVELS: tuple[str, ...] = (
    "ecodistrict",
    "ecoregion",
    "ecoprovince",
    "ecozone",
)
TARGET_LEVEL = "ecodistrict"
SOURCE_KINDS: tuple[str, ...] = ("exact_species", "species_group", "generic")
PRIMARY_TARGET_SOURCE = "ecodistrict_target_from_tile_prior"
FALLBACK_TARGET_SOURCES: tuple[str, ...] = (
    "fallback_species_group_ecozone_tile_prior_median",
    "fallback_species_group_median",
    "fallback_national_median",
)
# A consumer that wants to reverse the ladder choice selects exactly these keys:
# they are the only ones where a coarser model for the target's own label beat
# the ecodistrict level, and the only ones that can carry an ecodistrict
# substitute.
REVERSAL_PREDICATE = 'evidence_tier == "hierarchy_fallback_own_label"'


class ResolveError(ValueError):
    """Raised when no defensible model or target exists for a needed key."""


@dataclass(frozen=True)
class SubstituteModel:
    """An ecodistrict-level model the ladder passed over for a coarser one."""

    model_id: str
    label: str


@dataclass(frozen=True)
class ModelChoice:
    """One resolved RSYC volume model, or an explicit unresolved record."""

    model_id: str | None
    selected_level: str | None
    strata_id: str | None
    source_species: str | None
    source_kind: str | None
    level_steps: int
    fallback_steps: int
    evidence_tier: str
    backbone_evidence_tier: str
    status: str
    fallback_reason: str | None
    at_target_level: bool
    own_label: bool
    ecodistrict_substitute: SubstituteModel | None
    b1: float | None
    b2: float | None
    b3: float | None
    b4: float | None
    n_obs: float | None
    n_units: float | None

    @property
    def is_resolved(self) -> bool:
        return self.model_id is not None

    @property
    def is_fallback(self) -> bool:
        return self.fallback_reason is not None

    @property
    def is_level_fallback(self) -> bool:
        return self.is_resolved and not self.at_target_level

    @property
    def is_label_substitution(self) -> bool:
        return self.is_resolved and not self.own_label

    @property
    def prefers_coarser_own_label(self) -> bool:
        """True when a coarser own-label model beat the ecodistrict level.

        This is the safe reversal predicate; it holds for exactly the keys whose
        ``evidence_tier`` is ``hierarchy_fallback_own_label``.  Only those keys
        can carry an ``ecodistrict_substitute``; every other key leaves the
        field empty.
        """
        return self.is_level_fallback and self.own_label


@dataclass(frozen=True)
class TargetChoice:
    """One resolved CMAI-age target with its source and rejected candidates."""

    age: float
    source: str
    detail: str
    pool_size: int
    rejected: tuple[tuple[str, float, str], ...]

    @property
    def is_fallback(self) -> bool:
        return self.source != PRIMARY_TARGET_SOURCE


@dataclass(frozen=True)
class TargetPools:
    """Tile front-end age pools used by the documented target hierarchy."""

    group_ecozone_targets: dict[tuple[str, str], tuple[float, ...]]
    group_ecozone_priors: dict[tuple[str, str], tuple[float, ...]]
    group_targets: dict[str, tuple[float, ...]]
    national_targets: tuple[float, ...]


def _is_own_label(target_species: str, label: str) -> bool:
    """Return whether the catalogue label is the target's own published label."""
    if target_species in GROUP_TARGETS:
        return label == SPECIES_GROUP[target_species]
    return label == target_species


def _source_kind(target_species: str, label: str) -> str:
    """Classify the catalogue label that the ladder actually selected."""
    if label == "generic":
        return "generic"
    if label == SPECIES_GROUP[target_species]:
        return "species_group"
    return "exact_species"


def _evidence_tier(*, at_target_level: bool, own_label: bool) -> str:
    if at_target_level and own_label:
        return "ecodistrict_direct"
    if at_target_level:
        return "ecodistrict_label_substitution"
    if own_label:
        return "hierarchy_fallback_own_label"
    return "hierarchy_fallback_label_substitution"


def ecodistrict_substitute(
    cell: AreaCell, model_index: Mapping[tuple[str, str, str], Mapping[str, Any]]
) -> SubstituteModel | None:
    """Return the ecodistrict-level model the ladder passed over, if any.

    The ladder exhausts exact-species curves across the ecological levels before
    any model-group curve, so a coarser own-label model can beat an ecodistrict
    group or generic model.  This lookup records what was given up, and it is
    only ever called for keys where that actually happened.
    """
    for label in (SPECIES_GROUP[cell.target_species], "generic"):
        if _is_own_label(cell.target_species, label):
            continue
        model = model_index.get(("ecodistrict", cell.ecodistrict_key, label))
        if model is not None:
            return SubstituteModel(model_id=str(model["model_id"]), label=label)
    return None


def _unresolved_model(cell: AreaCell, reason: str) -> ModelChoice:
    return ModelChoice(
        model_id=None,
        selected_level=None,
        strata_id=None,
        source_species=None,
        source_kind=None,
        level_steps=-1,
        fallback_steps=-1,
        evidence_tier="none",
        backbone_evidence_tier="none",
        status="no_model",
        fallback_reason=reason,
        at_target_level=False,
        own_label=False,
        ecodistrict_substitute=None,
        b1=None,
        b2=None,
        b3=None,
        b4=None,
        n_obs=None,
        n_units=None,
    )


def _resolved_model(cell: AreaCell, selection: Any) -> ModelChoice:
    level = str(selection.selected_level)
    label = str(selection.source_species)
    own_label = _is_own_label(cell.target_species, label)
    at_target_level = level == TARGET_LEVEL
    kind = _source_kind(cell.target_species, label)
    fallback_reason = None
    if not (at_target_level and own_label):
        wanted = (
            SPECIES_GROUP[cell.target_species]
            if cell.target_species in GROUP_TARGETS
            else cell.target_species
        )
        walked = "used" if at_target_level else "walked to"
        fallback_reason = (
            f"no {TARGET_LEVEL}-level {wanted} model for {cell.target_species}; "
            f"{walked} the {level} {kind.replace('_', ' ')} model {label}"
        )
    model = selection.model
    return ModelChoice(
        model_id=str(selection.model_id),
        selected_level=level,
        strata_id=str(model["strata_id"]),
        source_species=label,
        source_kind=kind,
        level_steps=ECOLOGICAL_LEVELS.index(level),
        fallback_steps=int(selection.fallback_depth),
        evidence_tier=_evidence_tier(
            at_target_level=at_target_level, own_label=own_label
        ),
        backbone_evidence_tier=str(selection.evidence_tier),
        status=str(selection.status),
        fallback_reason=fallback_reason,
        at_target_level=at_target_level,
        own_label=own_label,
        ecodistrict_substitute=None,
        b1=float(model["b1"]),
        b2=float(model["b2"]),
        b3=float(model["b3"]),
        b4=float(model["b4"]),
        n_obs=float(model["n_obs"]) if model.get("n_obs") is not None else None,
        n_units=float(model["n_units"]) if model.get("n_units") is not None else None,
    )


def resolve_model(
    cell: AreaCell, model_index: Mapping[tuple[str, str, str], Mapping[str, Any]]
) -> ModelChoice:
    """Resolve one needed key with the published RSYC backbone ladder."""
    selection = select_curve(
        target_species=cell.target_species,
        target_level=TARGET_LEVEL,
        hierarchy_keys={
            level: cell.hierarchy_key(level) for level in ECOLOGICAL_LEVELS
        },
        model_index=model_index,
        search_levels=ECOLOGICAL_LEVELS,
        evidence_target_level=TARGET_LEVEL,
    )
    if selection.model is None:
        return _unresolved_model(cell, str(selection.failure_reason))
    resolved = _resolved_model(cell, selection)
    if not resolved.prefers_coarser_own_label:
        return resolved
    return replace(
        resolved,
        ecodistrict_substitute=ecodistrict_substitute(cell, model_index),
    )


def build_target_pools(prior: TilePrior) -> TargetPools:
    """Bucket the tile front-end ages by species group and ecozone."""
    group_ecozone_targets: dict[tuple[str, str], list[float]] = {}
    group_ecozone_priors: dict[tuple[str, str], list[float]] = {}
    group_targets: dict[str, list[float]] = {}
    national: list[float] = []
    for group, ecozone, age in prior.targets:
        group_ecozone_targets.setdefault((group, ecozone), []).append(age)
        group_targets.setdefault(group, []).append(age)
        national.append(age)
    for group, ecozone, age in prior.priors:
        group_ecozone_priors.setdefault((group, ecozone), []).append(age)
    return TargetPools(
        group_ecozone_targets={
            key: tuple(values) for key, values in group_ecozone_targets.items()
        },
        group_ecozone_priors={
            key: tuple(values) for key, values in group_ecozone_priors.items()
        },
        group_targets={key: tuple(values) for key, values in group_targets.items()},
        national_targets=tuple(national),
    )


def _target_chain(
    cell: AreaCell, pools: TargetPools
) -> tuple[tuple[str, str, Sequence[float] | None], ...]:
    key = (cell.species_group, cell.ecozone)
    return (
        (
            PRIMARY_TARGET_SOURCE,
            (
                f"median of {len(pools.group_ecozone_targets.get(key, ()))} tile "
                f"front-end targets for {cell.species_group} x {cell.ecozone}"
            ),
            pools.group_ecozone_targets.get(key),
        ),
        (
            FALLBACK_TARGET_SOURCES[0],
            (
                f"median of {len(pools.group_ecozone_priors.get(key, ()))} tile "
                f"cmai_age_transformed priors for {cell.species_group} x {cell.ecozone}"
            ),
            pools.group_ecozone_priors.get(key),
        ),
        (
            FALLBACK_TARGET_SOURCES[1],
            (
                f"median of {len(pools.group_targets.get(cell.species_group, ()))} "
                f"tile front-end targets for {cell.species_group}"
            ),
            pools.group_targets.get(cell.species_group),
        ),
        (
            FALLBACK_TARGET_SOURCES[2],
            f"median of {len(pools.national_targets)} national tile front-end targets",
            pools.national_targets,
        ),
    )


def resolve_target(cell: AreaCell, pools: TargetPools) -> TargetChoice:
    """Resolve the CMAI-age target for one needed key, labelling every fallback."""
    rejected: list[tuple[str, float, str]] = []
    for source, detail, pool in _target_chain(cell, pools):
        if not pool:
            rejected.append((source, float("nan"), "pool_empty"))
            continue
        age = median_target(list(pool))
        if valid_target(age):
            detail_text = detail
            if rejected:
                rejected_text = "; ".join(
                    f"{name} {value:g} y ({reason})" if np.isfinite(value)
                    else f"{name} ({reason})"
                    for name, value, reason in rejected
                )
                detail_text = f"{detail}; rejected {rejected_text}"
            return TargetChoice(
                age=float(age),
                source=source,
                detail=detail_text,
                pool_size=len(pool),
                rejected=tuple(rejected),
            )
        rejected.append((source, float(age), reject_reason(age)))
    raise ResolveError(
        f"{cell.cell_key}: no valid CMAI-age target in the documented hierarchy; "
        f"rejected {rejected}"
    )
