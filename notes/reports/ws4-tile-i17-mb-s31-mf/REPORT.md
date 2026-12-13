# P10 — I17-MB-S31 with the Map of Forest Management in Canada exclusions applied

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — the tile instance re-run with the MF exclusion set |
| Branch | `feature/p10-national-estate-supply-grade` |
| Instance | `I17-MB-S31` — tile `I17`, Manitoba, node row 3 / col 1 |
| Status | **working** — build, validate, seed, simulate and report all exit 0; 20 of 20 periods met |
| Evidence label | `model_estimate`; a screening proxy, **not** a supply figure and **not** policy grade |
| Supersedes | `notes/reports/ws4-tile-i17-mb-s31/` (commit `94be037`), the CPCAD-only split, retained there as the before-state |

This is the same tile as `notes/reports/ws4-tile-i17-mb-s31/`, rebuilt with the **Map of Forest
Management in Canada (2020)** exclusion set applied **on top of** the CPCAD split. The CPCAD-only
evidence is kept unchanged as the before-state; every number below is the after-state. Applying
the MF layer removes **71.77 %** of the managed area the CPCAD-only build carried, and the
surviving managed land turns out to carry **no tenured Crown timber disposition at all** (§5).
Two caveats (§13) still forbid reading any number here as a supply or harvest-landbase claim.

## 1. The tile

Unchanged from the superseded evidence; the window is reconstructed from the node geometry and
proved against the stored parquet (§12.2).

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

## 2. The revised managed / unmanaged split — before and after

The split is **treed area outside CPCAD protected and conserved areas AND outside Map of Forest
Management in Canada (2020) classes 20/31/32/33/40/50, decided per 30 m pixel**. It is a screening
proxy, not a legal harvest land base.

| measure | before — CPCAD only (`94be037`) | after — CPCAD + MF (this report) | delta |
| --- | ---: | ---: | ---: |
| AFLB (treed) | 65,475.90 ha | **65,475.90 ha** | 0.00 ha |
| managed | 33,836.22 ha = 51.677366 % | **9,551.61 ha = 14.5879781721 %** | **−24,284.61 ha** = −71.77 % of the managed area, −37.09 pp of AFLB |
| unmanaged | 31,639.68 ha = 48.322635 % | **55,924.29 ha = 85.4120218279 %** | +24,284.61 ha |
| managed : unmanaged | 1.069424 | 0.170795 | — |
| managed fragments (30 m pixels) | 375,958 | **106,129** | −269,829 |
| unmanaged fragments (30 m pixels) | 351,552 | **621,381** | +269,829 |
| `RETENTION` values, managed / unmanaged | `0.0` / `1.0` | `0.0` / `1.0` | unchanged |

The AFLB is unchanged: the MF layer only moves treed area from the managed side to the unmanaged
side, it never adds or removes a fragment. The 727,510 fragments and the 65,475.90 ha are identical
in both builds.

Sources:

- `data/raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif` band 1 — treed classes 5/6/7.
- `data/raw/cpcad/cpcad_rest_current.gpkg` layer `cpcad` (EPSG:4326, 22,438 features), bbox-filtered
  to the node, reprojected to the raster's own CRS, clipped to the reconstructed window footprint.
  The single protected area in the window is Wapusk National Park Of Canada (`TYPE_E` National
  Park, `IUCN_CAT` 3, `OWNER_E` Parks Canada Agency, `O_AREA_HA` 1,067,100.0, clipped area in
  window 120,658.996507 ha).
- `data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif` band 1 — the MF
  class, sampled per 30 m pixel (§11).

CPCAD rasterisation rule (unchanged): `rasterio.features.rasterize`, `all_touched = False`,
`fill = 0`, `uint8`, on the same 1668 × 1668 grid and transform as the tile — **a 30 m pixel is
inside CPCAD when its centre falls in a polygon**.

## 3. Per-exclusion attribution

The new unmanaged set is the **union** of (inside CPCAD) and (MF class in 20/31/32/33/40/50). Every
unmanaged pixel is attributed to exactly one of four mutually exclusive buckets:

| attribution | pixels | area (ha) | share of the new unmanaged area |
| --- | ---: | ---: | ---: |
| inside CPCAD only | 0 | **0.00** | 0.0000 % |
| MF class 20 only (Protected Areas, outside CPCAD) | 1,104 | **99.36** | 0.1777 % |
| MF classes 31/32/33/40/50 only — **all of it class 33 Restricted Areas** | 268,725 | **24,185.25** | 43.2464 % |
| both CPCAD and MF | 351,552 | 31,639.68 | 56.5759 % |
| **total unmanaged** | **621,381** | **55,924.29** | 100 % |

