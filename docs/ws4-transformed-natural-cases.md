# WS4 sustainable and operable cases on natural-only RSYC curves

**Artifact:** `ws4_transformed_natural_cases` **Version:** 1.0.0

**Status:** pass. The managed-basis
`national-transformed-supply-ws4-v1` release is superseded and quarantined for
total-volume use. The 100/119/150 Mm3/yr sustainable and operable cases were
rerun on a natural-only dataset. All outputs are model estimates, not AACs,
policy supply, tenure plans, legal THLB determinations, official OSeCAN changes,
or national claims.

**Labels:** `model_estimate=true`, `observed=false`, `policy_grade=false`,
`national_claim=false`, `ws4_derived=true`, `sustainable_schedule=true`,
`transformed_curves=true`, `natural_5param_only=true`,
`managed_basis_quarantined=true`, `official_osecan_changed=false`,
`chain_v51_unchanged=true`.

## 1. Diagnosis and quarantine

All 1,926 `managed_extended` curves in
`data/derived/national/rsyc_transform_v1/curve_metadata.csv` are basis
artifacts. The QC BFEC donor is a managed AAC-like net merchantable volume, not
a VDYP/RSYC total volume: it is flat by age 45-50, its alpha (~0.15) maps stand
age 13 to raw age ~42, and same-age volume is 2.6-3.2x the raw RSYC curve.
They are labelled, not deleted:

| Field | Managed rows | Natural rows |
|---|---:|---:|
| Curves | 1,926 | 2,022 |
| `basis_mismatch` | 1,926 true | 0 true |
| `usable_total_volume` | 0 true | 2,022 true |
| `comparable_total_volume` | 0 true | 2,022 true |

Provenance columns (`transform_class`, `donor_class_id`, `donor_rule`,
`policy_rule`, `cmai_*`) are retained. The old transformed dataset, old
schedules, and old OSeCAN tables are retained and labelled superseded.

## 2. Corrected natural-only dataset

- Dataset: `data/derived/ws4/scanfi-national-990m-transformed-natural/dataset`.
- Curve library: `data/derived/national/rsyc_transform_natural_v1/`.
- The natural library rebuilds all 3,948 RSYC cells with BC
  `natural_5param` donors and preserves raw V100. The
  1,926 managed-basis source cells
  are replaced by natural donors.
- WS4 mapping: 718 of
  719 referenced curves (curve 1 is
  unreferenced and unchanged), 718 model ids,
  2,799 tracks.
- V100 maximum absolute error:
  0.000500 m3/ha (tolerance
  0.01 m3/ha).
- `ws4 validate`: `Dataset is valid`.
- Ages: 0 = 0, 1-200 = natural transformed volume, 201-600 = age-200 value held
  flat.
- Managed tracks use the same natural curve as natural tracks; there is no
  planting response.

## 3. Sustainable 100/119/150 Mm3/yr

| Case | Target Mm3/yr | Annual min | Annual max | Annual mean | CV | Period shortfall Mm3 | Sustained | Blocks | Area Mha | Reharvests | Mean rotation yr |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 100m | 100.000000 | 99.7850 | 106.7019 | 101.6670 | 0.020148 | 0.0000 | True | 164,139 | 46.813 | 0 | 109.85 |
| 119m | 118.977339 | 118.8756 | 124.6452 | 120.5726 | 0.013894 | 0.0000 | True | 204,771 | 55.071 | 0 | 110.03 |
| 150m | 150.000000 | 149.9350 | 162.5736 | 153.4328 | 0.023291 | 0.0000 | True | 245,380 | 72.380 | 0 | 110.32 |

All three full-forest cases meet every 10-year period target with zero
national period shortfall. The 100 Mm3 case has an annual floor residual
(annual minimum 99.7850 Mm3/yr,
0.2150 Mm3 below the
nominal annual rate) while its minimum period remains above the period target;
this is reported, not forced. Whole blocks are selected oldest-first,
volume-aware, never split, never scaled, and never harvested below rotation.

## 4. Chain versus frozen v5.1

