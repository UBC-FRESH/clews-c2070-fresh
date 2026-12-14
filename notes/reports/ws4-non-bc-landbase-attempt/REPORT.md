# P10 — neither Ontario nor Manitoba FMU layers can supply a harvestable share

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — a non-BC harvestable share from a provincial FMU layer |
| Branch | `feature/p10-national-estate-supply-grade` |
| Sources | Ontario `FOREST_MANAGEMENT_UNIT` (vintage `LIO-2025-12-11`); Manitoba `Manitoba FMUs - Version 6` (dated 2022-08-30) |
| Result | **negative** |
| Land base | **none on either layer** |
| Evidence label | `model_estimate` context; nothing here is a supply figure and nothing here is a land base |

> **The forest envelope is not a THLB and is not harvestable area.** It is an area: where SCANFI says
> forest is, less what is legally removed. The harvestable share is an **input** supplied by each
> jurisdiction from that jurisdiction's own land-base determination, and is never derived from
> national layers (`notes/reports/ws4-national-envelope/REPORT.md:10-14`). Nothing in this directory
> is a supply number, and no number here may be read as a land base.

> **Citation convention.** `file:line` without a prefix is relative to **this directory**
> (`notes/reports/ws4-non-bc-landbase-attempt/`). Paths that name another directory are written out
> in full. The service payloads captured here (`*.json`) are single-line documents, so
> `name.json:1` cites the whole payload.

---

## HEADLINE

| | |
| --- | --- |
| **Neither layer can supply a harvestable share for a non-BC jurisdiction.** | The failure is the absence of a land-base attribute — not the download, and not the licence |
| Ontario `FOREST_MANAGEMENT_UNIT` | 1 layer, 39 features, Polygon, EPSG:4269 (`inspect_ontario.out:5,8-11`); 14 shapefile fields, 16 FGDB fields, 19 REST fields (`inspect_ontario.out:12,39,69`) |
| No land-base field | No `THLB`, `HARVESTABLE`, `LAND_BASE`, `AAC`, `CFLB` or `AFLB` field in any delivery (`inspect_ontario.out:14-27,41-56,70-88`; screen `inspect_ontario.py:22-26`, zero flagged lines) |
| `SYS_AREA` is polygon area in m² | Ratio to equal-area polygon hectares 9,992.17 – 10,003.71, mean 9,996.11 — the 10,000 m²/ha factor (`area_attribute_test.out:47`) |
| Manitoba `Manitoba FMUs - Version 6` | 67 features, EPSG:26914 (`area_attribute_test.out:55`); 9 fields (`mb_v6_layer1.json:1`) |
| `AREA_HA` is gross polygon area in ha | Ratio 0.9992 – 1.0032, mean 0.9999 (`area_attribute_test.out:126`) |
| The 65.0 M ha total cannot be a land base | 65,005,344.52 ha against Manitoba's own forest envelope of 23,932,614.74 ha — **2.72×** (`area_attribute_test.out:127`; `notes/reports/ws4-national-envelope/report.json:488`) |
| Licences are open | OGL Ontario and OpenMB both grant a worldwide, royalty-free, perpetual, non-exclusive licence including commercial use, attribution the only condition (`ckan_on.json:1`; `ckan_mb.json:1`; `openmb_licence.txt:8-10,19-21`) |
| The inventory recorded both licences wrongly | `metadata/source-inventory.csv:37,38` recorded `Open Government Licence - Canada` for both — corrected in the companion metadata commit |
| Manitoba's recorded download does not work | The recorded service is a fused PNG8 tile cache with **no Query capability** (`mb_service.json:1`); the vector endpoint is `…/Manitoba_FMUs_Version_6/FeatureServer/1` (`mb_v6_layer1.json:1`) |

---

## 1. What was attempted

