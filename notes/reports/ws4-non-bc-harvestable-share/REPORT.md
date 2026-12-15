# P10 — a harvestable share is obtainable for a non-BC jurisdiction, from open forest management plans

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — a non-BC harvestable share |
| Branch | `feature/p10-national-estate-supply-grade` |
| Units | Ontario Kenora (MU 644); Ontario Whiskey Jack (MU 490); Manitoba FMU 801; Manitoba FMU 67 |
| Result | **positive** — four shares, from plan documents, no login and no approval gate |
| Land base | each unit's own published available-for-harvest area, in hectares, quoted from the plan |
| Denominator | the national forest envelope inside the unit polygon |
| Evidence label | `model_estimate` context; the envelope is an area, and no number here is a supply figure |

> **The forest envelope is not a THLB and is not harvestable area.** It is an area: where SCANFI says
> forest is, less what is legally removed. The harvestable share is an **input** supplied by each
> jurisdiction from that jurisdiction's own land-base determination, and is never derived from
> national layers (`notes/reports/ws4-national-envelope/REPORT.md:10-14`). Nothing in this directory
> is a supply number, and no number here may be read as a land base.

> **Citation convention.** `file:line` without a prefix is relative to **this directory**
> (`notes/reports/ws4-non-bc-harvestable-share/`). Paths that name another directory are written out
> in full. The four per-unit measurement payloads are single-line documents, so
> `results/<UNIT>.json:1` cites the whole payload. Plan documents are cited by printed page and, in
> brackets, by PDF page of the payload identified in `download_manifest.txt`.

---

## HEADLINE

| | |
| --- | --- |
| **A harvestable share is obtainable for a non-BC jurisdiction, for 4 units, from open publicly-downloadable forest management plan documents.** | Each document was fetched with a plain HTTPS GET — no login, no approval gate (`download_manifest.txt:6-7,10-17`) |
| Ontario Kenora (MU 644) | land base 503,771 ha ÷ envelope 543,357.09 ha = **0.9271** (`report.json:302,295,338`) |
| Ontario Whiskey Jack (MU 490) | 196,134 ha ÷ 767,884.55 ha = **0.2554** (`report.json:196,189,234`) |
| Manitoba FMU 801 | 739,634 ha ÷ 1,065,786.50 ha = **0.6940** (`report.json:100,93,118`) |
| Manitoba FMU 67 | 484,167 ha ÷ 1,105,803.09 ha = **0.4378** (`report.json:45,38,62`) |
| Both sanity constraints pass | every land base is inside its envelope (`report.json:2`); three of the four shares sit inside BC's measured THLB÷envelope span 0.0449–0.9022, Kenora 0.0249 above the top (`report.json:4-7,9-14,338`) |
| The exceeds-the-envelope check does real work | every figure one step broader fails it — 1.0623, 1.0337, 2.0926, 1.0112 (`report.json:260,280,255,78`) |
| The dimension trap was avoided | Ontario's open `aha_ahv.csv` is ha/yr and m³/yr, 1996–2033, and is never used (`notes/reports/ws4-non-bc-landbase-attempt/aha_ahv_shape.txt:6-11`) |
| Reuse is proven, not asserted | tiles a unit covers entirely reproduce the national per-tile envelope to 1.11e-8 and 1.25e-11 (`report.json:333,57`) |
| One real footprint defect, quantified | 255,125.7 ha (20.81 %) of the Kenora polygon lies outside every committed Ontario subcell polygon (`coverage_gap_ON-644.json:31,35`) |
| The limit, stated plainly | reproducible as a *procedure*, not at scale without hand work: roughly a hundred document extractions, and three different land-base definitions (§9) |

---

## 1. What was measured

### 1.1 The denominator — the national envelope, unchanged

The denominator is the national forest envelope inside the unit polygon, with the national
definition and no local variation (`measure_unit.py:5-11`):

```
envelope = SCANFI treed pixel (landcover classes 5/6/7)
           minus CPCAD protected and conserved areas
           minus Map of Forest Management in Canada classes 20/31/32/33/40/50
```

restricted to the pixels whose centre falls inside the management-unit polygon
(`measure_unit.py:12,499`). Nothing is re-implemented: the pixel-centre grid, the per-pixel
four-corner equal-area shoelace, the CRS handling, the CPCAD burn, the Map of Forest Management
sampler and the subcell reconstruction are all called from the national modules
(`measure_unit.py:13-20`); the only local addition is one extra pixel-centre mask, the unit
polygon, applied on top of the committed subcell mask (`measure_unit.py:19-20,499`).

The reported denominator is the **direct whole-polygon measurement in one window**, which covers
100 % of the unit polygon by construction (`report.json:39,94,190,296`; `measure_gap_envelope.py:180-186`).
The tile-model sum over the unit's tiles, plus the measured coverage gap where the tile model does
not reach, is the cross-check that the national footprint reproduces it (§7.2).

### 1.2 The numerator — why these four figures

Each numerator is the closest published analogue of BC's THLB: **the area the plan itself says is
available for harvest after its own reserves, exclusions and operability rules.**

