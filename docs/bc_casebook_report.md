# BC yield-curve casebook

Diagnostic analysis of all 485 BC curves. No national/WS4, OSeCAN, chain, or data-submodule state is changed.

> **Published v4.18 status (2026-11-29):** BC live is **24 operational** = 4 verified + 8 provisional exact + 7 group + 5 unused-anchor diagnostic-only curves; **256 review**; **205 no-model**. The two local-unimodal curves (773, 800) were demoted after visual inspection of the v4.17 contact sheet; the five unused-anchor curves (796, 2421, 2672, 2678, 2924) are the only new BC additions over v4.16. None is VERIFIED. Sections below are the pre-publication casebook analysis; the v4.16 gate and the v4.17/v4.18 correction are recorded at the end.

## Headline

- Tiers before fixes: **works_well 3**, **fixable 62**, **broken 420** (total 485).
- Current v2 status: local 72, donor 91, review 64, no_model 258.
- After data-supported fixes: **operational 11** (3 already well-supported + 8 fixed: 8 exact-species, 0 group fallback), **fixable 54**, **broken 420**.
- Of the 163 curves currently labelled operational, only **3 pass every gate**; 49 are fixable and **111 are broken** (83 still have a v2 payload, 28 have no payload).
- Paired bias on the 6 fixed curves that had a v2/PSP bias before the fix: median |log| 0.240 -> 0.202; within ±20% 16.7% -> 50.0%.
- Held-out older-half bias on fixed curves: median |log| 0.175, within ±20% 57.1%. This is the honest test; the all-points median is in-sample.

## What works well

Only the curves below clear every pre-registered gate: exact-species PSP n>=20, same-BEC share>=0.8, local/donor operational status, |median log bias|<=0.2, v2/raw V100 in 0.5-2.0, plausible CMAI, and no severe model flag.

| curve_uid | tile_id | species | bec_curve | psp_exact_n | psp_match_bec_share | v2_status_label | v2_raw_ratio_v100 | psp_bias_log | v2_cmai | v2_cmai_age |
|---|---|---|---|---|---|---|---|---|---|---|
| 771 | E5 | LARI.LAR | ICH | 90 | 0.82 | local | 1.14 | 0.03 | 4.30 | 63.00 |
| 1117 | F5 | LARI.LAR | ICH | 126 | 0.97 | local | 1.14 | -0.04 | 4.16 | 62.00 |
| 1125 | F6 | LARI.LAR | ICH | 44 | 0.86 | local | 1.14 | -0.06 | 4.09 | 62.00 |

The working family is narrow: LARI.LAR in ICH, with 44-126 exact-species points, 0.82-0.97 same-BEC share, v2/raw V100 ~1.14, and median bias between -0.065 and +0.027. This is a real, checkable family, not a broad BC success.

## What is fixable

62 curves have at least n>=10 species/group points and BEC share>=0.5 but fail a level, donor, payload, group-pooling, or thin-anchor gate. The data-supported fixes move 8 of them to operational; 54 remain fixable because the local evidence is too thin or the test fails.

| fix | applied | approved (operational) |
|---|---|---|
| (none) | 425 | 0 |
| local_group_level | 32 | 0 |
| local_species_bec_fit | 20 | 4 |
| local_level | 8 | 4 |

Fixable causes:

| tier | cause | curves |
|---|---|---|
| fixable | missing_v2_payload | 23 |
| fixable | group_pooling | 17 |
| fixable | bec_mixing | 8 |
| fixable | fit_bias_moderate | 5 |
| fixable | thin_monotone_vsane | 5 |
| fixable | sample_size | 3 |
| fixable | review_gate | 1 |

The largest fixable class is **missing v2 payload**: 51 operational curves in `v2_status.json` have no `v2_potential` curve in `v2_bc.json`; 23 of them pass the n>=10 gate and sit in the fixable tier. That is a status/payload mismatch, not a calibration success. The next class is **group pooling**: BROADLEAF and CONIFEROUS labels have no exact species, so they can only be explicit group anchors and are not promoted to exact-species operational status.

## What is broken

**420 of 485 curves (86.6%) are broken or unsupported.** The causes are dominated by missing evidence, not by a bad fit to a real cloud.

**111 of the 163 operational curves are in the broken tier.** Those are the highest-priority defects because they are being presented as usable yield. 83 of them still carry a v2 payload.

| tier | cause | curves |
|---|---|---|
| broken | no_exact_species | 101 |
| broken | no_tile_psp | 101 |
| broken | no_species_or_group | 84 |
| broken | v2_level_extreme | 41 |
| broken | insufficient_sample | 34 |
| broken | bec_mixing | 33 |
| broken | no_group | 20 |
| broken | bias_extreme | 6 |

PSP evidence classes across all 485 curves:

| evidence class | curves |
|---|---|
| no_exact_species_group_present | 101 |
| no_tile_psp | 101 |
| no_species_or_group | 84 |
| exact_20plus | 57 |
| group_20plus | 47 |
| thin_exact | 37 |
| thin_group | 27 |
| no_group | 20 |
| exact_10_19 | 11 |

The v2/raw V100 ratio is not random: it collapses to species/domain constants. That is the signature of a level/basis transfer, not a tile-level fit. The pre-registered 0.5-2.0 band therefore fails entire families.

