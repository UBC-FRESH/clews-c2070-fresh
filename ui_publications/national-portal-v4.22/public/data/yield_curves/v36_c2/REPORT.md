# BC v3.6 C2 front-end splice (485 UIDs)

**Scope.** v3.6 fixes the v3.5 C1 sharp corner. The raw RSYC backend is kept
exactly for `a >= T`; a smooth one-inflection front end is joined at `T` with a
one-year quintic patch so that **value, first derivative and second derivative**
all match the raw backend. `T` is the verified v3.3 per-stand-type CMAI target:
selected-SI VDYP for `same_stratum` / `same_zone_pool`, and the species × BEC /
group × BEC / province VDYP median for `donor_composite` / `species_absent`.
No target is taken from the raw curve.

**Status.** Build complete. 485/485 curves; runtime
10.58 s. `ruff`: pass; `py_compile`: pass.
Independent verification: verified.

**Commands.**

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v36_c2/10_build.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v36_c2/20_report.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v36_c2/40_verify.py
.venv/bin/ruff check tmp/bc_all/v3/v36_c2/{lib_v36.py,10_build.py,20_report.py,40_verify.py}
.venv/bin/python -m py_compile tmp/bc_all/v3/v36_c2/{lib_v36.py,10_build.py,20_report.py,40_verify.py}
```

## Verdict at a glance

- **485/485** curves built. **485/485** have the exact annual CMAI target `T`;
  **0** curves have CMAI 2, 20 or 24.
- **485/485** preserve the raw RSYC backend exactly for every `a >= T`
  (maximum absolute difference **0.0**). **0/485** total curves are raw
  identical.
- **485/485** are exact C1 at `T` **and 485/485 are exact C2 at `T`** against
  the defined raw curvature. v3.5 had C1 exact 464/485 and C2 0/485; the 21
  negative-slope rows are now matched, not forced to slope zero.
- **485/485** front ends have exactly one inflection, `f(1)=0`, are monotone at
  the annual grain, below the raw early curve, and below the annual MAI cap.
  The 21 negative-slope rows have a small terminal decline inside the patch.
- **469/485** meet the total inflection budget of 3 (front end 1 + raw-backend
  structural inflections). **16/485** remain explicitly shape-limited because
  the raw backend itself has 3–4 structural inflections; the backend was not
  altered. Maximum total count: **5**; p95:
  **3.0**.
- **485/485** have one volume peak.
- **429/485** pass `V200/V100 <= 1.5`; **56** fail, of which **15** are
  mathematically infeasible under the CMAI cap. **432/485** pass the
  v3.3-compatible post-CMAI decline gate; **373/485** pass the stronger
  `V200 < V(T)` check.
- **469/485** are smooth, **407/485** are plausible, and
  **57/485** carry a backend-contract
  conflict flag. The raw backend MAI conflict is **0/485**.
- Late-behaviour and raw-backend shape limits are inherited from the exact raw
  backend. v3.6 does not refit, smooth, or substitute the backend.

## 1. Construction

For each UID the splice is:

```text
v(a) = raw(a)                                      for a >= T
f(a) = base(a)                                     for a < T-1
f(a) = one-year quintic patch                      for T-1 <= a < T
f(T) = raw(T), f'(T) = raw'(T), f''(T) = raw''(T)
```

- **Base front end.** A smooth power-plus-curvature base supplies the annual
  volume/MAI shape and stays below the annual MAI cap. The base is C-infinity.
- **C2 patch.** On the final year `[T-1, T]` a quintic matches the base value,
  slope and curvature at `T-1`, and matches the raw value, slope and curvature
  at `T`. Annual front-end values for ages `1..T-1` are unchanged from the
  base; the patch fixes only the sub-annual join.
- `f(1)=0`. The raw age-1 total is **not** used as a level anchor.
- The front end is C2 on `[1,T]`; the assembled curve is C2 at `T` because
  `f''(T) = raw''(T)`.
- C1 value gap max: **5.68e-14**; C1 slope gap
  max: **7.11e-15**; C2 curvature gap max:
  **4.47e-14**; patch left-join gap max:
  **0.00e+00**.
- Negative raw slope: **21/485** rows. They are
  matched exactly (`d_raw < 0`), with a terminal decline inside the patch; the
  annual front end still peaks at `T-1`, so the curve keeps one volume peak.
- **Dense monotonicity where possible:** **464/464**
  non-negative-slope rows are monotone on a 4000-point grid. The 21 negative
  rows decline only inside the final patch.
- The annual MAI gate is `f(a)/a <= V(T)/T` for every integer `a < T`. As in
  v3.5, an exact C1/C2 join with `raw'(T) < V(T)/T` cannot satisfy the same
  inequality in the continuous limit immediately below `T`; the annual grain
  is the model grain and is enforced exactly. The one-year patch is the longest
  window compatible with the annual MAI cap.
