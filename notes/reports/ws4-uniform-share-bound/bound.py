#!/usr/bin/env python3
"""Bound the error the uniform TSA 13 harvestable share introduces, per tile.

The uniform share is

    share = published THLB / TSA envelope
          = 168,501 ha / 442,884.5206976685 ha
          = 0.3804626084798882

and it is applied to every tile of TSA 13 alike.  This script measures how far
that is from the share each tile's own FAIB THLB implies, using measurements
that already exist on disk.  No raster is read; no source is written.

The envelope is NOT a THLB and NOT harvestable area.  Every "harvestable"
figure below is envelope x a share, and is labelled as such.

Inputs, all read-only:
  /tmp/opencode/tsa13_bias/measurement.json       TSA-clipped envelope + treed
  /tmp/opencode/tsa6_bias/tsa13/measurement.json  TSA-clipped FAIB THLB per tile
  /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh
      notes/reports/ws4-tile-e6-bc-s22-envelope/derivation_envelope_tsa13_share.json
                                                  (read from git object 0cf4317)

Output: /tmp/opencode/tsa13_share_bound/bound.json
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
COMMIT = "0cf4317"
DERIVATION_PATH = (
    "notes/reports/ws4-tile-e6-bc-s22-envelope/derivation_envelope_tsa13_share.json"
)
LANDBASE_PATH = (
    "notes/reports/ws4-tile-e6-bc-s22-envelope/envelope_landbase_report.json"
)

BIAS_MEASUREMENT = Path("/tmp/opencode/tsa13_bias/measurement.json")
TSA6_MEASUREMENT = Path("/tmp/opencode/tsa6_bias/tsa13/measurement.json")
OUT_DIR = Path("/tmp/opencode/tsa13_share_bound")

#: The two measurement runs are the same computation in two processes, so their
#: areas agree to ~2.5e-6 ha rather than to the bit -- the same cross-process
#: shoelace noise the envelope run documents and bounds at 1e-4 ha
#: (envelope_landbase_report.json:163-164).  1e-4 ha is three orders of magnitude
#: below one 30 m pixel (0.09 ha), so it cannot hide a misclassified pixel.
AREA_TOLERANCE_HA = 1e-4

#: The 14 Kootenay Lake tiles, in the order the task lists them.
TILE_SLUGS = (
    "E6-BC-S13",
    "E6-BC-S21",
    "E6-BC-S22",
    "E6-BC-S23",
    "E6-BC-S31",
    "E6-BC-S32",
    "E6-BC-S33",
    "F6-BC-S11",
    "F6-BC-S12",
    "F6-BC-S13",
    "F6-BC-S22",
    "F6-BC-S23",
    "F6-BC-S32",
    "F6-BC-S33",
)


class BoundError(RuntimeError):
    """Raised when an input does not describe the measurement it claims to."""


@dataclass(frozen=True, slots=True)
class TileShare:
    """One tile's TSA-clipped land bases, the share they imply, and the error."""

    slug: str
    treed_ha: float
    envelope_ha: float
    thlb_ha: float
    thlb_on_treed_ha: float
    inside_tsa_ha: float
    predicted_ha: float
    true_share: float | None
    error_ha: float
    error_ratio: float | None
    target_uniform_m3: float
    target_true_m3: float


@dataclass(frozen=True, slots=True)
class Distribution:
    """Summary of a per-tile quantity across the tiles that define it."""

    count: int
    minimum: float
    maximum: float
    max_over_min: float | None
    mean: float
    std: float
    cv: float | None
    minimum_slug: str
    maximum_slug: str