| species | domain | v2/raw V100 | curves |
|---|---|---|---|
| PICE.MAR | boreal_spruce_fir | 1.37 | 30 |
| ABIE.BAL | boreal_spruce_fir | 1.37 | 29 |
| PICE.GLA | boreal_spruce_fir | 1.37 | 23 |
| PINU.CON | boreal_spruce_fir | 2.27 | 22 |
| CONIFEROUS | coastal | 2.62 | 20 |
| PSEU.MEN | coastal | 2.62 | 20 |
| BROADLEAF | coastal | 1.16 | 20 |
| PINU.BAN | boreal_spruce_fir | 2.27 | 16 |
| PICE.MAR | coastal_spruce | 3.85 | 12 |
| PINU.CON | boreal_spruce_fir | 2.28 | 8 |
| CONIFEROUS | moist_interior | 1.38 | 8 |
| LARI.LAR | moist_interior | 1.14 | 8 |
| PINU.CON | moist_interior | 1.24 | 8 |
| PICE.MAR | moist_interior | 1.33 | 8 |
| PSEU.MEN | moist_interior | 1.38 | 8 |
| ABIE.BAL | moist_interior | 1.33 | 7 |
| PINU.BAN | boreal_spruce_fir | 2.28 | 7 |
| PINU.PON | moist_interior | 1.24 | 6 |
| PINU.PON | boreal_spruce_fir | 2.27 | 6 |
| PINU.CON | dry_interior | 0.85 | 5 |

Status/payload inconsistencies: **51** operational curves have no v2 payload; **137** no_model curves still carry a v2 payload; **16** review curves have no payload. Cloud-mismatch no-model cases: 0; cross-species anchors: 0; zero-volume curves: 0. Six v2 payloads exceed CMAI 15; all six already fail a higher-priority evidence or level gate.
Donor gate: 141 curves are donor-calibrated; only 20 have complete per-curve donor comparison metrics, while 121 rely on BEC-level donor evidence. 10 per-curve metrics pass the gate, 8 of those curves are still broken on local evidence and 2 are fixable. 91 curves are labelled donor. A BEC-level donor gate pass is out-of-sample and is not used to override missing local evidence.

## Worst 30 broken curves

Ranked by the severity score (missing species/BEC evidence, extreme v2/raw level, bias, CMAI, cloud mismatch).

| curve_uid | tile_id | species | bec_curve | domain | tier | cause | psp_evidence_class | psp_tile_n | psp_exact_n | psp_group_n | psp_match_bec_share | v2_status_label | v2_raw_ratio_v100 | psp_bias_log | v2_cmai | v2_cmai_age | extreme_flags | severity_score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3242 | N3 | PICE.GLA | BWBS | boreal_spruce_fir | broken | no_species_or_group | no_species_or_group | 6 | 0 | 0 | — | donor | 1.37 | — | 2.56 | 70.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding;mature_level_low_review | 21.32 |
| 3109 | M5 | PICE.GLA | BWBS | boreal_spruce_fir | broken | no_species_or_group | no_species_or_group | 6 | 0 | 0 | — | donor | 1.37 | — | 1.87 | 69.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding;mature_level_low_review | 21.32 |
| 3139 | M7 | PICE.GLA | BWBS | boreal_spruce_fir | broken | no_species_or_group | no_species_or_group | 4 | 0 | 0 | — | donor | 1.37 | — | 3.02 | 70.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding;mature_level_low_review | 21.32 |
| 1768 | H4 | PINU.PON | IDF | dry_interior | broken | no_exact_species | no_exact_species_group_present | 579 | 0 | 159 | — | donor | 0.85 | — | 3.32 | 42.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding | 20.41 |
| 2886 | L3 | PSEU.MEN | ICH | moist_interior | broken | no_exact_species | no_exact_species_group_present | 19 | 0 | 5 | — | donor | 1.38 | — | 3.63 | 68.00 | juvenile_ratio_extreme_harmful;ratio_at10_below_0p01 | 19.82 |
| 1463 | G7 | PSEU.MEN | ICH | moist_interior | broken | no_species_or_group | no_species_or_group | 3 | 0 | 0 | — | donor | 1.38 | — | 4.41 | 68.00 | juvenile_ratio_extreme_harmful;ratio_at10_below_0p01 | 19.82 |
| 2618 | K3 | PSEU.MEN | ICH | moist_interior | broken | no_exact_species | no_exact_species_group_present | 398 | 0 | 151 | — | donor | 1.38 | — | 3.94 | 68.00 | juvenile_ratio_extreme_harmful;ratio_at10_below_0p01 | 19.82 |
| 2328 | J3 | PSEU.MEN | SBS | boreal_spruce_fir | broken | no_species_or_group | no_species_or_group | 178 | 0 | 0 | — | donor | — | — | — | — |  | 19.00 |
| 1765 | H4 | LARI.LAR | IDF | dry_interior | broken | no_species_or_group | no_species_or_group | 579 | 0 | 0 | — | donor | — | — | — | — |  | 19.00 |
| 1414 | G4 | LARI.LAR | IDF | dry_interior | broken | no_species_or_group | no_species_or_group | 376 | 0 | 0 | — | donor | — | — | — | — |  | 19.00 |
| 2662 | K5 | PSEU.MEN | SBS | boreal_spruce_fir | broken | no_exact_species | no_exact_species_group_present | 460 | 0 | 7 | — | donor | — | — | — | — |  | 19.00 |
| 2129 | I6 | PSEU.MEN | SBS | boreal_spruce_fir | broken | no_species_or_group | no_species_or_group | 10 | 0 | 0 | — | donor | — | — | — | — |  | 19.00 |
| 1485 | H1 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 103 | 0 | 103 | — | donor | 2.62 | — | 9.79 | 56.00 |  | 18.96 |
| 2248 | J2 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 136 | 0 | 79 | — | donor | 2.62 | — | 9.62 | 58.00 |  | 18.96 |
| 2807 | L2 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 14 | 0 | 14 | — | donor | 2.62 | — | 10.34 | 59.00 |  | 18.96 |
| 2454 | K1 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 1149 | 0 | 577 | — | donor | 2.62 | — | 11.76 | 59.00 |  | 18.96 |
| 2158 | J1 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 435 | 0 | 199 | — | donor | 2.62 | — | 12.83 | 59.00 |  | 18.96 |
| 908 | F2 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 282 | 0 | 226 | — | donor | 2.62 | — | 9.58 | 56.00 |  | 18.96 |
| 2550 | K2 | PSEU.MEN | CWH | coastal | broken | no_exact_species | no_exact_species_group_present | 69 | 0 | 25 | — | donor | 2.62 | — | 9.01 | 59.00 |  | 18.96 |
| 2127 | I6 | PINU.CON | SBS | boreal_spruce_fir | broken | no_species_or_group | no_species_or_group | 10 | 0 | 0 | — | donor | 2.28 | — | 6.43 | 63.00 |  | 18.82 |
| 2658 | K5 | PICE.GLA | SBS | boreal_spruce_fir | broken | bias_extreme | exact_20plus | 460 | 84 | 88 | 0.87 | local | 1.37 | -0.68 | 2.73 | 69.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding;mature_level_low_review | 16.00 |
| 2649 | K4 | PICE.GLA | BWBS | boreal_spruce_fir | broken | bec_mixing | exact_20plus | 258 | 24 | 36 | 0.29 | donor | 1.37 | -0.92 | 1.89 | 70.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding;mature_level_low_review | 14.25 |
| 1425 | G5 | PINU.PON | IDF | dry_interior | broken | bec_mixing | thin_exact | 1477 | 6 | 196 | 0.00 | donor | 0.85 | 0.75 | 4.23 | 42.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding | 13.76 |
| 1026 | F3 | PSEU.MEN | CWH | coastal | broken | v2_level_extreme | exact_20plus | 202 | 165 | 182 | 0.85 | local | 2.62 | 0.61 | 13.29 | 56.00 |  | 13.58 |
| 2918 | L5 | PICE.GLA | BWBS | boreal_spruce_fir | broken | bias_extreme | exact_10_19 | 38 | 11 | 11 | 1.00 | donor | 1.37 | -1.23 | 1.55 | 70.00 | invalid_zero_in_fitted_range;juvenile_ratio_extreme_harmful;invalid_zero_extrapolated_rounding;mature_level_low_review | 13.55 |
| 1113 | F4 | PSEU.MEN | CWH | coastal | broken | v2_level_extreme | exact_20plus | 1565 | 1175 | 1350 | 0.56 | local | 2.62 | 1.08 | 17.10 | 56.00 |  | 13.52 |
| 3253 | N4 | PINU.CON | BWBS | boreal_spruce_fir | broken | v2_level_extreme | exact_20plus | 33 | 28 | 28 | 1.00 | donor | 2.28 | 0.58 | 4.97 | 64.00 |  | 13.40 |
| 2107 | I5 | PINU.CON | SBS | boreal_spruce_fir | broken | v2_level_extreme | exact_20plus | 1102 | 334 | 334 | 1.00 | local | 2.27 | 0.52 | 8.16 | 63.00 |  | 13.34 |
| 1369 | G3 | PSEU.MEN | CWH | coastal | broken | v2_level_extreme | exact_20plus | 861 | 310 | 776 | 0.89 | local | 2.62 | 0.31 | 12.76 | 56.00 |  | 13.27 |
| 2661 | K5 | PINU.CON | SBS | boreal_spruce_fir | broken | v2_level_extreme | exact_20plus | 460 | 230 | 230 | 0.81 | local | 2.28 | -0.40 | 3.15 | 64.00 |  | 13.22 |

