"""Markdown report for the national ecodistrict composition front end."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ..rsyc_front_end.front_end import P_MAX, P_MIN
from .resolve import ECOLOGICAL_LEVELS, PRIMARY_TARGET_SOURCE


def _fmt(value: Any, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{digits}f}"


def _ha(value: Any) -> str:
    return f"{float(value):,.0f}"


def _counts_table(summary: dict[str, Any], key: str, label: str) -> str:
    lines = [
        f"| {label} | Keys | Built | Unreachable | Failed |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, counts in summary[key].items():
        lines.append(
            f"| {name} | {counts['attempted']} | {counts['built']} | "
            f"{counts['unreachable']} | {counts['failed']} |"
        )
    total = summary["counts"]
    lines.append(
        f"| **Total** | **{total['attempted']}** | **{total['built']}** | "
        f"**{total['unreachable']}** | **{total['failed']}** |"
    )
    return "\n".join(lines)


def _level_table(summary: dict[str, Any]) -> str:
    lines = [
        "| Selected level | Keys | Area (ha) | Built | Unreachable | Failed |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    levels = summary["models"]["by_selected_level"]
    areas = summary["models"]["area_ha_by_selected_level"]
    for level in (*ECOLOGICAL_LEVELS, "unresolved"):
        counts = levels.get(level)
        if counts is None:
            continue
        lines.append(
            f"| {level} | {counts['attempted']} | {_ha(areas.get(level, 0.0))} | "
            f"{counts['built']} | {counts['unreachable']} | {counts['failed']} |"
        )
    total = summary["counts"]
    lines.append(
        f"| **Total** | **{total['attempted']}** | "
        f"**{_ha(summary['keys']['total_area_ha'])}** | **{total['built']}** | "
        f"**{total['unreachable']}** | **{total['failed']}** |"
    )
    return "\n".join(lines)


def _fallback_table(summary: dict[str, Any]) -> str:
    rows = summary["models"]["by_level_and_source"]
    if not rows:
        return "_No resolved keys._"
    lines = [
        "| Selected level | Source kind | Source species | Keys | Area (ha) |",
        "|---|---|---|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['selected_level']} | {row['source_kind']} | "
            f"`{row['source_species']}` | {row['keys']} | {_ha(row['area_ha'])} |"
        )
    return "\n".join(lines)


def _tier_table(summary: dict[str, Any]) -> str:
    lines = ["| Evidence tier | Keys | Area (ha) |", "|---|---:|---:|"]
    tiers = summary["models"]["by_evidence_tier"]
    areas = summary["models"]["area_ha_by_evidence_tier"]
    for tier, counts in tiers.items():
        lines.append(f"| `{tier}` | {counts['attempted']} | {_ha(areas.get(tier, 0.0))} |")
    return "\n".join(lines)


def _target_source_table(summary: dict[str, Any]) -> str:
    lines = ["| Target source | Keys |", "|---|---:|"]
    for source, count in summary["target_sources"].items():
        lines.append(f"| `{source}` | {count} |")
    return "\n".join(lines)


def _target_distribution_table(summary: dict[str, Any]) -> str:
    lines = [
        "| Target source | n | min (y) | p10 (y) | median (y) | p90 (y) | max (y) | Distinct ages |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for source, distribution in summary["target_distribution_by_source"].items():
        if not distribution:
            continue
        values = np.asarray(
            [float(age) for age, count in distribution.items() for _ in range(count)],
            dtype=float,
        )
        lines.append(
            f"| `{source}` | {values.size} | {values.min():g} | "
            f"{np.quantile(values, 0.10):g} | {np.median(values):g} | "
            f"{np.quantile(values, 0.90):g} | {values.max():g} | "
            f"{len(distribution)} |"
        )
    return "\n".join(lines)


def _error_table(summary: dict[str, Any]) -> str:
    lines = [
        "| Metric | All retained | Built | Unreachable |",
        "|---|---:|---:|---:|",
    ]
    labels = {
        "n": "n",
        "min": "min (y)",
        "p10": "p10 (y)",
        "median": "median (y)",
        "p90": "p90 (y)",
        "max": "max (y)",
        "exact": "exact (|e| = 0)",
        "within_1": "within +/-1 y",
        "within_5": "within +/-5 y",
        "within_10": "within +/-10 y",
        "within_20": "within +/-20 y",
    }
    error = summary["target_error"]
    for key, label in labels.items():
        cells = [
            error["all_retained"][key],
            error["built"][key],
            error["unreachable"][key],
        ]
        if key == "n" or key.startswith("within") or key == "exact":
            formatted = [f"{int(value)}" for value in cells]
        else:
            formatted = [_fmt(value) for value in cells]
        lines.append(f"| {label} | " + " | ".join(formatted) + " |")
    return "\n".join(lines)


def _worst_gap_table(summary: dict[str, Any]) -> str:
    rows = summary["worst_gaps"]
    if not rows:
        return "_No retained curves._"
    if all(abs(float(row["error_years"])) <= 1e-9 for row in rows):
        return (
            f"_All {summary['target_error']['all_retained']['n']} retained curves "
            "reached their target CMAI age exactly; there is no non-zero gap._"
        )
    lines = [
        "| Cell | Province | Species | Group | Status | Target (y) | Chosen (y) | Error (y) |",
        "|---|---|---|---|---|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| `{row['cell_key']}` | {row['province']} | {row['target_species']} | "
            f"{row['species_group']} | {row['status']} | "
            f"{_fmt(row['target_cmai_age_years'])} | {row['chosen_cmai_age_years']} | "
            f"{_fmt(row['error_years'])} |"
        )
    return "\n".join(lines)


def _unreachable_summary_table(summary: dict[str, Any]) -> str:
    rows = summary["unreachable"]
    if not rows:
        return "_No unreachable keys._"
    buckets: dict[tuple[str, float, float], int] = {}
    for row in rows:
        key = (
            str(row["target_species"]),
            float(row["target_cmai_age_years"]),
            float(row["target_gap_years"] or 0.0),
        )
        buckets[key] = buckets.get(key, 0) + 1
    lines = [
        "| Species | Target (y) | Gap (y) | Keys |",
        "|---|---:|---:|---:|",
    ]
    for (species, target, gap), count in sorted(buckets.items()):
        lines.append(f"| {species} | {_fmt(target)} | {_fmt(gap)} | {count} |")
    return "\n".join(lines)


def _exceptions_table(summary: dict[str, Any], limit: int = 25) -> str:
    unreachable = summary["unreachable"]
    failed = summary["failed"]
    target_fallbacks = summary["target_fallbacks"]
    if not unreachable and not failed and not target_fallbacks:
        return "_No unreachable, failed, or target-fallback rows._"
    lines = [
        "| Cell | Province | Species | Case | Target (y) | Chosen/nearest (y) | Gap (y) | Detail |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    shown = 0
    for row in unreachable:
        if shown >= limit:
            break
        lines.append(
            f"| `{row['cell_key']}` | {row['province']} | {row['target_species']} | "
            f"unreachable | {_fmt(row['target_cmai_age_years'])} | "
            f"{row['nearest_achievable_cmai_age']} | "
            f"{_fmt(row['target_gap_years'])} | target not reached |"
        )
        shown += 1
    for row in failed:
        lines.append(
            f"| `{row['cell_key']}` | {row['province']} | {row['target_species']} | "
            f"failed | n/a | n/a | n/a | {'; '.join(row['reasons'])} |"
        )
    for row in target_fallbacks:
        lines.append(
            f"| `{row['cell_key']}` |  |  | target fallback | "
            f"{_fmt(row['target_cmai_age_years'])} | n/a | n/a | "
            f"`{row['target_source']}` |"
        )
    hidden = len(unreachable) - shown
    if hidden > 0:
        lines.append(
            f"| _{hidden} more unreachable keys_ |  |  |  |  |  |  | "
            "full list in `summary.json` (`unreachable`) and `curve_metadata.csv` |"
        )
    return "\n".join(lines)


def _hard_check_table(summary: dict[str, Any]) -> str:
    failures = summary["checks"]["hard_check_failures"]
    if not failures:
        return "_Every retained curve passes all four hard checks._"
    lines = [
        "| Cell | Status | Inflections | C2 gap | Reasons |",
        "|---|---|---:|---:|---|",
    ]
    for row in failures[:50]:
        lines.append(
            f"| `{row['cell_key']}` | {row['status']} | {row['inflections']} | "
            f"{_fmt(row['c2_gap_at_J'], 6)} | {', '.join(row['reasons'])} |"
        )
    if len(failures) > 50:
        lines.append(f"| _... {len(failures) - 50} more_ |  |  |  |  |")
    return "\n".join(lines)


def build_report(
    summary: dict[str, Any], output_dir: Path, durable_report_path: Path | None
) -> str:
    """Render the ecodistrict composition report."""
    counts = summary["counts"]
    keys = summary["keys"]
    models = summary["models"]
    checks = summary["checks"]
    residual = summary["ecoprovince_frame_check"]
    verification = summary["verification"]
    durable_line = (
        f"- `{durable_report_path}`: this durable report."
        if durable_report_path is not None
        else "- Durable report not written for this limited run."
    )
    return f"""# National RSYC ecodistrict composition front end v1

