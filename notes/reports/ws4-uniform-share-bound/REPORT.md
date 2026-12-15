# P10 — the uniform harvestable share, bounded per tile

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — bound the error the uniform TSA 13 harvestable share introduces per tile |
| Branch | `feature/p10-national-estate-supply-grade` |
| TSA | **13 — Kootenay Lake** |
| Tiles | the 14 RSYC tiles intersecting TSA 13 |
| Land base | national forest envelope + the TSA 13 jurisdiction-supplied harvestable share |
| Reference run | `notes/reports/ws4-tile-e6-bc-s22-envelope/`, committed `0cf4317` |
| Status | **working** — both scripts re-run to byte-identical JSON (§11) |
| Evidence label | `model_estimate`; a screening proxy, **not** a supply figure and **not** policy grade |

> **Citation convention.** `file:line` without a prefix is relative to **this directory**
> (`notes/reports/ws4-uniform-share-bound/`). Paths that name another directory or an absolute
> scratch/shared-storage location are written out in full.

---

## HEADLINE

| | |
| --- | --- |
| **The share's value cancels in the target. Its uniformity does not.** | The cancellation holds only because the *same* share appears in numerator and denominator |
| Uniform share | 0.3804626084798882 (`bound.json:384`) |
| True per-tile share, 12 tiles with THLB | min 0.099575, max 0.802922, **max/min 8.0635** (`bound.json:371,367,368`) |
| Per-tile error from the uniform share | **−15,300.9 ha to +9,219.5 ha**, i.e. **−52.6 % to +282.1 %** of true contributing area (`bound.json:158,238,111,303`) |
| Area **invented** | **+1,143.1 ha** in `F6\|BC\|S33`, whose true harvestable area is zero (`bound.json:318,327`) |
| Net error | **+86.26 ha = +0.0512 %** (`bound.json:29`) |
| Gross misallocation | **50,063.65 ha = 29.73 %** of the true THLB (`bound.json:31,27`) |
| **Allocation consequence** | **163,411.5 m³/yr — 29.7 % of the 550,000 m³/yr AAC — is allocated to the wrong tile** (`bound.json:30,68`) |
| Total, uniform vs true | 550,000.0 vs 549,718.4 m³/yr; the 0.05 % shortfall is the 86.26 ha rasterised-THLB coverage gap (`bound.json:33,32,29`) |
| Cancellation proof | share corrupted ×0.5 / ×0.75 / ×1.25 / ×2.0 → target **does not move** across a 4× range (`bound.json:79,85,91,97`) |

---

## 1. The finding

**The share's value cancels in the target. Its uniformity does not.**

The allocation the tile run performs is

```
tile_target        = TSA_AAC × (tile_harvestable_ha / TSA_harvestable_ha)
tile_harvestable_ha = tile_envelope_ha × share
TSA_harvestable_ha  = TSA_envelope_ha  × share
```

so, when the *same* share is used in both places, it divides straight back out and the target reduces
to `AAC × tile_envelope / TSA_envelope`. That is the cancellation the reference run records
(`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:136-142,160-164`).

The cancellation is a property of the share being **the same in both places**, not of its **value**.
Replace the uniform share with each tile's own true local share and the cancellation breaks, because
the numerator and the denominator no longer carry the same factor: the allocation becomes
`AAC × tile_THLB / TSA_THLB` instead of `AAC × tile_envelope / TSA_envelope`. The two differ by
exactly the tile's share ratio.

Everything below measures that ratio, tile by tile, over the 14 Kootenay Lake tiles.

## 2. What the uniform share is, and where it comes from

| field | value | citation |
| --- | --- | --- |
| formula | published THLB / TSA envelope | `bound.py:6-8` |
| numerator — BC published THLB, TSA 13 | 168,501.0 ha | `bound.json:381` |
| denominator — national envelope over TSA 13 | 442,884.5206976685 ha | `bound.json:383` |
| **uniform share** | **0.3804626084798882** | `bound.json:384` |
| rounded to 6 dp | 0.380463 | `bound.json:382` |
| provenance | `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh@0cf4317:notes/reports/ws4-tile-e6-bc-s22-envelope/derivation_envelope_tsa13_share.json:14 (share), :16 (THLB), :18 (envelope)` | `bound.json:380` |

