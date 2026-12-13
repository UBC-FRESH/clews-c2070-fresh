# BC tile `K1|BC|S12` — derived harvest target and lane re-run (corrected revision)

Scratch working directory: `/tmp/opencode/scanfi-tile-bc/`
Tile: `K1|BC|S12`, TSA **25** (FADM "Queen Charlotte TSA" / FAIB "Haida Gwaii TSA"), 100% inside that one TSA.
669,477 fragments, 60,252.93 ha physical AFLB, 7,584.018218 ha post-constraint modelled managed contributing area.
Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

This revision corrects seven factual claims carried in the previous draft and re-runs the lane for the
primary basis with the corrected scripts. The land base, the AAC scope and the primary arithmetic are
unchanged.

---

## HEADLINE

| | |
|---|---|
| **Derived target (primary basis)** | **23,420.499688388205 m³/yr** |
| **What it is called** | **TSA 25 adjusted-AAC allocation scenario using the 2020 FAIB contributing-area share; post-2021 tenure alignment unverified.** |
| Tile post-constraint modelled managed contributing area | 7,584.018218 ha |
| TSA 25 FAIB spatial contributing area (denominator) | 88,098.70019256174 ha |
| Tile share of the denominator | 0.0860854723329996 (8.6085%) |
| TSA 25 published AAC (numerator) | 272,061 m³/yr, effective 2021-09-28 (TSA 25 alone; no TFL 58/60 discount) |
| Ratio to the placeholder's 54,806.402647048 m³/yr | **0.4273314532102334** (the placeholder is **2.340103899415127×** the primary target by volume) |
| Area-basis error factor of the placeholder | 8.220860162650258 (62,347.15324117 ha of geometric subcell area vs 7,584.018218 ha) |
| Profile shape | flat, 200 annual rows |
| `is_published_base_case` | **false** |
| `is_aac` | **false** |
| Lane result against the primary | **the unchanged greedy proxy lane found a schedule satisfying all 20 decadal minima and the modelled 70% standing-stock diagnostic for the specified allocation scenario** |

The primary target is **conditional**. The AAC numerator is post-transfer (2021-09-28) and the FAIB
denominator is a **2020** surface (`tsa_25_2020`, v57). First Nations Woodland Licence **N1G is not on
disk as a footprint**, so no hectare can be removed from either side. See TASK 1.

**Licence:** the FAIB THLB is **Access Only** — explicitly *not* the Open Government Licence. A
licence/redistribution review is required before publishing raw **or derived** extracts
(`spatial-thlb/SOURCE_METADATA.md:41-43`).

---

## TASK 1 — the N1G tenure mismatch: **not resolvable from disk**

### Verdict

**The N1G footprint is not on disk.** Its volume effect is; its boundary and hectares are not. No
re-derivation was performed, because removing a footprint that cannot be located would be inventing it.

### What the mismatch is

The AAC effective 2021-09-28 (272,061 m³/yr) is the **post-transfer** figure. The FAIB spatial
denominator is `tsa_25_2020` v57, a **2020** surface, i.e. **pre-transfer**. The numerator is therefore
post-transfer and the denominator is pre-transfer. The reconciled target would be

```
272061 x (T - r) / (D - R)
```

where `T`/`D` are the current tile and TSA contributing areas and `r`/`R` are the N1G hectares removed
from each. `r` and `R` are unknown.

### What is on disk (volume side)

| Fact | Value | Citation |
|---|---|---|
| TSA 25 AAC, post-transfer | 272,061 m³/yr, effective 2021-09-28 | `/srv/shared-data/gep/ws4/fresh-tsa-portal/config/tsa_aac.csv:5` |
| TSA 25 AAC, pre-transfer | 398,000 m³/yr, effective 2020-10-27 | `fresh-tsa-portal/data/tsr_reference/tsa-25/HG_MU_ra_2020.txt:167` — *"the new AAC for TSA 25 is 398 000 cubic metres"* |
| Reduction attributable to the transfer | 125,939 m³/yr (31.64% of the pre-transfer AAC) | difference of the two lines above |
| The transfer was anticipated and **not** adjusted for | "The Province has also been working with the Council of Haida Nation and Taan to establish a First Nations woodland licence that is yet to be finalized… I will not make any adjustments for the possible creation of these tenures." | `HG_MU_ra_2020.txt:596-604` |
| FNWL areas are excluded from a TSA AAC by statute | Forest Act s.8(1)(a)(iii) "first nations woodland licence areas" | `HG_MU_ra_2020.txt:1708,1768` |

