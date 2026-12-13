#!/usr/bin/env python3
"""Per-tile WS4 rollup driver for the national estate (P10).

One tile is one compiled WS4 dataset under ``<tiles-root>/<tile>/dataset``. For each
tile this driver

1. reads the tile's **parquet** tables — never ``inventory_summary.json``, which is
   stale pre-``thin_patch`` for every tile;
2. verifies the account names and the treatment table, and **fails loudly** when an
   expected account is absent or a CC successor is not a fixed point of its own
   transition (the rotation bookkeeping below assumes it is);
3. builds a **rotation-aware deterministic seed** offline on the same dataset: it
   follows the dataset's own ``new_track`` transitions, allows repeated harvests, uses
   minimum age 40, bisects 24 steps for the maximum sustainable flat total, and takes
   the seed target at 0.98 of it.  Stable ``argsort`` throughout, no RNG;
4. writes the **61-row corrected targets form**: per-period minimum-only level rows per
   CC account (pull = 1.10 x that account's own bisected max sustainable flat level
   over its **writable window**) and one NDY row on the growing-stock account over
   periods 16-20.  Every row is ``priority: 1`` and **no target constrains rotations or
   harvest entries per block**.  There are **no band rows** — see "Why no band rows";
5. runs ``ws4 optimize`` on the **state engine** (no ``--engine``), and
6. reads ``account_values.csv`` back and records what the run actually realized, then
   gates the run on the realized **total** profile (``classify_run``).

Nothing here is a national simulation: tiles are solved independently and rolled up
arithmetically.  Every emitted row carries the model's own labels.

Why no band rows
----------------

The reference prices a **total** account
(``product.HarvestedVolume.managed.Total.CC``,
``fresh-tsa-portal/scripts/build_base_case_targets.py:31``) and puts **one** band on it, so its
band constrains the shape of the total harvest profile.  Our tiles carry no total harvest account:
``accounts.parquet`` holds ``product.HarvestedVolume.{unmanaged,managed,thinned}.CC`` and their
``THIN`` counterparts only.  An earlier revision therefore put the band on each CC account
separately.

A per-account band cannot constrain the total's shape: the optimizer may move volume between
accounts inside every band while the sum swings.  The measured consequence, from two real tiles:

* ``N12-NT-S31`` — the seed's per-account split happens to be flat, so the per-account bands were
  satisfied and the realized total stayed within **2.237%** of period 1 (29,975.95-30,646.48
  m3/period, ``run_status: "valid"``);
* ``L11-SK-S22`` — the seed's per-account split is **not** flat, so the optimizer moved volume and
  spent the total's flatness.  The seed was flat at 741.81-775.73 m3/period
  (``seed_feasible: true``, bisected max sustainable flat total 756.78 m3/period); the run
  realized 106.91-612.09 m3/period, a **94.26%** max deviation from period 1 — and it was recorded
  ``run_status: "valid"``.

The missing total account cannot be declared in the dataset.  ``accounts.parquet`` is
``group/attribute/account/sum`` (``ws4/model/schema.py:165-174``) and the builder preserves a
curated copy (``ws4/build/compiler.py:547-550``), but nothing prices it: the simulator loads the
table (``ws4/sim/engine.py:100``) and then keys every account value by the **label** it reads from
``features.parquet``/``products.parquet`` (``ws4/sim/engine.py:549``,
``{"offset", "account": self._labels[index], "value"}``).  No code joins a label onto an account
row; the only other reader, ``ws4/opt/repro.py:287-300``, reads the ``account`` column to warn
that a target names an account the matrix does not carry.

So the band rows are dropped, the run starts from the seed's own flat total, and the acceptance
gate checks the realized **total** against the band (``classify_run``), recording the band limit
and the realized deviation in every per-tile record.

Memory guard
------------

``DEFAULT_TILE_PEAK_GIB`` is the assumed peak resident set of one ``ws4 optimize`` process, and
the guard refuses a tile when ``available x 1 / DEFAULT_MEMORY_GUARD_FACTOR`` is below it.  The
default is **40.0 GiB**: **35.795 GiB was measured on ``I18-MB-S12``** (520,116 blocks), so the
previous 35.5 GiB assumption was already under a real measurement of a tile this campaign runs.

That measurement is the largest tile anyone has run through this driver.  **If a larger tile is
ever run, the guard factor must be re-derived from that tile's own measured peak** — the 40.0 GiB
default is a floor for the tiles measured so far, not a bound on the engine.

Run::

    .venv/bin/python scripts/national/build_ws4_tile_rollup.py \
        --tiles I18-MB-S12 L11-SK-S22 --out /tmp/opencode/ws4-rollup --dry-run
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- constants

PERIOD_YEARS = 10
PERIODS = 20
HORIZON_YEARS = PERIODS * PERIOD_YEARS

MIN_AGE = 40
MAX_AGE = 1000
BISECTION_STEPS = 24
INVENTORY_FLOOR = 0.7
LEVEL_FRACTION = 0.98
MAX_OVERSHOOT = 0.05
PULL_FACTOR = 1.10
LEVEL_TOLERANCE = 0.99

CC = "CC"

UNMANAGED_CC = "product.HarvestedVolume.unmanaged.CC"
MANAGED_CC = "product.HarvestedVolume.managed.CC"
THINNED_CC = "product.HarvestedVolume.thinned.CC"
STOCK_ACCOUNT = "feature.Yield.managed.Total"

CC_ACCOUNTS: tuple[str, ...] = (UNMANAGED_CC, MANAGED_CC, THINNED_CC)
EXPECTED_ACCOUNTS: tuple[str, ...] = (*CC_ACCOUNTS, STOCK_ACCOUNT)

NDY_START_PERIOD = 16
NDY_END_PERIOD = PERIODS
NDY_TOLERANCE = 1e-9
# The acceptance band on the realized **total** profile, in percent of period 1.  It is the
# configured default; ``--band-pct`` overrides it per campaign and every record carries the limit
# its run was judged against.
BAND_PCT = 5.0

# The state engine's own lane: these options are refused by ``ws4/cli.py``.
ITERATIONS = 200
SEARCH_SEED = 1
THREADS = 1
TIME_LIMIT = "01:00:00"
LNS_WEIGHT = 0.2
LNS_DESTROY = 0.1
LNS_MAX_DESTROY = 64
FORBIDDEN_OPTIMIZE_FLAGS: tuple[str, ...] = (
    "--engine",
    "--constraint-strategy",
    "--warm-cache",
    "--flow-repair-trials",
)

REQUIRED_TABLES: tuple[str, ...] = (
    "fragments",
    "blocks",
    "tracks",
    "treatments",
    "features",
    "products",
    "accounts",
    "curves",
)

GIB = 1024**3
# Measured 35.795 GiB on I18-MB-S12 (520,116 blocks); see "Memory guard" in the module docstring
# for why this is a floor for the measured tiles and not a bound on the engine.
DEFAULT_TILE_PEAK_GIB = 40.0
DEFAULT_MEMORY_GUARD_FACTOR = 1.5

DEFAULT_WS4 = Path("/tmp/opencode/venv-ws4-main/bin/ws4")
DEFAULT_TILES_ROOT = Path(
    "/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/ws4/tiled-30m"
)

RUN_STATUS_VALID = "valid"
RUN_STATUS_OFF_BAND = "valid_off_band"
RUN_STATUS_INVALID = "invalid"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_REFUSED = "refused_memory_guard"
RUN_STATUS_DRY_RUN = "dry_run"

ROLLUP_SOURCE_TILE = "all_tiles"

LABELS: dict[str, object] = {
    "evidence_label": "model_estimate",
    "model_estimate": True,
    "sensitivity_only": True,
    "national_claim": False,
    "policy_grade": False,
    "supply_total_published": False,
}
LABEL_COLUMNS: tuple[str, ...] = tuple(LABELS)

# A target that constrains how often a block may be harvested would silently change the
# supply number this driver exists to measure.  WS4 targets cannot express a per-block
# entry count, so the rule is enforced structurally: forbidden keys, and the shapes that
# would cap harvest (a maximum on a harvest account, a one-sided band).
FORBIDDEN_TARGET_KEYS: frozenset[str] = frozenset(
    {
        "rotations",
        "max_rotations",
        "entries",
        "max_entries",
        "entries_per_block",
        "harvest_entries",
        "chains",
        "max_chains",
        "treatments_per_block",
    }
)
ALLOWED_FLOWS: tuple[str, ...] = ("", "even", "ndy")


# ------------------------------------------------------------------------------ errors


class TileError(RuntimeError):
    """The tile's own tables are missing, malformed, or not the shape the model needs."""


