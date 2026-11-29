# WS4 119 Mm3 on the local-calibrated v2 operational subset

**Status:** flagged diagnostic. Not a validated national yield, AAC, policy
supply, legal THLB, investment case, official OSeCAN change, or chain v5.1
revision.

## 1. Local-calibrated applicability set

- Status commit: `4f8b9f1`; source: `tmp/v2_local_calibration/v2_status_local.json`.
- Operational **191** (BC 72, QC 119).
- Review-required **397**; excluded **0**; no-model **571**.
- Review reasons: donor_fit_quality 5, donor_species_bec 337, fit_quality 28, level_plausibility 5, strict_comparison_gate 22.
- UID 1023 is `no_model / no_species_points`; the F3 PSP cloud has no
  same-tile, same-species, same-BEC points. It is not used as v2.
- `v2_operational` is used only for the 191 local-calibrated operational
  curves and for transfer-province curves that pass their transfer gate.
  Review-required, no-model, no-level, regression, and unsupported curves use
  **raw RSYC**.
- No v1 is used. v1 remains `experimental_no_fit` and is not a benchmark or
  fallback.

| Disposition | Curves | BC | QC | Area Mha |
|---|---|---|---|---|
| operational | 191 | 72 | 119 | 68.985 |
| review_required | 397 | 136 | 261 | 48.960 |
| excluded | 0 | 0 | 0 | 0.000 |
| no_model | 571 | 277 | 294 | 30.326 |

The supplied accounting reports operational coverage of
**26.74% of WS4-mapped BC/QC area** and **12.79% of full national WS4 area**.
The direct curve-to-WS4 allocation here gives
34.26% of WS4-mapped area in total v2, of which
13.56% is BC/QC core; the difference reflects the status-file tile allocation versus direct
curve-to-WS4 allocation, not a different curve set.

## 2. Source mix

| Scope | v2_operational | v2_core | v2_transfer | raw_rsyc | withheld |
|---|---|---|---|---|---|
| Global cells | 1,609 | 169 | 1,440 | 2,339 | 0 |
| Global area | 43.70% | 14.77% | 28.93% | 56.30% | 0.00% |
| WS4-mapped cells | 1,022 | 71 | 951 | 1,701 | 0 |
| WS4-mapped area | 34.26% | 13.56% | 20.70% | 65.74% | 0.00% |

- Local-191 versus strict-98: global v2 cells 1,538 -> 1,609;
  WS4-mapped v2 cells 1,004 -> 1,022; WS4-mapped v2 area
  23.07% -> 34.26%.
- Global v2 area rises from 35.03% to
  43.70%; the increase is BC/QC core, not transfer.
- Flags in the WS4-mapped cells: regression 763 rows
  (37.48% area), no-level
  185 rows, SCANFI-unsupported 37
  rows. All use raw RSYC.
- V100 is not preserved: max 743.744720 m3/ha, mean
  28.760340 m3/ha, 351
  of 718 curves above 0.01 m3/ha.
- Fit evidence is in-sample: median absolute log bias 0.289 -> 0.000 and
  within ±20% share 32.5% -> 96.0%. Donor/local-level out-of-sample evidence
  is weaker. No validation is claimed.
- National holdout failed; QC delay/hump and missing BEC/species evidence
  remain.

## 3. Local-191 v2/raw versus all-raw RSYC

### Sustainable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Local-191 | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 119,040,196.499731 | 119,057,627.088525 | +17,430.588794 | +0.0146% |
| annual_max_m3 | m3/yr | 122,452,006.950946 | 122,144,665.375856 | -307,341.575090 | -0.2510% |
| annual_mean_m3 | m3/yr | 119,877,856.917964 | 119,992,156.178242 | +114,299.260278 | +0.0953% |
| annual_cv | fraction | 0.008408 | 0.007325 | -0.001083 | -12.8816% |
| period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| selected_blocks | blocks | 312,625.000000 | 244,889.000000 | -67,736.000000 | -21.6669% |
| selected_area_ha | ha | 83,309,366.610000 | 73,502,290.890000 | -9,807,075.720000 | -11.7719% |

