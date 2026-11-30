# Phase close-out report: P4 BC/QC yield-curve sufficiency

Phase: P4 BC/QC yield-curve sufficiency
Parent issue: #32
Pull request: #38, `feature/p4-bc-qc-yield-curve` into `main`
Evidence head: `eb9ec5d` (`P4.4 sane-fix: publish v4.21 BC 485 sane-fixed set`)
Report commit: the P4.5 commit that updates this report
Date: 2026-11-30
Status: P4.5 acceptance recorded; queued for merge approval. Not merged.

ADR 0010 exception: CLEWS has no canonical seed dashboard or
`scripts/check_workflow.py`. This report does not claim a green canonical
dashboard. It records the project-specific yield gate and the actual command
output, as required by ADR 0010.

## P4.5 acceptance of the 107 no-sane data limits (2026-11-30)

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
3 verified benchmarks (**771, 1117, 2424**) and **1125** corrected from verified
to `SANE_PSP`; **778** is kept exactly once as `LOCAL`. The v2-vs-sane audit
mapped **378** UIDs, **301** now equal their anchors, and **368/378 (97%)** are
within ±20%. The 1,159-row bundle audit passes, the 80 targeted tests pass, and
live 8131 is HTTP 200 with 485 options and 0 console errors.

P4 administration is closed as follows: issue #36 (P4.3) is closed as
**deferred** (`not planned`) because QC 148/370/156 was never published and QC
remains v4.16 **156/362/156**; parent #32 stays open with PR #38, both carrying
the v4.21 evidence at commit `eb9ec5d`. No merge, tag, release, model, portal,
WS4, OSeCAN, chain, or data change is made.

The `test_ui_cloud_fit_flags` staleness failure is accepted out of scope: it is
caused by the stale `cloud_fit_bc.json` diagnostic, not by the v4.21 curves. It
remains 1 failed / 5 passed and was not edited; the full suite is not claimed
green.

## Recommendation

Approve these actions. The agent carries them out in this order, and reads back
each result.

1. Squash-merge pull request #38, and delete the branch
   `feature/p4-bc-qc-yield-curve`.
2. Close parent issue #32 with a closeout comment that cites the merge commit.
3. #36 is closed as deferred (`not planned`) on 2026-11-30: QC 148/370/156 was
   never published, QC remains v4.16 156/362/156, and the task is deferred to
   the QC phase described in section 6.
4. Launch no new phase from this close-out. Resume the existing Phase 7
   workstream under parent #26 / PR #30 after approval.

Settings changes, each with its exact command. Each one runs only after its own
approval.

- None. No tag, release, Pages, or package publication is recommended.

## 1. Objectives and acceptance