class TargetsError(ValueError):
    """A targets file would be invalid, infinite, or would constrain rotations."""


class MemoryGuardError(RuntimeError):
    """The host cannot be trusted to hold one more tile job."""


# ------------------------------------------------------------------------------ labels


def labelled(row: dict[str, object], *, source_tile: str, run_status: str) -> dict[str, object]:
    """Return ``row`` with the model's labels, its source tile and its run status."""
    return {**row, **LABELS, "source_tile": source_tile, "run_status": run_status}


# ------------------------------------------------------------------------- tile tables


@dataclass(frozen=True)
class TileTables:
    """The tile's own parquet tables, read once at the boundary."""

    fragments: pd.DataFrame
    blocks: pd.DataFrame
    tracks: pd.DataFrame
    treatments: pd.DataFrame
    features: pd.DataFrame
    products: pd.DataFrame
    accounts: pd.DataFrame
    curves: pd.DataFrame


def read_tile_tables(dataset: Path) -> TileTables:
    """Read a tile's parquet tables.

    ``inventory_summary.json`` is deliberately never read: it reports pre-``thin_patch``
    counts for every tile in the corpus.
    """
    if not dataset.is_dir():
        raise TileError(f"{dataset}: not a directory; expected a compiled WS4 dataset")
    missing = [name for name in REQUIRED_TABLES if not (dataset / f"{name}.parquet").is_file()]
    if missing:
        raise TileError(f"{dataset}: missing parquet tables {missing}")
    tables = {name: pd.read_parquet(dataset / f"{name}.parquet") for name in REQUIRED_TABLES}
    return TileTables(**tables)


# ----------------------------------------------------------------------- rotation model


