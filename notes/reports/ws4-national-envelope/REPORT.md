# National forest envelope — all 3,345 built 30 m tiles

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — the national forest envelope |
| Branch | `feature/p10-national-estate-supply-grade` |
| Measured | 2026-12-14; 710.1 s wall on 36 workers (`run_manifest.json:1`) |
| Coverage | 3,345 of 3,345 built tiles, 0 failures (`report.json:1543-1544`, `run_manifest.json:1`) |
| Area basis | EPSG:6931 equal-area, checked against ESRI:102001 (`report.json:1141-1142`) |
| Evidence label | `model_estimate`; not a national claim, not policy grade |

> **The forest envelope is not a THLB and is not harvestable area.** It is an area: where SCANFI
> says forest is, less what is legally removed. The harvestable share is an **input** supplied by each
> jurisdiction from that jurisdiction's own land-base determination, and is never derived from
> national layers (`planning/ws4-national-rollout-plan.md:1699-1709`). Nothing in this directory is a
> supply number, and no number here may be read as a land base.

> ### Known defect — recorded, not corrected
>
> **The committed `subcell_geometry_area_ha` and the tile model's "250,000 ha" are EPSG:3978
> conformal areas, not ground areas.** Nationally the equal-area total is **706,203,672 ha against
> the committed 683,627,130 ha — 3.3 % larger** (`report.json:1315`, `report.json:1263`). A nominal
> "50 km" subcell is 264,513 ha of ground at 68.4 °N and 240,436 ha in Nova Scotia
> (`low_envelope_summary.json:3499-3514`). The committed tiles are **not modified**; see §10.

**Citations.** `report.json`, `report_stdout.txt`, `run_manifest.json`, `low_envelope_summary.json`
and `crosscheck_tsa6_stdout.txt` are the files committed beside this report in
`notes/reports/ws4-national-envelope/`; a citation such as `report.json:1269` is that file and that
line. Repository data paths are relative to the repository root and live in the `data/` submodule.

## 1. What this measures

```
forest envelope = SCANFI treed pixel (landcover classes 5/6/7)
                  minus CPCAD protected and conserved areas
                  minus Map of Forest Management in Canada classes 20/31/32/33/40/50
```

The rule is the exclusion-only rule of `planning/ws4-national-rollout-plan.md:1680-1697`, unchanged,
applied to every built tile in `data/derived/ws4/tiled-30m/`. Map of Forest Management class 13 is a
**flag, not a gate**; classes 11 and 12 are **diagnostics, not exclusions**
(`measure_national.py:10-11`, `measure_national.py:124-129`).

| layer | role | source |
| --- | --- | --- |
| SCANFI v2 landcover classes 5/6/7 (treed) | base — where forest is | `report.json:1541` |
| CPCAD protected and conserved areas | subtract | `report.json:1533` |
| Map of Forest Management classes 20, 31, 32, 33, 40, 50 | subtract | `report.json:1537-1538` |
| Map of Forest Management class 13 | flag, not a gate | `report.json:1537` |
| Map of Forest Management classes 11, 12 | diagnostics only | `report.json:1537` |

The measurement is the proven pixel-centre machinery of the six-TSA run, imported whole and called
unchanged (`measure_national.py:13-18`, `measure_national.py:62-63`). It is read-only against every
source (`measure_national.py:36`).

## 2. The national result

**National forest envelope = 319,834,869 ha** (`report.json:1269`) out of **428,917,052 ha treed**
(`report.json:1320`) — a share of **0.745680** (`report.json:1310`) — from **706,204,316 ha of
subcell ground** (`report.json:1271`), the sum of per-pixel equal-area areas inside the committed
subcell polygons. All 3,345 built tiles were measured; zero failed (`report.json:1543-1544`).

| quantity | ha | source |
| --- | ---: | --- |
| subcell ground (equal-area, per-pixel sum) | 706,204,316 | `report.json:1271` |
| treed | 428,917,052 | `report.json:1320` |
| **forest envelope** | **319,834,869** | `report.json:1269` |
| excluded | 109,082,182 | `report.json:1270` |

The exclusion partition is a disjoint four-way split of the excluded treed area:

| excluded because | ha | source |
| --- | ---: | --- |
| CPCAD only | 10,690,653 | `report.json:1268` |
| MF class 20 only (protected) | 586,344 | `report.json:1275` |
| MF classes 31/32/33/40/50 only | 50,143,332 | `report.json:1304` |
| both CPCAD and an MF exclusion class | 47,661,854 | `report.json:1256` |
| **total excluded** | **109,082,182** | `report.json:1270` |

| diagnostic / flag on treed | ha | source |
| --- | ---: | --- |
| class 13 flag — "Lands with no current Crown timber dispositions" | 146,428,995 | `report.json:1262` |
| class 11 diagnostic — "Lands with long term volume- or area-based Crown timber dispositions" | 157,911,649 | `report.json:1258` |
| class 12 diagnostic — "Lands with short term volume- or area-based Crown timber dispositions" | 19,763,708 | `report.json:1260` |

Class wording is the legend text at
`data/raw/nrcan/forest_management_canada/forest_management_canada_2020_legend.xlsx`, sheet `Classes`,
rows 2 (class 11), 3 (class 12) and 4 (class 13).

## 3. Per jurisdiction

Ordered by envelope. `c13 ÷ treed` is the class-13 flag share of treed.

| | tiles | treed M ha | envelope M ha | env ÷ treed | c13 ÷ treed | source |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| QC | 656 | 82.56 | 61.96 | 0.750 | 0.405 | `report.json:1003,953,993,991` |
| ON | 444 | 67.73 | 53.97 | 0.797 | 0.362 | `report.json:873,825,863,861` |
| BC | 454 | 68.70 | 49.05 | 0.714 | 0.000 | `report.json:469,419,459,457` |
| NT | 464 | 45.55 | 33.24 | 0.730 | 0.723 | `report.json:806,758,796,794` |
| AB | 255 | 39.78 | 27.36 | 0.688 | 0.036 | `report.json:400,350,390,388` |
| MB | 284 | 34.86 | 23.93 | 0.686 | 0.228 | `report.json:538,488,528,526` |
| YT | 229 | 27.51 | 23.01 | 0.836 | 0.689 | `report.json:1135,1089,1125,1123` |
| SK | 210 | 26.83 | 21.82 | 0.813 | 0.457 | `report.json:1070,1022,1060,1058` |
| NL | 240 | 24.00 | 21.75 | 0.906 | 0.617 | `report.json:672,626,662,660` |
| NB | 50 | 6.56 | 2.48 | 0.378 | 0.000 | `report.json:607,557,597,595` |
| NS | 46 | 4.56 | 1.26 | 0.275 | 0.033 | `report.json:739,691,729,727` |
| PE | 13 | 0.27 | 0.0014 | 0.005 | 0.000 | `report.json:934,892,924,922` |
| **Canada (built)** | **3,345** | **428.92** | **319.83** | **0.746** | **0.341** | `report.json:1319,1320,1269,1310,1308` |

Nunavut is absent from this table because it is unbuilt; §11 records that as a coverage gap, not a
result.

## 4. The envelope gets larger as it gets less informative

Bands are the committed node latitude, read from each tile's `inventory_summary.json` `node.lat`
(`report_national.py:100-104`, `report_national.py:313-318`).

| band | tiles | treed M ha | envelope M ha | env ÷ treed | class 11 ÷ treed | class 13 ÷ treed | source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| < 50 °N | 669 | 91.62 | 59.44 | 0.649 | 61.5 % | 0.7 % | `report.json:329,280,319,269,317` |
| 50–55 °N | 1,123 | 156.11 | 118.74 | 0.761 | 32.8 % | 38.3 % | `report.json:67,18,57,7,55` |
| 55–60 °N | 856 | 108.12 | 85.40 | 0.790 | 41.7 % | 31.5 % | `report.json:135,86,125,75,123` |
| 60–65 °N | 478 | 52.55 | 43.31 | 0.824 | 9.2 % | 72.0 % | `report.json:201,154,191,143,189` |
| 65–70 °N | 219 | 20.52 | 12.94 | 0.631 | 1.9 % | 68.5 % | `report.json:261,220,251,209,249` |

