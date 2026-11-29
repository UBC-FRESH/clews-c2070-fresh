# WS4 119 Mm3 on scope C (full QC PEP) v2 operational set

**Status:** flagged diagnostic. Not a validated national yield, AAC, policy
supply, legal THLB, investment case, official OSeCAN change, or chain v5.1
revision.

## 1. Scope C applicability set

- Status commits: `82c72ea` / `65bd98d`; source: `tmp/v2_missing_data/local_calibration_qc_pep_full/v2_status_local.json`.
- Operational **465**: 255 local
  (BC 72, QC 183) and
  210 validated donor
  (BC 91, QC 119).
- Review-required **240**; no-model **454**; excluded **0**.
- 52 legitimate QC PEP regressions are retained; corpus, age, and volume
  definitions are unchanged.
- BC FAIB non-PSP and the combined 475 set are **not** used. The BC non-PSP
  sampling-frame/age mismatch remains unresolved.
- UID 1023 is `no_model / no_species_points`; it is not used as v2.
- `v2_operational` is used only for the 465 operational curves and for
  transfer-province curves that pass their transfer gate. Review-required,
  no-model, no-level, regression, and unsupported curves use **raw RSYC**.
- No v1 is used. v1 remains `experimental_no_fit` and is not a benchmark or
  fallback.

| Disposition | Curves | BC | QC | Area Mha |
|---|---|---|---|---|
| operational local | 255 | 72 | 183 | 79.018 |
| operational validated donor | 210 | 91 | 119 | 20.899 |
| review_required | 240 | 64 | 176 | 30.342 |
| no_model | 454 | 258 | 196 | 18.012 |

Remaining no-model: 454 (BC 258: 14 insufficient, 244 no species; QC 196:
7 insufficient, 184 no species, 5 M29). These are not filled.

The status bundle's area accounting reports operational coverage of
49.50% of WS4-mapped BC/QC area and 23.67% of full national WS4 area. Direct
curve-to-WS4 allocation here gives 37.95% of
WS4-mapped area in total v2, of which 17.25%
is BC/QC core and 20.70% is
transfer.

## 2. Source mix

| Scope | v2_operational | v2_core | v2_transfer | raw_rsyc | withheld |
|---|---|---|---|---|---|
| Global cells | 1,708 | 268 | 1,440 | 2,240 | 0 |
| Global area | 47.58% | 18.65% | 28.93% | 52.42% | 0.00% |
| WS4-mapped cells | 1,064 | 113 | 951 | 1,659 | 0 |
| WS4-mapped area | 37.95% | 17.25% | 20.70% | 62.05% | 0.00% |

- Scope C versus 446: global v2 cells 1,689 -> 1,708; WS4-mapped v2
  cells 1,058 -> 1,064; WS4-mapped v2 area
  36.66% -> 37.95%.
  Global v2 area 46.60% -> 47.58%.
- The increase is BC/QC core (full QC PEP adapter), not transfer.
- Flags in the WS4-mapped cells: regression 763 rows
  (37.48% area), no-level
  185 rows, SCANFI-unsupported 37
  rows. All use raw RSYC.
- V100 is not preserved: max 743.744720 m3/ha, mean
  29.522541 m3/ha, 374
  of 718 curves above 0.01 m3/ha.
- Local fit bias is in-sample; donor bias is out-of-sample at the stratum,
  not tile validation. National holdout failed; remaining gaps are explicit.

## 3. Scope C v2/raw versus all-raw RSYC

### Sustainable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Scope C | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 119,040,196.499731 | 118,976,560.892627 | -63,635.607104 | -0.0535% |
| annual_max_m3 | m3/yr | 122,452,006.950946 | 122,151,928.166600 | -300,078.784346 | -0.2451% |
| annual_mean_m3 | m3/yr | 119,877,856.917964 | 119,944,168.324088 | +66,311.406124 | +0.0553% |
| annual_cv | fraction | 0.008408 | 0.007757 | -0.000651 | -7.7418% |
| period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| selected_blocks | blocks | 312,625.000000 | 244,270.000000 | -68,355.000000 | -21.8649% |
| selected_area_ha | ha | 83,309,366.610000 | 73,486,597.410000 | -9,822,769.200000 | -11.7907% |

