# National block-frame control reconciliation and WS4 estate v1

Generated 2026-12-08T15:16:50.600518+00:00 by `python -m workflows.national.rsyc_block_estate`.

Artifact `national_rsyc_block_estate_v1`, schema `national-rsyc-block-estate/1`, base commit `2696612328800ee37a04ae924ab946aaaa9b2332`.

Evidence label: `model_estimate`. This build is **not** a supply estimate, **not** policy grade, and changes no WS4 dataset, chain input, or published artifact.

## 1. Scope and method

Steps 3 and 4 of the national estate plan, run on the **block frame** (`national_block_frame_v1`) rather than on the area-weight CSV. The block frame supplies the tile, ecodistrict, province, age, and SCANFI species shares of every 990 m cell, so no ecodistrict-to-tile overlay allocation is used; the published overlay is read only as a cross-check.

- Control cell: `tile_species` (tile x species), with `tile_province_species` reported as a secondary diagnostic.
- Control curve: the published tile front-end chosen curve for the cell's species label. The ladder is exact-species label, then the group label published under the same species name, then the group label of the species' own group, then the tile group model published under another species label (recorded as `tile_front_end_group_label_substitution`).
- Composition total: area-weighted mean of the published ecodistrict composition curve at age 100 over the block-frame cells of that control cell.
- `control_factor = control_100 / composition_100`; the scalar is recorded, never clipped and never tuned.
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
| ecodistrict composition curves | 5,800 |
| contributions | 23 |
| contribution rows | 38,815,459 |
| block-frame cell area (ha) | 411,250,630.32 |
| block-frame block area (ha) | 411,250,630.32 |
| contribution area (ha) | 411,250,630.33 |
| ecodistrict-composition area (ha) | 402,858,508.87 |
| tile-fallback area (ha) | 8,392,121.46 |
| tile-fallback share of area | 2.0406% |
| unresolved tile-fallback area (ha) | 0.00 |
| missing-control area (ha) | 0.00 |

## 3. Control-factor distribution

Backbone 3.4 test reference: range 0.68-1.23, p10 0.84, median 1.00, p90 1.08. Factors are reported exactly as computed; outliers are flagged and never clipped or tuned.

| sample | n | min | p10 | median | p90 | max | mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| control_factor | 2,629 | 0.1785 | 0.5952 | 0.9609 | 1.5016 | 5.1118 | 1.0306 |

| band | cells |
|---|---:|
| below_0.5 | 138 |
| 0.5_to_backbone_low | 312 |
| backbone_test_range | 1,603 |
| backbone_high_to_2.0 | 502 |
| above_2.0 | 74 |

- control cells: 2,640
- reconciled cells: 2,629
- `control_total_missing` cells: 0 (0.00 ha)
- below the backbone test range: 450
- above the backbone test range: 576
- factors clipped or tuned: False

**Why this distribution is wider than the backbone test.** The 2026-11-18 test compared *raw* RSYC tile and ecodistrict curves, which share `b2`, `b3`, and `b4` per species and differ only in `b1`; one scalar therefore removed almost all of the level and shape error. This build reconciles two *independently front-ended* layers: the tile front end attains its own CMAI-age target with its own `p`, `s`, and `J`, and the ecodistrict front end attains a tile-prior target with a different `p`, `s`, and `J`. The two layers therefore differ in shape as well as in level, which widens both the scalar and the off-control residuals. The scalars are reported exactly as computed; nothing is clipped, tuned, or re-fitted.

### Control total source

| source | cells | area (ha) |
|---|---:|---:|
| `tile_front_end_exact_species` | 2,172 | 297,030,140.18 |
| `tile_front_end_group` | 467 | 114,220,305.15 |
| `tile_front_end_group_label_substitution` | 1 | 185.00 |

### Composition source

| source | cells | area (ha) |
|---|---:|---:|
| `ecodistrict_composition` | 2,057 | 358,130,650.47 |
| `mixed` | 572 | 53,119,634.63 |
| `tile_fallback` | 11 | 345.23 |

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
| `tile_species` | 2,640 | 2,629 | 0 | 0.5952 | 0.9609 | 1.5016 | 0.1785 | 5.1118 |
| `tile_province_species` | 3,517 | 3,496 | 0 | 0.5877 | 0.9633 | 1.4906 | 0.1785 | 5.1118 |

The diagnostic volumes use the `tile_species` grain.

## 4. Residuals after applying the factor

Relative residual is `(control_factor * composition(age) - control(age)) / control(age)`. Age 100 is the reconciliation point and is zero by construction.

| age | n | min | p10 | median | p90 | max | mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| 50 | 2,629 | -0.540963 | -0.323688 | -0.047679 | 0.401646 | 1.662821 | 0.005338 |
| 100 | 2,629 | -0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| 150 | 2,629 | -0.354818 | -0.140591 | -0.000198 | 0.353580 | 0.742097 | 0.054305 |

| relative RMSE 50/150 | 2,629 | 0.000752 | 0.034520 | 0.104949 | 0.387201 | 1.184349 | 0.170850 |

## 5. Diagnostic WS4 estate volumes

Volume is the standing stock at the cell's own age: `area_ha x control_factor x composition(age)`, area-weighted across the SCANFI species shares of the cell. No AAC, no annualization, no THLB filter, and no operability filter is applied.

**No national supply total is published.** G1 (national AAC and annualization) and G2 (THLB and operability) are undecided in `planning/national-rsyc-backbone.md`; until both are decided the national aggregate is a diagnostic standing-stock figure only, carrying `national_claim = false`, `policy_grade = false`, `sensitivity_only = true`, and `supply_total_published = false`.

