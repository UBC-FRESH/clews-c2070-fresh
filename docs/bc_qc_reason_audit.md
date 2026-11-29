# BC and QC v2 grade-and-reason audit (v4.17)

> **v4.18 correction:** curves 773 and 800 were demoted from operational to
> review after visual inspection; BC is 24/256/205 and the published combined
> total is 180/618/361. This page records the pre-correction v4.17 audit; the
> current audit is `tmp/p4_1/p4_18_reason_audit.csv`.

Read-only audit of the BC/QC v2 status artifact and its payloads. No portal file, grade, or payload was modified. The status artifact was generated `2026-11-29T20:01:55Z`.

**Scope limits.** This is a BC/QC grade-and-reason audit, not national validation. It does not assert the WS4 119 Mm3 result; `v2_status.json` records WS4 as `not_rerun_for_casebook`, so no WS4 claim is made here.

## Headline counts

| Province | Curves | Operational | Review required | No model | Operational grades |
|---|---|---|---|---|---|
| BC | 485 | 26 | 254 | 205 | 4 verified; 12 provisional exact; 10 group |
| QC | 674 | 148 | 370 | 156 | 121 GROUP; 27 PROVISIONAL; 156 BFEC prior in no-model |
| Total | 1159 | 174 | 624 | 361 | 174 operational payloads |

Count checks:

- BC: `26 operational / 254 review_required / 205 no_model` — **match**.
- QC: `148 operational / 370 review_required / 156 no_model` — **match**.
- Total: `174 operational / 624 review_required / 361 no_model` — **match**.
- QC grades: `121 GROUP + 27 PROVISIONAL = 148 operational`; `370 REVIEW`; `156 BFEC_PRIOR`; total 674 — **match**.
- BC grades: `4 VERIFIED + 12 provisional-exact + 10 group = 26 operational` — **match**.
- BC casebook arithmetic reconciles: 225 casebook-review curves − 8 promoted (2 verified overrides + 6 VDYP prior) + 44 hard-gate demotions = 261 v4.16 review_required. v4.17 then promotes 2 local-unimodal and 5 diagnostic-anchor curves and leaves 254 review_required.

### Grade by disposition

| Province | Disposition | Grade label | Curves |
|---|---|---|---|
| BC | operational | verified | 4 |
| BC | operational | provisional | 12 |
| BC | operational | group | 10 |
| BC | review_required | (none) | 254 |
| BC | no_model | (none) | 205 |
| QC | operational | group | 121 |
| QC | operational | provisional | 27 |
| QC | review_required | review | 370 |
| QC | no_model | bfec_prior | 156 |

### Operational evidence

| Province | Label | Tier | VDYP prior | Count | Example UIDs |
|---|---|---|---|---|---|
| BC | verified | casebook_exact | no | 4 | 771, 1117, 1125, 2424 |
| BC | provisional exact | casebook_exact | no | 10 | 773, 796, 800, 1113, 1260, 2107, 2661, 2678 |
| BC | provisional exact | casebook_exact | yes (VDYP prior) | 4 | 783, 1128, 1601, 1777 |
| BC | group | casebook_group | no | 8 | 1124, 1257, 1364, 1596, 2421, 2452, 2672, 2924 |
| BC | group | casebook_group | yes (VDYP prior) | 2 | 778, 1945 |
| QC | GROUP | casebook_group | no | 121 | 61 PINU.BAN / Érablière à bouleau jaune / B24; 62 PINU.RES / Érablière à bouleau jaune / B24; 63 PINU.STR / Érablière à bouleau jaune / B24; 64 ABIE.BAL / Érablière à bouleau jaune / B24 |
| QC | PROVISIONAL | casebook_provisional | no | 27 | 611 BROADLEAF / Pessière à mousses / E23; 627 BROADLEAF / Pessière à mousses / E24; 635 BROADLEAF / Pessière à mousses / E25; 643 BROADLEAF / Pessière à mousses / E26 |

All operational records carry a 200-point `v2_potential` and `v2_landscape` array. BC `verified` and `provisional` exact curves use exact-species display; BC `group`, QC `GROUP`, and QC `PROVISIONAL` use group display. At candidate display level BC is 366 exact / 119 group; all 674 QC records are group-basis, consistent with `exact_species_available=false`. QC claims no exact-species operational curve.

