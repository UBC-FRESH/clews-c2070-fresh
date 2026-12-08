# BC v3.5 front-end splice (485 UIDs)

**Scope.** The v3.5 construction keeps the raw RSYC curve exactly for
`a >= T` and replaces only the early volume/MAI with a new smooth,
one-inflection front end for `a < T`. `T` is the verified v3.3 per-stand-type
CMAI target: selected-SI VDYP for `same_stratum` / `same_zone_pool`, and the
species × BEC / group × BEC / province VDYP median for `donor_composite` /
`species_absent`. No target is taken from the raw curve.

**Status.** Build complete. 485/485 curves; runtime
6.11 s. `ruff`: pass; `py_compile`: pass.
Independent verification: verified.

**Commands.**

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v35_splice/10_build.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v35_splice/20_report.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v35_splice/40_verify.py
.venv/bin/ruff check tmp/bc_all/v3/v35_splice/{lib_v35.py,10_build.py,20_report.py,40_verify.py}
.venv/bin/python -m py_compile tmp/bc_all/v3/v35_splice/{lib_v35.py,10_build.py,20_report.py,40_verify.py}
```

## Verdict at a glance

- **485/485** curves built. **485/485** have the exact annual CMAI target `T`;
  **0** curves have CMAI 2, 20 or 24.
- **485/485** preserve the raw RSYC backend exactly for every `a >= T`
  (maximum absolute difference **0.0**). **0/485** total curves are raw
  identical; the front end is new for every row.
- **485/485** front ends are monotone, C2, `f(1)=0`, below the raw early curve,
  and below the MAI cap `raw(T)/T · a`. Each contributes exactly **one**
  inflection.
- **469/485** curves meet the total inflection budget of 3 (front end 1 +
  raw-backend structural inflections). **16/485** are shape-limited because the
  raw backend itself has 3–4 structural inflections; the backend was not
  altered. Maximum total count: **5**; p95:
  **3.0**.
- **485/485** have one volume peak.
- **464/485** have an exact C1 splice. **21/485** have a negative raw slope at
  `T`; a monotone front end cannot match a negative terminal slope, so the
  front end uses slope 0 and the row is flagged `c1_negative_raw_slope`.
- **429/485** pass `V200/V100 <= 1.5`; **56** fail, of which **15** are
  mathematically infeasible under the CMAI cap. **432/485** pass the
  v3.3-compatible post-CMAI decline gate; **373/485** pass the stronger
  `V200 < V(T)` check.
- **469/485** are smooth, **396/485** are plausible (smooth plus late gates and
  prior n ≥ 3), and **78/485** carry a
  backend-contract conflict flag. The exact raw backend MAI conflict
  (`backend_conflict`) is **0/485**: no `a > T` has `V(a)/a > V(T)/T`.
- These late-behaviour and shape limits are inherited from the exact raw
  backend. v3.5 does not refit, smooth, or substitute the backend.

## 1. Construction

For each UID the splice is:

```text
v(a) = raw(a)                                      for a >= T
v(a) = s0·(a−1) + B·(a−1)²/2 − A·D(a)              for a < T
D(a) = ∫₁ᵃ (a−t)·exp(−((T−t)/W)²) dt
f''(a) = B − A·exp(−((T−a)/W)²)
```

- `W = 0.75` years. `A` and `B` are solved so
  that `f(T) = raw(T)` and `f'(T) = raw'(T)` when `raw'(T) >= 0`.
  `raw'(T)` is the symmetric annual central difference
  `(raw(T+1) − raw(T−1))/2`; the backward and forward differences are also
  carried in `metrics.csv`.
- `s0` is chosen as large as possible in `[0, V(T)/T]` subject to the annual
  gates. It reaches the MAI-cap margin on every row; the minimum absolute
  margin to `V(T)/T` is **3.245e-05**.
- `f(1) = 0`. The raw age-1 total is **not** used as a level anchor.
- `f''` is continuous and has exactly one zero on `(1,T)`: the front end is
  C-infinity on `[1,T]` and contributes exactly one inflection.
- The splice at `T` is C1 (value and first derivative), not C2, because the raw
  backend is preserved exactly. Raw backend curvature is not modified.