class RotationModel:
    """Per-fragment and per-block state for one tile, with the CC account per track.

    The engine rules this model mirrors are ``Optimizer.candidates()`` (largest
    treatment-bearing fragment per block, ties to the first row in file order) and
    ``Simulator.apply_treatments`` (a treatment applies only where the fragment's own
    track offers it, and prices the fragment at its pre-treatment age).
    """

    def __init__(self, tables: TileTables) -> None:
        self.fragments = tables.fragments
        self.blocks = tables.blocks
        self.treatments = tables.treatments
        self.products = tables.products
        self.features = tables.features
        self.accounts = tables.accounts
        self.curves = tables.curves

        self.max_track = int(
            max(tables.tracks["track_id"].max(), self.fragments["track_id"].max())
        )
        self.ages = np.arange(MAX_AGE + 1, dtype=float)

        self._build_curves()
        self._build_treatments()
        self._build_blocks()
        self._verify_accounts()
        self._verify_transitions()

    # ---------------------------------------------------------------------- curves
    def _curve_lookup(self, curve_id: int) -> np.ndarray:
        """Evaluate a curve at every integer age, clamped exactly as the simulator does."""
        points = self.curves[self.curves["curve_id"] == int(curve_id)].sort_values("x")
        if points.empty:
            return np.zeros(MAX_AGE + 1, dtype=float)
        return np.interp(
            self.ages,
            points["x"].to_numpy(float),
            points["y"].to_numpy(float),
        )

    def _build_curves(self) -> None:
        size = self.max_track + 1
        self.hv_curve = np.zeros((size, MAX_AGE + 1), dtype=float)
        self.feature_curve = np.zeros((size, MAX_AGE + 1), dtype=float)
        self.cc_defined = np.zeros((size, MAX_AGE + 1), dtype=bool)
        self.cc_account_code = np.full(size, -1, dtype=np.int64)

        cc_products = self.products[self.products["treatment"].astype(str) == CC]
        for track, group in cc_products.groupby("track_id"):
            index = int(track)
            mask = np.ones(MAX_AGE + 1, dtype=bool)
            for row in group.itertuples(index=False):
                mask &= np.isfinite(self._curve_lookup(int(row.curve_id)))
            self.cc_defined[index] = mask
            priced = group[group["label"].astype(str).str.startswith("product.HarvestedVolume")]
            if len(priced) != 1:
                raise TileError(
                    f"track {index}: {len(priced)} HarvestedVolume CC products, expected exactly 1"
                )
            label = str(priced.iloc[0]["label"])
            if label not in CC_ACCOUNTS:
                raise TileError(
                    f"track {index}: CC writes {label!r}, which is not one of the expected "
                    f"harvest accounts {list(CC_ACCOUNTS)}"
                )
            self.cc_account_code[index] = CC_ACCOUNTS.index(label)
            self.hv_curve[index] = self._curve_lookup(int(priced.iloc[0]["curve_id"]))

        feature_rows = self.features.groupby("track_id").size()
        duplicated = [int(track) for track, count in feature_rows.items() if int(count) != 1]
        if duplicated:
            raise TileError(f"tracks {duplicated} carry more than one feature row")
        for row in self.features.itertuples(index=False):
            self.feature_curve[int(row.track_id)] = self._curve_lookup(int(row.curve_id))

    # ------------------------------------------------------------------ treatments
    def _build_treatments(self) -> None:
        size = self.max_track + 1
        self.cc_begin = np.full(size, -1, dtype=np.int64)
        self.cc_end = np.full(size, -1, dtype=np.int64)
        self.cc_new_track = np.full(size, -1, dtype=np.int64)
        self.cc_reset_age = np.zeros(size, dtype=np.int64)
        for row in self.treatments.itertuples(index=False):
            if str(row.treatment) != CC:
                continue
            track = int(row.track_id)
            self.cc_begin[track] = int(row.begin)
            self.cc_end[track] = int(row.end)
            self.cc_new_track[track] = int(row.new_track)
            self.cc_reset_age[track] = int(row.offset)

    # ---------------------------------------------------------------------- blocks
    def _build_blocks(self) -> None:
        fragments = self.fragments
        block_of = fragments["block_id"].to_numpy(np.int64)
        area = fragments["area_ha"].to_numpy(np.float64)
        track = fragments["track_id"].to_numpy(np.int64)

        self.block_ids = np.sort(np.unique(block_of))
        self.n_blocks = int(self.block_ids.size)
        self.n_fragments = int(block_of.size)
        self.frag_block_pos = np.searchsorted(self.block_ids, block_of).astype(np.int64)
        if self.frag_block_pos.size and (
            self.frag_block_pos.max() >= self.n_blocks
            or not np.array_equal(self.block_ids[self.frag_block_pos], block_of)
        ):
            raise TileError("a fragment references a block that is not in the block id set")
        self.frag_track = track
        self.frag_age = fragments["age"].to_numpy(np.int64)
        self.frag_area = area

        # Mirror ``Optimizer.candidates()``: the largest treatment-bearing fragment per
        # block, ties resolved by the first row in file order.
        treatment_tracks = np.unique(self.treatments["track_id"].to_numpy(np.int64))
        bearing = np.isin(track, treatment_tracks)
        order = np.lexsort((np.arange(self.n_fragments), -area, block_of))
        order = order[bearing[order]]
        if order.size == 0:
            raise TileError("no fragment sits on a track that offers a treatment")
        selected_blocks, first_positions = np.unique(block_of[order], return_index=True)
        if selected_blocks.size != self.n_blocks:
            raise TileError(
                f"{self.n_blocks - selected_blocks.size} blocks have no treatment-bearing "
                "fragment; the candidate index would drop them from the seed"
            )
        self.sel_pos = np.empty(self.n_blocks, dtype=np.int64)
        self.sel_pos[np.searchsorted(self.block_ids, selected_blocks)] = order[first_positions]

        self.frag_has_cc = self.cc_begin[track] >= 0
        self.frag_successor = np.where(
            self.frag_has_cc, self.cc_new_track[track], track
        ).astype(np.int64)
        self.frag_reset_age = np.where(
            self.frag_has_cc, self.cc_reset_age[track], 0
        ).astype(np.int64)

    # ---------------------------------------------------------------- verification
    def _verify_accounts(self) -> None:
        present = {str(value) for value in self.accounts["account"]}
        missing = [account for account in EXPECTED_ACCOUNTS if account not in present]
        if missing:
            raise TileError(f"accounts.parquet is missing the expected accounts {missing}")

    def _verify_transitions(self) -> None:
        """Fail loudly unless every CC successor is a fixed point at reset age 0.

        The seed's rotation bookkeeping keeps a harvested fragment on its successor
        track for every later CC and regrows it from the treatment's reset age.  A tile
        whose transitions say otherwise needs different bookkeeping, not a silent
        approximation.
        """
        for track in range(self.max_track + 1):
            if self.cc_begin[track] < 0:
                continue
            successor = int(self.cc_new_track[track])
            if successor < 0 or self.cc_begin[successor] < 0:
                raise TileError(f"track {track}: CC successor {successor} carries no CC")
            if int(self.cc_new_track[successor]) != successor:
                raise TileError(
                    f"track {track}: CC successor {successor} is not a fixed point of its own "
                    f"CC transition (it goes to {int(self.cc_new_track[successor])})"
                )
            if int(self.cc_reset_age[track]) != 0:
                raise TileError(
                    f"track {track}: CC reset age {int(self.cc_reset_age[track])} is not 0"
                )

    # ---------------------------------------------------------------------- values
    def entry_state(self, treated_year: np.ndarray, year: int) -> tuple[np.ndarray, np.ndarray]:
        """Return the per-fragment (track, age) a treatment at ``year`` would apply at."""
        treated = treated_year >= 0
        track = np.where(treated, self.frag_successor, self.frag_track)
        age = np.where(
            treated,
            self.frag_reset_age + (year - treated_year),
            self.frag_age + year,
        )
        return track, np.clip(age, 0, MAX_AGE)

    def block_account_volumes(self, track: np.ndarray, age: np.ndarray) -> np.ndarray:
        """Return the ``(n_blocks, n_accounts)`` volume a CC would write at this state."""
        values = self.frag_area * self.hv_curve[track, age]
        codes = self.cc_account_code[track]
        volumes = np.zeros((self.n_blocks, len(CC_ACCOUNTS)), dtype=np.float64)
        for code in range(len(CC_ACCOUNTS)):
            volumes[:, code] = np.bincount(
                self.frag_block_pos,
                weights=np.where(codes == code, values, 0.0),
                minlength=self.n_blocks,
            )
        return volumes

    def block_eligible(self, track: np.ndarray, age: np.ndarray, min_age: int) -> np.ndarray:
        """Return per-block CC eligibility, read off the block's selected fragment."""
        block_track = track[self.sel_pos]
        block_age = age[self.sel_pos]
        begin = np.maximum(self.cc_begin[block_track], min_age)
        has_cc = self.cc_begin[block_track] >= 0
        end = self.cc_end[block_track]
        within = (block_age >= begin) & ((end <= 0) | (block_age <= end))
        return has_cc & within & self.cc_defined[block_track, block_age]

    def initial_standing(self) -> float:
        """Total standing stock at year 0, every fragment valued on its own track."""
        return float((self.frag_area * self.feature_curve[self.frag_track, self.frag_age]).sum())


# ------------------------------------------------------------------------- seed builder


@dataclass(frozen=True)
class Simulation:
    """One pass of the deterministic estate simulation."""

    schedule: list[tuple[int, str, int]]
    per_account: np.ndarray
    totals: list[float]
    standing_after: list[float]
    setup_periods: list[int]


def choose_blocks(
    volumes: np.ndarray, eligible: np.ndarray, target: float, max_overshoot: float
) -> tuple[list[int], float]:
    """Pick block positions to approach ``target`` while minimising the worst overshoot.

    Large blocks are tried first while they fit under the band cap; when a single block
    is larger than the remaining need, the smallest block that still reaches the target
    is chosen rather than the largest one.  Stable ordering, no RNG.
    """
    order = eligible[np.argsort(-volumes[eligible], kind="stable")]
    cap = target * (1.0 + max_overshoot)
    chosen: list[int] = []
    total = 0.0
    values = volumes[order].tolist()
    for position, block in enumerate(order.tolist()):
        volume = values[position]
        if total + volume > cap:
            continue
        chosen.append(block)
        total += volume
        if total >= target:
            return chosen, total
    if total < target and order.size:
        remaining = np.setdiff1d(order, np.asarray(chosen, dtype=np.int64), assume_unique=False)
        if remaining.size:
            need = target - total
            candidates = remaining[volumes[remaining] >= need]
            if candidates.size:
                block = int(candidates[np.argmin(volumes[candidates])])
                chosen.append(block)
                total += float(volumes[block])
    return chosen, total