The two provincial FMU boundary layers that the source inventory accepts as supply-node spatial units
(`metadata/source-inventory.csv:37,38`) were acquired and inspected for a **per-unit land-base
attribute** — any field carrying a harvestable, managed, operable or allowable-cut area, as opposed
to plain polygon area. A boundary plus such an attribute would turn a unit into a harvestable share.

The screen is a field-name match on
`THLB|HARVEST|LAND_?BASE|LANDBASE|AREA_?HA|AAC|CFLB|AFLB|ALLOW|OPERABLE|PRODUCTIVE|MANAGED|ELIGIB|CUTTING|OPERAT`
(`inspect_ontario.py:22-26`), applied to every field of every delivery (`inspect_ontario.py:47-50,72-76`).

**The screen returns nothing on either layer.** The rest of this report is the evidence for that,
and the two traps that would have produced a plausible-looking wrong answer instead.

---

## 2. Ontario — the layer, the fields, and what `SYS_AREA` actually is

| delivery | features | geometry | CRS | extent | fields |
| --- | --- | --- | --- | --- | --- |
| Shapefile `FOREST_MANAGEMENT_UNIT.shp` | 39 | Polygon | EPSG:4269 | `(-95.1536, 44.3156, -75.8162, 52.3988)` | 14 (`inspect_ontario.out:5,8-12`) |
| File geodatabase `Non_Sensitive.gdb` | 39 | MultiPolygon | EPSG:4269 | same | 16 (`inspect_ontario.out:32,35-39`) |
| REST layer 20 | — | `esriGeometryPolygon` | EPSG:4269 | service extent `(-95.1537, 41.6766, -74.3201, 56.8594)` | 19 (`inspect_ontario.out:61-69`) |

One layer in each delivery (`inspect_ontario.out:5,32`). The REST service advertises a wider,
province-wide extent than the 39 units occupy (`inspect_ontario.out:11` against
`inspect_ontario.out:67`).

The fields are administrative, not land-base:

- **Shapefile, 14:** `OGF_ID, FMU_NAME, FMU_CODE, LIC_NAME, LIC_NUM, START_YEAR, END_YEAR, DISTRICT,
  REGION, BUS_EFF_DT, SYS_AREA, GNL_CMT, GEO_UPD_DT, EFF_DATE` (`inspect_ontario.out:14-27`)
- **FGDB, 16:** the same with the long names — `LICENSEE_NAME, LICENSEE_NUMBER,
  FMP_PERIOD_START_YEAR, FMP_PERIOD_END_YEAR, LEAD_MNR_DISTRICT_NAME, LEAD_MNR_REGION_NAME,
  BUSINESS_EFFECTIVE_DATE, SYSTEM_CALCULATED_AREA, GENERAL_COMMENTS, GEOMETRY_UPDATE_DATETIME,
  EFFECTIVE_DATETIME` — plus `Shape_Length, Shape_Area` (`inspect_ontario.out:41-56`)
- **REST, 19:** the FGDB set plus `SYSTEM_DATETIME, SHAPE, OBJECTID, SHAPE.AREA, SHAPE.LEN`
  (`inspect_ontario.out:70-88`)

**No `THLB`, `HARVESTABLE`, `LAND_BASE`, `AAC`, `CFLB` or `AFLB` field appears in any of the three.**
The land-base screen flags no field in any listing: the marker `<== CANDIDATE` occurs on no line of
`inspect_ontario.out:1-88`.

### `SYS_AREA` is polygon area in square metres

The only area attribute was tested against a true equal-area footprint: each unit is projected into
a Lambert azimuthal equal-area CRS centred on the unit and its polygon area taken in hectares
(`area_attribute_test.py:28-42`), then compared with the attribute (`area_attribute_test.py:60-63`).

