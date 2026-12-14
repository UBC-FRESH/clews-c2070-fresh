#!/usr/bin/env python3
"""Compute the verdict for one derived-target lane run.

Reads only artifacts the lane run produced (``lane_status.json``,
``seed.summary.json`` and ``run/``), and refuses to describe a run whose steps did
not all succeed, whose manifest does not identify the requested run, or whose
artifacts do not hash to what the run recorded.

Every number this verdict reports is bound to evidence:

* the run manifest is checked for identity (``key``, ``run_id``, ``lane_dir``)
  before its statuses are accepted;
* every hash the manifest records -- inputs, compiled dataset, seed, simulator
  outputs and reports -- is recomputed and compared;
* the simulator's own dataset identity and schedule copy are checked against the
  inputs the seed consumed;
* the report's per-period values and statuses are reconciled with the
  simulator's aggregation, and the standing-stock minimum is recomputed from the
  simulator's account values and reconciled with the report.

Realized shortfall is computed from the simulator: the report's per-period
minimum against the simulator's realized harvested volume. The seed's own
estimates are reported separately and compared against the simulator under an
explicit tolerance, never substituted for it.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
VERDICT_SCHEMA_VERSION = "ws4.lane.verdict.v2"
STATUS_SCHEMA_VERSION = "ws4.lane.status.v2"

# The lane contract, established here rather than taken from unverified seed
# metadata: 200 simulated years reported in 10-year periods.
HORIZON_YEARS = 200
PERIOD_YEARS = 10
PERIODS = HORIZON_YEARS // PERIOD_YEARS

HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
STOCK_ACCOUNT = "feature.Yield.managed.Total"
NON_FINITE_TOKENS = {"nan", "inf", "-inf", "NaN", "Infinity", "-Infinity"}
LANE_STEPS = ("build", "validate", "seed", "simulate", "report")

# The only column that is allowed to be entirely null.
OPTIONAL_NULL_COLUMNS = {("report_targets.csv", "maximum")}

# The seed summary rounds to six decimals, so the comparison needs a floor above
# that rounding error while staying far below any real disagreement.
SEED_VS_SIMULATOR_ABS_TOLERANCE_M3 = 1e-3
TARGET_MINIMUM_ABS_TOLERANCE_M3 = 1e-6
EVIDENCE_ABS_TOLERANCE_M3 = 1e-6

# (manifest hash key, path relative to the run directory).
HASHED_ARTIFACTS: tuple[tuple[str, str], ...] = (
    ("profile_sha256", "inputs/profile.csv"),
    ("targets_sha256", "inputs/targets.yaml"),
    ("forestmodel_sha256", "inputs/forestmodel.xml"),
    ("fragments_sha256", "inputs/fragments_proxy.parquet"),
    ("scheduler_sha256", "inputs/build_profile_schedule.py"),
    ("compiled_manifest_sha256", "compiled/manifest.json"),
    ("schedule_sha256", "seed.csv"),
    ("seed_summary_sha256", "seed.summary.json"),
    ("dataset_json_sha256", "run/dataset.json"),
    ("simulator_schedule_sha256", "run/schedule.csv"),
    ("product_values_sha256", "run/product_values.csv"),
    ("account_values_sha256", "run/account_values.csv"),
    ("report_provenance_sha256", "run/report_provenance.json"),
    ("report_targets_sha256", "run/report_targets.csv"),
    ("report_accounts_sha256", "run/report_accounts.csv"),
    ("ending_inventory_sha256", "run/ending_inventory.csv"),
)
COMPILED_TABLES = ("curves", "features", "fragments", "products", "treatments")

SEED_SCALARS = (
    "profile_total_m3",
    "scheduled_total_m3",
    "inventory_floor",
    "inventory_floor_m3",
    "initial_managed_standing_m3",
    "min_managed_standing_m3",
    "final_managed_standing_m3",
)
SEED_INTEGRALS = (
    "scheduled_blocks",
    "schedule_rows",
    "periods_met_by_seed_rule",
    "min_age",
)
DERIVATION_AMOUNTS = (
    "target_m3_per_year",
    "profile_total_m3",
    "period_total_m3",
    "ratio_to_placeholder",
)


class VerdictError(RuntimeError):
    """Raised when the lane artifacts cannot be trusted."""


def scratch_root() -> Path:
    return Path(os.environ.get("LANE_SCRATCH", str(DEFAULT_SCRATCH)))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_file(path: Path) -> Path:
    if not path.is_file():
        raise VerdictError(f"missing artifact: {path}")
    return path


def reject_constant(token: str) -> None:
    raise VerdictError(f"non-finite JSON token {token!r}")


def load_json(path: Path) -> dict:
    """Parse JSON, rejecting the non-standard NaN/Infinity tokens."""
    document = json.loads(
        require_file(path).read_text(encoding="utf-8"), parse_constant=reject_constant
    )
    if not isinstance(document, dict):
        raise VerdictError(f"{path}: expected a JSON object")
    return document


def require_finite(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VerdictError(f"{name} is not a number: {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise VerdictError(f"{name} is not finite: {value!r}")
    return number


def require_integral(name: str, value: object) -> int:
    number = require_finite(name, value)
    if number != math.floor(number):
        raise VerdictError(f"{name} is not an integer: {value!r}")
    return int(number)


def require_vector(name: str, value: object, length: int) -> np.ndarray:
    if not isinstance(value, list):
        raise VerdictError(f"{name} is not a list: {type(value).__name__}")
    numbers = np.asarray(
        [require_finite(f"{name}[{index}]", item) for index, item in enumerate(value)],
        dtype=float,
    )
    if numbers.ndim != 1:
        raise VerdictError(f"{name} is not one-dimensional")
    if numbers.size != length:
        raise VerdictError(
            f"{name}: expected exactly {length} values, found {numbers.size}"
        )
    return numbers


def require_integral_column(name: str, frame: pd.DataFrame, column: str) -> np.ndarray:
    """Return an integer column, refusing fractional or non-finite values."""
    values = frame[column].to_numpy(float)
    if not np.all(np.isfinite(values)):
        raise VerdictError(f"{name}: column {column!r} carries a non-finite value")
    if not np.all(values == np.floor(values)):
        raise VerdictError(f"{name}: column {column!r} carries a fractional value")
    return values.astype(np.int64)


def load_lane_status(lane_dir: Path, key: str, run_id: str) -> dict:
    status = load_json(lane_dir / "lane_status.json")
    if status.get("schema_version") != STATUS_SCHEMA_VERSION:
        raise VerdictError(
            f"{lane_dir}: lane_status.json schema "
            f"{status.get('schema_version')!r} is not {STATUS_SCHEMA_VERSION!r}"
        )
    if status.get("key") != key:
        raise VerdictError(
            f"{lane_dir}: lane_status.json describes key {status.get('key')!r}, not {key!r}"
        )
    if status.get("run_id") != run_id:
        raise VerdictError(
            f"{lane_dir}: lane_status.json describes run {status.get('run_id')!r}, "
            f"not {run_id!r}"
        )
    recorded_dir = status.get("lane_dir")
    if not isinstance(recorded_dir, str) or Path(recorded_dir).resolve() != lane_dir.resolve():
        raise VerdictError(
            f"{lane_dir}: lane_status.json records lane_dir {recorded_dir!r}"
        )
    statuses = status.get("statuses")
    if not isinstance(statuses, dict):
        raise VerdictError(f"{lane_dir}: lane_status.json has no statuses object")
    missing = [step for step in LANE_STEPS if step not in statuses]
    if missing:
        raise VerdictError(f"{lane_dir}: lane_status.json has no status for {missing}")
    failed = {step: statuses[step] for step in LANE_STEPS if statuses[step] != "ok"}
    if failed:
        raise VerdictError(
            f"{lane_dir}: the lane did not complete; non-ok steps {failed}"
        )
    if status.get("all_steps_ok") is not True:
        raise VerdictError(f"{lane_dir}: lane_status.json does not record all_steps_ok")
    if status.get("failed_step") is not None:
        raise VerdictError(
            f"{lane_dir}: lane_status.json records failed_step {status.get('failed_step')!r}"
        )
    if status.get("first_incomplete_step") is not None:
        raise VerdictError(
            f"{lane_dir}: lane_status.json records first_incomplete_step "
            f"{status.get('first_incomplete_step')!r}"
        )
    if not isinstance(status.get("hashes"), dict):
        raise VerdictError(f"{lane_dir}: lane_status.json has no hashes object")
    return status


def verify_artifact_hashes(lane_dir: Path, hashes: dict) -> None:
    """Recompute every hash the run recorded, including the nested tables."""
    for key, relative in HASHED_ARTIFACTS:
        recorded = hashes.get(key)
        if not isinstance(recorded, str) or not recorded:
            raise VerdictError(f"{lane_dir}: the run manifest records no {key}")
        path = require_file(lane_dir / relative)
        if sha256(path) != recorded:
            raise VerdictError(
                f"{path}: does not hash to the {key} the run recorded"
            )
    tables = hashes.get("compiled_tables_sha256")
    if not isinstance(tables, dict):
        raise VerdictError(f"{lane_dir}: the run manifest records no compiled tables")
    for name in COMPILED_TABLES:
        recorded = tables.get(name)
        if not isinstance(recorded, str) or not recorded:
            raise VerdictError(f"{lane_dir}: the run manifest records no {name} table hash")
        path = require_file(lane_dir / "compiled" / f"{name}.parquet")
        if sha256(path) != recorded:
            raise VerdictError(f"{path}: does not hash to the table hash the run recorded")


def numeric_columns(frame: pd.DataFrame) -> list[str]:
    return [name for name in frame.columns if frame[name].dtype.kind in "fc"]


def check_finite(name: str, frame: pd.DataFrame) -> dict[str, object]:
    """Return the non-finite report for one frame, treating all-null as an error."""
    offenders: list[str] = []
    null_columns: list[str] = []
    for column in numeric_columns(frame):
        values = frame[column].to_numpy(float)
        if np.all(np.isnan(values)):
            null_columns.append(column)
            if (name, column) not in OPTIONAL_NULL_COLUMNS:
                offenders.append(f"{name}:{column} is entirely null and not optional")
            continue
        if not np.all(np.isfinite(values)):
            offenders.append(f"{name}:{column} carries a non-finite value")
    for column in frame.columns:
        if frame[column].dtype.kind == "O" and frame[column].astype(str).isin(
            NON_FINITE_TOKENS
        ).any():
            offenders.append(f"{name}:{column} carries a non-finite token")
    return {"offenders": offenders, "all_null_columns": null_columns}


def expected_status(value: float, minimum: float, maximum: float, slack: float) -> str:
    """Apply ws4's reporting rule: below the minimum, above the maximum, else met."""
    if not math.isnan(minimum) and value < minimum - slack:
        return "below"
    if not math.isnan(maximum) and value > maximum + slack:
        return "above"
    return "met"


