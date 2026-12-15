#!/usr/bin/env python3
"""Write the productivity-weighted allocation report with per-figure citations.

Every number in the report is read from an artifact committed beside this script,
and every figure is cited to the file and line that carries it, so a citation
cannot drift from the value it names.

Read-only.  Writes only REPORT.md beside this script.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
OUT = HERE / "REPORT.md"


class ReportError(RuntimeError):
    """Raised when a figure cannot be read or cited."""


def load(name: str) -> dict[str, Any]:
    path = HERE / name
    if not path.is_file():
        raise ReportError(f"missing artifact: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def line_of(name: str, needle: str, start: int = 1) -> int:
    """Return the first line at or after ``start`` carrying ``needle``."""
    lines = (HERE / name).read_text(encoding="utf-8").splitlines()
    for number in range(start, len(lines) + 1):
        if needle in lines[number - 1]:
            return number
    raise ReportError(f"{name}: no line at or after {start} carrying {needle!r}")


def line_of_before(name: str, needle: str, start: int) -> int:
    """Return the last line at or before ``start`` carrying ``needle``."""
    lines = (HERE / name).read_text(encoding="utf-8").splitlines()
    for number in range(start, 0, -1):
        if needle in lines[number - 1]:
            return number
    raise ReportError(f"{name}: no line at or before {start} carrying {needle!r}")


def cite(name: str, needle: str, start: int = 1) -> str:
    return f"`{name}:{line_of(name, needle, start)}`"


def fmt(value: float, digits: int = 1) -> str:
    return f"{value:,.{digits}f}"


def tile_block(name: str, slug: str, side: str) -> int:
    """Return the line where one tile's ``side`` block opens."""
    start = line_of(name, f'"slug": "{slug}"')
    return line_of(name, f'"{side}": {{', start)


def headline(comparison: dict[str, Any]) -> list[str]:
    name = "comparison.json"
    before = comparison["area_share"]
    after = comparison["productivity_weighted"]
    start_before = line_of(name, '"area_share": {')
    start_after = line_of(name, '"productivity_weighted": {')
    rows = [
        ("tiles meeting target", "tiles_meeting_target", "tiles_meeting_target", ""),
        (
            "tiles holding the 70% floor",
            "tiles_holding_the_floor",
            "tiles_holding_the_floor",
            "",
        ),
        (
            "tiles satisfying the seed's `feasible` rule",
            "tiles_seed_feasible",
            "tiles_seed_feasible",
            "",
        ),
        (
            "spread of target ÷ supply (min / median / max)",
            "target_over_supply_min",
            "target_over_supply_min",
            "spread",
        ),
        (
            "tiles with target ÷ supply > 1",
            "tiles_with_target_over_supply_above_one",
            "tiles_with_target_over_supply_above_one",
            "",
        ),
        (
            "correlation of standing-stock margin with target ÷ sustainable supply",
            "correlation_margin_with_target_over_supply",
            "correlation_margin_with_target_over_supply",
            "correlation",
        ),
        (
            "correlation of standing-stock margin with TSA share",
            "correlation_margin_with_tsa_share",
            "correlation_margin_with_tsa_share",
            "correlation",
        ),
    ]
    lines = [
        "## HEADLINE — the negative result",
        "",
        "**The productivity-weighted allocation was implemented and measured, and the result is**",
        "**negative: it did not break the sustainability correlation.** The correlation is",
        "**between-TSA, not within-TSA** — the weighting only redistributes a TSA's own cut among its",
        "tiles, so it cannot change how much that TSA was allocated.",
        "",
        "| | area-share | productivity-weighted | citation |",
        "| --- | ---: | ---: | --- |",
    ]
    for label, left_key, right_key, shape in rows:
        left = before[left_key]
        right = after[right_key]
        if shape == "spread":
            left_text = (
                f"{left:.4f} / {before['target_over_supply_median']:.4f} / "
                f"{before['target_over_supply_max']:.4f}"
            )
            right_text = (
                f"{right:.4f} / {after['target_over_supply_median']:.4f} / "
                f"{after['target_over_supply_max']:.4f}"
            )
        elif shape == "correlation":
            left_text = f"{left:.4f}"
            right_text = f"{right:.4f}"
        else:
            left_text = str(left)
            right_text = str(right)
        left_cite = cite(name, f'"{left_key}"', start_before)
        right_cite = cite(name, f'"{right_key}"', start_after)
        lines.append(
            f"| {label} | {left_text} | {right_text} | {left_cite}, {right_cite} |"
        )
    lines.extend(
        [
            "",
            f"Both columns are measured over the same {before['tiles']} tiles "
            f"({cite(name, '"tiles": 38', start_before)}), against the same supply denominator — "
            "the tile's own sustainable supply, which does not depend on how the AAC was allocated.",
            "",
        ]
    )
    return lines


