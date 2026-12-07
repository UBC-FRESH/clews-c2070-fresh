# National RSYC front end v1

Generated 2026-12-07T08:29:42.577467+00:00.

## Scope

- Processed **3948** national tile x province x species cells from the
  national RSYC production library.
- Reused **485** BC and **674** QC accepted
  front-ended curves.
- Built **2789** new curves; **0** reached no
  candidate target and **0** failed.
- No portal, WS4, or chain integration is used.

## Front-end construction

`S(t)=6t^5-15t^4+10t^3` and
`g(a)=1-(1-s)(1-S((a/J)^p))` for `a<J`, with `g(a)=1` at and after `J`;
`chosen(a)=g(a)*raw(a)`. `J_base=argmax(raw)+1`; candidate `J` values are
`J_base` plus the 10-year grid from the first multiple of 10 at or above
`J_base` through 200. `p` is searched over 0.20-5.00 and `s`
over 0.00-0.95 with the accepted coarse/fine search.

Hard checks are raw backend exact at/after `J`, C2 at `J`, total inflections
2-3 (Gaussian sigma = 5 years), and a chosen CMAI age that is not 2, 20, or
24. Selection minimises `|chosen CMAI age - target|`; ties break on fewer
inflections, lower maximum annual `|second difference|`, and lower mature
delta. No curve is forced when the target is unreachable.

## Counts by province

| Province | Attempted | Reused BC | Reused QC | Built | Unreachable | Failed |
|---|---:|---:|---:|---:|---:|---:|
| AB | 300 | 0 | 0 | 300 | 0 | 0 |
| BC | 485 | 485 | 0 | 0 | 0 | 0 |
| MB | 285 | 0 | 0 | 285 | 0 | 0 |
| NB | 88 | 0 | 0 | 88 | 0 | 0 |
| NL | 265 | 0 | 0 | 265 | 0 | 0 |
| NS | 80 | 0 | 0 | 80 | 0 | 0 |
| NT | 434 | 0 | 0 | 434 | 0 | 0 |
| NU | 334 | 0 | 0 | 334 | 0 | 0 |
| ON | 470 | 0 | 0 | 470 | 0 | 0 |
| PE | 48 | 0 | 0 | 48 | 0 | 0 |
| QC | 674 | 0 | 674 | 0 | 0 | 0 |
| SK | 225 | 0 | 0 | 225 | 0 | 0 |
| YT | 260 | 0 | 0 | 260 | 0 | 0 |
| **Total** | **3948** | **485** | **674** | **2789** | **0** | **0** |

## Counts by species group

| Species group | Attempted | Reused BC | Reused QC | Built | Unreachable | Failed |
|---|---:|---:|---:|---:|---:|---:|
| conifer_mixed | 110 | 54 | 15 | 41 | 0 | 0 |
| deciduous | 555 | 65 | 93 | 397 | 0 | 0 |
| fir | 541 | 103 | 90 | 348 | 0 | 0 |
| larch | 547 | 57 | 93 | 397 | 0 | 0 |
| pine | 1174 | 124 | 205 | 845 | 0 | 0 |
| spruce | 1021 | 82 | 178 | 761 | 0 | 0 |

## Target construction

1. BC cells use the accepted BC 485 front-ended curve target where an exact
   `tile_id + species` mapping exists.
2. QC cells use the accepted QC 674 front-ended curve target where an exact
   `tile_id + species` mapping exists.
3. All other cells use `cmai_age_transformed` from the national transform
   metadata matched by `model_id + tile_id + province + species`, labelled
   `national_natural_transform_prior`.
4. Missing, non-finite, out-of-range, or 2/20/24 targets fall back to the
   median `cmai_age_transformed` for the same species group x ecozone, then
   species group, then the national median. Every fallback is labelled.

### Target sources

| Target source | Cells |
|---|---:|
| `accepted_bc_front_end` | 485 |
| `accepted_qc_front_end` | 674 |
| `national_natural_transform_prior` | 2789 |

### Target distribution by source

| Target source | n | min (y) | p10 (y) | median (y) | p90 (y) | max (y) | Distinct ages |
|---|---:|---:|---:|---:|---:|---:|---:|
| `accepted_bc_front_end` | 485 | 64 | 92 | 107 | 137 | 145 | 66 |
| `accepted_qc_front_end` | 674 | 42 | 55 | 65 | 87 | 100 | 53 |
| `national_natural_transform_prior` | 2789 | 76 | 103 | 111 | 163 | 163 | 28 |

