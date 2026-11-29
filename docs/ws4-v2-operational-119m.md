# WS4 119 Mm3 on local plus pre-registered validated-donor curves

**Status:** flagged diagnostic. Not a validated national yield, AAC, policy supply, legal THLB, investment case, official OSeCAN change, or chain v5.1 revision.

## 1. Applicability set

- Local calibration commit: `1885c0d`; source: `tmp/v2_local_calibration/v2_status_local.json`.
- Operational **446** = local **194** + validated donor **252** (BC 163, QC 283).
- Review-required **207**; excluded **0**; no-model **506**.
- Review reasons: donor_fit_quality 5, donor_tier_gate 147, fit_quality 28, level_plausibility 5, strict_comparison_gate 22.
- Donor tier is fixed and pre-registered: n>=20, bins>=5, median |log bias|<=0.15, within +/-20%>=0.75, quality ok, label confidence high/medium, and no >2x local-level contradiction.
- UID 1023 remains `no_model / no_species_points`; no cross-species forcing.
- `v2_operational` is used for local and validated-donor curves plus transfer-province curves that pass their own gate. Weak donors, review, no-model, no-level, regression and unsupported curves use raw RSYC. No v1 is used.

| Disposition | Curves | BC | QC | Area Mha |
|---|---|---|---|---|
| operational_local | 194 | 72 | 122 | 21.876 |
| operational_donor | 252 | 91 | 161 | 17.695 |
| review_required | 207 | 64 | 143 | 16.508 |
| excluded | 0 | 0 | 0 | 0.000 |
| no_model | 506 | 258 | 248 | 25.248 |

Operational coverage is **48.66% of WS4-mapped BC/QC area** (26.90% local + 21.76% donor) and **23.27% of full national WS4 area**. Modelled share is **68.96%**.

## 2. Source mix

| Scope | v2 cells | v2 area | v2_core cells | v2_core area | v2_transfer cells | v2_transfer area | raw cells | raw area |
|---|---|---|---|---|---|---|---|---|
| global | 1,689 | 46.60% | 249 | 17.67% | 1,440 | 28.93% | 2,259 | 53.40% |
| ws4 | 1,058 | 36.66% | 107 | 15.96% | 951 | 20.70% | 1,665 | 63.34% |

- Global v2 area: **46.60%**; WS4-mapped v2 area: **36.66%**.
- WS4-mapped flags: regression 763 rows (37.48% area), no-level 185 rows, SCANFI-unsupported 37 rows. All use raw RSYC.
- V100 is not preserved: max 743.744720 m3/ha, mean 29.368534 m3/ha, 369 of 718 curves above 0.01 m3/ha.

## 3. Local and donor evidence

| Evidence | Curves | Bias median |log| | Bias mean |log| | Within +/-20% | Note |
|---|---|---|---|---|---|
| local fit (in-sample) | 194 | 0.000000 | 0.024878 | 0.9607 | same bins used to fit; operational_local only |
| donor operational (out-of-sample at stratum) | 252 | 0.000000 | 0.050661 | 0.9283 | donor bins, not tile local validation |
| donor review (weak) | 152 | 0.110801 | 0.150739 | 0.6781 | kept review |

Local-fit bias is in-sample. Donor bias is out-of-sample at the stratum, not tile-level local validation. National holdout still failed; QC delay/hump and no-species-point gaps remain.

## 4. Sustainable and operable 119 Mm3: raw RSYC vs local+validated donor