| Case | Metric | Unit | v5.1 | Primary | Delta % | Achieved | Delta % |
|---|---|---|---|---|---|---|---|
| 100m | harvest_m3 | m3 | 100,000,000.100000 | 100,006,025.448605 | +0.0060% | 101,667,010.420846 | +1.6670% |
| 100m | solid_product_m3 | m3 | 31,692,807.151334 | 32,822,684.951997 | +3.5651% | 32,324,084.503968 | +1.9919% |
| 100m | pulp_product_odt | odt | 10,136,702.863917 | 9,769,891.609953 | -3.6186% | 10,253,207.317882 | +1.1493% |
| 100m | process_residue_pj | PJ | 419.238018 | 420.247421 | +0.2408% | 426.205814 | +1.6620% |
| 100m | harvest_residue_gross_pj | PJ | 373.243923 | 366.852851 | -1.7123% | 380.196411 | +1.8627% |
| 100m | total_residue_gross_pj | PJ | 792.481942 | 787.100272 | -0.6791% | 806.402225 | +1.7565% |
| 119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | +0.0000% | 120,572,612.537194 | +1.3408% |
| 119m | solid_product_m3 | m3 | 37,673,626.761068 | 37,824,332.616873 | +0.4000% | 38,331,489.303681 | +1.7462% |
| 119m | pulp_product_odt | odt | 12,066,311.269557 | 12,007,149.184548 | -0.4903% | 12,168,143.591512 | +0.8439% |
| 119m | process_residue_pj | PJ | 498.750917 | 498.832397 | +0.0163% | 505.520848 | +1.3574% |
| 119m | harvest_residue_gross_pj | PJ | 444.410766 | 444.298245 | -0.0253% | 450.255490 | +1.3152% |
| 119m | total_residue_gross_pj | PJ | 943.161683 | 943.130642 | -0.0033% | 955.776338 | +1.3375% |
| 150m | harvest_m3 | m3 | 150,000,000.200000 | 150,002,502.201248 | +0.0017% | 153,432,833.321506 | +2.2886% |
| 150m | solid_product_m3 | m3 | 46,136,665.718213 | 47,909,896.107021 | +3.8434% | 47,420,956.097699 | +2.7837% |
| 150m | pulp_product_odt | odt | 15,550,881.011045 | 15,016,943.254881 | -3.4335% | 15,824,540.216214 | +1.7598% |
| 150m | process_residue_pj | PJ | 626.865219 | 628.605682 | +0.2776% | 641.358371 | +2.3120% |
| 150m | harvest_residue_gross_pj | PJ | 573.125413 | 558.517720 | -2.5488% | 584.616790 | +2.0050% |
| 150m | total_residue_gross_pj | PJ | 1,199.990632 | 1,187.123402 | -1.0723% | 1,225.975161 | +2.1654% |

The 100/150 primary basis is the first-period annual average; the 119 primary
basis is the 100-year achieved average scaled to the frozen 118,977,339.1
m3/yr control, matching the prior 119 Mm3 comparison. The achieved basis is
the unscaled 100-year average. Full 22-metric tables are in
`comparison_sustainable_vs_v51.csv` and each case `chain` directory.

## 5. Operable 100/119/150 Mm3/yr

| Case | Target | Annual min | Annual max | Annual mean | Period shortfall | Province shortfall | Sustained | Covered sustained | Blocks | Area Mha | Max nominal | Max operable | Shortfall provinces |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 100m | 100.000000 | 73.0999 | 99.4616 | 86.9061 | 1,309.3890 | 1,418.8131 | False | False | 172,210 | 38.957 | 0.0269 | 0.0713 | QC, NB, SK, NS, NL, PE |
| 119m | 118.977339 | 80.5863 | 125.4384 | 100.5362 | 1,844.1182 | 2,056.0731 | False | False | 198,844 | 44.636 | 0.0321 | 0.0755 | QC, NB, SK, NS, NL, AB, PE, MB |
| 150m | 150.000000 | 88.1912 | 128.7428 | 111.2426 | 3,875.7402 | 3,957.6383 | False | False | 221,091 | 49.773 | 0.0404 | 0.0826 | QC, AB, SK, NB, NS, NL, ON, PE, MB |

The operable landbase is the unchanged `screen_core30` province-share mask:
370,752 blocks,
75.374 Mha. It is
an area-share proxy, not a legal THLB, slope screen, or spatial road overlay.
None of the three operable cases is sustained; provincial shortfalls are
retained, the cross-province fallback is disabled, and no target is forced.