Generated {summary['generated_utc']}.

## Scope and status

**This layer is composition and curve-shape evidence only. It is not an
absolute control, it does not replace the tile production layer, and it must
not be used as a provincial or national volume control.** It answers "what
front-ended curve shape does the published RSYC ecological hierarchy give for
each ecodistrict x species cell the SCANFI area frame needs", and nothing more.

- Needed keys from the SCANFI ecodistrict area frame: **{keys['positive_area_rows']}**
  cells (**{keys['records_written']}** records written), covering
  **{keys['distinct_ecodistricts']}** ecodistricts, **{keys['distinct_units']}**
  ecodistrict x province units, and **{_ha(keys['total_area_ha'])} ha**.
- Distinct curve identities (`ecodistrict_id x species`):
  **{keys['distinct_curve_keys']}**. The published RSYC ecodistrict models and the
  tile-prior target carry no province dimension, so each identity is built once
  and every province-split area cell still receives its own record.
- Built **{counts['built']}** records; **{counts['unreachable']}** are labelled
  `cmai_target_unreachable`; **{counts['failed']}** failed.
- No block geometry, stand type, or age class is used or invented. This layer is
  independent of the SCANFI block frame.

## Keys needed by the area frame

Keys come from `national_area_weights_ecodistrict.csv` (level `ecodistrict`,
one row per `unit_id x rsyc_species`), not from the RSYC catalogue.