- The annual MAI gate is `f(a)/a <= V(T)/T` for every integer `a < T`. A C1
  join with `raw'(T) < V(T)/T` cannot satisfy the same inequality in the
  continuous limit immediately below `T`; this is a mathematical property of
  the required C1 splice. The construction enforces the annual grain used by
  the model and reports the caveat here rather than hiding it.

**Front-end inflection.** `f''(a)=0` at
`a = T − W·sqrt(ln(A/B))`. `A > B > 0` on every row, so the root is interior
and lies 1.63–1.78 years below `T` (median 1.72 years). The build also counts
sign changes on a 4000-point grid; all 485 return one.

**Inflection counting.** The raw RSYC values are quantized to 0.1 m³, so raw
annual second differences contain quantisation flips that are not structural
inflections. The reported backend count is the number of second-derivative sign
changes of the backend after a Gaussian σ=5 year filter. The total is
`front end (1) + backend structural`. The assembled-curve σ=5 count is also
reported as a cross-check. The unsmoothed raw count is not used as a gate.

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
| Front end one inflection | 485 | 0 | analytic + 4000-point grid |
| Front end C2 | 485 | 0 | curvature jump check |
| Front end monotone | 485 | 0 | dense grid |
| Front end f(1)=0 | 485 | 0 | stated construction |
| Front end below raw early | 485 | 0 | annual ages 1..T-1 |
| Total inflections ≤3 | 469 | 16 | front 1 + backend structural |
| One volume peak | 485 | 0 | σ=5, boundary peak included |
| C1 splice exact | 464 | 21 | 21 raw slopes < 0 at T |
| V200/V100 ≤ 1.5 | 429 | 56 | 15 infeasible under MAI cap |
| Decline after CMAI | 432 | 53 | v3.3-compatible gate |
| Strict V200 < V(T) | 373 | 112 | stronger late check |
| Smooth (all shape gates) | 469 | 16 | front + backend + one peak |
| Plausible (smooth + late + prior) | 396 | 89 | all primary gates |

The shape gate is deliberately conservative: a curve is `smooth` only if the
front end passes all front-end checks, the total inflection budget is ≤3, the
assembled count is ≤3, and there is one volume peak. `plausible` additionally
requires the exact target, zero 2/20/24, `V200/V100 <= 1.5`, the lenient decline
gate, an exact C1 splice, and prior n ≥ 3.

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

## 5. Backend conflicts and data limits

### 5.1 The exact step-2 check

The required check is: for every `a > T`, is `raw(a)/a <= raw(T)/T`? The
maximum backend MAI ratio is **0.995099** at UID
**3598**. Rows with `backend_mai_conflict`:
**0/485**. The raw backend never
prevents `V(T)/T` from being the global MAI maximum.

### 5.2 Broader splice-contract conflicts

The notes also require flagging a backend that breaks C1, prevents decline, or
pushes total inflections above 3. The broader flag is
`backend_contract_conflict`; the exact step-2 flag above remains
`backend_conflict`.

| reason | rows |
|---|---|
| (none) | 407 |
| c1_negative_raw_slope | 21 |
| inflection_budget_gt_3 | 4 |
| no_post_cmai_decline | 41 |
| no_post_cmai_decline;inflection_budget_gt_3 | 12 |

- **C1 negative raw slope (21):**
  `767, 801, 1121, 1149, 1369, 1418, 1426, 1769, 2100, 2129, 2905, 2906, 2909, 3030, 3032, 3034, 3089, 3098, 3377, 3379, 3384`.
  These rows have `raw'(T) < 0` (raw volume already declining at `T`). The
  front end is monotone and ends with slope 0; the raw backend continues
  negative. This is a C1 join failure, not a front-end shape failure.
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
  CMAI is normal; the C1 splice produces no jump.

### 5.3 Data-limit flag counts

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
flag. The flags are additive; the table above shows the exact combinations.
The dominant material limits are `v200_v100_gt_1p5`, `no_post_cmai_decline`, and
`inflection_budget_gt_3`. `v200_at_or_above_vT` marks rows where `V200 >= V(T)`
but the final step still declines, so the v3.3-compatible decline gate passes.

