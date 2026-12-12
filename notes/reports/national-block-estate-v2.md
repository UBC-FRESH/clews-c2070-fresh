# National block-frame control reconciliation and WS4 estate v2

Generated 2026-12-12T17:56:41.145573+00:00 by `python -m workflows.national.rsyc_block_estate`.

Artifact `national_rsyc_block_estate_v2`, schema `national-rsyc-block-estate/2`, base commit `db90e680835b9c915f2b61fc584c0a454caa5aa1`.

Evidence label: `model_estimate`. This build is **not** a supply estimate, **not** policy grade, and changes no WS4 dataset, chain input, or published artifact.

## 1. Scope and method

Steps 3 and 4 of the national estate plan, run on the **block frame** (`national_block_frame_v1`) rather than on the area-weight CSV. The block frame supplies the tile, ecodistrict, province, age, and SCANFI species shares of every 990 m cell, so no ecodistrict-to-tile overlay allocation is used; the published overlay is read only as a cross-check.

- Control cell: `tile_species` (tile x species), with `tile_province_species` reported as a secondary diagnostic.
- Control curve: the published tile front-end chosen curve for the cell's species label. The ladder is exact-species label, then the group label published under the same species name, then the group label of the species' own group, then the tile group model published under another species label (recorded as `tile_front_end_group_label_substitution`).
- Composition: **composed on raw curves**, so the front end applies to the control only. `pattern_d(a) = raw_ecodistrict_d(a) / raw_tile_control(a)` and `composed_d(a) = tile_front_control(a) * pattern_d(a)`. `raw_tile_control` is the raw curve of the same model the reconciliation selects as the control, recovered from the tile production library by `model_id`. The ecodistrict curve is never front-ended.
- Composition total: area-weighted mean of the composed curve at age 100 over the block-frame cells of that control cell.
- `control_factor = control_100 / area_weighted_composed_100`; the scalar is recorded, never clipped and never tuned.
- A composition key whose published model sits above the ecodistrict level takes the **raw curve of the tile's broader species-group model** instead of the coarser-geography curve (maintainer decision), and is flagged `composition_source = tile_group_within_tile`. A key whose tile publishes no model for that group keeps its geographic fallback and is flagged `hierarchy_geographic_fallback`.
- A cell with no ecodistrict uses the tile control curve as its composition, carries `composition_source = tile_fallback`, and is never nearest-filled. Its factor is exactly 1 by construction.
- Ages above the RSYC operational range (150 years) are evaluated at the bound and flagged; nothing is extrapolated.

## 2. Counts and areas

| quantity | value |
|---|---:|
| cells | 6,807,192 |
| blocks | 1,984,017 |
| tiles | 384 |
| provinces | 13 |
| ecodistricts | 672 |
| tile control curves | 3,948 |
| ecodistrict composition curves | 6,908 |
| contributions | 33 |
| contribution rows | 38,815,459 |
| block-frame cell area (ha) | 411,250,630.32 |
| block-frame block area (ha) | 411,250,630.32 |
| contribution area (ha) | 411,250,630.33 |
| ecodistrict-composition area (ha) | 380,907,134.46 |
| tile-group substitution area (ha) | 21,951,374.41 |
| hierarchy-fallback area kept (ha) | 0.00 |
| tile-fallback area (ha) | 8,392,121.46 |
| tile-fallback share of area | 2.0406% |
| unresolved tile-fallback area (ha) | 0.00 |
| missing-control area (ha) | 0.00 |

## 3. Control-factor distribution

Backbone 3.4 test reference: range 0.68-1.23, p10 0.84, median 1.00, p90 1.08. Factors are reported exactly as computed; outliers are flagged and never clipped or tuned.

| sample | n | min | p10 | median | p90 | max | mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| control_factor | 2,629 | 0.2245 | 0.8283 | 1.0000 | 1.1453 | 2.6401 | 0.9907 |

| band | cells |
|---|---:|
| below_0.5 | 44 |
| 0.5_to_backbone_low | 48 |
| backbone_test_range | 2,390 |
| backbone_high_to_2.0 | 138 |
| above_2.0 | 9 |

