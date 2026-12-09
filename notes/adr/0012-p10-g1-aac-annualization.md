# ADR 0012: P10 backbone G1 — national AAC basis and annualization rule

- Status: proposed — **requires maintainer approval**; not accepted
- Date: 2026-12-08; amended 2026-12-09 (curve axis decided — see §Amendment)
- Phase: P10 (task P10.2, issue #45)
- Related: `planning/p10-national-estate-supply-grade.md`,
  `planning/national-rsyc-backbone.md` (§6 G1),
  `planning/harvest-aac-feasibility.md`,
  `planning/scientific-model-recovery-plan.md` (numbering disambiguation below),
  `docs/ws4-sustainable-119m.md`, `docs/ws4-operable-cases.md`, `ROADMAP.md`,
  `CHANGE_LOG.md`, `notes/adr/0011-p10-g2-land-base.md`

## Numbering disambiguation

`planning/scientific-model-recovery-plan.md` carries its own G0–G8 ladder in
which **G1 is the quarantine/relabel ontology** and **G2 is cheap LP sensitivity
reconnaissance**. That ladder is a different decision surface.

The G1 discussed here is the **backbone** gate of
`planning/national-rsyc-backbone.md` §6: national AAC and harvest scenario, and
the annualization rule. Every reference in this record means **backbone** G1,
and the companion record `notes/adr/0011-p10-g2-land-base.md` is **backbone**
G2.

## Context

RSYC supplies m³/ha by age, so annual supply cannot be derived from RSYC alone.
Backbone G1 leaves two things open: the provincial AAC trajectory, and the
annualization rule that links landbase yield to the adopted harvest level, with
the explicit constraint that **yield and harvest level stay separate**
(`planning/national-rsyc-backbone.md` §6).

### What already exists

The WS4 national 990 m estate already carries a complete whole-block scheduler
that has been run and reported:

| property | value | evidence |
| --- | --- | --- |
| Period structure | ten 10-year periods | `workflows/national/facilities/ws4_sustainable_119m.py` (`PERIOD_LENGTH = 10`, `PERIODS = 10`) |
| Horizon | 100 years | same (`HORIZON = PERIOD_LENGTH * PERIODS`) |
| Rotation | integer age of maximum MAI, capped to 40–200 years, flagged when the raw peak is outside the band | same (`compute_rotation_table`, `ROTATION_MIN = 40`, `ROTATION_MAX = 200`, `rotation_out_of_range`) |
| Block grain | whole blocks only; never split, scaled, or harvested below rotation | same (module docstring and selection loop) |
| Annual spread | longest-processing-time balancing of exact annual volumes across the ten offsets of a period | same (`greedy longest-processing-time assignment to ten annual offsets`) |
| Re-entry | a managed block may re-enter only after a full rotation | same |
| Cross-province fallback | disabled in the operable cases; provincial shortfalls are recorded, not filled | `workflows/national/facilities/ws4_operable_cases.py` (module docstring), `docs/ws4-operable-cases.md` |

The 40-year floor is not a yield claim. On this dataset every selected block's
raw MAI peak is below 40, so the used rotation is 40 years for 100 % of selected
blocks; the raw peak is recorded per block and the cap is never relaxed to meet
a volume target (`docs/ws4-sustainable-119m.md` §2.2).

### Harvest level evidence

| case | level | status | evidence |
| --- | --- | --- | --- |
| 100 Mm³/yr | 100,000,000 m³/yr | national AAC/NFD pass; NB/NS Crown-only caveats | `planning/harvest-aac-feasibility.md` |
| 119 Mm³/yr | 118,977,339.1 m³/yr | national pass; observed base; the WS4 schedule sustains it for 100 years with no period shortfall | `docs/ws4-sustainable-119m.md`; `data/derived/national/harvest_basis/provincial_allocation/119m.csv` |
| 150 Mm³/yr | 150,000,000 m³/yr | national pass; status-quo mix fails NB NFD and BC repo AAC | `planning/harvest-aac-feasibility.md` |
| 200 Mm³/yr | 200,000,000 m³/yr | **fail** — above documented AAC, fails provincial NFD in five jurisdictions | `planning/harvest-aac-feasibility.md` (recommendation: cap the exposed ladder at 150M, reject 200M) |

The provincial allocation is exogenous and frozen: the national target is
allocated to provinces with the frozen `allocated_share` values of the 119 Mm³
control file, and the provincial targets sum exactly to the national period
target (`docs/ws4-sustainable-119m.md` §2.3).

Under an operable mask the same scheduler does **not** sustain any of the three
levels: the maximum schedule-only levels on the jurisdictions with operable
coverage are 68.46, 67.85, and 61.49 Mm³/yr nominal control for the 100/119/150
share sets (`docs/ws4-operable-cases.md`).

### AAC evidence quality

- NB and QC AAC are Crown-only; total harvest may include private wood.
- NT AAC is a 2020–2024 actual-mean proxy, not a legal AAC.
- The documented AAC sum is partial, and no jurisdiction publishes an open,
  complete, time-resolved AAC trajectory in this workspace
  (`planning/harvest-aac-feasibility.md`).

## Options considered

1. **Derive annual supply from RSYC alone.** Rejected: RSYC is m³/ha by age and
   carries no harvest schedule; this is the reason backbone G1 exists.
2. **Adopt a provincial AAC trajectory as the annualization rule.** Rejected as
   the rule of record: the workspace has no open, complete, time-resolved
   provincial AAC trajectory, NT is an actual-mean proxy, and NB/QC are
   Crown-only. It remains the right *comparison* basis.
3. **Adopt the WS4 whole-block scheduler as the annualization rule of record.**
   **Recommended.** It is implemented, run, reported, and reproducible.
4. **Continuous area-proportional annualization** (fractional blocks per year).
   Rejected: it splits blocks, breaks the whole-block rule, and would silently
   relax the rotation floor.
5. **Keep the cross-province national fallback enabled** so a provincial
   shortfall is filled from another province. Rejected: it hides exactly the
   shortfall the schedule is meant to expose.
6. **Adopt 200 Mm³/yr as the base.** Rejected: it is above the documented AAC
   and fails provincial NFD in five jurisdictions.

## Decision (recommended default — requires maintainer approval)

1. **The WS4 whole-block scheduler is the annualization rule of record.** Its
   parameters are adopted as written: ten 10-year periods, a 100-year horizon,
   rotation equal to the integer age of maximum MAI capped to 40–200 years with
   the 40-year floor flagged, longest-processing-time spread of the annual
   offsets, whole blocks only, and no cross-province fallback.
2. **The harvest level is the 119 Mm³/yr base** (118,977,339.1 m³/yr), with
   100 and 150 Mm³/yr as bounds. **200 Mm³/yr remains rejected.**
3. **Yield and harvest level stay separate.** The yield layer supplies m³/ha by
   age; the harvest level is an exogenous scenario dimension allocated to
   provinces with the frozen 119 Mm³ control shares. Neither is derived from the
   other, and the scheduler never relaxes rotation to meet a volume target.
4. **Provincial shortfalls are recorded, never filled across provinces.** A
   province that cannot meet its period target records a shortfall and the
   schedule continues.
5. **No supply total is published from this rule** until the maintainer
   approves. The estate keeps `model_estimate`, `sensitivity_only = true`,
   `national_claim = false`, `policy_grade = false`, and
   `supply_total_published = false`.
6. **The annualization rule is not re-implemented in P10.2.** This record fixes
   the rule of record; the estate re-run under both backbone decisions is the
   remaining P10.2 work and stays diagnostic.

## Alternatives the maintainer may choose instead

- **A2 — a provincial AAC trajectory as the rule of record.** Requires an open,
  complete, time-resolved AAC source per jurisdiction; not available today.
- **A3 — a shorter horizon or a different period length.** The scheduler is
  parameterised (`PERIODS`, `PERIOD_LENGTH`), so this is a one-line change, but
  it changes every published schedule.
- **A4 — a different rotation band.** The 40–200 cap is an operability floor,
  not a yield claim; widening it would raise the harvestable area and lower the
  per-block rotation.
- **A5 — 150 Mm³/yr as the base.** It passes the national AAC/NFD screen but
  fails NB NFD and BC repo AAC under the status-quo mix.
- **A6 — enable the cross-province fallback.** Explicitly rejected above; listed
  only so the decision is on the record.

## Consequences

- The annualization rule is no longer an open question for the model; what
  remains open is the maintainer's approval and the estate re-run.
- The 119 Mm³/yr base is sustained on the **unfiltered** estate and is **not**
  sustained on the operable proxy. Any national supply figure therefore depends
  on backbone G2 and must not be presented as a single number before both
  decisions are approved.
- The 40-year rotation floor stays flagged rather than silently applied, so the
  gap between the raw MAI peak and the used rotation remains visible.
- Nothing in this record changes the frozen chain v5.1, official OSeCAN, the
  WS4 dataset, or the tile front-end dataset, and no benchmark is applied.

## Amendment

### 2026-12-09 — maintainer decision: the annualization curve axis is the published 1-200 years

**Decided by the maintainer on 2026-12-09. This is a decision on one parameter
of the annualization; the record itself remains `proposed — requires maintainer
approval`.**

**Decision.** The annualization evaluates the composed curve
`composed(a) = control_factor x composition_scale(a) x raw_ecodistrict(a)` (and
the tile control curve itself for a `tile_fallback` composition) on the
**published 1-200 age axis** for rotation determination — the age of maximum MAI
— and for scheduling volumes. An age above that axis is evaluated at its
200-year bound; nothing is extrapolated. The curve is no longer held at the
150-year RSYC operational bound.

**Why it was open.** The P10.1 estate evaluates the same composed curves on the
RSYC operational range 1-150 years and holds them at that bound (backbone 2.2
rule 7). The annualization originally inherited that bound, which made the
MAI peak of 65,570 eligible blocks fall at 150 years. On the published axis the
same blocks peak later, so their rotation rises and their eligibility is
delayed.

**What changed on the re-run of 2026-12-09** (`notes/reports/p10.2-annualization.md`):

| quantity | before | after |
| --- | --- | --- |
| rotation raw peak range (years) | 46-150 | 46-164 |
| rotation raw peak range on the RSYC 1-150 axis (years) | 46-150 | 46-150 (diagnostic) |
| rotation floor applied (eligible blocks) | 0 | 0 |
| rotation cap applied (eligible blocks) | 0 | 0 |
| eligible blocks | 734,008 | 734,008 |
| eligible area, `v3_core30` (ha) | 72,169,507.26 | 72,169,507.26 |
| eligible area, `v2_core30` (ha) | 73,200,962.75 | 73,200,962.75 |
| blocks whose MAI peak moved | — | 65,570 |

The 65,570 blocks whose MAI peak moved are exactly the blocks whose peak fell
above the RSYC bound, which is the count the pre-decision run reported as
"blocks whose published-axis MAI peak exceeds the bound". Every other block
keeps its peak: on the published axis held at 200, mean annual increment is
decreasing above the hold, so no peak can move above 200 and the 200-year cap
stays unapplied.

**Consequences.**

1. The annualization and the published estate now evaluate the same composed
   curves on **two different axes**. A block carrying a cell older than 150
   years has a different volume in the schedule than in
   `national_rsyc_block_estate_v2`. On the re-run, 206,408 of 1,984,017 blocks
   (67,130 of them eligible) differ; the worst block differs by 152,381.5 m3
   (37.2330 m3/ha) and the signed national difference is +8,639,745.9 m3. The
   affected cells are the 359,298 cells above age 150, carrying 29,377,947.78 ha
   — the same area the published estate flags as `age_above_operational_range`.
2. The estate-reconstruction check still **passes**, because it compares on the
   estate's own axis (`rsyc_operational_1_150_held_at_bound`), which is now
   named explicitly in the emitted detail. The check was neither weakened nor
   deleted: it still fails when the rebuilt yield layer differs from the
   published `diagnostic_volume_m3` by more than 1e-6 m3/ha, and it still closes
   at 1.064e-12 m3/ha over 1,984,017 blocks.
3. **Open — maintainer decision.** Whether the published estate
   `national_rsyc_block_estate_v2` should also move to the 1-200 axis, or
   whether only the rotation/scheduling layer moves and the estate keeps the
   1-150 bound, is **not decided here**. Moving the estate would change
   `diagnostic_volume_m3` for the 206,408 blocks above and would require the
   estate artifact to be rebuilt and re-published; leaving it means the schedule
   and the estate disagree for those blocks and the disagreement must stay
   reported.
4. The 40-year floor is still never applied (raw peak minimum 46 years) and the
   200-year cap is still never applied (raw peak maximum 164 years).

Nothing else in this record changes: the WS4 whole-block scheduler is still
called unchanged, the harvest level is still the 119 Mm3/yr base with 100 and
150 Mm3/yr as bounds, 200 Mm3/yr is still rejected, yield and harvest level
stay separate, provincial shortfalls are still recorded and never filled across
provinces, and no supply total is published.
