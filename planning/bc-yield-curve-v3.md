# BC yield-curve v3 layer (P4.6)

Status: in progress / review-only (2026-12-02). The v3.5 front-end splice build
runs separately under `tmp/bc_all/v3/v35_splice/`; no v3.5 result is verified or
claimed here.

**2026-12-05 version correction:** the actual current artifacts are v3.10/final
(`tmp/bc_all/v3/v310_delivery/validation_v310.json` `all_pass=true` for 485;
`tmp/bc_all/vri_full_join/final/final_verification.json` `all_pass=true` for
1,252/final). v3.5 is historical/pending-superseded, not current; v3.8 is also
not current. P4.6 remains in progress (9-TSA extension; raw RSYC CMAI 1-27
blocker); see §10. No completion claim.

**2026-12-06 Option A decision:** the raw RSYC curves stay exact and the
stand-level calibration is accepted in the WS4/estate only; see §14.

Parent phase: #32 (P4 BC/QC Yield-Curve Sufficiency)
Task issue: #39 (P4.6)
Branch: `feature/p4-bc-qc-yield-curve`
Governing roadmap: `ROADMAP.md`, Phase 4
Working memory: `notes/bc_v3_dev_notes.md`

## 1. Purpose and scope

Build and review the BC 485-UID yield-curve v3 layer: one plausible
per-stand-type curve per UID, a corrected CMAI, and smooth volume trajectories
that a harvest-scheduling heuristic can follow. The layer supplies volume shape
and merchantable basis for the SCANFI spatial estate; it is not a portal
redesign, not a replacement for the live BC v4.21 set, and not a licence to use
SCANFI v3 fractions as age/AGB/species.

The v3 layer is a review candidate. No curve, metric, plot, or portal page from
this task is a live BC set or a policy/supply claim.

## 2. Workflow placement

- Phase P4, parent issue #32, branch `feature/p4-bc-qc-yield-curve`.
- Task P4.6, child issue #39, this planning note.
- Subtasks stay as checklist items in #39.
- P4.5 acceptance remains unchanged. P4.6 is a post-P4.5 follow-on and does not
  reopen P4.0-P4.5 acceptance.
- PR #38 remains the P4.5 close-out PR. The v3 work is not part of its evidence;
  do not merge, tag, close, or publish from this task.
- The separate v3.5 build is not duplicated here. This note and #39 record its
  status only after the build log, backend-conflict table, and verification
  exist.

## 3. Evidence recorded (2026-12-02)

Read-only verification of the existing build artifacts. These are recorded
results, not an independent rebuild.

| Version | Construction | Recorded result | Verdict | Evidence |
|---|---|---|---|---|
| v3 | Pinned 5-parameter with raw V100 anchor | 165/485 monotone; 111 bound-corner extremes; late fit worse than raw against PSP | Rejected | `tmp/bc_all/v3/REPORT.md` |
| v3.1 | Evidence-tiered | 134/194 all-three; 38 strict; donor/species-absent rows held raw | Rejected | `tmp/bc_all/v3/v31/REPORT.md` |
| v3.2 | Per-row hybrid candidate selection | Strict 45; 248/485 raw-identical (208 donor + 32 gap + 8 raw) | Rejected | `tmp/bc_all/v3/v32_hybrid/REPORT.md` |
| v3.3 test | Target CMAI plus warped observed shape | 191/191 target CMAI; 191/191 strict | Rejected with the full set | `tmp/bc_all/v3/v33_test/verification.json` |
| v3.3 full | Same, all 485 | 485/485 target CMAI; 0 emitted 2/20/24; 0 raw-identical; 424 plausible / 61 shape-limited | Rejected on shape | `tmp/bc_all/v3/v33/verification.json` |
| v3.4 | Global 5-parameter refit | No verified result recorded | Superseded | `notes/bc_v3_dev_notes.md` |
| v3.5 | Front-end splice | Build/status pending under `tmp/bc_all/v3/v35_splice/`; directory not present at the 2026-12-02 14:51 UTC audit | Required / pending | `notes/bc_v3_dev_notes.md` |

The v3.3 shape rejection is binding even though the numeric strict gate passed:
the curve panels are lumpy (12 inflections), and a numeric inflection count
alone is not sufficient evidence of smoothness.

## 4. Required v3.5 construction

