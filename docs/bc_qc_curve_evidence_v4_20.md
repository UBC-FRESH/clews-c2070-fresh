# BC curve evidence and published set (v4.20)

> **Superseded 2026-11-30 by the v4.21 sane fix.** This note is retained as
> historical evidence for the v4.20 37-TSA rematch. The live BC 485 set is now
> the v4.21 sane-fixed set documented in
> [bc_qc_curve_evidence_v4_21.md](bc_qc_curve_evidence_v4_21.md): 301 SANE_PSP
> / 94 LOCAL / 90 VDYP_TSA / 0 tail, with 3 verified benchmarks (771/1117/2424)
> and 1125 corrected to SANE_PSP. QC remains v4.16 156/362/156.

This note describes the BC v2 curve set published in
`ui_publications/national-portal-v4.20`. It separates local stand evidence from
curves that are TSA/AU VDYP priors or asymptotic tail limits. Publication does
not turn a prior curve into a local rotation.

## Headline

BC is **485/485 curves**, all published:

| Group | Curves | Local evidence? |
|---|---:|---|
| VERIFIED benchmarks | 4 | yes |
| LOCAL_EXACT | 42 | yes |
| LOCAL_GROUP | 113 | yes |
| DONOR | 70 | local/donor |
| VDYP_TSA | 227 | no — TSA VDYP composite |
| VDYP_TSA_AU | 24 | no — TSA VDYP AU/stratum |
| TAIL_LIMIT | 5 | no — tail/asymptote limit |
| **Total** | **485** | |

The 225 local/donor curves are 42 exact + 113 group + 70 donor. The 251
TSA/AU VDYP curves are 227 TSA + 24 AU. There are 5 tail curves and 4 verified
benchmarks. No BC curve is in review and no BC curve lacks a model:
**0 review / 0 no-model**. QC stays the live v4.16 **156 / 362 / 156**; no QC
grade changed.

Source: `tmp/bc_all/vdyp_tsa37/v2_bc_485_tsa37.json`. The rematch audited
**37/37** TSA instances with **0 missing**, validated **162** prior composites
(85 matched, 77 updated), resolved all **8 immediate gaps** (774, 782, 773, 779,
1113, 1119, 1367, 1793), and inspected **25 sheets**.

## What counts as local evidence

The **225 local/donor** curves and the **4 verified** curves are the local
evidence. The VERIFIED benchmarks are 771, 1117, 1125, and 2424. Exact and
group curves are local fits to observed PSP; donor curves use a donor
population. The exact and group curves are local rotations; donor curves are
local/donor evidence.

The **251 TSA/AU VDYP** curves and the **5 tail** curves are **not local
rotations**. The 251 curves are direct TSA VDYP composite or AU/stratum curves
with no local PSP fit. The 5 tail curves are asymptotic tail limits and make no
rotation claim. They are published as labelled prior/limit curves, not as local
evidence.

## VDYP TSA/AU coverage

- 37/37 TSA instances were found and audited; 0 are missing; 1,187 AU curves
  were loaded.
- 28 TSAs supply the 485 curves; all 28 are in the 37-instance set.
- 251 curves use TSA VDYP: 227 whole-TSA composites and 24 AU/stratum curves.
- Match specificity: 140 exact BEC+species, 148 BEC+group, 137 BEC composite,
  25 relaxed species, 27 relaxed group, and 8 whole-TSA composite.
- 162 previous TSA/prior composites were validated: 85 matched within 0.5% and
  77 were updated (76 province-level fallbacks plus one corrected
  species-group token). All 162 now use a TSA curve; none is "no VDYP".
- The 24 old RAW_PRIOR and ROTATION_PRIOR curves were all replaced by a TSA
  VDYP curve; 0 are missing.

### Immediate gaps resolved

| UID | TSA | Old prior V100 | TSA curve V100 | Change |
|---|---|---:|---:|---:|
| 773 | 2 | 358.9 | 286.8 | -20.1% |
| 774 | 2 | 334.8 | 286.8 | -14.3% |
| 779 | 5 | 371.9 | 252.4 | -32.1% |
| 782 | 5 | 369.6 | 247.5 | -33.0% |
| 1113 | 30 | 682.9 | 463.7 | -32.1% |
| 1119 | 22 | 352.9 | 246.1 | -30.3% |
| 1367 | 39 | 224.8 | 460.8 | +105.0% |
| 1793 | 17 | 147.7 | 176.8 | +19.7% |

1367 (TSA 39 CWH pine) has no pine AU in TSA 39, so it uses the TSA 39 CWH
composite and is labelled `VDYP_TSA`; the others use a single `VDYP_TSA_AU`
stratum. These are TSA priors, not local rotations.

## 778

778 is one curve, kept once as `LOCAL_GROUP`: V100 376.5 m³/ha, peak 470.6
m³/ha at age 200, and CMAI 4.45 m³/ha/yr at age 47. The old casebook prior with
V100 433, peak 599, and peak age 71 is rejected: it is 18% above the local
group V100 365.4 and is not used. 778 is not duplicated and does not create a
second curve.

## Tail limits

Five curves (781, 1145, 2020, 2401, 2451) are `TAIL_LIMIT`. They use local
observations but stop at an observed-age/asymptote limit; they are not
rotation-age claims and are not part of the local-rotation evidence.

## QC boundary (unchanged)

QC remains the live v4.16 **156 operational / 362 review / 156 BFEC no-model**.
The 362 review are 179 five-parameter unacceptable + 55 held-out bias + 128
hard-shape/level demotions. The 156 BFEC records are a merchantable prior only,
not total-volume truth; 3083-3087 carry no BEC/dom_bio and none was invented.
No QC grade changed.

## Publication and audit

`ui_publications/national-portal-v4.20` carries the 485-curve BC set and the
frozen v4.16 QC set. The bundle audit covers **1,159 rows** with **0 blank
reasons, 0 blank evidence fields, and 0 blank limit fields**. BC has **485/485**
200-point payloads, QC has **156/156**, and the publication has **122/122**
payload files. The targeted suite is **65 tests passing**; `node --check
ui/app.js` and `ruff` pass. Live `http://127.0.0.1:8131/` returns HTTP 200, the
header reads `BC 485 curves: 4 verified · 225 local/donor · 251 VDYP TSA · 5
tail · QC 156/362/156`, the selector has 485 options, there are zero console
errors, and the QA screenshots are under `ui/qa/bc485-v420-*.png`.

No tag, release, or merge is made. No WS4, OSeCAN, chain, or data-submodule
change is made. The 251 TSA/AU VDYP curves and 5 tail curves are not local
rotations, and this note makes no such claim.