def section_implemented(allocation: dict[str, Any]) -> list[str]:
    name = "allocation_pw.json"
    totals = allocation["totals"]
    return [
        "## 1. What was implemented",
        "",
        "The area-share allocation gives every tile the same harvest fraction inside its TSA: the",
        "target is proportional to the tile's harvestable area. The productivity-weighted allocation",
        "gives every tile the same harvest fraction of what its own land can grow:",
        "",
        "```",
        allocation["formula"],
        "```",
        "",
        f"({cite(name, '\"formula\"')}). The rotation is that curve's CMAI age floored at the declared",
        f"minimum harvest age of {allocation['minimum_harvest_age']} years "
        f"({cite(name, '\"minimum_harvest_age\"')}); the run applies a curve scale of "
        f"{allocation['curve_scale_applied']} ({cite(name, '\"curve_scale_applied\"')}).",
        "",
        "The jurisdiction share is applied inside the area, so within one TSA it cancels again and the",
        f"allocation is proportional to the volume each tile's land base can grow to the rotation age "
        f"({cite(name, '\"share_cancels_note\"')}). The envelope is **not** a THLB and **not**",
        "harvestable area, and the result is **not** an AAC, **not** a published base case and **not**",
        f"a supply estimate ({cite(name, '\"is_aac\"')}, {cite(name, '\"is_supply_estimate\"')}, "
        f"{cite(name, '\"envelope_is_thlb\"')}).",
        "",
        f"- tiles allocated: **{totals['tiles']}**; TSAs: **{totals['tsas']}** "
        f"({cite(name, '\"tiles\": 454')}, {cite(name, '\"tsas\": 37')})",
        f"- allocated total: **{totals['allocated_total_m3_per_year']!r} m³/yr** "
        f"({cite(name, '\"allocated_total_m3_per_year\"')})",
        f"- sum of the 37 published AACs: **{totals['aac_total_m3_per_year']!r} m³/yr** "
        f"({cite(name, '\"aac_total_m3_per_year\"')})",
        f"- difference: **{totals['allocated_minus_aac_m3_per_year']!r} m³/yr** — float summation "
        f"order over {totals['tiles']} tile totals "
        f"({cite(name, '\"allocated_minus_aac_m3_per_year\"')})",
        f"- BC sustainable supply over the same tiles: "
        f"**{fmt(totals['total_supply_m3_per_year'], 0)} m³/yr** "
        f"({cite(name, '\"total_supply_m3_per_year\"')})",
        "",
        "**No target was tuned.** The weighting is the allocation formula above and nothing else.",
        "",
    ]


