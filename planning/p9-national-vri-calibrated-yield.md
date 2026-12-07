# P9: National VRI-calibrated yield layer - QC BC-method replication

| Field | Value |
| --- | --- |
| Phase | P9 |
| Parent issue | #40 (open) |
| Branch | `feature/p9-national-vri-calibrated-yield` |
| Status | P9.1 accepted 2026-12-06; P9.2 reset to QC front-end verification and verified 2026-12-06 (`pass_with_labelled_exceptions`, awaiting review); P9.3 QC VRI/RSYC check now uses a QC Schneider 2013 stem-only under-bark taper conversion and is `qc_taper_stem_merch_9cm_partial` (partial, not full like-for-like); P9.4 lock blocked pending user review; candidate group-level spruce_fir factor stopped/superseded; P9.5 closeout. No factor, no full basis conversion, no scaling, no tag, no merge. |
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
- Verify raw backend exact, `raw_exact`, and C2 at `J`; recompute
  `J = argmax(raw_volume) + 1` and report mismatches; require `c2_gap_at_J >=
  0`; cross-check metrics/prior `prior_area`.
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
  `metrics.valid` fields are reported as labelled metadata conditions. The
  hardened checks pass: `J = argmax(raw_volume) + 1` for 660/674 (the 14
  mismatches are the labelled fixed-join curves), `c2_gap_at_J >= 0` for
  674/674, and metrics/prior `prior_area` for 674/674.
- Gate: `qc_front_end_check.py` exits 0; every structural and hard check passes;
  labelled exceptions are reported; raw inputs are unchanged; review accepts
  the verification.

### P9.3 QC VRI level check

Status: implemented 2026-12-06, rerun on the BC-style stocked subset
(`st_ha >= 15`, `densite >= 30`), and now using the QC Schneider 2013
**stem-only under-bark taper** conversion. The status is
`qc_taper_stem_merch_9cm_partial`: it is a **partial** basis, not full
like-for-like, because QC VRI `vmb_ha` includes branches and uses a 9.0 cm
outside-bark top while the taper is stem-only under-bark. The taper-basis
ratios are diagnostics, not calibration targets; no factor is applied and P9.4
lock is blocked pending user review. The earlier total-basis 1.6265/1.0849
ratios and the candidate group-level spruce_fir factor remain invalid/stopped.

Join the QC 21M VRI to the 674 curve keys and compare the modified RSYC curves
with VRI on the **partial taper basis**. This is not a calibration and produces
no factor.

**Diagnostic focus.** The stocked group CMAI-window tables for **spruce_fir at
CMAI 85** and **deciduous at CMAI 60** are reported on both the total basis
(diagnostic) and the taper basis (partial), with the primary window ±10 years
and ±5/±20 sensitivity. The other groups (pine 60, larch 90, conifer_mixed 60)
are supporting only; pine and larch have no PEP taper species. The exact
age-100 and age-class 90/110 tables are supporting diagnostics. The taper
conversion is **not a full like-for-like basis**; the residual branch/bark
difference remains, and no gate is declared without user review.

- Input: QC 21M IEQM sample
  `data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/PRODUITS_IEQM_21M_GPKG.zip`
  (attribute tables; geometry not required).
- Join using the existing `qc_pilot` hierarchy: exact BEC + group +
  type-ecologique where available, then BEC + group, then group, then
  group-province; assign one curve per polygon with the existing closest-target
  and estate-join tie-break (smallest target distance, then CMAI distance, then
  UID). Report match-level counts and exclusions.
- Stocked subset (BC-style): `dendro_pee_tiges_ori.st_ha >= 15` on the
  `cat_co_cmp = 'TOT'` row and dominant-storey `etage_ori.densite >= 30`.
  `etage_ori` is joined to `pee_ori.et_domi` when that storey is present;
  otherwise the maximum `densite` row for the polygon is used. Ties are broken
  by null-last `densite` descending, `etage`, and `fid`; the ranked join
  returns one row per polygon. Missing fields are excluded and reported.
