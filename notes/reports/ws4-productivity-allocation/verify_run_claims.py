#!/usr/bin/env python3
"""Re-derive the run-level verification facts the report cites.

Three of the checks are re-derived from artifacts committed beside this script:
the compiled-versus-committed curve comparison, the extracted-versus-compiled
area comparison, and the agreement between the allocation path's tile supply and
the compiled dataset's tile supply.  The other three read the scratch run they
verify -- the 454 extraction records and their shard logs, the 38 lane status
manifests, and the one lane whose verdict refused -- because those inputs are
run artifacts that are deliberately not committed.

Read-only against every source.  Writes only the JSON report it is asked for.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SCRATCH = Path("/tmp/opencode/pw")
BASIS_KEY = "envelope_bc_productivity"
RUN_ID = "20261215T054000Z"
#: The lane whose seed summary is quoted for the floor and the feasibility rule.
SEED_RULE_SLUG = "E6-BC-S22"
#: The verdict compares the two simulator products period by period against this
#: fixed absolute tolerance; it is never substituted for a relative one.
EVIDENCE_ABS_TOLERANCE_M3 = 1e-6
HARVEST_ACCOUNT = "product.HarvestedVolume.managed.Total.CC"
HORIZON_YEARS = 200
PERIOD_YEARS = 10
PERIODS = HORIZON_YEARS // PERIOD_YEARS
OK_LINE = re.compile(r"^(?P<slug>[A-Z0-9]+-BC-S\d+): ok ")
MEASURED_LINE = re.compile(r"^(?P<slug>[A-Z0-9]+-BC-S\d+): already measured$")
FAILED_LINE = re.compile(r"FAILED")


class VerifyError(RuntimeError):
    """Raised when a check cannot be re-derived from the evidence on disk."""


def load(path: Path) -> Any:
    if not path.is_file():
        raise VerifyError(f"missing artifact: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def check_curves() -> dict[str, Any]:
    document = load(HERE / "curve_source_check.json")
    rows = [curve for tile in document["tiles"] for curve in tile["curves"]]
    if not rows:
        raise VerifyError("curve_source_check.json carries no curve comparisons")
    return {
        "source": "curve_source_check.json",
        "tiles_compared": len(document["tiles"]),
        "curve_comparisons": len(rows),
        "identical": sum(1 for row in rows if row["identical"]),
        "not_identical": sorted(
            f"{tile['slug']}:{curve['curve_key']}"
            for tile in document["tiles"]
            for curve in tile["curves"]
            if not curve["identical"]
        ),
    }


def check_curve_shape() -> dict[str, Any]:
    """Summarise the curves the sustainable-supply calculation rests on."""
    document = load(HERE / "cmai_38.json")
    rows = document["curves"]
    if not rows:
        raise VerifyError("cmai_38.json carries no curve records")
    by_key: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_key.setdefault(row["curve_key"], row)
    distribution: dict[int, int] = {}
    for row in by_key.values():
        distribution[row["cmai_age"]] = distribution.get(row["cmai_age"], 0) + 1
    return {
        "source": "cmai_38.json",
        "curve_records": len(rows),
        "distinct_curve_keys": len(by_key),
        "minimum_harvest_age": rows[0]["minimum_harvest_age"],
        "floor_bound": sum(1 for row in by_key.values() if row["floor_bound"]),
        "highest_cmai_age": max(distribution),
        "cmai_age_distribution": {
            str(age): count for age, count in sorted(distribution.items())
        },
    }


def check_areas() -> dict[str, Any]:
    document = load(HERE / "area_check.json")
    rows = [
        (tile["slug"], curve["curve_key"], abs(curve["difference_ha"]), curve)
        for tile in document["tiles"]
        for curve in tile["curves"]
    ]
    if not rows:
        raise VerifyError("area_check.json carries no area comparisons")
    worst_slug, worst_curve, worst_difference, _ = max(rows, key=lambda row: row[2])
    worst_total = max(
        (abs(tile["total_difference_ha"]), tile["slug"]) for tile in document["tiles"]
    )
    return {
        "source": "area_check.json",
        "tiles_compared": len(document["tiles"]),
        "curve_comparisons": len(rows),
        "within_tolerance": sum(1 for row in rows if row[3]["within_tolerance"]),
        "tiles_all_within_tolerance": sum(
            1 for tile in document["tiles"] if tile["all_within_tolerance"]
        ),
        "worst_curve_difference_ha": worst_difference,
        "worst_curve_difference_tile": worst_slug,
        "worst_curve_difference_curve_key": worst_curve,
        "worst_tile_total_difference_ha": worst_total[0],
        "worst_tile_total_difference_tile": worst_total[1],
    }


def check_supply_paths() -> dict[str, Any]:
    allocation = load(HERE / "allocation_pw.json")
    compiled = load(HERE / "supply_38.json")
    by_slug = {tile["slug"]: tile for tile in allocation["tiles"]}
    worst = (0.0, "", 0.0, 0.0)
    for tile in compiled["tiles"]:
        record = by_slug.get(tile["slug"])
        if record is None:
            raise VerifyError(f"{tile['slug']}: no allocation record")
        theirs = float(tile["supply_m3_per_year"])
        if theirs <= 0.0:
            raise VerifyError(f"{tile['slug']}: compiled supply is not positive")
        mine = float(record["tile_supply_m3_per_year"])
        relative = abs(mine - theirs) / theirs
        if relative > worst[0]:
            worst = (relative, tile["slug"], mine, theirs)
    return {
        "sources": ["allocation_pw.json", "supply_38.json"],
        "tiles_compared": len(compiled["tiles"]),
        "worst_relative_difference": worst[0],
        "worst_tile": worst[1],
        "worst_tile_allocation_supply_m3_per_year": worst[2],
        "worst_tile_compiled_supply_m3_per_year": worst[3],
    }


def check_extraction() -> dict[str, Any]:
    records = sorted(path.stem for path in (SCRATCH / "supply").glob("*.json"))
    if not records:
        raise VerifyError(f"{SCRATCH / 'supply'}: no extraction records")
    ok: set[str] = set()
    measured: set[str] = set()
    failed: list[str] = []
    for log in sorted((SCRATCH / "logs").glob("shard_*.log")):
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if OK_LINE.match(line):
                ok.add(OK_LINE.match(line).group("slug"))
            elif MEASURED_LINE.match(line):
                measured.add(MEASURED_LINE.match(line).group("slug"))
            elif FAILED_LINE.search(line):
                failed.append(f"{log.name}: {line.strip()}")
    return {
        "source": f"{SCRATCH}/supply and {SCRATCH}/logs/shard_*.log",
        "records_written": len(records),
        "logged_ok": len(ok),
        "logged_already_measured": sorted(measured),
        "logged_failed": failed,
        "records_without_a_log_line": sorted(set(records) - ok - measured),
    }


def check_lanes() -> dict[str, Any]:
    summary = load(HERE / f"lane_runs_{RUN_ID}.json")
    statuses: dict[str, bool] = {}
    for result in summary["results"]:
        lane_dir = (
            SCRATCH
            / "tiles"
            / result["slug"]
            / "lanes"
            / BASIS_KEY
            / result["run_id"]
        )
        status = load(lane_dir / "lane_status.json")
        statuses[result["slug"]] = bool(status["all_steps_ok"])
    return {
        "sources": [f"lane_runs_{RUN_ID}.json", f"{SCRATCH}/tiles/*/lanes/{BASIS_KEY}/{RUN_ID}/lane_status.json"],
        "run_id": summary["run_id"],
        "tiles": summary["tiles"],
        "drivers_exit_zero": summary["ok"],
        "drivers_failed": summary["failed"],
        "lanes_all_five_steps_ok": sum(1 for value in statuses.values() if value),
        "lanes_not_all_steps_ok": sorted(
            slug for slug, value in statuses.items() if not value
        ),
        "wall_seconds": summary["wall_seconds"],
    }


def period_totals(frame: pd.DataFrame, run_dir: Path) -> np.ndarray:
    rows = frame[frame["account"] == HARVEST_ACCOUNT]
    if rows.empty:
        raise VerifyError(f"{run_dir}: no {HARVEST_ACCOUNT} rows")
    offsets = rows["offset"].to_numpy(int)
    values = rows["value"].to_numpy(float)
    return np.array(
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


def check_seed_rule() -> dict[str, Any]:
    """Record the floor and the feasibility rule the run's own seed summary states."""
    path = SCRATCH / "tiles" / SEED_RULE_SLUG / "lanes" / BASIS_KEY / RUN_ID / "seed.summary.json"
    summary = load(path)
    return {
        "source": str(path),
        "slug": SEED_RULE_SLUG,
        "inventory_floor": float(summary["inventory_floor"]),
        "feasibility_rule": str(summary["feasibility_rule"]),
        "period_years": int(summary["period_years"]),
        "periods": int(summary["periods"]),
        "min_age": int(summary["min_age"]),
    }