Exact-age distribution (ages are not collapsed):

| Target CMAI age (y) | `accepted_bc_front_end` | `accepted_qc_front_end` | `national_natural_transform_prior` | Total |
|---:|---:|---:|---:|---:|
| 42 | 0 | 2 | 0 | 2 |
| 43 | 0 | 2 | 0 | 2 |
| 44 | 0 | 4 | 0 | 4 |
| 45 | 0 | 3 | 0 | 3 |
| 46 | 0 | 2 | 0 | 2 |
| 47 | 0 | 2 | 0 | 2 |
| 48 | 0 | 2 | 0 | 2 |
| 49 | 0 | 4 | 0 | 4 |
| 50 | 0 | 16 | 0 | 16 |
| 51 | 0 | 3 | 0 | 3 |
| 53 | 0 | 2 | 0 | 2 |
| 54 | 0 | 6 | 0 | 6 |
| 55 | 0 | 57 | 0 | 57 |
| 56 | 0 | 4 | 0 | 4 |
| 58 | 0 | 1 | 0 | 1 |
| 59 | 0 | 15 | 0 | 15 |
| 60 | 0 | 112 | 0 | 112 |
| 61 | 0 | 13 | 0 | 13 |
| 62 | 0 | 2 | 0 | 2 |
| 63 | 0 | 6 | 0 | 6 |
| 64 | 3 | 19 | 0 | 22 |
| 65 | 0 | 88 | 0 | 88 |
| 66 | 0 | 7 | 0 | 7 |
| 67 | 0 | 1 | 0 | 1 |
| 68 | 0 | 1 | 0 | 1 |
| 69 | 0 | 11 | 0 | 11 |
| 70 | 0 | 30 | 0 | 30 |
| 71 | 0 | 2 | 0 | 2 |
| 73 | 0 | 1 | 0 | 1 |
| 74 | 0 | 3 | 0 | 3 |
| 75 | 0 | 10 | 0 | 10 |
| 76 | 0 | 7 | 40 | 47 |
| 77 | 0 | 9 | 0 | 9 |
| 78 | 1 | 16 | 0 | 17 |
| 79 | 0 | 19 | 6 | 25 |
| 80 | 0 | 44 | 2 | 46 |
| 81 | 3 | 6 | 0 | 9 |
| 82 | 1 | 8 | 1 | 10 |
| 83 | 2 | 5 | 0 | 7 |
| 84 | 0 | 6 | 0 | 6 |
| 85 | 1 | 37 | 0 | 38 |
| 86 | 1 | 13 | 0 | 14 |
| 87 | 4 | 6 | 0 | 10 |
| 88 | 11 | 0 | 0 | 11 |
| 89 | 2 | 5 | 0 | 7 |
| 90 | 2 | 19 | 0 | 21 |
| 91 | 13 | 3 | 0 | 16 |
| 92 | 6 | 1 | 0 | 7 |
| 93 | 6 | 2 | 0 | 8 |
| 94 | 4 | 12 | 0 | 16 |
| 95 | 14 | 17 | 0 | 31 |
| 96 | 6 | 4 | 0 | 10 |
| 97 | 18 | 2 | 0 | 20 |
| 98 | 5 | 0 | 0 | 5 |
| 99 | 13 | 0 | 0 | 13 |
| 100 | 14 | 2 | 149 | 165 |
| 101 | 2 | 0 | 0 | 2 |
| 102 | 27 | 0 | 4 | 31 |
| 103 | 27 | 0 | 584 | 611 |
| 104 | 7 | 0 | 0 | 7 |
| 105 | 9 | 0 | 0 | 9 |
| 106 | 23 | 0 | 1 | 24 |
| 107 | 18 | 0 | 9 | 27 |
| 108 | 20 | 0 | 0 | 20 |
| 109 | 10 | 0 | 55 | 65 |
| 110 | 14 | 0 | 0 | 14 |
| 111 | 8 | 0 | 909 | 917 |
| 112 | 2 | 0 | 12 | 14 |
| 113 | 4 | 0 | 0 | 4 |
| 114 | 5 | 0 | 0 | 5 |
| 115 | 23 | 0 | 0 | 23 |
| 116 | 6 | 0 | 0 | 6 |
| 117 | 1 | 0 | 0 | 1 |
| 118 | 5 | 0 | 7 | 12 |
| 119 | 3 | 0 | 239 | 242 |
| 120 | 2 | 0 | 9 | 11 |
| 121 | 7 | 0 | 39 | 46 |
| 122 | 8 | 0 | 0 | 8 |
| 123 | 12 | 0 | 14 | 26 |
| 124 | 10 | 0 | 0 | 10 |
| 125 | 1 | 0 | 0 | 1 |
| 126 | 4 | 0 | 0 | 4 |
| 127 | 4 | 0 | 3 | 7 |
| 128 | 8 | 0 | 1 | 9 |
| 129 | 4 | 0 | 55 | 59 |
| 130 | 3 | 0 | 0 | 3 |
| 131 | 11 | 0 | 1 | 12 |
| 132 | 3 | 0 | 0 | 3 |
| 133 | 1 | 0 | 0 | 1 |
| 134 | 1 | 0 | 0 | 1 |
| 135 | 7 | 0 | 1 | 8 |
| 136 | 2 | 0 | 0 | 2 |
| 137 | 11 | 0 | 0 | 11 |
| 138 | 4 | 0 | 0 | 4 |
| 139 | 7 | 0 | 0 | 7 |
| 140 | 4 | 0 | 0 | 4 |
| 141 | 8 | 0 | 0 | 8 |
| 142 | 7 | 0 | 0 | 7 |
| 143 | 3 | 0 | 5 | 8 |
| 144 | 2 | 0 | 0 | 2 |
| 145 | 7 | 0 | 0 | 7 |
| 150 | 0 | 0 | 1 | 1 |
| 153 | 0 | 0 | 3 | 3 |
| 154 | 0 | 0 | 156 | 156 |
| 161 | 0 | 0 | 110 | 110 |
| 163 | 0 | 0 | 373 | 373 |