The share is a **jurisdiction-supplied input**, never derived from the envelope, and it is the only
share that exists for thirteen of fourteen jurisdictions
(`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:103,316-320`).

**The envelope is not a THLB and is not harvestable area.** Every "harvestable" figure in this
report is envelope × a share, or a measured FAIB THLB area, and is labelled as such
(`bound.py:14-15`).

## 3. The true per-tile share

True share = **FAIB THLB ÷ envelope**, measured per tile in **EPSG:3005** (BC Albers, equal-area) and
**clipped to the TSA** (`bound.py:147-173`, `:195-214`).

| tile | envelope ha | FAIB THLB ha | true share |
|---|---:|---:|---:|
| `E6\|BC\|S13` | 1,943.1 | 1,560.2 | 0.8029 |
| `E6\|BC\|S21` | 8,459.2 | 5,605.0 | 0.6626 |
| `E6\|BC\|S22` | 104,020.8 | 43,093.6 | 0.4143 |
| `E6\|BC\|S23` | 40,111.9 | 30,562.0 | 0.7619 |
| `E6\|BC\|S31` | 46,676.0 | 20,714.7 | 0.4438 |
| `E6\|BC\|S32` | 54,404.0 | 20,376.2 | 0.3745 |
| `E6\|BC\|S33` | 22.2 | 14.8 | 0.6686 |
| `F6\|BC\|S11` | 4,722.0 | 477.9 | 0.1012 |
| `F6\|BC\|S12` | 71,427.7 | 17,956.0 | 0.2514 |
| `F6\|BC\|S13` | 0.0 | 0.0 | undefined (0/0) |
| `F6\|BC\|S22` | 71,799.6 | 23,557.2 | 0.3281 |
| `F6\|BC\|S23` | 21,573.8 | 3,031.3 | 0.1405 |
| `F6\|BC\|S32` | 14,719.6 | 1,465.7 | 0.0996 |
| `F6\|BC\|S33` | 3,004.5 | 0.0 | 0.0000 |

Rows are `bound.json:107-332`; the tile order is fixed by `bound.py:57-72`. `F6|BC|S13` carries no
envelope inside the TSA, so its share is 0/0 and undefined (`bound.json:253,263,266`).

| total | value | citation |
| --- | ---: | --- |
| treed | 892,109.21 ha | `bound.json:35` |
| envelope | 442,884.52 ha | `bound.json:26` |
| THLB | 168,414.74 ha | `bound.json:34` |
| **area-weighted share** | **0.380268** | `bound.json:25` |

The area-weighted share 0.380268 is the uniform share 0.380463 less the 86.26 ha rasterised-THLB
coverage gap; the two agree to 1.9e-4 (`bound.json:25,384,29`).

## 4. The spread

| population | count | min | max | max/min | mean | std | CV |
|---|---:|---:|---:|---:|---:|---:|---:|
| **tiles with THLB > 0** | 12 | 0.099575 | 0.802922 | **8.0635** | 0.42079 | 0.25337 | 0.60214 |
| all tiles with envelope | 13 | 0.0000 | 0.8029 | — | 0.38842 | 0.26920 | 0.69306 |

Row 1 is `bound.json:364-377`; row 2 is `bound.json:350-362`. Extrema sit on `F6|BC|S32`
(0.099575, `bound.json:314`) and `E6|BC|S13` (0.802922, `bound.json:122`). `F6|BC|S13` has no
envelope and `F6|BC|S33` has no THLB, so they are excluded from row 1
(`bound.json:374-377`); `F6|BC|S13` alone is excluded from row 2 (`bound.json:360-362`).

**The uniform share is a TSA average. Across the tiles that actually carry harvestable land it is
wrong by a factor of 8.06 from the least to the most harvestable tile.**

## 5. The per-tile error

Error = uniform-share prediction − true FAIB THLB area. The allocation columns are the same
comparison in volume: `target_uniform` is `AAC × tile_envelope / TSA_envelope`, `target_true` is
`AAC × tile_THLB / published_THLB` (`bound.py:210-211`).

