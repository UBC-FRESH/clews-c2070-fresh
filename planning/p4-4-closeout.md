# P4.4 close-out: 1,159-row audit and phase evidence

Status: ✅ Verified. Technical close-out complete; maintainer approval pending.

- Task: P4.4, parent phase #32, branch `feature/p4-bc-qc-yield-curve`.
- Evidence head: `14f9936` (`P4.4 correct local-calibration note range`).
- Portal/evidence commit: `8d956a2` (`P4.4 publish 37-TSA BC 485 rematch and v4.20 evidence`).
- Date: 2026-11-30.
- Pull request: #38, `feature/p4-bc-qc-yield-curve` into `main` (queued; not merged).

## Published result

- BC: **485/485 curves**, all operational.
  - 4 VERIFIED: 771, 1117, 1125, 2424.
  - 225 local/donor: 42 LOCAL_EXACT + 113 LOCAL_GROUP + 70 DONOR.
  - 251 VDYP TSA/AU: 227 VDYP_TSA + 24 VDYP_TSA_AU.
  - 5 TAIL_LIMIT.
  - 0 BC review; 0 BC no-model.
- QC: unchanged live v4.16 **156 operational / 362 review / 156 BFEC no-model**.
- Combined totals: **641 operational / 362 review / 156 no-model** across 1,159 curves.
- The staged P4.3 QC set 148/370/156 is **not published**.

The P4.4 issue-body baseline of 174 operational / 985 non-operational is
superseded by the 37-TSA rematch. The final published evidence is 641
operational (485 BC + 156 QC), 362 review, and 156 no-model.

## Evidence commands and results

### 1,159-row audit

```bash
.venv/bin/python scripts/audit_yield_curve_bundle.py \
  --bundle ui_publications/national-portal-v4.20
```

Result: **PASS** (exit 0).

- rows: **1,159**
- blank reasons: **0**
- blank reason codes: **0**
- blank BC evidence: **0**
- blank BC limits: **0**
- BC operational/payload: **485/485**
- QC operational/payload: **156/156**
- non-operational payloads: **0**
- raw arrays at 200 points: **1,159/1,159**
- publication payload files: **122/122**
- BC casebook gate: **485 passed / 0 demoted**
- BC source: `tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.json`
- BC source sheets: **25**

### Targeted and calibration tests

```bash
.venv/bin/python -m pytest \
  tests/test_ui_yield_curves.py \
  tests/test_ui_yield_curves_qc.py \
  tests/test_ui_yield_curves_v2.py \
  tests/test_ui_curve_quality_gate.py \
  tests/test_ui_v2_status.py \
  tests/test_ui_v2_casebook_snapshot.py -q
```

Result: **65 passed** (exit 0).

```bash
.venv/bin/python -m pytest tests/test_local_calibration.py -q
```

Result: **12 passed** (exit 0). The committed-bundle recalculation is **450
operational = 199 local + 251 donor, 203 review, 506 no-model**. The eight
affected BC UIDs are 1143, 1149, 2397, 2402, 2673, 2676 (operational; the first
four newly local-level, 2397/2402 donor -> local_level) and 1437, 2103
(demoted to review: `strict_comparison_gate`, `psp_pep_comparison`). This is
the pre-casebook calibration recompute; the published v4.20 status remains BC
485/485 operational.

### JavaScript and live portal

```bash
node --check ui/app.js
```

Result: exit 0.

Live `http://127.0.0.1:8131/` (Chromium headless):

- HTTP **200**.
- Release chip: `v4.20 · ui-national-portal-v4.20`.
- Header: `BC 485 curves: 4 verified · 225 local/donor · 251 VDYP TSA · 5 tail · QC 156/362/156 (v4.16 frozen); 0 review/no-model`.
- Casebook panel: `485 operational · 4 verified · 225 local/donor · 251 VDYP TSA · 5 tail`.
- Selector: **485 options**, default filter `operational`, province `BC`.
- Console errors: **0**; failed responses: **0**.
- Screenshot: `/tmp/opencode/p44_live_8131.png` (session artifact, not committed).

### 37-TSA rematch and evidence document

`docs/bc_qc_curve_evidence_v4_20.md` and
`ui_publications/national-portal-v4.20/public/data/yield_curves/v2_bc_485.json`
record:

- **37/37** TSA instances audited; **0 missing**.
- **162** prior composites validated (85 matched, 77 updated).
- **8 immediate gaps resolved**: 774, 782, 773, 779, 1113, 1119, 1367, 1793.
- **25 sheets inspected**.
- 1,187 AU curves loaded; 28 TSAs supply the 485 curves.
- 778 is kept once as `LOCAL_GROUP`; the old 433/599/71 prior is rejected.

## Scope and no-change checks

- Commits: `8d956a2` (portal/evidence) and `14f9936` (local-calibration note
  correction). HEAD and `origin/feature/p4-bc-qc-yield-curve` are both
  `14f9936380ddb6c86f6578916e6b9fb651785bbf`.
- No tag, release, merge, parent close, or branch deletion.
- No model, threshold, portal, WS4, national, or external-data change.
- Official OSeCAN tree: **146 files**, SHA-256
  `80caa91c3e91c89006b8d5e3ad78232eade70a298a83657510fffa26924bc64a`,
  matching the expected constant.
- Frozen chain v5.1 tag: `national-facility-chain-v5.1` -> commit
  `546a3d584ceb1334fc82717bb886930f18ba33d8`; six v5.1 manifests verify
  **68/68** entries, 0 missing, 0 mismatches.
- Data submodule: HEAD `9c4c1e40cde2a4040ca88bccf903e34fad0ae8ef`; no tracked
  modification and no committed pointer change. Only a pre-existing untracked
  derived directory is present locally.
- No unexpected `D` in `git status --porcelain`; `git diff --check` exits 0.

## Out-of-scope legacy tests

- `tests/test_harvest_residue_component_breakdown_v1.py::test_outputs_fields_manifest_and_labels`
  still fails on the pre-existing national-doc hash (`docs/model-card-national-facility-chain.md`,
  expected `bbfcf07d…`, actual `1ef9d5c8…`). Not repaired by P4.
- The second P4.0 baseline failure (OSeCAN) did not reproduce: 97
  OSeCAN-named tests passed and 8 `tests/test_ui_osecan_model_setup.py` tests
  skipped because the local C2070 checkout is unavailable. No OSeCAN file or
  test was edited. Both legacy items remain documented as out-of-scope; neither
  is a P4 regression.

## Disposition

- P4.4: close as complete with this evidence.
- P4.1 (#34) and P4.2 (#35): close as complete with their task evidence.
- P4.3 (#36): remains **deferred/open**. Its stated deliverable, publishing QC
  148/370/156, was not performed; QC remains v4.16 156/362/156. Closing it
  would claim an unperformed publication, so it is left open for the
  maintainer to close as superseded or to schedule as a future QC task.
- Parent #32: remains open for maintainer approval. No merge/tag/release.