The envelope share rises from **0.649** below 50 °N to **0.824** at 60–65 °N, and the two territories
— YT **0.836** (`report.json:1125`) and NT **0.730** (`report.json:796`) — both sit above BC's
**0.714** (`report.json:459`). NL is the highest at **0.906** (`report.json:662`).

**The envelope is largest exactly where it is least informative as a harvest proxy.** Over the same
bands the class-11 diagnostic — long-term volume- or area-based Crown timber dispositions, the MF
class that most directly says where timber is allocated — falls from **61.5 % of treed below 50 °N
to 1.9 % above 65 °N** (`report.json:269,329`, `report.json:209,261`).

## 5. Class 13 in the north

In NT and YT, **69–72 % of treed is MF class 13**: NT 72.25 % (`report.json:794,806`), YT 68.94 %
(`report.json:1123,1135`). The same two bands nationally are 72.0 % at 60–65 °N and 68.5 % at
65–70 °N (`report.json:189,249`).

Class 13 is "Lands with no current Crown timber dispositions" — a **status flag, not a gate**
(`planning/ws4-national-rollout-plan.md:1693`). It is therefore not subtracted. The consequence is
plain: **the northern envelope is mostly forest that nobody has allocated**, so a large envelope
there carries no information about where harvesting is conceivable. That is the same structure the
six-TSA measurement found from the other direction — the envelope is a near-constant fraction of the
land while a jurisdiction's own land-base determination is not
(`planning/ws4-national-rollout-plan.md:1727-1735`).

## 6. Where it collapses, it is correct

**Prince Edward Island at 0.005** (`report.json:924`) is the exclusion rule working as designed:
85.70 % of its treed area is MF class 50, "Privately-owned lands" — 229,794 ha of 268,141 ha
(`report.json:915,934`; legend sheet `Classes`, row 10). PE has 1,406 ha of envelope
(`report.json:892`).

**335 tiles — 10.01 % of the corpus — sit below 0.05** (`low_envelope_summary.json:3424,3425,70,71`).
Together they hold **17,654,001 ha treed** (`low_envelope_summary.json:3426`) and **190,835 ha of
envelope** (`low_envelope_summary.json:69`). Of that treed area, **8,810,698 ha is MF class 20**
(legal protection status; `low_envelope_summary.json:67`) and **6,079,944 ha is MF class 50**
(private; `low_envelope_summary.json:68`).

Worst tiles by treed area among those whose envelope is under 100 ha:

| tile | treed ha | envelope ha | source |
| --- | ---: | ---: | --- |
| K10-AB-S11 | 241,047 | 19.6 | `low_envelope_summary.json:3428-3432` |
| K9-AB-S13 | 224,226 | 29.5 | `low_envelope_summary.json:3433-3437` |
| L10-AB-S12 | 222,790 | 71.9 | `low_envelope_summary.json:3438-3442` |
| K10-AB-S31 | 220,863 | 0.0 | `low_envelope_summary.json:3443-3447` |
| O6-NT-S12 | 209,045 | 0.0 | `low_envelope_summary.json:3458-3462` |

Collapsed tiles by jurisdiction: AB 52 (`low_envelope_summary.json:5-9`), QC 49 (`:50-54`),
ON 43 (`:40-44`), NT 39 (`:35-39`), SK 38 (`:55-59`), BC 32 (`:10-14`), YT 31 (`:60-64`), MB 26
(`:15-19`), PE 12 of its 13 (`:45-49`), NB 9 (`:20-24`), NL 2 (`:25-29`), NS 2 (`:30-34`).

## 7. Validation

| check | result | source |
| --- | --- | --- |
| `shapely.contains_xy` against the rasterized CPCAD mask | 85 disagreements in 278,104,958 sampled centres — 3.1e-7 | `report.json:1264-1265` |
| worst tile for that check | 12 disagreements in 120,000 samples, `H2-BC-S12` | `low_envelope_summary.json:3482-3484` |
| exclusion partition closes (area) | max gap 5.82e-11 ha | `report.json:1273` |
| exclusion partition closes (pixel count) | exact on all 3,345 tiles | `measure_national.py:533-539` |
| subcell reconstruction vs committed summary | matches on all 3,345 tiles | `measure_national.py:427-431`, `:447-451` |
| tile-forest pixel count vs committed `forest_fragments` | matches on all 3,345 tiles | `measure_national.py:471-475` |
| rebuilt window vs committed `raster_window` | 0 mismatches | `report.json:1323` |
| equal-area CRS cross-check, EPSG:6931 vs ESRI:102001 | max relative difference 3.08e-8 | `report.json:1274` |
| tile failures | none | `report.json:1543`, `run_manifest.json:1` |