Read as an attribution of the change rather than of the stock:

- **CPCAD contributes 0.00 ha of new exclusions.** Every one of the 351,552 treed pixels inside
  CPCAD is *also* inside an MF exclusion class (350,921 in class 20, 631 in class 33). On this tile
  the MF layer strictly subsumes CPCAD.
- **99.59 %** of the 24,284.61 ha removed from the managed side is MF class 33 (Restricted Areas)
  outside CPCAD; the remaining **0.41 %** is MF class 20 (Protected Areas) outside CPCAD.
- MF classes 31 (Federal Reserves), 32 (Indian Reserves), 40 (Treaty and Settlement Lands) and
  50 (Private Forests) **do not occur on this tile at all**. The exclusion set is applied in full,
  but only classes 20 and 33 bite here.

## 4. The per-class MF area on this tile

The committed file `mf_mask_report.json` carries this table in machine-readable form.

| MF class | legend name | pixels | area (ha) | share of treed fragments | inside CPCAD (px) | outside CPCAD (px) | exclusion? |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 13 | Other (no current Crown timber dispositions) | 105,577 | 9,501.93 | 14.5121 % | 0 | 105,577 | no — flag only |
| 20 | Protected Areas | 352,025 | 31,682.25 | 48.3877 % | 350,921 | 1,104 | **yes** |
| 33 | Restricted Areas | 269,356 | 24,242.04 | 37.0244 % | 631 | 268,725 | **yes** |
| 100 | Water | 552 | 49.68 | 0.0759 % | 0 | 552 | no |
| | **total** | **727,510** | **65,475.90** | 100 % | 351,552 | 375,958 | |

The legend is the one shipped with the raster
(`data/raw/nrcan/forest_management_canada/forest_management_canada_2020_legend.xlsx`). The shipped
`.vat.dbf` is stale by 0.2–2 %, so the **raster band is read, never the vat**. Value `0` is
background, is **not** nodata (the GeoTIFF declares no nodata value) and is **not** an exclusion;
no treed pixel on this tile carries 0.

## 5. Classes 11 and 12 are 0.00 ha on this tile

| measure | value |
| --- | ---: |
| tenured Crown timber disposition classes | 11 (Long-Term Tenure), 12 (Short-Term Tenure) |
| pixels in classes 11 + 12 | **0** |
| area in classes 11 + 12 | **0.00 ha** |

**The surviving managed land base carries no tenured Crown timber disposition.** The 9,551.61 ha
that remains managed is:

| component | pixels | area (ha) |
| --- | ---: | ---: |
| MF class 13 — Other (no current Crown timber dispositions) | 105,577 | 9,501.93 |
| MF class 100 — Water (stamped by the 250 m layer over treed 30 m pixels) | 552 | 49.68 |
| **total managed** | **106,129** | **9,551.61** |

What that means for the land base: the managed side of this tile is land the MF layer says has
**no current Crown timber dispositions**, plus a sliver the 250 m layer stamps as water. It is not
a tenured harvest land base, and no reading of the managed area on this tile can be a harvest
entitlement. This is a property of this tile, not a general result — the same build on a tile that
does carry classes 11/12 would keep that land managed.

## 6. Class 13 is a per-fragment flag, never a gate

MF class 13 ("Other / no current Crown timber dispositions") is **not** an exclusion. It is
recorded per fragment in the fragments table and reported:

| measure | value |
| --- | --- |
| flag column | `MF_NO_CROWN_DISPOSITION_FLAG` |
| `class_13_is_a_flag_not_a_gate` | `true` |
| flagged pixels | 105,577 |
| flagged area | 9,501.93 ha |
| flagged pixels on the managed side | 105,577 |
| flagged pixels on the unmanaged side | 0 |

**Why it must stay a flag.** The obvious "tighten it" move is to gate the managed side on the
tenured classes — managed = MF class 11 or 12 — and drop class 13. On this tile that gate returns
**0.00 ha**: classes 11 and 12 are absent (§5), so an 11+12 gate would have **zeroed the tile**.
The managed side would have been empty, `ws4 build` would have compiled no managed track, and the
seed, simulate and report steps would have had nothing to schedule against. The flag keeps the
information on the record — every managed fragment on this tile is flagged as carrying no current
Crown timber disposition — without pretending the tile has a tenured land base it does not have.