## Cause analysis

Dominant causes by tier, and the rule they imply:

| cause | works | fixable | broken | rule |
|---|---|---|---|---|
| bec_mixing | 0 | 8 | 33 | same-BEC share <0.5: do not use this cloud |
| bias_extreme | 0 | 0 | 6 | |median log bias|>0.6: fit not usable |
| fit_bias_moderate | 0 | 5 | 0 | 0.2<|bias|<=0.6: level correction candidate |
| group_pooling | 0 | 17 | 0 | generic label or group cloud: group anchor only |
| insufficient_sample | 0 | 0 | 34 | n<10 or <2 bins: cannot fit or level-correct |
| missing_v2_payload | 0 | 23 | 0 | status operational but no v2 payload: repair or downgrade |
| no_exact_species | 0 | 0 | 101 | group points exist but exact species does not: no_species_cloud |
| no_group | 0 | 0 | 20 | generic label with no group points: no_model |
| no_species_or_group | 0 | 0 | 84 | no species or group points: no_model |
| no_tile_psp | 0 | 0 | 101 | no PSP tile: cannot certify; no_model |
| review_gate | 0 | 1 | 0 | review gate not cleared: keep review |
| sample_size | 0 | 3 | 0 | 10<=n<20 or thin bins: local fit weak |
| thin_monotone_vsane | 0 | 5 | 0 | thin/unstable/monotone V_sane: diagnostic only |
| v2_level_extreme | 0 | 0 | 41 | v2/raw V100 outside 0.5-2.0: level/basis defect |
| within_tolerance | 3 | 0 | 0 | exact species + BEC + local n + level/bias all pass |

The works-vs-broken comparison gives a clear, non-negotiable rule set:

1. **Exact species + same BEC + local n>=20** is necessary. Every working curve has it; most broken curves do not.
2. **Exact species + BEC alone is not sufficient.** PSEU.MEN/CWH and PINU.CON/SBS/BWBS have hundreds of exact points and BEC share near 1.0, but their v2/raw V100 is 2.27-2.62, so they are level-broken.
3. **Donor status cannot substitute for local evidence.** A donor is out-of-sample at the tile; it may be operational only under the pre-registered donor gate, never as a local fit.
4. **Group pooling hides species mismatch.** BROADLEAF/CONIFEROUS are not species; using their group cloud to certify an exact-species curve is invalid.
5. **Thin/monotone V_sane is a warning, not a curve.** Unstable/monotone anchors are retained as diagnostics only.

## Fixes applied and before/after