def check_verdict(slug: str) -> dict[str, Any]:
    run_dir = SCRATCH / "tiles" / slug / "lanes" / BASIS_KEY / RUN_ID / "run"
    account = period_totals(pd.read_csv(run_dir / "account_values.csv"), run_dir)
    product = period_totals(pd.read_csv(run_dir / "product_values.csv"), run_dir)
    gaps = np.abs(account - product)
    worst_period = int(np.argmax(gaps))
    stderr = (SCRATCH / "tiles" / slug / "verdict.stderr.txt").read_text(
        encoding="utf-8"
    ).strip()
    if gaps[worst_period] <= EVIDENCE_ABS_TOLERANCE_M3:
        raise VerifyError(f"{slug}: the verdict tolerance did not fire")
    return {
        "source": f"{SCRATCH}/tiles/{slug}/lanes/{BASIS_KEY}/{RUN_ID}/run",
        "slug": slug,
        "verdict_stderr": stderr,
        "tolerance_m3": EVIDENCE_ABS_TOLERANCE_M3,
        "tolerance_is_absolute": True,
        "worst_period": worst_period + 1,
        "worst_absolute_difference_m3": float(gaps[worst_period]),
        "account_value_m3": float(account[worst_period]),
        "product_value_m3": float(product[worst_period]),
        "relative_difference": float(gaps[worst_period] / account[worst_period]),
        "periods_compared": PERIODS,
        "fired": bool(gaps[worst_period] > EVIDENCE_ABS_TOLERANCE_M3),
    }


def main() -> int:
    if len(sys.argv) != 2:
        raise VerifyError("usage: verify_run_claims.py <out.json>")
    lanes = check_lanes()
    if len(lanes["drivers_failed"]) != 1:
        raise VerifyError(f"expected exactly one failed driver, got {lanes['drivers_failed']}")
    document = {
        "artifact": "bc_province_productivity_run_verification_v1",
        "curve_source": check_curves(),
        "curve_shape": check_curve_shape(),
        "areas": check_areas(),
        "supply_paths": check_supply_paths(),
        "extraction": check_extraction(),
        "lanes": lanes,
        "seed_rule": check_seed_rule(),
        "verdict": check_verdict(lanes["drivers_failed"][0]),
    }
    out = Path(sys.argv[1])
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerifyError as error:
        print(f"RUN VERIFY FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