| tile | envelope ha | true THLB ha | uniform prediction ha | error ha | error % of true | target uniform m³/yr | target true m³/yr | target error m³/yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `E6\|BC\|S13` | 1,943.1 | 1,560.2 | 739.3 | −820.9 | −52.6 % | 2,413.1 | 5,092.5 | −2,679.4 |
| `E6\|BC\|S21` | 8,459.2 | 5,605.0 | 3,218.4 | −2,386.6 | −42.6 % | 10,505.1 | 18,295.2 | −7,790.1 |
| `E6\|BC\|S22` | 104,020.8 | 43,093.6 | 39,576.0 | −3,517.6 | −8.2 % | 129,179.1 | 140,660.9 | −11,481.7 |
| `E6\|BC\|S23` | 40,111.9 | 30,562.0 | 15,261.1 | **−15,300.9** | −50.1 % | 49,813.3 | 99,756.8 | −49,943.4 |
| `E6\|BC\|S31` | 46,676.0 | 20,714.7 | 17,758.5 | −2,956.3 | −14.3 % | 57,965.1 | 67,614.5 | −9,649.4 |
| `E6\|BC\|S32` | 54,404.0 | 20,376.2 | 20,698.7 | +322.5 | +1.6 % | 67,562.1 | 66,509.4 | +1,052.7 |
| `E6\|BC\|S33` | 22.2 | 14.8 | 8.4 | −6.4 | −43.1 % | 27.6 | 48.5 | −20.9 |
| `F6\|BC\|S11` | 4,722.0 | 477.9 | 1,796.5 | +1,318.7 | +276.0 % | 5,864.0 | 1,559.8 | +4,304.3 |
| `F6\|BC\|S12` | 71,427.7 | 17,956.0 | 27,175.6 | **+9,219.5** | +51.3 % | 88,703.1 | 58,609.8 | +30,093.3 |
| `F6\|BC\|S13` | 0.0 | 0.0 | 0.0 | 0.0 | — | 0.0 | 0.0 | 0.0 |
| `F6\|BC\|S22` | 71,799.6 | 23,557.2 | 27,317.1 | +3,759.9 | +16.0 % | 89,165.0 | 76,892.4 | +12,272.5 |
| `F6\|BC\|S23` | 21,573.8 | 3,031.3 | 8,208.0 | +5,176.7 | +170.8 % | 26,791.6 | 9,894.5 | +16,897.1 |
| `F6\|BC\|S32` | 14,719.6 | 1,465.7 | 5,600.3 | +4,134.6 | **+282.1 %** | 18,279.7 | 4,784.2 | +13,495.5 |
| `F6\|BC\|S33` | 3,004.5 | 0.0 | 1,143.1 | **+1,143.1** | — | 3,731.2 | 0.0 | +3,731.2 |

Rows are `bound.json:107-332`.

| aggregate | value | citation |
| --- | ---: | --- |
| **net error** | **+86.26 ha = +0.0512 %** of the true THLB | `bound.json:29` |
| **gross misallocation** | **50,063.65 ha = 29.73 %** of the true THLB | `bound.json:31,27` |
| tiles off by more than 25 % | **8 of 14** | `bound.json:334,337-346` |
| — their envelope | 162,979.51 ha = **36.8 %** of the TSA envelope | `bound.json:335,336` |
| — their THLB | 60,672.99 ha = **36.0 %** of the true THLB | `bound.json:347,348` |

**`F6|BC|S33` is not an error of degree but of kind.** Its true harvestable area is zero
(`bound.json:327`) and the uniform share allocates it **1,143.1 ha** (`bound.json:318`) and
**3,731.2 m³/yr** (`bound.json:326`) — area and volume that do not exist. The "off by more than 25 %"
test cannot catch it, because the ratio is undefined; the tile is excluded from the ratio
distribution (`bound.json:319-320,47-50`) and counted only in the gross misallocation.

## 6. The cancellation proof

The reference run's target for `E6|BC|S22` is re-derived here from the committed artifact, and then
re-derived with the share **deliberately corrupted** (`bound.py:256-317`).

| share multiplier | share used | tile harvestable ha | TSA harvestable ha | **target m³/yr** |
|---|---:|---:|---:|---:|
| ×0.5 | 0.1902313042399441 | 19,788.70 | 84,250.5 | **129,183.61330983613** |
| ×0.75 | 0.28534695635991614 | 29,683.05 | 126,375.75 | **129,183.61330983613** |
| ×1.0 (committed) | 0.3804626084798882 | 39,577.39641149218 | 168,501.0 | **129,183.61330983612** |
| ×1.25 | 0.4755782605998603 | 49,471.75 | 210,626.25 | **129,183.61330983615** |
| ×2.0 | 0.7609252169597764 | 79,154.79 | 337,002.0 | **129,183.61330983613** |