| measurement | value | evidence |
| --- | --- | --- |
| `SYS_AREA ÷ equal-area polygon hectares` | min 9,992.1712, max 10,003.7130, mean 9,996.1134 | `area_attribute_test.out:47` |
| FGDB `SYSTEM_CALCULATED_AREA` total | 439,461,334,896.65 | `area_attribute_test.out:49` |
| Shapefile `SYS_AREA` total | 439,461,334,896.65 | `area_attribute_test.out:50` |
| The same total in hectares | 43,946,133.49 ha (÷ 10,000) | arithmetic on `area_attribute_test.out:50` |

The ratio is the 10,000 m²/ha conversion factor, not a land-base fraction. `SYS_AREA` is the
polygon's own area in square metres; it carries no determination of what inside the polygon may be
harvested.

---

## 3. Manitoba — the layer, the fields, and what `AREA_HA` actually is

| property | value | evidence |
| --- | --- | --- |
| Layer | `Manitoba FMUs - Version 6` | `mb_v6_layer1.json:1` |
| Features | 67 | `area_attribute_test.out:55` |
| CRS | EPSG:26914 | `area_attribute_test.out:55`; `mb_v6_layer1.json:1` |
| Extent | `(311758.56, 5427443.5, 1109221.96, 6658760.04)` | `mb_v6_layer1.json:1` |
| Fields | 9 — `OBJECTID, MU, SECTION, SEC_NAME, FML, FML_NAME, AREA_HA, Shape__Area, Shape__Length` | `mb_v6_layer1.json:1` |
| Vintage | Version 6, dated 2022-08-30 | `download_manitoba.py:8` |
| Published as | `Manitoba Forest Management Units (FMU) - Version 6`, owner `Manitoba_Government` | `mb_v6_item.json:1` |

**The vintage is not the one the review records.** `metadata/source-reviews/manitoba_forest_management_boundaries.md:23,29`
records 2021 boundaries; the vector layer acquired here is Version 6, dated 2022-08-30
(`download_manitoba.py:8`), published as `Manitoba Forest Management Units (FMU) - Version 6`
(`mb_v6_item.json:1`).

### `AREA_HA` is gross polygon area in hectares

| measurement | value | evidence |
| --- | --- | --- |
| `AREA_HA ÷ equal-area polygon hectares` | min 0.9992, max 1.0032, mean 0.9999 | `area_attribute_test.out:126` |
| `AREA_HA` total | 65,005,344.52 ha | `area_attribute_test.out:127` |
| Computed polygon area total | 64,994,749.87 ha | `area_attribute_test.out:128` |

The attribute tracks the polygon. It is geometry, not a land base (`area_attribute_test.py:94-103`).

---

## 4. The envelope cross-check — why 65.0 M ha cannot be a land base

Manitoba's own forest envelope, measured by the national run, is **23,932,614.74244278 ha**
(`notes/reports/ws4-national-envelope/report.json:488`, inside the `"MB"` block that opens at
`notes/reports/ws4-national-envelope/report.json:474`).

```
65,005,344.52 ha  ÷  23,932,614.74 ha  =  2.7162
```

The `AREA_HA` total is **2.72×** Manitoba's own forest envelope. A land base is drawn from inside the
envelope and cannot exceed it, so the 65.0 M ha figure is the province's gross polygon area — the
layer supplies **boundaries only**.

The envelope used for this check is an area, and is **not** a THLB and **not** harvestable area
(`notes/reports/ws4-national-envelope/REPORT.md:10-14`).

---

## 5. Licences — open, and recorded wrongly in the inventory

| source | licence as the source records it | licence id | licence URL | evidence |
| --- | --- | --- | --- | --- |
| Ontario | `Open Government Licence – Ontario` | `on-oglo` | `https://www.ontario.ca/page/open-government-licence-ontario` | `ckan_on.json:1` |
| Manitoba | `OpenMB Information and Data Use License` | `mb-omb` | `https://manitoba.ca/asset_library/en/legal/OpenMB-Information-Data-Use-Licence.pdf` | `ckan_mb.json:1` |

Both grant the same thing, with attribution as the only condition:

- Manitoba: "The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive
  licence to use the Information, including for commercial purposes, subject to the terms below"
  (`openmb_licence.txt:8-10`); the condition is to "Acknowledge the source of the Information"
  (`openmb_licence.txt:19-21`), with a default attribution statement at `openmb_licence.txt:27-28`;
  version 1.0 at `openmb_licence.txt:82`.
- Ontario: the same grant sentence and the same single attribution condition, verbatim
  (`ogl_ontario_excerpt.txt:15-17,26-28`), default attribution statement at
  `ogl_ontario_excerpt.txt:31`, version 1.0 at `ogl_ontario_excerpt.txt:35`.

Three independent records of the Ontario licence agree: the CKAN record (`ckan_on.json:1`), the REST
layer's own `copyrightText` (`on_layer20.json:1`, printed at `inspect_ontario.out:65`), and the
embedded FGDB metadata, which carries
`<useLimit>…Open Government Licence – Ontario</useLimit>` in
`data/raw/ontario_forest_management_units/fgdb/FOREST_MANAGEMENT_UNIT_ESRI_EN.xml:180,185`.

`metadata/source-inventory.csv:37,38` recorded `Open Government Licence - Canada` for **both** rows.
Both are corrected in the companion metadata commit, each with the source's licence URL in its note.

---

## 6. Downloads — what was acquired, and the Manitoba service that cannot be queried

### Acquired payloads

| payload | bytes | sha256 | evidence |
| --- | --- | --- | --- |
| Ontario shapefile ZIP `formgmt_shapefile.zip` | 49,879,580 | `d977b8ccb2c318a58498a4ecedbba468df9f42dabf061d8b822c425c90c529ce` | `download_manifest.txt:7` |
| Ontario FGDB ZIP `formgmt_fgdb.zip` | 14,324,368 | `b7fb8d30bf377725f97a0236be04e2d2611e2e4410215d99794fb9a14e9f4384` | `download_manifest.txt:8` |
| Manitoba features JSON `manitoba_fmu_v6_features.json` | 12,162,211 | `a39bde7469a978b78d26a51a7c22d5c300d631248d0f42d8702b1d2f14214643` | `download_manifest.txt:9` |
| Ontario `aha_ahv.csv` | 85,413 | `f2f9be33841a78e0929110dd2233e6d117920557ad5b4b44d291395211b7f769` | `download_manifest.txt:10` |

Ontario vintage `LIO-2025-12-11` (`download_manifest.txt:12`). The three data payloads live in the
`data` submodule and are **not** committed here (`AGENTS.md:10-13`); the manifest records their size
and digest so the numbers above are checkable.

### Manitoba's recorded download does not work

The URL recorded at `metadata/source-reviews/manitoba_forest_management_boundaries.md:13` resolves to
an Open Canada record whose **only** resource is a tile MapServer (`ckan_mb.json:1`).

| finding | evidence |
| --- | --- |
| Service root reports `capabilities = "Map,TilesOnly,Tilemap"` | `mb_service.json:1` |
| `singleFusedMapCache = true`, tile format `PNG8` — a fused raster tile cache with **no Query capability** | `mb_service.json:1` |
| The layer stub returns no fields, no extent and no capabilities | `mb_layer2.json:1` |
| The WMS fallback returns the ArcGIS Online "Page Not Found" page, not a capabilities document | `mb_wms_caps.xml:1,4,27` |
| The layer query `/MapServer/2/query?where=1%3D1&returnCountOnly=true` returns the same ArcGIS Online "Page Not Found" HTML rather than JSON | the attempt's observation; no separate response artifact was saved, and the capability evidence above is what is committed |

The authoritative vector source is

```
https://services.arcgis.com/mMUesHYPkXjaFGfS/arcgis/rest/services/Manitoba_FMUs_Version_6/FeatureServer/1
```

