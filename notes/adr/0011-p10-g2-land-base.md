# ADR 0011: P10 backbone G2 — national land base, gross treed versus operable proxy

- Status: proposed — **requires maintainer approval**; not accepted
- Date: 2026-12-08
- Phase: P10 (task P10.2, issue #45)
- Related: `planning/p10-national-estate-supply-grade.md`,
  `planning/national-rsyc-backbone.md` (§6 G2),
  `planning/scientific-model-recovery-plan.md` (numbering disambiguation below),
  `planning/harvest-aac-feasibility.md`, `ROADMAP.md`, `CHANGE_LOG.md`,
  `notes/adr/0012-p10-g1-aac-annualization.md`

## Numbering disambiguation

`planning/scientific-model-recovery-plan.md` carries its own G0–G8 ladder in
which **G1 is the quarantine/relabel ontology**, **G2 is cheap LP sensitivity
reconnaissance**, and **G4 is the citable THLB/netdown contract**. That ladder
is a different decision surface and is not touched by this record.

The G1 and G2 discussed here are the **backbone** gates of
`planning/national-rsyc-backbone.md` §6: backbone G1 (national AAC and
annualization) and backbone G2 (THLB and operability). Every reference in this
record and in `notes/adr/0012-p10-g1-aac-annualization.md` means **backbone**
G1/G2.

## Context

The national block-frame estate is a standing-stock diagnostic on SCANFI gross
treed area. Backbone G2 asks for the national land-base filter, or for gross and
THLB to be reported separately, and forbids a national total until it is
decided. The P10.2 inventory established the following evidence.

### Gross treed area and the two denominators

| quantity | value | evidence |
| --- | --- | --- |
| SCANFI v2 gross treed area | 422,475,761.07 ha | `data/derived/national/managed_landbase/operable_proxy_v2/operable_proxy_v2_summary.json` (`validation.national_treed_ha`) |
| Block-frame area | 411,250,630.32 ha (6,807,192 cells / 1,984,017 blocks) | `data/derived/national/assortments/national_block_frame_v1/REPORT.md` §2 |
| Frame basis | treed **and** SCANFI age > 0 **and** inside the WS4 node grid | `workflows/ws4_instances/build_scanfi_national_estate.py` (`aggregate_chunk`, `outside_node_pixels`) |

The frame is a strict subset of the screen grid: 11,225,130.75 ha (2.66 %) of
SCANFI treed area is not in the frame, of which 6,351,041.79 ha is treed area
with non-positive or missing age and the remainder is treed area in blocks
outside the WS4 node grid.

### Managed-landbase proxy

| quantity | value | evidence |
| --- | --- | --- |
| Managed-landbase proxy (2016 tenure minus CPCAD) | 166,275,934.77 ha | `data/derived/national/managed_landbase/managed_landbase_province_summary.csv` |
| Jurisdictions with no accepted tenure source | NU, PE (`coverage = missing`, blank not zero) | `scripts/national/build_managed_landbase.py`; `data/derived/national/managed_landbase/NATIONAL_MANAGED_LANDBASE_REPORT.md` |
| Fragmentary tenure coverage | NL 4.7 %, NT 1.9 % of SCANFI forest | same report |

### Operable proxy ladder

| case | area | evidence |
| --- | --- | --- |
| v1 base (merchantable thresholds, managed share) | 144,689,810.13 ha | `data/derived/national/managed_landbase/operable_proxy/operable_proxy_summary.json` |
| v2 `screen_core30` (age >= 30, NBAC 2020 excluded, road <= 10 km) | 77,050,071.64 ha | `data/derived/national/managed_landbase/operable_proxy_v2/operable_proxy_v2_by_province.csv` |
| v3 `core30` `gt30` (v2 core30 with > 30 % slope removed) | 76,011,674.18 ha | `data/derived/national/managed_landbase/operable_proxy_v3/operable_v3_by_province.csv` |

Both screens compute per-block results internally and aggregate them to
province/ecoprovince; **no per-block mask is persisted**
(`scripts/national/build_operable_proxy_v2.py` `build_unit_frame` /
`build_outputs`; `scripts/national/build_operable_proxy_v3.py`
`combine_v3_cases`).

### Legal THLB availability

- **BC only.** A THLB raster exists as `misc.thlb.tif`, read through a
  hard-coded machine path in another project
  (`workflows/national/assortments/bc_area_weights.py`,
  `thlb_path = external / "misc.thlb.tif"`, `external =
  /srv/shared-data/gep/ws4/femic/external/femic-public-data/data`). Its
  provenance, licence, vintage, and access path are **not recorded anywhere** in
  this repository or in that mirror's `README.md`. BC THLB is 18,653,774 ha of
  56,428,146 ha VRI forest (33.1 %), on a VRI basis that is not the SCANFI basis
  (`data/derived/national/assortments/bc_area_weights/BC_AREA_REPORT.md`).
- **No other jurisdiction has a THLB statement** in this workspace.
- **CASFRI** carries `PRODUCTIVITY_TYPE = HARVESTABLE` in the translation
  tables for BC, NB, NL, NS, NT, and ON only, plus an MB productivity lookup
  (`data/raw/casfri_v5/translation_tables/*_lyr.csv`,
  `data/raw/casfri_v5/documentation/README.md`). The workspace holds translation
  tables and documentation only — no bulk polygons — and the per-jurisdiction
  access tiers are mixed, request-only, or redistribution-prohibited
  (`metadata/source-inventory.csv` row `casfri_v5_schema`;
  `metadata/source-reviews/casfri_v5_schema.md`;
  `planning/casfri-v5-schema-integration-plan.md`). That conflicts with the
  open-data-only rule of this phase.

### Screen limitations

- NBAC is the **2020 annual vintage only**; the 2010 and 2015 cases are recorded
  gaps, not zero-disturbance assumptions (`build_operable_proxy_v2.py` `GAPS`).
- NRN is the **public road network only**; resource, industrial, winter, and
  decommissioned roads are absent (`GAPS.nrn_public_roads_only`).
- Slope is a **960 m MRDEM-30 overlay**, forest-weighted and applied at
  province/ecoprovince, not a 30 m operability classification
  (`data/derived/national/managed_landbase/slope_screen/SLOPE_SCREEN_REPORT.md`,
  `PROVENANCE.md`).
- **13,272,017.76 ha (3.14 %) of treed area lies outside RSYC ecoprovinces** on
  the slope grid (`scripts/national/build_operable_proxy_v3.py` `SLOPE_GAP_HA`;
  `data/derived/national/managed_landbase/operable_proxy_v3/summary.json`
  `slope_coverage.treed_outside_rsyc_ecoprovince_ha`). On the block frame the
  same gap is 8,392,121.46 ha of cells whose ecoprovince is `UNASSIGNED`
  (`national_block_frame_v1/REPORT.md` §5).
- The current WS4 operable mask is an **area-share approximation**: blocks are
  ranked by a stable hash and selected until the province share is matched,
  giving 370,752 blocks / 75,374,046.00 ha
  (`workflows/national/facilities/ws4_operable_cases.py`;
  `docs/ws4-operable-cases.md` §1.1).

## Options considered

1. **Publish a single national land-base number** (gross treed only).
   Rejected: it hides the 2.6x spread between gross treed and the operable
   proxy and would be read as a supply basis.
2. **Adopt a legal THLB nationally.** Rejected: no open, licensed national THLB
   exists. The BC raster is undocumented and single-province, and CASFRI
   `HARVESTABLE` is neither open-data-only nor national.
3. **Adopt the v1 base proxy (144.69 Mha) as the land base.** Rejected: it
   applies no age, disturbance, access, or slope screen and is the loosest
   screening proxy in the ladder.
4. **Adopt v2 `screen_core30` (77.05 Mha) as the proxy of record.** Viable and
   already used by the WS4 share-based mask, but it has no slope screen at all.
5. **Adopt v3 `core30` `gt30` (76.01 Mha) as the proxy of record** and keep v2
   `screen_core30` as a labelled alternative. **Recommended.**
6. **Invent a netdown for the uncovered jurisdictions and the
   outside-ecoprovince gap** (nearest-unit fill, national average share).
   Rejected: it would fabricate coverage that the sources do not support.
7. **Report only the province/ecoprovince aggregate** and keep the block
   aggregation. Rejected: it cannot filter the block-frame estate per block,
   which is what P10.2 requires.

## Decision (recommended default — requires maintainer approval)

1. **Report gross treed and the operable proxy separately.** Every land-base
   table carries the gross treed area and the eligible area as distinct columns.
   No single "national forest area" number mixes them.
2. **Adopt v3 slope-adjusted `core30` as the proxy of record** for the
   block-frame land-base filter, and keep v2 `screen_core30` as a labelled
   alternative case. The default case is `v3_core30`; the alternative is
   `v2_core30`.
3. **PE and NU are flagged uncovered and never zero-filled.** They carry
   `coverage_status = no_tenure_coverage` and a blank eligible area.
4. **The outside-ecoprovince gap is flagged and never nearest-filled.** Cells
   whose frame ecoprovince is `UNASSIGNED` carry
   `coverage_status = outside_ecoprovince` and a blank eligible area. Both
   measurements of the gap are reported (8,392,121.46 ha on the block frame,
   13,272,017.76 ha on the slope grid); neither is filled.
5. **No invented netdown.** Where no open, licensed source exists, the area is
   reported as uncovered, not estimated. A covered province/ecoprovince pair
   with no tenure footprint keeps the published v2 rule of a true zero and is
   labelled `tenure_zero_share` so it is never silent.
6. **The proxy is never labelled THLB.** Every emitted row carries
   `legal_thlb = false`, and no code path can set it true.
7. **The screen is persisted per block**, on the same 990 m block grid the
   block frame uses, and joined to `national_block_frame_v1`.

## Alternatives the maintainer may choose instead

- **A2 — v2 `screen_core30` as the proxy of record.** Keeps the current WS4
  mask basis exactly; loses the slope screen and the 1.04 Mha it removes.
- **A3 — v1 base as the proxy of record.** The loosest screen; would raise the
  eligible area by roughly 68.7 Mha against the recommended default.
- **A4 — publish a BC-only legal THLB alongside the national proxy.** Requires
  recording the BC raster's provenance, licence, and vintage first; without that
  it violates the open-data-only rule.
- **A5 — a per-block slope share from the 960 m slope raster** instead of the
  published ecoprovince overlay. It would give a spatial slope pattern, but it
  is new raster work and would change the published v3 number.
- **A6 — nearest-fill the outside-ecoprovince gap.** Explicitly rejected above;
  listed only so the decision is on the record.

## Consequences

- The estate can be filtered per block without inventing coverage, and the
  published v2/v3 province tables remain reproducible from the same counts.
- The eligible-area total is **not** the published v3 total. Two exact,
  reportable causes account for the difference: screened area in blocks outside
  the block frame, and the outside-ecoprovince cells that v2 nearest-fills and
  this filter flags. Both are reported per province.
- The national eligible area stays a **screening proxy**. `model_estimate`,
  `sensitivity_only = true`, `national_claim = false`, `policy_grade = false`,
  and `supply_total_published = false` continue to apply until the maintainer
  approves.
- The slope adjustment remains an ecoprovince overlay. The per-block row carries
  the applied `slope_share_gt30` so the weight is auditable, but a per-block
  slope classification is not claimed.
- No supply total is published, no issue is closed, and no tag or merge follows
  from this record.

## Amendment

None yet. This record is **not accepted**. When the maintainer decides, the
decision, the date, and any change to the recommended default are recorded here
and in `planning/p10-national-estate-supply-grade.md`.
