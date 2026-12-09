"""Markdown report for the national block-frame reconciliation and estate."""

from __future__ import annotations

from typing import Any

from .build import ARTIFACT, SCHEMA_VERSION
from .reconcile import (
    BACKBONE_TEST_MEDIAN,
    BACKBONE_TEST_P10,
    BACKBONE_TEST_P90,
    BACKBONE_TEST_RANGE,
)


def _number(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{digits}f}"


def _ha(value: Any) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):,.2f}"


def _share(value: Any) -> str:
    if value is None:
        return "n/a"
    return f"{float(value) * 100:.4f}%"


def _distribution_row(label: str, stats: dict[str, Any], digits: int = 4) -> str:
    return (
        f"| {label} | {stats['n']:,} | {_number(stats['min'], digits)} | "
        f"{_number(stats['p10'], digits)} | {_number(stats['median'], digits)} | "
        f"{_number(stats['p90'], digits)} | {_number(stats['max'], digits)} | "
        f"{_number(stats['mean'], digits)} |"
    )


def _check_rows(checks: list[dict[str, Any]]) -> str:
    lines = ["| check | result | detail |", "|---|---|---|"]
    for check in checks:
        detail = json_compact(check["detail"])
        lines.append(
            f"| {check['check']} | {'PASS' if check['passed'] else 'FAIL'} | "
            f"`{detail}` |"
        )
    return "\n".join(lines)


def json_compact(value: Any) -> str:
    """Return a compact, single-line JSON rendering of one detail payload."""
    import json

    return json.dumps(value, sort_keys=True, default=str)