### What is NOT on disk (spatial side)

- **No N1G boundary, polygon or hectare figure.** A search of the repository and `/srv/shared-data/gep/ws4/`
  for `N1G`, `FNWL`, "woodland licence" and "First Nations Woodland" returns no N1G spatial artifact.
- **The HectaresBC archive has no FNWL layer.** `fresh-hectaresbc/hectaresbc/data_layers/` (417 layers)
  carries `adminunits_tfl.zip`, `adminunits_coaltenure.zip`, `adminunits_mineraltenure.zip`,
  `adminunits_placertenure.zip`, `adminunits_pngtenure.zip` and the `ownership_*` layers. The TFL archive
  is indexed by TFL forest-file id only (`tfl06`, `tfl1`, `tfl10`, …). No woodland-licence layer exists.
- **The FAIB registry has no TSA 25 FNWL entry.** The only FNWL record in
  `spatial-thlb/SOURCE_REGISTRY.json` is **TSA 38**'s N2L exclusion
  (`"fnwl_n2l_exclusion_ha": 5277.0`, line 593; restated at `SOURCE_METADATA.md:372`) — a different TSA
  and a different licence.
- **The TSA 25 TSR corpus contains no 2021 AAC determination.** The 2,076 TSA-25-scoped candidate facts
  span TSR 1996 / 2000 / 2011 / 2019-2020; the newest TSA 25 document on disk is `HG_MU_ra_2020.pdf`.
- **The only managed-licence geodatabase on disk does not cover Haida Gwaii.**
  `tsa26-tsr-instance/data/downloads/bcdc/smoke/FTEN_MANAGED_LIC_POLY_SVW/FTEN_MANAGED_LIC_POLY_SVW.gpkg`
  holds 503 features in the Cariboo-Chilcotin, Quesnel, Cariboo, Omineca, Prince George and Nadina
  districts.

### Precedent for the mechanism (context only, not a substitute)

`fresh-tsa-portal/data/tsr_reference/tsa-03/bulkley_2025_fnwl_adjustment.txt` records the same pattern
for a different TSA: the Bulkley AAC fell from 852,000 to 833,268 m³/yr effective 2025-06-18, an
18,732 m³/yr reduction "accounting for the First Nation Woodlands Licence (FNWL) N2M AAC adjustment".
That confirms the mechanism — an FNWL transfer reduces the TSA AAC — but supplies no N1G geometry.

### The label, and the direction of the possible error

Because the footprint is absent, the figure is labelled exactly:

> **TSA 25 adjusted-AAC allocation scenario using the 2020 FAIB contributing-area share; post-2021 tenure alignment unverified.**

Direction of the possible error, **without asserting a magnitude**:

- if the transferred area sits **disproportionately outside** the tile window, the current target is
  **too low**;
- if it sits **disproportionately inside** the tile window, the current target is **too high**;
- if it is **proportionate** to the FAIB spatial contributing area, the target is **unchanged**.

---

## TASK 2 — corrected claims

The following seven claims appeared in the previous draft and were **corrected in this revision**.

### 1. The four "missing" TSAs are a historical-code trap — **corrected**

The previous draft reported TSAs 19 Mid Coast, 21 North Coast, 33 Kingcome and 37 Strathcona as four
current land bases missing from the 37 FAIB directories. **That inference is false.** The FADM layer
retains retired management units, and `list_fadm_tsas.py` now resolves them from the layer's own
`RETIREMENT_DATE`:

| TSA | FADM name | features | un-retired features | largest un-retired feature | last retirement |
|---|---|---:|---:|---:|---|
| 19 | Mid Coast TSA | 7 | 0 | 0.0 ha | 2017-01-05 |
| 21 | North Coast TSA | 6 | 0 | 0.0 ha | 2017-01-04 |
| 33 | Kingcome TSA | 7 | 1 | 32.19 ha (a sliver) | 2017-01-06 |
| 37 | Strathcona TSA | 4 | 0 | 0.0 ha | 2016-12-22 |

