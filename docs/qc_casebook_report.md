# QC yield-curve casebook (PEP total-volume local curves)

Diagnostic QC-only casebook. No WS4, OSeCAN, chain, or data-submodule change.
The BC v4.11 grades are unchanged; QC is graded from the frozen QC PEP snapshot.

> **Publication note (v4.18):** QC remains the live **v4.16 156/362/156**.
> The v4.17 QC `148/370/156` recorded on this page is staged and was not
> published in P4.1 or the P4.1 correction.

## Headline (v4.17)

- QC curves: **674**
- Operational: **148** — **121 GROUP + 27 PROVISIONAL**
- Review: **370**
- No-model / prior-only: **156** — all `BFEC_PRIOR`
- Exact-species **VERIFIED: 0**

The v4.17 decrease from 156 to 148 is a quality-bar demotion of one flat
cell, not threshold tuning. The Érablière à bouleau jaune × tolerant_hardwood
cell has a flat ~25-30 m3/ha group median across mature ages against a raw V100
of 178. Its eight curves (57, 73, 89, 121, 217, 241, 258, 435) are now REVIEW
with the explicit reason `flat group median; local tolerant_hardwood cell does
not identify a usable curve` and no payload. The unimodal fallback was
evaluated for that cell and still fails `flat_plateau`/`terminal_collapse`, so
it does not qualify. The five-parameter fallback rescued **0 of the 179**
`five_param_unacceptable` cells: the PEP bins peak at a noisy late age and then
collapse, so the same hard/level/held-out gate rejects every candidate. No
threshold was changed to change that result.

### Historical headline (v4.13, 5-parameter)

- QC curves: **674**
- Operational: **156** — **129 GROUP + 27 PROVISIONAL**
- Review: **362**
- No-model / prior-only: **156** — all `BFEC_PRIOR`
- Exact-species **VERIFIED: 0**

| grade | v4.12 PCHIP | v4.13 5-param | meaning |
|---|---:|---:|---|
| VERIFIED | 0 | 0 | exact-species local evidence unavailable in QC PEP |
| PROVISIONAL | 0 | 27 | thin or fallback group evidence, hard/level gate pass |
| GROUP | 81 | 129 | primary group n>=20, held-out <=0.35, hard/level pass |
| DONOR | 0 | 0 | no local-n<10 curve had a passing donor payload |
| BFEC_PRIOR | 156 | 156 | BFEC/Natura merchantable prior only; never total truth |
| REVIEW | 437 | 362 | no acceptable 5-param payload, hard/level fail, or held-out fail |
| NO_MODEL | 0 | 0 | every no-local curve has a BFEC prior label |

The 75-curve operational increase is not threshold tuning. The 5-parameter fit
replaces the PCHIP payload and removes bin-noise multiple peaks; all hard,
level, held-out, n, and fallback thresholds are unchanged from v4.12.

## Basis and age

- QC PEP volume is **`volume_total_m3ha`** (total volume). Merchantable
  `volume_merch_m3ha` is not pooled into the total curve.
- QC PEP age is **core-height age**. It is not BC total age; every QC record is
  flagged `age_basis=qc_pep_core_height` and `age_basis_mismatch_bc=true`.
- QC PEP exposes `leading_group`, not exact species. Therefore all local QC
  curves are explicit **GROUP** (or softwood/hardwood fallback) curves. No
  exact-species verification is claimed.
- BFEC/Natura is treated as **merchantable managed/AAC** prior only. It is
  flagged `bfec_merchantable_prior` and never emitted as a total v2 payload.

## Method

1. Map the QC curve's `bec` label to a PEP `dom_bio` code, and its
   `species_key` to a PEP `leading_group`.
2. Build 10-year PEP total-volume medians for `dom_bio × leading_group`.
   If the primary group has n<10 or <2 bins, use a softwood or hardwood
   fallback group and mark the curve `PROVISIONAL`/`REVIEW` as appropriate.
3. Fit the operational payload with the same smooth 5-parameter model used by
   the BC rotation-weighted casebook:
   `rotation.fit_five_param(bins.age, bins.median, bins.n)` followed by
   `rotation.curve_from_params(params)`. The curve is accepted only when
   `fit_status=ok`, R²>=0.50, and in-sample bin median |log|<=0.20. If the fit
   fails or is unacceptable, the PCHIP/binned median is kept as the observed
   display only and the curve is graded **REVIEW**; no bad fit becomes a
   payload.