| Province | Raw Mm3/yr | Local-191 Mm3/yr | Delta Mm3/yr | Delta % |
|---|---|---|---|---|
| CAN | 118.977339 | 118.977339 | +0.000000 | +0.0000% |
| AB | 22.787781 | 22.824327 | +0.036546 | +0.1604% |
| BC | 39.680871 | 39.659461 | -0.021409 | -0.0540% |
| MB | 1.211493 | 1.157504 | -0.053989 | -4.4564% |
| NB | 6.202322 | 6.196201 | -0.006121 | -0.0987% |
| NL | 1.453098 | 1.460083 | +0.006985 | +0.4807% |
| NS | 2.709273 | 2.719251 | +0.009978 | +0.3683% |
| NT | 0.038984 | 0.037386 | -0.001598 | -4.0999% |
| NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| ON | 13.454206 | 13.548591 | +0.094385 | +0.7015% |
| PE | 0.302563 | 0.305461 | +0.002899 | +0.9581% |
| QC | 26.604261 | 26.534085 | -0.070176 | -0.2638% |
| SK | 4.488007 | 4.490550 | +0.002543 | +0.0567% |
| YT | 0.044481 | 0.044439 | -0.000042 | -0.0953% |

### Operable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Local-191 | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 97,678,239.435455 | 95,802,484.425733 | -1,875,755.009722 | -1.9203% |
| annual_max_m3 | m3/yr | 122,964,664.673125 | 123,234,608.566325 | +269,943.893199 | +0.2195% |
| annual_mean_m3 | m3/yr | 113,090,479.701327 | 111,427,096.625013 | -1,663,383.076314 | -1.4708% |
| annual_cv | fraction | 0.071382 | 0.078697 | +0.007315 | +10.2479% |
| period_shortfall_m3 | m3 | 630,980,455.164776 | 810,013,429.101363 | +179,032,973.936587 | +28.3738% |
| selected_blocks | blocks | 351,067.000000 | 296,351.000000 | -54,716.000000 | -15.5856% |
| selected_area_ha | ha | 76,527,369.180000 | 68,098,789.800000 | -8,428,579.380000 | -11.0138% |
| province_shortfall_m3 | m3 | 758,443,838.947046 | 938,806,132.447360 | +180,362,293.500314 | +23.7806% |
| max_nominal_control_m3 | m3/yr | 67,618,616.861502 | 80,281,140.337830 | +12,662,523.476328 | +18.7264% |
| max_operable_harvest_m3 | m3/yr | 68,463,420.889013 | 81,012,878.091776 | +12,549,457.202763 | +18.3302% |

No target is forced; provincial shortfalls are retained. The operable landbase
is the unchanged share-based `screen_core30` proxy, not legal THLB, a slope
screen, or a road/tenure overlay.

### Chain residues and product shares