Rows are `bound.json:77-100`, with the committed row at `bound.json:69,103-105`.

**The target does not move across a 4× range of the share's value.** The four perturbed targets agree
with the committed target to within 3e-11 m³/yr — one ULP. The reason is that the denominator, the
published THLB of 168,501.0 ha, **is** TSA envelope × share by construction (`bound.py:6-8`), so a
share wrong by a factor *k* moves numerator and denominator alike.

That is the whole of the cancellation, and it is exactly what breaks under a per-tile share: the
numerator carries the tile's own share while the denominator still carries the TSA-wide one, and the
two no longer cancel.

## 7. The allocation consequence

| | uniform share | true per-tile share | citation |
|---|---:|---:|---:|
| total allocated | 550,000.0 m³/yr | 549,718.4 m³/yr | `bound.json:33,32` |
| **sum of absolute per-tile allocation errors** | **163,411.5 m³/yr** | — | `bound.json:30` |
| **as a share of the AAC** | **29.7 %** | — | `bound.json:30,68` |

**163,411.5 m³/yr — 29.7 % of the 550,000 m³/yr AAC — is allocated to the wrong tile.** The total is
unchanged: the 0.05 % shortfall between the two columns is the 86.26 ha rasterised-THLB coverage gap
(`bound.json:29`), not a difference in the allocation rule.

**The 8.1 % target gap already reported for `E6|BC|S22` is exactly this effect.** The tile's true
share is 0.414279 (`bound.json:154`) against the uniform 0.380463 (`bound.json:384`), a ratio of
**1.0889**; its reciprocal is 0.918373 (`bound.json:144`), and the tile's error as a fraction of its
true area is −8.1627 % (`bound.json:143`). The reference run reports the 8.1 % gap as a
two-land-base comparison (`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:264-267`) without
identifying it as the share ratio. It is the share ratio.

## 8. No finer share can be computed nationally

| granularity | national? | splits these 14 tiles? | verdict |
|---|---|---|---|
| per RSYC tile | yes — 385 published-model tiles (`data/raw/national/rsyc/CONTENTS.md:21`), 454 built in BC (`partitions.json:3`) | it **is** the 14-tile unit | the natural unit, and the only one at which the share was measured |
| per ecoprovince | yes — 36 features (`partitions.json:234`) | **no — all 14 are 100 % Columbia Montane Cordillera** (`partitions.json:238-337`) | would change nothing |
| per ecoregion | yes — 138 features (`partitions.json:339`) | barely — 6 of 14 are a single ecoregion at 100 %, 2 more exceed 99 %, and only **4 distinct ecoregions** occur across all 14 (`partitions.json:343-487`) | cannot represent an 8.06× spread |
| per ecodistrict | yes — 672 features (`partitions.json:9`), already in the national pipeline | yes — **1 to 5 per tile** (`partitions.json:13-231`) | the finest national partition, but a **curve-composition frame**, and **no ecodistrict THLB exists** |
| per landscape unit | **no — BC only** | n/a | not a national partition, and no landscape-unit raster exists anywhere in this repository — see the caveat in §9 |

The two ecoregion tiles above 99 % are `F6|BC|S11` at 0.9912 (`partitions.json:416`) and `F6|BC|S13`
at 0.9957 (`partitions.json:435`); together with the six at 100 %, **8 of 14 tiles are effectively
single-ecoregion**, so an ecoregion partition could produce at most 4 distinct shares against a
measured 8.06× spread.

The ecodistrict partition is the only national one that genuinely splits these tiles, and it is
still unusable for this purpose: the national pipeline uses ecodistricts to **compose yield curves**
(`data/raw/national/rsyc/CONTENTS.md:56,65`), and **no ecodistrict THLB exists** at any granularity
above the tile. The only source of a share at any granularity is BC's FAIB THLB.

## 9. Caveats on the partition layers