with `capabilities: Query,Extract` and `maxRecordCount: 2000` (`mb_v6_layer1.json:1`; the service
itself at `mb_v6_fs.json:1`). The acquisition that produced the committed payload is
`download_manitoba.py:21-25,52-58`. `metadata/source-reviews/manitoba_forest_management_boundaries.md:32`
now records that the tile service is query-incapable and names this endpoint; the correction is in
the companion metadata commit.

---

## 7. The dimension trap — `aha_ahv.csv` is ha/yr, not ha

`data.ontario.ca` publishes `aha_ahv.csv`, which looks like the missing land base and is not.

| property | value | evidence |
| --- | --- | --- |
| Size / digest | 85,413 B, sha256 `f2f9be33…` | `download_manifest.txt:10`; `aha_ahv_shape.txt:4-5` |
| Header | `"Year","MUNO","Stat","Value1","unique_id"` | `ontario_aha_ahv.csv:1` |
| Data rows | 2,766 | `aha_ahv_shape.txt:7` |
| Distinct `MUNO` | 39 | `aha_ahv_shape.txt:8` |
| Years | 1996–2033 | `aha_ahv_shape.txt:9` |
| `Stat` values | `AHA`, `AHV` | `aha_ahv_shape.txt:10-11` |

**It holds annualized Available Harvest Area in ha/year.** MUNO 490 — Whiskey Jack Forest — reads
`5483.39990234375` (`ontario_aha_ahv.csv:25`, repeated at `ontario_aha_ahv.csv:27,357`), which the
Whiskey Jack 2024–2034 forest management plan states as "5,483 ha per year".

Dividing ha/yr by ha is dimensionally wrong, and because both numbers are plausible magnitudes it
would have produced a share that looks reasonable and is nonsense. Recorded here so the file is not
mistaken for a land base later.

---

## 8. Where per-unit land-base figures actually live

They exist, per unit, and they are **not open data** — they are in forest management plan PDFs:

| jurisdiction | document | figure |
| --- | --- | --- |
| Ontario | Kenora FMP | "577,234 ha of managed, Crown productive land base", of which "503,771 ha available for timber production" |
| Manitoba | FML 2 20-Year FMP, Table 10.1 "Managed (operable) Area" per FMU | FMU 801 = 739,634 ha; FMU 67 = 484,167 ha |
| Manitoba | FMLA #1 wood supply report | 430,364 ha harvestable land base |

No artifact for these is committed in this directory: they are documents, not datasets, and the
figures above are quoted from the documents named. Nothing in this repository carries them, and no
national layer can stand in for them.

---

## 9. Geometry note for future work — `rectangle_bounds_epsg3978` is not the raster's CRS

Each committed tile summary carries two different coordinate references:

| field | value | evidence |
| --- | --- | --- |
| `geometry.raster_crs` | `NAD_1983_Canada_Lambert`, `latitude_of_origin = 0` | `data/derived/ws4/tiled-30m/A24-ON-S11/inventory_summary.json:337` |
| `geometry.rectangle_bounds_epsg3978` | the tile rectangle, e.g. `(1089089.476, -401351.894, 1139089.476, -351351.894)` | `data/derived/ws4/tiled-30m/A24-ON-S11/inventory_summary.json:346-351` |

**The rectangle is in EPSG:3978 — the tile model's geometry CRS — not in the raster's own WKT.**
`raster_crs` is for raster window sampling only, never for geometry. The rule is written down in
`tile_footprint_check.py:32-38` and applied at `tile_footprint_check.py:45`.

Measured, per unit, over every tile of the province (`raster_wkt_trap.py`):

| unit | projected to EPSG:3978 | projected to the raster WKT | evidence |
| --- | --- | --- | --- |
| ON 490 Whiskey Jack Forest | 13 tiles intersect | **0** | `raster_wkt_trap.out:7-8` |
| ON 644 Kenora Forest | 14 tiles intersect | **0** | `raster_wkt_trap.out:12-13` |
| MB 67 Highrock Truck Haul Zone | 16 tiles intersect | **0** | `raster_wkt_trap.out:21-22` |
| MB 801 Nelson River | 16 tiles intersect | **0** | `raster_wkt_trap.out:26-27` |