| Province | Raw Mm3/yr | Scope C Mm3/yr | Delta Mm3/yr | Delta % |
|---|---|---|---|---|
| CAN | 118.977339 | 118.977339 | +0.000000 | +0.0000% |
| AB | 22.787781 | 22.783329 | -0.004452 | -0.0195% |
| BC | 39.680871 | 39.672961 | -0.007909 | -0.0199% |
| MB | 1.211493 | 1.157914 | -0.053579 | -4.4226% |
| NB | 6.202322 | 6.198846 | -0.003477 | -0.0561% |
| NL | 1.453098 | 1.460434 | +0.007337 | +0.5049% |
| NS | 2.709273 | 2.720456 | +0.011183 | +0.4128% |
| NT | 0.038984 | 0.037409 | -0.001574 | -4.0386% |
| NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| ON | 13.454206 | 13.554344 | +0.100138 | +0.7443% |
| PE | 0.302563 | 0.305629 | +0.003066 | +1.0133% |
| QC | 26.604261 | 26.550258 | -0.054002 | -0.2030% |
| SK | 4.488007 | 4.491303 | +0.003295 | +0.0734% |
| YT | 0.044481 | 0.044457 | -0.000025 | -0.0553% |

### Operable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Scope C | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 97,678,239.435455 | 95,585,920.169013 | -2,092,319.266442 | -2.1421% |
| annual_max_m3 | m3/yr | 122,964,664.673125 | 123,307,962.404467 | +343,297.731341 | +0.2792% |
| annual_mean_m3 | m3/yr | 113,090,479.701327 | 111,128,378.124749 | -1,962,101.576578 | -1.7350% |
| annual_cv | fraction | 0.071382 | 0.079313 | +0.007931 | +11.1113% |
| period_shortfall_m3 | m3 | 630,980,455.164776 | 845,965,881.693538 | +214,985,426.528762 | +34.0716% |
| selected_blocks | blocks | 351,067.000000 | 295,733.000000 | -55,334.000000 | -15.7617% |
| selected_area_ha | ha | 76,527,369.180000 | 67,881,008.160000 | -8,646,361.020000 | -11.2984% |
| province_shortfall_m3 | m3 | 758,443,838.947046 | 975,329,106.304608 | +216,885,267.357563 | +28.5961% |
| max_nominal_control_m3 | m3/yr | 67,618,616.861502 | 79,103,161.415668 | +11,484,544.554166 | +16.9843% |
| max_operable_harvest_m3 | m3/yr | 68,463,420.889013 | 80,100,575.195659 | +11,637,154.306647 | +16.9976% |

No target is forced; provincial shortfalls are retained. The operable landbase
is the unchanged share-based `screen_core30` proxy, not legal THLB, a slope
screen, or a road/tenure overlay.

### Chain residues and product shares

