# P10 — first working SCANFI tile instance through `ws4 build` (I17-MB-S31)

> **SUPERSEDED — read `notes/reports/ws4-tile-i17-mb-s31-mf/` first.**
>
> This record describes the **CPCAD-only** split: managed 33,836.22 ha / unmanaged 31,639.68 ha.
> It is superseded by `notes/reports/ws4-tile-i17-mb-s31-mf/`, which rebuilds the same tile with
> the **Map of Forest Management in Canada (2020)** exclusion set applied on top of the CPCAD
> split. That evidence is carried by commit **`9be4215`**
> (`P10: apply Map of Forest Management exclusions to the I17-MB-S31 tile instance`).
>
> The numbers below are **retained unchanged as the before-state** — they are not corrected here.
> The revised figures are:
>
> | measure | before — CPCAD only (this file) | after — CPCAD + MF (`…-mf/`) |
> | --- | ---: | ---: |
> | AFLB (treed) | 65,475.90 ha | 65,475.90 ha (unchanged) |
> | managed | 33,836.22 ha = 51.677366 % | **9,551.61 ha = 14.5879781721 %** |
> | unmanaged | 31,639.68 ha = 48.322635 % | **55,924.29 ha = 85.4120218279 %** |
> | delta | — | **−24,284.61 ha managed** = −71.77 % of the managed area, −37.09 pp of AFLB |
>
> The superseding report also records that MF classes 11 and 12 (tenured Crown timber
> dispositions) are **0.00 ha** on this tile, that MF class 13 is a per-fragment flag rather than
> a gate, that all five lane exit codes are captured, and the CRS trap in the MF sampling. The
> two caveats in §9 below are restated there and still stand.

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — first end-to-end SCANFI tile instance |
| Branch | `feature/p10-national-estate-supply-grade` |
| Instance | `I17-MB-S31` — tile `I17`, Manitoba, node row 3 / col 1 |
| Status | **working** — the lane builds, validates, seeds, simulates and reports |
| Evidence label | `model_estimate`; a screening proxy, **not** a supply figure and **not** policy grade |

This is the first tile in the corpus that goes all the way through `ws4 build` from a
`forestmodel.xml` recipe and a fragments table, and then through seed, simulate and report with
every period met. It is recorded here as software evidence. It carries two caveats (§9) that
forbid reading any number below as a supply or harvest-landbase claim.

## 1. The tile

| measure | value |
| --- | --- |
| node | `I17\|MB\|S31` |
| tile source | `data/derived/ws4/tiled-30m/I17-MB-S31/dataset` |
| raster CRS | NAD83 Canada Lambert, `latitude_of_origin = 0`, `central_meridian = -95`, `standard_parallel_1 = 49`, `standard_parallel_2 = 77` — **not** EPSG:3978 |
| window | `col_off = 79352`, `row_off = 63425`, `1668 × 1668` |
| window transform | `30.0, 0.0, 39060.0, 0.0, -30.0, 7533750.0` |
| window pixels | 2,782,224 |
| pixels inside the node polygon | 2,778,889 |
| treed (forest) pixels | **727,510** |
| pixel x / y range | 39,105.0 – 89,085.0 / 7,483,725.0 – 7,533,705.0 |
| clipped node polygon area | 250,000.0000000035 ha |
| analysis unit id | 17 (build-local identifier, **not** a published unit) |

The window was reconstructed from the node geometry, not copied from a manifest: the
reconstruction is proved against the stored parquet in §8.1.

## 2. The managed / unmanaged split and its source

The split is **treed area outside CPCAD protected and conserved areas, decided per 30 m pixel**.
It is a screening proxy, not a legal harvest land base.

| measure | value |
| --- | --- |
| land-base definition | SCANFI treed area (land-cover classes 5/6/7) outside CPCAD, per 30 m pixel |
| `is_screening_proxy` | `true` |
| `is_legal_harvest_landbase` | `false` |
| AFLB (treed) | **65,475.90 ha** |
| managed — outside CPCAD | **33,836.22 ha** = 51.677366 % of AFLB |
| unmanaged — inside CPCAD | **31,639.68 ha** = 48.322635 % of AFLB |
| managed : unmanaged | 1.069424 |
| treed pixels outside CPCAD | 375,958 |
| treed pixels inside CPCAD | 351,552 |
| `RETENTION` values, managed / unmanaged | `0.0` / `1.0` |