The replacements **are present** in the 37 FAIB directories, and their AAC rows carry the
reorganisation date:

| TSA | name | AAC row | effective |
|---|---|---:|---|
| 46 | GBR North | 803,000 m³/yr | **2017-01-01** |
| 47 | GBR South | 830,500 m³/yr | **2017-01-01** |
| 48 | North Island | 1,096,000 m³/yr | 2024-06-26 |

(`fresh-tsa-portal/config/tsa_aac.csv:8-10`; FADM features for 46/47/48 carry `EFFECTIVE_DATE`
2016-12-20 with `COMMENTS = OIC974`.)

The identifier-subset claim stands — the 37 FAIB directories are an exact subset of the 41 FADM
numbers, and 19/21/33/37 have no FAIB directory. What does **not** stand is the inference that four
current land bases are missing. Resolved from the layer, the current-unit set is 37 and
`current_units_missing_from_faib` is **empty**. **Their totals are not added to the denominator**; doing
so would risk double counting against 46/47/48.

### 2. The implied rotation is algebraically degenerate — **corrected**

Substituting the target formula into `Rotation = tile_area / (target / I_BC)` gives

```
Rotation = D x I_BC / AAC
```

— the tile area cancels entirely, so **every tile in TSA 25 receives the same 122.26880323966768 years**
regardless of age structure, yield curves or species. It is not this tile's rotation. The field is now
named `area_turnover_years_assuming_bc_harvest_yield` and is labelled a **TSA-wide conditional proxy**.

The lane itself carries better evidence, and it is reported separately. From the re-run's
`lanes/primary_tsa25_aac/<run>/run/report_accounts.csv:6-7`:

| Quantity | Value |
|---|---:|
| mean harvested volume per decade | 234,721.7238503836 m³ |
| mean treated area per decade | 800.5625439000064 ha |
| implied volume per treated hectare | **293.1959852966857 m³/treated ha** |
| implied treated area per year | **80.05625439000065 ha/yr** |
| managed-area turnover equivalent (7,584.018218 ha / 80.05625439000065 ha/yr) | **94.73361295501093 years** |

### 3. Dimensional bug in the conversion intensity — **corrected**

The primary conversion intensity has units **m³/ha** (a harvest-event yield). The placeholder's spatial
allocation density has units **m³/(ha·yr)**. Both were passed into the same `intensity_m3_per_ha`
argument. The sensitivity "rotation 1.0 yr, degenerate" was therefore **undefined, not degenerate**:
dividing an annual rate by an annual density does not produce a turnover time. The data model now
carries two separate fields — `harvest_event_yield_m3_per_ha` and
`spatial_allocation_density_m3_per_ha_per_year` — and the sensitivity emits
`area_turnover_years_assuming_bc_harvest_yield: null` with an explicit
`area_turnover_undefined_reason`.

### 4. "False negative" is not established — **corrected**

The previous draft said the placeholder "produces a false negative". **That is not established.** The
old lane failed **two independent conditions**:

1. **11 periods below the strict minimum** — `verdict.json` reports
   `report_target_statuses = {"below": 11, "met": 9}` (the seed's ≥99% rule met 11 of 20, short on
   periods 10, 11, 12, 14, 15, 16, 18, 19, 20).
2. **A standing-floor breach of 776,125.423204 m³** — `seed.summary.json:100-121` records
   `min_managed_standing_m3 = 971,463.634514` against `inventory_floor_m3 = 1,747,589.057718`,
   `standing_floor_ok: false` (`build_profile_schedule.py:329`).

Two further corrections:

- **8.220859735281822× is a ratio between two different area concepts** (geometric subcell area vs
  post-constraint modelled managed contributing area). The actual **volume** ratio placeholder/primary
  is **2.340103899415127×**.
- The geometric subcell area is now read from the supply record rather than hardcoded:
  `subcell_geometry_area_ha = 62347.15324117`
  (`data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv:248`), giving an area
  factor of 8.220860162650258.

The placeholder is **retired from default use** and its failed run is **preserved as stress-test
evidence** (`seed.summary.json`, `verdict.json`, `profile.csv`, `targets.yaml`, `run/`). The new result
is **not** proof that the old finding was a false negative. Its numerator is a **model-derived
allocation** — the source labels it `evidence_label = model_estimate` and `sensitivity_only = true` —
not "fabricated".