- QC taper basis (partial): use the measured PEP tree list
  `data/derived/national/bucking/qc_pep_validation_v0/tree_list.csv` and the
  Schneider 2013 registry
  `workflows/national/bucking/rules/qc_schneider2013_taper.csv`. For every
  supported tree, `total = taper.total_volume_m3(dbh, height,
  stump_height_m=0.15)`, `h9` is the under-bark 9.0 cm height by bisection, and
  `merch = taper.volume_between_m3(dbh, height, 0.15, h9)`, with
  `0 <= merch <= total`; weight by `expansion_factor_stems_ha` and aggregate
  by species/group. Group ratios: spruce_fir EPB/EPN/EPR/SAB, deciduous
  BOP/PEG/PET, conifer_mixed THO; pine/larch not available. Then
  `curve_merch_9 = curve_at_group_cmai * taper_ratio` and
  `ratio_taper = vmb_ha / curve_merch_9`.
- At-VRI-age ratio (BC-comparable): for each matched polygon with a positive
  curve volume, `R_age = VRI volume at VRI age / chosen curve volume at VRI
  age`. This mirrors the BC factor ratio before any clipping, but it is a
  level check only.
- Group CMAI window (total and taper diagnostics): group targets are
  spruce_fir 85,
  deciduous 60, pine 60, larch 90, conifer_mixed 60. For each eligible polygon,
  `curve_at_group_cmai = np.interp(group_target_cmai, 1..200, chosen_volume)`
  and `ratio_at_group_cmai = vmb_ha / curve_at_group_cmai`; window masks are
  `abs(age_vri_years - group_target_cmai) <= 5`, `<= 10`, and `<= 20`.
  Spruce_fir and deciduous are the focus groups; the other groups are
  supporting. Primary window is ±10 years; ±5/±20 are sensitivity. The
  diagnostic tables use the stocked subset; all-eligible and unstocked-only
  ratios are reported alongside. No row is gate eligible.
- Supporting diagnostics: at-VRI-age ratio, exact age-100 cohort, and
  age-class 90/110 cohorts. The exact age-100 cohort uses polygons with exact
  VRI age 91-110 and evaluates `R_100 = VRI volume / chosen curve volume at
  age 100` (V100). The age-class 90 and 110 cohorts are **not** age-100:
  compare VRI volume with the chosen curve at their own class midpoint, age 90
  or 110, and report them separately.
- Report median, p10, p90, mean, area-weighted mean, area-weighted median,
  total VRI m3, total curve m3, total ratio
  (`sum(VRI volume * area) / sum(curve volume * area)`), sample size, and 1:1
  plots. Include matched/eligible/excluded counts and cohort-loss breakdowns.
- Basis mismatch: QC VRI `vmb_ha` is gross merchantable (9.0 cm top with bark,
  15 cm stump, branches included, before defect), while the RSYC curve is total
  volume on the national basis. No QC-specific conversion exists in this work.
  The ratio is mixed-basis, not like-for-like, and not gate eligible. The
  stocked 1.6265/1.0849 ratios are diagnostic only, not calibration targets.
  Do not apply the ratio to any curve. A valid comparison requires a documented
  QC-specific conversion or an explicit not-like-for-like decision; BC used a
  BC-specific PSP conversion (7.5 cm whole-stem gross to net 12.5 cm).
- Deliverables: join table, ratio tables, 1:1 plots, the group CMAI-window
  diagnostic plot `qc_vri_cmai_window.png`, and
  `notes/reports/p9.3-qc-vri-check.md`.
- Result 2026-12-06: 256,992 polygons / 1,747,151.9 ha; 189,818 with positive
  `vmb_ha`; 119,243 matched and eligible (672,425.7 ha, 46 unique curves). The
  137,749 excluded polygons are 67,174 `no_volume` (634,722.9 ha) and 70,575
  `no_age` (440,003.3 ha); no group, BEC, type-ecologique, or candidate
  exclusion remains among positive-volume/age polygons.