Of the 12 BC provisional-exact curves, 2 are `PROVISIONAL — LOCAL UNIMODAL` (773, 800) and 2 are diagnostic-anchor 5-parameter/binned curves (796, 2678). Of the 10 BC group curves, 3 are diagnostic-anchor (2421, 2672, 2924). The diagnostic-anchor curves carry `anchor_diagnostic_only=true`: `unstable_vsane` was their only hard failure and their payload does not use the V_sane anchor. None is VERIFIED.

## BC causes

### By reason_code

| reason_code | Meaning | Curves | Examples (UID species / BEC / tile) |
|---|---|---|---|
| casebook_review | casebook review | 217 | 768 ABIE.BAL / ICH / E5; 770 CONIFEROUS / ICH / E5; 772 PICE.MAR / ICH / E5; 774 PINU.PON / ICH / E5 |
| quality_gate | hard quality gate | 37 | 777 BROADLEAF / ICH / E6; 779 LARI.LAR / ICH / E6; 781 PINU.CON / ICH / E6; 1021 CONIFEROUS / CWH / F3 |
| casebook_broken | casebook broken / no model | 205 | 763 BROADLEAF / BG / E4; 764 CONIFEROUS / BG / E4; 765 PINU.CON / BG / E4; 766 PINU.PON / BG / E4 |

### Review sub-causes (`casebook_review`, 217)

| reason_code | Cause | Curves | Examples |
|---|---|---|---|
| casebook_review | no_species_cloud | 114 | 768 ABIE.BAL / ICH / E5; 772 PICE.MAR / ICH / E5; 774 PINU.PON / ICH / E5; 776 ABIE.BAL / ICH / E6 |
| casebook_review | donor_gate | 46 | 782 PINU.PON / ICH / E6; 904 BROADLEAF / CWH / F2; 1142 BROADLEAF / MS / F7; 1412 BROADLEAF / IDF / G4 |
| casebook_review | heldout_bias | 34 | 795 CONIFEROUS / IDF / E7; 801 PSEU.MEN / IDF / E7; 905 CONIFEROUS / CWH / F2; 1020 BROADLEAF / CWH / F3 |
| casebook_review | low_r2 | 12 | 770 CONIFEROUS / ICH / E5; 775 PSEU.MEN / ICH / E5; 1115 BROADLEAF / ICH / F5; 1413 CONIFEROUS / IDF / G4 |
| casebook_review | in_sample_bias | 8 | 1764 CONIFEROUS / IDF / H4; 1769 PSEU.MEN / IDF / H4; 1775 PINU.CON / SBS / H5; 2244 CONIFEROUS / CWH / J2 |
| casebook_review | bec_mixing | 3 | 794 BROADLEAF / IDF / E7; 1696 CONIFEROUS / CWH / H3; 3090 CONIFEROUS / BWBS / M3 |

### No-model sub-causes (`casebook_broken`, 205)

| reason_code | Cause | Curves | Examples |
|---|---|---|---|
| casebook_broken | no_species_or_group | 104 | 769 BROADLEAF / ICH / E5; 906 PINU.CON / CWH / F2; 907 PINU.PON / CWH / F2; 1022 LARI.LAR / CWH / F3 |
| casebook_broken | no_tile_psp | 101 | 763 BROADLEAF / BG / E4; 764 CONIFEROUS / BG / E4; 765 PINU.CON / BG / E4; 766 PINU.PON / BG / E4 |

### Hard quality-gate demotions (`quality_gate`, 37)

The 37 review records below are casebook candidates demoted by the hard gate; each has `payload_available=false` and no operational v2 arrays. Failure flags are counted per curve and can overlap, so the flags do not sum to 37.

| Gate failure flag | Curves carrying flag |
|---|---|
| multiple_peaks | 15 |
| flat_plateau | 15 |
| unstable_vsane | 10 |
| level_local_median | 13 |
| cmai_age | 9 |
| bec_mixing | 3 |
| cmai_value | 3 |
| level | 2 |
| level_support | 2 |
| peak_v100 | 2 |
| exact_evidence | 1 |
| group_evidence | 1 |
| terminal_collapse | 1 |

