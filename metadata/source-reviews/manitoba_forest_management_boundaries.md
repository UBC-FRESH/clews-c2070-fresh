# Source Review: manitoba_forest_management_boundaries

**Reviewed:** 2026-08-05
**Status:** ✅ ACCEPTED
**Priority:** high

## Publisher & License
- **Publisher:** Manitoba Environment and Climate Change (via Open Government Portal)
- **License:** Open Government Licence - Canada
- **Access mode:** ESRI REST (no direct download package observed)

## Source URL
- Open Canada: `https://open.canada.ca/data/en/dataset/1cb5bcc6-2858-cd68-54f0-8087c2f48e2d`

## Available Resources
| Format | Name |
|--------|------|
| ArcGIS GeoService | ArcGIS GeoService |
| HTML | Original metadata (link to Manitoba source) |

## Coverage
- **Spatial:** Manitoba
- **Temporal:** 2021 boundaries
- **Format:** Vector polygons (ArcGIS tiles)

## Modelled Use
- Forest section, FMU, provincial forest, and forest management license area boundaries for Manitoba
- Supply-node spatial unit boundaries for Manitoba
- Authoritative 2021 vintage for MB

## Notes
- No direct GIS download package found on Open Canada page — only ArcGIS tile service, and **that service is query-incapable**: the service root reports `capabilities = "Map,TilesOnly,Tilemap"` with `singleFusedMapCache = true` (a fused PNG8 raster tile cache), so it cannot return polygons or attributes
- The authoritative vector source is `https://services.arcgis.com/mMUesHYPkXjaFGfS/arcgis/rest/services/Manitoba_FMUs_Version_6/FeatureServer/1` (`capabilities: Query,Extract`, `maxRecordCount: 2000`)
- Original Manitoba source may have downloadable GDB/SHP
- OGL Canada compatible with commercial use
- Tiles accessible via ArcGIS REST; consider extracting snapshots for DataLad archive