def simulate(
    model: RotationModel,
    target: float,
    *,
    focus: int | None = None,
    setup_target: float = 0.0,
    min_age: int = MIN_AGE,
    max_overshoot: float = MAX_OVERSHOOT,
    harvest_all: bool = False,
) -> Simulation:
    """Simulate the estate in ten-year periods and return its schedule and metrics.

    ``focus`` restricts the per-period fit to the entries that write one CC account.  A
    period in which no eligible entry writes it is a *setup* period: the builder then
    runs at ``setup_target`` on the entries that write the prerequisite accounts,
    because a first CC is what makes a later CC possible at all.
    """
    treated_year = np.full(model.n_fragments, -1, dtype=np.int64)
    per_account = np.zeros((PERIODS, len(CC_ACCOUNTS)), dtype=np.float64)
    totals: list[float] = []
    standing_after: list[float] = []
    setup_periods: list[int] = []
    schedule: list[tuple[int, str, int]] = []

    for period in range(PERIODS):
        year = period * PERIOD_YEARS
        track, age = model.entry_state(treated_year, year)
        volumes = model.block_account_volumes(track, age)
        eligible = model.block_eligible(track, age, min_age)
        block_totals = volumes.sum(axis=1)

        fit_values = block_totals
        fit_target = target
        if focus is not None:
            writes_focus = eligible & (volumes[:, focus] > 0.0)
            if writes_focus.any():
                eligible = writes_focus
                fit_values = volumes[:, focus]
            else:
                setup_periods.append(period + 1)
                fit_target = setup_target

        positions = np.flatnonzero(eligible)
        chosen: list[int] = []
        if harvest_all:
            chosen = positions.tolist()
        elif positions.size and fit_target > 0.0:
            chosen, _total = choose_blocks(fit_values, positions, fit_target, max_overshoot)

        if chosen:
            per_account[period] = volumes[chosen].sum(axis=0)
            chosen_mask = np.zeros(model.n_blocks, dtype=bool)
            chosen_mask[chosen] = True
            treated = chosen_mask[model.frag_block_pos] & model.frag_has_cc
            treated_year[treated] = year
            schedule.extend(
                (int(model.block_ids[block]), CC, int(year)) for block in chosen
            )
        totals.append(float(per_account[period].sum()))

        track_after, age_after = model.entry_state(treated_year, year)
        standing_after.append(
            float((model.frag_area * model.feature_curve[track_after, age_after]).sum())
        )

    return Simulation(
        schedule=schedule,
        per_account=per_account,
        totals=totals,
        standing_after=standing_after,
        setup_periods=setup_periods,
    )


def feasible(
    achieved: list[float],
    standing_after: list[float],
    target: float,
    initial_standing: float,
    inventory_floor: float,
) -> bool:
    """Every period meets the level rule and the standing stock stays above the floor."""
    if not all(value >= target * LEVEL_TOLERANCE for value in achieved):
        return False
    floor = inventory_floor * initial_standing
    return all(value >= floor for value in standing_after)


def bisect_max_sustainable(
    model: RotationModel,
    initial_standing: float,
    high: float,
    *,
    focus: int | None = None,
    setup_target: float = 0.0,
    window: list[int] | None = None,
    min_age: int = MIN_AGE,
    max_overshoot: float = MAX_OVERSHOOT,
    inventory_floor: float = INVENTORY_FLOOR,
) -> float:
    """Return the maximum sustainable flat level over ``window`` (all periods by default).

    An account that cannot be written in the window at all has no sustainable level:
    the rule is vacuous, so the answer is 0 rather than the search's upper bound.
    """
    if window is not None and not window:
        return 0.0
    low, top = 0.0, high
    for _ in range(BISECTION_STEPS):
        mid = (low + top) / 2.0
        result = simulate(
            model,
            mid,
            focus=focus,
            setup_target=setup_target,
            min_age=min_age,
            max_overshoot=max_overshoot,
        )
        series = result.totals if focus is None else result.per_account[:, focus].tolist()
        if window is not None:
            series = [series[period - 1] for period in window]
        if feasible(series, result.standing_after, mid, initial_standing, inventory_floor):
            low = mid
        else:
            top = mid
    return low


@dataclass(frozen=True)
class SeedResult:
    """The deterministic seed and everything the targets file needs from it."""

    schedule: pd.DataFrame
    max_sustainable_flat_total: float
    target_total: float
    per_account_level: dict[str, float]
    per_account_window: dict[str, list[int]]
    reference_balance: dict[str, float]
    per_account_realized: dict[str, list[float]]
    totals: list[float]
    standing_after: list[float]
    seed_feasible: bool
    entries_per_block: float
    one_shot_envelope: float
    initial_standing: float


def writable_windows(model: RotationModel, min_age: int = MIN_AGE) -> dict[str, list[int]]:
    """Return each CC account's writable window: the periods it can be written in at all.

    The window is read off a maximal CC-only schedule, which reaches every account as
    early as the tile's own transitions allow.
    """
    earliest = simulate(model, 0.0, min_age=min_age, harvest_all=True)
    windows: dict[str, list[int]] = {}
    for code, account in enumerate(CC_ACCOUNTS):
        written = np.flatnonzero(earliest.per_account[:, code] > 0.0)
        windows[account] = [int(period) + 1 for period in range(written[0], PERIODS)] if written.size else []
    return windows