- **Raw curvature definition.** The annual RSYC values are quantised to
  0.1 m³. The three-point second difference is quantisation-noisy (190
  negative, 176 positive, 119 zero of 485 in the v3.3 target set). The stable
  raw curvature used here is the second derivative of a local least-squares
  quadratic fit over `T ± 8` years. It is negative for all 485 rows (range
  -0.0716 to -0.000026). The
  three-point value is a diagnostic only; its maximum gap from `c_fit` is
  **0.192** (median
  **0.064**). Matching the quantised
  three-point value would create spurious curvature sign changes and violate
  the one-inflection gate.
- The curvature transition is necessarily rapid in the final year because the
  raw backend slope at `T` is small while the annual MAI cap requires the front
  end to stay below the cap. The curve is C2; the volume curve has no corner or
  ripple. A longer patch either lifts the curve above the annual MAI cap or
  adds a second inflection.

## 2. Targets

- Target range: **61–160 y**;
  median **104 y**.
- Prior mix: **{'group_bec': 122, 'group_province': 124, 'selected_si_vdyp': 194, 'species_bec': 45}**.
- Prior n: minimum **2**, median
  **12**. Two rows have `n < 3` and carry
  `target_prior_n_lt_3`.
- **0** targets are raw CMAI ages; **0** targets are 2/20/24. The target policy
  is exactly the v3.3 policy.

| target prior | rows |
|---|---|
| group_bec | 122 |
| group_province | 124 |
| selected_si_vdyp | 194 |
| species_bec | 45 |

## 3. Curve gates

| gate | pass | fail | note |
|---|---|---|---|
| CMAI equals target T | 485 | 0 | annual argmax V/a |
| CMAI not 2/20/24 | 485 | 0 | all-age CMAI |
| Raw backend exact a≥T | 485 | 0 | max |diff| = 0.0 |
| Front end one inflection | 485 | 0 | 4000-point grid |
| C1 exact at T | 485 | 0 | value and slope |
| C2 exact at T | 485 | 0 | curvature; smooth c_fit |
| Front end monotone annual | 485 | 0 | negative-slope rows decline only in the patch |
| Front end f(1)=0 | 485 | 0 | stated construction |
| Front end below raw early | 485 | 0 | annual ages 1..T-1 |
| Total inflections ≤3 | 469 | 16 | front 1 + backend structural |
| One volume peak | 485 | 0 | σ=5, boundary peak included |
| V200/V100 ≤ 1.5 | 429 | 56 | 15 infeasible under MAI cap |
| Decline after CMAI | 432 | 53 | v3.3-compatible gate |
| Strict V200 < V(T) | 373 | 112 | stronger late check |
| Smooth (all shape gates) | 469 | 16 | front + backend + one peak |
| Plausible (smooth + late + prior) | 407 | 78 | all primary gates |

`smooth` requires the front-end checks (one inflection, C1, C2, below raw,
below MAI cap), total components ≤3, assembled σ=5 count ≤3, and one volume
peak. `plausible` additionally requires the exact target, zero 2/20/24,
`V200/V100 <= 1.5`, the lenient decline gate, and prior n ≥ 3.

## 4. Inflection audit

| metric | min | median | p95 | max | >3 |
|---|---|---|---|---|---|
| front_infl | 1 | 1.000 | 1.000 | 1 | 0 |
| backend_infl | 1 | 2.000 | 2.000 | 4 | 3 |
| total_infl | 2 | 3.000 | 3.000 | 5 | 16 |
| assembled_infl | 1 | 2.000 | 2.000 | 4 | 4 |