The partition and reconstruction checks are **enforced, not observed**: each raises and fails the tile
if it does not close (`measure_national.py:526-547`), so zero failures is the evidence that they
closed on every tile.

**Cross-check against the validated six-TSA run** (`crosscheck_tsa6_stdout.txt:1-5`, produced by
`crosscheck_tsa6.py`):

| comparison | tiles | max relative difference |
| --- | ---: | ---: |
| window area (per-pixel sum) | 221 | 1.942e-9 |
| tile-model forest area, fully-inside tiles | 62 | 1.097e-6 |
| treed area, fully-inside tiles | 62 | 1.088e-6 |
| subcell polygon area, EPSG:3005 vs EPSG:6931 | 221 | 2.983e-3 (median 2.131e-6) |

The window-area and inside-tile rows are the load-bearing ones: they compare areas that do not
depend on any polygon. The subcell-polygon row compares the *same* conformal quadrilateral measured
in two different equal-area projections, whose areas differ because the edges are straight in
EPSG:3978 and not on the ground; the run's authoritative area is the per-pixel sum, and the
polygon/pixel agreement is bounded per tile by the one-pixel boundary strip
(`measure_national.py:559-572`).

## 8. Against published figures

**NFI Table 4.0** (`data/raw/nfi/standard_reports/t1/ca_t4_for_area_en.csv:3`): forest land
369,019.352 thousand ha, other wooded land 35,730.397, other land with tree cover 6,830.004. The
three components sum to **411,579,753 ha**. SCANFI treed at 428,917,052 ha is **1.042×** that
three-component total and **1.162×** forest land alone (`report.json:1320`).

**NFI Table 4.4 by managed forest class** (`data/raw/nfi/standard_reports/t1/mf2_t4_for_area_en.csv`,
on the same three-component basis):

| MF class | this measurement, treed ha | NFI, ha | ratio | source |
| --- | ---: | ---: | ---: | --- |
| 11 | 157,911,649 | 155,711,300 | 1.014 | `report.json:1293`; `mf2_t4_for_area_en.csv:4` |
| 13 | 146,428,995 | 137,794,480 | 1.063 | `report.json:1295`; `mf2_t4_for_area_en.csv:6` |
| 20 | 45,000,454 | 42,453,992 | 1.060 | `report.json:1296`; `mf2_t4_for_area_en.csv:7` |
| 50 | 27,834,188 | 28,609,965 | 0.973 | `report.json:1301`; `mf2_t4_for_area_en.csv:12` |

The structure tracks: the two largest classes agree to 1.4 % and 6.3 %, and class 50 is the one
class where the measurement is *smaller* than NFI. Two caveats: NFI Table 4.4 is all-Canada
(`mf2_t4_for_area_en.csv:14`) while this measurement covers twelve jurisdictions and no Nunavut, and
the NFI basis is its own — `report.json:1528-1529` records both source tables as read off disk.

**The 990 m national SCANFI build**
(`data/derived/ws4/scanfi-national-990m/inventory_summary.json`, read at `report.json:1427-1431`):
tile-model forest on the native 0.09 ha/pixel basis is **410,483,758 ha** against **409,895,507 ha**
for the same twelve provinces — **ratio 1.001435**. Per province the ratio runs 0.999922 (NT,
`report.json:1381`) to 1.017609 (PE, `report.json:1397`). The all-Canada 990 m figure is
411,250,630 ha (`report.json:1427`); the whole difference is Nunavut's 1,355,123.16 ha
(`data/derived/ws4/scanfi-national-990m/inventory_summary.json:10027`), which is unbuilt here.

**No provincial published forest-area table exists on disk.** The only per-province published
comparison available is the 990 m SCANFI build (`report.json:1329-1425`).

## 9. The area CRS

