# P10 — first tile run on the national forest envelope (`E6|BC|S22`)

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — first ws4 instance driven by the **national** land-base logic |
| Branch | `feature/p10-national-estate-supply-grade` |
| Tile | `E6\|BC\|S22` — tile `E6`, British Columbia, node row 2 / col 2 (`reconstruct_report.json:4-6`) |
| TSA | **13 — Kootenay Lake** (`derivation_envelope_tsa13_share.json:3-4`) |
| Land base | **national forest envelope** + a TSA 13 jurisdiction-supplied harvestable share (`derivation_envelope_tsa13_share.json:6`) |
| Lane run | `20261214T205350Z`, ws4 **0.2.0** (`verdict_envelope_tsa13_share.json:4,50`) |
| Status | **working** — build / validate / seed / simulate / report all exit 0 (`lane_run.log:1-6`) |
| Evidence label | `model_estimate`; a screening proxy, **not** a supply figure and **not** policy grade |

> **Citation convention.** `file:line` without a prefix is relative to **this directory**
> (`notes/reports/ws4-tile-e6-bc-s22-envelope/`). Absolute paths are scratch or shared-storage
> locations and are **not** committed here.

This is the first tile in the corpus whose managed/unmanaged split comes from the **national forest
envelope** rather than from a BC-only layer. Everything below is software evidence. §10 states what
it does and does not prove; §3 states what the envelope is **not**.

---

## HEADLINE

| | |
| --- | --- |
| **Derived target** | **129,183.61330983612 m³/yr** (`derivation_envelope_tsa13_share.json:54`) |
| **What it is called** | *TSA 13 (Kootenay Lake) published AAC allocated to the tile by its share of the national forest envelope; the harvestable share is a jurisdiction-supplied input and cancels in the allocation; NOT an AAC and NOT a published base case* (`derivation_envelope_tsa13_share.json:10`) |
| `is_published_base_case` | **false** (`derivation_envelope_tsa13_share.json:8`) |
| `is_aac` | **false** (`derivation_envelope_tsa13_share.json:9`) |
| Tile envelope | 104,024.40484130858 ha (`envelope_landbase_report.json:60`) |
| Harvestable share (jurisdiction-supplied) | 0.3804626084798882 (`derivation_envelope_tsa13_share.json:14`) |
| Envelope × share | 39,577.39641149218 ha (`derivation_envelope_tsa13_share.json:27`) |
| **Validation against the published land base** | **+0.694 %** vs FAIB-THLB managed contributing 39,304.627045 ha (`derivation_envelope_tsa13_share.json:62,66`) |
| **Model's own managed contributing area** | **39,336.0025246925 ha — +0.080 %** vs FAIB (`fragments_report.json:49`; `derivation_envelope_tsa13_share.json:30`) |
| Lane | all five steps exit 0, `all_steps_ok: true` (`lane_run.log:1-5`; `lane_results.md:11`) |
| Periods met | **20/20** by simulator and **20/20** by report status, `[]` short (`verdict_envelope_tsa13_share.json:255-260`) |

---

## 1. The tile

| measure | value | citation |
| --- | ---: | --- |
| node | `E6\|BC\|S22` | `envelope_landbase_report.json:2` |
| tile source | `data/derived/ws4/tiled-30m/E6-BC-S22/dataset` | `reconstruct_report.json:7` |
| raster CRS | NAD83 Canada Lambert, `latitude_of_origin = 0` — **not** EPSG:3978 | `envelope_landbase_report.json:29` |
| window | `col_off 26019`, `row_off 85092`, `1668 × 1553` | `envelope_landbase_report.json:32-37` |
| window pixels | 2,590,404 | `envelope_landbase_report.json:39` |
| pixels inside the subcell polygon | 2,102,119 (committed: 2,102,119) | `envelope_landbase_report.json:40-41` |
| treed pixels / ha | 1,722,832 / 155,258.02729038085 | `envelope_landbase_report.json:48-49` |
| tile forest pixels / ha | 1,713,225 / 154,392.61682153319 | `envelope_landbase_report.json:51,53` |
| committed forest fragments | 1,713,225 | `envelope_landbase_report.json:52`; `fragments_report.json:37` |
| blocks | 729,635 | `reconstruct_report.json:26` |
| analysis unit id | 6 — build-local identifier, **not** a published unit and **not** a TSA | `fragments_report.json:41-42` |
| equal-area CRS | **EPSG:6931**, checked against ESRI:102001 | `envelope_landbase_report.json:26-27` |
| area method | per-pixel four-corner shoelace in an equal-area CRS; never the native 0.09 ha/pixel and never the conformal 250,000 ha rectangle | `envelope_landbase_report.json:129` |