## 7. The lane — every step and its exit code

Five lane steps, in order, driven by the committed `run_lane.sh`, which writes an exit file, a
stdout file and a stderr file for **every** step. All five exit 0 and all five stderr files are
empty (0 bytes).

| # | step | command | exit | captured stdout |
| ---: | --- | --- | ---: | --- |
| 1 | build | `ws4 build --xml forestmodel.xml --fragments fragments_proxy.parquet --out compiled` | **0** (`build.exit.txt` = `EXIT=0`) | `Built dataset → compiled` |
| 2 | validate | `ws4 validate --dataset compiled` | **0** (`validate.exit.txt` = `EXIT=0`) | `Dataset is valid → compiled` |
| 3 | seed | `python3 build_profile_schedule.py --dataset compiled --profile profile.csv --out seed.csv --summary seed.summary.json` | **0** (`seed.exit.txt` = `EXIT=0`) | the JSON summary in §9 |
| 4 | simulate | `ws4 simulate --dataset compiled --schedule seed.csv --years 200 --out run` | **0** (`simulate.exit.txt` = `EXIT=0`) | `Simulation complete → run` |
| 5 | report | `ws4 report --run run --targets targets.yaml` | **0** (`report.exit.txt` = `EXIT=0`) | `Report written → run` |

This closes the evidence limit recorded in the superseded report's §3.1: **the seed step now has a
captured exit code file**, and its driver is committed here (§14) rather than existing only as an
unsaved process.

## 8. The compiled dataset

`ws4 build` wrote 12 tables plus a manifest.

| measure | value |
| --- | ---: |
| fragments | 727,510 |
| fragment area | 65,475.9 ha |
| distinct blocks | 309,135 (309,177 block rows) |
| block area | 65,475.9 ha |
| tracks | **9 — 6 `IFM(managed)`**, 3 `IFM(unmanaged)` |
| managed block area | **9,551.61 ha** |
| unmanaged block area | **55,924.29 ha** |
| treatments rows | **6** |
| products rows | **12** |

The six managed tracks:

```text
AU(17)+IFM(managed)+ORIGIN(natural)+SILV_STATE(baseline)+CURVE(rsyc_volume_national_tile_coniferous_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(natural)+SILV_STATE(baseline)+CURVE(rsyc_volume_national_tile_pice_mar_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(natural)+SILV_STATE(baseline)+CURVE(rsyc_volume_national_tile_generic_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(planted)+SILV_STATE(cc_pl)+CURVE(rsyc_volume_national_tile_coniferous_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(planted)+SILV_STATE(cc_pl)+CURVE(rsyc_volume_national_tile_pice_mar_i17)+RETENTION(0)+treatment()
AU(17)+IFM(managed)+ORIGIN(planted)+SILV_STATE(cc_pl)+CURVE(rsyc_volume_national_tile_generic_i17)+RETENTION(0)+treatment()
```

The six treatments (track → new track, begin 40, end 1000): 4→7, 5→8, 6→9, 7→7, 8→8, 9→9.

The recipe `forestmodel.xml` is committed here (92,045 bytes, sha256
`b0d866be0a3d298b512cb9b35e1928e5202f05ae9de1f5d11c2c5e496e4260e5` — the value recorded in both
`compiled/manifest.json` and `run/dataset.json`). The fragments table handed to `ws4 build` is
`fragments_proxy.parquet`, 727,510 rows × 12 columns: `BLOCK, AREA_HA, F_AGE, AU, IFM, ORIGIN,
SILV_STATE, RETENTION, CURVE, MF_CLASS, MF_NO_CROWN_DISPOSITION_FLAG, LANDBASE_SOURCE`
(sha256 `866b208e7307941d044c428bdae3267e3ddf1d5014cfc56c02bede31ce72ed58`).

## 9. The seed

Captured stdout of the seed step (`seed.stdout.txt`), verbatim:

```json
{
  "dataset": "compiled",
  "profile": "profile.csv",
  "periods": 20,
  "profile_total_m3": 341912.501014,
  "scheduled_total_m3": 343496.327173,
  "scheduled_blocks": 363,
  "schedule_rows": 1080,
  "periods_met_by_seed_rule": 20,
  "min_managed_standing_m3": 234039.535642,
  "final_managed_standing_m3": 318077.576285,
  "feasible": true
}
```

