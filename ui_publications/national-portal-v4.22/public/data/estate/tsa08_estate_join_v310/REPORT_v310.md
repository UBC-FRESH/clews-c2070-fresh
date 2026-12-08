# TSA 08 full VRI-frame estate join: SCANFI anchor + v3.10 curves

**Full-frame diagnostic, read-only inputs** · 2026-12-04 · outputs under `tmp/bc_all/v3/v310_delivery/`

**Scope.** This is the full 357,712-polygon TSA 08 VRI frame, not the 774-pixel SCANFI sample. Each matched VRI polygon is one estate unit: area, curve UID, leading species, BEC, projected age and VRI 125 come from the VRI join; SCANFI 2025 v2 age, live above-ground biomass and species crown closure are sampled at the polygon centroid (or an interior point where the centroid falls outside a concave polygon); total and merchantable volume are derived with the Boudewyn v2b AGB inversion; the v3.10 rotation-first curve is attached by VRI UID and the coherence/onset schema is applied. It reads the portal-adjacent VRI checkpoint and `data/` rasters; it writes only under `tmp/bc_all/v3/v310_delivery/` and does not modify the portal, `data/`, the v3 curves or any SCANFI input.

**Not a national or provincial estimate.** TSA 08 is one inventory unit; the SCANFI age is a median disturbance/NFI age, not total stand age; the curve is a stand-type model, not a measured yield table.

---

## Bottom line

1. **Full-frame coverage.** 357,712 matched VRI polygons, 3,767,849.3 ha, 42 v3.10 curve UIDs, `no_curve = 0`. The input CSV has 371,526 VRI rows; the 13,814 unmatched polygons (573,646.1 ha) are outside the curve frame and are reported, not silently dropped. Geometry joins 357,712/357,712.
2. **Class mix.** `coherent` 234,320 (65.51%) / 3,108,796.7 ha (82.51%), `residual_uneven` 76,086 (21.27%) / 354,014.8 ha (9.40%), `age_agb_mismatch` 20,793 (5.81%) / 89,234.9 ha (2.37%), `nonforest` 26,513 (7.41%) / 215,802.9 ha (5.73%). Included estate: 331,199 polygons, 3,552,046.4 ha.
3. **Initial state (included estate).** SCANFI total anchor 898.0 Mm³; VRI 125 primary merchantable anchor 540.0 Mm³; same-basis schema conversion 429.7 Mm³ (79.6% of VRI 125). Residual volume 47.2 Mm³ (5.25% of initial total).
4. **The bases are not interchangeable.** The aggregate VRI 125 / SCANFI merchantable ratio is 1.026. VRI 125 exceeds SCANFI total on 130,014 polygons and SCANFI merchantable on 216,618. The primary initial merchantable is VRI 125 (measured, net, 12.5 cm); the schema merchantable is the internally consistent curve-fraction pair with the SCANFI total and is always ≤ initial total.
5. **Age is the weak link.** Area-weighted mean VRI age 120.2 y vs SCANFI 103.3 y; 219,933 polygons (61.5%) differ by >20 y. 1,303 polygons are evaluated at the 200 y curve limit. 22,461 polygons have SCANFI age 0 or nodata and use VRI age with an explicit fallback flag.
6. **Species is mostly direct but not always.** 33,230 polygons have no SCANFI crown-closure signal at the sample point and use the VRI leading-species group as an explicit fallback; the raw SCANFI species field is retained as `none`.
7. **Nonforest conflicts with VRI.** 26,513 nonforest polygons carry 19,327,471.8 m³ of VRI 125; 18,450 have VRI 125 ≥20 m³/ha (18.63 Mm³). They are excluded from the estate but retained in the table as a conflict.
8. **Curve limits travel with the curve.** The 42 used UIDs carry v310_rotation 357,712. `species_absent`/`donor_composite`, binding issues and the 200 y cap are carried per polygon in `curve_limit_flag`.

---

## 1. Join and coverage reconciliation

| stage | VRI polygons | area ha |
|---|---|---|
| VRI rows in input CSV | 371,526 | 4,341,495 |
| Matched to curve UID | 357,712 | 3,767,849 |
| Joined to VRI geometry | 357,712 | 3,767,849 |
| SCANFI centroid sample | 357,712 | 3,767,849 |
| SCANFI age >= 1 y | 335,251 | 3,691,135 |
| Estate included (nonforest excluded) | 331,199 | 3,552,046 |