1. **PSP species cloud.** Exact-species curves with n>=10 are judged only on exact-species points. Curves with zero exact-species points are marked `no_species_cloud`; the group cloud is not used to claim a fit. Generic labels (BROADLEAF/CONIFEROUS) are explicit group clouds, never exact-species results.
2. **Local level.** Fixable curves with species/group support n>=10 and >=2 age bins get a one-parameter level correction. The shape comes from the exact-species V_sane anchor, else the group/lifeform anchor, else the v2 curve. The level is the median PSP/shape ratio. Approval requires all-point |bias|<=0.2, held-out older-half |bias|<=0.35, v2/raw in 0.5-2.0, and plausible CMAI.
3. **BEC-specific anchor.** Exact-species/BEC support n>=20 and >=4 bins uses the primary total `zone_species|BEC|species|total` fit. A donor is only accepted when it passes the pre-registered donor gate (n>=20, bins>=5, quality ok, |bias|<=0.15, within-20>=0.75).
4. **Exclude broken.** No-species, BEC<0.5, extreme v2/raw level, implausible CMAI, cross-species anchors, and no-model curves shown against a mismatched cloud stay `no_model`/`review`, never operational.

| state | v2_operational | tier_works | tier_fixable | tier_broken |
|---|---|---|---|---|
| before fixes | 163 | 3 | 62 | 420 |
| after fixes | 11 | 3 | 54 | 420 |

The after operational count is **11**, not the current v2 operational count of 163. The reduction is intentional: 420 curves lack the species/BEC evidence or the level sanity to be operational, and the fixes do not lower thresholds to keep them.

Fix detail for the promoted curves:

| curve_uid | tile_id | species | bec_curve | psp_match_n | psp_match_bec_share | v2_status_label | psp_bias_log | corrected_bias_log | corrected_holdout_bias_log | corrected_ratio | corrected_cmai | fix_applied |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1144 | F7 | LARI.LAR | MS | 33 | 0.79 | local | — | 0.00 | 0.06 | 1.41 | 3.93 | local_level |
| 1444 | G6 | PSEU.MEN | ICH | 10 | 0.80 | donor | -0.04 | 0.00 | 0.30 | 1.48 | 6.05 | local_level |
| 2411 | J5 | PSEU.MEN | SBS | 11 | 1.00 | donor | — | 0.00 | — | 1.71 | 4.95 | local_level |
| 2926 | L6 | PICE.GLA | BWBS | 18 | 1.00 | donor | -0.19 | 0.00 | 0.08 | 1.83 | 4.65 | local_level |
| 801 | E7 | PSEU.MEN | IDF | 67 | 1.00 | local | 0.11 | -0.07 | -0.17 | 0.67 | 2.70 | local_species_bec_fit |
| 1769 | H4 | PSEU.MEN | IDF | 403 | 0.95 | review | 0.31 | 0.19 | -0.28 | 0.69 | 2.70 | local_species_bec_fit |
| 2424 | J6 | PICE.GLA | BWBS | 30 | 0.93 | review | -0.15 | -0.11 | 0.10 | 1.50 | 5.07 | local_species_bec_fit |
| 2675 | K6 | PICE.GLA | BWBS | 24 | 1.00 | review | -0.17 | -0.11 | 0.34 | 1.51 | 5.07 | local_species_bec_fit |

Remaining fixable (54): these are the curves where the local level test failed, the V_sane shape was absent, or the fit was unstable/monotone. They stay in review rather than being promoted on a single in-sample parameter.

## Prioritized plan

1. **P0 — repair status/payload consistency.** Resolve the 51 operational-without-payload and 137 no_model-with-payload curves. The UI must not show a v2 curve for a no_model status, and must not call a curve operational when no payload exists.
2. **P1 — stop group-cloud certification.** Mark the 101 specific-species curves with group-only support `no_species_cloud`; mark the 104 curves with no species/group and 101 curves with no PSP tile as `no_model`, not operational. Generic BROADLEAF/CONIFEROUS curves stay group-labelled and are not promoted to exact-species operational status.
3. **P2 — fix the level families.** Recalibrate or quarantine the v2/raw families at 2.27 (PINU.CON/BAN boreal), 2.62 (PSEU.MEN/CONIFEROUS coastal), and 3.85 (PICE.MAR coastal_spruce). These are basis/level errors, not tile noise.
4. **P3 — BEC mixing.** For the 33 broken and 8 fixable BEC-mixing curves, use a same-BEC local anchor or leave in review; do not use the tile group cloud as if it were same-BEC.
5. **P4 — apply the 8 approved local fixes and re-test on held-out age halves.** Keep the 54 unpromoted fixable curves in review. Do not tune the 0.2/0.5/2.0 thresholds to increase coverage.
6. **P5 — donor governance.** The 91 operational donor curves need a visible out-of-sample badge; donor status is not tile validation. Curves without exact-species/BEC local support should be review, not operational.

## Caveats

- The casebook is BC-only and uses the BC artifacts in this repository. It does not use national/WS4 or external data.
- PSP volume is whole-stem live total (7.5 cm+); raw RSYC and v2 are compared on that basis as published. The 2.27/2.62/3.85 ratio families are prima facie evidence of a basis/level mismatch, not proof of a specific cause.
- The local-level test is a one-parameter correction. The all-points median is in-sample; the held-out older-half result is the honest test. Some promoted curves have holdout bias near the 0.35 limit.
- V_sane anchors are diagnostic empirical fits, not production curves. Unstable/monotone anchors are retained with status and should not be read as operational.

## Reproduction

```bash
python scripts/analysis/bc_casebook.py --write
```

Outputs: `tmp/bc_casebook/casebook.csv`, `tmp/bc_casebook/worst30.csv`, `tmp/bc_casebook/summary.json`, `tmp/bc_casebook/panels.png`.

<!-- BEGIN ROTATION_WEIGHTED -->
## Rotation-weighted local curves (TSA VDYP prior)

