# P9: National VRI-calibrated yield layer

| Field | Value |
| --- | --- |
| Phase | P9 |
| Parent issue | #40 (open) |
| Branch | `feature/p9-national-vri-calibrated-yield` |
| Status | active; P9.1 reviewed and accepted 2026-12-06; P9.2 QC pilot rerun with the QC-specific BFEC net/gross basis; top-diameter and curve-payload basis flags open; gross-QC and BC proxy comparison runs retained; awaiting review; P9.3-P9.5 not started |
| Predecessor | P4 BC/QC yield-curve sufficiency (closed; PR #38 squash-merged as `8c52cec`) |
| Governing decision | Option A stand-level calibration accepted 2026-12-06 |

## 1. Purpose

Extend the accepted Option A stand-level calibration from British Columbia to
every Canadian jurisdiction with a usable Vegetation Resources Inventory (VRI)
or equivalent provincial/territorial forest inventory, using the national RSYC
curve set as-is. The phase does not fit province-specific PSP curves, does not
reshape RSYC curves, and does not replace the P4 BC layer.

## 2. Calibration contract

For each eligible stand/polygon:

```
factor = VRI net merchantable volume at 12.5 cm
         / curve net merchantable volume at 12.5 cm at the VRI age
factor = clip(factor, 0, 10)
scaled_volume = raw_curve_volume * factor
```

- `VRI net merchantable volume at 12.5 cm` is the observed inventory volume on
  the polygon. In BC this is `LIVE_STAND_VOLUME_125` (net 12.5 cm, 30 cm stump,
  10 cm top, BEC decay/waste/breakage).
- `curve net merchantable volume at 12.5 cm at the VRI age` is the RSYC curve
  converted to the same merchantable basis at the polygon's inventory age.
- The factor is applied at the stand/polygon level in the WS4/estate layer only.
  Raw curve arrays remain exact.
- Factors above 2 are explicit and monitored; the cap is 10.
- No province-specific PSP fitting, curve refit, or curve-shape replacement is
  permitted. A jurisdiction either supplies the observed volume basis or it is
  excluded with an explicit reason.

## 3. BC baseline (P4, already delivered)

- 1,647 keys / 598 curves / 100% RYSC.
- 4,240,756 eligible polygons / 47,523,330.7 ha.
- Area-weighted factor median 1.545744; 36.5759% of area above 2, 18.3793%
  above 3, 1.9165% at the 10 cap.
- Scaled estate merchantable 9,574.549 Mm3 at the VRI age vs. VRI 9,644.462 Mm3
  (scaled/VRI 0.9928); 12,165.506 Mm3 at the WS4 rotation (1.2614x VRI).
- Evidence: `planning/bc-yield-curve-v3.md` sections 9 and 14;
  `tmp/bc_all/vri_full_join/final/final_verification.json`.

P9 reuses the contract and machinery; it does not reopen P4 acceptance or
change the BC payload.

## 4. Tasks

### P9.1 Inventory provincial/territorial VRI volume fields

Child issue: #41. Status: inventory complete and reviewed 2026-12-06.

- Search `data/`, `data/manifests/`, `metadata/source-inventory.csv`, `docs/`,
  and `planning/` for VRI or provincial/territorial forest-inventory layers.
- Record jurisdiction, layer/path, format, volume field, year, license/access,
  coverage, and usability for all 13 jurisdictions.
- Name every missing jurisdiction and every non-conforming volume basis.
- No downloads. No data-submodule, model, portal, WS4, chain, or OSeCAN change.
- Deliverable: `notes/reports/p9.1-vri-inventory.md`.
- Gate: P9.1 must be reviewed before P9.2 starts; reviewed and accepted
  2026-12-06.

### P9.2 One-province pilot

Status: complete 2026-12-06 and awaiting review. Decision: Option 1
(documented, non-province-specific basis conversion) approved; QC first.
The QC-specific BFEC net/gross basis is the active run; the gross-QC and BC
proxy runs are comparison runs.

- Select one non-BC jurisdiction from the P9.1 review. The first choice is a
  jurisdiction whose inventory already provides net merchantable 12.5 cm volume
  and a usable stand age.
- If no non-BC jurisdiction meets the exact contract, do not silently
  substitute a gross or different-top-diameter field. Record the basis gap and
  obtain an explicit decision on either (a) a documented national basis
  conversion, (b) acquisition of a conforming layer, or (c) a BC method-control
  pilot instead.
- Build the join, apply `clip(VRI/curve, 0, 10)`, and verify raw curve arrays
  are unchanged.
- Deliverables: pilot join, summary statistics, validation checks, and a short
  pilot report. No page or chain integration yet.
- Implementation: `workflows/national/vri_calibration/qc_tree_ratio.py` and
  `workflows/national/vri_calibration/qc_pilot.py` (basis sources
  `qc_bfec_net_gross`, `qc_derived_12_5`, `bc_psp_proxy`).
  Outputs: `tmp/qc_yield/p9_qc_pilot_bfec/` (BFEC run),
  `tmp/qc_yield/p9_qc_pilot/` (gross-QC run), and
  `tmp/qc_yield/p9_qc_pilot_proxy/` (BC proxy run); each contains
  `qc_pilot_join.parquet`, `qc_pilot_summary.json`, `qc_ratio_table.csv`,
  `REPORT_qc_pilot.md`, and `qc_pilot_panels.png`. Committed report:
  `notes/reports/p9.2-qc-pilot.md`; QC ratio table:
  `notes/reports/p9.2-qc-ratio-table.csv`; validation:
  `notes/reports/p9.2-qc-ratio-validation.json`.
- BFEC basis: QC `vmb_ha` is gross merchantable 9.1 cm before defect; BFEC
  `.con` fixes `FCT_RED_* = 1.06383` (4% decay + 2% non-use; gross = net /
  0.94), so `VRI_net = vmb_ha / 1.06383`. The curve is treated as BFEC net
  merchantable managed/AAC and used as-is; the BC 12.5/7.5 ratio is not
  applied. **Flags:** the BFEC net top diameter is undocumented (VRI gross
  9.1 cm; the 6% is net/gross, not a top conversion; not net 12.5 cm), and
  the 674-curve payload is PEP total volume for the local curves. All 46
  curves selected by this sample are local PEP total-volume curves
  (`bfec_merchantable_prior=false`), so the run compares VRI net merchantable
  with curve total volume and is a basis-mismatch diagnostic.
- BFEC pilot result (`qc_bfec_net_gross`): 256,992 polygons / 1,747,151.9 ha;
  119,243 eligible polygons / 672,425.7 ha (60.4% of the volume-bearing
  area); factor median 2.053, p90 3.567, 52.5% of eligible area above 2,
  16.7% above 3, 0.86% at the 10 cap; VRI net 80.077 Mm3; curve unscaled
  42.811 Mm3, scaled 79.911 Mm3 at the VRI age and 129.420 Mm3 at rotation.
  Comparison: BC proxy median 2.650 / p90 5.810; gross-QC median 2.251 /
  p90 4.052. Raw curve hash unchanged.
- Gross-QC basis (`qc_derived_12_5`, comparison run): IEQM
  `dendro_pee_tiges_ori` rows with `cat_co_cmp = 'ESS'`, exact `dhpq`,
  `tige_ha`, `vmb_tige` / `vmb_ha`; ratio = area-weighted gross 9.1+ volume
  held by trees with DBH >= 12.5 cm, by species group and volume class. It is
  a gross DBH-threshold share, not a net 12.5 cm top/defect conversion; the
  tree table has no defect/net field. 52 cells (20 observed, 2 low-support,
  30 empty carried forward); 683,187 polygon-group rows / 1,848,321 tree
  records; all-species pooled ratio 0.9767. Gross-QC result: factor median
  2.251, p90 4.052, VRI 84.847 Mm3, scaled 84.618 Mm3 at age and 140.624 Mm3
  at rotation. BC proxy result: median 2.650, p90 5.810, VRI 55.659 Mm3,
  scaled 55.179 Mm3 at age and 105.730 Mm3 at rotation.

### P9.3 Scale to all jurisdictions with usable VRI

- Extend the pilot to every jurisdiction accepted at P9.2.
- Record excluded jurisdictions and the exact reason (no inventory, no volume,
  wrong basis, access-gated, no age, etc.).
- Keep one national key/catalog contract; do not create province-specific curve
  equations.

### P9.4 National page and WS4/chain integration

- Publish the national layer summary on the national page with explicit
  `model_estimate` labels where applicable.
- Connect the calibrated layer to the WS4/estate and chain handoff.
- Do not move frozen chain v5.1 or official OSeCAN.
- Preserve the P4 BC layer and its published labels.

### P9.5 Verification and closeout

- Run the in-scope test set, the national join audit, and a no-unexpected-change
  check on frozen artifacts.
- Reconcile `ROADMAP.md`, `CHANGE_LOG.md`, planning, parent/child issues, and the
  close-out report.
- No merge, tag, release, or parent close until the close-out report is
  approved.

## 5. P9.1 inventory method

Evidence surfaces, in order:

1. `metadata/source-inventory.csv` for the aggregate
   `provincial_forest_inventories` candidate and any per-jurisdiction rows.
2. `data/derived/national/inventory/provincial_open_inventory_audit_v1/` for
   the nine-jurisdiction audit (`source_table.csv`, `field_coverage.csv`,
   `gaps.csv`, samples).
3. `data/derived/national/inventory/provincial_open_inventory_density_v1/` and
   `..._distributions_v1/` for field-level volume evidence.
4. `data/manifests/qc-inventory-2023.csv` and
   `data/raw/qc_inventory/2023-ieqm-eighth/ACQUISITION.md` for QC.
5. `planning/bc-yield-curve-v3.md` and
   `tmp/bc_all/vri_full_join/final/final_verification.json` for BC.
6. `planning/national_expansion_plan.md`, `planning/bc_qc_pipeline_strategy.md`,
   and `metadata/source-reviews/casfri_v5_schema.md` for referenced but
   unarchived NB, YT, NL02, and ON sources.

A row is `usable = yes` only when the repository evidence names a
polygon-level net merchantable 12.5 cm volume field, a usable stand age, an open
license, and a layer that is present or already calibrated. Everything else is
`no`, with the reason recorded.

## 6. P9.1 result and P9.2 gate

The inventory is recorded in `notes/reports/p9.1-vri-inventory.md`.

Result: BC is the only jurisdiction with the exact Option A basis in the
repository evidence (net merchantable 12.5 cm plus stand age). No additional
jurisdiction currently meets the exact contract. QC (`vmb_ha`), SK (`GMVOL8`),
and NS (`TOTMRVOL`) expose merchantable volume on non-conforming bases; PE
(`gtv`) is gross total. AB, MB, NL, and NT lack stand-level volume; ON is
access-gated; NB and YT are referenced but not inventoried in the repository;
NU has no territorial forest inventory.

**Decision (2026-12-06).** P9.1 was reviewed and accepted; Option 1 approved a
documented, non-province-specific basis conversion, with QC as the first pilot
jurisdiction. P9.2 is complete and awaiting review. The review options were:

- approve a documented, non-province-specific basis conversion for a candidate
  such as QC, SK, or NS;
- acquire a conforming open layer for a jurisdiction that is referenced but not
  yet archived; or
- run a BC method-control pilot and defer national scaling until a conforming
  non-BC layer is available.

The decision is recorded on #41/#40. QC uses `qc_derived_12_5` (gross
12.5 cm DBH-threshold share) because no QC net 12.5 cm field is present; the
2026-12-06 net-field audit of every IEQM layer, the PEP GeoPackage, and the
BFEC sources is negative. `bc_psp_proxy` remains the comparison. This must be
reviewed before P9.3 scaling.

