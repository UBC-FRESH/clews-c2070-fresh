# BC v3.4 full 485-row smooth RSYC curve set

**Scope.** All 485 BC UIDs. Every row is emitted as a five-parameter RSYC
curve `V(a) = b1 * (1 - exp(-b2*a))^b3 * exp(-b4*a^b5)`, which is C2 (indeed
C-infinity) by construction. The v3.3 observed-shape warp is not used. Rows
that fail the observed-shape plausibility gate are emitted as
`v34_shape_limited` with the gate reason; no row is raw and no row has CMAI
2, 20 or 24. Targets are the v3.3 targets, unchanged.

Outputs are only under `tmp/bc_all/v3/v34/`. The v3.1/v3.2/v3.3, portal,
data, WS4, OSeCAN and model trees were not written. Inputs were hashed before
and after the run.

**Runtime.** 140.31 s for the full build (485
contexts, 485 fits, plots). `py_compile`: pass; `ruff`: pass.

**Commands.**

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tmp/bc_all/v3/v34/10_build.py
.venv/bin/ruff check tmp/bc_all/v3/v34/{lib_v34.py,10_build.py,20_report.py,40_verify.py}
.venv/bin/python -m py_compile tmp/bc_all/v3/v34/{lib_v34.py,10_build.py,20_report.py,40_verify.py}
.venv/bin/python tmp/bc_all/v3/v34/20_report.py
.venv/bin/python tmp/bc_all/v3/v34/40_verify.py
```

## Verdict at a glance

- **Raw 2/20/24 counts (485).** All-age MAI peak age **2 = 178**,
  age 24 = 41, age 1 = 76,
  age 3 = 32. 20+ CMAI **age 20 = 388**,
  **age 24 = 41**, and 484 in 20-30. The raw defect
  is early MAI, not a late tail.
- **Emitted set is clean.** **0/485** emitted curves have CMAI 2, 20 or 24
  (2: 0; 20: 0; 24: 0). **0/485** are raw-identical. All 485 emitted curves
  are RSYC5 (`v34` 432,
  `v34_shape_limited` 53).
- **Targets.** 485/485 target-available; **0**
  target-unavailable. No raw target; target range
  61-160 y.
  **485/485** curves hit the target CMAI exactly.
- **Smoothness (the v3.3 defect).** **485/485** curves pass the smoothness
  gate: inflections <=3, one local maximum, no local minimum, positive volume,
  C2. The 5-year second-derivative distribution is 1: 267, 2: 218;
  **max 2, p95 2,
  0 above 3**. The annual diagnostic is also
  max 2, above 3 =
  0. v3.3 had max
  18 and p95
  13 on the same metric.
- **Hard gates.** Exact target 485/485; decline
  485/485; V200/V100 <= 1.5
  475/485. The **10** exceptions are
  late-target rows (148-160 y) where a non-degenerate RSYC5 curve cannot reach
  V200/V100 <= 1.5; they are flagged `hard-gate` with the exact violation.
- **Observed-shape gate.** Plausible **432/485**; shape-limited
  **53/485** (10 hard-gate + 43
  observed-shape). 53 shape-limited rows: 10 hard-gate-limited (late targets 148-160; V200/V100 > 1.5 is unavoidable with a non-degenerate RSYC5 curve) and 43 observed-shape-limited (mature/late loss, mature growth or the tested level band).
- **Comparators on the same target.** Strict: raw
  0, v3.1 132,
  v3.2 194, v3.3
  485, v3.4 **475**.
  Plausible: raw 0, v3.1
  104, v3.2
  91, v3.3
  424, v3.4
  **432**. v3.4 gives up 10 strict-tail
  rows to remove the v3.3 jank and gains 8 plausible observed-shape rows.
- **No raw fallback.** `n_emitted_raw_identical = 0`; no row uses raw 2/20/24
  as the answer.

## 1. Raw defect counts

| raw metric | count (of 485) |
|---|---|
| all-age MAI peak age 2 | 178 |
| all-age MAI peak age 1 | 76 |
| all-age MAI peak age 3 | 32 |
| all-age MAI peak age 24 | 41 |
| all-age MAI peak <=5 | 286 |
| all-age MAI peak 20-30 | 96 |
| 20+ CMAI age 20 | 388 |
| 20+ CMAI age 24 | 41 |
| 20+ CMAI <=5 | 0 |
| 20+ CMAI 20-30 | 484 |
| raw V200/V100 > 1.5 | 0 |

The raw V200/V100 maximum is 1.150; the defect is the
early MAI peak, not a late tail.

## 2. Targets

- **same_stratum / same_zone_pool (194):** selected-SI VDYP CMAI, exactly the
  v3.1 target.
- **donor_composite / species_absent (291):** species x BEC median of the
  1,187-curve VDYP catalogue. If the species x BEC cell has fewer than three
  curves, the species-group x BEC median is used. If the group x BEC cell also
  has fewer than three curves, or the BEC is absent, the province species-group
  median is used. Prior and n are in `metrics.csv`.
- The species mapping uses the VDYP leading-species vocabulary (balsam fir
  ABIE.BAL maps to BA/B, not BL; hemlock H/HM is separate).

Target prior mix: {'selected_si_vdyp': 194, 'group_province': 124, 'group_bec': 122, 'species_bec': 45}. Target range:
61-160 y.

## 3. Curve and gates

`v(a) = b1 * (1 - exp(-b2*a))^b3 * exp(-b4*a^b5)`

The fit uses a deterministic candidate grid in `b2/b4/b5`. For every grid
point `b3` is first solved from the CMAI stationarity condition at the target
(the v3.1 method); a multiplicative factor then confirms the discrete 20+
CMAI. On this set the stationarity pin already lands on the exact discrete
target for **all 485 rows** (`v34_b3_factor = 1.0` everywhere), so the factor
grid is a confirmation rather than a correction. This is the "pin/solve b3"
branch of the specification.

The objective fits the observed PSP/SANE/VRI mature/late relative shape,
normalised to the mature-window median. Early ages are not a fit target
("level/early allowed to move") but a light early-shape regulariser and a
target-dependent age-20 floor keep young volume from collapsing to numerical
zero. The level scale `b1` is set from the observed/PSP absolute mature level
and is then clamped to the tested 0.4-1.5 x raw V100 band; there is no raw V100
anchor in the fit.

**Hard gate:** exact target CMAI, no CMAI 2/20/24, one local maximum, no local
minimum, inflections <=3, positive volume, C2, post-CMAI decline,
V200/V100 <= 1.5.
**Smoothness metric:** second differences on a 5-year resampling (ages
5,10,...,200), with the annual-grid count reported as a diagnostic. The source
tables are rounded to 0.1 m3, so annual second differences of raw/v3.x curves
are dominated by tabulation noise; the 5-year grid keeps the major turns and
matches the "up to 12 inflections" concern in the task. v3.4 passes on both the
5-year and annual metrics.
**Plausible gate:** hard gate plus true all-age peak, mature/late relative loss
<=0.20, mature annual log growth <=0.25, and V100/raw in 0.4-1.5.
**Shape-limited:** a row still gets its exact-target smooth RSYC5 curve; the
flag and reason record which observed-shape or level sub-gate failed. It is
never replaced by raw.

## 4. Results

### 4.1 By group

| group | n | target avail | strict | plausible | shape-limited | hard-gate | zero 2/20/24 | target med | V100/raw med | V100/raw min | V200/V100 max | mature rel med | mature rel max | late rel med | infl max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| same_stratum | 137 | 137 | 133 | 115 | 22 | 4 | 137 | 100.0 | 1.079 | 0.400 | 2.287 | 0.091 | 0.523 | 0.113 | 2 |
| same_zone_pool | 57 | 57 | 57 | 50 | 7 | 0 | 57 | 107.0 | 1.283 | 0.606 | 1.490 | 0.102 | 0.349 | 0.109 | 2 |
| donor_composite | 197 | 197 | 191 | 185 | 12 | 6 | 197 | 104.0 | 0.939 | 0.442 | 3.034 | 0.083 | 0.473 | 0.100 | 2 |
| species_absent | 94 | 94 | 94 | 82 | 12 | 0 | 94 | 106.0 | 1.417 | 0.590 | 1.362 | 0.129 | 0.431 | 0.127 | 2 |
| TOTAL | 485 | 485 | 475 | 432 | 53 | 10 | 485 | 104.0 | 1.019 | 0.400 | 3.034 | 0.096 | 0.523 | 0.113 | 2 |

All 485 emitted curves equal their target CMAI (max gap
0); the full per-row table is
`metrics.csv`.

### 4.2 Comparator pass counts on the v3.4 target

| curve | strict | plausible | exact target | CMAI gap med | V200/V100 med | decline | infl med | infl p95 | infl max | infl>3 |
|---|---|---|---|---|---|---|---|---|---|---|
| v3.4 fit | 475 | 432 | 485 | 0.0 | 0.704 | 485 | 1.0 | 2 | 2 | 0 |
| v3.3 emitted | 485 | 424 | 485 | 0.0 | 1.000 | 485 | 7.0 | 13 | 18 | 431 |
| v3.2 emitted | 194 | 91 | 126 | 49.0 | 0.991 | 402 | 1.0 | 6 | 10 | 77 |
| v3.1 emitted | 132 | 104 | 155 | 74.0 | 0.990 | 403 | 1.0 | 6 | 10 | 103 |
| raw RSYC | 0 | 0 | 0 | 84.0 | 0.990 | 371 | 2.0 | 7 | 10 | 157 |

The 10 v3.4 strict-tail exceptions are the price of using a non-degenerate
RSYC5 curve at targets 148-160. The conflict is structural: a CMAI at T
requires V(T) >= (T/100) V100, so at T>=148 the curve must rise at least 48%
from age 100 to T and then fall below 1.5 V100 by age 200. The RSYC5 family
only achieves that with a very late-concentrated curve (volume before age 50
below 0.02% of peak, and at T>=150 V100 below 0.1% of peak), which the sanity
floor rejects. Such a spike can satisfy V200/V100 but has essentially zero
volume before age 100. v3.3 reached all 485 strict rows with a
post-target decay warp, but at the cost of the lumpy curves this build
replaces.

### 4.3 Inflection distribution

| inflections | v3.4 | v3.3 | v3.1 | v3.2 | raw |
|---|---|---|---|---|---|
| 0 | 0 | 0 | 85 | 64 | 119 |
| 1 | 267 | 18 | 172 | 250 | 49 |
| 2 | 218 | 13 | 75 | 65 | 86 |
| 3 | 0 | 23 | 50 | 29 | 74 |
| >3 | 0 | 431 | 103 | 77 | 157 |
| max | 2 | 18 | 10 | 10 | 10 |
| p95 | 2 | 13 | 6 | 6 | 7 |

The v3.4 curves are analytic; the 1-2 inflections are the genuine
convex-concave turns of a single hump. The v3.3, v3.1, v3.2 and raw counts
include the source-table jank and are much higher. The exact comparator count
depends on the resampling: a 10-year grid reduces the v3.3 maximum to 10
(p95 8), bracketing the task's "up to 12"; v3.4 stays at 1-2 on both grids.

### 4.4 Zero 2/20/24

| emitted CMAI | count |
|---|---|
| 2 | 0 |
| 20 | 0 |
| 24 | 0 |
| 2/20/24 total | 0 |
| raw-identical emitted curves | 0 |
| emitted curves at a valid non-2/20/24 CMAI | 485/485 |

### 4.5 Shape-limited rows

| uid | group | species | BEC | T | CMAI | V100/raw | V200/V100 | mature rel | late rel | infl | class | reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2905 | donor_composite | ABIE.BAL | ESSF | 155 | 155 | 0.682 | 2.287 | 0.115 | 0.072 | 1 | hard-gate | hard_gate:v200_v100=2.29 |
| 3030 | donor_composite | CONIFEROUS | CMA | 160 | 160 | 0.469 | 3.034 | 0.473 | 0.190 | 1 | hard-gate | hard_gate:v200_v100=3.03 |
| 3034 | donor_composite | PSEU.MEN | CMA | 160 | 160 | 0.469 | 3.034 | 0.473 | 0.190 | 1 | hard-gate | hard_gate:v200_v100=3.03 |
| 3377 | donor_composite | ABIE.BAL | CMA | 160 | 160 | 0.442 | 3.034 | 0.412 | 0.143 | 1 | hard-gate | hard_gate:v200_v100=3.03 |
| 3379 | donor_composite | CONIFEROUS | CMA | 160 | 160 | 0.469 | 3.034 | 0.473 | 0.190 | 1 | hard-gate | hard_gate:v200_v100=3.03 |
| 3384 | donor_composite | PSEU.MEN | CMA | 160 | 160 | 0.469 | 3.034 | 0.473 | 0.190 | 1 | hard-gate | hard_gate:v200_v100=3.03 |
| 2906 | same_stratum | BROADLEAF | ESSF | 152 | 152 | 0.400 | 1.954 | 0.113 | 0.079 | 1 | hard-gate | hard_gate:v200_v100=1.95;level_bound=low |
| 3093 | same_stratum | PICE.MAR | BWBS | 148 | 148 | 1.500 | 1.607 | 0.150 | 0.067 | 1 | hard-gate | hard_gate:v200_v100=1.61;level_bound=high |
| 3250 | same_stratum | PICE.GLA | BWBS | 150 | 150 | 0.466 | 1.769 | 0.143 | 0.066 | 1 | hard-gate | hard_gate:v200_v100=1.77 |
| 3404 | same_stratum | PICE.GLA | SWB | 155 | 155 | 0.401 | 2.287 | 0.131 | 0.079 | 1 | hard-gate | hard_gate:v200_v100=2.29 |
| 780 | donor_composite | PICE.MAR | ICH | 112 | 112 | 1.500 | 0.449 | 0.204 | 0.220 | 2 | shape | mature_rel=0.204;late_rel=0.220;level_bound=high |
| 794 | donor_composite | BROADLEAF | IDF | 68 | 68 | 0.911 | 0.304 | 0.158 | 0.227 | 2 | shape | late_rel=0.227 |
| 1126 | donor_composite | PICE.MAR | ICH | 112 | 112 | 1.500 | 0.449 | 0.188 | 0.209 | 2 | shape | late_rel=0.209;level_bound=high |
| 1701 | donor_composite | PSEU.MEN | CWH | 97 | 97 | 1.500 | 0.738 | 0.151 | 0.268 | 1 | shape | late_rel=0.268;level_bound=high |
| 1763 | donor_composite | BROADLEAF | IDF | 68 | 68 | 0.927 | 0.743 | 0.242 | 0.082 | 2 | shape | mature_rel=0.242 |
| 2025 | donor_composite | PSEU.MEN | CWH | 97 | 97 | 1.500 | 0.738 | 0.151 | 0.268 | 1 | shape | late_rel=0.268;level_bound=high |
| 772 | same_stratum | PICE.MAR | ICH | 129 | 129 | 1.500 | 0.770 | 0.430 | 0.138 | 2 | shape | mature_rel=0.430;level_bound=high |
| 1113 | same_stratum | PSEU.MEN | CWH | 96 | 96 | 1.434 | 0.727 | 0.170 | 0.211 | 1 | shape | late_rel=0.211 |
| 1459 | same_stratum | PICE.MAR | ICH | 125 | 125 | 1.500 | 0.684 | 0.344 | 0.135 | 2 | shape | mature_rel=0.344;level_bound=high |
| 1463 | same_stratum | PSEU.MEN | ICH | 113 | 113 | 1.500 | 0.507 | 0.228 | 0.165 | 2 | shape | mature_rel=0.228;level_bound=high |
| 1825 | same_stratum | PSEU.MEN | CWH | 82 | 82 | 1.500 | 0.592 | 0.290 | 0.225 | 2 | shape | mature_rel=0.290;late_rel=0.225;level_bound=high |
| 1950 | same_stratum | PSEU.MEN | CWH | 85 | 85 | 1.500 | 0.617 | 0.266 | 0.213 | 2 | shape | mature_rel=0.266;late_rel=0.213;level_bound=high |
| 2109 | same_stratum | PSEU.MEN | SBS | 89 | 89 | 1.183 | 0.653 | 0.234 | 0.199 | 2 | shape | mature_rel=0.234 |
| 2248 | same_stratum | PSEU.MEN | CWH | 84 | 84 | 1.500 | 0.609 | 0.274 | 0.217 | 2 | shape | mature_rel=0.274;late_rel=0.217;level_bound=high |
| 2425 | same_stratum | PICE.MAR | BWBS | 140 | 140 | 1.500 | 1.137 | 0.465 | 0.129 | 1 | shape | mature_rel=0.465;level_bound=high |
| 2616 | same_stratum | PICE.MAR | ICH | 120 | 120 | 1.500 | 0.598 | 0.312 | 0.179 | 2 | shape | mature_rel=0.312;level_bound=high |
| 2649 | same_stratum | PICE.GLA | BWBS | 128 | 128 | 1.500 | 0.747 | 0.240 | 0.141 | 2 | shape | mature_rel=0.240;level_bound=high |
| 2659 | same_stratum | PICE.MAR | SBS | 146 | 146 | 1.500 | 1.466 | 0.462 | 0.096 | 1 | shape | mature_rel=0.462;level_bound=high |
| 2676 | same_stratum | PICE.MAR | BWBS | 142 | 142 | 1.500 | 1.233 | 0.472 | 0.124 | 1 | shape | mature_rel=0.472;level_bound=high |
| 2692 | same_stratum | PICE.MAR | BWBS | 144 | 144 | 1.500 | 1.342 | 0.523 | 0.125 | 1 | shape | mature_rel=0.523;level_bound=high |
| 2807 | same_stratum | PSEU.MEN | CWH | 84 | 84 | 1.500 | 0.609 | 0.274 | 0.217 | 2 | shape | mature_rel=0.274;late_rel=0.217;level_bound=high |
| 2918 | same_stratum | PICE.GLA | BWBS | 137 | 137 | 1.500 | 1.013 | 0.402 | 0.130 | 1 | shape | mature_rel=0.402;level_bound=high |
| 2919 | same_stratum | PICE.MAR | BWBS | 131 | 131 | 1.500 | 0.821 | 0.289 | 0.137 | 1 | shape | mature_rel=0.289;level_bound=high |
| 3402 | same_stratum | BROADLEAF | SWB | 137 | 137 | 0.582 | 1.013 | 0.099 | 0.242 | 1 | shape | late_rel=0.242 |
| 908 | same_zone_pool | PSEU.MEN | CWH | 62 | 62 | 1.500 | 0.296 | 0.349 | 0.284 | 2 | shape | mature_rel=0.349;late_rel=0.284;level_bound=high |
| 1026 | same_zone_pool | PSEU.MEN | CWH | 68 | 68 | 1.500 | 0.304 | 0.334 | 0.278 | 2 | shape | mature_rel=0.334;late_rel=0.278;level_bound=high |
| 1260 | same_zone_pool | PSEU.MEN | CWH | 82 | 82 | 1.500 | 0.592 | 0.280 | 0.247 | 2 | shape | mature_rel=0.280;late_rel=0.247;level_bound=high |
| 1369 | same_zone_pool | PSEU.MEN | CWH | 102 | 102 | 1.500 | 0.801 | 0.125 | 0.206 | 1 | shape | late_rel=0.206;level_bound=high |
| 1485 | same_zone_pool | PSEU.MEN | CWH | 75 | 75 | 1.500 | 0.541 | 0.324 | 0.266 | 2 | shape | mature_rel=0.324;late_rel=0.266;level_bound=high |
| 1601 | same_zone_pool | PSEU.MEN | CWH | 75 | 75 | 1.500 | 0.541 | 0.324 | 0.266 | 2 | shape | mature_rel=0.324;late_rel=0.266;level_bound=high |
| 2105 | same_zone_pool | PICE.MAR | SBS | 132 | 132 | 1.500 | 0.849 | 0.205 | 0.161 | 1 | shape | mature_rel=0.205;level_bound=high |
| 778 | species_absent | CONIFEROUS | ICH | 106 | 106 | 1.242 | 0.446 | 0.133 | 0.216 | 2 | shape | late_rel=0.216 |
| 1124 | species_absent | CONIFEROUS | ICH | 106 | 106 | 1.409 | 0.446 | 0.114 | 0.201 | 2 | shape | late_rel=0.201 |
| 2158 | species_absent | PSEU.MEN | CWH | 97 | 97 | 1.500 | 0.738 | 0.157 | 0.239 | 1 | shape | late_rel=0.239;level_bound=high |
| 2454 | species_absent | PSEU.MEN | CWH | 97 | 97 | 1.500 | 0.738 | 0.157 | 0.239 | 1 | shape | late_rel=0.239;level_bound=high |
| 2550 | species_absent | PSEU.MEN | CWH | 97 | 97 | 1.500 | 0.738 | 0.169 | 0.299 | 1 | shape | late_rel=0.299;level_bound=high |
| 2647 | species_absent | CONIFEROUS | BWBS | 123 | 123 | 1.500 | 0.647 | 0.215 | 0.136 | 2 | shape | mature_rel=0.215;level_bound=high |
| 2653 | species_absent | PSEU.MEN | BWBS | 123 | 123 | 0.992 | 0.647 | 0.215 | 0.136 | 2 | shape | mature_rel=0.215 |
| 2713 | species_absent | PSEU.MEN | CWH | 97 | 97 | 1.500 | 0.738 | 0.157 | 0.239 | 1 | shape | late_rel=0.239;level_bound=high |
| 2916 | species_absent | CONIFEROUS | BWBS | 123 | 123 | 1.500 | 0.647 | 0.215 | 0.136 | 2 | shape | mature_rel=0.215;level_bound=high |
| 2922 | species_absent | PSEU.MEN | BWBS | 123 | 123 | 0.993 | 0.647 | 0.215 | 0.136 | 2 | shape | mature_rel=0.215 |
| 3099 | species_absent | CONIFEROUS | SWB | 144 | 144 | 0.816 | 1.342 | 0.431 | 0.142 | 1 | shape | mature_rel=0.431 |
| 3105 | species_absent | PSEU.MEN | SWB | 144 | 144 | 0.816 | 1.342 | 0.431 | 0.142 | 1 | shape | mature_rel=0.431 |

### 4.6 The eight hard cases

| uid | species | BEC | T | CMAI | all-age peak | V100/raw | V200/V100 | vol peak | infl | mature rel | late rel | plausible | hard gate | shape-limited |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2906 | BROADLEAF | ESSF | 152 | 152 | 152 | 0.400 | 1.954 | 164 | 1 | 0.113 | 0.079 | 0 | 0 | 1 |
| 3093 | PICE.MAR | BWBS | 148 | 148 | 148 | 1.500 | 1.607 | 161 | 1 | 0.150 | 0.067 | 0 | 0 | 1 |
| 3101 | PICE.GLA | SWB | 144 | 144 | 144 | 0.547 | 1.342 | 158 | 1 | 0.125 | 0.048 | 1 | 1 | 0 |
| 3102 | PICE.MAR | SWB | 144 | 144 | 144 | 0.590 | 1.342 | 158 | 1 | 0.125 | 0.048 | 1 | 1 | 0 |
| 3250 | PICE.GLA | BWBS | 150 | 150 | 150 | 0.466 | 1.769 | 163 | 1 | 0.143 | 0.066 | 0 | 0 | 1 |
| 3390 | PICE.MAR | BWBS | 145 | 145 | 145 | 1.500 | 1.402 | 159 | 1 | 0.141 | 0.065 | 1 | 1 | 0 |
| 3404 | PICE.GLA | SWB | 155 | 155 | 155 | 0.401 | 2.287 | 167 | 1 | 0.131 | 0.079 | 0 | 0 | 1 |
| 3405 | PICE.MAR | SWB | 145 | 145 | 145 | 0.571 | 1.403 | 158 | 1 | 0.125 | 0.048 | 1 | 1 | 0 |

Four of the eight reach the plausible gate. UIDs 2906, 3093, 3250 and 3404
(targets 152, 148, 150 and 155) are hard-gate-limited: a non-degenerate RSYC5
curve at those targets cannot also satisfy V200/V100 <= 1.5. They are emitted
as smooth target-CMAI curves with the exact violation in `metrics.csv`.

### 4.7 Donor examples (largest composite gaps)

| uid | group | species | BEC | target prior (n) | T | CMAI | V100/raw | V200/V100 | mature rel | late rel | plausible | shape-limited |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2905 | donor_composite | ABIE.BAL | ESSF | species_bec (n=9) | 155 | 155 | 0.682 | 2.287 | 0.115 | 0.072 | 0 | 1 |
| 2908 | donor_composite | LARI.LAR | ESSF | group_province (n=27) | 94 | 94 | 0.944 | 0.799 | 0.049 | 0.171 | 1 | 0 |
| 3235 | donor_composite | PICE.MAR | BAFA | group_province (n=253) | 138 | 138 | 0.612 | 1.052 | 0.117 | 0.096 | 1 | 0 |
| 3032 | donor_composite | PICE.MAR | CMA | group_province (n=253) | 138 | 138 | 0.635 | 1.051 | 0.115 | 0.115 | 1 | 0 |
| 3381 | donor_composite | PICE.GLA | CMA | group_province (n=253) | 138 | 138 | 0.635 | 1.051 | 0.115 | 0.115 | 1 | 0 |
| 3382 | donor_composite | PICE.MAR | CMA | group_province (n=253) | 138 | 138 | 0.635 | 1.051 | 0.115 | 0.115 | 1 | 0 |
| 3377 | donor_composite | ABIE.BAL | CMA | species_bec (n=3) | 160 | 160 | 0.442 | 3.034 | 0.412 | 0.143 | 0 | 1 |
| 2907 | species_absent | CONIFEROUS | ESSF | group_bec (n=171) | 144 | 144 | 0.590 | 1.342 | 0.183 | 0.084 | 1 | 0 |

### 4.8 The v3.1 A failures and donor rows

- v3.1 A failures: 60 total, 44
  plausible, 16 shape-limited,
  4 hard-gate-limited.
- Excluding UID 772 (the v3.2-reported one): 59 total,
  44 plausible,
  15 shape-limited,
  4 hard-gate-limited.
- Donor/species-absent: 291 total,
  267 plausible,
  24 shape-limited,
  6 hard-gate-limited.
  donor_composite: 197 (185
  plausible, 12 shape-limited);
  species_absent: 94 (82
  plausible, 12 shape-limited).

## 5. Verification and output inventory

- `n_curves` = 485/485; all 200 points, finite,
  nonnegative.
- Exact target = 485/485; smooth =
  485/485; plausible = 432/485;
  shape-limited = 53/485; hard-gate-limited =
  10/485.
- Inflection max = 2, p95 =
  2, >3 =
  0. One local maximum =
  485/485. Zero local minima =
  485/485. C2 =
  485/485.
- V200/V100 max = 3.034; decline =
  485/485.
- Mature relative loss median/max = 0.096 /
  0.523; late relative loss median/max =
  0.113 / 0.299.
- V100/raw range = 0.400-1.500.
- Parameter ranges: b2 3e-05-0.03875;
  b3 1.08-8.821;
  b4 1.459e-09-3;
  b5 0.1212-3.98.
- Level basis: {'observed_mature_level': 292, 'psp_mature_level': 193}; bounds:
  {'': 350, 'high': 134, 'low': 1}.
- Input hashes changed = none;
  all outputs under v34 = True.
- `py_compile` = pass; `ruff` = pass.
- Outputs: `v34_curves.json` (485), `metrics.csv`, `raw_distribution.csv`,
  `verification.json`, `REPORT.md`, and `plots/` with overview, sample,
  hard-case, worst-shape-limited, inflection-distribution, shape-cost,
  donor, target-vs-actual and level/tail-gate figures.

No portal publish. The portal v3.4 page should use this set only after the
verification in `verification.json` is accepted.