| Section | Basis | Metric | Unit | Raw | Scope C | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | -0.000000 | -0.0000% |
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,789.235149 | 37,539,556.120276 | +1,766.885127 | +0.0047% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,592.607596 | 12,097,470.318444 | -1,122.289152 | -0.0093% |
| sustainable | sustainable_119m | process_residue_pj | PJ | 498.576196 | 498.575824 | -0.000373 | -0.0001% |
| sustainable | sustainable_119m | harvest_residue_gross_pj | PJ | 446.393568 | 446.462666 | +0.069099 | +0.0155% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 944.969764 | 945.038490 | +0.068726 | +0.0073% |
| sustainable | sustainable_119m | solid_product_share_of_harvest | fraction | 0.315504 | 0.315519 | +0.000015 | +0.0047% |
| sustainable | sustainable_119m | pulp_odt_per_m3 | odt/m3 | 0.101688 | 0.101679 | -0.000009 | -0.0093% |
| operable | operable_119m | harvest_m3 | m3 | 119,090,852.014442 | 119,182,428.921959 | +91,576.907517 | +0.0769% |
| operable | operable_119m | solid_product_m3 | m3 | 37,724,357.446509 | 37,757,887.818690 | +33,530.372182 | +0.0889% |
| operable | operable_119m | pulp_product_odt | odt | 12,069,947.163582 | 12,079,382.142223 | +9,434.978641 | +0.0782% |
| operable | operable_119m | process_residue_pj | PJ | 499.220754 | 499.624949 | +0.404195 | +0.0810% |
| operable | operable_119m | harvest_residue_gross_pj | PJ | 445.000153 | 445.225252 | +0.225099 | +0.0506% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.220907 | 944.850201 | +0.629294 | +0.0666% |
| operable | operable_119m | solid_product_share_of_harvest | fraction | 0.316770 | 0.316808 | +0.000038 | +0.0120% |
| operable | operable_119m | pulp_odt_per_m3 | odt/m3 | 0.101351 | 0.101352 | +0.000001 | +0.0013% |

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` uses the same harvest denominator. The sustainable primary
basis is the achieved 100-year average scaled to 118,977,339.1 m3/yr; the
operable primary basis is the first-period annual average.

### OSeCAN outputs

| Section | Basis | Stream | Availability | Raw PJ | Scope C PJ | Delta |
|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest | harvest_recovery_035 | 156.237749 | 156.261933 | +0.024185 |
| sustainable | sustainable_119m | harvest | harvest_recovery_060 | 267.836141 | 267.877600 | +0.041459 |
| sustainable | sustainable_119m | harvest | harvest_recovery_075 | 334.795176 | 334.847000 | +0.051824 |
| sustainable | sustainable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_119m | process | process_availability_025 | 124.644049 | 124.643956 | -0.000093 |
| sustainable | sustainable_119m | process | process_availability_050 | 249.288098 | 249.287912 | -0.000186 |
| sustainable | sustainable_119m | process | process_availability_075 | 373.932147 | 373.931868 | -0.000279 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_035 | 157.420284 | 157.531743 | +0.111459 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_060 | 269.863344 | 270.054417 | +0.191073 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_075 | 337.329179 | 337.568021 | +0.238841 |
| sustainable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_achieved | process | process_availability_025 | 125.587457 | 125.656833 | +0.069376 |
| sustainable | sustainable_achieved | process | process_availability_050 | 251.174914 | 251.313666 | +0.138752 |
| sustainable | sustainable_achieved | process | process_availability_075 | 376.762372 | 376.970499 | +0.208127 |
| operable | operable_119m | harvest | harvest_recovery_035 | 155.750053 | 155.828838 | +0.078785 |
| operable | operable_119m | harvest | harvest_recovery_060 | 267.000092 | 267.135151 | +0.135060 |
| operable | operable_119m | harvest | harvest_recovery_075 | 333.750114 | 333.918939 | +0.168824 |
| operable | operable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | operable_119m | process | process_availability_025 | 124.805189 | 124.906237 | +0.101049 |
| operable | operable_119m | process | process_availability_050 | 249.610377 | 249.812474 | +0.202097 |
| operable | operable_119m | process | process_availability_075 | 374.415566 | 374.718712 | +0.303146 |
| operable | sustainable_achieved | harvest | harvest_recovery_035 | 146.010320 | 143.048929 | -2.961391 |
| operable | sustainable_achieved | harvest | harvest_recovery_060 | 250.303406 | 245.226736 | -5.076670 |
| operable | sustainable_achieved | harvest | harvest_recovery_075 | 312.879258 | 306.533420 | -6.345837 |
| operable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | sustainable_achieved | process | process_availability_025 | 118.675837 | 116.679354 | -1.996484 |
| operable | sustainable_achieved | process | process_availability_050 | 237.351675 | 233.358707 | -3.992968 |
| operable | sustainable_achieved | process | process_availability_075 | 356.027512 | 350.038061 | -5.989451 |

| Section | Stream | Availability | Metric | Raw | Scope C |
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

## 4. Scope C versus v4.5 446

| Section | Metric | Unit | 446 | Scope C | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | m3/yr | 118,948,607.583595 | 118,976,560.892627 | +27,953.309032 | +0.0235% |
| sustainable | annual_max_m3 | m3/yr | 122,154,785.643610 | 122,151,928.166600 | -2,857.477010 | -0.0023% |
| sustainable | annual_mean_m3 | m3/yr | 119,959,515.190708 | 119,944,168.324088 | -15,346.866621 | -0.0128% |
| sustainable | annual_cv | fraction | 0.007899 | 0.007757 | -0.000143 | -1.8050% |
| sustainable | period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | blocks | 243,945.000000 | 244,270.000000 | +325.000000 | +0.1332% |
| sustainable | selected_area_ha | ha | 73,332,530.550000 | 73,486,597.410000 | +154,066.860000 | +0.2101% |
| operable | annual_min_m3 | m3/yr | 95,721,042.278882 | 95,585,920.169013 | -135,122.109869 | -0.1412% |
| operable | annual_max_m3 | m3/yr | 123,240,771.563246 | 123,307,962.404467 | +67,190.841221 | +0.0545% |
| operable | annual_mean_m3 | m3/yr | 111,371,769.106967 | 111,128,378.124749 | -243,390.982218 | -0.2185% |
| operable | annual_cv | fraction | 0.079051 | 0.079313 | +0.000262 | +0.3316% |
| operable | period_shortfall_m3 | m3 | 817,842,377.726792 | 845,965,881.693538 | +28,123,503.966745 | +3.4387% |
| operable | selected_blocks | blocks | 295,910.000000 | 295,733.000000 | -177.000000 | -0.0598% |
| operable | selected_area_ha | ha | 67,861,285.650000 | 67,881,008.160000 | +19,722.510000 | +0.0291% |
| operable | province_shortfall_m3 | m3 | 948,507,484.790174 | 975,329,106.304608 | +26,821,621.514434 | +2.8278% |
| operable | max_nominal_control_m3 | m3/yr | 80,057,038.621973 | 79,103,161.415668 | -953,877.206305 | -1.1915% |
| operable | max_operable_harvest_m3 | m3/yr | 80,809,026.352433 | 80,100,575.195659 | -708,451.156774 | -0.8767% |

| Section | Basis | Metric | Unit | 446 | Scope C | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,890.191481 | 37,539,556.120276 | +1,665.928795 | +0.0044% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,041.148427 | 12,097,470.318444 | -570.829984 | -0.0047% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 945.042647 | 945.038490 | -0.004157 | -0.0004% |
| operable | operable_119m | solid_product_m3 | m3 | 37,762,052.912590 | 37,757,887.818690 | -4,165.093900 | -0.0110% |
| operable | operable_119m | pulp_product_odt | odt | 12,081,912.511555 | 12,079,382.142223 | -2,530.369331 | -0.0209% |
| operable | operable_119m | total_residue_gross_pj | PJ | 945.012287 | 944.850201 | -0.162086 | -0.0172% |

Scope C adds 19 operational BC/QC curves (mostly QC PEP full) and
6 WS4-mapped v2 cells. National aggregates move little:
sustainable mean -0.013%,
operable mean -0.219%,
operable period shortfall +3.439%,
and maximum operable -0.877%.
The 475 combined set is excluded by scope C and is not used.

## 5. Portal status handoff

The next status build should use:

```json
{
  "status": "diagnostic_available",
  "rerun_required": false,
  "scope": "C_qc_pep_full",
  "operational_curves": 465,
  "operational_local_curves": 255,
  "operational_donor_curves": 210,
  "operational_by_province": {
    "BC": 163,
    "QC": 302
  },
  "review_required_curves": 240,
  "excluded_curves": 0,
  "no_model_curves": 454,
  "national_holdout": "failed",
  "v1_used": false,
  "source_mix": {
    "global_v2_curves": 1708,
    "global_v2_area_share": 0.475785,
    "ws4_v2_curves": 1064,
    "ws4_v2_area_share": 0.379495,
    "ws4_bcqc_core_area_share": 0.172466,
    "ws4_transfer_area_share": 0.207029,
    "reported_bcqc_operational_share_of_mapped": 0.4950013264969326,
    "reported_operational_share_of_national_ws4": 0.23674834216410096
  },
  "fit_evidence": {
    "note": "local fit bias is in-sample; donor bias is out-of-sample at the stratum, not tile validation"
  },
  "qc_pep_regressions": 52,
  "remaining_no_model": {
    "total": 454,
    "BC": {
      "insufficient": 14,
      "no_species": 244
    },
    "QC": {
      "insufficient": 7,
      "no_species": 184,
      "M29": 5
    }
  },
  "sustainable_119m": {
    "annual_min_m3": 118976560.89262693,
    "annual_max_m3": 122151928.16660044,
    "annual_mean_m3": 119944168.32408753,
    "period_shortfall_m3": 0.0
  },
  "operable_119m": {
    "annual_min_m3": 95585920.16901284,
    "annual_max_m3": 123307962.40446676,
    "annual_mean_m3": 111128378.1247487,
    "period_shortfall_m3": 845965881.6935377,
    "max_operable_harvest_m3": 80100575.19565934
  },
  "osecan": {
    "sustainable_primary_matches": 7,
    "sustainable_secondary_matches": 7,
    "operable_primary_matches": 7,
    "operable_secondary_matches": 6
  },
  "reason": "scope C QC PEP full diagnostic complete; no national validation"
}
```

## 6. Integrity

- WS4 validate: `Dataset is valid → /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/tmp/ws4_v2_operational/dataset_scope_c`.
- Official OSeCAN unchanged: `True`
  (146 files, SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`).
- Chain v5.1 unchanged: `True`
  (SHA-256 `b43b34ce4b52f544cc47abf5cfeb88788161060c3a829b68bb89610ddc99743f`).
- v1 dataset (`experimental_no_fit`, read-only) byte-identical:
  `True`.
- No unexpected deletions: `True`.
- v2 source commit: `263e661`; status commit `82c72ea`.

## 7. Interpretation

Scope C is a bounded diagnostic: 37.9% of
WS4-mapped area is v2 total, with 17.2%
BC/QC core. It is not a national yield, AAC, policy supply, or investment
case. National holdout failed; QC delay/hump, missing BEC/species evidence,
and the 454 no-model curves remain. No v1 baseline or fallback is used.