The window was reconstructed from the node geometry, not copied from a manifest, and proved against
the stored parquet: `age_matches_parquet`, `fragment_id_is_row_major`, `track_id_matches_parquet`,
`block_id_matches_parquet` and `area_matches_parquet` are all `true`
(`reconstruct_report.json:28-34`).

## 2. The envelope land base

```
national forest envelope = SCANFI treed pixel (landcover 5/6/7) inside the tile's committed subcell polygon
                            minus CPCAD protected and conserved areas
                            minus Map of Forest Management classes 20/31/32/33/40/50
```

(`envelope_landbase_report.json:5`)

| measure | value | citation |
| --- | ---: | --- |
| `is_thlb` | **false** | `envelope_landbase_report.json:6` |
| `is_harvestable_area` | **false** | `envelope_landbase_report.json:7` |
| excluded pixels / ha | 568,327 / 51,233.62244907227 | `envelope_landbase_report.json:57-58` |
| envelope pixels | 1,154,505 | `envelope_landbase_report.json:59` |
| **envelope ha** | **104,024.40484130858** | `envelope_landbase_report.json:60` |
| envelope ÷ treed | 0.6700098323853526 | `envelope_landbase_report.json:62` |
| envelope on the fragment universe (pixels / ha) | 1,147,461 / 103,389.93017436523 | `envelope_landbase_report.json:64-65` |
| envelope outside the fragment universe | 634.4746669433516 ha | `envelope_landbase_report.json:67` |
| exclusion partition closes | `true` | `envelope_landbase_report.json:75` |

MF class 13 is a **flag, not a gate**; MF classes 11 and 12 are **diagnostics, not exclusions**; MF
value 0 is background, neither nodata nor an exclusion (`envelope_landbase_report.json:9-11`). CPCAD
is rasterized `all_touched=False`, pixel centre in polygon (`:12`); MF is sampled nearest-cell with no
interpolation (`:13`).

The ws4 instance's universe is the committed forest fragments, so the model's **managed side** is the
envelope intersected with that universe, while the tile envelope itself is measured over every treed
pixel (`envelope_landbase_report.json:68`). That distinction is what makes §5's numerator and §7's
managed contributing area differ by 241.39 ha (`derivation_envelope_tsa13_share.json:32`).

**The envelope is not a THLB and is not harvestable area.** The harvestable figure used downstream is
envelope × a jurisdiction-supplied share, and nothing else
(`envelope_landbase_report.json:8`; `fragments_report.json:6`).

## 3. The harvestable share and its provenance

The share is an **input supplied by the jurisdiction**. It is never derived from the envelope.

| field | value | citation |
| --- | --- | --- |
| `is_jurisdiction_supplied_input` | **true** | `derivation_envelope_tsa13_share.json:12` |
| `is_derived_from_the_envelope` | **false** | `derivation_envelope_tsa13_share.json:13` |
| formula | published THLB / TSA envelope | `derivation_envelope_tsa13_share.json:15` |
| numerator — BC published THLB, TSA 13 | 168,501.0 ha | `derivation_envelope_tsa13_share.json:16` |
| numerator citation | `/srv/shared-data/gep/ws4/fresh-tsa-portal/data/tsr_reference/tsa-13/13ts_ra_2024.txt:438` | `derivation_envelope_tsa13_share.json:17` |
| denominator — national envelope over TSA 13 | 442,884.5206976685 ha | `derivation_envelope_tsa13_share.json:18` |
| denominator citation | `/tmp/opencode/tsa13_bias/measurement.json:939` | `derivation_envelope_tsa13_share.json:19` |
| **share** | **0.3804626084798882** | `derivation_envelope_tsa13_share.json:14` |