Sources:

- `data/raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif` band 1 — treed classes 5/6/7.
- `data/raw/cpcad/cpcad_rest_current.gpkg` layer `cpcad` (EPSG:4326, 22,438 features), bbox-filtered
  to the node, reprojected to the raster's own CRS, clipped to the reconstructed window footprint.

The single protected area in the window is:

| field | value |
| --- | --- |
| `NAME_E` | Wapusk National Park Of Canada |
| `TYPE_E` | National Park |
| `IUCN_CAT` | 3 |
| `OWNER_E` | Parks Canada Agency |
| `O_AREA_HA` | 1,067,100.0 |
| clipped area in window | 120,658.996507 ha |

Rasterisation rule: `rasterio.features.rasterize`, `all_touched = False`, `fill = 0`, `uint8`,
on the same 1668 × 1668 grid and transform as the tile — **a 30 m pixel is inside CPCAD when its
centre falls in a polygon**.

## 3. The lane — every step and its exit code

Five lane steps, in order. All five exit 0.

| # | step | command | exit | evidence |
| --- | --- | --- | ---: | --- |
| 1 | build | `ws4 build --xml forestmodel.xml --fragments fragments_proxy.parquet --out compiled` | **0** | `build.exit.txt` = `EXIT=0`; `build.stderr.txt` records `Exit status: 0`, 59.10 s wall, 1,829,900 kB max RSS; stdout `Built dataset → compiled` |
| 2 | validate | `ws4 validate --dataset compiled` | **0** | stdout `Dataset is valid → compiled`, stderr empty; re-run for this report → exit **0**, and all 13 compiled files were byte-identical afterwards (sha256 re-check) |
| 3 | seed | offline deterministic seed on the same compiled dataset, against `profile.csv` / `targets.yaml` | **0** | `seed.stdout.txt` prints the summary below, stderr empty, `seed.csv` (61 scheduled blocks) written; **no `.exit.txt` was captured for this step** — see §3.1 |
| 4 | simulate | `ws4 simulate --dataset compiled --schedule seed.csv --years 200 --out run` | **0** | `simulate.exit.txt` = `EXIT=0`; `simulate.stderr.txt` = `elapsed=9.91 maxrss_kb=538020`; stdout `Simulation complete → run` |
| 5 | report | `ws4 report --run run --targets targets.yaml` | **0** | stdout `Report written → run`, stderr empty; re-run for this report on a copy of the run → exit **0** and a byte-identical `report_targets.csv` |

### 3.1 Evidence limit on the seed step

Steps 1 and 4 have an explicit captured exit code file. Steps 2 and 5 were re-run for this report
and their exit codes were measured. The seed step's exit code was **not** captured to a file and
its driver was not saved to disk, so it is evidenced only indirectly: an empty stderr, a complete
summary on stdout, and the fact that `seed.csv` is byte-identical to `run/schedule.csv` — i.e. the
simulate step consumed the seed schedule verbatim.

## 4. The compiled dataset

`ws4 build` wrote 12 tables plus a manifest.

| table | rows | cols |
| --- | ---: | ---: |
| `fragments.parquet` | 727,510 | 5 |
| `blocks.parquet` | 309,349 | 4 |
| `groups.parquet` | 309,349 | 2 |
| `tracks.parquet` | **9** | 2 |
| `strata.parquet` | 9 | 4 |
| `treatments.parquet` | **6** | 8 |
| `curves.parquet` | 1,804 | 3 |
| `features.parquet` | 18 | 3 |
| `products.parquet` | **12** | 4 |
| `protoaccounts.parquet` | 6 | 4 |
| `accounts.parquet` | 6 | 4 |
| `messages.parquet` | 1 | 2 |

| compiled measure | value |
| --- | --- |
| fragments | 727,510 |
| fragment area | 65,475.9 ha |
| distinct blocks | 309,135 (309,349 block rows) |
| block area | 65,475.9 ha |
| tracks | 9 — **6 `IFM(managed)`**, 3 `IFM(unmanaged)` |
| managed block area | 33,836.22 ha |
| unmanaged block area | 31,639.68 ha |
| treatments rows | 6 |
| products rows | 12 |

The six managed tracks:

```text
AU(17)+IFM(managed)+ORIGIN(natural)+SILV_STATE(baseline)+CURVE(rsyc_volume_national_tile_pice_mar_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(natural)+SILV_STATE(baseline)+CURVE(rsyc_volume_national_tile_coniferous_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(natural)+SILV_STATE(baseline)+CURVE(rsyc_volume_national_tile_generic_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(planted)+SILV_STATE(cc_pl)+CURVE(rsyc_volume_national_tile_pice_mar_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(planted)+SILV_STATE(cc_pl)+CURVE(rsyc_volume_national_tile_coniferous_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(planted)+SILV_STATE(cc_pl)+CURVE(rsyc_volume_national_tile_generic_i17)+RETENTION(0)+treatment()
```

The six treatments (track → new track, begin 40, end 1000): 1→7, 2→8, 3→9, 7→7, 8→8, 9→9.

### 4.1 The recipe

`forestmodel.xml` (committed here, 92,027 bytes,
sha256 `274855cddae565823ab06336f630574587736fb1fbbc6b4b55c7e73f9d59efc9` — the value recorded in
both `compiled/manifest.json` and `run/dataset.json`).

| recipe property | value |
| --- | --- |
| defines | `AU`, `CURVE`, `IFM`, `ORIGIN`, `RETENTION`, `SILV_STATE`, `treatment` |
| input columns | `block` → `BLOCK`, `area` → `AREA_HA`, `age` → `F_AGE` |
| `RETENTION` define | `Number(column('RETENTION'))` |
| has `<output>` | yes |
| transition assigns | `ORIGIN`, `SILV_STATE` |
| curves | `unity`, `rsyc_volume_national_tile_coniferous_i17`, `rsyc_volume_national_tile_generic_i17`, `rsyc_volume_national_tile_pice_mar_i17` (4) |
| `<select>` elements | 18 |

The fragments table handed to `ws4 build` is `fragments_proxy.parquet`, 727,510 rows × 10 columns:
`BLOCK, AREA_HA, F_AGE, AU, IFM, ORIGIN, SILV_STATE, RETENTION, CURVE, LANDBASE_SOURCE`
(sha256 `7544c0a28b192ee4be586f9224764033a0e3ead7687f36ee4cfadd4b737cb45f`).

## 5. The seed

| measure | value |
| --- | --- |
| dataset | `compiled` |
| profile | `profile.csv` |
| period years | 10 |
| periods | 20 (200-year horizon) |
| `feasible` | **true** |
| profile total | 341,912.501 m³ |
| scheduled total | 349,681.554 m³ |
| scheduled blocks | **61** |
| min managed standing | 851,951.322 m³ |
| final managed standing | 1,339,550.683 m³ |

Target account: `product.HarvestedVolume.managed.Total.CC`. `targets.yaml` carries 20 level
targets, one per 10-year period, each with `minimum = 17095.62505071`, `maximum = null`,
`normalization = none`, `priority = 1`.

## 6. Realized harvest, per period

Simulator-realized `product.HarvestedVolume.managed.Total.CC` against the declared minimum.

| period | year | minimum (m³) | seed estimate (m³) | simulator realized (m³) | status |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 10 | 17,095.625051 | 17,704.75 | 20,364.561827 | met |
| 2 | 20 | 17,095.625051 | 17,545.29 | 19,284.013336 | met |
| 3 | 30 | 17,095.625051 | 17,580.48 | 18,781.695637 | met |
| 4 | 40 | 17,095.625051 | 17,240.62 | 17,838.592925 | met |
| 5 | 50 | 17,095.625051 | 17,704.75 | 17,704.754189 | met |
| 6 | 60 | 17,095.625051 | 17,236.66 | 17,236.777267 | met |
| 7 | 70 | 17,095.625051 | 17,688.10 | 17,701.290596 | met |
| 8 | 80 | 17,095.625051 | 17,385.23 | 17,470.903225 | met |
| 9 | 90 | 17,095.625051 | 17,704.75 | 17,704.754189 | met |
| 10 | 100 | 17,095.625051 | 17,533.76 | 17,533.760935 | met |
| 11 | 110 | 17,095.625051 | 17,181.93 | 17,181.933722 | met |
| 12 | 120 | 17,095.625051 | 17,297.23 | 17,323.749387 | met |
| 13 | 130 | 17,095.625051 | 17,704.75 | 17,704.754189 | met |
| 14 | 140 | 17,095.625051 | 17,439.53 | 17,439.531706 | met |
| 15 | 150 | 17,095.625051 | 17,478.15 | 17,478.145528 | met |
| 16 | 160 | 17,095.625051 | 17,494.53 | 17,502.421655 | met |
| 17 | 170 | 17,095.625051 | 17,704.75 | 17,704.754189 | met |
| 18 | 180 | 17,095.625051 | 17,479.92 | 17,479.915661 | met |
| 19 | 190 | 17,095.625051 | 17,368.10 | 17,368.104172 | met |
| 20 | 200 | 17,095.625051 | 17,208.24 | 17,229.591560 | met |
| **total** | | **341,912.501** | **349,681.554** | **356,034.005894** | **20 / 20** |