The national-prior targets are the natural-transform `cmai_age_transformed`
prior, not provincial CMAI observations. Exact target attainment is by
construction of the selected front end; this report does not claim
independent validation of the prior as a provincial observation.

## CMAI target error

Error is `chosen CMAI age - target CMAI age` in years. Reused BC/QC curves
anchor at zero by construction, so built-only and reused rows are shown
separately. The built rows target the national natural-transform prior, not a
provincial CMAI observation; exact agreement means the front end attained its
input target, not that the prior was independently validated.

| Metric | All retained | Built only | Reused BC+QC | Unreachable |
|---|---:|---:|---:|---:|
| n | 3948 | 2789 | 1159 | 0 |
| min (y) | 0.0 | 0.0 | 0.0 | n/a |
| p10 (y) | 0.0 | 0.0 | 0.0 | n/a |
| median (y) | 0.0 | 0.0 | 0.0 | n/a |
| p90 (y) | 0.0 | 0.0 | 0.0 | n/a |
| max (y) | 0.0 | 0.0 | 0.0 | n/a |
| exact (|e| = 0) | 3948 | 2789 | 1159 | 0 |
| within +/-5 y | 3948 | 2789 | 1159 | 0 |
| within +/-10 y | 3948 | 2789 | 1159 | 0 |
| within +/-20 y | 3948 | 2789 | 1159 | 0 |

### Worst target gaps

_All 3948 retained curves reached their target CMAI age exactly; there is no non-zero gap._

## BC reuse

- Accepted BC delivery: **485** curves.
- Exact tile/species mappings to national BC cells: **485**.
- Accepted curves also referenced in the 598-curve final BC layer:
  **353**.
- Unmatched BC cells: **0**.
- Ambiguous/duplicate BC keys: **0**.

The frozen 485-curve v3.10 delivery is the accepted BC front-end payload. Its
chosen arrays are identical to the 598-curve final layer for the
**353** curves referenced there; the remaining
**132** accepted base curves are not re-keyed into
the final layer but remain the exact accepted curve for their national cell.
All **353** overlapping chosen arrays were compared
element-by-element at 1e-6 absolute tolerance (the final layer stores
6-decimal chosen values); mismatches: **0**.
Raw BC backends are the accepted 1-decimal arrays and equal
`round(national RSYC raw, 1)` for all reused cells.

## QC reuse

- Accepted QC tail-closure curves: **674**.
- Exact tile/species mappings to national QC cells: **674**.
- Unmatched QC cells: **0**.
- Ambiguous/duplicate QC keys: **0**.