- control cells: 2,640
- reconciled cells: 2,629
- `control_total_missing` cells: 0 (0.00 ha)
- below the backbone test range: 92
- above the backbone test range: 147
- outside the backbone test range: 239
- `pattern_floor_applied` cells: 0 (floor 1e-06 m3/ha)
- factors clipped or tuned: False

**What `reconciliation.factors_not_clipped_or_tuned` proves.** The control value at the reconciliation age, the area-weighted composed value at that age and the factor they imply are recomputed from the raw ecodistrict curves, the tile front-end control curve, the raw control curve and the block-frame cell areas, and compared with the values the reconciliation stored. A stored factor that differs from its recomputed value is evidence that the factor was clipped or tuned after the fact; a stored control or composed value that differs is evidence that the stored frame was edited.

**What it does not prove.** It does not prove that a factor lies inside the backbone test range: 0.68-1.23 is a reporting reference, never a clip, so a factor outside it is reported and flagged rather than corrected, and a factor that happens to equal a bound is only an offence when it also differs from its own recomputed value.

**Construction.** The ecodistrict curve enters as a raw relative pattern and the tile front end supplies the control, so the factor is `raw_tile(100) / area_weighted_mean(raw_ecodistrict_d(100))` and the residual at age `a` is `P(a)/P(100) - 1`, the age trajectory of the area-weighted relative pattern. The scalars are reported exactly as computed; nothing is clipped, tuned, or re-fitted.

**Why the national spread is wider than the backbone test.** The 2026-11-18 test covered 16 tiles with published models and 92 tile x species pairs. Nationally most tiles publish a group model under species labels, and many control cells carry a composition key resolved at ecoregion, ecoprovince, or ecozone level, whose raw curve sits at a different level from the tile control. The strata below separate those two regimes; they are a diagnostic only and never change a factor.