def read_json(path: Path) -> dict:
    """Return one parsed JSON document, failing loudly if it is absent."""
    if not path.is_file():
        raise BoundError(f"missing input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def read_committed_json(commit: str, repo_relative: str) -> dict:
    """Return a JSON document from a git object, without touching the worktree."""
    result = subprocess.run(
        ["git", "-C", str(REPO), "show", f"{commit}:{repo_relative}"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise BoundError(f"git show {commit}:{repo_relative} failed: {result.stderr}")
    return json.loads(result.stdout)


def uniform_share() -> tuple[float, float, float]:
    """Return (share, published THLB ha, TSA envelope ha) as the lane formed them."""
    derivation = read_committed_json(COMMIT, DERIVATION_PATH)
    share_block = derivation["share"]
    share = float(share_block["value"])
    thlb_ha = float(share_block["published_thlb_ha"])
    envelope_ha = float(share_block["tsa_envelope_ha"])
    if not math.isclose(share, thlb_ha / envelope_ha, rel_tol=1e-15):
        raise BoundError(
            "the committed share is not published THLB / TSA envelope: "
            f"{share!r} vs {thlb_ha / envelope_ha!r}"
        )
    return share, thlb_ha, envelope_ha


def tile_rows() -> dict[str, dict]:
    """Return the TSA-clipped per-tile rows, keyed by slug, from both runs.

    The two runs are the same measurement; tsa13_bias lacks the TSA-clipped
    FAIB THLB column and tsa6_bias carries it, so the two are joined and the
    columns they share are asserted equal.
    """
    bias = {tile["slug"]: tile for tile in read_json(BIAS_MEASUREMENT)["tiles"]}
    tsa6 = {tile["slug"]: tile for tile in read_json(TSA6_MEASUREMENT)["tiles"]}
    if set(bias) != set(tsa6):
        raise BoundError(f"tile sets differ: {sorted(set(bias) ^ set(tsa6))}")
    if sorted(bias) != sorted(TILE_SLUGS):
        raise BoundError(f"unexpected tile set: {sorted(bias)}")
    for slug, row in bias.items():
        other = tsa6[slug]
        for key in ("treed_ha_3005", "managed_ha", "inside_tsa_ha_3005"):
            if not math.isclose(
                row[key], other[key], rel_tol=0.0, abs_tol=AREA_TOLERANCE_HA
            ):
                raise BoundError(
                    f"{slug}: {key} differs between the two runs by more than "
                    f"{AREA_TOLERANCE_HA} ha ({row[key]!r} vs {other[key]!r})"
                )
    return {
        slug: {**bias[slug], "thlb_in_tsa_ha": tsa6[slug]["thlb_in_tsa_ha"]}
        for slug in bias
    }


def build_tile_shares(
    rows: dict[str, dict], share: float, published_thlb_ha: float, aac: float
) -> list[TileShare]:
    """Return one TileShare per tile, in the task's tile order.

    Two targets are formed per tile, both on the TSA-clipped basis:

    * ``target_uniform`` is the committed lane's formula with the uniform share,
      which reduces to ``AAC x tile_envelope / TSA_envelope``;
    * ``target_true`` is the same allocation with the tile's own true share in
      the numerator, which reduces to ``AAC x tile_THLB / published_THLB``.

    The two differ by exactly the tile's share ratio, because the uniform share
    cancels only when numerator and denominator carry the same share.
    """
    tsa_envelope_ha = float(read_committed_json(COMMIT, DERIVATION_PATH)["share"]["tsa_envelope_ha"])
    shares: list[TileShare] = []
    for slug in TILE_SLUGS:
        row = rows[slug]
        envelope_ha = float(row["managed_ha"])
        thlb_ha = float(row["thlb_in_tsa_ha"])
        predicted_ha = envelope_ha * share
        shares.append(
            TileShare(
                slug=slug,
                treed_ha=float(row["treed_ha_3005"]),
                envelope_ha=envelope_ha,
                thlb_ha=thlb_ha,
                thlb_on_treed_ha=float(row["thlb_on_treed_ha"]),
                inside_tsa_ha=float(row["inside_tsa_ha_3005"]),
                predicted_ha=predicted_ha,
                true_share=(thlb_ha / envelope_ha) if envelope_ha > 0.0 else None,
                error_ha=predicted_ha - thlb_ha,
                error_ratio=(predicted_ha / thlb_ha) if thlb_ha > 0.0 else None,
                target_uniform_m3=aac * envelope_ha / tsa_envelope_ha,
                target_true_m3=aac * thlb_ha / published_thlb_ha,
            )
        )
    return shares


def summarise(values: list[tuple[str, float]]) -> Distribution:
    """Return the distribution of a per-tile quantity over the tiles that have it."""
    if not values:
        raise BoundError("no tile carries this quantity")
    numbers = [value for _, value in values]
    count = len(numbers)
    mean = sum(numbers) / count
    variance = sum((value - mean) ** 2 for value in numbers) / (count - 1)
    std = math.sqrt(variance)
    minimum_slug, minimum = min(values, key=lambda item: item[1])
    maximum_slug, maximum = max(values, key=lambda item: item[1])
    return Distribution(
        count=count,
        minimum=minimum,
        maximum=maximum,
        max_over_min=(maximum / minimum) if minimum > 0.0 else None,
        mean=mean,
        std=std,
        cv=(std / mean) if mean != 0.0 else None,
        minimum_slug=minimum_slug,
        maximum_slug=maximum_slug,
    )


def distribution_payload(distribution: Distribution) -> dict:
    """Return a Distribution as a JSON-ready mapping."""
    return {
        "count": distribution.count,
        "min": distribution.minimum,
        "min_slug": distribution.minimum_slug,
        "max": distribution.maximum,
        "max_slug": distribution.maximum_slug,
        "max_over_min": distribution.max_over_min,
        "mean": distribution.mean,
        "std": distribution.std,
        "cv": distribution.cv,
    }


def tile_run_cancellation(share: float) -> dict:
    """Return the committed tile run's cancellation arithmetic, re-derived here."""
    derivation = read_committed_json(COMMIT, DERIVATION_PATH)
    numerator = derivation["numerator"]
    result = derivation["result"]
    tile_envelope_ha = float(numerator["tile_envelope_ha"])
    tile_harvestable_ha = float(numerator["tile_harvestable_ha"])
    aac = float(derivation["aac"]["aac_m3_per_year"])
    tsa_envelope_ha = float(derivation["share"]["tsa_envelope_ha"])
    denominator_ha = float(derivation["denominator"]["value_ha"])
    target = float(result["target_m3_per_year"])

    envelope_form = aac * tile_envelope_ha / tsa_envelope_ha
    harvestable_form = aac * tile_harvestable_ha / denominator_ha
    if not math.isclose(envelope_form, target, rel_tol=1e-12):
        raise BoundError(f"envelope-form target {envelope_form!r} != {target!r}")
    if not math.isclose(harvestable_form, target, rel_tol=1e-12):
        raise BoundError(f"harvestable-form target {harvestable_form!r} != {target!r}")

    # Re-derive the target with a deliberately wrong share.  The denominator is
    # the published THLB, which is itself TSA envelope x share, so a share wrong
    # by a factor k moves numerator and denominator alike and the target does
    # not move.  This is the cancellation, and it is a property of the share
    # being the SAME in both places -- not of its value.
    perturbed = {}
    for factor in (0.5, 0.75, 1.25, 2.0):
        wrong_share = share * factor
        perturbed[str(factor)] = {
            "share": wrong_share,
            "tile_harvestable_ha": tile_envelope_ha * wrong_share,
            "tsa_harvestable_ha": tsa_envelope_ha * wrong_share,
            "target_m3_per_year": (
                aac
                * (tile_envelope_ha * wrong_share)
                / (tsa_envelope_ha * wrong_share)
            ),
        }

    # A per-tile share breaks the cancellation, because numerator and
    # denominator no longer carry the same share; that is measured per tile in
    # ``build_tile_shares`` as target_uniform_m3 vs target_true_m3.
    landbase = read_committed_json(COMMIT, LANDBASE_PATH)
    model_footprint_ha = float(landbase["tile"]["envelope_on_forest_fragments_ha"])
    return {
        "tile_envelope_ha": tile_envelope_ha,
        "tile_harvestable_ha": tile_harvestable_ha,
        "tsa_envelope_ha": tsa_envelope_ha,
        "denominator_published_thlb_ha": denominator_ha,
        "aac_m3_per_year": aac,
        "committed_target_m3_per_year": target,
        "envelope_form_target_m3_per_year": envelope_form,
        "harvestable_form_target_m3_per_year": harvestable_form,
        "share_value_cancels": True,
        "perturbed_share_targets": perturbed,
        "model_managed_footprint_ha": model_footprint_ha,
        "model_managed_contributing_ha": float(numerator["model_managed_contributing_ha"]),
        "model_contributing_is_footprint_times_share": math.isclose(
            model_footprint_ha * share,
            float(numerator["model_managed_contributing_ha"]),
            rel_tol=1e-9,
        ),
    }


def main() -> int:
    share, published_thlb_ha, tsa_envelope_ha = uniform_share()
    derivation = read_committed_json(COMMIT, DERIVATION_PATH)
    aac = float(derivation["aac"]["aac_m3_per_year"])
    rows = tile_rows()
    tiles = build_tile_shares(rows, share, published_thlb_ha, aac)

    with_envelope = [tile for tile in tiles if tile.true_share is not None]
    with_thlb = [tile for tile in tiles if tile.thlb_ha > 0.0]

    share_all = summarise([(t.slug, t.true_share) for t in with_envelope])
    share_nonzero = summarise([(t.slug, t.true_share) for t in with_thlb])
    ratio = summarise([(t.slug, t.error_ratio) for t in with_thlb])
    abs_error = summarise([(t.slug, abs(t.error_ha)) for t in tiles])
    target_ratio = summarise(
        [
            (t.slug, t.target_uniform_m3 / t.target_true_m3)
            for t in tiles
            if t.target_true_m3 > 0.0
        ]
    )
    abs_target_error = summarise(
        [(t.slug, abs(t.target_uniform_m3 - t.target_true_m3)) for t in tiles]
    )

    total_envelope = sum(tile.envelope_ha for tile in tiles)
    total_treed = sum(tile.treed_ha for tile in tiles)
    total_thlb = sum(tile.thlb_ha for tile in tiles)
    total_predicted = sum(tile.predicted_ha for tile in tiles)
    total_abs_error = sum(abs(tile.error_ha) for tile in tiles)
    total_target_uniform = sum(tile.target_uniform_m3 for tile in tiles)
    total_target_true = sum(tile.target_true_m3 for tile in tiles)

    over_25 = [
        tile
        for tile in with_thlb
        if tile.error_ratio > 1.25 or tile.error_ratio < 0.8
    ]

    payload = {
        "uniform_share": {
            "value": share,
            "rounded_6dp": round(share, 6),
            "published_thlb_ha": published_thlb_ha,
            "tsa_envelope_ha": tsa_envelope_ha,
            "citation": (
                f"{REPO}@{COMMIT}:{DERIVATION_PATH}:14 (share), :16 (THLB), :18 (envelope)"
            ),
        },
        "tiles": [
            {
                "slug": tile.slug,
                "treed_ha": tile.treed_ha,
                "envelope_ha": tile.envelope_ha,
                "thlb_contributing_ha": tile.thlb_ha,
                "thlb_on_treed_ha": tile.thlb_on_treed_ha,
                "inside_tsa_ha": tile.inside_tsa_ha,
                "true_share": tile.true_share,
                "predicted_harvestable_ha": tile.predicted_ha,
                "error_ha": tile.error_ha,
                "error_ratio": tile.error_ratio,
                "error_pct_of_true": (
                    100.0 * tile.error_ha / tile.thlb_ha if tile.thlb_ha > 0.0 else None
                ),
                "target_uniform_m3_per_year": tile.target_uniform_m3,
                "target_true_m3_per_year": tile.target_true_m3,
                "target_error_m3_per_year": (
                    tile.target_uniform_m3 - tile.target_true_m3
                ),
            }
            for tile in tiles
        ],
        "true_share_distribution_all_tiles_with_envelope": {
            **distribution_payload(share_all),
            "tiles_without_envelope": [
                tile.slug for tile in tiles if tile.true_share is None
            ],
        },
        "true_share_distribution_tiles_with_thlb": {
            **distribution_payload(share_nonzero),
            "tiles_without_thlb": [tile.slug for tile in tiles if tile.thlb_ha <= 0.0],
        },
        "error_ratio_distribution": {
            **distribution_payload(ratio),
            "tiles_without_thlb": [tile.slug for tile in tiles if tile.thlb_ha <= 0.0],
        },
        "absolute_error_distribution_ha": distribution_payload(abs_error),
        "target_ratio_distribution": {
            **distribution_payload(target_ratio),
            "tiles_without_thlb": [tile.slug for tile in tiles if tile.thlb_ha <= 0.0],
        },
        "absolute_target_error_distribution_m3_per_year": distribution_payload(
            abs_target_error
        ),
        "tiles_off_by_more_than_25_pct": {
            "count": len(over_25),
            "slugs": [tile.slug for tile in over_25],
            "envelope_ha": sum(tile.envelope_ha for tile in over_25),
            "envelope_share_of_tsa": (
                sum(tile.envelope_ha for tile in over_25) / total_envelope
            ),
            "thlb_ha": sum(tile.thlb_ha for tile in over_25),
            "thlb_share_of_tsa": (
                sum(tile.thlb_ha for tile in over_25) / total_thlb
            ),
        },
        "aggregate": {
            "treed_ha": total_treed,
            "envelope_ha": total_envelope,
            "thlb_contributing_ha": total_thlb,
            "predicted_harvestable_ha": total_predicted,
            "signed_error_ha": total_predicted - total_thlb,
            "sum_of_absolute_tile_errors_ha": total_abs_error,
            "gross_misallocation_pct_of_true": (
                100.0 * total_abs_error / total_thlb if total_thlb else None
            ),
            "area_weighted_true_share": total_thlb / total_envelope,
            "target_uniform_total_m3_per_year": total_target_uniform,
            "target_true_total_m3_per_year": total_target_true,
            "sum_of_absolute_target_errors_m3_per_year": sum(
                abs(tile.target_uniform_m3 - tile.target_true_m3) for tile in tiles
            ),
        },
        "tile_run_cancellation": tile_run_cancellation(share),
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "bound.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BoundError as error:
        print(f"BOUND FAILED: {error}", file=sys.stderr)
        sys.exit(1)
