# P10: National estate to supply grade

| Field | Value |
| --- | --- |
| Phase | P10 |
| Parent issue | #43 (open) |
| Branch | `feature/p10-national-estate-supply-grade` |
| Base | `feature/national-block-estate-v1` at `8cec5e1` |
| Status | activated 2026-12-08; P10.1 implemented and re-run (exit criteria partly met — maintainer decision open); P10.2 **second half implemented 2026-12-08** (the annualization rule is implemented on the block frame and the estate is re-run under both backbone decisions at 100/119/150 Mm³/yr on both screen cases; both decision records remain **proposed**); P10.2 **13-jurisdiction THLB/operability source inventory written 2026-12-08** (`metadata/source-reviews/thlb-operability-13-jurisdictions.md`; `usable_open` = **0** jurisdictions, so under open-data-only no legal THLB is usable anywhere), with the evidence and a BC `misc.thlb.tif` provenance governance finding recorded in `notes/adr/0011-p10-g2-land-base.md` — **not closed**; a **code review of P10.1/P10.2 was fixed and re-run 2026-12-08** (§2.3): evidence labels on every emitted table, computed validations in place of vacuous ones, a new estate-volume test module, and a retracted lint claim; a **second review round of `d5ae3fa` was fixed and re-run 2026-12-08** (§2.4): the factor-integrity and blank-eligible-area checks are now independently falsifiable, the evidence labels ride on the emitted v2 reproduction, `pattern_floor_applied` is part of the aggregate provenance contract, tamper tests prove each check can fail, and a failed build renames its own output directory instead of deleting it — all numerically inert; a **maintainer decision of 2026-12-09 moved the annualization curve axis to the published 1-200 years and the annualization was re-run** (§2.5) — **not numerically inert**: the rotation raw-peak range moves from 46-150 to 46-164 years, 65,570 eligible blocks change their MAI peak, and the estate-interaction with the published 1-150 estate is reported rather than resolved; an **NFI/NFD-derived national land-base proxy was built 2026-12-09** (§2.6) as evidence only — the existing land-base filter and its artifacts are untouched; a **maintainer decision of 2026-12-09 replaced the composition layer's geographic escalation with a broader species group inside the tile, and the reconciliation and estate were re-run** (§2.7) — factor p10/p90 move from 0.5956/1.2372 to 0.8283/1.1453 and cells outside 0.68-1.23 from 646 to 239, but the national p10/p90 criterion is **still not met** and nothing was tuned to close it; **three maintainer decisions of 2026-12-12 were implemented and the land base, the estate and the annualization were re-run** (§2.8): a new `permanent_exclusions` land base carrying **only permanent exclusions** (159,154,706.20 ha, `legal_thlb = false` everywhere, NU/PE and outside-ecoprovince blank never zero), the tile-group composition wired into the production `assemble_estate` path with the estate rebuilt, and the annualization re-run on `permanent_exclusions`, `v3_core30` and `v2_core30` at 100/119/150 Mm³/yr — the implied rotation on the 2024 FSD harvest area is **still outside the plausible 40-200 year band for eight jurisdictions** and the supply figure on the new land base is an **upper bound because access is unpriced** |
| Child issues | P10.1 #44, P10.2 #45 (native sub-issues of #43) |
| Predecessor | four unmerged national estate branches (see §9) |
| Governing decisions | G1 (national AAC and annualization) and G2 (THLB and operability) in `planning/national-rsyc-backbone.md`; decision records `notes/adr/0011-p10-g2-land-base.md` (backbone G2) and `notes/adr/0012-p10-g1-aac-annualization.md` (backbone G1), both **proposed — requires maintainer approval** |

## 1. Purpose

Promote the national block-frame estate from a diagnostic standing-stock
artifact to a supply-grade national estate.

The v1 estate (`national_rsyc_block_estate_v1`, built on
`national_block_frame_v1`) is explicitly **not** a supply estimate and **not**
policy grade. Two gaps separate it from supply grade.

### 1.1 Composition fidelity

The v1 estate reconciles two *independently front-ended* layers. The tile front
end attains its own CMAI-age target with its own `p`, `s`, and `J`; the
ecodistrict front end attains a tile-prior target with a different `p`, `s`, and
`J`. The layers therefore differ in shape as well as in level, so one scalar
cannot remove the error and both the factor spread and the off-control residuals
widen.

P10.1 replaces that with a true composition layer: the composition is composed
on **raw** curves, so the front end applies to the control only
(`pattern_d(a) = raw_ecodistrict_d(a) / raw_tile_control(a)`,
`composed_d(a) = tile_front_control(a) * pattern_d(a)`). The build now emits
`national_rsyc_block_estate_v2`; see
`notes/reports/p10.1-composition-fidelity.md` for the before/after report and
`notes/reports/national-block-estate-v2.md` for the re-run artifact report.

| quantity | v1 build | v2 build (P10.1) | backbone 3.4 reference |
| --- | --- | --- | --- |
| control factor p10 | 0.5952 | 0.5956 | 0.84 |
| control factor median | 0.9609 | 0.9636 | 1.00 |
| control factor p90 | 1.5016 | 1.2372 | 1.08 |
| control factor min / max | 0.1785 / 5.1118 | 0.1797 / 4.1697 | range 0.68-1.23 |
| cells outside 0.68-1.23 | 1,026 | 646 | — |
| relative RMSE 50/150 (median) | 0.104949 | 0.008378 | ~0.6% |
| relative RMSE 50/150 (median, ecodistrict-level keys only) | — | 0.005742 | ~0.6% |

The 2026-11-18 backbone test compared *raw* RSYC tile and ecodistrict curves,
which share `b2`, `b3`, and `b4` per species and differ only in `b1`; one scalar
therefore removed almost all level and shape error. A true composition layer
restores that property: the raw ecodistrict **relative pattern** is carried and
the tile front-end curve supplies the control. In the regime the test covered —
control cells whose composition keys are all at ecodistrict level, 1,615 cells
and 87.3% of national area — the re-run reproduces it (factor p10 0.8206 /
median 0.9805 / p90 1.1529; median RMSE 50/150 0.574%). The 1,014 control cells
(12.7% of area) that carry an ecoregion, ecoprovince, or ecozone fallback key
are what keeps the national factor distribution wider than the test range; that
gap is an input property and is reported, never tuned.

### 1.2 Land base and annualization

The v1 estate applies no THLB filter, no operability filter, no AAC, and no
annualization. Its area basis is SCANFI gross treed area on the block frame
(411,250,630.32 ha; 6,807,192 cells; 1,984,017 blocks; 384 tiles; 13 provinces),
with 8,392,121.46 ha (2.0406%) carried as `tile_fallback`.

G1 and G2 are undecided in `planning/national-rsyc-backbone.md`:

- **G2 — THLB and operability.** SCANFI's 422.5 Mha is gross treed area with no
  THLB or operability filter; it is 1.145x the NFI Table 4.0 forest-land
  benchmark. Gate: define the national land-base filter, or report gross and
  THLB separately; no national total until decided.
- **G1 — National AAC and harvest scenario; annualization.** RSYC gives m3/ha by
  age, so annual supply cannot be derived from RSYC alone. Remaining: the
  provincial AAC trajectory and the annualization rule linking landbase yield to
  the adopted harvest level; yield and harvest level stay separate.

