# National block frame v1 (990 m cells and connected blocks)

**Status.** `model_estimate` / `sensitivity_only`. This frame is a data-layer
join, not a supply estimate: no supply claim, no national total published as a
supply figure, no WS4 or chain change, no OSeCAN change, no UI change, no tag
and no merge. The estate dataset is untouched; every artifact is new.

**Branch.** `feature/national-block-frame-v1`, cut from `origin/main`
(`2696612`, the current main line, which carries the v4.22 portal release).
The local `main` ref is one commit behind at `fd4b8d6`; nothing on `main` was
moved, and the running `feature/national-ecodistrict-composition-v1` worktree
was not touched.

**Build.** `scripts/national/build_national_block_frame.py`
(`--data-root <data submodule>`). Runtime 306 s with 10 strip workers.

## 1. Grid decision

The **WS4 estate 990 m block grid is authoritative**: `floor(raster / 33)`
blocks with the trailing edge pixels ignored.

| grid | block rows | block cols | rule |
|---|---|---|---|
| WS4 estate (used) | 3,609 | 5,406 | `floor(119100/33)`, `floor(178400/33)`; 3 edge rows and 2 edge columns ignored |
| national area weights | 3,610 | 5,407 | `ceil(raster/33)` with padded partial edge blocks |

Both grids share the same origin `(-2341500.0, 9436500.0)` and the same 990 m
block, so the estate grid is a **strict subset** of the area-weights grid: block
`(r, c)` covers the same 33 x 33 pixel window in both, and no cell is remapped.
The only difference is the extra partial block row and column of the
area-weights grid, which cover the 773,394 edge pixels the estate deliberately
ignores.

Evidence that the grids reconcile exactly:

- The area-weights national forest pixel count **4,694,175,123**
  (422,475,761.07 ha) is reproduced exactly as
  `estate scan forest-class pixels (4,694,175,115) + edge forest pixels (8)`.
- All eight area-weights landcover class areas reproduce to the pixel
  (`bryoid`, `herbs`, `rock`, `shrub`, `treed_broadleaf`, `treed_conifer`,
  `treed_mixed`, `water`: zero difference).
- The whole grid difference is therefore **8 forest pixels = 0.72 ha**, which
  the estate frame excludes by construction.
- The remaining difference between the two national forest areas
  (422,475,761.07 ha vs 411,250,630.32 ha) is not a grid difference: it is the
  estate's forest definition (age > 0, age not nodata, block centre inside a
  50-km supply node), i.e. 70,567,131 age-non-positive forest pixels plus
  54,156,536 pixels outside node cells.

## 2. Method

- **Forest mask.** Rebuilt from the SCANFI landcover and age rasters with the
  estate's own rule (`landcover in {5,6,7}` and `age > 0` and
  `age != -32768`) inside the estate block windows. Recomputed per-cell forest
  pixel counts match the estate cell frame for all 6,807,192 cells; a single
  mismatch aborts the build.
- **Species shares.** The ten SCANFI species crown-closure rasters are read in
  the same block windows, cleaned as in
  `scripts/national/build_scanfi_area_weights.py` (255 and per-species values
  above 100 set to 0), masked to forest pixels, summed per block, and normalised
  inside the 33 x 33 block. `species_share_<class>` is the share of the cell's
  forest area, so species area is `species_share_<class> * area_ha`.
- **Quarantine.** Pixels whose ten crown-closure values sum above 100 percent
  are quarantined as `QA_OVER100`; forest pixels with a zero species sum are
  quarantined as `UNSPECIFIED`. Both are carried as `qa_over100_area_ha` and
  `unspecified_area_ha`, so `species_area_ha + unspecified_area_ha +
  qa_over100_area_ha == area_ha` holds per cell.
- **Weight source.** `species_area` when the cell has a positive species signal
  and positive non-quarantined pixels. Otherwise `group` (tile x landcover-group
  pooled composition) and then `other_pool` (tile, province, national pooled
  composition), with `weight_fallback` and `weight_fallback_detail` recording
  the pool. The fallback ladder is implemented but **unused**: every cell has a
  cell-level species signal.