The input CSV contains all VRI polygons offered to the TSA 08 curve join. The 13,814 unmatched polygons are 12,548 `unmatched_bec_no_curve` (SWB, outside the BWBS curve frame) and 1,266 `unmatched_tile_no_curve`; their area is retained in the reconciliation but they have no estate row. All 357,712 matched polygons join to the VRI geometry feather by `FEATURE_ID`.

**Join keys.**

```
VRI polygon FEATURE_ID
  -> vri_vs_v2_tsa08.CURVE_UID
  -> v310_curves.json (v3.10 rotation-first, 485 UIDs, ages 1..200)
VRI FEATURE_ID
  -> vri_vclr1p_checkpoint_with_au_08.feather geometry
  -> centroid / point_on_surface
  -> SCANFI age, AGB, 10 species crown-closure layers (30 m)
  -> RSYC_ecostrat ecozone, RSYC_tiles tile
  -> Boudewyn v2b AGB inversion (total and merchantable)
```

## 2. Method

### 2.1 Estate unit and area

The estate unit is the VRI polygon, not the 30 m pixel. `area_ha` is `POLYGON_AREA_HA` from the VRI join; `geom_area_ha` is the geometry area and is used only as a check. Volumes are per-hectare states multiplied by polygon area. The aggregate is therefore area-weighted, not a pixel count or an unweighted polygon mean. The rounded VRI area sums to 3,767,849.3 ha; the geometry area sums to 3,767,766.0 ha (0.002% difference).

### 2.2 SCANFI sampling

A single rectangular window covering all TSA 08 sample points was read for age, AGB and the ten crown-closure layers. The window is 14673 × 12300 30 m pixels. Points are sampled by integer row/column from that window; this is the fast path and avoids 4.3 million random raster reads. The centroid is inside the polygon for 312,784 polygons; for 44,928 concave polygons the guaranteed-interior `point_on_surface` is used. The method is carried in `sampling_method` and `centroid_inside`.

Sampling was validated against all 774 SCANFI-VRI sample pixels: age 774/774 exact, AGB 774/774 exact, species argmax 774/774 exact, ecozone 774/774, tile 774/774. The wider TSA 08 JSON sample (2,347 points) also matches on age 2,347, AGB 2,347 and species 2,347.

**Centroid versus zonal mean.** A 500-polygon subset (400 random plus the 100 largest) was re-sampled as an exact polygon-mask zonal mean. Age median |centroid − zonal| = 10.0 y (p90 42.2), AGB median |difference| = 24.2 t/ha (p90 64.9); correlations 0.888 (age) and 0.804 (AGB). The centroid is a point estimator, not a polygon average; large polygons are flagged.

### 2.3 Species and ecozone

Species top is the argmax of the ten 2025 v2 crown-closure layers at the sample point; share is top closure divided by total closure. 33,230 polygons have all ten layers zero at the point (9.3% of the frame); these use the VRI leading-species group mapped to a SCANFI label, with `species_source = vri_group_fallback`. The raw `scanfi_species_top` is retained as `none`, so the fallback is auditable. Ecozone and RSYC tile come from the exact spatial join to `RSYC_ecostrat.gpkg` and `RSYC_tiles.gpkg` in EPSG:3978.

### 2.4 Derived volume

SCANFI AGB is inverted with the existing Boudewyn v2b implementation (`workflows.national.biomass.scanfi_inversion.invert_biomass`). The raster AGB is integer t/ha, so the inversion is evaluated once per unique (species, ecozone, AGB) combination and mapped back to points; this is exact, not an approximation. 2,035 distinct total-volume values result. The 774-pixel check reproduces the stored SCANFI total and merchantable to <0.050 m³/ha (rounding of the stored reference). No inversion fallback is needed.

**Basis.** `initial_total` is the AGB-inversion total. `initial_merch` is VRI 125 (net, 12.5 cm) for included polygons and zero for nonforest. `schema_merch` is the curve-fraction conversion of the initial total (Boudewyn Table 14); it is the same-basis pair with `initial_total` and is never above it. The two merchantable columns are not added.

### 2.5 Coherence, effective age and residual

Classes follow the schema:

| class | rule | treatment |
|---|---|---|
| `nonforest` | age ≥20 and AGB <20 t/ha | exclude; VRI volume retained as conflict |
| `age_agb_mismatch` | age <20 and AGB ≥ mature AGB(species, ecozone) | effective age = curve CMAI |
| `residual_uneven` | age <20, AGB < mature AGB, vol_merch > Vmax(age); or age ≥20 and vol_merch > mature p99 | keep nominal age; residual decomposition |
| `coherent` | otherwise | nominal age |