The VDYP TSA curve is a **rotation-age prior**, not the target. PSP remains the fit data. The prior only changes the bin weights; no VDYP volume is multiplied into the curve.

- VDYP instances: 37 TSA instances; 36 have model-input VDYP bundles. 301 curves use a fallback prior.
- VDYP match levels: tsa_bec_group=133, tsa_bec_species=114, tsa_bec_composite=105, province_bec_species=38, province_bec_composite=35, province_group_composite=31, province_bec_group=29.
- Current PSP fit weighting is confirmed as `sigma = 1 / sqrt(max(n, 1))` in `tmp/psp_anchor/psp_anchor_fit.py`; the new fits use `sigma = 1 / sqrt(n * w_age)`.

### Before / after

| state | operational | review | broken/no_model |
|---|---|---|---|
| current portal status | 11 | 54 | 420 |
| rotation-weighted local | 55 | 225 | 205 |

Prior casebook tiers: works_well 3, fixable 62, broken 420. After rotation weighting: **55 operational** (31 exact local, 22 group local, 2 donor), 225 review, 205 broken/no_model.

### Weighted vs unweighted fits

Paired curves with an old v2 and a local weighted fit: 86.

| metric | old v2 | unweighted 5-param | rotation-weighted |
|---|---|---|---|
| full range, point-level | 0.332 | 0.206 | 0.201 |
| full range, bin-median | — | 0.093 | 0.089 |
| rotation window ±20y, point-level | — | 0.199 | 0.197 |
| rotation window ±20y, bin-median | — | 0.056 | 0.057 |
| young (<center-20), point-level | — | 0.263 | 0.266 |
| old (>center+20), point-level | — | 0.205 | 0.206 |
| held-out older half, bin-median | — | — | 0.308 |

The rotation-weighted fit is essentially tied with the unweighted fit: the weights shift attention toward the rotation range but do not materially change the fit because the local bins dominate the likelihood. The gain in the level families comes from replacing the ratio carrier with a local curve, not from the age window itself.

Median within ±20% (full range, point-level): old v2 0.274, unweighted 0.444, rotation-weighted 0.443.

Fit metrics on the 115 curves with a converged local fit:

| metric (median) | unweighted 5-param | rotation-weighted |
|---|---|---|
| V100 (m3/ha) | 398.236 | 394.038 |
| peak (m3/ha) | 459.521 | 459.049 |
| CMAI age (y) | 62.000 | 62.000 |
| CMAI (m3/ha/y) | 5.233 | 5.309 |
| weighted R² | 0.833 | 0.845 |

### Level families

| family | curves | op local | op donor | review | broken/no_model | old v2 abslog | weighted point abslog | weighted bin abslog | rotation-window abslog | held-out abslog |
|---|---|---|---|---|---|---|---|---|---|---|
| pice_3.85 | 13 | 0 | 0 | 7 | 6 | — | — | — | — | — |
| pinu_2.27 | 53 | 7 | 0 | 26 | 20 | 0.324 | 0.188 | 0.094 | 0.164 | 0.370 |
| pseu_2.62 | 40 | 11 | 0 | 19 | 10 | 0.315 | 0.233 | 0.091 | 0.265 | 0.287 |

Interpretation: the 2.27 and 2.62 families are partially fixed (**7** and **11** operational local curves). The 3.85 PICE.MAR coastal_spruce family is **not** fixed: PICE.MAR has zero exact-species PSP points in CWH, so every curve is `no_species_cloud` or broken; group points are not certified as exact species. Remaining reviews fail the held-out older-half or level-sanity test, not the v2/raw gate. Local curves fix more of the 62 prior-casebook fixable curves (**28**) than rotation weighting itself; the window is a prior, not a rescue mechanism.

### The 62 prior-casebook fixable curves

| prior tier | curves | op local | op donor | review | broken/no_model |
|---|---|---|---|---|---|
| fixable | 62 | 28 | 0 | 34 | 0 |

### Fit status and review reasons

| fit status | curves |
|---|---|
| ok | 115 |

| review reason | curves |
|---|---|
| no_species_cloud | 114 |
| no_species_or_group | 104 |
| no_tile_psp | 101 |
| donor_gate | 48 |
| heldout_bias | 41 |
| exact_binned_median | 31 |
| group_binned_median | 22 |
| low_r2 | 12 |
| in_sample_bias | 9 |
| bec_mixing | 3 |

### Method

1. Match the curve to a TSA/BEC/species VDYP AU; if absent, fall back to same-BEC species/group then TSA/province composite and flag `vdyp_prior_fallback`.
2. Compute the VDYP CMAI age from the matched total-volume curve (no explicit rotation age was present in the instance tables).
3. Weight PSP 10-year bins by `n * max(0.25, exp(-0.5*((age-center)/25)^2))`.
4. Fit the 5-parameter RSYC form, compute the PSP CMAI, recenter the window on it, and refit once.
5. Approve only if weighted R²>=0.5, in-sample **bin-median** |log|<=0.2, held-out older-half **bin-median** |log|<=0.35, CMAI plausible (10-200 y, 0.5-30 m3/ha/y), and level sanity vs local PSP V100 (|log|<=0.35 when available).
6. Local curves are **not** judged by the v2/raw 0.5-2.0 gate. That gate remains only for donor/ratio curves.

### Limits

- The VDYP prior is a TSA/BEC/species composite, not a tile-specific target; fallback priors are flagged.
- The held-out test is a younger-bin fit evaluated on older bin medians; it is the honest test, but it cannot validate ages outside the local PSP support.
- 37 TSA instances were inspected; 36 yielded a model-input VDYP bundle. 301 curves use a flagged species/group/BEC composite fallback prior.
- Total-volume basis only. No merchantable mixing.
<!-- END ROTATION_WEIGHTED -->

<!-- BEGIN VDYP_PRIOR -->
## VDYP-prior local curves (shrinkage)