| Element | Requirement |
|---|---|
| Backend | Keep the raw RSYC exactly for `a >= T`, where `T` is the per-stand-type CMAI target. No refit, smoothing, or substitution. |
| Front end | Fit a new smooth curve for `a < T` with exactly one inflection point. |
| Join | C1-continuous at `T`: value and first derivative match the raw backend. |
| CMAI | Front end low enough that `V(T)/T` is the global maximum of `V(a)/a`. |
| Mature/late | Inherited from the exact raw backend. The front end replaces only the early volume/MAI that pins the raw CMAI at 2/20/24. |
| Total shape | C2 front end; <=3 inflection points over the full curve; one volume peak; no ripples. |
| Not | Global 5-parameter refit (v3.4), warp (v3.3), or raw/current selection (v3.2). |

Backend-conflict check: for each row, test whether the exact raw segment
`a >= T` is compatible with the splice contract. Flag, do not edit, any row
where the raw backend prevents `V(T)/T` from being the global CMAI maximum,
prevents decline after `T`, breaks the C1 join, or pushes the total inflection
count above 3. Record the conflict reason with the row.

## 5. Acceptance gates

Gate labels follow the registry rule in `notes/bc_v3_dev_notes.md` §0.2: every
gate is tagged `user_directive`, `proxy`, or `diagnostic`, and only a
`user_directive` gate can produce a failure or infeasible status. The pre-flight
memo and post-flight failure review in §0.2 apply to every run.

- **CMAI target**: actual CMAI equals the per-row target; `V(T)/T` is the global
  CMAI maximum; zero emitted curves at 2/20/24; no raw target or raw fallback.
- **Shape**: front end exactly one inflection; total <=3; one volume peak; no
  ripples; actual curve panels inspected.
- **C2/C1**: front end C2; splice C1 at `T`; no steps, kinks, or lumps.
- **Splice backend**: raw RSYC exactly for `a >= T`; backend-conflict check
  passes or is flagged per row.
- **Late behaviour**: `V200/V100 <= 1.5`; decline after CMAI; no positive surge
  at the target CMAI.
- **Mature/late fit**: observed mature fit preserved; late fit improved; no raw
  V100 anchor.
- **Provenance**: target prior, n, and source tier logged per row; no composite
  forced as the stand type.
- **Data limits**: explicit reason/flag; no hidden raw curve.

A curve that passes the numeric gates but fails the panel inspection is
rejected. Do not relax a threshold to hide a shape failure.

## 6. Artifact boundary and proposed move set

Durable scripts and docs are proposed for `scripts/analysis/` and
`notes/reports/`. The move is not executed while the separate v3.5 build is
active, to avoid breaking its imports or paths. Heavy curve, metric, plot,
sheet, and cache payloads stay under `tmp/bc_all/v3/` and must not be committed.

| Source under `tmp/bc_all/v3/` | Proposed destination | Kind |
|---|---|---|
| `10_build.py`, `20_report.py`, `40_verify.py`, `lib_v3.py` | `scripts/analysis/bc_yield_curve_v3/base/` | Durable base code |
| `audit/audit_v3.py` | `scripts/analysis/bc_yield_curve_v3/audit_v3.py` | Durable audit code |
| `v33/10_build.py`, `v33/20_report.py`, `v33/40_verify.py`, `v33/lib_v33.py` | `scripts/analysis/bc_yield_curve_v3/v33/` | Durable v3.3 code |
| `v33_test/10_test.py`, `v33_test/20_report.py`, `v33_test/40_verify.py`, `v33_test/lib_v33.py` | `scripts/analysis/bc_yield_curve_v3/v33_test/` | Durable v3.3 test code |
| `v31/10_build.py`, `v31/lib_v31.py`, `v31_proto/10_proto.py`, `v31_proto/lib_v31.py`, `v32_hybrid/build_v32.py`, `v32_test/10_test.py`, `v32_test/lib_v32.py` | `scripts/analysis/bc_yield_curve_v3/rejected/` | Rejected-iteration archive |
| `REPORT.md` | `notes/reports/bc_yield_curve_v3/v3-report.md` | Durable report |
| `v31/REPORT.md`, `v31_proto/REPORT.md`, `v32_hybrid/REPORT.md`, `v32_test/REPORT.md` | `notes/reports/bc_yield_curve_v3/rejected/` | Rejected-iteration reports |
| `v33/REPORT.md`, `v33_test/REPORT.md` | `notes/reports/bc_yield_curve_v3/` | v3.3 evidence reports |
| `audit/AUDIT.md` | `notes/reports/bc_yield_curve_v3/audit.md` | Audit report |
| `verification.json`, `input_hashes.txt`, `build.log` and the v33 equivalents | `notes/reports/bc_yield_curve_v3/verification/` | Lightweight provenance (optional) |