| measure | value |
| --- | ---: |
| dataset | `compiled` |
| profile | `profile.csv` |
| period years | 10 |
| periods | 20 (200-year horizon) |
| `feasible` | **true** |
| profile total | 341,912.501014 m³ |
| scheduled total | **343,496.327173 m³** |
| scheduled blocks | **363** |
| schedule rows | 1,080 |
| initial managed standing | 251,889.027415 m³ |
| min managed standing | 234,039.535642 m³ |
| final managed standing | 318,077.576285 m³ |
| inventory floor | 0.7 → 176,322.31919 m³ (respected) |
| min age | 40 |
| feasibility rule | every period ≥ 99 % of its target and the managed standing stock never below 70 % of the initial managed standing stock |

Target account: `product.HarvestedVolume.managed.Total.CC`. `targets.yaml` carries 20 level
targets, one per 10-year period, each with `minimum = 17095.62505071`, `maximum = null`,
`normalization = none`, `priority = 1`.

The seed driver is the committed, rewritten `build_profile_schedule.py` (§12.1).

## 10. Realized harvest, per period, and the verdict

Simulator-realized `product.HarvestedVolume.managed.Total.CC` against the declared minimum.

| period | year | minimum (m³) | seed estimate (m³) | simulator realized (m³) | status |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 10 | 17,095.625051 | 17,849.491770 | 17,849.491773 | met |
| 2 | 20 | 17,095.625051 | 17,131.789650 | 17,131.789647 | met |
| 3 | 30 | 17,095.625051 | 17,184.342910 | 17,184.342909 | met |
| 4 | 40 | 17,095.625051 | 17,123.695140 | 17,123.695138 | met |
| 5 | 50 | 17,095.625051 | 17,157.484270 | 17,157.484270 | met |
| 6 | 60 | 17,095.625051 | 17,209.766740 | 17,209.766737 | met |
| 7 | 70 | 17,095.625051 | 17,150.192190 | 17,150.192193 | met |
| 8 | 80 | 17,095.625051 | 17,151.581580 | 17,151.581578 | met |
| 9 | 90 | 17,095.625051 | 17,153.548770 | 17,153.548769 | met |
| 10 | 100 | 17,095.625051 | 17,130.220810 | 17,130.220814 | met |
| 11 | 110 | 17,095.625051 | 17,141.937670 | 17,141.937666 | met |
| 12 | 120 | 17,095.625051 | 17,126.780230 | 17,126.780227 | met |
| 13 | 130 | 17,095.625051 | 17,123.357330 | 17,123.357326 | met |
| 14 | 140 | 17,095.625051 | 17,155.729630 | 17,155.729629 | met |
| 15 | 150 | 17,095.625051 | 17,100.820270 | 17,100.820271 | met |
| 16 | 160 | 17,095.625051 | 17,113.124400 | 17,113.124401 | met |
| 17 | 170 | 17,095.625051 | 17,106.210170 | 17,106.210173 | met |
| 18 | 180 | 17,095.625051 | 17,141.794910 | 17,141.794913 | met |
| 19 | 190 | 17,095.625051 | 17,103.683660 | 17,103.683657 | met |
| 20 | 200 | 17,095.625051 | 17,140.775080 | 17,140.775084 | met |
| **total** | | **341,912.501** | **343,496.327** | **343,496.327173** | **20 / 20** |

The seed's per-period estimates are the summary's 6-decimal values; the largest seed-vs-simulator
difference is 4e-06 m³, i.e. the rounding of the summary, not a modelling disagreement. Unlike the
CPCAD-only run, where the seed and the simulator diverged in the first four periods, the rewritten
seed driver reproduces the simulator period for period (§12.1).

Run-directory account summary (`run/report_accounts.csv`):

| account | min | max | mean | final |
| --- | ---: | ---: | ---: | ---: |
| `feature.Area.managed` | 9,551.61 | 9,551.61 | 9,551.61 | 9,551.61 |
| `feature.Area.unmanaged` | 55,924.29 | 55,924.29 | 55,924.29 | 55,924.29 |
| `feature.Yield.managed.Total` | 234,039.536 | 318,077.576 | 289,625.294 | 318,077.576 |
| `feature.Yield.unmanaged.Total` | 1,502,950.753 | 2,425,075.631 | 2,145,977.237 | 2,425,075.631 |
| `product.HarvestedVolume.managed.Total.CC` | 17,100.820 | 17,849.492 | 17,174.816 | 17,140.775 |
| `product.Treated.managed.CC` | 506.970 | 738.450 | 675.886 | 691.290 |