## 6. The 8 hard cases

| UID | species | BEC | T | prior n | CMAI | V100/raw | V(T)/V100 | V200/V100 | decline | total infl | conflict | data limits |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2906 | BROADLEAF | ESSF | 152 | 3 | 152 | 0.500 | 2.011 | 1.971 | yes | 2 | c1_negative_raw_slope | v200_v100_gt_1p5 |
| 3093 | PICE.MAR | BWBS | 148 | 3 | 148 | 0.590 | 1.846 | 1.950 | no | 4 | no_post_cmai_decline;inflection_budget_gt_3 | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 |
| 3101 | PICE.GLA | SWB | 144 | 3 | 144 | 0.568 | 1.817 | 1.846 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;no_post_cmai_decline |
| 3102 | PICE.MAR | SWB | 144 | 3 | 144 | 0.618 | 1.751 | 1.859 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline |
| 3250 | PICE.GLA | BWBS | 150 | 3 | 150 | 0.526 | 1.967 | 1.995 | no | 4 | no_post_cmai_decline;inflection_budget_gt_3 | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 |
| 3390 | PICE.MAR | BWBS | 145 | 3 | 145 | 0.614 | 1.766 | 1.872 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline |
| 3404 | PICE.GLA | SWB | 155 | 3 | 155 | 0.498 | 2.077 | 2.101 | no | 2 | no_post_cmai_decline | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline |
| 3405 | PICE.MAR | SWB | 145 | 3 | 145 | 0.608 | 1.782 | 1.891 | no | 4 | no_post_cmai_decline;inflection_budget_gt_3 | v200_v100_gt_1p5;v200_v100_infeasible_under_cmai_cap;no_post_cmai_decline;inflection_budget_gt_3 |

All eight are `same_stratum` selected-SI rows with targets 144–155 y and prior
n=3. Seven of eight have no post-CMAI decline in the exact raw backend. All
eight have `V200/V100 > 1.5`; six of the eight are mathematically infeasible
under the CMAI cap, and the other two fail because the annual-grain front end
must stay below the cap. The front end still reaches the target CMAI and
preserves the backend. The panels are in `plots/hard_cases.png`.

## 7. Donor rows

| group | prior | n | T median | prior n median | V100/raw median | V200/V100 median | V200 pass | decline pass | smooth | plausible | conflict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| donor_composite | group_bec | 39 | 98.000 | 12.000 | 1.000 | 1.012 | 35 | 37 | 39 | 33 | 6 |
| donor_composite | group_province | 124 | 104.000 | 234.000 | 0.946 | 1.027 | 114 | 118 | 120 | 112 | 9 |
| donor_composite | species_bec | 34 | 96.000 | 7.500 | 1.000 | 0.990 | 32 | 34 | 34 | 32 | 2 |
| species_absent | group_bec | 83 | 106.000 | 59.000 | 0.919 | 1.077 | 80 | 83 | 82 | 78 | 2 |
| species_absent | species_bec | 11 | 104.000 | 12.000 | 0.946 | 0.990 | 11 | 11 | 11 | 10 | 1 |
| TOTAL | all | 291 | 104.000 | 45.000 | 0.944 | 1.045 | 272 | 283 | 286 | 265 | 20 |

The donor/species-absent block is **291 rows**. It uses the species × BEC
median where available (45 rows), then group × BEC (122), then province group
(124). Prior and n are on every row. The donor example panels are in
`plots/donor_examples.png`.

## 8. Comparators

| curve | n | strict | plausible | all-age true max | decline | V200 pass | CMAI 2/20/24 | raw identical | CMAI gap med | V100/raw med | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| raw RSYC | 485 | 0 | 0 | 0 | 371 | 485 | 429 | 485 | 84.000 | 1.000 | verified comparator columns |
| v3.1 | 485 | 132 | 104 | 155 | 403 | 462 | 299 | 330 | 74.000 | 1.000 | verified comparator columns |
| v3.2 | 485 | 194 | 91 | 126 | 402 | 456 | 220 | 248 | 49.000 | 1.000 | verified comparator columns |
| v3.3 | 485 | 485 | 424 | 485 | 485 | 485 | 0 | 0 | 0.000 | 0.973 | verified comparator columns |
| v3.4 global refit | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | not available under tmp/bc_all/v3/v34 |
| v3.5 splice | 485 | 413 | 396 | 485 | 432 | 429 | 0 | 0 | 0.000 | 0.945 | built v3.5 splice |

