# WS4 119 Mm3 on the audited v2 operational subset

**Status:** flagged diagnostic. Not a validated national yield, AAC, policy
supply, legal THLB, investment case, official OSeCAN change, or chain v5.1
revision.

**Strict applicability reclassification (v4.2):** the v2 operational set is
now 98 curves, with 142 review-required, 214 excluded, and 705 no-model.
The prior 273-curve WS4 result in this document is **stale and must be
re-run** on the corrected operational set before use. The old 29.5% WS4-area
and delta values are retained only as prior-result provenance.

## 1. Audited source policy

- Audit commit: `d564bc6`; basis: `v2_potential`.
- `v2_operational` is used only for BC/QC curves in the 273
  audited operational subset and for transfer-province curves that pass their
  own no-regression/no-unsupported rules.
- Excluded BC/QC curves, no-level curves, regression-flagged curves, and
  unsupported curves use **raw RSYC**.
- Withheld is available as a fail-closed option; no cell was withheld.
- Archived provenance only: v1 experimental outputs remain in their committed
  dataset; they are not used in this diagnostic or any validation comparison.

| Disposition | Curves | BC | QC | Area Mha |
|---|---|---|---|---|
| operational (v2_potential include_flagged) | 273 | 160 | 113 | 53.807 |
| excluded (v2_potential exclude_operational) | 214 | 137 | 77 | 40.270 |

Exclusion reasons: invalid_zero_extrapolated_rounding: 6, model_excluded:invalid_zero_in_fitted_range: 192, model_excluded:juvenile_ratio_extreme_harmful: 16.

## 2. Source mix

| Scope | v2_operational | v2_core | v2_transfer | raw_rsyc | withheld |
|---|---|---|---|---|---|
| Global cells | 1,713 | 273 | 1,440 | 2,235 | 0 |
| Global area share | 41.67% | 12.74% | 28.93% | 58.33% | 0.00% |
| WS4-mapped cells | 1,104 | 153 | 951 | 1,619 | 0 |
| WS4-mapped area share | 29.53% | 8.83% | 20.70% | 70.47% | 0.00% |

- The audit removes 111 WS4-mapped v2 cells
  (41.65% -> 29.53%
  of WS4-mapped area). Global v2 area falls from
  51.20%
  to 41.67%.
- Flags in the audited WS4-mapped cells: regression 763
  rows (37.48% area), no-level
  185 rows, SCANFI-unsupported 37
  rows. All use raw RSYC.
- V100 is not preserved: corrected vs raw max 768.440304
  m3/ha, mean 33.495459 m3/ha,
  379 of 718 curves above 0.01 m3/ha.
- National holdout failed; QC delay/hump and no-model coverage remain. BC core
  and ON fallback remain flagged.

## 3. Audited v2/raw versus all-raw RSYC

### Sustainable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Audited | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 119,040,196.499731 | 119,028,772.524168 | -11,423.975563 | -0.0096% |
| annual_max_m3 | m3/yr | 122,452,006.950946 | 122,155,132.385871 | -296,874.565075 | -0.2424% |
| annual_mean_m3 | m3/yr | 119,877,856.917964 | 120,020,223.068733 | +142,366.150770 | +0.1188% |
| annual_cv | fraction | 0.008408 | 0.008390 | -0.000018 | -0.2164% |
| period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| selected_blocks | blocks | 312,625.000000 | 236,953.000000 | -75,672.000000 | -24.2054% |
| selected_area_ha | ha | 83,309,366.610000 | 72,332,488.080000 | -10,976,878.530000 | -13.1760% |

| Province | Raw Mm3/yr | Audited Mm3/yr | Delta Mm3/yr | Delta % |
|---|---|---|---|---|
| CAN | 118.977339 | 118.977339 | +0.000000 | +0.0000% |
| AB | 22.787781 | 22.750368 | -0.037413 | -0.1642% |
| BC | 39.680871 | 39.638816 | -0.042054 | -0.1060% |
| MB | 1.211493 | 1.157320 | -0.054172 | -4.4715% |
| NB | 6.202322 | 6.195235 | -0.007087 | -0.1143% |
| NL | 1.453098 | 1.459068 | +0.005970 | +0.4109% |
| NS | 2.709273 | 2.718548 | +0.009275 | +0.3423% |
| NT | 0.038984 | 0.037403 | -0.001581 | -4.0556% |
| NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| ON | 13.454206 | 13.546389 | +0.092183 | +0.6852% |
| PE | 0.302563 | 0.305398 | +0.002836 | +0.9373% |
| QC | 26.604261 | 26.634940 | +0.030679 | +0.1153% |
| SK | 4.488007 | 4.489379 | +0.001372 | +0.0306% |
| YT | 0.044481 | 0.044473 | -0.000008 | -0.0178% |

