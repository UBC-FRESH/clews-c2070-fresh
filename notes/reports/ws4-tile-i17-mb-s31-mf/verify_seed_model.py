#!/usr/bin/env python3
"""Replay a schedule through the seed's estate model and compare it with the simulator.

The seed's model has to agree with ``ws4 simulate`` or the seed's own numbers are not the
lane's numbers. This replays a schedule that the simulator already ran, fragment by
fragment, and compares:

* the harvest written to the target product account, per 10-year period; and
* the managed standing stock the simulator reported.

It is a scratch verification of the seed driver, not a repository test.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "/tmp/opencode/scanfi-tile-mf")
from build_profile_schedule import STOCK_ACCOUNT, TARGET_ACCOUNT, EstateModel  # noqa: E402

PERIOD_YEARS = 10


def replay(dataset: Path, schedule_csv: Path, years: int) -> tuple[np.ndarray, np.ndarray]:
    """Return the per-period harvest and the per-year managed standing stock."""
    model = EstateModel(dataset)
    schedule = pd.read_csv(schedule_csv)
    by_year = {
        int(offset): frame["block_id"].to_numpy(np.int64)
        for offset, frame in schedule.groupby("offset")
    }
    position_of = {int(block): index for index, block in enumerate(model.block_ids)}
    harvest_by_year = np.zeros(years, dtype=float)
    standing = np.zeros(years, dtype=float)
    for year in range(years):
        blocks = by_year.get(year)
        if blocks is not None:
            positions = np.asarray([position_of[int(b)] for b in blocks], dtype=np.int64)
            harvest_by_year[year] = model.apply(positions)
        standing[year] = model.stock()
        model.age = model.age + 1
    periods = years // PERIOD_YEARS
    harvest = harvest_by_year.reshape(periods, PERIOD_YEARS).sum(axis=1)
    return harvest, standing


def main() -> int:
    dataset = Path(sys.argv[1])
    schedule_csv = Path(sys.argv[2])
    run_dir = Path(sys.argv[3])
    years = int(sys.argv[4]) if len(sys.argv) > 4 else 200

    model_harvest, model_standing = replay(dataset, schedule_csv, years)

    product_values = pd.read_csv(run_dir / "product_values.csv")
    realized = product_values[product_values["account"] == TARGET_ACCOUNT]
    simulator_harvest = (
        realized.groupby(realized["offset"] // PERIOD_YEARS)["value"].sum().to_numpy()
    )
    report_accounts = pd.read_csv(run_dir / "report_accounts.csv")
    row = report_accounts[report_accounts["account"] == STOCK_ACCOUNT].iloc[0]

    comparison = {
        "dataset": str(dataset),
        "schedule": str(schedule_csv),
        "run": str(run_dir),
        "periods": int(model_harvest.size),
        "harvest_max_abs_difference_m3": float(
            np.max(np.abs(model_harvest - simulator_harvest))
        ),
        "harvest_by_period_model": [round(float(v), 6) for v in model_harvest],
        "harvest_by_period_simulator": [round(float(v), 6) for v in simulator_harvest],
        "standing_model_min_m3": round(float(model_standing.min()), 6),
        "standing_model_final_m3": round(float(model_standing[-1]), 6),
        "standing_simulator_min_m3": float(row["min"]),
        "standing_simulator_final_m3": float(row["final"]),
        "standing_min_difference_m3": round(
            float(model_standing.min()) - float(row["min"]), 6
        ),
        "standing_final_difference_m3": round(
            float(model_standing[-1]) - float(row["final"]), 6
        ),
    }
    print(json.dumps(comparison, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