| Criterion | Evidence | Status |
| --- | --- | --- |
| BC ships **485/485** (301 SANE_PSP + 94 LOCAL + 90 VDYP_TSA + 0 tail; 3 verified), QC unchanged at v4.16 **156/362/156**; the P4.3 QC set 148/370/156 is not published. | Audit output: BC `operational=485`, `review_required=0`, `no_model=0`; QC `156/362/156`; live 8131 header and 485 options. The v4.21 sane fix supersedes the v4.20 4/225/251/5 labels. | met |
| The user accepts the **107** no-sane curves as explicit data limits (2026-11-30). | `docs/bc_qc_curve_evidence_v4_21.md`: 90 VDYP TSA/AU (86 TSA + 4 AU) + 17 local/donor (16 donor + 1 local group); BEC BAFA 26, BWBS 23, SWB 16, CMA 14, ESSF 9, CWH 8, BG 5, IDF 4, MS 1, SBPS 1; no further sane source, not fitted, not local rotations. | met |
| The 1,159-row audit has 0 blank reasons; every operational record has a 200-point potential/landscape payload; every non-operational record has no operational payload. | `scripts/audit_yield_curve_bundle.py --bundle ui_publications/national-portal-v4.21`: PASS, 1,159 rows, 0 blank reasons/codes/evidence/limits, BC 485/485 + QC 156/156 payloads, 0 non-operational payloads, 1,159/1,159 raw arrays at 200 points. | met |
| The BC and QC operational contact sheets show no double peaks, jumps, flat plateaus, level-high curves, or empty payloads. | 37/37 TSA audited, 0 missing, 8 gaps resolved; the v4.21 sane fix verified 25 sheets and 301 sane replacements with 0 mismatches; `docs/bc_qc_curve_evidence_v4_21.md`; no empty payloads. The 90 VDYP TSA/AU curves are labelled priors and the accepted 17 local/donor priors are data limits; none is local-rotation evidence. | met with a stated limit: the 90 VDYP TSA/AU curves are TSA/AU priors and the 17 local/donor curves are accepted data limits; they are not local-rotation evidence. |
| In-scope tests are green; the out-of-scope cloud-fit test is recorded with its exact error. | 80 targeted yield/UI tests passed in 23.64s on v4.21; 12 `test_local_calibration.py` tests passed on the P4.4 head (not a v4.21 claim); `node --check ui/app.js` passed. National-doc hash failure documented; OSeCAN baseline did not reproduce (97 named tests passed, 8 skipped); `test_ui_cloud_fit_flags` is 1 failed / 5 passed against the stale `cloud_fit_bc.json` diagnostic. | met with a stated limit: the full suite is not green. The cloud-fit staleness is accepted out-of-scope and the diagnostic was not edited. |
| The official OSeCAN tree hash and frozen chain v5.1 hashes are unchanged; no WS4, national, external-data, threshold, or new-model change is made. | OSeCAN 146 files, tree SHA-256 `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`; chain tag `national-facility-chain-v5.1` -> `546a3d584ceb1334fc82717bb886930f18ba33d8`; six v5.1 manifests 68/68; data HEAD `9c4c1e40cde2a4040ca88bccf903e34fad0ae8ef` with no tracked change. | met |
| The close-out report records the ADR 0010 no-green-dashboard exception and is approved before any merge, close, tag, release, or branch deletion. | This report; status is queued for approval. | met (approval still pending) |

## 2. Workflow compliance

- **Parent issue before the branch:** #32 was created 2026-11-29T21:31:17Z.
  Child issues #33-#37 were created 2026-11-29T21:31:19Z through
  21:31:23Z. The first P4 commit, `0f618d2` (`P4.0 scaffold...`), is dated
  2026-11-29T21:36:27Z, after the parent and children existed.
- **Branch from `main`:** deviation. The P4 branch was created from
  `feature/osecan-zonal-bc-supply` at `1cdf9a7`, not from `main`, to preserve
  the prepared v4.17 state. The merge base with `main` is `717a969`; the branch
  is 513 commits ahead of `main` and carries the earlier portal/WS4 history.
  ADR 0010 section 4 records the decision. The branch was not rewritten.
- **Commit messages that start with task IDs:** 18 of 18 commits in
  `1cdf9a7..HEAD` start with `P4.0`-`P4.4`. They are:
  `0f618d2`, `cef6ff5`, `7caac60`, `0fec561`, `7190f35`, `3297568`,
  `15849b2`, `e44f4c2`, `beef143`, `f9eb3de`, `d82af7e`, `ef07a70`,
  `f08b832`, `91fd0c9`, `8d956a2`, `135c6d8`, `91df716`, `14f9936`.
- **Gates for each commit:** section 3.
- **Roadmap and changelog in step:** P4.0-P4.4 update `ROADMAP.md`,
  `CHANGE_LOG.md`, and `EVIDENCE_LOG.md` in the same change sets
  (`0f618d2`, `7190f35`, `e44f4c2`, `beef143`, `8d956a2`, `14f9936`). This
  close-out adds the report and the final roadmap/changelog/evidence record in
  one commit.
