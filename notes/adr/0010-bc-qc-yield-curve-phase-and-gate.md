# ADR 0010: BC/QC yield-curve phase and project-specific gate

- Status: accepted
- Date: 2026-11-29
- Phase: P4
- Related: `ROADMAP.md`, `planning/bc-qc-yield-curve-sufficiency.md`,
  `EVIDENCE_LOG.md`, `CHANGE_LOG.md`

## Context

The live static portal is v4.16 (BC 19/261/205, QC 156/362/156). A prepared
v4.17 state (BC 26/254/205, QC 148/370/156 staged) existed only in a dirty
working tree on `feature/osecan-zonal-bc-supply`. The repository has no
canonical seed dashboard or `scripts/check_workflow.py`, and it carries legacy
phases whose identifiers and metadata predate the UBC-FRESH workflow surface.

## Decision

1. Create a P4 phase for BC/QC yield-curve sufficiency with five tasks,
   P4.0-P4.4. Freeze BC first; keep QC staged until P4.3.
2. Use a project-specific yield gate instead of a seed dashboard:
   - yield-curve export checks pass for the changed province set;
   - a 1,159-row audit has 0 blank reasons, operational records have a
     200-point potential/landscape payload, and non-operational records have
     no operational payload;
   - the operational contact sheet has no double peaks, jumps, flat plateaus,
     level-high curves, or empty payloads;
   - in-scope tests are green;
   - official OSeCAN and frozen chain v5.1 hashes are unchanged.
3. Keep two logs with distinct jobs. `CHANGE_LOG.md` is the chronological
   record of repository changes. `EVIDENCE_LOG.md` holds verifiable evidence
   entries (claim, command, exit code, output summary, timestamp) under
   `docs/agent-integrity-protocol.md`. A change that supports a gate or claim
   updates both in the same change set; neither substitutes for the other.
4. Branch P4 from `feature/osecan-zonal-bc-supply` HEAD `1cdf9a7`, not `main`.
   The base branch had 24 commits not yet on its own remote; those are not
   rewritten, reset, or force-pushed. Relative to `main`, the base is 495
   commits ahead because it also carries earlier portal and WS4 history. The
   P4 branch and its pull request carry that whole history plus P4.0 (497
   commits at scaffold), and the maintainer reviews the combined history.
5. Record a no-green-dashboard exception. This project may not report the
   phase as "green" under the seed workflow and may not claim a canonical
   dashboard result. It reports the project gate commands and their actual
   output, and cites this ADR in the close-out.

## Consequences

- BC can freeze without publishing the staged QC demotions.
- The 24 prepared commits become reviewable through the P4 PR rather than being
  hidden or rewritten.
- Phase status is `active` only after the parent issue and branch exist; the
  roadmap Issue Tracker Map and the phase section must agree.
- `EVIDENCE_LOG.md` and `CHANGE_LOG.md` both grow when gate evidence is
  recorded, so a reader can separate what changed from what was verified.

## Amendment 2026-11-29 (P4.2): scientific support and the BC display contract

BC default status is decided by scientific support, not by a threshold score.
The level display contract for non-verified BC curves requires both a local
median absolute log ratio `<= 0.15` and presence inside the local IQR in
`>= 0.60` of evaluable bins. The four VERIFIED curves (771, 1117, 1125, 2424)
remain explicit benchmark exceptions and are not demoted by this contract.
Evidence diagnostics added with the contract are a mature decade-increment
step (second difference, start age 80, `> 0.15 x V100`) and a top plateau
(within 2% of peak for `>= 40` years with peak before age 150). These are
reported as evidence, not as acceptance language. Curves that fail the
scientific-support review are review/data-gap entries, not modelled zeros.
The first application reduced BC to 11 operational / 269 review / 205
no-model and published `national-portal-v4.20`; QC stayed v4.16 156/362/156.
No model was refitted and no curve was newly rescued.