| unit | numerator, as the plan names it | ha | source |
| --- | --- | ---: | --- |
| ON-644 Kenora | "Area of managed Crown forest available for timber production" | 503,771 | `report.json:303-304` |
| ON-490 Whiskey Jack | "Area of managed Crown forest available for timber production" | 196,134 | `report.json:197-198` |
| MB-801 | "Managed (operable) Area in the FML 2 forest model" | 739,634 | `report.json:101-102` |
| MB-67 | "Managed (operable) Area in the FML 2 forest model" | 484,167 | `report.json:46-47` |

Broader published figures — managed Crown productive area, total production forest, total Crown
area, the model's total area, the gross section area, the layer's own area attributes — are
recorded alongside every numerator and are **not** used (§5). All four documents state hectares;
no acres appear and no conversion is applied anywhere.

---

## 2. The four shares

| unit | land base (ha) | envelope (ha) | share | tiles measured | tile-model coverage of the polygon |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ontario Kenora (MU 644) | 503,771 | 543,357.09 | **0.927145** | 14 | 0.791920 |
| Ontario Whiskey Jack (MU 490) | 196,134 | 767,884.55 | **0.255421** | 13 | 0.999694 |
| Manitoba FMU 801 | 739,634 | 1,065,786.50 | **0.693980** | 16 | 1.000001 |
| Manitoba FMU 67 | 484,167 | 1,105,803.09 | **0.437842** | 16 | 0.999983 |

Land base and envelope from `report.json:302,295` (ON-644), `:196,189` (ON-490), `:100,93` (MB-801),
`:45,38` (MB-67); shares at `:338`, `:234`, `:118`, `:62`; tile counts at `:340`, `:236`, `:120`,
`:64`; coverage at `:293`, `:187`, `:91`, `:36`. The share is the land base divided by the
**whole-polygon** envelope, never by the tile-model sum (`report_units.py:101-106`); the tile-model
coverage column is how much of the unit polygon the committed tile model reaches, and the
difference is the footprint defect of §8.

---

## 3. Sources, with the quotations

### 3.1 Ontario Kenora (MU 644)

**Document.** *Forest Management Plan for the Kenora Forest*, 2022–2032, **FINAL PLAN** — plan
text (title page, PDF p.1: "FINAL PLAN"; "Sustainable Forest Licence #550400, Management Unit
#644"; "Miisun Integrated Resource Management Company on behalf of Miitigoog LP"; "for the 10-year
period from April 1, 2022 to March 31, 2032"). The plan's own SFL number, 550400, is the licence
number the Ontario boundary layer carries for this unit (that layer is in the data submodule and is
not committed here). Hosted at `miisun.ca`
(`download_manifest.txt:10`).

**Quotation — plan text, printed p.27 (PDF p.38), §2.0 "Managed, Crown Forest":**

> "There are 577,234 ha of managed, Crown productive land base on the Kenora Forest, which includes
> of 503,771 ha available for timber production."

(The plan's own wording, "which includes of", is quoted verbatim.)

**Same page, Table 3 "Summary of Available and Unavailable Plan Forest Unit Area from FMP-3":**
`TOTAL  Unavailable 73,463  Available 503,771  100 %`.

**Tables document, Table FMP-3 "Page 3 of 3" (Tables PDF p.9)** — `Total All Forest Units`:
Protection Forest **15,570.8** ha, Unavailable **57,892.2** ha, Available **503,770.8** ha;
`Total Production Forest: 561,662.9`; `Total Productive Forest: 577,233.8`. The table's note reads
"Unavailable includes 230 ha Small area, and 57,662 estimated slope-based riparian area (total of
57,892 ha)."

The numerator used is the 503,771 ha of the plan text and Table 3, which the FMP-3 table carries to
one decimal as 503,770.8 (`report.json:304`). The plan's own objective-achievement table (printed
p.405, PDF p.416) carries the same indicator, "(6a) Area of Managed Crown forest available for
timber production (ha)", at 503,772 ha for plan start and at a **revised** plan start of 469,447 ha
"due to increased reserve area"; the revised figure is recorded as an alternative and not used
(`report.json:272-276,326-327`).

### 3.2 Ontario Whiskey Jack (MU 490)

**Document.** *Whiskey Jack Forest 2024-2034 FMP*, plan text and tables, hosted at `miisun.ca`
(`download_manifest.txt:12-13`). The plan text records that both this unit and Kenora are managed
by Miisun Integrated Resource Management Company (printed p.27, PDF p.36).

**Quotation — plan text, printed p.27 (PDF p.36):**

> "There are 738,249 ha of Managed, Crown productive land base on the Whiskey Jack Forest, which
> includes of 196,134 ha available for timber production."

**Tables document, Table FMP-3 "Page 5 of 20" (Tables PDF p.7)** — `Total All Forest Units`:
Protection Forest **3,920.3** ha, Unavailable **538,194.5** ha, Available **196,133.8** ha;
`Total Production Forest: 734,328.3`; `Total Productive Forest: 738,248.6`. The table's note reads
"Unavailable includes all of SMZA and CAR1 strategic management zones (MgRes, 507,249 ha),
estimated reserves (EstRes, 26,416 ha), and Production Forest islands (Islnd, 4,530 ha)."
(`report.json:225`)