Heavy outputs that stay in `tmp` and are not committed:

- Top-level `v3_curves.json`, `v3_curves_200.csv`, `v3_metrics.csv`,
  `v3_vs_raw_v2_summary.csv`, `v3_feasibility_summary.csv`,
  `first_batch_metrics.csv`, `first_batch.png`, `worst30.csv`, `worst30.png`,
  and `vri_ratio_by_uid.csv`.
- All `*_curves.json`, `*_metrics.csv`, `*_compare.csv`, `*_summary.csv`,
  `*_verdict.csv`, and `plots/` under `v31/`, `v31_proto/`, `v32_hybrid/`,
  `v32_test/`, `v33/`, and `v33_test/`.
- `audit/audit_curves.csv`, `audit/audit_duplicates.csv`, all `sheets/*.png`,
  `cache/*`, and `__pycache__/*`.
- `v35_splice/*` when it appears. Do not edit, move, or commit the running
  v3.5 output.

`notes/bc_v3_dev_notes.md` already lives under `notes/` and remains the working
memory. It is actively updated by the v3.5 task and is not rewritten here.

## 7. Non-goals and data boundary

- No portal publication, live BC v4.21 change, model-output overwrite, data
  submodule change, merge, tag, release, or parent close.
- No edit to the running v3.4/v3.5 outputs.
- No reopening of P4.0-P4.5 acceptance or PR #38's evidence.
- No commit of heavy curves, metrics, plots, sheets, or caches.

## 8. Next steps

1. Wait for the separate v3.5 build to produce `build.log`,
   `verification.json`, and the backend-conflict table under
   `tmp/bc_all/v3/v35_splice/`.
2. Read the outputs and check the splice contract: exact raw backend for
   `a >= T`, C1 join at `T`, exactly one front-end inflection, <=3 total,
   `V(T)/T` global CMAI maximum, zero curves at 2/20/24.
3. Inspect the actual curve panels and independently count inflections; check
   one volume peak and no ripples.
4. Compute the remaining gates and record every shape-limited and
   backend-conflict row.
5. Update this note, #39, `ROADMAP.md`, `CHANGE_LOG.md`, and `EVIDENCE_LOG.md`
   only with verified results.
6. If and only if the splice set passes review, prepare the review page and
   re-run the TSA 08 estate join on v3.5. Do not publish before review.

## 9. Full-BC VRI join and QC CMAI distribution (2026-12-05)

Evidence recorded for the frozen 485-curve layer and the final full-BC layer.
This section changes no live curve, gate, or review status in this note.

### 9.1 Full-BC VRI 2025 join

**Final full-BC layer (100% of the eligible frame, 2026-12-05).** The final
layer covers **1,647/1,647 demand keys** and
**4,240,756/4,240,756 eligible polygons**
(**47,523,330.7/47,523,330.7 ha**), with **0 unmatched** and **0 missing keys**.
Source: provincial VRI 2025 Rank 1 layer
(`femic-public-data/data/bc/vri/2025/VEG_COMP_LYR_R1_POLY_2025.gdb`, layer
`VEG_COMP_LYR_R1_POLY`). The final layer uses no old curve, overwrites no 485
row, and applies no new gate.

| Source group | Area ha | Share |
|---|---:|---:|
| `tile_exact` | 24,925,897.2 | 52.45% |
| `new_fit_catalog` | 8,051,957.7 | 16.94% |
| `new_fit_extended` | 7,365,398.1 | 15.50% |
| `donor_same_bec_species` | 1,139,351.2 | 2.40% |
| `donor_same_bec_group` | 2,348,998.1 | 4.94% |
| `donor_cross_bec_species` | 146,331.5 | 0.31% |
| `donor_cross_bec_group` | 389,349.1 | 0.82% |
| `cross_tile_exact` | 5,768.8 | 0.01% |
| `cross_tile_group` | 3,149,974.6 | 6.63% |
| `nearest_group_proxy` | 304.4 | 0.0006% |