- Source rows: **{keys['source_rows']}**; positive-area rows:
  **{keys['positive_area_rows']}**; zero-area rows excluded:
  **{keys['zero_area_rows_excluded']}** (**{_ha(keys['zero_area_ha_excluded'])} ha**).
- The ecoprovince control frame `national_area_weights.csv`
  (**{residual['ecoprovince_cells']}** ecoprovince x species cells) adds
  **{residual['positive_residual_cells']}** residual cells above the
  {residual['tolerance_ha']:g} ha tolerance; maximum absolute residual
  **{residual['max_abs_residual_ha']:.3e} ha**. No ecoprovince-only key is needed,
  so this layer builds ecodistrict keys only.

## Model resolution

The ladder is `{' -> '.join(ECOLOGICAL_LEVELS)}`, taken from the published RSYC
backbone (`workflows/national/assortments/rsyc_backbone.py`) with the tile level
removed. Exact-species curves are exhausted across those levels before any
model-group curve is considered, and the generic curve is last.
**Tile and tile-region models are never borrowed**; the catalogue holds
**{models['tile_models_in_catalogue_never_used']}** national tile models that this
layer refuses to use. Only published national-scale, publishable volume fits are
read, and the RSYC ecodistrict-438 spelling correction is applied to strata ids.

{_level_table(summary)}