### 3.3 Manitoba FMU 801 and FMU 67

**Document.** *Forest Management Licence No. 2 20-Year Forest Management Plan*, 2025-06-30, Part 2
Analysis and Modelling, prepared by Nisokapawino Forestry Management Corporation; hosted at
`gov.mb.ca/sd/eal/registries/3094.8/fmp2.pdf` (`download_manifest.txt:15`).

**Table 10.1, printed p.11 (PDF p.26)** — "Productive forest area classified as either managed
(operable) or unmanaged (inoperable) within the forest model for each forest management unit
(FMU)":

| Forest Section | FMU | Managed Area (ha) | Unmanaged Area (ha) | Total Area (ha) |
| --- | --- | ---: | ---: | ---: |
| Saskatchewan River | 50 | 40,698 | 53,298 | 93,996 |
| Saskatchewan River | 53 | 156,212 | 50,779 | 206,991 |
| Saskatchewan River | 57* | 19,736 | 22,964 | 42,700 |
| Saskatchewan River | 58 | 154,454 | 122,798 | 277,252 |
| Saskatchewan River | 59 | 126,367 | 64,331 | 190,698 |
| Highrock | 60** | 0 | 108,938 | 108,938 |
| Highrock | 67 | **484,167** | 284,990 | 769,157 |
| Highrock | 68 | 108,904 | 168,637 | 277,541 |
| Highrock | 69 | 329,494 | 364,628 | 694,122 |
| Nelson River | 800 | 27,625 | 93,612 | 121,237 |
| Nelson River | 801 | **739,634** | 338,070 | 1,077,704 |
| Nelson River | 802 | 181,197 | 189,081 | 370,278 |
| | **Total** | **2,368,488** | **1,862,126** | **4,230,614** |

**Definition — §10.1.2.1.3 "Managed vs. Unmanaged Forest Areas", printed p.11 (PDF p.26):**

> "Managed indicates the productive forest area within the model that is available for harvest
> (i.e., the area is operable)."

> "Unmanaged indicates the productive and potentially productive forest area within the model that
> is not available for harvest now or in the future (i.e., the area is inoperable)."

**The 50 m³/ha operability floor — §10.1.4 "Yield Curves", printed p.15 (PDF p.30):** "low
productivity stands that will not reach the minimum harvest yield of 50 m3/ha are identified and
labelled as unmanaged to avoid the consideration of the stand as operable (manageable) area." The
per-stratum floors are Table 10.4, printed p.17 (PDF p.32).

**Table 10.1's two footnotes, printed p.12 (PDF p.27):** `*` "FML 2 Forest Management Licence
Agreement (FMLA) does not permit Canadian Kraft Paper Industries Ltd (CKP) to operate in FMU 57;
however, there are operators that are permitted. The inclusion of FMU 57 captures this potential
forest management activity." `**` "Grass River Provincial Park." — which is why FMU 60's Managed
Area is 0 ha.

### 3.4 Acquisition — open, and without a gate

Every payload was fetched with a plain HTTPS GET; no credentials, no login, no request-and-approval
step (`download_manifest.txt:6-7,10-17`). The Ontario plans are published on the licence holder's own
site (`miisun.ca`); the Manitoba plan is published in the provincial environmental registry
(`gov.mb.ca/sd/eal/registries/3094.8/`). Sizes and digests are in §12.

---

## 4. The two sanity constraints

### 4.1 Every land base is inside its envelope

A land base is drawn from inside the forest envelope and cannot exceed it. All four pass
(`report.json:2`, and per unit `:305`, `:199`, `:103`, `:48`):

| unit | land base (ha) | envelope (ha) | land base ≤ envelope |
| --- | ---: | ---: | --- |
| ON-644 | 503,771 | 543,357.09 | yes |
| ON-490 | 196,134 | 767,884.55 | yes |
| MB-801 | 739,634 | 1,065,786.50 | yes |
| MB-67 | 484,167 | 1,105,803.09 | yes |

### 4.2 The BC span

BC's six-TSA measurement reports envelope÷THLB ratios; inverted to THLB÷envelope they span
**0.0449–0.9022** (`report.json:4-7,9-14`): 100 Mile House 0.902232, Quesnel 0.717075, Prince George
0.571680, Kootenay Lake 0.380463, Fort Nelson 0.092825, Cassiar 0.044922.

Three of the four non-BC shares sit inside that span — Whiskey Jack 0.255421, FMU 67 0.437842,
FMU 801 0.693980. **Kenora's 0.927145 is above BC's maximum** by 0.024913 absolute — 2.49
percentage points, or 2.76 % relative (0.927145 ÷ 0.902232 = 1.027613). That is a real, recorded
result, not a rounding artefact, and §4.3 decomposes it.

### 4.3 Kenora's high share decomposes

The plan's available area is **87.27 %** of its own managed Crown productive area
(503,771 ÷ 577,234 = 0.872733) and the envelope is **94.13 %** of that same area
(543,357.09 ÷ 577,234 = 0.941312). The share is the **ratio of those two fractions**:

```
0.872733 ÷ 0.941312 = 0.927145
```

