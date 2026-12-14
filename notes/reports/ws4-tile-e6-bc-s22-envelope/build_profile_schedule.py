#!/usr/bin/env python3
"""Build the deterministic, profile-paced seed schedule for the tile lane.

This is the seed step of the lane (``ws4 build`` -> ``ws4 validate`` -> this script ->
``ws4 simulate`` -> ``ws4 report``). It reads the compiled dataset and the profile CSV and
writes a ``block_id,treatment,offset`` schedule plus a summary, without touching the
repository.

The estate model here replays the simulator's own rules fragment by fragment, so the
seed's numbers and the simulator's realized numbers are the same quantity:

* a treatment is applied to every fragment of the block whose *current* track offers it,
  valued at the fragment's pre-treatment age (area x product curve at that age);
* the fragment then moves to the treatment's ``new_track`` and its age is set to the
  treatment's ``offset`` (absolute) or advanced by it (``relative``);
* features are read after the year's treatments, and every fragment ages one year per step.

Operability is the recipe's own declared minimum age: a block is eligible only when every
fragment it would treat is at least ``treatments.begin`` years old. The engine does not
enforce that bound, so the seed enforces it rather than harvesting below the declared
minimum age.

Pacing is the reference greedy: take the largest eligible blocks that fit under
``need x (1 + max_overshoot)``, and when the pass still falls short, add the smallest
block that closes the gap. A period that cannot be filled at its first year is topped up in
the following years of the same period. Nothing is random: ties break on the block id, so
the same dataset and profile always produce the same schedule.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TREATMENT = "CC"
TARGET_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
STOCK_ACCOUNT = "feature.Yield.managed.Total"
SEED_RULE = 0.99


class SeedError(RuntimeError):
    """Raised when the seed cannot be built from the compiled dataset and profile."""


class EstateModel:
    """A fragment-level replay of the simulator's treatment and account rules."""

    def __init__(self, dataset: Path, treatment: str = TREATMENT) -> None:
        self.dataset = Path(dataset)
        self.treatment = treatment
        fragments = pd.read_parquet(self.dataset / "fragments.parquet")
        treatments = pd.read_parquet(self.dataset / "treatments.parquet")
        products = pd.read_parquet(self.dataset / "products.parquet")
        features = pd.read_parquet(self.dataset / "features.parquet")
        curves = pd.read_parquet(self.dataset / "curves.parquet")

        self.area = fragments["area_ha"].to_numpy(float)
        self.initial_track = fragments["track_id"].to_numpy(np.int64)
        self.initial_age = fragments["age"].to_numpy(np.int64)
        block_ids = fragments["block_id"].to_numpy(np.int64)
        self.block_ids, self.block_pos = np.unique(block_ids, return_inverse=True)
        self.n_blocks = int(self.block_ids.size)

        self.age_max = int(curves["x"].max())
        self._table, self._row_of = self._curve_table(curves)
        track_count = int(
            max(
                fragments["track_id"].max(),
                treatments["track_id"].max(),
                treatments["new_track"].max(),
            )
        ) + 1

        self.new_track = np.full(track_count, -1, dtype=np.int64)
        self.reset_age = np.zeros(track_count, dtype=np.int64)
        self.relative = np.zeros(track_count, dtype=bool)
        self.begin_age = np.full(track_count, -1, dtype=np.int64)
        for row in treatments.itertuples(index=False):
            if str(row.treatment) != treatment:
                continue
            track = int(row.track_id)
            self.new_track[track] = int(row.new_track)
            self.reset_age[track] = int(row.offset)
            self.relative[track] = bool(int(getattr(row, "relative", 0)))
            self.begin_age[track] = int(row.begin)
        if not (self.new_track >= 0).any():
            raise SeedError(f"no track in {self.dataset} offers the {treatment!r} treatment")

        self.harvest_row = np.full(track_count, -1, dtype=np.int64)
        for row in products.itertuples(index=False):
            if str(row.treatment) != treatment or str(row.label) != TARGET_ACCOUNT:
                continue
            row_index = self._row_of.get(int(row.curve_id))
            if row_index is None:
                raise SeedError(f"curve {row.curve_id} is absent from curves.parquet")
            self.harvest_row[int(row.track_id)] = row_index
        if not (self.harvest_row >= 0).any():
            raise SeedError(f"no track writes {TARGET_ACCOUNT!r}")

        self.stock_row = np.full(track_count, -1, dtype=np.int64)
        for row in features.itertuples(index=False):
            if str(row.label) != STOCK_ACCOUNT:
                continue
            row_index = self._row_of.get(int(row.curve_id))
            if row_index is None:
                raise SeedError(f"curve {row.curve_id} is absent from curves.parquet")
            self.stock_row[int(row.track_id)] = row_index
        if not (self.stock_row >= 0).any():
            raise SeedError(f"no track carries {STOCK_ACCOUNT!r}")

        # A track that offers the treatment must be able to value it. Without this
        # check an unmapped track silently borrowed an unrelated curve row: row
        # zero when a block was valued and the last row when a treatment was
        # applied, so two different curves influenced block ranking and scheduled
        # volume. Refusing at construction keeps both paths on one mapping.
        offering = np.flatnonzero(self.new_track >= 0)
        unmapped = [int(track) for track in offering if self.harvest_row[track] < 0]
        if unmapped:
            raise SeedError(
                f"{self.dataset}: tracks {unmapped} offer the {treatment!r} treatment "
                f"but carry no {TARGET_ACCOUNT!r} product mapping, so the seed "
                "cannot value or apply a treatment for them"
            )
        self.track_mapping = {
            "tracks_offering_treatment": [int(track) for track in offering],
            "tracks_without_harvest_mapping": unmapped,
            "tracks_without_stock_account": [
                int(track) for track in np.flatnonzero(self.stock_row < 0)
            ],
            "stock_account_note": (
                "a track that does not carry the managed yield account contributes "
                "zero to it, which is the simulator's own account semantics; a "
                "track that offers the treatment must carry the harvest account"
            ),
        }

        self.track = self.initial_track.copy()
        self.age = self.initial_age.copy()

    def _curve_table(self, curves: pd.DataFrame) -> tuple[np.ndarray, dict[int, int]]:
        """Return the integer-age curve table and the curve-id to row map."""
        if curves.empty:
            raise SeedError("curves.parquet is empty")
        frame = curves.sort_values(["curve_id", "x"])
        grid = np.arange(self.age_max + 1, dtype=float)
        table = np.zeros((frame["curve_id"].nunique(), self.age_max + 1), dtype=float)
        row_of: dict[int, int] = {}
        for row, (curve_id, points) in enumerate(frame.groupby("curve_id", sort=True)):
            table[row] = np.interp(
                grid, points["x"].to_numpy(float), points["y"].to_numpy(float)
            )
            row_of[int(curve_id)] = row
        return table, row_of

    def _gather(self, rows: np.ndarray, ages: np.ndarray) -> np.ndarray:
        return self._table[rows, np.clip(ages, 0, self.age_max)]

    def treatable(self) -> np.ndarray:
        """Return the per-fragment mask of fragments whose track offers the treatment."""
        return self.new_track[self.track] >= 0

    def block_volumes(self) -> tuple[np.ndarray, np.ndarray]:
        """Return the per-block harvest volume and the per-block eligibility mask."""
        treatable = self.treatable()
        # Only treatable fragments are valued, and they are valued through exactly
        # the mapping ``apply`` uses, so candidate valuation and treatment
        # application can never disagree about a fragment's curve.
        values = np.zeros(self.area.size, dtype=float)
        if treatable.any():
            rows = self.harvest_row[self.track[treatable]]
            values[treatable] = self.area[treatable] * self._gather(
                rows, self.age[treatable]
            )
        volume = np.bincount(self.block_pos, weights=values, minlength=self.n_blocks)
        young = treatable & (self.age < self.begin_age[self.track])
        young_count = np.bincount(
            self.block_pos, weights=young.astype(float), minlength=self.n_blocks
        )
        treatable_count = np.bincount(
            self.block_pos, weights=treatable.astype(float), minlength=self.n_blocks
        )
        eligible = (treatable_count > 0) & (young_count == 0)
        return volume, eligible

    def apply(self, block_positions: np.ndarray) -> float:
        """Apply the treatment to the given blocks and return the volume produced."""
        if block_positions.size == 0:
            return 0.0
        selected = np.zeros(self.n_blocks, dtype=bool)
        selected[block_positions] = True
        mask = selected[self.block_pos] & self.treatable()
        rows = self.harvest_row[self.track[mask]]
        harvest = float(
            (self.area[mask] * self._gather(rows, self.age[mask])).sum()
        )
        current = self.track[mask]
        ages = self.age[mask]
        self.track[mask] = self.new_track[current]
        self.age[mask] = np.where(
            self.relative[current], ages + self.reset_age[current], self.reset_age[current]
        )
        return harvest

    def stock(self) -> float:
        """Return the standing stock of the managed yield account."""
        rows = self.stock_row[self.track]
        mask = rows >= 0
        return float((self.area[mask] * self._gather(rows[mask], self.age[mask])).sum())