### 5. The verdict is decadal, not annual — **corrected**

`build_profile_schedule.py:259-270` requests the entire outstanding decade's demand in each year until
it is satisfied, and the derived schedule has harvest offsets **only at decade boundaries**: all 8,277
rows of the re-run's `seed.csv` sit at offsets 0, 10, 20 … 190. The lane therefore tests **decadal
volume feasibility, not an annual even-flow trajectory**.

`derive_targets.py` sets `maximum: None`, so a 20/20 result **cannot distinguish close tracking from
overharvest** — which matters because the AAC is a **maximum allowable cut** while the modelled target
is a **minimum desired delivery**.

"Comfortably sustainable" is replaced with the acceptable conclusion:

> **The unchanged greedy proxy lane found a schedule satisfying all 20 decadal minima and the modelled
> 70% standing-stock diagnostic for the specified allocation scenario.**

The floor is an **ex-post diagnostic** checked after the horizon (`build_profile_schedule.py:292-295`),
not an optimized constraint. The modelled margin is **100,205.457447 m³**, i.e. **5.733926% of the
floor**. The yield curves are explicitly **proxy K1 RSYC curves** (`fragments_report.json:115-119`:
`unity`, `rsyc_volume_national_tile_coniferous_k1`, `rsyc_volume_national_tile_generic_k1`).

### 6. The sensitivity YAML note was affirmatively misleading — **corrected**

`targets_sensitivity_placeholder_intensity.yaml:16` said "Derived from observed/published harvest
allocated by FAIB THLB share", which is false for that basis, while `derivation_report.json:128` said
the opposite. The note is now **computed from the basis**: the sensitivity targets read
"SENSITIVITY ONLY — NOT OBSERVED-HARVEST-DERIVED AND NOT A FIX", the primary reads "CONDITIONAL
SCENARIO …", and the secondary reads "Derived from observed BC harvest volume …".

### 7. "Every artifact carries the caveat" was false — **corrected**

The profile writer emits exactly two columns (`offset`, `annual_m3`) **because the scheduler requires
them**, so the profile CSV cannot carry notes. The claim is replaced by a **hash-linked provenance
manifest** (`provenance_manifest.json`) enumerating every committed derived file, its sha256 and its
redistribution restrictions.

---

## TASK 3 — the corrected scripts

| Script | Defect fixed |
|---|---|
| `verdict_derived.py` | Realized shortfall was computed from **seed estimates** (`achieved_m3_per_year`) and written into the realized fields. It is now built from the report minimum and the simulator's realized volume. Seed vs simulator is compared against an explicit tolerance (1e-3 m³, observed gap 3.92e-07 m³). Exactly one matching account row per expected period is required; missing periods, duplicate periods, stale target minima and mismatched profile totals are rejected. |
| `verdict_derived.py` | Entirely null required columns were treated as "intentionally unset bounds". Only `report_targets.csv:maximum` is exempt, via an explicit allowlist; any other all-null numeric column is an error. |
| `run_lane_derived.sh` | The old script recorded the exit code and then returned zero unconditionally, so downstream steps ran regardless and a failed seed could leave yesterday's `seed_<key>.csv` intact for the simulator to consume. It now uses a **fresh run-specific directory** (`lanes/<key>/<run-id>/`), **stops on the first failed dependency**, records downstream steps as `skipped`, returns **nonzero**, writes `lane_status.json`, and requires all five `ok` statuses before reporting success. |
| `derive_targets.py` | Requires **exactly one** AAC row, validates the effective date as an ISO date and the row's scope fields, and asserts the tile id, TSA code, FAIB project (`tsa_25_2020`), TSR year (2020) and version (57) against both the land-base report and the THLB report before calculating. |
| `derive_targets.py` | The derivation is now a **pure function** returning a frozen dataclass; the complete result set is validated (unique keys, all expected keys present, finite values, notes and citations non-empty, null turnover requires a reason) **before any artifact is written**. |
| `report_fsd_series.py` | Duplicate `(jurisdiction, year)` records were silently overwritten by dict assignment. They are now rejected with the offending file and line. |
| `sum_thlb_37.py` | Parses `project_name` / `tsr_report_year` / `thlb_version_id` / `is_active` identities and states the aggregation semantics. TSA 12 (2 groups), 46 (3) and 47 (4) carry multiple groups with `is_active=1`, so the 37-layer sum is reported as **not** a validated non-overlapping provincial area. Nulls are handled explicitly: TSA 16 has 47,655 null `thlb_area_ha` rows, TSA 18 has 50,016, TSA 23 has 15,901. |
| `list_fadm_tsas.py` | Resolves historical vs active management units from `RETIREMENT_DATE` instead of emitting the abolished four as missing. |
| `render_lane_results.py` | Guards against an incomplete verdict (missing fields are reported, not partially rendered) and reports **maximum shortfall** and **maximum overshoot** separately; taking `max()` of negative shortfalls previously highlighted the smallest overshoot. |
| `build_profile_schedule.py:214` | `np.argmin(..., kind="stable")` is invalid — NumPy's `argmin` takes no `kind` argument, so the branch would have raised if reached. Replaced with a stable `argsort` over the candidate volumes. |

