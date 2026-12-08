# THLB and operability source review — 13 provinces and territories

## Provenance

| Field | Value |
| --- | --- |
| Review date | 2026-12-08 |
| Performed by | **external research** (read-only research agent, delegation `hon-pink-bobolink`, session `ses_da8d56b4cffekzzr4EH5mfArzY`), 2026-12-08T19:38:58Z–19:44:03Z |
| Requested for | P10.2 (child issue #45), backbone **G2** — THLB and operability |
| Governing record | `notes/adr/0011-p10-g2-land-base.md` (status **proposed — requires maintainer approval**; not accepted) |
| Planning surface | `planning/p10-national-estate-supply-grade.md` §2.2, §3.2, §6 |
| Research status | **timeout after delivering findings.** The findings below are complete as delivered; the agent terminated at its time limit before writing a closing summary. |
| Verification posture | Every `[GAP]` marker in this document is a **real unresolved verification** carried forward from the research. No `[GAP]` is resolved by assumption, and none may be treated as resolved by any downstream reader. |
| Scope | Documentation and metadata only. No dataset, factor, area, or code behaviour is changed by this document. |

This review is the evidence base for the P10.2 deliverable "THLB/operability
source inventory covering all 13 provinces and territories". It does not
authorize ingestion of any source named here.

### Research interpretation of the verdict vocabulary

`usable_open` = jurisdiction-defined legal THLB **and** open redistributable
licence. `open_but_not_legal_thlb` = open inventory with a
productive/harvestable proxy field. CASFRI itself is **not** a downloadable
open THLB layer: it ships the schema/translations only and states inventories
are not provided due to per-jurisdiction licensing; `PRODUCTIVITY_TYPE =
HARVESTABLE` exists only after harmonizing source inventories
([CASFRI GitHub](https://github.com/CASFRI/CASFRI);
[specification](https://github.com/CASFRI/CASFRI/blob/master/documentation/specifications/README.md);
[public datasets list, 2021-06-17](https://casfri.github.io/CASFRI/data.html)).

## 1. The 13-jurisdiction table

| Jurisdiction | Publisher / dataset | Signal field | Format | Vintage | Coverage | Licence (exact) | Access URL | Legal THLB or proxy | Verdict | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **BC** | BC Forest Analysis & Inventory Branch — Provincial THLB–Timber Supply Review Compilation; also Provincial Proxy THLB | `thlb_fact` 0–1 contribution | FGDB via FTP / Warehouse custom download | TSR vintages up to ~15 yrs old; lineage updates to Jun 2024 | TSA coverage; most area-based tenures excluded | **Access Only** — "reproduction or distribution is not permitted without written permission" ([BC licence guidance](https://bcgov.github.io/data-publication/pages/dps_licences.html)) | [Provincial THLB catalogue](https://catalogue.data.gov.bc.ca/dataset/provincial-timber-harvesting-land-base-thlb-timber-supply-review-compilation); [Proxy THLB](https://catalogue.data.gov.bc.ca/dataset/provincial-proxy-timber-harvesting-land-base-proxy-thlb-) | **Legal THLB** (official, Chief Forester AAC basis) + proxy variant | `access_restricted` | High |
| **AB** | Alberta Forestry & Parks — Alberta Vegetation Inventory (AVI) Crown | No verified `HARVESTABLE`/`PRODUCTIVE` field (CASFRI: AB source does not classify alpine/non-productive types → `UNKNOWN_VALUE`) | FGDB ZIP, direct download | photo years 1987–2019 | ~1:20,000; Crown/Green Area. "Area available for timber harvest" is a statistics PDF series (to 2016), **not a layer** | Open Government Licence – Alberta | [AVI Crown direct FGDB](https://extranet.gov.ab.ca/srd/geodiscover/srd_pub/biota/AlbertaVegetationInventoryCrown.zip); [catalogue](https://open.alberta.ca/dataset/gda-3dbcfa02-e97a-4059-9414-1ed8e0700e80) | Neither — open inventory, no harvestable signal verified `[GAP: field]` | `none_found` | Medium |
| **SK** | Saskatchewan Ministry of Environment — Enhanced FRI: Forest Stands + Land Class | `LC` GEN/RAW, 11 types, also in stands vector | Vector polygons (0.5 ha min) + GeoTIFF rasters 10–20 m | updated 2025–2026 portal records | boreal plains / forest fringe | Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0) | [FRI hub](https://environment-saskatchewan.hub.arcgis.com/pages/forest-resource-inventory~d7421d268fc74630b40674b208fa49a5); [Forest Stands GeoHub](https://geohub.saskatchewan.ca/datasets/b2dc3b36e04647b0a09c65d876137f05_0) | Proxy (land class + gross merchantable volume); code→harvestable mapping `[GAP]` | `open_but_not_legal_thlb` | Medium |
| **MB** | Manitoba — FRI/FLI via Manitoba Land Initiative / Lands Initiative web portal | exact harvestable field `[GAP]` | GDB/shapefile via MLI (CASFRI MB08: open access) | FRI photo years 1970–1997; FLI 1998–2013 in CASFRI metadata | "green zone" coverage | OpenMB Information and Data Use License (verified for GeoPortal MB forest datasets; FRI-specific licence `[GAP]`) | [MLI forestry](https://mli.gov.mb.ca/forestry/index.html) | Proxy only | `open_but_not_legal_thlb` | Low |
| **ON** | Ontario MNRF — Forest Resources Inventory Packaged Products / Term 2 | `POLYTYPE=FOR` productive; `FORMOD=RP` production vs `PF` protection-excluded; site class `OSC/USC=4` = protection | Per-FMU packaged products via web/ArcGIS | Term 2 2018–2028 (record updated 2022-06-15); Packaged v2 covers 2001–2004 data | per-FMU | Open Government Licence – Ontario | [FRI Packaged Products](https://data.ontario.ca/en/dataset/forest-resources-inventory-packaged-products); [Term 2](https://data.ontario.ca/dataset/forest-resources-inventory-term-2-t2-2018-2028); [FRI tech spec (FORMOD)](https://www.ontario.ca/files/2025-05/fim-tech-spec-forest-resources-inventory.pdf) | Proxy/classification (jurisdiction-assigned production forest, **not** a legal THLB polygon) | `open_but_not_legal_thlb` | High |
| **QC** | MRNF Direction des inventaires forestiers — Ecoforest map / 4th inventory results | cover type, merchantable-volume compilations, slope classes. **MÉRIS is not a THLB/register**: *Modèle d'évaluation de la rentabilité des investissements sylvicoles*, a stump-to-market financial-profitability simulator using tarification zones and stem inventories ([MRNF MÉRIS method, 2019](https://encheres.forets.gouv.qc.ca/media/50085/methode_af_meris.pdf)) | GPKG/FGDB + WMS | 4th inventory 2001–2018 (complete 2018); current map rolls annually | southern Quebec | Attribution (CC-BY 4.0) | [Données Québec ecoforest dataset](https://www.donneesquebec.ca/recherche/dataset/resultats-d-inventaire-et-carte-ecoforestiere_4eme); [Forêt ouverte](https://www.foretouverte.gouv.qc.ca) | Proxy only (slope/cover/volume can derive operability; no THLB layer verified) | `open_but_not_legal_thlb` | Medium |
| **NB** | NB Natural Resources — Forest (FO) layer + Crown Forest Management Plan Harvest Blocks | productive/harvestable field name `[GAP]` | GeoJSON/Shapefile/WFS (Socrata, GeoNB) | Forest layer updated annually; harvest blocks are 2012-plan vintage (planned blocks 2012–2016 / 2017–2022) | Crown land (WO/WL/NF province-wide companions) | Open Government Licence – New Brunswick | [Forest (Open Canada record)](https://open.canada.ca/data/en/dataset/9c38e7b9-c3b5-a394-e60a-b145b9ee31eb); [NB forestry downloads](https://www2.gnb.ca/content/gnb/en/departments/erd/open-data/forestry.html) | Proxy only (inventory + dated planned blocks, not legal THLB) | `open_but_not_legal_thlb` | Medium |
| **NS** | Nova Scotia Lands & Forestry — Forest Inventory | `FOR_NON`/`LNDCLASS` forest; `SITE_SW`/`SITE_HW` site capability m³/ha/yr; `TOTMRVOL` merchantable volume | Shapefile by county / Socrata API | Cycles 2–4 + updates; photography 1992–present | all counties | Open Government Licence – Nova Scotia | [NS Forest Inventory downloads](https://novascotia.ca/natr/forestry/gis/dl_forestry.asp); [data.novascotia.ca](https://data.novascotia.ca/Lands-Forests-and-Wildlife/Forest-Inventory/c8ai-fjbt) | Proxy (site capability + merchantable volume; no `HARVESTABLE` flag verified) | `open_but_not_legal_thlb` | Medium |
| **PE** | PEI — EFI2020 Enhanced Forest Inventory | `bamerch`, `gtv`, `tphmerch` merchantable metrics from 2020 LiDAR | ArcGIS FeatureServer / shapefile, GeoJSON, CSV | LiDAR summer 2020; plots 2020–2021 | province-wide | OGL-PEI per PEI Hub **`[GAP/conflict: CUDC record says "License not specified"]`** | [PEI Hub EFI2020](https://peihub.com/datasets/efi2020); [FeatureServer layer](https://gis.princeedwardisland.ca/server/rest/services/Hosted/EFI2020/FeatureServer/0) | Proxy only (merchantable metrics; older inventories via PEI GIS catalogue) | `open_but_not_legal_thlb` | Low |
| **NL** | NL Forestry, Agriculture & Lands — FAL Land Cover, Newfoundland / Labrador | forest inventory stratum; exact productivity field `[GAP]`; CASFRI NL02 = `OPEN_ACCESS`/`UNRESTRICTED` | Feature Service (GeoHub) | service updated 2025-10-31 | island + Labrador extents | Newfoundland and Labrador Open Government Licence (verified on GeoHub harvest records; Land-Cover-specific licence `[GAP]`) | [GeoHub datasets](https://geohub-gnl.hub.arcgis.com/datasets); [NL GIS](https://www.gov.nl.ca/fal/gis/) | Proxy only | `open_but_not_legal_thlb` | Low |
| **YT** | Government of Yukon (Geomatics / Forest Management) — Vegetation Inventory 5k & 40k | Leading Species, Land Cover; `Forested` layer 21 / `Non-Forested` 22 | Shapefile / ArcGIS REST | 5k = 2013–14 (imagery 2007 & 2012); 40k = 1987–2002 + softcopy updates | 5k = southcentral + Haines Junction only; 40k = territory-wide | Open Government Licence - Yukon | [5k Leading Species](https://open.yukon.ca/data/vegetation-inventory-5k-leading-species); [40k inventory](https://open.yukon.ca/data/vegetation-inventory-40k) | Proxy only | `open_but_not_legal_thlb` | Medium |
| **NT** | GNWT Environment & Climate Change — Forest Vegetation Inventory (FVI NT03/NT04) | `DIRECT_CONTACT`, `REQUIRES_AGREEMENT`, `RESTRICTED` in CASFRI; CASFRI: AB & NWT "available on request". Portal offers only Regenerating Stand Inventory + Ecological Land Classification | GDB shapefile via email/temp transfer (NT03/NT04) | management inventory | Mackenzie Valley / Dehcho / South Slave (~40,000 km² at 1:20k–1:40k) | Open Government Licence Northwest Territories (portal datasets only, **not** FVI) | [GNWT Open Data (RSI/ECL)](https://opendata.gov.nt.ca/dataset/?tags=forestry); [inventory/analysis](https://www.gov.nt.ca/ecc/en/services/forest-resources/inventory-and-analysis) | Legal/proxy FVI exists but request-gated; 2026 Zenodo derivative of ENR file-transfer layer (`SI_50≥8`, crown ≥30% "productive") has `[GAP: redistribution licence]` — **not counted** | `access_restricted` | High |
| **NU** | No publisher found | n/a | n/a | n/a | mostly treeless; no recorded commercial harvest (FAO IPC Canada report); NFI/SCANFI explicitly extrapolate Arctic zone | n/a | n/a | None | `none_found` | Medium |

### Key caveats carried with the table

- **BC VRI caveat.** BC has an open (OGL-BC) Vegetation Resource Inventory, and
  CASFRI notes BC VRI carries separate harvestable-land-base attributes
  ([CASFRI spec](https://github.com/CASFRI/CASFRI/blob/master/documentation/specifications/README.md);
  CASFRI metadata BC08+ `OPEN_ACCESS`/`OPEN_WITH_ACKNOWLEDGMENT`, licence URL
  OGL-BC). The exact VRI field name was **not verified in this pass** `[GAP]` —
  if confirmed, BC gains an `open_but_not_legal_thlb` VRI proxy row, but the
  **legal** TSR THLB remains Access Only.
- **CASFRI vs current portals.** CASFRI metadata conflicts with current
  portals for AB (AB29/AB34 `REQUIRES_AGREEMENT` historically "request via
  email + signed licence", vs current OGL-Alberta direct FGDB zip) and NB
  (NB02 `REQUIRES_AGREEMENT` vs NB03 `OPEN_WITH_ACKNOWLEDGMENT`; current
  GeoNB/Socrata publishes under OGL-NB). Current publisher portals were treated
  as primary.
- **Research recommendation.** Do not ingest any "THLB" field as legal THLB
  except BC TSR (which needs written permission to redistribute). For a
  pan-Canadian open backbone, use ON `FORMOD=RP` and SK Land Class as the
  strongest jurisdiction-assigned proxies; treat all other rows as
  derive-your-own-proxy inventories requiring field-level verification before
  use.

## 2. Verdict summary

| Verdict | Count | Jurisdictions |
| --- | ---: | --- |
| `usable_open` | **0** | — |
| `access_restricted` | 2 | BC, NT |
| `open_but_not_legal_thlb` | 9 | SK, MB, ON, QC, NB, NS, PE, NL, YT |
| `none_found` | 2 | AB, NU |
| **Total** | **13** | all provinces and territories |

- **Zero `usable_open` jurisdictions.** The only verified legal THLB (BC) is
  **Access Only**, not redistributable. Proxy-only (no legal THLB, nothing open
  beyond inventory): AB (no signal verified), QC, NB, NS, PE, NL, YT, SK, ON,
  and MB [Low].
- `access_restricted`: BC (legal THLB, Access Only) and NT (FVI on
  request/agreement).
- `none_found`: NU outright; AB for the harvestable/operability signal
  specifically (open AVI inventory exists, but no harvestable field verified).

**The load-bearing finding for backbone G2: under open-data-only, no legal THLB
is usable in any jurisdiction.** That is what makes the recorded default in
`notes/adr/0011-p10-g2-land-base.md` — a documented operable proxy,
`legal_thlb = false`, never labelled THLB — evidence-backed rather than a
preference.

## 3. Strongest open proxies

- **ON `FORMOD=RP`** — jurisdiction-assigned production forest, protection
  forest (`PF`) excluded, under Open Government Licence – Ontario. Confidence
  High. It is a classification, **not** a legal THLB polygon.
- **SK Land Class** — Enhanced FRI `LC` GEN/RAW, 11 types, also carried in the
  stands vector, under the Government of Saskatchewan Standard Unrestricted
  Use Data License (Version 2.0). Confidence Medium. The code→harvestable
  mapping is **`[GAP]`** and must be verified at field level before use.

**Everything else in the table is an inventory from which a proxy must be
derived**, and requires field-level verification before use. No proxy derived
from these sources may be labelled THLB.

## 4. Not usable — access-restricted sources

| Source | Reason | Exact licence wording quoted by the research |
| --- | --- | --- |
| **BC — Provincial THLB–Timber Supply Review Compilation** (and Provincial Proxy THLB) | The only verified **legal** THLB in Canada is published **Access Only**. It is not redistributable, so it cannot enter an open-data-only pipeline. | **"reproduction or distribution is not permitted without written permission"** — [BC licence guidance](https://bcgov.github.io/data-publication/pages/dps_licences.html) |
| **NT — Forest Vegetation Inventory (FVI NT03/NT04)** | The inventory is request-gated: CASFRI records `DIRECT_CONTACT`, `REQUIRES_AGREEMENT`, `RESTRICTED` for these cycles, and CASFRI states AB & NWT are "available on request". Delivery is GDB shapefile via email/temp transfer. The OGL-NWT applies to **portal datasets only, not FVI**. | Licence recorded by the research as "Open Government Licence Northwest Territories (portal datasets only, not FVI)". No verbatim restriction wording was quoted by the research for FVI; the restriction is recorded as CASFRI access-tier codes (`DIRECT_CONTACT`, `REQUIRES_AGREEMENT`, `RESTRICTED`) and the phrase "available on request". |

The NT 2026 Zenodo derivative of the ENR file-transfer layer (`SI_50≥8`, crown
≥30% "productive") is **excluded from the open counts**: its redistribution
licence is `[GAP]` and unverified.

## 5. Gaps and uncertainties — preserved, not resolved

Every item below is unresolved as delivered by the research. Nothing here may
be closed by assumption.

- **Exact source field names / code values unverified `[GAP]`** for: SK Land
  Class codes, MB FRI/FLI, NB Forest, NL Land Cover stratum/productivity, and
  the BC VRI harvestable attribute name. Flagged per-row above rather than
  assumed.
- **PEI licence conflict `[GAP/conflict]`**: the PEI Hub records OGL-PEI while
  the CUDC record says "License not specified". Unresolved.
- **CASFRI caveat**: CASFRI ships **schema/translations only**; the inventories
  themselves are **not provided due to per-jurisdiction licensing**.
  `PRODUCTIVITY_TYPE = HARVESTABLE` exists only after harmonizing source
  inventories. CASFRI is therefore not a downloadable open THLB layer.
- **NT Zenodo derivative** (DOI `10.5281/zenodo.20390000`, 2026):
  licence/redistribution rights unverified — **excluded from open counts**.
- **CASFRI `inventory_metadata.csv` was truncated in fetch** (rows after NT04
  not read); ON/QC/SK/PE/YT tiers were instead verified from publisher
  portals/specs directly.
- **MB FRI-specific licence `[GAP]`**: OpenMB Information and Data Use License
  was verified for GeoPortal MB forest datasets, not for the FRI product itself.
- **NL Land-Cover-specific licence `[GAP]`**: the NL Open Government Licence was
  verified on GeoHub harvest records, not on the Land Cover product itself.
- **AB `[GAP: field]`**: no `HARVESTABLE`/`PRODUCTIVE` field verified in AVI
  Crown; CASFRI records that the AB source does not classify alpine /
  non-productive types → `UNKNOWN_VALUE`. The "Area available for timber
  harvest" statistics series is a PDF series to 2016, not a layer.
- **NT `[GAP: redistribution licence]`** on the Zenodo derivative, as above.
- **Research process note**: one websearch batch hit HTTP 429 (Ontario initial
  query); retried successfully via targeted searches. The research agent
  reached its time limit after delivering these findings.

## 6. Research source URLs

URLs cited by the research itself, in the order first used:

- CASFRI framework — <https://github.com/CASFRI/CASFRI>
- CASFRI specification — <https://github.com/CASFRI/CASFRI/blob/master/documentation/specifications/README.md>
- CASFRI public datasets list (2021-06-17) — <https://casfri.github.io/CASFRI/data.html>
- CASFRI `inventory_metadata.csv` — <https://raw.githubusercontent.com/CASFRI/CASFRI/master/metadata/inventory_metadata.csv>
- BC licence guidance (Data Publication Services) — <https://bcgov.github.io/data-publication/pages/dps_licences.html>
- BC Provincial THLB–TSR Compilation catalogue — <https://catalogue.data.gov.bc.ca/dataset/provincial-timber-harvesting-land-base-thlb-timber-supply-review-compilation>
- BC Provincial Proxy THLB catalogue — <https://catalogue.data.gov.bc.ca/dataset/provincial-proxy-timber-harvesting-land-base-proxy-thlb->
- AB AVI Crown direct FGDB ZIP — <https://extranet.gov.ab.ca/srd/geodiscover/srd_pub/biota/AlbertaVegetationInventoryCrown.zip>
- AB AVI Crown catalogue — <https://open.alberta.ca/dataset/gda-3dbcfa02-e97a-4059-9414-1ed8e0700e80>
- SK Forest Resource Inventory hub — <https://environment-saskatchewan.hub.arcgis.com/pages/forest-resource-inventory~d7421d268fc74630b40674b208fa49a5>
- SK Forest Stands GeoHub — <https://geohub.saskatchewan.ca/datasets/b2dc3b36e04647b0a09c65d876137f05_0>
- MB Manitoba Land Initiative forestry — <https://mli.gov.mb.ca/forestry/index.html>
- ON FRI Packaged Products — <https://data.ontario.ca/en/dataset/forest-resources-inventory-packaged-products>
- ON FRI Term 2 (T2 2018–2028) — <https://data.ontario.ca/dataset/forest-resources-inventory-term-2-t2-2018-2028>
- ON FRI technical specification (`FORMOD`) — <https://www.ontario.ca/files/2025-05/fim-tech-spec-forest-resources-inventory.pdf>
- QC MRNF MÉRIS method (2019) — <https://encheres.forets.gouv.qc.ca/media/50085/methode_af_meris.pdf>
- QC Données Québec ecoforest dataset (4th inventory) — <https://www.donneesquebec.ca/recherche/dataset/resultats-d-inventaire-et-carte-ecoforestiere_4eme>
- QC Forêt ouverte — <https://www.foretouverte.gouv.qc.ca>
- NB Forest layer (Open Canada record) — <https://open.canada.ca/data/en/dataset/9c38e7b9-c3b5-a394-e60a-b145b9ee31eb>
- NB forestry open-data downloads — <https://www2.gnb.ca/content/gnb/en/departments/erd/open-data/forestry.html>
- NS Forest Inventory downloads — <https://novascotia.ca/natr/forestry/gis/dl_forestry.asp>
- NS Forest Inventory on data.novascotia.ca — <https://data.novascotia.ca/Lands-Forests-and-Wildlife/Forest-Inventory/c8ai-fjbt>
- PEI Hub EFI2020 — <https://peihub.com/datasets/efi2020>
- PEI EFI2020 FeatureServer layer — <https://gis.princeedwardisland.ca/server/rest/services/Hosted/EFI2020/FeatureServer/0>
- NL GeoHub datasets — <https://geohub-gnl.hub.arcgis.com/datasets>
- NL FAL GIS — <https://www.gov.nl.ca/fal/gis/>
- YT Vegetation Inventory 5k Leading Species — <https://open.yukon.ca/data/vegetation-inventory-5k-leading-species>
- YT Vegetation Inventory 40k — <https://open.yukon.ca/data/vegetation-inventory-40k>
- NT GNWT Open Data (forestry tags) — <https://opendata.gov.nt.ca/dataset/?tags=forestry>
- NT forest resources inventory and analysis — <https://www.gov.nt.ca/ecc/en/services/forest-resources/inventory-and-analysis>
- NT Zenodo derivative — DOI `10.5281/zenodo.20390000` (2026); redistribution
  licence unverified `[GAP]`, excluded from open counts.
- FAO IPC Canada report — cited by the research for NU (no commercial harvest
  recorded); **no URL was supplied by the research**.

## 7. How this document is used

- It is the source inventory deliverable of P10.2 (§2.2 first checklist item,
  §3.2 first acceptance criterion, §6 deliverable) in
  `planning/p10-national-estate-supply-grade.md`.
- It supports, and does not replace, the decision record
  `notes/adr/0011-p10-g2-land-base.md`, which remains **proposed — requires
  maintainer approval**.
- No source named here is ingested by this document. No dataset, factor, area,
  or code behaviour changes.
- No `[GAP]` may be resolved without a new verification pass against the
  publisher of record.