def build_seed(model: RotationModel, min_age: int = MIN_AGE) -> SeedResult:
    """Build the rotation-aware deterministic seed on this tile's own dataset."""
    initial_standing = model.initial_standing()
    track0, age0 = model.entry_state(np.full(model.n_fragments, -1, dtype=np.int64), 0)
    eligible0 = model.block_eligible(track0, age0, min_age)
    envelope = float(model.block_account_volumes(track0, age0)[eligible0].sum())
    if envelope <= 0.0:
        raise TileError("no block is eligible for a CC at year 0; the tile cannot be seeded")

    high = envelope * 4.0
    max_total = bisect_max_sustainable(model, initial_standing, high, min_age=min_age)
    target = max_total * LEVEL_FRACTION
    final = simulate(model, target, min_age=min_age)

    windows = writable_windows(model, min_age=min_age)
    levels: dict[str, float] = {}
    realized: dict[str, list[float]] = {}
    for code, account in enumerate(CC_ACCOUNTS):
        levels[account] = bisect_max_sustainable(
            model,
            initial_standing,
            high,
            focus=code,
            setup_target=max_total,
            window=windows[account],
            min_age=min_age,
        )
        probe = simulate(
            model, levels[account], focus=code, setup_target=max_total, min_age=min_age
        )
        realized[account] = probe.per_account[:, code].tolist()

    schedule = pd.DataFrame(final.schedule, columns=["block_id", "treatment", "offset"])
    blocks = int(schedule["block_id"].nunique()) if len(schedule) else 0
    return SeedResult(
        schedule=schedule,
        max_sustainable_flat_total=max_total,
        target_total=target,
        per_account_level=levels,
        per_account_window=windows,
        # Each account's **own** period-1 value, read off the simulation that runs at that
        # account's own level.  The flat-total seed above is the wrong source: in period 1 every
        # eligible entry writes ``unmanaged``, so its period-1 column is the estate *total*, not
        # what the account delivers at its own level (N12-NT-S31: 31,242.01 total against
        # 12,045.67 own; L11-SK-S22: 775.73 against 245.80).
        reference_balance={account: float(realized[account][0]) for account in CC_ACCOUNTS},
        per_account_realized=realized,
        totals=final.totals,
        standing_after=final.standing_after,
        seed_feasible=feasible(
            final.totals, final.standing_after, target, initial_standing, INVENTORY_FLOOR
        ),
        entries_per_block=(len(schedule) / blocks) if blocks else 0.0,
        one_shot_envelope=envelope,
        initial_standing=initial_standing,
    )


# ----------------------------------------------------------------------------- targets


def level_row(account: str, period: int, minimum: float, notes: str) -> dict[str, object]:
    """A minimum-only level row: it pulls the level up and never pins it."""
    return {
        "account": account,
        "period": period,
        "year": period * PERIOD_YEARS,
        "period_width": PERIOD_YEARS,
        "flow": "",
        "minimum": minimum,
        "maximum": None,
        "min_weight": 1.0,
        "max_weight": 1.0,
        "normalization": "auto",
        "priority": 1,
        "shape": "linear",
        "active": True,
        "notes": notes,
    }


def band_row(account: str, notes: str) -> dict[str, object]:
    """A dominant +/-5% even-flow shape band referenced to period 1."""
    return {
        "account": account,
        "period": 1,
        "year": PERIOD_YEARS,
        "period_width": PERIOD_YEARS,
        "flow": "even",
        "flow_start_period": 1,
        "flow_end_period": PERIODS,
        "flow_reference_period": 1,
        "minimum": -BAND_PCT,
        "maximum": BAND_PCT,
        "min_weight": 10000.0,
        "max_weight": 10000.0,
        "normalization": "none",
        "priority": 1,
        "shape": "non_linear",
        "active": True,
        "notes": notes,
    }


def ndy_row(notes: str) -> dict[str, object]:
    """The ending-inventory NDY row over the final five periods."""
    return {
        "account": STOCK_ACCOUNT,
        "period": 1,
        "year": PERIOD_YEARS,
        "period_width": PERIOD_YEARS,
        "flow": "ndy",
        "flow_start_period": NDY_START_PERIOD,
        "flow_end_period": NDY_END_PERIOD,
        "minimum": 0.0,
        "maximum": None,
        "min_weight": 10.0,
        "max_weight": 1.0,
        "normalization": "auto",
        "priority": 1,
        "shape": "linear",
        "active": True,
        "notes": notes,
    }


def build_target_rows(seed: SeedResult) -> list[dict[str, object]]:
    """Build the corrected targets rows for one tile.

    Every pull is ``1.10 x`` that account's own bisected max sustainable flat level over
    that account's writable window, written as one number on all 20 rows.  No band row is
    written: our tiles carry no total harvest account, and a per-account band cannot
    constrain the total's shape (see "Why no band rows" in the module docstring).
    """
    rows: list[dict[str, object]] = []
    for account in CC_ACCOUNTS:
        level = seed.per_account_level[account]
        pull = round(level * PULL_FACTOR, 1)
        window = seed.per_account_window[account]
        span = (
            f"the level rule is applied over this account's writable window, periods "
            f"{window[0]}-{window[-1]}"
            if window
            else "a CC-only schedule never writes this account, so the pull is 0"
        )
        notes = (
            f"Minimum-only level pull = {PULL_FACTOR:.2f} x this account's own bisected max "
            f"sustainable flat level ({level:.6f} m3/period) = {level * PULL_FACTOR:.6f} "
            f"m3/period, rounded to {pull} m3/period; {span}. Over-performance is free."
        )
        rows.extend(level_row(account, period, pull, notes) for period in range(1, PERIODS + 1))
    rows.append(
        ndy_row(
            f"Ending-inventory NDY: managed growing stock must not decline over periods "
            f"{NDY_START_PERIOD}-{NDY_END_PERIOD}. Mitigates deterministic end-of-horizon "
            "drawdown."
        )
    )
    return rows


def rotation_constraining_reason(row: dict[str, object]) -> str | None:
    """Return why ``row`` would constrain rotations or harvest entries, or ``None``."""
    forbidden = sorted(FORBIDDEN_TARGET_KEYS.intersection(row))
    if forbidden:
        return f"carries the rotation/entry constraint key(s) {forbidden}"
    account = str(row.get("account", ""))
    if account not in EXPECTED_ACCOUNTS:
        return f"targets {account!r}, which is not a harvest or growing-stock account"
    flow = str(row.get("flow", "") or "")
    if flow not in ALLOWED_FLOWS:
        return f"uses the unknown flow kind {flow!r}"
    if int(row.get("priority", 1)) != 1:
        return f"uses priority {row.get('priority')!r}; every row must be priority 1"
    maximum = row.get("maximum")
    minimum = row.get("minimum")
    if flow == "":
        if maximum is not None:
            return "a maximum on a harvest account caps harvest entries per block"
        if minimum is None or not math.isfinite(float(minimum)) or float(minimum) < 0.0:
            return "a level row must carry a finite, non-negative minimum"
        return None
    if flow == "even":
        if account not in CC_ACCOUNTS:
            return f"an even-flow band on {account!r} is not a harvest-shape band"
        if minimum is None or maximum is None:
            return "a band row must carry both bounds"
        low, high = float(minimum), float(maximum)
        if not (low < 0.0 < high) or abs(low) != abs(high) or high > BAND_PCT:
            return "a band row must be a symmetric shape band of at most +/-5% around zero"
        return None
    if maximum is not None:
        return "a maximum on an NDY row caps the growing-stock series"
    return None


def validate_target_rows(
    rows: list[dict[str, object]], reference_balance: dict[str, float]
) -> None:
    """Fail loudly on any row that is invalid, infinite, or constrains rotations."""
    for index, row in enumerate(rows):
        reason = rotation_constraining_reason(row)
        if reason is not None:
            raise TargetsError(f"target row {index} ({row.get('account')!r}): {reason}")
        if str(row.get("flow", "") or "") == "even":
            account = str(row["account"])
            balance = float(reference_balance.get(account, 0.0))
            if balance <= 0.0:
                raise TargetsError(
                    f"target row {index}: a band row on {account!r} whose "
                    f"flow_reference_period balance is {balance} makes the objective infinite"
                )