### Operable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Audited | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 97,678,239.435455 | 96,337,679.520395 | -1,340,559.915060 | -1.3724% |
| annual_max_m3 | m3/yr | 122,964,664.673125 | 123,236,369.539020 | +271,704.865895 | +0.2210% |
| annual_mean_m3 | m3/yr | 113,090,479.701327 | 111,923,017.188368 | -1,167,462.512959 | -1.0323% |
| annual_cv | fraction | 0.071382 | 0.077275 | +0.005894 | +8.2568% |
| period_shortfall_m3 | m3 | 630,980,455.164776 | 763,563,829.134209 | +132,583,373.969433 | +21.0123% |
| selected_blocks | blocks | 351,067.000000 | 287,875.000000 | -63,192.000000 | -18.0000% |
| selected_area_ha | ha | 76,527,369.180000 | 66,888,978.750000 | -9,638,390.430000 | -12.5947% |
| province_shortfall_m3 | m3 | 758,443,838.947046 | 899,798,857.599240 | +141,355,018.652194 | +18.6375% |
| max_nominal_control_m3 | m3/yr | 67,618,616.861502 | 81,689,149.555149 | +14,070,532.693647 | +20.8087% |
| max_operable_harvest_m3 | m3/yr | 68,463,420.889013 | 83,785,648.405783 | +15,322,227.516770 | +22.3802% |

No target is forced; provincial shortfalls are retained. The operable landbase
is the unchanged share-based `screen_core30` proxy, not legal THLB, a slope
screen, or a road/tenure overlay.

### Chain residues and product shares

