#!/usr/bin/env python3
"""Render the per-basis lane results as markdown from one explicitly selected run.

The renderer never reads a shared, basis-keyed cache. Every basis is rendered
from a run the caller names on the command line (``--run <key>=<run-id>``), and
the run's own manifest and verdict must agree with that selection:

* the run directory must exist and carry a ``lane_status.json`` whose schema,
  key, run id and lane directory match the request;
* every lane step must be ``ok`` -- a failed or incomplete run is rendered as
  that failure, never replaced by an older successful result;
* the verdict must carry the versioned schema this renderer understands, the
  same key and run id, every artifact hash, the evidence binding, and a complete
  set of per-period maps.

A basis with no selected run is reported as not run. A selected run that fails
any of the checks above is rendered as an explicit failure and makes the
renderer exit nonzero, so a malformed or failed selection can never be published
as a result.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULT_SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
VERDICT_SCHEMA_VERSION = "ws4.lane.verdict.v2"
STATUS_SCHEMA_VERSION = "ws4.lane.status.v2"
LANE_STEPS = ("build", "validate", "seed", "simulate", "report")
PERIODS = 20

#: The only change from the proven renderer at
#: /tmp/opencode/tsa13-tile-envelope/render_lane_results.py: the basis whitelist
#: names this run's basis instead of the two single-tile lanes.  Every check the
#: renderer performs is unchanged.
KEYS = ("envelope_bc_productivity",)

REQUIRED_TOP_LEVEL = (
    "schema_version",
    "key",
    "run_id",
    "lane_dir",
    "label",
    "target_m3_per_year",
    "lane_statuses",
    "artifact_hashes",
    "evidence_binding",
    "seed_summary",
    "realized_harvest",
    "seed_vs_simulator",
    "periods_met",
    "standing_stock",
    "non_finite",
)
REQUIRED_HASHES = (
    "profile_sha256",
    "targets_sha256",
    "forestmodel_sha256",
    "fragments_sha256",
    "scheduler_sha256",
    "compiled_manifest_sha256",
    "compiled_tables_sha256",
    "schedule_sha256",
    "seed_summary_sha256",
    "dataset_json_sha256",
    "simulator_schedule_sha256",
    "product_values_sha256",
    "account_values_sha256",
    "report_provenance_sha256",
    "report_targets_sha256",
    "report_accounts_sha256",
    "ending_inventory_sha256",
)
PERIOD_MAPS = (
    "realized_m3_by_period",
    "target_minimum_m3_by_period",
    "report_status_by_period",
    "shortfall_m3_by_period",
    "shortfall_pct_by_period",
)
REALIZED_SCALARS = (
    "source",
    "realized_total_m3",
    "periods_with_shortfall",
    "periods_with_overshoot",
    "max_shortfall_m3",
    "max_shortfall_period",
    "max_overshoot_m3",
    "max_overshoot_period",
    "min_overshoot_m3",
    "min_overshoot_period",
)
STOCK_FIELDS = (
    "initial_managed_standing_m3",
    "min_managed_standing_m3",
    "inventory_floor_m3",
    "margin_above_floor_m3",
    "margin_pct_of_floor",
    "standing_floor_ok",
)
SEED_FIELDS = ("feasible", "profile_total_m3", "scheduled_total_m3", "scheduled_blocks")
MET_FIELDS = (
    "of",
    "met_by_simulator_vs_minimum",
    "met_by_report_status",
    "report_target_statuses",
    "periods_short_by_simulator",
)
SEED_GAP_FIELDS = ("tolerance_m3", "max_abs_difference_m3", "within_tolerance")
NON_FINITE_FIELDS = (
    "any_non_finite_value",
    "columns_with_non_finite_values",
    "all_null_columns",
)
EVIDENCE_FLAGS = (
    "simulator_dataset_manifest_matches_compiled_manifest",
    "simulator_schedule_matches_seed_schedule",
    "report_provenance_matches_report_files",
)


class RenderError(RuntimeError):
    """Raised when the renderer cannot read the artifacts it needs."""


def scratch_root() -> Path:
    return Path(os.environ.get("LANE_SCRATCH", str(DEFAULT_SCRATCH)))


def load(path: Path) -> dict:
    if not path.is_file():
        raise RenderError(f"missing artifact: {path}")

    def reject_constant(token: str) -> None:
        raise RenderError(f"{path}: non-finite JSON token {token!r}")

    try:
        document = json.loads(
            path.read_text(encoding="utf-8"), parse_constant=reject_constant
        )
    except json.JSONDecodeError as error:
        raise RenderError(f"{path}: not valid JSON ({error})") from error
    if not isinstance(document, dict):
        raise RenderError(f"{path}: expected a JSON object")
    return document


def require_mapping(label: str, value: object, fields: tuple[str, ...]) -> dict:
    if not isinstance(value, dict):
        raise RenderError(f"{label} is not an object")
    missing = [field for field in fields if field not in value]
    if missing:
        raise RenderError(f"{label} is missing {missing}")
    return value


def validate_verdict(verdict: dict, key: str, run_id: str, lane_dir: Path) -> None:
    """Refuse to render a verdict that is not complete and bound to this run."""
    require_mapping("the verdict", verdict, REQUIRED_TOP_LEVEL)
    if verdict["schema_version"] != VERDICT_SCHEMA_VERSION:
        raise RenderError(
            f"verdict schema {verdict['schema_version']!r} is not "
            f"{VERDICT_SCHEMA_VERSION!r}"
        )
    if verdict["key"] != key:
        raise RenderError(f"verdict key {verdict['key']!r} is not {key!r}")
    if verdict["run_id"] != run_id:
        raise RenderError(f"verdict run id {verdict['run_id']!r} is not {run_id!r}")
    if Path(str(verdict["lane_dir"])).resolve() != lane_dir.resolve():
        raise RenderError(
            f"verdict lane_dir {verdict['lane_dir']!r} is not {lane_dir}"
        )
    statuses = require_mapping("lane_statuses", verdict["lane_statuses"], LANE_STEPS)
    failed = {step: statuses[step] for step in LANE_STEPS if statuses[step] != "ok"}
    if failed:
        raise RenderError(f"the verdict records non-ok lane steps {failed}")

    hashes = require_mapping("artifact_hashes", verdict["artifact_hashes"], REQUIRED_HASHES)
    if not isinstance(hashes["compiled_tables_sha256"], dict):
        raise RenderError("artifact_hashes.compiled_tables_sha256 is not an object")

    binding = require_mapping("evidence_binding", verdict["evidence_binding"], EVIDENCE_FLAGS)
    for flag in EVIDENCE_FLAGS:
        if binding[flag] is not True:
            raise RenderError(f"evidence_binding.{flag} is not true")

    met = require_mapping("periods_met", verdict["periods_met"], MET_FIELDS)
    if met["of"] != PERIODS:
        raise RenderError(f"periods_met.of is {met['of']!r}, not {PERIODS}")

    realized = require_mapping(
        "realized_harvest", verdict["realized_harvest"], REALIZED_SCALARS + PERIOD_MAPS
    )
    expected = {str(period) for period in range(1, PERIODS + 1)}
    for name in PERIOD_MAPS:
        mapping = realized[name]
        if not isinstance(mapping, dict):
            raise RenderError(f"realized_harvest.{name} is not an object")
        if set(mapping) != expected:
            missing = sorted(expected - set(mapping), key=int)
            extra = sorted(set(mapping) - expected, key=int)
            raise RenderError(
                f"realized_harvest.{name} does not cover periods 1..{PERIODS} "
                f"(missing {missing}, unexpected {extra})"
            )

    require_mapping("seed_summary", verdict["seed_summary"], SEED_FIELDS)
    require_mapping("seed_vs_simulator", verdict["seed_vs_simulator"], SEED_GAP_FIELDS)
    require_mapping("standing_stock", verdict["standing_stock"], STOCK_FIELDS)
    require_mapping("non_finite", verdict["non_finite"], NON_FINITE_FIELDS)


def render_selected(key: str, run_id: str, scratch: Path) -> tuple[list[str], bool]:
    """Return the rendered block for one explicitly selected run and whether it rendered."""
    lane_dir = scratch / "lanes" / key / run_id
    lines = [f"### {key}", "", f"- selected run: `{run_id}`", ""]
    if not lane_dir.is_dir():
        lines.append(f"SELECTED RUN ABSENT: no run directory {lane_dir}.")
        lines.append("")
        return lines, False

    try:
        status = load(lane_dir / "lane_status.json")
    except RenderError as error:
        lines.append(f"SELECTED RUN UNUSABLE: {error}")
        lines.append("")
        return lines, False
    if status.get("schema_version") != STATUS_SCHEMA_VERSION:
        lines.append(
            "SELECTED RUN UNUSABLE: lane_status.json schema "
            f"{status.get('schema_version')!r} is not {STATUS_SCHEMA_VERSION!r}."
        )
        lines.append("")
        return lines, False
    if status.get("key") != key or status.get("run_id") != run_id:
        lines.append(
            f"SELECTED RUN UNUSABLE: lane_status.json describes "
            f"{status.get('key')!r}/{status.get('run_id')!r}, not {key}/{run_id}."
        )
        lines.append("")
        return lines, False
    statuses = status.get("statuses")
    if not isinstance(statuses, dict):
        lines.append("SELECTED RUN UNUSABLE: lane_status.json has no statuses.")
        lines.append("")
        return lines, False
    failed = {
        step: statuses.get(step, "absent")
        for step in LANE_STEPS
        if statuses.get(step) != "ok"
    }
    if failed:
        lines.append(
            "SELECTED RUN FAILED: non-ok steps "
            + json.dumps(failed)
            + f"; failed_step={status.get('failed_step')!r}. No result is rendered "
            "for a run that did not complete."
        )
        lines.append("")
        return lines, False

    try:
        verdict = load(lane_dir / f"verdict_{key}.json")
        validate_verdict(verdict, key, run_id, lane_dir)
    except RenderError as error:
        lines.append(f"INCOMPLETE VERDICT: {error}; refusing to render a partial result.")
        lines.append("")
        return lines, False

    return render_verdict(key, verdict), True


def render_verdict(key: str, verdict: dict) -> list[str]:
    realized = verdict["realized_harvest"]
    seed = verdict["seed_summary"]
    met = verdict["periods_met"]
    stock = verdict["standing_stock"]
    seed_gap = verdict["seed_vs_simulator"]
    non_finite = verdict["non_finite"]

    lines = [f"### {key}", ""]
    lines.append(f"**{verdict['label']}**")
    lines.append("")
    lines.append(f"- run: `{verdict['run_id']}`")
    lines.append(f"- target: `{verdict['target_m3_per_year']:.6f}` m3/yr")
    lines.append(
        "- lane statuses: "
        + ", ".join(f"{k}={v}" for k, v in verdict["lane_statuses"].items())
    )
    lines.append(f"- seed feasible: `{seed['feasible']}`")
    lines.append(f"- profile_total_m3: `{seed['profile_total_m3']:.6f}`")
    lines.append(f"- scheduled_total_m3: `{seed['scheduled_total_m3']:.6f}`")
    lines.append(f"- scheduled_blocks: `{seed['scheduled_blocks']}`")
    lines.append(
        f"- periods met (simulator vs minimum): "
        f"`{met['met_by_simulator_vs_minimum']}/{met['of']}`"
    )
    lines.append(
        f"- periods met (report status): "
        f"`{met['met_by_report_status']}/{met['of']}` "
        f"statuses `{json.dumps(met['report_target_statuses'])}`"
    )
    lines.append(f"- periods short by simulator: `{met['periods_short_by_simulator']}`")
    lines.append(
        f"- maximum shortfall: `{realized['max_shortfall_m3']:.6f}` m3 "
        f"(period `{realized['max_shortfall_period']}`; 0.0 means no period fell "
        "short)"
    )
    lines.append(
        f"- maximum overshoot: `{realized['max_overshoot_m3']:.6f}` m3 "
        f"(period `{realized['max_overshoot_period']}`)"
    )
    lines.append(
        f"- smallest overshoot: `{realized['min_overshoot_m3']:.6f}` m3 "
        f"(period `{realized['min_overshoot_period']}`)"
    )
    lines.append(
        f"- standing: initial `{stock['initial_managed_standing_m3']:.6f}` -> "
        f"min `{stock['min_managed_standing_m3']:.6f}` vs floor "
        f"`{stock['inventory_floor_m3']:.6f}` (margin "
        f"`{stock['margin_above_floor_m3']:.6f}` m3, "
        f"`{stock['margin_pct_of_floor']:.4f}`% of the floor) -> "
        f"standing_floor_ok=`{stock['standing_floor_ok']}`"
    )
    lines.append(
        f"- seed vs simulator: max abs difference "
        f"`{seed_gap['max_abs_difference_m3']:.9f}` m3 against tolerance "
        f"`{seed_gap['tolerance_m3']}` -> within=`{seed_gap['within_tolerance']}`"
    )
    lines.append(
        f"- non-finite values: any=`{non_finite['any_non_finite_value']}`, "
        f"columns=`{non_finite['columns_with_non_finite_values']}`, "
        f"all-null=`{json.dumps(non_finite['all_null_columns'])}`"
    )
    lines.append("")
    lines.append(
        "| period | target minimum m3 | realized m3 | status | shortfall m3 | shortfall % |"
    )
    lines.append("|---:|---:|---:|:--|---:|---:|")
    for period in range(1, met["of"] + 1):
        key_p = str(period)
        lines.append(
            f"| {period} | {realized['target_minimum_m3_by_period'][key_p]:.3f} | "
            f"{realized['realized_m3_by_period'][key_p]:.3f} | "
            f"{realized['report_status_by_period'][key_p]} | "
            f"{realized['shortfall_m3_by_period'][key_p]:.3f} | "
            f"{realized['shortfall_pct_by_period'][key_p]:.4f} |"
        )
    lines.append("")
    return lines


def parse_selection(arguments: list[str]) -> dict[str, str]:
    selection: dict[str, str] = {}
    index = 0
    while index < len(arguments):
        if arguments[index] != "--run":
            raise RenderError(f"unknown argument {arguments[index]!r}")
        if index + 1 >= len(arguments):
            raise RenderError("--run needs a <key>=<run-id> value")
        value = arguments[index + 1]
        if "=" not in value:
            raise RenderError(f"--run value {value!r} is not <key>=<run-id>")
        key, run_id = value.split("=", 1)
        if key not in KEYS:
            raise RenderError(f"unknown basis key {key!r}")
        if not run_id:
            raise RenderError(f"--run value {value!r} carries no run id")
        selection[key] = run_id
        index += 2
    return selection


def main() -> int:
    selection = parse_selection(sys.argv[1:])
    scratch = scratch_root()
    lines: list[str] = []
    failures = 0
    for key in KEYS:
        run_id = selection.get(key)
        if run_id is None:
            lines.extend([f"### {key}", "", "NOT RUN: no run was selected for this basis.", ""])
            continue
        block, rendered = render_selected(key, run_id, scratch)
        lines.extend(block)
        if not rendered:
            failures += 1

    text = "\n".join(lines)
    (scratch / "lane_results.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RenderError as error:
        print(f"RENDER FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