def render_targets_yaml(rows: list[dict[str, object]]) -> str:
    """Render target rows as the YAML the optimizer reads."""
    blocks = ["targets:\n"]
    for row in rows:
        for position, (key, value) in enumerate(row.items()):
            prefix = "- " if position == 0 else "  "
            if value is None:
                scalar = "null"
            elif isinstance(value, bool):
                scalar = "true" if value else "false"
            elif isinstance(value, str):
                scalar = json.dumps(value)
            else:
                scalar = str(value)
            blocks.append(f"{prefix}{key}: {scalar}\n")
    return "".join(blocks)


def write_targets_file(
    path: Path, rows: list[dict[str, object]], reference_balance: dict[str, float]
) -> None:
    """Validate the rows and write the targets file."""
    validate_target_rows(rows, reference_balance)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_targets_yaml(rows), encoding="utf-8")


# ---------------------------------------------------------------------------- optimize


def optimize_command(
    *, ws4: Path, dataset: Path, targets: Path, seed: Path, out: Path
) -> list[str]:
    """Return the exact ``ws4 optimize`` command this driver runs."""
    command = [
        str(ws4),
        "optimize",
        "--dataset",
        str(dataset),
        "--targets",
        str(targets),
        "--out",
        str(out),
        "--years",
        str(HORIZON_YEARS),
        "--iterations",
        str(ITERATIONS),
        "--seed",
        str(SEARCH_SEED),
        "--threads",
        str(THREADS),
        "--time-limit",
        TIME_LIMIT,
        "--lns-weight",
        str(LNS_WEIGHT),
        "--lns-destroy",
        str(LNS_DESTROY),
        "--lns-max-destroy",
        str(LNS_MAX_DESTROY),
        "--initial-schedule",
        str(seed),
    ]
    validate_optimize_command(command)
    return command


def validate_optimize_command(command: list[str]) -> None:
    """Fail loudly if a flag the state engine refuses ever reaches the command."""
    offending = [flag for flag in FORBIDDEN_OPTIMIZE_FLAGS if flag in command]
    if offending:
        raise TileError(f"the state engine refuses {offending}; remove them from the command")


def run_with_rusage(command: list[str], log_path: Path) -> tuple[int, float, int]:
    """Run ``command``, returning (exit code, wall seconds, peak RSS bytes)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        _pid, status, usage = os.wait4(process.pid, 0)
        process.returncode = os.waitstatus_to_exitcode(status)
    wall_seconds = time.monotonic() - started
    return int(process.returncode), wall_seconds, int(usage.ru_maxrss) * 1024


# ------------------------------------------------------------------------- run reading


def per_period_sums(values: pd.DataFrame, account: str) -> list[float]:
    """Sum one account's annual values into the twenty accounting periods."""
    by_offset = values[values["account"] == account].set_index("offset")["value"]
    return [
        float(by_offset.reindex(range((period - 1) * PERIOD_YEARS, period * PERIOD_YEARS)).fillna(0.0).sum())
        for period in range(1, PERIODS + 1)
    ]


def period_end_values(values: pd.DataFrame, account: str, periods: range) -> list[float]:
    """Return one account's value at each requested period's final offset."""
    by_offset = values[values["account"] == account].set_index("offset")["value"]
    return [float(by_offset.get(period * PERIOD_YEARS - 1, float("nan"))) for period in periods]


def ndy_result(values: pd.DataFrame) -> dict[str, object]:
    """Read the NDY window off the run's own growing-stock series."""
    periods = range(NDY_START_PERIOD - 1, NDY_END_PERIOD + 1)
    series = period_end_values(values, STOCK_ACCOUNT, periods)
    deltas = [float(series[index + 1] - series[index]) for index in range(len(series) - 1)]
    met = sum(1 for delta in deltas if delta >= -NDY_TOLERANCE)
    return {
        "window_periods": list(range(NDY_START_PERIOD, NDY_END_PERIOD + 1)),
        "period_end_values": series[1:],
        "deltas": deltas,
        "met_rows": met,
        "compared_rows": len(deltas),
        "satisfied": met == len(deltas),
    }


def read_run_metrics(
    run_dir: Path, *, seed: SeedResult, target_rows: int, band_pct: float = BAND_PCT
) -> dict[str, object]:
    """Read what the run realized, straight from its own outputs."""
    values = pd.read_csv(run_dir / "account_values.csv")
    state_watch = json.loads((run_dir / "state-watch.json").read_text(encoding="utf-8"))
    schedule = pd.read_csv(run_dir / "schedule.csv")

    target_accounts = values[values["account"].isin(EXPECTED_ACCOUNTS)]
    non_finite = int((~np.isfinite(target_accounts["value"].to_numpy(float))).sum())
    per_account = {account: per_period_sums(values, account) for account in CC_ACCOUNTS}
    totals = [
        float(sum(per_account[account][index] for account in CC_ACCOUNTS)) for index in range(PERIODS)
    ]
    reference = totals[0]
    deviation = (
        max(abs(100.0 * (value - reference) / reference) for value in totals)
        if reference > 0.0
        else float("inf")
    )
    blocks = int(schedule["block_id"].nunique())
    objective = state_watch.get("objective")
    objective_finite = objective is not None and math.isfinite(float(objective))

    return {
        "exact_match": bool(state_watch.get("exact_match")),
        "target_account_non_finite": non_finite,
        "objective": objective,
        "verified_objective": state_watch.get("verified_objective"),
        "objective_finite": bool(objective_finite),
        "seed_blocks": state_watch.get("seed_blocks"),
        "seed_dropped": state_watch.get("seed_dropped"),
        "engine_elapsed_seconds": state_watch.get("elapsed"),
        "per_period_account_values": per_account,
        "per_period_total_m3": totals,
        "max_abs_deviation_from_period1_pct": deviation,
        "band_limit_pct": band_pct,
        "schedule_rows": len(schedule),
        "blocks_scheduled": blocks,
        "entries_per_block": (len(schedule) / blocks) if blocks else 0.0,
        "ndy": ndy_result(values),
        "target_rows": target_rows,
        "seed_feasible": seed.seed_feasible,
        "bisected_max_sustainable_flat_total_m3_per_period": seed.max_sustainable_flat_total,
        "seed_target_total_m3_per_period": seed.target_total,
        "per_account_pull_m3_per_period": {
            account: round(seed.per_account_level[account] * PULL_FACTOR, 1)
            for account in CC_ACCOUNTS
        },
        "per_account_writable_window": seed.per_account_window,
        "seed_reference_balance": seed.reference_balance,
        "seed_per_period_total_m3": seed.totals,
        "seed_standing_after_m3": seed.standing_after,
        "seed_per_account_realized_at_own_level": seed.per_account_realized,
    }