| Section | Metric | Unit/key | Raw | Local+donor | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | province_control_119m | 119,040,196.499731 | 118,948,607.583595 | -91,588.916135 | -0.0769% |
| sustainable | annual_max_m3 | province_control_119m | 122,452,006.950946 | 122,154,785.643610 | -297,221.307336 | -0.2427% |
| sustainable | annual_mean_m3 | province_control_119m | 119,877,856.917964 | 119,959,515.190708 | +81,658.272744 | +0.0681% |
| sustainable | annual_cv | province_control_119m | 0.008408 | 0.007899 | -0.000508 | -6.0459% |
| sustainable | period_shortfall_m3 | province_control_119m | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | province_control_119m | 312,625.000000 | 243,945.000000 | -68,680.000000 | -21.9688% |
| sustainable | selected_area_ha | province_control_119m | 83,309,366.610000 | 73,332,530.550000 | -9,976,836.060000 | -11.9756% |
| operable | annual_min_m3 | operable_119m | 97,678,239.435455 | 95,721,042.278882 | -1,957,197.156574 | -2.0037% |
| operable | annual_max_m3 | operable_119m | 122,964,664.673125 | 123,240,771.563246 | +276,106.890121 | +0.2245% |
| operable | annual_mean_m3 | operable_119m | 113,090,479.701327 | 111,371,769.106967 | -1,718,710.594360 | -1.5198% |
| operable | annual_cv | operable_119m | 0.071382 | 0.079051 | +0.007669 | +10.7440% |
| operable | period_shortfall_m3 | operable_119m | 630,980,455.164776 | 817,842,377.726792 | +186,861,922.562016 | +29.6145% |
| operable | selected_blocks | operable_119m | 351,067.000000 | 295,910.000000 | -55,157.000000 | -15.7112% |
| operable | selected_area_ha | operable_119m | 76,527,369.180000 | 67,861,285.650000 | -8,666,083.530000 | -11.3242% |
| operable | province_shortfall_m3 | operable_119m | 758,443,838.947046 | 948,507,484.790174 | +190,063,645.843129 | +25.0597% |

### Max operable

| Metric | Raw | Local+donor | Delta | Delta % |
|---|---|---|---|---|
| max_nominal_control_m3 | 67,618,616.861502 | 80,057,038.621973 | +12,438,421.760472 | +18.3950% |
| max_operable_harvest_m3 | 68,463,420.889013 | 80,809,026.352433 | +12,345,605.463420 | +18.0324% |
| uncovered_provinces |  | PE, NU |  |  |
| binding_provinces |  | QC, NB, SK, NL, NS |  |  |

### Province annual 119 Mm3

| Section | Province | Raw Mm3/yr | Local+donor Mm3/yr | Delta Mm3/yr | Delta % |
|---|---|---|---|---|---|
| sustainable | AB | 22.787781 | 22.779981 | -0.007800 | -0.0342% |
| sustainable | BC | 39.680871 | 39.667886 | -0.012985 | -0.0327% |
| sustainable | MB | 1.211493 | 1.157720 | -0.053773 | -4.4386% |
| sustainable | NB | 6.202322 | 6.197516 | -0.004806 | -0.0775% |
| sustainable | NL | 1.453098 | 1.460234 | +0.007136 | +0.4911% |
| sustainable | NS | 2.709273 | 2.720073 | +0.010800 | +0.3986% |
| sustainable | NT | 0.038984 | 0.037412 | -0.001572 | -4.0322% |
| sustainable | NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | ON | 13.454206 | 13.549966 | +0.095760 | +0.7117% |
| sustainable | PE | 0.302563 | 0.305564 | +0.003001 | +0.9919% |
| sustainable | QC | 26.604261 | 26.565786 | -0.038474 | -0.1446% |
| sustainable | SK | 4.488007 | 4.490750 | +0.002743 | +0.0611% |
| sustainable | YT | 0.044481 | 0.044451 | -0.000030 | -0.0681% |
| operable | AB | 22.952211 | 22.936540 | -0.015671 | -0.0683% |
| operable | BC | 39.980302 | 39.983072 | +0.002769 | +0.0069% |
| operable | MB | 1.205980 | 1.180034 | -0.025946 | -2.1514% |
| operable | NB | 6.298893 | 6.325630 | +0.026737 | +0.4245% |
| operable | NL | 1.456684 | 1.475217 | +0.018534 | +1.2723% |
| operable | NS | 2.413215 | 2.431314 | +0.018099 | +0.7500% |
| operable | NT | 0.036792 | 0.037931 | +0.001139 | +3.0953% |
| operable | NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| operable | ON | 13.583689 | 13.652698 | +0.069008 | +0.5080% |
| operable | PE | 0.000000 | 0.000000 | +0.000000 | n/a |
| operable | QC | 26.725103 | 26.762479 | +0.037376 | +0.1399% |
| operable | SK | 4.390370 | 4.369084 | -0.021287 | -0.4848% |
| operable | YT | 0.047612 | 0.047592 | -0.000020 | -0.0418% |