Both are decisions, not acquisition wishes. The model can proceed with explicit
flags, but it cannot publish a national supply total until G1 and G2 are decided.

#### Annualization result (2026-12-09 re-run, diagnostic only)

The WS4 whole-block scheduler is applied unchanged to the **eligible** blocks of
the P10 estate. The harvest unit is a whole block and the harvested area of that
block is its eligible land-base area; the yield layer is the P10.1 composed
curve, rebuilt from the published inputs and verified against
`national_rsyc_block_estate_v2` to 1.064e-12 m³/ha over 1,984,017 blocks on that
artifact's own 1-150 axis.

| screen case | level | target (Mm³/yr) | annual mean (Mm³/yr) | shortfall (Mm³/yr) | harvest events | unique blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `v3_core30` | 100m | 100.00 | 87.22 | 12.78 | 417,240 | 392,063 |
| `v3_core30` | 119m | 118.98 | 98.88 | 20.10 | 486,181 | 456,550 |
| `v3_core30` | 150m | 150.00 | 109.25 | 40.75 | 536,071 | 491,944 |
| `v2_core30` | 100m | 100.00 | 87.28 | 12.72 | 409,003 | 383,746 |
| `v2_core30` | 119m | 118.98 | 98.90 | 20.08 | 477,306 | 447,613 |
| `v2_core30` | 150m | 150.00 | 109.29 | 40.71 | 525,970 | 481,810 |

The eligible land base does **not** sustain the 119 Mm³/yr base: BC meets its
frozen share, YT and NT overshoot their very small shares, and AB, SK, MB, ON,
QC, NB, NS, NL and PE record shortfalls in every period. PE and NU carry no
eligible area at all. The rotation floor is **never applied**: the raw MAI peak
of every eligible block lies between 46 and 164 years, so the 40-year floor and
the 200-year cap are both flagged and both applied zero times. See
`notes/reports/p10.2-annualization.md`.

**Superseded on 2026-12-12 by §2.8**, which re-runs the annualization on the
`permanent_exclusions` land base of record and on both screen cases, with the
tile-group composition applied. The figures above are kept as the record of the
2026-12-09 run.

The annualization now evaluates the composed curve on the **published 1-200 age
axis** (maintainer decision of 2026-12-09, `notes/adr/0012-p10-g1-aac-annualization.md`
§Amendment) while the published estate still evaluates the same curves on the
RSYC operational range 1-150 and holds them at that bound. 206,408 blocks
(67,130 eligible) therefore carry a different volume in the schedule than in the
estate; the worst block differs by 152,381.5 m³ and the signed national
difference is +8,639,745.9 m³. Whether the estate also moves to the 1-200 axis
is a **maintainer decision** and is reported, not resolved.

## 2. Tasks and subtasks

### 2.1 P10.1 — Composition fidelity: ecodistrict composition as a true composition layer

Child issue: #44. Status: implemented and re-run 2026-12-08; **not closed** — the
national factor p10/p90 criterion is not met (see §3.1 and
`notes/reports/p10.1-composition-fidelity.md` §5) and needs a maintainer
decision on the hierarchy-fallback composition gap.

- [x] Replace the independently front-ended ecodistrict composition with a true composition layer (raw ecodistrict relative pattern reconciled to the tile front-end control)
- [x] Re-run the control-factor reconciliation and the diagnostic estate
- [ ] Factor p10/p90 inside roughly 0.84-1.08; residual RMSE at 50/150 near the backbone 0.6% — **residual met in substance** (median 0.838% nationally, 0.574% on ecodistrict-level keys); **factor not met nationally** (p10 0.5956, p90 1.2372)
- [x] No clipping, tuning, or refitting of the factor
- [x] Report factor/residual distributions before and after

### 2.2 P10.2 — Land base and AAC/annualization decisions

Child issue: #45. Status: **both halves implemented 2026-12-08; not closed**. The
two decision records are written and **proposed**, not accepted; the per-block
land-base filter is built and joined to the block frame; the annualization rule
is implemented and the estate is re-run under both decisions at 100/119/150
Mm³/yr on both screen cases. The re-run is a **shortfall** result, not a
sustained supply figure, and no supply total is published.

- [x] Inventory open THLB/operability sources per jurisdiction with licence and coverage — **met 2026-12-08**: the full 13-jurisdiction source table (publisher/dataset, signal field, format, vintage, coverage, exact licence, access URL, legal-THLB vs proxy, verdict, confidence) is written at `metadata/source-reviews/thlb-operability-13-jurisdictions.md`, and the evidence is summarized in `notes/adr/0011-p10-g2-land-base.md` §Context. Verdict counts: **`usable_open` = 0**; `access_restricted` = BC (legal TSR THLB, Access Only) and NT (FVI on request/agreement); `open_but_not_legal_thlb` = SK, MB, ON, QC, NB, NS, PE, NL, YT; `none_found` = AB and NU. Under open-data-only, **no legal THLB is usable in any jurisdiction**. The research's `[GAP]` markers (unverified field names/code values, the PEI licence conflict, the CASFRI schema-only caveat, the NT Zenodo derivative's redistribution licence) are preserved unresolved.
- [x] Write the G2 land-base decision record (gross vs THLB; per-province availability; fallback policy) — `notes/adr/0011-p10-g2-land-base.md`, status **proposed — requires maintainer approval**
- [x] Implement the land-base filter on the block frame with per-province coverage and fallback flags — `scripts/national/build_block_landbase_filter.py`, tests in `tests/test_block_landbase_filter.py`, report `notes/reports/p10.2-block-landbase-filter.md`
- [x] Write the G1 AAC/annualization decision record — `notes/adr/0012-p10-g1-aac-annualization.md`, status **proposed — requires maintainer approval**
- [x] Implement the annualization rule and re-run the estate under both decisions — `workflows/national/rsyc_block_estate/annualization.py` and `annualization_build.py`, `scripts/national/build_p10_annualization.py`, tests in `tests/test_p10_annualization.py`, report `notes/reports/p10.2-annualization.md`. The WS4 whole-block scheduler is called unchanged; the P10 side of the join (composed curves, block rotation, eligible land base, replay reconciliation) is new.
- [x] Estate remains diagnostic (`model_estimate`, `sensitivity_only`, `national_claim=false`) until the maintainer approves — every emitted annualization row carries `model_estimate`, `sensitivity_only = true`, `national_claim = false`, `policy_grade = false`, `supply_total_published = false`, `curve_evidence_tier`, `selected_level`, `control_total_source`, `control_factor`, `weight_source`, `area_basis`, and `benchmark_status`

### 2.3 Code review of P10.1/P10.2 — findings and fixes (2026-12-08)

A review of the P10.1/P10.2 implementation raised three majors, seven minors,
and three nitpicks. All were fixed in one commit and the estate, the land-base
filter, and the annualization were **re-run** afterwards. **No factor, area,
volume, schedule, eligibility, rotation, or composition value changed**, and the
before/after comparison is bit-identical at full float precision (see §7).