| Case | Max nominal Mm3/yr | Max operable Mm3/yr | No operable coverage | Initial eligibility gap | Nominal adequacy shortfalls |
|---|---|---|---|---|---|
| 100m | 0.0269 | 0.0713 | PE, NU | NS P0-1 (first P2, eligible P0 0.0000) | QC, NB, SK, NL, NS |
| 119m | 0.0321 | 0.0755 | PE, NU | NS P0-1 (first P2, eligible P0 0.0000) | QC, NB, SK, NL, AB, NS, MB |
| 150m | 0.0404 | 0.0826 | PE, NU | NS P0-1 (first P2, eligible P0 0.0000) | QC, AB, SK, NB, NL, NS, ON, MB |

The max-sustainable rule has three parts. First, PE and NU have no operable
tenure/mask coverage and are excluded from the common-control requirement; they
are reported as `no_operable_coverage`, not as zero harvest. Second, a covered
province whose first operable block reaches rotation after period 0 is tested
from its first eligible period; earlier periods are reported as an initial
eligibility gap and do not collapse the maximum. Third, from the first eligible
period onward the unchanged per-period even-flow target remains binding,
including positive-but-insufficient volume and zero volume caused by earlier
harvest. Rotation is never relaxed.

NS is the zero-period-0 province: its operable blocks first reach rotation in
period 2, so its periods 0-1 gap is 23.88 Mm3 per period at the 119 Mm3
control and is reported rather than used to force the maximum to zero. The
remaining cap is real, not a search artifact: NB has one eligible operable
block at period 0 with 0.016 Mm3 of eligible volume against a 62.35 Mm3 period
target at the 119 Mm3 control. That single block limits the strict common
control to roughly 0.03 Mm3/yr. Treating NB's one block as zero eligibility or
relaxing its fixed share would be a different, unapproved policy change.
Per-province evidence for every case is in
`max_sustainable_by_province.csv` under each case directory and in
`operable_eligibility_by_province.csv`.

## 6. OSeCAN handoff

- Sustainable: frozen v5.1 21/21 (`frozen_21_of_21=true`); 100m primary 7/7, achieved 7/7; 119m primary 7/7, achieved 7/7; 150m primary 7/7, achieved 7/7.
- Operable: frozen v5.1 21/21 (`frozen_21_of_21=true`); 100m primary 4/7, achieved 5/7; 119m primary 3/7, achieved 3/7; 150m primary 5/7, achieved 5/7.

The official OSeCAN tree is unchanged in both builds:
`sustainable=True`,
`operable=True`. The 21/21 checks are the
frozen v5.1 reference positions evaluated with the frozen handoff inputs; the
7/7 checks are each case's tier positions. Changed positions are findings from
the natural harvest totals, not an official OSeCAN change.

## 7. CMAI diagnostics for the corrected natural curves

| Subset | Group | n | Area Mha | Natural CMAI median | Natural CMAI age | Raw CMAI median | Expected floor | Natural >= floor | Raw >= floor |
|---|---|---|---|---|---|---|---|---|---|
| overall | conifer | 3,393 | 339.826 | 0.950 | 111 | 2.266 | 1.25 | 35.6% | 79.6% |
| area_weighted | conifer | 3,393 | 339.826 | 1.084 | 154 | 1.813 | 1.25 | 35.6% | 79.6% |
| bc | conifer | 420 | 60.088 | 2.309 | 111 | 6.000 | 1.25 | 84.5% | 99.5% |
| productive_raw | conifer | 2,700 | 241.922 | 1.175 | 111 | 2.782 | 1.25 | 44.8% | 100.0% |
| productive_v100_q50 | conifer | 1,699 | 178.027 | 1.584 | 111 | 3.867 | 1.25 | 71.2% | 100.0% |
| productive_v100_q75 | conifer | 859 | 91.019 | 2.048 | 111 | 5.107 | 1.25 | 100.0% | 100.0% |
| overall | deciduous | 555 | 82.650 | 1.114 | 119 | 2.119 | 1.75 | 26.8% | 59.5% |
| area_weighted | deciduous | 555 | 82.650 | 1.761 | 119 | 3.349 | 1.75 | 26.8% | 59.5% |
| bc | deciduous | 65 | 6.520 | 2.357 | 119 | 4.151 | 1.75 | 75.4% | 96.9% |
| productive_raw | deciduous | 330 | 73.490 | 1.641 | 119 | 3.103 | 1.75 | 45.2% | 100.0% |
| productive_v100_q50 | deciduous | 278 | 69.803 | 1.829 | 119 | 3.426 | 1.75 | 53.6% | 100.0% |
| productive_v100_q75 | deciduous | 139 | 40.185 | 2.136 | 119 | 4.024 | 1.75 | 100.0% | 100.0% |
| ws4_model_area_weighted | all | 1,575 | 422.476 | 1.217 | 130 | n/a | n/a | n/a | n/a |