The TSA VDYP curve is a **shape prior**, not observed evidence. PSP supplies the local level and the local bins. The prior is labelled `VDYP_PRIOR`; a passing curve is `operational_vdyp_prior` (provisional), never verified PSP evidence.

- VDYP instances inspected: 37; model-input bundles: 36 TSAs, 1172 AUs. 301 curves use a flagged composite fallback.
- Match levels: tsa_bec_group=133, tsa_bec_species=114, tsa_bec_composite=105, province_bec_species=38, province_bec_composite=35, province_group_composite=31, province_bec_group=29.
- Pure VDYP_PRIOR curves (no bin with n>=5): 388; curves with a local contribution: 97.

### Method

1. Match each BC curve to a TSA/BEC/species VDYP AU, then BEC group, then composite; flag fallback.
2. Normalize the VDYP total-volume curve to `shape(age) = V(age) / V100`.
3. Fit `level` as the n-weighted geometric mean of `PSP_median(age) / shape(age)` over bins with n>=5.
4. Build `V(age) = (1-lambda) * PSP_median(age) + lambda * shape(age) * level`, `lambda = n0/(n0+n)`, `n0=20`; a bin with n<5 is a pure VDYP_PRIOR anchor.
5. Fit on the younger half and test older 10-year bin medians. Require median |log|<=0.35 and |log(level/local PSP V100)|<=0.35.

### Before / after grades

| state | operational | review | no_model_or_prior_review |
|---|---|---|---|
| rotation-weighted local (before) | 55 | 225 | 205 |
| VDYP-prior (after) | 71 | 67 | 347 |

After: **71 operational** = 55 existing local/donor + **16 VDYP-prior rescues** (7 exact species, 9 group); 67 review; 347 `vdyp_prior_review` (prior drawn, not operational).
Curve-level VDYP-prior status across all 485: 37 `operational_vdyp_prior`, 101 review, 347 `vdyp_prior_review`. A baseline-operational curve keeps its existing status even when the prior curve fails the newer gate.

Of the 34 prior-casebook fixable curves still in review, **11** pass the VDYP-prior gate; 23 remain review and 0 are prior-only.

### Held-out evidence

Older-half bin-median |log| on 79 curves with evidence: median **0.370**, p90 0.784, share <=0.35 **0.481**.
Passing (`operational_vdyp_prior`) curves: 16, median older-half |log| **0.191**.

### Local median vs VDYP-prior vs old v2

Paired curves with old v2, a local median, and a VDYP-prior curve: 125. The old-v2 held-out column evaluates the fixed v2 curve on older bins; the local-median and VDYP-prior columns fit only younger bins before testing older bins.

| metric | old v2 | local median | VDYP-prior |
|---|---|---|---|
| full range, point-level |log| | 0.257 | 0.165 | 0.317 |
| full range, within ±20% | 0.375 | 0.531 | 0.323 |
| rotation window ±20y, point-level |log| | 0.230 | 0.149 | 0.306 |
| rotation window ±20y, within ±20% | 0.404 | 0.553 | 0.299 |
| held-out older half, bin-median |log| | 0.126 | 0.222 | 0.375 |

### Rescue cohort (16 curves promoted from review)

On the 13 promoted curves that also carry an old v2 payload, the prior is closer than v2 in both the full range and the rotation window, and its younger-fit older-half error is lower than the local-median flat extrapolation.

| metric | old v2 | local median | VDYP-prior |
|---|---|---|---|
| full range, point-level |log| | 0.274 | 0.193 | 0.229 |
| full range, within ±20% | 0.245 | 0.468 | 0.377 |
| rotation window ±20y, point-level |log| | 0.235 | 0.188 | 0.203 |
| held-out older half, bin-median |log| | 0.248 | 0.367 | 0.215 |

### Level families

| family | curves | baseline_operational | baseline_review | baseline_no_model | operational_vdyp_prior | review | vdyp_prior_review | curves_with_exact_points | exact_points | old_v2_median_abs_log | vdyp_prior_median_abs_log | vdyp_prior_heldout_median_abs_log |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pinu_2.27 | 53 | 7 | 26 | 20 | 0 | 11 | 35 | 20 | 1493 | 0.249 | 0.289 | 0.472 |
| pseu_2.62 | 40 | 11 | 19 | 10 | 4 | 5 | 20 | 21 | 7671 | 0.262 | 0.266 | 0.169 |
| pice_3.85 | 13 | 0 | 7 | 6 | 0 | 0 | 13 | 0 | 0 | — | — | — |

The 2.62 family gains four provisional curves; the 2.27 family gains none because its review cases fail the older-half or level gate, so its seven baseline-local curves remain. The 3.85 PICE.MAR coastal-spruce family has **zero exact PICE.MAR PSP points** in CWH; its curves are `vdyp_prior_review` with a flagged composite prior. It is not forced operational.

### Worst named cases