Both figures are read from their sources and each citation is verified against the bytes on disk, so a
silent edit to either source fails the lane instead of quietly re-basing the land base
(`harvestable_share.py:15-17`, `:66-94`, `:107-138`). The quotient is formed in one place only
(`harvestable_share.py:147`), and the module refuses a share outside (0, 1]
(`harvestable_share.py:148-152`).

**The exact quotient was used, not a rounded one.** 168,501 / 442,884.5206976685 rounds to
**0.380463** at six decimals, not the 0.380464 carried in the task brief. The exact quotient is what
the artifact holds (`derivation_envelope_tsa13_share.json:14`), so that the cancellation in §5 is
exact rather than approximate.

**The uniform-share assumption is stated in three places**, so it cannot be lost downstream:

1. in the artifact — `derivation_envelope_tsa13_share.json:20`;
2. in `fragments_report.json:32`, `uniformity_caveat`;
3. in the `LANDBASE_SOURCE` string written on **all 1,713,225 fragment rows**
   (`build_envelope_fragments_and_recipe.py:67-82,137`; `fragments_report.json:37,78`).

## 4. The target, and the cancellation

```
tile_target        = TSA_AAC × (tile_harvestable_ha / TSA_harvestable_ha)
tile_harvestable_ha = tile_envelope_ha × share
the share cancels
```

(`derivation_envelope_tsa13_share.json:7`)

| field | value | citation |
| --- | ---: | --- |
| TSA 13 AAC | 550,000 m³/yr | `derivation_envelope_tsa13_share.json:43` |
| effective | 2024-06-04 | `derivation_envelope_tsa13_share.json:44` |
| AAC citation | `/srv/shared-data/gep/ws4/fresh-tsa-portal/config/tsa_aac.csv:31` | `derivation_envelope_tsa13_share.json:46` |
| tile envelope | 104,024.40484130858 ha | `derivation_envelope_tsa13_share.json:24` |
| tile harvestable | 39,577.39641149218 ha | `derivation_envelope_tsa13_share.json:27` |
| denominator | 168,501.0 ha | `derivation_envelope_tsa13_share.json:36` |
| `tile_share_of_tsa_envelope` | 0.2348792969269748 | `derivation_envelope_tsa13_share.json:51` |
| `tile_share_of_tsa_harvestable` | 0.23487929692697476 | `derivation_envelope_tsa13_share.json:52` |
| `shares_are_equal` | **true** | `derivation_envelope_tsa13_share.json:53` |
| **target** | **129,183.61330983612 m³/yr** | `derivation_envelope_tsa13_share.json:54` |
| period total (10 yr) | 1,291,836.133098361 m³ | `derivation_envelope_tsa13_share.json:55` |
| profile total (200 yr) | 25,836,722.66196722 m³ | `derivation_envelope_tsa13_share.json:56` |
| periods | 20 | `derivation_envelope_tsa13_share.json:57` |

**The share cancels in the allocation.** The two forms of the allocation — the harvestable form the
target is computed from, and the envelope form with the share divided straight back out — are
computed independently, and the script **refuses to write** if they disagree by more than 1e-6
(`derive_envelope_target.py:100-106`). The two share quotients above agree to one ULP; the check that
binds the lane is on the target itself.

The script also refuses to proceed if the land-base report ever claims the envelope is a THLB or a
harvestable area (`derive_envelope_target.py:86-88`).