Examples of demoted curves:

777 BROADLEAF / ICH / E6; 779 LARI.LAR / ICH / E6; 781 PINU.CON / ICH / E6; 1021 CONIFEROUS / CWH / F3; 1026 CONIFEROUS / CWH / F3.

## QC causes

### By reason_code

| reason_code | Meaning | Curves | Examples (UID species / BEC / tile) |
|---|---|---|---|
| qc_casebook_review | QC casebook review | 370 | 56 ABIE.BAL / Érablière à bouleau jaune / B24; 57 BROADLEAF / Érablière à bouleau jaune / B24; 58 LARI.LAR / Érablière à bouleau jaune / B24; 60 PICE.MAR / Érablière à bouleau jaune / B24 |
| bfec_merchantable_prior | BFEC merchantable prior / no total v2 model | 156 | 1300 BROADLEAF / Pessière à lichens / G23; 1644 BROADLEAF / Pessière à lichens / H23; 1650 BROADLEAF / Pessière à lichens / H24; 1656 BROADLEAF / Pessière à lichens / H25 |

### Review sub-causes (`qc_casebook_review`, 370)

| reason_code | Cause | Curves | Examples |
|---|---|---|---|
| qc_casebook_review | five_param_unacceptable | 179 | 58 LARI.LAR / Érablière à bouleau jaune / B24; 74 LARI.LAR / Érablière à bouleau jaune / B25; 90 LARI.LAR / Érablière à bouleau jaune / B26; 104 ABIE.BAL / Érablière à tilleul / B27 |
| qc_casebook_review | heldout_bias | 55 | 105 BROADLEAF / Érablière à tilleul / B27; 113 BROADLEAF / Érablière à tilleul / B28; 229 PINU.BAN / Sapinière à bouleau jaune / C25; 230 PINU.RES / Sapinière à bouleau jaune / C25 |
| qc_casebook_review | hard_gate:cmai_value | 52 | 1299 ABIE.BAL / Pessière à lichens / G23; 1301 LARI.LAR / Pessière à lichens / G23; 1302 PICE.GLA / Pessière à lichens / G23; 1303 PICE.MAR / Pessière à lichens / G23 |
| qc_casebook_review | hard_gate:cmai_value+peak_v100 | 36 | 398 PINU.BAN / Sapinière à bouleau blanc / D24; 399 PINU.RES / Sapinière à bouleau blanc / D24; 400 PINU.STR / Sapinière à bouleau blanc / D24; 406 PINU.BAN / Sapinière à bouleau blanc / D25 |
| qc_casebook_review | hard_gate:cmai_age | 21 | 56 ABIE.BAL / Érablière à bouleau jaune / B24; 59 PICE.GLA / Érablière à bouleau jaune / B24; 60 PICE.MAR / Érablière à bouleau jaune / B24; 72 ABIE.BAL / Érablière à bouleau jaune / B25 |
| qc_casebook_review | hard_gate:flat_plateau+terminal_collapse+peak_v100+level_support | 19 | 395 LARI.LAR / Sapinière à bouleau blanc / D24; 403 LARI.LAR / Sapinière à bouleau blanc / D25; 411 LARI.LAR / Sapinière à bouleau blanc / D26; 427 CONIFEROUS / Sapinière à bouleau blanc / D28 |

### BFEC no-model sub-causes (`bfec_merchantable_prior`, 156)

| Source cause | Curves | Examples |
|---|---|---|
| no_species_points | 151 | 1300 BROADLEAF / Pessière à lichens / G23; 1644 BROADLEAF / Pessière à lichens / H23; 1650 BROADLEAF / Pessière à lichens / H24; 1656 BROADLEAF / Pessière à lichens / H25 |
| missing_bec | 5 | 3083 BROADLEAF / missing_bec / M29; 3084 LARI.LAR / missing_bec / M29; 3085 PICE.GLA / missing_bec / M29; 3086 PICE.MAR / missing_bec / M29 |

## Integrity results

### Reasons and payloads