For `residual_uneven`, `residual_volume = max(0, initial_total − curve_total(nominal_age))`; `residual_reason` is `young_excess` or `old_high_volume`. The schema merchantable cap is `min(scanfi_merch, curve_merch + residual × mature_fraction)`. Residuals are within-state decompositions, never additions.

For SCANFI age 0 or nodata, `age_nominal` uses VRI age and `age_source` says so. This is a full-frame extension needed because the 30 m age raster uses 0 for 20,880 polygon centroids; treating 0 as a real age would force a near-zero curve and a spurious class. The 774-pixel validation is unaffected (all sample ages are ≥1).

## 3. Results

### 3.1 Class mix

| class | polygons | polygon % | area ha | area % | VRI 125 m³ |
|---|---|---|---|---|---|
| coherent | 234,320 | 65.51 | 3,108,797 | 82.51 | 484,374,583 |
| residual_uneven | 76,086 | 21.27 | 354,015 | 9.40 | 45,037,537 |
| age_agb_mismatch | 20,793 | 5.81 | 89,235 | 2.37 | 10,589,953 |
| nonforest | 26,513 | 7.41 | 215,803 | 5.73 | 19,327,472 |

Included area is 94.3% of the matched frame. The large `residual_uneven` count is driven by the many SCANFI ages 1–2 (26.6% of polygons) where the curve envelope is near zero but the AGB anchor is already substantial; this is exactly the young-excess case the schema is designed to separate, not a volume addition.

### 3.2 Curve source mix

| curve source | polygons | area ha | area % | VRI 125 m³ | initial total m³ |
|---|---|---|---|---|---|
| v310_rotation | 357,712 | 3,767,849 | 100.00 | 559,329,545 | 903,986,153 |

The full frame uses 42 TSA 08 VRI-linked UIDs. Every matched polygon uses the v3.10 rotation-first source (357,712); this delivery does not carry the v3.2 donor/source mix. The 443 other delivery UIDs are outside the TSA 08 frame. Source limits and binding issues are in `curve_limit_flag`; the per-UID note table is `curve_notes_v310.csv`.

### 3.3 Initial state

| measure | all matched | included | unit |
|---|---|---|---|
| area_ha | 3,767,849.3 | 3,552,046.4 | ha |
| VRI 125 | 559,329,545.3 | 540,002,073.5 | m³ |
| SCANFI total | 903,986,153.2 | 898,031,145.3 | m³ |
| SCANFI merchantable | 545,242,209.9 | 544,957,872.8 | m³ |
| initial total | 903,986,153.2 | 898,031,145.3 | m³ |
| initial merchantable (VRI) | 540,002,073.5 | 540,002,073.5 | m³ |
| schema merchantable | 429,724,710.2 | 429,724,710.2 | m³ |
| residual volume | 47,160,606.8 | 47,160,606.8 | m³ |

Residual is 5.22% of the all-matched initial total and 5.25% of the included total. The schema merchantable is 47.5% of the all-matched initial total. The primary initial merchantable pair (SCANFI total + VRI 125) crosses bases on 111,401 polygons; that is a flag, not a physical contradiction.

### 3.4 Species and source detail

| VRI species group | polygons | area ha | area % | VRI 125 m³ | SCANFI total m³ |
|---|---|---|---|---|---|
| pine | 27,997 | 656,599 | 17.43 | 83,238,372 | 143,058,290 |
| spruce | 190,905 | 1,730,164 | 45.92 | 227,049,758 | 370,307,365 |
| fir | 150 | 3,418 | 0.09 | 510,743 | 881,031 |
| deciduous | 133,484 | 1,336,785 | 35.48 | 247,165,319 | 385,142,994 |
| larch | 5,167 | 40,661 | 1.08 | 1,311,602 | 4,512,193 |
| other | 9 | 223 | 0.01 | 53,751 | 84,279 |


## 4. Coverage and sampling limitations