So the plan's inventory and the national envelope disagree about the same managed Crown productive
area: the envelope is 94.13 % of the plan's 577,234 ha, i.e. **5.87 % smaller**. This is an
**inventory-agreement question, not a footprint error** — the plan's managed Crown productive area
(577,234 ha) is larger than the envelope (543,357.09 ha), and the plan's available area (503,771 ha)
is smaller than both. The high share is the ratio of those two fractions, not a footprint error.

The same disagreement shows in the opposite direction in FMU 67, where the plan's own productive
forest land base — Table 10.1 `Total Area` 769,157 ha — is only **0.695564** of the envelope
(`report.json:25-29`). A share table built from these numerators therefore carries each plan's
inventory convention with it, which is the limit of §9.3.

---

## 5. The exceeds-the-envelope check does real work

Every figure one step broader than the chosen numerator was divided by the same envelope. Each one
that fails the check is a figure that would have produced a wrong share:

| unit | broader figure | ha | share over the envelope | verdict | evidence |
| --- | --- | ---: | ---: | --- | --- |
| ON-644 | managed Crown productive land base | 577,234 | **1.0623** | exceeds | `report.json:257-261` |
| ON-644 | total production forest (FMP-3) | 561,662.9 | **1.0337** | exceeds | `report.json:277-281` |
| ON-644 | total productive forest (FMP-3) | 577,233.8 | **1.0623** | exceeds | `report.json:282-286` |
| ON-644 | total Crown area (FMP-1) | 1,137,020.3 | **2.0926** | exceeds | `report.json:252-256` |
| ON-644 | managed owner-1 total (FMP-1) | 1,051,672.9 | **1.9355** | exceeds | `report.json:262-266` |
| ON-644 | Ontario open data `CFHa` | 573,905.375 | **1.0562** | exceeds | `report.json:307-311` |
| ON-644 | Ontario open data `GIS_Ha` | 1,218,992 | **2.2434** | exceeds | `report.json:312-316` |
| MB-801 | Table 10.1 `Total Area` | 1,077,704 | **1.0112** | exceeds | `report.json:75-79` |
| MB-801 | Nelson River section gross area (Table 4.1) | 2,533,540 | **2.3772** | exceeds | `report.json:80-84` |
| MB-67 | Highrock section gross area (Table 4.1) | 3,671,895 | **3.3206** | exceeds | `report.json:20-24` |
| ON-490 | Crown productive, Owner 1 and 5,7 (FMP-1) | 782,338 | **1.0188** | exceeds | `report.json:136-140` |
| ON-490 | inventory total (Analysis Package) | 1,063,319 | **1.3847** | exceeds | `report.json:151-155` |
| ON-490 | FMP-1 total | 1,051,779.8 | **1.3697** | exceeds | `report.json:146-150` |
| ON-490 | total Crown area (FMP-1) | 1,046,708.6 | **1.3631** | exceeds | `report.json:141-145` |
| ON-490 | managed owner-1 total (FMP-1) | 957,492 | **1.2469** | exceeds | `report.json:161-165` |
| ON-490 | Ontario open data `GIS_Ha` | 1,058,002 | **1.3778** | exceeds | `report.json:206-210` |

**Two figures pass the check and are still not the numerator.** Kenora's revised plan-start
available forest, 469,447 ha → 0.8640 (`report.json:272-276`), is a different vintage of the same
indicator, not a different unit's land base. And Ontario's open-data `CFHa` is the trap that does
not trip the check. For Whiskey Jack it reads
734,378.125 ha → **0.9564** (`report.json:201-205`), which does not exceed the envelope and is
therefore not caught by the exceeds-the-envelope test — yet it is **3.74×** the correct share
(0.956365 ÷ 0.255421). `CFHa` is a Crown *forest* area, not an available-for-harvest area. The
same column fails the check outright for Kenora (1.0562).

---

## 6. The dimension trap was avoided

Ontario publishes `aha_ahv.csv`, which looks like the missing land base and is not. Its header is
`"Year","MUNO","Stat","Value1","unique_id"`, it holds 2,766 data rows over 39 distinct `MUNO` and
years 1996–2033, and `Stat` takes exactly two values — `AHA` and `AHV`, available harvest **area in
ha/yr** and available harvest **volume in m³/yr**
(`notes/reports/ws4-non-bc-landbase-attempt/aha_ahv_shape.txt:6-11`; the file itself is committed
beside that shape note, digest `f2f9be33…` at `aha_ahv_shape.txt:5`). MUNO 490 reads
`5483.39990234375` (`aha_ahv_shape.txt:15`). **Not used.**

The plans' own annual figures are recorded as explicitly non-land-bases, and are excluded from the
numerator by construction:

| unit | annual figure | what it is | recorded as |
| --- | ---: | --- | --- |
| ON-644 | 4,859 ha/yr | "Long-term projected available harvest area (ha)", plan text printed pp.404–405 (PDF pp.415–416) | `report.json:319-320` |
| ON-490 | 1,851 ha/yr | "annual projected available harvest area by forest unit … (1,851 ha per year, 18,513 ha for the 10-year plan period)", plan text printed p.199 (PDF p.208) | `report.json:213-214` |