def classify_run(metrics: dict[str, object]) -> str:
    """Return the run's status from its own replay, finiteness and band evidence.

    ``invalid`` when the replay does not match, the objective is not finite, or a target
    account is not finite.  ``valid_off_band`` when those pass but the realized **total**
    leaves the band — the replay is trustworthy, the profile this driver exists to measure is
    not usable, and a missing deviation or band limit counts as off band so a run is never
    reported ``valid`` on evidence that was not read.
    """
    if not (
        metrics.get("exact_match")
        and metrics.get("target_account_non_finite") == 0
        and metrics.get("objective_finite")
    ):
        return RUN_STATUS_INVALID
    deviation = metrics.get("max_abs_deviation_from_period1_pct")
    band = metrics.get("band_limit_pct")
    if deviation is None or band is None or float(deviation) > float(band):
        return RUN_STATUS_OFF_BAND
    return RUN_STATUS_VALID


# -------------------------------------------------------------------------- tile record


def record_path(out: Path, tile: str) -> Path:
    return out / "records" / f"{tile}.json"


def load_record(path: Path) -> dict[str, object] | None:
    """Return a previously written record, or ``None`` when it is absent or unreadable."""
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return record if isinstance(record, dict) else None


def record_is_valid(record: dict[str, object] | None) -> bool:
    """Return whether a record reports a usable run that a resumed campaign may keep.

    A record only qualifies when it reports ``valid`` **and** carries the band evidence that
    status was judged on: a record written before the gate existed can say ``valid`` for a run
    whose realized total left the band, and a resumed campaign must not keep it.
    """
    if not record:
        return False
    if record.get("run_status") != RUN_STATUS_VALID:
        return False
    if not all(column in record for column in LABEL_COLUMNS):
        return False
    if not (record.get("exact_match") and record.get("target_account_non_finite") == 0):
        return False
    deviation = record.get("max_abs_deviation_from_period1_pct")
    band = record.get("band_limit_pct")
    return deviation is not None and band is not None and float(deviation) <= float(band)


def should_skip(path: Path, *, force: bool) -> bool:
    """Return whether a tile may be skipped because its record already reports a valid run."""
    if force:
        return False
    return record_is_valid(load_record(path))