4. Held-out test: fit the 5-parameter curve on the younger half only
   (`age <= median`), then compare it with the older-half **bin medians**.
   GROUP requires median |log|<=0.35. The PCHIP is not used for the held-out
   test.
5. Gate the 5-parameter curve with the existing pre-registered
   `workflows/ui/curve_quality_gate.evaluate` and level metrics against the
   same bins. GROUP requires n>=20, primary group, held-out <=0.35, and a
   hard/level pass. PROVISIONAL is only for thin (<20) or fallback evidence
   that still passes hard/level. Any hard/level failure, held-out failure, or
   unacceptable fit is REVIEW. Thresholds are not tuned.
6. Payload columns are QC PEP total volume only; the export payload is the
   5-parameter curve. `qc_local_curves.csv` and the snapshot carry method,
   parameters, and R².

## Evidence

- Local n median on local-evidence curves: **829** (518 curves with n>=10)
- Accepted 5-parameter fits: **339**; PCHIP-only reviews: **179**;
  no local evidence: **156**
- Fit R² median: **0.782**
- Held-out older-half median |log|: **0.290** over **339** accepted fits
  (GROUP 0.290; PROVISIONAL 0.195; REVIEW 0.405)
- Local level median |log|: **0.080** over **320** curves with level support
- Old v2 level median |log|: aggregate **withdrawn**. The exporter overwrites
  `v2_qc.json`, so after an export there is no independent old-v2 carrier to
  compare; re-reading it would compare the casebook payload with itself. The
  earlier 0.244 and 0.0 figures both depended on a pre-export carrier set, so
  the summary no longer publishes an aggregate. Per-record old-v2 columns are
  retained only as a diagnostic of whatever carrier was present at build time.

## Families / dom_bio

| dom_bio | GROUP | PROVISIONAL | REVIEW | BFEC_PRIOR | curves |
|---|---:|---:|---:|---:|---:|
| Pessière à mousses | 81 | 27 | 104 | 0 | 212 |
| Pessière à lichens | 0 | 0 | 67 | 13 | 80 |
| Sapinière à bouleau blanc | 0 | 0 | 101 | 0 | 101 |
| Sapinière à bouleau jaune | 16 | 0 | 33 | 0 | 49 |
| Érablière à bouleau jaune | 32 | 0 | 32 | 0 | 64 |
| Érablière à tilleul | 0 | 0 | 25 | 0 | 25 |
| Toundra forestière | 0 | 0 | 0 | 85 | 85 |
| no dom_bio | 0 | 0 | 0 | 58 | 58 |

Group cells that now clear the gate:

| dom_bio × group | curves | n | held-out | R² |
|---|---:|---:|---:|---:|
| Pessière à mousses × spruce_fir | 81 | 9173 | 0.290 | 0.941 |
| Sapinière à bouleau jaune × spruce_fir | 16 | 5909 | 0.107 | 0.952 |
| Érablière à bouleau jaune × pine | 24 | 554 | 0.087 | 0.685 |
| Érablière à bouleau jaune × tolerant_hardwood | 8 | 6304 | 0.337 | 0.606 |

PROVISIONAL: Pessière à mousses × hardwood fallback, 27 curves, n=419,
held-out 0.195, R² 0.819.

## Named curves that still fail

The named Érablière à bouleau jaune examples show the change directly:

| uid | species | v4.12 reason | v4.13 grade | v4.13 reason |
|---:|---|---|---|---|
| 56 | ABIE.BAL | multiple_peaks + cmai_age | REVIEW | cmai_age |
| 57 | BROADLEAF | multiple_peaks | GROUP | local_group_pass |
| 59 | PICE.GLA | multiple_peaks + cmai_age | REVIEW | cmai_age |
| 60 | PICE.MAR | multiple_peaks + cmai_age | REVIEW | cmai_age |
| 61 | PINU.BAN | multiple_peaks | GROUP | local_group_pass |

56/59/60 share the Érablière à bouleau jaune × spruce_fir cell (n=3033,
held-out 0.065, R² 0.941). The 5-parameter curve removes the bin-noise multiple
peak, but the gate's annual CMAI calculation peaks at age 1 (<15) because the
fit is nearly linear at young ages. That is a real pre-registered gate failure,
not a PCHIP artifact, so these 21 curves remain REVIEW. The casebook CMAI
metric ignores ages <10 and reports 2.75 @ 10 for this cell; the display and
gate CMAI definitions differ, and the stricter gate is retained.

Other named remaining failures:

- 58 LARI.LAR (Érablière à bouleau jaune × other_conifer, n=208, R² 0.218):
  `five_param_unacceptable`; PCHIP observed only.