def main() -> int:
    if len(sys.argv) < 3:
        raise VerdictError("usage: verdict_derived.py <basis-key> <run-id>")
    key, run_id = sys.argv[1], sys.argv[2]
    scratch = scratch_root()
    lane_dir = scratch / "lanes" / key / run_id
    if not lane_dir.is_dir():
        raise VerdictError(f"no run directory: {lane_dir}")

    status = load_lane_status(lane_dir, key, run_id)
    hashes = status["hashes"]
    verify_artifact_hashes(lane_dir, hashes)

    derivation = load_json(scratch / "derivation_report.json")
    entries = derivation.get("derivations")
    if not isinstance(entries, list):
        raise VerdictError("derivation_report.json carries no derivations list")
    entry = next((item for item in entries if item.get("key") == key), None)
    if entry is None:
        raise VerdictError(f"no derivation named {key!r}")
    for name in DERIVATION_AMOUNTS:
        require_finite(f"derivation.{key}.{name}", entry.get(name))

    profile_path = Path(entry["profile_path"])
    targets_path = Path(entry["targets_path"])
    if sha256(require_file(profile_path)) != hashes["profile_sha256"]:
        raise VerdictError(
            f"{profile_path}: the run used a different profile than the current "
            "derivation (hash mismatch)"
        )
    if sha256(require_file(targets_path)) != hashes["targets_sha256"]:
        raise VerdictError(
            f"{targets_path}: the run used different targets than the current "
            "derivation (hash mismatch)"
        )

    seed = load_json(lane_dir / "seed.summary.json")
    seed_periods = require_integral("seed.periods", seed.get("periods"))
    seed_period_years = require_integral("seed.period_years", seed.get("period_years"))
    if seed_period_years != PERIOD_YEARS:
        raise VerdictError(
            f"seed.period_years is {seed_period_years}, not the {PERIOD_YEARS}-year "
            "period the lane contract requires"
        )
    if seed_periods != PERIODS:
        raise VerdictError(
            f"seed.periods is {seed_periods}, not the {PERIODS} periods the "
            f"{HORIZON_YEARS}-year lane contract requires"
        )
    for name in SEED_SCALARS:
        require_finite(f"seed.{name}", seed.get(name))
    for name in SEED_INTEGRALS:
        require_integral(f"seed.{name}", seed.get(name))
    if not isinstance(seed.get("feasible"), bool):
        raise VerdictError("seed.feasible is not a boolean")
    seed_achieved = require_vector(
        "seed.achieved_m3_per_period", seed.get("achieved_m3_per_period"), PERIODS
    )
    require_vector(
        "seed.target_m3_per_period", seed.get("target_m3_per_period"), PERIODS
    )
    if abs(float(seed["profile_total_m3"]) - float(entry["profile_total_m3"])) > (
        TARGET_MINIMUM_ABS_TOLERANCE_M3 * 10
    ):
        raise VerdictError(
            "seed profile total "
            f"{seed['profile_total_m3']} does not match the derivation's "
            f"{entry['profile_total_m3']}"
        )

    run_dir = lane_dir / "run"
    product_values = pd.read_csv(require_file(run_dir / "product_values.csv"))
    report_targets = pd.read_csv(require_file(run_dir / "report_targets.csv"))
    report_accounts = pd.read_csv(require_file(run_dir / "report_accounts.csv"))
    account_values = pd.read_csv(require_file(run_dir / "account_values.csv"))

    frames = {
        "account_values.csv": account_values,
        "product_values.csv": product_values,
        "report_targets.csv": report_targets,
        "report_accounts.csv": report_accounts,
    }
    finite = {name: check_finite(name, frame) for name, frame in frames.items()}
    offenders = [item for report in finite.values() for item in report["offenders"]]
    if offenders:
        raise VerdictError(f"non-finite or unexpected null values: {offenders}")

    # --- the simulator's own identity -------------------------------------
    dataset = load_json(run_dir / "dataset.json")
    if dataset.get("manifest_sha256") != hashes["compiled_manifest_sha256"]:
        raise VerdictError(
            f"{run_dir}/dataset.json: the simulator ran against manifest "
            f"{dataset.get('manifest_sha256')!r}, not the compiled manifest the run "
            "recorded"
        )
    sources = dataset.get("sources")
    if not isinstance(sources, list):
        raise VerdictError(f"{run_dir}/dataset.json: no sources list")
    expected_sources = {
        "forestmodel.xml": hashes["forestmodel_sha256"],
        "fragments_proxy.parquet": hashes["fragments_sha256"],
    }
    seen_sources: set[str] = set()
    for source in sources:
        name = source.get("path")
        if name not in expected_sources:
            raise VerdictError(f"{run_dir}/dataset.json: unexpected source {name!r}")
        if source.get("sha256") != expected_sources[name]:
            raise VerdictError(
                f"{run_dir}/dataset.json: source {name!r} does not hash to the input "
                "snapshot the run recorded"
            )
        seen_sources.add(name)
    if seen_sources != set(expected_sources):
        raise VerdictError(
            f"{run_dir}/dataset.json: sources {sorted(seen_sources)} do not cover "
            f"{sorted(expected_sources)}"
        )
    if hashes["simulator_schedule_sha256"] != hashes["schedule_sha256"]:
        raise VerdictError(
            f"{run_dir}/schedule.csv: the simulator's schedule copy is not the seed "
            "schedule the run recorded"
        )

    # --- report provenance -------------------------------------------------
    provenance = load_json(run_dir / "report_provenance.json")
    records = provenance.get("reports")
    if not isinstance(records, list):
        raise VerdictError(f"{run_dir}/report_provenance.json: no reports list")
    recorded_reports = {
        record.get("name"): record.get("sha256")
        for record in records
        if isinstance(record, dict)
    }
    for name, hash_key in (
        ("report_targets.csv", "report_targets_sha256"),
        ("report_accounts.csv", "report_accounts_sha256"),
        ("ending_inventory.csv", "ending_inventory_sha256"),
    ):
        if recorded_reports.get(name) != hashes[hash_key]:
            raise VerdictError(
                f"{run_dir}/{name}: report_provenance.json records "
                f"{recorded_reports.get(name)!r}, not the hash the run recorded"
            )

    # --- realized harvest from the simulator -------------------------------
    harvest_rows = product_values[product_values["account"] == HARVEST_ACCOUNT]
    if harvest_rows.empty:
        raise VerdictError(
            f"{run_dir}: no {HARVEST_ACCOUNT} rows in product_values.csv"
        )
    offsets = require_integral_column(
        f"{run_dir}/product_values.csv", harvest_rows, "offset"
    )
    if offsets.min() < 0 or offsets.max() >= HORIZON_YEARS:
        raise VerdictError(
            f"{run_dir}/product_values.csv: {HARVEST_ACCOUNT} carries offsets "
            f"[{offsets.min()}, {offsets.max()}] outside the {HORIZON_YEARS}-year horizon"
        )
    values = harvest_rows["value"].to_numpy(float)
    realized = np.array(
        [
            float(
                values[
                    (offsets >= period * PERIOD_YEARS)
                    & (offsets < (period + 1) * PERIOD_YEARS)
                ].sum()
            )
            for period in range(PERIODS)
        ]
    )

    # The report reads run/account_values.csv, so the two simulator products must
    # agree period by period before the report's own figures are trusted.
    account_harvest = account_values[account_values["account"] == HARVEST_ACCOUNT]
    if account_harvest.empty:
        raise VerdictError(
            f"{run_dir}: no {HARVEST_ACCOUNT} rows in account_values.csv"
        )
    account_offsets = require_integral_column(
        f"{run_dir}/account_values.csv", account_harvest, "offset"
    )
    if account_offsets.min() < 0 or account_offsets.max() >= HORIZON_YEARS:
        raise VerdictError(
            f"{run_dir}/account_values.csv: {HARVEST_ACCOUNT} carries offsets outside "
            f"the {HORIZON_YEARS}-year horizon"
        )
    account_values_by_period = np.array(
        [
            float(
                account_harvest["value"].to_numpy(float)[
                    (account_offsets >= period * PERIOD_YEARS)
                    & (account_offsets < (period + 1) * PERIOD_YEARS)
                ].sum()
            )
            for period in range(PERIODS)
        ]
    )
    if np.any(account_values_by_period == 0.0):
        empty = [
            period + 1
            for period, value in enumerate(account_values_by_period)
            if value == 0.0
        ]
        raise VerdictError(
            f"{run_dir}/account_values.csv: periods {empty} carry no "
            f"{HARVEST_ACCOUNT} value"
        )
    account_vs_product = float(
        np.max(np.abs(account_values_by_period - realized))
    )
    if account_vs_product > EVIDENCE_ABS_TOLERANCE_M3:
        raise VerdictError(
            f"{run_dir}: account_values.csv and product_values.csv disagree by "
            f"{account_vs_product} m3 in at least one period"
        )

    # --- the report's targets ----------------------------------------------
    target_rows = report_targets[report_targets["account"] == HARVEST_ACCOUNT]
    if len(target_rows) != PERIODS:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: expected exactly {PERIODS} "
            f"{HARVEST_ACCOUNT} rows, found {len(target_rows)}"
        )
    target_periods = require_integral_column(
        f"{run_dir}/report_targets.csv", target_rows, "period"
    )
    target_years = require_integral_column(
        f"{run_dir}/report_targets.csv", target_rows, "year"
    )
    if target_rows["period"].duplicated().any():
        duplicates = sorted(
            int(value)
            for value in target_periods[target_rows["period"].duplicated().to_numpy()]
        )
        raise VerdictError(
            f"{run_dir}/report_targets.csv: duplicate periods {duplicates}"
        )
    order = np.argsort(target_periods, kind="stable")
    target_rows = target_rows.iloc[order]
    actual_periods = [int(value) for value in target_periods[order]]
    expected_periods = list(range(1, PERIODS + 1))
    if actual_periods != expected_periods:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: periods {actual_periods} are not "
            f"{expected_periods}"
        )
    actual_years = [int(value) for value in target_years[order]]
    expected_years = [period * PERIOD_YEARS for period in expected_periods]
    if actual_years != expected_years:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: years {actual_years} are not "
            f"{expected_years}"
        )
    kinds = {str(value) for value in target_rows["kind"]}
    if kinds != {"level"}:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: target kinds {sorted(kinds)} are not the "
            "level targets this lane declares"
        )

    minima = target_rows["minimum"].to_numpy(float)
    maxima = target_rows["maximum"].to_numpy(float)
    report_values = target_rows["value"].to_numpy(float)
    expected_minimum = float(entry["period_total_m3"])
    stale = [
        int(period)
        for period, value in zip(actual_periods, minima)
        if abs(float(value) - expected_minimum) > TARGET_MINIMUM_ABS_TOLERANCE_M3
    ]
    if stale:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: periods {stale} carry target minima "
            f"that differ from the derivation's period total {expected_minimum}"
        )

    report_vs_simulator = float(np.max(np.abs(report_values - realized)))
    if report_vs_simulator > EVIDENCE_ABS_TOLERANCE_M3:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: the report's values disagree with the "
            f"simulator by {report_vs_simulator} m3 in at least one period"
        )

    statuses = [str(value) for value in target_rows["status"]]
    disagreements: list[dict[str, object]] = []
    for index, period in enumerate(actual_periods):
        from_report = expected_status(
            float(report_values[index]), float(minima[index]), float(maxima[index]), 0.0
        )
        from_simulator = expected_status(
            float(realized[index]),
            float(minima[index]),
            float(maxima[index]),
            EVIDENCE_ABS_TOLERANCE_M3,
        )
        if statuses[index] != from_report or statuses[index] != from_simulator:
            disagreements.append(
                {
                    "period": period,
                    "status": statuses[index],
                    "from_report_value": from_report,
                    "from_simulator_value": from_simulator,
                }
            )
    if disagreements:
        raise VerdictError(
            f"{run_dir}/report_targets.csv: statuses disagree with the reporting "
            f"rule: {disagreements}"
        )

    realized_shortfall = minima - realized
    met_by_simulator = int(
        np.sum(realized >= minima - TARGET_MINIMUM_ABS_TOLERANCE_M3)
    )
    met_by_report_status = int(sum(1 for value in statuses if value == "met"))
    short_periods = [
        int(period)
        for period, value in zip(actual_periods, realized_shortfall)
        if value > TARGET_MINIMUM_ABS_TOLERANCE_M3
    ]
    overshoot_mask = realized_shortfall < -TARGET_MINIMUM_ABS_TOLERANCE_M3
    overshoot_periods = [
        int(period)
        for period, flag in zip(actual_periods, overshoot_mask)
        if flag
    ]
    overshoots = -realized_shortfall[overshoot_mask]

    seed_minus_simulator = seed_achieved - realized
    worst_seed_gap = float(np.max(np.abs(seed_minus_simulator)))
    if worst_seed_gap > SEED_VS_SIMULATOR_ABS_TOLERANCE_M3:
        raise VerdictError(
            f"seed and simulator disagree by {worst_seed_gap} m3 in at least one "
            f"period, above the {SEED_VS_SIMULATOR_ABS_TOLERANCE_M3} m3 tolerance"
        )

    # --- standing stock -----------------------------------------------------
    initial_rows = account_values[
        (account_values["account"] == STOCK_ACCOUNT) & (account_values["offset"] == -1)
    ]
    if len(initial_rows) != 1:
        raise VerdictError(
            f"{run_dir}/account_values.csv: expected exactly one offset -1 row for "
            f"{STOCK_ACCOUNT}, found {len(initial_rows)}"
        )
    initial_stock = float(initial_rows["value"].iloc[0])
    stock_rows = report_accounts[report_accounts["account"] == STOCK_ACCOUNT]
    if len(stock_rows) != 1:
        raise VerdictError(
            f"{run_dir}/report_accounts.csv: expected exactly one row for "
            f"{STOCK_ACCOUNT}, found {len(stock_rows)}"
        )
    min_stock = float(stock_rows["min"].iloc[0])
    simulator_stock = account_values[account_values["account"] == STOCK_ACCOUNT]
    if simulator_stock.empty:
        raise VerdictError(
            f"{run_dir}/account_values.csv: no {STOCK_ACCOUNT} rows"
        )
    simulator_offsets = require_integral_column(
        f"{run_dir}/account_values.csv", simulator_stock, "offset"
    )
    simulator_stock_values = simulator_stock["value"].to_numpy(float)
    final_index = int(np.argsort(simulator_offsets, kind="stable")[-1])
    recomputed = {
        "min": float(simulator_stock_values.min()),
        "max": float(simulator_stock_values.max()),
        "final": float(simulator_stock_values[final_index]),
    }
    reported = {
        "min": min_stock,
        "max": float(stock_rows["max"].iloc[0]),
        "final": float(stock_rows["final"].iloc[0]),
    }
    stock_differences = {
        name: abs(reported[name] - recomputed[name]) for name in recomputed
    }
    worst_stock_gap = max(stock_differences.values())
    if worst_stock_gap > EVIDENCE_ABS_TOLERANCE_M3:
        raise VerdictError(
            f"{run_dir}/report_accounts.csv: the reported {STOCK_ACCOUNT} summary "
            f"disagrees with the simulator's account values: {stock_differences}"
        )
    floor = float(seed["inventory_floor"]) * initial_stock
    margin = min_stock - floor

    verdict = {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "key": key,
        "run_id": run_id,
        "lane_dir": str(lane_dir),
        "label": entry["label"],
        "basis": entry["basis"],
        "target_m3_per_year": entry["target_m3_per_year"],
        "profile_total_m3_expected": entry["profile_total_m3"],
        "area_turnover_years_assuming_bc_harvest_yield": entry[
            "area_turnover_years_assuming_bc_harvest_yield"
        ],
        "area_turnover_note": entry["area_turnover_note"],
        "ratio_to_placeholder": entry["ratio_to_placeholder"],
        "is_published_base_case": False,
        "is_aac": False,
        "faib_licence": derivation["faib_licence"],
        "lane_statuses": status["statuses"],
        "artifact_hashes": hashes,
        "tools": status.get("tools"),
        "evidence_binding": {
            "note": (
                "every figure below is bound to artifacts whose sha256 the run "
                "manifest recorded and this verdict recomputed"
            ),
            "report_value_vs_simulator_max_abs_difference_m3": report_vs_simulator,
            "account_values_vs_product_values_max_abs_difference_m3": (
                account_vs_product
            ),
            "report_stock_vs_simulator_max_abs_difference_m3": worst_stock_gap,
            "simulator_dataset_manifest_matches_compiled_manifest": True,
            "simulator_schedule_matches_seed_schedule": True,
            "report_provenance_matches_report_files": True,
            "tolerance_m3": EVIDENCE_ABS_TOLERANCE_M3,
        },
        "seed_summary": {
            "feasible": seed["feasible"],
            "feasibility_rule": seed.get("feasibility_rule"),
            "profile_total_m3": seed["profile_total_m3"],
            "scheduled_total_m3": seed["scheduled_total_m3"],
            "scheduled_blocks": seed["scheduled_blocks"],
            "schedule_rows": seed.get("schedule_rows"),
            "periods": seed_periods,
            "period_years": seed_period_years,
            "periods_met_by_seed_rule": seed.get("periods_met_by_seed_rule"),
            "periods_short": seed.get("periods_short"),
            "min_age": seed.get("min_age"),
            "initial_managed_standing_m3": seed.get("initial_managed_standing_m3"),
            "min_managed_standing_m3": seed["min_managed_standing_m3"],
            "final_managed_standing_m3": seed["final_managed_standing_m3"],
            "inventory_floor_m3": seed.get("inventory_floor_m3"),
            "standing_floor_ok": seed.get("standing_floor_ok"),
            "track_mapping": seed.get("track_mapping"),
        },
        "realized_harvest": {
            "source": "simulator product_values.csv summed by period",
            "realized_m3_by_period": {
                str(period + 1): round(float(value), 6)
                for period, value in enumerate(realized)
            },
            "realized_total_m3": round(float(realized.sum()), 6),
            "target_minimum_m3_by_period": {
                str(period): round(float(value), 6)
                for period, value in zip(actual_periods, minima)
            },
            "report_status_by_period": {
                str(period): value for period, value in zip(actual_periods, statuses)
            },
            "shortfall_m3_by_period": {
                str(period): round(float(value), 6)
                for period, value in zip(actual_periods, realized_shortfall)
            },
            "shortfall_pct_by_period": {
                str(period): round(float(value / minimum) * 100.0, 6)
                for period, value, minimum in zip(
                    actual_periods, realized_shortfall, minima
                )
            },
            "periods_with_shortfall": short_periods,
            "periods_with_overshoot": overshoot_periods,
            "max_shortfall_m3": (
                round(float(np.max(realized_shortfall)), 6) if short_periods else 0.0
            ),
            "max_shortfall_period": (
                int(actual_periods[int(np.argmax(realized_shortfall))])
                if short_periods
                else None
            ),
            "max_overshoot_m3": (
                round(float(np.max(overshoots)), 6) if overshoot_periods else 0.0
            ),
            "max_overshoot_period": (
                int(overshoot_periods[int(np.argmax(overshoots))])
                if overshoot_periods
                else None
            ),
            "min_overshoot_m3": (
                round(float(np.min(overshoots)), 6) if overshoot_periods else 0.0
            ),
            "min_overshoot_period": (
                int(overshoot_periods[int(np.argmin(overshoots))])
                if overshoot_periods
                else None
            ),
            "note": (
                "shortfall is signed: a negative value means the period exceeded "
                "its minimum. Shortfall extrema are taken over the periods that "
                "actually fell short and overshoot extrema over the periods that "
                "actually overshot; when a subset is empty its maximum is 0.0 and "
                "its period is null, so neither figure can be read as the other's "
                "extremum."
            ),
        },
        "seed_vs_simulator": {
            "tolerance_m3": SEED_VS_SIMULATOR_ABS_TOLERANCE_M3,
            "max_abs_difference_m3": worst_seed_gap,
            "within_tolerance": worst_seed_gap <= SEED_VS_SIMULATOR_ABS_TOLERANCE_M3,
            "note": (
                "the seed's own estimates are reported for comparison only; the "
                "realized figures above come from the simulator"
            ),
        },
        "periods_met": {
            "of": PERIODS,
            "met_by_simulator_vs_minimum": met_by_simulator,
            "met_by_report_status": met_by_report_status,
            "report_target_statuses": target_rows["status"]
            .value_counts()
            .to_dict(),
            "periods_short_by_simulator": short_periods,
        },
        "standing_stock": {
            "source": "simulator account_values.csv reconciled with report_accounts.csv",
            "initial_managed_standing_m3": round(initial_stock, 6),
            "min_managed_standing_m3": round(min_stock, 6),
            "inventory_floor_m3": round(floor, 6),
            "margin_above_floor_m3": round(margin, 6),
            "margin_pct_of_floor": round(margin / floor * 100.0, 6),
            "standing_floor_ok": bool(min_stock >= floor),
            "floor_is_ex_post_diagnostic": (
                "the floor is checked after the horizon, not optimized against"
            ),
        },
        "non_finite": {
            "any_non_finite_value": False,
            "columns_with_non_finite_values": [],
            "all_null_columns": {
                name: report["all_null_columns"] for name, report in finite.items()
            },
            "optional_null_columns_permitted": sorted(
                f"{name}:{column}" for name, column in OPTIONAL_NULL_COLUMNS
            ),
            "target_account_value_finite": bool(
                np.all(np.isfinite(target_rows["value"].to_numpy(float)))
            ),
            "target_account_minimum_finite": bool(np.all(np.isfinite(minima))),
        },
    }

    out = lane_dir / f"verdict_{key}.json"
    temporary = lane_dir / f".verdict_{key}.json.tmp"
    temporary.write_text(
        json.dumps(verdict, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    os.replace(temporary, out)
    print(json.dumps(verdict, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerdictError as error:
        print(f"VERDICT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