- **Child issues closed with closeout evidence:** #33 (P4.0, already closed);
  #34 (P4.1, closed 2026-11-30T06:54:26Z); #35 (P4.2, closed
  2026-11-30T06:54:34Z); #37 (P4.4, closed 2026-11-30T06:54:12Z). #36 (P4.3)
  is **deferred/open**: its QC 148/370/156 publication was not performed, so
  it is not closed.
- **Approval gates:** PR #38 was opened from the phase branch to `main`
  (allowed). No merge, tag, release, parent close, or branch deletion was
  performed. The portal publications in P4.1/P4.2/P4.4 were part of their task
  scope and are recorded in their issue comments; this close-out makes no new
  portal, model, WS4, OSeCAN, chain, or data change.

## 3. Gate evidence

### P4.4 (evidence head `14f9936`; superseded by v4.21 at `eb9ec5d`)

| Gate | Command | Result |
| --- | --- | --- |
| Bundle audit | `.venv/bin/python scripts/audit_yield_curve_bundle.py --bundle ui_publications/national-portal-v4.20` | PASS, exit 0: 1,159 rows; 0 blank reasons/codes/evidence/limits; BC 485/485; QC 156/156; 0 non-operational payloads; 1,159/1,159 raw arrays 200; 25 source sheets. |
| Targeted tests | `.venv/bin/python -m pytest tests/test_ui_yield_curves.py tests/test_ui_yield_curves_qc.py tests/test_ui_yield_curves_v2.py tests/test_ui_curve_quality_gate.py tests/test_ui_v2_status.py tests/test_ui_v2_casebook_snapshot.py -q` | 65 passed in 20.06s, exit 0. |
| Local calibration | `.venv/bin/python -m pytest tests/test_local_calibration.py -q` | 12 passed in 29.33s, exit 0. |
| JavaScript syntax | `node --check ui/app.js` | exit 0. |
| Live portal | Chromium headless against `http://127.0.0.1:8131/` | HTTP 200; release `v4.20`; header `BC 485 curves: 4 verified · 225 local/donor · 251 VDYP TSA · 5 tail · QC 156/362/156 (v4.16 frozen); 0 review/no-model`; 485 selector options; 0 console errors; 0 failed responses. |
| 37-TSA source | `ui_publications/national-portal-v4.20/public/data/yield_curves/v2_bc_485.json` | 37 sources, 0 missing, 8/8 immediate gaps resolved, 25 sheet paths, 1,187 AU curves. |
| OSeCAN hash | Python `_hash_tree` equivalent over `data/derived/national/clews/osecan` | 146 files; SHA-256 `80caa91c...bc64a`; expected constant match. |
| Chain v5.1 | `git rev-parse national-facility-chain-v5.1^{commit}`; manifest verification | Tag object `c0bf88f` -> commit `546a3d5`; six manifests 68/68 entries, 0 missing, 0 mismatches. |
| Data submodule | `git -C data status --short --branch`; parent `git status --porcelain -- data` | HEAD `9c4c1e4`; no tracked modification and no pointer change; only a pre-existing untracked derived directory. |
| Repository hygiene | `git diff --check`; `git status --porcelain` | diff check exit 0; no unexpected `D`; HEAD = origin branch = `14f9936`. |

### Earlier P4 tasks