- **v3.4** has no populated output under `tmp/bc_all/v3/v34`; it is recorded as
  unavailable. The notes already classify v3.4 as a comparator only: a global
  5-parameter refit, not the required splice.
- **v3.3** reaches 485/485 strict and 424/485 plausible by changing the whole
  curve. v3.5 deliberately does not; it preserves the raw backend and therefore
  inherits the late-behaviour failures.
- **v3.5** has 485/485 exact all-age CMAI and 0/485 raw-identical whole curves.
  Its 413/485 strict count is lower than v3.3 because `V200/V100` and decline
  are not repaired by the front end.
- **v3.1** 132/104, **v3.2** 194/91, **raw** 0/0 on the same target. The v3.2
  raw-identical count is 248, reproducing the known defect. The comparator
  CMAI 2/20/24 counts use the verified 20+ CMAI columns for raw/v3.1/v3.2/v3.3;
  the v3.5 column is the all-age annual CMAI and is zero.
- The v3.5 `plausible` column is the splice definition (smooth + exact target +
  backend preserved + `V200/V100` + decline + exact C1 + prior n ≥ 3). The
  v3.1/v3.2/v3.3 `plausible` columns use their original mature/late definitions,
  so the plausible counts are not strictly equivalent across versions.

## 9. Raw backend preservation and C1

- Raw backend exact: **485/485**. Maximum absolute
  difference for `a >= T`: **0.0**. The check is bit-for-bit
  (`np.array_equal`), not a tolerance comparison.
- Whole-curve raw identical: **0/485**.
- C1 exact: **464/485**. Maximum C1 slope gap:
  **0.150**.
- The 21 negative-slope rows are the only C1 failures. The front end uses
  `d_used = max(raw'(T), 0)`; the raw backend is untouched.
- See `plots/raw_backend_preservation.png` and
  `plots/backend_conflict_cases.png`.

## 10. Evidence and caveats

**Outputs.**

- `v35_curves.json` — 485 × 200 annual curves, targets, front parameters.
- `metrics.csv` — per-row target, CMAI, front/backend/total inflections,
  V100/raw, V(T)/V100, V200/V100, decline, smoothness, conflicts, data limits,
  prior and n.
- `verification.json` — independent recheck, input hashes, ruff/py_compile.
- `plots/` — hard cases, donor examples, front-end examples, front-end MAI,
  inflection histogram, raw-backend preservation, backend-conflict cases,
  dashboard.
- `backend_conflicts.csv`, `data_limits.csv`, `hard_cases.csv`,
  `donor_summary.csv`, `comparators.csv`, `inflection_summary.csv`.

**Caveats.**

1. **C1 versus the continuous MAI cap.** Every row has
   `raw'(T) < raw(T)/T`; a C1 join with the exact raw derivative cannot keep
   `f(a)/a <= raw(T)/T` in the continuous limit immediately below `T`. The
   annual-grain constraint is enforced on every integer age and the continuous
   caveat is stated rather than hidden. The terminal curvature cap resolves the
   annual gate.
2. **The front end is a capped near-linear MAI trajectory, not an observed
   S-curve.** The front end is the maximum annual-grain curve under the MAI cap
   and the raw-early ceiling. It is intentionally below the raw early volume.
3. **Raw quantisation.** The raw RSYC values are 0.1 m³-quantised. Structural
   inflections are counted after σ=5 smoothing; the unsmoothed count is not a
   gate.
4. **Late limits are inherited.** `V200/V100`, post-CMAI decline, and some
   inflection-budget failures come from the exact raw backend. They are flagged
   per row and are not repaired by the splice.
5. **No portal publish and no writes outside v3.5.** The portal page is a
   separate step after verification. No v3.1/v3.2/v3.3/v3.4, data, or model tree
   was written.
