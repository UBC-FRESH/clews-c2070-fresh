# BC/QC Yield-Curve Sufficiency Phase (P4)

Status: P4 technical close-out complete 2026-11-30; PR #38 is queued for
maintainer approval. National portal v4.21 publishes BC **485/485** (301
SANE_PSP, 94 LOCAL, 90 VDYP TSA, 0 tail; 3 verified), while QC remains the live
v4.16 **156/362/156**. The user accepted the **107** no-sane curves as explicit
data limits on 2026-11-30 (90 VDYP TSA/AU + 17 local/donor; not fitted; not
local rotations). P4.3's QC 148/370/156 set was not published; #36 is closed as
deferred to the QC phase. #34, #35, and #37 are closed. P4.6 (#39) is a
post-P4.5 follow-on for the BC yield-curve v3 layer; it does not reopen
P4.0-P4.5 acceptance. See `notes/reports/p4-closeout.md` and
`planning/bc-yield-curve-v3.md`.

Governing surfaces: `ROADMAP.md` (Phase 4 section), this note,
`planning/bc-yield-curve-v3.md`, and the P4 parent/child GitHub issues. Decision
record:
`notes/adr/0010-bc-qc-yield-curve-phase-and-gate.md`.

## 1. Source hierarchy and citations

Read in this order. A lower source may not override a higher one.

1. `AGENTS.md` - data boundary, one-phase/one-parent-issue/one-branch rule,
   one-task/one-child-issue rule, roadmap/changelog/issue/PR synchronization,
   `gh auth status` before work, and the fail-closed rule for any unexpected
   `D` in `git status --porcelain`.
2. `ROADMAP.md` - the plan of record. The P4 section and Issue Tracker Map must
   agree on parent issue, branch, and status.
3. Latest `CHANGE_LOG.md` entry (2026-11-29) - records the prepared v4.17 state:
   BC 26 operational, QC 148 staged, combined 174/624/361, and the explicit
   statement that no portal/WS4/OSeCAN/chain/data-submodule change was made.
4. `planning/phase-3-github-issue-workflow.md` - the working precedent for
   parent/child issue drafts, `gh issue create --body-file`, read-back, and
   issue-number backfill into the roadmap.
5. Workflow pages, present in the sibling `ubc-fresh-dev-workflow` checkout:
   - `docs/agents/session-protocol.rst` (read the governing files, audit GitHub
     read-only, write the plan before edits, verify, update the same change set,
     commit with the task ID, read back comments, report evidence);
   - `docs/agents/bounded-moves.rst` (one verifiable move per report; scope
     expansion is a defect);
   - `docs/agents/oracles-and-evidence.rst` (command output, diff, commit, or
     GitHub read-back is evidence; a prose claim is not; prefer a validator that
     can fail);
   - `docs/reference/phase-closeout.rst` (queue the PR and close-out report, then
     wait for maintainer approval before merge, close, delete, or launch);
   - `docs/reference/approval-gates.rst` (push the active phase branch and edit
     its issues without extra approval; tag/release, publication, merge, close,
     and branch deletion are gated).
6. This note and the P4 issue bodies - task-level detail for P4.0-P4.4.

The workflow pages are not vendored into this repository. The project-specific
exception is recorded in ADR 0010: CLEWS has no canonical seed dashboard or
`scripts/check_workflow.py`, so the phase is verified with the project gates in
section 6 and is never described as "green" under the seed workflow.

## 2. Verified starting state (2026-11-29)

### Portal

- Live static portal is v4.16: BC 19/261/205, QC 156/362/156, total
  175/623/361.
- Local working tree is v4.17 prepared but unpublished. It was preserved by
  commit `1cdf9a7` (`P4.0 preserve prepared v4.17 state ...`) on
  `feature/osecan-zonal-bc-supply` before the P4 branch was created. No tag,
  release, push of the old branch, or portal publication was performed.
- Local BC is 26 operational / 254 review / 205 no-model: 4 verified, 12
  provisional exact, 10 group. The 7 additions over v4.16 are 2 unimodal
  (773, 800) and 5 unused-anchor diagnostic-only (796, 2421, 2672, 2678, 2924).
- Local QC is 148 operational / 370 review / 156 BFEC no-model: 121 GROUP + 27
  PROVISIONAL. It is staged and must not be published in P4.1.
- Combined local: 174 operational / 624 review / 361 no-model.

### Calibration and tests