`overall` is the unweighted cell-curve median. `area_weighted` weights cells by
RSYC area. `bc` is the BC subset. `productive_raw` uses the subset whose raw
RSYC CMAI is at or above the expected floor (conifer 1.25, deciduous 1.75
m3/ha/yr). `productive_v100_q50` and `productive_v100_q75` use the upper half
and upper quartile of raw V100 within each broad group as stand-productivity
proxies. `ws4_model_area_weighted` is the 718 model curves weighted by model
area.

The overall medians are low because northern low-productivity curves dominate
the curve count. Area weighting raises the conifer median to
1.084
m3/ha/yr and the deciduous median to
1.761.
BC medians are
2.309
(conifer) and
2.357
(deciduous). The upper-quartile V100 productive subsets reach
2.048
and
2.136,
inside the expected natural ranges. The `productive_raw` subset sits lower
because raw RSYC CMAI is itself an early-age artifact; that is the defect the
transform repairs.

## 8. Correction effect versus the quarantined managed-basis feed

- Sustainable schedule deltas and operable deltas versus the old managed-basis
  transformed cases are in
  `comparison_sustainable_natural_vs_managed_basis.csv` and
  `comparison_operable_natural_vs_managed_basis.csv`.
- Comparisons versus the original RSYC curves are in
  `comparison_sustainable_natural_vs_original_curves.csv` and
  `comparison_operable_natural_vs_original_curves.csv`.
- The old managed-basis rows are retained, labelled, and never used as total
  volume.

## 9. Integrity and artifacts

| Check | Value |
|---|---|
| Frozen chain v5.1 unchanged | `True` |
| Official OSeCAN unchanged | `True` |
| Original 990 m dataset unchanged | `True` |
| Old transformed dataset unchanged | `True` |
| No unexpected deletion | `True` |
| No under-rotation harvest | `True` |
| Mask matches original | `True` |

Artifacts:

- Natural curve library:
  `data/derived/national/rsyc_transform_natural_v1/`.
- Corrected dataset:
  `data/derived/ws4/scanfi-national-990m-transformed-natural/`.
- Schedules and chains:
  `data/derived/national/facilities/ws4_transformed_natural_cases/`.
- OSeCAN handoffs:
  `data/derived/national/facilities/ws4_transformed_natural_cases/osecan/`.
- Data submodule commit: `(recorded in the data submodule)`.

## 10. Reproduce

```bash
.venv/bin/python -m scripts.national.quarantine_managed_basis
.venv/bin/python -m scripts.national.build_rsyc_transform_natural_v1
.venv-ws4/bin/python -m workflows.national.facilities.ws4_transformed_natural_dataset
.venv-ws4/bin/python -m workflows.national.facilities.ws4_transformed_natural_cases
.venv/bin/python -m pytest tests/test_ws4_transformed_natural_cases.py -q
```

## 11. Limitations and non-claims

- RSYC is a total-volume curve. The natural transform repairs shape and
  preserves V100; it is not a merchantable-volume conversion.
- Natural donor shapes are matched by ecoprovince, ecozone, then BC species
  group. Eastern provinces without a local natural donor use the BC province
  fallback; provenance records the distance.
- The full-forest cases use the whole 411.25 Mha estate with no operability,
  tenure, road, slope, or mill-capacity screen. The operable cases use an
  area-share proxy with no legal THLB, national slope DEM, or spatial
  road/tenure overlay.
- These schedules are model estimates, not AACs, policy supply, or investment
  cases. No national supply claim is made.
