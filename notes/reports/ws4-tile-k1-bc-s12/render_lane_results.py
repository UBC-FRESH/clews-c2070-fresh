#!/usr/bin/env python3
"""Render the per-basis lane results as markdown from the artifacts on disk.

Every number in the rendered tables is read from the verdict JSON rather than
typed, so the report cannot drift from the runs. A verdict that is absent or
missing the fields this renderer needs is reported as such instead of being
partially rendered.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRATCH = Path("/tmp/opencode/scanfi-tile-bc")
KEYS = (
    "primary_tsa25_aac",
    "secondary_bc_observed",
    "sensitivity_placeholder_intensity",
)

REQUIRED_FIELDS = (
    "label",
    "target_m3_per_year",
    "lane_statuses",
    "seed_summary",
    "realized_harvest",
    "periods_met",
    "standing_stock",
    "non_finite",
)


class RenderError(RuntimeError):
    """Raised when the renderer cannot read the artifacts it needs."""


def load(path: Path) -> dict | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def render_key(key: str, verdict: dict | None) -> list[str]:
    lines = [f"### {key}", ""]
    if verdict is None:
        lines.append("NOT RUN under the corrected scripts.")
        lines.append("")
        return lines

    missing = [field for field in REQUIRED_FIELDS if field not in verdict]
    if missing:
        lines.append(
            f"INCOMPLETE VERDICT: missing {missing}; refusing to render a partial "
            "result."
        )
        lines.append("")
        return lines

    realized = verdict["realized_harvest"]
    if isinstance(realized, str):
        lines.append(f"- realized: {realized}")
        lines.append("")
        return lines

    seed = verdict["seed_summary"]
    met = verdict["periods_met"]
    stock = verdict["standing_stock"]

    lines.append(f"**{verdict['label']}**")
    lines.append("")
    lines.append(f"- run: `{verdict.get('run_id', 'unknown')}`")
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
        f"- smallest overshoot: `{realized['min_overshoot_m3']:.6f}` m3"
    )
    lines.append(
        f"- standing: initial `{stock['initial_managed_standing_m3']:.6f}` -> "
        f"min `{stock['min_managed_standing_m3']:.6f}` vs floor "
        f"`{stock['inventory_floor_m3']:.6f}` (margin "
        f"`{stock['margin_above_floor_m3']:.6f}` m3, "
        f"`{stock['margin_pct_of_floor']:.4f}`% of the floor) -> "
        f"standing_floor_ok=`{stock['standing_floor_ok']}`"
    )
    seed_gap = verdict.get("seed_vs_simulator")
    if isinstance(seed_gap, dict):
        lines.append(
            f"- seed vs simulator: max abs difference "
            f"`{seed_gap['max_abs_difference_m3']:.9f}` m3 against tolerance "
            f"`{seed_gap['tolerance_m3']}` -> within=`{seed_gap['within_tolerance']}`"
        )
    non_finite = verdict["non_finite"]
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


def main() -> int:
    lines: list[str] = []
    for key in KEYS:
        lines.extend(render_key(key, load(SCRATCH / f"verdict_{key}.json")))

    text = "\n".join(lines)
    (SCRATCH / "lane_results.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RenderError as error:
        print(f"RENDER FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