- In-scope local calibration snapshot is 448/193/255/205 (operational/local/
  donor/review); the earlier 446/194/252/207 snapshot is stale because UIDs 1392
  and 1393 became reachable validated donors.
- One in-scope test failure remains after the header edit: the cache-key
  expectation in the yield-curve export path.
- Two out-of-scope failures remain: OSeCAN and national-doc checks. They are
  documented, not repaired by P4.

### Repository

- Branch `feature/osecan-zonal-bc-supply`, HEAD `32c6705` before preservation,
  24 commits ahead of its remote, dirty with the prepared v4.17 state.
- The preservation commit adds the 24 tracked modifications plus
  `config/bc_local_unimodal.json`, `scripts/analysis/unimodal_fit.py`,
  `scripts/analysis/bc_unimodal.py`, `tests/test_unimodal_fit.py`, and
  `docs/bc_qc_reason_audit.md`. It does not add `data`, downloaded PDFs,
  provenance scratch files, or unrelated planning files.
- No `D` entry was present before or after preservation.

## 3. Real problems and gaps

### 3.1 BC is mostly data-limited, not rescue-limited

- 26 of 485 curves pass the public gate (5.4%); 254 are review and 205 are
  no-model.
- The 205 no-model curves are evidence-bound: 104 have no species/group and 101
  have no same-tile PSP. No tolerance change can create missing evidence.
- The 254 review causes are 114 no-species-cloud, 46 donor-gate, 37 hard-gate
  (was 44 before the v4.17 rescues), 34 heldout, 12 low-R2, 8 in-sample, and 3
  BEC mixing. They sum to 254.
- Only 5 anchor-only plus 2 unimodal curves were recoverable. The remaining 247
  review curves are real model/data limitations, not untouched rescue
  opportunities.
- The 2 verified overrides (771, 1125) are explicit overrides, not unqualified
  exact validation.

### 3.2 QC is staged, group-level, and partly real

- Local v4.17 QC is 148/370/156. The 8-curve flat tolerant-hardwood cell
  (57, 73, 89, 121, 217, 241, 258, 435) is demoted to review with an explicit
  cell-level reason.
- The 370 review breaks down as 179 five-parameter-unacceptable, 21 CMAI-age
  (real, 2.753 at age 10), 88 CMAI-value (real, 0.353-0.368), 19 shape, 55
  heldout, and the 8 flat-cell demotions.
- The unimodal fallback rescued 0 of 179 noisy QC cells.
- 156 curves are BFEC merchantable managed/AAC prior only. BFEC is not total
  volume truth and has no v2 payload.
- All QC operational curves are group-basis; QC has no exact-species
  operational curve and `exact_species_available=false`.

### 3.3 Product and UI semantics

- No group-as-exact display rule is enforced across every surface.
- No BFEC total is shown, and none should be invented; BFEC remains a labelled
  prior.
- No level-high default is permitted.
- The 2 verified overrides need explicit labels; they are not ordinary verified
  curves.
- Demoted BC candidates still leak candidate-grade metadata: 44 before the
  v4.17 rescues, 37 now (22 provisional, 15 group), with
  `payload_available=false`.
- Payload `counts` blocks use different meanings from status `counts`:
  `v2_bc.counts.modelled=311` vs status 280, `v2_bc.counts.no_model=174` vs
  status 205, and `v2_qc.counts.modelled=148` (operational only). These must be
  relabelled or documented, not used for grade accounting.

### 3.4 Workflow and verification

- The prepared v4.17 state was on a dirty feature branch, not a P4 branch, with
  24 unpushed commits and no preservation commit.
- CLEWS has no canonical seed dashboard or `scripts/check_workflow.py`.
- Three tests fail: one in-scope cache-key test after the header edit, and two
  out-of-scope OSeCAN/national-doc tests.
- The old branch will not be rewritten. The P4 branch carries its commits into
  the P4 PR for maintainer review.

## 4. Phase design

One phase, P4, with six tasks. P4.0-P4.5 are the close-out tasks; P4.6 is a
post-close-out follow-on for the BC yield-curve v3 layer. BC comes first because
it is the only province that can freeze without reopening the staged QC state.

### P4.0 Scaffold and reconcile (this task)

Outcome: preserve the prepared state, create the P4 branch and parent/child
issues, write this note and ADR 0010, add the roadmap phase and tracker row, and
push only the P4 branch.

