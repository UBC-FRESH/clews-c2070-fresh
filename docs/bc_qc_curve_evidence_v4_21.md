# BC curve evidence and published set (v4.21)

This note describes the live BC v2 curve set published in
`ui_publications/national-portal-v4.21`. It supersedes the v4.20 37-TSA note:
the v4.20 audit checked payloads and evidence labels but did not compare the v2
curves with the observed V_sane PSP cross-section. The v4.21 sane fix performs
that comparison and replaces the curves that did not track their observed PSP
anchor. Publication does not turn a prior curve into a local rotation.

## Headline

BC is **485/485 curves**, all published and operational:

| Group | Curves | Local evidence? |
|---|---:|---|
| SANE_PSP | 301 | V_sane PSP anchor match |
| LOCAL | 94 | local PSP fit or documented local-exact exception |
| VDYP_TSA | 90 | no V_sane anchor; TSA/AU VDYP prior |
| TAIL | 0 | none fabricated |
| **Total** | **485** | |

The 301 `SANE_PSP` curves are the observed V_sane PSP cross-section. The 94
`LOCAL` curves are 77 local/donor/verified curves that pass the sane check plus
17 prior curves that have no sane anchor. Three verified benchmarks remain
verified in provenance: **771, 1117, 2424** pass the sane check and are carried
under `LOCAL`. **1125** failed the shape check (median |log| 0.21, shape 0.26,
V100 ratio 1.22) and was corrected from verified to `SANE_PSP`.

**778 is one curve**, kept exactly once as `LOCAL`. It passes the sane check
(median |log| 0.18, shape 0.18, V100 ratio 0.85); the old casebook prior is not
duplicated.

There are **0 review** and **0 no-model** BC curves. QC stays the live v4.16
**156 operational / 362 review / 156 BFEC no-model**; no QC grade changed.

## Sane comparison and replacements

V_sane anchors: **71**. Mapped BC curve UIDs: **378 / 485**. Unmapped UIDs:
**107**. An anchor is used only when its PSP group matches the curve's species
group (exact group first, then the conifer/deciduous lifeform fallback). A
tile-level match alone is not used.

The sane check is median |log| <= 0.20, shape |log| <= 0.20, and
|V100 ratio - 1| <= 0.25. It is a tracking check, not a production acceptance
test.

| Decision | Curves |
|---|---:|
| kept donor sane match | 21 |
| kept local exact, local fit better | 8 |
| kept local exact sane match | 16 |
| kept local group sane match | 29 |
| kept verified sane match | 3 |
| replaced donor with sane | 33 |
| replaced local exact with sane | 18 |
| replaced local group with sane | 83 |
| replaced tail with sane | 5 |
| replaced VDYP with sane | 161 |
| replaced verified with sane | 1 |
| **SANE_PSP replacements** | **301** |

The five old tail UIDs (781, 1145, 2020, 2401, 2451) all have sane anchors and
were replaced with `SANE_PSP`. No TAIL curve was fabricated; the TAIL label
remains in the vocabulary and has count **0**.

### Before and after on the 378 mapped curves

| Measure | v2 before | v4.21 after |
|---|---:|---:|
| median \|log(v2/sane)\| | 0.494 | 0.000 |
| 90th percentile \|log\| | 1.249 | 0.112 |
| within ±20% (median \|log\| and V100) | 72/378 (19%) | 368/378 (97%) |
| within ±35% (median \|log\| and V100) | 136/378 (36%) | 374/378 (99%) |
| within ±20% by median \|log\| only | 79/378 | 371/378 |
| within ±35% by median \|log\| only | 140/378 | 375/378 |
| V100 within ±20% | 116/378 | 370/378 |
| V100 within ±35% | 194/378 | 374/378 |

The 10 mapped curves outside the ±20% median-and-V100 band are the eight
documented local exact exceptions plus two local curves kept under the ±25%
sane tracking check. All other mapped curves are either exactly the sane anchor
or a local curve that passes the check.

### After table by source tier

| Source tier | n mapped | median \|log\| before | median \|log\| after | V100 ±20% before | V100 ±20% after | V100 ±35% before | V100 ±35% after |
|---|---:|---:|---:|---:|---:|---:|---:|
| VDYP_TSA | 141 | 0.925 | 0.000 | 4/141 | 141/141 | 12/141 | 141/141 |
| VDYP_TSA_AU | 20 | 0.609 | 0.000 | 0/20 | 20/20 | 8/20 | 20/20 |
| TAIL_LIMIT | 5 | 0.247 | 0.000 | 3/5 | 5/5 | 4/5 | 5/5 |
| VERIFIED_BENCHMARK | 4 | 0.120 | 0.073 | 3/4 | 4/4 | 4/4 | 4/4 |
| LOCAL_EXACT | 42 | 0.247 | 0.091 | 24/42 | 35/42 | 35/42 | 38/42 |
| LOCAL_GROUP | 112 | 0.366 | 0.000 | 51/112 | 111/112 | 87/112 | 112/112 |
| DONOR | 54 | 0.266 | 0.000 | 31/54 | 54/54 | 44/54 | 54/54 |

