# P9 QC Method Notes — Binding Requirements

These notes bind P9 QC work. Read them before touching P9 QC. They record
requirements already established in BC; the user is not required to restate
them for QC.

## 1. Carry the BC method forward without repetition

The BC method is: raw RSYC curve plus a sigmoid front targeting provincial CMAI
ages (BC: VDYP; QC: BFEC group × type-écologique weighted median), then
comparison of the modified curve to VRI as a level check.

The BC comparison used the **stocked subset**: `BASAL_AREA >= 15` and
`CROWN_CLOSURE >= 30`.

For QC, the analogous stocked filter is mandatory:
`dendro_pee_tiges_ori.st_ha >= 15` and dominant-storey
`etage_ori.densite >= 30` (joined through `pee_ori.et_domi`).

All-stand QC ratios are diagnostic only. The stocked ratio is the
BC-comparable result and the decision gate.

Do not require the user to repeat an established BC method requirement for QC.

## 2. QC decision cohort

- Primary decision groups: **spruce-fir (`spruce_fir`) at group CMAI 85** and
  **deciduous at group CMAI 60**.
- Primary window: ±10 years; report ±5 and ±20 as sensitivity.
- Other groups are supporting only.
- Report stocked and all-stand side by side. The stocked set is the gate.

## 3. What a ratio claim must show

- Actual QC VRI `vmb_ha` inventory observations, not just raw-vs-chosen curves.
- VRI distribution and the chosen curve at the group CMAI; n, area, median,
  p10, p90, area-weighted median, total ratio.
- Basis caveat: VRI `vmb_ha` is gross merchantable; RSYC is total volume. The
  ratio is a level check only; no conversion.
- Plots must show VRI inventory volume and the curve; raw-vs-chosen alone is
  insufficient.

## 4. Do not repeat these errors

- Do not use BC source definitions for QC.
- Do not call the 674 RSYC curves PEP curves or BFEC net curves; they are RSYC
  total-volume curves.
- Do not omit the stocked/crown-closure filter when comparing to BC.
- Do not apply an Option A per-polygon factor, basis conversion, or curve
  scaling without explicit user approval.
- Do not lock, tag, merge, or publish without user acceptance of the stocked
  spruce-fir/deciduous ratios.
- Do not present a ratio or panel that does not show the VRI inventory data
  behind it.
- Do not ask the user to repeat requirements already established in BC.

## 5. Current state

- P9.2 front-end verification: `eacfcb5`.
- P9.3 group CMAI check: `b72f835`; join-helper boundary `5846128`.
- The unstocked ratios (spruce-fir 1.60, deciduous 1.08) are superseded for the
  gate.
- The candidate 1.6131 `spruce_fir` level factor is stopped/superseded and is
  not applied.
- Stocked-filter rerun completed; mixed-basis correction and the QC Schneider
  2013 taper basis added 2026-12-07 (`qc_taper_stem_merch_9cm_partial`,
  partial).
- P9.4 lock and P9.5 closeout are **not** done.

## 6. Correction: QC VRI/RSYC mixed basis (2026-12-07)

- The RSYC curve basis is **national**, not BC-specific. BC and QC use the same
  curve basis; they differ in the VRI basis and conversion.
- BC VRI is net 12.5 cm with a BC-specific PSP conversion (7.5 cm whole-stem
  gross to net 12.5 cm). QC VRI is gross merchantable 9.0 cm top with bark,
  15 cm stump, branches included, before defect, with **no equivalent
  QC-specific conversion**.
- Do not equate RSYC total volume with QC VRI gross merchantable.
- The stocked spruce-fir 1.6265 and deciduous 1.0849 ratios are **mixed-basis
  diagnostics**, not calibration targets. They are invalid for the gate and
  must not be used for any factor or lock.
- Summary status: `not_like_for_like_mixed_basis_diagnostic`;
  `conversion_applied=false`, `like_for_like=false`, `gate_eligible=false`;
  decision gate `not_estimable_without_qc_basis_conversion`.
- No factor, scaling, or basis conversion is applied; P9.4 is blocked and not
  locked. A valid QC comparison requires a documented QC-specific conversion
  or an explicit not-like-for-like decision.

## 7. QC taper basis (partial; 2026-12-07)

- Use the Quebec Schneider (2013) stem taper from
  `workflows/national/bucking/rules/qc_schneider2013_taper.csv` on the measured
  PEP tree list
  `data/derived/national/bucking/qc_pep_validation_v0/tree_list.csv`.
- Per supported tree: `total = taper.total_volume_m3(dbh_cm, height_m,
  stump_height_m=0.15)`; find the under-bark 9.0 cm height `h9` by bisection;
  `merch = taper.volume_between_m3(dbh_cm, height_m, 0.15, h9)`; require
  `0 <= merch <= total`; weight by `expansion_factor_stems_ha`.
- Group species mapping: spruce_fir `EPB, EPN, EPR, SAB`; deciduous
  `BOP, PEG, PET`; conifer_mixed `THO` (supporting); pine/larch have no PEP
  taper species and are not available.
- Weighted taper ratios: **spruce_fir 0.886815** (7,001 trees), **deciduous
  0.915196** (737), **conifer_mixed 0.955862** (29). 7,767 trees total; 245
  below 9 cm under-bark at 1.3 m with merch = 0; 415 endpoint-epsilon total
  retries.
- Apply `curve_merch_9 = curve_at_group_cmai * taper_ratio` and
  `ratio_taper = vmb_ha / curve_merch_9`. Stocked taper ±10 medians:
  spruce_fir **1.8341**, deciduous **1.1855** (total-basis 1.6265/1.0849).
- The taper conversion does **not close the gap**; it widens the ratio because
  the stem-only under-bark taper lowers the curve denominator.
- Status `qc_taper_stem_merch_9cm_partial`; conversion applied true,
  like-for-like false, gate eligible false. Residual caveat: VRI `vmb_ha`
  includes branches and uses a 9.0 cm outside-bark top while the taper is
  stem-only under-bark; the stump is 0.15 m in both. This is a partial basis,
  not a full like-for-like calibration. No factor, lock, scaling, or tag;
  P9.4 remains blocked pending user review.
