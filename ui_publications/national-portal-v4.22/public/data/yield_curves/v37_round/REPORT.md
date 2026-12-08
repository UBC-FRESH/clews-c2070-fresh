# BC v3.7 rounded transition (485 UIDs)

**Status.** Built 485/485 curves; runtime 7.84 s.
`ruff`: pass; `py_compile`: pass; independent verification: verified.

**Construction.** Raw RSYC backend exact for `a >= T`. The v3.6 front-end
base is kept in shape and scaled by a level factor λ; on `[T-w, T]` a C3
smoothstep blend joins the scaled base to the terminal quadratic
`V(T) + raw'(T)(a-T) + 0.5 raw''(T)(a-T)^2`. The blend matches base value,
slope, curvature and third derivative at `T-w`, and raw value/slope/curvature
at `T`. It is C2 at `T`; raw values after `T` are untouched.

**The blocker/tradeoff.** The annual MAI cap does not permit a longer
transition at the v3.6 front-end level. A window sweep with the front-end level
searched down to λ=0.30 found:

| window | rows with a cap/CMAI-feasible level |
|---|---|
| 5 y | 485/485 |
| 10 y | 0/485 |
| 15 y | 0/485 |
| 20 y | 0/485 |

Only **w=5 years** is feasible. The selected window is therefore **5 years for
485/485 rows**. Longer windows (10/15/20 y) are infeasible at any tested
front-end level; they cannot keep `T` as the global annual CMAI under the MAI
cap. This is the fundamental window/MAI-cap tradeoff.

The price of the 5-year round-over is a lower front end: selected λ is
**0.64–0.84**
(median **0.73**). Median V100/raw falls to
**0.701** (v3.6 ~0.95), and V200/V100
failures rise from **56** in v3.6 to
**164** in v3.7. The raw backend's own late flags are
unchanged: **53 decline** failures and **16** raw-backend structural-inflection
rows remain. The extra V200 failures are a front-end-level tradeoff, not a
backend refit.

## Verdict

- **485/485** exact target CMAI; **485/485** zero at CMAI 2/20/24.
- **485/485** raw backend exact (max diff 0.0); **0/485** whole curves raw-identical.
- **485/485** C2 exact at `T`; **485/485** pass the curvature-rate gate (`max|f'''| ≤ 0.60 × v3.6`).
- Curvature rate: v3.6 median **45.91**, v3.7 median **20.66**; ratio median **0.454**, max **0.468**.
- **469/485** total inflections ≤3; **16/485** raw-backend shape-limited (max 5). **16/485** remain the backend's.
- **321/485** pass `V200/V100 ≤1.5`; **164** fail. **432/485** pass the v3.3-compatible decline gate; **53** fail.
- **469/485** smooth; **308/485** plausible.
- **0** curves have more than one volume peak.

## Window sweep

| window w (y) | cap/CMAI feasible rows |
|---|---|
| 5 | 485 |
| 10 | 0 |
| 15 | 0 |
| 20 | 0 |

All 485 selected rows use **w=5**. No row selected 10/15/20 because the cap
sweep found zero feasible levels at those windows. The 5-year blend is C3 on
the front-end side and C2 at `T`; it removes the v3.6 one-year corner at the
cost of the level reduction above.

## Flags

- **16 raw-backend structural inflections:** `1792, 2127, 2659, 2689, 2942, 3093, 3140, 3239, 3250, 3265, 3266, 3405, 3507, 3597, 3598, 3599`. Unchanged; raw backend not altered.
- **53 no-post-CMAI-decline rows:** same raw-backend set as v3.6. Unchanged.
- **56 v3.6 V200/V100 failures** are the raw-backend late-shape set; v3.7 reports **164** total V200 failures because the 5-year level reduction lowers V100. The extra 108 are explicitly a front-end-level tradeoff, not backend changes.
- **16/53/56** are reported here as the inherited raw-backend flags; they are not refit.

## The 8 hard cases