### Eight local exact exceptions

These eight local exact curves diverge from the domain-level sane anchor but
have a local PSP fit error at least 2x better on the same population, with at
least six 5-year bins and 20 observations. They are labelled `LOCAL`, not
`SANE_PSP`.

| UID | Anchor | median \|log\| | V100 ratio | Local fit error | Sane fit error | Gain |
|---:|---|---:|---:|---:|---:|---:|
| 1026 | BC\|zone_lifeform\|CWH\|conifer\|total | 0.573 | 0.55 | 0.096 | 0.534 | 5.54x |
| 1418 | BC\|zone_lifeform\|IDF\|conifer\|total | 0.504 | 0.55 | 0.135 | 0.550 | 4.09x |
| 1416 | BC\|zone_group\|IDF\|pine\|total | 0.299 | 0.70 | 0.126 | 0.456 | 3.63x |
| 775 | BC\|zone_lifeform\|ICH\|conifer\|total | 0.487 | 0.55 | 0.196 | 0.613 | 3.13x |
| 1260 | BC\|zone_lifeform\|CWH\|conifer\|total | 0.214 | 0.97 | 0.083 | 0.234 | 2.83x |
| 2617 | BC\|zone_group\|ICH\|pine\|total | 0.156 | 1.29 | 0.042 | 0.104 | 2.48x |
| 1424 | BC\|zone_group\|IDF\|pine\|total | 0.308 | 1.55 | 0.197 | 0.446 | 2.26x |
| 1369 | BC\|zone_lifeform\|CWH\|conifer\|total | 0.247 | 0.92 | 0.147 | 0.317 | 2.16x |

## Remaining no-sane priors (accepted data limits, 2026-11-30)

**107 UIDs** have no V_sane anchor and keep their labelled prior. By source
tier: **86 VDYP_TSA, 4 VDYP_TSA_AU, 16 DONOR, 1 LOCAL_GROUP**. Labels after
keeping the prior: **90 VDYP_TSA** and **17 LOCAL** (16 donor + 1 local group).

On **2026-11-30** the user accepted all **107** no-sane curves as explicit data
limits: **90 VDYP TSA/AU** (86 TSA + 4 AU) plus **17 local/donor** (16 donor +
1 local group). They keep their labels and limits; they are not fitted.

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
local rotation**. The 90 VDYP TSA/AU curves are TSA/AU VDYP priors. The 17
local/donor curves are the 16 donor + 1 local-group priors with no V_sane PSP
anchor. They are published as labelled prior curves, are not fitted, and make
no rotation or production-yield claim. There is **no tail** curve in the v4.21
set.

## QC boundary (unchanged)

QC remains the live v4.16 **156 operational / 362 review / 156 BFEC no-model**.
The 362 review are 179 five-parameter unacceptable + 55 held-out bias + 128
hard-shape/level demotions. The 156 BFEC records are a merchantable prior only,
not total-volume truth; 3083-3087 carry no BEC/dom_bio and none was invented.
No QC grade changed.

## Publication, audit, tests, and live surface

- Source: `tmp/bc_all/sane_fix/v2_bc_485_sane.json` (485 curves, 200 points,
  25 inspection sheets).
- Publication: `ui_publications/national-portal-v4.21` (release `v4.21`, label
  `National portal v4.21 BC 485 sane-fixed`).
- Bundle audit: **1,159 rows**, **0 blank reasons**, **0 blank reason codes**,
  **0 blank BC evidence**, **0 blank BC limit fields**; BC **485/485** and QC
  **156/156** operational payloads; 0 non-operational payloads; 1,159/1,159 raw
  arrays at 200 points.
- Independent bundle verification: 485 published curves equal the source;
  301/301 `SANE_PSP` curves equal their V_sane anchors at 4 decimals; all 107
  no-sane priors are unchanged.
- Targeted yield/UI tests: **80 passed** (yield-curve, quality-gate, v2 status,
  v2 casebook snapshot, and BC casebook). The pre-existing
  `test_ui_cloud_fit_flags` staleness failure remains out of scope: 1 failed /
  5 passed, caused by the stale `cloud_fit_bc.json` diagnostic source, not by
  the v4.21 curves. The full suite is not claimed green.
- Live `http://127.0.0.1:8131/` returns HTTP 200. The release chip reads
  `v4.21 · ui-national-portal-v4.21`; the header reads
  `BC 485 curves: 301 SANE PSP · 94 LOCAL · 90 VDYP TSA · 3 verified · QC
  156/362/156 (v4.16 frozen); 0 review/no-model`. The selector has **485
  options**, there are **0 console errors** and **0 failed responses**, and the
  QA screenshot is `ui/qa/bc485-v421-default-inspector.png`.

No tag, release, merge, WS4, OSeCAN, chain, or data-submodule change is made.
The 90 VDYP TSA and 17 no-sane local/donor curves are data limits, not local
rotations; this note makes no rotation or production-yield claim.
