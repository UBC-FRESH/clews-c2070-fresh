# BC v3.3 targeted test: replacing the raw 2/24 CMAI with per-stand-type targets

**Scope.** 191 targeted UIDs from the 485-row BC set, selected to cover the raw
young-CMAI defect, the 60 v3.1 Candidate-A failures, the 8 hard cases, and the
largest donor composite-CMAI gaps. Outputs are only under
`tmp/bc_all/v3/v33_test/`. The v3/v3.1/v3.2, portal, data, WS4, OSeCAN and
model trees were not written. Inputs were hashed before and after the run.

**Runtime.** 84.9 s total for the build (evidence
load, 191 fits, plots). `py_compile`: pass; `ruff`: pass.

**Commands.**

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v33_test/10_test.py
.venv/bin/ruff check tmp/bc_all/v3/v33_test/lib_v33.py tmp/bc_all/v3/v33_test/10_test.py
.venv/bin/python -m py_compile tmp/bc_all/v3/v33_test/lib_v33.py tmp/bc_all/v3/v33_test/10_test.py
.venv/bin/python tmp/bc_all/v3/v33_test/20_report.py
.venv/bin/python tmp/bc_all/v3/v33_test/40_verify.py
```

## Verdict at a glance

- **Raw defect: worse than the shorthand.** The all-age MAI peak is age **2 for
  178/485** curves (age 1: 76, age 3: 32; 286/485 at <=5 y). The 20+ CMAI is the
  **20-year floor for 388/485** curves and **24 for 41/485**; 484/485 are in 20-30 y and the remaining one is 33 y. The "2/24" label is the early-MAI artifact plus
  the largest non-floor young-CMAI cluster; the floor cluster at 20 y is larger.
- **v3.2 retained the defect exactly.** **248/485 (51.1%)** v3.2 curves are
  identical to the raw curve at 1e-12: 208 `v31_observed_donor`, 32
  `v31_observed_cmai_gap`, 8 `observed_raw`. All 248 have raw CMAI 19-29 y;
  **89** have the raw all-age peak at age 2, **11** have CMAI 24, and **209**
  have CMAI 20.
- **v3.3 hard gate: 191/191.** Every v3.3 curve reaches its per-stand-type
  target exactly (max CMAI gap 0 y), has the target as its all-age MAI peak, has
  `V200/V100 <= 1.5`, and declines after the CMAI. The target is never raw: the
  target range is 61-160 y.
- **v3.3 plausible-shape gate: 152/191.** The remaining 39
  pass the hard CMAI/V200/decline gate only by suppressing the mature level or
  shape beyond the plausibility bar; they are the explicit data limit. The 8 hard
  cases are all plausible.
- **No positive late lift at T.** By construction, `v(T)/(s*observed(T)) = 1.0`
  for every row (max deviation 0). The CMAI is moved by the pre-target age warp,
  not by a late surge. The 39 shape-limited rows are the ones where that choice
  is expensive, not rows where a late lift was used.
- **Comparators on the same target:** strict pass raw **0/191**, v3.1
  **31/191**, v3.2
  **43/191**, v3.3 **191/191**;
  plausible pass raw **0**, v3.1 **18**,
  v3.2 **10**, v3.3 **152**.

## 1. Raw CMAI and the v3.2 retention

### 1.1 Raw RSYC CMAI distribution (all 485)

| metric | age: count |
|---|---|
| all-age MAI peak | 1: 76; 2: 178; 3: 32; 4: 0; 5: 0; 7: 33; 12: 26; 20: 0; 24: 41; 25: 17; 27: 20; 33: 1 |
| 20+ CMAI | 20: 388; 23: 9; 24: 41; 25: 17; 26: 7; 27: 20; 28: 2; 33: 1 |
| summary | all-age peak <=5: 286; all-age peak 20-30: 96; 20+ CMAI <=5: 0; 20+ CMAI 20-30: 484 |

The 20+ definition cannot produce age 2: the minimum is the 20-year lower bound.
The exact counts resolve the shorthand: **2 dominates the all-age metric (178),
20 dominates the 20+ metric (388), and 24 is the largest non-floor 20+ value
(41)**. The user's "2 and 24 dominate" is therefore half right for the all-age
metric and understates the 20-floor in the 20+ metric.

| statistic | value |
|---|---|
| all-age MAI peak at age 2 | 178 / 485 |
| all-age MAI peak at age 1 / 3 | 76 / 32 |
| all-age MAI peak <=5 | 286 / 485 |
| 20+ CMAI at age 20 | 388 / 485 |
| 20+ CMAI at age 24 | 41 / 485 |
| 20+ CMAI 20-30 | 484 / 485 |
| raw V200/V100 > 1.5 | 0 / 485 (max 1.150) |

The raw curve has no late-tail problem: its V200/V100 is at or below 1.15. The
defect is the early volume/MAI shape, which pins the 20+ CMAI to 20-24 y.

### 1.2 v3.2 retained the raw curve

| v3.2 source | n | exact raw CMAI | identical raw curve | all-age peak 2 | all-age peak 1-7 | CMAI 20 | CMAI 24 | CMAI 19-29 |
|---|---|---|---|---|---|---|---|---|
| observed_raw | 8 | 8 | 8 | 0 | 5 | 5 | 0 | 8 |
| v31_observed_cmai_gap | 32 | 32 | 32 | 4 | 9 | 16 | 3 | 32 |
| v31_observed_donor | 208 | 208 | 208 | 85 | 166 | 188 | 8 | 208 |
| v31_si | 90 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v31_si_pool | 33 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v3_current | 114 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| TOTAL | 485 | 248 | 248 | 89 | 180 | 209 | 11 | 248 |

All 248 retained curves are identical to raw, all are in the 19-29 y band,
the raw all-age peak of 2 survives in 89 of them, and 180/248 have an all-age
peak in 1-7 y (within +/-5 y of 2). This is the baseline v3.3 must
eliminate.

## 2. Targets: no raw target

- **same_stratum / same_zone_pool (90 subset rows):** selected-SI VDYP CMAI,
  exactly the v3.1 target.
- **donor_composite / species_absent (101 subset rows):** species x BEC median
  of the 1,187-curve VDYP catalogue. If the species x BEC cell has fewer than
  three curves, the species-group x BEC median is used. If the group x BEC cell
  also has fewer than three curves, or the BEC is absent from the catalogue,
  the province species-group median is used. The
  prior and its `n` are in `metrics.csv`. For `selected_si_vdyp`, the `n` is the
number of VDYP AUs in the selected SI pool, not a catalogue cell.

| group | n | target median | target min | target max | prior mix |
|---|---|---|---|---|---|
| same_stratum | 57 | 128.0 | 61 | 155 | selected_si_vdyp:57 |
| same_zone_pool | 33 | 114.0 | 93 | 135 | selected_si_vdyp:33 |
| donor_composite | 62 | 112.0 | 68 | 160 | group_province:38, group_bec:17, species_bec:7 |
| species_absent | 39 | 115.0 | 72 | 144 | group_bec:38, species_bec:1 |

The species mapping uses the VDYP leading-species vocabulary, not the PSP code
vocabulary: balsam fir (ABIE.BAL) maps to BA/B, so balsam poplar (BL) and
hemlock (H/HM) are not mixed into the fir target.

The target prior mix in the subset is selected_si_vdyp 90, group_bec 55, group_province 38, species_bec 8. The target range is 61-160 y;
no raw CMAI of 2, 20 or 24 is used as a target. The weak cells are labelled
`group_bec` or `group_province`; they are a data-specificity limit, not a raw
fallback.

## 3. Curve and gates

The curve is a level-scaled, warped observed shape:

`v(a) = s * obs(a) * F_pre(a) * exp(-d * psi(a))`

This is the allowed `s * shape(w(a))` form with the observed PSP/SANE/VRI
shape as `shape`; the raw curve is never the base or a fallback.

- `obs(a)` is the v3 observed PSP/SANE/VRI relative mature/late shape,
  re-anchored to raw at the top of the mature window (not the raw curve). SANE
  is a modeled cross-section, not a plot observation; PSP is whole-stem 7.5 cm+
  and VRI is 12.5 cm net, so PSP can supply an absolute level while VRI supplies
  shape only.
- `F_pre` is a monotone pre-target age warp: either `exp(-c*(1-(a/T)^q))` or a
  smooth step from `k` below `T-w` to 1 at `T`. `c` or `k` is solved by bisection
  so the target `T` is the true all-age MAI maximum, not merely the 20+ argmax.
- `d` is a late decay, solved only when needed to make `V200/V100 <= 1.5` and
  `V200 < V(T)`. It is a suppression, never a lift.
- `s` is tested on the 0.4-1.5 grid. It uses the observed PSP whole-stem mature
  level when the local PSP sample has at least 20 mature points; otherwise it is
  the neutral 1.0. The final V100 is kept inside 0.4-1.5 x raw where the grid
  can reach it. The raw V100 is not an anchor.

**Strict gate:** 20+ CMAI within 10 y of the target, `V200/V100 <= 1.5`, and a
post-CMAI decline. **Plausible-shape gate:** strict plus the target is the exact
all-age MAI peak, mature and late relative shape loss <=0.20, mature annual log
growth <=0.25, and `V100/raw` in 0.4-1.5. The hard gate is met by construction;
the plausible gate is the real test of whether the evidence supports the curve.

## 4. Subset

| subset reason | n |
|---|---|
| donor_gap_top | 30 |
| hard_case | 8 |
| raw_cmai_floor_sample | 10 |
| raw_cmai_nonfloor | 97 |
| raw_peak1_sample | 12 |
| raw_peak3_sample | 8 |
| v31_A_failure | 60 |
| v32_observed_raw | 8 |
| v32_peak2_sample | 30 |
| hard cases (any reason) | 8 |
| v3.1 A failures (any reason) | 60 |

The literal "raw CMAI <=5 or 20-30" criterion matches all 485 curves under the
20+ definition (388 at the 20-floor and 97 in 23-33). To keep the test at the
requested 100-200 rows, the subset includes **all** non-floor raw CMAI values,
**all** 60 v3.1 A failures (including the 8 hard cases), the largest donor gaps,
and a deterministic zone/species/source sample of the 20-floor and early-peak
clusters. The v3.1 build lists 60 A failures; v3.2 reports that UID 772 now
passes, leaving 59, so the subset includes all 60. It is 191 rows: 57 same_stratum,
33 same_zone_pool,
62 donor_composite,
39 species_absent. The full-row metrics are in
`metrics.csv`; the appendix lists every row.

## 5. Results

### 5.1 v3.3 by group

| group | n | strict | plausible | CMAI gap med | CMAI gap max | V100/raw med | V100/raw min | V200/V100 med | V200/V100 max | mature rel med | mature rel max | late rel med | late rel max | decline |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| same_stratum | 57 | 57 | 44 | 0.0 | 0 | 1.092 | 0.578 | 1.135 | 1.500 | 0.062 | 0.417 | 0.000 | 0.108 | 57 |
| same_zone_pool | 33 | 33 | 17 | 0.0 | 0 | 0.837 | 0.083 | 1.305 | 1.500 | 0.171 | 1.241 | 0.036 | 0.764 | 33 |
| donor_composite | 62 | 62 | 59 | 0.0 | 0 | 0.829 | 0.430 | 1.061 | 1.500 | 0.045 | 0.327 | 0.010 | 0.137 | 62 |
| species_absent | 39 | 39 | 32 | 0.0 | 0 | 0.911 | 0.580 | 1.011 | 1.500 | 0.119 | 0.400 | 0.023 | 0.165 | 39 |
| TOTAL | 191 | 191 | 152 | 0.0 | 0 | 0.930 | 0.083 | 1.053 | 1.500 | 0.079 | 1.241 | 0.004 | 0.764 | 191 |

### 5.2 Comparator pass counts on the v3.3 target

| curve | strict | plausible | CMAI gap med | V200/V100 med | decline |
|---|---|---|---|---|---|
| raw RSYC | 0 | 0 | 95.0 | 0.990 | 112 |
| v3.1 emitted | 31 | 18 | 82.0 | 0.990 | 137 |
| v3.2 emitted | 43 | 10 | 82.0 | 0.990 | 134 |
| v3.3 | 191 | 152 | 0.0 | 1.053 | 191 |

The v3.3 strict gain is not a target-label trick: the same target is applied to
the raw, v3.1 and v3.2 curves. Raw fails on the CMAI gap; v3.1/v3.2 fail on the
CMAI gap, V200/V100, or decline -- their raw-held or late-lifted curves do not
satisfy the new gate. v3.3 reaches it by adjusting the pre-target level, not by
a late surge.

### 5.3 Elimination of the 2/24 defect

- Of the 191 subset rows, 190 are in
  the 2/24 defect class and all of them now have a CMAI at the per-stand-type
  target (61-160 y) and an all-age MAI peak at that target.
- The one row not counted is UID 1417, a same-stratum raw CMAI 33 / all-age peak
  33 case included as a non-floor comparator; it is also moved to its 97 y
  target.
- The subset contains **119 of the 248** v3.2 raw-retained curves (8
  `observed_raw`, 32 `v31_observed_cmai_gap`, 79 `v31_observed_donor`); all 119
  are eliminated. The remaining 129 raw-retained curves are outside the targeted
  subset and are the first candidates for the scaling stage.
- **0** v3.3 curves have a CMAI of 2, 20 or 24 y. **0** have the raw all-age peak
  at age 2. **0** are identical to raw.

### 5.4 The 39 shape-limited rows

The 39 plausible failures break into two classes:

- **11 extreme level-limited rows:** `V100/raw` is 0.08-0.39 even at
  the top of the s grid (10 of the 11 are at 0.08-0.15; one is at 0.39). These
  are the long-rotation same-zone-pool cases whose observed mature shape cannot
  support the SI target without a large pre-target suppression. Ten need more
  than 6x; they would need a late lift of the v3.2 kind.
- **28 moderate rows:** `V100/raw` is inside 0.4-1.5. 27
  have a mature relative loss of 0.21-0.62; 1
  fails only on mature growth. 13 also have mature growth above
  0.25. Their targets sit later than the observed mature/late shape can support
  without some distortion.

Worst shape-cost rows:

| uid | group | T | CMAI | V100/raw | V200/V100 | mature rel | late rel | mature growth | plausible | binding |
|---|---|---|---|---|---|---|---|---|---|---|
| 2927 | same_zone_pool | 124 | 124 | 0.105 | 1.500 | 1.241 | 0.662 | 0.346 | 0 | mature_rel=1.241;late_rel=0.662;mature_growth=0.346;v100_ratio=0.11 |
| 3265 | same_zone_pool | 135 | 135 | 0.083 | 1.500 | 0.992 | 0.764 | 0.101 | 0 | mature_rel=0.992;late_rel=0.764;v100_ratio=0.08 |
| 3140 | same_zone_pool | 134 | 134 | 0.090 | 1.500 | 0.963 | 0.748 | 0.102 | 0 | mature_rel=0.963;late_rel=0.748;v100_ratio=0.09 |
| 2942 | same_zone_pool | 133 | 133 | 0.096 | 1.500 | 0.943 | 0.728 | 0.103 | 0 | mature_rel=0.943;late_rel=0.728;v100_ratio=0.10 |
| 3266 | same_zone_pool | 133 | 133 | 0.096 | 1.500 | 0.943 | 0.728 | 0.103 | 0 | mature_rel=0.943;late_rel=0.728;v100_ratio=0.10 |
| 3288 | same_zone_pool | 131 | 131 | 0.110 | 1.500 | 0.880 | 0.699 | 0.104 | 0 | mature_rel=0.880;late_rel=0.699;v100_ratio=0.11 |
| 3287 | same_zone_pool | 129 | 129 | 0.123 | 1.500 | 0.813 | 0.660 | 0.103 | 0 | mature_rel=0.813;late_rel=0.660;v100_ratio=0.12 |
| 3109 | same_zone_pool | 128 | 128 | 0.131 | 1.500 | 0.791 | 0.632 | 0.104 | 0 | mature_rel=0.791;late_rel=0.632;v100_ratio=0.13 |
| 3118 | same_zone_pool | 127 | 127 | 0.144 | 1.500 | 0.759 | 0.603 | 0.105 | 0 | mature_rel=0.759;late_rel=0.603;v100_ratio=0.14 |
| 3110 | same_zone_pool | 126 | 126 | 0.155 | 1.500 | 0.762 | 0.575 | 0.105 | 0 | mature_rel=0.762;late_rel=0.575;v100_ratio=0.15 |

Sensitivity of the plausible count to the mature relative-shape bar:

| mature relative-shape bar | rows meeting strict + shape bar |
|---|---|
| 0.15 | 139 |
| 0.20 | 152 |
| 0.25 | 156 |
| 0.30 | 159 |
| 0.40 | 165 |

Of the 60 v3.1 A failures, 36 pass the plausible gate
and 24 are among the shape-limited rows. The 8 hard cases are not in the failure set: all eight
have mature relative loss 0.01-0.07 and pass the plausible gate. The v3.2 structural conflict for those
rows was resolved by suppressing the pre-target level, not by lifting the late
tail.

## 6. The eight hard cases

| uid | species | BEC | T | v3.3 CMAI | all-age peak | V100/raw | V200/V100 | vol peak | mature rel | late rel | strict | plausible |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2906 | BROADLEAF | ESSF | 152 | 152 | 152 | 0.578 | 1.500 | 152 | 0.052 | 0.024 | 1 | 1 |
| 3093 | PICE.MAR | BWBS | 148 | 148 | 148 | 1.206 | 1.327 | 148 | 0.058 | 0.000 | 1 | 1 |
| 3101 | PICE.GLA | SWB | 144 | 144 | 144 | 0.640 | 1.500 | 144 | 0.010 | 0.000 | 1 | 1 |
| 3102 | PICE.MAR | SWB | 144 | 144 | 144 | 0.691 | 1.500 | 144 | 0.010 | 0.000 | 1 | 1 |
| 3250 | PICE.GLA | BWBS | 150 | 150 | 150 | 0.741 | 1.334 | 150 | 0.071 | 0.000 | 1 | 1 |
| 3390 | PICE.MAR | BWBS | 145 | 145 | 145 | 1.232 | 1.298 | 145 | 0.034 | 0.000 | 1 | 1 |
| 3404 | PICE.GLA | SWB | 155 | 155 | 155 | 0.608 | 1.500 | 155 | 0.068 | 0.008 | 1 | 1 |
| 3405 | PICE.MAR | SWB | 145 | 145 | 145 | 0.686 | 1.500 | 145 | 0.013 | 0.001 | 1 | 1 |

## 7. Donor / species-absent examples

| uid | species | BEC | target prior (n) | T | v3.3 CMAI | V100/raw | V200/V100 | mature rel | late rel | strict | plausible |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2905 | ABIE.BAL | ESSF | species_bec (n=9) | 155 | 155 | 0.958 | 1.463 | 0.071 | 0.007 | 1 | 1 |
| 2908 | LARI.LAR | ESSF | group_province (n=27) | 94 | 94 | 1.038 | 0.951 | 0.000 | 0.000 | 1 | 1 |
| 3382 | PICE.MAR | CMA | group_province (n=253) | 138 | 138 | 0.626 | 1.396 | 0.109 | 0.000 | 1 | 1 |
| 3235 | PICE.MAR | BAFA | group_province (n=253) | 138 | 138 | 0.639 | 1.443 | 0.000 | 0.000 | 1 | 1 |

The donor target is the species x BEC catalogue median, not the donor composite
and not raw. Where the prior fell back to the group x BEC or province group, the
`target prior (n)` column says so.

## 8. Scaling assessment and data limits

**What scales.** The method fixes the 2/24 CMAI for all 191 rows without a
positive late lift at T (`v(T)/(s*observed(T)) = 1.0`, max deviation 0). For
152/191 rows the fix is shape-plausible at the stated bars: the mature
and late observed shapes stay within 0.20 relative loss, V100 stays in the
tested level band, and the mature growth is <=0.25. That 152-row class is
a defensible candidate for scaling to the full 485, subject to the same per-row
gates.

**What does not scale without new evidence.** The 39 shape-limited
rows are the data limit of this warp family and evidence set:

- 11 rows (UIDs listed in `metrics.csv` with `V100/raw < 0.4`) need a
  pre-target suppression that puts V100 at 0.08-0.39 raw, outside the tested
  0.4-1.5 level band (10 at 0.08-0.15). A 1.8-2.8x late lift would be the
  alternative; that is the v3.2 failure mode the test is designed to avoid.
- 28 rows fail the mature-shape bars: 27 have a
  mature relative-shape loss above 0.20 and 13 also exceed the
  mature growth bar. Their observed PSP/SANE/VRI mature shape and the
  per-stand-type target are not compatible at that bar. They should not be
  scaled until a local SI curve or a stronger (n>=3 species x BEC) target is
  available.

The donor catalogue prior is weak for the `group_province` cells
(38 subset rows); those are a specificity limit, not a raw fallback. No curve in this test
uses a raw 2/20/24 target.

**Recommendation.** Run the same per-row gate on all 485. Emit a v3.3 curve
only where the plausible gate passes; for the shape-limited cells, keep the
existing least-wrong curve or mark the target as unavailable, but do not fall
back to the raw 2/20/24 curve. The test supports a phased scaling of the
plausible class, not a blanket replacement of every raw-held curve.

## 9. Verification

- `n_subset` = 191; groups: 57 same_stratum,
  33 same_zone_pool,
  62 donor_composite,
  39 species_absent; hard cases
  8; v3.1 A failures 60.
- `v33_strict_pass` = 191; `v33_plausible_pass` = 152;
  `v33_eliminates_2_or_24` = 190.
- Max CMAI gap = 0 y; true all-age target
  count = 191/191.
- V100/raw range = 0.083-1.472;
  V200/V100 max = 1.500; decline count =
  191/191. 25
  curves have a post-peak ripple (max 0.81%
  of peak), i.e. a near-flat top rather than a second rise.
- Mature relative loss median/max = 0.079 /
  1.241; late relative loss median/max =
  0.004 / 0.764.
- s selected range = 0.75-1.5;
  family mix = power 174, step 17.
- All 191 curves are 200 points, finite and nonnegative; none equals raw.
- `input_hashes_changed` = none (14 files
  hashed); `all_outputs_under_v33` = True.
- `py_compile` = pass; `ruff` = pass.

## 10. Output inventory

`metrics.csv` (per-row targets, comparators, gates, losses), `v33_curves.json`
(191 x 200 curves), `raw_distribution.csv`, `v32_retention.csv`,
`verification.json`, `REPORT.md`, and `plots/`:
`raw_cmai_distribution.png`, `v32_retained_by_source.png`,
`v33_target_vs_actual.png`, `v33_hard_cases.png`, `v33_donor_examples.png`,
`v33_shape_cost.png`, `v33_level_plausibility.png`.

## Appendix: every v3.3 row

| uid | group | target prior (n) | T | CMAI | all-age peak | V100/raw | V200/V100 | vol peak | mature rel | late rel | strict | plausible |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 764 | donor_composite | group_province (982) | 118 | 118 | 118 | 0.798 | 1.141 | 132 | 0.165 | 0.000 | 1 | 1 |
| 766 | donor_composite | group_province (234) | 104 | 104 | 104 | 0.889 | 1.045 | 149 | 0.038 | 0.030 | 1 | 1 |
| 777 | donor_composite | group_bec (12) | 105 | 105 | 105 | 1.005 | 0.624 | 105 | 0.140 | 0.000 | 1 | 1 |
| 794 | donor_composite | group_bec (6) | 68 | 68 | 68 | 0.826 | 0.776 | 130 | 0.106 | 0.092 | 1 | 1 |
| 796 | donor_composite | species_bec (3) | 94 | 94 | 94 | 0.650 | 0.955 | 133 | 0.090 | 0.074 | 1 | 1 |
| 797 | donor_composite | species_bec (6) | 121 | 121 | 121 | 0.831 | 1.008 | 129 | 0.117 | 0.000 | 1 | 1 |
| 1020 | donor_composite | group_bec (12) | 72 | 72 | 72 | 0.995 | 0.879 | 100 | 0.033 | 0.034 | 1 | 1 |
| 1117 | donor_composite | species_bec (15) | 88 | 88 | 88 | 0.955 | 0.936 | 132 | 0.039 | 0.032 | 1 | 1 |
| 1123 | donor_composite | group_bec (12) | 105 | 105 | 105 | 1.006 | 0.624 | 105 | 0.106 | 0.000 | 1 | 1 |
| 1142 | donor_composite | group_bec (6) | 121 | 121 | 121 | 0.813 | 1.248 | 136 | 0.049 | 0.012 | 1 | 1 |
| 1437 | donor_composite | group_bec (12) | 105 | 105 | 105 | 1.006 | 0.624 | 105 | 0.094 | 0.000 | 1 | 1 |
| 1456 | donor_composite | group_bec (12) | 105 | 105 | 105 | 1.007 | 0.624 | 105 | 0.077 | 0.000 | 1 | 1 |
| 1695 | donor_composite | group_bec (12) | 72 | 72 | 72 | 0.964 | 0.901 | 90 | 0.029 | 0.027 | 1 | 1 |
| 1696 | donor_composite | group_bec (171) | 106 | 106 | 106 | 1.163 | 1.061 | 147 | 0.052 | 0.066 | 1 | 1 |
| 1697 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.936 | 0.985 | 112 | 0.024 | 0.036 | 1 | 1 |
| 1698 | donor_composite | species_bec (3) | 96 | 96 | 96 | 1.420 | 0.975 | 149 | 0.041 | 0.044 | 1 | 1 |
| 1700 | donor_composite | group_province (234) | 104 | 104 | 104 | 0.718 | 1.058 | 149 | 0.035 | 0.077 | 1 | 1 |
| 1763 | donor_composite | group_bec (6) | 68 | 68 | 68 | 0.870 | 0.776 | 130 | 0.117 | 0.076 | 1 | 1 |
| 1771 | donor_composite | group_bec (45) | 98 | 98 | 98 | 0.815 | 0.730 | 110 | 0.327 | 0.137 | 1 | 0 |
| 1789 | donor_composite | group_bec (45) | 98 | 98 | 98 | 0.815 | 0.730 | 110 | 0.316 | 0.137 | 1 | 0 |
| 2018 | donor_composite | species_bec (27) | 128 | 128 | 128 | 1.209 | 1.158 | 130 | 0.147 | 0.000 | 1 | 1 |
| 2019 | donor_composite | group_bec (12) | 72 | 72 | 72 | 0.964 | 0.901 | 90 | 0.029 | 0.027 | 1 | 1 |
| 2020 | donor_composite | group_bec (171) | 106 | 106 | 106 | 1.163 | 1.061 | 147 | 0.052 | 0.066 | 1 | 1 |
| 2021 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.936 | 0.985 | 112 | 0.024 | 0.036 | 1 | 1 |
| 2121 | donor_composite | group_bec (45) | 98 | 98 | 98 | 0.815 | 0.730 | 110 | 0.316 | 0.137 | 1 | 0 |
| 2420 | donor_composite | group_province (309) | 118 | 118 | 118 | 0.851 | 1.089 | 132 | 0.136 | 0.000 | 1 | 1 |
| 2423 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.984 | 0.976 | 150 | 0.010 | 0.006 | 1 | 1 |
| 2453 | donor_composite | group_province (234) | 104 | 104 | 104 | 0.814 | 1.046 | 149 | 0.042 | 0.044 | 1 | 1 |
| 2645 | donor_composite | group_province (309) | 118 | 118 | 118 | 0.850 | 1.089 | 132 | 0.136 | 0.000 | 1 | 1 |
| 2648 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.983 | 0.976 | 150 | 0.010 | 0.006 | 1 | 1 |
| 2688 | donor_composite | group_province (309) | 118 | 118 | 118 | 0.850 | 1.089 | 132 | 0.143 | 0.000 | 1 | 1 |
| 2690 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.983 | 0.976 | 150 | 0.010 | 0.006 | 1 | 1 |
| 2905 | donor_composite | species_bec (9) | 155 | 155 | 155 | 0.958 | 1.463 | 155 | 0.071 | 0.007 | 1 | 1 |
| 2908 | donor_composite | group_province (27) | 94 | 94 | 94 | 1.038 | 0.951 | 110 | 0.000 | 0.000 | 1 | 1 |
| 3029 | donor_composite | group_province (205) | 121 | 121 | 121 | 0.769 | 1.248 | 146 | 0.017 | 0.009 | 1 | 1 |
| 3030 | donor_composite | group_bec (3) | 160 | 160 | 160 | 0.430 | 1.500 | 160 | 0.194 | 0.129 | 1 | 1 |
| 3031 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.903 | 0.985 | 112 | 0.044 | 0.047 | 1 | 1 |
| 3032 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.626 | 1.396 | 138 | 0.109 | 0.000 | 1 | 1 |
| 3034 | donor_composite | group_bec (3) | 160 | 160 | 160 | 0.430 | 1.500 | 160 | 0.194 | 0.129 | 1 | 1 |
| 3232 | donor_composite | group_province (205) | 121 | 121 | 121 | 0.813 | 1.248 | 136 | 0.031 | 0.012 | 1 | 1 |
| 3233 | donor_composite | group_province (982) | 118 | 118 | 118 | 0.797 | 1.141 | 132 | 0.086 | 0.000 | 1 | 1 |
| 3234 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.970 | 0.975 | 150 | 0.046 | 0.034 | 1 | 1 |
| 3235 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.639 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3237 | donor_composite | group_province (982) | 118 | 118 | 118 | 0.797 | 1.141 | 132 | 0.086 | 0.000 | 1 | 1 |
| 3377 | donor_composite | species_bec (3) | 160 | 160 | 160 | 0.554 | 1.500 | 160 | 0.163 | 0.072 | 1 | 1 |
| 3381 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.626 | 1.396 | 138 | 0.109 | 0.000 | 1 | 1 |
| 3382 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.626 | 1.396 | 138 | 0.109 | 0.000 | 1 | 1 |
| 3383 | donor_composite | group_province (234) | 104 | 104 | 104 | 0.788 | 1.045 | 149 | 0.035 | 0.030 | 1 | 1 |
| 3488 | donor_composite | group_province (309) | 118 | 118 | 118 | 0.885 | 1.139 | 131 | 0.000 | 0.000 | 1 | 1 |
| 3489 | donor_composite | group_province (205) | 121 | 121 | 121 | 0.813 | 1.248 | 136 | 0.031 | 0.012 | 1 | 1 |
| 3490 | donor_composite | group_province (982) | 118 | 118 | 118 | 0.799 | 1.139 | 132 | 0.086 | 0.000 | 1 | 1 |
| 3491 | donor_composite | group_province (27) | 94 | 94 | 94 | 0.971 | 0.975 | 150 | 0.046 | 0.034 | 1 | 1 |
| 3492 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.667 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3493 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.720 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3502 | donor_composite | group_province (309) | 118 | 118 | 118 | 0.884 | 1.139 | 131 | 0.000 | 0.000 | 1 | 1 |
| 3503 | donor_composite | group_province (205) | 121 | 121 | 121 | 0.813 | 1.248 | 136 | 0.031 | 0.012 | 1 | 1 |
| 3506 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.667 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3507 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.720 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3508 | donor_composite | group_province (234) | 104 | 104 | 104 | 0.889 | 1.045 | 149 | 0.042 | 0.032 | 1 | 1 |
| 3595 | donor_composite | group_province (205) | 121 | 121 | 121 | 0.813 | 1.248 | 136 | 0.031 | 0.012 | 1 | 1 |
| 3597 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.667 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3598 | donor_composite | group_province (253) | 138 | 138 | 138 | 0.720 | 1.443 | 138 | 0.000 | 0.000 | 1 | 1 |
| 772 | same_stratum | selected_si_vdyp (3) | 129 | 129 | 129 | 1.008 | 0.993 | 129 | 0.417 | 0.000 | 1 | 0 |
| 1145 | same_stratum | selected_si_vdyp (3) | 130 | 130 | 130 | 1.088 | 1.135 | 136 | 0.130 | 0.000 | 1 | 1 |
| 1363 | same_stratum | selected_si_vdyp (3) | 61 | 61 | 61 | 1.019 | 0.842 | 94 | 0.054 | 0.041 | 1 | 1 |
| 1417 | same_stratum | selected_si_vdyp (3) | 97 | 97 | 97 | 1.031 | 0.926 | 97 | 0.012 | 0.000 | 1 | 1 |
| 1420 | same_stratum | selected_si_vdyp (3) | 67 | 67 | 67 | 1.080 | 0.769 | 130 | 0.101 | 0.085 | 1 | 1 |
| 1426 | same_stratum | selected_si_vdyp (3) | 108 | 108 | 108 | 0.806 | 1.062 | 110 | 0.066 | 0.000 | 1 | 1 |
| 1455 | same_stratum | selected_si_vdyp (3) | 113 | 113 | 113 | 1.325 | 0.985 | 129 | 0.141 | 0.000 | 1 | 1 |
| 1459 | same_stratum | selected_si_vdyp (3) | 125 | 125 | 125 | 1.188 | 0.869 | 125 | 0.268 | 0.000 | 1 | 0 |
| 1463 | same_stratum | selected_si_vdyp (3) | 113 | 113 | 113 | 1.363 | 0.713 | 113 | 0.155 | 0.000 | 1 | 1 |
| 1770 | same_stratum | selected_si_vdyp (3) | 101 | 101 | 101 | 0.889 | 1.010 | 141 | 0.044 | 0.042 | 1 | 1 |
| 1777 | same_stratum | selected_si_vdyp (3) | 101 | 101 | 101 | 0.884 | 1.010 | 130 | 0.276 | 0.108 | 1 | 0 |
| 1792 | same_stratum | selected_si_vdyp (3) | 84 | 84 | 84 | 1.306 | 0.958 | 164 | 0.033 | 0.022 | 1 | 1 |
| 2094 | same_stratum | selected_si_vdyp (3) | 67 | 67 | 67 | 0.965 | 0.769 | 130 | 0.094 | 0.081 | 1 | 1 |
| 2124 | same_stratum | selected_si_vdyp (3) | 84 | 84 | 84 | 1.087 | 0.957 | 164 | 0.031 | 0.021 | 1 | 1 |
| 2125 | same_stratum | selected_si_vdyp (3) | 96 | 96 | 96 | 1.455 | 0.978 | 165 | 0.035 | 0.022 | 1 | 1 |
| 2325 | same_stratum | selected_si_vdyp (3) | 122 | 122 | 122 | 1.198 | 1.273 | 170 | 0.132 | 0.002 | 1 | 1 |
| 2326 | same_stratum | selected_si_vdyp (3) | 107 | 107 | 107 | 1.389 | 1.015 | 150 | 0.117 | 0.000 | 1 | 1 |
| 2327 | same_stratum | selected_si_vdyp (3) | 100 | 100 | 100 | 0.990 | 0.958 | 150 | 0.058 | 0.000 | 1 | 1 |
| 2395 | same_stratum | selected_si_vdyp (3) | 100 | 100 | 100 | 1.070 | 1.000 | 141 | 0.044 | 0.042 | 1 | 1 |
| 2400 | same_stratum | selected_si_vdyp (3) | 100 | 100 | 100 | 1.472 | 0.958 | 150 | 0.062 | 0.000 | 1 | 1 |
| 2407 | same_stratum | selected_si_vdyp (3) | 133 | 133 | 133 | 1.153 | 1.372 | 170 | 0.206 | 0.000 | 1 | 0 |
| 2424 | same_stratum | selected_si_vdyp (3) | 111 | 111 | 111 | 1.392 | 0.959 | 111 | 0.066 | 0.000 | 1 | 1 |
| 2425 | same_stratum | selected_si_vdyp (3) | 140 | 140 | 140 | 1.092 | 1.223 | 140 | 0.324 | 0.000 | 1 | 0 |
| 2612 | same_stratum | selected_si_vdyp (3) | 115 | 115 | 115 | 1.306 | 0.999 | 129 | 0.102 | 0.000 | 1 | 1 |
| 2616 | same_stratum | selected_si_vdyp (3) | 120 | 120 | 120 | 1.199 | 0.835 | 120 | 0.300 | 0.000 | 1 | 0 |
| 2646 | same_stratum | selected_si_vdyp (2) | 85 | 85 | 85 | 1.302 | 0.907 | 130 | 0.138 | 0.057 | 1 | 0 |
| 2649 | same_stratum | selected_si_vdyp (3) | 128 | 128 | 128 | 1.160 | 1.151 | 150 | 0.246 | 0.000 | 1 | 0 |
| 2652 | same_stratum | selected_si_vdyp (3) | 105 | 105 | 105 | 0.934 | 1.053 | 152 | 0.061 | 0.038 | 1 | 1 |
| 2659 | same_stratum | selected_si_vdyp (3) | 146 | 146 | 146 | 1.081 | 1.463 | 170 | 0.257 | 0.015 | 1 | 0 |
| 2676 | same_stratum | selected_si_vdyp (3) | 142 | 142 | 142 | 1.075 | 1.242 | 142 | 0.321 | 0.000 | 1 | 0 |
| 2692 | same_stratum | selected_si_vdyp (3) | 144 | 144 | 144 | 1.059 | 1.262 | 144 | 0.337 | 0.000 | 1 | 0 |
| 2881 | same_stratum | selected_si_vdyp (3) | 97 | 97 | 97 | 1.068 | 0.588 | 97 | 0.000 | 0.000 | 1 | 1 |
| 2882 | same_stratum | selected_si_vdyp (3) | 113 | 113 | 113 | 1.352 | 0.998 | 113 | 0.090 | 0.000 | 1 | 1 |
| 2906 | same_stratum | selected_si_vdyp (3) | 152 | 152 | 152 | 0.578 | 1.500 | 152 | 0.052 | 0.024 | 1 | 1 |
| 2915 | same_stratum | selected_si_vdyp (2) | 89 | 89 | 89 | 1.398 | 0.920 | 130 | 0.025 | 0.059 | 1 | 1 |
| 2918 | same_stratum | selected_si_vdyp (3) | 137 | 137 | 137 | 1.089 | 1.227 | 150 | 0.313 | 0.000 | 1 | 0 |
| 2919 | same_stratum | selected_si_vdyp (3) | 131 | 131 | 131 | 1.176 | 1.136 | 131 | 0.249 | 0.000 | 1 | 0 |
| 2920 | same_stratum | selected_si_vdyp (3) | 106 | 106 | 106 | 0.930 | 1.064 | 152 | 0.064 | 0.039 | 1 | 1 |
| 2921 | same_stratum | selected_si_vdyp (3) | 105 | 105 | 105 | 0.934 | 1.053 | 152 | 0.061 | 0.038 | 1 | 1 |
| 3089 | same_stratum | selected_si_vdyp (3) | 128 | 128 | 128 | 1.232 | 1.280 | 158 | 0.059 | 0.003 | 1 | 1 |
| 3092 | same_stratum | selected_si_vdyp (3) | 143 | 143 | 143 | 1.143 | 1.297 | 150 | 0.017 | 0.000 | 1 | 1 |
| 3093 | same_stratum | selected_si_vdyp (3) | 148 | 148 | 148 | 1.206 | 1.327 | 148 | 0.058 | 0.000 | 1 | 1 |
| 3098 | same_stratum | selected_si_vdyp (3) | 133 | 133 | 133 | 0.658 | 1.497 | 163 | 0.004 | 0.001 | 1 | 1 |
| 3101 | same_stratum | selected_si_vdyp (3) | 144 | 144 | 144 | 0.640 | 1.500 | 144 | 0.010 | 0.000 | 1 | 1 |
| 3102 | same_stratum | selected_si_vdyp (3) | 144 | 144 | 144 | 0.691 | 1.500 | 144 | 0.010 | 0.000 | 1 | 1 |
| 3239 | same_stratum | selected_si_vdyp (3) | 128 | 128 | 128 | 1.231 | 1.280 | 158 | 0.059 | 0.003 | 1 | 1 |
| 3242 | same_stratum | selected_si_vdyp (3) | 136 | 136 | 136 | 1.185 | 1.251 | 150 | 0.000 | 0.000 | 1 | 1 |
| 3243 | same_stratum | selected_si_vdyp (3) | 138 | 138 | 138 | 1.299 | 1.232 | 138 | 0.000 | 0.000 | 1 | 1 |
| 3248 | same_stratum | selected_si_vdyp (3) | 132 | 132 | 132 | 1.177 | 1.354 | 161 | 0.115 | 0.000 | 1 | 1 |
| 3250 | same_stratum | selected_si_vdyp (3) | 150 | 150 | 150 | 0.741 | 1.334 | 150 | 0.071 | 0.000 | 1 | 1 |
| 3251 | same_stratum | selected_si_vdyp (3) | 140 | 140 | 140 | 1.279 | 1.251 | 140 | 0.000 | 0.000 | 1 | 1 |
| 3386 | same_stratum | selected_si_vdyp (3) | 128 | 128 | 128 | 1.231 | 1.280 | 158 | 0.059 | 0.003 | 1 | 1 |
| 3389 | same_stratum | selected_si_vdyp (3) | 136 | 136 | 136 | 1.184 | 1.251 | 150 | 0.000 | 0.000 | 1 | 1 |
| 3390 | same_stratum | selected_si_vdyp (3) | 145 | 145 | 145 | 1.232 | 1.298 | 145 | 0.034 | 0.000 | 1 | 1 |
| 3402 | same_stratum | selected_si_vdyp (3) | 137 | 137 | 137 | 0.639 | 1.500 | 138 | 0.019 | 0.004 | 1 | 1 |
| 3404 | same_stratum | selected_si_vdyp (3) | 155 | 155 | 155 | 0.608 | 1.500 | 155 | 0.068 | 0.008 | 1 | 1 |
| 3405 | same_stratum | selected_si_vdyp (3) | 145 | 145 | 145 | 0.686 | 1.500 | 145 | 0.013 | 0.001 | 1 | 1 |
| 1121 | same_zone_pool | selected_si_vdyp (6) | 106 | 106 | 106 | 1.292 | 0.665 | 106 | 0.080 | 0.000 | 1 | 1 |
| 1418 | same_zone_pool | selected_si_vdyp (6) | 117 | 117 | 117 | 0.751 | 1.207 | 190 | 0.171 | 0.000 | 1 | 1 |
| 2105 | same_zone_pool | selected_si_vdyp (6) | 132 | 132 | 132 | 1.160 | 1.364 | 170 | 0.246 | 0.000 | 1 | 0 |
| 2409 | same_zone_pool | selected_si_vdyp (6) | 104 | 104 | 104 | 1.425 | 0.990 | 150 | 0.078 | 0.000 | 1 | 1 |
| 2426 | same_zone_pool | selected_si_vdyp (6) | 93 | 93 | 93 | 0.972 | 0.976 | 146 | 0.047 | 0.034 | 1 | 1 |
| 2658 | same_zone_pool | selected_si_vdyp (5) | 126 | 126 | 126 | 1.177 | 1.305 | 170 | 0.169 | 0.000 | 1 | 1 |
| 2660 | same_zone_pool | selected_si_vdyp (6) | 104 | 104 | 104 | 1.437 | 0.990 | 150 | 0.078 | 0.000 | 1 | 1 |
| 2661 | same_zone_pool | selected_si_vdyp (6) | 107 | 107 | 107 | 1.390 | 1.015 | 150 | 0.104 | 0.000 | 1 | 1 |
| 2675 | same_zone_pool | selected_si_vdyp (6) | 110 | 110 | 110 | 1.406 | 0.950 | 111 | 0.060 | 0.000 | 1 | 1 |
| 2677 | same_zone_pool | selected_si_vdyp (6) | 100 | 100 | 100 | 0.972 | 1.000 | 150 | 0.055 | 0.036 | 1 | 1 |
| 2678 | same_zone_pool | selected_si_vdyp (6) | 108 | 108 | 108 | 0.898 | 1.090 | 152 | 0.085 | 0.031 | 1 | 1 |
| 2691 | same_zone_pool | selected_si_vdyp (6) | 117 | 117 | 117 | 1.308 | 1.022 | 117 | 0.135 | 0.000 | 1 | 1 |
| 2693 | same_zone_pool | selected_si_vdyp (6) | 99 | 99 | 99 | 0.972 | 0.997 | 150 | 0.054 | 0.035 | 1 | 1 |
| 2926 | same_zone_pool | selected_si_vdyp (9) | 113 | 113 | 113 | 0.412 | 1.500 | 127 | 0.620 | 0.262 | 1 | 0 |
| 2927 | same_zone_pool | selected_si_vdyp (9) | 124 | 124 | 124 | 0.105 | 1.500 | 124 | 1.241 | 0.662 | 1 | 0 |
| 2941 | same_zone_pool | selected_si_vdyp (9) | 116 | 116 | 116 | 0.605 | 1.500 | 147 | 0.403 | 0.180 | 1 | 0 |
| 2942 | same_zone_pool | selected_si_vdyp (9) | 133 | 133 | 133 | 0.096 | 1.500 | 133 | 0.943 | 0.728 | 1 | 0 |
| 3109 | same_zone_pool | selected_si_vdyp (9) | 128 | 128 | 128 | 0.131 | 1.500 | 128 | 0.791 | 0.632 | 1 | 0 |
| 3110 | same_zone_pool | selected_si_vdyp (9) | 126 | 126 | 126 | 0.155 | 1.500 | 126 | 0.762 | 0.575 | 1 | 0 |
| 3111 | same_zone_pool | selected_si_vdyp (6) | 111 | 111 | 111 | 0.886 | 1.115 | 153 | 0.068 | 0.039 | 1 | 1 |
| 3112 | same_zone_pool | selected_si_vdyp (6) | 104 | 104 | 104 | 0.837 | 1.044 | 132 | 0.068 | 0.000 | 1 | 1 |
| 3117 | same_zone_pool | selected_si_vdyp (9) | 114 | 114 | 114 | 0.770 | 1.444 | 150 | 0.294 | 0.128 | 1 | 0 |
| 3118 | same_zone_pool | selected_si_vdyp (9) | 127 | 127 | 127 | 0.144 | 1.500 | 127 | 0.759 | 0.603 | 1 | 0 |
| 3139 | same_zone_pool | selected_si_vdyp (9) | 117 | 117 | 117 | 0.524 | 1.500 | 143 | 0.476 | 0.216 | 1 | 0 |
| 3140 | same_zone_pool | selected_si_vdyp (9) | 134 | 134 | 134 | 0.090 | 1.500 | 134 | 0.963 | 0.748 | 1 | 0 |
| 3265 | same_zone_pool | selected_si_vdyp (9) | 135 | 135 | 135 | 0.083 | 1.500 | 135 | 0.992 | 0.764 | 1 | 0 |
| 3266 | same_zone_pool | selected_si_vdyp (9) | 133 | 133 | 133 | 0.096 | 1.500 | 133 | 0.943 | 0.728 | 1 | 0 |
| 3267 | same_zone_pool | selected_si_vdyp (6) | 114 | 114 | 114 | 0.872 | 1.141 | 152 | 0.079 | 0.031 | 1 | 1 |
| 3268 | same_zone_pool | selected_si_vdyp (6) | 102 | 102 | 102 | 0.850 | 1.026 | 132 | 0.051 | 0.000 | 1 | 1 |
| 3287 | same_zone_pool | selected_si_vdyp (9) | 129 | 129 | 129 | 0.123 | 1.500 | 129 | 0.813 | 0.660 | 1 | 0 |
| 3288 | same_zone_pool | selected_si_vdyp (9) | 131 | 131 | 131 | 0.110 | 1.500 | 131 | 0.880 | 0.699 | 1 | 0 |
| 3289 | same_zone_pool | selected_si_vdyp (6) | 113 | 113 | 113 | 0.877 | 1.133 | 150 | 0.079 | 0.031 | 1 | 1 |
| 3290 | same_zone_pool | selected_si_vdyp (6) | 110 | 110 | 110 | 0.392 | 1.500 | 125 | 0.954 | 0.119 | 1 | 0 |
| 770 | species_absent | group_bec (195) | 106 | 106 | 106 | 1.349 | 0.933 | 107 | 0.089 | 0.000 | 1 | 1 |
| 795 | species_absent | group_bec (90) | 116 | 116 | 116 | 0.731 | 1.189 | 116 | 0.196 | 0.000 | 1 | 1 |
| 1107 | species_absent | group_bec (12) | 72 | 72 | 72 | 1.028 | 0.879 | 100 | 0.049 | 0.036 | 1 | 1 |
| 1114 | species_absent | group_bec (60) | 106 | 106 | 106 | 1.125 | 0.928 | 129 | 0.077 | 0.000 | 1 | 1 |
| 1141 | species_absent | group_bec (24) | 118 | 118 | 118 | 0.675 | 1.393 | 170 | 0.174 | 0.036 | 1 | 1 |
| 1143 | species_absent | group_bec (93) | 115 | 115 | 115 | 0.737 | 1.234 | 170 | 0.086 | 0.034 | 1 | 1 |
| 1411 | species_absent | group_bec (48) | 118 | 118 | 118 | 0.852 | 1.045 | 129 | 0.128 | 0.000 | 1 | 1 |
| 1764 | species_absent | group_bec (90) | 116 | 116 | 116 | 0.989 | 1.189 | 116 | 0.142 | 0.000 | 1 | 1 |
| 2102 | species_absent | group_bec (45) | 98 | 98 | 98 | 0.911 | 0.730 | 110 | 0.400 | 0.165 | 1 | 0 |
| 2322 | species_absent | group_bec (45) | 98 | 98 | 98 | 0.815 | 0.730 | 110 | 0.327 | 0.137 | 1 | 0 |
| 2396 | species_absent | group_bec (45) | 98 | 98 | 98 | 0.911 | 0.730 | 110 | 0.400 | 0.165 | 1 | 0 |
| 2404 | species_absent | group_bec (45) | 98 | 98 | 98 | 0.815 | 0.730 | 110 | 0.316 | 0.137 | 1 | 0 |
| 2421 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.350 | 0.960 | 133 | 0.033 | 0.036 | 1 | 1 |
| 2422 | species_absent | group_bec (59) | 123 | 123 | 123 | 1.061 | 1.011 | 131 | 0.161 | 0.000 | 1 | 1 |
| 2428 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.161 | 0.000 | 1 | 1 |
| 2613 | species_absent | group_bec (12) | 105 | 105 | 105 | 1.005 | 0.624 | 105 | 0.124 | 0.000 | 1 | 1 |
| 2647 | species_absent | group_bec (59) | 123 | 123 | 123 | 1.224 | 1.011 | 131 | 0.175 | 0.000 | 1 | 1 |
| 2653 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.175 | 0.000 | 1 | 1 |
| 2655 | species_absent | group_bec (45) | 98 | 98 | 98 | 0.815 | 0.730 | 110 | 0.316 | 0.137 | 1 | 0 |
| 2672 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.400 | 0.960 | 133 | 0.000 | 0.037 | 1 | 1 |
| 2689 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.401 | 0.960 | 133 | 0.000 | 0.037 | 1 | 1 |
| 2907 | species_absent | group_bec (171) | 144 | 144 | 144 | 0.706 | 1.394 | 144 | 0.024 | 0.000 | 1 | 1 |
| 2913 | species_absent | species_bec (6) | 130 | 130 | 130 | 0.930 | 1.058 | 130 | 0.000 | 0.000 | 1 | 1 |
| 2924 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.315 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 2939 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.314 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 3090 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
| 3096 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
| 3099 | species_absent | group_bec (21) | 144 | 144 | 144 | 0.580 | 1.500 | 144 | 0.378 | 0.023 | 1 | 0 |
| 3105 | species_absent | group_bec (21) | 144 | 144 | 144 | 0.580 | 1.500 | 144 | 0.378 | 0.023 | 1 | 0 |
| 3107 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.314 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 3115 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.183 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 3137 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.095 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 3240 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
| 3246 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
| 3254 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
| 3263 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.314 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 3285 | species_absent | group_bec (32) | 94 | 94 | 94 | 1.315 | 0.956 | 147 | 0.040 | 0.035 | 1 | 1 |
| 3387 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
| 3393 | species_absent | group_bec (59) | 123 | 123 | 123 | 0.816 | 1.011 | 131 | 0.119 | 0.000 | 1 | 1 |
