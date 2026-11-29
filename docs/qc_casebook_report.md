# QC yield-curve casebook (PEP total-volume local curves)

Diagnostic QC-only casebook. No WS4, OSeCAN, chain, or data-submodule change.
The BC v4.11 grades are unchanged; QC is graded from the frozen QC PEP snapshot.

## Headline

- QC curves: **674**
- Operational: **81** — all explicit **GROUP** curves
- Review: **437**
- No-model / prior-only: **156** — all `BFEC_PRIOR`
- Exact-species **VERIFIED: 0**

| grade | curves | meaning |
|---|---:|---|
| VERIFIED | 0 | exact-species local evidence unavailable in QC PEP |
| PROVISIONAL | 0 | no group curve passed with only thin/held-out evidence |
| GROUP | 81 | local QC PEP group median passed the hard/level gate |
| DONOR | 0 | no local-n<10 curve had a passing donor payload |
| BFEC_PRIOR | 156 | BFEC/Natura merchantable prior only; never total truth |
| REVIEW | 437 | local group curve exists but fails the hard/level gate |
| NO_MODEL | 0 | every no-local curve has a BFEC prior label |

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
3. Interpolate the binned medians over core-height ages 1–200.
4. Apply the same hard display gate as BC: continuity, single peak, no
   adjacent jump, no flat post-peak plateau, no terminal collapse, CMAI age and
   value in range, peak/V100 in range, and local level |log| ≤0.20 or IQR
   alternative.
5. `GROUP` requires n≥20, primary group, held-out older-half median |log| ≤0.35,
   and a hard/level pass. Anything weaker is `REVIEW` or `BFEC_PRIOR`.

## Evidence

- Local n median on local-evidence curves: **829**
- Held-out older-half median |log|: **0.345** (near the 0.35 gate; not tuned)
- Local level median |log|: **0.000** by construction against the PEP bins
- Old v2 level median |log|: **0.244** — the prior v2 carrier is not level-safe
  against the QC PEP group median

## Families / dom_bio

| dom_bio | grade | curves |
|---|---|---:|
| Pessière à mousses | GROUP | 81 |
| Pessière à mousses | REVIEW | 131 |
| Pessière à lichens | REVIEW | 67 |
| Pessière à lichens | BFEC_PRIOR | 13 |
| Sapinière à bouleau blanc | REVIEW | 101 |
| Sapinière à bouleau jaune | REVIEW | 49 |
| Érablière à bouleau jaune | REVIEW | 64 |
| Érablière à tilleul | REVIEW | 25 |
| Toundra forestière | BFEC_PRIOR | 85 |
| no dom_bio | BFEC_PRIOR | 58 |

Only the Pessière à mousses spruce–fir group clears the gate. All other
dom_bio/group combinations are held in review or prior-only.

## Contact sheet

`tmp/qc_casebook/qc_contact_sheet.png` — 12 panels covering:
- 4 GROUP curves (QC PEP cloud/IQR, raw, old v2, local median);
- 6 REVIEW curves showing multiple peaks, CMAI/level failures, or jumps;
- 2 BFEC_PRIOR curves with no local PEP cloud and the BFEC merchantable prior
  drawn only as a dashed prior.

The contact sheet was inspected for empty panels, double peaks, jumps, and
level-high overlays. The BFEC panels are intentionally empty of QC PEP points:
there is no local total-volume evidence there, and BFEC is not a total curve.

## Export and publication

- Frozen snapshot: `tmp/qc_casebook/qc_casebook_snapshot.json`
- Casebook: `tmp/qc_casebook/qc_casebook.csv`
- Local curves: `tmp/qc_casebook/qc_local_curves.csv`
- Summary: `tmp/qc_casebook/qc_casebook_summary.json`
- Exporter: `workflows/ui/export_qc_casebook_ui.py`
- `v2_qc.json` is rewritten from the snapshot: 81 operational payloads,
  593 no-payload curves.
- `v2_status.json` QC records are graded: 81 operational, 437 review,
  156 BFEC prior/no-model. BC remains v4.11 (13 operational / 267 review /
  205 no_model).
- No operational curve is emitted without a v2 payload.

## Publication

- v4.12 static publication path: `ui_publications/national-portal-v4.12`
- Live origin: `http://127.0.0.1:8131/`
- QC grades are shown in the QC status/badge; the page reports QC group,
  review, and BFEC-prior counts. BC remains v4.11.

## Commit, tag, and live verification

- QC casebook/export source commit: `3baea11`
- v4.12 publication commit: `d2ab1bd`
- Annotated tag: `ui-national-portal-v4.12`
- Static service: `clews-ledger-static.service` points at
  `ui_publications/national-portal-v4.12`
- `http://127.0.0.1:8131/` returns **200**
- `PUBLICATION.json`, `v2_status.json`, and `v2_qc.json` return **200**
- Headless Chromium: header badge reads **v4.12 · ui-national-portal-v4.12**;
  no JavaScript console errors. The only network log entry is `/favicon.ico`
  404 (the publication does not ship a favicon); no app exception or failed
  status/payload fetch.
- No unexpected `D` entries in `git status`.

## Verification

- `python scripts/analysis/qc_casebook.py --write`
- `python workflows/ui/export_qc_casebook_ui.py`
- `python workflows/ui/export_v2_status_ui.py --check`
- `pytest tests/test_qc_casebook.py tests/test_ui_v2_status.py`
- `node --check ui/app.js`
- No unexpected deletions (`D`) in `git status`; no WS4/OSeCAN/chain/data
  submodule changes.