| stratum | cells | area (ha) | min | p10 | median | p90 | max | outside 0.68-1.23 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ecodistrict_level_only` | 1,615 | 359,185,178.87 | 0.2245 | 0.8206 | 0.9805 | 1.1529 | 2.1638 | 122 |
| `has_hierarchy_fallback_key` | 0 | 0.00 | n/a | n/a | n/a | n/a | n/a | 0 |
| `has_tile_group_substitution` | 1,014 | 52,065,106.23 | 0.2770 | 0.8524 | 1.0000 | 1.1326 | 2.6401 | 117 |

### Control total source

| source | cells | area (ha) |
|---|---:|---:|
| `tile_front_end_exact_species` | 2,172 | 297,030,140.18 |
| `tile_front_end_group` | 467 | 114,220,305.15 |
| `tile_front_end_group_label_substitution` | 1 | 185.00 |

### Composition source

| source | cells | area (ha) |
|---|---:|---:|
| `ecodistrict_composition` | 1,254 | 312,774,849.01 |
| `mixed` | 1,035 | 89,424,590.05 |
| `tile_fallback` | 11 | 345.23 |
| `tile_group_within_tile` | 340 | 9,050,846.04 |

### Tile-fallback resolution

A cell with no ecodistrict takes the tile control curve as its composition. The class is resolved against the tile front-end publication for that tile: exact species, then the published part of a composite split, then the tile group label, then the tile group model published under another species label.

| resolution | area (ha) |
|---|---:|
| `exact_species` | 3,954,543.23 |
| `group` | 4,437,393.23 |
| `group_label_substitution` | 185.00 |

Unresolved tile-fallback area: 0.00 ha.

### Secondary grain

| grain | control cells | reconciled | missing | factor p10 | factor median | factor p90 | factor min | factor max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `tile_species` | 2,640 | 2,629 | 0 | 0.8283 | 1.0000 | 1.1453 | 0.2245 | 2.6401 |
| `tile_province_species` | 3,517 | 3,496 | 0 | 0.8150 | 1.0000 | 1.1747 | 0.2245 | 2.9595 |

The diagnostic volumes use the `tile_species` grain.

## 4. Residuals after applying the factor

Relative residual is `(control_factor * composed(age) - control(age)) / control(age)`. Age 100 is the reconciliation point and is zero by construction.

| age | n | min | p10 | median | p90 | max | mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| 50 | 2,629 | -0.120303 | -0.010924 | -0.003935 | 0.007493 | 0.098338 | -0.003830 |
| 100 | 2,629 | -0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | -0.000000 |
| 150 | 2,629 | -0.057325 | -0.011592 | 0.001742 | 0.004589 | 0.082598 | 0.000247 |

| relative RMSE 50/150 | 2,629 | 0.000000 | 0.000000 | 0.005742 | 0.009639 | 0.103188 | 0.007459 |

| relative RMSE 50/150 `ecodistrict_level_only` | 1,615 | 0.002788 | 0.005742 | 0.005742 | 0.009275 | 0.103188 | 0.007896 |
| relative RMSE 50/150 `has_hierarchy_fallback_key` | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| relative RMSE 50/150 `has_tile_group_substitution` | 1,014 | 0.000000 | 0.000000 | 0.000380 | 0.017872 | 0.080488 | 0.006763 |

## 5. Diagnostic WS4 estate volumes

Volume is the standing stock at the cell's own age: `area_ha x control_factor x composed(age)`, area-weighted across the SCANFI species shares of the cell. No AAC, no annualization, no THLB filter, and no operability filter is applied.

**No national supply total is published.** G1 (national AAC and annualization) and G2 (THLB and operability) are undecided in `planning/national-rsyc-backbone.md`; until both are decided the national aggregate is a diagnostic standing-stock figure only, carrying `national_claim = false`, `policy_grade = false`, `sensitivity_only = true`, and `supply_total_published = false`.

The `row emitted` column below means **a diagnostic row was emitted for this unit** because every hectare of it carries a control curve. It does **not** mean a supply total is published; `supply_total_published` stays `false` on every row.

| level | unit | area (ha) | cells | diagnostic volume (m3) | m3/ha | row emitted | missing-control area (ha) | tile-fallback area (ha) |
|---|---|---:|---:|---:|---:|---|---:|---:|
| national | national | 411,250,630.32 | 6,807,192 | 29,427,270,806.46 | 71.56 | True | 0.00 | 8,392,121.46 |

### By province

| level | unit | area (ha) | cells | diagnostic volume (m3) | m3/ha | row emitted | missing-control area (ha) | tile-fallback area (ha) |
|---|---|---:|---:|---:|---:|---|---:|---:|
| province | AB | 37,550,227.95 | 547,659 | 2,848,562,001.10 | 75.86 | True | 0.00 | 992,272.32 |
| province | BC | 65,698,051.50 | 875,576 | 12,576,149,527.58 | 191.42 | True | 0.00 | 149.49 |
| province | MB | 31,879,233.63 | 573,349 | 831,820,518.15 | 26.09 | True | 0.00 | 792,668.70 |
| province | NB | 6,604,566.30 | 75,492 | 358,707,239.94 | 54.31 | True | 0.00 | 202.23 |
| province | NL | 23,342,376.96 | 382,414 | 743,549,853.82 | 31.85 | True | 0.00 | 23,663.43 |
| province | NS | 4,673,782.53 | 58,287 | 210,992,744.37 | 45.14 | True | 0.00 | 135.81 |
| province | NT | 42,370,426.80 | 939,626 | 995,172,420.34 | 23.49 | True | 0.00 | 2,350,980.27 |
| province | NU | 1,355,123.16 | 198,315 | 16,105,096.51 | 11.88 | True | 0.00 | 424,316.25 |
| province | ON | 66,681,544.50 | 938,855 | 3,246,591,971.25 | 48.69 | True | 0.00 | 1,883,063.97 |
| province | PE | 269,064.27 | 5,970 | 6,977,685.50 | 25.93 | True | 0.00 | 0.00 |
| province | QC | 81,424,141.47 | 1,351,409 | 6,276,928,654.92 | 77.09 | True | 0.00 | 1,427,059.17 |
| province | SK | 23,593,447.53 | 434,932 | 560,524,903.84 | 23.76 | True | 0.00 | 482,091.30 |
| province | YT | 25,808,643.72 | 425,308 | 755,188,189.15 | 29.26 | True | 0.00 | 15,518.52 |

## 6. Validation

| check | result | detail |
|---|---|---|
| area.cell_area_matches_block_frame_reference | PASS | `{"cell_area_ha": 411250630.32, "difference_ha": 0.0, "reference_area_ha": 411250630.32}` |
| area.block_area_matches_cell_area | PASS | `{"block_area_ha": 411250630.32, "cell_area_ha": 411250630.32}` |
| area.contributions_conserve_block_frame_area | PASS | `{"cell_area_ha": 411250630.32, "contribution_area_ha": 411250630.3296299, "difference_ha": 0.009629905223846436, "unresolved_area_ha": 0.0}` |
| area.no_uncovered_area | PASS | `{"composition_area_ha": 380907134.4641195, "hierarchy_fallback_area_ha": 0.0, "tile_fallback_area_ha": 8392121.459956057, "tile_group_area_ha": 21951374.405554384, "unresolved_area_ha": 0.0}` |
| coverage.every_block_has_a_weight_source | PASS | `{"missing": 0}` |
| coverage.every_block_has_a_composition_source | PASS | `{"empty": 0, "none": 0}` |
| coverage.no_ecodistrict_filled_for_unassigned_cells | PASS | `{"unassigned_cells": 535929}` |
| coverage.every_cell_has_a_composition_source | PASS | `{"cells_without_any_composition_source": 0}` |
| reconciliation.age_100_residual_is_zero | PASS | `{"max_abs_relative_residual_100": 2.127440435957595e-16}` |
| reconciliation.control_cell_total_closes_at_age_100 | PASS | `{"max_relative_gap": 3.6646566516111035e-16}` |
| reconciliation.factors_not_clipped_or_tuned | PASS | `{"backbone_test_range": [0.68, 1.23], "by_grain": {"tile_province_species": {"cells_at_a_backbone_bound": 0, "cells_offending": 0, "cells_recomputed": 3496, "cells_without_a_recomputation": 0, "clipped_or_tuned": false, "fallback_cells_checked": 21, "max_abs_composed_100_delta": 0.0, "max_abs_control_100_delta": 0.0, "max_abs_factor_delta": 0.0, "offending_cell_ids": [], "tolerance": 1e-12, "unreproducible_cell_ids": [], "value_relative_tolerance": 1e-12}, "tile_species": {"cells_at_a_backbone_bound": 0, "cells_offending": 0, "cells_recomputed": 2629, "cells_without_a_recomputation": 0, "clipped_or_tuned": false, "fallback_cells_checked": 11, "max_abs_composed_100_delta": 0.0, "max_abs_control_100_delta": 0.0, "max_abs_factor_delta": 0.0, "offending_cell_ids": [], "tolerance": 1e-12, "unreproducible_cell_ids": [], "value_relative_tolerance": 1e-12}}, "note": "every stored factor, control value and composed value at age 100 is compared with one recomputed from the raw curves and the cell areas; the range is a reporting reference and never a clip"}` |

Validation passed: **True**.

## 7. Caveats

- Species shares are crown-closure composition normalised inside each 990 m block; they are not plot-based species inventories.
- RSYC curves are alternatives, not additive components; a cell's volume is the area-weighted expectation across its species shares, not a within-stand decomposition.
- The control scalar is a reconciliation constraint, not an observation; it never upgrades a group or fallback curve to a control tier.
- `benchmark_status = not_benchmarked`: no provincial benchmark has been applied to this layer.
- The tile-fallback composition is the tile control curve itself, so those cells reconcile exactly and are flagged rather than hidden.
- The composition pattern divides by the raw control curve of the selected control model; an age where that curve is not positive uses the documented floor and sets `pattern_floor_applied`. No pattern is ever non-finite and no factor is ever clipped.
- Ages above the RSYC operational range are evaluated at the bound and flagged; no curve is extrapolated.
- `uncovered_area_ha` and `missing_control_area_ha` are zero on this build; a future input that leaves a class without any tile curve would be flagged `control_total_missing` and would suppress the affected tile total.

## 8. Outputs

- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v2/factors.csv` (factors)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v2/estate_blocks.parquet` (estate_blocks)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v2/estate_summary.csv` (estate_summary)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v2/summary.json` (summary_json)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v2/REPORT.md` (report)
- `/tmp/opencode/p10-v1/notes/reports/national-block-estate-v2.md` (durable_report)

The three emitted tables carry `model_estimate = true`, `sensitivity_only = true`, `national_claim = false`, `policy_grade = false` and `supply_total_published = false`: `factors.csv`, `estate_blocks.parquet` and `estate_summary.csv`. The remaining outputs are `summary.json` and this report, which carry the label in prose.

Runtime: 84.5 s.
