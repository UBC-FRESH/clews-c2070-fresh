# WS4 119 Mm3 on the strict v4.2 operational subset

**Status:** flagged diagnostic. Not a validated national yield, AAC, policy
supply, legal THLB, investment case, official OSeCAN change, or chain v5.1
revision.

## 1. Strict applicability set (v4.2)

- Status commit: `f452c26`; source: `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/ui/public/data/yield_curves/v2_status.json`.
- Operational **98** (BC 26, QC 72).
- Review-required **142**; excluded **214**; no-model **705**.
- Review gate reasons: bec_mismatch 2, group_fallback_gate 91, level_gate 5, model_misfit 1, no_matching_psp 25, review_flag 18.
- UID 1023 is `review_required / model_misfit`; the displayed F3 PSP cloud
  has 0 PICE.MAR points. It is not used as v2.
- `v2_operational` is used only for the 98 operational curves and for
  transfer-province curves that pass their own no-regression/no-unsupported
  rules. Review-required, excluded, no-model, no-level, regression, and
  unsupported curves use **raw RSYC**.
- No v1 is used. v1 remains `experimental_no_fit` and is not a benchmark or
  fallback.

| Disposition | Curves | BC | QC | Area Mha |
|---|---|---|---|---|
| operational | 98 | 26 | 72 | 25.771 |
| review_required | 142 | 101 | 41 | 27.237 |
| excluded | 214 | 137 | 77 | 40.270 |
| no_model | 705 | 221 | 484 | 54.993 |

## 2. Source mix

| Scope | v2_operational | v2_core | v2_transfer | raw_rsyc | withheld |
|---|---|---|---|---|---|
| Global cells | 1,538 | 98 | 1,440 | 2,410 | 0 |
| Global area | 35.03% | 6.10% | 28.93% | 64.97% | 0.00% |
| WS4-mapped cells | 1,004 | 53 | 951 | 1,719 | 0 |
| WS4-mapped area | 23.07% | 2.37% | 20.70% | 76.93% | 0.00% |

- Strict v2 coverage is low: 23.07% of WS4-mapped area,
  of which 2.37% is BC/QC core and
  20.70% is transfer-province.
- The 273-curve run had 1,104 WS4-mapped v2 cells and
  29.53% WS4-mapped v2 area; strict removes
  100 additional WS4-mapped v2 cells
  (29.53% -> 23.07%).
- Global v2 area falls from 41.67% to
  35.03%.
- Flags in the strict WS4-mapped cells: regression 763
  rows (37.48% area), no-level
  185 rows, SCANFI-unsupported 37
  rows. All use raw RSYC.
- V100 is not preserved: max 226.579100 m3/ha, mean
  18.291883 m3/ha, 330
  of 718 curves above 0.01 m3/ha.
- National holdout failed; QC delay/hump and no-model coverage remain.

## 3. Strict v2/raw versus all-raw RSYC

### Sustainable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Strict | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 119,040,196.499731 | 118,901,420.737758 | -138,775.761972 | -0.1166% |
| annual_max_m3 | m3/yr | 122,452,006.950946 | 122,139,677.599660 | -312,329.351286 | -0.2551% |
| annual_mean_m3 | m3/yr | 119,877,856.917964 | 119,938,224.708894 | +60,367.790930 | +0.0504% |
| annual_cv | fraction | 0.008408 | 0.007686 | -0.000722 | -8.5829% |
| period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| selected_blocks | blocks | 312,625.000000 | 311,118.000000 | -1,507.000000 | -0.4820% |
| selected_area_ha | ha | 83,309,366.610000 | 81,875,972.790000 | -1,433,393.820000 | -1.7206% |

The annual minimum is below the nominal annual rate by
0.0759 Mm3/yr,
while the 10-year period shortfall remains zero.

| Province | Raw Mm3/yr | Strict Mm3/yr | Delta Mm3/yr | Delta % |
|---|---|---|---|---|
| CAN | 118.977339 | 118.977339 | +0.000000 | +0.0000% |
| AB | 22.787781 | 22.759544 | -0.028237 | -0.1239% |
| BC | 39.680871 | 39.661784 | -0.019087 | -0.0481% |
| MB | 1.211493 | 1.158079 | -0.053414 | -4.4089% |
| NB | 6.202322 | 6.199529 | -0.002793 | -0.0450% |
| NL | 1.453098 | 1.460527 | +0.007429 | +0.5112% |
| NS | 2.709273 | 2.720580 | +0.011307 | +0.4173% |
| NT | 0.038984 | 0.037428 | -0.001556 | -3.9915% |
| NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| ON | 13.454206 | 13.563711 | +0.109505 | +0.8139% |
| PE | 0.302563 | 0.305585 | +0.003022 | +0.9988% |
| QC | 26.604261 | 26.574941 | -0.029319 | -0.1102% |
| SK | 4.488007 | 4.491173 | +0.003166 | +0.0705% |
| YT | 0.044481 | 0.044459 | -0.000022 | -0.0503% |