Dividing ha/yr by ha is dimensionally wrong; because both magnitudes are plausible it would have
produced a share that looks reasonable and is nonsense. The two entries survive in the payload as
`alternative_shares` (0.008943 and 0.002411, `report.json:247-251,131-135`) only so that the file
can never be mistaken for a land base later.

---

## 7. Reuse is proven, not asserted

### 7.1 Tiles the unit covers entirely

On a tile the unit covers entirely, the unit measurement must reproduce the national per-tile
envelope exactly. A tile counts as wholly inside when the unit covers its whole committed subcell
polygon to a 1e-6 relative tolerance (`measure_unit.py:81,515-517`), and the comparison is made
against both the recomputed subcell envelope and the national per-tile JSON
(`measure_unit.py:714-732`).

| unit | tiles wholly inside | max rel diff vs the national per-tile JSON | max rel diff vs the recomputed subcell | evidence |
| --- | ---: | ---: | ---: | --- |
| ON-644 | 3 | **1.1132588031300834e-08** | 0.0 | `report.json:332-337` |
| MB-67 | 1 | **1.2492621196540824e-11** | 0.0 | `report.json:56-61` |
| ON-490 | 0 | — | — | `report.json:228-233` |
| MB-801 | 0 | — | — | `report.json:112-117` |

### 7.2 The whole polygon against tile-sum-plus-gap

The independent whole-polygon measurement is compared with the tile-model sum plus the measured
coverage gap:

| unit | tile-model sum (ha) | measured gap (ha) | tile + gap (ha) | whole polygon (ha) | rel diff, tile + gap | rel diff, tile sum alone |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ON-644 | 539,855.13 | 3,501.96 | 543,357.09 | 543,357.09 | **0.0** | 6.487e-03 |
| ON-490 | 767,723.59 | 160.96 | 767,884.55 | 767,884.55 | **−1.5e-16** | 2.097e-04 |
| MB-801 | 1,065,786.50 | 0 (no gap) | 1,065,786.50 | 1,065,786.50 | **0.0** | 0.0 |
| MB-67 | 1,105,785.52 | 17.58 | 1,105,803.09 | 1,105,803.09 | **0.0** | 1.590e-05 |

Tile sums, gap sums and cross-checks at `report.json:297,294,298,345-346` (ON-644),
`:191,188,192,241-242` (ON-490), `:95,92,96,125-126` (MB-801), `:40,37,41,69-70` (MB-67); the gap
measurements themselves at `gap_ON-644.json:6`, `gap_ON-490.json:6`, `gap_MB-67.json:6`, and
`gap_MB-801.json:3` (zero parts — the tile model covers the whole unit, so there is nothing outside
it to measure).

**Reading the last column.** The tile-sum-alone comparison is what an earlier pass of
`report_units.py` recorded, before the Whiskey Jack and FMU 67 gap runs completed; the committed
`report.json` was regenerated afterwards and therefore carries the measured gaps, so its
`whole_unit_crosscheck.rel_diff_vs_tile_plus_gap` reads 0.0 for three units and −1.5e-16 for
Whiskey Jack. Both columns are reproducible from the committed artifacts: the last column is
`(whole − tile) ÷ tile` on the two numbers in the same rows.

### 7.3 The layer's own area attribute against an equal-area polygon

Each unit's published area attribute was tested against the polygon's own equal-area footprint, so
that a silently changed layer fails instead of quietly moving the denominator's footprint
(`measure_unit.py:336-352`):

| unit | attribute | attribute (ha) | equal-area polygon (ha) | rel diff |
| --- | --- | ---: | ---: | ---: |
| ON-644 | `SYS_AREA` (m², ÷10,000) | 1,225,537.19 | 1,226,125.77 | 4.8026e-04 |
| ON-490 | `SYS_AREA` (m², ÷10,000) | 1,062,908.94 | 1,063,642.81 | 6.9044e-04 |
| MB-801 | `AREA_HA` (ha) | 1,539,584.93 | 1,540,619.10 | 6.7172e-04 |
| MB-67 | `AREA_HA` (ha) | 1,585,348.21 | 1,586,222.55 | 5.5151e-04 |

All four agree to **≤ 7e-4 relative** (`results/ON-644.json:1`, `results/ON-490.json:1`,
`results/MB-801.json:1`, `results/MB-67.json:1`). These attributes are polygon geometry, not land
bases, exactly as the companion negative result established
(`notes/reports/ws4-non-bc-landbase-attempt/REPORT.md:32-34,125-129`).

### 7.4 Manitoba's FML 2 polygons against the plan's own Table 4.1

The FMU v6 layer's `AREA_HA`, summed over the FMUs the plan assigns to its three forest sections,
against the plan's Table 4.1 section totals (printed p.9, PDF p.24):

| section | FMUs | layer (ha) | plan Table 4.1 (ha) | diff (ha) | rel diff |
| --- | --- | ---: | ---: | ---: | ---: |
| Highrock | 60, 67, 68, 69 | 3,671,908.03 | 3,671,895 | +13.03 | 3.55e-06 |
| Nelson River | 800, 801, 802 | 2,533,968.43 | 2,533,540 | +428.43 | 1.69e-04 |
| Saskatchewan River | 50, 53, 57, 58, 59 | 2,949,712.68 | 2,949,711 | +1.68 | 5.71e-07 |
| **Total** | | **9,155,589.15** | **9,155,146** | **+443.15** | **4.840e-05** |