| Section | Basis | Metric | Unit | Raw | Audited | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | -0.000000 | -0.0000% |
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,789.235149 | 37,529,647.847997 | -8,141.387152 | -0.0217% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,592.607596 | 12,100,658.550580 | +2,065.942985 | +0.0171% |
| sustainable | sustainable_119m | process_residue_pj | PJ | 498.576196 | 498.568084 | -0.008112 | -0.0016% |
| sustainable | sustainable_119m | harvest_residue_gross_pj | PJ | 446.393568 | 446.518751 | +0.125184 | +0.0280% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 944.969764 | 945.086835 | +0.117071 | +0.0124% |
| sustainable | sustainable_119m | solid_product_share_of_harvest | fraction | 0.315504 | 0.315435 | -0.000068 | -0.0217% |
| sustainable | sustainable_119m | pulp_odt_per_m3 | odt/m3 | 0.101688 | 0.101706 | +0.000017 | +0.0171% |
| operable | operable_119m | harvest_m3 | m3 | 119,090,852.014442 | 119,228,613.549090 | +137,761.534648 | +0.1157% |
| operable | operable_119m | solid_product_m3 | m3 | 37,724,357.446509 | 37,770,640.850553 | +46,283.404045 | +0.1227% |
| operable | operable_119m | pulp_product_odt | odt | 12,069,947.163582 | 12,084,773.012058 | +14,825.848476 | +0.1228% |
| operable | operable_119m | process_residue_pj | PJ | 499.220754 | 499.816034 | +0.595280 | +0.1192% |
| operable | operable_119m | harvest_residue_gross_pj | PJ | 445.000153 | 445.377160 | +0.377008 | +0.0847% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.220907 | 945.193194 | +0.972287 | +0.1030% |
| operable | operable_119m | solid_product_share_of_harvest | fraction | 0.316770 | 0.316792 | +0.000022 | +0.0070% |
| operable | operable_119m | pulp_odt_per_m3 | odt/m3 | 0.101351 | 0.101358 | +0.000007 | +0.0071% |

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` uses the same harvest denominator. The sustainable primary
basis is the achieved 100-year average scaled to 118,977,339.1 m3/yr; the
operable primary basis is the first-period annual average.

### OSeCAN outputs

| Section | Basis | Stream | Availability | Raw PJ | Audited PJ | Delta |
|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest | harvest_recovery_035 | 156.237749 | 156.281563 | +0.043814 |
| sustainable | sustainable_119m | harvest | harvest_recovery_060 | 267.836141 | 267.911251 | +0.075110 |
| sustainable | sustainable_119m | harvest | harvest_recovery_075 | 334.795176 | 334.889063 | +0.093888 |
| sustainable | sustainable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_119m | process | process_availability_025 | 124.644049 | 124.642021 | -0.002028 |
| sustainable | sustainable_119m | process | process_availability_050 | 249.288098 | 249.284042 | -0.004056 |
| sustainable | sustainable_119m | process | process_availability_075 | 373.932147 | 373.926063 | -0.006084 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_035 | 157.420284 | 157.651433 | +0.231150 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_060 | 269.863344 | 270.259600 | +0.396256 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_075 | 337.329179 | 337.824500 | +0.495321 |
| sustainable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_achieved | process | process_availability_025 | 125.587457 | 125.734558 | +0.147101 |
| sustainable | sustainable_achieved | process | process_availability_050 | 251.174914 | 251.469116 | +0.294202 |
| sustainable | sustainable_achieved | process | process_availability_075 | 376.762372 | 377.203675 | +0.441303 |
| operable | operable_119m | harvest | harvest_recovery_035 | 155.750053 | 155.882006 | +0.131953 |
| operable | operable_119m | harvest | harvest_recovery_060 | 267.000092 | 267.226296 | +0.226205 |
| operable | operable_119m | harvest | harvest_recovery_075 | 333.750114 | 334.032870 | +0.282756 |
| operable | operable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | operable_119m | process | process_availability_025 | 124.805189 | 124.954008 | +0.148820 |
| operable | operable_119m | process | process_availability_050 | 249.610377 | 249.908017 | +0.297640 |
| operable | operable_119m | process | process_availability_075 | 374.415566 | 374.862025 | +0.446460 |
| operable | sustainable_achieved | harvest | harvest_recovery_035 | 146.010320 | 144.090744 | -1.919576 |
| operable | sustainable_achieved | harvest | harvest_recovery_060 | 250.303406 | 247.012704 | -3.290702 |
| operable | sustainable_achieved | harvest | harvest_recovery_075 | 312.879258 | 308.765880 | -4.113378 |
| operable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | sustainable_achieved | process | process_availability_025 | 118.675837 | 117.502932 | -1.172905 |
| operable | sustainable_achieved | process | process_availability_050 | 237.351675 | 235.005865 | -2.345810 |
| operable | sustainable_achieved | process | process_availability_075 | 356.027512 | 352.508797 | -3.518715 |

| Section | Stream | Availability | Metric | Raw | Audited |
|---|---|---|---|---|---|
| sustainable | harvest | harvest_recovery_035 | tier_primary | T4 | T4 |
| sustainable | harvest | harvest_recovery_035 | tier_secondary | T4 | T4 |
| sustainable | harvest | harvest_recovery_060 | tier_primary | above_T4 | above_T4 |
| sustainable | harvest | harvest_recovery_060 | tier_secondary | above_T4 | above_T4 |
| sustainable | harvest | harvest_recovery_075 | tier_primary | above_T4 | above_T4 |
| sustainable | harvest | harvest_recovery_075 | tier_secondary | above_T4 | above_T4 |
| sustainable | process | process_availability_000 | tier_primary | T1 | T1 |
| sustainable | process | process_availability_000 | tier_secondary | T1 | T1 |
| sustainable | process | process_availability_025 | tier_primary | T3 | T3 |
| sustainable | process | process_availability_025 | tier_secondary | T3 | T3 |
| sustainable | process | process_availability_050 | tier_primary | above_T4 | above_T4 |
| sustainable | process | process_availability_050 | tier_secondary | above_T4 | above_T4 |
| sustainable | process | process_availability_075 | tier_primary | above_T4 | above_T4 |
| sustainable | process | process_availability_075 | tier_secondary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_035 | tier_primary | T4 | T4 |
| operable | harvest | harvest_recovery_035 | tier_secondary | T3 | T3 |
| operable | harvest | harvest_recovery_060 | tier_primary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_060 | tier_secondary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_075 | tier_primary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_075 | tier_secondary | above_T4 | above_T4 |
| operable | process | process_availability_000 | tier_primary | T1 | T1 |
| operable | process | process_availability_000 | tier_secondary | T1 | T1 |
| operable | process | process_availability_025 | tier_primary | T3 | T3 |
| operable | process | process_availability_025 | tier_secondary | T3 | T3 |
| operable | process | process_availability_050 | tier_primary | above_T4 | above_T4 |
| operable | process | process_availability_050 | tier_secondary | above_T4 | above_T4 |
| operable | process | process_availability_075 | tier_primary | above_T4 | above_T4 |
| operable | process | process_availability_075 | tier_secondary | above_T4 | above_T4 |

## 4. Effect of excluding the 214 defect curves

Audited versus the pre-audit v2/raw mix:

| Section | Metric | Unit | Pre-audit | Audited | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | m3/yr | 119,059,146.812853 | 119,028,772.524168 | -30,374.288685 | -0.0255% |
| sustainable | annual_max_m3 | m3/yr | 122,148,608.017069 | 122,155,132.385871 | +6,524.368802 | +0.0053% |
| sustainable | annual_mean_m3 | m3/yr | 119,959,205.616138 | 120,020,223.068733 | +61,017.452596 | +0.0509% |
| sustainable | annual_cv | fraction | 0.007136 | 0.008390 | +0.001253 | +17.5583% |
| sustainable | period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | blocks | 237,174.000000 | 236,953.000000 | -221.000000 | -0.0932% |
| sustainable | selected_area_ha | ha | 72,664,441.650000 | 72,332,488.080000 | -331,953.570000 | -0.4568% |
| operable | annual_min_m3 | m3/yr | 95,695,510.047007 | 96,337,679.520395 | +642,169.473388 | +0.6711% |
| operable | annual_max_m3 | m3/yr | 123,265,798.774185 | 123,236,369.539020 | -29,429.235164 | -0.0239% |
| operable | annual_mean_m3 | m3/yr | 110,957,448.357233 | 111,923,017.188368 | +965,568.831135 | +0.8702% |
| operable | annual_cv | fraction | 0.078758 | 0.077275 | -0.001483 | -1.8826% |
| operable | period_shortfall_m3 | m3 | 858,196,541.109959 | 763,563,829.134209 | -94,632,711.975750 | -11.0269% |
| operable | selected_blocks | blocks | 285,382.000000 | 287,875.000000 | +2,493.000000 | +0.8736% |
| operable | selected_area_ha | ha | 66,407,695.650000 | 66,888,978.750000 | +481,283.100000 | +0.7247% |
| operable | province_shortfall_m3 | m3 | 983,126,263.489616 | 899,798,857.599240 | -83,327,405.890376 | -8.4758% |
| operable | max_nominal_control_m3 | m3/yr | 78,676,275.339667 | 81,689,149.555149 | +3,012,874.215482 | +3.8295% |
| operable | max_operable_harvest_m3 | m3/yr | 79,600,029.914286 | 83,785,648.405783 | +4,185,618.491498 | +5.2583% |

| Section | Basis | Metric | Unit | Pre-audit | Audited | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,540,516.849810 | 37,529,647.847997 | -10,869.001813 | -0.0290% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,097,246.677982 | 12,100,658.550580 | +3,411.872599 | +0.0282% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 945.017262 | 945.086835 | +0.069574 | +0.0074% |
| operable | operable_119m | solid_product_m3 | m3 | 37,750,327.447766 | 37,770,640.850553 | +20,313.402787 | +0.0538% |
| operable | operable_119m | pulp_product_odt | odt | 12,076,261.728031 | 12,084,773.012058 | +8,511.284027 | +0.0705% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.679364 | 945.193194 | +0.513830 | +0.0544% |

Excluding the defects materially reduces v2 coverage and changes the operable
diagnostic: the pre-audit mix had higher v2 area, while the audited mix has a
higher operable mean and a lower period shortfall. Sustainable totals move much
less. The audit therefore matters most for the operable and maximum-level
diagnostics.

## 5. Integrity

- WS4 validate: `Dataset is valid → /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/tmp/ws4_v2_operational/dataset_audited`.
- Official OSeCAN unchanged: `True`
  (146 files, SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`).
- Chain v5.1 unchanged: `True`
  (SHA-256 `b43b34ce4b52f544cc47abf5cfeb88788161060c3a829b68bb89610ddc99743f`).
- No unexpected deletions: `True`.
- v2 source commit: `263e661`; audit commit
  `d564bc6`.

## 6. Interpretation

The audited diagnostic is still meaningful as a bounded operational-curve
sensitivity: about 29.5% of WS4-mapped area
is v2 operational and the rest is raw RSYC. The exclusion of zero-volume,
harmful-juvenile, and strict hard-unusable curves reduces v2 coverage and
raises the operable maximum, but it does not turn the prototype into a
national yield or an AAC. No production, policy, or official OSeCAN claim is
made.