| Check | BC | QC | Total / result |
|---|---|---|---|
| Blank `reason` | 0/485 | 0/674 | 0/1159 — pass |
| Blank `reason_code` | 0/485 | 0/674 | 0/1159 — pass |
| Review records with non-empty reason + reason_code | 254/254 | 370/370 | 624/624 — pass |
| No-model/BFEC records with non-empty reason + reason_code | 205/205 | 156/156 | 361/361 — pass |
| Operational records with `payload_available=true` | 26/26 | 148/148 | 174/174 — pass |
| Operational records with 2 modes and 200-point potential/landscape | 26/26 | 148/148 | 174/174 — pass |
| Non-operational records with an operational payload | 0/459 | 0/526 | 0/985 — pass |
| Raw reference array is 200 points | 485/485 | 674/674 | 1159/1159 — pass |
| Non-finite or wrong-length v2 payload array | 0 | 0 | 0 — pass |
| Duplicate `curve_uid` (global) | 0 | 0 | 0 — pass |

**Payload definition used here.** An operational v2 payload means `modes` contains `potential` and `landscape`, and `v2_potential` and `v2_landscape` are 200-point arrays. Every record, including no-model records, also carries a 200-point `raw` reference array; that is the shared base curve, not an operational v2 payload. No review, no-model, or BFEC record has `v2_potential`/`v2_landscape` populated or a non-empty `modes` list.

### Count mismatches and label hazards

The required status counts match. Two **payload metadata** count blocks use a different meaning from `v2_status.counts` and should not be used for grade accounting:

| Artifact | Field | Payload value | Status equivalent | Issue |
|---|---|---|---|---|
| `v2_bc.json` | `counts.modelled` | 311 | 280 | payload uses ratio-model availability, not disposition |
| `v2_bc.json` | `counts.no_model` | 174 | 205 | 174 equals `quality.no_ratio_model`, not `no_model` disposition |
| `v2_qc.json` | `counts.modelled` | 148 | 148 | payload means operational only; status modelled includes review |
| `v2_qc.json` | `counts.no_model` | 526 | 156 | payload means non-operational; status no_model is 156 BFEC |

Other label findings:

- **Verified without exact display: 0.** All 4 BC verified curves have exact display, `snapshot_verified=true`, and `snapshot_gate_pass=true`.
- **Verified overrides: 2.** `771` (LARI.LAR/ICH) and `1125` (LARI.LAR/ICH) are `verified` although their casebook tier is `review` (`heldout_bias` and `in_sample_bias`). They are the artifact's declared `verified_overrides=2`; treat them as explicit overrides, not unqualified exact validation.
- **Group labelled exact: 0.** All 7 BC group curves and all 129 QC GROUP curves have group display. All 27 QC PROVISIONAL curves are group-basis; QC has 0 VERIFIED and `exact_species_available=false` for all 674 curves.
- **Demoted candidate labels: 37.** The 37 BC gate-demoted review curves retain a candidate `casebook_grade` in `v2_bc.json` (22 `provisional`, 15 `group`) even though the authoritative status is `review_required` with no payload. This is payload metadata leakage, not a status-label error; the UI gates on `payload_available`.
- **BFEC labelled operational: 0.** All 156 QC BFEC records are `no_model`, `payload_available=false`, `bfec_merchantable_prior=true`, and have no v2 arrays.
- **VDYP labels: 0 mismatches.** The 6 VDYP operational records have matching labels (4 `PROVISIONAL — VDYP PRIOR`, 2 `OPERATIONAL — GROUP · VDYP PRIOR`); the 9 VDYP gate failures are review.

### Cross-checks

- BC `v417_hard_gate.csv`: 63 rows, 26 pass and 37 fail; status is 26 operational and 37 review_required for those rows — **0 mismatches**.
- BC `v416_vdyp_gate.csv`: 15 rows, 6 pass and 9 fail; status is 6 operational and 9 review_required — **0 mismatches**.
- QC `qc_casebook.csv`: 674 grades match the status grades — **0 mismatches**.
- Gate reasons in `v2_status.json` reproduce the hard-gate failure strings; VDYP labels reproduce `v416_vdyp_gate.csv` — **0 mismatches**.

## What is working, what is not, and what is no-model

**What is working.**