### 10.1 The verdict

| verdict measure | value |
| --- | ---: |
| periods | 20 |
| met by the seed rule (≥ 99 % of target) | **20** |
| met by `report_targets.csv` `status` | **20** (`met` × 20) |
| realized total | 343,496.327173 m³ |
| product value rows | 300,394 |
| harvest account rows | 150,197 |
| any non-finite value anywhere | **false** |
| columns with non-finite values | none |
| all-empty columns that are unset bounds | `report_targets.csv:maximum` (by design — `maximum: null`) |
| target account `value` finite | true |
| target account `minimum` finite | true |
| target account `maximum` unset by design | true |

**20 of 20 periods met, and no non-finite values anywhere.** The only all-NaN column in the run is
`report_targets.csv:maximum`, which is the deliberately unset upper bound, not a non-finite number.

## 11. The CRS trap and the sampling rule

The MF layer is a single-band `uint8` raster at **250 m** in `ESRI:102001` (NAD83 / Albers Conic
Equal Area), shape 18,061 × 21,638, no nodata declared.

| measure | value |
| --- | ---: |
| MF raster | `data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif` |
| band / dtype / nodata | 1 / `uint8` / **null** |
| MF CRS | `ESRI:102001` |
| MF resolution | 250.0 × 250.0 m |
| MF window read | rows 11,418–11,628, cols 9,658–9,864 (211 × 207 cells) |
| fragments | 727,510 |
| fragments inside the MF grid | **727,510** (`all_fragments_inside_mf_grid = true`) |
| distinct MF cells touched | 33,913 |
| fragments per touched MF cell | **21.4522** |
| pyproj vs GDAL cell disagreements | **0** |

**The sampling rule.** NEAREST CELL: the 30 m pixel centre is transformed into the MF CRS, the
inverse MF transform is floored, and that cell's class is stamped onto the 30 m pixel. **No
interpolation, no resampling, no up-rasterising of MF to 30 m** — one 250 m cell covers 69.44
thirty-metre pixels (6.25 ha / 0.09 ha) and stamps all of them with the same class, which is the
honest representation of a 250 m classification. The observed mean is 21.4522 treed fragments per
touched cell because only *treed* pixels inside the window are counted.

**The CRS trap.** The tile's raster CRS is NAD83 Canada Lambert with `latitude_of_origin = 0` — it
is **not** EPSG:3978 (`lat_0 = 49`). The transform is built from the tile window's own CRS WKT
straight to `ESRI:102001`. A naive `to_crs("EPSG:3978")` on SCANFI pixel coordinates misses the MF
grid by **6,597,886.47 m** (`naive_epsg3978_miss_m`); the script measures that miss, and the
correct path lands **all 727,510 fragments inside the MF grid**. The pyproj transform is
cross-checked against `rasterio.warp.transform` (GDAL): **0 cell disagreements** over all
727,510 fragments. `build_mf_mask.py` also refuses to run if the tile CRS ever resolves to
EPSG:3978, so the trap cannot be walked into silently.

## 12. Verification

### 12.1 The seed's estate model agrees with the simulator

`verify_seed_model.py` replays a schedule through the seed's own `EstateModel` fragment by fragment
and compares the result with what `ws4 simulate` wrote. Both runs were re-measured for this report
with the committed, rewritten `build_profile_schedule.py`:

| replay | periods | max abs harvest difference (m³) | standing min / final difference (m³) |
| --- | ---: | ---: | ---: |
| this run (`compiled` + `seed.csv` → `run`) | 20 | **7.275957614183426e-12** | −0.0 / 0.0 |
| the previous CPCAD-only run (`scanfi-tile-cpcad/compiled` + `seed.csv` → `run`) | 20 | **7.275957614183426e-12** | −0.0 / −0.0 |

The rewritten seed driver is proved against the **previous** run — the one whose own driver was
never saved to disk — to **7.28e-12 m³**, which is 2 ULP at the ~1.7e4 m³ magnitude of a period.
It is committed here precisely because the reference driver behind `94be037` is missing from disk:
this file is the evidence that the seed step is reproducible.

### 12.2 The window reconstruction is proved against the stored parquet

