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
- The candidate 1.6131 `spruce_fir` level factor is stopped/superseded until
  the stocked ratios are known.
- Stocked-filter rerun completed, then corrected to a mixed-basis diagnostic
  (2026-12-07).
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