| level | unit | area (ha) | cells | diagnostic volume (m3) | m3/ha | published | missing-control area (ha) | tile-fallback area (ha) |
|---|---|---:|---:|---:|---:|---|---:|---:|
| national | national | 411,250,630.32 | 6,807,192 | 30,094,253,374.79 | 73.18 | True | 0.00 | 8,392,121.46 |

### By province

| level | unit | area (ha) | cells | diagnostic volume (m3) | m3/ha | published | missing-control area (ha) | tile-fallback area (ha) |
|---|---|---:|---:|---:|---:|---|---:|---:|
| province | AB | 37,550,227.95 | 547,659 | 2,822,216,806.91 | 75.16 | True | 0.00 | 992,272.32 |
| province | BC | 65,698,051.50 | 875,576 | 13,594,258,297.31 | 206.92 | True | 0.00 | 149.49 |
| province | MB | 31,879,233.63 | 573,349 | 883,151,803.93 | 27.70 | True | 0.00 | 792,668.70 |
| province | NB | 6,604,566.30 | 75,492 | 326,428,319.73 | 49.42 | True | 0.00 | 202.23 |
| province | NL | 23,342,376.96 | 382,414 | 760,080,010.94 | 32.56 | True | 0.00 | 23,663.43 |
| province | NS | 4,673,782.53 | 58,287 | 207,822,348.52 | 44.47 | True | 0.00 | 135.81 |
| province | NT | 42,370,426.80 | 939,626 | 953,798,490.93 | 22.51 | True | 0.00 | 2,350,980.27 |
| province | NU | 1,355,123.16 | 198,315 | 16,174,584.35 | 11.94 | True | 0.00 | 424,316.25 |
| province | ON | 66,681,544.50 | 938,855 | 3,454,640,290.83 | 51.81 | True | 0.00 | 1,883,063.97 |
| province | PE | 269,064.27 | 5,970 | 6,829,569.44 | 25.38 | True | 0.00 | 0.00 |
| province | QC | 81,424,141.47 | 1,351,409 | 5,717,342,906.43 | 70.22 | True | 0.00 | 1,427,059.17 |
| province | SK | 23,593,447.53 | 434,932 | 586,147,628.70 | 24.84 | True | 0.00 | 482,091.30 |
| province | YT | 25,808,643.72 | 425,308 | 765,362,316.78 | 29.66 | True | 0.00 | 15,518.52 |

## 6. Validation

| check | result | detail |
|---|---|---|
| area.cell_area_matches_block_frame_reference | PASS | `{"cell_area_ha": 411250630.32, "difference_ha": 0.0, "reference_area_ha": 411250630.32}` |
| area.block_area_matches_cell_area | PASS | `{"block_area_ha": 411250630.32, "cell_area_ha": 411250630.32}` |
| area.contributions_conserve_block_frame_area | PASS | `{"cell_area_ha": 411250630.32, "contribution_area_ha": 411250630.32962996, "difference_ha": 0.009629964828491211, "unresolved_area_ha": 0.0}` |
| area.no_uncovered_area | PASS | `{"composition_area_ha": 402858508.86967385, "tile_fallback_area_ha": 8392121.459956057, "unresolved_area_ha": 0.0}` |
| coverage.every_block_has_a_weight_source | PASS | `{"missing": 0}` |
| coverage.every_block_has_a_composition_source | PASS | `{"empty": 0}` |
| coverage.no_ecodistrict_filled_for_unassigned_cells | PASS | `{"unassigned_cells": 535929}` |
| coverage.every_cell_has_a_composition_source | PASS | `{"cells_without_any_composition_source": 0}` |
| reconciliation.age_100_residual_is_zero | PASS | `{"max_abs_relative_residual_100": 2.065767237385447e-16}` |
| reconciliation.control_cell_total_closes_at_age_100 | PASS | `{"max_relative_gap": 3.2301478806122165e-16}` |
| reconciliation.factors_not_clipped_or_tuned | PASS | `{"backbone_test_range": [0.68, 1.23], "note": "factors are reported as computed; outliers are flagged only"}` |

Validation passed: **True**.

## 7. Caveats

- Species shares are crown-closure composition normalised inside each 990 m block; they are not plot-based species inventories.
- RSYC curves are alternatives, not additive components; a cell's volume is the area-weighted expectation across its species shares, not a within-stand decomposition.
- The control scalar is a reconciliation constraint, not an observation; it never upgrades a group or fallback curve to a control tier.
- `benchmark_status = not_benchmarked`: no provincial benchmark has been applied to this layer.
- The tile-fallback composition is the tile control curve itself, so those cells reconcile exactly and are flagged rather than hidden.
- Ages above the RSYC operational range are evaluated at the bound and flagged; no curve is extrapolated.
- `uncovered_area_ha` and `missing_control_area_ha` are zero on this build; a future input that leaves a class without any tile curve would be flagged `control_total_missing` and would suppress the affected tile total.

## 8. Outputs

- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v1/factors.csv` (factors)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v1/estate_blocks.parquet` (estate_blocks)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v1/estate_summary.csv` (estate_summary)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v1/summary.json` (summary_json)
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_block_estate_v1/REPORT.md` (report)
- `/tmp/opencode/nbe-v1/notes/reports/national-block-estate-v1.md` (durable_report)

Runtime: 70.3 s.