**The AAC carries a partition the tile target does not reproduce.** No more than 25,300 m³ of the
550,000 m³ may be harvested from the old portion of the THLB
(`/srv/shared-data/gep/ws4/fresh-tsa-portal/data/tsr_reference/tsa-13/13ts_ra_2024.txt:1574-1588`,
recorded at `derivation_envelope_tsa13_share.json:75`). The tile target is an unpartitioned share.

## 5. The validation

| measure | value | citation |
| --- | ---: | --- |
| envelope × share | 39,577.39641149218 ha | `derivation_envelope_tsa13_share.json:27` |
| FAIB-THLB managed contributing area | 39,304.627045 ha | `derivation_envelope_tsa13_share.json:62` |
| difference | 272.7693664921753 ha | `derivation_envelope_tsa13_share.json:65` |
| **difference, relative** | **+0.694 %** (0.006939879271208538) | `derivation_envelope_tsa13_share.json:66` |
| **model's own managed contributing area** | **39,336.0025246925 ha** | `fragments_report.json:49` |
| **model vs FAIB** | **+0.080 %** | `derivation_envelope_tsa13_share.json:30` |
| native-convention envelope × share | 39,532.1385422766 ha | `derivation_envelope_tsa13_share.json:68` |

The two figures also differ by the area convention: the envelope figure is an equal-area per-pixel
shoelace and the FAIB figure is native 0.09 ha/pixel × `thlb_fact`, so the native-convention envelope
× share is reported alongside (`derivation_envelope_tsa13_share.json:67-68`).

## 6. The lane — all five exit codes

| step | exit code | citation |
| --- | --- | --- |
| build | `EXIT=0` | `lane_run.log:1` |
| validate | `EXIT=0` | `lane_run.log:2` |
| seed | `EXIT=0` | `lane_run.log:3` |
| simulate | `EXIT=0` | `lane_run.log:4` |
| report | `EXIT=0` | `lane_run.log:5` |
| — | `LANE OK: all five steps succeeded` | `lane_run.log:6` |

`all_steps_ok: true` and every step status `ok`
(`verdict_envelope_tsa13_share.json:16-22`; `lane_results.md:11`). Tooling: ws4 **0.2.0**
(`verdict_envelope_tsa13_share.json:50`).

The build compiled **12 tracks**, of which **8 are `IFM(managed)`**; `treatments.parquet` has **8
rows** and `products.parquet` has **16 rows**
(`/tmp/opencode/tsa13-tile-envelope/lanes/envelope_tsa13_share/20261214T205350Z/compiled/`, scratch,
not committed). The committed corroboration is the eight tracks that offer the treatment —
`[4, 5, 6, 8, 9, 10, 11, 12]` — with no track lacking a harvest mapping
(`verdict_envelope_tsa13_share.json:82-91`).

## 7. The verdict

| measure | value | citation |
| --- | ---: | --- |
| seed `feasible` | **true** | `verdict_envelope_tsa13_share.json:65` |
| feasibility rule | every period ≥ 99 % of its target and managed standing stock never below 70 % of initial | `verdict_envelope_tsa13_share.json:66` |
| `profile_total_m3` | 25,836,722.661967 | `verdict_envelope_tsa13_share.json:67` |
| `scheduled_total_m3` | 25,838,042.904863 | `verdict_envelope_tsa13_share.json:68` |
| `scheduled_blocks` | 39,486 | `verdict_envelope_tsa13_share.json:69` |
| schedule rows | 162,543 | `verdict_envelope_tsa13_share.json:70` |
| **realized harvest (simulator)** | **25,838,042.904863 m³** | `verdict_envelope_tsa13_share.json:127` |
| periods met by simulator | **20 / 20** | `verdict_envelope_tsa13_share.json:255` |
| periods met by report status | **20 / 20**, statuses `{"met": 20}` | `verdict_envelope_tsa13_share.json:256-259` |
| periods short | `[]` | `verdict_envelope_tsa13_share.json:260` |
| max shortfall | 0.0 m³ (no period fell short) | `verdict_envelope_tsa13_share.json:239` |
| **max overshoot** | **388.424101 m³, period 1** | `verdict_envelope_tsa13_share.json:241-242` |
| initial managed standing | 12,381,105.920483 m³ | `verdict_envelope_tsa13_share.json:264` |
| minimum managed standing | 9,268,521.004161 m³ | `verdict_envelope_tsa13_share.json:265` |
| inventory floor | 8,666,774.144338 m³ | `verdict_envelope_tsa13_share.json:266` |
| margin above floor | 601,746.859823 m³ = **6.943147 %** of the floor | `verdict_envelope_tsa13_share.json:267-268` |
| `standing_floor_ok` | **true** | `verdict_envelope_tsa13_share.json:269` |
| seed vs simulator | 4.724133759737015e-07 m³ against a 1e-3 tolerance, within | `verdict_envelope_tsa13_share.json:248-250` |
| non-finite values | none | `verdict_envelope_tsa13_share.json:273-274` |
| permitted all-null column | `report_targets.csv:maximum` only | `verdict_envelope_tsa13_share.json:278-285` |