def render_report(summary: dict[str, Any]) -> str:
    """Render the durable markdown report for one build."""
    counts = summary["counts"]
    area = summary["area"]
    primary_grain = summary["parameters"]["primary_cell_grain"]
    primary = summary["reconciliation"][primary_grain]
    factors = primary["factors"]
    residuals = primary["residuals"]
    estate = summary["estate"]

    lines: list[str] = [
        "# National block-frame control reconciliation and WS4 estate v2",
        "",
        (f"Generated {summary['generated_utc']} by "
        "`python -m workflows.national.rsyc_block_estate`."),
        "",
        (f"Artifact `{ARTIFACT}`, schema `{SCHEMA_VERSION}`, base commit "
        f"`{summary['git_commit']}`."),
        "",
        ("Evidence label: `model_estimate`. This build is **not** a supply "
        "estimate, **not** policy grade, and changes no WS4 dataset, chain "
        "input, or published artifact."),
        "",
        "## 1. Scope and method",
        "",
        ("Steps 3 and 4 of the national estate plan, run on the **block frame** "
        "(`national_block_frame_v1`) rather than on the area-weight CSV. The "
        "block frame supplies the tile, ecodistrict, province, age, and SCANFI "
        "species shares of every 990 m cell, so no ecodistrict-to-tile overlay "
        "allocation is used; the published overlay is read only as a "
        "cross-check."),
        "",
        (f"- Control cell: `{primary_grain}` (tile x species), with "
        f"`tile_province_species` reported as a secondary diagnostic."),
        ("- Control curve: the published tile front-end chosen curve for the "
        "cell's species label. The ladder is exact-species label, then the "
        "group label published under the same species name, then the group "
        "label of the species' own group, then the tile group model published "
        "under another species label (recorded as "
        "`tile_front_end_group_label_substitution`)."),
        ("- Composition: **composed on raw curves**, so the front end applies to "
        "the control only. `pattern_d(a) = raw_ecodistrict_d(a) / "
        "raw_tile_control(a)` and `composed_d(a) = tile_front_control(a) * "
        "pattern_d(a)`. `raw_tile_control` is the raw curve of the same model "
        "the reconciliation selects as the control, recovered from the tile "
        "production library by `model_id`. The ecodistrict curve is never "
        "front-ended."),
        (f"- Composition total: area-weighted mean of the composed curve at age "
        f"{summary['parameters']['control_age']} over the block-frame cells of "
        f"that control cell."),
        ("- `control_factor = control_100 / area_weighted_composed_100`; the "
        "scalar is recorded, never clipped and never tuned."),
        ("- A composition key whose published model sits above the ecodistrict "
        "level takes the **raw curve of the tile's broader species-group model** "
        "instead of the coarser-geography curve (maintainer decision), and is "
        "flagged `composition_source = tile_group_within_tile`. A key whose "
        "tile publishes no model for that group keeps its geographic fallback "
        "and is flagged `hierarchy_geographic_fallback`."),
        ("- A cell with no ecodistrict uses the tile control curve as its "
        "composition, carries `composition_source = tile_fallback`, and is "
        "never nearest-filled. Its factor is exactly 1 by construction."),
        (f"- Ages above the RSYC operational range "
        f"({summary['parameters']['operational_max_age']} years) are evaluated "
        f"at the bound and flagged; nothing is extrapolated."),
        "",
        "## 2. Counts and areas",
        "",
        "| quantity | value |",
        "|---|---:|",
        f"| cells | {counts['cells']:,} |",
        f"| blocks | {counts['blocks']:,} |",
        f"| tiles | {counts['tiles']:,} |",
        f"| provinces | {counts['provinces']:,} |",
        f"| ecodistricts | {counts['ecodistricts']:,} |",
        f"| tile control curves | {counts['tile_control_curves']:,} |",
        (f"| ecodistrict composition curves | "
        f"{counts['ecodistrict_composition_curves']:,} |"),
        f"| contributions | {counts['contributions']:,} |",
        f"| contribution rows | {counts['contribution_rows']:,} |",
        f"| block-frame cell area (ha) | {_ha(area['block_frame_cell_area_ha'])} |",
        f"| block-frame block area (ha) | {_ha(area['block_frame_block_area_ha'])} |",
        f"| contribution area (ha) | {_ha(area['contribution_area_ha'])} |",
        (f"| ecodistrict-composition area (ha) | "
        f"{_ha(area['ecodistrict_composition_area_ha'])} |"),
        (f"| tile-group substitution area (ha) | "
        f"{_ha(area['tile_group_substitution_area_ha'])} |"),
        (f"| hierarchy-fallback area kept (ha) | "
        f"{_ha(area['hierarchy_fallback_area_ha'])} |"),
        f"| tile-fallback area (ha) | {_ha(area['tile_fallback_area_ha'])} |",
        (f"| tile-fallback share of area | "
        f"{_share(area['tile_fallback_share_of_area'])} |"),
        (f"| unresolved tile-fallback area (ha) | "
        f"{_ha(area['unresolved_tile_fallback_area_ha'])} |"),
        f"| missing-control area (ha) | {_ha(area['missing_control_area_ha'])} |",
        "",
        "## 3. Control-factor distribution",
        "",
        (f"Backbone 3.4 test reference: range "
        f"{BACKBONE_TEST_RANGE[0]:.2f}-{BACKBONE_TEST_RANGE[1]:.2f}, p10 "
        f"{BACKBONE_TEST_P10:.2f}, median {BACKBONE_TEST_MEDIAN:.2f}, p90 "
        f"{BACKBONE_TEST_P90:.2f}. Factors are reported exactly as computed; "
        "outliers are flagged and never clipped or tuned."),
        "",
        "| sample | n | min | p10 | median | p90 | max | mean |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        _distribution_row("control_factor", factors["factor_distribution"]),
        "",
        "| band | cells |",
        "|---|---:|",
    ]
    for band, count in factors["factor_bands"].items():
        lines.append(f"| {band} | {count:,} |")
    lines.extend(
        [
            "",
            f"- control cells: {factors['control_cells']:,}",
            f"- reconciled cells: {factors['reconciled_cells']:,}",
            (f"- `control_total_missing` cells: "
            f"{factors['control_total_missing_cells']:,} "
            f"({_ha(factors['control_total_missing_area_ha'])} ha)"),
            (f"- below the backbone test range: "
            f"{factors['below_backbone_test_range_cells']:,}"),
            (f"- above the backbone test range: "
            f"{factors['above_backbone_test_range_cells']:,}"),
            (f"- outside the backbone test range: "
            f"{factors['outside_backbone_test_range_cells']:,}"),
            (f"- `pattern_floor_applied` cells: "
            f"{factors['pattern_floor_applied_cells']:,} "
            f"(floor {factors['pattern_denominator_floor_m3ha']:g} m3/ha)"),
            (f"- factors clipped or tuned: "
            f"{factors['factor_clipped_or_tuned']}"),
            "",
            ("**What `reconciliation.factors_not_clipped_or_tuned` proves.** The "
            "control value at the reconciliation age, the area-weighted composed "
            "value at that age and the factor they imply are recomputed from the "
            "raw ecodistrict curves, the tile front-end control curve, the raw "
            "control curve and the block-frame cell areas, and compared with the "
            "values the reconciliation stored. A stored factor that differs from "
            "its recomputed value is evidence that the factor was clipped or "
            "tuned after the fact; a stored control or composed value that "
            "differs is evidence that the stored frame was edited."),
            "",
            ("**What it does not prove.** It does not prove that a factor lies "
            "inside the backbone test range: 0.68-1.23 is a reporting reference, "
            "never a clip, so a factor outside it is reported and flagged rather "
            "than corrected, and a factor that happens to equal a bound is only "
            "an offence when it also differs from its own recomputed value."),
            "",
            ("**Construction.** The ecodistrict curve enters as a raw relative "
            "pattern and the tile front end supplies the control, so the factor "
            "is `raw_tile(100) / area_weighted_mean(raw_ecodistrict_d(100))` and "
            "the residual at age `a` is `P(a)/P(100) - 1`, the age trajectory of "
            "the area-weighted relative pattern. The scalars are reported "
            "exactly as computed; nothing is clipped, tuned, or re-fitted."),
            "",
            ("**Why the national spread is wider than the backbone test.** The "
            "2026-11-18 test covered 16 tiles with published models and 92 "
            "tile x species pairs. Nationally most tiles publish a group model "
            "under species labels, and many control cells carry a composition "
            "key resolved at ecoregion, ecoprovince, or ecozone level, whose "
            "raw curve sits at a different level from the tile control. The "
            "strata below separate those two regimes; they are a diagnostic "
            "only and never change a factor."),
            "",
            (
                "| stratum | cells | area (ha) | min | p10 | median | p90 | max | "
                "outside 0.68-1.23 |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name, stratum in factors["factor_distribution_by_composition_level"].items():
        stats = stratum["factor_distribution"]
        lines.append(
            f"| `{name}` | {stratum['cells']:,} | {_ha(stratum['area_ha'])} | "
            f"{_number(stats['min'], 4)} | {_number(stats['p10'], 4)} | "
            f"{_number(stats['median'], 4)} | {_number(stats['p90'], 4)} | "
            f"{_number(stats['max'], 4)} | "
            f"{stratum['outside_backbone_test_range_cells']:,} |"
        )
    lines.extend(
        [
            "",
        ]
    )

    lines.extend(
        [
            "### Control total source",
            "",
            "| source | cells | area (ha) |",
            "|---|---:|---:|",
        ]
    )
    source_counts = primary["control_total_source"]["cells_by_control_total_source"]
    source_area = primary["control_total_source"]["area_ha_by_source"]
    for source in sorted(source_counts):
        lines.append(
            f"| `{source}` | {source_counts[source]:,} | "
            f"{_ha(source_area.get(source))} |"
        )
    lines.extend(
        [
            "",
            "### Composition source",
            "",
            "| source | cells | area (ha) |",
            "|---|---:|---:|",
        ]
    )
    composition_counts = primary["composition_source"]["cells_by_composition_source"]
    composition_area = primary["composition_source"]["area_ha_by_composition_source"]
    for source in sorted(composition_counts):
        lines.append(
            f"| `{source}` | {composition_counts[source]:,} | "
            f"{_ha(composition_area.get(source))} |"
        )

    lines.extend(
        [
            "",
            "### Tile-fallback resolution",
            "",
            ("A cell with no ecodistrict takes the tile control curve as its "
            "composition. The class is resolved against the tile front-end "
            "publication for that tile: exact species, then the published part "
            "of a composite split, then the tile group label, then the tile "
            "group model published under another species label."),
            "",
            "| resolution | area (ha) |",
            "|---|---:|",
        ]
    )
    for label, value in sorted(
        area.get("tile_fallback_area_ha_by_resolution", {}).items()
    ):
        lines.append(f"| `{label}` | {_ha(value)} |")
    lines.extend(
        [
            "",
            (f"Unresolved tile-fallback area: "
            f"{_ha(area['unresolved_tile_fallback_area_ha'])} ha."),
            "",
            "### Secondary grain",
            "",
            ("| grain | control cells | reconciled | missing | factor p10 | "
            "factor median | factor p90 | factor min | factor max |"),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for grain, block in summary["reconciliation"].items():
        stats = block["factors"]["factor_distribution"]
        lines.append(
            f"| `{grain}` | {block['factors']['control_cells']:,} | "
            f"{block['factors']['reconciled_cells']:,} | "
            f"{block['factors']['control_total_missing_cells']:,} | "
            f"{_number(stats['p10'], 4)} | {_number(stats['median'], 4)} | "
            f"{_number(stats['p90'], 4)} | {_number(stats['min'], 4)} | "
            f"{_number(stats['max'], 4)} |"
        )
    lines.extend(
        [
            "",
            f"The diagnostic volumes use the `{primary_grain}` grain.",
            "",
            "## 4. Residuals after applying the factor",
            "",
            ("Relative residual is "
            "`(control_factor * composed(age) - control(age)) / control(age)`. "
            "Age 100 is the reconciliation point and is zero by construction."),
            "",
            "| age | n | min | p10 | median | p90 | max | mean |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for age in residuals["ages"]:
        lines.append(
            _distribution_row(
                str(age),
                residuals["relative_residual_by_age"][str(age)],
                digits=6,
            )
        )
    lines.extend(
        [
            "",
            _distribution_row(
                "relative RMSE 50/150",
                residuals["relative_rmse_50_150"],
                digits=6,
            ),
            "",
        ]
    )
    for name, stats in residuals[
        "relative_rmse_50_150_by_composition_level"
    ].items():
        lines.append(
            _distribution_row(f"relative RMSE 50/150 `{name}`", stats, digits=6)
        )
    lines.extend(
        [
            "",
            "## 5. Diagnostic WS4 estate volumes",
            "",
            ("Volume is the standing stock at the cell's own age: "
            "`area_ha x control_factor x composed(age)`, area-weighted across "
            "the SCANFI species shares of the cell. No AAC, no annualization, "
            "no THLB filter, and no operability filter is applied."),
            "",
            ("**No national supply total is published.** G1 (national AAC and "
            "annualization) and G2 (THLB and operability) are undecided in "
            "`planning/national-rsyc-backbone.md`; until both are decided the "
            "national aggregate is a diagnostic standing-stock figure only, "
            "carrying `national_claim = false`, `policy_grade = false`, "
            "`sensitivity_only = true`, and `supply_total_published = false`."),
            "",
            ("The `row emitted` column below means **a diagnostic row was "
            "emitted for this unit** because every hectare of it carries a "
            "control curve. It does **not** mean a supply total is published; "
            "`supply_total_published` stays `false` on every row."),
            "",
            ("| level | unit | area (ha) | cells | diagnostic volume (m3) | "
            "m3/ha | row emitted | missing-control area (ha) | tile-fallback "
            "area (ha) |"),
            "|---|---|---:|---:|---:|---:|---|---:|---:|",
        ]
    )
    for row in estate["national"]:
        lines.append(_estate_row(row))
    lines.extend(
        [
            "",
            "### By province",
            "",
            ("| level | unit | area (ha) | cells | diagnostic volume (m3) | "
            "m3/ha | row emitted | missing-control area (ha) | tile-fallback "
            "area (ha) |"),
            "|---|---|---:|---:|---:|---:|---|---:|---:|",
        ]
    )
    for row in estate["by_province"]:
        lines.append(_estate_row(row))

    lines.extend(
        [
            "",
            "## 6. Validation",
            "",
            _check_rows(summary["validation"]["checks"]),
            "",
            f"Validation passed: **{summary['validation']['passed']}**.",
            "",
            "## 7. Caveats",
            "",
            ("- Species shares are crown-closure composition normalised inside "
            "each 990 m block; they are not plot-based species inventories."),
            ("- RSYC curves are alternatives, not additive components; a cell's "
            "volume is the area-weighted expectation across its species shares, "
            "not a within-stand decomposition."),
            ("- The control scalar is a reconciliation constraint, not an "
            "observation; it never upgrades a group or fallback curve to a "
            "control tier."),
            ("- `benchmark_status = not_benchmarked`: no provincial benchmark "
            "has been applied to this layer."),
            ("- The tile-fallback composition is the tile control curve itself, "
            "so those cells reconcile exactly and are flagged rather than "
            "hidden."),
            ("- The composition pattern divides by the raw control curve of the "
            "selected control model; an age where that curve is not positive "
            "uses the documented floor and sets `pattern_floor_applied`. No "
            "pattern is ever non-finite and no factor is ever clipped."),
            ("- Ages above the RSYC operational range are evaluated at the bound "
            "and flagged; no curve is extrapolated."),
            ("- `uncovered_area_ha` and `missing_control_area_ha` are zero on "
            "this build; a future input that leaves a class without any tile "
            "curve would be flagged `control_total_missing` and would suppress "
            "the affected tile total."),
            "",
            "## 8. Outputs",
            "",
        ]
    )
    for name, path in summary.get("outputs", {}).items():
        lines.append(f"- `{path}` ({name})")
    lines.extend(
        [
            "",
            (
                "The three emitted tables carry `model_estimate = true`, "
                "`sensitivity_only = true`, `national_claim = false`, "
                "`policy_grade = false` and `supply_total_published = false`: "
                "`factors.csv`, `estate_blocks.parquet` and "
                "`estate_summary.csv`. The remaining outputs are `summary.json` "
                "and this report, which carry the label in prose."
            ),
            "",
            f"Runtime: {summary['runtime_seconds']:.1f} s.",
            "",
        ]
    )
    return "\n".join(lines)


def _estate_row(row: dict[str, Any]) -> str:
    return (
        f"| {row['level']} | {row['unit_id']} | {_ha(row['area_ha'])} | "
        f"{row['cell_count']:,} | {_ha(row['diagnostic_volume_m3'])} | "
        f"{_number(row['volume_m3_per_ha'], 2)} | "
        f"{row['row_emitted']} | "
        f"{_ha(row['missing_control_area_ha'])} | "
        f"{_ha(row['tile_fallback_area_ha'])} |"
    )
