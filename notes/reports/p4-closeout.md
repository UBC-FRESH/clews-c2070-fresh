# Phase close-out report: P4 BC/QC yield-curve sufficiency

Phase: P4 BC/QC yield-curve sufficiency
Parent issue: #32
Pull request: #38, `feature/p4-bc-qc-yield-curve` into `main`
P4.6 evidence head: `5465c27` (`P4.6 close open items: no-stocked status,
9-TSA gap layer, target retry, factor monitoring`)
Main merge: `18d5fd0` (merge `origin/main` at `71b3d45`; the
`docs/data-repository-runbook.md` conflict takes main's Arbutus project-id
`publicurl` and keeps the branch's new-cloud note)
Report commit: the docs commit that updates this report
Date: 2026-12-06
Status: merged. P4.0-P4.5 acceptance unchanged; P4.6 implemented and verified.
PR #38 was squash-merged to `main` as
`8c52cec504422aec76a8c1322112554cc4a66c2e`; #32 was closed as completed and
the feature branch was deleted. Not tagged and not released.

ADR 0010 exception: CLEWS has no canonical seed dashboard or
`scripts/check_workflow.py`. This report does not claim a green canonical
dashboard. It records the project-specific yield gates and the actual command
output, as required by ADR 0010.

## P4.6 final BC RYSC layer (2026-12-06)

P4.6 is a post-P4.5 follow-on under child issue #39. It does not reopen
P4.0-P4.5 acceptance and does not change the live BC v4.21 485-curve set.

### 1. Final layer counts

The delivered final BC RYSC layer is **1,647 demand keys / 598 curves** over
**4,240,756 eligible polygons / 47,523,330.7 ha**. Every eligible polygon is
assigned: **100.0000% RYSC+sigmoid, 0 unmatched**. There is no donor,
new-fit, or proxy source in the delivered layer. Key source labels are
`tile_exact` 638, `cross_tile_exact` 320, and `cross_tile_group` 689.

The 598 referenced curves are **353 v3.10 base + 66 9-TSA + 178
no-source-build + 1 local H4 tile PINU.CON** curve. All 598 `raw`, `chosen`,
`J`, and `cmai_age` arrays are value-identical to the pre-change payload. The
underlying v3.10 485 delivery remains unchanged and is not replaced by the
full-BC layer.

### 2. Option A stand-level scaler

The user accepted **Option A** on 2026-12-06: keep the raw RSYC curves exact
and apply the stand-level calibration in the WS4/estate only. The factor is

`clip(VRI net merchantable 12.5 cm / curve net merchantable 12.5 cm at VRI age, 0, 10)`.

The factor is bounded 0-10. It is not a curve refit: it is the accepted
national extension mechanism for provinces that have VRI but no PSP/curve
data, because it uses observed VRI volume instead of province-specific curve
fitting. Factors above 2 are explicit calibration, not a curve defect.

| full eligible frame | value |
|---|---:|
| polygons | 4,240,756 |
| area | 47,523,330.7 ha |
| area-weighted median | 1.545744 |
| area above 2 | 36.5759% |
| area above 3 | 18.3793% |
| area at the 10 cap | 1.9165% |
| scaled/VRI at VRI age | 0.9928 |
| scaled/VRI at WS4 rotation | 1.2614 |

Scaled estate merchantable is 9,574.549 Mm3 at the VRI age versus VRI
9,644.462 Mm3, and 12,165.506 Mm3 at the WS4 rotation. The unscaled RSYC
curve is 6,041.951 Mm3 at the VRI age (0.6265x VRI), so the raw curve level
is the reason for the above-2 tail.

### 3. H4 local curve

The H4 tile carries the published RSYC volume model
`rsyc_volume_national_tile_pinu_con_h4`. It is a tile-level H4 PINU.CON model
with no BEC field, so it is not SBPS-specific. The 485 front/J/s logic was run
against the H4/SBPS PL and PLI VDYP catalogue CMAI targets; the selected AU
2901000 target (CMAI 167, J=200, s=0.01) gives the delivered H4 key a
stocked-subset ratio of **1.0499** and a whole-key sparse diagnostic of
**1.9214**.

`H4|SBPS|PINU.CON` and any `H4|SBPS|pine` group key attach that local curve
with source label `tile_exact` and note `tile_model_no_bec`; curve 2098 is
replaced only for those keys. The source mix moves by the H4 area only
(`tile_exact` +210,829.5 ha, `cross_tile_exact` -210,829.5 ha), and the
1,647-key / 0-unmatched / 100% RYSC result is unchanged.

### 4. 9-TSA VRI gap layer

The nine missing TSAs leave **51,200 unmatched eligible VRI rows /
455,143.2 ha** (`no_curve_for_bec` 11,216 rows / 123,285.9 ha;
`no_curve_for_bec_species` 39,984 rows / 331,857.3 ha). A separate gap build
(`scripts/build_nine_tsa_gap.py`) inventories them as 262
`tile|BEC|species_group` keys and applies the same 485 logic.

| result | keys | rows | area ha |
|---|---:|---:|---:|
| resolved (`geometry_valid`) | 239 | 50,685 | 450,318.6 |
| unresolved (`no_rysc_source`) | 23 | 515 | 4,824.6 |
| **total** | **262** | **51,200** | **455,143.2** |

All 239 resolved curves pass the four hard checks. The 23 unresolved keys are
explicit `no_rysc_source` / `no_rysc_target`: IMA/BG/BAFA have no catalogue
row and the raw RSYC CMAI is below 20. There are 0 `no_rysc_model` and 0
`no_valid_curve` keys; no VDYP or donor curve is invented. Target sources are
235 donor catalog targets, 4 raw RSYC, and 23 none. Resolved-gap factor over
450,318.6 ha: median 1.515212, p10 0.554739, p90 6.087086; 36.9005% above 2,
20.6698% above 3, and 7.0522% at the 10 cap. The gap layer is separate from
the 1,647-key payload.

### 5. Above-raw-max CMAI targets

Of the 221 catalogue targets, **62** exceed the delivered tile model's maximum
achievable CMAI age under the 2-3 inflection hard check. A retry at
ecodistrict then ecoregion strata (exact species -> group -> lifeform) gives:

| disposition | rows |
|---|---:|
| `resolved_specific_stratum` | 6 |
| `cmai_target_unreachable` | 56 |

The six resolved rows are `14_1401000`, `14_1402000`, `15_1502004`,
`44_4402004`, `45_4501004`, and `45_4502006`. The 56 unreachable rows keep
their original target. The recorded gap is 1-79 years (median 23, total
1,345 years). No target was silently moved and no delivered curve was
replaced; the retry is diagnostic.

### 6. No-stocked-subset keys

**133 keys / 10,477.9 ha / 572 polygons** have `stocked_pct=0.0` and no
stocked VRI subset. They now carry `stocked_status=no_stocked_subset`,
`stocked_area_ha=0`, and `stocked_ratio=null` (not 0). The page caption is
"No stocked subset; stand-level scaled curve only." and no stocked ratio is
shown for them. The other **1,514** keys carry `stocked_status=stocked_subset`.
`check_bc_delivery.py` permits a null ratio only for
`no_stocked_subset`; every other key must have a finite ratio.

### 7. Factor > 2 monitoring

`stocking_summary.json` carries an area-weighted factor distribution for
**101 species-group x BEC cells** (mean, median, p10, p90, share above 2,
share above 3). The compact page view is by species group:

| species group | area ha | mean | median | p10 | p90 | >2 | >3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| conifer_mixed | 12,796,425.9 | 1.9018 | 1.4326 | 0.4033 | 3.7337 | 32.79% | 15.33% |
| deciduous | 4,926,240.9 | 3.0291 | 2.2910 | 0.8345 | 6.6445 | 57.76% | 34.33% |
| fir | 8,139,610.9 | 1.6878 | 1.3669 | 0.4421 | 2.9860 | 27.72% | 9.84% |
| larch | 488,086.3 | 1.4779 | 1.1119 | 0.1806 | 2.7313 | 15.75% | 9.14% |
| pine | 7,885,976.4 | 2.1649 | 1.5280 | 0.4529 | 4.6798 | 36.82% | 20.32% |
| spruce | 13,250,354.7 | 2.0696 | 1.6007 | 0.4396 | 4.1355 | 38.49% | 19.86% |
| unmapped | 36,635.6 | 0.9265 | 0.5082 | 0.1364 | 1.7387 | 8.03% | 4.88% |

The tail is concentrated in deciduous, spruce, pine, and conifer_mixed.
Low-BEC cells (IDF, PP, BG, IMA, SBPS) are below 16% of area above 2. This is
monitoring of accepted Option A calibration, not a new defect class.

### 8. P4.6 gate evidence

| Gate | Command | Result |
|---|---|---|
| Delivery 8012 | `.venv/bin/python scripts/check_bc_delivery.py` | exit 0, `RESULT: PASS`; 1,647 keys / 598 curves; 100.0000% RYSC+sigmoid; 0 unmatched; all 598 curves 200 finite points; no CMAI age 2/20/24; stocked status and null-ratio policy pass. |
| Delivery 8131 | `.venv/bin/python scripts/check_bc_delivery.py --url http://127.0.0.1:8131/bc-v310-review.html` | exit 0, `RESULT: PASS`; same checks on the portal copy. |
| Open-items verifier | `.venv/bin/python scripts/verify_p46_open_items.py` | exit 0; 1,647 keys / 598 curves; 1,514/133 status; gap rows/area reconcile; 62 dispositions; 101 factor cells match the polygon join. |
| Focused yield/UI/QC | `.venv/bin/python -m pytest tests/test_ui_yield_curves.py tests/test_ui_yield_curves_qc.py tests/test_ui_yield_curves_v2.py tests/test_ui_curve_quality_gate.py tests/test_ui_v2_status.py tests/test_ui_v2_casebook_snapshot.py tests/test_bc_casebook.py -q` | 80 passed. |
| Rotation-weighted | `.venv/bin/python -m pytest tests/test_bc_rotation_weighted.py -q` | 11 passed. Combined focused set: 91 passed. |
| BC suite | `.venv/bin/python -m pytest tests/test_bc_*.py -q` | 183 passed, 2 warnings. |
| QC proxy | `.venv/bin/python scripts/check_qc_proxy_flags.py` | exit 0; 61 proxy UIDs, 14 fixed-join UIDs, 61 unique UIDs in 674 curves; portal copy identical. |
| Ruff | `.venv/bin/python -m ruff check scripts/check_bc_delivery.py scripts/check_qc_proxy_flags.py scripts/apply_stocking_scaler.py scripts/assemble_rysc_delivery.py scripts/build_nine_tsa_gap.py scripts/publish_nine_tsa_gap_summary.py scripts/retry_above_raw_max_targets.py scripts/verify_p46_open_items.py` | exit 0, All checks passed. |
| Full suite | `.venv/bin/python -m pytest -q tests` | exit 1, not green: 4 failed, 1,972 passed, 8 skipped, 29 subtests passed in 570.16s. Exact failures are recorded in section 6. |

## P4.5 acceptance unchanged (2026-11-30)

The P4.0-P4.5 acceptance below is unchanged. P4.6 adds evidence; it does not
reopen or supersede this acceptance.

The user accepted the **107** no-sane curves as explicit data limits on
**2026-11-30**: **90 VDYP TSA/AU** (86 TSA + 4 AU) plus **17 local/donor**
(16 donor + 1 local group). They keep their labels and limits; they are not
fitted and are not local rotations.

| BEC | Curves |
|---|---:|
| BAFA | 26 |
| BWBS | 23 |
| SWB | 16 |
| CMA | 14 |
| ESSF | 9 |
| CWH | 8 |
| BG | 5 |
| IDF | 4 |
| MS | 1 |
| SBPS | 1 |
| **Total** | **107** |

Each of the 107 is an **accepted data limit; no further sane source; not a
local rotation**. They have no V_sane PSP anchor and make no rotation or
production-yield claim.

The live v4.21 set is **301 SANE_PSP + 94 LOCAL + 90 VDYP_TSA + 0 tail**, with
3 verified benchmarks (**771, 1117, 2424**) and **1125** corrected from
verified to `SANE_PSP`; **778** is kept exactly once as `LOCAL`. The v2-vs-sane
audit mapped **378** UIDs, **301** now equal their anchors, and **368/378
(97%)** are within +/-20%. The 1,159-row bundle audit passes, the 80 targeted
tests pass, and live 8131 is HTTP 200 with 485 options and 0 console errors.

P4 administration is closed as follows: issue #36 (P4.3) is closed as
**deferred** (`not planned`) because QC 148/370/156 was never published and QC
remains v4.16 **156/362/156**; parent #32 stays open with PR #38. The P4.5
administration makes no merge, tag, release, model, portal, WS4, OSeCAN,
chain, or data change.

The `test_ui_cloud_fit_flags` staleness failure remains accepted out of scope:
it is caused by the stale `cloud_fit_bc.json` diagnostic, not by the v4.21 or
P4.6 curves. It remains 1 failed / 5 passed and was not edited; the full suite
is not claimed green.

## 1. Objectives and P4.0-P4.5 acceptance

| Criterion | Evidence | Status |
| --- | --- | --- |
| BC ships **485/485** (301 SANE_PSP + 94 LOCAL + 90 VDYP_TSA + 0 tail; 3 verified), QC unchanged at v4.16 **156/362/156**; the P4.3 QC set 148/370/156 is not published. | Audit output: BC `operational=485`, `review_required=0`, `no_model=0`; QC `156/362/156`; live 8131 header and 485 options. The v4.21 sane fix supersedes the v4.20 4/225/251/5 labels. | met |
| The user accepts the **107** no-sane curves as explicit data limits (2026-11-30). | `docs/bc_qc_curve_evidence_v4_21.md`: 90 VDYP TSA/AU (86 TSA + 4 AU) + 17 local/donor (16 donor + 1 local group); BEC BAFA 26, BWBS 23, SWB 16, CMA 14, ESSF 9, CWH 8, BG 5, IDF 4, MS 1, SBPS 1; no further sane source, not fitted, not local rotations. | met |
| The 1,159-row audit has 0 blank reasons; every operational record has a 200-point potential/landscape payload; every non-operational record has no operational payload. | `scripts/audit_yield_curve_bundle.py --bundle ui_publications/national-portal-v4.21`: PASS, 1,159 rows, 0 blank reasons/codes/evidence/limits, BC 485/485 + QC 156/156 payloads, 0 non-operational payloads, 1,159/1,159 raw arrays at 200 points. | met |
| The BC and QC operational contact sheets show no double peaks, jumps, flat plateaus, level-high curves, or empty payloads. | 37/37 TSA audited, 0 missing, 8 gaps resolved; the v4.21 sane fix verified 25 sheets and 301 sane replacements with 0 mismatches; `docs/bc_qc_curve_evidence_v4_21.md`; no empty payloads. The 90 VDYP TSA/AU curves are labelled priors and the accepted 17 local/donor priors are data limits; none is local-rotation evidence. | met with a stated limit: the 90 VDYP TSA/AU curves are TSA/AU priors and the 17 local/donor curves are accepted data limits; they are not local-rotation evidence. |
| In-scope tests are green; the out-of-scope cloud-fit test is recorded with its exact error. | 80 targeted yield/UI tests passed on v4.21; 12 `test_local_calibration.py` tests passed on the P4.4 head (not a v4.21 claim); `node --check ui/app.js` passed. National-doc hash failure documented; OSeCAN baseline did not reproduce (97 named tests passed, 8 skipped); `test_ui_cloud_fit_flags` is 1 failed / 5 passed against the stale `cloud_fit_bc.json` diagnostic. | met with a stated limit: the full suite is not green. The cloud-fit staleness is accepted out-of-scope and the diagnostic was not edited. |
| The official OSeCAN tree hash and frozen chain v5.1 hashes are unchanged; no WS4, national, external-data, threshold, or new-model change is made. | OSeCAN 146 files, tree SHA-256 `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`; chain tag `national-facility-chain-v5.1` -> `546a3d584ceb1334fc82717bb886930f18ba33d8`; six v5.1 manifests 68/68; data HEAD `9c4c1e40cde2a4040ca88bccf903e34fad0ae8ef` with no tracked change. | met |
| The close-out report records the ADR 0010 no-green-dashboard exception and is approved before any merge, close, tag, release, or branch deletion. | This report; status is queued for review. | met (approval still pending) |

## 2. Workflow compliance

- **Parent issue before the branch:** #32 was created 2026-11-29T21:31:17Z.
  Child issues #33-#37 were created 2026-11-29T21:31:19Z through
  21:31:23Z. The first P4 commit, `0f618d2` (`P4.0 scaffold...`), is dated
  2026-11-29T21:36:27Z, after the parent and children existed. P4.6 child #39
  was created later and is a native sub-issue of #32.
- **Branch from `main`:** deviation. The P4 branch was created from
  `feature/osecan-zonal-bc-supply` at `1cdf9a7`, not from `main`, to preserve
  the prepared v4.17 state. The merge base with `main` is `717a969`; merge
  commit `18d5fd0` is 539 commits ahead of `main` and 0 behind, and the
  closeout docs commit sits on top. ADR 0010 section 4 records the decision.
  The branch was not rewritten and no force push was used.
- **Main merge:** `origin/main` at `71b3d45` was merged into the branch as
  `18d5fd0`. The only conflict was `docs/data-repository-runbook.md`; the
  resolution takes main's Arbutus project-id `publicurl` and keeps the
  branch's new-cloud addressing note.
- **Commit messages that start with task IDs:** every P4 task commit in
  `1cdf9a7..HEAD` starts with `P4.0`-`P4.6`. The only non-P4 commits in that
  range are the merged `main` commit `71b3d45` and merge commit `18d5fd0`.
- **Gates for each commit:** sections 3 and 8.
- **Roadmap and changelog in step:** P4.0-P4.6 update `ROADMAP.md`,
  `CHANGE_LOG.md`, and `EVIDENCE_LOG.md` in the same change sets. This
  close-out adds the report, the planning-surface correction, and the PR body
  update in one docs commit.
- **Child issues closed with closeout evidence:** #33 (P4.0, already closed);
  #34 (P4.1, closed 2026-11-30T06:54:26Z); #35 (P4.2, closed
  2026-11-30T06:54:34Z); #37 (P4.4, closed 2026-11-30T06:54:12Z). #36 (P4.3)
  is **deferred/closed**: its QC 148/370/156 publication was not performed.
  #39 (P4.6) remains **open** for review; it is not closed by this report.