Total-inflection distribution: **{'2': 87, '3': 382, '4': 13, '5': 3}**.
Assembled σ=5 distribution: **{'1': 36, '2': 433, '3': 12, '4': 4}**.

The 16 rows above the total budget are:

`1792, 2127, 2659, 2689, 2942, 3093, 3140, 3239, 3250, 3265, 3266, 3405, 3507, 3597, 3598, 3599`

All 16 are `shape_limited`; their front ends are still one-inflection and their
CMAI is exact. The excess comes from the raw backend's own structural
inflections. The four rows with the assembled σ=5 count also above 3 are
`2127, 2689, 3239, 3599`.

## 5. C2 splice and curvature

- **C1 exact:** **485/485**. Maximum value gap
  **5.68e-14**, maximum slope gap
  **7.11e-15**.
- **C2 exact:** **485/485**. Maximum curvature gap
  **4.47e-14**, maximum patch left-join gap
  **0.00e+00**.
- **Negative-slope rows:** **21/485**, all
  matched. Terminal decline rows: **21/485**.
- **Dense monotonicity:** **464/464**
  non-negative-slope rows monotone on a 4000-point grid; the negative rows
  decline only in the final patch.
- **v3.5 comparator:** C1 exact **464/485**, C2 exact **0/485**. The 21 v3.5
  C1 failures are exactly the negative-slope rows; v3.6 matches them.
- See `plots/c2_splice_examples.png` and
  `plots/c2_curvature_examples.png`.

## 6. Backend conflicts and data limits

### 6.1 The exact step-2 check

The required check is: for every `a > T`, is `raw(a)/a <= raw(T)/T`? The
maximum backend MAI ratio is **0.995099** at UID
**3598**. Rows with
`backend_mai_conflict`: **0/485**. The raw
backend never prevents `V(T)/T` from being the global MAI maximum.

### 6.2 Broader splice-contract conflicts

The broader flag covers no post-CMAI decline and the raw-backend inflection
budget. C1 is no longer a conflict in v3.6.

| reason | rows |
|---|---|
| (none) | 428 |
| inflection_budget_gt_3 | 4 |
| no_post_cmai_decline | 41 |
| no_post_cmai_decline;inflection_budget_gt_3 | 12 |

- **No post-CMAI decline (53):**
  `1363, 1412, 1459, 1695, 1792, 2019, 2105, 2124, 2125, 2407, 2424, 2425, 2649, 2651, 2658, 2659, 2675, 2676, 2691, 2692, 2918, 2919, 2926, 2927, 2941, 2942, 3092, 3093, 3101, 3102, 3110, 3117, 3118, 3139, 3140, 3242, 3243, 3250, 3251, 3265, … (53 total)`.
- **Inflection budget (16):**
  `1792, 2127, 2659, 2689, 2942, 3093, 3140, 3239, 3250, 3265, 3266, 3405, 3507, 3597, 3598, 3599`.
- **`V200/V100 > 1.5` (56):**
  `1145, 1459, 2105, 2407, 2425, 2649, 2659, 2676, 2692, 2905, 2906, 2907, 2909, 2918, 2919, 2927, 2942, 3030, 3032, 3034, 3092, 3093, 3098, 3099, 3101, 3102, 3105, 3110, 3118, 3140, 3235, 3242, 3243, 3248, 3250, 3251, 3265, 3266, 3287, 3288, … (56 total)`.
- **`V200/V100` infeasible even at the cap (15):**
  `2659, 2676, 2692, 2905, 3030, 3034, 3093, 3102, 3250, 3377, 3379, 3384, 3390, 3404, 3405`.
- **Post-CMAI surge >5% in the five years after T:**
  **0**. A gradual volume rise after the MAI
  CMAI is normal; the C2 splice produces no jump.

### 6.3 Data-limit flags

