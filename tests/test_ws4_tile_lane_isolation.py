"""Run-isolation and evidence-binding regression tests for the K1|BC|S12 lane.

The lane scripts live in ``notes/reports/ws4-tile-k1-bc-s12/``. Every test here
builds its own synthetic scratch root under ``tmp_path`` and drives the real
scripts as subprocesses, so nothing touches the working scratch and no test
depends on a previous run's artifacts.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
LANE_DIR = REPO_ROOT / "notes/reports/ws4-tile-k1-bc-s12"
DRIVER = LANE_DIR / "run_lane_derived.sh"
VERDICT = LANE_DIR / "verdict_derived.py"
RENDERER = LANE_DIR / "render_lane_results.py"
PUBLISHER = LANE_DIR / "publish_lane_status.py"
SCHEDULER = LANE_DIR / "build_profile_schedule.py"

KEY = "primary_tsa25_aac"
RUN_A = "20260101T000000Z"
RUN_B = "20260101T000001Z"

PERIODS = 20
PERIOD_YEARS = 10
HORIZON_YEARS = PERIODS * PERIOD_YEARS
PERIOD_TOTAL = 1000.0
ANNUAL = PERIOD_TOTAL / PERIOD_YEARS
PROFILE_TOTAL = ANNUAL * HORIZON_YEARS

HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
STOCK_ACCOUNT = "feature.Yield.managed.Total"
DECOY_ACCOUNT = "product.Treated.managed.CC"

INITIAL_STOCK = 1000.0
MIN_STOCK = 900.0
MAX_STOCK = 1000.0
FINAL_STOCK = 950.0

ALL_OVER = [1100.0 + period for period in range(PERIODS)]
MIXED = [
    900.0, 1200.0, 950.0, 1150.0, 800.0, 1300.0, 990.0, 1010.0,
    900.0, 1200.0, 950.0, 1150.0, 800.0, 1300.0, 990.0, 1010.0,
    900.0, 1200.0, 950.0, 1150.0,
]

STUB_WS4 = '''#!/usr/bin/env python3
"""Minimal ws4 stand-in: builds a prepared dataset, validates and reports."""
import pathlib
import shutil
import sys

argv = sys.argv[1:]
if argv and argv[0] == "build":
    out = pathlib.Path(argv[argv.index("--out") + 1])
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(pathlib.Path(__import__("os").environ["LANE_STUB_DATASET"]), out)
sys.exit(0)
'''

FAILING_PUBLISHER = '''#!/usr/bin/env python3
import sys

sys.stderr.write("STATUS PUBLICATION FAILED: injected failure\\n")
sys.exit(1)
'''


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_scheduler_module():
    spec = importlib.util.spec_from_file_location("lane_scheduler", SCHEDULER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def write_script(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return path


def build_scratch(tmp_path: Path, profile_offsets: list[int] | None = None) -> Path:
    """Create a scratch root holding the derivation inputs the lane consumes."""
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    (scratch / "forestmodel.xml").write_text("<forestmodel/>", encoding="utf-8")
    (scratch / "fragments_proxy.parquet").write_bytes(b"stub-fragments")
    shutil.copy(SCHEDULER, scratch / "build_profile_schedule.py")

    offsets = profile_offsets if profile_offsets is not None else list(range(HORIZON_YEARS))
    with (scratch / f"profile_{KEY}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["offset", "annual_m3"])
        for offset in offsets:
            writer.writerow([offset, repr(ANNUAL)])
    (scratch / f"targets_{KEY}.yaml").write_text("targets: []\n", encoding="utf-8")

    derivation = {
        "node_id": "K1|BC|S12",
        "faib_licence": "FAIB THLB is Access Only.",
        "derivations": [
            {
                "key": KEY,
                "label": "synthetic lane fixture",
                "basis": "synthetic",
                "note": "synthetic",
                "target_m3_per_year": ANNUAL,
                "profile_total_m3": PROFILE_TOTAL,
                "period_total_m3": PERIOD_TOTAL,
                "ratio_to_placeholder": 0.5,
                "area_turnover_years_assuming_bc_harvest_yield": 50.0,
                "area_turnover_note": "synthetic",
                "profile_path": str(scratch / f"profile_{KEY}.csv"),
                "targets_path": str(scratch / f"targets_{KEY}.yaml"),
            }
        ],
    }
    (scratch / "derivation_report.json").write_text(
        json.dumps(derivation, indent=2), encoding="utf-8"
    )
    return scratch


def stock_series() -> list[float]:
    """Return the 200 post-initial stock values with the declared extrema."""
    values = [950.0] * HORIZON_YEARS
    values[0] = MAX_STOCK
    values[120] = MIN_STOCK
    values[-1] = FINAL_STOCK
    return values


def report_status(value: float, minimum: float) -> str:
    return "below" if value < minimum else "met"


def write_run(
    scratch: Path,
    run_id: str,
    realized: list[float],
    *,
    key: str = KEY,
    min_stock: float = MIN_STOCK,
) -> Path:
    """Write one complete, internally consistent lane run and publish its manifest."""
    lane_dir = scratch / "lanes" / key / run_id
    inputs = lane_dir / "inputs"
    inputs.mkdir(parents=True)
    for name in ("forestmodel.xml", "fragments_proxy.parquet", "build_profile_schedule.py"):
        shutil.copy(scratch / name, inputs / name)
    shutil.copy(scratch / f"profile_{key}.csv", inputs / "profile.csv")
    shutil.copy(scratch / f"targets_{key}.yaml", inputs / "targets.yaml")

    compiled = lane_dir / "compiled"
    compiled.mkdir()
    (compiled / "manifest.json").write_text('{"schema_version": "0.1"}', encoding="utf-8")
    for name in ("curves", "features", "fragments", "products", "treatments"):
        (compiled / f"{name}.parquet").write_bytes(f"stub-{name}".encode())

    schedule_text = "block_id,treatment,offset\n10,CC,0\n20,CC,10\n30,CC,20\n"
    (lane_dir / "seed.csv").write_text(schedule_text, encoding="utf-8")

    stock_values = stock_series()
    if min_stock != MIN_STOCK:
        stock_values = [min_stock if value == MIN_STOCK else value for value in stock_values]

    summary = {
        "dataset": "compiled",
        "profile": "inputs/profile.csv",
        "period_years": PERIOD_YEARS,
        "periods": PERIODS,
        "target_account": HARVEST_ACCOUNT,
        "stock_account": STOCK_ACCOUNT,
        "profile_total_m3": round(PROFILE_TOTAL, 6),
        "scheduled_total_m3": round(float(sum(realized)), 6),
        "scheduled_blocks": 3,
        "schedule_rows": 3,
        "achieved_m3_per_year": [round(value / PERIOD_YEARS, 6) for value in realized],
        "target_m3_per_year": [round(ANNUAL, 6)] * PERIODS,
        "achieved_m3_per_period": [round(float(value), 6) for value in realized],
        "target_m3_per_period": [round(PERIOD_TOTAL, 6)] * PERIODS,
        "periods_met_by_seed_rule": PERIODS,
        "periods_short": [],
        "initial_managed_standing_m3": INITIAL_STOCK,
        "min_managed_standing_m3": round(min(stock_values), 6),
        "final_managed_standing_m3": round(stock_values[-1], 6),
        "inventory_floor": 0.7,
        "inventory_floor_m3": round(0.7 * INITIAL_STOCK, 6),
        "standing_floor_ok": True,
        "min_age": 40,
        "max_overshoot": 0.05,
        "feasibility_rule": "synthetic",
        "feasible": True,
    }
    (lane_dir / "seed.summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    run = lane_dir / "run"
    run.mkdir()
    (run / "schedule.csv").write_text(schedule_text, encoding="utf-8")
    (run / "dataset.json").write_text(
        json.dumps(
            {
                "schema_version": "0.1",
                "sources": [
                    {
                        "path": "forestmodel.xml",
                        "sha256": sha256(inputs / "forestmodel.xml"),
                    },
                    {
                        "path": "fragments_proxy.parquet",
                        "sha256": sha256(inputs / "fragments_proxy.parquet"),
                    },
                ],
                "manifest_sha256": sha256(compiled / "manifest.json"),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    product_rows = [
        (period * PERIOD_YEARS, HARVEST_ACCOUNT, float(realized[period]))
        for period in range(PERIODS)
    ]
    product_rows.append((0, DECOY_ACCOUNT, 12.5))
    pd.DataFrame(product_rows, columns=["offset", "account", "value"]).to_csv(
        run / "product_values.csv", index=False
    )

    account_rows = [(-1, STOCK_ACCOUNT, INITIAL_STOCK)]
    account_rows.extend(
        (offset, STOCK_ACCOUNT, float(value)) for offset, value in enumerate(stock_values)
    )
    account_rows.extend(
        (period * PERIOD_YEARS, HARVEST_ACCOUNT, float(realized[period]))
        for period in range(PERIODS)
    )
    account_rows.append((0, DECOY_ACCOUNT, 12.5))
    pd.DataFrame(account_rows, columns=["offset", "account", "value"]).to_csv(
        run / "account_values.csv", index=False
    )

    target_rows = [
        {
            "account": HARVEST_ACCOUNT,
            "period": period + 1,
            "year": (period + 1) * PERIOD_YEARS,
            "value": float(realized[period]),
            "minimum": PERIOD_TOTAL,
            "maximum": "",
            "raw_penalty": 0.0,
            "penalty": 0.0,
            "scale": 1.0,
            "normalization": "none",
            "priority": 1,
            "kind": "level",
            "status": report_status(float(realized[period]), PERIOD_TOTAL),
        }
        for period in range(PERIODS)
    ]
    target_rows.append(
        {
            "account": DECOY_ACCOUNT,
            "period": 1,
            "year": PERIOD_YEARS,
            "value": 0.0,
            "minimum": 1.0,
            "maximum": "",
            "raw_penalty": 1.0,
            "penalty": 1.0,
            "scale": 1.0,
            "normalization": "none",
            "priority": 1,
            "kind": "level",
            "status": "below",
        }
    )
    pd.DataFrame(target_rows).to_csv(run / "report_targets.csv", index=False)

    pd.DataFrame(
        [
            {
                "account": STOCK_ACCOUNT,
                "min": float(min(stock_values)),
                "max": float(max(stock_values)),
                "mean": float(np.mean(stock_values)),
                "final": float(stock_values[-1]),
            },
            {
                "account": DECOY_ACCOUNT,
                "min": 12.5,
                "max": 12.5,
                "mean": 12.5,
                "final": 12.5,
            },
        ]
    ).to_csv(run / "report_accounts.csv", index=False)

    pd.DataFrame(
        [(-1, STOCK_ACCOUNT, INITIAL_STOCK)], columns=["offset", "account", "value"]
    ).to_csv(run / "ending_inventory.csv", index=False)

    for step in ("build", "validate", "seed", "simulate", "report"):
        (lane_dir / f"{step}.exit.txt").write_text("EXIT=0\n", encoding="utf-8")

    republish(lane_dir, key, run_id)
    return lane_dir


def refresh_provenance(lane_dir: Path) -> None:
    """Rewrite report_provenance.json from the report files currently on disk."""
    records = []
    for name in ("report_accounts.csv", "report_targets.csv", "ending_inventory.csv"):
        path = lane_dir / "run" / name
        records.append(
            {
                "name": name,
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
                "status": "hashed",
            }
        )
    (lane_dir / "run" / "report_provenance.json").write_text(
        json.dumps({"schema_version": "ws4.report.provenance.v1", "reports": records}, indent=2),
        encoding="utf-8",
    )


def republish(lane_dir: Path, key: str = KEY, run_id: str = RUN_A) -> None:
    """Re-run the real publisher so every recorded hash matches the files on disk."""
    refresh_provenance(lane_dir)
    result = subprocess.run(
        [sys.executable, str(PUBLISHER), str(lane_dir), key, run_id],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def run_verdict(scratch: Path, key: str = KEY, run_id: str = RUN_A) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(VERDICT), key, run_id],
        env=dict(os.environ, LANE_SCRATCH=str(scratch)),
        capture_output=True,
        text=True,
    )


def run_renderer(scratch: Path, selections: dict[str, str]) -> subprocess.CompletedProcess:
    arguments = [sys.executable, str(RENDERER)]
    for key, run_id in selections.items():
        arguments += ["--run", f"{key}={run_id}"]
    return subprocess.run(
        arguments,
        env=dict(os.environ, LANE_SCRATCH=str(scratch)),
        capture_output=True,
        text=True,
    )


def run_driver(
    scratch: Path,
    run_id: str,
    *,
    dataset: Path,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    stub = write_script(scratch / "stub_ws4.py", STUB_WS4)
    env = dict(
        os.environ,
        LANE_SCRATCH=str(scratch),
        LANE_WS4=str(stub),
        LANE_STUB_DATASET=str(dataset),
    )
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(DRIVER), KEY, run_id],
        env=env,
        capture_output=True,
        text=True,
    )


def write_dataset(path: Path, *, harvest_tracks: tuple[int, ...] = (0, 1)) -> Path:
    """Write a tiny compiled dataset the scheduler can replay."""
    path.mkdir(parents=True, exist_ok=True)
    (path / "manifest.json").write_text('{"schema_version": "0.1"}', encoding="utf-8")
    pd.DataFrame(
        {
            "curve_id": [1, 1, 2, 2, 3, 3],
            "x": [0, 100, 0, 100, 0, 100],
            "y": [0.0, 1.0, 0.0, 100.0, 0.0, 100.0],
        }
    ).to_parquet(path / "curves.parquet", index=False)
    pd.DataFrame(
        {
            "fragment_id": [1, 2, 3],
            "block_id": [10, 20, 30],
            "area_ha": [1.0, 1.0, 1.0],
            "age": [60, 60, 60],
            "track_id": [0, 0, 0],
        }
    ).to_parquet(path / "fragments.parquet", index=False)
    pd.DataFrame(
        {
            "track_id": [0, 1],
            "begin": [0, 0],
            "end": [1000, 1000],
            "treatment": ["CC", "CC"],
            "new_track": [1, 1],
            "offset": [0, 0],
            "relative": [0, 0],
            "retain": [0, 0],
        }
    ).to_parquet(path / "treatments.parquet", index=False)
    pd.DataFrame(
        {
            "track_id": list(harvest_tracks),
            "treatment": ["CC"] * len(harvest_tracks),
            "label": [HARVEST_ACCOUNT] * len(harvest_tracks),
            "curve_id": [2] * len(harvest_tracks),
        }
    ).to_parquet(path / "products.parquet", index=False)
    pd.DataFrame(
        {"track_id": [0], "label": [STOCK_ACCOUNT], "curve_id": [3]}
    ).to_parquet(path / "features.parquet", index=False)
    return path


# --- driver isolation -------------------------------------------------------


def test_seed_failure_with_a_stale_schedule_stops_the_lane(tmp_path: Path) -> None:
    """A failed seed must not let the simulator consume a schedule from elsewhere."""
    duplicate = list(range(HORIZON_YEARS))
    duplicate[5] = duplicate[4]
    scratch = build_scratch(tmp_path, profile_offsets=duplicate)
    stale = scratch / "seed.csv"
    stale.write_text("block_id,treatment,offset\n999,CC,0\n", encoding="utf-8")
    dataset = write_dataset(tmp_path / "dataset")

    result = run_driver(scratch, RUN_B, dataset=dataset)

    assert result.returncode != 0, result.stdout
    lane_dir = scratch / "lanes" / KEY / RUN_B
    assert (lane_dir / "seed.exit.txt").read_text().strip() == "EXIT=1"
    assert (lane_dir / "simulate.exit.txt").read_text().strip() == "SKIPPED"
    assert (lane_dir / "report.exit.txt").read_text().strip() == "SKIPPED"
    assert not (lane_dir / "run").exists()
    assert stale.read_text() == "block_id,treatment,offset\n999,CC,0\n"
    status = json.loads((lane_dir / "lane_status.json").read_text())
    assert status["statuses"]["seed"] == "failed"
    assert status["statuses"]["simulate"] == "skipped"
    assert status["statuses"]["report"] == "skipped"
    assert status["all_steps_ok"] is False


def test_reusing_a_run_id_is_refused_before_touching_anything(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    dataset = write_dataset(tmp_path / "dataset")
    lane_dir = scratch / "lanes" / KEY / RUN_A
    lane_dir.mkdir(parents=True)
    sentinel = lane_dir / "sentinel.txt"
    sentinel.write_text("do not touch\n", encoding="utf-8")
    before = sorted(path.name for path in lane_dir.iterdir())

    result = run_driver(scratch, RUN_A, dataset=dataset)

    assert result.returncode != 0, result.stdout
    assert "already exists" in result.stderr
    assert sorted(path.name for path in lane_dir.iterdir()) == before
    assert sentinel.read_text() == "do not touch\n"


def test_status_publication_failure_fails_the_driver(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    dataset = write_dataset(tmp_path / "dataset")
    failing = write_script(tmp_path / "failing_publisher.py", FAILING_PUBLISHER)

    result = run_driver(
        scratch, RUN_A, dataset=dataset, extra_env={"LANE_STATUS_PUBLISHER": str(failing)}
    )

    assert result.returncode != 0, result.stdout
    assert "could not be published" in result.stderr
    assert not (scratch / "lanes" / KEY / RUN_A / "lane_status.json").exists()


# --- renderer run selection -------------------------------------------------


def test_rendering_a_failed_run_never_renders_an_older_successful_run(
    tmp_path: Path,
) -> None:
    scratch = build_scratch(tmp_path)
    write_run(scratch, RUN_A, ALL_OVER)
    assert run_verdict(scratch, run_id=RUN_A).returncode == 0

    duplicate = list(range(HORIZON_YEARS))
    duplicate[5] = duplicate[4]
    bad_profile = scratch / f"profile_{KEY}.csv"
    with bad_profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["offset", "annual_m3"])
        for offset in duplicate:
            writer.writerow([offset, repr(ANNUAL)])
    dataset = write_dataset(tmp_path / "dataset")
    driver = run_driver(scratch, RUN_B, dataset=dataset)
    assert driver.returncode != 0, driver.stdout

    rendered = run_renderer(scratch, {KEY: RUN_B})

    assert rendered.returncode != 0
    assert "SELECTED RUN FAILED" in rendered.stdout
    assert "3863.334057" not in rendered.stdout
    assert "23420.499688" not in rendered.stdout
    assert "20/20" not in rendered.stdout


def test_rendering_an_absent_run_is_reported_not_substituted(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    write_run(scratch, RUN_A, ALL_OVER)
    assert run_verdict(scratch, run_id=RUN_A).returncode == 0

    rendered = run_renderer(scratch, {KEY: RUN_B})

    assert rendered.returncode != 0
    assert "SELECTED RUN ABSENT" in rendered.stdout
    assert "20/20" not in rendered.stdout


def test_missing_nested_period_is_an_explicit_incomplete_verdict(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    assert run_verdict(scratch, run_id=RUN_A).returncode == 0

    verdict_path = lane_dir / f"verdict_{KEY}.json"
    verdict = json.loads(verdict_path.read_text())
    assert "realized_m3_by_period" in verdict["realized_harvest"]
    del verdict["realized_harvest"]["realized_m3_by_period"]["7"]
    verdict_path.write_text(json.dumps(verdict, indent=2), encoding="utf-8")

    rendered = run_renderer(scratch, {KEY: RUN_A})

    assert rendered.returncode != 0
    assert "INCOMPLETE VERDICT" in rendered.stdout
    assert "realized_m3_by_period" in rendered.stdout


# --- verdict evidence binding -----------------------------------------------


def test_baseline_run_is_accepted_with_an_optional_all_null_maximum(
    tmp_path: Path,
) -> None:
    scratch = build_scratch(tmp_path)
    write_run(scratch, RUN_A, ALL_OVER)

    result = run_verdict(scratch)

    assert result.returncode == 0, result.stderr
    verdict = json.loads(result.stdout)
    assert verdict["non_finite"]["all_null_columns"]["report_targets.csv"] == ["maximum"]
    assert verdict["non_finite"]["any_non_finite_value"] is False
    assert verdict["periods_met"]["report_target_statuses"] == {"met": PERIODS}


def test_another_runs_report_accounts_is_rejected(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    other = write_run(scratch, RUN_B, ALL_OVER, min_stock=700.0)
    shutil.copy(other / "run" / "report_accounts.csv", lane_dir / "run" / "report_accounts.csv")
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "report_accounts.csv" in result.stderr
    assert "disagrees with the simulator" in result.stderr


def test_report_values_that_disagree_with_the_simulator_are_rejected(
    tmp_path: Path,
) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    frame = pd.read_csv(lane_dir / "run" / "report_targets.csv")
    harvest = frame["account"] == HARVEST_ACCOUNT
    frame.loc[harvest & (frame["period"] == 1), "value"] = 2000.0
    frame.to_csv(lane_dir / "run" / "report_targets.csv", index=False)
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "report_targets.csv" in result.stderr
    assert "disagree with the simulator" in result.stderr


def test_seed_that_differs_by_one_hundredth_is_rejected(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    summary_path = lane_dir / "seed.summary.json"
    summary = json.loads(summary_path.read_text())
    summary["achieved_m3_per_period"][0] = round(ALL_OVER[0] + 0.01, 6)
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "seed and simulator disagree" in result.stderr


def test_seed_carrying_nan_is_rejected(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    summary_path = lane_dir / "seed.summary.json"
    text = summary_path.read_text(encoding="utf-8").replace(
        str(ALL_OVER[0]), '"__NAN__"', 1
    )
    summary_path.write_text(text.replace('"__NAN__"', "NaN"), encoding="utf-8")
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "non-finite JSON token" in result.stderr


def test_required_numeric_column_entirely_null_is_rejected(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    frame = pd.read_csv(lane_dir / "run" / "report_accounts.csv")
    frame["min"] = np.nan
    frame.to_csv(lane_dir / "run" / "report_accounts.csv", index=False)
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "report_accounts.csv:min is entirely null and not optional" in result.stderr


@pytest.mark.parametrize(
    "mutation",
    ("duplicate", "missing", "fractional"),
)
def test_period_defects_are_rejected(tmp_path: Path, mutation: str) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    frame = pd.read_csv(lane_dir / "run" / "report_targets.csv")
    harvest = frame.index[frame["account"] == HARVEST_ACCOUNT]
    first, second = harvest[0], harvest[1]
    if mutation == "duplicate":
        frame.loc[second, "period"] = frame.loc[first, "period"]
    elif mutation == "missing":
        frame.loc[second, "period"] = PERIODS + 5
    else:
        frame["period"] = frame["period"].astype(float)
        frame.loc[second, "period"] = 2.5
    frame.to_csv(lane_dir / "run" / "report_targets.csv", index=False)
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "report_targets.csv" in result.stderr


def test_mixed_shortfalls_and_overshoots_take_extrema_from_their_subsets(
    tmp_path: Path,
) -> None:
    scratch = build_scratch(tmp_path)
    write_run(scratch, RUN_A, MIXED)

    result = run_verdict(scratch)

    assert result.returncode == 0, result.stderr
    realized = json.loads(result.stdout)["realized_harvest"]
    assert realized["periods_with_shortfall"] == [1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
    assert realized["periods_with_overshoot"] == [2, 4, 6, 8, 10, 12, 14, 16, 18, 20]
    assert realized["max_shortfall_m3"] == 200.0
    assert realized["max_shortfall_period"] == 5
    assert realized["max_overshoot_m3"] == 300.0
    assert realized["max_overshoot_period"] == 6
    assert realized["min_overshoot_m3"] == 10.0
    assert realized["min_overshoot_period"] == 8


def test_a_failed_manifest_status_is_refused(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    lane_dir = write_run(scratch, RUN_A, ALL_OVER)
    (lane_dir / "seed.exit.txt").write_text("EXIT=1\n", encoding="utf-8")
    republish(lane_dir)

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "the lane did not complete" in result.stderr


def test_a_manifest_for_another_run_is_refused(tmp_path: Path) -> None:
    scratch = build_scratch(tmp_path)
    write_run(scratch, RUN_A, ALL_OVER)
    status_path = scratch / "lanes" / KEY / RUN_A / "lane_status.json"
    status = json.loads(status_path.read_text())
    status["run_id"] = RUN_B
    status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")

    result = run_verdict(scratch)

    assert result.returncode != 0
    assert "describes run" in result.stderr


# --- scheduler --------------------------------------------------------------


def test_equal_volume_fallback_candidates_pick_the_lowest_block_id(tmp_path: Path) -> None:
    scheduler = load_scheduler_module()
    dataset = write_dataset(tmp_path / "dataset")
    model = scheduler.EstateModel(dataset)

    volume, eligible = model.block_volumes()
    assert volume.tolist() == [60.0, 60.0, 60.0]
    assert eligible.all()

    candidates = np.flatnonzero(eligible)
    order = candidates[np.argsort(-volume[candidates], kind="stable")]
    chosen, total = scheduler.choose_blocks(volume, order, need=100.0, max_overshoot=0.05)

    assert model.block_ids[chosen].tolist() == [10, 20]
    assert total == 120.0


def test_a_track_without_a_harvest_mapping_is_refused_at_construction(
    tmp_path: Path,
) -> None:
    scheduler = load_scheduler_module()
    dataset = write_dataset(tmp_path / "dataset", harvest_tracks=(0,))

    with pytest.raises(scheduler.SeedError) as error:
        scheduler.EstateModel(dataset)

    assert "carry no" in str(error.value)


def test_a_profile_with_a_duplicate_offset_is_refused(tmp_path: Path) -> None:
    scheduler = load_scheduler_module()
    profile = tmp_path / "profile.csv"
    offsets = list(range(HORIZON_YEARS))
    offsets[5] = offsets[4]
    with profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["offset", "annual_m3"])
        for offset in offsets:
            writer.writerow([offset, repr(ANNUAL)])

    with pytest.raises(scheduler.SeedError) as error:
        scheduler.read_profile(profile, PERIOD_YEARS)

    assert "not exactly 0..199 in ascending order" in str(error.value)