- 72/74 ABIE.BAL/LARI.LAR in the same dom_bio family: PCHIP-only review.
- Sapinière à bouleau blanc × spruce_fir (34 curves, n=7225): held-out 0.405
  >0.35, grade REVIEW `heldout_bias`.
- Sapinière à bouleau jaune × pine (18 curves, n=829): held-out 0.751.
- Érablière à tilleul × tolerant_hardwood (3 curves, n=2005): held-out 0.376.
- Pessière à lichens × spruce_fir (39) and × softwood fallback (13):
  `cmai_value`.
- Sapinière à bouleau blanc × pine (36): `cmai_value+peak_v100`.
- Sapinière à bouleau blanc × other_conifer (19): flat plateau, terminal
  collapse, peak/V100, and level support.
- PCHIP-only fits (`five_param_unacceptable`, 179 curves): Pessière à
  mousses × pine (77) and other_conifer (27); Pessière à lichens × pine (15);
  Sapinière à bouleau blanc × tolerant_hardwood (12); Sapinière à bouleau
  jaune × other_conifer (9) and tolerant_hardwood (6); Érablière à bouleau
  jaune × other_conifer (11); Érablière à tilleul × other_conifer (5), pine
  (9), and spruce_fir (8).

## Contact sheet

`tmp/qc_casebook/qc_contact_sheet.png` — 12 panels:
- 4 GROUP cells (57 tolerant hardwood, 61 pine, 610 Pessière à mousses,
  224 Sapinière à bouleau jaune);
- 6 REVIEW curves (56, 59, 60, 58, 1000, 72);
- 2 BFEC_PRIOR curves (1300, 1644).

Each panel shows the QC PEP total cloud and IQR, raw RSYC, the 5-parameter
payload (blue solid; blue dashed for an accepted fit that still fails a gate),
the PCHIP binned median (dotted observed overlay), and level/held-out/R²
metrics. Old v2 is not overlaid because the export overwrites its carrier.
Inspection: the operational
5-parameter curves are smooth single-peak curves with no jumps, flat
post-peak plateaus, terminal collapse, or level-high mismatch; BFEC panels have
no total-volume payload and show the merchantable prior only as a dashed
reference.

## Export and publication

- Frozen snapshot: `tmp/qc_casebook/qc_casebook_snapshot.json`
- Casebook: `tmp/qc_casebook/qc_casebook.csv`
- Local curves: `tmp/qc_casebook/qc_local_curves.csv`
- Summary: `tmp/qc_casebook/qc_casebook_summary.json`
- Exporter: `workflows/ui/export_qc_casebook_ui.py`
- `v2_qc.json` is rewritten from the snapshot: 156 operational 5-parameter
  payloads, 518 no-payload curves.
- `v2_status.json` QC records: 129 GROUP + 27 PROVISIONAL operational, 362
  review, 156 BFEC prior/no-model. BC remains v4.11 (13 operational / 267
  review / 205 no_model, 4 verified 771/1117/1125/2424).
- No REVIEW/BFEC_PRIOR curve carries a total v2 payload, and no BFEC
  merchantable curve is emitted as total.

## Publication

- v4.13 static publication path: `ui_publications/national-portal-v4.13`
- Live origin: `http://127.0.0.1:8131/`
- QC grades are shown with `OPERATIONAL — GROUP` badges, `GROUP` basis badges,
  `NO TOTAL MODEL — BFEC PRIOR` labels, and operational/review/prior coverage
  counts. BC remains v4.11.
- The stale "QC: casebook pending (full QC PEP not yet audited)" copy is
  replaced by the actual QC grade counts and the group/core-height caveat.
- The yield status line now reads `V2 … operational (BC 13 + QC 156 …)` rather
  than attributing combined counts to BC. QC group cards show
  `QC group median · not species-specific · core-height age`.
- BFEC prior cards show `NO TOTAL MODEL — BFEC MERCHANTABLE PRIOR` with
  "merchantable managed/AAC prior; not total-volume truth" in the subtitle and
  badge tooltip.
- QC coverage shows operational, review, BFEC prior/no-model, and total.

## Commit, tag, and live verification

- 5-parameter QC source: `af02f54`
- Strict-JSON payload fix: `beb09b2`
- UI group/BC+QC copy fix: `49c2b51`
- Old-v2 flag cleanup: `f91eda8`
- Payload timestamp refresh: `9522fd3`
- Withdrawn old-v2 aggregate: `13c6222`
- v4.13 publication commit: `b1dbaa9`
- Annotated tag: `ui-national-portal-v4.13`
- Static service: `clews-ledger-static.service` points at
  `ui_publications/national-portal-v4.13`