- Stocked counts: 112,441 polygons / 633,479.8 ha of 119,243 eligible /
  672,425.7 ha. Excluded: 5,311 low basal area (31,408.8 ha), 1,104 low crown
  closure (5,358.1 ha), 387 both (2,179.0 ha), 0 missing fields. Marginal
  counts: 5,698 any low basal area, 1,491 any low crown closure. The etage
  join is exact for 2,589 polygons, fallback for 220,230, and missing for
  34,173 across the full sample; no polygon is duplicated.
- **Stocked total-basis diagnostic, primary ±10-year group CMAI window.**
  - **spruce_fir (CMAI 85):** 6,979 polygons / 40,868.9 ha; median 1.6265,
    p10 1.0241, p90 2.2481, mean 1.6403, area-weighted mean 1.6495,
    area-weighted median 1.6407; total VRI 6.221 Mm3 vs curve 3.800 Mm3,
    total ratio 1.6370.
  - **deciduous (CMAI 60):** 5,946 polygons / 36,061.8 ha; median 1.0849,
    p10 0.6981, p90 1.4814, mean 1.0886, area-weighted mean 1.0915,
    area-weighted median 1.0867; total VRI 5.282 Mm3 vs curve 4.997 Mm3,
    total ratio 1.0572.
- Stocked sensitivity ±5 years: spruce_fir 5,315 polygons / 31,277.9 ha,
  median 1.6500, p10 1.0168, p90 2.2836, total ratio 1.6586; deciduous 19
  polygons / 145.9 ha, median 1.2729, p10 1.0247, p90 1.5254, total ratio
  1.2572. The deciduous ±5 window is thin because 20-year class midpoints leave
  few stands within 55-65.
- Stocked sensitivity ±20 years: spruce_fir 29,788 polygons / 184,941.8 ha,
  median 1.7665, p10 1.1180, p90 2.4518, total ratio 1.7616; deciduous 6,031
  polygons / 36,537.6 ha, median 1.0851, p10 0.6980, p90 1.4856, total ratio
  1.0582. Stocked supporting groups at ±10: pine 775 polygons, median 2.5401,
  total ratio 2.4920; larch 0 polygons; conifer_mixed 264 polygons, median
  1.1250, total ratio 1.1223.
- Unstocked comparison at ±10: spruce_fir all-eligible 7,356 polygons, median
  1.5999, total ratio 1.5954; unstocked-only 377 polygons, median 0.6256,
  total ratio 0.7444. Deciduous all-eligible 6,118 polygons, median 1.0756,
  total ratio 1.0478; unstocked-only 172 polygons, median 0.5760, total ratio
  0.6603. All three scopes are mixed-basis diagnostics and non-gateable; the
  stocked 1.6265/1.0849 ratios are not calibration targets.
- **QC taper basis (partial).** 7,767 measured PEP trees, all tapered; 245
  below 9 cm under-bark at 1.3 m (merch = 0) and 415 endpoint-epsilon total
  retries. Weighted taper ratios: **spruce_fir 0.886815** (7,001 trees;
  9.1-57.0 cm DBH, 5.1-24.6 m height), **deciduous 0.915196** (737 trees;
  9.1-54.4 cm, 6.0-27.9 m), **conifer_mixed 0.955862** (29 trees; supporting).
  Pine/larch are not available (no PEP taper species).
- **Stocked taper basis, primary ±10 years.** spruce_fir 6,979 polygons /
  40,868.9 ha; median 1.8341, p10 1.1548, p90 2.5351, area-weighted median
  1.8501, total ratio 1.8459. Deciduous 5,946 polygons / 36,061.8 ha; median
  1.1855, p10 0.7627, p90 1.6187, area-weighted median 1.1874, total ratio
  1.1552. Taper ±5: spruce_fir median 1.8606, total ratio 1.8703; deciduous
  median 1.3909, total ratio 1.3737. Taper ±20: spruce_fir median 1.9920, total
  ratio 1.9864; deciduous median 1.1856, total ratio 1.1562.