**52.45% is tile-exact; 47.55% is new fit, VDYP donor, cross-tile, or labeled
proxy. The page does not claim all coverage is tile-exact.**

The 27 keys still invalid in the extended target were routed to 6
`cross_tile_exact` + 21 `cross_tile_group`; the 7 no-candidate keys (304.4 ha)
received `nearest_group_proxy`.

Validation: **1,252/1,252 added curves pass the four hard checks**;
**35/35 independent checks**; the existing 2,334,022 v3.10 rows are preserved;
the 485-curve delivery checksums are unchanged.

#### Tile-exact baseline (historical, superseded)

Before the final layer, the read-only attribute join of the same VRI layer to
the frozen 485-curve layer matched 2,334,022 polygons / 24,925,897.2 ha. That is
the tile-exact baseline, not the current coverage result.

| Frame | Polygons | Area ha |
|---|---:|---:|
| Provincial VRI 2025 | 7,154,522 | 101,830,983.6 |
| Eligible | 4,240,756 | 47,523,330.7 |
| Matched tile-exact | 2,334,022 | 24,925,897.2 |
| Not matched by tile-exact | 1,906,734 | 22,597,433.5 |

The tile-exact baseline covered 52.45% of the eligible frame and 24.48% of the
provincial VRI area; 299 of 485 curves were used. The final layer above
supersedes it and assigns every remaining polygon.

Unmatched polygons by class in the tile-exact baseline: `no_curve_for_bec`
1,858,855; `no_curve_for_bec_species` 41,178; `no_curve_species_unmapped`
3,403; `no_curve_for_tile` 3,298.

Top unmatched BEC zones in the tile-exact baseline: ESSF 9.505M ha (42.06%), SWB
2.437M ha (10.78%), SBS 2.102M ha (9.30%), MS 1.610M ha (7.12%), ICH 1.562M ha
(6.91%), CWH 1.192M ha (5.27%), MH 1.175M ha (5.20%), IDF 1.087M ha (4.81%).

TSA 08 reproduces the existing pilot result exactly on the checkpoint frame:
357,712 polygons / 3,767,849.3 ha / 42 UIDs, with UID equality 357,712/357,712.
TSA 08 is a validation sample, not the BC estate.

**Cause of the tile-exact gap (historical).** The 485-curve layer covers 65
tiles / 28 TSAs, but each tile carries only its source TSA's BEC set (TSA 08,
for example, has BWBS only). ESSF, SWB, SBS, MS, ICH, and other BECs inside
those tiles had no tile-local curve. The baseline join did not borrow curves
across tiles and did not use an old curve, so the gap was a curve-layer
coverage gap, not a join failure. The final layer closes it with new fits, VDYP
donors, cross-tile 485 candidates, and the labeled nearest-group proxy.

### 9.2 QC CMAI distribution

| Scope | Median CMAI ratio | Distribution |
|---|---:|---|
| 674-curve QC layer, unweighted | 0.411269 | 567 of 674 curves below 0.5 |
| Estate area-weighted: 31,372,513.2 ha / 833,496 DTs / 96 curves | 0.402642 | 74.33% below 0.5; 25.67% in 0.5-0.8; 0% at/above 0.8 |

The ratio is candidate CMAI value / VDYP CMAI value.

**QC proxy-flag count (674-curve layer).** 61 of the 674 valid curves carry the
`proxy_flag = inflection_count`: 47 curves with 4/6/8 total inflections, plus 14
curves resolved by the earlier join fix (`J = J_base − 5`). All 674 curves are
valid; there are 0 failures and 0 `taper_shape_unreachable`/`infeasible` rows.
Source: `tmp/qc_yield/qc_tail_closure/summary.json`; presentation copy:
`ui/public/qc_proxy_flags.json`.

Per `notes/bc_v3_dev_notes.md` §0.2, a proxy may raise a flag; it may not create
a failure. Only a `user_directive` gate can produce a failure or `infeasible`
status. The 61 inflection-count cases are flags on valid curves, not failures.