The tile index is 444 Ontario and 284 Manitoba tiles (`raster_wkt_trap.out:2,16`), all declaring the
same raster CRS with `latitude_of_origin = 0` (`raster_wkt_trap.out:3-4,17-18`). The same units
intersect 13, 14, 16 and 16 tiles when the correct CRS is used, all of them measured
(`tile_footprint_check.out:7-17`, index sizes at `tile_footprint_check.out:1-5`).

So the boundary layers are usable for the **spatial** side of a share. They simply carry no land
base, which is the finding of this report.

---

## 10. Consequence

- **Neither Ontario nor Manitoba FMU layers can supply a harvestable share.** The failure is the
  absence of a land-base attribute — not the download, and not the licence.
- Do not derive a share from `SYS_AREA` (m² of polygon), from `AREA_HA` (ha of polygon), or from the
  forest envelope, which is an area and is **not** a THLB and **not** harvestable area
  (`notes/reports/ws4-national-envelope/REPORT.md:10-14`).
- The share remains an input each jurisdiction supplies from its own land-base determination.
- Nothing under `data/derived/ws4/tiled-30m/` and nothing under `/srv/shared-data/gep/ws4/` was
  modified by this work; every script here is read-only against the data.

---

## 11. Evidence committed in this directory

| file | role |
| --- | --- |
| `inspect_ontario.py`, `inspect_ontario.out` | layer, feature, CRS, extent and field listing for the shapefile, FGDB and REST deliveries, with the land-base screen |
| `area_attribute_test.py`, `area_attribute_test.out` | the equal-area test of `SYS_AREA` and `AREA_HA` against each polygon's own footprint |
| `download_manitoba.py` | the acquisition from the Version 6 FeatureServer, with the vintage date and the working endpoint |
| `parse_ckan.py` | the Open Canada licence/resource parser |
| `ckan_on.json`, `ckan_mb.json` | the two Open Canada records: licence title, id, URL and every resource |
| `on_layer20.json` | Ontario REST layer metadata, including `copyrightText` and the 19 fields |
| `mb_service.json`, `mb_layer2.json` | the query-incapable Manitoba tile service root and its layer stub |
| `mb_v6_fs.json`, `mb_v6_layer1.json`, `mb_v6_item.json` | the working Version 6 FeatureServer, its layer and its item |
| `mb_wms_caps.xml` | the ArcGIS Online "Page Not Found" body returned by the WMS fallback |
| `openmb_licence.txt`, `ogl_ontario_excerpt.txt` | the two licence texts, the Ontario one as a verbatim excerpt of the captured page |
| `ontario_aha_ahv.csv`, `aha_ahv_shape.txt` | the ha/yr file and its measured shape |
| `download_manifest.txt` | size and sha256 of every acquired payload |
| `tile_footprint_check.py`, `tile_footprint_check.out` | the boundary layers landing on the measured tiles, in the correct CRS |
| `raster_wkt_trap.py`, `raster_wkt_trap.out` | the CRS trap, measured both ways |

---

## 12. Note added 2026-12-14 — the plan-document route

**This report's result stands and is not retracted.** Neither Ontario's nor Manitoba's FMU layer
carries a land-base attribute; the failure is the absence of that attribute, not the download and
not the licence, and no number in this directory is a land base (§10).

The per-unit land-base figures do exist — in the forest management plans, not on the layers (§8).
`notes/reports/ws4-non-bc-harvestable-share/REPORT.md` demonstrates that route end to end for four
units: the plan quotations with page and table, the two sanity constraints, the reuse proofs, the
one footprint defect it quantifies, and the scale limit. Nothing in this report is changed by it;
this section is a pointer only.
