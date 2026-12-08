# National RSYC tile x species control reconciliation v1

Generated 2026-12-08T14:48:29.791022+00:00.

## Scope and status

**This is the area-frame control reconciliation. The block frame will refine
the area weights, not the method.** It records one control-total scalar per
control cell so the area-weighted ecodistrict composition total matches the
published tile control at age 100. It publishes no supply number, changes no
WS4 or chain artifact, and modifies neither the tile front-end dataset nor the
ecodistrict composition dataset.

- Control cells: **2816** at grain `tile_species`
  (**2816** with a control,
  **0** flagged `control_total_missing`).
- Allocation records: **18211** over
  **385** tiles, **12** species, and
  **5714** composition keys.
- The scalar is a reconciliation constraint, not an observation. It does not
  upgrade an `rsyc_group` or `rsyc_fallback` curve to `rsyc_tile_control`.
- No factor is clipped, tuned, or refitted.

## Method (backbone 2.3)

- Allocation: source ecodistrict x province x species area_ha x published fraction_of_district_province.
- Composition total at age 100: allocated-area-weighted mean of the published ecodistrict composition chosen curves.
- Control curve: the published tile front-end chosen curve for the cell,
  selected by the ladder tile_front_end_exact_species -> tile_front_end_group -> tile_front_end_group_fallback.
- Within a ladder level: province with the largest allocated area in the cell; province code breaks ties.
- `control_factor = control_100 / composition_100`.
- Residual: `(control_factor * composition_age - control_age) / control_age`.
- Backbone reference range from the 2026-11-18 tile disaggregation test:
  **0.68-1.23** (p10 0.84, median 1.00, p90 1.08). It is a reporting
  reference only.

## Inputs

| Input | Path | SHA-256 | Bytes |
|---|---|---|---:|
| area_frame | `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/assortments/national_area_weights/national_area_weights_ecodistrict.csv` | `1fa20bc69469519e` | 1,579,339 |
| overlay | `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/assortments/rsyc_tile_production/tile_ecodistrict_province_weights.csv` | `a702d077f9c09fd4` | 315,766 |
| control_curves | `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_front_end_v1/curves.json` | `9bd9a9c9e40a3b1a` | 30,127,809 |
| composition_curves | `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_ecodistrict_front_end_v1/curves.json` | `1192de5d68ec8792` | 56,439,298 |
| production_library | `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv` | `23767f1ce6b198d9` | 1,413,355 |

## Cell grain and counts

| Quantity | Value |
|---|---:|
| Area-frame cells | 5800 |
| Overlay rows | 2642 |
| Overlay units with no area-frame row | 3 |
| Allocation records | 18211 |
| Control cells | 2816 |
| Cells with a control | 2816 |
| `control_total_missing` | 0 |
| Published control cells with no allocated area | 4 |
| Tiles | 385 |
| Species | 12 |
| Composition keys used | 5714 |
| Composition ecodistricts used | 672 |

## Area allocation and conservation

| Quantity | Value |
|---|---:|
| Source area frame | 422,475,762 ha |
| Allocated to tiles | 422,319,382 ha |
| Unallocated | 156,380 ha (0.0370%) |
| Source cells | 5800 |
| Source cells allocated | 5714 |
| Source cells unallocated | 86 |
| Unallocated ecodistrict x province units | 15 |
| Maximum per-cell residual | 0.000000 ha |
| Total residual | 0.000000 ha |
| Conserved | True |

Unallocated area is source area whose ecodistrict x province unit has no row in
the province overlay. No fraction is invented for it. The per-species rows are
in `summary.json` under `area.unallocated`.

| Unit | Ecodistrict | Province | Species rows | Area (ha) |
|---|---:|---|---:|---:|
| `11.1:857:NT` | 857 | NT | 5 | 53.55 |
| `14.4:1018:SK` | 1018 | SK | 8 | 27,097 |
| `4.2:192:YT` | 192 | YT | 5 | 5.31 |
| `4.2:202:NU` | 202 | NU | 5 | 1,694 |
| `4.2:214:NU` | 214 | NU | 5 | 101.88 |
| `5.1:258:NU` | 258 | NU | 6 | 56,152 |
| `5.1:259:NU` | 259 | NU | 5 | 511.92 |
| `5.1:266:NU` | 266 | NU | 5 | 104.13 |
| `5.3:305:QC` | 305 | QC | 5 | 1.62 |
| `5.4:298:NU` | 298 | NU | 7 | 19,990 |
| `5.4:302:NL` | 302 | NL | 6 | 3,531 |
| `5.4:303:NL` | 303 | NL | 6 | 3,621 |
| `5.4:304:NL` | 304 | NL | 6 | 486.18 |
| `7.3:509:NB` | 509 | NB | 5 | 0.4500 |
| `9.2:695:AB` | 695 | AB | 7 | 43,030 |

## Control selection