The 35 low-ratio count is the 485-curve BC layer, not the 674-curve QC layer.
That BC layer separately carries 35 low CMAI ratio flags, 208 mature Δ > 0.10
flags, and 14 curves with both; these are descriptive, not gates. The 674
proxy-flag count is not a BC 485-curve count, and the 35/208/14 counts are not
QC 674-curve statuses. The distribution is descriptive; it adds no gate and
changes no curve.

### 9.3 Artifacts and boundary

- `ui/bc-v310-review.html`
- `ui/qc-estate-join.html`
- `tmp/bc_all/vri_full_join/final/final_coverage_summary.json`
- `tmp/bc_all/vri_full_join/final/final_verification.json`
- `tmp/bc_all/vri_full_join/final/REPORT_final.md`
- `ui/public/bc_vri_final_coverage.json`
- `tmp/bc_all/vri_full_join/REPORT.md`
- `ui/public/bc_vri_full_join.json`
- `ui/public/qc_mai_distribution.json`
- `ui/public/qc_proxy_flags.json`
- `scripts/check_qc_proxy_flags.py`

No new gates, no old curve, no curve overwrite; the live BC default remains
unchanged.

## 10. 9-TSA extension and RSYC evidence (2026-12-05)

Status: in progress; no completion claim.

Actual current artifacts: v3.10/final. `validation_v310.json` is
`all_pass=true` for 485/485; `final_verification.json` is `all_pass=true` for
1,252/1,252 curves, 1,647/1,647 keys, 0 unmatched. v3.5 is
historical/pending-superseded, not current; v3.8 is also not current.

The 485 base exists. The 9-TSA extension applies the 485 logic (raw RSYC
backend, VDYP CMAI target, `J`/`s` front) to the extension keys. The RSYC pilot
covers 20 keys; the full missing-key set is 1,252. Pilot v2 is complete at
`tmp/bc_all/vri_full_join/rsyc_full/pilot/` (20/20 four hard checks; see
`REPORT_pilot_v2.md`); it is a pilot, not the extension build.

The inflection A/B test diagnosed two proxy effects: the 2-3 inflection hard
check caused the late-J cases, while the CMAI band caused the
heavy-suppression cases. The current blocker is raw RSYC CMAI 1-27; both
diagnoses remain open. No portal, live BC v4.21, model, data-submodule, or
curve change.

## 11. 9-TSA build (2026-12-05)

The nine missing TSAs (03, 13, 14, 15, 18, 31, 44, 45, 47) are now built with
the 485 logic. 221/221 catalog rows pass the hard checks (raw RSYC backend
exact, C2, 2–3 total inflections, CMAI age not 2/20/24); 0 failures. Raw RSYC
matches are 182 tile-species-exact and 39 tile-group-species at tile level; no
donor curve and no VDYP backend is used.

VRI join: 854,247 polygons / 9,827,498.0 ha; 529,882 eligible rows /
4,920,436.2 ha; 478,682 matched rows / 4,465,293.0 ha; 51,200 eligible rows /
455,143.2 ha unmatched. The unmatched rows are BEC/species combinations absent
from the nine-TSA catalog (`no_curve_for_bec`, `no_curve_for_bec_species`), not
join failures. 62 targets are above the raw shape's maximum achievable CMAI age
under the 2–3 inflection check; that is a raw-shape limit, not a catalog match.

Artifacts: `scripts/build_missing_tsas.py`,
`notes/reports/p4.6-missing-tsas.md`,
`notes/reports/p4.6-missing-tsas-plan.csv`,
`notes/reports/p4.6-missing-tsas-verification.json`; heavy panel and parquet
remain in `tmp/bc_all/vri_full_join/missing_tsas/`. No curve, data, portal, or
model change; no completion claim.

## 12. H4/SBPS pine local tile curve (2026-12-06)

The H4 tile carries the published RSYC volume model
`rsyc_volume_national_tile_pinu_con_h4`; it is a tile-level H4 PINU.CON model
with no BEC field, so it is not SBPS-specific. The 485 front/J/s logic was run
against every H4/SBPS PL and PLI VDYP catalogue CMAI target. The selected L
target (AU 2901000, CMAI 167, J=200, s=0.01) gives the delivered H4 key a
stocked-subset ratio of 1.0499 and a whole-key sparse diagnostic of 1.9214.