| finding | fix |
| --- | --- |
| M1 — unlabelled emitted tables | `factors.csv` and the land-base province x ecoprovince table now carry the five evidence labels; the v2 reproduction stays byte-identical and a labelled copy `reproduced_v2_by_ecoprovince_labelled.csv` is emitted |
| M2 — vacuous and hardcoded validations | blank-eligible-area check, `factors_not_clipped_or_tuned`, and `shortfall_recorded_per_province` are now computed; two tests were rewritten to exercise production code |
| M3 — estate volume path untested | new `tests/test_p10_estate_volumes.py` (10 tests) with tamper cases |
| m1 — `pattern_floor_applied` not propagated | carried into `estate_blocks` and the annualization ledger |
| m4 — artifacts written before the gate | the gate runs before any write in the estate CLI and the annualization `main` |
| m5 — `_composition_source` never returned `none` | it now does, and the coverage check can fail |
| m6 — global `weight_source` vocabulary | per group, as the annualization already does |
| m7 — inner / left joins in the replay check | validated `one_to_one` outer merge with an explicit completeness assertion |
| nitpicks | `TileProductionLibrary.raw()` returns a copy; dead `ROTATION_COLUMNS` removed; stale "(v1)" docstring fixed |

**Lint retraction.** The earlier P10.2a/P10.2b entries claimed `ruff` was
clean. That claim is **retracted**: the bare `ruff` executable is not on `PATH`,
so those runs were almost certainly made under an unrecorded narrower
`--select`. Under the project venv binary (`.venv/bin/ruff`, ruff 0.17.5) and
the repository's real default rule selection — there is no ruff config and
`--isolated` is identical — the default invocation found one **pre-existing**
`ISC004` at `workflows/national/rsyc_block_estate/report.py:199`, which
reproduces against `HEAD`. It is fixed by parenthesising the concatenation; the
string is byte-identical and no rendered report line changed.

### 2.4 Second code review of P10.1/P10.2 — findings and fixes (2026-12-08)

A re-review of `d5ae3fa` returned **REQUEST_CHANGES** with two majors and
several minors. All are fixed in one commit and the estate, the land-base filter
and the annualization were **re-run** afterwards. **No factor, area, volume,
schedule, eligibility, rotation or composition value changed**, and every listed
value is bit-identical at full float precision (see §7).

| finding | fix |
| --- | --- |
| M1 — `factors_not_clipped_or_tuned` was unfalsifiable | the check no longer recomputes `control_100 / composed_100` from the same stored tuples; `_recomputed_factors` recomputes the control value at age 100, the area-weighted composed value at age 100 and the factor from the raw ecodistrict curves, the tile front-end control curve, the raw control curve and the cell areas, and the stored factor **and** stored control/composed values are compared with that independent recomputation. Clipping is detected by comparing against the pre-clip value; a factor sitting on a backbone bound is counted and reported but is only an offence when it also differs from its own recomputed value |
| M2 — the blank-eligible-area check could not fail | the blank-eligible cell ids are now built from the land-base frame **before** any `keep` filter, the cell ids actually present in the harvest unit are built from the fragments, and the intersection must be empty. The vacuous pre-filter raise is removed, `blank_cells_checked`, `harvest_unit_cells_checked` and `harvest_fragments_checked` are three separate numbers, and `pass` is false when a blank cell reaches the harvest unit |
| Item 1 — the loader justification was false | `load_v2_cases` requires a superset and selects a subset, so the five evidence labels are now emitted **on** `reproduced_v2_by_ecoprovince.csv`; the labelled sibling is retired and the false claim is retracted in the durable report |
| Item 7 — `pattern_floor_applied` dropped by aggregates | added to `annualization.PROVENANCE_COLUMNS` so every aggregate and `build_schedule_frame` carry it, and added to the annualization test fixture |
| Items 2–4, 9–10 — "can fail" was asserted, not proven | new tamper tests: a tuned stored factor, an edited stored `composed_100`, a factor clipped to a backbone bound, a fallback cell leaving factor one, a blank-eligible cell injected into the harvest unit, a dropped shortfall row, a dropped scheduler row, a replay-only row, and a scheduler row missing from the replay |
| Item 12 — misleading assurance and duplicated work | the estate report now names the three emitted tables exactly instead of "every emitted table"; `_factor_integrity` is computed once per grain and reused; the land-base gate runs before the reproduced/labelled writes (the reproduction is staged outside the artifact directory and read back through the v3 loader); on a validation failure no gate deletes anything — the run's own output directory is renamed to `<dir>.failed-<UTC timestamp>` |

### 2.5 Maintainer decision on the annualization curve axis, and a blank-check fix (2026-12-09)

Two changes, both in `workflows/national/rsyc_block_estate/annualization.py` and
`annualization_build.py`, with the annualization **re-run** afterwards. The
first is **not numerically inert**; the second is.

**A. The curve axis moves to the published 1-200 years (maintainer decision).**
The annualization now evaluates the composed curve on the published 1-200 age
axis for rotation determination and for scheduling volumes, and no longer holds
it at the 150-year RSYC operational bound. The decision, its date and its
consequences are recorded in `notes/adr/0012-p10-g1-aac-annualization.md`
§Amendment.

| quantity | before | after |
| --- | --- | --- |
| rotation raw peak range (years) | 46-150 | 46-164 |
| rotation floor applied (eligible blocks) | 0 | 0 |
| rotation cap applied (eligible blocks) | 0 | 0 |
| blocks whose MAI peak moved | — | 65,570 |
| eligible blocks | 734,008 | 734,008 |
| eligible area, `v3_core30` / `v2_core30` (ha) | 72,169,507.26 / 73,200,962.75 | unchanged |
| annual means, `v3_core30` 100/119/150m (Mm³/yr) | 87.18 / 98.45 / 109.34 | 87.22 / 98.88 / 109.25 |
| annual means, `v2_core30` 100/119/150m (Mm³/yr) | 87.23 / 98.48 / 109.34 | 87.28 / 98.90 / 109.29 |
| harvested area, `v3_core30` 100/119/150m (ha) | 47,736,953.93 / 53,524,473.56 / 59,921,939.34 | 47,200,966.38 / 53,289,432.17 / 59,304,020.09 |

The 65,570 blocks whose peak moved are exactly the blocks the previous run
reported as having a published-axis peak above the operational bound.

**Estate interaction — reported, not resolved.** The published estate
`national_rsyc_block_estate_v2` evaluates ages above 150 at the 150 bound and
flags 29,377,947.78 ha (359,298 cells). Because the annualization now evaluates
to age 200, a block carrying one of those cells has a different volume in the
schedule than in the estate: 206,408 of 1,984,017 blocks (67,130 of them
eligible), worst block 152,381.5 m³ (37.2330 m³/ha), signed national difference
+8,639,745.9 m³.

The estate-reconstruction check **still passes**: it compares on the estate's own
axis, which is now named explicitly in the emitted detail
(`comparison_axis = rsyc_operational_1_150_held_at_bound`), and it still closes
at 1.064e-12 m³/ha over 1,984,017 blocks. It was neither weakened nor deleted.
**The maintainer must still decide** whether the estate also moves to the 1-200
axis — which would change `diagnostic_volume_m3` for those 206,408 blocks and
require the estate artifact to be rebuilt — or whether only the
rotation/scheduling layer moves and the disagreement stays reported.

**B. The blank-eligible-area check no longer overclaims.** The check's
intersection was structurally empty in the production flow, because blank cells
were zero-filled and filtered out before the harvest unit's cell ids were built,
so `pass` could never be false; the existing test injected a cell id straight
into the helper and so proved nothing about production.