## 7. Acceptance criteria

- P9.1 covers all 13 jurisdictions and names every missing or non-conforming
  case.
- P9.2 pilot uses the exact Option A contract or an explicitly approved
  alternative; raw curves are unchanged; factor is bounded 0-10.
- P9.3 covers every jurisdiction accepted for scaling and records exclusions.
- P9.4 national page/WS4/chain integration is labelled and does not move frozen
  chain v5.1 or official OSeCAN.
- P9.5 in-scope tests pass or residual failures are accepted out of scope;
  documentation and issues are reconciled; close-out is approved before merge,
  close, tag, or release.
- All inputs are open data; no DUA-restricted data is used.

## 8. Constraints

- Open data only; no DUA.
- No tag or release without maintainer approval.
- One phase, one parent issue (#40), one branch, native sub-issues.
- Do not start P9.2 until P9.1 is reviewed.
- Do not modify the P4 BC layer, the 1,647-key/598-curve payload, frozen chain
  v5.1, official OSeCAN, or the `data` submodule.
- No province-specific PSP/curve fitting.
- Heavy provincial inventories stay in `data/` or ignored `tmp/`; the parent
  repo tracks code, metadata, manifests, and lightweight audits.

## 9. Artifacts

- `notes/reports/p9.1-vri-inventory.md` - inventory and usability gate.
- `notes/reports/p9.2-qc-pilot.md` - QC basis-conversion pilot summary.
- `workflows/national/vri_calibration/qc_pilot.py` - pilot implementation.
- `planning/p9-national-vri-calibrated-yield.md` - this plan.
- `ROADMAP.md`, `CHANGE_LOG.md` - phase status and audit trail.
- Future P9.3-P9.5 artifacts to be named in their child issues.

## 10. Status log

- 2026-12-06: P9 activated; parent #40 and child #41 created; branch
  `feature/p9-national-vri-calibrated-yield` opened; P9.1 inventory completed
  and awaiting review; P9.2 not started.
- 2026-12-06: P9.1 reviewed and accepted. Option 1 (documented,
  non-province-specific basis conversion) approved with QC first. P9.2 QC
  basis-conversion pilot completed and awaiting review. The basis source is
  now `qc_derived_12_5`: a gross 12.5 cm DBH-threshold share derived from the
  IEQM tree table, with the `bc_psp_proxy` run retained as comparison. A
  net-field audit of every IEQM layer, the PEP GeoPackage, and the BFEC
  `.yld`/`.con` sources found no populated net-volume or top-diameter field;
  `qc_net_12_5` was not run and no net conversion was invented. Raw curves
  unchanged; P9.3-P9.5 not started.