(`mb_fml2_footprint_check.json:41-44` and the per-section blocks above it.) The comparison is
like-for-like: the plan states that Table 4.1 "is for the entire FML area and includes data from
forest management units 57 and 60 (Grass River Provincial Park)" (Part 2, printed p.9, PDF p.24),
and those two units are in the layer sum. The total was re-derived independently from the layer for
this report and agrees.

### 7.5 The measurement re-runs

The per-unit measurement was run twice and reproduced the same tile sums, tile counts, coverage and
reuse-check values (`run.log:5-12` against `run2.log:5-12`).

---

## 8. One real footprint defect, quantified — the Kenora polygon

**255,125.75 ha — 20.81 % of the Kenora unit polygon — lies outside every committed Ontario subcell
polygon** (`coverage_gap_ON-644.json:31,35,37`; 444 built Ontario tiles were considered,
`coverage_gap_ON-644.json:19`).

| property | value | evidence |
| --- | --- | --- |
| uncovered area, equal-area | 255,125.75 ha | `coverage_gap_ON-644.json:31` |
| share of the unit polygon | 0.208075 | `coverage_gap_ON-644.json:35` |
| parts | 36 | `coverage_gap_ON-644.json:34` |
| of it inside the province polygon | **0.0 ha** | `coverage_gap_ON-644.json:32` |
| of it outside the province polygon | **255,125.75 ha** | `coverage_gap_ON-644.json:33` |
| bounding box (lon/lat) | (−95.158, 48.839, −93.792, 50.687) | `coverage_gap_ON-644.json:20-25` |
| centroid (lon/lat) | (−94.557, 49.371) | `coverage_gap_ON-644.json:26-29` |

**The cause is the province clip, not a missing tile.** A committed subcell polygon is the 50 km
subcell **intersected with the province ADM1 polygon** — the tile builder's own
`province_intersection_polygon` against
`data/raw/boundaries/canada_adm1_geoboundaries_simplified.geojson`
(`workflows/ws4_instances/build_scanfi_estate_pilot.py:62-64,463-474`) — so no subcell can ever
cover ground outside that province polygon. The uncovered part is 0.0 ha inside it and 255,125.75 ha
outside it, which is why the diagnostic reports the province clip as the cause
(`coverage_gap.py:44-52,105-107`).

**What the uncovered part is.** Sampled at pixel centres in the raster's own WKT, it is **95.78 %
SCANFI landcover class 8** — 2,707,592 of 2,826,751 pixels (`coverage_gap_ON-644.json:12,14`) — and
class 8 is **water** (`scripts/national/build_scanfi_area_weights.py:67`). Treed pixels are 82,872,
2.93 % (`coverage_gap_ON-644.json:15-16`). At the centroid and bounding box recorded above, this is
the Lake of the Woods water surface inside the Kenora Forest polygon.

**What it costs.** The gap holds **7,485.96 ha treed** and **3,501.96 ha of envelope** —
**0.6445 %** of the reported denominator (`gap_ON-644.json:32,6`; `report.json:294-295`). The
reported denominator is the whole-polygon measurement, which covers 100 % by construction, so the
defect does not propagate into any share in §2. It is recorded because the tile model, used alone,
would have understated Kenora's denominator by 3,501.96 ha and overstated its share from 0.9271 to
0.9332 (`report.json:338-339`).

---

## 9. The limit — reproducible as a procedure, not at scale without hand work

### 9.1 Ontario — about 39 document extractions

The Ontario FMU layer holds **39 polygons** (`notes/reports/ws4-non-bc-landbase-attempt/inspect_ontario.out:5,8-11`).
Of those, **34 carry a licence number** and 5 do not — three of the five name "Crown" (FMU 415
Ogoki, FMU 490 Whiskey Jack, FMU 443 Wabadowgang Noopming) and two name a manager without a licence
number (FMU 350 Kenogami, FMU 898 Temagami). The split is read from the layer's `LIC_NUM` and
`LIC_NAME` fields (`inspect_ontario.out:14-27`); the layer itself is in the data submodule and is
not committed here. Each unit's land base lives in **its own FMP tables**,
hosted by the holder or its consultant — the two units measured here are published on `miisun.ca`
(`download_manifest.txt:10-13`).

**No machine-readable substitute exists on the Ontario Data Catalogue.** The published FRI summary
CSV carries the columns
`muno,forest_name,region,landscape_guide_region,region_mnr,status,status_full,company,GIS_Ha,CFHa`
and nothing else area-like: `GIS_Ha` tracks the polygon (Kenora 1,218,992 ha → 2.2434× the
envelope) and `CFHa` is a Crown forest area whose definition is not published with the file — and
which is demonstrably not the available area (§5). The file is identified by URL, size and digest
in `download_manifest.txt:17` and is not committed.

So Ontario is roughly **39 document extractions**, each with its own page and table.

### 9.2 Manitoba — 62 FMUs, 12 land-base rows from one table