| role | CRS | why |
| --- | --- | --- |
| **area (primary)** | **EPSG:6931** — WGS 84 / NSIDC EASE-Grid 2.0 North, Lambert Azimuthal Equal Area | equal-area, EPSG-coded, and its domain covers every built tile including the high Arctic (`measure_national.py:20-29`, `report.json:1141`) |
| area (check) | ESRI:102001 — Canada Albers Equal Area Conic | equal-area and whole-country, and the CRS of the MF raster itself, but ESRI-coded; every tile's per-pixel areas are computed in both (`measure_national.py:30-34`, `report.json:1142`) |
| rejected | EPSG:10820 — WGS 84 / Agriculture Canada Albers | Canada-specific, but its declared area of use stops at 60 °N and would be wrong for YT and NT (`measure_national.py:25-28`) |
| geometry only | EPSG:3978 — Canada Atlas Lambert | **conformal**; never used for area here (`measure_national.py:114`) |

The two equal-area CRSs agree to a maximum relative difference of **3.08e-8** over all 3,345 tiles
(`report.json:1274`), so the choice is evidenced rather than asserted. Geometry follows the six-TSA
rule: the subcell polygon is built in EPSG:3978 from the RSYC tile bounds and then reprojected into
the **tile raster's own CRS WKT** before rasterizing (`measure_national.py:433-435`), because the
SCANFI tile raster is NAD83 Canada Lambert with `latitude_of_origin = 0` and is not EPSG:3978
(`notes/reports/ws4-national-landbase-bias/README.md:22-25`).

## 10. The conformal-area defect

**The committed `subcell_geometry_area_ha` and the tile model's "250,000 ha" are EPSG:3978
conformal areas, not ground areas.**

The tile builder computes both by shoelace on EPSG:3978 polygons and gates on them:
`RECTANGLE_AREA_HA = 250_000.0` at `workflows/ws4_instances/build_scanfi_tiled_30m.py:97`; the
reconstructed rectangle must satisfy `math.isclose(rectangle.area / 10_000.0, RECTANGLE_AREA_HA)`
at `:376-381`; the province-clipped polygon area must match the committed
`subcell_geometry_area_ha` at `:383-392`; the values are written to the tile summary at `:909-911`
and `:944-946`. EPSG:3978 is a Lambert **Conformal** Conic, so those hectares are projected hectares.

| measurement | ha | source |
| --- | ---: | --- |
| committed conformal total, 3,345 tiles | 683,627,130 | `report.json:1263`, `report.json:1314` |
| equal-area total, same 3,345 polygons | 706,203,672 | `report.json:1315` |
| **ratio** | **1.033025 — 3.3 % larger** | derived from the two rows above |

A nominal "50 km" subcell is not 250,000 ha of ground:

| subcell | lat | committed ha | equal-area ha | source |
| --- | ---: | ---: | ---: | --- |
| `U6-YT-S21` | 68.44 °N | 250,000 | 264,513 | `low_envelope_summary.json:3499-3506` |
| `D32-NS-S12` | 44.54 °N | 250,000 | 240,436 | `low_envelope_summary.json:3507-3514` |
| largest of 2,111 full subcells, `O12-NT-S13` | 64.27 °N | 250,000 | 266,002 | `low_envelope_summary.json:3489-3497` |
| smallest of 2,111 full subcells, `A25-ON-S11` | 44.26 °N | 250,000 | 239,766 | `low_envelope_summary.json:3517-3524` |

The native 0.09 ha/pixel constant is the same defect at pixel scale: it is 30 m × 30 m on the tile
raster's own conformal grid. Equal-area ÷ native by province runs from **0.967187 in NS — 3.3 % low**
(`report.json:1371`) to **1.062087 in YT — 6.2 % high** (`report.json:1419`).

**Which figures are which:**

| figure | basis |
| --- | --- |
| committed `geometry.rectangle_area_ha`, `geometry.committed_subcell_geometry_area_ha`, `geometry.geometry_area_ha`, `node.subcell_geometry_area_ha` | **conformal**, EPSG:3978 shoelace |
| the tile corpus's native 0.09 ha/pixel areas | **conformal**, the tile raster's own grid |
| every area in this report | **equal-area**, EPSG:6931, checked against ESRI:102001 |