`H4|SBPS|PINU.CON` and any `H4|SBPS|pine` group key now attach that local
curve with source label `tile_exact` and note `tile_model_no_bec`; curve 2098 is
replaced only for those keys. The local curve is materialized in
`notes/reports/p4.6-h4-local-candidate.json` by
`scripts/analysis/h4_local_curve_candidate.py` and consumed by
`scripts/assemble_rysc_delivery.py`. The source mix moves by the H4 area only
(`tile_exact` +210,829.5 ha, `cross_tile_exact` -210,829.5 ha); 1,647 keys /
0 unmatched / 100% RYSC is unchanged. No other H4/SBPS species key, curve
record, or data payload changed.

## 13. Stocking scaler merchantable basis correction (2026-12-06)

The per-polygon stocking scaler originally converted the 7.5 cm whole-stem
curve total with the Boudewyn et al. (2007) Table 14 total-to-merchantable
fraction. Table 14 expects a full live-tree total, not a 7.5 cm whole-stem
volume, so the conversion double-counted the non-merchantable top and did not
represent VRI `LIVE_STAND_VOLUME_125` (net 12.5 cm, 30 cm stump, 10 cm top,
BEC decay/waste/breakage). The scaler now uses the observed BC PSP ratio
`VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5)` by species group and whole-stem volume
class (`workflows/national/biomass/merchantable_12_5.py`). The ratio table is
`workflows/national/biomass/parameters/psp_merchantable_12_5_ratio.csv`,
derived from 23,956 FAIB PSP visits; it is a basis conversion, not a yield
calibration.

TSA 08 audit (357,633 polygons / 3,766,662.2 ha): VRI 559.137 Mm3;
`scanfi_merch` 545.077 (0.9749); `schema_merch` 429.584 (0.7683); old curve
B14 289.187 (0.5172); corrected curve PSP 327.228 (0.5852). Full frame
(4,240,756 polygons / 47,523,330.7 ha): VRI 9,644.462 Mm3; corrected curve
merch 6,041.951 (0.6265); scaled 5,134.131 (0.5323); 70.0234% of area capped;
no-factor 0. Stocked subset (BA >= 15, CC >= 30) scaled/VRI 0.5119;
high-volume subset (VRI >= 150) 0.4895. The remaining shortfall is the curve
level, not the conversion basis. The factor cap was later raised to 10.0; the
accepted construction is recorded in §14.

## 14. Stocking scaler Option A decision (2026-12-06)

**Decision:** Option A accepted 2026-12-06. Keep the raw RSYC curves exact;
apply the stand-level calibration in the WS4/estate only. The factor is
`VRI net merchantable 12.5 cm / curve net merchantable 12.5 cm at VRI age`,
bounded 0–10; factors above 2 are explicit, not an error or a curve defect.
No curve is refit, reshaped, or replaced.

**Evidence (all eligible, 4,240,756 polygons / 47,523,330.7 ha; 1,647 keys;
598 curves):** area-weighted factor median 1.545744; 36.5759% of area has a
factor above 2 and 18.3793% above 3; 1.9165% is at the 10 bound. Scaled estate
merchantable is 9,574.549 Mm3 at the VRI age vs. VRI 9,644.462 Mm3
(scaled/VRI 0.9928), and 12,165.506 Mm3 at the WS4 rotation (1.2614× the
current VRI). The unscaled curve is 6,041.951 Mm3 at the VRI age, so the raw
RSYC curve is 0.6265× VRI before calibration. All 598 `raw`/`chosen`/`J`
arrays are unchanged.

**Rationale:** the above-2 tail is the raw RSYC curve level sitting below the
observed VRI at the same age; forcing the raw curve to VRI would be
province-specific curve fitting. The accepted construction instead uses
observed VRI volume as the extension mechanism: it applies to other Canadian
provinces that have VRI but no PSP/curve data, without changing the published
curve equations. The WS4/estate calibration is the production surface; the
raw-curve ratios remain diagnostics, not WS4 errors.

**Boundary:** no curve, payload, model, data-submodule, or live BC v4.21
change; P4.6 remains in progress and no completion claim is made. Page copy
and cache-bust `final-20261206g`; gate/QC/ruff evidence is recorded in
`EVIDENCE_LOG.md`.

## 15. P4.6 open items closed (2026-12-06)