The seed and the simulator agree to within rounding from period 5 onward and diverge only in the
first four periods, where the simulator realizes more than the seed estimated (period 1:
+2,659.812 m³).

Run-directory account summary (`run/report_accounts.csv`):

| account | min | max | mean | final |
| --- | ---: | ---: | ---: | ---: |
| `feature.Area.managed` | 33,836.22 | 33,836.22 | 33,836.22 | 33,836.22 |
| `feature.Area.unmanaged` | 31,639.68 | 31,639.68 | 31,639.68 | 31,639.68 |
| `feature.Yield.managed.Total` | 874,572.155 | 1,366,911.821 | 1,215,506.892 | 1,366,911.821 |
| `feature.Yield.unmanaged.Total` | 859,903.064 | 1,371,811.010 | 1,215,955.990 | 1,371,811.010 |
| `product.HarvestedVolume.managed.Total.CC` | 17,181.934 | 20,364.562 | 17,801.700 | 17,229.592 |
| `product.Treated.managed.CC` | 535.140 | 766.710 | 704.493 | 659.340 |

## 7. The verdict

| verdict measure | value |
| --- | --- |
| periods | 20 |
| met by the seed rule (≥ 99 % of target) | **20** |
| met by `report_targets.csv` `status` | **20** (`met` × 20) |
| realized total | 356,034.005894 m³ |
| product value rows | 313,108 |
| harvest account rows | 156,554 |
| any non-finite value anywhere | **false** |
| columns with non-finite values | none |
| all-empty columns that are unset bounds | `report_targets.csv:maximum` (by design — `maximum: null`) |
| target account `value` finite | true |
| target account `minimum` finite | true |
| target account `maximum` unset by design | true |

**20 of 20 periods met, and no non-finite values anywhere.** The only all-NaN column in the run is
`report_targets.csv:maximum`, which is the deliberately unset upper bound, not a non-finite number.

## 8. Verification

### 8.1 The window reconstruction is proved against the stored parquet

`reconstruct_pixels.py` rebuilds the raster window from the node geometry and checks it against
`I17-MB-S31/dataset/fragments.parquet`:

| proof | result |
| --- | --- |
| `age_matches_parquet` | true |
| `fragment_id_is_row_major` | true |
| `track_id_matches_parquet` | true |
| `block_id_matches_parquet` | true |
| `area_matches_parquet` | true |

### 8.2 The pixel-centre rasterisation is verified against an independent test

| measure | value |
| --- | --- |
| method | `shapely.contains_xy` on the union of the clipped CPCAD polygons |
| sampled treed pixel centres | 50,000 |
| disagreements | **0** |
| disagreement rate | 0.0 |
| max allowed disagreement rate | 0.005 |

The independent test uses `shapely.unary_union` of the clipped polygons and a point-in-polygon
predicate — a different code path from `rasterio.features.rasterize`.

### 8.3 Lane reproducibility checks run for this report

| check | result |
| --- | --- |
| `ws4 validate --dataset compiled` re-run | exit **0**, `Dataset is valid → compiled` |
| compiled dataset after the validate re-run | all 13 files sha256-identical (the step is read-only) |
| `ws4 report --run <copy of run> --targets targets.yaml` re-run | exit **0**, `Report written` |
| `report_targets.csv` from the re-run vs the original | byte-identical |
| `seed.csv` vs `run/schedule.csv` | byte-identical |
| committed `forestmodel.xml` sha256 vs `compiled/manifest.json` | identical (`274855cd…9efc9`) |

The re-runs were performed on a copy of the run directory and against the compiled dataset; the
evidence run directory and compiled dataset were not modified.

### 8.4 The Manitoba scan