| Control total source | Cells | Area (ha) |
|---|---:|---:|
| tile_front_end_exact_species | 2344 | 305,120,062 |
| tile_front_end_group | 472 | 117,199,319 |

| Control evidence tier | Cells | Area (ha) |
|---|---:|---:|
| rsyc_tile_exact | 805 | 252,037,806 |
| rsyc_tile_generic | 140 | 5,560,647 |
| rsyc_tile_group | 1871 | 164,720,928 |

| Control status | Cells | Area (ha) |
|---|---:|---:|
| built | 1872 | 272,413,661 |
| reused_bc | 401 | 69,247,910 |
| reused_qc | 543 | 80,657,810 |

| Control species kind | Cells | Area (ha) |
|---|---:|---:|
| group | 472 | 117,199,319 |
| species | 2344 | 305,120,062 |

- Control cells whose published curve does not pass every front-end hard check:
  **48** cells
  (**2,118,846 ha**). They are
  retained and flagged, never dropped.
- Control cells with more than one candidate control curve at the selected
  level: **883** cells
  (**147,473,305 ha**).
- Cells whose selected control province carries less than half the cell area:
  **6**.

| Series | n | min | p10 | median | p90 | max |
|---|---:|---:|---:|---:|---:|---:|
| control candidate ratio at age 100 (multi-candidate cells) | 883 | 1.0000 | 1.0000 | 1.0000 | 1.5316 | 2.0434 |
| control province share of cell area | 2816 | 0.3462 | 0.8103 | 1.0000 | 1.0000 | 1.0000 |

## Control factors

| Series | n | min | p10 | median | p90 | max |
|---|---:|---:|---:|---:|---:|---:|
| control_factor | 2816 | 0.1390 | 0.5888 | 0.9585 | 1.5080 | 6.9516 |

| Quantity | Value |
|---|---:|
| Outside the backbone test range 0.68-1.23 | 1122 cells (39.8%) |
| Area in cells outside the range | 146,251,256 ha (34.6%) |
| Backbone test p10 / median / p90 | 0.84 / 1.00 / 1.08 |
| Achieved p10 / median / p90 | 0.5888 / 0.9585 / 1.5080 |

| Band | Cells |
|---|---:|
| below_0.5 | 158 |
| 0.5_to_backbone_low | 341 |
| backbone_test_range | 1694 |
| backbone_high_to_2.0 | 537 |
| above_2.0 | 86 |

The achieved distribution is wider than the 2026-11-18 design test. Both
published layers are independently front-ended constructions with their own
`p`, `s`, `J`, and CMAI-age target, so their age-100 levels are not expected to
agree a priori. The scalar is reported as found and is not clipped or tuned.

### Lowest factors

| Cell | Species | Area (ha) | Factor | Flag | Control source | Evidence tier | Control area share |
|---|---|---:|---:|---|---|---|---:|
| `Q1|BROADLEAF` | `BROADLEAF` | 2.42 | 0.1390 | below_backbone_test_range | tile_front_end_group | rsyc_tile_generic | 1.000 |
| `R10|PINU.CON` | `PINU.CON` | 662.82 | 0.1785 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 0.989 |
| `O2|PSEU.MEN` | `PSEU.MEN` | 0.0001 | 0.1893 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `R8|PINU.CON` | `PINU.CON` | 172.94 | 0.1939 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `R9|PINU.CON` | `PINU.CON` | 50.34 | 0.2041 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `S8|PINU.CON` | `PINU.CON` | 1,229 | 0.2201 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `H3|BROADLEAF` | `BROADLEAF` | 49,572 | 0.2486 | below_backbone_test_range | tile_front_end_group | rsyc_tile_group | 1.000 |
| `K33|PINU.RES` | `PINU.RES` | 3.03 | 0.2554 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `J17|BROADLEAF` | `BROADLEAF` | 5,581 | 0.2574 | below_backbone_test_range | tile_front_end_group | rsyc_tile_generic | 0.999 |
| `Q8|PINU.CON` | `PINU.CON` | 427.13 | 0.2613 | below_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |

### Highest factors

| Cell | Species | Area (ha) | Factor | Flag | Control source | Evidence tier | Control area share |
|---|---|---:|---:|---|---|---|---:|
| `F3|PICE.MAR` | `PICE.MAR` | 0.0000 | 6.9516 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `H2|PICE.MAR` | `PICE.MAR` | 5.66 | 5.1118 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `F4|PINU.PON` | `PINU.PON` | 27,158 | 4.8677 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `E6|PINU.PON` | `PINU.PON` | 9,748 | 4.6297 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `E5|PINU.PON` | `PINU.PON` | 8,229 | 4.1760 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `I5|PINU.PON` | `PINU.PON` | 63.35 | 4.1752 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `F6|PINU.PON` | `PINU.PON` | 5,555 | 3.9490 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `K2|PICE.MAR` | `PICE.MAR` | 62.40 | 3.8511 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `F5|PINU.PON` | `PINU.PON` | 60,301 | 3.8308 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |
| `T3|PICE.GLA` | `PICE.GLA` | 8,951 | 3.8132 | above_backbone_test_range | tile_front_end_exact_species | rsyc_tile_group | 1.000 |