def choose_blocks(
    volume: np.ndarray, order: np.ndarray, need: float, max_overshoot: float
) -> tuple[np.ndarray, float]:
    """Return the blocks that approach ``need`` and the volume they carry.

    Large blocks are taken first while they fit under ``need x (1 + max_overshoot)``. When
    the pass still falls short, the smallest block that closes the gap is added rather than
    the largest, so the overshoot stays as small as the block population allows.
    """
    cap = need * (1.0 + max_overshoot)
    chosen: list[int] = []
    total = 0.0
    for block in order.tolist():
        value = float(volume[block])
        if total + value > cap:
            continue
        chosen.append(block)
        total += value
        if total >= need:
            return np.asarray(chosen, dtype=np.int64), total
    if total < need and order.size:
        taken = np.zeros(volume.size, dtype=bool)
        taken[chosen] = True
        remaining = order[~taken[order]]
        gap = need - total
        candidates = remaining[volume[remaining] >= gap]
        if candidates.size:
            # np.argmin takes no `kind` argument; a stable argsort over the candidate
            # volumes reproduces the intended "first candidate in block order wins"
            # tie-break without the invalid keyword.
            best = int(candidates[int(np.argsort(volume[candidates], kind="stable")[0])])
            chosen.append(best)
            total += float(volume[best])
    return np.asarray(chosen, dtype=np.int64), total


