"""Markdown report for the national tile x species control reconciliation."""

from __future__ import annotations

from typing import Any


def _num(value: Any, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{digits}f}"


def _ha(value: Any) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):,.0f}"


def _ha_detail(value: Any) -> str:
    """Format an area with enough precision to keep small cells visible."""
    if value is None:
        return "n/a"
    number = float(value)
    if abs(number) < 1.0:
        return f"{number:,.4f}"
    if abs(number) < 1000.0:
        return f"{number:,.2f}"
    return f"{number:,.0f}"


def _distribution_table(rows: list[tuple[str, dict[str, Any]]]) -> str:
    lines = [
        "| Series | n | min | p10 | median | p90 | max |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for label, stats in rows:
        lines.append(
            f"| {label} | {stats['n']} | {_num(stats['min'])} | "
            f"{_num(stats['p10'])} | {_num(stats['median'])} | "
            f"{_num(stats['p90'])} | {_num(stats['max'])} |"
        )
    return "\n".join(lines)


def _group_table(
    groups: dict[str, dict[str, Any]], key_label: str, count_label: str
) -> str:
    lines = [
        f"| {key_label} | {count_label} | Area (ha) |",
        "|---|---:|---:|",
    ]
    for name, values in groups.items():
        count = values.get("cells", values.get("records"))
        lines.append(f"| {name} | {count} | {_ha(values['area_ha'])} |")
    return "\n".join(lines)


def _cell_table(cells: list[dict[str, Any]]) -> str:
    lines = [
        (
            "| Cell | Species | Area (ha) | Factor | Flag | Control source | "
            "Evidence tier | Control area share |"
        ),
        "|---|---|---:|---:|---|---|---|---:|",
    ]
    for cell in cells:
        lines.append(
            f"| `{cell['cell_id']}` | `{cell['species']}` | "
            f"{_ha_detail(cell['area_ha'])} | {_num(cell['control_factor'])} | "
            f"{cell['factor_flag']} | {cell['control_total_source']} | "
            f"{cell['control_evidence_tier']} | {_num(cell['control_area_share'], 3)} |"
        )
    return "\n".join(lines)


def _unallocated_table(rows: list[dict[str, Any]]) -> str:
    units: dict[str, dict[str, Any]] = {}
    for row in rows:
        unit = units.setdefault(
            row["unit_id"],
            {
                "ecodistrict_id": row["ecodistrict_id"],
                "province": row["province"],
                "species": 0,
                "area_ha": 0.0,
            },
        )
        unit["species"] += 1
        unit["area_ha"] += float(row["area_ha"])
    lines = [
        "| Unit | Ecodistrict | Province | Species rows | Area (ha) |",
        "|---|---:|---|---:|---:|",
    ]
    for unit_id, unit in sorted(units.items()):
        lines.append(
            f"| `{unit_id}` | {unit['ecodistrict_id']} | {unit['province']} | "
            f"{unit['species']} | {_ha_detail(unit['area_ha'])} |"
        )
    return "\n".join(lines)


def render_report(summary: dict[str, Any]) -> str:
    """Render the reconciliation report from a build summary."""
    counts = summary["counts"]
    area = summary["area"]
    control = summary["control"]
    factors = summary["factors"]
    residuals = summary["residuals"]
    composition = summary["composition"]
    verification = summary["verification"]
    sensitivity = summary["grain_sensitivity"]
    cross_check = summary["cross_check"]
    method = summary["method"]
    low, high = factors["backbone_test_range"]

    inputs_lines = [
        "| Input | Path | SHA-256 | Bytes |",
        "|---|---|---|---:|",
    ]
    for name, record in summary["inputs"].items():
        inputs_lines.append(
            f"| {name} | `{record['path']}` | `{record['sha256'][:16]}` | "
            f"{record['bytes']:,} |"
        )

    band_lines = ["| Band | Cells |", "|---|---:|"]
    for band, count in factors["bands"].items():
        band_lines.append(f"| {band} | {count} |")

    check_lines = ["| Check | Passed | Detail |", "|---|---|---|"]
    for check in verification["checks"]:
        check_lines.append(
            f"| {check['check']} | {check['passed']} | `{check['detail']}` |"
        )

    residual_rows = [
        (f"residual_{age} (relative)", stats["relative"])
        for age, stats in residuals["by_age"].items()
    ]
    residual_rows += [
        (f"abs(residual_{age}) (relative)", stats["absolute_relative"])
        for age, stats in residuals["by_age"].items()
    ]
    residual_rows.append(("residual RMSE over ages 50 and 150", residuals["rmse_50_150"]))

    output_lines = [f"- `{path}`" for path in summary["outputs_display"]]

    cross_check_section = (
        "The production library was not supplied, so the allocation is checked "
        "against the area frame only."
    )
    if cross_check["status"] == "compared":
        cross_check_section = "\n".join(
            [
                f"- Library: `{cross_check['production_library_path']}`",
                (
                    "- Province-intersection cells compared: "
                    f"**{cross_check['province_intersection_cells_compared']}**"
                ),
                (
                    "- Maximum absolute area difference: "
                    f"**{cross_check['max_abs_area_difference_ha']:.6f} ha**"
                ),
                (
                    "- Province-intersection library cells absent from this "
                    "allocation: "
                    f"**{cross_check['province_intersection_cells_absent_from_allocation']}**"
                ),
                (
                    "- Mixed-basis library cells excluded from the comparison: "
                    f"**{cross_check['mixed_basis_cells_excluded']}**"
                ),
                (
                    "- Library `no_province_intersection_area_ha` total: "
                    f"**{_ha(cross_check['library_no_province_intersection_area_ha'])} ha**; "
                    "unallocated area here: "
                    f"**{_ha(cross_check['unallocated_area_ha'])} ha**; match: "
                    f"**{cross_check['unallocated_matches_library_no_province_intersection']}**"
                ),
                f"- {cross_check['note']}",
            ]
        )

    return f"""# National RSYC tile x species control reconciliation v1

Generated {summary['generated_utc']}.

## Scope and status

**This is the area-frame control reconciliation. The block frame will refine
the area weights, not the method.** It records one control-total scalar per
control cell so the area-weighted ecodistrict composition total matches the
published tile control at age 100. It publishes no supply number, changes no
WS4 or chain artifact, and modifies neither the tile front-end dataset nor the
ecodistrict composition dataset.

- Control cells: **{counts['cells']}** at grain `{summary['cell_grain']}`
  (**{counts['cells_with_control']}** with a control,
  **{counts['control_total_missing']}** flagged `control_total_missing`).
- Allocation records: **{counts['allocation_records']}** over
  **{counts['tiles']}** tiles, **{counts['species']}** species, and
  **{counts['composition_keys_used']}** composition keys.
- The scalar is a reconciliation constraint, not an observation. It does not
  upgrade an `rsyc_group` or `rsyc_fallback` curve to `rsyc_tile_control`.
- No factor is clipped, tuned, or refitted.

## Method (backbone 2.3)

- Allocation: {method['allocation']}.
- Composition total at age {method['control_age']}: {method['composition_total']}.
- Control curve: the published tile front-end chosen curve for the cell,
  selected by the ladder {' -> '.join(method['control_ladder'])}.
- Within a ladder level: {method['control_selection_within_level']}.
- `control_factor = {method['control_factor']}`.
- Residual: `{method['residual']}`.
- Backbone reference range from the 2026-11-18 tile disaggregation test:
  **{low}-{high}** (p10 0.84, median 1.00, p90 1.08). It is a reporting
  reference only.

## Inputs

{chr(10).join(inputs_lines)}

## Cell grain and counts

| Quantity | Value |
|---|---:|
| Area-frame cells | {counts['area_frame_cells']} |
| Overlay rows | {counts['overlay_rows']} |
| Overlay units with no area-frame row | {counts['overlay_units_without_area_frame']} |
| Allocation records | {counts['allocation_records']} |
| Control cells | {counts['cells']} |
| Cells with a control | {counts['cells_with_control']} |
| `control_total_missing` | {counts['control_total_missing']} |
| Published control cells with no allocated area | {counts['control_cells_without_allocated_area']} |
| Tiles | {counts['tiles']} |
| Species | {counts['species']} |
| Composition keys used | {counts['composition_keys_used']} |
| Composition ecodistricts used | {counts['composition_ecodistricts_used']} |

## Area allocation and conservation

| Quantity | Value |
|---|---:|
| Source area frame | {_ha(area['source_area_ha'])} ha |
| Allocated to tiles | {_ha(area['allocated_area_ha'])} ha |
| Unallocated | {_ha(area['unallocated_area_ha'])} ha ({area['unallocated_share_of_source'] * 100:.4f}%) |
| Source cells | {area['source_cells']} |
| Source cells allocated | {area['allocated_source_cells']} |
| Source cells unallocated | {area['unallocated_source_cells']} |
| Unallocated ecodistrict x province units | {area['unallocated_units']} |
| Maximum per-cell residual | {area['max_cell_residual_ha']:.6f} ha |
| Total residual | {area['total_residual_ha']:.6f} ha |
| Conserved | {area['conserved']} |

Unallocated area is source area whose ecodistrict x province unit has no row in
the province overlay. No fraction is invented for it. The per-species rows are
in `summary.json` under `area.unallocated`.

{_unallocated_table(area['unallocated'])}

## Control selection

{_group_table(control['by_control_total_source'], 'Control total source', 'Cells')}

{_group_table(control['by_evidence_tier'], 'Control evidence tier', 'Cells')}

{_group_table(control['by_status'], 'Control status', 'Cells')}

{_group_table(control['by_species_kind'], 'Control species kind', 'Cells')}

- Control cells whose published curve does not pass every front-end hard check:
  **{control['control_checks_not_all_pass']['cells']}** cells
  (**{_ha(control['control_checks_not_all_pass']['area_ha'])} ha**). They are
  retained and flagged, never dropped.
- Control cells with more than one candidate control curve at the selected
  level: **{control['multi_candidate_cells']}** cells
  (**{_ha(control['multi_candidate_area_ha'])} ha**).
- Cells whose selected control province carries less than half the cell area:
  **{control['cells_with_control_area_share_below_half']}**.

{_distribution_table([
    ('control candidate ratio at age 100 (multi-candidate cells)', control['candidate_ratio_100']),
    ('control province share of cell area', control['control_area_share']),
])}

## Control factors

{_distribution_table([('control_factor', factors['distribution'])])}

| Quantity | Value |
|---|---:|
| Outside the backbone test range {low}-{high} | {factors['outside_backbone_test_range']} cells ({factors['outside_backbone_test_range_share'] * 100:.1f}%) |
| Area in cells outside the range | {_ha(factors['outside_backbone_test_range_area_ha'])} ha ({factors['outside_backbone_test_range_area_share'] * 100:.1f}%) |
| Backbone test p10 / median / p90 | 0.84 / 1.00 / 1.08 |
| Achieved p10 / median / p90 | {_num(factors['distribution']['p10'])} / {_num(factors['distribution']['median'])} / {_num(factors['distribution']['p90'])} |

{chr(10).join(band_lines)}

The achieved distribution is wider than the 2026-11-18 design test. Both
published layers are independently front-ended constructions with their own
`p`, `s`, `J`, and CMAI-age target, so their age-100 levels are not expected to
agree a priori. The scalar is reported as found and is not clipped or tuned.

### Lowest factors

{_cell_table(factors['lowest'])}

### Highest factors

{_cell_table(factors['highest'])}

## Age-wise residuals

{_distribution_table(residual_rows)}

- Maximum absolute residual at the control age {method['control_age']}:
  **{residuals['max_abs_residual_at_control_age']:.3e}** (zero by construction).

## Composition evidence

{_group_table(composition['by_selected_level'], 'Composition selected level', 'Records')}

{_group_table(composition['by_status'], 'Composition status', 'Records')}

{_group_table(composition['by_backbone_tier'], 'Composition backbone tier', 'Records')}

- Composition records that borrowed a coarser ecological level:
  **{composition['fallback_records']}**
  (**{_ha(composition['fallback_area_ha'])} ha**).
- Composition records labelled `cmai_target_unreachable`:
  **{composition['unreachable_records']}**
  (**{_ha(composition['unreachable_area_ha'])} ha**). They are retained; the
  composition layer reports that every retained curve passes all four hard
  checks.

## Grain sensitivity

The same method and inputs at grain `{sensitivity['grain']}` give
**{sensitivity['cells']}** cells
(**{sensitivity['cells_with_control']}** with a control,
**{sensitivity['control_total_missing']}** `control_total_missing`).

{_distribution_table([
    (f"control_factor at grain {sensitivity['grain']}", sensitivity['factors']),
    (f"residual RMSE over ages 50 and 150 at grain {sensitivity['grain']}", sensitivity['residual_rmse_50_150']),
])}

- Cells outside the backbone test range at that grain:
  **{sensitivity['outside_backbone_test_range']}**.
- {sensitivity['note']}

## Production-library cross-check

{cross_check_section}

## Verification

- Verification gate: **{verification['passed']}**.

{chr(10).join(check_lines)}

## Outputs

{chr(10).join(output_lines)}

## Runtime

- Build runtime: **{summary['runtime_seconds']} s**.
"""
