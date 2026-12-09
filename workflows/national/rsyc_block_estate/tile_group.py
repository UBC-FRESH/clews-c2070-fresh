"""The broader species-group composition inside the tile.

The published ecodistrict composition resolves one model per
``ecodistrict x province x target_species`` key with the RSYC backbone ladder
restricted to the ecological hierarchy
``ecodistrict -> ecoregion -> ecoprovince -> ecozone``
(``workflows/national/rsyc_ecodistrict_front_end/resolve.py`` on
``feature/national-ecodistrict-composition-v1``, driven from
``workflows/national/assortments/rsyc_backbone.py::select_curve``).  That
ladder exhausts exact-species curves across all four levels before it looks at
any model-group curve, so an exact species at ecozone beats a species group at
ecodistrict.  Tile levels are structurally excluded from it.

The maintainer decision of 2026-12-09 (issue #44) replaces the geographic
escalation with a **broader species group inside the tile**.  This module
builds the tile-group rows that carry that substitution; the caller appends them
to the composition curve set, so the reconciliation and the estate keep reading
one curve set exactly as before.

No weight is invented and no curve is built here: a substituted row carries the
**raw** RSYC curve of the model the tile front end already publishes for that
tile, province, and group, recovered from the tile production library by
``model_id``.  Where the tile publishes no such model, no row is appended and
the caller keeps the geographic fallback and flags it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .inputs import CurveSet
from .species import (
    BROADLEAF_LABEL,
    CONIFEROUS_LABEL,
    MODEL_GROUP_BY_LABEL,
    group_label,
)

TILE_GROUP_LEVEL = "tile_group"
TILE_GROUP_EVIDENCE_TIER = "rsyc_tile_group_substitution"
TILE_GROUP_SOURCE = "tile_group_within_tile"

# The two RSYC group labels a SCANFI species group can widen to, in the order
# the per-pair lookup table indexes them.
GROUP_LABELS: tuple[str, str] = (CONIFEROUS_LABEL, BROADLEAF_LABEL)

# The composition species-group name that widens to each RSYC group label.
SPECIES_GROUP_BY_LABEL: dict[str, str] = {
    BROADLEAF_LABEL: "deciduous",
    CONIFEROUS_LABEL: "conifer_mixed",
}

# Appended rows carry a negative first key element so they can never collide
# with a published ecodistrict key, whose ecodistrict id is always positive.
TILE_GROUP_KEY_BASE = -1


class TileGroupError(ValueError):
    """Raised when the tile-group substitution cannot be built as specified."""


@dataclass(frozen=True)
class TileGroupComposition:
    """The composition curve set with its tile-group rows, and their lookup."""

    curves: CurveSet
    row_of_pair_label: np.ndarray  # (n_pairs, 2) curve row, or -1 when absent


def is_tile_group_key(key: Sequence[object]) -> bool:
    """Return whether one composition key is an appended tile-group key."""
    return int(key[0]) < 0


def group_label_index(composition: CurveSet) -> np.ndarray:
    """Return the RSYC group-label index of every composition curve row."""
    return np.asarray(
        [GROUP_LABELS.index(group_label(value)) for value in composition.species_group],
        dtype=np.int8,
    )


def tile_group_control_rows(
    control: CurveSet, tiles: Sequence[str], provinces: Sequence[str]
) -> np.ndarray:
    """Return the control row of the tile group model of every tile x province.

    Two rungs, both inside the tile:

    1. the curve the tile publishes under the RSYC group label itself
       (``BROADLEAF`` or ``CONIFEROUS``); then
    2. the tile model of that group published under another species label,
       which is how most tiles publish their group curve.

    A tile x province pair that publishes neither leaves ``-1``, so the caller
    keeps the geographic fallback for those cells and flags them.
    """
    if not tiles or not provinces:
        raise TileGroupError("the tile and province vocabularies must be non-empty")
    tile_position = {tile: position for position, tile in enumerate(tiles)}
    province_position = {province: position for position, province in enumerate(provinces)}
    n_provinces = len(provinces)
    table = np.full((len(tiles) * n_provinces, len(GROUP_LABELS)), -1, dtype=np.int32)
    candidate: dict[tuple[int, int], int] = {}
    models: dict[tuple[int, int], set[str]] = defaultdict(set)

    for (tile, province, species), index in control.lookup.items():
        tile_code = tile_position.get(tile)
        province_code = province_position.get(province)
        if tile_code is None or province_code is None:
            continue
        pair = tile_code * n_provinces + province_code
        if species in GROUP_LABELS:
            table[pair, GROUP_LABELS.index(species)] = index
        model_group = control.model_group[index]
        for label_code, label in enumerate(GROUP_LABELS):
            if model_group != MODEL_GROUP_BY_LABEL[label]:
                continue
            candidate.setdefault((pair, label_code), index)
            models[(pair, label_code)].add(control.model_id[index])

    for (pair, label_code), published in sorted(models.items()):
        if len(published) > 1:
            raise TileGroupError(
                f"tile x province pair {pair} publishes {len(published)} distinct "
                f"{GROUP_LABELS[label_code]!r} models {sorted(published)}"
            )
        if table[pair, label_code] < 0:
            table[pair, label_code] = candidate[(pair, label_code)]
    return table


def tile_group_composition(
    composition: CurveSet,
    control: CurveSet,
    raw_control: np.ndarray,
    tiles: Sequence[str],
    provinces: Sequence[str],
) -> TileGroupComposition:
    """Return the composition curve set with the tile-group rows appended.

    ``raw_control`` is aligned to ``control`` by row, so the appended row of a
    tile group model is the raw curve of exactly the model the tile publishes.
    """
    if any(is_tile_group_key(key) for key in composition.keys):
        raise TileGroupError("the composition curve set already carries tile-group keys")
    if raw_control.shape[0] != len(control):
        raise TileGroupError(
            f"raw control matrix {raw_control.shape} does not align with "
            f"{len(control)} control curves"
        )
    rows = tile_group_control_rows(control, tiles, provinces)
    pair_codes, label_codes = np.nonzero(rows >= 0)
    if pair_codes.size == 0:
        raise TileGroupError("no tile x province pair publishes a group model")

    appended = rows[pair_codes, label_codes]
    n_provinces = len(provinces)
    tile_of_pair = pair_codes // n_provinces
    province_of_pair = pair_codes % n_provinces
    labels = tuple(GROUP_LABELS[int(code)] for code in label_codes)
    row_of_pair_label = np.full(rows.shape, -1, dtype=np.int32)
    row_of_pair_label[pair_codes, label_codes] = len(composition) + np.arange(
        pair_codes.size, dtype=np.int32
    )

    keys = list(composition.keys)
    lookup = dict(composition.lookup)
    for offset in range(pair_codes.size):
        key = (
            TILE_GROUP_KEY_BASE - int(tile_of_pair[offset]),
            provinces[int(province_of_pair[offset])],
            labels[offset],
        )
        if key in lookup:
            raise TileGroupError(f"duplicate tile-group key {key!r}")
        lookup[key] = len(composition) + offset
        keys.append(key)

    curves = CurveSet(
        keys=tuple(keys),
        lookup=lookup,
        values=np.vstack([composition.values, raw_control[appended]]),
        cell_key=composition.cell_key
        + tuple(
            f"tile_group:{tiles[int(tile_of_pair[offset])]}|"
            f"{provinces[int(province_of_pair[offset])]}|{labels[offset]}"
            for offset in range(pair_codes.size)
        ),
        model_id=composition.model_id
        + tuple(control.model_id[int(row)] for row in appended),
        evidence_tier=composition.evidence_tier
        + (TILE_GROUP_EVIDENCE_TIER,) * int(appended.size),
        selected_level=composition.selected_level
        + (TILE_GROUP_LEVEL,) * int(appended.size),
        backbone_evidence_tier=composition.backbone_evidence_tier
        + tuple(control.backbone_evidence_tier[int(row)] for row in appended),
        species=composition.species + labels,
        species_kind=composition.species_kind
        + tuple(control.species_kind[int(row)] for row in appended),
        species_group=composition.species_group
        + tuple(SPECIES_GROUP_BY_LABEL[label] for label in labels),
        model_group=composition.model_group
        + tuple(control.model_group[int(row)] for row in appended),
        status=composition.status
        + tuple(control.status[int(row)] for row in appended),
        checks_all_pass=np.concatenate(
            [composition.checks_all_pass, control.checks_all_pass[appended]]
        ),
        source_label=composition.source_label,
    )
    return TileGroupComposition(curves=curves, row_of_pair_label=row_of_pair_label)