- **Full frame, not the 774-pixel sample.** 357,712 polygons and 3,767,849.3 ha are covered. The earlier 774-pixel prototype is retained as a separate artifact; the two are not directly comparable.
- **Centroid, not zonal mean, for the full frame.** The 500-polygon zonal check has age median |difference| 10.0 y and AGB median |difference| 24.2 t/ha. 10,295 polygons >50 ha (40.5% of area) are flagged `large_polygon_centroid`; their point sample may not represent the whole polygon.
- **Interior fallback.** 44,928 polygons (12.6%) have a centroid outside the polygon; the sample point is the guaranteed-interior `point_on_surface`. This is a geometry correction, not a different raster.
- **SCANFI age is not total stand age.** It is a median disturbance/NFI age. The full frame contains 95,128 polygons with SCANFI age 1–2 and 22,461 with age 0 or nodata. Class mix and residual volumes inherit that limitation.
- **Species fallback.** 33,230 polygons have zero crown closure in all ten layers at the point; the VRI group is used and flagged. This is 9.3% of polygons.
- **Species cross-check.** SCANFI top species differs from the VRI leading-species group on 171,566 polygons (48.0%), while the VRI curve group differs from the VRI species group on only 9. The curve is not switched to the SCANFI species; `scanfi_species_group` and `quality_flags` carry the difference. This is a cross-source signal, not a correction.
- **Tile assignment.** 1,981 polygons (0.55%) have a SCANFI tile different from the VRI tile; the VRI UID remains the curve key.
- **No full-resolution coherence layer.** Classes are computed from the point sample, not from a 30 m classified raster. A polygon-level class can hide within-polygon variation.
- **Curve transfer.** The v3.10 curve is a BC stand-type model attached by VRI UID, not a measured polygon yield. `curve_limit_flag` carries `species_absent`, `donor_composite`, binding tokens and the 200 y cap.
- **No national or provincial claim.** TSA 08 is one inventory unit; the area, volume and class mix are not expandable to BC or Canada.

## 5. Verification

- Runtime: **104.0 s**.
- Core/data checks: **37/37 passed**; output-file checks are appended in `verification_v310.json`.
- Raster window: 14673 × 12300 pixels.
- SCANFI-VRI 774-point validation: age 774/774, AGB 774/774, species 774/774, ecozone 774/774, tile 774/774.
- Inversion check: total max |difference| 0.0497 m³/ha, merchantable max |difference| 0.0499 m³/ha.
- Zonal subset: n=470 age pairs, n=495 AGB pairs.
- Commands: see `verification_v310.json`; the build was run with `.venv/bin/python`, `ruff check --no-cache`, and `py_compile`.

## 6. Files

- `estate_join_v310.csv` — one row per matched VRI polygon.
- `estate_summary_v310.csv` — total, included, class, source, species, ecozone and species×BEC×class×source aggregates.
- `curve_notes_v310.csv` — 42 used UID notes and limits.
- `verification_v310.json`, `checksums_v310.txt`, `run.log`.
- `age_volume_coherence_v310.png`, `class_mix_v310.png`, `coverage_v310.png`.
- `schema_join_v310.md` — field-by-field schema.

---

*Prepared 2026-12-04. Read-only with respect to the portal, `data/`, the v3 curves and SCANFI inputs.*

## 7. Comparison to the v3.2 join

The v3.10 join uses the same VRI frame, geometry, SCANFI sample and coherence schema as the v3.2 join. Only the curve payload and UID metadata changed.

| metric | v3.2 | v3.10 | delta |
|---|---:|---:|---:|
| Matched polygons | 357,712 | 357,712 | 0 |
| Matched area (ha) | 3,767,849.3 | 3,767,849.3 | 0.0 |
| Coverage by count | 96.28% | 96.28% | 0.00 pp |
| Coverage by area | 86.79% | 86.79% | 0.00 pp |
| Used curve UIDs | 42 | 42 | 0 |
| Schema merchantable (Mm³) | 482.37 | 429.72 | -52.65 |
| Residual volume (Mm³) | 43.33 | 47.16 | +3.83 |

| class | v3.2 polygons | v3.10 polygons | v3.2 area % | v3.10 area % |
|---|---:|---:|---:|---:|
| coherent | 234,320 | 234,320 | 82.51 | 82.51 |
| residual_uneven | 76,086 | 76,086 | 9.40 | 9.40 |
| age_agb_mismatch | 20,793 | 20,793 | 2.37 | 2.37 |
| nonforest | 26,513 | 26,513 | 5.73 | 5.73 |

Coverage, polygon count, class counts and class areas are unchanged. The v3.10 curve payload changes the same-basis schema merchantable from 482.37 to 429.72 Mm³ and the residual volume from 43.33 to 47.16 Mm³. The delivery uses 42 TSA 08 VRI-linked UIDs; 443 of the 485 delivery UIDs are outside the TSA 08 frame and 0 used UIDs are missing from the delivery. The 13,814 unmatched VRI polygons and 573,646.1 ha are the same BEC/tile exclusions as v3.2.

---
