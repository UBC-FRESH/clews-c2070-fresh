# WS4 119 Mm3 on the corrected v2/raw operational curve set

**Status:** flagged diagnostic. This is not a validated national yield, AAC,
policy supply, legal THLB, investment case, official OSeCAN change, or chain
v5.1 revision.

## 1. Correction and source policy

The earlier v2 run used the experimental v1 transform as a fallback for cells
without a v2 operational curve. That transform is an unfitted, hand-made
experiment (`experimental_no_fit`), not a production curve and not a valid
fallback or baseline. That run is retained only as an
`experimental_reference`.

The corrected policy is `v2_else_raw`:

- `v2_core` and `v2_transfer` are used where the cell is fitted, not
  regression-flagged, and supported.
- Cells without eligible v2 coverage use **raw RSYC** (`b1 * exp(-b4*age) *
  (1 - exp(-b2*age))**b3`), not v1.
- If raw RSYC is unavailable, the cell/curve is withheld. No cell was
  withheld in this build.

The primary comparison below is corrected v2/raw versus the all-raw RSYC
baseline. The experimental v1-fallback run is a separate, clearly labelled
reference.

## 2. Coverage

| Policy | v2_core | v2_transfer | raw_rsyc | withheld | Area Mha |
|---|---|---|---|---|---|
| corrected v2_else_raw (cells) | 487 | 1440 | 2021 | 0 | 422.476 |
| corrected v2_else_raw (area share) | 22.27% | 28.93% | 48.80% | 0.00% | 422.476 |
| raw baseline (cells) | 0 | 0 | 3948 | 0 | 422.476 |

The supplied diagnostic flag was 47.7% of curves / about 51% of area on v2.
The corrected build measures 48.81%
of all operational cells and 51.20% of
operational area as v2, with 2,021 raw RSYC cells and
0 withheld cells.

- Corrected dataset: 1,927 of 3,948 cells
  (48.81%) and
  51.20% of area use v2;
  2,021 cells and 48.80% of
  area use raw RSYC; 0 cells are withheld.
- WS4-mapped cells: 1,215
  of 2,723 use v2
  (41.65%
  of mapped area); 1,508
  cells use raw RSYC
  (58.35%
  of mapped area); 0
  cells are withheld.
- WS4 mapping: 718
  of 719 curves
  mapped, 2,723
  operational cells attached.
- Flags in the corrected WS4-mapped cells: regression
  763 rows (37.48%
  area), no-level 185 rows, SCANFI-unsupported
  37 rows. These use raw RSYC.
- National holdout gate: `failed`. BC core and ON fallback are present and
  flagged, not resolved.

V100 is not preserved. Corrected vs raw RSYC V100: max
768.440304 m3/ha, mean
35.707959 m3/ha, median
3.123283 m3/ha;
421 of 718 curves exceed
0.01 m3/ha. Corrected vs experimental v1 V100: max
768.440000 m3/ha (reference only).

## 3. Sustainable 119 Mm3/yr

| Metric | Unit | raw RSYC | corrected v2/raw | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 119,040,196.499731 | 119,059,146.812853 | +18,950.313122 | +0.0159% |
| annual_max_m3 | m3/yr | 122,452,006.950946 | 122,148,608.017069 | -303,398.933877 | -0.2478% |
| annual_mean_m3 | m3/yr | 119,877,856.917964 | 119,959,205.616138 | +81,348.698174 | +0.0679% |
| annual_cv | fraction | 0.008408 | 0.007136 | -0.001271 | -15.1199% |
| period_shortfall_m3 | m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| selected_blocks | blocks | 312,625.000000 | 237,174.000000 | -75,451.000000 | -24.1347% |
| selected_area_ha | ha | 83,309,366.610000 | 72,664,441.650000 | -10,644,924.960000 | -12.7776% |

Annual harvest by province on the chain-scaled 119 Mm3 basis:

| Province | Raw Mm3/yr | Corrected Mm3/yr | Delta Mm3/yr | Delta % |
|---|---|---|---|---|
| CAN | 118.977339 | 118.977339 | +0.000000 | +0.0000% |
| AB | 22.787781 | 22.798876 | +0.011095 | +0.0487% |
| BC | 39.680871 | 39.676393 | -0.004478 | -0.0113% |
| MB | 1.211493 | 1.158012 | -0.053480 | -4.4144% |
| NB | 6.202322 | 6.198505 | -0.003817 | -0.0615% |
| NL | 1.453098 | 1.459873 | +0.006775 | +0.4663% |
| NS | 2.709273 | 2.719858 | +0.010584 | +0.3907% |
| NT | 0.038984 | 0.037409 | -0.001575 | -4.0391% |
| NU | 0.000000 | 0.000000 | +0.000000 | n/a |
| ON | 13.454206 | 13.547139 | +0.092933 | +0.6907% |
| PE | 0.302563 | 0.305295 | +0.002732 | +0.9030% |
| QC | 26.604261 | 26.540394 | -0.063866 | -0.2401% |
| SK | 4.488007 | 4.491088 | +0.003080 | +0.0686% |
| YT | 0.044481 | 0.044497 | +0.000016 | +0.0350% |

## 4. Operable 119 Mm3/yr

| Metric | Unit | raw RSYC | corrected v2/raw | Delta | Delta % |
|---|---|---|---|---|---|
| annual_min_m3 | m3/yr | 97,678,239.435455 | 95,695,510.047007 | -1,982,729.388449 | -2.0299% |
| annual_max_m3 | m3/yr | 122,964,664.673125 | 123,265,798.774185 | +301,134.101059 | +0.2449% |
| annual_mean_m3 | m3/yr | 113,090,479.701327 | 110,957,448.357233 | -2,133,031.344093 | -1.8861% |
| annual_cv | fraction | 0.071382 | 0.078758 | +0.007377 | +10.3339% |
| period_shortfall_m3 | m3 | 630,980,455.164776 | 858,196,541.109959 | +227,216,085.945183 | +36.0100% |
| selected_blocks | blocks | 351,067.000000 | 285,382.000000 | -65,685.000000 | -18.7101% |
| selected_area_ha | ha | 76,527,369.180000 | 66,407,695.650000 | -10,119,673.530000 | -13.2236% |
| province_shortfall_m3 | m3 | 758,443,838.947046 | 983,126,263.489616 | +224,682,424.542571 | +29.6241% |
| max_nominal_control_m3 | m3/yr | 67,618,616.861502 | 78,676,275.339667 | +11,057,658.478165 | +16.3530% |
| max_operable_harvest_m3 | m3/yr | 68,463,420.889013 | 79,600,029.914286 | +11,136,609.025273 | +16.2665% |

The operable landbase reuses the unchanged `screen_core30` mask. It is an
area-share proxy, not legal THLB, a slope screen, or a road/tenure overlay.
No target is forced.

## 5. Chain residues and product shares

