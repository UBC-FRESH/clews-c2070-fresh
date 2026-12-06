# P9: National VRI-calibrated yield layer - QC BC-method replication

| Field | Value |
| --- | --- |
| Phase | P9 |
| Parent issue | #40 (open) |
| Branch | `feature/p9-national-vri-calibrated-yield` |
| Status | P9.1 accepted 2026-12-06; P9.2 reset to QC front-end verification and verified 2026-12-06 (`pass_with_labelled_exceptions`, awaiting review); P9.3 QC VRI level check implemented 2026-12-06, awaiting user review; P9.4 lock not started; P9.5 closeout. No Option A per-polygon calibration, no basis conversion, no scaling, no tag, no merge. |
| Predecessor | P4 BC/QC yield-curve sufficiency (closed; PR #38 squash-merged as `8c52cec`) |
| Governing decision | Replicate the BC front-ended RSYC method for QC (2026-12-06) |

## 1. Purpose

Replicate the BC front-ended RSYC method for Quebec. Fit the existing QC
smoothstep front end to the 674 raw QC RSYC curves so each curve's CMAI age
approximately matches its BFEC group x type-ecologique CMAI target. Then compare
the modified QC RSYC curves with QC VRI as a level check, including the age-100
check. If the level check is acceptable, lock the QC curve set.

This phase does not apply an Option A per-polygon `VRI / curve` factor, does not
convert RSYC total volume to a VRI merchantable basis, does not scale curves,
and does not publish or merge a national layer.

## 2. Calibration contract

### 2.1 Raw curve

- 674 QC RSYC curves from
  `ui/public/data/yield_curves/province/QC.json`.
- Raw arrays are immutable. The chosen backend is the raw backend from the join
  age `J` onward.
- `J` is the join age used by the existing build, `J = argmax(raw_volume) + 1`.

### 2.2 Target

- Primary target: BFEC group x type-ecologique weighted-median CMAI age in
  `tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv`
  (`target_method = BFEC_group_x_type_eco_PEP_domain_weighted_median`).
- 531 curves use the type-ecologique target. 143 curves have insufficient PEP
  type-ecologique support and use the documented BFEC group-province
  area-weighted median fallback (`target_method =
  BFEC_group_province_area_weighted_median`): 85 `pep_domain_plots_lt_100` and
  58 `no_pep_domain`. The fallback is labelled by `fallback_reason`; it is not a
  silent substitution.
- Targets are integers 50-95 years in the current set; target CMAI must be
  present for every curve.

### 2.3 Front end

For each curve, with `J` the join age and `p`, `s` from the existing build:

```
S(t) = 6t^5 - 15t^4 + 10t^3
g(a) = 1 - (1 - s) * (1 - S((a / J)^p))   for a < J
g(a) = 1                                  at and after J
chosen_volume(a) = g(a) * raw_volume(a)
```

The construction and `p`/`s` search are the existing QC build:

- `tmp/qc_yield/qc_layer_stratum/10_layer_stratum.py` - front end, hard checks,
  p/s search, selection.
- `tmp/qc_yield/qc_tail_closure/10_tail.py` - three-parameter taper and
  fixed-join closure.
- `tmp/qc_yield/qc_tail_closure/11_apply_proxy_rule.py` - proxy flag rule.

No new front-end equation, no new pass criterion, and no reshaping outside this
construction are permitted.

### 2.4 Hard checks

Every curve must satisfy:

- raw backend exact at and after `J` (`chosen_volume[J-1:] ==
  raw_volume[J-1:]`);
- C2 at `J` (`c2_gap_at_J <= 1e-8`);
- total inflections 2-3 (Gaussian sigma = 5 years);
- chosen CMAI age not in `{2, 20, 24}`.

The 2-3 inflection count is an analyst proxy, not a user directive. A curve
outside `{2, 3}` is labelled `proxy_flag = inflection_count` and remains valid;
it is not a failure. The 61 proxy-flagged curves and the 14 fixed-join curves
must be reported explicitly and must not be hidden.

Known labelled exceptions in the current set:

| exception | count | label |
| --- | ---: | --- |
| inflection count outside 2-3 | 61 | `proxy_flag = inflection_count` |
| three-parameter taper chosen | 47 | `construction = three_param_taper_q_best` |
| fixed join | 14 | `construction = fixed_join`; all also proxy-flagged |
| group-province target fallback | 143 | `target_method = BFEC_group_province_area_weighted_median`; non-empty `fallback_reason` |

The 61 inflection-proxy curves include the 14 fixed-join curves and 47
three-parameter curves. All 14 fixed-join curves landed in the primary target
band at `J_base - 5`; their raw backend is exact and C2 at `J` is zero.

### 2.5 Selection and tie-breaks

- Primary: minimize `|CMAI age - BFEC target|`.
- Within the same absolute error: exclude CMAI age 2; prefer 2-3 inflections;
  then smaller maximum absolute second difference on the front (smoother
  curvature); then smaller mature-shape error.
- Three-parameter taper: minimize target error, then inflection penalty, then
  `|q - 1|`.
- Fixed join: take the first reachable `J` that lands in the primary band
  `[target, target + 5]`, with smoother curvature as the tie-breaker.

These are the already implemented rules; P9.2 verifies them and does not
re-select curves.

## 3. Scope reset, non-goals, and quarantine

### 3.1 Non-goals

- Option A per-polygon factor `VRI / curve` and `clip(..., 0, 10)` scaling.
- RSYC-total to VRI-merchantable conversion.
- PEP curve fitting or substitution.
- BFEC net-volume basis or BFEC net/gross constant.
- BC 12.5 cm PSP proxy.
- Per-polygon or per-stand curve scaling.
- Provincial scale-out, portal, WS4/chain, OSeCAN, merge, tag, or release.

### 3.2 Quarantined diagnostic

The P9.2 `workflows/national/vri_calibration/qc_pilot.py` runs and their
outputs are a diagnostic negative result, not part of the QC deliverable:

- `tmp/qc_yield/p9_qc_pilot/` (gross-QC basis);
- `tmp/qc_yield/p9_qc_pilot_bfec/` (BFEC net/gross basis);
- `tmp/qc_yield/p9_qc_pilot_proxy/` (BC 12.5 proxy);
- `notes/reports/p9.2-qc-pilot.md`, `p9.2-qc-pilot-summary.json`, and the
  related ratio/audit files.

They joined VRI merchantable volume to RSYC total volume on mismatched bases and
produced a basis-mismatch diagnostic, not a calibration. They are not inputs to
P9.3 or P9.4 and must not be presented as calibration. The files remain in the
repository as a retained negative result; the tracked modifications to
`qc_pilot.py`, `data`, and the portal style files are not part of this task.

## 4. Tasks

### P9.1 Inventory provincial/territorial VRI volume fields

Status: complete and accepted 2026-12-06.

- Inventory all 13 jurisdictions in `notes/reports/p9.1-vri-inventory.md`.
- Record layer/path, format, volume field, year, license/access, coverage, and
  Option A usability; name every missing or non-conforming case.
- No downloads; no data, model, portal, WS4, chain, or OSeCAN change.
- Deliverable: `notes/reports/p9.1-vri-inventory.md`.
- Gate: reviewed and accepted 2026-12-06.

### P9.2 QC front-end verification (reset)

Status: reset from the Option A pilot and verified 2026-12-06; awaiting review.
The BC-method front end is the scope.

- Inputs: `tmp/qc_yield/qc_tail_closure/curves.json`,
  `tmp/qc_yield/qc_tail_closure/metrics.csv`, and
  `tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv`.
- Verify the 674 unique UIDs; 200 finite non-negative points per curve; ages
  1-200.
- Verify raw backend exact, `raw_exact`, and C2 at `J`.
- Verify the inflection proxy and fixed-join labelling; do not hide the 61
  proxy flags or the 14 fixed-join curves.
- Verify chosen CMAI age avoids 2/20/24; `valid` and `status` all true/valid.
- Verify targets and report target-method/age distributions, V100 chosen/raw,
  and CMAI target error.
- Implementation: `workflows/national/vri_calibration/qc_front_end_check.py`.
  Outputs: `tmp/qc_yield/qc_front_end_check/summary.json`, `metrics.csv`,
  `REPORT.md`. Committed report: `notes/reports/p9.2-qc-front-end.md`.
- Result: 674/674 raw backend exact; 674/674 C2; 613/674 inflections in 2-3;
  61 labelled proxy flags; 14 labelled fixed joins; 418 exact CMAI targets, 624
  within 5 years, 644 within 10, 674 within 20; V100 chosen/raw median 0.9776,
  p10 0.7621, p90 0.9915; raw QC catalogue hash unchanged; no curve arrays
  written. The 143 group-province target fallbacks and 47 stale embedded
  `metrics.valid` fields are reported as labelled metadata conditions.
- Gate: `qc_front_end_check.py` exits 0; every structural and hard check passes;
  labelled exceptions are reported; raw inputs are unchanged; review accepts
  the verification.

### P9.3 QC VRI level check

Status: implemented 2026-12-06; awaiting user review. This is a level check,
not a calibration, and it produces no factor. No curve is scaled and no basis
conversion is applied.

Join the QC 21M VRI to the 674 curve keys and compare the modified RSYC curves
with VRI as a level check. This is not a calibration and produces no factor.

- Input: QC 21M IEQM sample
  `data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/PRODUITS_IEQM_21M_GPKG.zip`
  (attribute tables; geometry not required).
- Join using the existing `qc_pilot` hierarchy: exact BEC + group +
  type-ecologique where available, then BEC + group, then group, then
  group-province; assign one curve per polygon with the existing closest-target
  and estate-join tie-break (smallest target distance, then CMAI distance, then
  UID). Report match-level counts and exclusions.
- At-VRI-age ratio (BC-comparable): for each matched polygon with a positive
  curve volume, `R_age = VRI volume at VRI age / chosen curve volume at VRI
  age`. This mirrors the BC factor ratio before any clipping, but it is a
  level check only.
- Age-100 exact cohort: use polygons with exact VRI age 91-110 and evaluate
  `R_100 = VRI volume / chosen curve volume at age 100` (V100). The age-class
  90 and age-class 110 cohorts are **not** age-100: compare VRI volume with the
  chosen curve at their own class midpoint, age 90 or age 110, and report them
  separately. Do not pool class midpoints with exact ages or with each other.
- Report median, p10, p90, mean, area-weighted mean, area-weighted median,
  total VRI m3, total curve m3, total ratio
  (`sum(VRI volume * area) / sum(curve volume * area)`), sample size, and 1:1
  plots of VRI volume against chosen curve volume at the VRI age and for the
  age-100 cohort. Include matched/eligible/excluded counts.
- Label the known basis difference: QC VRI `vmb_ha` is gross merchantable
  (9.1 cm, bark included, before decay/defect/unusable deductions), while RSYC
  is total volume. The ratio includes that basis difference and stocking; it is
  a level-check caveat, not a conversion. Do not apply the ratio to any curve.
- Deliverables: join table, ratio tables, 1:1 plots, and
  `notes/reports/p9.3-qc-vri-check.md`.
- Result 2026-12-06: 256,992 polygons / 1,747,151.9 ha; 189,818 with positive
  `vmb_ha`; 119,243 matched and eligible (672,425.7 ha, 46 unique curves). The
  137,749 excluded polygons are 67,174 `no_volume` (634,722.9 ha) and 70,575
  `no_age` (440,003.3 ha); no group, BEC, type-ecologique, or candidate
  exclusion remains among positive-volume/age polygons.
- At VRI age: median 2.2272, p10 1.1151, p90 3.8647, mean 2.4981,
  area-weighted mean 2.4339, area-weighted median 2.1845; total VRI
  85.188 Mm3 vs curve 42.811 Mm3, total ratio 1.9899.
- Exact age-100 cohort: 215 polygons meet the exact-age definition, 185 are
  eligible (1,124.2 ha); median 1.4537, p10 0.9934, p90 1.9052,
  area-weighted mean 1.4466, area-weighted median 1.4537; total ratio 1.4018.
- Age-class 90 at midpoint 90 (not age-100): 4,467 polygons (27,183.6 ha);
  median 1.3182, p10 0.6937, p90 2.0421, area-weighted mean 1.3643,
  area-weighted median 1.3295; total ratio 1.2973. The curve is evaluated at
  age 90, not V100.
- Age-class 110 at midpoint 110 (not age-100): zero polygons in the 21M
  sample; the empty cohort is reported as zero and is not pooled with exact
  ages or class 90.
- Raw curve hashes unchanged; no curve arrays written; no factor applied and
  no basis conversion. The result is a level check with the gross-merchantable
  vs total-volume caveat, not a calibration.
- Gate: the user reviews the table and plots and says "looks ok" before P9.4
  lock. No lock, scaling, or publication before that acceptance. P9.4 is not
  started.

### P9.4 Lock

After the P9.3 gate, freeze the 674-curve QC set.

- Record the SHA-256 of `tmp/qc_yield/qc_tail_closure/curves.json`, the raw
  catalogue hash, the curve count, and the accepted P9.2/P9.3 evidence in
  `notes/reports/p9.4-qc-curve-lock.md` and
  `tmp/qc_yield/qc_front_end_check/lock.json`.
- No curve edit, re-selection, rescale, or rebase after lock. A later change
  requires a new review and a new hash.
- Deliverables: lock report and machine-readable lock manifest.
- Gate: P9.3 "looks ok" and the recorded hashes reproduce the locked payload.

### P9.5 Closeout

- Run the in-scope verification, confirm the locked hash, and reconcile
  `ROADMAP.md`, `CHANGE_LOG.md`, this plan, issues, and the close-out report.
- Record residual labelled exceptions and any out-of-scope items.
- Do not merge, tag, release, or close the parent/child issues until the
  close-out report is approved. This task does none of those.
- Deliverable: `notes/reports/p9.5-closeout.md`.

## 5. Acceptance criteria

- P9.1 covers all 13 jurisdictions and names every missing or non-conforming
  case; accepted 2026-12-06.
- P9.2 verifies exactly 674 unique QC curves; every raw backend is exact from
  `J`; C2 at `J` is within 1e-8; every curve outside 2-3 inflections is labelled
  `proxy_flag = inflection_count`; every fixed join is labelled; chosen CMAI
  ages avoid 2/20/24; `valid` and `status` are all true/valid; targets are
  present and the 143 documented group-province fallbacks are labelled.
- P9.2 reports the 61 inflection proxy flags, the 14 fixed-join curves, V100
  chosen/raw, and the CMAI target error; raw curve hash is unchanged and no
  curve array is written.
- P9.3 joins the QC 21M VRI with the existing hierarchy and reports at-VRI-age
  ratios, the exact age-100 ratio, and age-class-90/110 ratios at their own
  midpoint ages (median/p10/p90/area-weighted, sample size, 1:1 plots); it
  labels the VRI-merchantable vs RSYC-total basis difference as a caveat and
  receives "looks ok" from the user before lock.
- P9.4 records a reproducible lock hash and does not edit the curve arrays after
  lock.
- P9.5 reconciles documentation and issues; no merge, tag, release, or issue
  close before approval.
- Open data only; no DUA; no provincial scale-out, portal, WS4/chain, OSeCAN, or
  `data` submodule change in P9.2-P9.4.

## 6. Constraints

- Open data only; no DUA.
- One phase, one parent issue (#40), one branch, native sub-issues.
- Do not modify the P4 BC layer, the 1,647-key/598-curve payload, frozen chain
  v5.1, official OSeCAN, or the `data` submodule.
- Do not import or call the quarantined basis-conversion path
  (`convert_and_score`, `load_basis`, or any basis-conversion function).
  Reusing the read-only join helpers from `qc_pilot.py` is allowed and
  documented in `qc_vri_level_check.py`.
- Raw QC curve arrays stay immutable; heavy inputs stay in `data/` or ignored
  `tmp/`; the parent repository tracks code, reports, and lightweight metadata.
- No tag, release, merge, or issue close without maintainer approval.

## 7. Artifacts

- `notes/reports/p9.1-vri-inventory.md` - inventory and usability gate.
- `workflows/national/vri_calibration/qc_front_end_check.py` - P9.2 verifier.
- `notes/reports/p9.2-qc-front-end.md` - P9.2 durable report.
- `tmp/qc_yield/qc_front_end_check/summary.json`, `metrics.csv`, `REPORT.md` -
  P9.2 machine and review outputs (untracked).
- `notes/reports/p9.3-qc-vri-check.md` - P9.3 level check (implemented
  2026-12-06; awaiting review).
- `notes/reports/p9.4-qc-curve-lock.md` - P9.4 lock (future).
- `notes/reports/p9.5-closeout.md` - P9.5 closeout (future).
- `planning/p9-national-vri-calibrated-yield.md` - this plan.
- `ROADMAP.md`, `CHANGE_LOG.md` - phase status and audit trail.

## 8. Status log

- 2026-12-06: P9 activated; P9.1 inventory completed and accepted. Option A
  per-polygon calibration was the initial interpretation.
- 2026-12-06: Scope corrected to the BC method. P9.2 reset from Option A to QC
  front-end verification. The Option A `qc_pilot.py`, BFEC-net, gross-QC, and
  BC-proxy runs are quarantined as a diagnostic negative result.
- 2026-12-06: P9.2 front-end verification completed. 674/674 curves pass the
  raw-backend, C2, validity, and status checks; 61 inflection proxy flags and
  14 fixed-join curves are labelled; 143 group-province target fallbacks are
  labelled; 47 stale embedded `metrics.valid` fields are reported but the
  authoritative `metrics.csv` and `tail_status` are valid. Raw QC catalogue
  hash unchanged; no curve arrays written. Awaiting review.
- 2026-12-06: P9.3 QC VRI level check implemented. The 21M IEQM sample has
  256,992 polygons / 1,747,151.9 ha; 189,818 positive `vmb_ha`; 119,243 matched
  and eligible (672,425.7 ha, 46 unique curves). At-VRI-age median 2.2272,
  p10 1.1151, p90 3.8647, area-weighted median 2.1845, total ratio 1.9899;
  exact age-100 median 1.4537 (185 eligible), age-class 90 at midpoint 90
  median 1.3182 (4,467), age-class 110 at midpoint 110 empty in the sample.
  The class cohorts are evaluated at their own midpoint ages, not V100. Raw
  curve hashes unchanged; no factor or basis conversion applied. Durable
  report:
  `notes/reports/p9.3-qc-vri-check.md`. Awaiting user review; P9.4 lock not
  started.