### Chain residues and product shares

| Section | Basis | Metric | Unit | Raw | Local+donor | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | +0.000000 | +0.0000% |
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,789.235149 | 37,537,890.191481 | +100.956332 | +0.0003% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,592.607596 | 12,098,041.148427 | -551.459168 | -0.0046% |
| sustainable | sustainable_119m | process_residue_pj | PJ | 498.576196 | 498.574608 | -0.001588 | -0.0003% |
| sustainable | sustainable_119m | harvest_residue_gross_pj | PJ | 446.393568 | 446.468039 | +0.074471 | +0.0167% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 944.969764 | 945.042647 | +0.072883 | +0.0077% |
| sustainable | sustainable_achieved | harvest_m3 | m3 | 119,877,856.917964 | 119,959,515.190708 | +81,658.272745 | +0.0681% |
| sustainable | sustainable_achieved | solid_product_m3 | m3 | 37,821,905.927529 | 37,847,771.203450 | +25,865.275921 | +0.0684% |
| sustainable | sustainable_achieved | pulp_product_odt | odt | 12,190,164.652305 | 12,197,912.324319 | +7,747.672015 | +0.0636% |
| sustainable | sustainable_achieved | process_residue_pj | PJ | 502.349829 | 502.690418 | +0.340589 | +0.0678% |
| sustainable | sustainable_achieved | harvest_residue_gross_pj | PJ | 449.772239 | 450.153700 | +0.381461 | +0.0848% |
| sustainable | sustainable_achieved | total_residue_gross_pj | PJ | 952.122068 | 952.844118 | +0.722050 | +0.0758% |
| operable | operable_119m | harvest_m3 | m3 | 119,090,852.014442 | 119,201,590.827572 | +110,738.813130 | +0.0930% |
| operable | operable_119m | solid_product_m3 | m3 | 37,724,357.446509 | 37,762,052.912590 | +37,695.466082 | +0.0999% |
| operable | operable_119m | pulp_product_odt | odt | 12,069,947.163582 | 12,081,912.511555 | +11,965.347972 | +0.0991% |
| operable | operable_119m | process_residue_pj | PJ | 499.220754 | 499.703476 | +0.482722 | +0.0967% |
| operable | operable_119m | harvest_residue_gross_pj | PJ | 445.000153 | 445.308810 | +0.308658 | +0.0694% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.220907 | 945.012287 | +0.791380 | +0.0838% |
| operable | sustainable_achieved | harvest_m3 | m3 | 113,090,479.701327 | 111,371,769.106967 | -1,718,710.594360 | -1.5198% |
| operable | sustainable_achieved | solid_product_m3 | m3 | 36,456,834.800658 | 36,093,531.982313 | -363,302.818345 | -0.9965% |
| operable | sustainable_achieved | pulp_product_odt | odt | 11,270,642.417164 | 11,045,457.376497 | -225,185.040668 | -1.9980% |
| operable | sustainable_achieved | process_residue_pj | PJ | 474.703350 | 467.738259 | -6.965091 | -1.4673% |
| operable | sustainable_achieved | harvest_residue_gross_pj | PJ | 417.172344 | 409.486712 | -7.685632 | -1.8423% |
| operable | sustainable_achieved | total_residue_gross_pj | PJ | 891.875693 | 877.224970 | -14.650723 | -1.6427% |

## 5. OSeCAN outputs