`reconstruct_pixels.py` rebuilds the raster window from the node geometry and checks it against
`I17-MB-S31/dataset/fragments.parquet`:

| proof | result |
| --- | --- |
| `age_matches_parquet` | true |
| `fragment_id_is_row_major` | true |
| `track_id_matches_parquet` | true |
| `block_id_matches_parquet` | true |
| `area_matches_parquet` | true |

### 12.3 The CPCAD pixel-centre rasterisation is verified against an independent test

| measure | value |
| --- | ---: |
| method | `shapely.contains_xy` on the union of the clipped CPCAD polygons |
| sampled treed pixel centres | 50,000 |
| disagreements | **0** |
| disagreement rate | 0.0 |
| max allowed disagreement rate | 0.005 |

### 12.4 Artifact identity checks

| check | result |
| --- | --- |
| committed `forestmodel.xml` sha256 vs `compiled/manifest.json` | identical (`b0d866be…260e5`) |
| committed `forestmodel.xml` sha256 vs `run/dataset.json` | identical |
| `seed.csv` vs `run/schedule.csv` | byte-identical |
| all five lane stderr files | 0 bytes |

## 13. Two standing caveats

### 13.1 The profile is a labelled placeholder, not a base case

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

Every target row in `targets.yaml` carries the note "RSYC-allocated node harvest held flat; NOT a
published base case and NOT an AAC". **A 20/20 verdict against this profile says the lane works; it
says nothing about the node's sustainable harvest.**

### 13.2 The land base overstates harvestable land

The land base is treed-minus-CPCAD-minus-MF-exclusions. It still keeps, on the managed side,
everything that is treed, outside a protected area and outside an MF exclusion class — including
private land the 250 m MF layer does not stamp as class 50, non-tenured land and operationally
unreachable land. The build records this itself:

> `overstates_harvestable_land`: "yes: private land, non-tenured land and operationally
> unreachable land are all still inside the managed side; on this tile the managed side carries no
> tenured Crown timber disposition at all (MF classes 11 and 12 are absent), so the managed area is
> MF class 13 'no current Crown timber dispositions' plus the pixels the 250 m MF layer stamps as
> water"
> `is_legal_harvest_landbase`: `false`

The managed share (14.59 %) is therefore an **upper bound** on the harvestable share of this
tile's treed area, not an estimate of it — and on this tile it is an upper bound on land that
carries **no current Crown timber dispositions** (§5).

## 14. What is committed here, and what is not

Committed in `notes/reports/ws4-tile-i17-mb-s31-mf/`:

| file | bytes | role |
| --- | ---: | --- |
| `REPORT.md` | — | this evidence record |
| `forestmodel.xml` | 92,045 | the recipe `ws4 build` compiled |
| `build_mf_mask.py` | 12,672 | MF class sampling onto the 30 m pixels, the CRS-trap guard, the pyproj/GDAL cross-check |
| `build_fragments_and_recipe.py` | 21,824 | the fragments table (MF exclusions applied, class 13 flagged) and recipe emission |
| `build_cpcad_mask.py` | 10,175 | CPCAD rasterisation + the `shapely.contains_xy` verification |
| `reconstruct_pixels.py` | 17,007 | window reconstruction + proof against the stored parquet |
| `build_profile.py` | 4,574 | the placeholder profile and `targets.yaml` |
| `build_profile_schedule.py` | 15,864 | the rewritten seed driver — the step that was missing from disk in `94be037` |
| `verdict.py` | 11,156 | the verdict computed from the artifacts the lane wrote |
| `run_lane.sh` | 832 | the five-step lane driver that captured every exit code |
| `verify_seed_model.py` | 3,563 | the seed-model-vs-simulator replay used in §12.1 |
| `mf_mask_report.json` | 3,534 | the per-class MF area table of §4, in machine-readable form |

**Not** committed — these are heavy and belong in the `data` submodule:

- `fragments_proxy.parquet` (3,031,747 bytes), `pixel_geometry.parquet` (5,151,392 bytes),
  `cpcad_mask.parquet` (3,201,810 bytes), `mf_mask.parquet` (3,200,079 bytes)
- the compiled dataset `compiled/` (9,765,998 bytes, 13 files)
- the seed schedule `seed.csv` (14,814 bytes) and the run directory `run/` (14,801,990 bytes)
- the per-step stdout/stderr/exit capture files (their content is quoted in §7 and §9)