### 15.1 No-stocked-subset keys (133)

The 133 keys with `stocked_pct=0` / no stocked VRI polygon now carry
`stocked_status=no_stocked_subset`, `stocked_area_ha=0`, and
`stocked_ratio=null` (not 0). They cover 10,477.9 ha / 572 polygons. The page
metadata/caption says “No stocked subset; stand-level scaled curve only.” and
does not display a stocked ratio for them. `bc_vri_final_coverage.json`,
`PANELS.md`, the page diagnostic paragraph, and
`DEFECT_CLASSIFICATION.md` record the 1,514/133 split. The delivery gate now
permits a null stocked ratio only when `stocked_status=no_stocked_subset` and
requires a finite ratio on every other key.

### 15.2 9-TSA VRI gap coverage layer

The 221-row nine-TSA catalogue leaves 51,200 eligible VRI rows / 455,143.2 ha
unmatched (`no_curve_for_bec` 11,216 rows / 123,285.9 ha;
`no_curve_for_bec_species` 39,984 rows / 331,857.3 ha). The separate gap build
inventories 262 `tile|BEC|species_group` keys and applies the same 485 logic:

- RSYC raw model at tile/ecological strata, exact species -> group -> lifeform
  -> generic backstop;
- target `same TSA/BEC/species -> same TSA/BEC/group -> donor catalog target
  -> raw RSYC CMAI age when >= 20`;
- 485 front/J/s construction and four hard checks;
- key-level PSP 12.5 cm net stand scaler
  `clip(VRI_merch / curve_merch_at_vri_age, 0, 10)`.

Result: **239/262 keys, 50,685 rows, 450,318.6 ha** resolved; **23 keys, 515
rows, 4,824.6 ha** unresolved and explicitly `no_rysc_source` /
`no_rysc_target` (IMA/BG/BAFA or raw RSYC CMAI below 20). **0** no-RSYC-model
and **0** no-valid-curve keys. All 239 resolved curves pass the four hard
checks. Target sources: 235 donor catalog, 4 raw RSYC, 23 none. Factor on the
resolved gap area: median 1.5152, p10 0.5547, p90 6.0871; 36.9005% above 2,
20.6698% above 3, 7.0522% at the 10 cap. This is a separate coverage layer; the
1,647-key payload and 598 curves are unchanged. Artifacts:
`tmp/bc_all/vri_full_join/nine_tsa_gap/` (`gap_join.parquet`,
`gap_summary.json`, `gap_curves.json`, `gap_panels.png`, `gap_inventory.csv`,
`REPORT_gap.md`); compact page copy
`ui/public/bc_nine_tsa_gap_summary.json`.

### 15.3 Above-raw-max CMAI targets (62)

Of the 221 catalogue targets, 62 exceed the delivered tile model's maximum
achievable CMAI age under the 2-3 inflection check. Retrying ecodistrict and
ecoregion strata with exact species -> group -> lifeform resolves **6 rows**
(`14_1401000`, `14_1402000`, `15_1502004`, `44_4402004`, `45_4501004`,
`45_4502006`) with curves that reach the original target and pass all four
checks. **56 rows are `cmai_target_unreachable`**; the target is unchanged and
the recorded gap is 1–79 years (median 23, total 1,345). The retry is
diagnostic only: no delivered curve or payload was replaced. Evidence:
`notes/reports/p4.6-cmai-target-disposition.md`,
`tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan_disposition.csv`,
`missing_tsa_plan_retry_curves.json`; the plan CSV carries the retry columns.

### 15.4 Factor > 2 monitoring by species group and BEC

`stocking_summary.json` now carries `factor_monitoring`, an area-weighted
factor table for every species-group × BEC cell (101 cells): mean, median,
p10, p90, share above 2 and above 3. The page shows a compact species-group
summary. The tail is concentrated in deciduous (57.76% above 2), spruce
(38.49%), pine (36.82%), and conifer_mixed (32.79%); IDF, PP, BG, IMA, and SBPS
are below 16% above 2. This is monitoring of the accepted Option A calibration,
not a new defect class.

**Boundary:** no curve array, 1,647-key payload record, delivered 9-TSA curve,
485 base, model, data-submodule, or live BC v4.21 value changed. Gates and
evidence are recorded in `EVIDENCE_LOG.md`.