| Section | Basis | Metric | Unit | Raw | Local-191 | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | -0.000000 | -0.0000% |
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,789.235149 | 37,537,681.641400 | -107.593750 | -0.0003% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,592.607596 | 12,098,193.606463 | -399.001133 | -0.0033% |
| sustainable | sustainable_119m | process_residue_pj | PJ | 498.576196 | 498.572425 | -0.003772 | -0.0008% |
| sustainable | sustainable_119m | harvest_residue_gross_pj | PJ | 446.393568 | 446.427606 | +0.034038 | +0.0076% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 944.969764 | 945.000031 | +0.030267 | +0.0032% |
| sustainable | sustainable_119m | solid_product_share_of_harvest | fraction | 0.315504 | 0.315503 | -0.000001 | -0.0003% |
| sustainable | sustainable_119m | pulp_odt_per_m3 | odt/m3 | 0.101688 | 0.101685 | -0.000003 | -0.0033% |
| operable | operable_119m | harvest_m3 | m3 | 119,090,852.014442 | 119,186,852.340088 | +96,000.325646 | +0.0806% |
| operable | operable_119m | solid_product_m3 | m3 | 37,724,357.446509 | 37,759,641.753276 | +35,284.306768 | +0.0935% |
| operable | operable_119m | pulp_product_odt | odt | 12,069,947.163582 | 12,079,622.766166 | +9,675.602584 | +0.0802% |
| operable | operable_119m | process_residue_pj | PJ | 499.220754 | 499.643147 | +0.422393 | +0.0846% |
| operable | operable_119m | harvest_residue_gross_pj | PJ | 445.000153 | 445.250342 | +0.250190 | +0.0562% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.220907 | 944.893490 | +0.672583 | +0.0712% |
| operable | operable_119m | solid_product_share_of_harvest | fraction | 0.316770 | 0.316810 | +0.000041 | +0.0129% |
| operable | operable_119m | pulp_odt_per_m3 | odt/m3 | 0.101351 | 0.101350 | -0.000000 | -0.0004% |

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` uses the same harvest denominator. The sustainable primary
basis is the achieved 100-year average scaled to 118,977,339.1 m3/yr; the
operable primary basis is the first-period annual average.

### OSeCAN outputs

| Section | Basis | Stream | Availability | Raw PJ | Local-191 PJ | Delta |
|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest | harvest_recovery_035 | 156.237749 | 156.249662 | +0.011913 |
| sustainable | sustainable_119m | harvest | harvest_recovery_060 | 267.836141 | 267.856563 | +0.020423 |
| sustainable | sustainable_119m | harvest | harvest_recovery_075 | 334.795176 | 334.820704 | +0.025529 |
| sustainable | sustainable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_119m | process | process_availability_025 | 124.644049 | 124.643106 | -0.000943 |
| sustainable | sustainable_119m | process | process_availability_050 | 249.288098 | 249.286212 | -0.001886 |
| sustainable | sustainable_119m | process | process_availability_075 | 373.932147 | 373.929319 | -0.002829 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_035 | 157.420284 | 157.582393 | +0.162110 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_060 | 269.863344 | 270.141246 | +0.277902 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_075 | 337.329179 | 337.676557 | +0.347378 |
| sustainable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_achieved | process | process_availability_025 | 125.587457 | 125.706249 | +0.118792 |
| sustainable | sustainable_achieved | process | process_availability_050 | 251.174914 | 251.412499 | +0.237584 |
| sustainable | sustainable_achieved | process | process_availability_075 | 376.762372 | 377.118748 | +0.356377 |
| operable | operable_119m | harvest | harvest_recovery_035 | 155.750053 | 155.837620 | +0.087566 |
| operable | operable_119m | harvest | harvest_recovery_060 | 267.000092 | 267.150205 | +0.150114 |
| operable | operable_119m | harvest | harvest_recovery_075 | 333.750114 | 333.937757 | +0.187642 |
| operable | operable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | operable_119m | process | process_availability_025 | 124.805189 | 124.910787 | +0.105598 |
| operable | operable_119m | process | process_availability_050 | 249.610377 | 249.821574 | +0.211197 |
| operable | operable_119m | process | process_availability_075 | 374.415566 | 374.732361 | +0.316795 |
| operable | sustainable_achieved | harvest | harvest_recovery_035 | 146.010320 | 143.434757 | -2.575563 |
| operable | sustainable_achieved | harvest | harvest_recovery_060 | 250.303406 | 245.888155 | -4.415251 |
| operable | sustainable_achieved | harvest | harvest_recovery_075 | 312.879258 | 307.360194 | -5.519064 |
| operable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | sustainable_achieved | process | process_availability_025 | 118.675837 | 116.989407 | -1.686431 |
| operable | sustainable_achieved | process | process_availability_050 | 237.351675 | 233.978814 | -3.372861 |
| operable | sustainable_achieved | process | process_availability_075 | 356.027512 | 350.968221 | -5.059292 |

| Section | Stream | Availability | Metric | Raw | Local-191 |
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

## 4. Effect of moving from strict-98 to local-191

| Section | Metric | Unit | Strict-98 | Local-191 | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | m3/yr | 118,901,420.737758 | 119,057,627.088525 | +156,206.350766 | +0.1314% |
| sustainable | annual_max_m3 | m3/yr | 122,139,677.599660 | 122,144,665.375856 | +4,987.776196 | +0.0041% |
| sustainable | annual_mean_m3 | m3/yr | 119,938,224.708894 | 119,992,156.178242 | +53,931.469348 | +0.0450% |
| sustainable | annual_cv | fraction | 0.007686 | 0.007325 | -0.000361 | -4.7023% |
| sustainable | period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | blocks | 311,118.000000 | 244,889.000000 | -66,229.000000 | -21.2874% |
| sustainable | selected_area_ha | ha | 81,875,972.790000 | 73,502,290.890000 | -8,373,681.900000 | -10.2273% |
| operable | annual_min_m3 | m3/yr | 96,628,137.507282 | 95,802,484.425733 | -825,653.081549 | -0.8545% |
| operable | annual_max_m3 | m3/yr | 123,252,326.286174 | 123,234,608.566325 | -17,717.719849 | -0.0144% |
| operable | annual_mean_m3 | m3/yr | 112,342,280.164335 | 111,427,096.625013 | -915,183.539322 | -0.8146% |
| operable | annual_cv | fraction | 0.077369 | 0.078697 | +0.001328 | +1.7163% |
| operable | period_shortfall_m3 | m3 | 725,312,524.778045 | 810,013,429.101363 | +84,700,904.323318 | +11.6778% |
| operable | selected_blocks | blocks | 340,949.000000 | 296,351.000000 | -44,598.000000 | -13.0805% |
| operable | selected_area_ha | ha | 74,104,099.200000 | 68,098,789.800000 | -6,005,309.400000 | -8.1039% |
| operable | province_shortfall_m3 | m3 | 858,671,999.321903 | 938,806,132.447360 | +80,134,133.125456 | +9.3323% |
| operable | max_nominal_control_m3 | m3/yr | 81,481,514.539214 | 80,281,140.337830 | -1,200,374.201384 | -1.4732% |
| operable | max_operable_harvest_m3 | m3/yr | 83,725,155.405346 | 81,012,878.091776 | -2,712,277.313570 | -3.2395% |

| Section | Basis | Metric | Unit | Strict-98 | Local-191 | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,536,744.787481 | 37,537,681.641400 | +936.853918 | +0.0025% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,265.379068 | 12,098,193.606463 | -71.772606 | -0.0006% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 945.070972 | 945.000031 | -0.070941 | -0.0075% |
| operable | operable_119m | solid_product_m3 | m3 | 37,794,700.190308 | 37,759,641.753276 | -35,058.437032 | -0.0928% |
| operable | operable_119m | pulp_product_odt | odt | 12,100,102.794223 | 12,079,622.766166 | -20,480.028056 | -0.1693% |
| operable | operable_119m | total_residue_gross_pj | PJ | 946.111804 | 944.893490 | -1.218315 | -0.1288% |

The local calibration roughly doubles BC/QC operational area but leaves the
national aggregates close: sustainable mean changes by
+0.045%,
operable mean by -0.815%,
operable period shortfall by +11.678%,
and maximum operable by -3.240%.
The local calibration adds BC/QC core area but transfer-province v2 and raw
RSYC still dominate the national total.

## 5. Portal status handoff

The next status build should use:

```json
{
  "status": "diagnostic_available",
  "rerun_required": false,
  "local_operational_curves": 191,
  "operational_by_province": {
    "BC": 72,
    "QC": 119
  },
  "review_required_curves": 397,
  "excluded_curves": 0,
  "no_model_curves": 571,
  "national_holdout": "failed",
  "v1_used": false,
  "source_mix": {
    "global_v2_curves": 1609,
    "global_v2_area_share": 0.436988,
    "ws4_v2_curves": 1022,
    "ws4_v2_area_share": 0.342622,
    "ws4_bcqc_core_area_share": 0.135593,
    "ws4_transfer_area_share": 0.207029,
    "reported_bcqc_operational_share_of_mapped": 0.2674219851608204,
    "reported_operational_share_of_national_ws4": 0.12790210501678193
  },
  "fit_evidence": {
    "median_abs_log_bias_before": 0.289,
    "median_abs_log_bias_after": 0.0,
    "within_20_share_before": 0.325,
    "within_20_share_after": 0.96,
    "note": "in-sample fit; donor/local-level out-of-sample evidence is weaker"
  },
  "sustainable_119m": {
    "annual_min_m3": 119057627.08852476,
    "annual_max_m3": 122144665.3758564,
    "annual_mean_m3": 119992156.17824186,
    "period_shortfall_m3": 0.0
  },
  "operable_119m": {
    "annual_min_m3": 95802484.4257328,
    "annual_max_m3": 123234608.56632482,
    "annual_mean_m3": 111427096.625013,
    "period_shortfall_m3": 810013429.101363,
    "max_operable_harvest_m3": 81012878.09177577
  },
  "osecan": {
    "sustainable_primary_matches": 7,
    "sustainable_secondary_matches": 7,
    "operable_primary_matches": 7,
    "operable_secondary_matches": 6
  },
  "reason": "local-calibrated v2 diagnostic complete; no national validation"
}
```

## 6. Integrity

- WS4 validate: `Dataset is valid → /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/tmp/ws4_v2_operational/dataset_local`.
- Official OSeCAN unchanged: `True`
  (146 files, SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`).
- Chain v5.1 unchanged: `True`
  (SHA-256 `b43b34ce4b52f544cc47abf5cfeb88788161060c3a829b68bb89610ddc99743f`).
- v1 dataset (`experimental_no_fit`, read-only) byte-identical:
  `True`.
- No unexpected deletions: `True`.
- v2 source commit: `263e661`; status commit `4f8b9f1`.

## 7. Interpretation

The local-191 diagnostic is a bounded sensitivity with
34.3% of WS4-mapped area on v2 and only
13.6% BC/QC core. The in-sample
fit improvement is not validation. It is not a national yield, AAC, policy
supply, or investment case. National holdout failed; QC delay/hump and missing
BEC/species evidence remain. No v1 baseline or fallback is used.