| Section | Basis | Metric | Unit | Raw RSYC | Corrected | Delta | Delta % |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest_m3 | m3 | 118,977,339.100000 | 118,977,339.100000 | +0.000000 | +0.0000% |
| sustainable | sustainable_119m | solid_product_m3 | m3 | 37,537,789.235149 | 37,540,516.849810 | +2,727.614661 | +0.0073% |
| sustainable | sustainable_119m | pulp_product_odt | odt | 12,098,592.607596 | 12,097,246.677982 | -1,345.929614 | -0.0111% |
| sustainable | sustainable_119m | process_residue_pj | PJ | 498.576196 | 498.576278 | +0.000082 | +0.0000% |
| sustainable | sustainable_119m | harvest_residue_gross_pj | PJ | 446.393568 | 446.440984 | +0.047416 | +0.0106% |
| sustainable | sustainable_119m | total_residue_gross_pj | PJ | 944.969764 | 945.017262 | +0.047498 | +0.0050% |
| sustainable | sustainable_119m | solid_product_share_of_harvest | fraction | 0.315504 | 0.315527 | +0.000023 | +0.0073% |
| sustainable | sustainable_119m | pulp_odt_per_m3 | odt/m3 | 0.101688 | 0.101677 | -0.000011 | -0.0111% |
| operable | operable_119m | harvest_m3 | m3 | 119,090,852.014442 | 119,156,484.529465 | +65,632.515023 | +0.0551% |
| operable | operable_119m | solid_product_m3 | m3 | 37,724,357.446509 | 37,750,327.447766 | +25,970.001258 | +0.0688% |
| operable | operable_119m | pulp_product_odt | odt | 12,069,947.163582 | 12,076,261.728031 | +6,314.564449 | +0.0523% |
| operable | operable_119m | process_residue_pj | PJ | 499.220754 | 499.515617 | +0.294863 | +0.0591% |
| operable | operable_119m | harvest_residue_gross_pj | PJ | 445.000153 | 445.163747 | +0.163594 | +0.0368% |
| operable | operable_119m | total_residue_gross_pj | PJ | 944.220907 | 944.679364 | +0.458458 | +0.0486% |
| operable | operable_119m | solid_product_share_of_harvest | fraction | 0.316770 | 0.316813 | +0.000043 | +0.0137% |
| operable | operable_119m | pulp_odt_per_m3 | odt/m3 | 0.101351 | 0.101348 | -0.000003 | -0.0028% |

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` uses the same harvest denominator. The sustainable primary
basis is the achieved 100-year average scaled to the frozen 118,977,339.1
m3/yr control; the operable primary basis is the first-period annual average.

## 6. OSeCAN outputs

| Section | Basis | Stream | Availability | Metric | Raw RSYC | Corrected | Delta |
|---|---|---|---|---|---|---|---|
| sustainable | sustainable_119m | harvest | harvest_recovery_035 | pj | 156.237749 | 156.254344 | +0.016596 |
| sustainable | sustainable_119m | harvest | harvest_recovery_060 | pj | 267.836141 | 267.864590 | +0.028450 |
| sustainable | sustainable_119m | harvest | harvest_recovery_075 | pj | 334.795176 | 334.830738 | +0.035562 |
| sustainable | sustainable_119m | process | process_availability_000 | pj | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_119m | process | process_availability_025 | pj | 124.644049 | 124.644069 | +0.000020 |
| sustainable | sustainable_119m | process | process_availability_050 | pj | 249.288098 | 249.288139 | +0.000041 |
| sustainable | sustainable_119m | process | process_availability_075 | pj | 373.932147 | 373.932208 | +0.000061 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_035 | pj | 157.420284 | 157.543841 | +0.123557 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_060 | pj | 269.863344 | 270.075156 | +0.211813 |
| sustainable | sustainable_achieved | harvest | harvest_recovery_075 | pj | 337.329179 | 337.593945 | +0.264766 |
| sustainable | sustainable_achieved | process | process_availability_000 | pj | 0.000000 | 0.000000 | +0.000000 |
| sustainable | sustainable_achieved | process | process_availability_025 | pj | 125.587457 | 125.672701 | +0.085244 |
| sustainable | sustainable_achieved | process | process_availability_050 | pj | 251.174914 | 251.345402 | +0.170488 |
| sustainable | sustainable_achieved | process | process_availability_075 | pj | 376.762372 | 377.018103 | +0.255731 |
| operable | operable_119m | harvest | harvest_recovery_035 | pj | 155.750053 | 155.807311 | +0.057258 |
| operable | operable_119m | harvest | harvest_recovery_060 | pj | 267.000092 | 267.098248 | +0.098157 |
| operable | operable_119m | harvest | harvest_recovery_075 | pj | 333.750114 | 333.872810 | +0.122696 |
| operable | operable_119m | process | process_availability_000 | pj | 0.000000 | 0.000000 | +0.000000 |
| operable | operable_119m | process | process_availability_025 | pj | 124.805189 | 124.878904 | +0.073716 |
| operable | operable_119m | process | process_availability_050 | pj | 249.610377 | 249.757809 | +0.147432 |
| operable | operable_119m | process | process_availability_075 | pj | 374.415566 | 374.636713 | +0.221147 |
| operable | sustainable_achieved | harvest | harvest_recovery_035 | pj | 146.010320 | 142.730515 | -3.279805 |
| operable | sustainable_achieved | harvest | harvest_recovery_060 | pj | 250.303406 | 244.680883 | -5.622523 |
| operable | sustainable_achieved | harvest | harvest_recovery_075 | pj | 312.879258 | 305.851104 | -7.028154 |
| operable | sustainable_achieved | process | process_availability_000 | pj | 0.000000 | 0.000000 | +0.000000 |
| operable | sustainable_achieved | process | process_availability_025 | pj | 118.675837 | 116.507405 | -2.168432 |
| operable | sustainable_achieved | process | process_availability_050 | pj | 237.351675 | 233.014810 | -4.336864 |
| operable | sustainable_achieved | process | process_availability_075 | pj | 356.027512 | 349.522216 | -6.505297 |

| Section | Stream | Availability | Metric | Raw RSYC | Corrected |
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

## 7. Experimental v1-fallback reference

The archived experimental v1-fallback case run is retained only as `experimental_reference`; it is invalid as a v2 supply result.

| Section | Metric | Experimental v1 fallback | Corrected | Delta | Delta % |
|---|---|---|---|---|---|
| sustainable | annual_min_m3 | 119,907,992.806131 | 119,059,146.812853 | -848,845.993278 | -0.7079% |
| sustainable | annual_max_m3 | 129,008,402.930465 | 122,148,608.017069 | -6,859,794.913396 | -5.3173% |
| sustainable | annual_mean_m3 | 121,984,637.891603 | 119,959,205.616138 | -2,025,432.275465 | -1.6604% |
| sustainable | period_shortfall_m3 | 0.000000 | 0.000000 | +0.000000 | n/a |
| operable | annual_min_m3 | 77,784,821.801082 | 95,695,510.047007 | +17,910,688.245925 | +23.0259% |
| operable | annual_max_m3 | 125,438,422.580550 | 123,265,798.774185 | -2,172,623.806365 | -1.7320% |
| operable | annual_mean_m3 | 105,118,339.109615 | 110,957,448.357233 | +5,839,109.247619 | +5.5548% |
| operable | period_shortfall_m3 | 1,385,899,999.038539 | 858,196,541.109959 | -527,703,457.928580 | -38.0766% |

## 8. Integrity evidence

- WS4 validate: `Dataset is valid → /srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/tmp/ws4_v2_operational/dataset_corrected`.
- v1 dataset (`experimental_no_fit`, read-only) byte-identical:
  `True`.
- Frozen chain v5.1 unchanged: `True`
  (tree SHA-256 `b43b34ce4b52f544cc47abf5cfeb88788161060c3a829b68bb89610ddc99743f`).
- Official OSeCAN unchanged: `True`
  (146 files, SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`).
- No unexpected deletions: `True`.
- v2 source commit: `263e661`.

## 9. Is the diagnostic still meaningful?

Yes, but only as a bounded operational-curve sensitivity. About half of the
operational area is v2 and about half is raw RSYC; the corrected run isolates
the effect of replacing raw RSYC with the fitted v2 operational curves on the
v2-covered area. The national holdout gate failed and no national validation
is claimed. The result is not an AAC, policy supply, or investment case.

## 10. Caveats

- v1 is `experimental_no_fit` wherever it appears; it is not production and
  not a valid fallback or baseline.
- Raw RSYC is the fitted yield model, not a merchantable-volume conversion.
- The v2 operational set is fitted on a subset of the national domain; its
  coverage is reported above.
- Official OSeCAN, chain v5.1, and the v1 experimental dataset are unchanged.