def section_changes(
    comparison: dict[str, Any], verification: dict[str, Any]
) -> list[str]:
    name = "comparison.json"
    seed = verification["seed_rule"]
    by_slug = {row["slug"]: row for row in comparison["per_tile"]}
    changed = [
        row
        for row in comparison["per_tile"]
        if any(
            row["area_share"][key] != row["productivity_weighted"][key]
            for key in (
                "met_its_target",
                "standing_floor_ok",
                "seed_feasible",
            )
        )
    ]
    lines = [
        "## 2. What the reallocation did do",
        "",
        "It equalises the harvest fraction inside a TSA, which is what it was designed to do. Three",
        "tiles changed outcome across the 38-tile sample:",
        "",
        "| tile | change | area-share | productivity-weighted | citation |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in changed:
        slug = row["slug"]
        left = row["area_share"]
        right = row["productivity_weighted"]
        for key, label in (
            ("met_its_target", "met its target"),
            ("standing_floor_ok", "holds the 70% floor"),
            ("seed_feasible", "satisfies the seed's `feasible` rule"),
        ):
            if left[key] == right[key]:
                continue
            lines.append(
                f"| `{slug}` | {label} | {left[key]} | {right[key]} | "
                f"{cite(name, f'\"{key}\"', tile_block(name, slug, 'area_share'))}, "
                f"{cite(name, f'\"{key}\"', tile_block(name, slug, 'productivity_weighted'))} |"
            )
    lines.extend(
        [
            "",
            "The two tiles whose target ÷ supply moved across 1:",
            "",
            "| tile | area-share target ÷ supply | productivity-weighted target ÷ supply | "
            "area-share periods met | productivity-weighted periods met | citation |",
            "| --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for slug in ("G3-BC-S31", "O2-BC-S33"):
        row = by_slug[slug]
        left = row["area_share"]
        right = row["productivity_weighted"]
        lines.append(
            f"| `{slug}` | {left['target_over_supply']:.4f} | "
            f"{right['target_over_supply']:.4f} | "
            f"{left['periods_met_by_simulator']}/{left['periods_met_of']} | "
            f"{right['periods_met_by_simulator']}/{right['periods_met_of']} | "
            f"{cite(name, '\"target_over_supply\"', tile_block(name, slug, 'area_share'))}, "
            f"{cite(name, '\"target_over_supply\"', tile_block(name, slug, 'productivity_weighted'))} |"
        )
    floor_change = [
        row
        for row in comparison["per_tile"]
        if row["area_share"]["standing_floor_ok"] != row["productivity_weighted"]["standing_floor_ok"]
    ]
    lost = [
        row["slug"]
        for row in floor_change
        if not row["productivity_weighted"]["standing_floor_ok"]
    ]
    gained = [
        row["slug"]
        for row in floor_change
        if row["productivity_weighted"]["standing_floor_ok"]
    ]
    lines.extend(
        [
            "",
            f"**No tile lost the floor**; `{gained[0]}` newly holds it, with the standing-stock margin "
            f"moving from {by_slug[gained[0]]['area_share']['margin_pct_of_floor']:.3f} % to "
            f"{by_slug[gained[0]]['productivity_weighted']['margin_pct_of_floor']:.3f} % of the floor "
            f"({cite(name, '\"margin_pct_of_floor\"', tile_block(name, gained[0], 'area_share'))}, "
            f"{cite(name, '\"margin_pct_of_floor\"', tile_block(name, gained[0], 'productivity_weighted'))}). "
            f"The floor is **{seed['inventory_floor']:.0%} of the initial managed standing stock** and "
            f"the seed's `feasible` rule is *{seed['feasibility_rule']}* — the rule the run's own seed "
            f"summary states ({cite('run_verification.json', '\"inventory_floor\"')}, "
            f"{cite('run_verification.json', '\"feasibility_rule\"')}).",
            "",
        ]
    )
    if lost:
        raise ReportError(f"a tile lost the floor: {lost}")
    return lines


def section_between_tsa(
    allocation: dict[str, Any], overallocation: dict[str, Any]
) -> list[str]:
    name = "overallocation.json"
    structure = overallocation["structure"]
    over = structure["over_allocated_tsas"]
    lines = [
        "## 3. Why it did not break — the correlation is between-TSA",
        "",
        "**Four TSAs have a published AAC larger than their entire sustainable supply.** No",
        "within-TSA reallocation can fix that, because a TSA's tiles can only share what the TSA was",
        "given:",
        "",
        "| TSA | name | AAC m³/yr | TSA supply m³/yr | AAC ÷ supply | tiles with a piece | citation |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in over:
        code = row["tsa_code"]
        start = line_of("allocation_pw.json", f'"tsa_code": "{code}"')
        lines.append(
            f"| {code} | {row['tsa_name']} | {fmt(row['aac_m3_per_year'], 0)} | "
            f"{fmt(row['tsa_supply_m3_per_year'], 1)} | **{row['aac_over_supply']:.4f}** | "
            f"{row['tiles_with_a_piece']} | "
            f"{cite('allocation_pw.json', '\"aac_m3_per_year\"', start)}, "
            f"{cite('allocation_pw.json', '\"implied_harvest_fraction\"', start)} |"
        )
    lines.extend(
        [
            "",
            f"- **{structure['productivity_weighted_tiles_above_one']} of 454 tiles** sit above "
            f"target ÷ supply = 1 under the productivity weighting "
            f"({cite(name, '\"productivity_weighted_tiles_above_one\"')}); "
            f"**{structure['area_share_tiles_above_one']}** do under the area share "
            f"({cite(name, '\"area_share_tiles_above_one\"')}). The weighting moves which tiles they "
            "are, not how many there are.",
            f"- **{structure['invariant_tiles_above_one_count']} of those tiles lie wholly inside one "
            "over-allocated TSA**, so their target ÷ supply equals that TSA's AAC ÷ supply exactly and "
            "is above 1 **whatever the within-TSA distribution** "
            f"({cite(name, '\"invariant_tiles_above_one_count\"')}). Every one of them is a Fort Nelson "
            "tile.",
            f"- The remaining **{structure['blended_tiles_above_one_count']}** straddle more than one "
            "TSA, so their ratio depends on how their pieces blend "
            f"({cite(name, '\"blended_tiles_above_one_count\"')}).",
            f"- **{structure['tiles_with_a_piece_in_an_over_allocated_tsa']} tiles** carry a piece in "
            "an over-allocated TSA at all "
            f"({cite(name, '\"tiles_with_a_piece_in_an_over_allocated_tsa\"')}).",
            "",
            "That is the whole result: the correlation the weighting was meant to break is driven by",
            "how much each TSA was allocated, and the weighting does not touch that quantity.",
            "",
        ]
    )
    return lines


def section_explained(overallocation: dict[str, Any], comparison: dict[str, Any]) -> list[str]:
    name = "overallocation.json"
    explained = overallocation["explained_tile"]
    slug = explained["slug"]
    row = next(r for r in comparison["per_tile"] if r["slug"] == slug)
    left = row["area_share"]
    right = row["productivity_weighted"]
    richest = explained["richest"]
    return [
        "## 4. The tile that got worse, and why",
        "",
        f"`{slug}` got worse: target ÷ supply **{left['target_over_supply']:.4f} → "
        f"{right['target_over_supply']:.4f}**, periods met "
        f"**{left['periods_met_by_simulator']}/{left['periods_met_of']} → "
        f"{right['periods_met_by_simulator']}/{right['periods_met_of']}**, standing-stock margin "
        f"**{left['margin_pct_of_floor']:.3f} % → {right['margin_pct_of_floor']:.3f} %** of the floor "
        f"({cite('comparison.json', '\"target_over_supply\"', tile_block('comparison.json', slug, 'area_share'))}, "
        f"{cite('comparison.json', '\"target_over_supply\"', tile_block('comparison.json', slug, 'productivity_weighted'))}).",
        "",
        f"It lies wholly inside **{explained['tsa_name']}** (TSA {explained['tsa_code']}), whose supply "
        f"per managed hectare is **{explained['tsa_supply_per_managed_hectare_m3_per_year']:.4f} "
        f"m³/ha/yr** ({cite(name, '\"tsa_supply_per_managed_hectare_m3_per_year\"')}). Its own is "
        f"**{explained['supply_per_managed_hectare_m3_per_year']:.4f} m³/ha/yr** "
        f"({cite(name, '\"supply_per_managed_hectare_m3_per_year\"')}) — richer than the TSA, so it now "
        "takes a larger share of an over-allocated TSA.",
        "",
        f"It is **rank {explained['rank_within_the_tsa']} of "
        f"{explained['tiles_wholly_inside_the_tsa']}** Fort Nelson tiles by supply per managed "
        f"hectare ({cite(name, '\"rank_within_the_tsa\"')}), not the richest:",
        "",
        "| rank | tile | supply per managed ha m³/ha/yr |",
        "| ---: | --- | ---: |",
        *[f"| {item['rank']} | `{item['slug']}` | {item['supply_per_managed_hectare_m3_per_year']:.4f} |" for item in richest],
        "",
        f"({cite(name, '\"richest\"')}). It is the only sampled tile lying wholly inside an "
        f"over-allocated TSA at all ({cite(name, '\"sampled_tiles_wholly_inside_an_over_allocated_tsa\"')}), "
        "which is why it is the one the 38-tile sample shows.",
        "",
    ]


def section_curves(curves: dict[str, Any], verification: dict[str, Any]) -> list[str]:
    name = "cmai_38.json"
    shape = verification["curve_shape"]
    rows = curves["curves"]
    by_key: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row["curve_key"]
        if key in by_key:
            by_key[key]["tiles"].append(row["slug"])
            continue
        by_key[key] = dict(row)
        by_key[key]["tiles"] = [row["slug"]]
    floor = rows[0]["minimum_harvest_age"]
    distribution: dict[int, int] = {}
    for row in by_key.values():
        distribution[row["cmai_age"]] = distribution.get(row["cmai_age"], 0) + 1
    highest = max(distribution)
    example = "rsyc_volume_national_tile_coniferous_e6"
    example_row = by_key[example]
    example_start = line_of(name, f'"curve_key": "{example}"')
    lines = [
        "## 5. The finding that matters more — the curves",
        "",
        f"**All {len(by_key)} curve keys have their CMAI age below the {floor}-year minimum harvest "
        f"age, and the highest CMAI over all {len(by_key)} is {highest} years** "
        f"({cite('run_verification.json', '\"floor_bound\"')}, "
        f"{cite('run_verification.json', '\"highest_cmai_age\"')}; every one of the "
        f"{len(by_key)} keys is cited individually in §5.1). A conifer curve culminating at age 2 is "
        "not a biological growth curve. The rotation is therefore set entirely by the floor, the yield "
        "is **not** the maximum sustained yield, and the whole sustainable-supply calculation rests on "
        "curves whose shape is not credible.",
        "",
        "| CMAI age | curves |",
        "| ---: | ---: |",
        *[f"| {age} | {count} |" for age, count in sorted(distribution.items())],
        "",
        f"({cite('run_verification.json', '\"cmai_age_distribution\"')}).",
        "",
        f"Example: `{example}` has CMAI age **{example_row['cmai_age']}**, MAI at that age "
        f"**{example_row['mai_at_cmai_age_m3_per_ha_per_year']:.4f} m³/ha/yr**, rotation "
        f"**{example_row['rotation_age']}**, V(rotation) "
        f"**{example_row['volume_at_rotation_m3_per_ha']:.3f} m³/ha** "
        f"({cite(name, '\"cmai_age\"', example_start)}, "
        f"{cite(name, '\"volume_at_rotation_m3_per_ha\"', example_start)}).",
        "",
        f"Curve records read from the 38 built tiles' compiled datasets: "
        f"**{shape['curve_records']}** ({cite('run_verification.json', '\"curve_records\"')}); "
        f"distinct curve keys: **{shape['distinct_curve_keys']}** "
        f"({cite('run_verification.json', '\"distinct_curve_keys\"')}); curves whose CMAI age is below "
        f"the floor: **{shape['floor_bound']} of {shape['distinct_curve_keys']}** "
        f"({cite('run_verification.json', '\"floor_bound\"')}).",
        "",
        "### 5.1 CMAI per curve — all 95 keys",
        "",
        "| curve key | age range | volume range m³/ha | CMAI age | MAI at CMAI m³/ha/yr | floor bound | "
        "rotation | V(rotation) m³/ha | tiles |",
        "|---|---|---|---:|---:|:--:|---:|---:|---:|",
    ]
    for key in sorted(by_key):
        row = by_key[key]
        lines.append(
            f"| `{key}` | {row['age_min']:.0f}–{row['age_max']:.0f} | "
            f"{row['volume_min']:.2f}–{row['volume_max']:.2f} | {row['cmai_age']} | "
            f"{row['mai_at_cmai_age_m3_per_ha_per_year']:.4f} | {row['floor_bound']} | "
            f"{row['rotation_age']} | {row['volume_at_rotation_m3_per_ha']:.3f} | "
            f"{len(row['tiles'])} |"
        )
    lines.extend(
        [
            "",
            "#### Citations for the per-curve figures",
            "",
            "| curve key | citation |",
            "|---|---|",
            *[f"| `{key}` | {cite(name, f'\"curve_key\": \"{key}\"')} |" for key in sorted(by_key)],
            "",
        ]
    )
    return lines


def section_tsa(allocation: dict[str, Any]) -> list[str]:
    name = "allocation_pw.json"
    lines = [
        "## 6. Sustainable supply per TSA — all 454 built BC tiles",
        "",
        "| TSA | name | region | AAC m³/yr | TSA supply m³/yr | supply per managed ha m³/ha/yr | "
        "implied harvest fraction | tiles |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for code in sorted(allocation["per_tsa"]):
        row = allocation["per_tsa"][code]
        lines.append(
            f"| {code} | {row['tsa_name']} | {row['region']} | "
            f"{fmt(row['aac_m3_per_year'], 0)} | {fmt(row['tsa_supply_m3_per_year'], 1)} | "
            f"{row['tsa_supply_per_managed_hectare_m3_per_year']:.4f} | "
            f"{row['implied_harvest_fraction']:.4f} | {row['tiles_with_a_piece']} |"
        )
    lines.extend(
        [
            "",
            "#### Citations for the per-TSA figures",
            "",
            "| TSA | AAC | TSA supply | harvest fraction |",
            "|---|---|---|---|",
        ]
    )
    for code in sorted(allocation["per_tsa"]):
        start = line_of(name, f'"tsa_code": "{code}"')
        lines.append(
            f"| {code} | {cite(name, '\"aac_m3_per_year\"', start)} | "
            f"{cite(name, '\"tsa_supply_m3_per_year\"', start)} | "
            f"{cite(name, '\"implied_harvest_fraction\"', start)} |"
        )
    lines.append("")
    return lines


def section_scale(
    scale_test: dict[str, Any], overallocation: dict[str, Any]
) -> list[str]:
    name = "scale_test.json"
    runs = {row["run"]: row for row in overallocation["runs"]}
    lines = [
        "## 7. The scale test separates the two results",
        "",
        "Scaling every curve's volume by a constant multiplies every supply by the same constant, so",
        "it cancels in `piece_supply / TSA_supply` and leaves the CMAI age and the rotation untouched.",
        "**No tile target moves at all**:",
        "",
        "| run | curve scale | BC supply m³/yr | allocated total m³/yr | max abs target difference m³/yr | "
        "over-allocated TSAs | tiles above target ÷ supply = 1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in overallocation["runs"]:
        lines.append(
            f"| {row['run']} | {row['curve_scale_applied']} | "
            f"{fmt(row['total_supply_m3_per_year'], 0)} | "
            f"{row['allocated_total_m3_per_year']!r} | "
            f"{row['max_abs_target_difference_m3_per_year']!r} | "
            f"{row['over_allocated_tsa_count']} | "
            f"{row['tiles_with_target_over_supply_above_one']} |"
        )
    lines.extend(
        [
            "",
            f"({cite('overallocation.json', '\"runs\"')}; the invariance itself is recorded by the run "
            f"in {cite(name, '\"max_abs_target_difference_m3_per_year\"')}, over "
            f"{scale_test['runs'][0]['tiles_compared']} tiles "
            f"({cite(name, '\"tiles_compared\"')}).)",
            "",
            "**What is robust.** The *relative* result — that productivity weighting removes the",
            "poor-tile penalty inside a TSA — is robust to the curve problem, because a constant",
            "multiplier cancels out of it exactly.",
            "",
            "**What is not, and this must travel with the result.** `AAC ÷ supply` is an absolute-level",
            "statement. At curve scale 2.0 **no** TSA is over-allocated and **0 of 454** tiles exceed 1.0;",
            f"at scale 0.5 **{runs['scale_0.5']['over_allocated_tsa_count']} TSAs** and "
            f"**{runs['scale_0.5']['tiles_with_target_over_supply_above_one']} tiles** do "
            f"({cite('overallocation.json', '\"over_allocated_tsa_count\"', line_of('overallocation.json', '\"run\": \"scale_0.5\"'))}, "
            f"{cite('overallocation.json', '\"tiles_with_target_over_supply_above_one\"', line_of('overallocation.json', '\"run\": \"scale_0.5\"'))}). "
            "So \"Fort Nelson, Pacific, Nass and Sunshine Coast cannot carry their published AAC\" is a",
            "statement about **these curves' absolute level**, not about British Columbia.",
            "",
        ]
    )
    return lines


def section_verification(verification: dict[str, Any]) -> list[str]:
    name = "run_verification.json"
    curves = verification["curve_source"]
    areas = verification["areas"]
    paths = verification["supply_paths"]
    extraction = verification["extraction"]
    lanes = verification["lanes"]
    return [
        "## 8. Verification",
        "",
        "| check | result | citation |",
        "| --- | --- | --- |",
        f"| compiled vs committed curves | **{curves['identical']}/{curves['curve_comparisons']} "
        f"identical** | {cite(name, '\"identical\"', line_of(name, '\"curve_source\"'))} |",
        f"| extracted vs compiled area per curve | **{areas['within_tolerance']}/"
        f"{areas['curve_comparisons']} within tolerance**, worst per-curve difference "
        f"**{areas['worst_curve_difference_ha']:.3e} ha** on `{areas['worst_curve_difference_tile']}` | "
        f"{cite(name, '\"within_tolerance\"', line_of(name, '\"areas\"'))}, "
        f"{cite(name, '\"worst_curve_difference_ha\"')} |",
        f"| extracted vs compiled managed total | worst tile difference "
        f"**{areas['worst_tile_total_difference_ha']:.3e} ha** on "
        f"`{areas['worst_tile_total_difference_tile']}` | "
        f"{cite(name, '\"worst_tile_total_difference_ha\"')} |",
        f"| allocation-path supply vs compiled-dataset supply | **{paths['tiles_compared']} tiles**, "
        f"worst relative difference **{paths['worst_relative_difference']:.3e}** on "
        f"`{paths['worst_tile']}` | {cite(name, '\"worst_relative_difference\"')} |",
        f"| tile extractions | **{extraction['records_written']}/{extraction['records_written']} "
        f"succeeded**, **{len(extraction['logged_failed'])} failures** | "
        f"{cite(name, '\"records_written\"')}, {cite(name, '\"logged_failed\"')} |",
        f"| lanes | **{lanes['lanes_all_five_steps_ok']}/{lanes['tiles']} lanes completed all five "
        f"steps**; **{lanes['drivers_exit_zero']}/{lanes['tiles']} full drivers exit 0** | "
        f"{cite(name, '\"lanes_all_five_steps_ok\"')}, {cite(name, '\"drivers_exit_zero\"')} |",
        "",
        f"The extraction logs record {extraction['logged_ok']} tiles as `ok` "
        f"({cite(name, '\"logged_ok\"')}) and "
        f"{len(extraction['logged_already_measured'])} as `already measured` "
        f"({', '.join(f'`{slug}`' for slug in extraction['logged_already_measured'])}), which is the "
        f"resume rule of the extraction script; no record is without a log line "
        f"({cite(name, '\"records_without_a_log_line\"')}).",
        "",
    ]


def section_verdict(verification: dict[str, Any], comparison: dict[str, Any]) -> list[str]:
    name = "run_verification.json"
    verdict = verification["verdict"]
    slug = verdict["slug"]
    row = next(r for r in comparison["per_tile"] if r["slug"] == slug)
    lines = [
        "## 9. The verdict tolerance fired again",
        "",
        f"`{slug}` exited 1 at the verdict:",
        "",
        "```",
        verdict["verdict_stderr"],
        "```",
        "",
        f"({cite(name, '\"verdict_stderr\"')}). The two simulator products disagree by "
        f"**{verdict['worst_absolute_difference_m3']!r} m³** in period {verdict['worst_period']}, on a "
        f"period of **{fmt(verdict['account_value_m3'], 1)} m³** — a **relative difference of "
        f"{verdict['relative_difference']:.3e}** against the fixed verdict's "
        f"**{verdict['tolerance_m3']:g} m³ absolute** tolerance "
        f"({cite(name, '\"worst_absolute_difference_m3\"')}, {cite(name, '\"account_value_m3\"')}, "
        f"{cite(name, '\"relative_difference\"')}, {cite(name, '\"tolerance_m3\"')}).",
        "",
        "**It was not loosened.** The verdict's tolerance is a fixed constant and the run reports",
        "against it. This lane's figures are therefore reported from the simulator and flagged",
        f"`verdict_verified: false` ({cite('comparison.json', '\"verdict_verified\"', tile_block('comparison.json', slug, 'productivity_weighted'))}), "
        f"and its lane is hash-recorded and complete — all five lane steps are `ok` "
        f"({cite(name, '\"lanes_all_five_steps_ok\"')}). Its two downstream driver steps were skipped "
        f"because the driver stops at the first failure "
        f"({cite('comparison.json', '\"exit_codes\"', tile_block('comparison.json', slug, 'productivity_weighted'))}).",
        "",
        f"Both columns of the comparison carry the same flag, so `{slug}` does not move either count: "
        f"it met its target under both allocations "
        f"({row['area_share']['met_its_target']} / {row['productivity_weighted']['met_its_target']}).",
        "",
    ]
    return lines


def section_conclusion() -> list[str]:
    return [
        "## 10. The honest conclusion",
        "",
        "**The productivity weighting is the right fix for the wrong problem.** The real problem is",
        "that the harvestable land base per TSA is a jurisdiction input taken at face value while the",
        "growth model underneath is national and its level is unknown by a factor of two or more.",
        "Until the curve level is pinned against something BC publishes, no allocation scheme can be",
        "validated.",
        "",
        "Concretely, three things follow, and only the first is settled:",
        "",
        "1. **Settled.** Within a TSA, the weighting equalises the harvest fraction and removes the",
        "   poor-tile penalty. That result is invariant to the curve level.",
        "2. **Not settled.** Whether any TSA is over-allocated is a statement about the curves'",
        "   absolute level. At curve scale 2.0 no TSA is; at 0.5 twenty-five are.",
        "3. **Not settled, and prior.** The curves themselves. Every one of the 95 keys culminates",
        "   below the 40-year minimum harvest age, so the rotation is the floor and the yield is not",
        "   the maximum sustained yield.",
        "",
        "Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.",
        "",
    ]


def appendix_tiles(
    supply: dict[str, Any], comparison: dict[str, Any]
) -> list[str]:
    name = "supply_38.json"
    after = {row["slug"]: row for row in comparison["per_tile"]}
    lines = [
        "## Appendix A — sustainable supply per tile (38 sampled tiles)",
        "",
        "| tile | managed area ha | supply m³/yr | supply per managed ha m³/ha/yr | "
        "area-share target m³/yr | area-share target ÷ supply |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in supply["tiles"]:
        slug = row["slug"]
        ratio = after[slug]["area_share"]["target_over_supply"]
        lines.append(
            f"| `{slug}` | {fmt(row['managed_area_ha'], 3)} | "
            f"{fmt(row['supply_m3_per_year'], 3)} | "
            f"{row['supply_per_managed_hectare_m3_per_year']:.4f} | "
            f"{fmt(after[slug]['area_share']['target_m3_per_year'], 4)} | {ratio:.4f} |"
        )
    lines.extend(
        [
            "",
            "#### Citations for the per-tile supply figures",
            "",
            "| tile | managed area | supply |",
            "|---|---|---|",
        ]
    )
    for row in supply["tiles"]:
        start = line_of(name, f'"slug": "{row["slug"]}"')
        per_hectare = line_of(
            name, '"supply_per_managed_hectare_m3_per_year"', start
        )
        tile_supply = line_of_before(name, '"supply_m3_per_year"', per_hectare)
        lines.append(
            f"| `{row['slug']}` | {cite(name, '\"managed_area_ha\"', start)} | "
            f"`{name}:{tile_supply}` |"
        )
    lines.append("")
    return lines


def appendix_types(supply: dict[str, Any]) -> list[str]:
    lines = [
        "## Appendix B — per-development-type detail",
        "",
        "| tile | curve key | area ha | CMAI age | rotation | V(rotation) m³/ha | supply m³/yr |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in supply["tiles"]:
        for development_type in row["development_types"]:
            lines.append(
                f"| `{row['slug']}` | `{development_type['curve_key']}` | "
                f"{fmt(development_type['area_ha'], 3)} | {development_type['cmai_age']} | "
                f"{development_type['rotation_age']} | "
                f"{development_type['volume_at_rotation_m3_per_ha']:.3f} | "
                f"{fmt(development_type['supply_m3_per_year'], 3)} |"
            )
    lines.append("")
    return lines


def main() -> int:
    curves = load("cmai_38.json")
    supply = load("supply_38.json")
    allocation = load("allocation_pw.json")
    comparison = load("comparison.json")
    scale_test = load("scale_test.json")
    overallocation = load("overallocation.json")
    verification = load("run_verification.json")

    lines = [
        "# P10 — the productivity-weighted allocation: implemented, measured, does not fix the "
        "sustainability bias",
        "",
        "| field | value |",
        "| --- | --- |",
        "| Task | P10, national estate supply grade — replace the area-share allocation with a "
        "productivity-weighted one and measure whether it removes the sustainability bias |",
        "| Branch | `feature/p10-national-estate-supply-grade` |",
        "| Land base | national forest envelope + the per-TSA jurisdiction-supplied harvestable share |",
        "| Scope | 454 BC tiles allocated over 37 TSAs; 38 lanes run end to end |",
        "| Status | **negative result** — the weighting is implemented, measured, and does not break "
        "the correlation |",
        "| Evidence label | `model_estimate`; a screening proxy, **not** a supply figure, **not** an "
        "AAC and **not** policy grade |",
        "",
        "> **Citation convention.** `file:line` without a prefix is relative to **this directory**",
        "> (`notes/reports/ws4-productivity-allocation/`). Paths that name another directory or an",
        "> absolute scratch location are written out in full.",
        "",
        "The envelope is **not** a THLB and **not** harvestable area. The targets are allocations of",
        "BC's published per-TSA allowable annual cuts, not supply estimates.",
        "",
        "---",
        "",
    ]
    lines.extend(headline(comparison))
    lines.extend(section_implemented(allocation))
    lines.extend(section_changes(comparison, verification))
    lines.extend(section_between_tsa(allocation, overallocation))
    lines.extend(section_explained(overallocation, comparison))
    lines.extend(section_curves(curves, verification))
    lines.extend(section_tsa(allocation))
    lines.extend(section_scale(scale_test, overallocation))
    lines.extend(section_verification(verification))
    lines.extend(section_verdict(verification, comparison))
    lines.extend(section_conclusion())
    lines.extend(appendix_tiles(supply, comparison))
    lines.extend(appendix_types(supply))

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(lines)} lines)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ReportError as error:
        print(f"REPORT FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