The QC accepted 674-curve payload includes its retained two-parameter and
three-parameter (`q`) constructions. Chosen arrays are preserved as accepted.

## Exceptions and labelled cases

_No unreachable, failed, or fallback rows._

## Inherited hard-check flags on reused curves

**61** reused BC/QC curves carry a non-conforming inherited
hard-check flag. They remain in the dataset because the task requires the
accepted arrays to be preserved; the flags are not hidden.

| Cell | Source | UID | Inflections | C2 gap | Reasons |
|---|---|---|---:|---:|---|
| `tile:B28|QC|BROADLEAF` | QC | 113 | 4 | 0.000000 | total_infl |
| `tile:C24|QC|BROADLEAF` | QC | 217 | 4 | 0.000000 | total_infl |
| `tile:C28|QC|PINU.STR` | QC | 256 | 4 | 0.000000 | total_infl |
| `tile:E30|QC|BROADLEAF` | QC | 692 | 4 | 0.000000 | total_infl |
| `tile:F31|QC|BROADLEAF` | QC | 1060 | 4 | 0.000000 | total_infl |
| `tile:F32|QC|BROADLEAF` | QC | 1076 | 4 | 0.000000 | total_infl |
| `tile:G23|QC|BROADLEAF` | QC | 1300 | 4 | 0.000000 | total_infl |
| `tile:G28|QC|ABIE.BAL` | QC | 1347 | 4 | 0.000000 | total_infl |
| `tile:G29|QC|ABIE.BAL` | QC | 1355 | 4 | 0.000000 | total_infl |
| `tile:H24|QC|BROADLEAF` | QC | 1650 | 4 | 0.000000 | total_infl |
| `tile:H26|QC|BROADLEAF` | QC | 1662 | 4 | 0.000000 | total_infl |
| `tile:H27|QC|BROADLEAF` | QC | 1668 | 4 | 0.000000 | total_infl |
| `tile:I25|QC|BROADLEAF` | QC | 1977 | 4 | 0.000000 | total_infl |
| `tile:I26|QC|BROADLEAF` | QC | 1983 | 4 | 0.000000 | total_infl |
| `tile:I27|QC|BROADLEAF` | QC | 1989 | 4 | 0.000000 | total_infl |
| `tile:I28|QC|BROADLEAF` | QC | 2001 | 4 | 0.000000 | total_infl |
| `tile:I29|QC|BROADLEAF` | QC | 2013 | 6 | 0.000000 | total_infl |
| `tile:I32|QC|ABIE.BAL` | QC | 2054 | 4 | 0.000000 | total_infl |
| `tile:J23|QC|BROADLEAF` | QC | 2256 | 4 | 0.000000 | total_infl |
| `tile:J25|QC|BROADLEAF` | QC | 2274 | 4 | 0.000000 | total_infl |
| `tile:J26|QC|ABIE.BAL` | QC | 2279 | 4 | 0.000000 | total_infl |
| `tile:J26|QC|BROADLEAF` | QC | 2280 | 4 | 0.000000 | total_infl |
| `tile:J26|QC|LARI.LAR` | QC | 2281 | 4 | 0.000000 | total_infl |
| `tile:J26|QC|PICE.GLA` | QC | 2282 | 4 | 0.000000 | total_infl |
| `tile:J26|QC|PINU.BAN` | QC | 2284 | 4 | 0.000000 | total_infl |
| `tile:J27|QC|ABIE.BAL` | QC | 2291 | 4 | 0.000000 | total_infl |
| `tile:J27|QC|BROADLEAF` | QC | 2292 | 4 | 0.000000 | total_infl |
| `tile:J27|QC|LARI.LAR` | QC | 2293 | 4 | 0.000000 | total_infl |
| `tile:J27|QC|PICE.GLA` | QC | 2294 | 4 | 0.000000 | total_infl |
| `tile:J27|QC|PINU.BAN` | QC | 2296 | 4 | 0.000000 | total_infl |
| `tile:J28|QC|ABIE.BAL` | QC | 2303 | 6 | 0.000000 | total_infl |
| `tile:J28|QC|BROADLEAF` | QC | 2304 | 4 | 0.000000 | total_infl |
| `tile:J28|QC|LARI.LAR` | QC | 2305 | 4 | 0.000000 | total_infl |
| `tile:J28|QC|PICE.GLA` | QC | 2306 | 6 | 0.000000 | total_infl |
| `tile:J28|QC|PINU.BAN` | QC | 2308 | 4 | 0.000000 | total_infl |
| `tile:J29|QC|BROADLEAF` | QC | 2316 | 4 | 0.000000 | total_infl |
| `tile:J33|QC|ABIE.BAL` | QC | 2371 | 6 | 0.000000 | total_infl |
| `tile:J33|QC|BROADLEAF` | QC | 2372 | 4 | 0.000000 | total_infl |
| `tile:K23|QC|BROADLEAF` | QC | 2552 | 4 | 0.000000 | total_infl |
| `tile:K24|QC|ABIE.BAL` | QC | 2557 | 4 | 0.000000 | total_infl |
| `tile:K24|QC|BROADLEAF` | QC | 2558 | 4 | 0.000000 | total_infl |
| `tile:K24|QC|LARI.LAR` | QC | 2559 | 4 | 0.000000 | total_infl |
| `tile:K24|QC|PICE.GLA` | QC | 2560 | 4 | 0.000000 | total_infl |
| `tile:K24|QC|PINU.BAN` | QC | 2562 | 4 | 0.000000 | total_infl |
| `tile:K25|QC|ABIE.BAL` | QC | 2563 | 6 | 0.000000 | total_infl |
| `tile:K25|QC|BROADLEAF` | QC | 2564 | 4 | 0.000000 | total_infl |
| `tile:K25|QC|LARI.LAR` | QC | 2565 | 6 | 0.000000 | total_infl |
| `tile:K25|QC|PINU.BAN` | QC | 2568 | 6 | 0.000000 | total_infl |
| `tile:K28|QC|BROADLEAF` | QC | 2595 | 4 | 0.000000 | total_infl |
| `tile:L24|QC|ABIE.BAL` | QC | 2808 | 4 | 0.000000 | total_infl |
| `tile:L24|QC|BROADLEAF` | QC | 2809 | 8 | 0.000000 | total_infl |
| `tile:L24|QC|LARI.LAR` | QC | 2810 | 4 | 0.000000 | total_infl |
| `tile:L24|QC|PICE.GLA` | QC | 2811 | 4 | 0.000000 | total_infl |
| `tile:L24|QC|PINU.BAN` | QC | 2813 | 4 | 0.000000 | total_infl |
| `tile:L25|QC|BROADLEAF` | QC | 2822 | 4 | 0.000000 | total_infl |
| `tile:L28|QC|BROADLEAF` | QC | 2865 | 4 | 0.000000 | total_infl |
| `tile:M25|QC|ABIE.BAL` | QC | 3042 | 4 | 0.000000 | total_infl |
| `tile:M25|QC|BROADLEAF` | QC | 3043 | 4 | 0.000000 | total_infl |
| `tile:M25|QC|LARI.LAR` | QC | 3044 | 4 | 0.000000 | total_infl |
| `tile:M25|QC|PICE.GLA` | QC | 3045 | 4 | 0.000000 | total_infl |
| `tile:M25|QC|PINU.BAN` | QC | 3047 | 4 | 0.000000 | total_infl |

## Verification

- Cells attempted: **3948**; status sum:
  **3948**.
- No silent drops: failed cells are listed explicitly.
- Newly built curves with all hard checks passing:
  **2789 / 2789**.
- Built raw backend exact at/after `J`:
  **2789 / 2789**.
- Built C2 join at `J`:
  **2789 / 2789**.
- Built total inflections 2-3:
  **2789 / 2789**.
- Built chosen CMAI age allowed (not 2/20/24):
  **2789 / 2789**.
- Reused BC/QC curves with all hard checks passing:
  **1098 / 1159**.
- Fallback rows: **0**.
- Unreachable rows: **0**.
- Failed rows: **0**.

## Outputs

- `tmp/national_rsyc_front_end_v1/curves.json`: 200-point raw/chosen arrays and per-curve
  targets, fronts, metrics, checks, and status.
- `tmp/national_rsyc_front_end_v1/curve_metadata.csv`: one row per national cell.
- `tmp/national_rsyc_front_end_v1/summary.json`: counts, target errors, mappings, exceptions.
- `tmp/national_rsyc_front_end_v1/REPORT.md`: provisional report.
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/notes/reports/national-rsyc-front-end-v1.md`: this durable report.

## Runtime

- Full build: **728.7 s (12.1 min)**.
