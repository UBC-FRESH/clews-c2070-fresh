# Map of Forest Management in Canada - Source Review

**Review date**: 2026-08-05
**Source ID**: `forest_management_canada`
**Status**: `accepted`

## Source Overview

- **Dataset**: Map of Forest Management in Canada
- **Publisher**: Natural Resources Canada
- **License**: Open Government Licence - Canada
- **Access**: Direct download via ca.nfis.org; also WMS/WFS
- **URL**: https://open.canada.ca/data/en/dataset/d8fa9a38-c4df-442a-8319-9bbcbdc29060
- **Temporal**: 2017 version and 2020 version

## Description

Generalized national classification of forest management in Canada, including:
- Protected areas
- Treaty/Settlement Lands (including Treaty Lands identified in Final Agreements)
- General forest management zones

**Note**: This is a generalized classification, not precise tenure boundaries. For
supply-node spatial unit definition, use `databasin_canada_forest_tenures`. This
layer serves as a management constraint overlay.

## Available Resources

| Format | Version | Download URL | Size |
|--------|---------|--------------|------|
| TIFF raster | 2020 | `https://ca.nfis.org/fss/fss?command=retrieveById&fss_id=Anh-adILivU0opBCuud2oA` | TBD |
| TIFF raster | 2017 | `https://ca.nfis.org/fss/fss?command=retrieveById&fss_id=xVtr6R4NLbwZtA7Q-Xt4Tg` | TBD |
| FGDB vector — **raster-derived, no unit classifications** (see Correction) | 2017 | `https://ca.nfis.org/fss/fss?command=retrieveById&fss_id=BXDz1azGcURq5f3p75S8Pg` | TBD |
| WMS | 2020 | `https://ca.nfis.org/mapserver/cgi-bin/ccfm_managed_forests_eng.cgi` | N/A |
| WFS | 2020 | `https://ca.nfis.org/mapserver/cgi-bin/ccfm_managed_forests_eng.cgi` | N/A |
| XLSX | 2020 | `https://ca.nfis.org/fss/fss?command=retrieveById&fss_id=ohJbKGlhJEnh4lOz7ItArw` | TBD |

## Correction (2026-12-13) — the FGDB carries no forest management unit classifications

An earlier revision of `metadata/required-datasets.yaml` stated that the 2017 FGDB vector
"has forest management unit classifications". **It does not.** The payload was downloaded and
inspected on 2026-12-13; the layer contains no classification attributes at all.

| property | measured value |
| --- | --- |
| FGDB layer | `ManagedForest_StatsCanWater` (the only layer in the `.gdb`) |
| Geometry | MultiPolygon, 346,736 features |
| Fields | `gridcode` (int32), `Shape_Length` (float), `Shape_Area` (float) — **and nothing else** |
| CRS | ESRI:102001 (NAD83 / Albers Conic Equal Area) |
| Payload | `data/raw/nrcan/forest_management_canada/forest_management_canada_2017_vector_fgdb.zip` (340,970,406 bytes, sha256 `fed362ed5770b9e6b1b9c27608251892aa658e696e62744b5e5bf30dcdd43df0`) |

`gridcode` is the raster value and nothing more: the class meanings live in the 2020 legend XLSX
and in the raster value table, **not** in the vector attributes. The corresponding claim in
`metadata/required-datasets.yaml` has been corrected.

### The geometry is raster-derived, but it is not a clean cell polygonization

The vector is clearly derived from the 250 m raster — a share of its features are exact cell
unions — but **it is not true that every polygon vertex sits on the 250 m lattice**, and the
vector must not be treated as a lossless raster equivalent.

Measured over 5,000-feature slices at four offsets across the 346,736-feature layer:

| slice offset | features | all vertices on the 250 m lattice | `Shape_Area` an exact multiple of 62,500 m² | area share on-lattice |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 5,000 | 2,198 (43.96 %) | 2,200 (44.00 %) | 14.00 % |
| 100,000 | 5,000 | 0 (0.00 %) | 0 (0.00 %) | 0.00 % |
| 200,000 | 5,000 | 0 (0.00 %) | 0 (0.00 %) | 0.00 % |
| 300,000 | 5,000 | 184 (3.68 %) | 184 (3.68 %) | 8.12 % |

Two independent criteria agree on every slice — a feature whose vertices all lie on the lattice is
also a feature whose `Shape_Area` is an exact multiple of one 250 m cell (62,500 m²). The
remaining features carry off-grid vertices that lie on **no** sub-lattice of the 250 m grid
(checked at 125 m, 50 m, 25 m, 10 m and 1 m), and they include the largest features in the layer
(e.g. `gridcode 33`, 192,572 ha, 13,956 vertices) and effectively all of `gridcode 100` (Water:
62 of 4,760 sampled water features are cell-aligned).

**Consequence.** Read the class from the **raster** (`Canada_MFv2017.tif` / `Canada_MFv2020.tif`),
not from the FGDB, and do not assume the FGDB's area equals the raster's class area. The FGDB is
usable only as a convenience vector of `gridcode` regions.

## Fit to FRESH

- **Supply-node spatial units**: No — too generalized. Use databasin tenures.
- **Management constraints**: Yes — protected areas and Treaty Lands are key
  constraint flags for harvest eligibility screening.
- **National coverage**: Yes — entire Canada.

## Recommended Next Steps

1. Download the 2020 TIFF and/or 2017 FGDB vector.
2. Inspect attribute table for classification categories.
3. Assess resolution and currency against SCANFI landcover.
4. Archive accepted payload in `data/raw/nrcan/forest_management/`.