Exclusions: no portal publication, no tag/release, no merge/reset/clean/force
push, no threshold tuning, no model rescue.

### P4.1 BC freeze

Outcome: publish BC 26/254/205 only. QC stays at the live v4.16
156/362/156. Fix the in-scope cache-key test, regenerate the BC contact sheet,
and complete the BC payload/status audit (operational implies payload;
review/no-model implies no operational payload; no blank reasons).

Exclusions: no QC publication, no new model, no threshold change, no WS4,
OSeCAN, chain, or data change.

### P4.2 BC boundary

Outcome: make the 254 review and 205 no-model boundaries explicit in the
product. Optionally display labelled VDYP-prior curves. Clean up payload
metadata (candidate-label leaks and count semantics). No new model.

Exclusions: no rescue of the remaining 247 review curves, no group-as-exact
display, no level-high default, no BFEC total.

### P4.3 QC freeze (deferred to the QC phase)

Status: deferred 2026-11-30; issue #36 closed as `not planned`. QC 148/370/156
was never published, so QC remains the live v4.16 156/362/156. The QC freeze
and its dispositions are deferred to a QC phase.

Outcome if scheduled: publish QC 148/370/156. Record the 8 flat demotions and
the 179/21/88/19/55 dispositions. Keep BFEC as a labelled merchantable prior
with no v2 payload. Enforce group-level-only display.

Exclusions: no new model, no unimodal rescue claim, no exact-species claim, no
BFEC total.

### P4.4 Close-out

Outcome: run the 1,159-row audit, keep in-scope tests green, document the two
out-of-scope failures, confirm no WS4/OSeCAN/chain/data change, and write the
close-out report for maintainer approval.

Exclusions: no merge, tag, release, parent close, or branch deletion before
approval.

### P4.5 Accept the no-sane data limits (2026-11-30)

Outcome: record the user's acceptance of the 107 no-sane curves as explicit
data limits: 90 VDYP TSA/AU (86 TSA + 4 AU) plus 17 local/donor (16 donor + 1
local group), with BEC BAFA 26, BWBS 23, SWB 16, CMA 14, ESSF 9, CWH 8, BG 5,
IDF 4, MS 1, and SBPS 1. They have no V_sane PSP anchor, no further sane
source, keep their labels and limits, are not fitted, and are not local
rotations. Close #36 as deferred to the QC phase; update #32 and PR #38 with
the v4.21 301 SANE + 94 LOCAL + 90 VDYP TSA + 0 tail + 3 verified set, the 1125
correction, the cloud-fit out-of-scope test, and evidence commit `eb9ec5d`.

Exclusions: no model, portal, WS4, OSeCAN, chain, data, tag, or merge change.

### P4.6 BC yield-curve v3 layer (follow-on, delivered for review 2026-12-06)

Status: implemented and verified for review at `5465c27`; issue #39 remains
open. Planning surface `planning/bc-yield-curve-v3.md`; close-out evidence in
`notes/reports/p4-closeout.md`.

Outcome: the final BC RYSC layer is **1,647 keys / 598 curves**, covering
4,240,756 polygons / 47,523,330.7 ha at **100% RYSC+sigmoid / 0 unmatched**.
The 598 curves are 353 v3.10 base + 66 9-TSA + 178 no-source-build + 1 local
H4 tile PINU.CON; all 598 `raw`/`chosen`/`J` arrays are unchanged. Option A
keeps the raw curves exact and applies the stand-level
`clip(VRI net merchantable 12.5 cm / curve net merchantable 12.5 cm at VRI
age, 0, 10)` factor in the WS4/estate only (median 1.545744; 36.5759% of area
above 2; 18.3793% above 3). The separate 9-TSA gap layer resolves 239/262 keys
/ 450,318.6 ha and records 23 keys / 4,824.6 ha as `no_rysc_source`. Of 62
above-raw-max CMAI targets, 6 resolve at a specific stratum and 56 remain
`cmai_target_unreachable` with the target unchanged. The 133 no-stocked keys
(10,477.9 ha) carry `stocked_status=no_stocked_subset` and a null
`stocked_ratio`; factor monitoring covers 101 species-group x BEC cells.

Exclusions: no live BC v4.21, model, data-submodule, or curve-array change;
no merge/tag/close; does not reopen P4.0-P4.5 acceptance.

## 5. Acceptance gate

The phase is acceptable only when all of these hold on the evidence head:

1. Yield-curve export checks pass for the changed province set.
2. The 1,159-row audit reports 0 blank reasons; every operational record has a
   200-point potential/landscape payload; every non-operational record has no
   operational payload.
3. The BC/QC operational contact sheet shows no double peaks, no jumps, no flat
   plateaus, no level-high curves, and no empty payloads.
4. In-scope tests are green; the two out-of-scope OSeCAN/national-doc failures
   are recorded with their exact commands and errors.
5. The official OSeCAN tree hash and the frozen chain v5.1 hashes are unchanged
   from the P4.0 baseline.
6. The 107 no-sane curves are recorded as accepted data limits (2026-11-30),
   with no further sane source and not as local rotations; the 90 VDYP TSA/AU
   and 17 local/donor labels and limits are retained and the curves are not
   fitted.

Record the ADR exception in every close-out: CLEWS has no canonical seed
dashboard, and the phase is never called "green" under the seed. Report the
project gates and their command evidence instead.

P4.6 is a post-close-out follow-on and is not part of the P4.0-P4.5 acceptance
gate.

## 6. Verification plan

Run from the repository root with the project environment:

```bash
.venv/bin/python -m pytest \
  tests/test_ui_yield_curves.py \
  tests/test_ui_yield_curves_qc.py \
  tests/test_ui_yield_curves_v2.py \
  tests/test_ui_curve_quality_gate.py \
  tests/test_ui_v2_status.py \
  tests/test_ui_v2_casebook_snapshot.py \
  tests/test_qc_casebook.py \
  tests/test_local_calibration.py \
  tests/test_unimodal_fit.py -q
```

Additional P4 gates:

- the reason audit over `ui/public/data/yield_curves/v2_status.json`,
  `v2_bc.json`, and `v2_qc.json` with the 1,159-row output;
- the BC and QC contact-sheet render and inspection;
- a before/after hash check for official OSeCAN and frozen chain v5.1;
- `git diff --check` and `git status --porcelain` (no unexpected `D`).

## 7. Branch, merge, and publication deviation

- P4 branches from `feature/osecan-zonal-bc-supply` HEAD `1cdf9a7`, not `main`.
  The old branch was 24 commits ahead of its own remote before preservation and
  is not rewritten, reset, or force-pushed.
- The P4 branch therefore carries the 25 preserved/old-branch commits plus P4.0.
  Relative to `main`, the base commit is 495 commits ahead because the branch
  also carries earlier portal and WS4 history; the P4 PR will show 497 commits
  and must be reviewed as one history. No cherry-pick or rewrite is attempted.
- The closed 2026-07 `Phase 4 (2026-07, closed): Real Diagnostic
  SCANFI+Gauthier Input Materialization` section is retained in `ROADMAP.md` but
  its dated heading is outside the workflow phase grammar, so it cannot collide
  with the P4 tracker row.
- The old branch is not pushed in P4.0 and is not deleted. The P4 branch is
  pushed without force.
- The portal is not published. Publication is an external-visible action that
  requires the P4.1/P4.3 approvals and the phase close-out.
- Maintainer review is required before merge, close, tag, release, or branch
  deletion.

## 8. Non-goals

- No WS4 model, dataset, or case rerun.
- No national expansion or national claim.
- No external data acquisition, DUA, or raw-payload change.
- No threshold tuning and no new model rescue.
- P4.6 is a separate follow-on v3 layer; it is not a P4.0-P4.5 rescue and does
  not reopen the close-out acceptance.
- No change to official OSeCAN, frozen chain v5.1, or the data submodule.
- No portal publication in P4.0.

## 9. Issue map

Parent issue and child issue numbers are backfilled after `gh issue create` and
`gh issue view` read-back. The roadmap tracker row is the authoritative map.

| Task | Issue | Title |
| --- | --- | --- |
| P4.0 | #33 | P4.0: Scaffold and reconcile the BC/QC yield-curve phase |
| P4.1 | #34 | P4.1: Freeze BC at 26/254/205 |
| P4.2 | #35 | P4.2: Make the BC review and no-model boundary explicit |
| P4.3 | #36 | P4.3: Freeze QC at 148/370/156 (deferred 2026-11-30; closed) |
| P4.4 | #37 | P4.4: Close out the phase with the 1,159-row audit |
| P4.5 | - | Accept the 107 no-sane data limits and close the P4 administration |
| P4.6 | #39 | Build and review the BC yield-curve v3 layer |