- The blank-cell ids are now read **independently from the land-base artifact**
  (`blank_cell_ids_from_artifact`), never from the array the eligibility filter
  was built from.
- The harvest-unit construction is now the production function
  `build_harvest_unit`, which applies the eligibility filter and produces the
  exclusion evidence in the same call.
- The check is renamed `blank_cell_exclusion_evidence` and the emitted
  validation key is `{case}_harvest_unit_excludes_blank_landbase_cells`. Both the
  docstring and the emitted `what_it_proves` field state that this verifies a
  **structural invariant enforced by the eligibility filter**, not an independent
  validation, so the summary no longer implies a check that cannot fail.
- Tests: `test_harvest_unit_carries_no_blank_landbase_cell` (the real
  construction, blank cells absent),
  `test_harvest_unit_exclusion_fails_when_a_blank_cell_is_zero_filled` (the
  defect applied to the fraction the filter reads),
  `test_blank_cell_ids_are_read_from_the_landbase_artifact`,
  `test_blank_cell_ids_reject_a_case_that_is_not_on_the_cell_grid`, and two
  end-to-end `assemble_estate` tests —
  `test_assemble_estate_excludes_the_blank_cell_and_reports_the_axis_gap` and
  `test_assemble_estate_exclusion_fails_when_the_loader_estimates_a_blank_cell`
  — which run the production assembly against on-disk artifacts and fail when a
  loader estimates a blank cell instead of excluding it.


### 2.6 P10.2 evidence — NFI/NFD-derived national land-base proxy (2026-12-09)

The maintainer rejected the per-block land-base screen as an arbitrary
net-down: age >= 30, height >= 5 m, biomass >= 20 Mg/ha, closure >= 10%, not
burned in NBAC 2020, road distance <= 10 km, slope <= 30% are
**current-condition or economic attributes, not permanent exclusions**, and
accessibility belongs to the scheduler's road construction / maintenance /
haul cost logic, not to a pre-emptive screen.

`scripts/national/build_nfi_landbase_proxy.py` therefore computes an
independent, reproducible land-base proxy from **published national harvest
statistics**:

```
implied_land_base(jurisdiction, rotation) = annual_harvest_area x rotation
```

Primary source: the **local** NRCan FSD statistical profiles,
`data/raw/nrcan_fsd/StatProfile_Management_harvest_EN.csv` and
`StatProfile_Management_volume_EN.csv` — 2000-2024, 344 data rows each, 14
jurisdictions. The State of Canada's Forests 2025 2023 snapshot is a
**cross-check only** and its vintage difference is reported. The 2023 SoF
national volume (116,809,112 m3) differs from the FSD 2023 national volume
(110,830,798 m3) by 5,978,314 m3, and the SoF per-jurisdiction volume sum
exceeds its own national total by 14,340 m3; both are reported, neither is
corrected.

| quantity | value |
| --- | ---: |
| 2024 Canada harvested area | 668,060 ha |
| 2024 Canada harvested volume | 118,977,339 m3 |
| 2024 implied national yield | 178.09 m3/ha |
| implied land base at 60 / 80 / 100 / 120 / 150 / 200 yr | 40.08 / 53.44 / 66.81 / 80.17 / 100.21 / 133.61 Mha |
| BC THLB / BC 2024 harvest area | 202.76 years |
| BC THLB / BC AAC-implied harvest area | 174.30 years |
| BC-calibrated national land base | 116,444,557 - 135,456,258 ha |
| **implied rotation of the screen's 72,169,507.25 ha `v3_core30`** | **108.03 years** |
| block-frame gross 411,250,630.32 ha | 615.59 years |
| NFI forest land 368,770,601 ha (researched) / 369,019,352 ha (local `ca_t4_for_area_en.csv`) | 552.00 / 552.37 years |

Flagged implied yields (outside 0.5x-2x the national 178.09 m3/ha, a reporting
rule only): BC 422.58 m3/ha (2.373x) and PE 614.81 m3/ha (3.452x). No yield is
adjusted and no area is corrected.

**Gaps recorded, not fixed:**

- **No licence is recorded anywhere in the repository for the NRCan FSD
  `StatProfile_*` CSVs** — no `metadata/source-inventory.csv` row, no
  `PROVENANCE.csv` in `data/raw/nrcan_fsd/`, only URL + sha256 + bytes in
  `data/derived/national/harvest_basis/manifest.json`. No licence is invented.
  This must be closed by a source review before the basis is used for anything
  publishable.
- **No NFI harvest table exists at all.** The local NFI tables are seven CSVs
  under `data/raw/nfi/standard_reports/t1/`, report period 2007-2017
  remeasurement, with no year column.
- `ca_t12_forown_area_en.csv` (forest area by ownership — the only NFI route to
  a private-land screen) is **not downloaded**.
- The Open Canada NFD CSVs end at **2019** despite 2024 metadata.
- **No area-by-product split is published**, so the product mix **cannot** be
  converted to area without assuming product-specific yields. That conversion
  is not made.
- Nunavut is present only 2000-2018 in the FSD tables; six rows are absent for
  2019-2024 and are reported as absent, never as zero.

Report: `notes/reports/p10.2-nfi-landbase-proxy.md`, with
`p10.2-nfi-landbase-proxy.json` and `p10.2-nfi-landbase-proxy-series.csv`.
**The existing land-base filter and its artifacts are not modified.**

### 2.7 P10.1 — composition fallback: broader species group within the tile (2026-12-09)

Maintainer decision: when the exact species has no ecodistrict curve, use a
**broader species group within the tile** rather than escalating geography to
ecoregion / ecoprovince / ecozone while keeping the exact species.

The ecodistrict ladder is `select_curve(...)` in
`workflows/national/assortments/rsyc_backbone.py` (line 176), driven from
`resolve_model(...)` in `workflows/national/rsyc_ecodistrict_front_end/resolve.py`
(line 257) with `search_levels = ECOLOGICAL_LEVELS`, so **tile levels are
structurally excluded** and exact species at ecozone (rung 4) beats a group at
ecodistrict (rung 5). The published composition carries **1,486**
`hierarchy_fallback_own_label` keys (558 ecoregion, 290 ecoprovince, 638
ecozone).

A tile-level group vocabulary **does** exist:
`rsyc_tile_production_library.csv` (3,948 rows) has `species_kind` in
{`species`,`group`} and `model_group` in {`species`,`coniferous`,`broadleaf`,
`generic`}, and a tile can carry both an exact-species and a group model
(`tile:A24|ON` publishes `rsyc_volume_national_tile_pice_mar_a24` and
`rsyc_volume_national_tile_pinu_str_a24` as exact, and
`rsyc_volume_national_tile_coniferous_a24` under five species labels). Tile
evidence tiers: `rsyc_tile_exact` 1,143 cells / 59.67% area, `rsyc_tile_group`
2,592 / 39.01%, `rsyc_tile_generic` 213 / 1.32%.

Implemented in the new `workflows/national/rsyc_block_estate/tile_group.py`
plus `contributions.py`, `reconcile.py`, `build.py`, `estate.py`,
`artifacts.py`, `report.py` and `cli.py`. The factor formula is unchanged. The
only change is the composition source of a key whose published `selected_level`
is not `ecodistrict`:

```
R_i(a) = raw_ecodistrict_d(a)        if selected_level(d) == "ecodistrict"
R_i(a) = raw_tile_group(t, p, g)(a)  otherwise
```

`raw_tile_group` is the raw curve of the model the tile already publishes for
that tile, province and RSYC group label, under two rungs: the group **label**
itself, then the group **model** published under another species label. No
weight is invented. All 555 tile x province pairs resolve, so
`hierarchy_fallback_area_ha` is **0.00 ha**; no key is dropped and no area is
left uncovered.

**For a substituted cell the composition carries no ecodistrict-level pattern
at all** — only a tile-level species-versus-group shape. Where the control
model *is* the tile group model the pattern is identically 1, so `composed(a) ==
control(a)`, the factor is exactly 1 and the residual is exactly 0; 455 of
2,629 reconciled cells are in that state.

| quantity, grain `tile_species` | before | after |
| --- | ---: | ---: |
| factor p10 | 0.595558641820981 | 0.828326614601610 |
| factor median | 0.963577201789956 | 0.999999999999998 |
| factor p90 | 1.237232172204558 | 1.145328416727119 |
| factor min / max | 0.179724 / 4.169697 | 0.224513 / 2.640082 |
| cells outside 0.68-1.23 | 646 | 239 |
| relative RMSE 50/150 median | 0.008378 | 0.005742 |
| relative RMSE 50/150 p90 | 0.047378 | 0.009639 |
| national diagnostic volume (m3) | 29,416,808,441.449642 | 29,427,270,806.457344 |

The 1,615 ecodistrict-level cells (87.3% of national area) are bit-identical
before and after; the 1,014 cells that carried a hierarchy-fallback key are
exactly the substituted stratum.

**The national factor p10/p90 criterion (roughly 0.84-1.08) is still NOT met**
(0.8283 / 1.1453). Nothing was tuned to close it. The remaining spread is not
only a composition-fallback problem: the ecodistrict-level stratum is itself
p10 0.8206 / p90 1.1529 nationally and was not touched.

A **level-first** alternative (prefer an ecodistrict-level group/generic model
over a coarser-geography exact species) was computed as a **diagnostic only**
and is **not** implemented: p10 0.7734 / median 0.9771 / p90 1.1809, 344 cells
outside 0.68-1.23, RMSE 50/150 median 0.005742 / p90 0.017976. It leaves 163
control cells still carrying a hierarchy-fallback key because 190 of the 1,486
keys record an ecodistrict substitute model that is not published under any
composition key.

**Not re-run:** the P10.2 annualization. `assemble_estate` calls
`build_contributions` without the substitution, so it keeps reproducing the
published `national_rsyc_block_estate_v2` estate. **No artifact was written**,
so the `data` submodule pointer is unchanged. The CLI flag
`--no-tile-group-fallback` reproduces the before numbers exactly.

Report: `notes/reports/p10.1-tile-group-fallback.md`.

### 2.8 Maintainer decisions of 2026-12-12: permanent-exclusion land base, composition applied in production, estate and schedule re-run

Three maintainer decisions, implemented and re-run on 2026-12-12.

