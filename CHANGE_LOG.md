# Change Log

## 2026-12-12

- **Three maintainer decisions implemented and re-run: a permanent-exclusion
  land base, the tile-group composition applied in production, and the estate
  and schedule re-run on both (no supply total published, no issue closed, no
  tag, no merge, no `data` submodule pointer change).**

  **A. Land base — permanent exclusions only (issue #45).** The maintainer
  rejected the per-block land-base screen as a land base: age >= 30, height
  >= 5 m, biomass >= 20 Mg/ha, closure >= 10 %, NBAC-2020 burn, road distance
  <= 10 km and slope <= 30 % are current-condition or economic attributes, not
  permanent exclusions, and the screen's per-province allocation implies
  rotations from 22 years (NB) to 4,485 years (YT).

  `scripts/national/build_block_landbase_filter.py` now emits a third case,
  `permanent_exclusions`, which is the **land base of record**: the block
  frame's own SCANFI treed area (land-cover classes 5/6/7) times the managed
  share — the existing `build_managed_landbase` construction, 2016 tenure union
  minus CPCAD, 166,275,934.77 ha nationally — resolved on the frame's own
  province/ecoprovince attribution. **No** age, height, biomass, closure, burn,
  road distance or slope attribute is applied to it. The two screen cases
  `v3_core30` and `v2_core30` are kept as labelled alternatives and are not
  deleted. The artifact gains a `base_area_basis` column and now holds
  20,421,576 rows (3 cases x 6,807,192 cells).

  | quantity | value |
  | --- | --- |
  | eligible area, `permanent_exclusions` | **159,154,706.20 ha** |
  | eligible area, `v3_core30` / `v2_core30` | 72,169,507.25 / 73,200,962.75 ha (unchanged) |
  | `legal_thlb` true rows | 0 |
  | blank rows never zero-filled | 1,881,483 rows, 0 zeroed |
  | delta against the published managed-landbase proxy | closes to 1.0e-05 ha over three exact named causes |

  The managed share is applied to the **frame's** treed area deliberately:
  applying it to the screen grid's block treed area would put 62,648 cells above
  their own block-frame area (largest factor 937) and the annualization refuses
  to build a harvest unit whose eligible area exceeds the frame area. The three
  named causes of the difference against the published proxy — blocks outside
  the block frame, `UNASSIGNED` frame ecoprovince, and the base-area basis — are
  exact and are emitted per province. No netdown is invented anywhere.

  **Implied rotation on the 2024 FSD harvest area** is reported in
  `notes/reports/p10.2-nfi-landbase-proxy.md` §8.2 against a plausible band of
  **40-200 years** (the WS4 scheduler's own rotation window and the published
  curve axis; no block of the estate has a raw MAI peak below 46 years).
  **No rotation is adopted.** The new land base does **not** fix the implausible
  provinces — it is 2.2x the screen's area, so every implied rotation rises: NB
  22 -> 31.62 years (still below the band) and YT 4,485 -> 24,513 years. NL, NS
  and QC move into the band; AB, BC, MB, NT, ON, SK and YT are above it; NU and
  PE are not computable (no accepted tenure source, and NU has no 2024 FSD row).

  **B. Composition applied in production (issue #44).**
  `annualization_build.assemble_estate` built `build_contributions(...)` without
  the tile-group substitution, so the published estate and the published
  schedule still carried the old composition. It now builds the tile-group
  composition from the same published inputs and passes it through, exactly as
  `build.build_dataset` does; `--no-tile-group-fallback` reproduces the before
  numbers. The estate was rebuilt and the annualization re-run against it.

  | quantity, grain `tile_species` | before | after |
  | --- | ---: | ---: |
  | factor p10 / median / p90 | 0.5956 / 0.9636 / 1.2372 | 0.8283 / 1.0000 / 1.1453 |
  | cells outside 0.68-1.23 | 646 | 239 |
  | relative RMSE 50/150 median / p90 | 0.008378 / 0.047378 | 0.005742 / 0.009639 |
  | national diagnostic volume (m3) | 29,416,808,441.44 | 29,427,270,806.46 |
  | national diagnostic m3/ha | 71.5301236585425 | 71.5555640208002 |
  | tile-group substitution area (ha) | 0.00 | 21,951,374.41 |

  The national factor p10/p90 criterion (roughly 0.84-1.08) is **still not met**
  and nothing was tuned to close it. **A new consequence of the composition
  change is reported, not tuned away:** the raw MAI peak range of the eligible
  blocks widens from 46-164 to 1-164 years and the 40-year rotation floor now
  binds — 3,072 eligible blocks on `permanent_exclusions` and 182 on each
  `core30` case, against zero before. Of the floored blocks selected at 119m,
  876 of 879 carry `curve_evidence_tier = rsyc_tile_group_substitution` and 875
  are in BC.

  **C. Estate and schedule re-run.** The annualization ran at 100 / 119 / 150
  Mm3/yr on `permanent_exclusions`, `v3_core30` and `v2_core30`. **66 validation
  keys, all pass**; the estate-reconstruction check closes at 9.49e-13 m3/ha
  over 1,984,017 blocks on the estate's own axis.

  | case | level | target (Mm3/yr) | annual mean (Mm3/yr) | shortfall (Mm3/yr) | harvested area (ha) |
  | --- | --- | ---: | ---: | ---: | ---: |
  | `permanent_exclusions` | 100m | 100.00 | 91.68 | 8.32 | 52,611,384.34 |
  | `permanent_exclusions` | 119m | 118.98 | 107.58 | 11.40 | 61,776,371.90 |
  | `permanent_exclusions` | 150m | 150.00 | 130.66 | 19.34 | 76,738,192.81 |
  | `v3_core30` | 100m | 100.00 | 87.25 | 12.75 | 47,242,554.63 |
  | `v3_core30` | 119m | 118.98 | 98.89 | 20.09 | 53,339,212.84 |
  | `v3_core30` | 150m | 150.00 | 109.25 | 40.75 | 59,343,955.30 |

  **The `permanent_exclusions` supply figure is an upper bound, because access
  is unpriced.** No road construction, road maintenance or haul economics exist
  anywhere in the WS4 scheduler, and none is built here.

  **Gaps recorded, not hidden:** there is **no ownership or private-land layer
  anywhere in the repository**, so the private-land exclusion is
  **tenure-derived, not ownership-derived** (`ca_t12_forown_area_en.csv` is not
  downloaded); the tenure compilation is GFW Canada Forest Tenures **2016** with
  licence `unknown_public`, NL (4.7 %) and NT (1.9 %) coverage is fragmentary
  and BC is an upper bound; the CPCAD exclusion is conservative because it
  removes IUCN VI areas that may permit forestry; and **no licence is recorded
  anywhere in the repository for the NRCan FSD `StatProfile_*` CSVs** used for
  the implied-rotation check — no source-inventory row, no `PROVENANCE.csv`,
  only URL + sha256.

  Tests across the four P10 modules: **83 passed** (was 82).
  `ruff check --no-cache` with the project venv binary reports
  `All checks passed!`; `python -m py_compile` and `git diff --check` are clean.
  The estate and annualization artifacts are rewritten under `data/derived/`;
  nothing is committed inside the `data` repository, so the submodule pointer is
  unchanged.

## 2026-12-09

- **P10.1 composition fallback: a broader species group inside the tile replaces
  the geographic escalation (2026-12-09; maintainer decision; no supply total,
  no issue close, no tag, no merge, no `data` submodule pointer change, no
  artifact written).** The published ecodistrict composition ladder
  (`rsyc_backbone.select_curve` driven from `rsyc_ecodistrict_front_end/resolve.py`
  with `search_levels = ECOLOGICAL_LEVELS`) exhausts exact-species curves
  across ecodistrict/ecoregion/ecoprovince/ecozone before it looks at any
  model-group curve, and structurally excludes tile levels — so exact species
  at ecozone beats a group at ecodistrict. The maintainer decision of 2026-12-09
  replaces that escalation with a **broader species group within the tile**.

  New module `workflows/national/rsyc_block_estate/tile_group.py`; changes in
  `contributions.py`, `reconcile.py`, `build.py`, `estate.py`, `artifacts.py`,
  `report.py`, `cli.py`. **The factor formula is unchanged**
  (`control_factor = control_100 / area_weighted_composed_100`). The only change
  is which published curve supplies `R_i` for a composition key whose
  `selected_level` is not `ecodistrict`:

  ```
  R_i(a) = raw_ecodistrict_d(a)        if selected_level(d) == "ecodistrict"
  R_i(a) = raw_tile_group(t, p, g)(a)  otherwise
  ```

  `raw_tile_group` is the raw curve of the model the tile front end already
  publishes for that tile, province and RSYC group label, under two rungs: the
  group **label** itself, then the group **model** published under another
  species label. No weight is invented. All 555 tile x province pairs resolve, so
  `hierarchy_fallback_area_ha` is 0.00 ha; no key is dropped and no area is left
  uncovered. Every substituted cell is flagged with the new composition source
  `tile_group_within_tile`; a key whose tile publishes no group model would keep
  its geographic fallback under the new source
  `hierarchy_geographic_fallback`.

  **For a substituted cell the composition carries no ecodistrict-level pattern
  at all** — only a tile-level species-versus-group shape. Where the control
  model *is* the tile group model, the pattern is identically 1, so
  `composed(a) == control(a)`, the factor is exactly 1 and the residual is
  exactly 0; 455 of 2,629 reconciled cells are in that state.

  | quantity, grain `tile_species` | before | after |
  | --- | ---: | ---: |
  | factor min | 0.179724059366075 | 0.224512604049499 |
  | factor p10 | 0.595558641820981 | 0.828326614601610 |
  | factor median | 0.963577201789956 | 0.999999999999998 |
  | factor p90 | 1.237232172204558 | 1.145328416727119 |
  | factor max | 4.169697031969159 | 2.640082370260302 |
  | cells outside 0.68-1.23 | 646 | 239 |
  | relative RMSE 50/150 median | 0.008378 | 0.005742 |
  | relative RMSE 50/150 p90 | 0.047378 | 0.009639 |
  | national diagnostic volume (m3) | 29,416,808,441.449642 | 29,427,270,806.457344 |
  | national m3/ha | 71.5301236587108 | 71.55556402095313 |

  Grain `tile_province_species` (3,496 reconciled cells): factor p10/median/p90
  0.597866/0.965411/1.265627 -> 0.814997/1.000000/1.174688, outside 0.68-1.23
  915 -> 396.

  The 1,615 ecodistrict-level cells (87.3% of national area) are bit-identical
  before and after; the 1,014 cells that carried a hierarchy-fallback key are
  exactly the substituted stratum (p10 0.8524 / median 1.0000 / p90 1.1326, 117
  outside 0.68-1.23, RMSE 50/150 median 0.000380).

  **The national factor p10/p90 criterion (roughly 0.84-1.08) is still NOT met**
  (0.8283 / 1.1453). Nothing was clipped, tuned or refitted to close it. The
  remaining 239 outside cells (23,243,966.23 ha, 5.65% of the frame) are 122 in
  the untouched ecodistrict-level stratum, 116 partly substituted, and 1 fully
  substituted; 139 have a tile group control model, 79 an exact tile model and
  21 a generic tile model. The ecodistrict-level stratum is itself p10 0.8206 /
  p90 1.1529 nationally, so the residual spread is an input property of the
  national tile-versus-ecodistrict raw-curve level relation, not only a
  composition-fallback problem.

  A **level-first** alternative (prefer an ecodistrict-level group/generic model
  over a coarser-geography exact species, using the
  `ecodistrict_substitute_model_id` the ecodistrict front end already records)
  was computed as a **diagnostic only** and is **not** implemented: p10 0.773386
  / median 0.977075 / p90 1.180947, max 2.965765, 344 cells outside 0.68-1.23,
  RMSE 50/150 median 0.005742 / p90 0.017976. 1,296 of the 1,486 keys have a
  published ecodistrict substitute; the other 190 record a substitute model that
  is not published under any composition key, leaving 163 control cells still
  carrying a hierarchy-fallback key (p10 0.3965 / median 0.7401 / p90 1.3400).
  On every reported statistic the tile-group variant is better. **This is a
  maintainer choice, not a recommendation.**

  **Not re-run:** the P10.2 annualization. `assemble_estate` calls
  `build_contributions` without the substitution, so it keeps reproducing the
  published `national_rsyc_block_estate_v2` estate. **No artifact was written**,
  so the `data` submodule pointer is unchanged. `--no-tile-group-fallback`
  reproduces the before numbers exactly.

  Both runs pass all 11 in-scope validations;
  `reconciliation.factors_not_clipped_or_tuned` passes on both (2,629 cells
  recomputed, 11 fallback cells checked, `max_abs_factor_delta` 0.0, 0 offending
  cells); `pattern_floor_applied` cells 0 on both; the before run reproduces the
  published v2 numbers bit-for-bit. 82 tests pass across the four P10 modules;
  `ruff check --no-cache` with the project venv binary reports
  `All checks passed!`. Report `notes/reports/p10.1-tile-group-fallback.md`.

- **P10.2 evidence: an NFI/NFD-derived national land-base proxy (2026-12-09;
  evidence and calculation only; the existing land-base filter and its
  artifacts are NOT modified; no supply total, no issue close, no tag, no merge,
  no `data` submodule pointer change).** The maintainer rejected the per-block
  land-base screen as an arbitrary net-down of current-condition and economic
  attributes (age >= 30, height >= 5 m, biomass >= 20 Mg/ha, closure >= 10%, not
  burned in NBAC 2020, road distance <= 10 km, slope <= 30%) and ruled that
  accessibility belongs to the scheduler's road construction / maintenance /
  haul cost logic.

  New `scripts/national/build_nfi_landbase_proxy.py` computes
  `implied_land_base(jurisdiction, rotation) = annual_harvest_area x rotation`
  from published national harvest statistics, with the rotation presented as a
  **sensitivity range** rather than an answer.

  Primary source is the **local** NRCan FSD statistical profiles
  (`data/raw/nrcan_fsd/StatProfile_Management_harvest_EN.csv`,
  `StatProfile_Management_volume_EN.csv`; 2000-2024, 344 data rows each, 14
  jurisdictions). The State of Canada's Forests 2025 2023 snapshot is a
  **cross-check only**; the vintage difference is reported and not reconciled
  (SoF 2023 national volume 116,809,112 m3 vs FSD 2023 110,830,798 m3, a
  5,978,314 m3 difference; the SoF per-jurisdiction volume sum exceeds its own
  national total by 14,340 m3).

  | quantity | value |
  | --- | ---: |
  | 2024 Canada harvested area | 668,060 ha |
  | 2024 Canada harvested volume | 118,977,339 m3 |
  | 2024 implied national yield | 178.09 m3/ha |
  | implied land base at 60/80/100/120/150/200 yr (Mha) | 40.08 / 53.44 / 66.81 / 80.17 / 100.21 / 133.61 |
  | BC THLB 18,653,774 ha / BC 2024 harvest area | 202.76 years |
  | BC THLB / BC AAC-implied harvest area | 174.30 years |
  | BC-calibrated national land base | 116,444,557 - 135,456,258 ha |
  | screen `v3_core30` 72,169,507.25 ha implied rotation | 108.03 years |
  | block-frame gross 411,250,630.32 ha | 615.59 years |
  | NFI forest land 368,770,601 ha (researched) / 369,019,352 ha (local) | 552.00 / 552.37 years |

  Flagged implied yields (outside 0.5x-2x national, a reporting rule only): BC
  422.58 m3/ha (2.373x) and PE 614.81 m3/ha (3.452x).

  **Gaps recorded, not fixed:** no licence is recorded anywhere in the
  repository for the NRCan FSD `StatProfile_*` CSVs (no
  `metadata/source-inventory.csv` row, no `PROVENANCE.csv`, only URL + sha256 +
  bytes in `data/derived/national/harvest_basis/manifest.json`) — no licence is
  invented and a source review must close it before the basis is used for
  anything publishable; **no NFI harvest table exists at all** (the local NFI
  tables are seven CSVs under `data/raw/nfi/standard_reports/t1/`, report period
  2007-2017 remeasurement, no year column);
  `ca_t12_forown_area_en.csv` (forest area by ownership, the only NFI route to a
  private-land screen) is **not downloaded**; the Open Canada NFD CSVs end at
  2019 despite 2024 metadata; Nunavut is absent from the FSD tables for
  2019-2024 and is reported as absent, never as zero; and **no area-by-product
  split is published**, so the product mix is reported as volume only and is not
  converted to area.

  Report `notes/reports/p10.2-nfi-landbase-proxy.md`, with
  `p10.2-nfi-landbase-proxy.json` and `p10.2-nfi-landbase-proxy-series.csv`.

- **P10 maintainer decision: the annualization curve axis moves to the published
  1-200 years, and the blank-eligible-area check stops overclaiming
  (2026-12-09; the axis change is deliberately NOT numerically inert; no supply
  total, no issue close, no tag, no merge, no `data` submodule pointer change).**
  Two changes in `workflows/national/rsyc_block_estate/annualization.py` and
  `annualization_build.py`, with the annualization re-run on both screen cases at
  all three levels afterwards.

  **A — the curve axis (maintainer decision, recorded in
  `notes/adr/0012-p10-g1-aac-annualization.md` §Amendment).** The annualization
  now evaluates the composed curve on the **published 1-200 age axis** for
  rotation determination and for scheduling volumes, and no longer holds it at
  the 150-year RSYC operational bound. `ComposedCurves.operational` is renamed
  `scheduled`, the axis constants `SCHEDULE_MAX_AGE` (200) and
  `ESTATE_MAX_AGE` (150) are named explicitly, and the rotation table carries a
  `rsyc_axis_peak_age_years` diagnostic plus a `mai_peak_moved` flag in place of
  the old `published_peak_age_years`.

  | quantity | before | after |
  | --- | --- | --- |
  | rotation raw peak range (years) | 46-150 | 46-164 |
  | rotation floor / cap applied (eligible blocks) | 0 / 0 | 0 / 0 |
  | blocks whose MAI peak moved | — | 65,570 |
  | eligible blocks | 734,008 | 734,008 |
  | eligible area `v3_core30` / `v2_core30` (ha) | 72,169,507.26 / 73,200,962.75 | unchanged |
  | annual means `v3_core30` 100/119/150m (m3/yr) | 87,180,031.3 / 98,452,834.5 / 109,340,277.4 | 87,220,981.5 / 98,876,918.2 / 109,247,437.3 |
  | annual shortfalls `v3_core30` (m3/yr) | 12,819,968.8 / 20,524,504.6 / 40,659,722.8 | 12,779,018.6 / 20,100,420.9 / 40,752,562.9 |
  | annual means `v2_core30` 100/119/150m (m3/yr) | 87,225,068.5 / 98,481,330.7 / 109,335,907.2 | 87,278,113.2 / 98,902,070.8 / 109,285,920.5 |
  | annual shortfalls `v2_core30` (m3/yr) | 12,774,931.6 / 20,496,008.4 / 40,664,093.0 | 12,721,886.9 / 20,075,268.3 / 40,714,079.7 |
  | harvested area `v3_core30` 100/119/150m (ha) | 47,736,953.93 / 53,524,473.56 / 59,921,939.34 | 47,200,966.38 / 53,289,432.17 / 59,304,020.09 |

  The 65,570 blocks whose MAI peak moved are exactly the blocks the previous run
  reported as having a published-axis peak above the operational bound.

  **Estate interaction — reported, not resolved.** The published estate
  `national_rsyc_block_estate_v2` evaluates ages above 150 at the 150 bound and
  flags 29,377,947.78 ha across 359,298 cells. Because the annualization now
  evaluates to age 200, a block carrying one of those cells has a different
  volume in the schedule than in the estate: 206,408 of 1,984,017 blocks
  (67,130 eligible), 29,639,900.43 ha of block-frame area, worst block
  152,381.5 m3 (37.2330 m3/ha), signed national difference +8,639,745.9 m3. The
  estate-reconstruction check **still passes**: it compares on the estate's own
  axis, now named explicitly in the emitted detail
  (`comparison_axis = rsyc_operational_1_150_held_at_bound`), and still closes at
  1.064e-12 m3/ha over 1,984,017 blocks. It was neither weakened nor deleted. A
  new `_axis_interaction` table in §3.3 of the durable report carries the
  discrepancy, and the open-decision list now asks the maintainer whether the
  estate should also move to the 1-200 axis or whether only the
  rotation/scheduling layer moves.

  **B — the blank-eligible-area check no longer overclaims.** The intersection
  was structurally empty in the production flow: blank cells were zero-filled and
  removed by `keep = eligible_area > 0` before `frag_cell` was built, so `pass`
  could never be false, and the existing test injected a cell id straight into
  the helper, proving nothing about production. The blank-cell ids are now read
  **independently from the land-base artifact**
  (`blank_cell_ids_from_artifact`), the harvest unit is built by the production
  function `build_harvest_unit`, which applies the eligibility filter and emits
  the evidence in the same call, and the check is renamed
  `blank_cell_exclusion_evidence` with the emitted validation key
  `{case}_harvest_unit_excludes_blank_landbase_cells`. The docstring and the
  emitted `what_it_proves` field both state that this verifies a **structural
  invariant enforced by the eligibility filter**, not an independent validation.
  The failure mode is now demonstrated through the real path by
  `test_assemble_estate_exclusion_fails_when_the_loader_estimates_a_blank_cell`
  (an end-to-end `assemble_estate` run against on-disk artifacts with a loader
  that estimates a blank cell) and by
  `test_harvest_unit_exclusion_fails_when_a_blank_cell_is_zero_filled`.

  **Verification.** Annualization 334.0 s, **44 validation keys, all pass** (the
  same count as before; one key renamed and one key gained its explicit
  comparison axis). Tests across the four P10 modules: **82 passed** (was 76).
  `ruff check --no-cache` with the project venv binary reports `All checks
  passed!`; `python -m py_compile` and `git diff --check` are clean; the `data`
  submodule pointer is unchanged. Durable report, summary JSON and province CSV
  regenerated; `notes/adr/0012-p10-g1-aac-annualization.md`,
  `planning/p10-national-estate-supply-grade.md` and `ROADMAP.md` reconciled.
  #43, #44 and #45 all stay open.

## 2026-12-08

- **P10 second code review round: falsifiable checks, tamper tests, labels on
  the emitted v2 reproduction, and a failed-build quarantine (2026-12-08; no
  factor, area, volume, schedule, eligibility, rotation, or composition value
  changed; no supply total, no issue close, no tag, no merge, no `data`
  submodule pointer change).** A re-review of `d5ae3fa` returned
  **REQUEST_CHANGES** with two majors and several minors. All are fixed in one
  commit, and the estate, the land-base filter, and the annualization were
  **re-run** afterwards.

  **M1 — `factors_not_clipped_or_tuned` was unfalsifiable.** The check recomputed
  `control_100 / composed_100` from the **same stored tuples** the reconciliation
  had just written, so the delta was 0.0 by construction and proved nothing
  about clipping or tuning. `build._recomputed_factors` now recomputes, from the
  contributions and the raw curves only, the tile front-end control value at age
  100, the area-weighted composed value at age 100, and the factor they imply —
  using the raw ecodistrict curves, the raw control curve, the documented
  pattern floor, and the block-frame cell areas. It never reads `composed_100`,
  `control_100` or `factor_of_cell` from the reconciliation frame. The stored
  factor **and** the stored control/composed values are compared with that
  independent recomputation, so clipping is detected by comparing against the
  pre-clip value; the at-a-bound count is still reported but a bound is only an
  offence when the stored factor also differs from its own recomputed value. The
  emitted key names are unchanged. The estate report and the check detail now
  state exactly what the check proves and what it does not. `max_abs_factor_delta`,
  `max_abs_control_100_delta` and `max_abs_composed_100_delta` are all `0.0` on
  the re-run over 2,629 (`tile_species`) and 3,496 (`tile_province_species`)
  cells, with 11 and 21 fallback cells at factor exactly 1.

  **M2 — the blank-eligible-area check could not fail.** Blank cells became
  fraction 0, were removed by `keep = eligible_area > 0`, and were then counted
  inside the already-filtered set, so `blank_cells_in_harvest_unit` was 0 by
  construction and `pass` could never be false; the earlier raise was the same
  construction restated. `blank_eligible_check` now builds the blank-eligible
  cell ids from the land-base frame **before** any eligibility filter, builds
  the cell ids actually present in the harvest unit from the fragments, and
  requires the intersection to be empty. The vacuous raise is removed, and
  `blank_cells_checked` (627,161 distinct blank cells),
  `harvest_unit_cells_checked` (2,110,339 distinct cells in the harvest unit) and
  `harvest_fragments_checked` (13,779,400 fragment rows) are three separate
  numbers instead of one conflated count.

  **Item 1 — the loader justification was false, and the emitted file is now
  labelled.** `build_operable_proxy_v3.load_v2_cases` requires a *superset* of
  the v2 columns and then selects the subset it uses, so extra label columns
  cannot break it. The five evidence labels are now emitted **on**
  `reproduced_v2_by_ecoprovince.csv` (552,759 bytes, sha256 `d788379690c7ef0c…`,
  exactly the content and hash the retired labelled sibling carried). The
  labelled sibling `reproduced_v2_by_ecoprovince_labelled.csv` is retired and
  the stale file removed from the artifact directory. The build proves the claim
  on every run: the labelled table is staged, read back through the published v3
  loader, and the v3 combination built from the read-back frame reproduces the
  published v3 province table to the same **7.5e-09 ha**; the v2 reproduction is
  unchanged at **3.7e-09 ha**. The false claim in
  `notes/reports/p10.2-block-landbase-filter.md` is retracted.

  **Item 7 — `pattern_floor_applied` is now part of the provenance contract.**
  It reaches `estate_blocks` and the selected-block ledger but was absent from
  `annualization.PROVENANCE_COLUMNS`, so every aggregate frame and
  `build_schedule_frame` silently dropped it. It is added to the contract, is
  aggregated as a boolean `any()` (the factor stays an area-weighted mean), and
  the annualization test fixture carries it so the path is tested.

  **Items 2–4, 9–10 — "can fail" is now proven, not asserted.** New tamper
  tests: a tuned stored factor, an edited stored `composed_100`, a factor clipped
  to a backbone bound, and a fallback cell leaving factor one all make
  `_factor_integrity` report `clipped_or_tuned`; a blank-eligible cell injected
  into the harvest unit makes the blank check fail; a dropped shortfall row while
  a gap remains makes `_shortfall_check` fail; a dropped scheduler row, a
  replay-only row, and a scheduler row missing from the replay each make
  `_merge_replay` raise. Tests across the four P10 modules: **76 passed** (was
  63).

  **Item 12 — misleading assurance, duplicated work, and stale outputs.** The
  estate report no longer claims "every emitted table" carries the labels; it
  names the three emitted tables exactly (`factors.csv`,
  `estate_blocks.parquet`, `estate_summary.csv`, all verified to carry them).
  `_factor_integrity` is computed once per grain and reused by `_factor_summary`
  and the validation check. The land-base gate now runs **before** the
  reproduced/labelled writes: the reproduction is staged outside the artifact
  directory and read back through the v3 loader, and the artifact directory is
  written only after every check passes. On a validation failure no gate deletes
  anything; the run's own output directory — and only that directory — is
  renamed to `<dir>.failed-<UTC timestamp>` (`artifacts.quarantine_output_dir`,
  used by the estate CLI, the annualization `main`, and the land-base `main`), so
  a previous successful build can never look like the output of a failed one and
  nothing is destroyed.

  **Numeric inertness, verified after the re-runs (full float precision, not
  rounded):** national diagnostic volume 29,416,808,441.449642 m3 and
  71.5301236587108 m3/ha; block-frame area 411,250,630.32 ha; eligible area
  72,169,507.2546876 ha (`v3_core30`) and 73,200,962.7482928 ha (`v2_core30`);
  annual means 87,180,031.29706295 / 98,452,834.4582302 / 109,340,277.36632693
  m3/yr at 100m/119m/150m on `v3_core30`; factor distribution p10
  0.5955586418209814, median 0.9635772017899555, p90 1.2372321722045583, min
  0.17972405936607536, max 4.169697031969159, 646 cells outside 0.68-1.23.
  Every one is bit-identical before and after; the only differences in the
  captured summaries are the three runtimes.

  **Re-runs and validation counts.** Estate 73.9 s (was 65.2 s), 11 checks
  before and after, all pass. Land-base filter 265.7 s (was 271.2 s), 15 checks
  plus the aggregate, all pass. Annualization 342.3 s (was 303.7 s), 44
  validation keys before and after, all pass. `ruff check --no-cache` with the
  project venv binary reports `All checks passed!`; `python -m py_compile` and
  `git diff --check` are clean. Durable reports updated:
  `notes/reports/national-block-estate-v2.md`,
  `notes/reports/p10.2-annualization.md` and its summary JSON,
  `notes/reports/p10.2-block-landbase-filter.md` and its summary JSON. #43, #44
  and #45 all stay open.

- **P10 code review: evidence labels, computed validations, estate volume tests,
  and a lint retraction (2026-12-08; no factor, area, volume, schedule,
  eligibility, rotation, or composition value changed; no supply total, no issue
  close, no tag, no merge, no `data` submodule pointer change).** A review of the
  P10.1/P10.2 implementation found three majors, seven minors, and three
  nitpicks. All are fixed in one commit, and the estate, the land-base filter, and
  the annualization were **re-run** afterwards.

  **Lint retraction.** The earlier P10.2a/P10.2b entries state that `ruff` was
  clean. **That claim was wrong and is retracted:** the bare `ruff` executable is
  not on `PATH`, so those runs were almost certainly made under an unrecorded
  narrower `--select`. Run with the project venv binary
  (`.venv/bin/ruff`, ruff 0.17.5) and the repository's real default rule
  selection — there is no ruff config in this repo and `--isolated` gives an
  identical result — the default invocation reported **one pre-existing
  `ISC004` (unparenthesized implicit string concatenation in a collection) at
  `workflows/national/rsyc_block_estate/report.py:199`**, which reproduces
  against `git show HEAD:workflows/national/rsyc_block_estate/report.py` and is
  therefore not caused by this work. It is fixed by parenthesising the
  concatenation (the safe form, not the unsafe autofix); the concatenated string
  is byte-identical and no rendered report line changed. The full P10 path set
  now reports `All checks passed!` under the default invocation.

  **M1 — evidence labels on unlabelled emitted tables.** `factors.csv` now
  carries `model_estimate`, `sensitivity_only`, `national_claim`,
  `policy_grade`, `supply_total_published` (`artifacts.py::_factor_row`,
  matching `estate.py`); the land-base province x ecoprovince table carries the
  same five labels (`build_block_landbase_filter.py::build_ecoprovince_table`);
  and the intermediate v2 reproduction is labelled **on a separate file**:
  `reproduced_v2_by_ecoprovince.csv` reproduces the published v2 format and is
  read back by `build_operable_proxy_v3.load_v2_cases`, so adding columns to it
  would break the reproduction, and it is left byte-identical (sha256
  `68dc1f19…` unchanged across the re-run). The labels are emitted on
  `reproduced_v2_by_ecoprovince_labelled.csv`. The estate report writer states
  that every emitted table carries the labels.

  **M2 — computed validations replace vacuous ones.**
  `{case}_blank_eligible_area_never_harvested` no longer records `"pass": true`
  with no computation: it now reports the blank cells checked (627,161), the
  harvest fragments checked (13,779,400), and the count of blank cells that
  reached the harvest unit (**0**).
  `reconciliation.factors_not_clipped_or_tuned` is computed from the factors —
  every factor is recomputed as `control_100 / composed_100` and compared with
  the published scalar, every cell with no composition must carry a factor of
  exactly 1, and no factor may sit exactly on a backbone bound. Both grains pass
  with `max_abs_factor_delta = 0.0` over 2,629 (`tile_species`) and 3,496
  (`tile_province_species`) recomputed cells. `factor_clipped_or_tuned` keeps
  its key name and is computed, not hardcoded.
  `shortfall_recorded_per_province` now verifies that **every province-period
  that ended below target has a recorded shortfall row** (51 / 60 / 69 gaps at
  100m / 119m / 150m, 0 unrecorded) and no longer raises `ValueError` on an
  empty frame. Two tests were rewritten: the operational-bound test now exercises
  the production `compose_curves` instead of a test-local helper (the shared
  helper was rewritten to call it too), and the cross-province test now
  independently recomputes every scheduled province volume from the ledger
  instead of echoing the hardcoded `national_fallback` parameter.

  **M3 — the estate volume path is tested.** New
  `tests/test_p10_estate_volumes.py` (10 tests) covers composed-curve
  evaluation, the fallback factor of exactly one, age-150 capping and flagging,
  `row_emitted` suppression, per-group weight sources, and `pattern_floor_applied`
  propagation, with tamper cases (a NaN control factor suppresses the affected
  block rows; a cell referencing an unknown block raises). Six mutations of the
  production code were applied and reverted to confirm the new tests fail when
  the behaviour they pin is removed.

  **Minors.** `pattern_floor_applied` is propagated into `estate_blocks` and the
  annualization ledger (0 floored events nationally, so no volume moves).
  The validation gate now runs **before** any artifact is written in both the
  estate CLI and the annualization `main`, so a failed build leaves no
  apparently-complete outputs. `_composition_source` returns `none` when a block
  has neither composition nor fallback area, which makes
  `coverage.every_block_has_a_composition_source` able to fail (0 such blocks
  nationally). `weight_source` in the estate summary is per group rather than
  the global vocabulary. `validate_replay_aggregates` uses a validated
  `one_to_one` **outer** merge with an explicit completeness assertion instead
  of an inner join and a left join with `fillna(0)`. `TileProductionLibrary.raw()`
  returns a copy, the dead `ROTATION_COLUMNS` constant is removed, and the stale
  "(v1)" package docstring is corrected.

  **Numeric inertness, verified after the re-runs (full float precision, not
  rounded):** national diagnostic volume 29,416,808,441.449642 m3 and
  71.5301236587108 m3/ha; block-frame area 411,250,630.32 ha; eligible area
  72,169,507.2546876 ha (`v3_core30`) and 73,200,962.7482928 ha (`v2_core30`);
  annual means 87,180,031.29706295 / 98,452,834.4582302 / 109,340,277.36632693
  m3/yr at 100m/119m/150m on `v3_core30`; factor distribution p10
  0.5955586418209814, median 0.9635772017899555, p90 1.2372321722045583, min
  0.17972405936607536, max 4.169697031969159, 646 cells outside 0.68-1.23.
  Every one is bit-identical before and after; the only differences in the
  captured summaries are the three runtimes.

  **Re-runs and validation counts.** Estate 65.2 s (was 89.9 s), 11 checks
  before and after, all pass. Land-base filter 271.2 s (was 263.5 s), 15 checks
  plus the aggregate, all pass. Annualization 303.7 s (was 323.5 s), 44
  validation keys before and after, all pass. Tests: 63 passed across
  `tests/test_national_block_estate_composition.py`,
  `tests/test_block_landbase_filter.py`, `tests/test_p10_annualization.py`, and
  the new `tests/test_p10_estate_volumes.py`. Durable reports updated:
  `notes/reports/national-block-estate-v2.md`,
  `notes/reports/p10.2-annualization.md` and its summary JSON,
  `notes/reports/p10.2-block-landbase-filter.md` and its summary JSON. #43, #44
  and #45 all stay open.

- **P10.2 evidence: the 13-jurisdiction THLB/operability source inventory
  (2026-12-08; documentation and metadata only — no dataset, factor, area, or
  code behaviour change; no supply total, no issue close, no tag, no merge).**
  Wrote `metadata/source-reviews/thlb-operability-13-jurisdictions.md` from
  external research performed 2026-12-08 for P10.2 (backbone G2): all 13
  provinces and territories with publisher/dataset, signal field, format,
  vintage, coverage, exact licence, access URL, legal-THLB-versus-proxy,
  verdict, and confidence, plus the verdict summary, the strongest-open-proxy
  note, the not-usable section for the access-restricted sources, and the
  research's gaps preserved unresolved. **Verdict counts: `usable_open` = 0;
  `access_restricted` = 2 (BC — legal TSR THLB, Access Only, "reproduction or
  distribution is not permitted without written permission"; NT — FVI on
  request/agreement); `open_but_not_legal_thlb` = 9 (SK, MB, ON, QC, NB, NS, PE,
  NL, YT); `none_found` = 2 (AB — no harvestable/operability signal verified;
  NU).** Under open-data-only, **no legal THLB is usable in any jurisdiction**,
  which is what makes the recorded G2 default — a documented operable proxy,
  `legal_thlb = false`, never labelled THLB — evidence-backed rather than a
  preference. Strongest jurisdiction-assigned open proxies: **ON `FORMOD=RP`**
  (production forest, protection excluded) and **SK Land Class**; every other row
  is an inventory a proxy must be derived from and requires field-level
  verification before use. Appended the evidence to
  `notes/adr/0011-p10-g2-land-base.md` as a §Context subsection and a
  **governance finding**: `misc.thlb.tif`, read by
  `workflows/national/assortments/bc_area_weights.py` for the **18,653,774 ha**
  BC THLB figure, has **no recorded licence, vintage, or access path anywhere in
  the repo**, and the upstream BC TSR THLB is Access Only — it must not be
  redistributed, the BC THLB figure must not be presented as an
  open-data-derived legal THLB, and this is a provenance defect to be resolved
  before any BC-THLB-labelled number is published. Recorded only: no change to
  `bc_area_weights.py` or to any BC artifact. ADR 0011 stays **proposed —
  requires maintainer approval**, with a 2026-12-08 Amendment entry.
  Reconciled `planning/p10-national-estate-supply-grade.md` (§2.2 first item
  met, §3.2 first criterion met, §6 deliverable ticked, Status row and §4 gate 2
  updated) and `ROADMAP.md` (P10 row status text). `metadata/source-inventory.csv`
  is **not** modified: its schema carries no parent/child linkage column, so it
  does not clearly support per-jurisdiction child rows. Every other open item
  stays open — the P10.1 factor gate, both proposed ADRs, and the three
  annualization maintainer decisions. No change to the `data` submodule pointer.
  #45 stays open.

- **P10.2 second half: the annualization rule on the P10 block-frame estate
  (2026-12-08; no supply total, no issue close, no tag, no merge).** Implemented
  the ADR 0012 recommended default and re-ran the estate under both backbone
  decisions. New `workflows/national/rsyc_block_estate/annualization.py` holds
  the P10 side of the join and `annualization_build.py` the assembly; the WS4
  whole-block scheduler of
  `workflows/national/facilities/ws4_sustainable_119m.py` is **called unchanged**
  (ten 10-year periods, 100-year horizon, rotation = integer age of maximum MAI
  clipped to 40-200 years with the floor flagged, longest-processing-time
  spread, whole blocks only, `national_fallback = False`). The yield layer is
  rebuilt from the published inputs with the P10.1 construction
  (`control_factor x composition_scale(a) x raw_ecodistrict(a)`, tile control
  curve for a `tile_fallback` composition) and is **verified against
  `national_rsyc_block_estate_v2`** before anything is scheduled: worst block
  difference **1.064e-12 m3/ha over 1,984,017 blocks**. Ages above the RSYC
  operational range (150 years) are evaluated at the bound and flagged, so the
  operational curve is flat above the bound. The harvest unit is a whole block
  and the harvested area of that block is its eligible land-base area; each
  contribution is netted down by its own cell's eligible fraction, so the
  fragment areas of a block sum exactly to the block's eligible area
  (worst block gap **0.0 ha**; eligible area conserved to **+0.0021 ha** against
  the land-base frame). A blank eligible area is never zero-filled and never
  harvested (627,161 cells, 9,591,992.64 ha of frame area).
  `v3_core30`: **734,008 eligible blocks, 13,779,400 fragments,
  72,169,507.26 ha**; `v2_core30`: the same blocks and **73,200,962.75 ha**.
  Result on `v3_core30` (annual means against the frozen provincial allocation):
  **100m 87.18 / 119m 98.45 / 150m 109.34 Mm3/yr** against 100.00 / 118.98 /
  150.00 Mm3/yr targets, i.e. the eligible land base does **not** sustain the
  119 Mm3/yr base. BC meets its frozen share; YT and NT overshoot their very
  small shares by the whole-block rule; AB, SK, MB, ON, QC, NB, NS, NL and PE
  record shortfalls in **every** period; PE and NU carry no eligible area at
  all. `v2_core30` is within 0.06 Mm3/yr of `v3_core30` at every level.
  Rotation is **never relaxed**: the used rotation equals the clipped raw MAI
  peak on every selected block, the raw peaks run **46-150 years**, and the
  40-year floor and the 200-year cap are both flagged and both applied **zero
  times**. Every emitted row carries `model_estimate`, `sensitivity_only`,
  `national_claim = false`, `policy_grade = false`,
  `supply_total_published = false`, `curve_evidence_tier`, `selected_level`,
  `control_total_source`, `control_factor`, `weight_source`, `area_basis` and
  `benchmark_status`. Artifacts under
  `data/derived/national/rsyc_block_estate_v2/annualization/` (schedule,
  selected-block ledger, period/province-period/annual/province harvest,
  shortfalls, rotation distribution, age-class harvest, replay reconciliation,
  level comparison, summary). New test module
  `tests/test_p10_annualization.py` (20 tests) covers the composed curves, the
  rotation rule, the eligible-estate contract, whole-block selection, the
  rotation floor, the no-cross-province-fallback rule, the replay
  reconciliation, and the row labels. Report:
  `notes/reports/p10.2-annualization.md` with
  `notes/reports/p10.2-annualization-by-province.csv` and
  `notes/reports/p10.2-annualization-summary.json`. Heavy artifacts stay in the
  `data` submodule. Both decision records remain **proposed**; #45 stays open.

- **P10.2 first half: backbone G2/G1 decision records and the per-block
  land-base filter (2026-12-08; no supply total, no issue close, no tag, no
  merge).** Wrote two decision records under the repo convention, both
  **proposed — requires maintainer approval** and explicitly not accepted:
  `notes/adr/0011-p10-g2-land-base.md` (backbone G2, land base) and
  `notes/adr/0012-p10-g1-aac-annualization.md` (backbone G1, AAC and
  annualization). Both disambiguate the numbering against
  `planning/scientific-model-recovery-plan.md`, which carries its own G0–G8
  ladder (its G1 is the quarantine/relabel ontology and its G2 is cheap LP
  sensitivity reconnaissance); the records are **backbone** G1/G2 of
  `planning/national-rsyc-backbone.md` §6. Recorded G2 defaults: report gross
  treed and the operable proxy separately; adopt v3 slope-adjusted `core30` as
  the proxy of record with v2 `screen_core30` as a labelled alternative; PE and
  NU flagged uncovered and never zero-filled; the outside-ecoprovince gap flagged
  and never nearest-filled; no invented netdown; `legal_thlb = false` always.
  Recorded G1 defaults: the WS4 whole-block scheduler is the annualization rule
  of record (ten 10-year periods, 100-year horizon, rotation = integer age of
  maximum MAI capped 40–200 with the 40-year floor flagged, longest-processing-time
  spread, whole blocks only, no cross-province fallback), targeting the
  118,977,339.1 m³/yr base with 100 and 150 Mm³/yr as bounds and 200 Mm³/yr
  still rejected. New build `scripts/national/build_block_landbase_filter.py`
  runs the v2/v3 screens on the **same 990 m block grid the block frame uses**,
  reuses `build_operable_proxy`, `build_operable_proxy_v2`, and
  `build_operable_proxy_v3` without reimplementing raster work, and **persists
  the per-block result** instead of aggregating it away
  (`block_id`/`cell_row`/`cell_col`, `screen_case`, `eligible_area_ha`,
  `coverage_status`, `weight_source`). Artifact `national_block_landbase_v1`:
  13,614,384 rows (6,807,192 cells x 2 cases), frame area conserved at
  411,250,630.32 ha, default `v3_core30` eligible **72,169,507.25 ha** and
  `v2_core30` **73,200,962.75 ha**, 627,161 cells blank (NU/PE no tenure
  coverage and outside-ecoprovince, never zero), 1,760,605 cells labelled
  `tenure_zero_share`, `legal_thlb = false` on every row. The published v2 and
  v3 province tables are reproduced from the same block counts to 3.7e-09 ha and
  7.5e-09 ha, and the 3,849,108.89 ha (`v2_core30`) / 3,842,166.92 ha
  (`v3_core30`) national deltas decompose exactly into "outside the block frame"
  and "outside-ecoprovince, flagged not nearest-filled" with a residual of at
  most 5.4e-06 ha. All 15 validation checks pass. New test module
  `tests/test_block_landbase_filter.py` (17 tests). Report:
  `notes/reports/p10.2-block-landbase-filter.md`, with
  `notes/reports/p10.2-block-landbase-by-province.csv` and
  `notes/reports/p10.2-block-landbase-summary.json`. Heavy artifacts stay in the
  `data` submodule and are not committed here. The annualization implementation
  and the estate re-run under both decisions are **not started**; #45 stays
  open.

- **P10.1 composition fidelity: true composition layer, re-run estate
  (2026-12-08; no supply total, no issue close).** Replaced the independently
  front-ended ecodistrict composition with a composition composed on **raw**
  curves in `workflows/national/rsyc_block_estate/`, so the front end applies to
  the control only: `pattern_d(a) = raw_ecodistrict_d(a) / raw_tile_control(a)`
  and `composed_d(a) = tile_front_control(a) * pattern_d(a)`. `raw_tile_control`
  is the raw curve of the same model the reconciliation selects as the control,
  recovered by `model_id` from
  `data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv`
  (`b1`-`b4` at ages 1-200 with the published RSYC evaluator; the tile front
  end's own `raw_volume` is not used because 1,159 published control curves
  carry `raw_precision = accepted_1dp`). The composition layer now reads
  `raw_volume` from
  `data/derived/national/rsyc_ecodistrict_front_end_v1/curves.json` and is never
  front-ended. The factor formula, the tile-fallback path, the fourth
  control-ladder rung, and the age-150 bound are unchanged; the raw control
  denominator is guarded to be positive with a documented floor of 1e-6 m3/ha
  and a `pattern_floor_applied` flag (0 cells triggered on this build). New
  artifact version `national_rsyc_block_estate_v2` (schema
  `national-rsyc-block-estate/2`); the v1 artifacts stay in place as the
  "before" record. **Before/after, grain `tile_species` (n 2,629):** factor min
  0.1785 -> 0.1797, p10 0.5952 -> 0.5956, median 0.9609 -> 0.9636, p90 1.5016 ->
  1.2372, max 5.1118 -> 4.1697, cells outside the backbone 0.68-1.23 range 1,026
  -> 646; relative RMSE 50/150 median 0.104949 -> 0.008378, p90 0.387201 ->
  0.047378, max 1.184349 -> 0.103188. Grain `tile_province_species` (n 3,496):
  factor p10 0.5877 -> 0.5979, p90 1.4906 -> 1.2656, outside 1,385 -> 915, RMSE
  median 0.095064 -> 0.008378. National diagnostic volume 30,094,253,374.79 ->
  29,416,808,441.45 m3 (73.18 -> 71.53 m3/ha). **Exit criteria: partly met.**
  The residual criterion is met in substance (0.574% median on the 1,615 control
  cells whose composition keys are all ecodistrict-level, 87.3% of area, against
  the backbone 0.6% reference); the factor p10/p90 criterion is **not met
  nationally** (0.5956 / 1.2372 against 0.84 / 1.08) because 1,014 control cells
  (12.7% of area) carry an ecoregion/ecoprovince/ecozone fallback composition
  key whose raw curve sits at a different level from the tile control. No
  clipping, tuning, or refitting anywhere; all 11 validation checks pass
  (area conservation, no uncovered area, age-100 residual 2.1e-16, control-cell
  closure 3.9e-16, factors not clipped or tuned). `volume_published` in the
  diagnostic volume tables is renamed `row_emitted` with an explicit note that it
  means "diagnostic row emitted", not "supply published";
  `supply_total_published` stays `false`. New test module
  `tests/test_national_block_estate_composition.py` (14 tests). Reports:
  `notes/reports/p10.1-composition-fidelity.md` and
  `notes/reports/national-block-estate-v2.md`. #44 stays open pending a
  maintainer decision on the fallback-key factor gap; no tag, no merge, no issue
  close.

- **P10 phase activation: national estate to supply grade (2026-12-08; no
  implementation, no supply total).** Activated phase P10 on branch
  `feature/p10-national-estate-supply-grade`, cut from
  `feature/national-block-estate-v1` at `8cec5e1`. Parent issue #43 with two
  native child sub-issues: **P10.1 #44** (composition fidelity: ecodistrict
  composition as a true composition layer) and **P10.2 #45** (land base and
  AAC/annualization decisions). Governing note:
  `planning/p10-national-estate-supply-grade.md`. Purpose: close the two gaps
  that keep `national_rsyc_block_estate_v1` a diagnostic standing-stock
  artifact. (1) Composition fidelity — the v1 estate reconciles two
  independently front-ended layers, which widens the control factor to p10
  0.5952 / median 0.9609 / p90 1.5016 (min 0.1785, max 5.1118, n 2,629) against
  the backbone 3.4 reference of range 0.68-1.23, p10 0.84, median 1.00, p90
  1.08, with age-50/150 relative RMSE median 0.104949; P10.1 replaces the
  independently front-ended ecodistrict composition with a true composition
  layer (raw ecodistrict relative pattern reconciled to the tile front-end
  control), with no clipping, tuning, or refitting of the factor. (2) Land base
  and annualization — the v1 estate applies no THLB filter, no operability
  filter, no AAC, and no annualization, and G1/G2 remain undecided in
  `planning/national-rsyc-backbone.md`; P10.2 inventories open THLB/operability
  sources per jurisdiction, writes the G2 land-base and G1 AAC/annualization
  decision records, and implements both on the block frame. **No supply total
  may be published until both children close and the maintainer approves**; the
  national aggregate remains `model_estimate` with `national_claim = false`,
  `policy_grade = false`, `sensitivity_only = true`, and
  `supply_total_published = false`. The four national estate branches
  (`feature/national-ecodistrict-composition-v1`,
  `feature/national-block-frame-v1`,
  `feature/national-control-reconciliation-v1`,
  `feature/national-block-estate-v1`) are unmerged predecessors and are not
  modified. No model, portal, WS4, chain, OSeCAN, or `data`-submodule change; no
  tag, no merge, no issue close.

## 2026-12-07

- **P9.3 QC taper-basis conversion (partial; 2026-12-07; no factor/lock).**
  Added the QC Schneider (2013) stem-taper conversion of the RSYC total-volume
  curves to a QC stem-only, under-bark 9.0 cm merchantable basis. Source tree
  list: `data/derived/national/bucking/qc_pep_validation_v0/tree_list.csv`;
  taper registry:
  `workflows/national/bucking/rules/qc_schneider2013_taper.csv`. For every
  measured PEP tree, total stem volume uses
  `taper.total_volume_m3(dbh_cm, height_m, stump_height_m=0.15)`; `h9` is the
  under-bark 9.0 cm height by bisection; merchantable volume uses
  `taper.volume_between_m3(dbh_cm, height_m, 0.15, h9)`, with
  `0 <= merch <= total`. Expansion weights `expansion_factor_stems_ha` are
  applied. 7,767 trees are tapered; 245 are below 9 cm under-bark at 1.3 m
  (merch = 0) and 415 use the endpoint-epsilon total-volume retry. Weighted
  taper ratios: **spruce_fir 0.886815** (7,001 trees), **deciduous 0.915196**
  (737), **conifer_mixed 0.955862** (29); pine/larch are not available because
  no PEP taper species exist in the tree list. The P9.3 curve comparison now
  uses `curve_merch_9 = curve_at_group_cmai * taper_ratio` and
  `ratio_taper = vmb_ha / curve_merch_9`. Stocked taper-basis ±10 medians:
  spruce_fir **1.8341** (area-weighted median 1.8501, total ratio 1.8459);
  deciduous **1.1855** (area-weighted median 1.1874, total ratio 1.1552).
  Total-basis diagnostics remain 1.6265/1.0849 and are not calibration
  targets. The taper conversion does **not** close the gap; it widens the
  ratio because the stem-only under-bark taper lowers the curve denominator.
  Status `qc_taper_stem_merch_9cm_partial`, conversion applied true,
  like-for-like false, gate eligible false. Residual caveat: VRI `vmb_ha`
  includes branches and uses a 9.0 cm outside-bark top while the taper is
  stem-only under-bark; the stump is 0.15 m in both. This is a partial basis,
  not a full like-for-like calibration. No factor, scaling, tag, lock, or
  merge; P9.4 remains blocked pending user review. Durable report:
  `notes/reports/p9.3-qc-vri-check.md`; taper outputs under
  `tmp/qc_yield/qc_taper_basis/` (untracked). No model, portal, WS4, chain,
  OSeCAN, or data-submodule change.

- **P9.3 QC VRI/RSYC ratio corrected to a mixed-basis diagnostic (2026-12-07;
  no gate).** The stocked 1.6265/1.0849 ratios compare QC VRI gross
  merchantable volume directly with RSYC total volume. They are **not
  like-for-like**, are **invalid for the P9.3 gate**, and must not be used for
  lock or any factor. Summary status is
  `not_like_for_like_mixed_basis_diagnostic`; `basis.conversion_applied=false`,
  `basis.like_for_like=false`, `basis.gate_eligible=false`, and `decision_gate`
  is `not_estimable_without_qc_basis_conversion`. BC used a BC-specific PSP
  conversion (7.5 cm whole-stem gross to net 12.5 cm); QC has no equivalent
  conversion. The national RSYC curve basis is the same for BC and QC; the
  difference is the VRI basis/conversion. The stocked/all-stand tables remain
  as diagnostics, with the stock/etage join and counts unchanged. No factor,
  scaling, or basis conversion is applied; the candidate spruce_fir factor
  1.6131 remains stopped/superseded; P9.4 is blocked and not locked. Durable
  report: `notes/reports/p9.3-qc-vri-check.md`; governing method notes:
  `planning/p9-qc-method-notes.md`. No model, portal, WS4, chain, OSeCAN, or
  data-submodule change; no tag, merge, or issue close.

## 2026-12-06

- **P9.3 BC-style stocked crown-closure filter (2026-12-06; awaiting review).**
  The P9.3 group CMAI-window decision gate is now computed on the stocked
  subset, not all matched polygons. Stocked is the BC analogue
  `dendro_pee_tiges_ori.st_ha >= 15` on the `cat_co_cmp='TOT'` row and
  dominant-storey `etage_ori.densite >= 30`. `etage_ori` is joined to
  `pee_ori.et_domi` when that storey is present; otherwise the maximum
  `densite` row for the polygon is used. Ties are broken by null-last
  `densite` descending, `etage`, and `fid`; the ranked join returns one row
  per polygon. `qc_pilot.load_ieqm` now carries `st_ha`, `et_domi`, `etage`,
  `densite`, and `etage_source`; no polygon is duplicated. Counts: 119,243
  eligible / 672,425.7 ha; 112,441 stocked / 633,479.8 ha; excluded 5,311
  low basal area (31,408.8 ha), 1,104 low crown closure (5,358.1 ha), 387 both
  (2,179.0 ha), 0 missing; marginal 5,698 any low basal area and 1,491 any low
  crown closure. The etage join is exact for 2,589 polygons, max-densite
  fallback for 220,230, and missing for 34,173 across the full sample.
  Stocked group CMAI ±10 decision ratios: spruce_fir (CMAI 85) 6,979 polygons
  / 40,868.9 ha, median 1.6265, p10 1.0241, p90 2.2481, area-weighted median
  1.6407, total ratio 1.6370; deciduous (CMAI 60) 5,946 polygons / 36,061.8
  ha, median 1.0849, p10 0.6981, p90 1.4814, area-weighted median 1.0867,
  total ratio 1.0572. Stocked ±5: spruce_fir median 1.6500, total ratio
  1.6586; deciduous 19 polygons, median 1.2729, total ratio 1.2572. Stocked
  ±20: spruce_fir median 1.7665, total ratio 1.7616; deciduous median 1.0851,
  total ratio 1.0582. All-eligible/unstocked diagnostics at ±10: spruce_fir
  all 7,356 polygons, median 1.5999, total ratio 1.5954, unstocked-only 377
  polygons, median 0.6256, total ratio 0.7444; deciduous all 6,118 polygons,
  median 1.0756, total ratio 1.0478, unstocked-only 172 polygons, median
  0.5760, total ratio 0.6603. The unstocked ratios are diagnostic only; the
  stocked ratios are the gate. The earlier candidate group-level spruce_fir
  factor 1.6131 is stopped and not applied; `tmp/qc_yield/qc_group_adjusted/`
  is marked superseded/unadjusted. Base curve hashes unchanged; no
  per-polygon factor, scaling, or basis conversion; P9.4 lock not started.
  Durable report: `notes/reports/p9.3-qc-vri-check.md`. No model, portal, WS4,
  chain, OSeCAN, or data-submodule change; no tag, merge, or issue close.

- **P9.3 group CMAI-window decision gate and review hardening (2026-12-06;
  awaiting review).** The P9.3 decision gate is now the group CMAI-window
  level check, not the age-100/class tables. The group targets are
  **spruce_fir 85**, **deciduous 60**, pine 60, larch 90, conifer_mixed 60;
  **spruce_fir and deciduous are the decision groups**, primary window **±10
  years**, with ±5/±20 sensitivity. For each eligible polygon,
  `curve_at_group_cmai = np.interp(group_target_cmai, 1..200,
  chosen_volume)` and `ratio_at_group_cmai = vmb_ha / curve_at_group_cmai`.
  Primary ±10-year result: spruce_fir 7,356 polygons / 42,863.8 ha, median
  1.5999, p10 0.9240, p90 2.2337, area-weighted median 1.6131, total ratio
  1.5954; deciduous 6,118 polygons / 36,946.6 ha, median 1.0756, p10 0.6827,
  p90 1.4759, area-weighted median 1.0807, total ratio 1.0478. ±5 sensitivity:
  spruce_fir 5,649 polygons / 33,016.7 ha, median 1.6157, total ratio 1.6090;
  deciduous 20 polygons / 152.2 ha, median 1.3119, total ratio 1.2632 (thin
  window because 20-year class midpoints leave few stands within 55-65).
  ±20 sensitivity: spruce_fir 30,881 polygons / 191,087.8 ha, median 1.7448,
  total ratio 1.7276; deciduous 6,207 polygons / 37,444.8 ha, median 1.0762,
  total ratio 1.0487. Supporting ±10 groups: pine 882 polygons, median 2.4434,
  total ratio 2.3421; larch 0; conifer_mixed 278 polygons, median 1.1084,
  total ratio 1.1070. The at-VRI-age, exact age-100 (median 1.4537, n=185),
  and age-class-90/110 tables are supporting diagnostics only; class 110
  remains empty in the 21M sample. New decision plot:
  `tmp/qc_yield/qc_vri_level_check/qc_vri_cmai_window.png` (display-clipped
  0-4, statistics unclipped).
  Review hardening in `qc_vri_level_check.py`: assigned UIDs are checked
  against the 674-curve catalogue with an `assigned_uid_missing` exclusion
  path; class-90/110 rows are asserted at age 90.0/110.0; catalogue size and
  200-point chosen arrays are asserted before interpolation/V100; `superficie`
  is required finite and non-negative; cohort loss counts are broken down by
  `no_volume`, `no_age`, `curve_zero_at_vri_age`, and `curve_zero_v100`.
  P9.2 `qc_front_end_check.py` now checks `J = argmax(raw_volume)+1`
  (660/674 match; 14 mismatches, all labelled `construction=fixed_join`),
  requires `c2_gap_at_J >= 0` (674/674), and cross-checks metrics/prior
  `prior_area` (674/674 match; max absolute difference 4.84e-7 ha). Raw curve
  hashes unchanged; no curve arrays written; no factor, scaling, or basis
  conversion; P9.4 lock not started. Durable P9.3 report:
  `notes/reports/p9.3-qc-vri-check.md`; P9.2 report:
  `notes/reports/p9.2-qc-front-end.md`. No model, portal, WS4, chain, OSeCAN,
  or data-submodule change; no tag, merge, or issue close.

- **P9.3 QC VRI level check completed (2026-12-06; awaiting review).**
  New `workflows/national/vri_calibration/qc_vri_level_check.py` reuses only
  the join helpers from `qc_pilot.py`; the basis conversion is quarantined and
  `convert_and_score`/`load_basis` are not called. It joins the QC 21M IEQM
  sample to the 674 front-ended curves and reports only the at-VRI-age ratio,
  the exact age-100 ratio, and age-class-90/110 ratios at their own midpoint
  ages, with no factor, scaling, or conversion. Result: 256,992
  polygons / 1,747,151.9 ha; 189,818 positive `vmb_ha`; 119,243 matched and
  eligible (672,425.7 ha, 46 unique curves); 67,174 `no_volume` and 70,575
  `no_age` exclusions. At-VRI-age median 2.2272, p10 1.1151, p90 3.8647,
  mean 2.4981, area-weighted mean 2.4339, area-weighted median 2.1845; total
  VRI 85.188 Mm3 vs curve 42.811 Mm3, total ratio 1.9899. Exact age 91-110:
  215 meet the definition, 185 eligible (1,124.2 ha), median 1.4537, p10
  0.9934, p90 1.9052, total ratio 1.4018. Age-class 90 at midpoint 90 (not
  age-100): 4,467 polygons (27,183.6 ha), median 1.3182, p10 0.6937, p90
  2.0421, area-weighted median 1.3295, total ratio 1.2973. Age-class 110 at
  midpoint 110 (not age-100): zero polygons in the sample; the empty cohort is
  reported as zero and is not pooled. This corrects the earlier draft, which
  compared the class-90/110 volumes to V100; the class cohorts are now
  compared with the chosen curve at their own midpoint ages and are not
  age-100 proxies. The exact cohort is small and clusters at ages
  94/102/104 because `cl_age` class midpoints take precedence over
  `an_origine`; the sample selects 46 of the 674 curves. VRI `vmb_ha` is gross
  merchantable and RSYC is total volume, so the ratio is a level check only,
  not a basis-corrected validation, and no conversion is applied. Input
  SHA-256 unchanged: `curves.json`
  `4be0a31a1ece9f27e5301cd94e2113845f0cb530e731fae779c81abb563e163b`, raw
  catalogue
  `43ccb6386ed78f89eacf68a0cfec27dda8704a740965948b9326485a16b3a6f1`. Ruff and
  py_compile pass. Durable report: `notes/reports/p9.3-qc-vri-check.md`;
  machine outputs under `tmp/qc_yield/qc_vri_level_check/`
  (`qc_vri_join.parquet`, `qc_vri_level_summary.json`,
  `qc_vri_level_table.csv`, `REPORT_qc_vri_level_check.md`, and
  `qc_vri_level_check_panels.png`; tmp stays untracked). No model, portal,
  WS4, chain, OSeCAN, or data-submodule change; no lock, tag, merge, or issue
  close.

- **P9.2 reset to QC front-end scope and verified the curves (2026-12-06).**
  The governing P9 scope was corrected from Option A per-polygon calibration to
  the BC front-ended RSYC method for QC. The plan and roadmap now define
  P9.2 as QC front-end verification, P9.3 as the QC VRI level check, P9.4 as
  lock, and P9.5 as closeout; there is no basis conversion, curve scaling,
  provincial scale-out, tag, or merge. New standalone verifier
  `workflows/national/vri_calibration/qc_front_end_check.py` checks the existing
  674-curve payload against `tmp/qc_yield/qc_tail_closure/curves.json`,
  `tmp/qc_yield/qc_tail_closure/metrics.csv`, and
  `tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv`. Result
  `pass_with_labelled_exceptions`: 674/674 unique curves with 200 finite
  non-negative points; 674/674 raw backend exact from J and `raw_exact` true;
  674/674 C2 at J within 1e-8; inflections 2: 470, 3: 143, 4: 53, 6: 7, 8: 1;
  **61** labelled `proxy_flag=inflection_count` curves and **14** labelled
  `construction=fixed_join` curves; 674/674 `valid` and `status=valid`; no
  chosen CMAI age in 2/20/24; 531 type-ecologique targets and 143 documented
  group-province fallbacks (85 `pep_domain_plots_lt_100`, 58 `no_pep_domain`);
  47 stale embedded `curves.json.metrics.valid` fields reported while the
  authoritative `metrics.csv` and `tail_status` are valid. V100 chosen/raw
  median 0.9776, p10 0.7621, p90 0.9915; signed CMAI error median 0, p10 -1,
  p90 +1; absolute error p90 4, max 18; 418 exact, 624 within 5 years, 644
  within 10, 674 within 20. Raw QC catalogue SHA-256
  `43ccb6386ed78f89eacf68a0cfec27dda8704a740965948b9326485a16b3a6f1`
  and `curves.json` SHA-256
  `4be0a31a1ece9f27e5301cd94e2113845f0cb530e731fae779c81abb563e163b`
  are unchanged; no curve arrays were written. Ruff and py_compile pass.
  Durable report: `notes/reports/p9.2-qc-front-end.md`; machine outputs:
  `tmp/qc_yield/qc_front_end_check/{summary.json,metrics.csv,REPORT.md}` (tmp
  stays untracked). The earlier P9.2 Option A/BFEC-net/gross-QC/BC-proxy
  entries and outputs below are retained as a quarantined diagnostic negative
  result, not calibration and not inputs to P9.3/P9.4. No model, portal, WS4,
  chain, OSeCAN, or data-submodule change; no tag, merge, or issue close.

- **P9.2 QC pilot rerun on the BFEC net/gross basis (2026-12-06; quarantined
  diagnostic).** The QC
  path now uses `basis_source = qc_bfec_net_gross` instead of the BC 12.5/7.5
  proxy. QC `vmb_ha` is gross merchantable 9.1 cm before defect; BFEC `.con`
  fixes `FCT_RED_* = 1.06383` (4% decay + 2% non-use; `gross = net / 0.94`),
  so `VRI_net = vmb_ha / 1.06383`. The curve is treated as BFEC net
  merchantable and used as-is; the BC 12.5/7.5 ratio is not applied. Result:
  factor median 2.053, p90 3.567, 52.5% above 2, 16.7% above 3, 0.86% at the
  10 cap; VRI net 80.077 Mm3; curve unscaled 42.811 Mm3, scaled 79.911 Mm3 at
  the VRI age and 129.420 Mm3 at rotation. Comparison runs: gross-QC median
  2.251 / p90 4.052 / VRI 84.847 Mm3; BC proxy median 2.650 / p90 5.810 /
  VRI 55.659 Mm3. **Open basis flags:** the BFEC net top diameter is
  undocumented (VRI gross 9.1 cm; the 6% is net/gross, not a top conversion;
  not net 12.5 cm), and the 46 curves selected by this sample are local PEP
  total-volume curves (`bfec_merchantable_prior=false`), so the run compares
  VRI net merchantable with curve total volume and is a basis-mismatch
  diagnostic. Raw QC curve SHA-256 is unchanged; ruff and py_compile pass.
  Implementation: `workflows/national/vri_calibration/qc_pilot.py`; outputs:
  `tmp/qc_yield/p9_qc_pilot_bfec/`; committed report:
  `notes/reports/p9.2-qc-pilot.md`; committed summary:
  `notes/reports/p9.2-qc-pilot-summary.json`; committed ratio table:
  `notes/reports/p9.2-qc-ratio-table.csv`. No model, portal, WS4, chain,
  OSeCAN, or data-submodule change; no tag or release. P9.3-P9.5 not started.

- **P9.2 QC net 12.5 cm field audit (2026-12-06; quarantined diagnostic).**
  The 21M IEQM GeoPackage
  (13 attribute tables, 3 feature tables, 12 views), the PEP GeoPackage (20
  attribute tables, 3 feature tables), all 53 BFEC `.yld`/`.con` files, and the
  committed BFEC curve extract were audited for `defect`, `defaut`, `perte`,
  `qualite`, `classe_qualite`, `vol_net`, `volume_net`, `vmb_net`, `dwb`,
  `top`, `diam_tige`, `cl_diam`, `diam_cime`, `stump`, `souche`, `decay`,
  `carie`, `bris`, and `waste`. No source has a populated net-volume or
  top-diameter field that can support a net 12.5 cm / gross 9.1 cm ratio. The
  IEQM tree table is gross volume plus DBH (`dhpq`, `vmb_ha`, `vmb_tige`);
  `cl_dhp` is a DBH class, `b_arbv_souche` is stump biomass, and `in_son_boi`
  is a sampling indicator; the `cat_co_cmp` components (ESS/GAT/TES/EXP/TOT)
  are alternative decompositions of the same gross volume, not additive defect
  components. PEP `dendro_arbres` has qualitative defect fields
  (`defaut`, `defautbas`, `defauthaut`, `hauteurdef`, `dic`, `hauteurdic`,
  `cl_qual`, `prio_recol`) but `vmb_tige`/`vmb_ha` are 100% null and there is
  no top-diameter field; `htboisoeuv` is usable-wood height, not a top
  diameter. BFEC has `yV_S` merchantable volume and `yVbo` sawtimber volume in
  20/53 `.yld` files, but no defect/top/net field; `FCT_RED_* = 1.06383` is a
  fixed 4% decay + 2% non-use net-to-gross constant, not a 12.5 cm conversion.
  Result: `qc_net_12_5` was not run and no net ratio was derived; the gross
  `qc_derived_12_5` basis remains the only QC-derived basis, and `bc_psp_proxy`
  remains the comparison. Audit implementation:
  `workflows/national/vri_calibration/qc_net_field_audit.py`; committed
  outputs: `notes/reports/p9.2-qc-net-field-audit.{json,csv}`; report and
  `p9.2-qc-ratio-table.csv` annotated `net_12_5_status=not_derived`. Raw QC
  curves and the existing pilot results are unchanged; no model, portal, WS4,
  chain, OSeCAN, or data-submodule change.
- **P9.2 QC-derived 12.5 cm basis ratio rerun (2026-12-06; quarantined
  diagnostic).** The QC 21M
  IEQM tree table (`dendro_pee_tiges_ori`, `cat_co_cmp = 'ESS'`, exact
  `dhpq`, `tige_ha`, `vmb_tige` / `vmb_ha`) now supplies the pilot basis
  ratio: gross 9.1+ volume held by trees with DBH >= 12.5 cm, by species
  group and BC volume class, area-weighted. The result is a **gross
  DBH-threshold share**, not a net 12.5 cm top/defect conversion; the IEQM
  tree table has no defect/net volume field. 52 cells (20 observed, 2
  low-support carried forward, 30 empty carried forward), 683,187
  polygon-group rows / 1,848,321 tree records; all-species pooled ratio
  0.9767. The pilot was rerun with `basis_source = qc_derived_12_5`:
  119,243 eligible polygons / 672,425.7 ha; factor median 2.251, p90 4.052,
  60.3% above 2, 23.5% above 3, 0.93% at the 10 cap; VRI 12.5 basis
  84.847 Mm3; scaled 84.618 Mm3 at the VRI age and 140.624 Mm3 at rotation.
  The BC proxy comparison run is retained: factor median 2.650, p90 5.810,
  VRI 55.659 Mm3, scaled 55.179 Mm3 at age and 105.730 Mm3 at rotation.
  Raw QC curve SHA-256 is unchanged; area, gross volume, factor range, and
  no-NaN checks pass. Implementation:
  `workflows/national/vri_calibration/qc_tree_ratio.py` and
  `workflows/national/vri_calibration/qc_pilot.py`; outputs:
  `tmp/qc_yield/p9_qc_pilot/`; committed report:
  `notes/reports/p9.2-qc-pilot.md`; committed QC ratio table:
  `notes/reports/p9.2-qc-ratio-table.csv`. No model, portal, WS4, chain,
  OSeCAN, or data-submodule change; no tag or release. P9.3-P9.5 not
  started.
- **P9.2 QC basis-conversion pilot completed (2026-12-06; quarantined
  diagnostic).** Option 1
  (documented, non-province-specific basis conversion) was approved after P9.1
  review, with QC first. The pilot joins the 21M IEQM sample to the final 674
  QC curves by BEC, species group, `type_ecologique`, and age; converts
  `vmb_ha` gross 9.1 cm to net 12.5 cm with the flagged `bc_psp_proxy` (BC PSP
  12.5/7.5 ratio table, 52 cells / 21,066 visits); and applies
  `clip(VRI_net/curve_net, 0, 10)`. Results: 256,992 polygons / 1,747,151.9 ha;
  119,243 eligible polygons / 672,425.7 ha (60.4% of the volume-bearing area);
  factor median 2.650, p90 5.810, 69.1% above 2, 40.0% above 3, 2.13% at the
  10 cap; VRI net 55.659 Mm3; scaled 55.179 Mm3 at the VRI age and 105.730 Mm3
  at rotation. Raw QC curve SHA-256 is unchanged; area, gross volume, factor
  range, and no-NaN checks pass. Implementation:
  `workflows/national/vri_calibration/qc_pilot.py`; outputs:
  `tmp/qc_yield/p9_qc_pilot/`; committed summary:
  `notes/reports/p9.2-qc-pilot.md`. No model, portal, WS4, chain, OSeCAN, or
  data-submodule change; no tag or release. P9.3-P9.5 not started.
- **P9 activated: national VRI-calibrated yield layer (2026-12-06).** Parent
  issue #40 and child issue #41 (P9.1) were created; branch
  `feature/p9-national-vri-calibrated-yield` was opened from `main`. P9 extends
  the accepted Option A stand-level calibration to every Canadian jurisdiction
  with a usable VRI, using the national RSYC curve set as-is and no
  province-specific PSP/curve fitting. The scaler is
  `clip(VRI net merchantable 12.5 cm / curve net merchantable 12.5 cm at VRI
  age, 0, 10)` applied in the WS4/estate only. Planning:
  `planning/p9-national-vri-calibrated-yield.md`; roadmap section
  "Phase 9: National VRI-Calibrated Yield Layer". No model, portal, WS4, chain,
  OSeCAN, or data-submodule change; no tag or release.
- **P9.1 VRI inventory completed (2026-12-06).** `notes/reports/p9.1-vri-inventory.md`
  records all 13 jurisdictions and their VRI/forest-inventory layers, volume
  fields, years, licenses, coverage, and Option A usability. BC is the only
  jurisdiction with the exact net merchantable 12.5 cm basis and stand age in
  the repository evidence (P4 baseline: 1,647 keys / 598 curves). QC
  (`vmb_ha`) is gross merchantable at 9.1 cm; SK (`GMVOL8`) is gross
  merchantable at 8 cm; NS (`TOTMRVOL`) is merchantable with no documented
  net/top-diameter basis and no age; PE (`gtv`) is gross total. AB, MB, NL, and
  NT lack stand-level volume; ON is access-gated; NB and YT are referenced but
  not inventoried in the repository; NU has no territorial inventory. No
  downloads and no model, portal, WS4, chain, OSeCAN, or data-submodule change.
  P9.2 remains blocked pending P9.1 review and a jurisdiction/basis decision.

- **P4 merged and closed (2026-12-06).** PR #38 squash-merged to `main` as
  `8c52cec504422aec76a8c1322112554cc4a66c2e` (P4.5 + P4.6). The merged scope
  is BC v4.21 485/485 operational, QC unchanged at v4.16 156/362/156, the
  final BC RYSC layer 1,647 keys / 598 curves, the accepted Option A
  stand-level scaler, the 9-TSA gap layer (262 keys: 239 resolved / 23
  no-source), 62 above-raw-max CMAI targets (6 resolved / 56 unreachable), and
  133 `no_stocked_subset` keys. Parent #32 was closed as completed and the
  feature branch was deleted locally and on origin. Docs reconciled in
  `ROADMAP.md`. Residual red is unchanged: 4 pre-existing full-suite failures
  and no CI workflows/runs. No tag or release.
- **P4.6 open items closed (2026-12-06).** Four follow-on gaps are now
  explicit. (1) The 133 keys with no stocked VRI subset carry
  `stocked_status=no_stocked_subset`, `stocked_area_ha=0`, and
  `stocked_ratio=null` (not 0); the page shows “No stocked subset;
  stand-level scaled curve only.” and `check_bc_delivery.py` permits a null
  stocked ratio only for that status. (2) A separate 9-TSA VRI gap layer
  covers all 51,200 unmatched rows / 455,143.2 ha at 262
  `tile|BEC|species_group` keys: 239 keys / 50,685 rows / 450,318.6 ha resolve
  with raw RSYC + 485 front/J/s + PSP 12.5 cm net scaler; 23 keys / 515 rows /
  4,824.6 ha remain `no_rysc_source` (`no_rysc_target`; IMA/BG/BAFA or raw
  CMAI < 20); 239/239 resolved curves pass the four hard checks; 0 VDYP donors.
  (3) Of 62 above-raw-max CMAI targets, 6 resolve at a more specific
  ecodistrict/ecoregion stratum and 56 are `cmai_target_unreachable` with the
  target unchanged (gap 1–79 yr, median 23, total 1,345); the retry is
  diagnostic only. (4) `stocking_summary.json`/`REPORT_stocking.md` now carry
  an area-weighted factor distribution for 101 species-group × BEC cells
  (mean/median/p10/p90, share >2/>3), with a compact species-group table on
  the page. The 1,647-key payload, 598 curve arrays, delivered 9-TSA curves,
  485 base, and live BC v4.21 are unchanged. New artifacts:
  `scripts/build_nine_tsa_gap.py`, `scripts/retry_above_raw_max_targets.py`,
  `scripts/publish_nine_tsa_gap_summary.py`,
  `tmp/bc_all/vri_full_join/nine_tsa_gap/`,
  `notes/reports/p4.6-cmai-target-disposition.md`. Gate/QC/ruff evidence is in
  `EVIDENCE_LOG.md`.
- **P4.6 stocking scaler Option A accepted (2026-12-06).** Keep the raw RSYC
  curves exact; apply the stand-level calibration in the WS4/estate only. The
  factor is `VRI net merchantable 12.5 cm / curve net merchantable 12.5 cm at
  VRI age`, bounded 0–10; factors above 2 are explicit, not a defect. Full
  frame (4,240,756 polygons / 47,523,330.7 ha; 1,647 keys; 598 curves):
  area-weighted factor median 1.545744, above 2 36.5759% of area, above 3
  18.3793%, at the 10 cap 1.9165%. Scaled estate merchantable is 9,574.549
  Mm3 at the VRI age vs. VRI 9,644.462 Mm3 (scaled/VRI 0.9928), and
  12,165.506 Mm3 at the WS4 rotation (1.2614× the current VRI). This is the
  national extension mechanism for provinces with VRI but no PSP/curve data:
  it uses observed VRI volume, not province-specific curve fitting. All 598
  `raw`/`chosen`/`J` arrays are unchanged; no payload, model, data-submodule,
  or live BC v4.21 change. Page/JS cache-bust `final-20261206g`; gate/QC/ruff
  evidence is recorded in `EVIDENCE_LOG.md`.
- **P4.6 stocking scaler basis corrected to 12.5 cm net.**
  `scripts/apply_stocking_scaler.py` no longer applies the Boudewyn et al.
  (2007) Table 14 total-to-merchantable fraction to the 7.5 cm whole-stem
  curve total. Table 14 expects a full live-tree total; the curve is already a
  7.5 cm whole-stem volume, so the old conversion double-counted the
  non-merchantable top. The new `workflows/national/biomass/merchantable_12_5.py`
  applies the observed BC PSP basis ratio
  `VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5)` by species group and whole-stem
  volume class (30 cm stump, 10 cm top DIB, BEC decay/waste/breakage). TSA 08
  audit: VRI 559.137 Mm3; `scanfi_merch` 545.077 (0.9749); `schema_merch`
  429.584 (0.7683); old curve B14 289.187 (0.5172); corrected curve PSP
  327.228 (0.5852). Full frame: VRI 9,644.462 Mm3; corrected curve merch
  6,041.951 (0.6265); scaled 5,134.131 (0.5323); 70.0234% of area capped;
  no-factor 0. Stocked subset (CC >= 30, BA >= 15): scaled/VRI 0.5119;
  high-volume (VRI >= 150): 0.4895. The remaining gap is the curve level, not
  the conversion basis; the factor cap is not raised. Payload adds a top-level
  `stocking` basis block and the gate checks it; page/JS cache-bust
  `final-20261206d`. Gates: `scripts/check_bc_delivery.py` exit 0; pytest 65
  passed; `scripts/check_qc_proxy_flags.py` exit 0; ruff exit 0 (changed
  files). v3.10 estate join rerun, 40 checks all_pass=True; no curve array
  changed.
- **P4.6 per-polygon stocking scaler applied to the final BC RYSC layer.**
  `scripts/apply_stocking_scaler.py` reads the 4,240,756 eligible VRI
  polygons, interpolates the current `chosen` curve at the clipped 1–200 VRI
  age, converts the curve total to merchantable with the Boudewyn et al.
  (2007) Table 14 fraction used by the v3.10 `build_merch_curves`, and applies
  `stocking_factor = clip(VRI net merchantable 12.5 cm / curve merchantable at
  VRI age, 0, 1)` to the whole curve. Area-weighted factor mean 0.884597,
  median 1.000000, p10 0.478413, p90 1.000000; 72.5719% of area capped at
  1.0; 0.1450% no-factor. Estate merchantable at the VRI age: 5,883.733 Mm3
  unscaled -> 4,980.465 Mm3 scaled (-903.269 Mm3, -15.3500%); at the WS4
  maximum-MAI rotation (40–200 cap): 6,314.511 -> 5,413.676 Mm3
  (-900.835 Mm3). VRI net merchantable is 9,644.462 Mm3; unscaled/VRI 0.6101,
  scaled/VRI 0.5164. Every one of the 598 current curves is unchanged; the
  payload adds `stocking_factor`, `scaled_curve_at_vri_age`,
  `scaled_merch_at_rotation`, and rotation metadata per key, and the explorer
  draws the stocking-scaled series. Page/JS cache-bust `final-20261206c`.
  Gates: `.venv/bin/python scripts/check_bc_delivery.py` exit 0; pytest 59
  passed; `scripts/check_qc_proxy_flags.py` exit 0; ruff exit 0. Outputs:
  `tmp/bc_all/vri_full_join/stocking/scaled_polygon_join.parquet`,
  `stocking_summary.json`, `stocking_curve_metadata.csv`,
  `REPORT_stocking.md`. No curve refit, no VDYP curve, no data-submodule or
  live BC v4.21 change.
- **P4.6 H4/SBPS pine keys use the local H4 tile PINU.CON curve.**
  `H4|SBPS|PINU.CON` and any `H4|SBPS|pine` group key now attach
  `rsyc_volume_national_tile_pinu_con_h4` (uid 900560) with source label
  `tile_exact` and note `tile_model_no_bec`. The RSYC catalogue has no BEC
  field, so this is a tile-level H4 pine model, not an SBPS-specific fit.
  Only the H4 key record changes: stocked ratio 1.7613 -> 1.0499,
  whole-key ratio 2.9808 -> 1.9214, high-volume ratio 0.9586 -> 0.6355,
  curve 2098 -> `rsyc_volume_national_tile_pinu_con_h4`. The source mix moves
  by the H4 area only: `tile_exact` 638 keys / 28,934,974.3 ha / 60.8858%,
  `cross_tile_exact` 320 keys / 5,204,915.5 ha / 10.9523%; 1,647 keys,
  0 unmatched, 100% RYSC. Referenced curves 598 (485 base pool, 353
  referenced; +1 local H4). Coverage, page source mix, panels, and the H4 key
  diagnostic are updated. Cache-bust `final-20261206b`. Gates:
  `.venv/bin/python scripts/check_bc_delivery.py` exit 0, pytest 65 passed,
  QC proxy exit 0, ruff exit 0. No other curve record changed.
  Replaced the whole-key mean ratio as the primary VRI comparison in
  `ui/public/data/yield_curves/final_bc_layer.json` and the review page. The
  stocked subset is `BASAL_AREA >= 15 m2/ha` and `CROWN_CLOSURE >= 30%`;
  1,514/1,647 keys have a stocked subset (35,310,229.8 ha, 74.3008%). Added
  `stocked_area_ha`, `stocked_pct`, `stocked_age_median`,
  `stocked_volume_median`, `stocked_curve_at_age`, `stocked_ratio`,
  `high_volume_ratio`, and `sparse_share_pct`, plus all-eligible and stocked
  median/p10/p90 diagnostics. Whole-key fields are retained as sparse-stand
  diagnostics. 155 keys / 109 curves have a stocked ratio > 2. The 200
  whole-key ratio > 2 curves reclassify to 36 `curve_high`, 52 `sparse_stand`,
  14 `vri_low_volume`, and 98 `no_longer_gt2`; 31 of the old 54 `curve_high`
  remain. H4 `H4|SBPS|PINU.CON` stocked ratio 1.7613, high-volume ratio 0.9586,
  whole-key ratio 2.9808. Page/JS cache-bust `final-20261206a`; coverage and
  panels updated. The local H4 tile PINU.CON candidate (tile-level, no BEC
  field) was built with the 485 logic: stocked ratios 1.05-1.68; it was not
  used to replace the eligible cross-tile curve 2098. Gates:
  `.venv/bin/python scripts/check_bc_delivery.py` exit 0, pytest 65 passed,
  QC proxy exit 0, ruff exit 0. No curve was changed; no data-submodule or
  live BC v4.21 change.

## 2026-12-05

- **P4.6 9-TSA 485-logic extension built; no completion claim.**
  Built the nine missing TSAs (03, 13, 14, 15, 18, 31, 44, 45, 47) with the
  485 logic: raw RSYC backend, VDYP catalog CMAI-age target, and the `J`/`s`
  rotation front. Counts: 221/221 hard checks; VRI join 478,682 matched rows /
  4,465,293 ha of 529,882 eligible rows / 4,920,436.2 ha; 51,200 eligible rows
  / 455,143.2 ha unmatched as `no_curve_for_bec` / `no_curve_for_bec_species`
  (BEC/species absent from the catalog); 62 targets above the raw shape's
  maximum achievable CMAI age under the 2–3 inflection check. Durable
  artifacts: `scripts/build_missing_tsas.py`,
  `notes/reports/p4.6-missing-tsas.md`,
  `notes/reports/p4.6-missing-tsas-plan.csv`,
  `notes/reports/p4.6-missing-tsas-verification.json`. Heavy
  `missing_tsa_panels.png` and `missing_tsa_vri_join.parquet` remain in
  `tmp/bc_all/vri_full_join/missing_tsas/` and are not committed. No curve,
  data, portal, model, or live BC v4.21 change; no issue closed; no merge, tag,
  or release.

- **P4.6 workflow alignment and 9-TSA status recorded; no completion claim.**
  Aligned the active BC yield-curve work to P4.6 (#39) under parent #32 and
  branch `feature/p4-bc-qc-yield-curve`. The 485 base exists; the 9-TSA
  extension with the 485 logic (raw RSYC + VDYP CMAI target + J/s front) is in
  progress. Current evidence: RSYC pilot 20 keys / 1,252 full; the inflection
  A/B test showed the 2-3 inflection hard check caused the late-J cases, while
  the CMAI band caused the heavy-suppression cases. The current blocker (raw
  RSYC CMAI 1-27; inflection proxy and CMAI band as diagnosed) is recorded in
  `notes/bc_v3_dev_notes.md` and `planning/bc-yield-curve-v3.md`. Pilot v2 is
  complete at `tmp/bc_all/vri_full_join/rsyc_full/pilot/` (20/20 four hard
  checks; `REPORT_pilot_v2.md`); it is a pilot, not the extension build. No
  issue was closed; no portal, live BC v4.21, model, data-submodule, curve, or
  PR change; no merge, tag, or release. The repo-local `scripts/dashboard.py`
  is absent, so the dashboard gate could not run (exit 2 for both
  `.venv/bin/python` and `python`).

- **P4.6 version correction: v3.10/final are current; v3.5 is historical.**
  Verified `tmp/bc_all/v3/v310_delivery/validation_v310.json` `all_pass=true`
  (485/485 geometry, raw backend, C2, 2-3 inflections, one peak, CMAI age not
  2/20/24; descriptive flags 35 low ratio, 208 mature delta, 14 both) and
  `tmp/bc_all/vri_full_join/final/final_verification.json` `all_pass=true`
  (1,252/1,252 curves, 1,647/1,647 keys, 4,240,756/4,240,756 eligible
  polygons, 47,523,330.7 ha, 0 unmatched). The 2026-12-02 v3.5-pending
  wording is historical; v3.5 is historical/pending-superseded, not current,
  and v3.8 is also not current. P4.6 remains in progress with the 9-TSA
  extension and the raw RSYC CMAI 1-27 blocker; no completion claim. Native
  sub-issue link added: #39 under #32. ADR 0010 targeted gates: pytest 5-file
  set 59 passed (exit 0); `check_qc_proxy_flags.py` exit 0;
  `check_bc_delivery.py` exit 1 (RYSC+sigmoid area share 59.0902% vs 100%;
  missing `## Human inspection` in `PANELS.md`); `ruff check` exit 1 (EXE001
  on `scripts/check_qc_proxy_flags.py`). Not green.

## 2026-12-02

- **Aligned the BC yield-curve v3 work to P4.6 and recorded it as review-only.**
  Created P4.6 (#39) under parent #32 for the BC 485-UID v3 layer and added
  `planning/bc-yield-curve-v3.md`. Recorded the existing evidence without
  rebuilding: v3/v3.1/v3.2 rejected (raw retention / hybrid selection), v3.3
  full retained as evidence only (485/485 target CMAI, 0 emitted CMAI 2/20/24,
  0 raw-identical, 424 plausible / 61 shape-limited) and rejected on shape,
  v3.4 superseded (global 5-parameter refit, wrong construction), and v3.5
  front-end splice required with build/status under
  `tmp/bc_all/v3/v35_splice/`; the directory was absent at the 2026-12-02
  audit, so no v3.5 result is claimed. Updated `ROADMAP.md`,
  `planning/bc-qc-yield-curve-sufficiency.md`, `EVIDENCE_LOG.md`, and the new
  planning note. Proposed the durable artifact move set; heavy curves,
  metrics, plots, sheets, and caches remain under `tmp/bc_all/v3/`. No portal,
  live BC v4.21 set, model output, data submodule, or running v3.4/v3.5 output
  was changed. No issue/PR closed, merged, or tagged. PR #38 remains OPEN and
  CONFLICTING on `docs/data-repository-runbook.md` (branch 1 behind / 517 ahead
  of `origin/main`); no merge or conflict resolution was attempted.

## 2026-11-30

- **P4.5 accepted the 107 no-sane BC curves as explicit data limits and closed
  the P4 administration.** The user accepted all **107** no-sane curves on
  **2026-11-30** as data limits: **90 VDYP TSA/AU** (86 TSA + 4 AU) plus **17
  local/donor** (16 donor + 1 local group). BEC: BAFA 26, BWBS 23, SWB 16,
  CMA 14, ESSF 9, CWH 8, BG 5, IDF 4, MS 1, SBPS 1. They have no V_sane PSP
  anchor, have no further sane source, keep their labels and limits, are not
  fitted, and are not local rotations. Recorded in
  `docs/bc_qc_curve_evidence_v4_21.md`, `ROADMAP.md`, this log,
  `EVIDENCE_LOG.md`, `notes/reports/p4-closeout.md`, and
  `planning/bc-qc-yield-curve-sufficiency.md`. Closed #36 (P4.3) as
  **deferred** with reason `not planned`: QC 148/370/156 was never published;
  QC remains v4.16 **156/362/156**; the task is deferred to the QC phase.
  Updated parent #32 and PR #38 with the v4.21 **301 SANE + 94 LOCAL + 90 VDYP
  TSA + 0 tail + 3 verified** set, the 107 accepted data limits, the **1125**
  correction, the out-of-scope cloud-fit test, and evidence commit `eb9ec5d`.
  Re-verified 8131 HTTP 200 v4.21 with 485 options and 0 console errors;
  v2-vs-sane 378 mapped / 301 equal / 97% ±20%; bundle audit PASS; 80 targeted
  tests pass; the stale `test_ui_cloud_fit_flags` diagnostic remains accepted
  out-of-scope (1 failed / 5 passed). No model, portal, WS4, OSeCAN, chain,
  data, tag, or merge change.

- **P4.4 sane fix published national portal v4.21.** The v2-vs-V_sane audit
  mapped 378/485 BC UIDs and replaced 301 curves with their observed PSP
  anchors. The live set is now **301 SANE_PSP + 94 LOCAL + 90 VDYP_TSA + 0
  tail**; 3 verified benchmarks remain (771/1117/2424; **1125** corrected to
  SANE_PSP), **778** is kept exactly once as LOCAL, and the eight local exact
  exceptions document why they out-fit the sane anchor. Before -> after on the
  378 mapped curves: median |log| **0.494 -> 0.000**, p90 **1.249 -> 0.112**,
  within ±20% **72 -> 368**, within ±35% **136 -> 374**, V100 within ±20%
  **116 -> 370**. The **107** no-sane priors (86 TSA + 4 AU + 16 donor + 1
  local group) are explicit data limits, not local rotations; they publish as
  90 VDYP TSA + 17 no-sane local/donor, with no tail curve fabricated and no
  QC change (v4.16 156/362/156). Rebuilt the BC source and the
  `ui_publications/national-portal-v4.21` bundle; audit PASS with **1,159
  rows, 0 blank reasons/codes/evidence/limits, BC 485/485, QC 156/156**; 80
  targeted yield/UI tests pass; the pre-existing `test_ui_cloud_fit_flags`
  staleness failure remains out of scope (1 failed / 5 passed). Switched
  `clews-ledger-static.service` to v4.21: HTTP 200, release chip `v4.21`,
  header `301 SANE PSP · 94 LOCAL · 90 VDYP TSA · 3 verified · QC
  156/362/156`, 485 options, 0 console errors, 0 failed responses. Added
  `docs/bc_qc_curve_evidence_v4_21.md` and marked the v4.20 note superseded.
  No tag, merge, release, WS4, OSeCAN, chain, or data-submodule change.

- **P4.4 closed out and queued the P4 phase for approval.** Closed issue #37
  with the verified evidence head `14f9936`: BC **485/485** (4 verified, 225
  local/donor, 251 VDYP TSA/AU, 5 tail), QC v4.16 **156/362/156**, 0 BC
  review/no-model; 1,159-row audit PASS with 0 blank
  reasons/codes/evidence/limits, 485/485 BC and 156/156 QC operational
  payloads, 0 non-operational payloads, and 1,159/1,159 raw arrays at 200
  points; 65 targeted + 12 local-calibration tests pass; 37/37 TSA audited
  with 0 missing, 8 gaps resolved, and 25 sheets inspected; live 8131 is HTTP
  200 with the 485-curve header, 485 options, and 0 console errors. Closed
  #34 (P4.1) and #35 (P4.2) with their task evidence. #36 (P4.3) remains
  **deferred/open** because QC 148/370/156 was not published; QC stays v4.16
  156/362/156. Added `planning/p4-4-closeout.md` and
  `notes/reports/p4-closeout.md`, set the P4 roadmap status to **pr-open**,
  and opened PR #38. Parent #32 remains open for maintainer approval. No tag,
  merge, release, WS4, OSeCAN, chain, or data-submodule change.

- **P4.4 corrected the legacy local-calibration bundle count to 450.**
  `tests/test_local_calibration.py` still expected the P4.1 448-operational
  snapshot (193 local + 255 donor) even though the P4.4 37-TSA rematch gave the
  485 BC curves their 200-point shapes. The recalculation now yields **450
  operational = 199 local + 251 donor**, **203 review**, and **506 no-model**
  (1,159 curves). Eight BC curves changed disposition: local-level promotes
  **1143, 1149, 2673, 2676** and keeps **2397, 2402** operational (both move
  donor -> local_level), while **1437** and **2103** leave validated-donor
  operation because their local-level comparison fails
  (`strict_comparison_gate`, `psp_pep_comparison`); net +2. The test now pins
  those eight UIDs and the current 450/199/251/203/506 counts. Point sources
  remain BC PSP 20,419 and QC PEP 8,602. `tests/test_local_calibration.py` is
  12/12; the 65 targeted tests pass; the v4.20 bundle audit is clean (1,159
  rows, BC 485/485, QC 156/156); live 8131 is HTTP 200 with the 485-curve
  header and 485 options. No tag, merge, WS4, OSeCAN, chain, or data change.

- **P4.4 published the 37-TSA BC rematch and closed the v4.20 evidence job.**
  BC is **485/485 curves**: 4 verified, 225 local/donor (42 exact + 113 group +
  70 donor), 251 VDYP TSA/AU (227 TSA + 24 AU), and 5 tail; 0 review and 0
  no-model. QC remains live v4.16 **156/362/156**. All 37/37 TSA instances were
  audited with 0 missing; 162 prior composites were validated (85 matched, 77
  updated); the 8 immediate gaps (774, 782, 773, 779, 1113, 1119, 1367, 1793)
  were resolved; 25 sheets were inspected. 778 remains one `LOCAL_GROUP` curve
  (V100 376.5, peak 470.6, CMAI 4.45 at age 47); the old 433/599/71 prior is
  rejected. Replaced the stale 11-curve note with the 485-curve evidence doc,
  committed the portal source/bundle, and added the v4.20 QA screenshots. Audit:
  1,159 rows, 0 blank reasons/evidence/limits; 485/485 BC and 156/156 QC
  payloads; 122/122 publication payloads; 65 targeted tests pass; `node
  --check` and `ruff` pass; 8131 HTTP 200, 485 options, 0 console errors. No
  tag, release, merge, WS4, OSeCAN, chain, or data-submodule change.

## 2026-11-29

- **P4.2 corrected the BC default set on scientific evidence and published
  national portal v4.20.** Demoted **778** (group curve with a visible
  10-year step and a held-out error of 0.981), **783** (exact curve sitting
  above the local median, level |log| 0.199), **1113** and **1128** (BEC mixing
  at 0.56/0.61), **1257**, **1596**, **1601**, **2107**, **2452**, and
  **2661** (level above the local median), and **2421**, **2672**, **2924**
  (step/top-plateau trajectories, including diagnostic-anchor curves). BC is
  now **11 operational / 269 review / 205 no-model**: 771, 796, 1117, 1124,
  1125, 1260, 1364, 1777, 1945, 2424, 2678. QC remains the live v4.16
  **156/362/156**; combined is **167 operational / 631 review / 361 broken**.
  Replaced the level gate's IQR-OR with the BC display contract requiring both
  level median |log| <= 0.15 and IQR presence >= 0.60, exempting the four
  VERIFIED curves; added the mature decade-step and top-plateau display checks
  as evidence diagnostics (documented in `docs/bc_qc_curve_evidence_v4_20.md`,
  not as acceptance language). Fixed the exact/group VDYP label derivation and
  recorded the metadata contract (`with_operational_payload` /
  `without_operational_payload`, `casebook_candidate_grade` +
  `candidate_only`, `verified_override` for 771/1125, and the five missing
  BEC/dom_bio records). Rebuilt `ui_publications/national-portal-v4.20` and
  verified 8131 HTTP 200, header 167/631/361, 120/120 manifest, and zero
  console errors. No tag, release, merge, WS4, OSeCAN, chain, or data change.
  Superseded on 2026-11-30 by the P4.4 37-TSA rematch: v4.20 now publishes
  485/0/0 BC and retains QC v4.16 156/362/156.

- **P4.1 corrected the BC visual artifacts and published national portal
  v4.18.** Demoted **773** (flat ~500 m3/ha plateau from age 125 to 200) and
  **800** (visible step at ~140 y) from operational to review with the exact
  reason `unimodal gate pass but visual artifact (flat plateau/step); not a
  working yield curve`, and removed their operational payloads. BC is now
  **24 operational / 256 review / 205 no-model**; QC remains the live v4.16
  **156/362/156** and the staged 148/370/156 is still unpublished. Combined is
  **180 operational / 618 review / 361 broken**. The unimodal fallback
  therefore produced **0 useful BC rescues** and **0/179 QC**; the five
  unused-anchor curves are the only new BC additions over v4.16. The v4.18
  contact sheet `tmp/bc_casebook/v418_operational_contact_sheet.png` shows the
  24 survivors; 778/1113 retain residual visible steps but were not demoted
  in this pass. Rebuilt `ui_publications/national-portal-v4.18`, updated the
  8131 unit, and verified the live header, payloads, and no console errors.
  Audit: `tmp/p4_1/p4_18_reason_audit.csv` (1,159 rows, 0 blank reasons,
  24/24 BC + 156/156 QC operational payloads, 0 non-operational payloads).
  No tag, release, merge, WS4, OSeCAN, chain, or data-submodule change.

- **P4.1 froze BC at 26/254/205 and published national portal v4.17.**
  Fixed the stale `app.js` content hash in `ui/index.html` and aligned the BC
  status validator/header with the v4.17 gate: 26 operational = 4 verified + 8
  provisional exact + 7 group + 2 unimodal + 5 unused-anchor; 254 review; 205
  no-model. Kept QC frozen at the published v4.16 156/362/156 (129 group + 27
  provisional; 362 review; 156 BFEC prior) instead of publishing the staged
  148/370/156. Added `scripts/assemble_v417_bc_publication.py` to merge the
  v4.17 BC status/snapshot/payload with the v4.16 QC status/payload and
  `scripts/audit_yield_curve_bundle.py` for the 1,159-row audit. Published
  `ui_publications/national-portal-v4.17` with totals 182/616/361 and the BC
  casebook panel at 55 casebook operational (31 exact / 22 group / 2 donor) /
  26 gate-passing / 225 review / 205 broken; updated the 8131 static unit and
  verified the live header, 120 payloads, and no console errors. Audit:
  `tmp/p4_1/p4_1_reason_audit.csv` (1,159 rows, 0 blank reasons, 26/26 BC and
  156/156 QC operational payloads, 0 non-operational payloads). Contact sheet
  `tmp/bc_casebook/v417_operational_contact_sheet.png` inspected with no
  demotions; 1601/1945 high levels are local-cloud supported and 783 keeps its
  provisional tile-fit-poor label. No tag, release, merge, WS4, OSeCAN, chain,
  or data-submodule change. Superseded by the v4.18 correction above: 773/800
  were demoted and v4.17's 26 operational is no longer the live count.

- **P4.0 scaffolded the BC/QC yield-curve phase and preserved the prepared
  v4.17 state.** Committed the unpublished v4.17 working tree on
  `feature/osecan-zonal-bc-supply` as `1cdf9a7` (29 files: 24 tracked
  modifications plus the unimodal fit/bridge/config, its test, and the
  BC/QC reason audit; no unrelated PDF/provenance/planning file and no `data`
  pointer). Created `feature/p4-bc-qc-yield-curve` from that commit and parent
  issue `#32` with children `#33`-`#37`. Added
  `planning/bc-qc-yield-curve-sufficiency.md`, ADR
  `notes/adr/0010-bc-qc-yield-curve-phase-and-gate.md`, the P4 roadmap section
  and Issue Tracker Map row, and the P4 issue drafts. P4.1 will publish BC
  26/254/205 only; QC remains live v4.16 156/362/156. No portal publication,
  tag, release, merge, reset, clean, force push, or old-branch push.

- **Prepared v4.17 flexible-fit and diagnostic-anchor gate.** Added the
  pre-registered unimodal PCHIP fallback (`scripts/analysis/unimodal_fit.py`,
  `scripts/analysis/bc_unimodal.py`, `config/bc_local_unimodal.json`) and the
  narrow unused-anchor rule
  (`curve_quality_gate.apply_diagnostic_anchor_rule`). BC moves 19 -> 26
  operational: 773/800 pass the unimodal fit; 796/2421/2672/2678/2924 pass
  because `unstable_vsane` is their only failure and their payload does not use
  V_sane. QC moves 156 -> 148: the eight-curve Érablière à bouleau jaune ×
  tolerant_hardwood flat cell is REVIEW with an explicit reason. The QC
  unimodal fallback rescued 0 of 179 noisy cells; no threshold was changed.
  Rebuilt BC/QC snapshots and payloads (26 + 148 operational, each 200 points;
  no review/BFEC payload). Combined **174 operational / 624 review / 361
  no-model**. Updated audit `tmp/v417_reason_audit.csv`, BC/QC reports, and
  contact sheets `tmp/bc_casebook/v417_operational_contact_sheet.png` and
  `tmp/qc_casebook/qc_v417_operational_contact_sheet.png`. No WS4, OSeCAN,
  chain, or data-submodule change.

- **Published national portal v4.16 with 6 gate-passing BC VDYP-prior rescues.**
  Re-ran the pre-registered hard display gate on the 15 frozen
  `vdyp_prior_shrinkage` rescues absent from the v4.11 57-row gate: 6 pass
  (1601, 1128, 1777, 783, 778, 1945), 9 fail (795, 801, 905, 1108, 1438,
  2646, 1764, 1769, 1772), and 771 is already in the existing 13. Published BC
  live is **19 operational** = 4 verified + 8 provisional exact (4 existing +
  4 VDYP prior) + 7 group (5 existing + 2 VDYP prior); **261 review**; **205
  no-model**. Exact rescues are labelled `PROVISIONAL — VDYP PRIOR`; group
  rescues `OPERATIONAL — GROUP · VDYP PRIOR`; none is VERIFIED. Rebuilt the
  BC snapshot as `bc-casebook-vdyp-prior-2026-11-29` and stripped display v2
  payloads from BC review/no-model curves (19 operational payloads remain,
  each 200 points). Combined: 175 operational / 623 review / 361 broken.
  Docs: `docs/bc_casebook_report.md`; QA:
  `tmp/bc_casebook/v416_operational_contact_sheet.png`. No WS4, OSeCAN,
  chain, or data-submodule change; no unexpected `D`.

- **Published national portal v3.10 with QC observed and pixel clouds and a
  visible V100 anchor.** Added QC PEP observed visits (53,632 source visits;
  42,640 age/volume-eligible; 8,602 sampled visits across 56 QC tiles, up to 12
  per tile x 10-year age bin), QC SCANFI 2025 inverted pixels (18,715 sampled
  30 m pixels; 17,733 payload rows across 88 tiles), and QC NFI kNN 2011
  pixels (14,502 points across 90 tiles, VegTreed >= 25% forest mask). QC PEP
  age is dominant study-tree median age at core height and volume is
  taper-integrated total (merchantable to 9 cm); SCANFI is a biomass-to-volume
  inversion with caps=True; kNN age is leading-species age and total includes
  dead/decayed wood. Generalized the PSP/SCANFI/kNN toggles to select a
  province payload from `index.overlays`; other provinces show disabled
  toggles with an explicit note. Relabelled the old natural transform as
  `v1 experimental (not validated)` with a visible no-fit/no-baseline note.
  Added a V100 anchor metadata strip, a dashed age-100 marker, and a small
  anchor marker/tooltip (raw @100, v2 @100, v2/raw, R100). The v2 payloads and
  model are unchanged. Exporters: `export_qc_pep_ui.py --check`,
  `export_nfi_knn_qc_ui.py`, `export_scanfi_2025_qc_ui.py`,
  `build_scanfi_qc_sample.py`. Tests cover payload hashes/counts, QC toggle
  enablement, tile filtering, basis notes, the v1 label, and the anchor ratio.
  Browser QA screenshots under `tmp/portal_qc/v3.10/`. No OSeCAN, chain,
  v2-curve, or data-submodule change; no unexpected `D`.

## 2026-11-28

- **Added the SCANFI 2025 BC inverted stem-volume cloud and published
  national portal v3.7.** Applied the validated Boudewyn et al. (2007) v2b
  inversion to the 30 m SCANFI v2 2025 age/biomass sample (18,178 rows; 18,162
  payload rows). Species-top mapping uses the published NFI codes, with
  `GENH.SPP` for broadleaf, `GENC.SPP` for other coniferous, and `PINU.ALB` for
  white/red pine because `PINU.STR` and `PINU.RES` are absent from the BC
  tables. Ecozone names map through the RSYC ecostrat GeoPackage; 15 unknown
  ecozone rows are excluded and reported. One 976 t/ha `GENC.SPP` Pacific
  Maritime pixel fails the inversion bracket and is reported, not imputed.
  Total and merchantable volume remain separate; caps=True is primary and a
  1,000-pixel caps=False sensitivity reports a median -24.7 m3/ha (-18.5%)
  merchantable difference. Validation against the 2011 NFI kNN cloud uses
  merchantable volume, tile x 10-year bins, pooled n>=20 (>=5 each), with the
  kNN age shifted +14 years as primary; the inversion is systematically high
  (median ratio 2.26, 1,257 cells; same-age 2.11, 1,446 cells). PSP tile/age
  comparison is labelled as a different measured basis. Added the BC-only
  SCANFI 2025 pixels toggle (default on; kNN default off), green filled-circle
  scatter, tooltip, basis note, kNN caveat, and validation badge. Payload
  `ui/public/data/yield_curves/scanfi_2025_bc.json`, exporter
  `workflows/ui/export_scanfi_2025_ui.py --check`, validation CSV and plot
  under `tmp/scanfi_2025/`. No official OSeCAN, chain v5.1, data-submodule, or
  dataset change; no unexpected `D`.

- **Fixed the zero/zero operable natural-transformed max-sustainable level
  (strict even-flow diagnostic).** Diagnosed the reported 0/0 as a search
  artefact, not a zero supply result. PE and NU have no operable tenure/mask
  coverage (`no_operable_coverage`); PE has a positive 100/119/150 target
  (0.2513/0.3022/0.4494 Mm3/yr) and NU has zero. NS is covered and has
  3,311/0.850 Mha of operable blocks, but zero eligible period-0 blocks: its
  first operable block reaches rotation in period 2, so its periods 0-1 gap is
  23.88 Mm3 per period at the 119 Mm3 control. The old search required every
  covered province to meet its target in every period, so NS made every
  positive common control infeasible and the binary search returned exactly
  zero. Fix in `workflows/national/facilities/ws4_operable_cases.py`: exclude
  zero-coverage provinces from the common-control requirement and report them
  under `no_operable_coverage`; start each covered province's adequacy window
  at its first period with an eligible operable block, report earlier periods
  under `pre_eligibility_gap`, and keep the unchanged per-period even-flow and
  rotation constraints binding from that period onward. Added
  `province_diagnostics`, `max_sustainable_by_province.csv`, and a 24-iteration
  search for the small maxima. Recomputed 100/119/150 max nominal/operable
  0.0269/0.0713, 0.0321/0.0755, and 0.0404/0.0826 Mm3/yr. The remaining tiny
  cap is NB's single eligible period-0 block (0.0160 Mm3) versus a 62.35 Mm3
  period target at 119 Mm3; that is a real provincial gap and was not relaxed.
  Operable schedule/chain/OSeCAN volumes are unchanged; only the max diagnostic
  and its eligibility evidence changed. Tests cover zero-coverage exclusion,
  zero period-0 eligibility as a reported gap, fail-loud no-eligible coverage,
  non-zero binary-search maxima, and the regenerated artifact fields.
  Artifacts under
  `data/derived/national/facilities/ws4_transformed_natural_cases/` and
  `data/derived/ws4/scanfi-national-990m-transformed-natural/operable-*`.
  No UI, official OSeCAN, chain v5.1, or dataset change; no unexpected `D`.

- **Tagged the corrected natural-only transformed supply release.** Added
  annotated tag `national-natural-transformed-supply-ws4-v1` at the
  documentation-only commit that records the natural-only dataset, sustainable
  and operable results, OSeCAN handoff, and CMAI diagnostics in
  `docs/ws4-transformed-natural-cases.md`. The managed-basis
  `national-transformed-supply-ws4-v1` release remains superseded/quarantined
  with all 1,926 `managed_extended` curves at `basis_mismatch=true`; the 2,022
  `natural_5param` curves are the usable basis. Only `docs/`, `ROADMAP.md`, and
  `CHANGE_LOG.md` changed; the data gitlink stays at `46b5dd1...`; official
  OSeCAN, frozen chain v5.1, model, and UI are unchanged; no unexpected `D`.

- **Corrected the transformed-curve WS4 feed to a natural-only basis and
  quarantined the managed-basis artifacts (P7.59).** Diagnosed all 1,926
  `managed_extended` curves as QC BFEC managed-AAC (net merchantable) basis
  artifacts: CMAI age 13 (conifer) / 18 (deciduous), donor flat by 45-50,
  alpha ~0.15 maps stand age 13 to raw age ~42, and same-age volume is
  2.6-3.2x raw RSYC. Added `basis_mismatch=true`,
  `usable_total_volume=false`, and `comparable_total_volume=false` to every
  managed row while retaining provenance; all 2,022 `natural_5param` rows
  remain usable. Built `national_rsyc_transform_natural_v1` (3,948 natural
  curves, V100 max error 5.7e-14) and the corrected
  `scanfi-national-990m-transformed-natural` dataset (718/718 WS4 curves,
  2,799 tracks, 3,948 natural cell curves, V100 max error 0.000500 m3/ha,
  `ws4 validate` passes). Managed tracks share the natural curve; no planting
  response. Sustainable 100/119/150 Mm3/yr cases are all sustained with zero
  period shortfall: annual 99.7850-106.7019 (mean 101.6670),
  118.8756-124.6452 (mean 120.5726), and 149.9350-162.5736 (mean 153.4328)
  Mm3/yr; 164,139/204,771/245,380 blocks and 46.813/55.071/72.380 Mha; mean
  rotations 109.85/110.03/110.32 years; no reharvest. Chain deltas versus
  frozen v5.1 (primary/achieved): 100 harvest +0.0060%/+1.6670%, solid
  +3.5651%/+1.9919%, pulp -3.6186%/+1.1493%, total residue -0.6791%/+1.7565%;
  119 harvest 0.0000%/+1.3408%, solid +0.4000%/+1.7462%, pulp
  -0.4903%/+0.8439%, total residue -0.0033%/+1.3375%; 150 harvest
  +0.0017%/+2.2886%, solid +3.8434%/+2.7837%, pulp -3.4335%/+1.7598%, total
  residue -1.0723%/+2.1654%. OSeCAN sustainable: frozen v5.1 21/21 and 7/7
  primary plus 7/7 achieved for every case; official 146-file tree
  `80caa91c...` unchanged; chain v5.1 unchanged. Operable 100/119/150 are not
  sustained: annual means 86.9061/100.5362/111.2426 Mm3/yr; period shortfalls
  1,309.3890/1,844.1182/3,875.7402 Mm3; province shortfalls
  1,418.8131/2,056.0731/3,957.6383 Mm3; the strict all-covered-province
  schedule-only maximum is 0 for all three because the long natural rotation
  leaves at least one covered province with no eligible period-0 block.
  Operable OSeCAN keeps the 21/21 reference but positions fall to 4/7+5/7,
  3/7+3/7, and 5/7+5/7. Corrected CMAI medians: overall conifer 0.950 at age
  111, deciduous 1.114 at age 119; area-weighted 1.084/1.761; BC 2.309/2.357;
  upper-quartile-V100 productive subsets 2.048/2.136, inside the expected
  natural floors (conifer 1.25, deciduous 1.75). Documentation in
  `docs/ws4-transformed-natural-cases.md`; the old
  `national-transformed-supply-ws4-v1` release and its case docs are marked
  superseded/quarantined. Artifacts under
  `data/derived/national/facilities/ws4_transformed_natural_cases/` and the
  corrected dataset/library. Tests in
  `tests/test_ws4_transformed_natural_cases.py` (8 passed). No deletion of
  managed curves or old artifacts; no donor-k merchantable conversion; no
  forced targets; no official OSeCAN, chain v5.1, original-dataset, or UI
  change; no unexpected `D`.

- **Consolidated and tagged the transformed-curve sustainable supply release
  (P7.58).** Added `docs/national-transformed-supply-ws4-v1.md` and annotated
  tag `national-transformed-supply-ws4-v1`. The release records the national
  RSYC transform v1 library, the transformed national 990 m WS4 dataset, the
  transformed sustainable 100/119/150 Mm3 cases, and the transformed operable
  screen. The curves were rebuilt because raw RSYC and BC VDYP are not similar
  (median raw 1:1 R2 -0.41, shape 1:1 R2 0.42, CMAI age 6 vs 122 years, peak
  age 131 vs 204 years). BC is 65/65 five-parameter donor fits (R2 median
  0.998, CMAI within 1-4% of VDYP); QC is 51/51 managed fits with a post-peak
  decline/plateau (selected R2 0.960-0.999; composite linear 0.9905, power
  0.9978, stretched 0.9994). The national library has 3,948 curves, 34 donor
  classes, 100% usable, pass 2,383 / flag 1,565 / fail 0, 2,592 raw 2-/24-year
  artifacts removed, and V100 preserved. The transformed dataset maps 718/718
  curves, aggregates 3,948 cell curves area-weighted, has V100 maximum error
  0.000500 m3/ha, and passes `ws4 validate`. Sustainable annual ranges/means
  are 100.2499-103.1923/101.1221, 119.2540-121.7776/120.0561, and
  150.5393-153.8005/151.6402 Mm3/yr with zero period shortfalls; mean
  rotations are 53.45/53.97/53.75 years. Chain deltas versus frozen v5.1: 119
  solid -0.335%, pulp +0.274%, process -0.030%, harvest gross +0.321%, total
  +0.135%; 100 solid +0.514%/+0.704%, pulp +0.830%/+1.477%, process
  +0.681%/+1.088%, total +0.793%/+1.283%; 150 solid +1.309%/+0.780%, pulp
  +3.697%/+1.375%, process +2.493%/+1.074%, total +2.984%/+1.171%
  (first-period/achieved). OSeCAN: sustainable 21/21 reference and 7/7 per
  case; operable 21/21, 100 6/7+7/7, 119 7/7+6/7, 150 7/7+6/7; official
  146-file tree `80caa91c...` unchanged. The operable mask is 370,752 blocks /
  75,374,046 ha (18.328%); 100/119/150 are not sustained; schedule-only
  maximum nominal/operable 76.0498/77.1195, 76.2780/77.0942, and
  68.4448/70.3013 Mm3/yr; period shortfalls are down
  125.7566/245.5456/129.7174 Mm3 versus the original curves. Recorded parent
  commits `ab90784`, `cd02ea1`/`a594179`, and `fd12cd1` with data commits
  `5685f038b`, `1d39f9eb4`/`f6dfd8edb`, and `4dd708e11`. Documentation/tag
  only; only docs, ROADMAP, and CHANGE_LOG changed; no model, data, UI, chain
  v5.1, or official OSeCAN change; no unexpected `D`.

- **Reran the sustainable 100/150 and operable 100/119/150 Mm3/yr WS4 cases on
  the transformed national RSYC curves and rebuilt the chain/OSeCAN release
  evidence.** Reused the existing schedulers with only the dataset path
  changed to `data/derived/ws4/scanfi-national-990m-transformed/dataset`
  (718/718 curves, V100 maximum absolute error 0.000500 m3/ha, `ws4 validate`
  passes). The full-forest transformed 100 Mm3 case sustains with zero period
  shortfall: annual 100.2499-103.1923 Mm3/yr (mean 101.1221, CV 0.008491),
  212,570 blocks / 61,732,654.83 ha, mean rotation 53.45 years, no reharvest.
  The 150 Mm3 case also sustains: annual 150.5393-153.8005 (mean 151.6402,
  CV 0.007858), 313,862 blocks / 93,151,017.36 ha, 541 reharvests, mean
  rotation 53.75 years. Versus the original-curve cases, the transformed
  scheduler selects 20.5%/21.5% fewer blocks and 13.9%/12.6% fewer hectares;
  mean rotation rises from 40 to 53.45/53.75 years. Frozen v5.1 first-period
  / achieved deltas: 100 solid +0.514%/+0.704%, pulp +0.830%/+1.477%, process
  +0.681%/+1.088%, harvest gross +0.919%/+1.501%, total gross
  +0.793%/+1.283%; 150 solid +1.309%/+0.780%, pulp +3.697%/+1.375%, process
  +2.493%/+1.074%, harvest gross +3.520%/+1.277%, total gross
  +2.984%/+1.171%. Rebuilt OSeCAN: 21/21 frozen v5.1 reference, 100m 7/7
  primary and 7/7 achieved, 150m 7/7 and 7/7; official 146-file tree
  `80caa91c...` unchanged. The operable `screen_core30` mask is
  block-for-block identical to the original-curve mask: 370,752 blocks /
  75,374,046 ha (18.328% of WS4 forest). Operable 100/119/150 are not
  sustained: annual minima 98.2434/102.6644/104.4241 Mm3/yr, period
  shortfalls 34.6651/377.7192/1,645.1650 Mm3, provincial shortfalls
  67.2620/457.3300/1,761.3301 Mm3; schedule-only maximum nominal/operable
  76.0498/77.1195, 76.2780/77.0942, and 68.4448/70.3013 Mm3/yr versus
  68.4570/69.3438, 67.8543/69.2302, and 61.4868/62.7054 on the original
  curves. Operable OSeCAN: 21/21 frozen reference, 100m 6/7 primary and 7/7
  achieved, 119m 7/7 and 6/7, 150m 7/7 and 6/7; official unchanged. Added
  `workflows/national/facilities/ws4_transformed_cases.py`,
  `tests/test_ws4_transformed_cases.py`, and
  `docs/ws4-transformed-cases.md`; parameterized the existing case specs by
  dataset, mask, and full-forest reference while keeping original defaults.
  No original dataset, original-curve case, chain v5.1, official OSeCAN, or
  UI change; no unexpected `D`. Data commit `4dd708e11`.

- **Fed the national transformed RSYC curves into the national 990 m WS4 model
  and reran the sustainable 119 Mm3 case, chain, and OSeCAN handoff.** Copied
  the original 12-table national dataset to
  `data/derived/ws4/scanfi-national-990m-transformed/` and left the original
  untouched. Parsed 718 `CURVE(<model_id>)` track mappings and the
  `feature.Yield.*.Total` features, found no curve-to-model conflict and no
  missing model, and aggregated 3,948 transformed cell curves into 718
  forest-area-weighted model group curves. Replaced curve values at age 0 = 0,
  ages 1-200 = transformed volume, and ages 201-600 = the age-200 hold; curve 1
  is unreferenced and unchanged. V100 maximum absolute error is 0.000500
  m3/ha versus the 0.01 tolerance; `ws4 validate` passes. The unchanged
  100-year, ten-period whole-block oldest-first scheduler with frozen
  provincial 119 Mm3 shares sustains the target with zero period shortfall:
  annual 119.2540-121.7776 Mm3/yr (mean 120.0561, CV 0.007310), 253,476 blocks
  / 72,388,258.65 ha, no reharvest, area-weighted mean rotation 53.97 years.
  The transformed case selects fewer blocks and hectares than the original
  RSYC 119 case (318,820 blocks / 84,348,104.4 ha; annual
  119.0433-122.1610, mean 119.8839) because volume per hectare at the cap is
  higher. Frozen v5.1 on the 100-year 119m basis: solid 37,547,496.5 m3
  (-0.335%), pulp 12,099,425.9 odt (+0.274%), process 498.601926 PJ (-0.030%),
  harvest gross 445.837090 PJ (+0.321%), harvest 60% 267.502254 PJ (+0.321%),
  total gross 944.439016 PJ (+0.135%). First-period 119m basis: solid
  37,538,173.8 m3, pulp 12,088,679.9 odt, process 498.451203 PJ, harvest gross
  446.765843 PJ, harvest 60% 268.059506 PJ, total gross 945.217046 PJ. Rebuilt
  OSeCAN from the transformed chain: 21/21 frozen reference, 7/7 119 Mm3 tiers
  on both bases, official 146-file tree `80caa91c...` unchanged. Added
  `workflows/national/facilities/ws4_transformed_dataset.py`,
  `workflows/national/facilities/ws4_transformed_119m.py`,
  `tests/test_ws4_transformed_119m.py`, and
  `docs/ws4-transformed-119m.md`; parameterized
  `workflows/national/facilities/ws4_sustainable_119m.py` with a case config
  while keeping its defaults. No original-dataset mutation, chain v5.1
  mutation, official OSeCAN change, UI change, or unexpected `D`. Data commit
  `1d39f9eb4`.

## 2026-11-27

- **Consolidated and tagged the WS4 sustainable/operable supply evidence
  (P7.55).** Added `docs/national-sustainable-supply-ws4-v1.md` and annotated
  tag `national-sustainable-supply-ws4-v1`. The release records the
  full-forest sustainable 100/119/150 Mm3 cases (national 990 m WS4, 40-200
  year rotation cap, 100 years in ten 10-year periods, annual LPT spread):
  annual 100.0968-102.9553 (mean 101.1050), 119.0433-122.1610 (mean 119.8839),
  and 149.9970-153.4957 (mean 151.2477) Mm3/yr, all with zero period
  shortfalls; the 150 Mm3 case has one annual offset 0.0020% below the nominal
  annual rate while its period is above target. Chain deltas vs frozen v5.1
  primary: 100 +0.13% solid/+0.21% pulp/+0.17% process, 119 -0.36%/+0.27%/
  -0.03%, 150 +1.31%/+3.19%/+2.24%; each case matches 7/7 tier positions on
  both bases and 21/21 frozen reference positions. The operable
  `screen_core30` share-based mask is 370,752 blocks / 75,374,046 ha (18.328%
  of 411,250,630.32 ha) versus the published 77,050,071.64 ha (-2.175%
  denominator difference). The 100/119/150 cases are not sustained: annual
  minima 94.4141/97.9475/111.6734 Mm3/yr, period shortfalls
  160.4216/623.2648/1,774.8825 Mm3, schedule-only maximum nominal/operable
  68.4570/69.3438, 67.8543/69.2302, and 61.4868/62.7054 Mm3/yr. Shortfall
  provinces are QC/SK/NB/NL/PE/NS, and every 10-year period has at least one
  provincial shortfall; no rotation relaxation or out-of-mask harvest.
  Operable OSeCAN: 100m 6/7 primary and 7/7 achieved, 119m 7/7 and 6/7, 150m
  7/7 and 6/7, 21/21 frozen reference. Official OSeCAN tree is the unchanged
  146-file tree `80caa91c...`; frozen chain v5.1 is unchanged. Recorded
  parent/data commits `ffea298`/`ce1670c62`, `21bf4bf`/`64edb5f38`,
  `c8af906`/`f0e298097`, and `b9e86a0`/`ba4a87aec`; chain/OSeCAN and estate
  tags `national-facility-chain-ws4-v1` and `national-forest-estate-ws4-v1.1`
  remain at `c363468`. Documentation/tag only; only docs, ROADMAP, and
  CHANGE_LOG changed; no model, data, UI, chain v5.1, or official OSeCAN
  change; no unexpected `D`.

- **Applied the share-based operable landbase screen and reran the sustainable
  100/119/150 Mm3/yr cases (P7.54).** Added
  `workflows/national/facilities/ws4_operable_cases.py`,
  `workflows/national/facilities/ws4_operable_cases_osecan.py`,
  `tests/test_ws4_operable_cases.py`, and `docs/ws4-operable-cases.md`. The
  `screen_core30` input is SCANFI age >= 30, NBAC 2020 burned excluded, within
  10 km of a public NRN road; no legal THLB, national slope DEM, or spatial
  road overlay exists. The mask ranks blocks on
  `blake2b(province:block_id)` and selects whole blocks to match each
  province's `operable_share_of_treed` applied to the WS4 block forest area:
  370,752 blocks / 75,374,046.00 ha (18.3280% of 411,250,630.32 ha) versus
  77,050,071.64 ha published (-2.175% from the denominator difference). NU
  and PE have no 2016 tenure coverage and no operable blocks; their targets
  are recorded as shortfalls. All three cases keep their frozen provincial
  shares, restrict eligibility to the mask and the 40-200 year MAI rotation,
  disable the cross-province fallback, and run WS4 simulate for 100 years.
  None is sustained. 100 Mm3: annual min/max/mean 94.4141/105.4949/98.6880
  Mm3/yr, period shortfall 160.4216 Mm3, provincial shortfall 259.6635 Mm3,
  310,750 blocks / 68,233,907.34 ha, shortfalls QC/NB/NL/PE/NS. 119 Mm3:
  97.9475/123.0149/113.1749 Mm3/yr, period shortfall 623.2648 Mm3, provincial
  752.8481 Mm3, 352,262 blocks / 76,782,772.53 ha, shortfalls
  QC/NB/NL/SK/PE/NS. 150 Mm3: 111.6734/154.4895/132.6875 Mm3/yr, period
  shortfall 1,774.8825 Mm3, provincial 1,896.9787 Mm3, 410,086 blocks /
  89,775,342.54 ha, shortfalls QC/SK/NS/NL/NB/PE. Schedule-only maximum
  nominal control / actual operable harvest: 68.4570/69.3438 Mm3/yr (100m
  shares), 67.8543/69.2302 (119m), 61.4868/62.7054 (150m), excluding
  jurisdictions without operable coverage from the adequacy test. Chain and
  OSeCAN: 21/21 frozen reference positions; 100m 6/7 primary and 7/7 achieved,
  119m 7/7 and 6/7, 150m 7/7 and 6/7; official 146-file OSeCAN tree
  `80caa91c...` unchanged. Mask parquet is 29.6 MB; WS4 run product values are
  annexed. Labels: `model_estimate=true`, `observed=false`,
  `policy_grade=false`, `national_claim=false`, `ws4_derived=true`,
  `sustainable_schedule=true`, `share_based_operable_proxy=true`,
  `legal_thlb=false`, `slope_screen=false`, `official_osecan_changed=false`,
  `chain_v51_unchanged=true`. No legal THLB/slope/spatial-road claim, no chain
  v5.1 mutation, no full-forest artifact rewrite, no official OSeCAN change,
  no UI change, and no unexpected `D`; WS4 validate and the operable tests
  pass. Data commits `f78231f5c` and `ba4a87aec`; annexed product values and
  mask copied to `arbutus-s3`.
  Also fixed the stale `tests/test_ws4_chain_119m.py` manifest-hash test to
  stop pinning the mutable docs model-card hash while keeping all data and
  frozen-input hashes pinned.

- **Extended the sustainable WS4 schedule to the 100 and 150 Mm3/yr cases and
  rebuilt the chain/OSeCAN for each (P7.53).** Added
  `workflows/national/facilities/ws4_sustainable_cases.py`,
  `workflows/national/facilities/ws4_sustainable_cases_osecan.py`,
  `tests/test_ws4_sustainable_cases.py`, and
  `docs/ws4-sustainable-cases.md`; generalized the 119 scheduler entry points
  with backward-compatible defaults. 100 Mm3: 267,389 whole blocks /
  71,658,851.94 ha, exact 10,110,499,830.7 m3 (101,104,998.3 m3/yr), annual
  min 100,096,807.1 / max 102,955,282.3 m3/yr, CV 0.007418, period min
  1,001,491,188.0 m3 versus 1,000,000,001.0 target, zero shortfall, no
  reharvest. 150 Mm3: 400,049 blocks / 106,577,235.27 ha, exact
  15,124,767,231.7 m3 (151,247,672.3 m3/yr), annual min 149,997,027.4 / max
  153,495,684.4 m3/yr, CV 0.008033, period min 1,501,156,257.2 m3 versus
  1,500,000,002.0 target, zero shortfall, 586 blocks reharvested after full
  rotation. Raw rotation peaks are 2/13/24 years and are capped/flagged to
  40 years for 100% of selected blocks; no under-rotation harvest. The 150
  Mm3 annual LPT spread leaves one offset 2,972.8 m3 (0.0020%) below the
  nominal annual rate while its period is 1,156,255.2 m3 above target; this
  is reported, not forced. Frozen v5.1 coefficients on the first-period
  average: 100 Mm3 solid 31,734,986.7 m3 (+0.1331%), pulp 10,157,930.5 odt
  (+0.2094%), process 419.956046 PJ (+0.1713%), harvest gross 374.055208 PJ
  (+0.2174%), harvest 60% 224.433125 PJ (+0.2174%), total gross 794.011254 PJ
  (+0.1930%); 150 Mm3 solid 46,741,639.1 m3 (+1.3113%), pulp 16,047,204.7 odt
  (+3.1916%), process 640.905817 PJ (+2.2398%), harvest gross 590.557241 PJ
  (+3.0415%), harvest 60% 354.334345 PJ (+3.0415%), total gross 1,231.463058
  PJ (+2.6227%). The 100-year achieved basis is within +0.77% to +1.50% of
  the 100 target and +0.60% to +1.10% of the 150 target. OSeCAN handoff:
  21/21 frozen v5.1 reference positions, 7/7 tier positions for 100 and 150
  on both bases, official 146-file tree `80caa91c...` with 0 changed files.
  Labels: `model_estimate=true`, `observed=false`, `policy_grade=false`,
  `national_claim=false`, `ws4_derived=true`, `sustainable_schedule=true`,
  `official_osecan_changed=false`. No chain v5.1 mutation, no official
  OSeCAN change, no 119 artifact rewrite, no UI change, and no unexpected
  `D`; `ws4 validate` and the WS4 case tests pass. Data commits `64edb5f38` and `f0e298097` (manifest ordering).

- **Built the sustainable 119 Mm3/yr WS4 schedule and chain on the national
  990 m estate (P7.52).** Added
  `workflows/national/facilities/ws4_sustainable_119m.py`,
  `workflows/national/facilities/ws4_sustainable_osecan_handoff.py`,
  `tests/test_ws4_sustainable_119m.py`, and
  `docs/ws4-sustainable-119m.md`. The 100-year schedule selects 318,820 whole
  blocks / 84,348,104.4 ha from 1,984,017 blocks / 411,250,630.32 ha; exact
  harvest is 11,988,389,080.134 m3, 119,883,890.8 m3/yr. Annual harvest
  minimum 119,043,264.5 m3/yr, maximum 122,161,035.7 m3/yr, CV 0.008461;
  period minimum 1,190,648,029.4 m3 versus 1,189,773,391.0 target; zero
  period shortfall; 119 Mm3/yr sustained for 100 years. Rotation raw peaks
  are 1/2/13/24 years and are capped/flagged to 40 years for 100% of selected
  blocks; no block is harvested twice in 100 years and no block is harvested
  under rotation. Provincial period targets use the frozen 119 Mm3 control
  shares so the chain/OSeCAN handoff remains comparable; the national
  oldest-first free run is reported only as a sensitivity (BC 78.60% of
  harvest, 6/7 tier positions if used). Frozen v5.1 coefficients on the
  100-year annual average give solid 37,538,259.6 m3 (-0.3593%), pulp
  12,098,450.1 odt (+0.2663%), process 498.576637 PJ (-0.0349%), harvest
  gross 446.391611 PJ (+0.4457%), harvest 60% 267.834967 PJ (+0.4457%), and
  total gross 944.968248 PJ (+0.1915%) on the 118,977,339.1 m3 basis. OSeCAN
  handoff: 7/7 119 Mm3 tier positions on both bases, 21/21 frozen reference,
  official 146-file tree `80caa91c...` with 0 changed files. Labels:
  `model_estimate=true`, `observed=false`, `policy_grade=false`,
  `national_claim=false`, `ws4_derived=true`, `sustainable_schedule=true`,
  `official_osecan_changed=false`. No chain v5.1 mutation, no official OSeCAN
  change, no UI change, and no unexpected `D`; `ws4 validate` and 9 tests
  pass. Data commit `ce1670c62`.

- **Promoted the WS4-derived national chain/OSeCAN release and marked the
  estate model adopted as a candidate (P7.51).** Added
  `docs/national-facility-chain-ws4-v1.md`; updated the national
  facility-chain model card, the estate release card, ROADMAP, and this log.
  The THIN-patched tiled 119 Mm3 chain selects 427 blocks / 126 tiles /
  1,063,108.89 ha with exact 118,988,870.593 m3 versus 118,977,339.1
  (+0.0097%) and scaled harvest exactly 118,977,339.1 m3; solid
  37,673,172.685 versus 37,673,626.761 m3, pulp 12,066,424.418 versus
  12,066,311.270 odt, process 498.750367 versus 498.750917 PJ, harvest gross
  444.416608 versus 444.410766 PJ, harvest 60% 266.649965 versus 266.646460
  PJ, total gross 943.166975 versus 943.161683 PJ. OSeCAN: 7/7 119 Mm3 tier
  matches on both bases, 21/21 frozen reference, official 146-file tree
  `80caa91c...` unchanged with 0 changed files. Full 30-m coverage THIN:
  3,345/3,345 patched and validated, CC contract hashes unchanged, 12,892
  thinned tracks / 51,568 treatments added, pre/post chain rescan 0
  mismatches. THIN evidence: 588,608 m3 / 6,273.54 ha age-retained; CC
  671,252 m3; final managed 195,071 m3; external
  `patches/ws4-negative-offset-retain.patch` required. Marked
  `adopted_candidate=true` on the chain and estate release surfaces. Created
  annotated tags `national-facility-chain-ws4-v1` and
  `national-forest-estate-ws4-v1.1` at the docs commit; the original
  `national-forest-estate-ws4-v1` tag remains at `fae49ab`, and frozen
  `national-facility-chain-v5.1` is not moved. Evidence pointers: estate v1
  `fae49ab`; THIN propagation `0acc076` / data `ee12167f`; coverage `a4455b5`
  / `60d748e`; tiled chain refresh `51d6979` / `c4e0a78ad`; prior tiled chain
  `cd6156f` / `9f87baf`; national estate `cf03878` / `038400f`; G2 pilot
  `62d4f93` / `6f23f22`; chain/OSeCAN `45f1c57` / `4ce5cd8`. Committed as
  `Promote WS4-derived national chain release`. Documentation/tag only: no
  model, data, UI, frozen v5.1, or official OSeCAN change; only docs,
  ROADMAP, and CHANGE_LOG; no unexpected `D`. Official OSeCAN adoption
  remains with the Taco/energy team.

- **Consolidated and tagged the national forest-estate WS4 v1 candidate
  release (P7.50).** Added `docs/national-forest-estate-ws4-v1.md` as the
  release model card and evidence index covering the SCANFI 30-m inventory →
  pixel fragments → 8-neighbour `(age_class, curve_key)` blocks → WS4
  tracks/strata/treatments/features/products/curves → validate/simulate →
  119 Mm3 chain → origin-province OSeCAN handoff architecture. Status is
  `model_estimate`, `observed=false`, `policy_grade=false`,
  `national_claim=false`; the release is not official OSeCAN and not a chain
  v5.1 replacement. Recorded the G2 30-m pilot (2,446,363 fragments, 932,041
  blocks, THIN + CC, validate pass, 50-year CC 6,547,384.791 m3 /
  17,844.30 ha), the national 990-m estate (6,807,192 fragments, 1,984,017
  blocks, 1,866 tracks before THIN / 2,799 after, 718 curves, 411.25M ha,
  validate pass, 20-year demo 968,900,774.756 m3 / 7,514,902.98 ha, explicitly
  not a sustainable harvest), the full 30-m tiled coverage (3,562 candidates;
  3,345 built+validated; 203 NU zero-harvest and 14 no-forest skips;
  4,560,930,641 fragments; 1,678,150,739 blocks; 410,483,757.69 ha;
  58.548 GB; `full_run.status=complete`; 3,345/3,345 validate), the
  tiled-aggregate 119 Mm3 chain (427 blocks / 126 tiles / 1,063,108.89 ha;
  exact 118,988,870.593 m3 versus 118,977,339.1, +0.0097%; scaled solid
  37,673,172.685 versus 37,673,626.761 m3, pulp 12,066,424.418 versus
  12,066,311.270 odt, process 498.750367 versus 498.750917 PJ, harvest gross
  444.416608 versus 444.410766 PJ, total gross 943.166975 versus 943.161683
  PJ), and the OSeCAN handoff (origin-province; 7/7 tier matches on both
  bases; 21/21 frozen reference; official 146-file tree `80caa91c...`
  unchanged). Recorded the THIN transition (588,608.208 m3 on 6,273.54 ha
  with age retained; CC at offset 10 671,252.422 m3; final managed
  195,071.522 m3) and the external
  `patches/ws4-negative-offset-retain.patch` requirement on installed WS4
  0.2.0. The full 30-m coverage is CC-baseline and THIN was not propagated to
  all 3,345 tiles; THIN/planting response is not modeled; national 990-m uses
  group curves; no operability/tenure/AAC/cost. Evidence commits: pilot parent
  `62d4f93` / data `6f23f22`; national `cf03878` / `038400f`; tiled coverage
  `a4455b5` / `60d748e`; tiled chain `cd6156f` / `9f87baf`; THIN `a023eeb` /
  `f90620d9`; WS4 chain `ab288b1` / `867351e`; OSeCAN `45f1c57` / `4ce5cd8`.
  Linked the release from the WS4 component docs and the general model card,
  updated ROADMAP, and created annotated tag
  `national-forest-estate-ws4-v1`. Documentation/tag only: no model, data, UI,
  chain v5.1, or official OSeCAN change; only docs, ROADMAP, and CHANGE_LOG;
  no unexpected `D`.

- **Added a WS4 THIN partial-cut state transition and THIN -> CC evidence
  (P7.49).** Added a per-curve thinned track
  (`AU(<p>)+IFM(unmanaged)+ORIGIN(natural)+SILV_STATE(thinned)+CURVE(<key>)+treatment()`)
  to the shared pilot/national builder. Natural/managed track ids remain
  unchanged and the thinned tracks are appended after them. THIN is
  `begin=20,end=40,new_track=thinned,offset=-1,retain=0`; the negative offset
  is the WS4 partial-cut sentinel that retains the fragment's current age.
  Thinned THIN is a self transition; thinned CC is
  `begin=40,end=1000,new_track=managed,offset=0`; managed THIN is self and the
  existing natural/managed CC treatments remain. Added
  `feature.Yield.<p>.thinned.Total` and THIN/CC
  `product.HarvestedVolume`/`product.Treated` labels for every state. Rebuilt
  the national 990-m dataset (6,807,192 fragments, 1,984,017 blocks, 2,799
  tracks, 2,799 strata, 5,598 treatments, 2,799 features, 11,196 products,
  195 account labels) and the G2 30-m pilot (2,446,363 fragments, 932,041
  blocks, 12 tracks, 24 treatments, 48 products, 15 account labels); both
  `ws4 validate` exit 0. The national CC simulation is unchanged at
  968,900,774.756 m3 harvested and 7,514,902.98 ha treated; the pilot CC run is
  unchanged at 6,547,384.791 m3 and 17,844.30 ha. Added
  `workflows/ws4_instances/run_ws4_thin_transition.py`, the
  `patches/ws4-negative-offset-retain.patch` sentinel patch, tests, and
  `docs/ws4-thin-treatment.md`. A 40-block, 13-province transition run applied
  THIN at offset 0 and CC at offset 10: THIN harvested 588,608.208 m3 and
  treated 6,273.540 ha; the offset-0 thinned feature equals the pre-treatment
  volume (age retained); CC harvested 671,252.422 m3 at age+10, moved the same
  6,273.540 ha to managed (final managed 195,071.522 m3), and left zero
  thinned value. Reran the national WS4 119 Mm3 chain and OSeCAN handoff to
  refresh the national manifest hash; all numeric results are unchanged
  (118,977,392.87970258 m3, 45 rows, official OSeCAN `80caa91c...` unchanged,
  21/21 frozen reference and 7/7 WS4 tiers). No thinning or planting yield
  response is claimed. The full 3,345-tile coverage, 24-tile tiled sample,
  tiled chain, and tiled OSeCAN artifact were not rebuilt; the tiled chain's
  recorded national manifest hash is stale (`b4638c35...`) while its tiled
  results are unchanged. No unexpected `D`; no UI, frozen chain v5.1, or
  official OSeCAN change.

- **Built the 119 Mm3 chain and OSeCAN handoff from the full national 30-m
  tiled WS4 coverage (P7.48).** Added
  `workflows/national/facilities/ws4_tiled_chain_119m.py` and
  `ws4_tiled_osecan_handoff.py`, focused tests, and
  `docs/ws4-tiled-chain-119m.md`. Scanned all 3,345 built/validated tile
  datasets (3,562 candidates accounted for; 203 NU zero-harvest and 14
  no-forest skips), reading 1,678,150,739 blocks and 1,431,297,895 eligible
  blocks. Pass 1 ranked `area_ha × curve(block offset)` and retained the top
  20,000 eligible blocks per tile (62,163,912 candidates; 13.456 billion m3
  approximate). A per-province top-2,000,000 pool passed the 10% margin, and
  pass 2 computed exact fragment-age volumes for the top 50,000 provincial
  candidates before re-selecting whole blocks. Final selection: 427 blocks in
  126 tiles, 1,063,108.89 ha, exact harvest 118,988,870.593 m3 versus
  118,977,339.1 m3 (+11,531.493 m3, 0.0097%); every province meets or exceeds
  target, NU is zero. Exact/approximate ratios range 1.0036-1.0619 by
  province. Frozen v5.1 coefficients give solid 37,676,824.035 /
  37,673,172.685 m3, pulp 12,067,593.917 / 12,066,424.418 odt, process
  residue 498.798706 / 498.750367 PJ, harvest gross 444.459682 / 444.416608
  PJ, harvest 60% 266.675809 / 266.649965 PJ, total gross 943.258388 /
  943.166975 PJ on `ws4_achieved` / `scaled_to_119m_control` versus frozen
  37,673,626.761 m3, 12,066,311.270 odt, 498.750917 / 444.410766 / 266.646460
  / 943.161683 PJ; the scaled national harvest is exactly 118,977,339.1 m3.
  The origin-province OSeCAN handoff uses frozen v10 zone weights and official
  tiers: 182 zone rows conserve national totals, frozen reference 21/21
  matches handoff v10, tiled 119 Mm3 tier positions match 7/7 on both bases,
  and official OSeCAN is unchanged (146 files, `80caa91c...`, 0 changed).
  Three selected tiles passed `ws4 validate` and one-year `CC` simulation,
  reproducing exact selected volume/area (max volume delta 1.2e-10 m3). Added
  `data/derived/national/facilities/ws4_tiled_chain_119m/` including the
  nested `osecan/` zone/tier files, summary, manifest, and report. Candidate
  Parquet staging remains in gitignored `tmp/`. Labels `model_estimate` /
  `observed=false` / `policy_grade=false` / `national_claim=false` /
  `ws4_derived=true` / `tiled_30m=true` / `official_osecan_changed=false`;
  no UI, official OSeCAN, frozen chain v5.1, national 990-m dataset, or tiled
  dataset change; no unexpected `D`.

- **Added staged, resumable national 30-m tiled WS4 coverage and completed
  all four stages (P7.47).** Extended
  `workflows/ws4_instances/build_scanfi_tiled_30m.py` with a documented
  four-stage province plan (`--stage stage1..stage4`), hash+validation resume
  (`--resume`), datasets-only coverage mode (`--datasets-only`), deterministic
  `--simulate-sample N`, an explicit 120 GB storage gate, and cumulative
  built/skipped coverage accounting. Stage counts from the committed candidate
  CSV: stage1 Atlantic+territories 1,254 (NB 50, NS 47, PE 13, NL 243, YT 232,
  NT 466, NU 203); stage2 BC+AB 713; stage3 SK+MB 494; stage4 ON+QC 1,101;
  total 3,562. The gate reported 5,150.420 GB free versus the 120 GB minimum;
  projected full-profile storage 96.900 GB. Stage 1 built and validated 1,042
  tiles with 203 NU zero-harvest skips and 9 no-forest skips; Stage 2 built
  and validated 709 tiles with 4 no-forest skips; Stage 3 built and validated
  all 494 tiles; Stage 4 built and validated 1,100 tiles with 1 no-forest skip
  (`D29|QC|S12`). All 3,562 candidates are accounted for: 3,345
  built+validated, 203 zero-harvest skips, 14 no-forest skips, 0 remaining;
  `full_run.status=complete`, `coverage_complete=true`. Cumulative built
  totals: 4,560,930,641 fragments, 1,678,150,739 blocks,
  410,483,757.69 ha forest, 58.548 GB local storage. Twenty sample tiles were
  simulated for 20 years: 66,087,505.551 m3 harvested, 303,088.95 ha
  treated/managed, equal to scheduled area. Independent 32-worker validation
  sweeps passed 1,100/1,100 new Stage 4 tiles and 3,345/3,345 total built
  tiles. Added stage/resume/storage tests and
  `docs/ws4-tiled-30m-staged-national.md`; updated ROADMAP P7.47. Labels
  `model_estimate` / `observed=false` / `policy_grade=false` /
  `national_claim=false` / `tiled_30m=true`; no UI, official OSeCAN, chain
  v5.1, national 990-m, G2 pilot, or 24-tile sample change; no unexpected `D`.

- **Built the tiled 30-m national WS4 architecture and representative run
  (P7.46).** Added one WS4 dataset per committed 50-km supply node, with each
  30-m SCANFI forest pixel as a fragment and 8-neighbour equal
  `(age_class, curve_key)` cliques as blocks. The inventory geometry is the
  50-km subcell intersected with its province (the committed
  `subcell_geometry_area_ha`), so the 3,562 candidates (3,164 unique
  rectangles; 398 multi-province rectangles) partition the land base. Built all
  24 representative tiles: the highest-harvest node in each of 12
  positive-harvest provinces plus all 13 committed PEI nodes across six parent
  tiles; NU has zero harvest and is skipped. Selected totals: 27,164,931
  fragments, 10,075,337 blocks, 2,444,843.79 ha forest, 576.06 MB local
  storage. All 24 `ws4 validate` runs exit 0 and all 24 20-year/10% CC
  simulations pass with treated area equal to scheduled area. The national
  manifest lists all 3,562 candidates, per-tile counts/validation/simulation,
  provenance hashes, totals, extrapolation, and the exact full-run command.
  Area-scaled full-national projection: ~4.57B fragments, ~1.69B blocks,
  ~96.9 GB total (57.6 GB dataset + 37.5 GB run outputs); the full build was
  not run and `full_run.status=not_run`. Added
  `workflows/ws4_instances/build_scanfi_tiled_30m.py`,
  `tests/test_ws4_tiled_30m.py`, and `docs/ws4-tiled-30m-national.md`; the
  pilot builder now exposes generic node selectors, province geometry helpers,
  precomputed source records, and sparse block labelling. Labels
  `model_estimate` / `observed=false` / `policy_grade=false` /
  `national_claim=false` / `tiled_30m=true` / `tile_resolution_m=30000` /
  `inventory_resolution=30m`; no UI, official OSeCAN, chain v5.1, national
  990-m, or G2 pilot change; no unexpected `D`.

- **Rebuilt the OSeCAN handoff from the WS4-driven 119 Mm3 chain (P7.45).**
  Added `forestry_osecan_handoff_ws4` with the frozen handoff-v10 13-zone
  weights applied on the explicit origin-province WS4 basis. The WS4 chain is
  origin-province, while handoff v10 process residue is facility-province, so
  zone rows are not compared directly; only national totals and tier positions
  are compared. Both `scaled_to_119m_control` (primary control-total basis) and
  `ws4_achieved` are reported. Scaled national PJ: process 0 / 124.687729 /
  249.375457 / 374.063186 at 0/25/50/75%, harvest 155.543779 / 266.646477 /
  333.308097 at 0.35/0.60/0.75; achieved: 0 / 124.687785 / 249.375570 /
  374.063355 and 155.543849 / 266.646598 / 333.308247. Every province's zone
  weights sum to one; 182 zone rows conserve national totals (max PJ gap
  1.31e-11). Frozen v5.1 21/21 tier positions match handoff v10; the WS4
  119 Mm3 chain matches 7/7 per basis with zero tier changes, while the 100/150
  positions are marked not available rather than fabricated. Added
  `workflows/national/facilities/forestry_osecan_handoff_ws4.py`, focused tests,
  `docs/ws4-osecan-handoff.md`, and the data artifact. Official OSeCAN tree
  unchanged (146 files, `80caa91c...`, 0 changed files); frozen v10/v9/WS4
  inputs unchanged; no unexpected `D`. Labels are `model_estimate` /
  `observed=false` / `policy_grade=false` / `national_claim=false` /
  `ws4_derived=true`; no UI, official OSeCAN, candidate-limit, or chain v5.1
  change.

- **Built the WS4-driven 119 Mm3 harvest and chain comparison (P7.44).**
  Selected 45 whole natural/unmanaged blocks (`offset >= 40`) from the
  national 990-m WS4 estate against the 118.9773391 Mm3 provincial control
  using a descending-volume greedy with a minimum-overshoot final block. No
  block volume was scaled or fabricated. The one-year CC run at offset 0
  harvested 118,977,392.880 m3 (+53.780 m3 versus target) on 1,083,739.05 ha
  across 13 jurisdictions; NU remains zero. `ws4 validate` exits 0 and the
  run reproduces selected block volume and area by province exactly. Applied
  the frozen chain v5.1 per-province coefficients on `ws4_achieved` and
  `scaled_to_119m_control` bases: solid 37,673,641.463 / 37,673,624.433 m3,
  pulp 12,066,317.395 / 12,066,311.941 odt, process residue 498.751140 /
  498.750915 PJ, harvest gross 444.410997 / 444.410796 PJ, harvest 60%
  266.646598 / 266.646477 PJ, and total gross 943.162137 / 943.161711 PJ
  versus frozen 37,673,626.761 m3, 12,066,311.270 odt, 498.750917 / 444.410766
  / 266.646460 / 943.161683 PJ. Added the schedule, one-year run,
  `data/derived/national/facilities/ws4_chain_119m/`,
  `workflows/national/facilities/ws4_chain_119m.py`, focused tests, and
  `docs/ws4-chain-119m.md`. The residue curve and OSeCAN handoff were not
  rebuilt because the existing workflows are frozen to the v5.1 facility
  assignment and zone weights; only chain totals were rebuilt and no tier
  position is claimed. Labels are `model_estimate` / `observed=false` /
  `policy_grade=false` / `national_claim=false` / `ws4_derived=true`;
  `official_osecan_changed=false` and `chain_v51_unchanged=true`. No UI,
  official OSeCAN, frozen chain v5.1, or national WS4 dataset change; no
  unexpected `D`.

- **Built the national WS4 forest estate at 990-m fragments (P7.43).** Kept
  SCANFI reads at 30 m but changed the WS4 fragment resolution to 990 m
  (33 × 33 pixels, 98.01 ha maximum) so the national estate is tractable as
  one dataset. Chunk-scanned 21,246,666,606 aligned pixels once in 8-block-row
  strips, aggregated 6,807,192 forest fragments (411,250,630.32 ha / 4.1125M
  km²), and labelled 1,984,017 8-neighbour blocks without clipping at 50-km
  subcell windows. Parent assignment used the true
  `subcell ∩ (tile ∩ province)` allocation geometry at 990 m; 4,874,088.24 ha
  of forest-class pixels outside that allocation are reported as excluded,
  not imputed. Resolved 770 RSYC tile group/generic curves and used 718 across
  933 province-curve pairs and 1,866 natural/managed tracks. Broadleaf uses the
  tile generic fallback where the literal broadleaf group row is absent; no
  species-specific curve is used nationally. Published the 12-table WS4
  dataset at `data/derived/ws4/scanfi-national-990m/dataset/` with
  `inventory_resolution=30m`, `ws4_fragment_resolution=990m`, source hashes for
  the two rasters, RSYC CSV, RSYC tile GPKG, and 50-km node CSV, a 33,284-row
  province-stratified CC schedule (2.0% of eligible blocks; 7,514,902.98 ha),
  and a 20-year run. `ws4 validate` exits 0; simulation harvests
  968,900,774.756 m3, establishes 7,514,902.98 ha of managed area, and reports
  final managed yield 448,784,158.666 m3 and final unmanaged yield
  49,594,899,616.869 m3 at offset 19. Added
  `workflows/ws4_instances/build_scanfi_national_estate.py`, focused unit and
  slow WS4 smoke tests, and `docs/ws4-national-estate-990m.md`. Labels remain
  `model_estimate` / `observed=false` / `policy_grade=false`;
  `national_scope=true` but `national_claim=false`; no UI, official OSeCAN, or
  chain v5.1 change; no unexpected `D`.

- **Built the first WS4 national forest-estate pilot from SCANFI pixels and
  RSYC curves (P7.42).** Selected `G2|BC|S32` as the highest-harvest BC 50-km
  supply node (228,408.1768 m3; parent `G2|BC`, tile G2, row 3, col 2), rebuilt
  its 50-km subcell from the EPSG:3978 RSYC tile, and transformed the polygon
  into the SCANFI custom NAD83 Lambert CRS with rasterio/pyproj (the raster is
  not EPSG:3978). Compiled 2,446,363 30-m forest fragments (220,172.67 ha) into
  932,041 8-neighbour `(age_class, curve_key)` cliques across four G2 curves
  (coniferous, generic broadleaf, PINU.CON, PSEU.MEN). Published the 12-table
  WS4 dataset at `data/derived/ws4/scanfi-pilot-G2-BC-S32/dataset/` with a
  hashed manifest, a 89,895-row CC schedule (17,844.30 ha), and a 50-year run.
  `ws4 validate` exits 0; the simulation harvests 6,547,384.791 m3 and
  establishes 17,844.30 ha of managed area (final managed yield
  5,915,085.904 m3 at offset 49). The managed track intentionally shares the
  natural RSYC curve: no planting-response data exists, so only the
  management-state transition is modelled. Added the fail-closed builder
  `workflows/ws4_instances/build_scanfi_estate_pilot.py`, focused fragment/
  block/curve/schedule/validate-simulate tests, and
  `docs/ws4-national-estate-pilot.md`. Labels remain `model_estimate` /
  `sensitivity_only`; no UI, official OSeCAN, or chain v5.1 change; no
  unexpected `D`.

## 2026-11-25

- **Added harvest-residue component breakdown provenance v1 (P7.41).**
  Added `harvest_residue_component_breakdown_v1`, its focused regression test,
  and `data/derived/national/facilities/harvest_residue_component_breakdown_v1/`.
  The artifact splits the 119 Mm3 chain gross harvest residue into stem
  127.832 PJ (6.910 M odt), branch 215.895 PJ (11.670 M odt) and foliage
  100.684 PJ (5.442 M odt), total 444.411 PJ (24.022 M odt); branch+foliage is
  316.579 PJ. Branch/foliage uses E1 measured BC/QC/NB/YT ratios and E2c
  synthetic 36-tree ratios for AB/SK/MB/ON/NS/PE/NL/NT; NU is zero. Tops are
  not separately modelled and no tops number is invented. Uniform
  0.35/0.60/0.75 recovery scenarios are 155.544 / 266.646 / 333.308 PJ; no
  environmental or technical recovery constraint is modelled. Per-province
  conservation and model-card §5.3 cross-checks pass; 10 focused tests and
  ruff pass. Labels remain `model_estimate` / `observed=false` /
  `policy_grade=false` / `national_claim=false`; no UI or official OSeCAN
  change; no unexpected `D`.

## 2026-11-23

- **Froze the transport/siting addendum and scope-decision pause (P7.40).**
  Added `docs/addendum-national-transport-siting-v1.md` as a completed,
  frozen internal addendum consolidating the road-factor/OSRM audit v2 (81
  pairs, 11 jurisdictions; proxy error 18.86% -> 8.87%), 525 supply nodes,
  assignment v10 at 119 Mm3 (3.392 B CAD/yr, 270.289 km, 296 facilities,
  1.95% cross-border, 54.08% proxy share), chain v5.1 all cases (2.702 /
  3.392 / 5.018 B CAD/yr at 100/119/150 Mm3), transport cost v1 (11.50 CAD/m3
  and 2.83 CAD/GJ at 100 km; 51.45 CAD/m3 at 500 km; T1/T2, T3, and T4
  crossings about 85/115/127 km at face value), generic greenfield k-median
  (k=20 1.749 B / 132.0 km versus existing-only 3.220 B / 255.8 km, -45.7%,
  diminishing after k=13; 1.428 / 1.749 / 2.307 B at 100/119/150), break-even
  thresholds (37.14-63.00 / 40.55-59.47 / 45.31-74.09 CAD per m3/yr; k=20
  37.80/40.87/46.47), and class-specific siting (k=5 per class 3.179 B /
  252.4 km versus generic 20 modules 1.749 B / 132.0 km, +81.8%). Added
  addendum pointers in both model cards. Recorded the explicit stop rule: no
  further proxy or siting iteration until Taco and the energy team confirm
  facility siting/transport is in C2070 scope. Created annotated tag
  `national-transport-siting-addendum-v1`; no earlier tag moved. Only
  documentation changed: no code, model artifact, UI, or official OSeCAN
  change, and no unexpected `D`.

- **Added class-specific greenfield siting screen v1.** Added
  `greenfield_class_siting_v1`, its focused regression test, planning note, a
  post-freeze model-card subsection, and
  `data/derived/national/facilities/greenfield_class_siting_v1/`. The screen
  splits the 118.977 Mm3 node harvest by v5.1 E1/E2c province/class feedstock
  shares (SAW 45.617, PULP 52.680, PANEL 7.467, PELLET 10.925, BIO 2.287
  Mm3), partitions the 591 capacity-v3 facilities by class (405/55/32/54/45),
  and chooses k=0..5 unlimited-throughput class modules per class with exact
  capacitated transport-LP re-evaluation (255 solves; 2047 candidate nodes).
  Aggregate k=0 is 5.181 B CAD/yr at 420.9 km; k=5 (25 modules) is 3.179 B at
  252.4 km, 27.87% module share, 63.33% >=150 km and 29.51% >=300 km, saving
  2.002 B (38.64%) versus k=0. At the exact 20-module count match (class k=4),
  cost is 3.314 B at 263.7 km versus generic k=20 1.749 B at 132.0 km
  (+89.51%); class k=0 is 60.90% above generic k=0. All 129 validation checks
  pass; 9 new tests and 29 existing greenfield tests pass; ruff passes; the
  manifest verifies its outputs and inputs. Every row is `model_estimate`,
  `observed=false`, `policy_grade=false`, `transport_only_siting_screen`,
  `not_investment_advice`; no capital, permitting, technology, landbase,
  class-capacity, national, policy, UI or official OSeCAN claim. No unexpected
  `D`.

- **Documented and froze the national transport/siting layer v1.** Added
  `docs/model-card-national-transport-siting.md` and a companion-card
  cross-reference plus refreshed transport limitation in
  `docs/model-card-national-facility-chain.md`; updated `ROADMAP.md` and this
  change log. The card covers the 11 province road/haversine factors and 81/81
  public OSRM sample, transport cost v1 (604 CAD/trip and 11.50 CAD/m3 at
  100 km base; 52.5 m3 payload, empty return), 525 supply nodes / 486 positive,
  assignment v10 (118.977 Mm3, 296 facilities, 3.392 B CAD/yr, 270.289 km
  mean), chain v5.1 transport (2.702 / 3.392 / 5.018 B CAD/yr at 100/119/150
  Mm3), the greenfield k-median screen (k=20 1.749 B CAD/yr and 131.973 km at
  119 Mm3; 1.428 / 1.749 / 2.307 B at 100/119/150; k=13 diminishing in all
  cases), and the 119 Mm3 break-even annualized capital threshold
  (40.55-59.47 CAD per m3/yr; 40.87 at k=20). Documented limitations include
  centroid/node screening geometry, heuristic siting, generic unlimited
  modules, no capital or permitting estimate, no class capacity, and no
  official OSeCAN change. Seven transport/siting manifests verify 64/64
  entries; no unexpected `D`. Created annotated tag
  `national-transport-siting-v1` at the documentation commit, recording data
  commits `16e979a` (assignment v10), `1f0a02a` (greenfield siting),
  `5b7d717` (break-even), and `068787d` (case screen). No code, model artifact,
  UI, or official OSeCAN change.

- **Published national portal v3.2 with Facilities v5.1 transport-aware
  assignment.** Built `ui_publications/national-portal-v3.2/` from live UI
  commit `59318fd`: a 92-file, 13,339,368-byte static bundle with the
  689-record/608-mapped facilities ledger, 100/119/150 Mm3 assignment-v10
  scenarios (270/296/333 facilities used), transport cost 2.702/3.392/5.018
  billion CAD/yr and mean distance 255.3/270.3/319.8 km, and the frozen v5.1
  chain v9 summary at `facilities/2`. The publication guard rejects `/api`;
  `/api/probe` returns 404. Desktop/mobile Chromium smoke: 0 console, page,
  failed-request or HTTP>=400 errors, no horizontal overflow at 390 px, and
  the "not official OSeCAN" badge present. Switched the port-8131 static
  origin to v3.2 and tagged `ui-national-portal-v3.2`. No official OSeCAN
  change; no unexpected `D`.

- **Updated the Facilities view to v5.1 transport-aware assignment.** The
  100/119/150 Mm3 facility scenarios and province x class ledger now read the
  assignment-v10 facility utilization/province CSVs instead of chain v6;
  capacity-v3 counts/capacities and the eligible facility set remain
  unchanged. The national chain summary reads chain v9 products/residue and
  v10 transport: 2.702 / 3.392 / 5.018 billion CAD/yr and 255.3 / 270.3 /
  319.8 km, with >=150 km shares 45.67 / 48.62 / 55.97% and >=300 km shares
  27.36 / 30.16 / 33.99%. Facilities used are 270 / 296 / 333; products and
  residue stay invariant. The static export is `facilities/2` /
  `ui_facilities_v2` and is regenerated only from committed CSVs (33 source
  hashes). The view remains one map and one table, read-only, with no
  official OSeCAN change. Added v10 reproduction, transport-value and no-
  stale-v6 tests; desktop/mobile and chain/table screenshots captured under
  `tmp/facilities-v51-*.png`. No static publication was built.

- **Extended assignment v10 to 100/150 Mm3 and froze chain v5.1.** Added
  `national_facility_assignment_v10_cases` (v10 case extension case files; 119 primary
  CSVs byte-identical), `facility_residue_supply_v9`,
  `national_residue_curve_v9`, `national_facility_chain_scenarios_v9`,
  `forestry_osecan_handoff_v10`, `forestry_osecan_scenarios_v9`, and six data
  artifacts. All three cases use the same 525 nodes, capacity-v3 facilities
  and 1.2x floor, and transport cost v1 curve; 100/150 scale each province's
  119 Mm3 node vector. Transport cost is 2.702 / 3.392 / 5.018 billion CAD/yr
  versus 3.900 / 4.958 / 6.793 for assignment-v6 local-first; mean road
  distance is 255.33 / 270.29 / 319.79 km versus 375.33 / 402.12 / 438.28 km.
  National products and residue are invariant at each case (process residue
  419.238 / 498.751 / 626.865 PJ). Facility process-residue HHI falls from
  0.032562 to 0.023893 at 100 Mm3 and 0.028928 to 0.019132 at 150 Mm3.
  OSeCAN handoff v10 adds explicit all-case zone summaries, reproduces
  handoff v9 at 119, and keeps all 21 tier positions unchanged;
  `transport_cost_in_osecan=false`. Six v5.1 manifests verify 68/68 entries;
  119 assignment/chain/facility/curve/handoff/scenario guards pass; official
  OSeCAN tree unchanged (146 files, `80caa91c...`); no unexpected `D`. All
  rows are `model_estimate`, `observed=false`, `policy_grade=false`,
  `national_claim=false`. Created annotated tag
  `national-facility-chain-v5.1` at the documentation commit, recording model
  commit `2775317` and data commit `0d3b2ff`. No UI or official OSeCAN
  change.

- **Integrated assignment v10 into facility chain v5 and froze it.** Added
  `facility_residue_supply_v8`, `national_residue_curve_v8`,
  `national_facility_chain_scenarios_v8`, `forestry_osecan_handoff_v9`,
  `forestry_osecan_scenarios_v8`, their focused contract test, and the five
  data artifacts. The 119 Mm3 reference now uses assignment v10 node
  transport-aware flows; 100/150 Mm3 remain assignment-v6 local-first
  sensitivity cases. National products and residue are invariant (process
  residue 498.751 PJ, harvest gross 444.411 PJ, recoverable 60% 266.646 PJ).
  Assignment v10 uses 296 facilities versus 208, cross-border volume rises
  0.036 to 2.325 Mm3, transport cost falls 4.958 to 3.392 billion CAD/yr
  (-31.59%), mean road distance falls 402.12 to 270.29 km, and the >=150 km
  share falls 83.83% to 48.62%. Process-residue cross-border share rises
  5.22% to 8.50% while facility HHI falls 0.028873 to 0.023211. OSeCAN tiers
  are unchanged at all 21 scenario/stream/case positions; process-residue PJ
  shifts between zones (process 50%: Q1 -5.505, Q2 -3.509, L1 +6.708, T1
  +2.634 PJ) because facility provinces change. Transport cost is a separate
  chain summary and is not in official OSeCAN tiers. All rows are
  `model_estimate`, `observed=false`, `policy_grade=false`,
  `national_claim=false`. Eight focused tests and 37 existing tests pass;
  five v5 manifests (46 entries) plus three upstream manifests (27 entries)
  verify 73/73; the official OSeCAN tree is unchanged (146 files,
  `80caa91c...`); no unexpected `D`. Created annotated tag
  `national-facility-chain-v5` at the documentation commit, recording model
  commit `0943b12` and data commit `86ad555`. No UI or official OSeCAN change.

- **Added node-level transport-aware assignment v10.** Added
  `national_facility_assignment_v10.py`, focused conservation/capacity/
  arithmetic/comparison/label tests, and
  `data/derived/national/facilities/national_facility_assignment_v10/`.
  V10 replaces the v9 province-centroid origin with the 525 committed RSYC
  supply nodes (486 positive-volume nodes, 39 zero-volume NU nodes) and solves
  a bipartite node-to-facility transportation LP with the same capacity v3
  finite limits, 1.2x provincial floor, 118.977 Mm3 harvest total, transport
  cost v1 curve, and 500 km cross-border preference penalty. Node-facility
  distance is haversine x facility-province road factor; the committed
  81-pair public OSRM sample is reused as an external check, with no full OSRM
  routing. V10 transport is 3.392 billion CAD/yr at 270.3 km mean distance,
  48.62% at or above 150 km and 30.16% at or above 300 km, with 296 facilities
  and 54.08% proxy share. The v9 facility allocation held fixed at node origins
  reproduces the committed 677.5 km node mean; v10 reduces that mean by
  407.2 km (60.11%) and transport cost by 4.839 billion CAD/yr. A diagnostic
  distance-only LP with the same capacities reaches 255.8 km, and the
  unconstrained nearest-facility weighted mean is 191.5 km, so facility
  geography and capacity still set the residual floor. Capacity, floor,
  products, residue, UI and official OSeCAN are unchanged; no greenfield siting
  or policy claim is made. Every row is `model_estimate`, `observed=false`,
  `policy_grade=false`, `national_claim=false`. Nine focused tests and ruff
  pass; no unexpected `D`.

- **Added supply-node distance v1.** Added
  `supply_node_distance_v1.py`, focused node/conservation/distance/band/label
  tests, and `data/derived/national/facilities/supply_node_distance_v1/`.
  The artifact replaces province-centroid origins with 525 open RSYC 150-km
  tile x province harvest nodes, assigns the unchanged 118.977 Mm3 provincial
  harvest in proportion to located RSYC age-100 standing volume, and carries
  SCANFI forest area as a transparency and sensitivity weight. RSYC
  district-fallback area with no province intersection (16.26 Mm3, 0.03% of
  raw RSYC production) is excluded rather than given a fabricated location.
  At the unchanged v9 assignment, assigned-volume-weighted mean distance rises
  from 522.0 km at centroids to 677.5 km at nodes (+29.8%); the >150 km share
  rises from 83.5% to 92.7% (+9.21 pp) and the >300 km share from 49.3% to
  79.1% (+29.79 pp); modelled base transport cost rises 28.96% (53.64 to
  69.18 CAD/m3). The all-facility distribution and the assigned-facility band
  table are reported separately. A paired 81/81 public OSRM demo sample at the
  highest-weight node gives median road/haversine 1.4562 versus 1.4672 at
  centroids, but province-level factor transfer ranges from -39.8% (QC) to
  +31.7% (NB), so the centroid-fitted factor is not node-invariant; no factor
  is changed. Every row is `model_estimate`, `observed=false`,
  `policy_grade=false`, `national_claim=false`, `assignment_change=false` and
  `official_osecan_changed=false`; no UI or official OSeCAN surface is changed.
  Eleven focused tests and ruff pass; no unexpected `D`.

- **Added transport-radius capacity gap v1.** Added
  `transport_capacity_gap_v1.py`, focused band/capacity/conservation/label
  tests, and `data/derived/national/facilities/transport_capacity_gap_v1/`.
  The screening artifact groups v8 and v9 assigned harvest volume into
  `[0,50)`, `[50,100)`, `[100,150)`, `[150,300)` and `[300,∞)` km bands by
  origin province and destination facility class, compares it with eligible
  same-province capacity v3 capacity in the same bands, and reports local
  access gaps, >150/>300 km exposure, and a 50 km localization counterfactual.
  At 118.977 Mm3, v9 moves 99.34 Mm3 (83.5%) at or above 150 km and 58.66 Mm3
  (49.3%) at or above 300 km, versus 99.81 Mm3 (83.9%) and 67.42 Mm3 (56.7%)
  in v8. QC, ON, NL, MB and SK meet the high >300 km exposure screen; QC SAW
  ranks first in the v9 localization screen. Distances remain unweighted ADM1
  province-centroid to facility screening distances, not harvest-node or routed
  distances, so the result is an accessibility screen, not a siting study.
  Every row is `model_estimate`, `observed=false`, `policy_grade=false`,
  `national_claim=false` and `official_osecan_changed=false`; no UI or official
  OSeCAN surface is changed. Nine focused tests and ruff/mypy pass; no
  unexpected `D`.

- **Added transport-aware assignment v9 and facility transport costs.** Added
  `national_facility_assignment_v9.py`, focused arithmetic/conservation/
  capacity/comparison tests, and
  `data/derived/national/facilities/national_facility_assignment_v9/`. The run
  prices every v8 assignment row with the committed transport cost v1 curves
  (52.5 m3 base payload, empty return, 2026 CAD), aggregates facility and
  origin-province totals, and compares transport-only CAD/GJ with the four
  face-value supply-curve tiers under an explicit undocumented-currency caveat.
  V8 primary transport is 6.817 billion CAD/yr (57.30 CAD/m3, 14.078 CAD/GJ,
  558.5 km weighted mean). V9 is a bipartite transportation linear program that
  minimises transport cost plus the v8 500 km cross-border rule expressed in
  cost (51.45 CAD/m3), subject to capacity v3, the 1.2x floor, and the 119 Mm3
  offers. V9 transport is 6.382 billion CAD/yr (53.64 CAD/m3, 13.180 CAD/GJ,
  522.0 km mean, 203 facilities), 6.4% below v8, with unchanged local/cross
  volume (36,376 m3 cross from NT only) but a higher proxy share (0.3989 to
  0.5287) reported as an evidence trade-off. Under the transport-only face-value
  screen, 112.2 million m3 (94.3%) exceeds T1/T2 and 110.0 million m3 (92.4%)
  exceeds T3/T4; no policy claim is made. Every row is `model_estimate`,
  `observed=false`, `policy_grade=false`, `official_osecan_changed=false`; no UI
  or official OSeCAN surface is changed. 10 new tests pass; ruff passes; no
  unexpected `D`.

- **Added the national truck transport cost component v1.** Added
  `transport_cost_v1.py`, its focused arithmetic/unit/range/label tests, and
  `data/derived/national/facilities/transport_cost_v1/`. The component is a
  bottom-up 2026 CAD model of a loaded trip with an empty return: StatCan
  Vancouver diesel (12-month min/mean/max), StatCan BC transport-operator wages
  with CPI escalation and low/high occupation anchors, fuel burn, driver hours,
  maintenance, tires, capital (strict-open tractor + trailer, MEPI-escalated),
  interest, insurance and overhead. It reports CAD/m3, CAD/ODT, CAD/ODT-km and
  CAD/GJ for 50/100/150/300/500 km one-way and 45/52.5/60 m3 payloads, with a
  stacked low/base/high stress envelope. Base cost is 6.51 CAD/m3 at 50 km and
  51.45 CAD/m3 at 500 km (52.5 m3). Against the adopted supply-curve tiers at
  face value, base transport alone exceeds T1/T2 beyond 84.9 km, T3 beyond
  115.0 km and T4 beyond 127.4 km; by 500 km every modelled scenario and payload
  exceeds all four tiers. The comparison carries an explicit undocumented-
  currency/parity caveat because the interface has no FX or price-year basis.
  A public 63,500 kg GVW / 45,500 kg payload screen shows the modelled residue
  loads are volume-limited, not mass-limited. Assignment v6 and road-distance
  factors are context only. Every row is `model_estimate`, `observed=false`,
  `policy_grade=false`, `assignment_change=false`, `national_claim=false`; no
  UI or official OSeCAN input is changed. 14 focused tests pass; ruff and mypy
  pass. No unexpected `D`.

- **Expanded the OSRM audit and reran local assignment v8 with province
  road factors.** Added `facility_road_distance_audit_v2.py`,
  `national_facility_assignment_v8.py`, focused tests, and the two data
  artifacts. The audit sampled 81 deterministic equal-frequency haversine
  quantile pairs across 11 jurisdictions with eligible located facilities
  (10 per province where available; SK/MB/PE/YT in full; NT/NU have none) and
  completed 81/81 OSRM demo routes at 1.2 s spacing with no paid key. Eleven
  province median road/haversine factors were fitted with n, IQR, 90%
  bootstrap CI, physical/Tukey outlier flags and a [1.0, 3.0] cap: BC 1.474,
  AB 1.305, SK 1.397, MB 1.456, ON 1.359, QC 2.418, NB 1.488, NS 1.204,
  PE 1.110, NL 2.004, YT 1.725. Mean absolute proxy error improves from
  18.86% to 8.87%; within-10% from 37.0% to 67.9%. Assignment v8 applies the
  facility-province factor to the v6 geometry and keeps capacity v3, the 1.2x
  floor, products and residue unchanged. At 119 Mm3 it assigns 118.977 Mm3
  (118.941 local, 36,376 cross-border), 39.89% proxy, 208 facilities, HHI
  0.01287, identical to v6 because a uniform province factor cannot reorder
  local candidates; the NT residual recipient did not switch. The two
  reference scenarios change only cross-border destinations (NT in
  `published_plus_proxy`, MB in `published_only`); their local/cross-border
  totals are unchanged. Volume-weighted mean road distance rises 402.12 to
  558.54 km (+38.9%). Labels remain `model_estimate` / `observed=false` /
  `policy_grade=false`; no national single factor, no national claim, no UI or
  official OSeCAN change. Fifteen focused tests pass and 111 existing
  assignment/audit/UI tests pass. No unexpected `D`.

- **Packaged the 12 D1/D2 OSeCAN candidate cases as read-only files.** Added
  `osecan_candidate_cases_v1.py`, its focused test, and
  `data/derived/national/facilities/osecan_candidate_cases_v1/`. The package
  crosses harvest recovery 0.35/0.60/0.75 with process availability
  0/25/50/75% at the 119 Mm3 planning allocation: 12 cases, 2 streams, 13
  zones, 312 candidate rows. `case_index.csv` carries the D1/D2 grid and
  stream-separated national PJ/tier; `candidate_activity_limits.csv` carries
  zone PJ/ODT, SUPBCW technology suggestion, the B1/B2 official 2050 limits
  and ratio/headroom where a zone-specific official limit exists, and
  `candidate_status=read_only_candidate_not_applied`; and
  `comparison_supply_curve.csv` compares each case/stream with the national
  T1-T4 supply curve, the 2050 OSeCAN national context, and the B1/B2 zonal
  limits. Every row is `model_estimate=true`, `observed=false`,
  `policy_grade=false`, and `official_osecan_changed=false`. Process and
  harvest remain separate and are never summed. The build fail-closes on
  unexpected `D`, reconciles zone sums to `forestry_osecan_handoff_v8`, and
  hash-checks the derived OSeCAN tree plus the three official SUPBCW schema
  files before/after. 9 focused tests pass; ruff passes. No UI or official
  OSeCAN change; no policy claim. No unexpected `D`.

- **Added the v4 energy decision-impact matrix.** Added
  `energy_decision_matrix_v1.py`, its focused test, `docs/energy-decision-matrix.md`,
  and `data/derived/national/facilities/energy_decision_matrix_v1/`. D1
  reconciles harvest recovery 0.35/0.60/0.75 to 155.544/266.646/333.308 PJ at
  T4/above_T4/above_T4; D2 reconciles process availability 0/25/50/75% to
  0.000/124.688/249.375/374.063 PJ at T1/T3/above_T4/above_T4. D3
  (biomass/waste incineration, Rubino storage-mix context) and D4 (industrial
  feedstock competition, Pehl context) are qualitative with no invented
  numbers. Screening defaults are labelled not policy: 0.60 reference-only for
  D1 and 25% conservative non-zero for D2. Every row carries
  `model_estimate=true`, `observed=false`, `policy_grade=false`,
  `national_claim=false`, and `official_osecan_changed=false`; no UI or
  official OSeCAN change; no policy claim. 8 focused tests pass; ruff passes.
  No unexpected `D`.

- **Refreshed the national chain Plackett-Burman sensitivity on v4 E1+E2c.**
  Added `national_chain_global_sensitivity_v2.py`,
  `facility_residue_supply_v7_trade.py`, their focused tests, and
  `docs/handoff-national-chain-sensitivity-v2.md`. Rebuilt the same 7-factor
  16-run PB design on chain v7 / supply v7 with donor v1 vs E2c, local v6 vs
  trade v5, stem vs total residue, 0.35/0.75 recovery, 0/75% availability,
  economics v2.3 price cases, and OSeCAN handoff v8 zone weights. The derived
  trade E2c source uses supply v7_trade; national process/harvest totals are
  assignment-invariant and BC process rises 181.409→253.214 PJ. Overall v1/v2
  ranks are unchanged (availability 1, residue 2, price 3, recovery 4,
  coefficients 5, assignment 6, zone 7); scores move for coefficients
  (0.0933→0.0459), residue (0.4127→0.4423), recovery (0.1571→0.1319) and
  assignment (0.0284→0.0437). Documented that v1's `measured_v4` was the E1
  four-province chain, not E2 v1; that E2c-total includes full 13-province
  branch/foliage while donor-total remains a measured-four-province partial
  lower bound; and that the price BC process (−0.539 PJ) and assignment
  recoverable (+13.080 PJ) effects are three-factor aliasing artifacts. 18
  focused tests pass; ruff and mypy (skip imports) pass on new files; every
  manifest hash verifies; no UI or official OSeCAN change and no
  policy/national claim. Created tag `national-chain-sensitivity-v2`. No
  unexpected `D`.

- **Drafted the v4 energy-team handoff memo and email.** Added
  `docs/energy-handoff-v4.md` as the decision-oriented companion to
  `docs/handoff-national-facility-chain-v4.md`. It records 13/13 coverage
  (4 E1 measured BC/QC/NB/YT plus 9 E2c density-calibrated
  AB/SK/MB/ON/NS/PE/NL/NT/NU), zero donor product coefficients, and no
  request/DUA dependency. At 119 Mm³: solid product 37.674 Mm³, pulp
  12.066 M odt, process residue 498.751 PJ, harvest gross 444.411 PJ,
  recoverable 155.544/266.646/333.308 PJ at 0.35/0.60/0.75, and total gross
  943.162 PJ. Records OSeCAN handoff v8 tiers (process
  T1/T3/above_T4/above_T4; harvest T4/above_T4/above_T4), the unchanged
  official OSeCAN tree (146 files, `80caa91c…`, 0 changed files), four
  decisions for the Taco/energy team (branch/foliage recovery basis,
  process-residue availability, biomass/waste incineration assumptions,
  industrial chemical feedstock versus energy demand), limitations
  (`not_assigned` grade, donor tapers/capacity/zone weights, `not_available`
  provinces), non-claims, and an 8-line draft email. Documentation only; no
  code/model/UI change, no official OSeCAN change, no request/DUA, and no new
  tag. No unexpected `D`.

- **Froze and tagged the E2c 13-jurisdiction facility chain v4.** Updated
  `docs/model-card-national-facility-chain.md` and
  `docs/handoff-national-facility-chain-v4.md` for the E1 measured + E2c
  density-calibrated chain with zero donor product coefficients; recorded that
  v3.2 froze E2 v1, E2 v2 was built but never integrated, and v4 is E2c
  (E2 v3), with 54/54 per-m³ coefficient rows unchanged from E2 v2. At
  119 Mm³, v3.2→v4 moves solid product 42.291→37.674 Mm³ (−10.92%), pulp
  10.824→12.066 M odt (+11.47%), process residue 505.333→498.751 PJ (−1.30%),
  harvest gross 390.418→444.411 PJ (+13.83%), harvest 60% 234.251→266.646 PJ,
  total gross 895.751→943.162 PJ (+5.29%) and total recoverable
  739.584→765.397 PJ (+3.49%). Open-volume checks pass for SK (0.8858), NS
  (1.4476) and PE (0.6837) within ±50%; AB, MB, ON, NL, NT and NU are
  `not_available`. OSeCAN handoff v8 maps 119 rows to 13 zones with no
  `UNMAPPED`; harvest 35% moves T3→T4 while harvest 60/75% and all process
  tiers are unchanged. Pre-freeze checks: 27 focused tests pass; all seven v4
  manifests (47 output entries) and the three unchanged upstream manifests
  (25 entries) verify, 72/72 with 0 mismatches; the official OSeCAN tree hash
  is unchanged (146 files, `80caa91c…`); a clean rebuild reproduces every
  numeric CSV byte-for-byte; no unexpected `D` in either repository. Created
  annotated tag `national-facility-chain-v4` at the documentation commit,
  recording model commit `6040963` and data commit `f0f77a0`. Documentation
  and tag only; no code/model/UI change, no public OSeCAN change and no
  national claim.

- **Integrated E2c density-calibrated coefficients into facility chain v4.**
  Added `workflows/national/facilities/e1_e2c_coefficients.py`,
  `national_product_chain_v5.py`, `facility_residue_supply_v7.py`,
  `national_residue_curve_v7.py`, `national_facility_chain_scenarios_v7.py`,
  `forestry_osecan_handoff_v8.py`, `forestry_osecan_scenarios_v7.py`, and
  `tests/test_e1_e2c_facility_chain_v4.py`. Built
  `e1_e2c_product_coefficients_v1` with 13 rows (4 E1 measured, 9 E2c
  density-calibrated, 0 donor product coefficients) and carried the v3.2
  assignment v6 / capacity v3 floor through 100/119/150 Mm³. At 119 Mm³,
  v3.2→v4 moves solid product 42.291→37.674 Mm³ (−10.92%), pulp
  10.824→12.066 M odt (+11.47%), process residue 505.333→498.751 PJ
  (−1.30%), harvest gross 390.418→444.411 PJ (+13.83%), and harvest 60%
  234.251→266.646 PJ. The frozen v3.2 baseline uses E2 v1, not E2 v2; E2 v2
  and E2c per-m³ coefficients are unchanged (54/54 rows). Open-volume checks
  pass for SK (0.8858), NS (1.4476) and PE (0.6837) against ±50%; AB, ON, NL,
  NT and NU are `not_available`, and MB density is donor evidence. Handoff v8
  maps 119 rows to 13 OSeCAN zones with no `UNMAPPED` bucket; harvest 35%
  moves T3→T4, harvest 60% and 75% stay above T4, process tiers are unchanged.
  All 27 focused tests pass; no NaN/negative; no UI/official OSeCAN change and
  no national claim. No unexpected `D`.

- **Built E2 v3 density-calibrated tree lists for the nine non-measured
  provinces.** Added `workflows/national/inventory/provincial_open_inventory_density.py`,
  `workflows/national/bucking/open_data_imputation_v3.py`,
  `tests/test_open_data_imputation_v3.py`, and
  `docs/handoff-e2-v3-density-calibrated-tree-lists.md`. Derived
  `data/derived/national/inventory/provincial_open_inventory_density_v1/`
  with province-specific expansion: SK 2,033.65 stems/ha from FRI
  `BA`/`QMD`-implied total stem density (`MSTEMS` merchantable cross-check),
  NS 1,409.82 from `TOTBA`/`AVDI` (`TOTMRVOL` volume check), PE 802.84 from
  EFI2020 `tphmerch` (`gtv` volume check), MB 2,050.00 from the median
  measured donor plot density, and AB/ON/NL/NT/NU 1,000.00 as labelled
  AVI-class or no-open-density proxies. Built
  `data/derived/national/bucking/open_data_imputation_v3/` with 36 stems per
  province (324 total), tier `E2c_open_inventory_density_calibrated`; E2 v2
  geometry, donor tapers and bucking are unchanged and only the expansion
  factor is scaled. SK volume rises 43.6→88.7 m3/ha-eq against FRI `GBVOL`
  100.1; NS 108.1→152.3 against `TOTMRVOL` 105.2; PE 145.5→116.8 against EFI
  `gtv` 170.8; all three are within the ±50% screening tolerance. Per-m3
  product and residue coefficients are unchanged from v2. Added v2→v3
  comparison, density calibration, volume context and distribution labels.
  All 23 focused v2/v3 tests pass, covering density/expansion, volume/residue
  conservation, open-volume comparison, no NaN/negative and deterministic
  regeneration. Data commit `3fdb0f2`; no request/DUA/restricted data, no UI
  or official OSeCAN change and no national claim. No unexpected `D`.

- **Built E2 v2 open-inventory-informed tree lists for the nine non-measured
  provinces.** Added
  `workflows/national/inventory/provincial_open_inventory_distributions.py`,
  `workflows/national/bucking/open_data_imputation_v2.py`,
  `tests/test_open_data_imputation_v2.py`, and
  `docs/handoff-e2-v2-open-inventory-tree-lists.md`. Derived
  `data/derived/national/inventory/provincial_open_inventory_distributions_v1/`
  from AB AVI Crown (full 788,810-polygon FGDB), SK FRI Forest Stands
  (500-stand sample), MB FRI 1970s (full 582,601-polygon FGDB), NS Forest
  Inventory (full 1,004,111-record DBF), and PE CLUI 2010 plus EFI2020
  (500-row samples). AB uses species/height/age with `inferred_dbh` from a
  fitted log-log DBH-on-height equation; SK uses inventory height and QMD
  paired marginals constrained by CSG group shares; MB uses local species/age
  plus `donor_joint` height/DBH; NS uses `local_joint` species/height/AVDI/
  volume stand rows; PE uses CLUI species/height plus EFI algebraic QMD
  inference and volume. ON/NL/NT/NU remain `donor_joint` because no open stand
  distribution exists. All nine provinces have 36 stems and 1,000 stems/ha
  expansion, tier `E2b_open_inventory_informed`, with `inventory_informed`
  true for AB/SK/MB/NS/PE and false for the four donor-only provinces. Built
  `data/derived/national/bucking/open_data_imputation_v2/` with bucked logs,
  residue ledger, product coefficients, v1→v2 province/species comparison,
  volume context and distribution labels. All 13 focused tests pass; checks
  cover nine provinces, provenance, distribution labels, volume/residue
  conservation, no NaN or negatives, and deterministic regeneration. No
  request/DUA/restricted data, no UI or official OSeCAN change and no national
  claim. No unexpected `D`.

- **Fixed the v3 manifest integrity exception and published national facility
  chain v3.2.** Corrected the `facility_residue_supply_v6/manifest.json`
  `summary.json` entry to the committed file (23,643 bytes; SHA-256
  `778a02eb3334865db1168e90b7ff44ec57bbaf2ed6525b471617b246b03becd7`) in
  data commit `ef64c903f57c2e89f12eca62a0c9a2be49d8a28d`. The v6 wrapper had
  rewritten the summary after the shared v4 builder wrote the manifest, so the
  v3 data commit recorded pre-wrapper size and hash; the manifest SHA-256 is
  now `56ea55a53e9c6ca0ceb877d44a56f3bca1a51e87df43cb44a6b76e4b98c8e410`.
  All 66 output entries across the nine v3 artifact manifests verify
  (previously 65/66); the numeric artifact files, summaries, reports, and 14
  validation checks are unchanged. Focused regression tests passed (29
  passed): `test_e1_e2_facility_chain_v6.py`, `test_open_data_imputation.py`,
  `test_four_province_bucking_pilot.py`, and
  `test_four_province_biomass_allometry.py`. The official OSeCAN tree is
  unchanged (146 files, tree SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`); no
  unexpected `D`. Updated the model card, v3 handoff, ROADMAP, and this change
  log to v3.2 and removed the known exception note. Created annotated tag
  `national-facility-chain-v3.2` at the fix commit, recording that commit and
  data commit `ef64c90`; v3 and v3.1 were not moved. Manifest metadata and
  documentation only; no model-value, code, UI, or official OSeCAN change.

- **Audited open provincial forest inventories for the nine E2 provinces.**
  Added `workflows/national/inventory/provincial_open_inventory_audit.py`,
  `tests/test_provincial_open_inventory_audit.py`, and
  `data/derived/national/inventory/provincial_open_inventory_audit_v1/`.
  The audit covers AB, SK, MB, ON, NS, PE, NL, NT and NU with exact source
  URLs, licences, access modes, coverage, format, vintage, spatial level,
  field coverage and gaps. Verified samples: AB AVI Crown (402), SK FRI (500),
  MB 1970s FRI (316), NS Forest Inventory (299), PE CLUI 2010 (500), PE EFI2020
  (500), NL Land Cover (200), ON FRI catalogue (50, metadata only) and NT
  Wooded Areas (100, broad class only). Sample and full-download SHA-256
  provenance is recorded. ON stand attributes require a LIDS account/order, NT
  has no open territory-wide stand inventory, and NU has no territorial
  inventory; these are labelled gaps, not inferred attributes. No full layer
  was ingested, no request/DUA/restricted data was used, and no synthetic or
  model attribute is claimed. No unexpected `D`.
- **Published national facility chain v3.1 and corrected the v3 publication
  ordering.** Confirmed `national-facility-chain-v3` remains at model commit
  `029eef1` and that its documentation commit `e279371` is after it. Added
  `national-facility-chain-v3.1` as an annotated documentation tag at the
  documentation commit, recording model parent `029eef1` and data commit
  `d77472c`; v3 was not moved. Updated the model card and v3 handoff with the
  TSA24 industrial-sort status: 341 of 558 comparable managed-AU plots, mean
  per-plot TVD 0.505, pooled TVD 0.433,
  `pass_fail=not_assessed_no_pre_registered_tolerance`, grade
  `not_assigned`, and `official_grade_validation=false`. Added the material
  assumptions: donor tapers in 11 of 13 jurisdictions, E2 donor DBH/height and
  1,000 stems/ha expansion, CFS allometry proxies, class-median and
  floor-scaled capacity, OSeCAN proxy zone weights, and the NU zero-harvest /
  NT cross-border cases. Recorded that `national-facility-chain-v2.1` and
  `national-chain-sensitivity-v1` are v2-pinned addenda and were not rebuilt
  on v3. Added the v3 artifact manifest list. Updated
  `docs/data-request-magplot-tier2.md` to the v3 handoff and removed pre-v3
  donor-product wording; the note remains optional and non-blocking. Pre-freeze
  checks: 7 v3 contract tests passed; all nine artifact manifests present;
  official OSeCAN tree unchanged (146 files, hash `80caa91c…`); 65 of 66
  manifest output entries verify, with one known stale
  `facility_residue_supply_v6/summary.json` entry (artifact validation 14/14
  pass; no number changed); no unexpected `D`; tracked worktree clean.
  Documentation and tag only; no code/model/UI change and no official OSeCAN
  change.

- **Froze and documented the 13-province open-data facility chain v3.**
  Updated `docs/model-card-national-facility-chain.md` and added
  `docs/handoff-national-facility-chain-v3.md`; updated `ROADMAP.md`
  (P7.24). E1 measured coefficients cover BC/QC/NB/YT (591 stems) and E2
  open-data imputation covers AB/SK/MB/ON/NS/PE/NL/NT/NU (324 stems, 36 per
  province), so zero donor provincial product coefficients remain in the
  applied chain; the within-solid SAW/PANEL split, other-roundwood routing,
  pellet/bio split, recovery fraction, and mill conversion ratios remain
  donor assumptions and are labelled. At 119 Mm³ v3 gives solid product
  42.291 Mm³ (−10.35% vs the donor-product chain), pulp 10.824 M odt
  (+13.62%), process residue 505.333 PJ (−1.80%), gross harvest residue
  390.418 PJ (+24.48%), recoverable harvest 234.251 PJ (+19.86%), and total
  gross residue 895.751 PJ (+8.15%). OSeCAN harvest 60% moves from T4 to
  above_T4; process tiers are unchanged, all 13 zones are mapped with no
  `UNMAPPED` bucket, and the official OSeCAN tree is unchanged. No request,
  DUA, or approval is required. Annotated tag `national-facility-chain-v3`
  marks parent `029eef1` and records data commit `d77472c`. Documentation and
  tag only; no code/model/UI change, no public OSeCAN change, and no
  unexpected `D`.

- **Integrated E2 imputed coefficients and branch/foliage residue into the
  13-province facility chain.** Added `e2_biomass_allometry.py` and
  `rules/e2_biomass_allometry_map.csv`; E2 stems now carry CFS branch and
  foliage ODT with explicit species/group proxies. Added
  `product_coefficients.csv` to `open_data_imputation_v1`, the
  `national_product_chain_v4` E1/E2 coefficient chain, and the downstream
  `facility_residue_supply_v6`, `national_residue_curve_v6`,
  `national_facility_chain_scenarios_v6`, `forestry_osecan_handoff_v7` and
  `forestry_osecan_scenarios_v6` artifacts. E1 measured coefficients cover
  BC/QC/NB/YT; E2 imputed coefficients cover AB/SK/MB/ON/NS/PE/NL/NT/NU; no
  donor provincial product coefficient is used. At 119 Mm³ the E1/E2 chain
  gives process residue 505.333 PJ, gross harvest residue 390.418 PJ,
  reference-recoverable harvest residue 234.251 PJ and total gross residue
  895.751 PJ, versus the prior donor-product chain's 514.614 / 313.640 /
  195.433 / 828.254 PJ. OSeCAN harvest 60% moves from T4 to above_T4; process
  tiers are unchanged. All rows remain `model_estimate=true`,
  `observed=false`, `policy_grade=false`, `national_claim=false`. No DUA,
  restricted data, UI change, or official OSeCAN change; no unexpected `D`.

- **Implemented the nine-province open-data imputation tree list and residue
  comparison.** Added `workflows/national/bucking/open_data_imputation.py`
  and `tests/test_open_data_imputation.py`; published
  `data/derived/national/bucking/open_data_imputation_v1/`. The artifact
  covers 13 provinces. BC/QC/NB/YT remain E1 measured (591 stems); AB/SK/MB/
  ON/NS/PE/NL/NT/NU are E2 `open_data_imputation` lists (324 stems, 36 per
  province) built from SCANFI v2 province species composition, deterministic
  weighted donor DBH/height draws from the measured BC/QC/NB/YT tree lists,
  and labelled BC Kozak or QC Schneider donor tapers. Imputed expansion is
  1000 stems/ha, a round representative density; imputed residue is
  stem-only. Every imputed row is `measured=false`, `imputed=true`,
  `synthetic=false`; no national claim, official grade, restricted data,
  DUA or request dependency. Tests enforce 13-province coverage, E1/E2
  provenance, local/donor taper labels, per-tree volume/residue balance, no
  NaN or negative core numeric fields, and deterministic regeneration.
  Facility coefficient and RSYC comparisons are screening checks and flag
  donor-vs-imputation divergence without calibration.

- **Corrected the national-chain plan to an open-data completion path.** Replaced
  `docs/data-request-magplot-tier2.md` with an optional, non-blocking note; it
  is not a roadmap milestone, gate, or model dependency. Updated
  `docs/handoff-national-facility-chain-v2.md` to define E1 measured / E2
  open-data imputation / E3 donor evidence tiers, state that non-open-tree-list
  provinces use open SCANFI/NFI summaries, donor distributions, and explicit
  imputed/synthetic tree lists, and state that no DUA, request, or approval is
  required to complete the model. Optional requests only improve evidence.
  Updated ROADMAP P7.21 to remove the request as a milestone. Documentation
  only; no code/model/UI change, no official OSeCAN change, and no unexpected
  `D`.

- **Wrote the national facility chain v2 handoff and the MAGPlot Tier 2/3 /
  NFI ground-plot data-request draft.** Added
  `docs/handoff-national-facility-chain-v2.md` covering the frozen
  `national-facility-chain-v2`, `national-facility-chain-v2.1`, and
  `national-chain-sensitivity-v1` tags and stage artifacts; the measured
  BC/QC/NB/YT coverage (591 stems) versus the nine synthetic/donor
  jurisdictions; the 100/119/150 Mm³ assignment, product, and residue results;
  the stem-only versus measured total residue recovery cases at 0.35/0.60/0.75
  (119 Mm³: 127.860 / 313.640 PJ gross; 44.751/76.716/95.895 versus
  109.774/188.184/235.230 PJ recoverable); the OSeCAN handoff paths, 119 Mm³
  tiers (process T1/T3/above_T4/above_T4; harvest T3/T4/above_T4), and the
  trade-v5 BC process shift; the 16-run global sensitivity ranking (process
  availability, residue basis, price scenario, harvest recovery, product
  coefficients, capacity/assignment, zone weights); the priority questions for
  the Taco/energy team; and non-claims. Added
  `docs/data-request-magplot-tier2.md` as a **draft, not sent** request for
  MAGPlot Tier 2/3 and NFI ground plots in AB, SK, MB, and ON, with requested
  fields, purpose, licence/DUA, storage boundary, and open questions.
  Documentation only; no code/model/UI change, no new tag, no public OSeCAN
  change, and no unexpected `D`.

- **Rebuilt the trade-enabled assignment-v5 chain with measured total residue
  and froze the v2.1 addendum.** Added
  `national_facility_chain_scenarios_v5_trade.py`,
  `facility_residue_supply_v5_trade.py`,
  `national_residue_curve_v5_trade.py`,
  `forestry_osecan_handoff_v6_trade.py`, and
  `national_facility_chain_v5_trade_comparison.py`, plus their contract tests
  and `tests/test_facility_residue_supply_v5.py` /
  `tests/test_national_residue_curve_v5.py` (the test paths named in the v5
  reports). The trade chain uses assignment v5 `published_plus_proxy`
  (unscaled capacity) with the same `national_product_chain_v3` measured
  coefficients and total residue scenarios as the local v5 chain. At 119 Mm3
  the trade case has 21.902 Mm3 cross-border (18.41%), 33.9% proxy, 263
  facilities, HHI 0.00755 and a 30.282 Mm3 pre-floor shortfall; the local v6
  base has 36,376 m3 (0.031%), 39.9% proxy, 208 facilities and HHI 0.01287.
  National products, process residue, harvest residue and all 0/25/50/75%
  and 35/60/75% scenarios are unchanged; facility-province process residue
  moves BC 180.270 -> 254.958 PJ (+74.687), AB 106.747 -> 41.207 PJ (-65.540),
  SK -10.584 PJ, ON -8.584 PJ and QC +11.247 PJ. OSeCAN handoff v6 trade keeps
  the same zone weights, national case totals and tiers; BC process 50% rises
  90.135 -> 127.479 PJ and the official OSeCAN tree remains hash-identical.
  Created annotated tag `national-facility-chain-v2.1` and recorded data commit
  `c91ee9bd19442d239b15dadf2818d96bd1b6c253`. No UI or public OSeCAN change; no unexpected `D`.

- **Froze and documented the national facility chain v2.** Replaced
  `docs/model-card-national-facility-chain.md` with the v2 measured
  total-residue card covering the inventory v1 → capacity v3 → assignment v6 →
  product-chain v3 → residue curve v5 → facility residue v5 → chain scenarios
  v5 → OSeCAN handoff v6 chain. The card records the BC/QC/NB/YT measured
  product-share and harvest-residue replacement, stem + branch/foliage total
  residue with 0.35/0.60/0.75 recovery scenarios and no chosen factor, the
  119 Mm³ results (harvest gross 313.640 PJ, reference-recoverable 195.433 PJ,
  process 514.614 PJ, total gross 828.254 PJ), the OSeCAN harvest tier shifts
  T1/T1/T2 → T3/T4/above_T4, taper and allometry proxy limitations, and
  non-claims. Created annotated tag `national-facility-chain-v2` at parent
  `64a6b83` and recorded data commit `e9fc837`. Documentation and tag only; no
  code, model, UI, or official OSeCAN change; no unexpected `D`.

- **Integrated four-province branch/foliage total residue and recovery
  scenarios into the measured facility chain.** Added
  `four_province_biomass_allometry.py`, the four-province CFS equation map, a
  new `allometry_coverage.csv` and `residue_recovery_scenarios.csv` in the
  measured pilot, and `docs/four-province-biomass-allometry.md`. All 591
  measured BC/QC/NB/YT stems now carry stem, branch, foliage and gross total
  residue with recoverable values at 0.35/0.60/0.75; 0.60 is a reference
  scenario, not a calibrated factor. Province gross total rates are BC
  0.161622, QC 0.217507, NB 0.187426 and YT 0.269689 ODT/m3 recovered versus
  stem-only 0.040577/0.059410/0.030341/0.123046. Added
  `national_product_chain_v3.py`, `national_facility_chain_scenarios_v5.py`,
  `facility_residue_supply_v5.py`, `national_residue_curve_v5.py`,
  `forestry_osecan_handoff_v6.py` and `forestry_osecan_scenarios_v5.py`.
  Products, process residue and feedstock routing are unchanged from v2/v4.
  At 119 Mm3, gross harvest residue rises from 127.860 to 313.640 PJ and
  recoverable harvest residue from 90.990 to 195.433 PJ. OSeCAN harvest tiers
  move from T1/T1/T2 at 0.35/0.60/0.75 to T3/T4/above_T4; process tiers are
  unchanged. The official OSeCAN tree remains hash-identical. Tests cover
  mapping/proxies, per-tree conservation, scenarios, v2 product equality,
  chain reconciliation, tier positions, labels and no NaN/negative values. No
  UI or public OSeCAN change; no unexpected `D`.

- **Integrated measured four-province bucking coefficients into the national
  facility chain.** Added `measured_bucking_coefficients.py`,
  `national_product_chain_v2.py`, `national_facility_chain_scenarios_v4.py`,
  `facility_residue_supply_v4.py`, `national_residue_curve_v4.py`,
  `forestry_osecan_handoff_v5.py`, and `forestry_osecan_scenarios_v4.py`.
  BC, QC, NB and YT now use the pilot's measured solid (sawlog), pulp
  (pulpwood), other (other roundwood) and gross harvest-residue ODT/m3
  coefficients; the other nine jurisdictions keep the v1 donor coefficients.
  Solid replaces SAW+PANEL feedstock, with the SAW/PANEL split, pellet/bio
  split, residue recovery and mill conversion ratios retained as labelled
  donor assumptions. At 119 Mm3 the measured chain changes sawlog product
  from 48.467 to 42.520 Mm3, pulp product from 7.590 to 9.527 M odt, process
  residue from 526.006 to 514.614 PJ, and gross harvest residue from 167.779
  to 127.860 PJ versus the donor chain. OSeCAN handoff v5 and scenario v4 are
  read-only and unchanged in the official tree. Tests cover conservation,
  measured/donor split, comparison and labels. Taper coverage and hardwood
  limitations are documented. No UI or public OSeCAN change; no unexpected
  `D`.

- **Added BC branch and foliage allometry to the measured-tree residue ledger.**
  Added `workflows/national/bucking/bc_biomass_allometry.py`, the vendored CFS
  tree-level DBH + height coefficient table
  (`workflows/national/bucking/rules/cfs_biomass/`), a BC species map, and
  `docs/bc-biomass-allometry.md`. The CFS table is Open Government Licence -
  Canada and implements Lambert et al. (2005) and Ung et al. (2008). BC measured
  stems now carry `branch_odt`, `foliage_odt`, `branch_foliage_odt`,
  `stem_residue_odt`, gross `total_residue_odt`, and
  `recoverable_residue_odt` at the existing 0.60 pilot recovery factor; stem
  residue remains separate. The national-sort gross total is 0.161622 ODT/m3
  (branch+foliage 0.121045), the 0.60-recoverable total is 0.096973 ODT/m3, and
  the prior stem-only result is 0.040577 ODT/m3. The facility gross coefficient
  is 0.076226 ODT/m3, so the gross total is +112.03% and the recoverable total
  is +27.22% versus facility; both are reported, neither is silently chosen.
  Non-BC synthetic rows keep stem residue only and leave branch/foliage empty,
  never zero. Added `bc_residue_allometry.csv` and
  `bc_residue_allometry_summary.csv`; refreshed the v2 ledger, schema, report,
  summary, and manifest. Tests: equations, all-species positive values, group
  fallback, domain guards, ledger conservation, gross/recoverable separation,
  evidence and labels, manifest hashes, and recomputation from the committed
  measured list. No UI/public OSeCAN change and no unexpected `D`.

- **Added a separate TIPSY 4.5 bucking profile and reran TSA24 sort validation.**
  Added `workflows/national/bucking/profiles.py`,
  `workflows/national/bucking/rules/tipsy45_profile.yaml`, and
  `tests/test_bucking_profiles.py`. The profile is opt-in
  (`bc_psp_validation.py --bucking-profile tipsy45`) and does not change the
  default `BuckingProfile(5.0, 7.5, 10.0)`. Geometry uses the published TIPSY
  4.5 nominal target lengths 13/11/8/6.3/5.1/5.0 m plus the 2.5 m documented
  deciduous base. FAN$IER 4.5 Help publishes no numeric default log prices or
  sort-specific relativities, so the price scenario is explicitly labelled
  `assumption`: it keeps the published BC Interior Log Market Report
  product-class prices and invents no sort-specific values. The full TSA24
  rerun writes `data/derived/national/bucking/bc_psp_validation_tipsy45_v1/`
  and the sort validation writes
  `data/derived/national/bucking/tsa24_sort_validation_tipsy45_v1/`. Compared
  with the default v1 result, pooled TVD rises 0.4329 to 0.4404 and mean
  per-plot TVD rises 0.5052 to 0.5354: the gap does **not** close. The profile
  removes all 7.5 m and 10.0 m non-nominal logs (4,171 logs), but the
  value-only dynamic program without a published FAN$IER length/grade price
  surface over-selects 13/11 m logs and under-selects the 8 m and 5.1 m
  classes. Volume bias remains positive (+2.9% TIPSY/bucked). A descriptive
  comparison is in
  `data/derived/national/bucking/tsa24_sort_validation_profile_comparison_v1/`;
  it is `not_assigned`, makes no official grade claim, and was not tuned.
  Tests: profile contract and comparison tests passed. No UI/public OSeCAN
  change and no unexpected `D`.

- **Added national bucking pilot v2 with a measured BC TSA24 PSP tree list.**
  Added `workflows/national/bucking/national_bucking_pilot_v2.py` and
  `tests/test_national_bucking_pilot_v2.py`. The v2 list replaces the ten
  synthetic BC trees from v1 with 347 measured FAIB PSP stems selected as the
  PHF-weighted median of each species x BEC zone x 2.5 cm DBH stratum; pooled
  stratum `PHF_TREE` is the expansion factor, preserving the source expansion
  total (1,188,462.589) exactly. DBH and height remain measured values and BC
  rows are labelled `measured_tree_list` with `synthetic=false`; the other 12
  jurisdictions keep the v1 `representative_synthetic` lists. BC is bucked with
  the BC interior TIPSY 4.5 dimension sorts and with the national pilot sorts.
  The TIPSY rerun reproduces the v0 full-population expanded banks closely
  (taper 98.7%, recovered logs 98.8%, stem residue 98.2%). National-sort BC
  solid share is 0.705 versus the facility-chain solid feedstock share 0.689
  (ratio 1.023); residue is 0.041 ODT/m3 versus facility harvest residue
  0.076 ODT/m3 (ratio 0.532), so the facility screen remains outside the 20%
  band on residue. Every row is `observed=false`, `policy_grade=false`,
  `national_claim=false`; `grade=not_assigned`, `sort_basis=dimension_only`.
  Outputs, selection audit, BC TIPSY logs/residue, v1-to-v2 comparison,
  facility comparison, population reconciliation, summary, report and
  checksummed manifest are under
  `data/derived/national/bucking/national_bucking_pilot_v2/`. Tests: 10 v2
  tests passed; 38 v1/v0/bucking tests passed. No UI/public OSeCAN change and
  no unexpected `D`.

## 2026-11-22

- **Added the Quebec pilot grade-rule rerun v1.** Added
  `workflows/national/bucking/qc_grade_pilot.py`, a 44-row pilot grade set
  (`rules/qc_pilot_grade_sorts.csv`), and `tests/test_qc_grade_pilot.py`. The
  rerun applies MERIS quality classes DER, F1-F4, PATE and AUTRE to the ten
  committed Quebec representative trees from
  `national_bucking_pilot_v1`, with explicit top-DIB, target-length and
  tree-defect thresholds. Every grade is `pilot_<class>` with
  `grade_status=pilot_assumption`; it is not an official Quebec grade, MERIS
  classification or Petro prediction. Dimensions are tagged
  `published_table`; quality mapping and prices are `assumption`. The
  dimension-only comparator (`qc_pilot_sorts.csv`) yields 11 logs, 0.873 m3
  recovered gross, 0.277 m3 residue, 0.680 sawlog+peeler share and 55.904 CAD
  value. The grade rules yield 18 logs, 1.002 m3 recovered gross, 0.148 m3
  residue, 0.895 sawlog+peeler share and 134.242 CAD value on the same 1.149
  m3 taper total; all per-tree and total volume balances are exact. No DER-
  class log is recovered from this small tree list, but the DER mapping is in
  the rule set. Outputs, grade distribution, scenario comparison, volume
  reconciliation, summary, report and checksummed manifest are under
  `data/derived/national/bucking/qc_grade_pilot_v1/`. Tests: 31 passed across
  the QC grade, QC Phase 0/2 and 13-jurisdiction pilot suites. No UI/public
  OSeCAN change and no unexpected `D`.

- **Added the 13-jurisdiction national bucking representative pilot v1.**
  Added `workflows/national/bucking/national_bucking_pilot_v1.py`, a national
  dimension-only pilot sort set
  (`rules/national_pilot_sorts.csv`), and
  `tests/test_national_bucking_pilot_v1.py`. The pilot builds ten
  representative synthetic trees per province from NFI coverage species
  composition and national DBH/height fits, with explicit documented
  composition assumptions for AB, ON, NS and NU. Taper dispatch is local
  Schneider (2013) for QC, local Kozak (2004) for BC, and a labelled donor
  taper elsewhere. Every row is `model_estimate=true`, `synthetic=true`,
  `observed=false`, `policy_grade=false`, `national_claim=false`;
  `grade=not_assigned` and `sort_basis=dimension_only`. The run emits
  `BuckedLog`, `ResidueLedger`, per-tree reconciliation, province summary,
  facility coefficient comparison, `summary.json`, report and checksummed
  manifest under
  `data/derived/national/bucking/national_bucking_pilot_v1/`. Volume balance is
  exact per tree and in total (130 trees, 211 logs, 22.086 m3 taper total,
  3.053 m3 residue). No UI/public OSeCAN change and no unexpected `D`.

- **Added the national bucking Phase 0/2 Quebec pilot.** Added
  `workflows/national/bucking/national_bucking_pilot.py`, `schneider2013.py`,
  `pilot_schema.py`, a versioned Schneider (2013) taper registry
  (`rules/qc_schneider2013_taper.csv`), a pilot dimension sort set
  (`rules/qc_pilot_sorts.csv`), and `tests/test_national_bucking_pilot.py`.
  The pilot runs a 24-tree synthetic Quebec tree list through the published
  Schneider (2013) fixed-effect taper and a value-maximising bucker, then emits
  `BuckedLog`, `ResidueLedger`, per-tree reconciliation, schema documentation,
  and a checksummed manifest under
  `data/derived/national/bucking/national_bucking_pilot_v0/`. Taper geometry is
  `published_table`; tree geometry, sorts, prices, density, moisture, chip and
  hog yields are labelled `assumption`. Scope is a pilot only: no national
  aggregation, official grade assignment, or operational supply claim.

- **Froze and documented the national facility chain v1.** Added
  `docs/model-card-national-facility-chain.md` covering purpose, scope, data
  sources and capacity evidence tiers, inventory/capacity/assignment, the
  product/residue chain, the 100/119/150 Mm3 cases, the v6 local-processing
  base versus the v5 `published_plus_proxy` trade sensitivity, the OSeCAN
  handoff v4, key results, limitations, run commands, and non-claims. Created
  annotated tag `national-facility-chain-v1` at parent `94c7501` and recorded
  data commit `6ca272e` (inventory v1, capacity v3, assignment v6, product-chain
  v1, residue curve v3, facility residue v3, chain scenarios v3, OSeCAN handoff
  v4). The 119 Mm3 v6 base assigns 118.977 Mm3 with 118.941 Mm3 local (99.97%),
  36,376 m3 cross-border (0.03%), 47.463 Mm3 proxy (39.89%), 208 facilities,
  HHI 0.01287, and largest-facility share 6.80%; the v5 sensitivity has
  21.902 Mm3 cross-border (18.41%) and 40.319 Mm3 proxy (33.89%). The
  100/119/150 total gross residue is 583.12 / 693.78 / 874.68 PJ and total
  recoverable residue is 542.46 / 645.40 / 813.69 PJ. OSeCAN handoff v4 maps
  all 13 zones with no `UNMAPPED` bucket: 119 Mm3 process 50% is 263.003 PJ
  and harvest 60% is 100.667 PJ, against a 2050 context of 152.923 PJ national
  / 43.524 PJ BC. Documentation only: no code, model, UI, or public OSeCAN
  change, and no unexpected `D`.

- **Added floor-primary assignment v6 and processing comparisons.** Added
  `national_facility_assignment_v6.py`, `facility_residue_supply_v3.py`,
  `national_residue_curve_v3.py`, `national_facility_chain_scenarios_v3.py`,
  `forestry_osecan_handoff_v4.py`, `forestry_osecan_scenarios_v3.py`, and
  `national_processing_v5_v6_comparison.py` with regression tests. Assignment
  v6 applies the 1.2x provincial floor to capacity v3 by scaling proxy
  capacity only in AB, SK, MB, and ON; published capacity is unchanged. The
  119 Mm3 floor case assigns 118.977 Mm3 with 118.941 Mm3 local (99.97%) and
  36,376 m3 cross-border (0.03%), versus v5 `published_plus_proxy` at
  21.902 Mm3 cross-border (18.4%). Proxy share rises 33.9% -> 39.9%, HHI
  0.00755 -> 0.01287, largest-facility share 1.82% -> 6.80%, and the
  provincial floor shortfall falls 30.28 Mm3 -> 43,651 m3 (NT only). Facility
  residue v3 keeps process residue at 28.433 M odt / 526.006 PJ but shifts the
  receiving-province distribution (BC -4.04 M odt, AB +3.55 M odt); scaled
  proxy residue is 31.3%. The v3->v4 OSeCAN handoff keeps national totals and
  zone weights unchanged while moving 119 Mm3 process 50% zone PJ (B2
  -34.25 PJ, A1 +21.11 PJ, A2 +11.68 PJ). All rows remain
  `model_estimate`, `observed=false`, `policy_grade=false`, and
  `official_osecan_changed=false`; no UI/public OSeCAN change and no
  unexpected `D`.

- **Added public AB/ON/QC mill-capacity extracts, capacity v3 and assignment
  v5.** Added `workflows/national/facilities/national_facility_capacity_v3.py`,
  `national_facility_assignment_v5.py`, and three test modules; published
  `data/derived/national/facilities/public_mill_capacity_2026/`,
  `national_facility_capacity_v3/` and `national_facility_assignment_v5/` with
  CSV/JSON summaries, reports and SHA-256 manifests. The Quebec MRNF June 2026
  register supplies 242 permitted mills; 19 category-8 paper rows have no
  permitted wood volume and are excluded rather than imputed, leaving 223
  volume-bearing rows (216 in relevant classes). Matching to inventory v1 is
  one-to-one by province, class, normalised name and distance: 49 Quebec mills
  matched existing records and 167 were added. Ontario's 2026 MNRF mill list
  (94 facilities) has no facility capacity and is used only for names, types,
  cities and coordinates. Five per-mill company disclosures add four
  GreenFirst Ontario sawmills and Tolko High Level, Alberta (2 matched, 3 new);
  their sawn-lumber output is converted at 2.36 m3/Mfbm and explicitly labelled
  output-basis. Capacity v3 carries 689 records: published 212 -> 433, proxy
  292 -> 241, published capacity 100.29 -> 166.61 Mm3/yr, proxy capacity
  120.24 -> 104.73 Mm3/yr; published share of capacity 45.5% -> 61.4%.
  Assignment v5 reproduces the 119 Mm3 case: assigned 118.977 Mm3, published
  m3 49.43 -> 78.66 Mm3, proxy m3 69.55 -> 40.32 Mm3, proxy share 58.5% ->
  33.9%, cross-border 23.69 -> 21.90 Mm3 (19.9% -> 18.4%), HHI 0.00737 ->
  0.00755. All rows remain `model_estimate`, `observed=false`,
  `policy_grade=false`; no legal/AAC claim is made; no restricted data and no
  UI/public OSeCAN change. The builder/tests fail closed on unexpected `D`;
  none was present. 19 new tests pass.

- **Added multi-scenario forestry residue OSeCAN handoff v1.** Added
  `workflows/national/facilities/forestry_osecan_scenarios.py` and
  `tests/test_forestry_osecan_scenarios.py`; published
  `data/derived/national/facilities/forestry_osecan_scenarios_v1/` with
  scenario residue, zone summary, candidate activity limits, supply-curve
  comparison, JSON summary, report and SHA-256 manifest. Applies the
  `forestry_osecan_handoff_v2` weights to the 100/119/150 Mm3 scenario
  process/harvest residue totals across all 13 OSeCAN zones with no
  `UNMAPPED` bucket. National process residue is 442.11 / 526.01 / 663.16 PJ
  and gross harvest residue is 141.02 / 167.78 / 211.53 PJ; the 0/25/50/75%
  process cases and 35/60/75% recovery cases are reported separately. The
  119m cases reproduce `national_residue_curve_v1` exactly at the national
  level (process 0 / 131.50 / 263.00 / 394.50 PJ; harvest 58.72 / 100.67 /
  125.83 PJ). Under the 119m scenario, B2 is 81.05 PJ at process 50% and
  31.02 PJ at harvest 60%. Comparison is context only: 119m process at 25%
  is 0.616 of the T4 upper and 0.860 of the 2050 national supply context,
  while process at 50% is 1.232 of T4; BC process at 25% is 1.015 of the
  BC zonal upper. The candidate activity-limit table (273 rows) is
  documented as read-only and not applied; only B1/B2 have official
  zone-specific 2050 limits (`SUPBCWB1` 3.605475 PJ, `SUPBCWB2` 39.918341 PJ).
  All rows are `model_estimate`, `observed=false`, `policy_grade=false`,
  `official_osecan_changed=false`; official OSeCAN files are hash-checked
  before and after the build. The builder/tests fail closed on unexpected
  `D`; none was present. No UI or public OSeCAN change.
  Added `national_facility_chain_scenarios.py` and
  `tests/test_national_facility_chain_scenarios.py`; published
  `data/derived/national/facilities/national_facility_chain_scenarios_v1/`
  with scenario assignment, product/residue, summary, comparison, JSON
  summary, report and SHA-256 manifest. Runs assignment v4
  `published_plus_proxy` with capacity v2 for each documented ceiling:
  assigned volumes are 100.000 / 118.977 / 150.000 Mm3, all fully placed with
  no unbounded sink and no overflow. Cross-border is 16.637 / 23.689 /
  40.136 Mm3 (16.64% / 19.91% / 26.76%); proxy share is 57.91% / 58.46% /
  59.32%; max facility share is 2.16% / 1.82% / 2.33%; HHI is 0.00859 /
  0.00737 / 0.00700. Product-chain-v1 province/class coefficients are applied
  to assigned class feedstock: process residue is 442.11 / 526.01 /
  663.16 PJ, harvest residue is 141.02 / 167.78 / 211.53 PJ gross and
  100.35 / 119.40 / 150.53 PJ recoverable, and total gross residue is 583.12 /
  693.78 / 874.68 PJ. Capacity utilization on eligible assignment capacity is
  52.0% / 61.8% / 78.0%; local capacity binds in AB, SK, MB, ON and NT, while
  global capacity does not bind. The 150m documented ceiling is reported
  separately from the 1.0/1.2 m3/ha/yr operable-proxy intensity screens, which
  remain infeasible at 150 Mm3 (16.296 / 4.492 Mm3 deficits) and are not
  conflated with it. All rows are `model_estimate`, `observed=false`,
  `policy_grade=false`; proxy capacity is a caveat and no legal/AAC claim is
  made. The builder/tests fail closed on unexpected `D`; none was present. No
  restricted data, UI or public OSeCAN change.

- **Upgraded national facility capacity evidence and reran assignment v4.**
  Added `pellet_map_2025.py`, `national_facility_inventory_v1.py`,
  `national_facility_capacity_v2.py`, `national_facility_assignment_v4.py`, and
  four regression test modules; published
  `canadian_biomass_pellet_map_2025/`,
  `national_facility_inventory_v1/`, `national_facility_capacity_v2/`, and
  `national_facility_assignment_v4/`. The public Canadian Biomass 2025 Pellet
  Mill Map current-producer table contributes 43 plants (4 proposed plants
  excluded), of which 10 match existing same-province PELLET records and 33 are
  new. Reported finished-pellet tonnes are converted at 650 kg/m3, inside the
  NRCan / CAN-CSA-ISO 17225-2 bulk-density range of 600-750 kg/m3, and labelled
  `published_capacity_converted`; 31 new records carry capacity, while Skeena
  Bioenergy is temporarily closed with no reported capacity. Converted values
  are finished-pellet bulk volume, not infeed-equivalent, and are excluded from
  the BC class-median anchor. Existing published BC infeed capacities are
  preserved. Inventory v1 has 519 records (212 published, 15 not published);
  capacity v2 has 292 class-median proxies. Primary assignment v4
  (`published_plus_proxy`) assigns 118.977 Mm3, with cross-border 23.689 Mm3
  (19.91%), proxy share 58.46%, max facility share 1.82%, and HHI 0.007373,
  versus v3 25.318 Mm3 (21.28%), 61.23%, 1.82%, and 0.007571. The 1.2x floor
  sensitivity retains the 43,651 m3 NT residual and raises published assignment
  from 39.98 to 44.21 Mm3. All rows are `model_estimate`, `observed=false`,
  `policy_grade=false`; no legal/AAC claim is made. No restricted data, UI, or
  public OSeCAN change; the builder and tests fail closed on unexpected `D`.

- **Added the national residue supply-curve sensitivity v1.** Added
  `workflows/national/facilities/national_residue_curve.py` and
  `tests/test_national_residue_curve.py`; published
  `data/derived/national/facilities/national_residue_curve_v1/` with
  national/province curve CSVs, OSeCAN demand-context CSV, JSON summary,
  report and SHA-256 manifest. Process residue from
  `facility_residue_supply_v1` is 28.43 M odt / 526.01 PJ and is exposed at
  0/25/50/75% availability by SAW/PULP/PANEL/PELLET/BIO class and total;
  harvest residue is 9.07 M odt gross / 167.78 PJ and is exposed at
  0.35/0.60/0.75 recovery, giving 58.72 / 100.67 / 125.83 PJ. The RSYC
  119 Mm3 base is 7.08 M odt / 130.98 PJ; the 0.60 harvest case is 0.7686
  of it. Process and harvest remain separate streams with no combined curve
  row. OSeCAN `stress_119m` 2050 context is 152.923 PJ national and
  43.524 PJ BC supply activity, with 41.108 / 11.700 PJ power dispatch; the
  official files are read-only and hash-checked. All rows are
  `model_estimate`, `observed=false`, `policy_grade=false`, `not_policy=true`;
  `rsyc_comparable=true` only on harvest recoverable rows. The builder/tests
  fail closed on unexpected `D`; none was present. No UI or public OSeCAN
  change.

- **Added facility-level residue supply v1 on assignment v3.** Added
  `workflows/national/facilities/facility_residue_supply.py` and
  `tests/test_facility_residue_supply.py`; published
  `data/derived/national/facilities/facility_residue_supply_v1/` with
  facility allocation, province residue, national summary, JSON summary,
  report and SHA-256 manifest. The builder joins `national_product_chain_v1`
  to assignment v3 `province_capacity_floor`: each origin province/class
  feedstock stream is allocated only to same-class facilities in proportion
  to assigned volume, local assigned class pools first with an explicit
  national same-class fallback. Facility process residue is 28.43 M odt /
  526.01 PJ at the documented RSYC dry LHV of 18.5 GJ/odt (201
  facilities; 188 with positive residue). Provincial harvest residue is kept
  separate and not facility-assigned: 9.07 M odt gross / 167.78 PJ,
  6.45 M odt recoverable / 119.40 PJ and 2.62 M odt unrecovered / 48.38 PJ.
  The RSYC 119 Mm3 base is 7.08 M odt / 130.98 PJ; model recoverable harvest
  residue is 0.7686 of that (`model_below_rsyc`). The familiar 129.6709 PJ
  figure is the documented RSYC 100 Mm3 base, not the 119 Mm3 value; both are
  shown. Process residue is never added to the RSYC stream without an explicit
  `combined` label (34.89 M odt / 645.40 PJ). Proxy and scaled-proxy capacity
  carry 64.00% of process residue (33.30% scaled); published capacity carries
  36.00%. The explicit national class fallback carries 4.81% of process
  residue, and 4.81% is generated in a province different from the origin,
  while assignment v3 cross-border volume is 0.03%. All rows are
  `model_estimate`, `observed=false`, `policy_grade=false`; proxy capacity
  remains a BC class-median screening fill. The builder/tests fail closed on
  unexpected `D`; none was present. No UI or public OSeCAN change.

- **Added the provincial capacity-floor sensitivity and assignment v3.**
  Added `workflows/national/facilities/national_facility_assignment_v3.py` and
  `tests/test_national_facility_assignment_v3.py`; published
  `data/derived/national/facilities/national_facility_assignment_v3/` with
  assignment/utilization/province/class/concentration CSVs, floor CSVs,
  v2-v3 comparison, summary, report and SHA-256 manifest. The floor is
  provincial harvest x 1.2 on relevant-class finite capacity. Four provinces
  are below it on published plus proxy capacity: AB, SK, MB and ON. Their 49
  proxy records are scaled by one province-wide factor each, with
  `capacity_status=proxy_harvest_scaled` and
  `capacity_evidence=class_median_proxy_scaled_to_harvest_floor`; all 179
  published values are unchanged. Floor shortfall falls from 33.70 Mm3/yr
  across five provinces to 43,651 m3/yr in NT, which has no eligible facility
  capacity. Assignment remains 118.98 Mm3 (zero unassigned); cross-border
  volume falls from 25.32 Mm3 (21.28%) in v2 to 36,376 m3 (0.03%) because
  local scaled capacity satisfies every province with facilities. Proxy share
  of assigned rises from 61.23% to 66.40%, maximum facility share from 1.82%
  to 7.11%, and HHI from 0.007571 to 0.013508. All rows are `model_estimate`,
  `observed=false`, `policy_grade=false`; capacity remains caveated. The
  builder/tests fail closed on unexpected `D`; none was present. No UI or
  public OSeCAN change.

- **Added the facility-level product/residue chain v1.** Added
  `workflows/national/facilities/facility_product_chain.py` and
  `tests/test_facility_product_chain.py`; published
  `data/derived/national/facilities/facility_product_chain_v1/` with 900
  facility-origin allocation rows, 65 province/class rows, 13 province rows,
  national summary, JSON summary, report and SHA-256 manifest. The builder
  joins `national_product_chain_v1` to assignment v2
  `published_plus_proxy`: each origin province/class feedstock stream is
  allocated only to same-class facilities in proportion to assigned volume.
  Local assigned class pools are used first (29 pools); 31 province/class
  pools with no locally assigned same-class facility use the explicit
  national same-class fallback (8.81 Mm3, 6.61% of facility feedstock).
  Facility feedstock totals 133.32 Mm3, products are 48.47 Mm3 lumber,
  7.59 M odt pulp, 5.30 Mm3 panel, 4.75 M odt pellet and 845,182 MWh
  electricity; process residue is 28.43 M odt. Provincial harvest residue is
  kept separate (9.07 M odt gross, 6.45 M odt recoverable) and is not assigned
  to facilities. Conservation checks pass for province/class feedstock and
  national products/process residue; no NaN or negative values. Facility HHI
  is 0.009905 (top-1 4.14%, top-5 13.50%); proxy-capacity facilities process
  55.06% of feedstock, compared with 61.23% proxy share in assignment v2, and
  proxy facilities hold 62.00% of used capacity. The RSYC comparison is
  unchanged at 0.7686 (`model_below_rsyc`). All rows are `model_estimate`,
  `observed=false`, `policy_grade=false`; proxy capacity is a BC class-median
  screening fill. The builder fails closed on any unexpected `D` in the parent
  or `data` repository status; none was present. No UI or public OSeCAN change.

- **Added the national facility capacity v1 layer and bounded assignment v2.**
  Added `workflows/national/facilities/national_facility_capacity.py`,
  `national_facility_assignment_v2.py` and their tests; published
  `data/derived/national/facilities/national_facility_capacity_v1/` and
  `national_facility_assignment_v2/` with CSVs, summaries, reports and SHA-256
  manifests. Capacity v1 carries 179 published BC values unchanged and fills
  292 blank relevant-class records with labelled BC class-median proxies
  (p25-p75 reported); 15 OTHER records remain blank because no anchor exists.
  Combined capacity is 216.08 Mm3/yr (95.84 published, 120.24 proxy). Public
  sources were screened and recorded with licence/access status; the Canadian
  Biomass pellet map is accessible but reports finished pellet tonnes/yr and
  was not adopted. Assignment v2 replaces the v1 unbounded sink with
  `published_only` (68.54 Mm3 assigned, 50.44 Mm3 unassigned) and
  `published_plus_proxy` (118.98 Mm3 assigned, zero unassigned); every
  assignment row has finite capacity, maximum single-facility share is 1.82%
  in the proxy scenario, and there is no unbounded facility. All rows are
  `model_estimate`, `observed=false`, `policy_grade=false`; no legal/AAC claim,
  no UI or public OSeCAN change.

- **Added the province break-even delivered-price artifact from
  national-economics v2.3.** Added
  `workflows/national/harvest/province_breakeven.py` and
  `tests/test_province_breakeven.py`; published
  `data/derived/national/harvest_basis/province_breakeven/` with 13 province
  break-even rows, summary JSON, report and SHA-256 manifest. Break-even is
  the central v2.3 modeled total cost: BC/QC component stacks are summed once;
  the ten aggregate-proxy provinces use the single StatCan NAICS 11331 total
  with no road, silviculture or haul add-on; NU uses the donor-total fallback.
  The donor_flat margin is positive for all 13 provinces (minimum NB
  +17.1615 CAD/m3); stumpage_scaled is negative for AB, MB, ON, QC and NB.
  Five negative scaled margins are retained unclipped. All rows are
  `evidence=model_estimate`, `observed=false`, `policy_grade=false`; no
  combined national net value, policy claim, UI or public OSeCAN input.

- **Applied the national-economics v2 review label fixes.** Proxy
  `price_basis` values no longer contain `delivered`
  (`stumpage_scaled_price_proxy_not_observed`,
  `donor_flat_price_proxy_not_observed`,
  `flat_BC_donor_price_proxy_not_observed`); BC's observed reported average
  keeps its `mill_delivered_observed_report_average` basis. Removed the
  `preferred` framing from v2/v2.1 code, reports, assumptions and the UI;
  `donor_flat` is base and `stumpage_scaled` is sensitivity. Provincial price
  rows now use `stumpage_rate_unit=CAD_nominal_per_m3` and carry per-province
  `source_publication_date` and `rate_basis`, so BC (2025) and NS (2024-07)
  are not labelled 2026. Rebuilt v2 and v2.1 artifacts and re-exported the live
  UI bundle; national diagnostics are unchanged at +33.1365 (base) and
  -16.1220 (sensitivity). Added ratio-3.3745, national -16.1220 and
  proxy-basis label tests. No tagged static bundle, Forest LP or public OSeCAN
  change.

- **Fixed the national-economics base/sensitivity framing as v2.1.** Added
  `workflows/national/harvest/national_economics_v2_1.py` and
  `tests/test_national_economics_v2_1.py`, publishing
  `data/derived/national/harvest_basis/national_economics_v2_1/` with
  `base_scenario=donor_flat` and `sensitivity_scenario=stumpage_scaled`.
  The v1 flat BC donor is the base; the v2 provincial stumpage-scaled proxies
  are a non-observed sensitivity. Outputs: 78 margin rows
  (13 jurisdictions x 2 scenarios x low/base/high), 28 summary rows, 14
  scenario-comparison rows, 39 tier-coverage rows, report, summary and
  manifest. National volume-weighted donor-flat diagnostic 33.1365 CAD/m3
  (low -94.7046, high 81.3168); scaled sensitivity -16.1220 (low -130.0389,
  high 38.4085). Both are `model_estimate_not_policy`; no combined national
  net value. All rows `evidence=model_estimate`, `observed=false`,
  `policy_grade=false`; 34 negative margins (13 donor-flat, 21 scaled) are
  unclipped. The comparison explains why stumpage/dues rates are not delivered
  prices and why scaled deltas are method effects only. No v1/v2 artifact, UI
  or public OSeCAN change.

- **Published the corrected BC open-data net-value model inputs as an open-data
  bundle.** Added `data/derived/national/harvest_basis/open_data_net_value/
  model_inputs/` with the exact primary 3-month 2025-12 price panel and separate
  1-month sensitivity panel (190 rows; 10 Interior weighted-average rows
  explicitly excluded), the full 945-row logging/haul cost grid with formula,
  parameter and source IDs, the 36 referenced cost parameters, the seven
  Interior basic silviculture rows plus all 15 Coast CAM CAD/ha exclusions, the
  exact QC 2022 SEPM 0.81 CAD/m3 procurement cost-spread reference, the
  zone/region/rate-group mapping, 18 cited raw sources, an SHA-256 manifest and
  a fail-closed reproducer. Labels are
  `input_publication=derived_model_inputs` and
  `raw_source_redistribution=false`; raw copyrighted PDFs are cited by URL,
  retrieval date and SHA-256 but not redistributed. The committed code
  reproduces median 48.84 CAD/m3, range -23.38 to 86.85, 168/945 negative base
  rows, South West ground 64.40, North West ground 57.76 and QC 0.81, with
  byte-identical core outputs. Added `planning/open-data-policy.md` and nine
  bundle/reproduction tests. No model result, UI or public OSeCAN change.

- **Added the open-data BC modeled-margin layer.** `workflows/national/harvest/
  open_data_net_value.py` combines one 2025-12 3-month published log-market
  vintage (Coast and Interior, Interior aggregates excluded) with the open
  logging/haul cost model and the published Interior basic silviculture CAD/m3
  allowance by forest zone. It emits 945 `model_estimate` rows and 21
  zone-system summaries in `open_data_net_value/`, plus a separate QC
  purchased-wood 0.81 CAD/m3 reference. Every row is `observed=false`,
  `policy_grade=false`, `price_basis=mill_delivered_reported_average`,
  `cost_basis=open_proxy_model`, and `net_value_status=model_estimate`; there is
  no combined BC+QC national total and no merged-ledger, model, UI, or public
  OSeCAN change. Negative modeled losses (182 base rows, mostly helicopter) are
  reported, not clipped. Added 14 focused tests and a report/manifest with
  caveats and one-at-a-time price, cost, silviculture, and 1-month-vintage
  sensitivities.

## 2026-11-21

- **Fixed the final v2d review findings.** Materialized the confidentiality-flag
  iterable in `procurement_benchmark_v1.py` so `qc_2022_peupliers_trituration`
  and `R09` retain `confidentiality_flag=three_respondents` and the
  caution note through `procurement_benchmark/` and
  `forest_economics_v2d/qc_procurement_reference.csv`. Added `period_year` to
  the BC `benchmark_id` and a 37th uniqueness check in `validate_outputs`, so
  all 1,852 annual/period price rows have distinct keys. Tightened the plausible
  range check to `1.0 <= minimum` and `maximum <= 1000.0`; made the teaching
  note year dynamic (`Nominal 2014-2015`); removed the unused `ledger_path`
  parameter, the second 7.9 MB CSV read, and the redundant non-finite loop; and
  derived the report date from the build timestamp. Added generator regression,
  exact-copy, `benchmark_id` uniqueness, relative-path/committed-manifest, and
  fail-closed negative tests. Added a DEPRECATED banner to
  `net_value_benchmark_v1.py` and marked its tests audit-only. Replaced the
  stale "Residual" framing in `planning/forest-sector-evidence-v2.md` with
  procurement-channel cost spreads, recorded 128 three-respondent flags and the
  BMMB Crown-only 35.7547 / teaching 50.6266 / all-in 38.2940 split with the
  22,200 m3 re-offer caveat, and corrected the QC evidence tier/revenue basis in
  `planning/net-value-v2d.md`. No merged-ledger, model, UI, or public OSeCAN
  change.

- **Rebuilt the v2d evidence layer as `forest_economics_v2d` and deprecated the
  old net-value artifacts.** Added
  `workflows/national/harvest/forest_economics_v2d.py`, which emits
  `data/derived/national/harvest_basis/forest_economics_v2d/` with
  `forest_economics_v2d_summary.csv`, `qc_procurement_reference.csv`,
  `bc_revenue_benchmark.csv`, `bc_cost_coverage.csv`, `bmmb_reference.csv`,
  `summary.json`, `FOREST_ECONOMICS_V2D_REPORT.md`, and `manifest.json`. The QC
  reference is an exact validated copy of `procurement_benchmark/` (SEPM 107.22
  purchase cost, 81.40/25.01/106.41 BGAD before/transfers/after, 25.82/0.81
  cost spreads); it is not revenue and is never presented as a net value. BC
  price ranges keep 1-month and 3-month vintages separate, exclude Interior
  `is_aggregate=true` rows from product sums, and retain 16 zero / 7 below-1 /
  17 above-1,000 flags. BMMB reports Crown-only primary (35.7547), teaching
  (50.6266), and all-in secondary (38.2940) nominal historical rates. BC cost
  coverage records road, bridge, culvert, silviculture, specified operations,
  and TOA allowances as partial, with general logging, truck haul, and EWB
  missing. Every summary row is `net_value_status=not_estimated`,
  `policy_grade=false`, and `net_value_is_combined_national=false`; no BC
  partial net value and no combined QC+BC monetary total are computed. Marked
  `net_value_v2d/` and `net_value_benchmark/` deprecated with pointers, updated
  `planning/net-value-v2d.md`, and replaced the old test with deprecation checks.
  Added 36 fail-closed checks. No merged-ledger, model, UI, or public OSeCAN
  change.

- **Corrected the BC log-market Coast share boundary and published the
  log-market metadata.** The Coast table parser now stops strictly before the
  footer row, rejects the `Species %` label as a grade share, and hard-fails if
  any `volume_share_pct` is outside 0–100. This fixes 12 second-growth grade-Y
  shares that had been overwritten by footer species volumes, including
  `1m2gc_sept_23` Fir grade Y (`125,344.26` → `0.14`), and adds a TSV/text
  regression fixture. Added `currency_basis=CAD_nominal`, explicit
  non-additivity rules for 1-month/3-month and overlapping 3-month vintages,
  the April 2023 Coast participant-expansion break note, lowercase
  `is_aggregate` tokens, `volume_share_status=not_applicable` for the
  schema-absent Interior field, LF line endings, and corrected the
  `PROVENANCE.md` statement that Interior `weighted_average` rows are emitted.
  Rebuilt 505 reports / 15,705 rows. No QC, BMMB, v2d output, model, UI, or
  public OSeCAN change; `net_value_v2d.py` only accepts the new lowercase
  `is_aggregate` token.
- **Corrected the QC benchmark from “net value” to a procurement cost spread.**
  Added `workflows/national/harvest/procurement_benchmark_v1.py`, which reads
  T2 purchase cost and T20 BGAD synthesis rows as two different procurement
  channels. SEPM is 107.22 purchase cost, 81.40 BGAD before, 25.01 transfers,
  106.41 after; the 25.82 and 0.81 CAD/m3 differences are now
  `cost_spread_before/after_transfers`, not residuals or net value. Every row is
  `net_value_status=not_estimated`,
  `interpretation=purchased_vs_bgad_procurement_cost_spread`, and
  `policy_grade=false`. The QC/M CAD volume sensitivity is removed. Regional
  rows cite REG `regional_2022`
  (`Compilation_donnees_regionalisees_2022.pdf`), preserve the R09 `n=3` flag on
  its row and both min/max bound rows, and state that bound columns are
  independent extrema. BMMB reports Crown-only as primary (9 full rates /
  74,550 m3 / 35.7547 CAD/m3), teaching/research separately (2 / 15,350 /
  50.6266), and all-in as secondary (11 / 89,900 / 38.2940), with dynamic
  per-year counts, per-year price bases, and the 2012 re-offer overlap caveat.
  Added `procurement_benchmark/`, `DEPRECATED.md` in the old artifact,
  `planning/procurement-benchmark.md`, planning correction banners, tests, and
  fail-closed validation. No merged-ledger, model, UI, BC log-market, or public
  OSeCAN change.
- **Built the v2d net-value evidence layer with QC and BC evidence separated.**
  Added `workflows/national/harvest/net_value_v2d.py`, which validates and
  references the QC 2022 survey benchmark without rewriting it; builds 1,852
  annual/period BC log-market price-range rows from 15,705 published cells,
  keeping one-month and three-month vintages separate, excluding Interior
  `is_aggregate=true` rows from product cells, and retaining zero/outlier flags;
  reports 51 observed BCTS standing-timber stumpage sales separately; and
  documents that BC appraisal allowances cover road, bridge, culvert,
  silviculture, specified operations, and TOA but not general logging or
  truck haul. BC `net_value_status=not_estimated` with reason
  `missing_logging_and_haul_cost`; no BC partial net value and no combined
  national net value are computed. Added the output bundle, planning note,
  tests, and 29 fail-closed checks. No merged-ledger, model, UI, or OSeCAN
  change.
- **Built the initial QC “net-value” benchmark and sensitivity (superseded by
  the procurement-cost correction above).** Added
  `workflows/national/harvest/net_value_benchmark_v1.py`, which uses the T2
  delivered purchase price and the T20 synthesis procurement rows to compute
  before/after-transfer residuals for SEPM (25.82 / 0.81 CAD/m3), hardwood
  sciage (5.69 / -14.53), and poplar trituration (-7.27 / -9.45); reports the
  seven-region SEPM procurement range with the provincial purchase price held
  constant; reports BMMB as a separate nominal 2011–2015 benchmark (18 sales,
  11 full rates, weighted 38.2940, median 36.6668, no grade split); and adds a
  three-case QC screening-volume sensitivity (572.8–880.9 M CAD before
  transfers, 18.0–27.6 M CAD after). All rows are `evidence=survey_benchmark`
  or `benchmark_historical`, `policy_grade=false`, and
  `net_value_status=benchmark_only`. Added the output bundle, planning note,
  and tests. No merged-ledger, model, UI, or public OSeCAN change; Forest LP v1
  objective unchanged.
- **Extended the forest cost/revenue ledger schema for quality and DBH curves.**
  Added optional `quality` (`F1`–`F4`, `DER`, `PATE`, `AUTRE`, `MIXED`, `NA`)
  and `dbh_cm` (positive finite, blank/`NA` allowed) to the ledger key and
  fail-closed validator. The normalized key now distinguishes QC quality classes
  that previously collided (`DER`/`F1`–`F4`/`PATE`), while a legacy 16-field CSV
  still loads with `quality=NA` and no DBH. Added quality/product/component/unit
  compatibility checks and restricted `dbh_cm` to model-input
  `delivered_log_revenue` species/DBH curves with `quality=NA`. Updated the
  template header, ledger planning note, merge header handling, and synthetic
  tests. The existing 940-row merged ledger loads unchanged. No MERIS/BCTS
  ingestion, model, UI, or public OSeCAN change.
- **Populated the QC MERIS quality and DBH dimensions and rebuilt the BC/QC
  merge.** The MERIS extractor now writes the 18-field ledger block with
  `quality` and `dbh_cm`, ingests both the courant and tendance price series
  (251 quality-class rows; DER→peeler, F1–F4→sawlog, PATE→pulpwood,
  AUTRE→mixed_log), and ingests the 12-species × 76-DBH × 2-series SEPM curves
  (1,824 `mixed_log` rows, `quality=NA`) from the canonical `Profil_2`. The QC
  block grows to **2,688 rows**; the merged `forest_cost_revenue.csv` grows to
  **2,888 rows** (200 observed BCTS + 2,688 model input). `load_ledger` passes,
  the old 17-row sample is excluded, and Forest LP v1 is re-run with all 34
  checks passing. Net value remains `not_estimated`; no observed delivered price
  or full cost was introduced. No public OSeCAN change.

## 2026-11-20

- **Added per-instance deployment isolation and committed the v1 release/handoff
  docs.** `deploy/run_instance.sh` launches one loopback server per analyst or
  team with a validated instance name, managed port, `0700` runtime, per-runtime
  lock, existing-process/port checks, and role rules (`--allow-runs` only for
  `analyst`). `deploy/clews-ui-analyst@.service` runs `%i` as
  `clews-ui-%i`, reads `PORT`/`ROLE` from `/etc/clews-ui/%i.env`, creates `0700`
  `RuntimeDirectory`/`StateDirectory`, and keeps secrets out of the unit. The
  runbook now documents ports, per-instance service accounts, Cloudflare Access
  mapping, publication, backup/retention, and v1.2 A11 acceptance. Added
  `docs/release-v1.md` and `docs/model-card.md`. A local two-instance smoke
  passed with distinct temporary runtimes/ports (`0700`), analyst
  `allow_runs=true`, public `read_only=true`/POST 403, and no solver or host
  service. The server remains single-tenant within one runtime; in-app accounts
  and authorization are still not provided. No public OSeCAN change.

- **Added deployment templates and non-authenticating role guards for the
  forestry UI.** `deploy/` now holds loopback-only systemd units for a public
  read-only instance (`127.0.0.1:8013`, role `public`) and an analyst writable
  instance (`127.0.0.1:8014`, role `analyst`, `--allow-runs`, two concurrent
  runs), plus a Cloudflare Tunnel ingress example and an operator runbook for
  Access, publication, backup, retention, DataLad/S3, and the no-in-app-auth
  boundary. The server accepts `--role` / `CLEWS_UI_ROLE` with `public`,
  `analyst`, `model_builder`, and `energy_modeller`; `public` and
  `energy_modeller` force read-only and reject `--allow-runs`, unknown roles
  fail closed, and `--read-only` now reports effective `allow_runs=false`.
  Added `/api/version` and `/api/roles`; `/api/health` reports the active role
  and effective flags. Roles select actions and do not authenticate callers;
  per-user runtime isolation remained a v1.2 deliverable at that stage. No
  service was deployed or started, and no public OSeCAN change was made.

- **Integrated the full QC MERIS model-input deck and the Forest-Sector LP v1
  synthesis.** Replaced the 17-row QC sample in the cost/revenue merge with
  `meris_qc_full/forest_cost_revenue_qc_model.csv`; the sample is excluded
  because its keys overlap the full block. The merged ledger now has **940
  rows** (BC 200 observed, QC 740 model input), **100 Crown / 840
  forest-sector** rows, and **100 paired mirrors**; `load_ledger` accepts all
  rows. Coverage now reports observed and model-input rows separately:
  **200 observed**, **740 model input**, **0 observed delivered-log revenue**,
  **127 model-input delivered-log rows**, and **0 observed QC harvest volume**.
  Added `workflows/national/harvest/forest_lp_v1.py` and
  `tests/test_forest_lp_v1.py`. The synthesis writes **117 allocation rows**
  (13 provinces x 3 levels x 3 cap cases); documented-ceiling sums are
  **100.000 / 118.977 / 150.000 Mm3**, base recoverable residue is **109.681 /
  130.981 / 166.801 PJ**, the 150M intensity cases remain infeasible
  (**16.296 / 4.492 Mm3** deficits), and every province-year keeps
  `net_value_status=not_estimated`. Model-input rows are counted but never
  monetised; no cross-perspective, cross-source, or combined monetary total is
  produced. Generated LP outputs stay under `out/forest_lp_v1/`. No public
  OSeCAN changes.

- **Staged the BC Timber Sales sale schedule and built a Crown stumpage ledger
  sample.** Added `workflows/national/harvest/bcts_bc.py`,
  `scripts/national/build_bcts_bc.py`, and `tests/test_bcts_bc.py`. The BCGW
  layer `WHSE_FOREST_TENURE.BCTS_SALES_SCHEDULE_SV` returned **162 sale blocks**
  (99 licences; **1,940,031.229 m3**; status P=140, D=22; FY2026=68,
  FY2027=94), staged without geometry at
  `data/derived/national/harvest_basis/bcts_bc/`. Parsed the **2026-11-01**
  Interior non-appraised tabular PDF into **350 rates** (5 tables x 7 zones x
  10 columns) and extracted the 2025 Interior/Coast MPS counts, coefficients,
  and representative specified-operation/tenure-obligation values. The
  `ledger_sample.csv` has **63 Crown `stumpage_base` rows** from Table 6-1 only
  (7 zones x 9 species), with `volume_m3=1.0` as an explicit unit-m3 rate
  weight, not a harvest volume. The layer has **no upset/winning bid/bonus
  field**, and no delivered log price or harvest/road/haul/silviculture actual
  was found; those remain gaps and no zero or proxy value was inserted. Source
  inventory registers `bcts_sales_schedule`, `bc_nonappraised_tabular`, and
  `bc_mps_update` under OGL-BC. No public OSeCAN changes.

- **Integrated the operable-proxy landbase into the provincial allocation LP
  and forestry UI.** The intensity screen now uses
  `upper_p = min(documented AAC/NFD/planning proxy, I * operable_proxy_ha)` with
  the 144.69 Mha base operable proxy, not the 166.28 Mha managed proxy. PE and
  NU have no operable proxy, so their documented caps are retained and flagged
  `operable_missing` (no zero substitution). Recomputing the 100/119/150 Mm3
  cases at I=1.0/1.2 gives 150 Mm3 deficits of **16.296 Mm3** and **4.492 Mm3**
  under the per-province min caps; the national operable envelope alone gives
  **5.310 Mm3** at 1.0 and clears at 1.2, because BC/ON/YT/NT documented caps
  bind below the operable product. 100 and 119 Mm3 remain feasible at both
  intensities. The UI adds an operable-proxy context card and Inputs table,
  keeps the managed proxy as a comparison column, and labels 150 Mm3
  conditional and the proxy as a screening landbase, not a legal THLB.
  Screenshots: `ui/qa/operable-{overview,allocation,inputs}.png`. No public
  OSeCAN changes.

- **Built the national merchantable/operable screening proxy from SCANFI v2
  and the managed-landbase proxy.** Added
  `scripts/national/build_operable_proxy.py`, which makes one national 30 m
  pass over SCANFI land cover, height, biomass, and crown closure, aggregates
  to 990 m blocks, and applies the existing managed-proxy share inside each
  province-ecoprovince. The default screen (height >= 5 m, biomass >= 20 Mg/ha,
  closure >= 10%) retains **332.60 of 422.48 Mha** treed area; the operable
  proxy is **144.69 Mha** (87.0% of the 166.28 Mha managed proxy; 0.39x NFI
  forest land). Sensitivity cases are 383.38 Mha (low) and 267.94 Mha (high).
  Outputs are under
  `data/derived/national/managed_landbase/operable_proxy/`, with a parent
  report copy at `docs/operable-proxy-report.md`. The product is a screening
  proxy, **not** a legal THLB, and applies no slope, road-access, age, or
  economic constraint. No public OSeCAN changes.

- **Added the THLB/operability intensity sensitivity and exposed the
  allocation-LP family in the UI.** The provincial allocation LP now writes
  per-intensity artifacts under
  `data/derived/national/harvest_basis/provincial_allocation/intensity_1.0/`
  and `intensity_1.2/` (feasible-case CSVs + summary JSON) and records
  `thlb_intensity_screen` deficits in the main summary/report. At 150 Mm³ the
  1.0 m³/ha/yr managed-proxy screen is infeasible by **6.113 Mm³**
  (143.887 Mm³ effective capacity); 1.2 is feasible (157.090 Mm³ effective
  capacity). 100 and 119 Mm³ are feasible at both intensities with zero deficit.
  The proxy is a 2016 tenure union, **not a THLB**, and the screen is not a
  legal AAC. The UI now exports `allocation_screening_ladder/{119m,150m}` as
  family `allocation_screening` (`lp_119m`, `lp_150m`) with
  `allocation=lp_*`, `allocation_role=reallocated`, `fleet_corrected=true`,
  `screening_only=true`, `policy_grade=false`, `pareto_eligible=false`, and
  `tradeoff_eligible=false`. Trade-off shows observed 119/150 vs LP 119/150 with
  observed/reallocated and feasibility badges, the THLB caveat, and provincial
  reallocation detail; Explore/Compare add the two context rows. Counts are now
  **53 scenarios / 18 families / 1 Pareto-eligible**. Regenerated
  `ui/public/data`, added allocation/exporter/UI tests, and captured Chromium
  screenshots (`ui/qa/allocation-*.png`). No public OSeCAN repository changes.

- **Integrated the provincial harvest allocation into the residue supply basis
  and reran the 119/150 Mm³ screening ladder.** Added
  `workflows/national/harvest/residue_factor_allocation.py`, which weights the
  province residue factors by allocated log volume:
  `f = sum_p(h_p * f_p) / sum_p(h_p)`. The new artifact
  `data/derived/national/harvest_basis/residue_factor_by_allocation/` compares
  the 100/119/150 Mm³ LP allocations, the observed 2024 mix, and the
  area-share reference. Weighted gross factors are **0.09881 / 0.09918 /
  0.10018 ODT/m³ log** (100/119/150) versus the area-share **0.11682**;
  weighted base recoverable factors are **0.05929 / 0.05951 / 0.06011**
  versus **0.07009**, and base supply is **109.68 / 130.98 / 166.80 PJ/yr**
  (the area-share base at 100M is 129.67 PJ/100M log). The runner contract now
  accepts optional `harvest.allocation`
  (`observed`/`lp_100m`/`lp_119m`/`lp_150m`/`none`); absent or `none` keeps the
  existing area-share factor, while LP cases use the weighted factor for the
  national/SUPBCWT cap and fail closed on missing province factors or
  non-conserving allocations. Ran 119M and 150M `screening_v0` with the LP
  allocation (same fleet model, two concurrent solves): objectives **1,447,033.42
  / 1,444,917.38 M$**, cumulative emissions **424.599186 / 422.927369 Mt**,
  2050 emissions **0.0 / 0.0**, national BCW 2050 **130.981149 / 166.801093
  PJ**, PWRBCW 2050 **35.209970 / 44.838970 PJ**. Against the observed 119M
  (1,445,655.44 M$/424.710127 Mt) the LP case is **+1,377.98 M$/−0.110941 Mt**;
  against the observed 150M (1,443,635.15 M$/422.690612 Mt) it is
  **+1,282.23 M$/+0.236757 Mt**. Lightweight run artifacts are committed under
  `data/derived/national/clews/osecan/allocation_screening_ladder/{119m,150m}/`.
  The national supply cap still binds from 2028. The allocation is a screening
  weighting input, not an enforced provincial AAC/THLB/cost constraint and not a
  forecast. No public OSeCAN repository changes.

- **Added the provincial harvest-allocation screening LP.** Implemented
  `workflows/national/harvest/provincial_allocation.py` (PuLP/CBC) to allocate
  the 100/119/150 Mm³ national ladder across the twelve reporting
  jurisdictions, with NU held at zero. Caps use documented AAC where available, with explicit
  proxies for MB (7.39–7.99 range midpoint 7.69), PE (0.46 planning volume),
  NT (36,376 actual-mean proxy), and NU (not assessed, held at zero). The
  primary objective minimizes L1 deviation from the 2024 observed provincial
  shares; a lexicographic second stage minimizes the maximum proportional
  increase, and a managed-landbase intensity cap is a 1.0/1.2 m³/ha/yr
  sensitivity, not a legal constraint. All three ladder cases solve; 200M is
  infeasible by 30.477 Mm³ against the model ceiling (15.400 Mm³ against the
  most generous documented ceiling). At 150M, BC (−3.790), NB (−5.542), and NT
  (−0.010) are reduced; AB, QC, and NL fill their ceilings and the rest is
  distributed proportionally. Added tests and the report/manifest under
  `data/derived/national/harvest_basis/provincial_allocation/`. No public
  OSeCAN repository changes.

- **Implemented the 150 Mm³ harvest feasibility gate and exposed
  `policy_test_v1` in the UI.** The runner now resolves the actual harvest path
  and rejects >150,000,000 m³/yr before copying the model, with a clear
  `feasibility` error; `--allow-infeasible` is the only diagnostic override and
  such runs are labelled `feasibility_status=fail`, `diagnostic=true`, and
  `pareto_eligible=false`. Added the documented partial AAC sum (157,343,387
  m³), NFD potential supply (207,680,142 m³), 150M conditional and 200M fail
  labels, and tenure/provincial caveats. Scenario summaries, manifests,
  `supply_caps.json`, and the static export now carry `feasibility_status`,
  `feasibility_notes`, `pareto_eligible`, and `harvest_exogenous`. The exporter
  keeps the 100/150/200 ladder as sensitivity/compare context with
  `pareto_eligible=false`; only `fleet_capacity__screening_119m_fleet` enters the
  default energy Pareto. UI rail/overview/Trade-off/Explore/Compare show
  AAC/NFD pass/conditional/fail badges and the caveat. `/api/constraints` now
  returns both `screening_v0` and `policy_test_v1` (draft,
  `policy_grade=false`); the contract accepts both IDs and rejects unknown IDs;
  the Run form sends `constraints.set_id` and shows the draft badge, with
  `policy_test_v1` disabled in static mode. Added contract/runner/exporter/UI
  tests, regenerated `ui/public/data` (51 scenarios / 17 families / 1 Pareto
  eligible), and recorded Chromium QA (`ui/qa/feasibility-gate.png`,
  `ui/qa/policy-selector.png`). No public OSeCAN repository changes.
- **Exported the fleet-corrected harvest ladder to the UI with an explicit
  exogenous-harvest caveat.** Added family `fleet_screening_ladder` with the
  100/150/200 Mm³ cases (the 119 Mm³ case remains the single canonical/base
  scenario `fleet_capacity__screening_119m_fleet`). Each ladder scenario carries
  `fleet_corrected=true`, `screening_only=true`, `policy_grade=false`,
  `harvest_exogenous=true`, and `tradeoff_eligible=true`; the exporter reads
  `harvest_m3_per_year` dimensions and metrics from each `run_summaries.json`.
  Regenerated `ui/public/data` to **51 scenarios / 17 families / 4 trade-off
  eligible**, updated boot guards, rail/overview labels (**canonical/base** vs
  **sensitivity**), Explore/Pareto/Compare, and pinned the caveat on Trade-off
  and Explore: *“Harvest is exogenous and free in this model; higher harvest
  lowers cost and emissions because no harvest cost/THLB/AAC constraint is
  modeled. This is a sensitivity ladder, not a policy frontier.”* The Pareto
  front remains mechanically computed: with the default objectives the 200 Mm³
  case dominates the 119/100/150 cases, which is expected when harvest is free
  and is not presented as a policy frontier. Updated exporter/app-guard tests,
  `ui/README.md`, and Chromium QA (`ui/qa/ladder-*.png`). No data/submodule or
  public OSeCAN repository changes.
- **Added the fleet-corrected harvest ladder.** Solved 100/119/150/200 Mm³
  log/yr under canonical `screening_v0` with the CER 2021 fleet model
  (`runtime/osecan_model`, tree `61dace92...f1fb0`) at two concurrent solves.
  Committed lightweight artifacts under
  `data/derived/national/clews/osecan/fleet_screening_ladder/{100m,119m,150m,200m}/`
  (`run_summaries.json`, `dispatch_by_zone.csv`, `manifest.json` only; data
  commit `ff36af9`). All four solves returned `optimal` with zero 2050
  emissions; objectives were **1,447,160.18 / 1,445,655.44 / 1,443,635.15 /
  1,440,837.42 M$** and cumulative emissions **423.050600 / 424.710127 /
  422.690612 / 421.029794 Mt**. The 119m case reproduced the canonical
  objective, emissions, and a byte-identical dispatch file
  (`eeba3efd...4da96`). National BCW 2050 was **128.530929 / 152.922679 /
  192.796393 / 257.061857 PJ** and PWRBCW 2050 **34.551309 / 41.108218 /
  51.826955 / 69.102626 PJ**; the national supply cap binds from 2028 in every
  case. The artifact commit made no UI or public OSeCAN repository changes; the
  UI export follows above. Raw model copies and solve directories were not
  committed.
- **Made the fleet-corrected 119 Mm³ run the canonical UI screening result.**
  Committed the lightweight artifact
  `data/derived/national/clews/osecan/fleet_capacity_119m/` (summary, dispatch,
  manifest only; data commit `fb877d2`) and exported it as
  `fleet_capacity__screening_119m_fleet`: objective **1,445,655.44 M$**,
  cumulative emissions **424.710127 Mt**, 2050 emissions **0.0**, with
  `screening_only=true` and `policy_grade=false`. The exporter now maps the
  run's flat summary schema, treats it as the sole canonical/publishable
  trade-off member, and drops its 12,977 `category=other` demand/audit rows from
  the supply-side columnar output (4,215 rows retained; count recorded in
  `excluded_categories`). All 15 legacy families (47 scenarios, including
  `efix_*`) carry `superseded_for_fleet=true`, remain visible for audit, and are
  excluded from default trade-off/Pareto eligibility; `EFix` emissions
  supersession is kept separate. Regenerated `ui/public/data` to 48 scenarios /
  16 families / 1 eligible, updated UI boot guards and copy, and added visible
  **fleet-corrected** and **pre-fleet model — not comparable** badges/banners.
  Added exporter and app-guard tests plus Chromium static QA evidence
  (`ui/qa/fleet-*.png`, `ui/qa/QA_REPORT.md`). Open gap: the former 26-scenario
  ledger has not been rerun under the fleet model, and Stage 1 `policy_test_v1`
  remains unrun. No public OSeCAN repository was changed.
- **Ingested the CER EF2026 2021 capacity fleet into the reproducible model.**
  `setup_osecan_model.py` now downloads/copies and SHA-256 verifies
  `electricity-capacity-2026.csv` (`8db7b814...f5fcc`), runs `osecan
  clean-capacity --scenario "Current Measures" --base-year 2021`, and records
  the cleaner summary plus its explicit oil/battery drop report in the manifest.
  A clean setup now writes `ResidualCapacity.csv` for 2021-2070 and all four
  capacity-bound files: 70 non-zero `PWR*` rows totalling 145.019845 GW in 2021,
  `PWRBIO` carrying 2.56888 GW, `PWRBSW`/`PWRBCW` at zero, coal retired by 2030,
  and build-rate rows for hydro/solar/wind/nuclear. Added patch
  `04_capacity_bounds.patch` so the coal bound stays above the observed stock
  before phase-out, and floored the runner's `nuclear_cap_gw` total-capacity
  row at residual capacity so a zero new-build cap does not strand the 14.5 GW
  fleet. Manifest tree hash moved to `61dace92...f1fb0`. The real 119 Mm3
  screening solve is feasible again: objective **1,445,655.44 M$**, cumulative
  emissions **424.710127 Mt**, 2050 emissions 0.0, versus the pre-capacity
  **1,411,447.21 M$ / 0.538720 Mt**. No public OSeCAN repository was changed.
- **Added milestone-1f session persistence, cancel/retry, and long-run UX.**
  Added `POST /api/runs/{id}/cancel` (queued removal or process-group SIGTERM →
  SIGKILL, `cancelled` terminal event, no monitor overwrite) and
  `POST /api/runs/{id}/retry` (validated immutable `scenario.json` snapshot,
  new run ID, 409 while active or snapshot missing). `GET /api/runs` now
  hydrates scenario levers, metrics, output availability, and cancel/retry
  flags. The Run UI rehydrates completed/active/terminal runs after reload,
  deduplicates session-rail entries, reconnects SSE/polling for queued/running
  jobs, exposes Cancel/Retry, shows cancelled states, computes elapsed time from
  server timestamps, and throttles a 250-line log tail. Added backend tests for
  queued/running/terminal cancel, snapshot retry, and no status overwrite, plus
  Chromium QA (`ui/qa/cancel.png`, `retry.png`, `reload-hydrated.png`). No data
  files or public OSeCAN surfaces were changed.
- **Added milestone-1e linked spatial/temporal exploration to the UI.** Map
  drill-down now links Canada → province → ecoprovince → RSYC tile with
  breadcrumbs, a selection panel (area, recoverable PJ, tile cells, explicit
  species-not-joined caveat, evidence), map click priority, and URL/hash
  restore/reset. Provinces, ecoprovinces, and tiles state explicitly that no
  documented C2070 zone mapping exists; B1/B2 remain authoritative point anchors
  and filter dispatch to their zones. A shared 2021–2070 year control with
  play/pause, vertical chart guide, map gauge, and dispatch-by-family snapshot
  is synced to the existing year-window sliders. No data, public OSeCAN, or
  dependency changes; QA evidence is in `ui/qa/QA_REPORT.md` and
  `ui/qa/map-linked.png` / `ui/qa/timeline.png`.
- **Fixed milestone-1c live-runner review findings.** `/api/runs/{id}/output`
  now skips runner `category=other` audit rows, returns 409 for every
  non-completed terminal status, validates `run_id`/`output_dir`, confines
  summary and dispatch reads to the run output directory (including symlink
  targets), and keeps `source` run-relative. Metrics now report
  `pwrbcw_2050` from `PWRBCW*`, `pwrbio_2050` from `PWRBIO*`, and
  `bio_share_2050` as `PWRBIO* ÷ PWR*` excluding `PWRTRN*`. SSE terminal
  drain loops through all 256 KiB event chunks. The Run UI locks create/queue
  during an active run, scopes SSE/poll/finalize callbacks by `run_id`, clears
  stale poll timers, resumes polling on non-terminal finalization, re-enables
  the form on terminal-read errors, validates health payloads, dedupes events by
  sequence, sources provenance from `/api/constraints`, derives zero tiers from
  T3/T4, and resets Run defaults before OSeCAN levers. Mobile tabs use a
  3-column grid at ≤440 px. Added regression tests for each backend case and
  refreshed Chromium QA evidence (`ui/qa/run-mobile.png` added). No data files
  or public OSeCAN surfaces were changed.
- **Wired the iteration-0 UI to the live FastAPI scenario runner (milestone
  1c).** Added `/api/constraints` and `/api/runs/{id}/output`, which normalize
  `run_summaries.json` + `dispatch_by_zone.csv` into the UI's columnar contract
  with summary metrics and explicit `screening_only` / `policy_grade` flags.
  Added the server `--runner-command` test/QA override while preserving the
  immutable `--scenario` snapshot and `--out` arguments. The UI keeps working
  from the committed static bundle when `/api/health` fails (visible **Static
  mode · no backend** badge and disabled mutations), and adds a **Run** tab that
  creates `clews.scenario.v1` scenarios from `screening_v0` defaults, queues
  them, streams SSE logs/status, fetches normalized output, and adds completed
  runs to a session rail, overview, trade-off, and dispatch. Failed runs add no
  results. OSeCAN exports remain the static fallback and gain **Queue this
  scenario** when the live API is writable. Added FastAPI tests for constraints,
  output (409 active / 404 absent), and the CLI runner override, plus Chromium QA
  against a fake runner (`ui/qa/run-static.png`, `run-complete.png`,
  `run-error.png`). No data files or public OSeCAN surfaces were changed.
- **Closed the OSeCAN runner reproducibility gap.** Added the committed patch
  set `workflows/ui/patches/01_emission_factors.patch`,
  `02_zonal_bc.patch`, and `03_tiered_supply.patch`, plus
  `workflows/ui/setup_osecan_model.py`. The setup script checks out public
  `deltae/C2070@40d5b43`, verifies and applies all three patch hashes,
  regenerates `SETs` and `data/params`, installs and hash-verifies the pinned
  CER EF2026 demand file before `osecan clean-demand "Current Measures"`, runs
  `osecan harmonize`, verifies the zonal/tier structure, corrected output-basis
  emission factors, and non-placeholder demand, and writes
  `model_manifest.json` with the source commit, patch hashes, demand
  provenance, interpreter, and deterministic model-tree hash. The runner now
  defaults only to `runtime/osecan_model`, verifies that manifest when present,
  and fails with a setup instruction instead of silently using `/tmp`. Added
  setup/patch/manifest tests, a dry-run from the rebuilt tree, and a real 119 Mm3
  solve that reproduces the prior local result exactly (objective 1,411,447.21
  M$, emissions 0.538720 Mt). No public OSeCAN repository or remote was
  modified.

- **Implemented the milestone-1b real OSeCAN runner behind the milestone-1a
  CLI.** Added `workflows/ui/osecan_runner.py` and extended
  `workflows/ui/run_scenario.py` with `--dry-run` and `--model-root`. The
  runner selects a disposable model copy (`runtime/osecan_model`), copies a
  reduced tree below the run output, applies the
  scenario parameter files, runs `osecan harmonize` and the GLPK solve, and
  writes normalized `run_summaries.json`, `dispatch_by_zone.csv`,
  `supply_caps.json`, and `manifest.json`. It never modifies the source model.
  A missing/incomplete model copy is an operational failure, not a fabricated
  result.
- **Added the canonical `screening_v0` constraint set** at
  `data/derived/national/clews/osecan/canonical_constraint_set.json`. It records
  the explicitly omitted reserve-margin, transmission, curtailment, and
  build-rate constraints; the corrected output-basis emission factors (gas
  0.1377, coal 0.261 Mt/PJ output, fuel factor x IAR); the RSYC supply constants;
  and the screening defaults. It distinguishes the future `policy_test_v1` and
  marks every result `screening_only`, `policy_grade: false`.
- **Added milestone-1b tests** for canonical-set validation, 100/119/150/200 Mm3
  cap math, tier-sum/no-double-count checks, reference-path versus custom
  harvest, fail-closed tier shortfall, and a real-model dry run. The milestone-1a
  runner stub test became a dry-run contract test. A real 119 Mm3 screening solve
  completed optimal (objective 1,411,447.21 M$, emissions 0.538720 Mt); it is
  reported in the run summary as screening-only, not policy-grade.

## 2026-11-19

- **Built the iteration-0 static data contract for the CLEWS/C2070 web UI.**
  Added `workflows/ui/export_iteration0.py`, which normalizes the OSeCAN
  `runs`/`cases` shapes, maps `objective_musd || objective` and
  `emissions_total_mt || emissions_mt.total`, normalizes solver statuses, and
  fails loudly on unknown shapes or units.  It writes 47 scenarios under
  `ui/public/data/` (26 publishable post-fix/tradeoff scenarios; pre-fix
  families retained with `superseded_for_emissions=true`), columnar dispatch
  outputs split by category/unit, harvest/supply/landbase/links inputs, and
  simplified EPSG:4326 provinces, ecoprovinces, RSYC tile supply, and B1/B2
  zone anchors with explicit gaps for the other 11 C2070 zones.  Bundle is
  7.5 MB total (spatial 3.96 MB); all build-time checks and focused contract
  tests pass.  No scenario artifacts were modified; frontend intentionally not
  built.

- **Ran the final 20%-zonal-wind-cap full-constraint test on the corrected-
  emission OSeCAN model.**  Started from the existing full-constraint case
  (5%-of-zone-generation `PWRBIO<z>` caps, 0 GW nuclear, T4=0, T3 kept or zero,
  $200/t, 2021 hydro upper cap, corrected EAR, BCW tiers/BC zonal unchanged)
  and added hard `PWRWND<z>` annual activity caps at 20% of each zone's
  `efix_tier_200` 2050 activity, held constant 2021-2070.  The 13 caps total
  193.596136 PJ/yr; the +$3/GJ wind adder is retained as a price but the cap
  binds.  Both cases solve optimal.  Primary (T4=0, T3 kept): 1,410,717.32 M$,
  0.523856 Mt, 2050 gas 0, wind 193.60 PJ, hydro 2,230.55 PJ, BIO 162.61 PJ,
  PWRBCW 51.83 PJ, T3 binding at 1,598.59 PJ over the horizon, solar 600.15 PJ.
  Optional (T3=T4=0): 1,411,456.31 M$, 0.538720 Mt, 2050 gas 0, wind 193.60 PJ,
  solar 610.87 PJ, PWRBCW 41.11 PJ.  Gas does not return at scale: all-years
  gas is 3.804 PJ (3.340 PJ in 2022-2024, 0.464 PJ in a 2036-2042 trace) and
  2050 gas is zero.  The remaining uncapped backstop is solar PV (plus 13.44 PJ
  of BSW), not gas.  All 13 wind caps, PWRBIO caps, hydro caps, T1/T2/T3 and
  BC zonal caps bind; nuclear stays zero.  Cap loading, dispatch reconciliation,
  tier caps and `osecan harmonize` pass.  Artifacts under
  `data/derived/national/clews/osecan/full_windcap/`; public OSeCAN untouched.

- **Ran the full-backstop constraint test on the corrected-emission OSeCAN
  model.**  Applied every backstop constraint at once: 5%-of-zone-generation
  `PWRBIO<z>` caps (162.608451 PJ/yr total), +$3/GJ on all `PWRWND<z>`, 0 GW
  nuclear via `TotalAnnualMaxCapacity` and `TotalAnnualMaxCapacityInvestment`
  for all 13 `PWRURN<z>`, `SUPBCWT4` = 0 (primary), and `SUPBCWT3` +
  `SUPBCWT4` = 0 (optional), keeping T1/T2 at 109.398863 PJ and the BC zonal
  caps at 43.523816 PJ; `RNWBIO` stays uncapped.  Both cases solve optimal.
  Primary (T4=0): 1,387,944.73 M$, 0.465597 Mt, 2050 gas 0, wind 807.19 PJ,
  BIO 162.61 PJ, PWRBCW 51.83 PJ, T3 binding at 1,610.71 PJ over the horizon,
  T4 zero; all 13 PWRBIO caps and T1/T2/BC zonal caps bind.  Optional
  (T3=T4=0): 1,388,092.40 M$, same emissions, wind 817.91 PJ, PWRBCW 41.11 PJ.
  Gas does not return: all-years gas is 3.381 PJ (3.307 PJ in 2022-2024,
  0.074 PJ in 2037/2042) and 2050 gas is zero.  The remaining zero-carbon
  backstop is uncapped wind; the +$3/GJ adder does not suppress it.  Cap
  loading, dispatch reconciliation, tier caps and `osecan harmonize` pass.
  Artifacts under `data/derived/national/clews/osecan/full_constraint/`;
  public OSeCAN untouched.

- **Ran the tight PWRBIO backstop-cap test on the corrected-emission OSeCAN
  model.**  Capped BIO fuel input to power bioenergy at the reference 2050
  level, 35.72 PJ/yr (12.533855 PJ/yr of output at the fixed 2.85 input ratio),
  using per-zone `TotalTechnologyAnnualActivityUpperLimit` rows from the
  reference 2050 distribution in every year 2021-2070.  `RNWBIO` stays uncapped
  for the fixed non-power BIO demand (801.96 PJ/yr); tiers, BC zonal caps,
  demand, hydro cap and corrected EAR are unchanged.  Results: 35.72 PJ cap
  reproduces the post-fix $200 reference (1,371,773.03 M$, 0.460752 Mt, gas
  2050 0, wind 967.98 PJ, T1/T2 bind, T3/T4 idle); 0 PJ cap gives 1,371,789.49
  M$, 0.542358 Mt, wind 980.52 PJ, gas 2050 0; wind +$3/GJ with the 35.72 PJ
  cap gives 1,385,135.04 M$, 0.530558 Mt, gas 2050 0, wind 0, uranium 957.26
  PJ, PWRBCW 51.83 PJ, T3 binding at 39.8737 PJ and T4 idle.  Gas does not
  return at scale; post-2026 gas is a 0.037 PJ `PWRNGSN1` sliver in 2037 and
  2042.  `osecan harmonize` and the cap-loading, dispatch-reconciliation and
  tier-cap tests pass.  Artifacts under
  `data/derived/national/clews/osecan/pwrbio_tight/`; public OSeCAN untouched.

- **Audited the uncapped nuclear backstop in the corrected-emission OSeCAN
  stress.**  Added `TotalAnnualMaxCapacity` and
  `TotalAnnualMaxCapacityInvestment` caps for all 13 `PWRURN<z>` technologies in
  every year 2021-2070, holding the 5% PWRBIO cap, +$3/GJ wind adder, BCW tiers,
  BC zonal caps, 2021 hydro cap and corrected EAR fixed.  No-nuclear case:
  optimal, 1,387,922.37 M$, 0.465597 Mt, 2050 gas 0, wind 789.91 PJ, T4 binding
  at 2,531.55 PJ over the horizon.  10 GW case: optimal, 1,385,098.46 M$,
  0.496039 Mt, nuclear 283.82 PJ at 2050, gas 0, T4 binding at 2,142.21 PJ.
  The zero-nuclear $200/t reference is unchanged (1,371,773.03 M$, 0.460752 Mt)
  because the reference has no nuclear dispatch.  Gas does not return; T3 and
  T4 both activate once nuclear is capped, and the near-zero result is robust
  to the nuclear cap but still relies on uncapped wind and the high-cost T3/T4
  biomass tier.  `osecan harmonize` and the cap-loading, dispatch-reconciliation
  and tier-cap tests pass.  Artifacts under
  `data/derived/national/clews/osecan/nuclear_audit/`; public OSeCAN untouched.

- **Corrected the OSeCAN emission-factor unit and reran the core national
  cases.**  `EmissionActivityRatio` and the UDC emission-cap multiplier now
  multiply the fuel-input factors by each plant's `InputActivityRatio`
  (gas 0.051 -> 0.1377, coal 0.090 -> 0.261 Mt/PJ output).  A 10 PJ gas check
  gives 27 PJ fuel x 0.051 = 1.377 Mt, equal to 10 x 0.1377; coal is 2.61 Mt.
  Post-fix: 119M baseline objective 1,331,575.72 M$ and 0.484962 Mt; 119M
  stress 1,371,773.42 M$ and 0.460752 Mt; tiered $200 stress 1,371,773.03 M$
  and 0.460752 Mt with T1+T2 binding and T3/T4 zero; $250/$300 1,371,773.13 M$
  and 0.450327 Mt with unchanged dispatch.  The pre-fix $200->$250 36 Mt
  emissions switch disappears because $200 is already near-zero gas.  Artifacts
  under `data/derived/national/clews/osecan/emission_factor_fix/`; numeric files
  in `national_150m`, `national_base_119m`, `national_supply_curve`, and
  `demand_sensitivity` are retained but marked superseded for emissions and
  objective.  Local disposable model patch only; public OSeCAN untouched.

## 2026-11-18

- **Filled the national harvest basis and ran the C2070 base at 119M m3
  log/yr.**  FSD 2021-2024 harvest now populates all 12 jurisdictions; the 2024
  Canada total is 118,977,339 m3 and the 12-province sum matches it.  Added 2024
  AAC/proxy and NFD wood-supply values, a 2024-hold base path for 2025-2070, and
  national low-100M/high-150M scenario rows.  The 150M case is now explicitly an
  upper bound, 26.1% above the observed 2024 harvest.  BC's repo-parsed AAC path
  is retained.  The new `national_base_119m` OSeCAN scenario converts
  118,977,339 log m3 to 155,991,469.70 total m3, 13,776,817.89 ODT, and 152.923
  PJ at 0.60 recovery; BC zonal is 43.523816 PJ and rest-of-Canada 109.399 PJ.
  Stress results: objective 1,371,124.38 M$, emissions 38.544682 Mt, SUPBCW
  binds 2027-2070; baseline remains zero-biomass at 25.714753 Mt.  `osecan
  harmonize` passes for all three parameter sets.  Public OSeCAN repo untouched.
  Files under `data/derived/national/harvest_basis/` and
  `data/derived/national/clews/osecan/national_base_119m/`.

- **Completed the full public QC BFEC/Woodstock extraction.** Crawled all 13
  diffusion regions, selected the latest public model ZIP for 52
  `Modeles_compresses` units plus notice-bearing root bundles `08462` and
  `08562`, and parsed all 54 units with 0 failures. Hardened ws3 with
  text/comma constants, `#CONST` yield cells, missing-theme skip warnings,
  `FOREACH` block skips, and case-insensitive/multi-shapefile inventory
  handling. Results: 9,857,465 inventory polygons, 880,096 inventory
  development types, 2,622 unique yield tables, 37,852,030.7 ha. Inventory
  `SUPERFICIE` matched the `.are` area exactly for every unit; 52 units have
  100% DT coverage and two have small flagged gaps (08462 99.85%, 09351
  99.77%). Three units (`06451`, `08462`, `08562`) carry confidentiality
  notices; their curves are published with provenance, while their
  development-type aggregates and inventory crosswalks stay in the
  unpublished `restricted/` scratch output. Public derivatives are under
  `data/derived/national/qc_bfec_full/`; scripts are
  `scripts/qc_bfec_index.py` and `scripts/qc_bfec_extract.py`; source index is
  `metadata/qc-bfec-source-index.json`; report is
  `docs/qc-bfec-full-extraction-report.md`. Large public CSVs are
  git-annex-backed and copied to `arbutus-s3`; the restricted crosswalk is not
  committed or pushed.

- **Built national SCANFI v2 area weights and inventoried donor candidates.**
  Added `scripts/national/build_scanfi_area_weights.py` and
  `scripts/national/build_donor_candidates.py`.  The full 30 m national grid
  was aggregated in 181 s to exact 990 m (33 x 33 pixel) blocks; forest area
  uses NFI land-cover classes 5-7 and species area normalises the ten SCANFI
  crown-closure layers within each block.  Outputs cover all 36 ecoprovinces,
  13 provinces/territories, 5,800 ecodistrict x province units, and 1,191 batch
  cells.  National forest area is 422.5 Mha (1.145x the 369.0 Mha NFI Table 4.0
  benchmark); coastline/lake blocks were nearest-unit filled (12.5 Mha flagged).
  Donor inventory ranks 398 weak AB/ON/NS/NU/MB batch cells and 371 no-plot
  ecodistricts; MGM joins remain pending.  Outputs are under
  `data/derived/national/assortments/national_area_weights/`.  The public OSeCAN
  repository was not modified.

- **Adopted the refined FFCM-implied B2 recovery as the BC base and reran the
  zonal OSeCAN.**  The base recovery is no longer held at the stale 2026-11-17
  calibration.  `bc_residue_recovery.py` now recomputes
  `implied_B2 = ffcm_residue_B2 / (ffcm_log_B2 * taper_ratio_B2)` from the
  current batch and FFCM ledger, asserts it at 0.723799 (tolerance 1e-5) and in
  [0.2, 1.0], and uses it for B2; B1 remains the documented 0.60 fallback
  (implied 1.7690 out of bounds).  Base 2028+ caps: B1 3.605475 PJ, B2
  39.918341 PJ, total 43.523816 PJ.  Low/high stay at 0.35/0.75 (B2 19.302895 /
  41.363347 PJ).  `BC_RESIDUE_RECONCILIATION.md` records the old published
  42.958795 PJ, interim held 35.809946 PJ, and adopted 43.523816 PJ.  Rebuilt
  the 2028 chain and co-opt: harvest recoverable 2,352,639 ODT, total residue
  9,258,723 ODT, all assigned, BIO 2,535,332 ODT (27.4% of assigned), net
  contribution CAD 957,802,389.  Cap equals chain recoverable residue per zone
  (B1 3.605475, B2 39.918341 PJ).  Reran `Current Measures` in
  `/tmp/osecan_zonal`: control objective 1,371,550.76 M$, zonal 1,371,599.09
  M$; zonal emissions 61.659110 Mt; B1 binds 2026-2070, B2 2032-2070.
  Outputs under `data/derived/national/clews/osecan/reconcile_ffcm/`; the
  public OSeCAN repo was not modified.

- **Reconciled the BC OSeCAN residue caps with the refined all-BC chain and
  reran the zonal case.**  Rebuilt `bc_residue_recovery.py` against the refined
  area-weighted batch (`bc_national_batch_area_joined.csv` sha256
  `fd12a1a...`; the cap used the stale `e0a51d5...` file).  Updated the batch
  constants (log 8.936B -> 11.283B m3; residue 722.692M -> 823.763M ODT),
  added a pinned batch-hash and sibling-manifest check, and made the time path
  use the matched-cell zone taper ratio.  The base recovery is held at the
  published 2026-11-17 calibration (B1 0.60, B2 0.583931) so the batch
  refinement lowers the gross taper instead of silently reflating recovery;
  the FFCM-implied B2 fraction (0.723799) is reported as a diagnostic.
  Base 2028+ caps move B1 3.672286 -> 3.605475 PJ, B2 39.286509 -> 32.204471
  PJ, total 42.958795 -> 35.809946 PJ; low/high cases and the `SUPBCW` rollup
  are updated, costs unchanged.  The rebuilt caps equal
  `bc_supply_by_zone.csv` recoverable residue exactly.  Added
  `BC_RESIDUE_RECONCILIATION.md` and cap/chain/manifest tests.  Reran
  `Current Measures` in `/tmp/osecan_zonal` with the new caps: control
  objective 1,371,586.14 M$, zonal 1,371,621.94 M$ (previous 1,371,553.35 /
  1,371,600.56); B2 binds 2030-2070 (previous 2032-2070).  Outputs under
  `data/derived/national/clews/osecan/reconcile/`; the public OSeCAN repo was
  not modified.

- **Fixed the BC residue co-optimisation review findings.**  Harvest sources
  now use the period-specific `residue_recoverable_odt` offers in
  `bc_supply_by_zone.csv` by zone, keeping the Stage A log assignment fixed and
  reporting Stage A-assigned residue separately.  Route provenance is carried
  into every co-opt link; `ffcm_route_fallback_road` links are excluded by
  default and reported as `non_nrn_fallback`, with an explicit
  `allow_fallback_links` sensitivity.  The road graph now keeps the winning
  edge mode/provenance per node pair, rejects same-node fallback ferry snaps,
  and Stage A/Stage B share one road/ferry cost decomposition.  Report shares
  and utilization are zero-safe.  Re-ran the 2028 chain and co-opt; outputs and
  `BC_COOPT_FIX_REPORT.md` are under `data/derived/national/bc_chain/`.

- **Refined the all-BC chain with NRN ferry connectivity and documented species
  aliases.** Added NRN `FERRYSEG` edges (53 connected segments plus one
  documented Comox-Powell River fallback; 1,951.95 km) and a flagged
  `0.03 CAD/m3/km` ferry-cost placeholder.  Added a documented alias table for
  SX, S, YC, H, B, ACT, and PA, recovering 10,845,346 ha and reducing residual
  unmapped area from 19.5% to 0.29%.  Re-ran area weights, 2028 supply, Stage A,
  and Stage B.  Stage A now assigns 47,672,271 m3 (100%) with B1 SAWLOG
  unassigned at zero; 12 previously disconnected island/coastal facilities are
  routable and 11 receive 8,470,715 m3.  Outputs and `BC_REFINEMENT_REPORT.md`
  are under `data/derived/national/bc_chain/`; 119 assignment/assortment tests
  pass.

- **Built the all-BC B1/B2 supply -> Stage A -> Stage B chain.**
  Added `workflows/national/assignments/bc_chain.py` and
  `workflows/national/assignments/tests/test_bc_chain.py`.  The chain scales the
  area-weighted BC assortment batch to the 2021/2028 zonal AAC, assigns
  sawlog/pulp/other/residue through NRN zone-to-facility links, derives sawmill
  residue from Stage A SAW inputs, and reports OSeCAN cap comparisons.  Outputs,
  report, and manifest are under `data/derived/national/bc_chain/`.

- **Added zonal BC woody-residue supply to OSeCAN and ran the zonal vs
  national comparison.** Added `workflows/national/clews/osecan_zonal.py` and
  `workflows/national/clews/tests/test_osecan_zonal.py`.
  - In a disposable `/tmp/osecan_zonal` copy of public `deltae/C2070` commit
    `40d5b43`, added `BCWB1`/`BCWB2` fuels and `SUPBCWB1`/`SUPBCWB2` supply
    technologies, switched `PWRBCWB1`/`PWRBCWB2` to the zone fuels at the
    unchanged 3.72 input ratio, and kept the national `BCW` chain for the other
    eleven zones.  `harmonize` exit 0 and `osecan info` exit 0.
  - Ran three `Current Measures` cases with hydro frozen at 2021 activity and
    CO2 at 95 $/t to 2025 and 200 $/t from 2026: national `SUPBCW` control,
    zonal `SUPBCWB1/B2`, and zonal plus `RNWBIO` at 4 $/GJ.  All solved
    optimal; the control reproduced 1,371,553.35 M$.
  - Zonal BCW dispatches: `PWRBCWB1` 0.987 PJ/yr from 2025 and `PWRBCWB2`
    10.561 PJ/yr by 2050; `SUPBCWB1` binds 2026-2070 and `SUPBCWB2` binds
    2032-2070.  The zonal constraint raises cost by 47.21 M$ and cumulative
    CO2 by 17.669 Mt relative to the national control; the higher generic-BIO
    cost leaves BCW dispatch unchanged.
  - Published `data/derived/national/clews/osecan/zonal/` with
    `zonal_structure.json`, `run_summaries.json`, `dispatch_by_zone.csv`,
    `ZONAL_OSECAN_REPORT.md`, and `manifest.json`.  23 focused tests pass;
    ruff clean.
## 2026-11-17

- **Built the recoverable-residue curve and 2021-2070 time path for OSeCAN
  B1/B2.** Added `workflows/national/clews/bc_residue_recovery.py`,
  `workflows/national/clews/tests/test_bc_residue_recovery.py`, and
  `planning/bc-residue-recovery.md`.
  - Parsed all 467 FFCM BC FMUs: 134,745,540.345 m3 log, 8,488,969.042 ODT
    logging residue, 0.063 ODT/m3, and a uniform 45.454084659 $/ODT supply
    cost.  FFCM has no FMU -> TSA/zone crosswalk; the BC totals are allocated
    to B1/B2 by the documented 2018 AAC zone log share (17.399562% /
    82.600438%) and flagged, not presented as an FMU location.
  - The same-log-basis implied recovery is 1.736815 for B1 (outside
    [0.2, 1.0], so the documented 0.60 fallback is used) and 0.583931 for B2.
    Base cost is 2.456978 $/GJ on a dry ODT basis (18.5 GJ/ODT).
  - Parsed AAC 2011-2028 from `TSA Tenure Apportionment V5.xls`: 41 TSA
    sheets, 37 positive, 2018 total exactly 52,774,801 m3/y.  The 2021-2028
    values are used directly and 2028 is held to 2070 (`aac_2028_hold`).
  - Result: base 50.472521 PJ/yr in 2021 (B1 3.678381; B2 46.794140) and
    42.958795 PJ/yr from 2028, at 2.456978 $/GJ; low 30.193455 PJ/yr at
    3.194071 $/GJ; high 64.700261 PJ/yr at 1.965582 $/GJ.  Against the
    50 PJ/$4 placeholder, the base 2021 cap is 1.009x and the base cost is
    0.614x; against the previous gross 93.170084 PJ, the base is 0.542x.
  - The AGB non-stem sensitivity uses the age-100 (Bark + Foliar + Branch) /
    Above median 0.246837 (range 0.169403-0.366018) and RSYC age-100 AGB;
    it is 3.07x the B1 taper base and 1.17x the B2 taper base.  It is a
    sensitivity, not the base curve.
  - Published `data/derived/national/clews/` with `bc_residue_recovery.csv`,
    `bc_residue_time_path.csv`, `bc_residue_cases_summary.json`, 12 zone and
    6 national parameter files, `BC_RESIDUE_RECOVERY_REPORT.md`,
    `manifest.json`, and `audit/bc_ffcm_fmu_supply.csv`.  14 focused tests
    pass; ruff clean.

- **Built the all-BC woody-residue supply curve for OSeCAN zones B1/B2.**
  Added `workflows/national/clews/bc_residue_supply.py`,
  `workflows/national/clews/tests/test_bc_residue_supply.py`,
  `workflows/national/clews/README.md`, and
  `planning/bc-woody-residue-supply-curve.md`.
  - Defined a FRESH-side provisional crosswalk: B1 = Georgia Depression +
    Southern Coastal Mountains; B2 = the remaining BC ecoprovinces.  Mapped
    each TSA to its THLB-dominant zone and reported seven material split TSAs
    (Bulkley, Cascadia, Fraser, GBR North, Kispiox, Nass, Soo); harvest is
    apportioned across ecoprovinces by THLB area within each TSA.
  - Primary harvest basis is the all-BC 2018 AAC (52,774,801 m3/y = parsed
    44,399,801 m3/y + Prince George 8,375,000 m3/y), chosen because the
    2021-2070 profile needs the sustainable annual cut.  The parsed 36-TSA AAC
    (44,399,801), parsed apportionment (38,726,439), and all-BC apportionment
    (58,424,023, adding five TSAs the generic parser misses) are retained as
    comparison scenarios.
  - Primary residue ratio is the area-weighted national batch, resolved by
    ecoprovince (BC all-species 0.080872 ODT/m3; range 0.035732-0.364484).
    The TSA24 Stage B mill-residue ratio (0.259553 ODT/m3) is reported and
    rejected as a different mass basis.
  - Energy is 18.5 GJ/ODT dry; no moisture credit.  Results: B1 6.162027 PJ/yr
    at 2.994574 $/GJ; B2 87.008058 PJ/yr at 1.706656 $/GJ; national 93.170084
    PJ/yr at 1.791835 $/GJ.  The 50 PJ/$4 placeholder is conservative on both
    quantity and cost; a 60% recovery sensitivity gives 55.902 PJ.
  - Published `data/derived/national/clews_supply/bc_woody_residue/` with
    `bc_zone_crosswalk.csv`, `bc_tsa_zone_crosswalk.csv`,
    `bc_annual_residue.csv`, `SUPBCWB1_*`/`SUPBCWB2_*` activity-limit and
    variable-cost rows, audit/comparison tables, `BC_CLEWS_SUPPLY_REPORT.md`,
    `README.md`, and `manifest.json`.  22 focused tests pass; ruff and mypy
    clean on the new module.

- **Built the all-BC forest/THLB area-weight table and joined it to the
  national batch.** Added
  `workflows/national/assortments/bc_area_weights.py` and
  `workflows/national/assortments/tests/test_bc_area_weights.py`.
  - Read 5,057,731 VRI 2025 R1 polygons passing the documented Crown
    management / vegetated / treed filter, allocated `SPECIES_CD_1..6` by
    normalised `SPECIES_PCT_1..6`, and mapped BC codes through the CASFRI
    crosswalk.  Produced 2,266 `(TSA, ecoprovince, ecoregion, RSYC species)`
    rows covering 56,428,146 ha of forest and 18,653,774 ha of THLB.
  - THLB is the per-polygon label-point sample of `misc.thlb.tif`
    (`area_ha * percent / 100`); 559,917 polygons / 4,953,977 ha have no THLB
    attribution and are kept at zero.  The raster itself totals 20,032,336 ha
    on its 32.6% valid grid.
  - 11,007,317 ha (19.5%) is `UNMAPPED_BC`, dominated by hybrid spruce (`SX`,
    7.74M ha), spruce aggregate (`S`), yellow-cedar (`YC`), hemlock aggregate
    (`H`), and fir aggregate (`B`); unmapped area is reported, not
    redistributed.
  - Joined 429 BC-relevant national batch cells: 192 matched by
    `(ecoprovince, species)`, 237 retained as `no_area` with zero totals
    (never the 1 ha placeholder).  BC area-weighted log volume is 8.94B m3,
    residue 1.97B m3 / 722.7M odt, taper total 10.91B m3; these are standing
    volume proxies, not an annual supply estimate.
  - Published `data/derived/national/assortments/bc_area_weights/` with
    `bc_area_weights.csv`, `bc_area_summary.json`,
    `bc_national_batch_area_joined.csv`, `BC_AREA_REPORT.md`, and
    `manifest.json`.  Runtime 123.8 s; 6 area-weight tests pass.

- **Built and ran the Phase 1 national representative-stand batch.**
  Added `workflows/national/assortments/national_batch.py` and
  `workflows/national/assortments/tests/test_national_batch.py`, plus the
  governing note `planning/national-representative-stand-batch.md`.
  - Planned 1,260 ecoprovince × species cells; 1,205 had a valid distribution,
    height model, TPH target, and taper dispatch.  Completed 1,191 stands.
    The 14 explicit failures are 11 `BETU.ALL` cells whose RSYC volume cannot
    be reached at the donor TPH with a positive diameter multiplier, two
    sampler-truncation failures, and one invalid-log geometry failure.  The 55
    skipped cells are 33 `GENERIC` fits with no defensible taper proxy, 19
    no-fit cells, and 3 cells without a finite plot TPH target.
  - Volume target is RSYC age-100 volume; two cells use the flagged observed
    plot-volume fallback.  TPH is the expansion-weighted mean live plot-visit
    TPH from the cell; borrowed cells use the donor ecozone or national species
    mean.  Every cell uses a **1 ha placeholder** (`placeholder_equal_area`).
  - Built 488 species × height-model buck-yield tables over 2 cm DBH bins
    (2–100 cm) with the BC interior dimension sorts and Kozak taper.  The
    tables cover 1,191 stands and are validated against a 20-tree exact
    bucking sample in every cell: 1,184 pass the taper/residue gate, 7 fail,
    and 224 flag product-total allocation as a diagnostic.  Total taper,
    recovered logs, and residue conserve exactly.
  - Equal-area pilot totals: 144,415.816 m3 recovered logs, 23,704.258 m3
    residue (8,822.230 ODT), 168,120.075 m3 total.  These are not a national
    supply estimate.  Runtime 494.9 s (prep 25.3 s, table build 327.6 s,
    stand synthesis 141.9 s, assembly 0.2 s), inside the 780 s timebox.
  - Published `data/derived/national/assortments/national_batch/` with
    `national_stands.csv`, `national_assortment_matrix.csv`,
    `national_assortment_summary.json`, `national_buck_yield_table.csv`,
    `NATIONAL_BATCH_REPORT.md`, `manifest.json`, 488 table partials, and 1,205
    cell partials.  Added `metadata/national-batch.csv`.
- **Built the Stage B sawmill-residue and bioenergy allocation pilot for the
  TSA24/BC ws4-quota run.** Added
  `workflows/national/assignments/residue.py` (FFCM outfeed/infeed parsing,
  residue supply, recipient demand, and unit conversions) and
  `workflows/national/assignments/stage_b.py` (NRN facility-to-facility
  routing, PuLP allocation, validation, tables, report, and manifest).
  - Parsed 94 ws4-quota SAW facilities (32,076,713 m3 of assigned sawlogs)
    against the FFCM processing lines; all 94 have complete chips,
    sawdust/shavings, hogfuel/bark, and internally-used-woodfuel outfeed
    ratios.  Generated 8,325,597.703 ODT of residue: 5,099,906.709 chips,
    1,748,418.017 sawdust/shavings, 866,729.145 hogfuel/bark, and 610,543.832
    other.  Every ratio and unit conversion is recorded in
    `residue_conversions.csv`; missing ratios are excluded, never assumed.
  - Screened 41 PAP/PEL/BIO recipient candidates to 24 lines with a
    corroborated Mills DB coordinate and a road path (5 PAP, 9 PEL, 10 BIO).
    Recipient capacity is the FFCM line infeed normalised to ODT; product
    prices are FFCM commodity prices (all available, so the run is
    profit-maximising).  Proxy-coordinate recipients and island recipients
    without a road path are excluded and reported.
  - Routed 2,026 source-recipient links on the real NRN BC road graph
    (1,150 real, 782 real from proxy-located sources, 94 explicit
    hub-and-spoke FFCM road fallbacks for a disconnected recipient).  Three
    co-located source-recipient pairs share a road node (0 km) and are flagged.
  - Assigned 6,501,439.981 ODT (78.09%) and left 1,824,157.722 ODT
    unassigned: 1,048,992.210 chips (recipient capacity and missing links),
    140,390.240 sawdust/shavings, 24,231.402 hogfuel/bark (capacity and
    negative net contribution), and 610,543.832 other (no consumer class).
    15 of 24 included recipient facilities are capacity-binding.
  - Bioenergy share is 10.12% of generated residue and 12.96% of assigned
    residue, producing 624,018.634 MWh.  Objective +CAD 759,507,703.72:
    product revenue CAD 1,502,041,517.98, transport CAD 201,593,954.16, and
    processing CAD 540,939,860.09.
  - Published `data/derived/national/assignments/tsa24_pilot/stage_b/`
    (`residue_supply.csv`, `residue_demand.csv`,
    `stage_b_transport_links.csv`, `stage_b_assignment.csv`,
    `stage_b_utilization.csv`, `residue_balance.csv`, `bioenergy_share.csv`,
    `objective_decomposition.csv`, `validation_summary.json`,
    `STAGE_B_REPORT.md`, and `manifest.json`).  Validation passes all nine
    checks, including mass balance, capacity, eligibility, transport
    existence, unit consistency, and objective reconciliation.  Added 13
    Stage B tests; 69 tests pass.
- **Built the BC mill-to-tenure crosswalk and re-ran Stage A with
  apportionment-derived maximum bounds.** Added
  `workflows/national/assignments/tenure_crosswalk.py`, which parses the 2018
  TSA Tenure Apportionment workbook, normalizes holder/company names while
  keeping industry words, applies an explicit major-holder alias table, joins
  facilities to FADM TSA polygons (cached in `bc_facility_tsa.csv`), and accepts
  a match only by exact company, same-TSA alias, or province-wide unique
  holder. Ambiguous holder/TSA combinations never receive a facility ID.
  - Parsed 52 workbook sheets (40 TSA sheets), 146 positive 2018
    apportionment-class rows across 32 TSAs (38,726,439 m3/y), and 152
    positive licence rows across 33 TSAs / 77 holders (18,438,022 m3/y).
    Rejected 130 zero/negative 2018 rows to
    `tsa_apportionment_2018_rejected.csv`.
  - Matched 28 licence rows to 20 facilities (8,134,098 m3/y: 21.0% of
    apportionment-class volume, 44.1% of licence-detail volume).  Method mix:
    13 alias same-TSA, 9 exact same-TSA, 5 exact unique, 1 alias unique.
    Confidence: 10 high, 17 medium, 1 low.  50 rows / 7,376,469 m3/y stayed
    ambiguous and 74 rows / 2,927,455 m3/y had no candidate.  TL-hub proxy
    coordinates are kept for audit but never used to disambiguate a match.
  - Published `facility_tenure_crosswalk.csv`,
    `facility_tenure_crosswalk_candidates.csv`,
    `contracts_bc_apportionment.csv` (20 maximum entitlements; 16 Stage A,
    4 out-of-scope PLY; 4 exceed nameplate), and
    `tenure_crosswalk_summary.json`.  Unmatched facilities keep `min=0`,
    `max=nameplate`, and `contract_source=diagnostic_absent`.
  - Re-ran Stage A with the real NRN links.  Base 1,000 ha is unchanged
    (311,600 m3 assigned, 0 unassigned, +CAD 4.960M, CAD 125.35/m3) because no
    entitlement binds at that scale.  ws4-quota sensitivity: 70,625,268 m3
    assigned / 24,739,071 unassigned (was 77,461,964 / 17,902,375), objective
    -CAD 25,943,496,439.84 (was -CAD 19,233,509,115.39), delivered CAD
    146.83/m3 (was 150.20), utilization 77.5% (was 85.0%), 115 nameplate-binding
    facilities (was 129), and 14 of 16 apportionment contracts binding.  Class
    mix SAW/PAP/PEL/BIO 45.4/33.9/9.7/10.9% versus 50.2/30.9/8.9/10.0%
    previously and FFCM nameplate 49.6/33.8/7.5/9.1%.  The tighter caps add
    6.84M m3 of unassigned SAWLOG; they were not relaxed.
  - Added normalization, alias-family, same-TSA, ambiguous-rejection,
    contract-construction, and loader tests; 65 tests pass.

- **Recovered BC facility coordinates and built the BC Fibre Database
  diagnostic contract table, then re-ran Stage A.** Added
  `workflows/national/assignments/bc_fibre.py`, which parses the 2015 CFS Mills
  DB, joins FFCM raw site names/cities from
  `original_list_BP.xlsx`, and accepts a coordinate only when name, city, or
  coordinate evidence corroborates the code.  The eight legacy exact-code
  matches are collisions and are rejected in
  `bc_facility_match_conflicts.csv`.  Coverage improved from 8 Mills DB / 126
  TL-hub proxy / 45 missing to 98 / 65 / 16 across all 179 BC facilities
  (Stage A scope: 8/113/41 -> 88/58/15).  Method counts: 47 company+city, 45
  mill-name, 5 coordinate-corroborated, 1 coordinate-named, 81 unmatched
  (5 of those have no FFCM registry row).
  - Parsed `Sawmill Fibre Allocation Input V3.xls` (596 dimensionless residue
    shares across Chips, SawShav, Hog, Other Biomass) and
    `TSA Tenure Apportionment V5.xls` (36 TSA sheets; 146 positive 2018
    apportionment-class rows totalling 38,726,439 m3/y; licence-level detail in
    `tsa_tenure_apportionment_long.csv`).  The workbooks have no facility-level
    volume: `contracts_bc_diagnostic.csv` keeps TSA volumes without facility IDs
    and residue shares without volumes, and Stage A keeps
    `contract_source=diagnostic_absent` on all 161 facilities.
  - Rebuilt the NRN road links from the recovered coordinates: 156/163
    facilities snapped, 134 real paths, 196 grade links.  Stage A now uses real
    links for 118 facilities (196 links) and flagged FFCM fallback for 11 (14
    links); 65 facilities moved fallback -> real, while 10 moved real ->
    fallback and 5 moved real -> missing because the legacy coordinate was a
    code collision.  The TSA24 anchor also moved from `BC-SAW-488` (actually
    FFCM Canfor Houston) to `BC-SAW-506` (Canfor Prince George) at the
    documented 53.99, -122.69 proxy.  Base 1,000 ha: 311,600 m3 assigned, 0
    unassigned, objective +CAD 4.960M, delivered CAD 125.35/m3 (transport CAD
    0.65/m3).  ws4-quota sensitivity: 77.46M m3 assigned / 17.90M unassigned,
    objective -CAD 19.234B, delivered CAD 150.21/m3.  Class mix SAW/PAP/PEL/BIO
    50.2/30.9/8.9/10.0% versus 49.8/31.1/8.6/10.5% previously and FFCM
    nameplate 49.6/33.8/7.5/9.1%.  Added matching and contract-evidence tests;
    43 tests pass.

- **Built the real NRN BC road-network transport pilot and re-ran Stage A.**
  Added `workflows/national/assignments/build_road_network.py`, which reads the
  archived NRN BC GeoPackage, filters haulable road classes, projects to BC
  Albers (EPSG:3005), snaps endpoints to a 1 m grid, assembles a 203,511-node /
  242,059-edge undirected graph in 11.5 s (peak 579 MB), snaps facilities to the
  nearest node within 5 km, and writes `transport_links_bc_real.csv`,
  `snap_diagnostics.csv`, `road_network_summary.json`, `NETWORK_REPORT.md`, and
  `distance_comparison.png`. 134 facilities carry coordinates: 79 snapped, 55
  `too_far`, 45 `missing_coord`; 77 facilities have a real path (BC-SAW-383 is
  on a separate Vancouver Island component). Stage A now uses real links for 67
  in-scope facilities and flagged FFCM TL fallback for 67; 26 + the anchor
  remain unlinked. The 1,000 ha base is unchanged (311,600 m3 assigned,
  objective -CAD 1.624M, all three assigned facilities are fallback), while the
  ws4-quota sensitivity moves to 79.48M m3 assigned / 15.89M unassigned
  (objective -CAD 18.449B) from 77.25M / 18.11M (-CAD 21.346B) on the previous
  TL-graph run. Added graph/snap/cost tests; 34 tests pass.

- **Upgraded the Stage A TSA24/BC facility and transport inputs and re-ran the
  pilot.** Added `workflows/national/assignments/units.py` (declared
  `m3_green`/`odt`/`bdmt`/`admt`/`mbf`/`kwh`/`mwh`/`gj` conversions with
  fail-closed ambiguity handling), `facilities.py` (one row per BC facility,
  Mills DB -> CFS suppliers.dbf -> FFCM TL/water hub anchor -> missing
  coordinate precedence, unit-normalized nameplate), and `transport.py` (FFCM
  TL-graph shortest paths, road/rail/combination modes, line-haul and transload
  costs, path confidence). Published `facilities_bc.csv` and
  `transport_links_bc.csv` under `data/derived/national/assignments/tsa24_pilot/`.
  - **Facilities:** 179 BC rows; 161 Stage A SAW/PAP/PEL/BIO facilities.
    Coordinate coverage all BC: 8 `mills_db`, 0 `suppliers_dbf`, 126
    `tl_anchor_proxy`, 45 `missing`; Stage A scope: 7 / 0 / 113 / 41. No
    Euclidean guesses; 8 TL/water hub proxies documented. No zero/blank
    nameplate facility remained.
  - **Transport:** TSA24 supply anchor is the Mills-DB Prince George sawmill
    proxy `BC-SAW-488` because no TSA24 FMU exists in the FFCM graph. 210
    grade-specific links across 129 facilities: 61 `direct_route`, 68
    `graph_shortest_path`; 31 facilities have no TL route and the anchor mill is
    excluded from a self-haul, so 32 are `missing`. Modes: 105 road, 24
    combination. Median graph distance 920.6 km versus 261.2 km under the
    previous 150 km diagnostic (+690.7 km median); SAWLOG median cost CAD
    61.39/m3 versus 14.23, residue CAD 31.63/m3 versus 13.70. All links record
    `capacity=None` and `capacity_source=absent`.
  - **Units:** `bdmt/y` capacity now converts at the declared 0.45 ODT/m3
    density; `admt/y` needs a declared air-dry moisture; `mbf/y` needs a
    declared recovery factor; energy units never convert to volume. All 268 BC
    in-scope processing lines passed the unit screen.
  - **Base pilot (1,000 ha):** 311,600 m3 assigned, 0 unassigned, objective
    -CAD 1.624M, delivered cost CAD 146.48/m3 (transport CAD 21.78/m3), net
    contribution -CAD 5.21/m3. Class mix is unchanged from the previous pilot
    (SAW 70.3%, PAP 7.0%, PEL 22.7%, BIO 0%). The unassigned penalty keeps the
    SAWLOG stream assigned even though its diagnostic margin is negative.
  - **ws4-quota sensitivity (306,047.3 ha/period):** 77.25M m3 assigned, 18.11M
    m3 unassigned (RESIDUE 8.72M, SAWLOG 9.39M, all capacity-exhausted),
    objective -CAD 21.35B, 129 facilities binding. Class mix: SAW 50.1%, PAP
    31.0%, PEL 8.9%, BIO 10.0%.
  - **Contracts/capacity:** all 161 contracts remain `min=0`,
    `max=nameplate`, `gate=0`, now with `contract_source=diagnostic_absent`;
    no real contract or route capacity data exists.
  - Added tests for units, facility coverage, and transport paths under
    `workflows/national/assignments/tests/`; `pytest -q tests/test_assignment.py
    workflows/national/assignments/tests` passes 27 tests. No MKRF input or
    output is used; assortment sorts remain dimension-only.

## 2026-11-16

- **Built the Stage A facility-assignment pilot and ran TSA24/BC.** Added
  `workflows/national/assignments/` with a typed supply/facility/transport/
  contract contract, a PuLP transportation LP, a fail-closed validator, a
  TSA24 fixture builder, a pilot driver, and nine synthetic LP tests. The
  fixture keeps BC SAW/PAP/PEL/BIO lines, normalizes m3/y and odt/y capacity,
  rejects bdmt/y capacity lines, converts processing cost and product revenue
  through same-line outfeed ratios, and uses a documented 150 km diagnostic
  TSA24 access leg plus the minimum FFCM facility-to-TL road distance. The
  1,000 ha base run is diagnostic: 311,600 m3 supply, all assigned, objective
  +CAD 2.57M, no capacity binding. The optional ws4-quota sensitivity
  (306,047.3 ha/period) assigns 78.8M m3, leaves 16.5M m3 unassigned with
  capacity-exhausted reasons, and binds 130 facilities; it is a period-scale
  diagnostic, not an annual forecast. Validation passes all 14 checks, and
  `tests/test_assignment.py` covers conservation, capacity binding, grade
  eligibility, contract min/max, unassigned penalty, moisture, unit rejection,
  and objective reconciliation. Published under
  `data/derived/national/assignments/tsa24_pilot/`. No MKRF input or output is
  used; assortment sorts remain dimension-only.

- **Built and ran the first national hierarchical DBH/height fit.** Added
  `workflows/national/assortments/national_fit.py`, a resumable 8-worker
  workflow that treats the coverage audit as the sampling frame, fits local
  DBH distributions only for `direct_fit`/`pooled_fit` cells, and resolves
  `no_data` cells through the nested parent chain (`pooled_parent`) or the
  national species fit (`species_national`). Borrowed shapes are never labelled
  local; direct/pooled failures are reported as `no_fit`. Each cell records the
  selected distribution, parameters, spike weight, support, AIC/AICc/BIC/KS,
  DBH limit, evidence tier and sources, plus a height model
  (`H = 1.3 + exp(a) * DBH^b`) and the publishable RSYC volume/AGB curve at age
  100 as a scale prior. Added an optional candidate-family filter to
  `distributions.py` so this pass uses the specified single Weibull/gamma,
  `mix_weibull_2`, `mix_weibull_gamma`, and constrained-spike candidates
  (legacy two-gamma, generalized beta, three-component Weibull, and
  unconstrained spikes remain available to other callers). Ecoprovince run:
  1,260 target cells in 321.6 s — 319 direct / 29 pooled / 132 parent /
  761 species-national / 19 no_fit, with 0 timebox-pending. Ecoregion run
  (resumed 560 coarser cells): 4,830 target cells in 525.2 s — 757 direct /
  154 pooled / 1,142 parent / 2,705 species-national / 72 no_fit, with
  0 timebox-pending. Validation: 1,252 support-level direct fits (median KS
  0.040, p90 0.138, 67 flagged KS > 0.20), 193 support-level pooled fits
  (110 flagged `low_support`), 0 borrowed rows labelled local, 0 no_data cells
  without an RSYC prior, and 1,337 local / 5,208 borrowed height models. The
  98 deterministic local failures are retained in `remaining_cells.csv` with
  `resumable=false`; they are not timebox work. Published
  `data/derived/national/assortments/national_fit/` (distribution and height
  CSVs, summary JSON, report, evidence heatmap, remaining-cell list, 1,543 cell
  partials, manifest) and `metadata/national-fit.csv`.

- **Built the national plot-to-RSYC-stratum coverage audit.** Added
  `workflows/national/assortments/national_coverage.py`, a reproducible
  fail-closed audit that spatially joins the harmonized national plot extract
  to the RSYC ecodistrict hierarchy, maps source species codes to the 32 RSYC
  scientific species plus its `coniferous`/`broadleaf`/`generic` model groups,
  and classifies every stratum × species cell as `direct_fit` (n_trees >= 100
  and n_plots >= 5), `pooled_fit` (not direct and 30 <= n_trees < 100 or
  2 <= n_plots < 5), or `no_data`. Results: 67,477 of 72,975 sites (92.5%)
  mapped to 301 of 672 ecodistricts; 3,404 sites missing coordinates, 1,027
  `-1/-1` sentinel sites, and 1,067 valid-coordinate sites outside the RSYC
  forested ecozones reported rather than dropped. At ecodistrict level the
  audit classifies 2,001 direct / 768 pooled / 20,751 no_data cells
  (2,001 / 768 / 7,766 in data-bearing districts); ecoregion 765 / 218 /
  3,847; ecoprovince 321 / 46 / 893; ecozone 142 / 16 / 262; national rollup
  35 / 0 / 0. The crosswalk resolves 355 observed source codes: 113 exact
  species, 2 documented aliases, 202 functional-group fallbacks, 38 generic,
  and 0 unmapped; 240 codes (376,636 live trees) do not resolve to an RSYC
  scientific species. The report identifies 371 plotless ecodistricts, two
  plotless ecozones (Taiga Cordillera, Taiga Shield West), and the absent
  AB/ON/NS/NU jurisdictions. No distribution was fitted. Published
  `data/derived/national/assortments/national_coverage/` (`coverage.csv`,
  `coverage_summary.json`, `species_crosswalk_national.csv`,
  `COVERAGE_REPORT.md`, `coverage_heatmap.png`, `manifest.json`) and
  `metadata/national-coverage.csv`. Runtime 454.5 s.

- **Added dual volume+TPH constraint scaling to synthetic tree lists and
  re-ran the TSA24 target AU.** `SynthesisTarget.target_tph` fixes expansion
  factors at the target TPH (`phf_i = target_tph * w_i / sum(w)`) and a
  bracketed `scipy.optimize.brentq` search finds the positive diameter
  multiplier that keeps the taper total at the target volume; height is
  recomputed from the scaled DBH, never linearly scaled.  The documented
  bracket is `[0.10, 10]`, with one `[0.01, 25]` retry before a loud failure;
  `diameter_scale_factor`, bracket, iterations, and residual are carried in the
  synthesis manifest and validation summary.  With `target_tph` absent the
  legacy volume-only expansion-factor scale is unchanged.  TSA24 (`SBS_SX`, H,
  age 100) now matches **1,463.5502 TPH** and **311.6 m3** exactly; the diameter
  scale is **0.929782671** (16 root iterations), QMD falls from 18.84 to
  **17.52 cm**, and basal area rises from 33.17 to **35.28 m2/ha**.  Thinner
  stems move volume from sawlogs to residue: sawlog 228.72 -> 219.06, other
  24.11 -> 21.07, pulpwood 0.33 -> 0.60, recovered 253.16 -> 240.74, residue
  58.44 -> 70.86 m3; 385 logs and exact conservation (240.735518 + 70.864482 =
  311.600000 m3).  Added tests for dual matching, the unchanged volume-only
  path, no-sign-change failure, species weights/per-species expansion factors,
  and post-scaling conservation; updated `synthetic_trees.csv`,
  `assortment_matrix.csv`, `residue_ledger.csv`, `validation_summary.json`,
  `VALIDATION_REPORT.md`, `manifest.json`, `metadata/assortment-pilots.csv`,
  and the synthetic/assortment plots.

- **Added constrained finite-mean spike/zero-inflated first-bin mixtures to the
  RSYC DBH fits and re-ran TSA24.** `spike_weibull` / `spike_gamma` add a point
  mass at the plot DBH limit plus one Weibull/gamma tail left-truncated at the
  first bin upper edge.  The disjoint-support EM sets the spike weight to the
  first-bin share, counts it as one AIC parameter, rejects weights outside
  `(0.001, 0.95)`, and samples the spike uniformly inside the first bin so every
  stem stays above the plot limit.  `spike_weibull_constrained` /
  `spike_gamma_constrained` add a bounded grouped-MLE finite-mean tail with
  shape >= 1 and scale >= 0.1 cm; a tail at any declared bound is reported as
  `boundary_reject` and is never selected.  The unconstrained variants remain
  audit-only because their untruncated tail mean can be infinite.  Spike
  families are gated on first-bin share > 20% or best simple KS > 0.15, and
  selection keeps the two-AIC parsimony rule.  TSA24 re-fit (68 general + 7 AU):
  spike fits attempted on 29 gated strata (116 candidates, 58 constrained); 28
  constrained boundary rejects; 8 constrained spikes selected and no
  unconstrained spike selected.  Both CW high-KS strata land on the exponential
  shape bound (`a = 1` / `p = 1`), are `boundary_reject`, and keep the legacy
  two-gamma selection (AIC -98,914 / -29,981; KS 0.221 / 0.217).  Five fallbacks
  are more than 2 AIC worse than the previous unconstrained spike selection:
  CW ecozone +795.2, Nazko Upland BL +382.6, CW ecoprovince +271.7, Hart Ranges
  BL +85.0, and Upper Fraser Trench SW +20.4.  The AU (`SBS_SX`, H, age 100)
  changes only `BL` to `spike_weibull_constrained`.  The run also uses the
  `volume_and_tph` synthesis mode: TPH 1,463.55 matches the BTC target, QMD is
  17.52 cm, basal area 35.28 m2/ha, and the 311.6 m3 taper target is still met
  exactly (recovered 240.74 + residue 70.86 m3; sawlog 219.06 m3).  Against the
  volume-only constrained-spike run (TPH 1,189.39, QMD 18.84 cm, logs 253.16,
  residue 58.44 m3), the dual constraint raises TPH by 274.2 and residue by
  12.4 m3 and lowers sawlog by 9.7 m3, with zero volume error in both runs.
  Added constrained-bound, boundary-rejection,
  first-bin-weight, truncated-sampling, and finite-mean recovery tests; updated
  `distribution_fits.csv`, `dbh_mixture_comparison.csv`,
  `validation_summary.json`, `manifest.json`, `VALIDATION_REPORT.md`, the
  assortment README, and the working-tree `--working` plot generator.

## 2026-11-15

- **Added multi-component Weibull/mixed mixtures to the RSYC-stratified DBH
  fits and re-ran TSA24.** New `mix_weibull_2`, `mix_weibull_gamma`, and
  optional `mix_weibull_3` families use a left-truncated EM that delegates each
  component M-step to `fit_censored_inventory` (Weibull) or the documented
  gamma moment update, canonicalises component order after every update, uses
  two deterministic starts, rejects weights below `1e-4`/non-finite
  parameters/collapsed components, and records convergence diagnostics.  The
  legacy two-gamma mixture remains the fallback (with a ten-unit AIC penalty
  when non-converged); new Weibull families are selected only when converged.
  Mixture sampling carries component names and respects the DBH limit.  TSA24
  re-fit: 45 of 75 DBH targets switched to a new Weibull mixture, 42 improved
  by >2 AIC, one was worse by >2 AIC (`SB` AU, +6.7 AIC); high-KS selections
  remain the two `CW` Montane Cordillera strata, where the new mixtures are
  worse than the single Weibull; `AC` Montane Cordillera improved from KS
  0.184 to 0.040 and `DG` Fraser Basin from 0.156 to 0.065.  The target AU
  (`SBS_SX`, H, age 100) switched six of seven species to Weibull mixtures;
  the volume target and conservation remain exact (311.6 m3; logs 252.58 +
  residue 59.02), TPH rises from 1,062 to 1,225 and QMD falls from 19.57 to
  18.72 cm.  Added `dbh_mixture_comparison.csv`, new distribution_fits.csv
  fields, mixture tests, and updated the assortment README/report/manifest.
  Tests: 13 assortment + 15 bucking = 28 passed.

- **Added the national assortment/stand-to-tree disaggregation prototype and
  TSA24 demonstration.** New `workflows/national/assortments/` package fits
  RSYC-stratified DBH distributions (`fit_censored_inventory` Weibull/gamma,
  grouped generalized beta, two-component gamma mixture) with
  ecodistrict -> ecoregion -> ecoprovince -> ecozone -> TSA24-species fallback;
  fits hierarchical height-diameter models with
  `fit_height_diameter_models`; synthesizes a volume-constrained tree list;
  bucks it with the existing BC interior rules and Kozak taper; and aggregates
  a species x product/sort x top-diameter/length matrix with a residue/AGB
  ledger and a facility feedstock contract. The documented shape-vs-scale
  contract is explicit: the distribution sets shape, the target volume sets
  scale. TSA24 target is BTC AU `23000` (`SBS_SX`, site class H) at age 100 in
  Nechako Lowland, 311.6 m3/ha: 600 trees, 1,062.4 TPH, 31.96 m2/ha BA, QMD
  19.57 cm; recovered logs 259.96 m3 (83.4%), residue 51.64 m3 (16.6%),
  taper total 311.60 m3; DBH quantile MAE max 2.15 cm; volume conservation
  exact; all five checks pass. General all-age fits: 68 strata (48 direct, 20
  pooled), selected KS median 0.050, max 0.221, 3 high-KS; generalized beta is
  retained as a diagnostic candidate but excluded from synthesis because it
  lacks a documented inverse-CDF sampler. Added
  `metadata/assortment-pilots.csv` and artifacts under
  `data/derived/national/assortments/tsa24_prototype/`. Tests: 8 assortment +
  15 bucking = 23 passed; `compileall` clean.

- **Corrected the TSA24 residue validation with the documented BTC volume and
  `biomass-live` surfaces.** Ran `femic tipsy run-btc` with the `biomass-live`
  and `carbon` banks to `04_output-tsa24_biomass.csv` (16 AUs × 36 ages, 973
  columns, ODT/ha), added `tsa24_biomass_curves.py` /
  `compile_tsa24_biomass_curves.py`, and compiled a 576-row
  `biomass_au_curves.csv` with explicit additivity checks. Added
  `validate_tsa24_btc.py`: the BTC `volume` benchmark matches 14 of 20 plots
  (12 positive-volume comparisons, 2 zero-volume age joins, 6 no-AU), with
  observed mean 231.27 vs BTC 229.21 m³/ha, MAE 122.72, RMSE 148.27, relative
  bias +0.9%; pilot bucked mean 201.09 m³/ha, bias -28.12, MAE 126.86, RMSE
  151.08, relative bias -12.3%. The harvest-slash ledger uses
  `AGB - merchantable log biomass` on 8 volume-consistent plots: mean AGB
  200.92 ODT/ha, log biomass 88.27 ODT/ha, harvest slash 112.65 ODT/ha, taper
  residue 21.01 ODT/ha (ratio 5.36); 60% roadside recovery, 45%/30% moisture,
  0.90 chip yield. Added species basic-density defaults
  (`rules/bc_basic_density.csv`, FVS-BC NBEL/FIA) and removed the mill-residue
  ratio comparison from the grade benchmark; grade shares are explicitly
  **not validated** (dimension-only pilot; D/F zero in TSA24). New artifacts:
  `btc_volume_benchmark.csv`, `harvest_residue_ledger.csv`,
  `harvest_residue_summary.json`, `HARVEST_RESIDUE.md`,
  `biomass_curves_manifest.json`. Tests: 15 passed; `compileall` clean.

- **Reran the TSA24 grade/residue benchmark from BTC `/TSR` output and
  superseded the nominal-site-index `.taf` table.** Installed `wine` and
  `xvfb` with non-interactive `sudo` and added Wine Mono, then ran the
  documented FEMIC path: `femic tipsy run-btc` with `log-grades` and
  `residual-fibre` banks, followed by `femic tsa btc-post-tipsy`. The BTC run
  exited 0, wrote 16 rows × 685 columns to `04_output-tsa24.csv`, and produced
  an empty error CSV (header only). The refreshed `tipsy_curves_tsa24.csv`
  has 576 AU-age rows with `Logs_Grade_D/F/H/I/J/U/X/Y` and
  `Residual_Chips/Sawdust/Shavings/Trim/Bark`. `D` and `F` are zero for every
  AU; `H/I/J/U/X/Y` and all five residual components are populated. Added
  `workflows/national/bucking/tsa24_grade_curves_btc.py` and pointed
  `compile_tsa24_grade_curves.py` at it; no nominal site index, species
  surrogate, or grade-share rescale is applied. The corrected AU join uses
  the FEMIC AU crosswalk (BEC + leading species + FEMIC site-index class),
  including combined-species strata such as `SBS_SX+AT`, and reports 14
  AU-curve / 3 species-curve / 3 no-match pilot plots. TIPSY grade shares are
  H 2.6%, I 0.2%, J 58.0%, U 29.9%, X 6.9%, Y 2.4%, D/F 0%; grade-group proxy
  high-grade 2.8%, sawlog-group 60.8%, low-grade 39.2%. BTC residual fibre sums
  to 768.55 ODT/ha against 50.83 pilot ODT/ha (18.45x, n=14); per m³ the ratio
  is 3.47x. The industrial-sort comparison is marked unavailable because the
  industrial-logs bank was not requested; the old nominal-SI industrial table
  is replaced by a header-only file with a manifest supersede note. Hashes:
  `04_output` `0b7d020b…d69f9`, `tipsy_curves` `ccb7bb0e…540a`,
  `managed_au_curves` (grade table) `6fe02e12…2791c` in the data manifest.
  Data commit `0d15a4b`; this parent entry is the accompanying code/documentation
  commit.

- **Compiled TSA24 grade/residue curves from TIPSY `.taf` tables and validated
  the bucking pilot against them (superseded later the same day by the BTC
  `/TSR` entry above).** BTC remained unavailable on this host:
  the local `TIPSYbtc.exe` is a shell wrapper around
  `xvfb-run -a wine TIPSYbtc_real.exe`, and neither `xvfb-run` nor `wine` is
  installed; a bounded `femic tipsy run-btc` probe exited 127. The usable path
  was `fresh-tipsy`'s 151-field `.taf` parser. Added
  `workflows/national/bucking/tsa24_grade_curves.py`,
  `compile_tsa24_grade_curves.py`, and `validate_tsa24_grades.py`. The compile
  covers all 16 TSA24 managed AUs (576 AU-age rows) using `sw 0530P00` (SW
  SI 20; SE/BL surrogate), `pli0530P00` (PLI SI 23), and `fdi0535P00` (FDI
  SI 25), selecting the untreated run block closest to each AU's planted
  density. Grade volumes are share-preserving rescales to FEMIC managed
  volume; residual fibre is TIPSY/SYLVER mill residue, not harvest slash.
  `validate_tsa24.py` now reports an 11 AU-curve / 7 species-curve / 2
  no-match join. Exact industrial-sort TVD is 0.487 aggregate (0.670 mean,
  overlap 0.330); diameter and length marginal TVDs are 0.232 and 0.234.
  TIPSY grade shares are H 5.6%, I 0.3%, J 59.8%, U 27.8%, X 3.9%, Y 2.5%,
  D/F 0%; the pilot sawlog product share is 96.8% on comparable plots, a
  proxy gap because the pilot is dimension-only. TIPSY residual fibre sums to
  516.2 ODT/ha against 43.5 pilot ODT/ha (13.4x); per m³ the ratio is 2.9x.
  No value comparison: no same-basis interior grade price vector. Outputs:
  `data/derived/national/bucking/tsa24_grade_curves/` and the pilot report,
  summary, `grade_benchmark.csv`, and `TSA24_GRADE_CURVES.md`. Tests:
  `tests/test_bucking.py` (10 passed); `compileall` clean.

- **Added national bucking Phase 0 contracts and the bounded TSA24 pilot.**
  New `workflows/national/bucking/` package: `schema.py` (`TreeRecord`,
  `BuckedLog`, `ResidueLedger`, `GradeRule`, `GradeRuleSet`), `taper.py`
  (`TaperModel` protocol, `NemoraKozakTaper`, registry keyed by jurisdiction /
  species / BEC zone with explicit unsupported failures), `bucking.py`
  (`buck_stem_sorted` wrapper, `BuckedLog` + `ResidueLedger`, batch API),
  `tree_lists.py` (FAIB PSP adapter with documented column mapping and
  stratified sample selection), `rules/bc_interior.yaml` (TIPSY 4.5 interior
  dimension sorts; geometry-only, not official grade), `validate_tsa24.py`,
  and `README.md`. The pilot selected 20 plots / 300 live trees across SBS
  (210 trees), ESSF (45), ICH (30), and SBPS (15) and the dominant species
  (SW 91, BL 67, PL 42, AT 23, EP 23, SE 23, HW 12, FD 11, CW 5, AC 3).
  Bucking produced 134 logs, 47.864 m³ recovered, 10.289 m³ residue (17.7% of
  taper), and 4.630 ODT at the 0.45 ODT/m³ default density. Conservation
  passes at abs 1e-7 m³ + rel 1e-5; the reference bucker's internal balance
  passes at abs 1e-6 m³ + rel 1e-4. Paired sampled-tree merchantable volume is
  875.73 m³/ha observed vs 760.53 m³/ha bucked (relative bias −13.2%, MAE 5.76
  m³/ha, median ratio 0.832). VDYP7 matched 15/20 plots (observed-all relative
  bias −34.7%); TIPSY matched 11/20 (observed-all −20.8%) and the TSA24
  instance has no grade/residue/value columns; RSYC matched 13/20
  (observed-all +20.0%). No official grade is assigned; density, moisture, and
  chip yield are flagged assumptions. Added `metadata/bucking-pilots.csv`.
  Outputs: `data/derived/national/bucking/tsa24_pilot/`. Tests:
  `tests/test_bucking.py` (10 passed); `tests/conftest.py` makes the repository
  root importable under plain `pytest`.

- **Acquired RSYC national yield-curve artifacts and registered national
  bucking tool references.** Downloaded the RSYC `v20260923` model catalogue
  (`RSYC_models.zip`, 1,468,706 bytes, sha256 `86da5737…24940`), 150 km tile
  grid (`RSYC_tiles.gpkg`, 278,528 bytes, `f61e0ec0…7308b`), and ecological
  boundary v2 (`RSYC_ecostrat.gpkg`, 15,421,440 bytes, `e425818f…d87a4`) into
  `data/raw/national/rsyc/`. All three hashes match the upstream release
  manifests; ZIP and GeoPackage integrity checks pass; the 385 tile IDs join
  exactly to the 385 tile models. The catalogue is 27,208 × 42: 13,646 AGB +
  13,562 volume curves; 385 tiles, 12 ecozones, 36 ecoprovinces, 138
  ecoregions, 672 ecodistricts; 32 species codes + 3 model groups; catalogue
  age bounds 1–600 with 1–150 documented as the operational range. Recorded
  `ACQUISITION.md`, `PROVENANCE.csv`, and `CONTENTS.md`, including the
  published median validation ranges (R² 0.57–0.80, RMSE 31.3–53.3%, bias
  −31.4 to +9.3%) and the ecodistrict-438 `Betsiamiles`/`Betsiamites` spelling
  caveat. Added metadata-only `data/raw/national/bucking/REFERENCES.md`
  covering BuckR, FSvolLib, biomasscan, CFSForestTools, and the FVS Canadian
  variants (citation, licence, input/output contract, architecture role); no
  upstream code was cloned or vendored. Registered RSYC in
  `metadata/national-plot-data-inventory.csv` and
  `metadata/required-datasets.yaml`. Published the three annex objects to
  `arbutus-s3`; `git annex find --not --in arbutus-s3` is 0 repo-wide. Data
  commit `a77fdbc`; parent commit `011ac6f`.

- **Added the WS4 TSA instance factory and the first TSA24 pilot instance.**
  `workflows/ws4_instances/` now carries the standard (`README.md`), instance
  templates, `make_instance.py`, and the area-control runner
  (`area_control.py`). The runner validates the explicit AU/volume/treatment
  contract against the compiled tables, builds the area-weighted managed MAI
  curve, derives `R`, computes `Q = A*P/R`, and writes an oldest-first
  `schedule.csv`, per-AU/period `diagnostics.csv`, and `summary.json`. Two
  readings are explicit: `quota_scope` (`global` default, matching the
  documented TSA24/TSA29 reference; `per_au` for AU caps) and `eligibility`
  (`operable` default; `earliest_only` for a strict first-window rule). The
  TSA24 pilot at `data/derived/ws4/tsa24/` (data commit `f915fa1`) has
  `A = 3,060,473.1 ha`, `R = 100`, `Q = 306,047.3 ha/period`,
  `MAI(R) = 2.183 m3/ha/yr`, 205,959 schedule rows, and a 100-year WS4
  simulation. Period 1 harvest is 71.68M m3 (reference ~71.7M); the 10-period
  total is 814.04M m3, with period 10 at 69.94M m3 just below the 70M
  diagnostic floor. The schedule matches the reference first-entry area in
  every period; the remaining volume difference is the reference's multi-entry
  chains and later in-period offsets. Added
  `metadata/ws4-instances.csv`, the instance manifest, and a planning note.

- **Ran the first measured FVS-BC baseline on the BC FAIB PSP data.**
  Created the repository-local `.venv-fvsca` environment with
  `fresh-fvsbc` 0.21.4 (editable read-only checkout at `f5dce34`) and
  `fresh-fvsbc-pyfvs` 0.4.1 / PyFVS `e95172b` / FVS source `ef5fa847`, then
  ran the reference `run_baseline_backtest.py` on the default BEC-stratified
  sample: **139 intervals across 139 BEC variants, 0 skipped**, in 80.1 s wall
  (452,880 KB peak RSS). Initial BA bias -0.689 / MAE 0.836 m2/ha; end BA bias
  -4.168 / MAE 8.648; end TPH bias -391.85 / MAE 781.73; end QMD +0.901 /
  MAE 2.478; top height -4.820 / MAE 4.958; volume -53.890 / MAE 84.242.
  Envelope flags: 1 above p99 (`SBSwk1`) and 5 above max (`IDFxx2`,
  `SBPSxc`, `SBSmc3`, `SBSun`, `SBSwk3`). The run reproduces the reference
  D6-corrected all-zone baseline exactly (per-BEC bias/MAE maximum absolute
  difference `6.9e-13`) and the D5 end-BA numbers under D5's exclusion filter
  (-5.259 / 8.445, n=130); the SBPS `457,348 m2/ha` explosion is absent on the
  0.4.1 `REGENT`-fixed build. Added
  `workflows/national/fvsca/BC_BASELINE_REPORT.md` and the aggregate tables,
  metrics, probe aggregates, and a hashed manifest under
  `data/derived/fvsca_calibration/bc_baseline/` (data commit `0d577cd`, pushed
  to `origin/main`; no new annex objects, `git annex find --not --in
  arbutus-s3` = 0). Optional IDFdk probes: the four-candidate D7.3 subset
  reproduces the documented test-fold rows exactly; the D7.4 `--bundle` path
  fails on a `BAMAX` field-format mismatch (`53` vs `53.0`), and the documented
  `--ingrowth` path reproduces the D9.24 corrected percentages (test BA -5.6%,
  TPH +8.6%; train TPH +37.4%), not the stale D7.4 TPH table. Raw inputs
  unchanged; per-interval tables and FVS run directories stayed in `/tmp`
  because they carry site identifiers. Also ignored `.venv-*/` and the
  generated `pyfvs.log`.

- **Added the `fresh-fvsca` BC prototype, parity report, and consumer dataset.**
  `workflows/national/fvsca/` now contains the multi-variant contract
  (`VariantProfile`: BC implemented; ON and ACD stubs; AB, SK, MB, YT, NT
  explicitly unrepresented and needing non-FVS backends), the `PlotSource`
  protocol with `HarmonizedV0Source`, the BC consumer adapter, a build CLI, a
  parity harness against the read-only `fresh_fvsbc.calibration` builder, and
  seven focused tests. The BC dataset is
  `data/derived/fvsca_calibration/bc_faib_fvsbc_schema/` (data commit
  `097e5e7`): 7,341 source sites (7,337 with live visits), 24,962 plot-visit
  rows, 17,151 intervals, 1,814,527 tree-survival rows, 45 observed source
  species (13 direct JSP, 7 donor aliases, 25 unmapped), and 1,522 multi-plot
  visit rows with null volume and an explicit `volume_basis`. Parity against
  `fresh-fvsbc` 0.21.4 is exact for visit/interval/tree-survival rows, sites,
  plots, interval years, TPH, and post-filter tree rows; the report explains
  the one-endpoint dead-DBH difference, donor species, BEC handling, TSA
  enrichment, and multi-plot volume. Fixed four adapter/profile bugs exposed by
  tests: an interval-start `year` merge collision, a missing `TSA_DESC` column
  in tree survival, duplicate visit identifier columns, and a BEC zone parser
  that swallowed lower-case subzones. Output hashes are recorded in the dataset
  manifest; the gzip tree-survival table is published to `arbutus-s3`. Raw
  inputs unchanged.

- **FVSCA calibration v0 corrected and rebuilt after harmonization review.**
  The 2026-11-14 v0 (`0654864`, `e22dc2f`) is **invalid**: QC PEP
  `plot_area_ha` used `10000 / tige_ha`, so a 25 stems/ha plot was stored as
  400.0 "ha" instead of 0.04 ha (10,000x error), and MAGPlot
  `_visit_order` was assigned per site rather than per `(site_id, plot_id)`,
  discarding valid intervals (especially WFS nested plots). The corrected
  build also fixes float status codes (`10.0`/`0.0`), retains dead endpoints
  with null DBH, requires a start DBH, adds interval `visit_id0`/`visit_id1`,
  makes reconciliation use exact `explained_drops` counts, makes a missing
  manifest and empty required frames hard failures, validates output
  hashes/counts and the species crosswalk, honors `--sources`/`--no-wfs`/
  `--qc-gpkg` in `manifest["inputs"]`, passes the full ZIP site-id set to
  `load_wfs` under `--max-sites`, and converts NL `ORIGINAL_DATE` in
  `America/St_Johns`. New totals: 72,975 sites, 368,133 visits, 15,639,840
  tree rows, **7,228,291 intervals** (+216,965), 355 crosswalk rows, and
  69/69 validation checks. Sites/visits/trees are unchanged. New output
  SHA-256: `sites.csv` `7796f2c8...bccf54de9`, `visits.csv`
  `bd07dc11...f2dcbb61534c`, `trees.csv.gz` `a0b540f4...e3afffe`,
  `intervals.csv.gz` `b42845c5...92acdd3f9b`, `species_crosswalk.csv`
  `40748824...36f182e35c`, `manifest.json` `f49b1ec7...1bd63239`. The previous
  output hashes are retained in
  `data/derived/fvsca_calibration/v0/REVIEW_FIXES.md` and
  `/tmp/fvsca_v0_old/` (build-local backup): `sites.csv`
  `a88e6891...b128b6c8`, `intervals.csv.gz` `bf2781a3...c87b4c10`,
  `manifest.json` `ffe8ea09...fe13879f`, `QA.md`
  `0e293864...ccd6bbf3`. Added 13 focused regression tests. The corrected
  outputs were published to `arbutus-s3` (data `git-annex` branch) and
  recorded in `EVIDENCE_LOG.md`.

## 2026-11-14

- **FVSCA calibration v0 harmonized plot extract built and committed.** Added
  `workflows/national/plot_harmonization/` with a schema, FAIB/MAGPlot/QC
  PEP/NL FAL adapters, a streaming `build.py`, and a hard `validate.py`.
  The full build produced 72,975 sites, 368,133 visits, 15,639,840 tree
  measurement rows, 7,011,326 intervals, 355 species-crosswalk rows, and
  52/52 passing validation checks in
  `data/derived/fvsca_calibration/v0/` (data submodule commits `0654864` and `e22dc2f`).
  Output SHA-256: `sites.csv` `a88e6891...b128b6c8`, `visits.csv`
  `bd07dc11...f2dcbb61534c`, `trees.csv.gz` `a0b540f4...e3afffe`,
  `intervals.csv.gz` `bf2781a3...c87b4c10`, `species_crosswalk.csv`
  `40748824...36f182e35c`. The extract preserves source IDs, maps QC DBH
  mm→cm, keeps source expansion factors, leaves absent BAF/site index blank,
  and documents MAGPlot WFS overlap, NL sentinel/duplicate/plot-key drops, and
  FAIB blank-tree-key drops in `QA.md`. Raw payloads were not modified and no
  S3 publication was attempted.

- **Québec PEP and NL FAL permanent sample plots archived.** Added two open
  provincial corpora to the data submodule in commit `72da747`.
  Québec PEP (`data/raw/qc_pep/`): `PEP_GPKG.zip` 128,568,617 bytes, SHA-256
  `a5deb82b8e05c3226f83eb8daa4842900b6564e31b30915d9215f8a031faa5e5`;
  the ZIP contains `PEP.gpkg` (739,045,376 bytes; integrity check `ok`),
  12,834 plots, 53,632 visits, 12,611 remeasured plots, 2,210,417 tree
  measurements, 843,175 unique trees, 683,328 remeasured trees, 235,455
  sapling rows, 64 tally species (86 with saplings), 1970–2025, median
  interval 11.05 years, DBH median 133 mm (live 136 mm), no explicit site
  index, fixed-area plots 4/40/400/625 m² with no BAF. Licence CC BY 4.0.
  Documentation (`LISEZ-MOI_pep.pdf`, `DICTIONNAIRE_PLACETTE.xlsx`) and the
  CKAN package snapshot are archived alongside; manifest at
  `data/manifests/qc-pep-acquisition.csv`. The direct URL returns 404 to HEAD
  but 200 to GET; acquisition used GET.
- **NL FAL PSP archived.** Exported all 14 layers of the public
  `FAL_-_Permanent_Sample_Plots` FeatureServer into gzipped GeoJSON (2 point
  layers) and CSV (12 tables): 1,380 plots (412 mature, 968 immature),
  7,659 usable visits, 1,242 remeasured plots, 775,648 tree measurement rows,
  143,285 permanent-tree rows, 14 simplified species codes, visits
  1985–2026, DBH median 13.1 cm mature / 6.0 cm immature, height populated
  20.2% mature / 75.8% immature, 470 disturbance rows, 430 silviculture rows,
  no numeric site index. Every file was verified against the layer
  `returnCountOnly` count and hashed; total gzipped payload 31,795,357 bytes.
  One remeasurement row has a null `PLOTKEY`; one immature plot has no visit.
  Files under `data/raw/nl_fal_psp/`; manifest at
  `data/manifests/nl-fal-psp-acquisition.csv`. Licence Open Government
  Licence — Newfoundland and Labrador.
- **National landscape document and data runbook corrected.** Updated
  `planning/national-gy-data-landscape.md` to record the archived MAGPlot WFS
  supplement (41,840 sites; 1,900,092 tree-measurement features in seven
  gzipped layers at `data/raw/magplot/wfs/`) instead of describing it as
  in progress. Updated `docs/data-repository-runbook.md` to the working
  Arbutus remote (`object-arbutus.alliancecan.ca`, port 443, project-prefixed
  `publicurl`, plain `bucket`) and documented the new-cloud
  `<project-id>:<bucket>` addressing plus the `InvalidAccessKeyId` failure
  mode for old-cloud keys.
- **Arbutus S3 publication blocked by stale cloud credentials, not remote
  configuration.** The local `data` clone's git-annex branch was stale; after
  fetching `origin/git-annex`, `remote.log` already carries the 2026-10-11
  update (`host=object-arbutus.alliancecan.ca`, `port=443`,
  `requeststyle=path`, new project-prefixed publicurl, bucket unchanged at
  `clews-c2070-fresh-data`). No remote-parameter change was made. Anonymous
  GET of
  `https://object-arbutus.alliancecan.ca/a0d141b801c74d0a819c09b4bde9c3fb:clews-c2070-fresh-data`
  returns 200; the old host returns 403. Signed probes with the stored
  `~/.aws/credentials [default]` key return `InvalidAccessKeyId` on the new
  host (identical to a synthetic fake key) and `AccessDenied` on the old host,
  so the stored key is an old-cloud credential that the new Arbutus cloud does
  not recognise. No credential guessing was attempted and no S3 copy was
  retried; publication remains pending a new-cloud access key. Backup of the
  pre-fetch remote.log is at `/tmp/gep/opencode/remote.log.bak` (outside the
  repository).
- **National growth-and-yield data landscape plan committed.**
  `planning/national-gy-data-landscape.md` added in parent commit `3142bf7`.
  The document records the 2026-11-14 holdings, access matrix, and phased
  acquisition plan; no calibration result is claimed.
- **BC FAIB non-PSP companion corpus archived.** Mirrored all 457 files from
  `ftp://ftp.for.gov.bc.ca/HTS/external/!publish/ground_plot_compilations/non_psp/`
  (12 province-wide tables, 37 TSA directories × 12 tables, and the non-PSP
  dictionary): 269,779,544 bytes uncompressed, 52,765,031 bytes after
  `gzip -9 -n`. Archive at `data/raw/bc_faib_ground_plots/non_psp/`; per-file
  provenance at `non_psp/PROVENANCE.csv`;
  manifest at `data/manifests/bc-faib-ground-plots-nonpsp-acquisition.csv`.
  Profile: 9,512 sites, 11,951 visits, 367,096 tree rows, 275,264 unique
  trees, 76,667 remeasured trees, 2,028 remeasured sites, 7,484 single-visit
  sites, 37 TSAs, 16 BEC zones, 42 species, 1995–2025, DBH 97.5% populated,
  height 77.8% populated, site index 78.0% of visits, age 94.4% of visits.
  Site identifiers are disjoint from the 7,341-site PSP corpus (combined
  16,853 sites / 35,907 visits). The per-TSA tables are exact subsets of the
  province-wide tables. Updated `metadata/national-plot-data-inventory.csv`
  and `metadata/required-datasets.yaml` with the non-PSP row; root
  `ACQUISITION.md`, `CONTENTS.md`, and `PROVENANCE.csv` now cover both
  sub-corpora.
- **MAGPlot v1.2 archived (Tier-1).** Downloaded the open MAGPlot data
  package, data dictionary, and supplementary material from ca.nfis.org
  (HTTP 200; 127,123,248 / 933,385 / 288,487 bytes). Data package SHA-256
  `270055bb9eeed6ccd6cbd75f6a2026b54e340c5a4938af18ad06e479792888db`; ZIP
  integrity verified (9 members, 1,720,730,897 bytes uncompressed). Archived
  under `data/raw/magplot/` with ACQUISITION.md, PROVENANCE.csv, and
  MAGPlot_CONTENTS.md; manifest at `data/manifests/magplot-acquisition.csv`.
  The eight tables contain 39,130 sites; 257,031 plot visits; 20,890
  remeasured sites; 7,771,041 tree measurements; 2,866,168 tracked trees;
  1,573,761 tracked trees with repeat measurements; 140 species codes;
  1921-2024. Open coverage is BC, QC, NB, NL, YT, NT, SK, MB only (no
  AB/ON/PE/NS); published coordinates are approximate within +/-10 km;
  v1.2 lacks age/site-index/soil tables. The prior scratch ZIP (2,957,065
  bytes) is not the current package and was not used.
- **NFI plot documentation archived; data remains DUA-pending.** Ground plot
  docs (data dictionary 5.2, guidelines 5.0, compilation procedures 2.4;
  9,002,441 bytes) and photo-plot docs (5 PDFs; 4,796,400 bytes including
  HTML snapshots) archived under `data/raw/nfi/`. The nominal
  `/en/photo_plot` page returns HTTP 200 with a 404-error body; links were
  recovered from `/en/documentation` and recorded in LINKS.md. No NFI plot
  data payload was downloaded. Request route recorded:
  `https://nfi.nfis.org/en/datarequestform`; pre-submission package
  `metadata/license-determinations/nfi-targeted-request.md` unchanged.
- **CASFRI upstream pointer added.** `data/raw/casfri_v5/documentation/
  UPSTREAM_DATA.md` records the project page, data-dictionary pointer, and
  the fact that CASFRI is polygon inventory (not plot remeasurement) and
  the NRCan CKAN record is WMS-only. No CASFRI database payload downloaded.
- **Metadata registries updated.** `metadata/source-inventory.csv` magplot
  -> `archived`, nfi_ground_plot_data -> `request_pending_dua`, new
  `nfi_photo_plots` and `fvs_calibration` rows; `required-datasets.yaml`
  gains `magplot` (archived) and `nfi_photo_plots` (DUA-pending);
  `license-determinations/nfi-access.yaml` magplot -> `acquired/archived`
  with counts and adds nfi_photo; `readiness-gates.yaml` records the dated
  evidence without flipping `nfi_access` or `national_scaling`; new
  `metadata/national-plot-data-inventory.csv` (10 candidates).
- **MAGPlot WFS supplement archived.** Queried the NFIS MAGPlot WFS
  (`https://ca.nfis.org/mapserver/cgi-bin/magplot_trees_eng.cgi`, WFS 2.0.0)
  and archived `Sites_Summary` plus all SK/PEI/NL tree layers under
  `data/raw/magplot/wfs/` (7 gzip payloads; 1,900,092 tree features; 41,840
  sites). Paging required `sortBy=magp_web_key`; unsorted paging duplicated
  rows across page boundaries. Reconciliation: ZIP 39,130 sites vs WFS 41,840
  (+2,048 SK, +691 PE, +39 WFS-only NL; 68 ZIP-only NL; net NL -29). Schemas
  differ: WFS trees use `magp_web_key`/`meas_year` and lack ZIP `meas_num`
  and flag columns.
- **BC FAIB PSP compilations archived.** Resolved BC Data Catalogue
  `824e684b-4114-4a05-a490-aa56332b57f4`; the catalogue HTTPS FTP link returns
  401, but the same tree is anonymously readable over `ftp://` and yielded the
  complete PSP compilation (10 CSV tables + dictionary; 841,636,204 bytes
  uncompressed, 131,056,666 bytes gzipped). Exact `fresh-fvsbc` corpus:
  7,341 sites / 23,956 visits / 5,735 remeasured sites; 3,217,648 tree
  measurements; 1,138,768 unique trees; 803,868 remeasured trees; 1921-2025;
  12 BEC zones; 45 species; DBH 0.5/12.4/401.7 cm; height 99.99% populated
  (75.5% DBH-estimated); site index/age present for ~90-92% of visits. The
  non-PSP companion was not acquired.
- **Metadata registries updated.** `national-plot-data-inventory.csv` gains
  the WFS supplement row and updates BC FAIB to archived with counts;
  `source-inventory.csv` gains `bc_faib_ground_plots` and links it from
  `fvs_calibration`; `required-datasets.yaml` gains
  `bc_faib_ground_plots` (archived, checksum, 7,341/23,956). Acquisition
  manifests added at `data/manifests/magplot-wfs-acquisition.csv` and
  `data/manifests/bc-faib-ground-plots-acquisition.csv`.
- **Publish status.** Data-submodule commit `f58d2ca` contains the new
  payloads and documentation (19 new git-annex objects). The `arbutus-s3`
  copy for the prior annex (`d45a047`/`f2fbaa5` paths) was attempted on
  2026-11-14 with the `git-annex-s3` wrapper but returned HTTP 403 Forbidden;
  no retry with credentials was made. GitHub pushes and S3 publication remain
  pending. Parent repo commit follows.

## 2026-08-17

- Closed the fail-open hole in `directory_contains_tracked_files` found in
  code review of the workdir hardening: `git ls-files` nonzero exits now log
  stderr at WARNING level, return `False` only for the expected
  "not a git repository" / "must be run in a work tree" refusals, and fail
  closed (treat the directory as tracked, blocking the destructive rebuild)
  for any other error — `safe.directory` dubious-ownership protection,
  corrupt index, or leaked `GIT_DIR`/`GIT_WORK_TREE` can no longer silently
  bypass the guard. `subprocess.TimeoutExpired` is now re-raised as
  `RuntimeError` with the target directory attached. Added
  `TestRegenerateWorkdirTrackedFileGuard` (6 tests) covering the tracked-file
  block, the `force=True` opt-in, untracked-only and non-repo free rebuilds,
  corrupt-index fail-closed behaviour, and the timeout path. Broadened the
  `AGENTS.md` fail-closed collateral rule to halt on any `D` in either
  status column of `git status --porcelain` (staged `D ` as well as
  unstaged ` D`).
- Hardened `fresh_fibre.bc_qc_mini_2prov.regenerate_workdir` after a forensic
  review found silent data loss: the helper defaulted to the git-tracked
  fixture directory (`metadata/ffcm-archive/prototype-inputs/bc-qc-mini-2prov/`)
  and ran `shutil.rmtree` + `shutil.copytree` directly over versioned content,
  so any committed fixture file the generator no longer writes would vanish
  without a trace. The workdir target now defaults to a fresh temporary
  directory, and regeneration over a directory containing git-tracked files
  (detected via `git ls-files`) fails fast with a `RuntimeError` unless the
  caller passes the new explicit `force` opt-in (`--force-regenerate-workdir`
  on the CLI; `force_regenerate` on `run_full_two_province_variant` /
  `run_full_two_province_real_yield_variant`). Added the fail-closed
  "unexpected deletions" collateral rule to `AGENTS.md`: any unexpected ` D`
  entries in `git status --porcelain` halt the session pending investigation.
- **P7.1.CASFRI.13/14 support tooling: FreshForge materialization workflow
  for ERA5 normals + SCANFI species downloads.** Registered two provider node
  contracts in `fresh_fibre/freshforge_materialization.py`
  (`download_era5_normals`, `download_scanfi_species_bc`) with command
  builders that dispatch to the repo scripts through the overlay venv; added
  the workflow/overlay pair
  `examples/freshforge/era5_scanfi_species_materialization_workflow.yaml` +
  `examples/freshforge/era5_scanfi_species_overlay.yaml`; added
  `scripts/download_scanfi_species_bc.py` (BC-relevant SCANFI v2 `spsCC_*`
  layers from the NRCan FTP with SHA-256 sidecar verification into
  `raw/nrcan/scanfi_v2/species/`). ROADMAP.md P7.1.CASFRI.14 checkbox marked
  [x] (commit `d5f3f69`).

## 2026-08-16

- **P7.1.CASFRI.12: Geographic crosswalk for the Ghafghazi 2017 facility
  layer.** The FCM LP solves on internal km-distances between TL/W transload
  nodes and does not require lat/lon; this crosswalk is the wall-to-wall
  visualisation and spatial-join layer on top.
  - `metadata/facility_geocoding.csv` — 1,371 FCM facilities joined to the
    ISED Mills DB (738) and CFS `suppliers.dbf` (622) via (province,
    facility_class, numeric_id); match statuses MATCHED_BOTH,
    MATCHED_MILLS_DB_ONLY, MATCHED_SUPPLIERS_ONLY, MATCHED_BOTH_CONFLICT,
    NO_MATCH (~1,360 unique mills).
  - `metadata/fmu_tl_anchors.csv` — 733 FMU → TL hub transport-graph anchors
    from `tmp/FMU.xlsm`; FMUs carry no polygon geometry (transport-graph
    anchored only).
  - `metadata/tenure_area_rollup.csv` — per-province + national subtotals:
    GFW tenures 3,680 polys / 4,438,087.73 km^2 / 11 jurisdictions (no NU);
    Data Basin tenures 10,222 polys / 2,100,451.56 km^2 / 9 provinces (no
    YT/NT/NU).
  - `metadata/databasin_tenure_provenance.csv` — 10,222 rows with per-record
    provincial source attribution (9 unique source_agency values).
  - `metadata/source-inventory.csv` row 55 appended
    (`ghafghazi_et_al_2017_geographic_crosswalk`; row 32 notes amended);
    `facility_layer` gate notes appended; Geographic Crosswalk Note added to
    `planning/ffcm-archive-analysis.md`; ROADMAP.md P7.1.CASFRI.12 marked
    [x]. No data-submodule changes.
- **P7.1.CASFRI.13: SCANFI v2 2025 species crown-closure layers acquired.**
  10 `spsCC_*` rasters (2025 time step, ~14.6 GB) downloaded, SHA-256
  verified, annexed into the data submodule, and published to arbutus-s3:
  balsamFir (1.16 GB), blackSpruce (3.31 GB), broadleaf (2.68 GB), douglasFir
  (242 MB), jackPine (1.62 GB), lodgepolePine (752 MB), otherConiferous
  (2.58 GB), ponderosaPine (82.4 MB), tamarack (1.87 GB), whiteRedPine
  (275 MB). `data/raw/scanfi/v2/` now holds 25 GeoTIFFs (5 att_* + 10
  spsCC_* + 10 .aux.xml); acquisition manifest at
  `data/manifests/scanfi-v2-2025-species-acquisition.csv`. The layers provide
  the wall-to-wall species crown-closure percentages the FCM LP needs for
  yield stratification and product allocation.
  - `metadata/source-inventory.csv` scanfi_v2 status →
    `accepted_expanded_subset`; `species_composition` gate notes appended
    (remaining: full 1985-2025 time series, .ovr overviews, northern
    extrapolation mask); acquisition reconciliation section appended to
    `metadata/source-reviews/scanfi_v2.md`; ROADMAP.md P7.1.CASFRI.13 marked
    [x]. The remaining SCANFI package stays outside the approved subset.
- **P7.1.CASFRI.14: ERA5 1991-2020 climate normals acquired — 9 NetCDF + 48
  derived bioclim COGs.** Downloaded from the Copernicus CDS
  `reanalysis-era5-single-levels-monthly-means` dataset (CC-BY +
  licence-to-use-copernicus-products accepted programmatically 2026-08-16):
  2 m temperature, total precipitation, and 2 m dewpoint temperature, each in
  three decade chunks (1991-2000 / 2001-2010 / 2011-2020; 360 months; ~95 MB
  total), Canada bbox 41-84°N / 141-52°W at 0.25° in EPSG:4326; annexed in
  data submodule `c346518` under `raw/ecmwf/era5/normals/` with
  ACQUISITION.md, download logs, and the 58-row manifest
  `manifests/ecmwf-era5-normals-acquisition.csv`.
  - `scripts/download_era5_normals.py` — resume-safe CDS API fetch (3
    variables × 3 decade chunks; NetCDF magic validated on every chunk).
  - `scripts/compute_era5_normals.py` — 30-year monthly normals, annual
    summaries (MAT, MAP, d2m_annual), 9 bioclim variables (GDD5, FFP, VPD,
    Twarm, Tcold, Pwarm, Pcold, Pseas, continentality), unit conversion
    (K→°C; m/day → mm/month via 365-day climatology), Canada-boundary clip.
  - `scripts/validate_era5_normals.py` — GeoTIFF / EPSG:4326 / nodata checks
    plus physical sanity bounds on the annual and bioclim rasters.
  - 48 derived COGs at `derived/era5-normals/` (36 monthly normals + MAT /
    MAP / d2m_annual + 9 bioclim), 173×357 grid, nodata=-9999. Known
    limitations recorded in ACQUISITION.md: t2m min/max not offered by the
    ERA5 monthly-means product; FFP approximated from monthly means; VPD from
    monthly mean T/Td underestimates peaks. ROADMAP.md P7.1.CASFRI.14 marked
    [x] (commit `d5f3f69`); the `climate_predictors` gate is not yet flipped
    — remains `blocked` in `metadata/readiness-gates.yaml` pending gate
    bookkeeping.

## 2026-08-11

- **P7.1.CASFRI.8: Dataset ingest batch 2 to arbutus-s3 (18 archives).**
  19 attempted / 18 archived / 1 deferred under the m0331 directive to
  datalad-stash listed-but-unmaterialized datasets; per-archive sha256
  sidecars + PROVENANCE.csv; all 18 confirmed 2-copy (here + arbutus-s3) via
  `git annex whereis`. Batch aggregate ~11.34 GiB; combined annex ~39.45 GiB.
  - Beaudoin kNN archives → `data/raw/beaudoin_knn/` (PROVENANCE.csv 212
    rows): kNN-StructureStandVolume.tar (1.69 GiB), kNN-SpeciesGroups.tar
    (1.93 GiB), kNN-SpeciesDominant.tar (1.26 GiB), kNN-Genus.tar (1.54 GiB),
    kNN-LandCover.tar (620 MB), kNN-Soils.tar (2.81 GiB). kNN-Dominant.tar
    deferred — the upstream URL 302-redirects to a placeholder page;
    rationale at `data/raw/beaudoin_knn/DOWNLOAD_DEFERRED_kNN-Dominant.txt`.
  - NRN per-province GeoPackage ZIPs for the 12 remaining jurisdictions →
    `data/raw/nrn/` (PROVENANCE.csv 40 rows): AB 253 MB, SK 147 MB, ON
    484 MB, QC 384 MB, NB 63 MB, MB 42 MB, NS 124 MB, NL 23 MB, PE 14 MB,
    NT 10 MB, YT 6 MB, NU 4 MB.
  - `metadata/source-inventory.csv` notes updated on 5 rows (nrn_vectors,
    nrwn_vectors, beaudoin_knn_attribute_archives_2014_2017,
    yk_forest_resource_roads_50k, provincial_forest_resource_roads_themes).
- **P7.1.CASFRI.9: SAFORAH 2.0 fallback resolves the kNN-Dominant
  pseudogap.** "kNN-Dominant" is not a real upstream tarball — dominant
  species per pixel is derivable as argmax across the 109 per-species layers
  in the already-archived kNN-Species.tar; the historical kNN-Dominant.tar
  URL is a persistent 302 placeholder for a derived product that was never
  packaged separately. Captured the SAFORAH 2.0 `ca_kNN_DominantGenus_250m_r`
  WMS layer as visual confirmation into `data/raw/beaudoin_knn_v2/`: WMS
  GetCapabilities XML (81 KB), GeoNetwork catalogue JSON (15 KB; record UUID
  `de39ef283de2d96e7bfabf0a789b5f95458d5a5a`), 3 WMS GetMap PNGs (PNG magic +
  IHDR verified; arbutus-s3 confirmed), PROVENANCE.csv, and the
  PROXY_REPLACEMENT_kNN-Dominant.txt lineage doc. WFS/WCS endpoints are
  disabled upstream (OWS probe) and the bulk GeoTIFF is not publicly
  downloadable, so raw dominant-genus values require CFS Data Manager
  engagement — the argmax derivation remains the operational path.
  `metadata/source-inventory.csv` rows 45-46 notes updated.
- **P7.1.CASFRI.10: kNN-Dominant cleanup + derivation smoke test.** Cleanup
  option (c) executed on `data/raw/beaudoin_knn_v2/`: the 3 WMS PNG snapshots
  unannexed (74 KB); GeoNetwork catalogue JSON, PROXY_REPLACEMENT lineage
  doc, and PROVENANCE.csv retained as durable research artefacts. Added
  `tests/test_knn_dominant_derived.py` (3 tests) anchoring in code the argmax
  derivation formula over kNN-Species.tar and locking the known-unavailable
  status of kNN-Dominant.tar at SAFORAH 1.0 (302 placeholder), the NRCan
  mirror (no per-layer category), and SAFORAH 2.0 (WMS-only).
  `metadata/source-inventory.csv` row 46 notes + next_action updated.
- **P7.1.CASFRI.11: NRWN per-province batch 3 archived; Ghafghazi 2017
  facility layer accepted and `facility_layer` gate resolved.**
  - NRWN: 33 of 39 attempted files archived to `data/raw/nrwn/` (~109 MB) —
    GML EN/FR + KML EN for BC + AB/SK/MB/ON/QC/NB/NS/NL/NT/YT (GML EN
    31.45 MB / GML FR 31.48 MB / KML EN 45.92 MB; KML files are .kmz, caught
    by probe correction); PE + NU deferred (no per-province directory on the
    ftp.maps.canada.ca mirror). PROVENANCE.csv now 49 rows; ACQUISITION.md
    updated; `nrwn_vectors` notes record the expansion and the PE/NU
    deferral.
  - Facility layer: the national Ghafghazi et al. 2017 FFCM payload
    (`tmp/Saeed_data.zip`, sha256 `d59d6ac3…b335d2`) accepted as the
    canonical facility-layer source per the project-start user directive —
    `metadata/source-inventory.csv` row 54 appended
    (`ghafghazi_et_al_2017_ffcm_payload`) and row 32 (forest_facilities_2013)
    marked superseded; `metadata/readiness-gates.yaml` facility_layer →
    `resolved_pending_provenance_review` (blocking_datasets swapped to the
    new row); `metadata/ffcm-archive/data-source-disposition.csv` row 12
    rewritten "Accepted per user directive";
    `metadata/ffcm-archive/prototype-gap-register.csv` gap_003 closed;
    Resolution Note prepended to `planning/ffcm-archive-analysis.md`;
    ROADMAP.md P2.2 items marked [x]. Canonical parsed CSVs:
    `metadata/ffcm-archive/parsed/facilities.csv` (1,371 facilities),
    `processing_lines.csv` (957), `routes.csv` (38,390); the raw archive
    stays ignored under `tmp/` per the Data Boundary.

## 2026-08-09

- **P7.1.CASFRI.1 + P7.1.CASFRI.3–7: First concrete implementation increment after the source-review / planning cycle.** QC inventory openly-downloadable from MFFP / Données Québec (CC-BY 4.0, no DUA) registered in `data/raw/qc_inventory/2023-ieqm-eighth/`: provenance layer (LISEZ-MOI 1.3 MB, per-feuillet index 31 KB, per-agence index 8 KB) plus a real-leaf sample (feuille 21M, 815 MB). CASFRI v5.3.1 (commit `c09a70cc1f90894a1d32c2f20606430b49ae274f`, 2021-08-17) translation-table sidecar vendored into `data/raw/casfri_v5/translation_tables/` (129 CSV files); GPL-3.0 framework source (conversion/, workflow/, helperfunctions/, summary_statistics/, translation/test/) intentionally **NOT** vendored.
  - `fresh_fibre/casfri_qc_reader.py` — QC inventory → CASFRI-shape 30-column row adapter. Reads translation tables at runtime; tolerant of QC producer-naming drift via multi-alias column dispatch; surfaces BC+FDC, AT, BL; QC+ SAB, EPB, BOP, BOJ, MEH, PEU producer codes via `qc_ini03_species_lookup.csv` and cross-jurisdiction `species_code_mapping.csv`.
  - `fresh_fibre/species_canonical.py` — cross-jurisdiction species canonicalisation with provenance prefix policy (BC_*, QC_*) preserved alongside CASFRI canonical (`PICE_MAR_###`, `POPU_TRE_###`, `BETU_ALL_###`, …). Deterministic `decision_id` indexed via `hashlib.sha256`.
  - `fresh_fibre/qc_ws3_export.py` — QC inventory → ws3-shaped harvest-output bridge. Mirrors `fresh_fibre.scanfi_supply` but sources cells through the QC mini fixture and CASFRI translation.
  - `fresh_fibre/bc_qc_mini_2prov.py` — two-province LP fixture runner. Builds merged fixture (BC mini base + QC mini), regenerates the graph, runs the LP, emits `bc_qc_mini_supply_comparison.csv`, `bc_qc_mini_pathway_flow.csv`, `bc_qc_mini_solution_summary.csv`, `bc_qc_mini_variant_run_matrix.csv`.
  - `metadata/source-crosswalks/qc_casfri_v5_schema.md` — schema crosswalk mirroring `nfi_variable-crosswalk.md` style with explicit gap register (10 named gaps including QC `CODE_DEN` A-E bucket-to-percent translation, height layer-2 defaulting, residue-policy gap, station-join gap, NFL split pending, disturbance 5E IEQM un-resolved).
  - `metadata/ffcm-archive/prototype-inputs/bc-qc-mini-2prov/` — fixture directory; LP solves `Optimal` (objective `~6.1 M CAD`) on a fresh generation.
  - `tests/test_casfri_qc_reader.py` (24 tests), `tests/test_species_canonical.py` (23 tests), `tests/test_bc_qc_mini_2prov.py` (8 tests) — all green.
  - `planning/qc_two_province_incremental_memo.md` — implementation memo recording motivation, sources, schema crosswalk, supply lane design, solution summary, readiness-gate impact, and next-step sequencing.
  - `metadata/readiness-gates.yaml` — two gates (`species_composition`, `national_scaling`) advance from `blocked` to `in_progress` with explicit evidence notes citing the new QC inventory acquisition, the BC + QC LP solve, and the jurisdictional-prefix policy.
  - `ROADMAP.md` P7.1.CASFRI sub-step statuses updated (5 of 7 subtasks completed this increment; P*.2 and P*.6 deferred pending license counsel).
  - `fresh_fibre/scanfi_supply.py` — `INVENTORY_DIAGNOSTIC_POLICIES` set extended to include QC-specific value policies (`qc_species_resolved_via_lookup`, `qc_species_unmapped_unresolved`, `qc_species_empty_skipped`) so that the existing post-LP validation accepts the new QC supply rows.
- Completed P7.5: Created `planning/phase-7-production-readiness-memo.md` documenting the diagnostic-only boundary of v0.1.0a1, all 8 readiness gates (7 blocked: `nfi_access`, `climate_predictors`, `residue_yield_policy`, `calibrated_cost_surfaces`, `species_composition`, `national_scaling`, `facility_layer`; 1 in_progress: `disturbance_calibration`), gate-by-gate post-alpha work program with priority ordering and dependencies, and verified release criteria (56 tests pass, git diff --check clean, compileall clean, branch pushed, CHANGE_LOG/ROADMAP current).
- Phase 7 complete: All P7.1–P7.5 tasks checked. Phase 8 (v0.1.0a1 Conceptual Alpha release preparation) authorized.
- Documented CASFRI v5 schema integration plan: added `metadata/source-reviews/casfri_v5_schema.md` (D1 source review with the four-artifact disambiguation table, 49-row truth table, schema inventory, ws3 crosswalk, GPL-3.0 licensing posture, Tier 1–5 acquisition strategy, and readiness-gate impact), created `planning/casfri-v5-schema-integration-plan.md` (D2 plan with P7.1.CASFRI subtask breakdown P*.1 through P*.7 plus a Phase 9 candidate stub, schema-mapping sketch, GPL-3.0 contamination risk register, acceptance criteria, and sequencing vs. the in-flight NFI Ground Plot DUA), added `casfri_v5_schema` row to `metadata/source-inventory.csv` (status=`candidate`, GPL-3.0, framework-sidecar submodule pattern; NOT promoted to required-datasets.yaml), updated `metadata/readiness-gates.yaml` `species_composition.notes` to reference the proposed child issue under governing #1 (status remains `blocked` per the team's existing discipline until Tier-3 ingestion evidence exists). Source review distinguishes the four CASFRI-named artifacts (U. Laval/Racine/Edwards/Houle conversion framework vs. NRCan/NFIS WMS raster vs. 49 provincial/territorial FRIs vs. SCANFI v2). Child issue naming `#29` is a **proposal**; the team creates the actual GitHub issue.
- Reconciled SK (Saskatchewan) row in `metadata/source-reviews/casfri_v5_schema.md` §3 per reviewer Major finding M1: split SK into "Open (SK Standard Unrestricted Use Data License v2.0) for older vintages" (added to §3.a) and "DUA for newer BAM/BEACON-derived products" (kept in §3.c). Updated `planning/casfri-v5-schema-integration-plan.md` P*.2 acceptance criteria and `ROADMAP.md` P7.1.CASFRI to include SK reconciliation as Tier-3-prerequisite. Reviewer confidence recovered to ~95% (was 75% pre-reconciliation).
- Registered candidate source `nlcc_landcover_2005_250m` (NRCan/CCRS Land Cover of Canada 2005 V1.4 at 250 m) in `metadata/source-inventory.csv` as a complement to SCANFI for land-cover-class diagnostics. `license_status=TO_VERIFY` pending source review.
- Registered candidate source `beaudoin_knn_attribute_archives_2014_2017` (Beaudoin et al. 2014/2017 SAFORAH 2.0 kNN national forest attribute archives) in `metadata/source-inventory.csv`; reviewed in `metadata/source-reviews/beaudoin_knn_archives.md`. Closes `species_composition` and `residue_yield_policy` readiness gates once ingested via DataLad into `data/external/nrcan_saforah/`.
- Registered candidate source `saforah2_csw_catalogue` (NRCan/CFS federated forestry CSW 2.0.2 catalogue) in `metadata/source-inventory.csv`; reviewed in `metadata/source-reviews/saforah2_csw_catalogue.md`. Discovery-only layer; harvest automation written at `scripts/discovery/saforah2_csw_harvest.py`.

## 2026-08-08

- Archived verified CanLaBS v2 payload (1,751,083,497 bytes, SHA-256
  152ba33cca7c473ddc6c7d804d0855581f6d734b50f300637c8f2ee040ac5e8b) to
  DataLad at `data/raw/nrcan/canlabs_v2/` and pushed to arbutus-s3 remote.
  Updated `required-datasets.yaml`: `archive_status=archived`,
  `datalad_mirror.include=archived`.
- Extracted CanLaBS raw dNBR provenance for all 6 SCANFI diagnostic fixture
  windows and added 10 provenance columns to
  `diagnostic_inventory_cells.csv`: `canlabs_dnbr_mean`, `canlabs_dnbr_min`,
  `canlabs_dnbr_max`, `canlabs_dnbr_median`, `canlabs_valid_pixels`,
  `canlabs_nodata_pixels`, `canlabs_total_pixels`, `canlabs_value_policy`,
  `canlabs_window_bounds`, `canlabs_source_path`. All values are raw signed
  dNBR integers; no severity classes, thresholds, or yield multipliers.
- Resolved NFI standard reports license: NFI non-commercial reproduction notice
  permits personal/public non-commercial use with attribution. Updated
  `source-inventory.csv` status to `accepted` and promoted to
  `required-datasets.yaml` with `datalad_mirror.include=yes`.
- Confirmed NFDP harvest tables OGL Canada v2.0 license. Updated
  `source-inventory.csv` status to `accepted` and added new entry to
  `required-datasets.yaml`.
- Added 10 jurisdiction-specific forest/resource road child sources to
  `source-inventory.csv` (BC, AB, SK, MB, ON, QC, NB, NL, YT, NT) as follow-up
  to NRN accepted baseline.
- Created `metadata/readiness-gates.yaml` with 8 cross-cutting production
  readiness gates: `nfi_access`, `climate_predictors`, `residue_yield_policy`,
  `calibrated_cost_surfaces`, `species_composition`, `national_scaling`,
  `facility_layer`, `disturbance_calibration` (7 blocked, 1 in_progress).
- Verification: parent/data `git diff --check` passed; `pytest tests/ -q` 56
  tests passed; git-annex confirms CanLaBS v2 present locally and on arbutus-s3.


- Completed P6.5 as a diagnostic-only validation memo. The six heuristic SCANFI
  windows are explicitly quarantined as software fixtures and must not support
  BC-scale inferential claims.
- Recorded developer approval for G0/G1 in
  `planning/scientific-model-recovery-plan.md`; G2–G8 remain unapproved.
- Applied `SOFTWARE_FIXTURE_NOT_EVIDENCE` to all 30 rows in the six SCANFI
  fixture manifests and set the six parent inventory rows to
  `value_policy=quarantined` and `sampling_status=quarantined`.
- Created and attached recovery task `#27` under Phase 7 parent issue `#26`.
- Created and attached Phase 7 source-triage child task `#28` under parent
  issue `#26`, linked to governing issue `#1`.
- Reconciled CanLaD triage evidence: public raster access confirmed on
  2026-08-05, so the queue and required-dataset registry now record `canlad` as
  accepted while preserving the documented subset-first archive boundary.
- Removed the stale BIMA registry entry; `biomass_inventory_business` remains
  rejected because its inspected content is agricultural biomass and does not
  provide forest facilities or mill-residue data.
- Reconciled SCANFI v2 acquisition evidence across the Phase 6 plan, source
  queue, inventory, registry, and source review: the authorized five-file 2025
  subset is checksum-verified and archived, while all broader SCANFI expansion
  remains separately gated.
- Clarified Pre-CanLaD v2 semantics: the source is accepted, but mirroring its
  four core rasters and documentation remains pending PI approval.
- Added `canlabs_v2` to the curated registry with an explicit provenance gate:
  the local BigTIFF/server Content-Length mismatch must be resolved by a fresh
  transfer and checksum comparison before model use or DataLad archiving.
- Validation: parent/data `git diff --check` passed; focused BC mini regression
  passed with 21 tests.

## 2026-08-04

- **SCANFI v2 2025 acquisition complete**: Downloaded all 5 authorized rasters
  from ftp.maps.canada.ca (~20.6 GB total), verified SHA-256 checksums, added
  to git-annex at `data/raw/scanfi/v2/`, created acquisition manifest at
  `data/manifests/scanfi-v2-2025-acquisition.csv`, and pushed to origin.
  - Files: biomass (6.4G), height (2.9G), closure (4.0G), nfiLandcover (1.6G),
    age_median (5.0G)
  - **S3 publish complete**: All 5 files published to arbutus-s3 (~20.6 GB
    verified). P6.1 now authorized to proceed.

- Reconciled source-triage and phase-closeout notes against current `main` and
  GitHub state. Restored the Data Basin Canada forest-tenures candidate to the
  source inventory, added it to the active triage queue, updated Phase 3 and
  Phase 5 merge/closure status, and advanced the roadmap handoff from Phase 5
  design to Phase 6 implementation.
- Phase 6 initiation: confirmed SCANFI v2 2025 rasters absent from data
  submodule (fresh scaffold at commit `731667f`), created acquisition blocker
  plan at `planning/phase-6-scanfi-acquisition-plan.md`, and prepared Phase 6
  contracts and skeleton artifacts that do not require raster content.
- Added source review for `biomass_inventory_business` (
  `metadata/source-reviews/biomass_inventory_business.md`) noting field
  inspection needed before archive decision.
- Added source review for `databasin_canada_forest_tenures` (
  `metadata/source-reviews/databasin_canada_forest_tenures.md`) noting member
  dataset URL, license, provenance, and FMU-boundary fit require resolution
  before materialization.
- Created Phase 6 real-sampled fixture directory at
  `metadata/ffcm-archive/prototype-inputs/bc-mini-scanfi-real-sampled/` with
  skeleton `diagnostic_inventory_cells.csv` (six planned fixture cells, correct
  column schema, placeholder values pending raster sampling) and `README.md`.
- Created Phase 6 validation memo skeleton at
  `planning/phase-6-validation-memo.md` with check tables and completion
  criteria.
- Updated ROADMAP.md Phase 6 section to reflect P6.0 blocker status and
  contracts completed.

## 2026-07-03

- Added the P5.5 Phase 5 decision memo and Phase 6 authorization table,
  allowing only tiny SCANFI diagnostic fixture materialization while blocking
  broad raw checkout, restricted NFI payloads, production assumptions, and
  national scaling.
- Added the P5.4 conceptual-alpha readiness surface, updated the forest
  inventory/yield gap register to reflect designed-but-not-materialized tiny
  real-sampling contracts, and kept Phase 6 materialization and production
  readiness gates explicitly open.
- Added the P5.3 tiny real-sampling validation contract, separating diagnostic
  acceptance checks for future sampled SCANFI fixture outputs from production
  calibration gates for residue yield, costs, climate predictors, NFI access,
  and benchmark validation.
- Added the P5.2 tiny SCANFI extraction contract, defining the five selected
  SCANFI v2 2025 source layers, planned DataLad raw/window/manifest paths,
  parent-repo derived-output boundary, nodata/sampling/checksum policies, and
  regression checks without materializing raster payloads.
- Added the P5.1 tiny BC real-sampling fixture-cell skeleton, defining six
  planned SCANFI raster-window cells that cover all current BC mini
  SCANFI+Gauthier spatial units and supply nodes without materializing raw
  rasters or sampled payloads.

## 2026-07-02

- Added the `v0.1.0a1` Conceptual Alpha release roadmap and opened Phase 5
  planning for a tiny public-safe SCANFI real-sampling fixture skeleton,
  connecting the Phase 4 real-input gates to release-bound Phases 6 through 8.
- Added a CLEWS-owned FreshForge materialization provider and workflow fixtures
  for initializing the `data` DataLad submodule and selectively materializing
  lightweight `metadata` and `manifests` paths through the FEMIC-style
  provider/overlay pattern.
- Added repo-root `.venv` bootstrap guidance requiring DataLad and FreshForge
  from the local virtual environment and `git-annex` as an OS-level
  prerequisite.
- Merged Phase 3 and the CLEWS FreshForge materialization workflow to `main`,
  closed the Phase 3 parent issue, and opened Phase 4 for real diagnostic
  SCANFI+Gauthier input materialization.
- Added the Phase 4 planning note, GitHub issue hierarchy, and
  `real-diagnostic-input-contract.csv` to define the first tiny real-input gate
  across SCANFI rasters, Gauthier predictors, NFI validation/access, residue
  yield, and cost calibration.
- Added a Phase 4 SCANFI diagnostic FreshForge materialization overlay and
  workflow targeting only `data/metadata/scanfi-diagnostic` and
  `data/manifests/scanfi-diagnostic`, with tests and docs confirming raw
  SCANFI rasters remain opt-in.
- Added `gauthier-predictor-access-gates.csv` to distinguish accepted
  diagnostic predictors from open access, license, climate, species
  composition, measured-volume, and NFI reference-pixel gates.
- Added `residue-cost-validation-policy-gates.csv` to keep logging residue,
  mill residue, cost calibration, market prices, and validation benchmarks as
  explicit production-acceptance gates rather than implicit diagnostic
  assumptions.
- Added the Phase 4 decision memo and completed the Phase 4 roadmap task
  checklist, recommending a follow-on tiny real-sampling implementation phase
  that keeps raw rasters and private data in the DataLad boundary.

## 2026-06-27

- Added the Gauthier et al. 2015 method as the primary yield-policy
  reproduction path, including a lightweight coefficient table, synthetic
  diagnostic evaluator fixture, candidate yield-rule output, and method input
  gap matrix.
- Added Phase 3 workflow scaffolding for diagnostic ws3 supply and yield
  replacement, including a dedicated phase planning note, roadmap task/subtask
  breakdown, feature-branch name, and GitHub issue hierarchy draft.
- Added P3.7 as a Phase 3 continuation, tightened CLEWS agent workflow notes
  around the UBC-FRESH roadmap/issue/branch pattern, and created child issue
  `#11` under parent issue `#2`.
- Added a SCANFI-compatible Gauthier yield-rule adapter, the
  `bc-mini-scanfi-gauthier-diagnostic` solved LP variant, and a four-lane BC
  mini comparison that preserves the existing LP contract while replacing log
  yield placeholders with diagnostic Gauthier method-reproduction values.

## 2026-06-26

- Added a tested `fresh_fibre.ws3_export` bridge from normalized ws3
  harvest-output rows to the FRESH `supply_offer` contract, plus a synthetic
  BC mini-network upstream fixture and generated comparison artifact.
- Added a generated ws3 export manifest with row counts and SHA-256 hashes for
  the normalized upstream table, adapter output, and downstream LP input.
- Added a real ws3 smoke-run bridge using the local editable `../ws3` clone,
  ws3's TSA24 clipped Woodstock example, and the existing `supply_offer`
  exporter.
- Added an explicit diagnostic `ws3_supply_crosswalk.csv` fixture and
  validation path for mapping ws3 smoke-run development types to FRESH spatial
  units and supply nodes.
- Added a repeatable `bc-mini-ws3-smoke` LP variant that swaps in real ws3
  smoke supply while preserving the stable synthetic BC mini fixture.
- Added generated comparison tables for objective, cost, market quantity, and
  pathway-flow deltas between the synthetic BC mini solve and ws3-smoke variant.
- Added a ws3 diagnostic supply replacement decision layer selecting SCANFI v2
  2025 subset as the first inventory candidate, keeping NFI standard reports as
  validation-only pending license review, and marking yield policy unresolved.
- Added a generated SCANFI v2 2025 diagnostic subset manifest fixture without
  downloading raw rasters, including an explicit missing-source flag for the
  north extrapolation mask.
- Added a tiny SCANFI-derived diagnostic inventory-cell fixture that maps
  synthetic proxy cells to BC mini supply nodes while preserving verified
  SCANFI layer provenance and explicitly marking values as unsampled proxies.
- Added a SCANFI diagnostic supply generator, synthetic placeholder yield-rule
  table, ws3-shaped harvest-output artifact, and solved BC mini SCANFI
  diagnostic LP variant.
- Added a three-way BC mini variant comparison surface covering synthetic,
  ws3-smoke, and SCANFI-diagnostic supply paths, with objective, supply,
  solution-summary, pathway-flow, and decision-memo outputs.

## 2026-06-25

- Added a dedicated FFCM archive reverse-engineering roadmap phase, planning
  brief, and lightweight metadata indexes for the transferred local archive:
  full file manifest, directory summary, curated document index, FCM evidence
  queue, and architecture crosswalk.
- Added a repeatable FCM configuration parser and generated normalized metadata
  tables for FMU supply, facilities, processing lines/flows, routes,
  transporters, commodities, markets, imports, and transload costs.
- Added a repeatable LP forensics summarizer and generated first-pass summaries
  for small report LP examples plus large basecase log and secondary
  log/residue allocation models.
- Added a repeatable FCM runtime dependency inventory and flagged CPLEX,
  lp_solve, database drivers, and GIS/visualization libraries as implementation
  evidence rather than FRESH runtime dependencies.
- Added an implementation-boundary matrix separating FFCM schemas and
  formulation evidence to preserve/adapt from engines, solvers, visualization
  runtime, database drivers, and license-sensitive workbooks to replace or
  avoid.
- Added an initial FRESH replacement architecture note, ws3-to-LP soft-link
  interface contract, and data-source disposition table for FFCM-derived
  prototype seeds versus production rebuild requirements.
- Scoped the first feasibility prototype as a BC diagnostic mini-network using
  synthetic or clearly labelled diagnostic ws3-shaped supply records feeding
  the downstream LP model.
- Downloaded the likely surviving gist notebook seed for the ws3-compatible
  network-flow model, extracted notebook code text/markdown/cell metadata, and
  documented its relationship to CIRRELT-2018-24 section 2.1.
- Added a rebuild plan, function inventory, and schema crosswalk for refactoring
  the recovered notebook's five-layer network-flow model into a clean FRESH
  module.
- Added a synthetic BC mini-network fixture and repeatable solver-independent
  graph builder that emits typed `src`, `dsp`, `cdt`, `prc`, and `snk` node/arc
  tables for the first FRESH soft-link prototype.
- Added a PuLP/CBC BC mini-network LP prototype, generated variable,
  constraint, objective, `solution_flow`, and `solution_summary` tables, and a
  repeatable validation script for bounds/pathway checks.
- Promoted the BC mini-network graph, LP solve, and validation logic into a
  reusable `fresh_fibre` Python package while preserving the archive-analysis
  script entrypoints as compatibility CLIs.
- Added typed `fresh_fibre.schema` adapters for core contract rows and rewired
  graph, LP, and validation modules to share CSV I/O, numeric parsing, and
  row-level model objects without changing generated output tables.
- Added `fresh_fibre.units` validation for canonical commodity units,
  cost/price unit bases, generated graph arc units, and technology conversion
  coefficient dimensions.
- Added lightweight unit and conversion registries covering current prototype
  units plus candidate `bdmt`, `t`, `kg`, `MWh`, and product-specific board/area
  units.
- Reworked the BC mini-network LP reporting path so `solution_flow` and
  `solution_summary` derive run, scenario, period, region, solver, and
  provenance metadata from fixture input tables instead of hard-coded values.
- Standardized generated CSV writes on LF line endings through the shared
  schema writer.
- Added `fresh_fibre.contract` validation against
  `fresh-interface-contract.csv`, including a generated BC mini-network
  contract-coverage audit table.
- Added stdlib regression tests for the BC mini-network graph, LP solve,
  contract coverage, unit registry, and negative validation cases.
- Added the BC mini-network decision memo and gap register, recommending an
  independent FRESH implementation informed by selected FFCM schemas and
  formulation concepts rather than a port of the FCM runtime.
- Completed first-pass National Road Network triage: inventoried all 13
  province/territory GeoPackage ZIP packages and all 13 shapefile ZIP packages,
  recorded HTTP package sizes and release validity/version notes, accepted NRN
  as a coarse national haul-distance baseline, and flagged jurisdiction-specific
  forest/resource road layers as mandatory follow-up before operational access
  modelling.

## 2026-06-24

- Bootstrapped the CLEWs-C2070 FRESH parent repository with operating notes,
  README, roadmap, data repository runbook, Tyler onboarding brief, and initial
  metadata inventory templates.
- Created and linked the `UBC-FRESH/clews-c2070-fresh-data` DataLad repository
  as the parent repo's `data` submodule, configured the `arbutus-s3` git-annex
  special remote, uploaded a tiny annexed smoke artifact, and verified retrieval
  from a clean clone.
- Added the first national source-discovery triage queue, verified Open
  Government Licence/resource metadata for the highest-priority national layers
  where available, and opened GitHub issue `#1` to govern P1.2 source triage.
- Added `pre_canlad_v2` as a high-priority disturbance candidate after the user
  flagged the recent CanLaD v2 release, and updated the CanLaD triage notes to
  distinguish the 1985-2024 `v1.1` package from the separate pre-1985 `v2`
  companion dataset.
- Completed first-pass SCANFI v2 source triage: inventoried the 420-file
  public directory, recorded the approximate 312 GB package size, generated a
  lightweight file manifest, and recommended a subset-first DataLad mirroring
  strategy.
- Completed first-pass NFI standard reports triage: parsed public report links,
  recorded 270 CSV summary tables across four reporting geographies, and flagged
  the source for license review because NFI notices do not use Open Government
  Licence language.
- Completed first-pass CanLaD and Pre-CanLaD v2 triage: flagged CanLaD for
  access resolution because README-named raster payloads were not publicly
  reachable, and accepted Pre-CanLaD v2 as a manageable companion disturbance
  dataset pending PI approval to mirror.