This affects every area number in the tile corpus that derives from those fields. **The committed
tiles are not modified and no committed number is silently corrected here.** The defect is recorded
with its measured magnitude so that any reader of a tile area knows which basis it is on.

## 11. Coverage gap — Nunavut

**Nunavut is entirely unbuilt. It is a coverage gap, not a result, and it is not attempted here.**

- **203 candidate nodes**, the last 203 rows of
  `data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv:3361-3563`
  (column 4, `province = NU`).
- **24,904,932.833 ha**, the sum of column 22 `subcell_geometry_area_ha` over those 203 rows — a
  **conformal** figure, subject to §10.
- **All 203 are zero-harvest**: column 20 `harvest_m3` is 0.0 on every one of them, and
  `province_harvest_m3` is 0 for NU.
- The tile run records them as explicitly skipped:
  `data/derived/ws4/tiled-30m/national_tiled_manifest.json:256831` (`skipped_zero_harvest_tiles`
  203) against 3,562 candidates (`:256826`), 14 no-forest slivers (`:256830`) and 3,345 completed
  tiles (`:256824`). The policy text is at `:441639`: "zero-harvest candidates are covered by the
  stage plan but are not built unless `--include-zero-harvest` is set; NU has zero harvest in the
  committed candidate CSV".

The national total in §2 is therefore a twelve-jurisdiction total, not a Canada total.

## 12. Files and reproduction

| file | what it is |
| --- | --- |
| `REPORT.md` | this report |
| `report.json` | the aggregate the report is built from: national, per-province and per-latitude-band sums, ratios, MF class areas, the published comparisons, the GFW 2016 tenure coverage, and the source list |
| `report_stdout.txt` | the per-jurisdiction summary printed by `report_national.py` |
| `run_manifest.json` | run provenance: start time, wall seconds, workers, CRS choices, source lines, failures |
| `low_envelope_summary.json` | the per-tile facts `report.json` does not carry — the 335-tile collapse set, the worst `contains_xy` tile, and the equal-area extremes of a full subcell |
| `measure_national.py` | the measurement: one tile at a time, all invariants enforced |
| `report_national.py` | aggregates the per-tile results into `report.json` |
| `summarise_low_envelope.py` | derives `low_envelope_summary.json` from the per-tile results |
| `crosscheck_tsa6.py`, `crosscheck_tsa6_stdout.txt` | the cross-check against the validated six-TSA run, and its output |

The 3,345 per-tile result files (8.8 MB) and the run log are **not committed**; `report.json` and
`low_envelope_summary.json` are the committed aggregates.

Reproduction notes:

- The scripts are committed **byte-identical to the ones that produced these numbers**, including
  their `/tmp/opencode` paths.
- `measure_national.py` imports `/tmp/opencode/tsa6_bias/measure.py` (`measure_national.py:62-63`),
  which is byte-identical (md5 `269f1871f8e055aadf979bcd3365d0d7`) to the committed
  `notes/reports/ws4-national-landbase-bias/tsa6_bias/measure.py`. The cross-check inputs
  `tsa*/measurement.json` are likewise committed in that directory.
- `report_national.py`'s docstring says it writes `report.md`; it writes only `report.json`
  (`report_national.py:371-372`). The prose report is this file, authored from the artifacts. The
  script is left unchanged so the committed code is exactly what produced the committed numbers.

## 13. Limitations

- **MF classes are sampled at pixel centres** from the 250 m Map of Forest Management raster, nearest
  cell, no interpolation (`measure_national.py:372-401`).
- **The envelope inherits SCANFI's treed definition.** The six-TSA measurement records that SCANFI
  treed already exceeds the published AFLB before any netdown
  (`planning/ws4-national-rollout-plan.md:1752-1756`).
- **The harvestable share is not measured here and must not be inferred here**
  (`planning/ws4-national-rollout-plan.md:1699-1709`, `:1770-1778`).
- **Nunavut is absent** (§11); the total is a twelve-jurisdiction total.
- **No provincial published forest-area table is on disk**, so the per-province published comparison
  is against another SCANFI build, not against a jurisdiction's own figure (§8).
- The GFW 2016 tenure coverage block in `report.json:1144-1254` is present in the artifact and is
  not used in this report.