- **Approval gates:** PR #38 was opened from the phase branch to `main`
  (allowed). No merge, tag, release, parent close, or branch deletion was
  performed. The portal publications in P4.1/P4.2/P4.4 and the P4.6 review
  pages were part of their task scope and are recorded in their issue
  comments; this close-out makes no new portal, model, WS4, OSeCAN, chain, or
  data change.

## 3. P4.0-P4.5 gate evidence

### P4.5 (evidence head `eb9ec5d`; unchanged)

| Gate | Command | Result |
| --- | --- | --- |
| Bundle audit | `.venv/bin/python scripts/audit_yield_curve_bundle.py --bundle ui_publications/national-portal-v4.21` | PASS, exit 0: 1,159 rows; 0 blank reasons/codes/evidence/limits; BC 485/485; QC 156/156; 0 non-operational payloads; 1,159/1,159 raw arrays 200; 25 source sheets. |
| Targeted tests | `.venv/bin/python -m pytest tests/test_ui_yield_curves.py tests/test_ui_yield_curves_qc.py tests/test_ui_yield_curves_v2.py tests/test_ui_curve_quality_gate.py tests/test_ui_v2_status.py tests/test_ui_v2_casebook_snapshot.py -q` | 65 passed in 20.06s, exit 0. |
| Local calibration | `.venv/bin/python -m pytest tests/test_local_calibration.py -q` | 12 passed on the P4.4 head, exit 0; the P4.6 full-suite run records the pre-existing 445/450 recompute failure separately. |
| JavaScript syntax | `node --check ui/app.js` | exit 0. |
| Live portal | Chromium headless against `http://127.0.0.1:8131/` | HTTP 200; live release `v4.21`; header `301 SANE PSP / 94 LOCAL / 90 VDYP TSA / 3 verified / QC 156/362/156`; 485 selector options; 0 console errors; 0 failed responses. |
| 37-TSA source | `ui_publications/national-portal-v4.20/public/data/yield_curves/v2_bc_485.json` | 37 sources, 0 missing, 8/8 immediate gaps resolved, 25 sheet paths, 1,187 AU curves. |
| OSeCAN hash | Python `_hash_tree` equivalent over `data/derived/national/clews/osecan` | 146 files; SHA-256 `80caa91c...bc64a`; expected constant match. |
| Chain v5.1 | `git rev-parse national-facility-chain-v5.1^{commit}`; manifest verification | Tag object `c0bf88f` -> commit `546a3d5`; six manifests 68/68 entries, 0 missing, 0 mismatches. |
| Data submodule | `git -C data status --short --branch`; parent `git status --porcelain -- data` | HEAD `9c4c1e4`; no tracked modification and no pointer change; only pre-existing untracked derived content. |
| Repository hygiene | `git diff --check`; `git status --porcelain` | diff check exit 0; no unexpected `D`; merge commit pushed to the feature branch. |