The floor is checked **after** the horizon, not optimized against
(`verdict_envelope_tsa13_share.json:270`). Shortfall is signed — a negative value means the period
exceeded its minimum — and extrema are taken over the subsets that actually fell short or overshot
(`verdict_envelope_tsa13_share.json:245`). The per-period table is in `lane_results.md:26-47`.

## 8. The same tile on two land bases

| | FAIB THLB | envelope + share |
|---|---:|---:|
| managed contributing ha | 39,304.627045 | 39,336.002525 |
| managed footprint ha | 45,512.55 | 103,389.930174 |
| managed fragments | 505,695 | 1,147,461 |
| target m³/yr | 140,559.871005 | 129,183.613310 |
| scheduled blocks | 13,527 | 39,486 |
| periods met | 20/20 | 20/20 |
| initial standing m³ | 11,148,622.763967 | 12,381,105.920483 |
| standing minimum m³ | 9,054,415.722031 | 9,268,521.004161 |

Envelope column: `derivation_envelope_tsa13_share.json:30`, `fragments_report.json:46,48-49`,
`verdict_envelope_tsa13_share.json:8,69,255-256,264-265`. FAIB column (scratch, not committed):
`/tmp/opencode/tsa13-tile-bc/fragments_report.json:51,53-54`,
`/tmp/opencode/tsa13-tile-bc/verdict.stdout.json:8,69,255-256,264-265`.

**Agrees:** managed contributing area (0.08 %), periods met, and the shape of the result.

**Does not agree:**

- the managed **footprint** is **2.27×** for the same contributing area;
- the **target** is **8.1 % lower**;
- standing volume per contributing hectare is **314.76** against **283.65**;
- **2.9× more blocks** are scheduled.

**Cause.** The envelope discounts every pixel by the same 38 % while FAIB's fractional `thlb_fact`
concentrates harvestability in a smaller footprint. The two land bases therefore reach nearly the
same *contributing* area by opposite routes: the envelope spreads a uniform share thin over a large
footprint, FAIB concentrates a variable factor over a small one. **That is the uniformity weakness,
visible in the numbers.** It is the same weakness stated in the artifact
(`derivation_envelope_tsa13_share.json:20`), in `fragments_report.json:32`, and in the
`LANDBASE_SOURCE` string on every fragment row (`build_envelope_fragments_and_recipe.py:79-81`).

## 9. The reproducibility limitation

**The committed national artifact is not bit-reproducible across processes.**

| | value | citation |
| --- | ---: | --- |
| committed national envelope | 104,024.40485185548 ha | `national_reproduce_probe.stdout.txt:10` |
| re-run in this process | 104,024.40484130858 ha | `national_reproduce_probe.stdout.txt:10`; `envelope_landbase_report.json:60` |
| difference | 1.0546893463470042e-05 ha | `national_reproduce_probe.stdout.txt:10`; `envelope_landbase_report.json:151` |
| keys that differ | 26 of 52 | `national_reproduce_probe.stdout.txt:5` |
| tolerance applied | 1e-4 ha | `envelope_landbase_report.json:163` |
| pixel counts | identical | `envelope_landbase_report.json:164` |