The Manitoba FMU v6 layer holds 67 features and **62 distinct FMU codes**. Of those codes, 10 carry
`FML 2`, 3 carry `FML 3` (FMUs 10, 11 and 13) and 49 carry no licence value. These counts are read
from `data/raw/manitoba_forest_management_boundaries/manitoba_fmu_v6_features.json`, which lives in
the data submodule and is not committed here; it is the same payload the companion negative result
acquired and characterised (`notes/reports/ws4-non-bc-landbase-attempt/REPORT.md:33`).

The plan states the licence size itself — "FML 2 consists of ten forest management units (FMUs)
within three forest sections: Saskatchewan River, Highrock, and Nelson River" (Part 1 §6.1.2,
printed p.107, PDF p.159) — and Table 10.1 reports **12 rows**, the ten plus FMU 57 and FMU 60,
which the FMLA excludes (Part 1, printed p.107: "Forest management unit (FMU) 57 of the
Saskatchewan River Forest Section and FMU 60 of the Highrock Forest Section"; "The decision by the
province to remove the Grass River Provincial Park (FMU 60) from the FML became effective March 31,
2009"). **One table therefore yields 12 land-base rows, 11 of them non-zero** (FMU 60 is Grass River
Provincial Park with 0 ha managed).

FML 3's plan reports Crown, private and First Nations areas in its Chapter 3 rather than an operable
land base. That document was **not** downloaded in this work: no page is cited and no artifact is
committed for it, so that statement is carried from the attempt's reading and is not independently
verified here.

The remaining 49 codes carry no licence value in the layer — two of them, FMU 57 and FMU 60, are
inside the FML 2 plan's model area but are excluded from the licence, and the other 47 are outside
both licence areas.

### 9.3 Definition heterogeneity is the real limit

The three constructs are not the same thing:

| jurisdiction | numerator as its own plan names it | what it is |
| --- | --- | --- |
| Ontario | "area of managed Crown forest available for timber production" | the managed Crown productive area less the plan's own unavailable area and Protection Forest (Kenora plan text, printed p.27) |
| Manitoba | "Managed (operable) Area in the forest model" | the productive forest land base **after net down** (Part 2 §10.1.2.1.1, printed p.9) **and** after a 50 m³/ha minimum harvest yield (Part 2 §10.1.4, printed p.15; Table 10.4, printed p.17) |
| British Columbia | THLB | the published timber harvestable land base |

**A national share table assembled this way is a patchwork unless each numerator is audited against
its own plan's definition** — which is what the exceeds-the-envelope check of §5 automates. The
check is necessary and not sufficient: it catches every figure that is broader than the envelope,
and it does not catch Ontario's `CFHa`, which sits inside the envelope and is still 3.74× the
correct share.

---

## 10. Consequence

- **A harvestable share is obtainable for a non-BC jurisdiction, for four units, from open
  publicly-downloadable forest management plan documents.** The four shares are in §2 and every
  numerator is quoted from its own plan with a page and a table.
- **Do not label the envelope a THLB or harvestable area**, and do not read any number here as a
  land base or a supply figure (`notes/reports/ws4-national-envelope/REPORT.md:10-14`).
- **Do not derive a share from a broader published figure** — §5 lists the ones that fail the
  exceeds-the-envelope check, and §5 also names the one that passes it and is still wrong.
- **Do not divide ha/yr by ha** — §6.
- **The Kenora footprint defect is in the tile model's province clip, not in the measurement.** The
  reported denominators are whole-polygon measurements; the defect is quantified in §8 so that a
  tile-model-only run is never mistaken for the full unit.
- The route is a **procedure**, not a scale: about a hundred further document extractions, each
  audited against its own plan's definition (§9).
- Nothing under `data/derived/ws4/tiled-30m/` and nothing under `/srv/shared-data/gep/ws4/` was
  modified by this work; every script here is read-only against the data and writes only under
  `/tmp/opencode`.

---

## 11. Evidence committed in this directory

| file | role |
| --- | --- |
| `results/ON-644.json`, `results/ON-490.json`, `results/MB-801.json`, `results/MB-67.json` | the per-unit measurement payloads: boundary facts, published figures with their document and page, per-tile records, totals, coverage and the reuse check |
| `report.json`, `report_stdout.txt` | the summary this report quotes: shares, alternative shares, the exceeds-the-envelope flags, the BC reciprocals and the cross-checks |
| `whole_ON-644.json`, `whole_ON-490.json`, `whole_MB-801.json`, `whole_MB-67.json` | the independent whole-polygon measurements — the reported denominators |
| `gap_ON-644.json`, `gap_ON-490.json`, `gap_MB-801.json`, `gap_MB-67.json` | the part of each unit outside every committed subcell polygon, measured in envelope hectares |
| `coverage_gap_ON-644.json` | the Kenora footprint defect: area, province-polygon test, landcover composition, bounding box |
| `mb_fml2_footprint_check.json` | the FML 2 polygon sum against the plan's Table 4.1 |
| `measure_unit.py` | the per-unit measurement on the national tile model, with every published figure and its source recorded in the unit specifications |
| `measure_gap_envelope.py` | the gap and whole-polygon modes, on the same primitives |
| `coverage_gap.py` | the footprint diagnostic: uncovered part, province-polygon test, landcover composition |
| `report_units.py` | the shares, the two sanity constraints and the audit table; it measures nothing |
| `find_pages.py` | locates the printed page and PDF page of a phrase in a plan PDF |
| `run.log`, `run2.log` | the two measurement runs (§7.5) |
| `download_manifest.txt` | URL, size and sha256 of every acquired document (§12) |