- The taper conversion **does not close the gap**: total-basis 1.6265/1.0849
  becomes taper-basis 1.8341/1.1855 (median), because the stem-only under-bark
  taper lowers the curve denominator. The residual branch/bark and
  outside-bark-top difference remains; this is not a full like-for-like basis.
- Supporting diagnostics: at-VRI-age median 2.2272, p10 1.1151, p90 3.8647,
  area-weighted median 2.1845, total ratio 1.9899; exact age-100 median 1.4537
  (185 eligible), p10 0.9934, p90 1.9052, total ratio 1.4018; age-class 90 at
  midpoint 90 median 1.3182, p10 0.6937, p90 2.0421, total ratio 1.2973;
  age-class 110 empty in the sample.
- Hardening: assigned UIDs are checked against the 674-curve catalogue
  (`assigned_uid_missing` exclusion path; zero missing in this sample); class
  rows are asserted at age 90.0/110.0; catalogue size and 200-point chosen
  arrays are asserted before interpolation; `superficie` is required finite
  and non-negative; cohort loss counts are reported by reason. P9.2 now checks
  `J = argmax(raw_volume)+1` (660/674 match; 14 mismatches are labelled
  fixed-join curves), `c2_gap_at_J >= 0`, and the metrics/prior `prior_area`
  cross-check (674/674 match).
- The earlier candidate group-level spruce_fir factor 1.6131 is stopped and
  not applied; `tmp/qc_yield/qc_group_adjusted/` is marked
  superseded/unadjusted.
- Raw curve hashes unchanged; no curve arrays written; no factor applied. The
  QC taper conversion is a **partial** basis, not a full like-for-like
  calibration; the residual branch/bark difference remains.
- Gate: **pending user review** of the partial taper basis
  (`qc_taper_stem_merch_9cm_partial`). P9.4 lock is **blocked**; no factor,
  lock, scaling, tag, merge, or publication.

### P9.4 Lock

P9.4 is blocked: P9.3 is a partial taper basis, not a full like-for-like
comparison, and awaits user review. Do not freeze the curve set.

- Record the SHA-256 of `tmp/qc_yield/qc_tail_closure/curves.json`, the raw
  catalogue hash, the curve count, and the accepted P9.2/P9.3 evidence in
  `notes/reports/p9.4-qc-curve-lock.md` and
  `tmp/qc_yield/qc_front_end_check/lock.json`.
- No curve edit, re-selection, rescale, or rebase after lock. A later change
  requires a new review and a new hash.
- Deliverables: lock report and machine-readable lock manifest.
- Gate: a valid P9.3 like-for-like comparison (documented QC-specific
  conversion or explicit not-like-for-like decision) is accepted, and the
  recorded hashes reproduce the payload.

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
- P9.3 joins the QC 21M VRI with the existing hierarchy and reports the
  stocked group CMAI-window ratios for spruce_fir at CMAI 85 and deciduous at
  CMAI 60 on both the total basis (diagnostic) and the QC Schneider 2013
  stem-only under-bark taper basis (`qc_taper_stem_merch_9cm_partial`), with the
  primary ±10-year window and ±5/±20 sensitivity (median/p10/p90/
  area-weighted, sample size, plots). Stocked means `st_ha >= 15` on the TOT
  dendro row and dominant-storey `densite >= 30`; all-eligible and
  unstocked-only ratios are reported alongside. The other groups are
  supporting, and the at-VRI-age/exact-age-100/age-class tables are supporting
  diagnostics. The records state the taper is stem-only under-bark while VRI
  includes branches and a 9.0 cm outside-bark top, so the taper basis is
  partial and not full like-for-like; no factor is applied, the total-basis
  1.6265/1.0849 ratios are not calibration targets, and P9.4 is blocked
  pending user review.