| Section | Basis | Stream | Availability | Raw PJ | Local+donor PJ | Delta PJ |
|---|---|---|---|---|---|---|
| sustainable | 119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | 119m | process | process_availability_025 | 124.644049 | 124.643652 | -0.000397 |
| sustainable | 119m | process | process_availability_050 | 249.288098 | 249.287304 | -0.000794 |
| sustainable | 119m | process | process_availability_075 | 373.932147 | 373.930956 | -0.001191 |
| sustainable | 119m | harvest | harvest_recovery_035 | 156.237749 | 156.263814 | +0.026065 |
| sustainable | 119m | harvest | harvest_recovery_060 | 267.836141 | 267.880823 | +0.044683 |
| sustainable | 119m | harvest | harvest_recovery_075 | 334.795176 | 334.851029 | +0.055853 |
| operable | 119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | 119m | process | process_availability_025 | 124.805189 | 124.925869 | +0.120681 |
| operable | 119m | process | process_availability_050 | 249.610377 | 249.851738 | +0.241361 |
| operable | 119m | process | process_availability_075 | 374.415566 | 374.777607 | +0.362042 |
| operable | 119m | harvest | harvest_recovery_035 | 155.750053 | 155.858084 | +0.108030 |
| operable | 119m | harvest | harvest_recovery_060 | 267.000092 | 267.185286 | +0.185195 |
| operable | 119m | harvest | harvest_recovery_075 | 333.750114 | 333.981608 | +0.231493 |

### Tier positions

| Section | Stream | Availability | Tier | Raw | Local+donor |
|---|---|---|---|---|---|
| sustainable | harvest | harvest_recovery_035 | primary | T4 | T4 |
| sustainable | harvest | harvest_recovery_035 | secondary | T4 | T4 |
| sustainable | harvest | harvest_recovery_060 | primary | above_T4 | above_T4 |
| sustainable | harvest | harvest_recovery_060 | secondary | above_T4 | above_T4 |
| sustainable | harvest | harvest_recovery_075 | primary | above_T4 | above_T4 |
| sustainable | harvest | harvest_recovery_075 | secondary | above_T4 | above_T4 |
| sustainable | process | process_availability_000 | primary | T1 | T1 |
| sustainable | process | process_availability_000 | secondary | T1 | T1 |
| sustainable | process | process_availability_025 | primary | T3 | T3 |
| sustainable | process | process_availability_025 | secondary | T3 | T3 |
| sustainable | process | process_availability_050 | primary | above_T4 | above_T4 |
| sustainable | process | process_availability_050 | secondary | above_T4 | above_T4 |
| sustainable | process | process_availability_075 | primary | above_T4 | above_T4 |
| sustainable | process | process_availability_075 | secondary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_035 | primary | T4 | T4 |
| operable | harvest | harvest_recovery_035 | secondary | T3 | T3 |
| operable | harvest | harvest_recovery_060 | primary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_060 | secondary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_075 | primary | above_T4 | above_T4 |
| operable | harvest | harvest_recovery_075 | secondary | above_T4 | above_T4 |
| operable | process | process_availability_000 | primary | T1 | T1 |
| operable | process | process_availability_000 | secondary | T1 | T1 |
| operable | process | process_availability_025 | primary | T3 | T3 |
| operable | process | process_availability_025 | secondary | T3 | T3 |
| operable | process | process_availability_050 | primary | above_T4 | above_T4 |
| operable | process | process_availability_050 | secondary | above_T4 | above_T4 |
| operable | process | process_availability_075 | primary | above_T4 | above_T4 |
| operable | process | process_availability_075 | secondary | above_T4 | above_T4 |

Official OSeCAN files were not changed. The WS4 handoff is diagnostic.

## 6. Comparison sets

- All-raw RSYC is the reference in every table above.
- Local-only-194 WS4 run: available.
- Strict-98 WS4 run: available.

### Local-only-194 vs local+validated donor