**A. The land base carries permanent exclusions only (issue #45).** The
per-block screen was rejected as a land base: age >= 30, height >= 5 m, biomass
>= 20 Mg/ha, closure >= 10 %, NBAC-2020 burn, road distance <= 10 km and slope
<= 30 % are current-condition or economic attributes, not permanent exclusions,
and the screen's per-province allocation implies rotations from 22 years (NB) to
4,485 years (YT).

`scripts/national/build_block_landbase_filter.py` now emits a third case,
`permanent_exclusions`, which is the **land base of record**: the block frame's
own SCANFI treed area (land-cover classes 5/6/7) times the managed share — the
existing `build_managed_landbase` construction, 2016 tenure union minus CPCAD,
166,275,934.77 ha nationally — resolved on the frame's own province/ecoprovince
attribution. **No** age, height, biomass, closure, burn, road distance or slope
attribute is applied to it. `v3_core30` and `v2_core30` are kept as labelled
alternatives and are not deleted.

| quantity | value |
| --- | --- |
| eligible area, `permanent_exclusions` | **159,154,706.20 ha** |
| eligible area, `v3_core30` / `v2_core30` | 72,169,507.25 / 73,200,962.75 ha (unchanged) |
| rows in the per-cell artifact | 20,421,576 (3 cases x 6,807,192 cells) |
| `legal_thlb` true rows | 0 |
| blank rows never zero-filled | 1,881,483 rows, 0 zeroed |
| delta against the published managed-landbase proxy | closes to 1.0e-05 ha over three exact named causes |

The three named causes of the difference against the published 166.28 Mha proxy
are exact: blocks outside the block frame, cells whose frame ecoprovince is
`UNASSIGNED`, and the base-area basis (the frame's own treed area excludes treed
pixels with a non-positive SCANFI median age and blocks outside the WS4 node
grid). The managed share is applied to the **frame's** treed area deliberately:
applying it to the screen grid's block treed area would put 62,648 cells above
their own block-frame area, the largest by a factor of 937, and the
annualization refuses to build a harvest unit whose eligible area exceeds the
frame area. No netdown is invented anywhere.

**Implied rotation on the 2024 FSD harvest area.** Plausible band **40-200
years**: the WS4 scheduler's own rotation window and the published curve axis,
and no block of the estate has a raw MAI peak below 46 years. **No rotation is
adopted** — the report presents a range and adopts none (§2.6 report §4 and
§8.2).

| province | eligible ha | 2024 harvest ha | implied rotation (years) | flag |
| --- | ---: | ---: | ---: | --- |
| AB | 20,824,411.29 | 96,016 | 216.88 | above band |
| BC | 53,612,823.28 | 91,999 | 582.75 | above band |
| MB | 6,143,669.04 | 7,885 | 779.16 | above band |
| NB | 2,526,987.82 | 79,925 | 31.62 | **below band** |
| NL | 1,087,639.85 | 7,869 | 138.22 | within band |
| NS | 1,083,846.78 | 21,042 | 51.51 | within band |
| NT | 810,273.97 | 339 | 2,390.19 | above band |
| NU | blank | blank | blank | not computable |
| ON | 31,127,780.07 | 112,131 | 277.60 | above band |
| PE | blank | 478 | blank | not computable |
| QC | 27,571,704.03 | 226,671 | 121.64 | within band |
| SK | 6,325,403.77 | 23,377 | 270.58 | above band |
| YT | 8,040,166.30 | 328 | 24,512.70 | above band |

**The new land base does not fix the implausible provinces.** It is 2.2x the
screen's area, so every implied rotation rises: the old screen's NB 22 years
becomes 31.62 years (still below the band) and YT 4,485 years becomes 24,513
years. The cause is structural and is reported, not tuned: a tenure union is a
**rights footprint, not a harvest landbase**.

**B. The tile-group composition is now applied in production (issue #44).**
`annualization_build.assemble_estate` built `build_contributions(...)` without
the substitution, so the published estate and the published schedule still
carried the old composition. It now builds the tile-group composition from the
same published inputs and passes it through, exactly as `build.build_dataset`
does. The estate was rebuilt and the annualization re-run against it.

| quantity, grain `tile_species` | before | after |
| --- | ---: | ---: |
| factor p10 | 0.595558641820981 | 0.828326614601610 |
| factor median | 0.963577201789956 | 0.999999999999998 |
| factor p90 | 1.237232172204558 | 1.145328416727119 |
| factor min / max | 0.179724 / 4.169697 | 0.224513 / 2.640082 |
| cells outside 0.68-1.23 | 646 | 239 |
| relative RMSE 50/150 median | 0.008378 | 0.005742 |
| relative RMSE 50/150 p90 | 0.047378 | 0.009639 |
| national diagnostic volume (m3) | 29,416,808,441.44 | 29,427,270,806.46 |
| national diagnostic m3/ha | 71.5301236585425 | 71.5555640208002 |
| tile-group substitution area (ha) | 0.00 | 21,951,374.41 |
| hierarchy-fallback area kept (ha) | 0.00 | 0.00 |

The national factor p10/p90 criterion (roughly 0.84-1.08) is **still not met**
(0.8283 / 1.1453). Nothing was tuned to close it.

**A new consequence of the composition change is reported, not tuned away.** With
the substitution applied the raw MAI peak range of the eligible blocks widens
from 46-164 to **1-164** years and the 40-year rotation floor now binds: 3,072
eligible blocks on `permanent_exclusions` and 182 on each `core30` case, against
**zero** before. Of the floored blocks actually selected at 119m, 876 of 879
carry `curve_evidence_tier = rsyc_tile_group_substitution` and 875 are in BC. The
floor is the WS4 rule of record, rotation is never relaxed, and every floored
block is flagged in the emitted ledger.

**C. The estate and the schedule were re-run.** The annualization ran at
100 / 119 / 150 Mm3/yr on `permanent_exclusions`, `v3_core30` and `v2_core30`,
so the effect of the land-base change and of the composition change can be
separated. **66 validation keys, all pass**; the estate-reconstruction check
closes at 9.49e-13 m3/ha over 1,984,017 blocks on the estate's own axis.

| case | level | target (Mm3/yr) | annual mean (Mm3/yr) | shortfall (Mm3/yr) | harvested area (ha) | eligible blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `permanent_exclusions` | 100m | 100.00 | 91.68 | 8.32 | 52,611,384.34 | 1,452,149 |
| `permanent_exclusions` | 119m | 118.98 | 107.58 | 11.40 | 61,776,371.90 | 1,452,149 |
| `permanent_exclusions` | 150m | 150.00 | 130.66 | 19.34 | 76,738,192.81 | 1,452,149 |
| `v3_core30` | 100m | 100.00 | 87.25 | 12.75 | 47,242,554.63 | 734,008 |
| `v3_core30` | 119m | 118.98 | 98.89 | 20.09 | 53,339,212.84 | 734,008 |
| `v3_core30` | 150m | 150.00 | 109.25 | 40.75 | 59,343,955.30 | 734,008 |
| `v2_core30` | 100m | 100.00 | 87.28 | 12.72 | 47,092,185.45 | 734,008 |
| `v2_core30` | 119m | 118.98 | 98.91 | 20.07 | 53,170,751.55 | 734,008 |
| `v2_core30` | 150m | 150.00 | 109.27 | 40.73 | 59,168,403.36 | 734,008 |

**The `permanent_exclusions` supply figure is an upper bound, because access is
unpriced.** No road construction, road maintenance or haul economics exist
anywhere in the WS4 scheduler, and none is built in this task. The figures above
are what the land base could deliver if every eligible block were reachable at no
cost.

**Gaps recorded, not hidden:**

- **There is no ownership or private-land layer anywhere in the repository.**
  Private land falls out of the land base only as a side effect of the 2016
  tenure union, so the private-land exclusion is **tenure-derived, not
  ownership-derived**. `ca_t12_forown_area_en.csv` (the only NFI route to an
  ownership screen) is **not downloaded**.
- The tenure compilation is **GFW Canada Forest Tenures 2016** with licence
  recorded as `unknown_public`; NL (4.7 %) and NT (1.9 %) coverage is
  fragmentary and BC is an upper bound.
- The CPCAD exclusion is conservative: it removes IUCN VI areas that may permit
  forestry.
- **No licence is recorded anywhere in the repository for the NRCan FSD
  `StatProfile_*` CSVs** used for the implied-rotation check — no
  `metadata/source-inventory.csv` row, no `PROVENANCE.csv`, only URL + sha256.

Reports: `notes/reports/p10.2-block-landbase-filter.md`,
`notes/reports/p10.2-nfi-landbase-proxy.md`,
`notes/reports/national-block-estate-v2.md`,
`notes/reports/p10.2-annualization.md`,
`notes/reports/p10.1-tile-group-fallback.md`.

### 3.1 P10.1

- [x] The composition layer is derived from the raw ecodistrict relative pattern and
  reconciled to the tile front-end control; it is not an independently
  front-ended layer with its own `p`, `s`, and `J`.
- [x] The control-factor reconciliation and the diagnostic estate are re-run on the
  block frame, and `reconciliation.factors_not_clipped_or_tuned` passes.
- [ ] Control-factor p10/p90 land inside roughly 0.84-1.08 and the age-50/150
  relative RMSE approaches the backbone 0.6%. Factors outside the backbone test
  range are flagged and reported, never clipped, tuned, or refitted. —
  **RMSE met in substance** (median 0.574% nationally after the 2026-12-09
  tile-group change; 0.574% on the ecodistrict-level stratum the backbone
  measured); **factor p10/p90 still not met nationally** (0.8283 / 1.1453
  after the 2026-12-09 change, against 0.84 / 1.08; was 0.5956 / 1.2372). The
  2026-12-09 maintainer decision replaced the geographic escalation with a
  broader species group inside the tile (§2.7), which closed most of the gap;
  the residual spread is driven by the ecodistrict-level stratum itself, which
  is an input property and was not touched. Outliers are flagged, never clipped.
- [x] Factor and residual distributions are reported **before and after**, at the
  `tile_species` grain with `tile_province_species` as the secondary diagnostic.
- [x] Age-100 residual remains zero by construction and
  `reconciliation.control_cell_total_closes_at_age_100` still passes.
- [x] A cell with no ecodistrict still takes the tile control curve as its
  composition with `composition_source = tile_fallback`, is never nearest-filled,
  and has a factor of exactly 1 by construction.
- [x] Ages above the RSYC operational range (150 years) are evaluated at the bound
  and flagged; nothing is extrapolated.

### 3.2 P10.2

- The THLB/operability inventory covers all 13 provinces and territories, names
  every jurisdiction with no usable open source, and records layer/path, format,
  vintage, licence, access, and coverage. Open data only; no DUA-restricted input.
  — **Met 2026-12-08.**
  `metadata/source-reviews/thlb-operability-13-jurisdictions.md` carries all 13
  jurisdictions with publisher/dataset, signal field, format, vintage, coverage,
  exact licence, access URL, legal-THLB vs proxy, verdict, and confidence; every
  jurisdiction without a usable open source is named (`usable_open` = **0**;
  `access_restricted` = BC, NT; `none_found` = AB, NU), and the
  access-restricted sources are listed with their exact reasons and quoted
  licence wording. No DUA-restricted input is used. The research's `[GAP]`
  markers are preserved unresolved, and the CASFRI schema-only caveat is
  recorded: CASFRI ships schema/translations only and provides no inventories,
  because of per-jurisdiction licensing.
- The G2 decision record states gross vs THLB, per-province availability, and the
  fallback policy, written as a decision record under the repo convention.
  — **Met as a proposal** (`notes/adr/0011-p10-g2-land-base.md`); not accepted.
- The land-base filter runs on the block frame and emits per-province coverage
  and fallback flags. Jurisdictions without a usable land base are flagged, not
  silently dropped and not nearest-filled. — **Met.**
- The G1 decision record states the AAC basis and the annualization rule linking
  landbase yield to the adopted harvest level, keeping yield and harvest level
  separate. — **Met as a proposal** (`notes/adr/0012-p10-g1-aac-annualization.md`);
  not accepted.
- The estate is re-run under both decisions, with gross and THLB (or the decided
  equivalent) reported separately where the decision requires it. — **Met.**
  The annualization runs on the per-block land base of both screen cases and
  reports the gross block-frame area (411,250,630.32 ha) separately from the
  eligible area (72,169,507.25 ha `v3_core30`, 73,200,962.75 ha `v2_core30`).
  The re-run is a **shortfall** result at every level: on `v3_core30` the
  100/119/150 Mm³/yr targets achieve 87.22 / 98.88 / 109.25 Mm³/yr annual means
  against 100.00 / 118.98 / 150.00 Mm³/yr targets. See
  `notes/reports/p10.2-annualization.md`.
- The re-run estate still carries `model_estimate`, `sensitivity_only = true`,
  `national_claim = false`, `policy_grade = false`, and
  `supply_total_published = false` until the maintainer approves. — **Met for
  every row emitted so far**, including every annualization row.
- Area conservation and coverage validations still pass; unresolved and
  missing-control area remain reported explicitly. — **Met**; see
  `notes/reports/p10.2-block-landbase-filter.md` and
  `notes/reports/p10.2-annualization.md` (eligible area conserved to
  +0.0021 ha against the land-base frame, worst block fragment-area gap 0.0 ha,
  627,161 blank-eligible cells never zero-filled and never harvested).

### 3.3 Phase

- `ROADMAP.md`, `CHANGE_LOG.md`, this note, the parent issue, and both child
  issues stay reconciled at each task boundary.
- `git status --porcelain` shows no unexpected `D` in either status column
  (fail-closed collateral rule).
- `git diff --check` is clean.

## 4. Gates

1. **P10.1 gate.** True composition layer; reconciliation and diagnostic estate
   re-run; factor p10/p90 inside roughly 0.84-1.08; residual RMSE at 50/150 near
   the backbone 0.6%; no factor clipped, tuned, or refitted; before/after factor
   and residual distributions reported. — **Open.** Construction, re-run, no
   clipping, and before/after reporting are done; the residual criterion is met
   in substance; the factor criterion is not met nationally and is held for a
   maintainer decision on the hierarchy-fallback composition gap.
2. **P10.2 gate.** G2 and G1 decision records written; the 13-jurisdiction
   THLB/operability source inventory written; land-base filter and annualization
   rule implemented on the block frame with per-province coverage and fallback
   flags; estate re-run under both decisions and still diagnostic.
   — **Partly open.** The 13-jurisdiction source inventory is written
   (`metadata/source-reviews/thlb-operability-13-jurisdictions.md`;
   `usable_open` = **0** jurisdictions, so under open-data-only no legal THLB is
   usable in any jurisdiction), and the evidence is recorded in
   `notes/adr/0011-p10-g2-land-base.md` §Context together with the BC
   `misc.thlb.tif` provenance governance finding. Both decision records are
   written and **proposed**, the per-block land-base filter is implemented,
   joined, and validated, and the annualization rule is implemented and run at
   100/119/150 Mm³/yr on both screen cases with every invariant passing; both
   records still await maintainer approval, and the annualization surfaces three
   decisions the maintainer must make (the estate-vs-annualization axis
   interaction, the whole-block harvest unit on a partly eligible block, and the
   screen case of record).
3. **Maintainer gate.** The maintainer reviews both closed children and the
   re-run estate before any supply-grade status is granted.

**Publication constraint.** No supply total may be published until both P10.1
and P10.2 are closed and the maintainer approves. Until then the national
aggregate remains a diagnostic standing-stock figure only, carrying
`model_estimate`, `national_claim = false`, `policy_grade = false`,
`sensitivity_only = true`, and `supply_total_published = false`.

## 5. Non-goals

- No clipping, tuning, or refitting of the control factor in any build.
- No new front-end equation, no new pass criterion, and no curve reshaping
  outside the existing constructions.
- No modification, rebase, or rewrite of the four unmerged predecessor branches.
- No change to `main`, frozen `national-facility-chain-v5.1`, official OSeCAN,
  the WS4 dataset, the tile front-end dataset, or the `data` submodule pointer.
- No provincial benchmark application; `benchmark_status` remains
  `not_benchmarked` unless separately authorized.
- No tag, no release, no merge, and no issue close without maintainer approval.
- No DUA-restricted or non-open input; open data only.
- No invented land base: a jurisdiction without an open, licensed source is
  reported as uncovered, not estimated.
- Raw/heavy payloads stay in the `data` submodule or ignored `tmp/`; the parent
  repo tracks code, metadata, manifests, and lightweight audits only.

## 6. Deliverables

- [x] True composition layer artifact replacing the independently front-ended
  ecodistrict composition (`national_rsyc_block_estate_v2`).
- [x] Re-run control-factor reconciliation with before/after factor and residual
  distributions at `tile_species` and `tile_province_species` grains
  (`notes/reports/p10.1-composition-fidelity.md`).
- [x] Re-run diagnostic estate report under the new composition layer
  (`notes/reports/national-block-estate-v2.md`).
- [x] THLB/operability source inventory covering all 13 provinces and territories
  (`metadata/source-reviews/thlb-operability-13-jurisdictions.md`).
- [x] G2 land-base decision record (`notes/adr/0011-p10-g2-land-base.md`, proposed).
- [x] G1 AAC/annualization decision record (`notes/adr/0012-p10-g1-aac-annualization.md`, proposed).
- [x] Block-frame land-base filter with per-province coverage and fallback flags
  (`scripts/national/build_block_landbase_filter.py`;
  `tests/test_block_landbase_filter.py`).
- [x] Annualization rule implementation and re-run estate under both decisions
  (`workflows/national/rsyc_block_estate/annualization.py`,
  `workflows/national/rsyc_block_estate/annualization_build.py`,
  `scripts/national/build_p10_annualization.py`,
  `tests/test_p10_annualization.py`;
  `data/derived/national/rsyc_block_estate_v2/annualization/`).
- [x] Durable report under `notes/reports/` for each re-run.
- [x] Code-review fixes of 2026-12-08 (§2.3) with the estate, land-base filter,
  and annualization re-run and proven numerically inert.
- [x] NFI/NFD-derived national land-base proxy (§2.6) with the FSD licence gap,
  the missing NFI harvest table, the missing `ca_t12_forown_area_en.csv`, and
  the absent area-by-product split all recorded rather than fixed
  (`scripts/national/build_nfi_landbase_proxy.py`;
  `notes/reports/p10.2-nfi-landbase-proxy.md`).
- [x] Composition fallback: broader species group within the tile (§2.7),
  implemented and re-run, with the level-first alternative computed as a
  diagnostic and not implemented
  (`workflows/national/rsyc_block_estate/tile_group.py`;
  `notes/reports/p10.1-tile-group-fallback.md`).
- [x] Permanent-exclusion land base (§2.8 A), the tile-group substitution wired
  into the production `assemble_estate` path with the estate rebuilt (§2.8 B),
  and the annualization re-run on `permanent_exclusions`, `v3_core30` and
  `v2_core30` at 100/119/150 Mm³/yr (§2.8 C).

## 7. Verification

- In-scope validations on each re-run estate: area conservation, coverage,
  age-100 residual zero, control-cell total closure, factors not clipped or
  tuned.
- Annualization invariants: the rebuilt yield layer reproduces the published
  `national_rsyc_block_estate_v2` block frame to 1.064e-12 m³/ha over
  1,984,017 blocks **on that artifact's own 1-150 axis**; the schedule
  reconciles with an independent replay of its own ledger to 0.0 m³/ha per block
  (1e-6 m³/ha tolerance); rotation is never relaxed and equals the clipped raw
  MAI peak on every selected block; the 40-year floor and the 200-year cap are
  flagged and applied **zero** times; whole blocks only; every province's volume
  is its own blocks only and no cross-province fallback is used; the national gap
  is recorded in every period; eligible area is conserved against the land-base
  frame.
- `ruff`, `py_compile`, and `tests/test_p10_annualization.py` (27 tests) on the
  annualization module. **Retracted and corrected 2026-12-08:** the earlier
  `ruff` claims were made under an unrecorded rule selection; the project venv
  binary `.venv/bin/ruff check --no-cache` (ruff 0.17.5, no config,
  `--isolated` identical) is now the standard and reports `All checks passed!`
  over `workflows/national/rsyc_block_estate/`,
  `scripts/national/build_block_landbase_filter.py`,
  `scripts/national/build_p10_annualization.py`, and every P10 test module.
- New `tests/test_p10_estate_volumes.py` (10 tests) covers the estate volume
  path; six production mutations were applied and reverted to confirm the tests
  fail when the pinned behaviour is removed.
- **Numeric inertness of both review rounds**, verified after the re-runs at full
  float precision: national diagnostic volume 29,416,808,441.449642 m3,
  71.5301236587108 m3/ha, block-frame area 411,250,630.32 ha; eligible area
  72,169,507.2546876 ha (`v3_core30`) and 73,200,962.7482928 ha (`v2_core30`);
  annual means 87,180,031.29706295 / 98,452,834.4582302 / 109,340,277.36632693
  m3/yr at 100m/119m/150m on `v3_core30`; factor p10 0.5955586418209814, median
  0.9635772017899555, p90 1.2372321722045583, min 0.17972405936607536, max
  4.169697031969159, 646 cells outside 0.68-1.23. Every value is bit-identical
  before and after; only the three runtimes differ. The v2/v3 province-table
  reproduction tolerances are unchanged at 3.7e-09 ha and 7.5e-09 ha.
- Re-run runtimes and validation counts, second review round: estate 73.9 s
  (was 65.2 s), 11 checks before and after; land-base filter 265.7 s (was
  271.2 s), 15 checks plus the aggregate before and after; annualization 342.3 s
  (was 303.7 s), 44 validation keys before and after. All pass.
- **Curve-axis re-run of 2026-12-09** (§2.5): annualization 334.0 s, **44
  validation keys, all pass** — the same key count as before, with
  `{case}_blank_eligible_area_never_harvested` renamed to
  `{case}_harvest_unit_excludes_blank_landbase_cells` and
  `{case}_estate_reconstruction` now carrying its explicit `comparison_axis`.
  Tests across the four P10 modules: **82 passed** (was 76). `ruff check
  --no-cache` with the project venv binary reports `All checks passed!`;
  `python -m py_compile` and `git diff --check` are clean.
- **Tamper tests that prove the checks can fail** (second review round):
  `tests/test_national_block_estate_composition.py` (19 tests),
  `tests/test_block_landbase_filter.py` (20 tests),
  `tests/test_p10_annualization.py` (33 tests after the 2026-12-09 blank-check
  rewrite) and `tests/test_p10_estate_volumes.py` (10 tests) — 82 tests, all
  passing.
- `git diff --check`; `git status --porcelain` with no unexpected `D` in either
  status column.
- **2026-12-09 tile-group composition fallback (§2.7).** Both runs pass all 11
  in-scope validations; `reconciliation.factors_not_clipped_or_tuned` passes on
  both (2,629 cells recomputed, 11 fallback cells checked,
  `max_abs_factor_delta` = 0.0, 0 offending cells, 0 cells without a
  recomputation); `pattern_floor_applied` cells 0 on both; the **before** run
  reproduces the published `national_rsyc_block_estate_v2` numbers bit-for-bit
  (factor p10 0.5955586418209814 / median 0.9635772017899555 / p90
  1.2372321722045583, 646 cells outside 0.68-1.23, national diagnostic volume
  29,416,808,441.449642 m3, 71.5301236587108 m3/ha, median relative RMSE 50/150
  0.008378202069731765). Runtimes 80.0 s before, 77.1 s after. 82 tests pass
  across the four P10 modules; `ruff check --no-cache` with the project venv
  binary reports `All checks passed!`; `python -m py_compile` clean.
- **2026-12-09 land-base proxy (§2.6).** `ruff check --no-cache` and
  `python -m py_compile` clean on `scripts/national/build_nfi_landbase_proxy.py`;
  the report, the JSON payload and the 2000-2024 series CSV are emitted under
  `notes/reports/`.
- Documentation and issue checklist reconciliation at each task boundary.
- **2026-12-12 decisions (§2.8).** Land-base filter 316.7 s, **18 checks, all
  pass** (was 15); estate 84.5 s, **11 checks, all pass**; annualization 572.4 s,
  **66 validation keys, all pass**; tests across the four P10 modules: **83
  passed** (was 82). `ruff check --no-cache` with the project venv binary over
  `workflows/national/rsyc_block_estate/`, `scripts/national/` and the four P10
  test modules reports `All checks passed!`; `python -m py_compile` and
  `git diff --check` are clean. The estate and annualization artifacts are
  rewritten under `data/derived/`; nothing is committed inside the `data`
  repository, so the submodule pointer is unchanged.

## 8. Issue surface

| level | issue | title |
| --- | --- | --- |
| phase | #43 | P10: National estate to supply grade |
| task | #44 | P10.1 Composition fidelity: ecodistrict composition as a true composition layer |
| task | #45 | P10.2 Land base and AAC/annualization decisions |

Subtasks remain checklist items inside the child issue bodies, per the
UBC-FRESH phase/task/subtask discipline (at most three issue levels).

## 9. Predecessor note

P10 is cut from `feature/national-block-estate-v1` at `8cec5e1`. The four
national estate branches are **unmerged predecessors** and must not be modified,
rebased, or rewritten by this phase:

| branch | role |
| --- | --- |
| `feature/national-ecodistrict-composition-v1` | ecodistrict composition front end |
| `feature/national-block-frame-v1` | national block frame |
| `feature/national-control-reconciliation-v1` | tile x species control reconciliation |
| `feature/national-block-estate-v1` | block-frame estate v1 (P10 base) |

`main` is not moved by this phase, and none of these branches is merged by P10.