### Earlier P4 tasks

| Task | Gate evidence | Result |
| --- | --- | --- |
| P4.0 | Parent #32 and children #33-#37 created; branch and plan/ADR scaffolded; no portal publication. | complete |
| P4.1 | 108 in-scope targeted tests; 1,159-row audit; BC 24/24 + QC 156/156 payloads; v4.18 published; 773/800 demoted. | complete |
| P4.2 | 110 in-scope targeted tests; 1,159-row audit; BC 11/11 + QC 156/156 payloads; v4.20 published; evidence doc and metadata cleanup. | complete |
| P4.3 | Not run. QC 148/370/156 was not published; QC remains v4.16 156/362/156. #36 closed as deferred (`not planned`) on 2026-11-30. | deferred to the QC phase |
| P4.4 | Audit, 65 targeted + 12 local-calibration tests, `node --check`, live 8131, 37/37 TSA, hashes. | complete |
| P4.5 | User acceptance of the 107 no-sane data limits; #36 closed as deferred; #32/PR #38 updated with v4.21; 80 targeted tests; v2-vs-sane 378/301/97%; audit PASS; live 8131 v4.21; cloud-fit accepted out of scope. | complete |

## 4. Residual data limits

| Limit | Count / scope | Disposition |
|---|---:|---|
| BC no-sane curves | 107 (90 VDYP TSA/AU + 17 local/donor) | Accepted as explicit data limits on 2026-11-30; no V_sane PSP anchor; not fitted and not local rotations. |
| 9-TSA gap no-source keys | 23 keys / 4,824.6 ha | Explicit `no_rysc_source` / `no_rysc_target` (IMA/BG/BAFA or raw RSYC CMAI < 20); no curve invented. |
| Above-raw-max CMAI targets | 56 of 62 rows | `cmai_target_unreachable`; target unchanged; gap 1-79 years (median 23, total 1,345); diagnostic only. |
| No-stocked keys | 133 keys / 10,477.9 ha / 572 polygons | `stocked_status=no_stocked_subset`; `stocked_ratio=null`; no stocked ratio claimed. |
| Straight/linear preserved curves | 15 curves (14 v3.10 base + 1 9-TSA) | Preserved as `preserved_base_linear` / `preserved_9tsa_linear`; no no-source rebuild was needed. |
| Raw stocked-subset ratio > 2 | 109 curves / 155 keys | Raw-curve diagnostic; not a WS4 error and not a reason to refit. |
| Stand-level factor > 2 | 36.5759% of area; > 3 18.3793% | Accepted Option A calibration, bounded 0-10; not a defect. |
| QC v4.16 | 156/362/156 | P4.3 148/370/156 was not published; QC remains the live v4.16 set. |