---

## TASK 4 — re-run and re-verification (primary basis)

Lane run `20261213T203347Z` in `/tmp/opencode/scanfi-tile-bc/lanes/primary_tsa25_aac/20261213T203347Z/`.

| Step | status | exit |
|---|:--:|:--:|
| `ws4 build` | ok | 0 |
| `ws4 validate` | ok | 0 |
| `build_profile_schedule.py` (seed) | ok | 0 |
| `ws4 simulate` | ok | 0 |
| `ws4 report` | ok | 0 |

| Quantity | Value |
|---|---:|
| seed `feasible` | **true** |
| `profile_total_m3` | 4,684,099.937678 |
| `scheduled_total_m3` | 4,694,434.477008 |
| `scheduled_blocks` | 2,134 |
| schedule rows | 8,277 |
| realized total (simulator) | 4,694,434.477008 m³ |
| periods met — **simulator vs report minimum** | **20/20** |
| periods met — report status | **20/20** (`{"met": 20}`) |
| periods short | `[]` |
| maximum shortfall | **0.0 m³** (no period fell short) |
| maximum overshoot | 3,863.334057 m³ (period 5) |
| smallest overshoot | 10.231948 m³ (period 7) |
| initial managed standing | 2,496,555.796741 m³ |
| minimum managed standing | 1,847,794.515165 m³ |
| 70% floor | 1,747,589.057718 m³ |
| margin above floor | 100,205.457447 m³ (**5.733926%** of the floor) |
| `standing_floor_ok` | **true** |
| seed vs simulator, max abs difference | 3.922323230654001e-07 m³ (tolerance 1e-3 m³) |
| non-finite values | none |
| all-null columns | `report_targets.csv:maximum` only (explicitly optional) |

**Realized per-period harvest against the target minimum, computed from the simulator.** Target minimum
is 234,204.99688388204 m³ in every period; negative shortfall = overshoot.

| period | target minimum m³ | realized m³ | status | shortfall m³ | shortfall % |
|---:|---:|---:|:--|---:|---:|
| 1 | 234204.997 | 235409.253 | met | -1204.256 | -0.5142 |
| 2 | 234204.997 | 234638.117 | met | -433.121 | -0.1849 |
| 3 | 234204.997 | 234245.208 | met | -40.211 | -0.0172 |
| 4 | 234204.997 | 234342.729 | met | -137.733 | -0.0588 |
| 5 | 234204.997 | 238068.331 | met | -3863.334 | -1.6496 |
| 6 | 234204.997 | 234252.172 | met | -47.175 | -0.0201 |
| 7 | 234204.997 | 234215.229 | met | -10.232 | -0.0044 |
| 8 | 234204.997 | 234244.094 | met | -39.098 | -0.0167 |
| 9 | 234204.997 | 235498.300 | met | -1293.303 | -0.5522 |
| 10 | 234204.997 | 234270.484 | met | -65.487 | -0.0280 |
| 11 | 234204.997 | 234230.842 | met | -25.845 | -0.0110 |
| 12 | 234204.997 | 234292.002 | met | -87.005 | -0.0371 |
| 13 | 234204.997 | 235498.300 | met | -1293.303 | -0.5522 |
| 14 | 234204.997 | 234318.636 | met | -113.639 | -0.0485 |
| 15 | 234204.997 | 234341.625 | met | -136.628 | -0.0583 |
| 16 | 234204.997 | 234254.373 | met | -49.376 | -0.0211 |
| 17 | 234204.997 | 235498.300 | met | -1293.303 | -0.5522 |
| 18 | 234204.997 | 234234.924 | met | -29.927 | -0.0128 |
| 19 | 234204.997 | 234276.772 | met | -71.776 | -0.0306 |
| 20 | 234204.997 | 234304.786 | met | -99.789 | -0.0426 |