- `http://127.0.0.1:8131/` returns **200**; `PUBLICATION.json`,
  `v2_status.json`, and `v2_qc.json` return **200**.
- Headless Chromium: header badge reads **v4.13 · ui-national-portal-v4.13**;
  no page or console errors; no failed payloads. The JSON payloads parse in
  strict mode (no `NaN` tokens).
- Live selected-curve checks: 57 shows `OPERATIONAL — GROUP` and
  `GROUP · tolerant_hardwood`; 56 shows `GROUP · spruce_fir` plus
  `V2 REVIEW REQUIRED`; 1300 shows `NO TOTAL MODEL — BFEC MERCHANTABLE PRIOR`.
  QC coverage reads `156 operational · 362 review` and
  `156 BFEC prior/no-model · 674 total`.
- No unexpected `D` entries in `git status`.

## Verification

- `python scripts/analysis/qc_casebook.py --write`
- `python workflows/ui/export_v2_status_ui.py`
- `python workflows/ui/export_qc_casebook_ui.py`
- `pytest tests/test_qc_casebook.py tests/test_ui_v2_status.py tests/test_ui_yield_curves_v2.py`
- `node --check ui/app.js`
- Operational payload audit: 156/156 have 200-point 5-parameter payloads;
  362 REVIEW and 156 BFEC_PRIOR have no payload; gate re-evaluation of all 156
  operational curves returns zero hard/level failures.
- No unexpected deletions (`D`) in `git status`; no WS4/OSeCAN/chain/data
  submodule changes.

## v4.17 flexible-fit review and flat-cell demotion

The pre-registered unimodal PCHIP fallback was implemented in
`scripts/analysis/unimodal_fit.py` and wired into `scripts/analysis/qc_casebook.py`.
It uses the same ten-year bins, the same hard/level gate, the same older-half
held-out limit (0.35), and the same GROUP/PROVISIONAL/REVIEW rules. It is
labelled `qc_local_unimodal` when it produces a payload. The five-parameter fit
remains the first choice.

Results on the 179 `five_param_unacceptable` curves (10 cells):

| Outcome | Curves | Cells |
|---|---:|---|
| Rescued to GROUP/PROVISIONAL | **0** | 0 |
| Still REVIEW | **179** | 10 |

The PEP bins in the failing cells peak at a noisy late age and then fall
sharply (for example Pessière à mousses × pine: bin peak 46.7 at 125, last
qualifying bin 16.3 at 105, sparse tail bins 13.0/15.0/6.1). The unimodal
construction therefore produces terminal collapse, flat post-peak plateau, or
CMAI/peak failures; the gate rightly rejects them. No threshold was changed.

The only operational-set change is the flat tolerant_hardwood cell:

| uid | species | v4.16 | v4.17 | reason |
|---:|---|---|---|---|
| 57 | BROADLEAF | GROUP | REVIEW | flat group median; local tolerant_hardwood cell does not identify a usable curve |
| 73 | BROADLEAF | GROUP | REVIEW | same cell-level reason |
| 89 | BROADLEAF | GROUP | REVIEW | same cell-level reason |
| 121 | BROADLEAF | GROUP | REVIEW | same cell-level reason |
| 217 | BROADLEAF | GROUP | REVIEW | same cell-level reason |
| 241 | BROADLEAF | GROUP | REVIEW | same cell-level reason |
| 258 | BROADLEAF | GROUP | REVIEW | same cell-level reason |
| 435 | BROADLEAF | GROUP | REVIEW | same cell-level reason |

The cell has n=6304 and a group median of roughly 25-30 m3/ha across mature
ages; its raw V100 is 178. The 5-parameter curve is a smooth low line, and the
unimodal alternative fails `flat_plateau`/`terminal_collapse`; neither is a
usable yield curve. The eight payloads are removed, and the status is REVIEW
for every curve in the cell.

Counts after v4.17: **148 operational (121 GROUP + 27 PROVISIONAL), 370
review, 156 BFEC_PRIOR**. All 148 operational records have 200-point payloads;
no review/BFEC record has a payload. The v2 QC `modelled` count is 148 and
`no_model` is 526 (the 156 BFEC records plus the 370 review records without a
payload). Contact sheet: `tmp/qc_casebook/qc_v417_operational_contact_sheet.png`
(4 unique operational cells, plus 57 and 58 for the demotion/fallback record).