def read_profile(path: Path, period_years: int) -> tuple[np.ndarray, float]:
    """Return the per-period target totals and the profile total."""
    profile = pd.read_csv(path)
    if list(profile.columns) != ["offset", "annual_m3"]:
        raise SeedError(f"{path}: expected columns offset,annual_m3")
    raw_offsets = profile["offset"].to_numpy(float)
    if not np.isfinite(raw_offsets).all():
        raise SeedError(f"{path}: the profile carries a non-finite offset")
    if not np.all(raw_offsets == np.floor(raw_offsets)):
        raise SeedError(f"{path}: the profile carries a fractional offset")
    offsets = raw_offsets.astype(np.int64)
    expected = np.arange(offsets.size, dtype=np.int64)
    if not np.array_equal(offsets, expected):
        raise SeedError(
            f"{path}: the profile offsets are not exactly 0..{offsets.size - 1} in "
            "ascending order; a duplicated, missing or reordered offset would "
            "otherwise be paced as if it were a distinct year"
        )
    annual = profile["annual_m3"].to_numpy(float)
    if not np.isfinite(annual).all() or (annual < 0).any():
        raise SeedError(f"{path}: the profile carries non-finite or negative values")
    if annual.size % period_years:
        raise SeedError(
            f"{path}: {annual.size} annual rows do not divide into {period_years}-year periods"
        )
    periods = annual.size // period_years
    return annual.reshape(periods, period_years).sum(axis=1), float(annual.sum())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=str, required=True)
    parser.add_argument("--profile", type=str, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--period-years", type=int, default=10)
    parser.add_argument("--max-overshoot", type=float, default=0.05)
    parser.add_argument("--inventory-floor", type=float, default=0.7)
    args = parser.parse_args()

    period_targets, profile_total = read_profile(Path(args.profile), args.period_years)
    periods = int(period_targets.size)
    years = periods * args.period_years

    model = EstateModel(Path(args.dataset))
    initial_stock = model.stock()
    if initial_stock <= 0.0:
        raise SeedError("the compiled dataset carries no managed standing stock")

    achieved = np.zeros(periods, dtype=float)
    standing = np.zeros(years, dtype=float)
    rows: list[dict[str, object]] = []
    for year in range(years):
        period = year // args.period_years
        need = period_targets[period] - achieved[period]
        if need > 0.0:
            volume, eligible = model.block_volumes()
            candidates = np.flatnonzero(eligible)
            if candidates.size:
                order = candidates[np.argsort(-volume[candidates], kind="stable")]
                chosen, _ = choose_blocks(volume, order, need, args.max_overshoot)
                if chosen.size:
                    produced = model.apply(chosen)
                    achieved[period] += produced
                    rows.extend(
                        {
                            "block_id": int(model.block_ids[position]),
                            "treatment": TREATMENT,
                            "offset": int(year),
                        }
                        for position in chosen.tolist()
                    )
        standing[year] = model.stock()
        model.age = model.age + 1

    if not rows:
        raise SeedError("no block was eligible for the treatment over the whole horizon")

    schedule = pd.DataFrame(rows, columns=["block_id", "treatment", "offset"])
    schedule = schedule.sort_values(["offset", "block_id"], kind="stable")
    if schedule.duplicated(subset=["block_id", "offset"]).any():
        raise SeedError("a block is scheduled twice in the same year")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    schedule.to_csv(args.out, index=False)

    periods_met = int(np.sum(achieved >= period_targets * SEED_RULE))
    floor = args.inventory_floor * initial_stock
    standing_floor_ok = bool(np.all(standing >= floor))
    summary = {
        "dataset": args.dataset,
        "profile": args.profile,
        "period_years": args.period_years,
        "periods": periods,
        "target_account": TARGET_ACCOUNT,
        "stock_account": STOCK_ACCOUNT,
        "profile_total_m3": round(profile_total, 6),
        "scheduled_total_m3": round(float(achieved.sum()), 6),
        "scheduled_blocks": int(schedule["block_id"].nunique()),
        "schedule_rows": int(len(schedule)),
        "achieved_m3_per_year": [round(value / args.period_years, 6) for value in achieved],
        "target_m3_per_year": [
            round(value / args.period_years, 6) for value in period_targets
        ],
        "achieved_m3_per_period": [round(float(value), 6) for value in achieved],
        "target_m3_per_period": [round(float(value), 6) for value in period_targets],
        "periods_met_by_seed_rule": periods_met,
        "periods_short": [
            int(index + 1)
            for index in np.flatnonzero(achieved < period_targets * SEED_RULE)
        ],
        "initial_managed_standing_m3": round(initial_stock, 6),
        "min_managed_standing_m3": round(float(standing.min()), 6),
        "final_managed_standing_m3": round(float(standing[-1]), 6),
        "inventory_floor": args.inventory_floor,
        "inventory_floor_m3": round(floor, 6),
        "standing_floor_ok": standing_floor_ok,
        "min_age": int(model.begin_age[model.begin_age >= 0].max()),
        "max_overshoot": args.max_overshoot,
        "track_mapping": model.track_mapping,
        "feasibility_rule": (
            f"every period >= {SEED_RULE:.0%} of its target and the managed standing stock "
            f"never below {args.inventory_floor:.0%} of the initial managed standing stock"
        ),
        "feasible": bool(periods_met == periods and standing_floor_ok),
    }
    args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                key: summary[key]
                for key in (
                    "dataset",
                    "profile",
                    "periods",
                    "profile_total_m3",
                    "scheduled_total_m3",
                    "scheduled_blocks",
                    "schedule_rows",
                    "periods_met_by_seed_rule",
                    "min_managed_standing_m3",
                    "final_managed_standing_m3",
                    "feasible",
                )
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SeedError as error:
        print(f"SEED FAILED: {error}", file=sys.stderr)
        sys.exit(1)