| Task | Gate evidence | Result |
| --- | --- | --- |
| P4.0 | Parent #32 and children #33-#37 created; branch and plan/ADR scaffolded; no portal publication. | complete |
| P4.1 | 108 in-scope targeted tests; 1,159-row audit; BC 24/24 + QC 156/156 payloads; v4.18 published; 773/800 demoted. | complete |
| P4.2 | 110 in-scope targeted tests; 1,159-row audit; BC 11/11 + QC 156/156 payloads; v4.20 published; evidence doc and metadata cleanup. | complete |
| P4.3 | Not run. QC 148/370/156 was not published; QC remains v4.16 156/362/156. #36 closed as deferred (`not planned`) on 2026-11-30. | deferred to the QC phase |
| P4.4 | Audit, 65 targeted + 12 local-calibration tests, `node --check`, live 8131, 37/37 TSA, hashes. | complete |
| P4.5 | User acceptance of the 107 no-sane data limits; #36 closed as deferred; #32/PR #38 updated with v4.21; 80 targeted tests; v2-vs-sane 378/301/97%; audit PASS; live 8131 v4.21; cloud-fit accepted out of scope. | complete |

## 4. CI evidence

| Run ID | Head commit | Conclusion | Notes |
| --- | --- | --- | --- |
| none | `eb9ec5d` | not run | The repository has no `.github/workflows` and no GitHub Actions runs. `gh pr checks 38` reports no checks. The gate evidence is local command output, not CI. |

## 5. Deviations

| Deviation | Cause | Remedy |
| --- | --- | --- |
| Branch based on `feature/osecan-zonal-bc-supply` at `1cdf9a7`, not `main`. | The prepared v4.17 state existed only on that branch; rewriting it would have lost the review history. | ADR 0010 section 4; PR #38 carries the full history; no force push. |
| 251 VDYP TSA/AU curves and 5 tail curves are not local evidence. | The 37-TSA rematch recovered evidence-supported TSA/AU priors and asymptotic tail limits; it did not create local PSP observations. | They are labelled `VDYP TSA`, `VDYP TSA AU`, and `TAIL LIMIT`; `docs/bc_qc_curve_evidence_v4_20.md` states they are not local rotations. |
| Eight BC curves change the committed-bundle calibration count: 1143, 1149, 2397, 2402, 2673, 2676 operational; 1437, 2103 demoted. | The 485-curve shapes activate the local-level branch; the recompute is 450 operational = 199 local + 251 donor, 203 review, 506 no-model. | `tests/test_local_calibration.py` pins the eight UIDs and the 450/199/251/203/506 counts; the published v4.20 status remains BC 485/485. |
| The full pytest suite is not green. | Legacy out-of-scope tests exist. The national-doc hash test still fails; the OSeCAN failure named in P4.0 did not reproduce (97 passed, 8 skipped because the C2070 checkout is unavailable); `test_ui_cloud_fit_flags` remains 1 failed / 5 passed against the stale `cloud_fit_bc.json` diagnostic. | Accepted out-of-scope and recorded in `EVIDENCE_LOG.md`; the cloud-fit diagnostic was not edited. The targeted 80 tests pass. |
| P4.3 was not executed; #36 is closed as deferred. | The all-BC 485 rematch changed the phase scope; QC was deliberately left at v4.16 156/362/156 instead of publishing 148/370/156. | #36 closed 2026-11-30 as deferred (`not planned`); the QC 148/370/156 freeze is deferred to the QC phase. |
| The v4.20 labels (4 verified + 225 local/donor + 251 VDYP TSA/AU + 5 tail) are obsolete. | The v4.21 sane fix compared the v2 curves with the V_sane PSP anchors and replaced 301 curves; the tail is now 0. | `docs/bc_qc_curve_evidence_v4_21.md` is the live note; the v4.20 note is marked superseded; all counts here use v4.21. |
| No CI run exists. | The repository has no CI workflows. | Local gates only; this report does not claim a green CI run. |
| Issue #37's original 174 operational / 985 non-operational baseline is stale. | The 37-TSA rematch changed the published set to 641 operational / 362 review / 156 no-model. | The #37 close-out comment records the final counts and supersedes the baseline. |
| No tag or merge was made. | Phase close-out approval is still pending. | PR #38 is queued; merge/tag/release wait for maintainer approval. |

## 6. Next phase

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

## 7. Decision

- [ ] Approve as written.
- [ ] Approve with the changes stated here: <changes>.