| data-limit flags | rows |
|---|---|
| (none) | 349 |
| inflection_budget_gt_3 | 4 |
| no_post_cmai_decline | 15 |
| no_post_cmai_decline;inflection_budget_gt_3 | 1 |
| target_prior_n_lt_3 | 1 |
| v200_at_or_above_vT | 58 |
| v200_at_or_above_vT;target_prior_n_lt_3 | 1 |
| v200_v100_gt_1p5 | 13 |
| v200_v100_gt_1p5;no_post_cmai_decline | 21 |
| v200_v100_gt_1p5;no_post_cmai_decline;inflection_budget_gt_3 | 7 |
| v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap | 6 |
| v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline | 5 |
| v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 | 4 |

`136` rows carry at least one explicit data-limit
flag.

## 7. The 8 hard cases

| UID | species | BEC | T | prior n | CMAI | d | c_fit | C2 | V100/raw | V(T)/V100 | V200/V100 | decline | total infl | conflict | data limits |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2906 | BROADLEAF | ESSF | 152 | 3 | 152 | -0.0500 | -0.0020 | yes | 0.495 | 2.032 | 1.991 | yes | 2 |  | v200_v100_gt_1p5 |
| 3093 | PICE.MAR | BWBS | 148 | 3 | 148 | 0.1000 | -0.0004 | yes | 0.590 | 1.846 | 1.950 | no | 4 | no_post_cmai_decline;inflection_budget_gt_3 | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 |
| 3101 | PICE.GLA | SWB | 144 | 3 | 144 | 0.1000 | -0.0035 | yes | 0.568 | 1.817 | 1.846 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;no_post_cmai_decline |
| 3102 | PICE.MAR | SWB | 144 | 3 | 144 | 0.1500 | -0.0021 | yes | 0.618 | 1.751 | 1.859 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline |
| 3250 | PICE.GLA | BWBS | 150 | 3 | 150 | 0.0000 | -0.0005 | yes | 0.526 | 1.967 | 1.995 | no | 4 | no_post_cmai_decline;inflection_budget_gt_3 | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 |
| 3390 | PICE.MAR | BWBS | 145 | 3 | 145 | 0.1500 | -0.0010 | yes | 0.614 | 1.766 | 1.872 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline |
| 3404 | PICE.GLA | SWB | 155 | 3 | 155 | 0.0000 | -0.0011 | yes | 0.498 | 2.077 | 2.101 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline |
| 3405 | PICE.MAR | SWB | 145 | 3 | 145 | 0.1000 | -0.0004 | yes | 0.608 | 1.782 | 1.891 | no | 4 | no_post_cmai_decline;inflection_budget_gt_3 | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 |

All eight are `same_stratum` selected-SI rows with targets 144–155 y and prior
n=3. Seven of eight have no post-CMAI decline in the exact raw backend. All
eight have `V200/V100 > 1.5`; six are mathematically infeasible under the CMAI
cap, and the other two fail because the annual-grain front end must stay below
the cap. Each is C2 exact. The panels are in `plots/hard_cases.png`.

## 8. Donor rows

| group | prior | n | T median | prior n median | V100/raw median | V200/V100 median | V200 pass | decline pass | smooth | plausible | conflict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| donor_composite | group_bec | 39 | 98.000 | 12.000 | 1.000 | 1.012 | 35 | 37 | 39 | 33 | 2 |
| donor_composite | group_province | 124 | 104.000 | 234.000 | 0.946 | 1.027 | 114 | 118 | 120 | 113 | 7 |
| donor_composite | species_bec | 34 | 96.000 | 7.500 | 1.000 | 0.990 | 32 | 34 | 34 | 32 | 0 |
| species_absent | group_bec | 83 | 106.000 | 59.000 | 0.919 | 1.077 | 80 | 83 | 82 | 79 | 1 |
| species_absent | species_bec | 11 | 104.000 | 12.000 | 0.946 | 0.990 | 11 | 11 | 11 | 11 | 0 |
| TOTAL | all | 291 | 104.000 | 45.000 | 0.944 | 1.045 | 272 | 283 | 286 | 268 | 10 |

The donor/species-absent block is **291 rows**. It uses the species × BEC
median where available (45 rows), then group × BEC (122), then province group
(124). Prior and n are on every row. The donor example panels are in
`plots/donor_examples.png`.

## 9. Comparators