- `RSYC_ecostrat.gpkg` layers "contain the **forested** ecozones used by RSYC"
  (`data/raw/national/rsyc/CONTENTS.md:29-31`), so they are a **partial partition**, not a wall-to-wall
  national one.
- `RSYC_tiles.gpkg` holds "the tiles with published models, **not the full 649-tile source grid**"
  (`data/raw/national/rsyc/CONTENTS.md:28-29`).
- The only source of a share at any granularity is BC's FAIB THLB, which is **Access Only, not OGL**:
  "A licence/redistribution review is required before publishing raw or derived extracts"
  (`/srv/shared-data/gep/ws4/spatial-thlb/SOURCE_METADATA.md:41-43`).
- The other twelve jurisdictions publish no THLB at all
  (`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:316-320`).
- **No landscape-unit raster was found in this repository** — not under `data/`, not as a git-annex
  symlink, and not by name. The landscape-unit row in §8 is therefore recorded on the strength of
  landscape units being a BC-only product, and no raster path is cited for it.
- **Correction, recorded 2026-12-14 — the landscape-unit raster does exist, outside this repository.**
  The bullet above is true of *this* repository and misleading as a statement about the layer.
  `mgtdes_landscape.zip` is a **regular file of 2,658,987 bytes**, mtime **2022-09-07 01:02:47 UTC**,
  sha256 `2a1a014e10d22640245d59e68c5fca8f5884146b0c3829695f1ac7117d5b516a`, at
  `/srv/shared-data/gep/fresh-hectaresbc/hectaresbc/data_layers/mgtdes_landscape.zip` — one of the
  **418** ZIPs in that directory, which total **15,196,214,435** bytes. **The payload is real bytes,
  not a pointer stub:** member `landscape.tiff` is **553,814,520 bytes** uncompressed (2,016,529
  deflated, CRC-32 `0xba43614e`), opens with the TIFF magic `II*\x00`, and decompresses to its
  declared length. Read with `rasterio` it is a `GTiff`, **17216 × 15744**, one `int16` band,
  **EPSG:3005** (NAD83 / BC Albers), 100 m cells, bounds
  `159587.5, 173787.5, 1881187.5, 1748187.5`, nodata **−9999**, tiled 64 × 64, no overviews.
- **The "dangling git-annex symlink" claim was a misreading, and it is about the ZIP, not the
  raster.** There is no git-annex pointer inside the ZIP and no symlink in the extracted tree. What
  is dangling is the *DataLad-tracked copy of the ZIP*, at
  `/srv/shared-data/gep/ws4/fresh-hectaresbc/external/fresh-hectaresbc-data/raw/hectaresbc_2022_export/data_layers/mgtdes_landscape.zip`
  — a 207-byte symlink to
  `../../../.git/annex/objects/8q/Jp/SHA256E-s2658987--2a1a014e…zip/SHA256E-s2658987--2a1a014e…zip`
  whose object is absent: `annex/objects/8q` does not exist under
  `/srv/shared-data/gep/ws4/fresh-hectaresbc/.git/modules/external/fresh-hectaresbc-data/`. That is
  a **tree-wide** condition, not a property of this layer — **all 418** of that tree's
  `data_layers/*.zip` symlinks are dangling and **0** resolve. The earlier search of *this*
  repository's `data` submodule stands (40,703 symlinks, **0** dangling, nothing matching the name),
  because the HectaresBC archive is not in that tree at all.
- **The recovered catalogue row** is
  `/srv/shared-data/gep/ws4/fresh-hectaresbc/metadata/recovered_catalog/data_layer_records.csv:263`
  (`dl_mgtdes_landscape`), corroborated by
  `/srv/shared-data/gep/ws4/fresh-hectaresbc/metadata/archive_inventory/zip_manifest.csv:263`
  (`size_bytes 2658987`, `zip_status ok`, `entry_count 1274`, `entry_uncompressed_bytes 554952147`).
  `title_candidate` = **"Landscape Units of British Columbia"**; `parent_layer_title` = "Management
  Designations"; `coverage` = **"BC"**; `creator` = "Strategic Land Policy & Legislation Branch
  (MAL)"; `publisher` = empty; `creation_date` = **empty**; `load_date` = "April 14, 2011";
  `raster_member_paths` = `["landscape.tiff"]`; `payload_member_count` = 1270;
  `category_metadata_count` = 1265; `wms_entry_count` = 1314.