`mb_tile_scan.csv` (committed here, 284 rows + header, produced by `scan_mb_tiles.py`) is the
CPCAD-overlap scan of **all 284 Manitoba nodes**, using the same raster-window rule as the tile
build. For every node it records the window size, treed pixels and hectares, CPCAD pixels and
hectares, pixels outside CPCAD, the outside share, the CPCAD feature count and names, and the
`supply_nodes_50km.csv` `harvest_m3` value.

| scan measure | value |
| --- | --- |
| nodes scanned | 284 |
| scan errors | 0 |
| nodes with CPCAD overlap | 150 |
| nodes with no CPCAD overlap | 134 |
| total treed area | 31,880,632.86 ha |
| total area outside CPCAD | 28,384,962.75 ha |
| area-weighted outside share | 0.890351 |
| outside share, min / median / max | 0.000000 / 0.995970 / 1.000000 |

`I17|MB|S31` is line 213 of the scan file (data row 212 of 284): 727,510 treed pixels,
65,475.9 ha, 351,552 CPCAD pixels, 31,639.68 ha, 375,958 outside pixels, 33,836.22 ha, outside
share 0.516774, 1 CPCAD feature (Wapusk National Park Of Canada), `harvest_m3` 1,709.562505071.

## 9. Two caveats

### 9.1 The profile is a labelled placeholder, not a base case

The harvest profile is **not** a published base case and **not** an AAC.

| field | value |
| --- | --- |
| stated source | `data/derived/national/facilities/supply_node_50km_v1/supply_nodes_50km.csv` |
| stated source column | `harvest_m3` |
| stated source value | **1,709.562505071 m³/yr** |
| stated area basis | `rsyc_allocated_area_proportional_to_geometric_subcell_area` |
| stated evidence label | `model_estimate` |
| `is_published_base_case` | **false** |
| `is_aac` | **false** |
| derivation | the stated RSYC-allocated node harvest held flat for 200 years — a modelling assumption used only to exercise the lane |
| annual rows / periods | 200 / 20 |
| period total | 17,095.62505071 m³ |
| profile total | 341,912.5010142 m³ |

Every target row in `targets.yaml` carries the note "RSYC-allocated node harvest held flat;
NOT a published base case and NOT an AAC". **A 20/20 verdict against this profile says the lane
works; it says nothing about the node's sustainable harvest.**

### 9.2 The land base overstates harvestable land

The land base is treed-minus-CPCAD. It keeps, on the managed side, everything that is treed and
outside a protected area — including private land, non-tenured land and operationally
unreachable land. The build records this itself:

> `overstates_harvestable_land`: "yes: private land, non-tenured land and operationally
> unreachable land are all still inside the managed side"
> `is_legal_harvest_landbase`: `false`

The managed share (51.68 %) is therefore an **upper bound** on the harvestable share of this
tile's treed area, not an estimate of it. See also the national-layer findings recorded in
`planning/ws4-national-rollout-plan.md` — the Map of Forest Management in Canada classes
20/31/32/33/40/50 are precisely the categories this proxy fails to exclude.

## 10. What is committed here, and what is not

Committed in `notes/reports/ws4-tile-i17-mb-s31/`:

| file | bytes | role |
| --- | ---: | --- |
| `REPORT.md` | — | this evidence record |
| `forestmodel.xml` | 92,027 | the recipe `ws4 build` compiled |
| `reconstruct_pixels.py` | 17,010 | window reconstruction + proof against the stored parquet |
| `build_cpcad_mask.py` | 10,178 | CPCAD rasterisation + the `shapely.contains_xy` verification |
| `build_fragments_and_recipe.py` | 15,844 | fragments table and recipe emission |
| `build_profile.py` | 4,577 | the placeholder profile and `targets.yaml` |
| `verdict.py` | 9,960 | the verdict computed from the artifacts the lane wrote |
| `scan_mb_tiles.py` | 8,697 | the 284-node Manitoba CPCAD scan |
| `mb_tile_scan.csv` | 51,494 | the scan output |

**Not** committed — these are heavy and belong in the `data` submodule:

- `fragments_proxy.parquet` (3,006,713 bytes), `pixel_geometry.parquet` (5,151,392 bytes),
  `cpcad_mask.parquet` (3,201,810 bytes)
- the compiled dataset `compiled/` (9,776,785 bytes, 13 files)
- the seed schedule `seed.csv` and the run directory `run/` (15,402,657 bytes)
- the per-step stdout/stderr capture files

Total committed payload: **209,787 bytes** before this report, well under the 5 MB ceiling.