def write_record(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------ memory guard


def available_memory_bytes() -> int:
    """Return the host's available memory in bytes."""
    try:
        text = Path("/proc/meminfo").read_text(encoding="utf-8")
    except OSError as error:
        raise MemoryGuardError(f"cannot read /proc/meminfo: {error}") from error
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise MemoryGuardError("/proc/meminfo carries no MemAvailable line; the guard cannot pass")


def memory_guard_allows(
    available_bytes: int,
    *,
    tile_peak_gib: float = DEFAULT_TILE_PEAK_GIB,
    factor: float = DEFAULT_MEMORY_GUARD_FACTOR,
) -> bool:
    """Return whether one more tile job may start on this host."""
    return available_bytes >= factor * tile_peak_gib * GIB


# ------------------------------------------------------------------------- per-tile job


@dataclass(frozen=True)
class TileOutcome:
    """What one tile job produced."""

    tile: str
    record: dict[str, object]
    skipped: bool


def process_tile(
    tile: str,
    *,
    tiles_root: Path,
    out: Path,
    ws4: Path,
    force: bool,
    band_pct: float = BAND_PCT,
    tile_peak_gib: float = DEFAULT_TILE_PEAK_GIB,
    memory_guard_factor: float = DEFAULT_MEMORY_GUARD_FACTOR,
) -> TileOutcome:
    """Build the seed and targets for one tile, run the optimizer, and record the result."""
    path = record_path(out, tile)
    existing = load_record(path)
    if should_skip(path, force=force):
        return TileOutcome(tile=tile, record=existing or {}, skipped=True)

    dataset = tiles_root / tile / "dataset"
    tile_dir = out / tile
    seed_path = tile_dir / "seed.csv"
    targets_path = tile_dir / "targets.yaml"
    run_dir = tile_dir / "run"
    log_path = tile_dir / "optimize.log"

    # Every record carries the band limit it was judged against and the realized deviation; a
    # tile that never ran has no deviation to record.
    base = {
        "tile": tile,
        "dataset": str(dataset),
        "band_limit_pct": band_pct,
        "max_abs_deviation_from_period1_pct": None,
    }

    if not memory_guard_allows(
        available_memory_bytes(), tile_peak_gib=tile_peak_gib, factor=memory_guard_factor
    ):
        record = labelled(
            {**base, "reason": "available memory below the per-tile guard"},
            source_tile=tile,
            run_status=RUN_STATUS_REFUSED,
        )
        write_record(path, record)
        return TileOutcome(tile=tile, record=record, skipped=False)

    try:
        model = RotationModel(read_tile_tables(dataset))
        seed = build_seed(model)
        rows = build_target_rows(seed)
        write_targets_file(targets_path, rows, seed.reference_balance)
        seed_path.parent.mkdir(parents=True, exist_ok=True)
        seed.schedule.to_csv(seed_path, index=False)
        command = optimize_command(
            ws4=ws4, dataset=dataset, targets=targets_path, seed=seed_path, out=run_dir
        )
        exit_code, wall_seconds, peak_rss = run_with_rusage(command, log_path)
        if exit_code != 0:
            raise TileError(f"ws4 optimize exited {exit_code}; see {log_path}")
        metrics = read_run_metrics(run_dir, seed=seed, target_rows=len(rows), band_pct=band_pct)
    except (TileError, TargetsError, OSError, ValueError, KeyError) as error:
        record = labelled(
            {**base, "reason": f"{type(error).__name__}: {error}"},
            source_tile=tile,
            run_status=RUN_STATUS_FAILED,
        )
        write_record(path, record)
        return TileOutcome(tile=tile, record=record, skipped=False)

    status = classify_run(metrics)
    record = labelled(
        {
            **base,
            "seed_path": str(seed_path),
            "targets_path": str(targets_path),
            "run_dir": str(run_dir),
            "command": command,
            "wall_seconds": wall_seconds,
            "peak_rss_bytes": peak_rss,
            "peak_rss_gib": peak_rss / GIB,
            "blocks": model.n_blocks,
            "fragments": model.n_fragments,
            "area_ha": float(model.frag_area.sum()),
            **metrics,
        },
        source_tile=tile,
        run_status=status,
    )
    write_record(path, record)
    return TileOutcome(tile=tile, record=record, skipped=False)


# ------------------------------------------------------------------------------ rollup


def rollup_frame(records: list[dict[str, object]]) -> pd.DataFrame:
    """Sum the per-period account values across tiles into one labelled frame."""
    usable = [record for record in records if record.get("run_status") == RUN_STATUS_VALID]
    columns = [
        "period",
        "account",
        "value_m3",
        "tile_count",
        "source_tile",
        "run_status",
        *LABEL_COLUMNS,
    ]
    if not usable:
        return pd.DataFrame(columns=columns)

    rows: list[dict[str, object]] = []
    status = "complete" if len(usable) == len(records) else "partial"
    for account in CC_ACCOUNTS:
        for index in range(PERIODS):
            total = 0.0
            contributing = 0
            for record in usable:
                by_account = record.get("per_period_account_values")
                if not isinstance(by_account, dict):
                    continue
                values = by_account.get(account)
                if not values:
                    continue
                total += float(values[index])
                contributing += 1
            rows.append(
                labelled(
                    {
                        "period": index + 1,
                        "account": account,
                        "value_m3": total,
                        "tile_count": contributing,
                    },
                    source_tile=ROLLUP_SOURCE_TILE,
                    run_status=status,
                )
            )
    return pd.DataFrame(rows, columns=columns)


def rollup_summary(records: list[dict[str, object]]) -> dict[str, object]:
    """Build the campaign summary: totals, per-period totals and the per-tile spread."""
    usable = [record for record in records if record.get("run_status") == RUN_STATUS_VALID]
    per_period_totals = [0.0] * PERIODS
    for record in usable:
        for index, value in enumerate(record.get("per_period_total_m3", []) or []):
            per_period_totals[index] += float(value)

    tile_means = [
        float(np.mean(record.get("per_period_total_m3", []) or [0.0])) for record in usable
    ]
    entries = [float(record.get("entries_per_block", 0.0)) for record in usable]

    def spread(values: list[float]) -> dict[str, float]:
        if not values:
            return {"min": 0.0, "median": 0.0, "max": 0.0}
        return {
            "min": float(np.min(values)),
            "median": float(np.median(values)),
            "max": float(np.max(values)),
        }

    return labelled(
        {
            "tile_count": len(usable),
            "tiles_requested": len(records),
            "tiles_valid": len(usable),
            "total_blocks": int(sum(int(record.get("blocks", 0)) for record in usable)),
            "total_fragments": int(sum(int(record.get("fragments", 0)) for record in usable)),
            "total_area_ha": float(sum(float(record.get("area_ha", 0.0)) for record in usable)),
            "per_period_total_m3": per_period_totals,
            "per_tile_spread": {
                "mean_per_period_total_m3": spread(tile_means),
                "entries_per_block": spread(entries),
            },
        },
        source_tile=ROLLUP_SOURCE_TILE,
        run_status="complete" if len(usable) == len(records) and records else "partial",
    )


# --------------------------------------------------------------------------------- CLI


def resolve_tiles(tiles_root: Path, tiles: list[str] | None, tile_glob: str | None, limit: int | None) -> list[str]:
    """Resolve the tile list from an explicit list, a glob, or both."""
    if not tiles and not tile_glob:
        raise TileError("pass --tiles and/or --tile-glob; this driver never runs the whole corpus by default")
    selected = list(tiles or [])
    if tile_glob:
        selected.extend(sorted(path.name for path in tiles_root.glob(tile_glob) if path.is_dir()))
    ordered: list[str] = []
    for tile in selected:
        if tile not in ordered:
            ordered.append(tile)
    if limit is not None:
        ordered = ordered[:limit]
    missing = [tile for tile in ordered if not (tiles_root / tile / "dataset").is_dir()]
    if missing:
        raise TileError(f"no compiled dataset under {tiles_root} for {missing}")
    return ordered


def dry_run_plan(
    tile: str,
    *,
    tiles_root: Path,
    out: Path,
    ws4: Path,
    force: bool,
    band_pct: float = BAND_PCT,
) -> dict[str, object]:
    """Return the plan for one tile without building anything."""
    dataset = tiles_root / tile / "dataset"
    tile_dir = out / tile
    seed_path = tile_dir / "seed.csv"
    targets_path = tile_dir / "targets.yaml"
    run_dir = tile_dir / "run"
    return {
        "tile": tile,
        "dataset": str(dataset),
        "seed_path": str(seed_path),
        "targets_path": str(targets_path),
        "run_dir": str(run_dir),
        "record_path": str(record_path(out, tile)),
        "would_skip": should_skip(record_path(out, tile), force=force),
        "memory_guard_gib": DEFAULT_MEMORY_GUARD_FACTOR * DEFAULT_TILE_PEAK_GIB,
        "band_limit_pct": band_pct,
        "command": optimize_command(
            ws4=ws4, dataset=dataset, targets=targets_path, seed=seed_path, out=run_dir
        ),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tiles", nargs="*", default=None, help="explicit tile slugs")
    parser.add_argument("--tile-glob", default=None, help="glob over the tiles root, e.g. 'I18-*'")
    parser.add_argument("--limit", type=int, default=None, help="use at most N tiles")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--force", action="store_true", help="re-run tiles whose record is already valid")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ws4", type=Path, default=DEFAULT_WS4)
    parser.add_argument("--tiles-root", type=Path, default=DEFAULT_TILES_ROOT)
    parser.add_argument(
        "--band-pct",
        type=float,
        default=BAND_PCT,
        help="acceptance band on the realized total profile, percent of period 1",
    )
    parser.add_argument("--tile-peak-gib", type=float, default=DEFAULT_TILE_PEAK_GIB)
    parser.add_argument("--memory-guard-factor", type=float, default=DEFAULT_MEMORY_GUARD_FACTOR)
    parser.add_argument("--dry-run", action="store_true", help="print the plan and run nothing")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        tiles = resolve_tiles(args.tiles_root, args.tiles, args.tile_glob, args.limit)
    except TileError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.dry_run:
        plans = [
            dry_run_plan(
                tile,
                tiles_root=args.tiles_root,
                out=args.out,
                ws4=args.ws4,
                force=args.force,
                band_pct=args.band_pct,
            )
            for tile in tiles
        ]
        print(json.dumps({"dry_run": True, "jobs": args.jobs, "tiles": plans}, indent=2))
        return 0

    outcomes: list[TileOutcome] = []
    if args.jobs <= 1:
        outcomes = [
            process_tile(
                tile,
                tiles_root=args.tiles_root,
                out=args.out,
                ws4=args.ws4,
                force=args.force,
                band_pct=args.band_pct,
                tile_peak_gib=args.tile_peak_gib,
                memory_guard_factor=args.memory_guard_factor,
            )
            for tile in tiles
        ]
    else:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futures = [
                pool.submit(
                    process_tile,
                    tile,
                    tiles_root=args.tiles_root,
                    out=args.out,
                    ws4=args.ws4,
                    force=args.force,
                    band_pct=args.band_pct,
                    tile_peak_gib=args.tile_peak_gib,
                    memory_guard_factor=args.memory_guard_factor,
                )
                for tile in tiles
            ]
            outcomes = [future.result() for future in futures]

    records = [outcome.record for outcome in outcomes]
    args.out.mkdir(parents=True, exist_ok=True)
    rollup_frame(records).to_csv(args.out / "rollup_period_account_totals.csv", index=False)
    summary = rollup_summary(records)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"summary": summary, "skipped": [o.tile for o in outcomes if o.skipped]}, indent=2))
    return 0 if all(outcome.record.get("run_status") == RUN_STATUS_VALID for outcome in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