**Confirmation:** the corrected verdict still shows **20/20 decadal minima met** and the **standing
floor holding**. Because `maximum` is unset, this result certifies decadal volume feasibility only; it
cannot distinguish close tracking from overharvest.

The secondary and sensitivity lanes were **not** re-run under the corrected scripts. Their pre-correction
verdicts are preserved in `superseded/`.

---

## Standing caveats

1. **N1G tenure alignment is unverified** and the primary target is a conditional scenario (TASK 1).
2. **The placeholder is retired from default use** and preserved as stress-test evidence. The new result
   is not proof that the old finding was a false negative.
3. **FAIB is Access Only, not OGL.** A licence/redistribution review is required before publishing raw
   **or derived** extracts — including the derived figures committed alongside this report.
4. **No licence is recorded anywhere for the HectaresBC constraint layers.** The land-base report records
   the catalogue's rights fields as empty for every layer used.
5. **No licence is recorded for the NRCan FSD CSVs**: no `PROVENANCE.csv` in `data/raw/nrcan_fsd/`, no
   `metadata/source-inventory.csv` row, and `data/derived/national/harvest_basis/manifest.json` records
   only a URL, a sha256 and a byte count.
6. **The FAIB layer for TSA 25 is a model-derived 1-ha grid**, not a survey stand layer, covering only
   80.8% of the published 286,964 ha AFLB, with no populated `aflb_ha`
   (`SOURCE_METADATA.md:233-240`).
7. **The published TSR THLB benchmark is 91,091 ha** against the FAIB layer's 88,098.700 ha, −3.285%
   (`SOURCE_METADATA.md:135`). The FAIB layer is used because the numerator is measured on it.
8. **The 37-layer BC denominator is not a validated non-overlapping provincial area** (TSA 12, 46 and 47
   carry multiple identity groups under `is_active=1`).
9. **No published TSA 25 base-case harvest profile exists on disk**; the flat 200-year profile is an
   assumption, not a published base case.
10. **The yield curves are proxy K1 RSYC curves**, not TSA 25 growth and yield.
11. **The lane tests decadal volume feasibility**, not an annual even-flow trajectory, and the floor is
    an ex-post diagnostic rather than an optimized constraint.
12. **The AAC scope question is resolved**: 272,061 m³/yr is TSA 25 alone, not TSA 25 plus TFL 58/60. No
    TFL discount is applied.

---

## Artifacts committed

`notes/reports/ws4-tile-k1-bc-s12/` in the `feature/p10-national-estate-supply-grade` worktree:

- `REPORT.md` — this corrected report
- `forestmodel.xml` — the recipe the lane compiles
- the corrected scripts (`derive_targets.py`, `verdict_derived.py`, `run_lane_derived.sh`,
  `report_fsd_series.py`, `sum_thlb_37.py`, `list_fadm_tsas.py`, `render_lane_results.py`,
  `build_profile_schedule.py`)
- `provenance_manifest.json` — hash-linked provenance and redistribution restrictions
- `derivation_report.json`, `bc_thlb_37_report.json`, `bc_thlb_37_summary.csv`, `fadm_tsa_list.json`,
  `fsd_harvest_series.json`, `bc_landbase_report.json`, `bc_tile_tsa_report.json`,
  `fragments_report.json`, `lane_results.md`, `verdict_primary_tsa25_aac.json`,
  `profile_primary_tsa25_aac.csv`, `targets_primary_tsa25_aac.yaml`

**Not committed** (per `AGENTS.md:7-16`): the fragments parquet, pixel geometry, masks, compiled
dataset, seed schedules, run directories and simulator outputs.