**Cause.** The per-pixel four-corner shoelace is evaluated on coordinates of order 1e7 m, so its
granularity is ~1.5e-3 m² per pixel and a one-ULP difference in a single corner moves a pixel's area
by ~1e-2 m² (`build_envelope_landbase.py:72-75`, `:391-394`). The tolerance is the national run's
own: one 30 m pixel is 0.09 ha, so 1e-4 ha **cannot hide a misclassified pixel** while still absorbing
that noise (`build_envelope_landbase.py:75-78`).

**The artifact is reproducible to a tolerance, not to the bit.** That is a property of the
computation, not a defect in the run, and it is recorded rather than hidden
(`envelope_landbase_report.json:164`). Every pixel count is exact; only the areas float.

## 10. What this does and does not prove

**It proves the national logic can drive a ws4 instance.** The national forest envelope — SCANFI
treed, minus CPCAD, minus the Map of Forest Management exclusion classes — was measured for this
tile, turned into a fragments table and a `forestmodel.xml` recipe, given a jurisdiction-supplied
harvestable share, allocated a target from a published AAC, and taken through build, validate, seed,
simulate and report with every period met.

**It does not prove the envelope is a harvestable land base.** The envelope is not a THLB and is not
harvestable area (`envelope_landbase_report.json:6-8`; `fragments_report.json:5-6`), and it is not
labelled as one anywhere in this artifact.

**It gives no supply number.** The target is an **allocation of a published AAC**, not a supply
estimate (`derivation_envelope_tsa13_share.json:8-10,71`). Nothing here estimates how much timber the
tile can or does supply.

**It does not transfer.** The harvestable share came from BC's published THLB
(`derivation_envelope_tsa13_share.json:16-17`), which is **exactly the input that does not exist for
the other twelve jurisdictions** (`derivation_envelope_tsa13_share.json:74`;
`harvestable_share.py:19-21`). This run is therefore the jurisdiction-supplied-share case, and it is
the only case for which a share is currently available.

## 11. What is committed here, and what is not

**Committed** (22 files, 0.33 MB against a 5 MB ceiling):
`REPORT.md`, the `forestmodel.xml` recipe, the scripts that produced the run, the small JSON reports
(`envelope_landbase_report.json`, `derivation_envelope_tsa13_share.json`, `fragments_report.json`,
`reconstruct_report.json`, `verdict_envelope_tsa13_share.json`), `lane_results.md`, and two small text
evidence files — `lane_run.log` (the five exit codes) and `national_reproduce_probe.stdout.txt` (the
reproducibility measurement).

**Not committed**: fragments parquet, pixel geometry, masks, the compiled dataset, seed schedules,
run directories and simulator outputs. None of `data/derived/ws4/tiled-30m/` or
`/srv/shared-data/gep/ws4/` was modified.

---

## 12. CORRECTION — the share's *value* cancels; its *uniformity* does not

Added 2026-12-14. This section corrects two statements above and **changes no number in this
report**. The measurement is committed at
`notes/reports/ws4-uniform-share-bound/` — `REPORT.md`, `bound.py`, `bound.json`,
`partitions.py`, `partitions.json`. Citations in this section are to that directory.

### 12.1 What was incomplete

The HEADLINE row (`:29`) says the harvestable share "cancels in the allocation", and §4 says
"**The share cancels in the allocation**" (`:160-164`). Both are true of the share's **value** and
incomplete as written, because they are silent on the share's **uniformity**.