- **`rights` and `license_or_use_constraints` are *not* empty for this layer.** Both carry
  **"Not all landscape unit boundaries are legal at this time."**
  (`/srv/shared-data/gep/ws4/fresh-hectaresbc/metadata/recovered_catalog/data_layer_records.csv:263`,
  sourced from member `landscape.metadata.html` of `mgtdes_landscape.zip`, lines 24-26). That makes it
  one of only **18 of 418** HectaresBC layers with any rights text at all; the other **400** have
  both fields empty. The column is spelled `license_or_use_constraints` in the catalogue's 66-column
  header.
- **`crs` and `spatial_extent` are empty in the catalogue**
  (`/srv/shared-data/gep/ws4/fresh-hectaresbc/metadata/recovered_catalog/data_layer_records.csv:263`),
  with `uncertainty_notes` = "CRS and spatial extent are not populated because data-layer HTML/WMS
  metadata did not provide authoritative CRS or bounds." That note is accurate about the HTML and WMS
  metadata and is **not** a statement about the raster, which carries **EPSG:3005** in its own
  georeferencing as measured above. Member `landscape.wms.xml` of `mgtdes_landscape.zip` is a
  263,967-byte legend file of 1,314 `<entry>` elements, not a GetCapabilities document, so it
  declares no bounds.
- **As a partition the layer is BC-only, and it is not a pure landscape-unit partition.** The
  landscape-unit dimension is `lu_prov`, "Landscape Unit Name (Provincial Identifier)" (member
  `category_metadata/lu_prov.metadata.html` of `mgtdes_landscape.zip`, lines 7 and 12), with **1,228**
  categories — not 1,265: the catalogue's 1,265 is the total across all three dimensions (1,228
  `lu_prov` + 29 `mofdistrict` + 5 `beo` + 3 dimension roots). Every one of the 1,228 `lu_prov`
  categories carries pixels, and every one of the raster's **1,313** distinct values (1…1313,
  contiguous) is referenced by a `lu_prov` category, so the assignment is complete and
  non-overlapping over the valid footprint. But one category is `lu_prov` **−9999 = "Lake (-9999)"**
  (member `category_metadata/lu_prov/-9999.metadata.html` of `mgtdes_landscape.zip`, lines 7-9 and
  13), covering **369,247 ha** — 0.371 % of the valid footprint — so the layer is landscape units
  *plus a lake catch-all*.
- **Coverage.** The valid footprint is **99,527,670 px = 99,527,670 ha** (100 m cells are 1 ha each),
  **36.72 %** of the 271,048,704-cell grid; nodata is 63.28 %. The footprint is 3 connected
  components (98,141,523 px, 1,386,146 px, 1 px) containing **6** interior single-pixel nodata holes
  — 6 ha in 99.5 M ha, so wall-to-wall for practical purposes. Whether that footprint is exactly BC's
  land area was **not** checked against an authoritative BC boundary, and is not asserted here.
- **§8's verdict is unchanged.** The layer is BC-only (`coverage` = "BC",
  `/srv/shared-data/gep/ws4/fresh-hectaresbc/metadata/recovered_catalog/data_layer_records.csv:263`;
  "for the province of BC", member `landscape.metadata.html` of `mgtdes_landscape.zip`, line 8), so
  it cannot be a national partition whatever its condition. What changes is the *reason*: §8's row
  now rests on BC-only coverage, which is cited, rather than on the raster being unavailable. The
  earlier claim that the raster is a dangling git-annex symlink is withdrawn — it is neither
  dangling nor a symlink, and it is not in this repository.
- `partitions.json` measures each subcell polygon **clipped to the province**, not clipped to the
  TSA (`partitions.py:61-99`), so the partition shares are whole-tile shares and are not directly
  comparable to the TSA-clipped areas in §3. This does not affect §8's conclusions, which are about
  whether a partition *can* split the tiles at all.
- `partitions.json:5` reports `tile_directories: 3348`. That count includes three non-tile entries in
  `data/derived/ws4/tiled-30m/` (`README.md`, `national_tiled_manifest.json`,
  `thin_propagation.json`), so the built-tile corpus is **3,345**
  (`planning/ws4-national-rollout-plan.md:1831`). `distinct_tile_ids: 3348 → 382`
  (`partitions.json:4`) is contaminated the same way and is **not used** anywhere in this report.
  `bc_tile_directories: 454` (`partitions.json:3`) is unaffected.