| UID | species | BEC | T | w | λ | jerk ratio | corner-free | V100/raw | V200/V100 | decline | C2 | total infl |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2906 | BROADLEAF | ESSF | 152 | 5 | 0.800 | 0.449 | yes | 0.396 | 2.489 | yes | yes | 2 |
| 3093 | PICE.MAR | BWBS | 148 | 5 | 0.830 | 0.449 | yes | 0.489 | 2.350 | no | yes | 4 |
| 3101 | PICE.GLA | SWB | 144 | 5 | 0.800 | 0.460 | yes | 0.455 | 2.307 | no | yes | 2 |
| 3102 | PICE.MAR | SWB | 144 | 5 | 0.830 | 0.459 | yes | 0.513 | 2.240 | no | yes | 2 |
| 3250 | PICE.GLA | BWBS | 150 | 5 | 0.800 | 0.456 | yes | 0.421 | 2.493 | no | yes | 4 |
| 3390 | PICE.MAR | BWBS | 145 | 5 | 0.830 | 0.465 | yes | 0.510 | 2.256 | no | yes | 2 |
| 3404 | PICE.GLA | SWB | 155 | 5 | 0.810 | 0.450 | yes | 0.404 | 2.594 | no | yes | 2 |
| 3405 | PICE.MAR | SWB | 145 | 5 | 0.830 | 0.448 | yes | 0.505 | 2.278 | no | yes | 4 |

All eight use w=5 and are C2/corner-free. Seven of eight still have no
post-CMAI decline in the exact raw backend. V200/V100 is 2.24–2.59 because the
front end is lowered to keep the MAI cap with the longer transition.

## Donor rows

| group | prior | n | T median | λ median | V100/raw median | V200/V100 median | V200 pass | decline pass | smooth | plausible |
|---|---|---|---|---|---|---|---|---|---|---|
| donor_composite | group_bec | 39 | 98.000 | 0.730 | 1.000 | 1.012 | 34 | 37 | 39 | 32 |
| donor_composite | group_province | 124 | 104.000 | 0.730 | 0.701 | 1.385 | 80 | 118 | 120 | 79 |
| donor_composite | species_bec | 34 | 96.000 | 0.730 | 1.000 | 0.990 | 25 | 34 | 34 | 25 |
| species_absent | group_bec | 83 | 106.000 | 0.740 | 0.680 | 1.456 | 49 | 83 | 82 | 48 |
| species_absent | species_bec | 11 | 104.000 | 0.730 | 0.701 | 1.369 | 10 | 11 | 11 | 10 |

The donor/species-absent block is 291 rows; the 5-year level reduction
dominates its V100/V200 tradeoff.

## Comparators

| curve | n | strict | plausible | C1 | C2 | V200 pass | decline | raw identical | status |
|---|---|---|---|---|---|---|---|---|---|
| v3.6 C2 one-year patch | 485 | 413 | 407 | 485 | 485 | 429 | 432 | 0 | one-year corner comparator |
| v3.4 global refit | 485 | 475 | 432 | n/a | n/a | 475 | 485 | 0 | whole-curve refit comparator |
| v3.7 rounded transition | 485 | 313 | 308 | 485 | 485 | 321 | 432 | 0 | built v3.7 rounded transition |

- **v3.6** is the one-year corner comparator: C1/C2 485/485 but a one-year
  curvature-rate corner (jerk median 45.9).
- **v3.4** is the whole-curve global refit comparator (475/432), not the
  required splice.
- **v3.7** is the 5-year rounded construction: C1/C2 485/485, corner-free
  485/485, but strict/plausible 313/308 because of the front-end-level V200
  tradeoff.

## Inflection audit

Total distribution: **{'2': 87, '3': 382, '4': 13, '5': 3}**.
Assembled σ=5 distribution: **{'1': 36, '2': 433, '3': 12, '4': 4}**.

## Evidence and caveats

- `v37_curves.json`, `metrics.csv`, `plots/`, `verification.json`.
- Plots: `transition_examples.png` (zoom T±20), `curvature_rate.png`,
  `hard_cases.png`, `inflection_histogram.png`, `backend_preservation.png`,
  `window_sweep.png`.
- **Longer windows are cap-infeasible.** The sweep is explicit: w=10/15/20
  have 0/485 cap/CMAI-feasible rows even with λ down to 0.30. The 5-year
  window is the shortest and only feasible rounded transition.
- **The 5-year round-over requires a lower front end.** This is the reported
  window/MAI-cap tradeoff, not a hidden backend change. The raw backend after
  `T` is exact.
- No portal publish; no writes outside `tmp/bc_all/v3/v37_round/`.