- 174 of 1,159 curves (15.0%) are operational with a complete payload: BC 26 (5.4% of BC) and QC 148 (22.0% of QC). All 174 have two modes and 200-point potential/landscape arrays; none has a blank reason.
- BC has 16 exact-tier operational curves (4 verified + 12 provisional) plus 10 group curves. Seven of the exact/group additions use the v4.17 local-unimodal or diagnostic-anchor labels. QC has 121 GROUP and 27 PROVISIONAL curves, all group-based, with no exact species claim.
- Reason and reason_code coverage is complete for every review and no-model/BFEC record (624/624 and 361/361), and payload presence/absence follows the status flag without exception.

**What is not operational.**

- 624 of 1,159 curves (53.8%) remain review_required: BC 254 (52.4% of BC), QC 370 (54.9% of QC).
- BC review is dominated by `no_species_cloud` (114), `donor_gate` (46), hard-gate demotion (37), `heldout_bias` (34), `low_r2` (12), `in_sample_bias` (8), and `bec_mixing` (3). The hard gate mostly cites multiple peaks, unstable VSANE, flat plateau, and level-local-median failures.
- QC review is dominated by `five_param_unacceptable` (179), `heldout_bias` (55), the eight-curve flat tolerant_hardwood cell, and hard-gate failures: `cmai_value` (52), `cmai_value+peak_v100` (36), `cmai_age` (21), and `flat_plateau+terminal_collapse+peak_v100+level_support` (19). The four hard-gate groups account for 128 review curves; individual gate flags can overlap.

**What is no-model.**

- 361 of 1,159 curves (31.1%) are no-model: BC 205 and QC 156 BFEC prior.
- BC no-model is split between `no_species_or_group` (104) and `no_tile_psp` (101); neither has an operational payload.
- QC no-model is entirely BFEC merchantable prior: 151 curves lack same-tile, same-species, same-BEC points and 5 lack a BEC/dom_bio label. BFEC is a merchantable managed/AAC prior only, not total-volume truth, and it has no v2 payload.
- No-model is an applicability outcome, not a modelled zero; none of these curves should be read as a zero-volume curve.

## Artifacts

- `tmp/v417_reason_audit.csv` — 1,159 rows (485 BC + 674 QC), 29 columns.
- `docs/bc_qc_reason_audit.md` — this report.

Method: `v2_status.json` is the authoritative grade/reason source; species/BEC/tile labels come from `tmp/bc_casebook/casebook.csv` and `tmp/bc_casebook/rotation_weighted_casebook.csv` (BC) and `tmp/qc_casebook/qc_casebook.csv` (QC); payload checks read `v2_bc.json` and `v2_qc.json`; BC gate evidence comes from `v416_hard_gate.csv` and `v416_vdyp_gate.csv`. BC `bec` is the BEC zone/curve code; QC `bec` is the casebook BEC/dom_bio label. In the CSV, `group_flag` is the status GROUP label, `group_evidence` records group display/pooling, and `vdyp_prior` records the BC VDYP prior flag.

## v4.17 delta

The v4.17 pass adds two evidence-backed BC sets and removes one QC flat cell.
No threshold, n minimum, held-out limit, or level limit was changed.

| Change | Curves | Reason |
|---|---:|---|
| BC local-unimodal promotion | 773, 800 | Pre-registered unimodal PCHIP fallback; gate + held-out pass |
| BC diagnostic-anchor promotion | 796, 2421, 2672, 2678, 2924 | `unstable_vsane` was the only hard failure and the payload does not use V_sane |
| BC gate demotion | none | 778/1113 re-checked clean; v4.16 operational set preserved |
| QC flat-cell demotion | 57, 73, 89, 121, 217, 241, 258, 435 | Flat tolerant_hardwood group median; no usable curve |
| QC unimodal rescue | 0 of 179 | Noisy PEP bins still fail terminal/flat/CMAI/peak gates |

Conservation: **BC 26 operational / 254 review / 205 no-model**; **QC 148
operational / 370 review / 156 no-model**; **Total 174 / 624 / 361**. Every
operational curve has a 200-point payload; no review or BFEC record does. The
BC diagnostic-anchor curves carry `anchor_diagnostic_only=true` and are not
VERIFIED. The QC flat-cell records carry the explicit reason `flat group
median; local tolerant_hardwood cell does not identify a usable curve`.

Per-curve audit: `tmp/v417_reason_audit.csv`.
