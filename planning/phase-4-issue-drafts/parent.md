# P4: BC/QC Yield-Curve Sufficiency

Phase identifier: P4
Status: active
Branch: `feature/p4-bc-qc-yield-curve`
Roadmap: `ROADMAP.md`, section "Phase 4: BC/QC Yield-Curve Sufficiency"
Pull request: not opened yet

Goal:

Freeze and explain the BC and QC yield-curve surfaces from the prepared v4.17
state, BC first, without publishing the staged QC demotions early and without
changing WS4, OSeCAN, chain v5.1, the data submodule, or any model.

Scope:

- P4.0 preserve the prepared v4.17 state and scaffold the phase.
- P4.1 publish BC at 26 operational / 254 review / 205 no-model; QC stays at
  the live v4.16 156/362/156.
- P4.2 make the BC review and no-model boundary explicit and clean up payload
  metadata.
- P4.3 publish QC at 148/370/156 only after the BC freeze, with the 8 flat
  demotions and the 179/21/88/19/55 dispositions recorded.
- P4.4 run the 1,159-row audit and close out for maintainer approval.

Out of scope:

- No WS4, national, or external-data work.
- No threshold tuning or new model rescue.
- No change to official OSeCAN, frozen chain v5.1, or the data submodule.
- No merge, tag, release, parent close, or branch deletion before approval.

Architecture notes:

The live portal is v4.16. The prepared v4.17 state was preserved in commit
`1cdf9a7` on `feature/osecan-zonal-bc-supply` before the P4 branch was created.
The P4 branch therefore carries 24 prepared commits plus P4.0; it is not
rewritten. CLEWS has no canonical seed dashboard, so the phase uses the
project-specific yield gate in ADR 0010 and is never called "green" under the
seed.

Child task checklist:
- [ ] #33 P4.0: Scaffold and reconcile the BC/QC yield-curve phase
- [ ] #34 P4.1: Freeze BC at 26/254/205
- [ ] #35 P4.2: Make the BC review and no-model boundary explicit
- [ ] #36 P4.3: Freeze QC at 148/370/156
- [ ] #37 P4.4: Close out with the 1,159-row audit

Acceptance criteria:

- BC ships 26/254/205 with no QC publication; QC ships 148/370/156 only in
  P4.3.
- The 1,159-row audit has 0 blank reasons; operational records have a 200-point
  potential/landscape payload; non-operational records have no operational
  payload.
- The operational contact sheets show no double peaks, jumps, flat plateaus,
  level-high curves, or empty payloads.
- In-scope tests are green; the two out-of-scope OSeCAN/national-doc failures
  are documented.
- Official OSeCAN and frozen chain v5.1 hashes are unchanged.

Verification:

- Run the P4 in-scope pytest set from `ROADMAP.md`.
- Run the 1,159-row reason/payload audit and inspect the BC/QC contact sheets.
- Re-check official OSeCAN and frozen chain v5.1 hashes.
- `git diff --check`; `git status --porcelain` with no unexpected `D`.

Closeout requirements:

- Every child issue is closed or explicitly deferred.
- `ROADMAP.md`, `CHANGE_LOG.md`, and `EVIDENCE_LOG.md` are current.
- The close-out report is approved before merge, close, tag, release, or branch
  deletion.