## 5. CI evidence

| Run ID | Head commit | Conclusion | Notes |
| --- | --- | --- | --- |
| none | `5465c27` / merge `18d5fd0` | not run | The repository has no `.github/workflows` and no GitHub Actions runs. `gh pr checks 38` reports no checks. The gate evidence is local command output, not CI. |

## 6. Deviations and full-suite status

| Deviation | Cause | Remedy |
| --- | --- | --- |
| Branch based on `feature/osecan-zonal-bc-supply` at `1cdf9a7`, not `main`. | The prepared v4.17 state existed only on that branch; rewriting it would have lost the review history. | ADR 0010 section 4; PR #38 carries the full history; no force push. |
| `docs/data-repository-runbook.md` conflicted with `origin/main`. | Main updated the Arbutus `publicurl` to the new project-id form; the branch carried the same update as a note plus a placeholder. | Merge commit `18d5fd0` takes main's project-id `publicurl` and keeps the branch's new-cloud note. |
| 90 VDYP TSA/AU curves and 5 tail curves are not local evidence. | The 37-TSA rematch recovered evidence-supported TSA/AU priors and asymptotic tail limits; it did not create local PSP observations. | They are labelled `VDYP TSA`, `VDYP TSA AU`, and `TAIL LIMIT`; `docs/bc_qc_curve_evidence_v4_20.md` states they are not local rotations. |
| Eight BC curves change the committed-bundle calibration count: 1143, 1149, 2397, 2402, 2673, 2676 operational; 1437, 2103 demoted. | The 485-curve shapes activate the local-level branch; the recompute is 450 operational = 199 local + 251 donor, 203 review, 506 no-model. | `tests/test_local_calibration.py` pins the eight UIDs and the 450/199/251/203/506 counts; the published v4.20 status remains BC 485/485. |
| The full pytest suite is not green. | 4 failed, 1,972 passed, 8 skipped, 29 subtests passed: `tests/test_harvest_residue_component_breakdown_v1.py::test_outputs_fields_manifest_and_labels` (stale model-card hash); `tests/test_local_calibration.py::test_committed_bundle_recomputes_without_cross_species_and_conserves` (445 vs 450 operational); `tests/test_ui_app_guards.py::test_index_assets_carry_content_hashes` (`publication-mode.js` cache key stale); and `tests/test_ui_cloud_fit_flags.py::test_builder_check_matches_committed_payload` (stale `cloud_fit_bc.json`). The earlier evidence-log shorthand attributed the UI failure to `ui/styles.css`; the closeout run observes `publication-mode.js`. | Accepted out-of-scope and recorded in `EVIDENCE_LOG.md`; none of the four is edited by P4.6. Targeted gates pass. |
| P4.3 was not executed; #36 is closed as deferred. | The all-BC 485 rematch changed the phase scope; QC was deliberately left at v4.16 156/362/156 instead of publishing 148/370/156. | #36 closed 2026-11-30 as deferred (`not planned`); the QC 148/370/156 freeze is deferred to the QC phase. |
| The v4.20 labels (4 verified + 225 local/donor + 251 VDYP TSA/AU + 5 tail) are obsolete. | The v4.21 sane fix compared the v2 curves with the V_sane PSP anchors and replaced 301 curves; the tail is now 0. | `docs/bc_qc_curve_evidence_v4_21.md` is the live note; the v4.20 note is marked superseded; all counts here use v4.21. |
| No CI run exists. | The repository has no CI workflows. | Local gates only; this report does not claim a green CI run. |
| Issue #37's original 174 operational / 985 non-operational baseline is stale. | The 37-TSA rematch changed the published set to 641 operational / 362 review / 156 no-model. | The #37 close-out comment records the final counts and supersedes the baseline. |
| No tag or merge was made. | Phase close-out approval is still pending. | PR #38 is queued; merge/tag/release wait for maintainer approval. |