The cancellation holds only because the **same** share appears in the numerator and the denominator:
`tile_harvestable_ha = tile_envelope_ha × share` and `TSA_harvestable_ha = TSA_envelope_ha × share`
divide straight back out. Replace the uniform share with each tile's own true local share and the
cancellation breaks, because numerator and denominator no longer carry the same factor — the
allocation becomes `AAC × tile_THLB / TSA_THLB` instead of `AAC × tile_envelope / TSA_envelope`
(`notes/reports/ws4-uniform-share-bound/bound.py:183-190`).

### 12.2 The per-tile share varies 8.06× across the TSA

Measured as FAIB THLB ÷ envelope per tile, EPSG:3005, clipped to TSA 13
(`notes/reports/ws4-uniform-share-bound/bound.json:364-377`):

| population | count | min | max | max/min | mean | std | CV |
|---|---:|---:|---:|---:|---:|---:|---:|
| tiles with THLB > 0 | 12 | 0.099575 | 0.802922 | **8.0635** | 0.42079 | 0.25337 | 0.60214 |
| all tiles with envelope | 13 | 0.0000 | 0.8029 | — | 0.38842 | 0.26920 | 0.69306 |

The uniform share 0.3804626084798882 is a **TSA average**. It is the area-weighted share to +0.0512 %
(`notes/reports/ws4-uniform-share-bound/bound.json:25,384,29`) and it is wrong by a factor of **8.06**
between the least and the most harvestable tile. Per tile it errs from **−15,300.9 ha to +9,219.5 ha**,
i.e. **−52.6 % to +282.1 %** of true contributing area, and it **invents +1,143.1 ha** in
`F6|BC|S33`, whose true harvestable area is zero
(`notes/reports/ws4-uniform-share-bound/bound.json:158,238,111,303,318,327`). Gross misallocation is
**50,063.65 ha = 29.73 %** of the true THLB
(`notes/reports/ws4-uniform-share-bound/bound.json:31,27`).

### 12.3 29.7 % of the AAC is allocated to the wrong tile

The sum of absolute per-tile allocation errors is **163,411.5 m³/yr**, **29.7 %** of the 550,000 m³/yr
TSA 13 AAC (`notes/reports/ws4-uniform-share-bound/bound.json:30,68`). The total is unchanged —
550,000.0 m³/yr uniform against 549,718.4 m³/yr true, the 0.05 % shortfall being the 86.26 ha
rasterised-THLB coverage gap (`notes/reports/ws4-uniform-share-bound/bound.json:33,32,29`). What
changes is **which tile** receives the volume.

### 12.4 The 8.1 % gap in §8 is the share ratio

§8 reports the target as 8.1 % lower on the envelope than on FAIB (`:265`) without identifying the
cause. It is the tile's share ratio: true share 0.414279 against uniform 0.380463 = **1.0889**, whose
reciprocal is 0.918373, i.e. −8.1627 %
(`notes/reports/ws4-uniform-share-bound/bound.json:154,384,144,143`). §8's qualitative reading —
that the envelope "spreads a uniform share thin over a large footprint" (`:269-275`) — is correct and
is now quantified.

### 12.5 Scope of the correction

**Nothing above is retracted.** The target 129,183.61330983612 m³/yr (`:155`), the +0.694 % and
+0.080 % validations (`:181,183`), the lane result (`:194-199`) and every figure in §1–§11 stand as
committed at `0cf4317`. The cancellation in §4 remains true **of the share's value** — the proof is
that re-deriving the target with the share corrupted to ×0.5, ×0.75, ×1.25 and ×2.0 leaves it at
129,183.61330983613 m³/yr across a 4× range
(`notes/reports/ws4-uniform-share-bound/bound.json:77-100`).

What is added is the bound: **the uniform share is fit at TSA aggregate and unfit as a per-tile
statement**, carrying **−53 % / +282 %** per-tile uncertainty and **29.7 %** aggregate misallocation.
Any per-tile harvestable-area or per-tile allocated-volume figure from an envelope run is a TSA
average applied locally and must not be labelled a local harvestable area. See
`notes/reports/ws4-uniform-share-bound/REPORT.md` §10.