### Operable 119 Mm3/yr

| Metric | Unit | Raw RSYC | Strict | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 97,678,239.435455 | 96,628,137.507282 | -1,050,101.928173 | -1.0751% |
| annual_max_m3 | m3/yr | 122,964,664.673125 | 123,252,326.286174 | +287,661.613049 | +0.2339% |
| annual_mean_m3 | m3/yr | 113,090,479.701327 | 112,342,280.164335 | -748,199.536992 | -0.6616% |
| annual_cv | fraction | 0.071382 | 0.077369 | +0.005987 | +8.3877% |
| period_shortfall_m3 | m3 | 630,980,455.164776 | 725,312,524.778045 | +94,332,069.613269 | +14.9501% |
| selected_blocks | blocks | 351,067.000000 | 340,949.000000 | -10,118.000000 | -2.8821% |
| selected_area_ha | ha | 76,527,369.180000 | 74,104,099.200000 | -2,423,269.980000 | -3.1665% |
| province_shortfall_m3 | m3 | 758,443,838.947046 | 858,671,999.321903 | +100,228,160.374857 | +13.2150% |
| max_nominal_control_m3 | m3/yr | 67,618,616.861502 | 81,481,514.539214 | +13,862,897.677712 | +20.5016% |
| max_operable_harvest_m3 | m3/yr | 68,463,420.889013 | 83,725,155.405346 | +15,261,734.516333 | +22.2918% |

No target is forced; provincial shortfalls are retained. The operable landbase
is the unchanged share-based `screen_core30` proxy, not legal THLB, a slope
screen, or a road/tenure overlay.

### Chain residues and product shares