**How to read the scripts.** They are committed as the record of the measurement that produced the
artifacts above. Their paths point at the run directory `/tmp/opencode/nonbc_landbase`
(`measure_unit.py:63-67`, `report_units.py:22-25`), and `measure_unit.py`,
`measure_gap_envelope.py` and `coverage_gap.py` import the proven machinery from
`/tmp/opencode/tsa6_bias/measure.py` and `/tmp/opencode/national_envelope/measure_national.py`
(`measure_unit.py:58-61`). They are read-only against every source and write only under
`/tmp/opencode`.

**One guard was added to `report_units.py` for this commit.** The gap artifact for a fully covered
unit reports zero parts and an empty result — FMU 801's is exactly that (`gap_MB-801.json:2-3`) —
and the first version of `unit_report` read `gap["result"]["envelope_ha"]` unconditionally and
raised `KeyError`. `gap_envelope_ha` now reads an empty gap as 0.0 ha, and still fails loudly when a
gap reports parts but carries no envelope (`report_units.py:64-83,95`). No number changed.

---

## 12. Downloads — recorded, not committed

The six plan PDFs and the two Ontario CSVs are **not** committed here. Their URLs, sizes and
digests are in `download_manifest.txt`:

| payload | bytes | sha256 | URL |
| --- | ---: | --- | --- |
| Kenora FMP plan text | 10,840,234 | `5262444711118de2…` | `https://miisun.ca/wp-content/uploads/MU644_2022_FMP_TXT_PlanText-1.pdf` |
| Kenora FMP tables | 7,253,227 | `b4744c723c3eada5…` | `https://miisun.ca/wp-content/uploads/MU644_2022_FMP_TBL_Tables-1.pdf` |
| Whiskey Jack FMP plan text | 13,465,609 | `00d8fb489957fce1…` | `https://miisun.ca/wp-content/uploads/MU490_2024_FMP_TXT_PlanText-1.pdf` |
| Whiskey Jack FMP tables | 2,752,246 | `d7d2cc63921f045f…` | `https://miisun.ca/wp-content/uploads/MU490_2024_FMP_TBL_Tables-1.pdf` |
| FML 2 20-Year FMP, Part 1 | 20,746,062 | `500389e5182112a5…` | `https://www.gov.mb.ca/sd/eal/registries/3094.8/fmp1.pdf` |
| FML 2 20-Year FMP, Part 2 | 16,747,076 | `8bde4a32eec3ff4b…` | `https://www.gov.mb.ca/sd/eal/registries/3094.8/fmp2.pdf` |
| Ontario `aha_ahv.csv` | 85,413 | `f2f9be33841a78e0…` | `https://data.ontario.ca/dataset/6889a142-…/resource/7501f840-…/download/aha_ahv.csv` |
| Ontario FRI summary `fmudetails.csv` | 4,163 | `865e5fbff891ad80…` | `https://data.ontario.ca/dataset/6889a142-…/resource/f94ebc3e-…/download/fmudetails.csv` |

The six plan PDFs total **71,804,454 bytes**. `aha_ahv.csv` is already committed once in this
repository, at `notes/reports/ws4-non-bc-landbase-attempt/ontario_aha_ahv.csv`, with the same
digest, and is not duplicated here. Everything else committed in this directory — the report, the
manifest, the per-unit payloads, the diagnostic payloads, the scripts and the two run logs — is
well under 1 MB.

---

## 13. Link to the four-province synthesis

Recorded 2026-12-15. **No number in §1–§12 changes.** This note records where this report now sits.

The four shares measured here are part of a larger measurement: **147 units across four provinces**
(Ontario 39 FMUs, Quebec 54 units, Manitoba 17 FMUs, BC 37 TSAs), assembled and tested in
`notes/reports/ws4-operability-synthesis/REPORT.md`. That synthesis reached a negative result:
**no operability scaling factor is justified — not national, not province-wise, not
definition-aware**, and the architecture is unchanged — the forest envelope is reported as an
envelope and the operable area stays a per-jurisdiction input
(`notes/reports/ws4-operability-synthesis/REPORT.md:47-55`).

Two findings there bear directly on this report:

- **The scale limit of §9 was the right limit.** The synthesis ran the route at scale — 147 units
  from plan documents and published layers — and confirmed that a national share table assembled this
  way is a patchwork: each province's numerator is a different construct, and the four provinces are
  not the same population (`notes/reports/ws4-operability-synthesis/REPORT.md:89-99,157-178`).
- **The caveat of §10 is now measured, not just stated.** The exceeds-the-envelope check that
  validates the numerator choice here is necessary and not sufficient, and the synthesis shows why:
  an overlay that can exceed its own envelope is not a scaling of the envelope but a second,
  independent land base (`notes/reports/ws4-operability-synthesis/REPORT.md:284-315`).

The forest envelope remains **not** a THLB and **not** harvestable area.