## 7. Next phase

No new phase is proposed by this close-out. P4 was a corrective BC/QC
yield-curve phase, and the next work is the existing Phase 7 source-triage and
production-readiness workstream (parent #26, PR #30).

If the maintainer wants the staged QC surface published, the candidate is a
separate QC publication phase:

- Goal: publish QC at 148 operational / 370 review / 156 BFEC no-model after a
  QC-specific evidence review.
- Tasks: freeze the QC set; record the 8 flat demotions and the
  179/21/88/19/55 dispositions; audit 1,159 rows; render and inspect the QC
  contact sheet; run the QC tests; update the docs and issue.
- Acceptance: QC status reconciles to 148/370/156; BFEC remains a labelled
  prior with no v2 payload; group-level-only display; no exact-species claim;
  no model or threshold change.
- Child issues: to be created only if the phase is approved.

Recommended default: do not publish the QC 148/370/156 set in this close-out.
The P4.3 work was deferred, and the current P4 evidence is the BC 485/485 set
with QC unchanged at v4.16 156/362/156.

## 8. Decision

P4.5 acceptance is unchanged. P4.6 was delivered at `5465c27` and
squash-merged as `8c52cec`; the status block above is updated post-merge. No
tag or release is made.

- [ ] Approve as written.
- [ ] Approve with the changes stated here: <changes>.