- **Ecodistrict.** The RSYC ecostrat `ecodistricts` layer is rasterized at the
  30 m pixel grid inside each block window. `ecodistrict_id` is the id at the
  block-centre pixel, which is the same rule the area-weights build uses before
  its nearest-neighbour fill. `ecodistrict_boundary` is true when the block's
  1,089 pixels do not all carry the same id; `ecodistrict_purity` is the share
  of the block covered by the assigned id; `ecodistrict_status` is `assigned`,
  `boundary`, or `unassigned`. **No ecodistrict is ever invented**: a cell
  whose centre falls outside every ecodistrict polygon keeps
  `ecodistrict_id = 0` and `ecodistrict_status = unassigned`.
- **Tile.** The per-cell `tile_id` of the estate frame is used. No ecodistrict
  centroid tile assignment is used, so the backbone's straddling-tile
  double-count warning does not apply here.

## 3. Outputs

Heavy artifacts (data submodule, **not committed**; the submodule boundary
requires a separate commit):

- `data/derived/national/assortments/national_block_frame_v1/cells.parquet`
  - 6,807,192 rows, 44 columns, 343,587,848 bytes.
- `data/derived/national/assortments/national_block_frame_v1/blocks.parquet`
  - 1,984,017 rows, 36 columns, 112,229,428 bytes.
- `data/derived/national/assortments/national_block_frame_v1/summary.json`
- `data/derived/national/assortments/national_block_frame_v1/REPORT.md`

Cell grain carries the estate columns unchanged plus `ecodistrict_id`,
`ecodistrict`, `ecoprovince`, `ecoprovince_id`, `ecozone`, `ecoregion`,
`ecodistrict_status`, `ecodistrict_boundary`, `ecodistrict_purity`, the ten
`species_share_<class>` columns, `species_area_ha`, `unspecified_area_ha`,
`qa_over100_area_ha`, `crown_closure_area_ha`, `weight_source`,
`weight_fallback`, `weight_fallback_detail`.

Block grain carries `block_id`, `track_id`, `offset`, `area_ha` from the estate
block table plus `cell_count`, `forest_pixels`, `cell_area_ha`, `province`,
`tile_id`, `curve_key`, `landcover_group`, `age_class`, area-weighted `age` and
`group_fraction`, area-weighted species shares, the three area buckets, and
`ecodistrict_id` (area-modal), `ecodistrict_area_share`, `ecodistrict_mixed`,
`ecodistrict_unassigned_area_ha`, `ecodistrict_boundary_cells`, `weight_source`
(area-dominant), `weight_fallback`, `fallback_area_ha`.

`province`, `tile_id`, `curve_key`, `landcover_group` and `age_class` are
constant inside every block (asserted during the build), so they are carried
rather than aggregated.

## 4. Results

Counts: 6,807,192 cells, 1,984,017 blocks, 13 provinces, 384 tiles, 3,503
nodes, 672 ecodistricts, 718 curve keys.

Area: cells 411,250,630.32 ha, blocks 411,250,630.32 ha, estate
411,250,630.32 ha. Species allocated 411,250,630.32 ha, `UNSPECIFIED` 0.00 ha,
`QA_OVER100` 0.00 ha, uncovered 0.000000 ha.

| SCANFI class | species area (ha) | share of forest area | crown-closure area (ha) | cells with share > 0 |
|---|---|---|---|---|
| blackSpruce | 149,986,159.48 | 0.364707 | 68,427,141.55 | 6,370,077 |
| balsamFir | 17,291,687.91 | 0.042047 | 10,427,100.07 | 3,770,950 |
| jackPine | 36,777,652.55 | 0.089429 | 18,380,519.42 | 4,690,099 |
| lodgepolePine | 20,902,956.99 | 0.050828 | 9,390,346.77 | 2,076,864 |
| ponderosaPine | 208,042.57 | 0.000506 | 72,442.51 | 119,443 |
| douglasFir | 5,213,627.97 | 0.012677 | 2,301,844.92 | 565,020 |
| tamarack | 26,421,057.14 | 0.064246 | 11,200,047.32 | 5,992,094 |
| whiteRedPine | 1,896,616.35 | 0.004612 | 1,242,140.02 | 1,058,589 |
| broadleaf | 80,059,483.36 | 0.194673 | 45,465,089.08 | 6,481,071 |
| otherConiferous | 72,493,345.99 | 0.176275 | 33,708,726.43 | 6,632,663 |