### Evidence tiers

{_tier_table(summary)}

### Selected model by level and source

{_fallback_table(summary)}

- Fallback keys (anything that is not an ecodistrict-level model for the
  target's own label): **{models['fallback_keys']}** keys,
  **{_ha(models['fallback_area_ha'])} ha**.
- Of those, **{models['level_fallback_keys']}** keys
  (**{_ha(models['level_fallback_area_ha'])} ha**) borrowed a coarser ecological
  level, and **{models['label_substitution_keys']}** keys
  (**{_ha(models['label_substitution_area_ha'])} ha**) used a model-group or
  generic label instead of the target's own published label.
- **{models['coarser_own_label_preferred_keys']}** keys
  (**{_ha(models['coarser_own_label_preferred_area_ha'])} ha**) took a coarser
  model for the target's own label; the backbone prefers the exact species over
  the finer level. These are exactly the keys whose `evidence_tier` is
  `hierarchy_fallback_own_label`, which is the **safe reversal predicate** for
  this layer: `{models['reversal_predicate']}`.
- `ecodistrict_substitute` is populated **only** for those keys, and only when
  an ecodistrict-level group or generic model actually existed and was passed
  over: **{models['ecodistrict_substitute_keys']}** keys
  (**{_ha(models['ecodistrict_substitute_area_ha'])} ha**). It carries the
  passed-over model's `model_id` and label
  (`ecodistrict_substitute_model_id` / `ecodistrict_substitute_label` in
  `curve_metadata.csv`). For every other key, including direct ecodistrict keys
  and ecodistrict label substitutions, the field is empty.
- Keys with no model at any level: **{len(models['unresolved_keys'])}**.

`fallback_steps` uses the RSYC backbone encoding: `0-3` for an exact-species
model at ecodistrict/ecoregion/ecoprovince/ecozone, `5-8` for a model-group
model, and `10-13` for a generic model. `level_steps` is the plain number of
hierarchy levels walked from ecodistrict (`0-3`). Both are recorded per key. A
group target resolved at ecodistrict level is direct evidence even though the
backbone encodes every group model as depth `5+`; the fallback classification
itself is carried by `evidence_tier` and `model_fallback_reason`.

## Target construction

1. `{PRIMARY_TARGET_SOURCE}`: median of the tile front-end
   `target_cmai_age_years` for the same **species group x ecozone** cell.
2. `fallback_species_group_ecozone_tile_prior_median`: median of the tile
   front-end `cmai_age_transformed` prior for the same cell.
3. `fallback_species_group_median`: median of the tile front-end targets for the
   species group.
4. `fallback_national_median`: median of all tile front-end targets.

Every rejected candidate is recorded with its reason (`pool_empty`,
`outside_20_200`, `excluded_age_2_20_24`, `non_finite`). No provincial target is
invented, and no target is taken from the RSYC catalogue.

### Target sources

{_target_source_table(summary)}

### Target distribution by source

{_target_distribution_table(summary)}

The prior pool is the published tile front-end dataset
(**{summary['target_source_pool']['tile_front_end_cells']}** cells; source mix
{summary['target_source_pool']['tile_target_sources']}). It is tile-level
evidence reused as an ecodistrict prior, not an ecodistrict observation.

## Front-end construction

`S(t)=6t^5-15t^4+10t^3` and `g(a)=1-(1-s)(1-S((a/J)^p))` for `a<J`, with
`g(a)=1` at and after `J`; `chosen(a)=g(a)*raw(a)`. `J_base=argmax(raw)+1`;
candidate `J` values are `J_base` plus the 10-year grid from the first multiple
of 10 at or above `J_base` through 200. `p` is searched over
{P_MIN:.2f}-{P_MAX:.2f} and `s` over 0.00-0.95 with the accepted coarse/fine
search. The front math is the shared `workflows/national/rsyc_front_end`
implementation; it is not reimplemented here.

Hard checks are raw backend exact at/after `J`, C2 at `J`, total inflections 2-3
(Gaussian sigma = 5 years), and a chosen CMAI age that is not 2, 20, or 24.
Selection minimises `|chosen CMAI age - target|`; ties break on fewer
inflections, lower maximum annual `|second difference|`, and lower mature delta.
No curve is forced when the target is unreachable.

## Counts by province

{_counts_table(summary, 'by_province', 'Province')}

## Counts by species group

{_counts_table(summary, 'by_species_group', 'Species group')}

## CMAI target error

Error is `chosen CMAI age - target CMAI age` in years. A non-integer median
target (an even-sized tile cell) cannot be attained exactly by an integer CMAI
age, so those keys are labelled `cmai_target_unreachable` rather than forced.

{_error_table(summary)}

### Worst target gaps

{_worst_gap_table(summary)}

## Exceptions and labelled cases

### Unreachable keys by target and gap

{_unreachable_summary_table(summary)}

{_exceptions_table(summary)}

## Hard-check failures

{_hard_check_table(summary)}

## Verification

- Verification gate: **{verification['passed']}**
  (failures: **{len(verification['failures'])}**). Unresolved keys or retained
  hard-check failures make the CLI exit non-zero unless `--allow-failures` is
  passed; the artifacts are still written either way.
- Every needed key has a resolved model: **{verification['every_needed_key_has_a_model']}**.
- Every needed key has a target: **{verification['every_needed_key_has_a_target']}**.
- Status sum matches the record count: **{verification['status_sum_matches_records']}**.
- Retained curves passing all hard checks:
  **{checks['retained_all_pass']} / {checks['retained_curves']}**.
- Raw backend exact at/after `J`: **{checks['raw_backend_exact']} / {checks['retained_curves']}**.
- C2 join at `J`: **{checks['c2_pass']} / {checks['retained_curves']}**.
- Total inflections 2-3: **{checks['inflection_pass']} / {checks['retained_curves']}**.
- Chosen CMAI age allowed (not 2/20/24):
  **{checks['age_allowed']} / {checks['retained_curves']}**.
- Model fallback keys: **{models['fallback_keys']}**.
- Target fallback keys: **{len(summary['target_fallbacks'])}**.
- Unreachable keys: **{counts['unreachable']}**.
- Failed keys: **{counts['failed']}**.
- No silent drops: unresolved, unreachable, and failed keys are listed above.

## Outputs

- `{output_dir / 'curves.json'}`: per-key raw/chosen 200-point arrays, source,
  target, front parameters, metrics, checks, and status.
- `{output_dir / 'curve_metadata.csv'}`: one row per needed key.
- `{output_dir / 'summary.json'}`: counts, level/tier tables, target errors,
  exceptions, verification flags, and the SHA-256 and byte size of every input.
- `{output_dir / 'REPORT.md'}`: this provisional report.
{durable_line}

## Runtime

- Build runtime: **{summary['runtime_s']:.1f} s ({summary['runtime_s'] / 60.0:.1f} min)**
  with **{summary['jobs']}** worker process(es). The front math is a pure function
  of the resolved model and target, so the worker count changes wall-clock time
  only.
"""


def write_report(
    summary: dict[str, Any], output_dir: Path, durable_report_path: Path | None
) -> None:
    """Write the provisional and, when requested, durable reports."""
    report = build_report(summary, output_dir, durable_report_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "REPORT.md").write_text(report)
    if durable_report_path is not None:
        durable_report_path.parent.mkdir(parents=True, exist_ok=True)
        durable_report_path.write_text(report)