| Section | Basis | Metric | Unit | Raw | Strict | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | +0.000000 | +0.0000% |
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,789.235149 | 37,536,744.787481 | -1,044.447668 | -0.0028% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,592.607596 | 12,098,265.379068 | -327.228527 | -0.0027% |
| sustainable | sustainable_119m | process_residue_pj | PJ | 498.576196 | 498.573906 | -0.002290 | -0.0005% |
| sustainable | sustainable_119m | harvest_residue_gross_pj | PJ | 446.393568 | 446.497065 | +0.103498 | +0.0232% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 944.969764 | 945.070972 | +0.101208 | +0.0107% |
| sustainable | sustainable_119m | solid_product_share_of_harvest | fraction | 0.315504 | 0.315495 | -0.000009 | -0.0028% |
| sustainable | sustainable_119m | pulp_odt_per_m3 | odt/m3 | 0.101688 | 0.101685 | -0.000003 | -0.0027% |
| operable | operable_119m | harvest_m3 | m3 | 119,090,852.014442 | 119,340,966.257232 | +250,114.242790 | +0.2100% |
| operable | operable_119m | solid_product_m3 | m3 | 37,724,357.446509 | 37,794,700.190308 | +70,342.743800 | +0.1865% |
| operable | operable_119m | pulp_product_odt | odt | 12,069,947.163582 | 12,100,102.794223 | +30,155.630640 | +0.2498% |
| operable | operable_119m | process_residue_pj | PJ | 499.220754 | 500.279248 | +1.058494 | +0.2120% |
| operable | operable_119m | harvest_residue_gross_pj | PJ | 445.000153 | 445.832556 | +0.832404 | +0.1871% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.220907 | 946.111804 | +1.890898 | +0.2003% |
| operable | operable_119m | solid_product_share_of_harvest | fraction | 0.316770 | 0.316695 | -0.000074 | -0.0235% |
| operable | operable_119m | pulp_odt_per_m3 | odt/m3 | 0.101351 | 0.101391 | +0.000040 | +0.0397% |

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` uses the same harvest denominator. The sustainable primary
basis is the achieved 100-year average scaled to 118,977,339.1 m3/yr; the
operable primary basis is the first-period annual average.

### OSeCAN outputs

| Section | Basis | Stream | Availability | Raw PJ | Strict PJ | Delta |
|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest | harvest_recovery_035 | 156.237749 | 156.273973 | +0.036224 |
| sustainable | sustainable_119m | harvest | harvest_recovery_060 | 267.836141 | 267.898239 | +0.062099 |
| sustainable | sustainable_119m | harvest | harvest_recovery_075 | 334.795176 | 334.872799 | +0.077623 |
| sustainable | sustainable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_119m | process | process_availability_025 | 124.644049 | 124.643477 | -0.000572 |
| sustainable | sustainable_119m | process | process_availability_050 | 249.288098 | 249.286953 | -0.001145 |
| sustainable | sustainable_119m | process | process_availability_075 | 373.932147 | 373.930430 | -0.001717 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_035 | 157.420284 | 157.536074 | +0.115790 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_060 | 269.863344 | 270.061841 | +0.198497 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_075 | 337.329179 | 337.577301 | +0.248122 |
| sustainable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_achieved | process | process_availability_025 | 125.587457 | 125.650123 | +0.062666 |
| sustainable | sustainable_achieved | process | process_availability_050 | 251.174914 | 251.300246 | +0.125332 |
| sustainable | sustainable_achieved | process | process_availability_075 | 376.762372 | 376.950369 | +0.187998 |
| operable | operable_119m | harvest | harvest_recovery_035 | 155.750053 | 156.041395 | +0.291341 |
| operable | operable_119m | harvest | harvest_recovery_060 | 267.000092 | 267.499534 | +0.499442 |
| operable | operable_119m | harvest | harvest_recovery_075 | 333.750114 | 334.374417 | +0.624303 |
| operable | operable_119m | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | operable_119m | process | process_availability_025 | 124.805189 | 125.069812 | +0.264623 |
| operable | operable_119m | process | process_availability_050 | 249.610377 | 250.139624 | +0.529247 |
| operable | operable_119m | process | process_availability_075 | 374.415566 | 375.209436 | +0.793870 |
| operable | sustainable_achieved | harvest | harvest_recovery_035 | 146.010320 | 144.688733 | -1.321587 |
| operable | sustainable_achieved | harvest | harvest_recovery_060 | 250.303406 | 248.037828 | -2.265578 |
| operable | sustainable_achieved | harvest | harvest_recovery_075 | 312.879258 | 310.047285 | -2.831973 |
| operable | sustainable_achieved | process | process_availability_000 | 0.000000 | 0.000000 | +0.000000 |
| operable | sustainable_achieved | process | process_availability_025 | 118.675837 | 117.936326 | -0.739512 |
| operable | sustainable_achieved | process | process_availability_050 | 237.351675 | 235.872651 | -1.479024 |
| operable | sustainable_achieved | process | process_availability_075 | 356.027512 | 353.808977 | -2.218535 |

| Section | Stream | Availability | Metric | Raw | Strict |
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

## 4. Effect of moving from 273 audited to 98 strict curves

| Section | Metric | Unit | 273 operational | Strict 98 | Delta | Delta % |
|---|---|---|---|---|---|---|
| sustainable | annual_min_m3 | m3/yr | 119,028,772.524168 | 118,901,420.737758 | -127,351.786409 | -0.1070% |
| sustainable | annual_max_m3 | m3/yr | 122,155,132.385871 | 122,139,677.599660 | -15,454.786211 | -0.0127% |
| sustainable | annual_mean_m3 | m3/yr | 120,020,223.068733 | 119,938,224.708894 | -81,998.359839 | -0.0683% |
| sustainable | annual_cv | fraction | 0.008390 | 0.007686 | -0.000703 | -8.3846% |
| sustainable | period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| sustainable | selected_blocks | blocks | 236,953.000000 | 311,118.000000 | +74,165.000000 | +31.2995% |
| sustainable | selected_area_ha | ha | 72,332,488.080000 | 81,875,972.790000 | +9,543,484.710000 | +13.1939% |
| operable | annual_min_m3 | m3/yr | 96,337,679.520395 | 96,628,137.507282 | +290,457.986887 | +0.3015% |
| operable | annual_max_m3 | m3/yr | 123,236,369.539020 | 123,252,326.286174 | +15,956.747154 | +0.0129% |
| operable | annual_mean_m3 | m3/yr | 111,923,017.188368 | 112,342,280.164335 | +419,262.975967 | +0.3746% |
| operable | annual_cv | fraction | 0.077275 | 0.077369 | +0.000093 | +0.1209% |
| operable | period_shortfall_m3 | m3 | 763,563,829.134209 | 725,312,524.778045 | -38,251,304.356164 | -5.0096% |
| operable | selected_blocks | blocks | 287,875.000000 | 340,949.000000 | +53,074.000000 | +18.4365% |
| operable | selected_area_ha | ha | 66,888,978.750000 | 74,104,099.200000 | +7,215,120.450000 | +10.7867% |
| operable | province_shortfall_m3 | m3 | 899,798,857.599240 | 858,671,999.321903 | -41,126,858.277337 | -4.5707% |
| operable | max_nominal_control_m3 | m3/yr | 81,689,149.555149 | 81,481,514.539214 | -207,635.015935 | -0.2542% |
| operable | max_operable_harvest_m3 | m3/yr | 83,785,648.405783 | 83,725,155.405346 | -60,493.000437 | -0.0722% |

| Section | Basis | Metric | Unit | 273 operational | Strict 98 | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,529,647.847997 | 37,536,744.787481 | +7,096.939484 | +0.0189% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,100,658.550580 | 12,098,265.379068 | -2,393.171512 | -0.0198% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 945.086835 | 945.070972 | -0.015863 | -0.0017% |
| operable | operable_119m | solid_product_m3 | m3 | 37,770,640.850553 | 37,794,700.190308 | +24,059.339755 | +0.0637% |
| operable | operable_119m | pulp_product_odt | odt | 12,084,773.012058 | 12,100,102.794223 | +15,329.782165 | +0.1269% |
| operable | operable_119m | total_residue_gross_pj | PJ | 945.193194 | 946.111804 | +0.918610 | +0.0972% |

The strict gate removes most BC/QC v2 area but leaves the national sustainable
and operable aggregates close to the 273-curve run: sustainable mean changes
by -0.068%,
operable mean by +0.375%,
and operable period shortfall by -5.010%.
The maximum operable level is essentially unchanged
(-0.072%).
The diagnostic therefore changes little at national scale despite the much
lower v2 coverage, because transfer-province v2 and raw RSYC dominate the
remaining area.

## 5. Portal status handoff

The live portal status still says `rerun_required`; the next status build
should use:

```json
{
  "status": "diagnostic_available",
  "rerun_required": false,
  "strict_operational_curves": 98,
  "review_required_curves": 142,
  "excluded_curves": 214,
  "no_model_curves": 705,
  "national_holdout": "failed",
  "v1_used": false,
  "source_mix": {
    "global_v2_curves": 1538,
    "global_v2_area_share": 0.350308,
    "ws4_v2_curves": 1004,
    "ws4_v2_area_share": 0.230704,
    "ws4_bcqc_core_v2_area_share": 0.023675,
    "ws4_transfer_v2_area_share": 0.207029
  },
  "sustainable_119m": {
    "annual_min_m3": 118901420.73775837,
    "annual_max_m3": 122139677.59966014,
    "annual_mean_m3": 119938224.70889418,
    "period_shortfall_m3": 0.0
  },
  "operable_119m": {
    "annual_min_m3": 96628137.5072821,
    "annual_max_m3": 123252326.28617424,
    "annual_mean_m3": 112342280.1643347,
    "period_shortfall_m3": 725312524.778045,
    "max_operable_harvest_m3": 83725155.40534584
  },
  "osecan": {
    "sustainable_primary_matches": 7,
    "sustainable_secondary_matches": 7,
    "operable_primary_matches": 7,
    "operable_secondary_matches": 6
  },
  "reason": "strict v4.2 98-curve diagnostic complete; no national validation"
}
```

## 6. Integrity

- WS4 validate: `Dataset is valid → /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/tmp/ws4_v2_operational/dataset_strict`.
- Official OSeCAN unchanged: `True`
  (146 files, SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`).
- Chain v5.1 unchanged: `True`
  (SHA-256 `b43b34ce4b52f544cc47abf5cfeb88788161060c3a829b68bb89610ddc99743f`).
- v1 dataset (`experimental_no_fit`, read-only) byte-identical:
  `True`.
- No unexpected deletions: `True`.
- v2 source commit: `263e661`; status commit `f452c26`.

## 7. Interpretation

The strict diagnostic is a bounded sensitivity with only
23.1% of WS4-mapped area on v2, almost all of it
transfer-province rather than BC/QC core. It is not a national yield, AAC,
policy supply, or investment case. National holdout failed; QC delay/hump and
no-model coverage remain. No v1 baseline or fallback is used.