| weight source | cells | cell share | area (ha) | area share |
|---|---|---|---|---|
| species_area | 6,807,192 | 1.000000 | 411,250,630.32 | 1.000000 |

Fallback rate is 0.00 percent of cells and 0.00 percent of area. The national
quarantine is empty: 0 pixels above 100 percent species crown closure, 0 forest
pixels with a zero species sum, and 0 invalid (>100 or missing) species pixels,
which matches the area-weights national QA exactly.

| ecodistrict status | cells | area (ha) |
|---|---|---|
| assigned | 6,013,128 | 385,669,308.15 |
| boundary | 258,135 | 17,189,200.71 |
| unassigned | 535,929 | 8,392,121.46 |

Block grain: 47,675 blocks (90,825,118.56 ha) span more than one ecodistrict and
carry `ecodistrict_mixed = true`; 114,643 blocks carry unassigned area;
113,323 blocks have an area-modal `ecodistrict_id` of 0.

## 5. Validation

All 24 build checks pass (see `summary.json` / `REPORT.md`):

- scan counters reproduce the estate's own national counters exactly
  (scanned 21,246,666,606; landcover nodata 11,237,131,830; non-forest
  5,315,359,661; age-non-positive forest 70,567,131; age nodata in forest
  0; forest pixels in scan 4,623,607,984) and partition the scanned pixels;
- area-weights forest pixels and all eight class areas reproduced from
  estate scan plus edge;
- cell and block area, cell and block count match the estate;
- species share sums match `positive_share` to 3.3e-16, stored float32 shares to
  5.6e-08, block shares to 5.4e-08;
- zero uncovered area, no missing weight source, no missing ecodistrict flag,
  no invented ecodistrict;
- the per-cell ecodistrict id matches an independent 990 m block-centre
  rasterization for all 6,807,192 cells (0 mismatches);
- the assigned (ecodistrict, province) areas reconcile with
  `ecodistrict_attribution_qa.csv`: 826 pairs, median area ratio 0.995,
  p05 0.623, Pearson r 0.9855. The 17 pairs present only in the old QA and the
  low-ratio tail are the pairs whose old area came from nearest-neighbour fill
  or from pixels the estate frame excludes.

Independent re-check of the written artifacts (outside the build script):
fragment/block/cell indices and `area_ha` are identical to the estate frame;
`species_area_ha + unspecified_area_ha + qa_over100_area_ha - area_ha` is
exactly 0 for every cell; block `area_ha` equals the estate block table exactly;
five randomly drawn cells recomputed from the rasters reproduce the stored
forest pixel count, the ten shares (max difference 2.5e-08, float32 storage)
and the ecodistrict id.

## 6. Caveats and open items

- Species shares are crown-closure composition normalised inside each 990 m
  block. They are not plot-based species inventories and they do not resolve
  RSYC species beyond the existing
  `scanfi_class_crosswalk.csv` mapping (including the ecozone-dependent
  `otherConiferous` target, which this frame leaves to the downstream join).
- 8,392,121.46 ha (2.04 percent of estate area) sits in cells whose block
  centre falls outside every ecodistrict polygon. The frame flags them instead
  of filling them. For scale, the existing area-weights attribution filled
  12,545,096.85 ha by nearest neighbour; in this frame the nearest ecodistrict
  block is a median 39.1 blocks away (p90 101.0, max 198.5 blocks = 196 km), and
  a fill would introduce 94 ecodistricts into 535,929 cells. Only 10,180 of
  those cells are within one block of an ecodistrict. Any fill policy is a
  separate decision and is not applied here.
- `ecoprovince_id` is null for unassigned cells (there is no ecoprovince to
  report); the name columns carry the `UNASSIGNED` sentinel and
  `ecodistrict_status` carries the flag.
- `ROADMAP.md` and `CHANGE_LOG.md` were not edited; the phase/issue references
  for this work were not in scope for this build.
- No commit was made in the `data` submodule; the artifacts above are
  untracked there.