| case | curve_uid | tile_id | baseline_status | after_grade | vdyp_prior_reason | local_n_bec | eligible_bins | vdyp_prior_heldout_median_abs_log | vdyp_prior_level_log_ratio | v2_raw_ratio | old_v2_median_abs_log | vdyp_prior_median_abs_log |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PICE.GLA/BWBS | 3242 | N3 | broken_no_model | vdyp_prior_review | no_local_points | 0 | 0 | — | — | 1.372 | — | — |
| PICE.GLA/BWBS | 3109 | M5 | broken_no_model | vdyp_prior_review | no_local_points | 0 | 0 | — | — | 1.371 | — | — |
| PICE.GLA/BWBS | 3139 | M7 | broken_no_model | vdyp_prior_review | no_local_points | 0 | 0 | — | — | 1.371 | — | — |
| PICE.GLA/BWBS | 3117 | M6 | operational_local_median_exact | operational | heldout_bias | 56 | 6 | 0.700 | -0.004 | — | 0.099 | 0.220 |
| PICE.GLA/BWBS | 2649 | K4 | review | review | insufficient_bins | 7 | 0 | — | — | 1.371 | 0.924 | 1.881 |
| PINU.PON/IDF | 1768 | H4 | review | vdyp_prior_review | no_species_cloud | 0 | 0 | — | — | 0.852 | — | — |
| PINU.PON/IDF | 800 | E7 | operational_local_median_exact | operational | heldout_bias | 30 | 3 | 0.381 | 0.266 | — | 0.204 | 0.321 |
| PINU.PON/IDF | 1425 | G5 | review | vdyp_prior_review | no_species_cloud | 0 | 0 | — | — | 0.852 | — | — |
| PINU.PON/IDF | 1417 | G4 | review | review | insufficient_bins | 7 | 0 | — | — | 0.852 | 0.173 | 0.241 |
| PSEU.MEN/ICH | 2886 | L3 | review | vdyp_prior_review | no_species_cloud | 0 | 0 | — | — | 1.379 | — | — |
| PSEU.MEN/ICH | 1463 | G7 | broken_no_model | vdyp_prior_review | no_local_points | 0 | 0 | — | — | 1.379 | — | — |
| PSEU.MEN/ICH | 2618 | K3 | review | vdyp_prior_review | no_species_cloud | 0 | 0 | — | — | 1.378 | — | — |
| PSEU.MEN/ICH | 1130 | F6 | review | review | heldout_bias | 371 | 11 | 0.500 | 0.074 | 1.379 | 0.320 | 0.318 |
| PSEU.MEN/ICH | 775 | E5 | review | review | heldout_bias | 114 | 12 | 0.720 | 0.123 | 1.379 | 0.574 | 0.397 |

### VDYP-prior status reasons

| reason | curves |
|---|---|
| no_local_points | 183 |
| no_species_cloud | 91 |
| thin_local | 73 |
| insufficient_bins | 54 |
| heldout_bias | 41 |
| exact_species_shrinkage | 19 |
| group_shrinkage | 18 |
| heldout_unavailable | 5 |
| level_sanity | 1 |

### Limits

- VDYP is a TSA/BEC/species (or composite) model prior. It is not observed PSP and is never called verified evidence.
- Only total volume (`volume_wsV`) is used; merchantable and donor bases are not mixed in.
- The held-out test uses younger-bin medians only; it cannot validate ages outside local support.
- Thresholds are fixed in `config/bc_vdyp_prior.json`; no tuning was performed.
- No portal, WS4, OSeCAN, chain, or data-submodule state is changed.

### v4.16 hard-gate rescue: 13 -> 19 operational

The frozen `tmp/bc_casebook/vdyp_prior_curves.csv` curves for the 15 VDYP-prior rescues absent from the 57-row v4.11 gate were re-run through `workflows/ui/curve_quality_gate.py` with the frozen `psp_bc.json` and `sane_bc.json`. Six pass and nine fail; none was forced. Curve 771 is a 16th VDYP rescue already in the 13-curve v4.11 set, and 1125 is a non-rescue verified override; neither is double-counted.

| curve_uid | species / BEC | display | gate | failure | V100 | level median |log| | level IQR | held-out median |log| |
|---|---|---|---|---|---|---|---|---|
| 1601 | PSEU.MEN / CWH | exact | **PASS** | — | 1049.2 | 0.247 | 0.867 | 0.044 |
| 1128 | PINU.CON / ICH | exact | **PASS** | — | 379.6 | 0.130 | 0.556 | 0.077 |
| 1777 | PSEU.MEN / SBS | exact | **PASS** | — | 544.3 | 0.081 | 0.750 | 0.172 |
| 783 | PSEU.MEN / ICH | exact | **PASS** | — | 467.5 | 0.199 | 0.667 | 0.159 |
| 778 | CONIFEROUS / ICH | group | **PASS** | — | 450.2 | 0.172 | 0.714 | 0.251 |
| 1945 | CONIFEROUS / CWH | group | **PASS** | — | 807.3 | 0.093 | 0.842 | 0.255 |
| 795 | CONIFEROUS / CWH | group | fail | level_local_median | 313.8 | 0.461 | 0.529 | 0.095 |
| 801 | PSEU.MEN / IDF | exact | fail | level_local_median | 325.3 | 0.517 | 0.471 | 0.149 |
| 905 | CONIFEROUS / CWH | group | fail | level_local_median | 1404.8 | 0.408 | 0.368 | 0.067 |
| 1108 | CONIFEROUS / CWH | group | fail | level_local_median | 639.6 | 0.345 | 0.579 | 0.104 |
| 1438 | CONIFEROUS / ICH | group | fail | level_local_median | 764.2 | 0.551 | 0.214 | 0.108 |
| 2646 | CONIFEROUS / CWH | group | fail | unstable_vsane + level_local_median | 280.4 | 0.463 | 0.000 | 0.134 |
| 1764 | CONIFEROUS / CWH | group | fail | multiple_peaks + peak_v100 + level_local_median | 150.7 | 0.316 | 0.529 | 0.110 |
| 1769 | PSEU.MEN / IDF | exact | fail | multiple_peaks + peak_v100 + level_local_median | 150.1 | 0.306 | 0.529 | 0.094 |
| 1772 | CONIFEROUS / CWH | group | fail | unstable_vsane | 546.5 | 0.155 | 0.875 | 0.134 |

Labels and counts:

- Exact rescues are **`PROVISIONAL — VDYP PRIOR`**. Group rescues are **`OPERATIONAL — GROUP · VDYP PRIOR`**. None is `VERIFIED`, and none is exact-species observed evidence. The basis is a VDYP-shape prior plus a local PSP level and a held-out older-half pass.
- BC live operational moves **13 -> 19**: 4 verified + 8 provisional exact (4 existing + 4 new) + 7 group (5 existing + 2 new) + 0 donor.
- BC review moves **267 -> 261**; no-model stays **205**. Combined stays conserved at **175 operational / 623 review / 361 broken**.
- The 6 new payloads are 200-point frozen `vdyp_prior_shrinkage` arrays. Only the **19 BC operational** records carry display v2 arrays; all 261 review and 205 no-model records have `payload_available=false` and no display `v2_potential`. The BC snapshot version is `bc-casebook-vdyp-prior-2026-11-29` (`49b7ea75…`).
- `v2_bc.json` reports `operational_payloads=19`; the model-level `modelled` count remains 311 because 1777 also resolves from `no_ratio_model` to a prior payload, but only operational arrays are exposed.

Visual QA: `tmp/bc_casebook/v416_operational_contact_sheet.png` shows the 19 live/default curves with tile PSP cloud, IQR, raw, v2, V_sane, V100, CMAI/level and held-out diagnostics. No new curve has a double peak, adjacent jump, flat plateau, or empty panel. 1945 is level-supported at age 100 (VDYP V100 180 -> v2 807; local PSP V100 772) and 1601 (VDYP V100 488 -> v2 1049; local PSP V100 984); 783 is tight (level median |log| 0.199) but passes both the median and IQR criteria. Old-age extrapolation beyond sparse local support remains the stated caveat.

Step check for the visible contact-sheet kinks: 778 has a maximum adjacent 1-year jump of **10.41 m3/ha** (age 39 -> 40) and a maximum 10-year bin-median step of **88.31 m3/ha**; 1113 has **9.31 m3/ha** (age 44 -> 45) and **92.22 m3/ha**. The gate threshold is 100 m3/ha (or 35% of V100). Both v2 arrays are smooth through the ages where the plotted local PSP medians step, so no demotion is warranted.

<!-- END VDYP_PRIOR -->

### v4.17 flexible-fit and diagnostic-anchor rescues, with v4.18 visual correction: 19 -> 24 operational

The v4.17 pass re-ran the unchanged display gate on two evidence-backed sets.
The numeric gate passed 26 curves, but the follow-up v4.18 visual inspection
removed two non-working local-unimodal curves, leaving 24.

**Local unimodal PCHIP (2 passes).** The pre-registered unimodal fallback in
`scripts/analysis/unimodal_fit.py` was applied to the 44 v4.16 hard-gate review
curves and the 34 `heldout_bias` review curves (78 targets frozen in
`config/bc_local_unimodal.json`). It builds a monotone non-decreasing PCHIP
from age 0 to the maximum bin and a monotone non-increasing PCHIP to age 200,
then applies the same shape/level gate and the same older-half held-out limit
(0.35). Two curves passed the numeric gate: **773** (PINU.CON / ICH, exact,
V100 380.1, held-out 0.196, level |log| 0.106) and **800** (PINU.PON / IDF,
exact, V100 173.3, held-out 0.262, level |log| 0.023). Both were later demoted
to review by the v4.18 visual correction; neither is VERIFIED. The 76 failures
are recorded in
`tmp/bc_casebook/unimodal_casebook.csv` with exact hard-gate/held-out reasons.
No QC cell was rescued by the fallback (see `docs/qc_casebook_report.md`).

**Diagnostic-only unused V_sane anchor (5 passes).** The rule is implemented in
`workflows/ui/curve_quality_gate.py::apply_diagnostic_anchor_rule`: an
`unstable_vsane` failure is downgraded only when it is the *only* hard failure
and the selected payload method does not consume the V_sane anchor. The curve
must still pass shape/level/held-out and the visual sheet. It promotes **796,
2421, 2672, 2678, 2924**; every other unstable-anchor curve keeps its review
failure. These are local 5-parameter or binned-median curves, labelled
`PROVISIONAL` (exact display) or `OPERATIONAL — GROUP`, not VERIFIED. The
status records `anchor_diagnostic_only=true` and the reason says the unstable
anchor is diagnostic only.

Arithmetic:

| Province | v4.16 | v4.17 gate + v4.18 correction | v4.18 |
|---|---:|---:|---:|
| BC operational | 19 | +5 diagnostic anchor, 0 useful unimodal | **24** |
| BC review | 261 | +2 visual demotions -7 gate passes | **256** |
| BC no-model | 205 | 0 | **205** |
| QC operational | 156 | live v4.16 retained | **156** |
| QC review | 362 | live v4.16 retained | **362** |
| QC no-model | 156 | live v4.16 retained | **156** |
| Combined operational (with QC v4.16) | 175 | +5 | **180** |

The published combined total is **180 operational / 618 review / 361
no-model**, with QC frozen at the live v4.16 surface. The staged QC v4.17
`148/370/156` remains unpublished.

**v4.18 visual correction.** The v4.17 contact sheet showed **773** as a flat
~500 m3/ha plateau from age 125 to 200 and **800** as a visible step at ~140 y.
Both passed the numeric unimodal gate but neither is a working yield curve.
They are demoted to `review_required` with the exact reason `unimodal gate pass
but visual artifact (flat plateau/step); not a working yield curve`, and their
operational payloads were removed. The unimodal fallback therefore produced **0
useful BC rescues** and **0/179 QC**; the five unused-anchor curves are the only
new BC additions. **778** and **1113** retain visible steps as residual visual
caveats; they were not demoted in this pass.

Visual QA: `tmp/bc_casebook/v418_operational_contact_sheet.png` shows all 24
operational curves with tile PSP cloud, IQR, raw, v2 and V_sane. 773 and 800 are
absent, and no other curve is clearly flat/step/level-high beyond the documented
778/1113 caveats.

Hard-gate table: `tmp/bc_casebook/v418_hard_gate.csv` (63 candidates, 24 pass,
39 fail). Audit: `tmp/p4_1/p4_18_reason_audit.csv`.