## Age-wise residuals

| Series | n | min | p10 | median | p90 | max |
|---|---:|---:|---:|---:|---:|---:|
| residual_50 (relative) | 2816 | -0.5410 | -0.2952 | -0.0591 | 0.4016 | 1.6628 |
| residual_100 (relative) | 2816 | -0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| residual_150 (relative) | 2816 | -0.3548 | -0.1276 | -0.0002 | 0.3521 | 0.7421 |
| abs(residual_50) (relative) | 2816 | 0.0000 | 0.0292 | 0.1063 | 0.4016 | 1.6628 |
| abs(residual_100) (relative) | 2816 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| abs(residual_150) (relative) | 2816 | 0.0001 | 0.0002 | 0.0573 | 0.3536 | 0.7421 |
| residual RMSE over ages 50 and 150 | 2816 | 0.0011 | 0.0376 | 0.1049 | 0.3796 | 1.1843 |

- Maximum absolute residual at the control age 100:
  **1.985e-16** (zero by construction).

## Composition evidence

| Composition selected level | Records | Area (ha) |
|---|---:|---:|
| ecodistrict | 13557 | 398,782,986 |
| ecoprovince | 925 | 3,587,925 |
| ecoregion | 1673 | 11,204,649 |
| ecozone | 2056 | 8,743,822 |

| Composition status | Records | Area (ha) |
|---|---:|---:|
| built | 17181 | 404,873,283 |
| cmai_target_unreachable | 1030 | 17,446,098 |

| Composition backbone tier | Records | Area (ha) |
|---|---:|---:|
| rsyc_direct | 5928 | 255,653,646 |
| rsyc_fallback | 4062 | 20,080,933 |
| rsyc_group | 8221 | 146,584,803 |

- Composition records that borrowed a coarser ecological level:
  **4654**
  (**23,536,396 ha**).
- Composition records labelled `cmai_target_unreachable`:
  **1030**
  (**17,446,098 ha**). They are retained; the
  composition layer reports that every retained curve passes all four hard
  checks.

## Grain sensitivity

The same method and inputs at grain `tile_province_species` give
**3773** cells
(**3773** with a control,
**0** `control_total_missing`).

| Series | n | min | p10 | median | p90 | max |
|---|---:|---:|---:|---:|---:|---:|
| control_factor at grain tile_province_species | 3773 | 0.1390 | 0.5797 | 0.9578 | 1.4875 | 6.9516 |
| residual RMSE over ages 50 and 150 at grain tile_province_species | 3773 | 0.0007 | 0.0363 | 0.0937 | 0.3833 | 1.1843 |

- Cells outside the backbone test range at that grain:
  **1527**.
- Same method and same inputs at the other cell grain; reported as a sensitivity only. The published factors are the build grain.

## Production-library cross-check

- Library: `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv`
- Province-intersection cells compared: **3688**
- Maximum absolute area difference: **0.000000 ha**
- Province-intersection library cells absent from this allocation: **0**
- Mixed-basis library cells excluded from the comparison: **85**
- Library `no_province_intersection_area_ha` total: **156,380 ha**; unallocated area here: **156,380 ha**; match: **True**
- The upstream tile production library allocates the same ecodistrict x province x species area with fraction_of_district_province and adds a documented district fallback for units with no province intersection. This build uses the province overlay only and does not invent a fallback fraction.

## Verification

- Verification gate: **True**.

| Check | Passed | Detail |
|---|---|---|
| area_conservation | True | `{'max_cell_residual_ha': 0.0, 'total_residual_ha': 0.0}` |
| every_cell_has_a_factor_or_control_total_missing | True | `{'undecided_cells': [], 'count': 0}` |
| control_factors_finite_and_positive | True | `{'factors': 2816}` |
| residual_at_control_age_is_zero | True | `{'max_abs_residual': 1.9851522637370408e-16, 'tolerance': 1e-12}` |
| every_cell_carries_positive_area | True | `{'cells_without_area': [], 'count': 0}` |
| composition_area_matches_area_frame | True | `{'mismatched_records': 0, 'max_abs_gap_ha': 4.656612873077393e-10}` |
| overlay_fractions_sum_to_one_per_unit | True | `{'units': 831, 'max_abs_gap': 2.220446049250313e-16, 'tolerance': 1e-09}` |
| production_library_province_cells_match | True | `{'compared': 3688, 'max_abs_area_difference_ha': 2.3283064365386963e-10, 'absent': 0}` |

## Outputs

- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_control_reconciliation_v1/factors.csv`
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_control_reconciliation_v1/allocation.csv`
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_control_reconciliation_v1/summary.json`
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_control_reconciliation_v1/REPORT.md`
- `notes/reports/national-rsyc-control-reconciliation-v1.md`

## Runtime

- Build runtime: **2.4 s**.