| curve | n | strict | plausible | all-age true max | decline | V200 pass | CMAI 2/20/24 | raw identical | C1 | C2 | CMAI gap med | V100/raw med | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| raw RSYC | 485 | 0 | 0 | 0 | 371 | 485 | 429 | 485 | n/a | n/a | 84.000 | 1.000 | verified comparator columns |
| v3.1 | 485 | 132 | 104 | 155 | 403 | 462 | 299 | 330 | n/a | n/a | 74.000 | 1.000 | verified comparator columns |
| v3.2 | 485 | 194 | 91 | 126 | 402 | 456 | 220 | 248 | n/a | n/a | 49.000 | 1.000 | verified comparator columns |
| v3.3 | 485 | 485 | 424 | 485 | 485 | 485 | 0 | 0 | n/a | n/a | 0.000 | 0.973 | verified comparator columns |
| v3.5 C1 splice (rejected) | 485 | 413 | 396 | 485 | 432 | 429 | 0 | 0 | 464 | 0 | 0.000 | 0.945 | rejected comparator: C1 corner |
| v3.4 global refit | 485 | 475 | 432 | 485 | 485 | 475 | 0 | 0 | n/a | n/a | 0.000 | 1.019 | verified v3.4 comparator metrics |
| v3.6 C2 splice | 485 | 413 | 407 | 485 | 432 | 429 | 0 | 0 | 485 | 485 | 0.000 | 0.945 | built v3.6 C2 splice |

- **v3.5 C1 splice is the rejected comparator.** It reaches the targets but is
  C1 exact only 464/485 and C2 exact 0/485. Its 21 C1 failures are the negative
  slope rows. v3.6 is C1/C2 exact 485/485.
- **v3.4 global refit** is now available as a comparator; it is a whole-curve
  refit (strict 475, plausible 432), not the required splice.
- **v3.3** reaches 485/485 strict and 424/485 plausible by changing the whole
  curve; v3.6 deliberately preserves the raw backend and inherits the late
  failures. **v3.1** 132/104, **v3.2** 194/91, **raw** 0/0.

## 10. Raw backend preservation and evidence

- Raw backend exact: **485/485**. Maximum absolute
  difference for `a >= T`: **0.0**. The check is bit-for-bit
  (`np.array_equal`), not a tolerance comparison.
- Whole-curve raw identical: **0/485**.
- Front-end MAI margin minimum: **3.245e-05**.
  Front-end raw gap maximum: **-0.1** (negative
  means below raw).
- **Outputs.**
  - `v36_curves.json` — 485 × 200 annual curves, targets, patch parameters.
  - `metrics.csv` — per-row target, CMAI, d, c_fit, c_central, C1/C2 gaps,
    inflections, V100/raw, V(T)/V100, V200/V100, decline, smoothness, conflicts,
    data limits, prior and n.
  - `verification.json` — independent recheck, input hashes, ruff/py_compile.
  - `plots/` — C2 splice examples, C2 curvature examples, hard cases, donor
    examples, inflection histogram, curvature-at-T, raw-backend preservation,
    backend-conflict cases, dashboard.
  - `backend_conflicts.csv`, `data_limits.csv`, `hard_cases.csv`,
    `donor_summary.csv`, `comparators.csv`, `inflection_summary.csv`.

**Caveats.**

1. **Raw curvature is a stable estimate.** Matching the quantised three-point
   second difference would introduce spurious curvature sign changes. The
   C2 target is the local-quadratic curvature over `T ± 8` years; the
   three-point gap is reported per row.
2. **Rapid but continuous curvature.** The one-year patch is the longest window
   compatible with the annual MAI cap. The volume curve is C2 with no corner or
   ripple; curvature necessarily changes rapidly in the final year. A gentler
   curvature transition would require relaxing the annual MAI cap or the exact
   raw endpoint curvature.
3. **Late limits are inherited.** `V200/V100`, post-CMAI decline, and some
   inflection-budget failures come from the exact raw backend. They are flagged
   per row and are not repaired by the splice.
4. **No portal publish and no writes outside v3.6.** The portal page is a
   separate step after the curves are inspected. No v3.1/v3.2/v3.3/v3.4/v3.5,
   data, or model tree was written.