## 10. The bound, as a decision

**The uniform share is fit at TSA aggregate, unfit as a per-tile statement.**

**Decision: keep it.** It is the only share that exists for thirteen of fourteen jurisdictions
(`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:316-320`), and at the TSA aggregate it is
correct to +0.0512 % (`bound.json:29`).

**Attach the bound.** Carry **−53 % / +282 %** as the stated per-tile uncertainty, and **29.7 %** as
the aggregate misallocation (`bound.json:111,303,27`).

**Two rules follow, and both are prohibitions:**

1. **Any per-tile harvestable-area or per-tile allocated-volume figure from an envelope run is a TSA
   average applied locally, and must not be labelled a local harvestable area.** The envelope is not a
   THLB and is not harvestable area (`bound.py:14-15`;
   `notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:97-99`).
2. **A per-hectare or per-block readout from an envelope run is not comparable to a THLB run.** At the
   same contributing area the envelope footprint is **2.2717×** larger
   (`bound.json:75`; `notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:248`), which inflates
   standing volume per contributing hectare by **11.0 %** — **314.75** against **283.65**
   (`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:253,247,266`) — and schedules **2.9191×**
   the blocks (`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:251`).

The uniformity weakness was already stated qualitatively in the reference run — the envelope
"discounts every pixel by the same 38 %" while FAIB's fractional `thlb_fact` concentrates
harvestability in a smaller footprint
(`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:269-275`). This report puts numbers on it:
8.06× across the tiles, −53 % / +282 % per tile, 29.7 % of the AAC misallocated.

## 11. What is committed here, and what is not

**Committed** (5 files): `REPORT.md`, the two measurement scripts `bound.py` and `partitions.py`, and
the two JSON results `bound.json` and `partitions.json`. No raster, no vector extract, no tile
artifact.

**Both scripts re-run to byte-identical JSON.** `bound.py` (exit 0) and `partitions.py` (exit 0)
were re-executed against the same read-only inputs and their outputs compared with `cmp` against the
committed files; both matched byte for byte. `bound.py` asserts the two measurement runs agree to
1e-4 ha before joining them (`bound.py:49-54,160-169`), refuses a share that is not
published THLB ÷ TSA envelope (`bound.py:139-143`), and fails loudly on a missing input
(`bound.py:112-116`).

**Not committed**: the per-tile measurement inputs
(`/tmp/opencode/tsa13_bias/measurement.json`, `/tmp/opencode/tsa6_bias/tsa13/measurement.json`), which
are scratch. `bound.py` reads the share provenance from the git object `0cf4317` rather than from the
worktree (`bound.py:119-129`), so this report's arithmetic is tied to the committed reference run and
not to whatever the worktree currently holds.

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

---

## 12. Link to the four-province synthesis

Recorded 2026-12-15. **No number in §1–§11 changes.** This note records where this report now sits.

The per-tile bound measured here is one instance of a wider finding, assembled and tested across
**147 units in four provinces** in `notes/reports/ws4-operability-synthesis/REPORT.md`. That
synthesis reached a negative result: **no operability scaling factor is justified — not national, not
province-wise, not definition-aware**, and the architecture is unchanged — the forest envelope is
reported as an envelope and the operable area stays a per-jurisdiction input
(`notes/reports/ws4-operability-synthesis/REPORT.md:47-55`).

Two findings there bear directly on this report:

- **The uniformity weakness of §5 is not a TSA 13 artefact.** Across BC's 37 TSAs the ratio itself
  spans a factor of twenty, and the province-wise factor for BC is wrong by a factor of 2.2 between
  the 10th and 90th percentile — a quantity that varies that much across the units it is supposed to
  describe is not a factor (`notes/reports/ws4-operability-synthesis/REPORT.md:220-243`).
- **The rule of §10 holds at every scale.** The envelope is **not** a THLB and is **not** harvestable
  area, and an overlay that can exceed its own envelope is not a scaling of the envelope but a
  second, independent land base (`notes/reports/ws4-operability-synthesis/REPORT.md:284-315`).

The forest envelope remains **not** a THLB and **not** harvestable area.