- P9.4 records a reproducible lock hash after a valid like-for-like comparison
  is accepted and does not edit the curve arrays after lock.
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
- `workflows/national/vri_calibration/qc_taper_basis.py` - QC Schneider 2013
  stem taper basis builder.
- `tmp/qc_yield/qc_taper_basis/tree_taper.csv`, `species_ratios.csv`,
  `summary.json`, `REPORT.md` - taper outputs (untracked).
- `notes/reports/p9.3-qc-vri-check.md` - P9.3 taper-basis diagnostic
  (implemented 2026-12-06; updated 2026-12-07; awaiting review).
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
- 2026-12-06: P9.3 QC VRI level check implemented, then rerun on the BC-style
  stocked subset (`st_ha >= 15`, `densite >= 30`). The 21M IEQM sample has
  256,992 polygons / 1,747,151.9 ha; 189,818 positive `vmb_ha`; 119,243 matched
  and eligible (672,425.7 ha, 46 unique curves); 112,441 stocked (633,479.8
  ha). Excluded: 5,311 low basal area, 1,104 low crown closure, 387 both, 0
  missing. The etage join is exact for 2,589 polygons, max-densite fallback for
  220,230, and missing for 34,173 across the full sample; no duplicates.
  Stocked primary ±10: spruce_fir (CMAI 85) 6,979 polygons / 40,868.9 ha,
  median 1.6265, p10 1.0241, p90 2.2481, area-weighted median 1.6407, total
  ratio 1.6370; deciduous (CMAI 60) 5,946 polygons / 36,061.8 ha, median
  1.0849, p10 0.6981, p90 1.4814, area-weighted median 1.0867, total ratio
  1.0572. Unstocked-only ±10 medians: spruce_fir 0.6256 (total 0.7444),
  deciduous 0.5760 (total 0.6603). The candidate group-level spruce_fir factor
  1.6131 is stopped and not applied; `tmp/qc_yield/qc_group_adjusted/` is
  marked superseded/unadjusted. Assigned UID, class-age, catalogue/array,
  area, and cohort-loss checks were hardened; P9.2 checks J=argmax(raw)+1
  (660/674 match, 14 fixed-join mismatches), non-negative C2, and
  metrics/prior `prior_area` (674/674 match). Raw curve hashes unchanged; no
  per-polygon factor or basis conversion applied. Durable report:
  `notes/reports/p9.3-qc-vri-check.md`. Awaiting user review; P9.4 lock not
  started.
- 2026-12-07: P9.3 corrected to a **mixed-basis diagnostic**. The stocked
  1.6265/1.0849 ratios compare RSYC total volume on the national basis with QC
  VRI gross merchantable; no QC-specific conversion exists in this work. The
  summary status is `not_like_for_like_mixed_basis_diagnostic`, with
  `conversion_applied=false`, `like_for_like=false`, `gate_eligible=false`, and
  decision gate `not_estimable_without_qc_basis_conversion`. The ratios are not
  calibration targets; no factor is applied and P9.4 is blocked.
- 2026-12-07: P9.3 now uses the QC Schneider 2013 stem-only under-bark taper
  basis. All 7,767 measured PEP trees are tapered; 245 are below 9 cm
  under-bark at 1.3 m (merch = 0) and 415 use the endpoint-epsilon total
  retry. Weighted taper ratios: spruce_fir **0.886815** (7,001 trees),
  deciduous **0.915196** (737), conifer_mixed **0.955862** (29); pine/larch
  not available. Stocked taper ±10 medians: spruce_fir **1.8341**,
  deciduous **1.1855** (total-basis 1.6265/1.0849). The taper conversion does
  not close the gap; it widens the ratio because the stem-only under-bark
  taper lowers the curve denominator. Status `qc_taper_stem_merch_9cm_partial`;
  residual branch/bark and outside-bark-top difference remains; no factor,
  no lock, P9.4 blocked pending user review.