| Section | Metric | Unit/key | Local-194 | Local+donor | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | province_control_119m | 119,040,100.745201 | 118,948,607.583595 | -91,493.161605 | -0.0769% |
| sustainable | annual_max_m3 | province_control_119m | 122,434,145.607055 | 122,154,785.643610 | -279,359.963445 | -0.2282% |
| sustainable | annual_mean_m3 | province_control_119m | 120,022,543.100556 | 119,959,515.190708 | -63,027.909848 | -0.0525% |
| sustainable | annual_cv | province_control_119m | 0.007601 | 0.007899 | +0.000298 | +3.9198% |
| sustainable | period_shortfall_m3 | province_control_119m | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | province_control_119m | 245,004.000000 | 243,945.000000 | -1,059.000000 | -0.4322% |
| sustainable | selected_area_ha | province_control_119m | 73,543,270.320000 | 73,332,530.550000 | -210,739.770000 | -0.2866% |
| operable | annual_min_m3 | operable_119m | 95,670,025.717837 | 95,721,042.278882 | +51,016.561045 | +0.0533% |
| operable | annual_max_m3 | operable_119m | 123,236,369.614693 | 123,240,771.563246 | +4,401.948554 | +0.0036% |
| operable | annual_mean_m3 | operable_119m | 111,436,778.384569 | 111,371,769.106967 | -65,009.277602 | -0.0583% |
| operable | annual_cv | operable_119m | 0.078667 | 0.079051 | +0.000384 | +0.4880% |
| operable | period_shortfall_m3 | operable_119m | 809,191,080.784792 | 817,842,377.726792 | +8,651,296.942000 | +1.0691% |
| operable | selected_blocks | operable_119m | 296,347.000000 | 295,910.000000 | -437.000000 | -0.1475% |
| operable | selected_area_ha | operable_119m | 68,116,218.750000 | 67,861,285.650000 | -254,933.100000 | -0.3743% |
| operable | province_shortfall_m3 | operable_119m | 939,631,522.712798 | 948,507,484.790174 | +8,875,962.077377 | +0.9446% |

### Strict-98 vs local+validated donor

| Section | Metric | Unit/key | Strict-98 | Local+donor | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | province_control_119m | 118,901,420.737758 | 118,948,607.583595 | +47,186.845837 | +0.0397% |
| sustainable | annual_max_m3 | province_control_119m | 122,139,677.599660 | 122,154,785.643610 | +15,108.043950 | +0.0124% |
| sustainable | annual_mean_m3 | province_control_119m | 119,938,224.708894 | 119,959,515.190708 | +21,290.481814 | +0.0178% |
| sustainable | annual_cv | province_control_119m | 0.007686 | 0.007899 | +0.000213 | +2.7752% |
| sustainable | period_shortfall_m3 | province_control_119m | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | province_control_119m | 311,118.000000 | 243,945.000000 | -67,173.000000 | -21.5908% |
| sustainable | selected_area_ha | province_control_119m | 81,875,972.790000 | 73,332,530.550000 | -8,543,442.240000 | -10.4346% |
| operable | annual_min_m3 | operable_119m | 96,628,137.507282 | 95,721,042.278882 | -907,095.228400 | -0.9387% |
| operable | annual_max_m3 | operable_119m | 123,252,326.286174 | 123,240,771.563246 | -11,554.722928 | -0.0094% |
| operable | annual_mean_m3 | operable_119m | 112,342,280.164335 | 111,371,769.106967 | -970,511.057368 | -0.8639% |
| operable | annual_cv | operable_119m | 0.077369 | 0.079051 | +0.001682 | +2.1740% |
| operable | period_shortfall_m3 | operable_119m | 725,312,524.778045 | 817,842,377.726792 | +92,529,852.948747 | +12.7572% |
| operable | selected_blocks | operable_119m | 340,949.000000 | 295,910.000000 | -45,039.000000 | -13.2099% |
| operable | selected_area_ha | operable_119m | 74,104,099.200000 | 67,861,285.650000 | -6,242,813.550000 | -8.4244% |
| operable | province_shortfall_m3 | operable_119m | 858,671,999.321903 | 948,507,484.790174 | +89,835,485.468271 | +10.4621% |


## 7. Remaining blockers

- 506 no-model curves: 470 no_species_points, 31 insufficient_local_points, 5 missing_bec (M29).
- 207 review curves: 147 donor_tier_gate, 28 fit_quality, 22 strict_comparison_gate, 5 donor_fit_quality, 5 level_plausibility.
- QC delay/hump and the national holdout failure remain; no national validation is claimed.
- The operable landbase is the unchanged share-based `screen_core30` proxy, not legal THLB, slope screen, or tenure overlay.

**Labels:** diagnostic-only; no production/AAC/policy claim; official OSeCAN/chain/data unchanged; no v1.
