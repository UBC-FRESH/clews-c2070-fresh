# P10 — no operability scaling factor is justified across four provinces

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — can the forest envelope be scaled into operable area? |
| Branch | `feature/p10-national-estate-supply-grade` |
| Units | **147** — Ontario 39 FMUs, Quebec 54 units, Manitoba 17 FMUs, BC 37 TSAs |
| Result | **negative** — no national factor, no province-wise factor, no definition-aware factor |
| Numerator | each unit's own jurisdiction-published operable figure, in hectares, quoted from that jurisdiction's own document |
| Denominator | the national forest envelope inside the unit polygon |
| Evidence label | `model_estimate` context; the envelope is an area, and no number here is a supply figure |

> **The forest envelope is not a THLB and is not harvestable area.** It is an area: where SCANFI says
> forest is, less what is legally removed. The operable area is an **input** supplied by each
> jurisdiction from that jurisdiction's own land-base determination, and is never derived from
> national layers (`planning/ws4-national-rollout-plan.md:1663-1678`). Nothing in this directory is a
> supply number, and no number here may be read as a land base.

> **Citation convention.** `file:line` without a prefix is relative to **this directory**
> (`notes/reports/ws4-operability-synthesis/`). Paths that name another directory, or an absolute
> scratch or shared-storage location, are written out in full.

---

## HEADLINE

| | |
| --- | --- |
| **No operability scaling factor is justified — not national, not province-wise, not definition-aware.** | The envelope stays an envelope and the operable area stays a per-jurisdiction input (`REPORT.md:47-51`) |
| The sample | **147 units across four provinces**, 34.88 % of the national envelope (`results.json:57,1297`) |
| A national factor errs by tens of millions of hectares per province, **in opposite directions** | k = Σfigure/Σenvelope = **0.59232**: BC **+11,681,160 ha (+67.1 %)**, Ontario **−7,598,330 ha (−30.7 %)**, Quebec **−4,448,096 ha (−21.6 %)**, Manitoba **+365,265 ha (+10.8 %)** (`results.json:446,926-927,908-909,914-915,920-921`) |
| The four-province total balances only because the errors cancel | Σerror = **0.0 ha** at k = Σfigure/Σenvelope (`results.json:932`) |
| The unweighted factor is worse everywhere | k = **0.42639**; four-province total off by **−18,512,920 ha (−28.01 %)** (`results.json:444,964-965`) |
| The provinces are not the same population | ANOVA **F(3,143) = 46.447, p = 5.10e-21, η² = 0.4935**; Welch **F(3,53.24) = 45.499, p = 1.02e-14**; Kruskal-Wallis **H = 73.226, df = 3, p = 8.70e-16, ε² = 0.5015** (`results.json:138-142,147-150,153-156`) |
| Levene rejects equal variance, so the classic F is not strictly valid | Levene **F = 10.567, p = 2.55e-06**; Welch is the honest test (`results.json:143-144`) |
| Province alone explains 49.4 % of the variance in the ratio | `results.json:142,415` |
| The result survives the envelope check | on the **145** units that survived, ANOVA **F(3,141) = 48.194, p = 1.68e-21** (`results.json:159-162`) |
| The relationship is not proportional | pooled log-log **b = 0.90846** (SE 0.04475), 95 % CI **[0.8200, 0.9969]**, **t = −2.045, p = 0.0426** against b = 1 (`results.json:484-491`) |
| A province-wise factor is better and still not good enough | BC ratio/k spans **0.4387 to 1.9449** at p10–p90 (`results.json:765-766`) |
| **The finding that settles it** | the overlay carries **no information about harvest**: the ratio explains **0.4 %** of Quebec harvest intensity (**R² = 0.0044, p = 0.6747**) (`results.json:1188,1211,1214`) |
| The envelope is not a bounding land base | two of 54 Quebec units publish an operable area **larger** than the envelope (`verification.txt:30-32`) |
| Definition cannot be separated from province in this data | definition is nested inside province for Ontario, Quebec and BC (`verification.txt:40-53`) |
| The sample, stated honestly | **130,924,382 ha — 40.93 %** of the national envelope sits in provinces with no operable-area measurement at all (`results.json:1294,1299-1300`) |

---

## 1. The recommendation

**No operability scaling factor is justified — not national, not province-wise, not definition-aware.**

The envelope stays an envelope. The operable area stays a per-jurisdiction input, supplied by each
jurisdiction from that jurisdiction's own land-base determination, and never computed from national
layers. Nothing in §13 of the rollout plan changes; this report is the four-province measurement that
closes the question §13.2 left open for a single jurisdiction
(`planning/ws4-national-rollout-plan.md:1699-1710`).

Three independent lines of evidence carry the recommendation, and each is sufficient on its own:

1. **A national factor is not one error, it is a different error in every province**, tens of
   millions of hectares in magnitude and opposite in sign (§3).
2. **The relationship is not proportional** — a constant k over-predicts exactly the large units that
   dominate a national total (§5).
3. **The overlay carries no information about harvest.** The envelope predicts where the forest is.
   It does not predict how hard it is cut (§7).

---

## 2. What was measured

### 2.1 The denominator — the national envelope, unchanged

The denominator is the national forest envelope inside the unit polygon, with the national
definition and no local variation (`sources.py:23-27`):

```
envelope = SCANFI treed pixel (landcover classes 5/6/7)
           minus CPCAD protected and conserved areas
           minus Map of Forest Management in Canada classes 20/31/32/33/40/50
```

The definition travels with every row of the assembled table (`units.json:2-3`). The envelope is
**not** a THLB and is **not** harvestable area, and is never labelled as either.

### 2.2 The numerator — each jurisdiction's own construct, never normalised

Each province measures a different construct, and nothing in this study normalises one province's
figure into another's (`sources.py:1-5`, `verification.txt:38-53`):

| definition key | n | provinces | median ratio | the source's own label |
| --- | ---: | --- | ---: | --- |
| `ON_FMP3_AVAILABLE` | 39 | ON | 0.8780 | Area of managed Crown forest available for timber production — the 'Available (ha)' total of Table FMP-3 |
| `QC_THEME8_INC_NOT_LOCK` | 54 | QC | 0.7249 | Superficie InclusActions — theme 8 code INC, minus `_LOCK` rows |
| `MB_FML2_MANAGED_AREA` | 12 | MB | 0.3915 | Managed Area (ha) — FML 2 forest model |
| `MB_WSA_HARVESTABLE_FLB` | 3 | MB | 0.6728 | Harvestable Forest Land Base (ha) — wood supply analysis |
| `MB_WSA_NET_HARVESTABLE` | 1 | MB | 0.8693 | Net harvestable Forest Landbase (ha) — wood supply analysis |
| `MB_WSA_OPERABLE_FLB` | 1 | MB | 0.6866 | Operable Forest Landbase (ha) — wood supply analysis |
| `BC_FAIB_THLB` | 37 | BC | 0.3809 | FAIB Provincial Timber Harvesting Land Base, `thlb_fact`-weighted |

(`verification.txt:40-53`.)

### 2.3 The ratio, and the identity that holds it together

`ratio = figure_ha / envelope_ha` for every unit. The identity is exact across all 147 rows — the
maximum absolute deviation is `0.000e+00` at a tolerance of 1e-12 (`verification.txt:34-36`).

| province | n | min | median | max |
| --- | ---: | ---: | ---: | ---: |
| ON | 39 | 0.2554 | 0.8780 | 0.9744 |
| QC | 54 | 0.2508 | 0.7249 | 1.1526 |
| MB | 17 | 0.0000 | 0.5779 | 0.9671 |
| BC | 37 | 0.0449 | 0.3809 | 0.9022 |

(`verification.txt:4-26`; `results.json:5-12,18-25,31-38,44-51`.)

### 2.4 The assembled table

`units.csv` (147 rows, one per unit, 18 columns) and `units.json` (the same rows plus each unit's
verbatim definition text, its Map of Forest Management class areas where they exist, and the
province-specific extras). Every row carries its own source document, source table, page numbers and
vintage. `citations.json` indexes each unit to the file and line of the province artifact its record
was read from.

---

## 3. A national factor errs by tens of millions of hectares per province, in opposite directions

The national factor is **k = Σfigure / Σenvelope = 0.59232** (`results.json:446`). Applied to every
unit, it produces this:

| province | actual figure (ha) | k × envelope (ha) | error (ha) | error (% of actual) |
| --- | ---: | ---: | ---: | ---: |
| BC | 17,398,935.3 | 29,080,095.4 | **+11,681,160.1** | **+67.1 %** |
| Ontario | 24,754,664.5 | 17,156,334.8 | **−7,598,329.7** | **−30.7 %** |
| Quebec | 20,549,128.2 | 16,101,032.4 | **−4,448,095.8** | **−21.6 %** |
| Manitoba | 3,383,167.0 | 3,748,432.4 | **+365,265.4** | **+10.8 %** |
| **four provinces** | 66,085,895.0 | 66,085,895.0 | **0.0** | **0.0 %** |

(`results.json:906-932`.)

**The four-province total balances only because the errors cancel.** BC's +11.68 M ha is offset by
Ontario's −7.60 M ha and Quebec's −4.45 M ha. A national total computed this way is arithmetically
consistent and jurisdictionally meaningless.

The unweighted factor — ordinary least squares through the origin, which weights every hectare of
envelope equally rather than every unit — is **k = 0.42639** (`results.json:444`). It is **worse
everywhere**, and it puts the four-province total itself off by **−18,512,920.4 ha (−28.01 %)**
(`results.json:964-965`).

The two factors are not two estimates of one quantity; they are two weighting choices
(`results.json:563`, `analyse.py:198-213`). Weighting by 1/envelope reproduces the ratio of sums
exactly; weighting by 1/envelope² reproduces the mean of the unit ratios exactly. The choice of
weighting moves the factor from 0.42639 to 0.59232 to 0.65710 — a 54 % spread in the "national"
number before any jurisdiction has been consulted (`results.json:563-565`).

---

## 4. The provinces are not the same population

| test | statistic | p | effect size |
| --- | --- | --- | --- |
| One-way ANOVA | **F(3,143) = 46.447** | **5.10e-21** | **η² = 0.4935** |
| Welch's ANOVA (unequal variance) | **F(3,53.24) = 45.499** | **1.02e-14** | — |
| Kruskal-Wallis | **H = 73.226**, df = 3 | **8.70e-16** | **ε² = 0.5015** |
| Levene (median-centred) | **F = 10.567** | **2.55e-06** | — |

(`results.json:138-156`.)

**Levene rejects homogeneity of variance at p = 2.55e-06, so the classic F is not strictly valid.
Welch is the honest one** — and it agrees: F(3,53.24) = 45.499, p = 1.02e-14. The rank test, which
assumes nothing about the distribution, agrees as well: H = 73.226, p = 8.70e-16.

**Province alone explains 49.4 % of the variance in the ratio** (η² = 0.4935; the province
fixed-effect regression returns the same R², `results.json:415`). Half of the variation in "how much
of the envelope is operable" is a province label, not a forest property.

**The result is unchanged on the 145 units whose figure survived the exceeds-the-envelope check**:
ANOVA **F(3,141) = 48.194, p = 1.68e-21** (`results.json:159-162`). The two Quebec units whose figure
exceeds their envelope are not carrying the finding.

---

## 5. The relationship is not proportional

A constant k is a proportional relationship: figure = k × envelope. Pooled across the four provinces
it is not proportional.

| | value |
| --- | --- |
| pooled log-log slope **b** | **0.90846** |
| standard error | **0.04475** |
| 95 % confidence interval | **[0.8200, 0.9969]** |
| t against b = 1 | **−2.045** |
| p against b = 1 | **0.0426** |
| n | 146 (MB-60 publishes a managed area of exactly zero, so log(0) is undefined and that unit cannot enter a log-log fit) |

(`results.json:479-491`; `units.csv:105`.)

**Sub-proportional means a constant k over-predicts exactly the large units that dominate a national
total.** The slope below 1 is small in magnitude and unambiguous in direction, and the confidence
interval excludes 1.

Within provinces the picture is mixed, and one province is genuinely proportional:

| province | n | b | p against b = 1 | R² |
| --- | ---: | ---: | ---: | ---: |
| Ontario | 39 | **1.0006** | **0.9908** | 0.8967 |
| Quebec | 54 | **1.0806** | **0.0072** | 0.9644 |
| Manitoba | 16 | **0.8666** | **0.2669** | 0.8011 |
| BC | 37 | **0.8505** | **0.2530** | **0.5554** |

(`results.json:571-597`.)

**Ontario is the only genuinely proportional province** — b = 1.0006, p = 0.9908 against 1. Quebec
is significantly super-proportional (b = 1.0806, p = 0.0072). Manitoba and BC are sub-proportional
but not significantly so at their sample sizes. BC's R² of 0.555 is the lowest of the four: the
envelope explains barely half the variation in BC's published THLB even on a log-log scale.

---

## 6. A province-wise factor is better and still not good enough

| province | k = Σfigure/Σenvelope | ratio/k at p10 | ratio/k at p90 | spread of the ratio itself |
| --- | ---: | ---: | ---: | --- |
| Ontario | **0.85465** | **0.9007** | **1.1007** | CV **0.142** |
| Quebec | **0.75595** | **0.7357** | **1.2038** | CV 0.213 |
| Manitoba | **0.53460** | **0.5300** | **1.6858** | CV 0.495 |
| BC | **0.35439** | **0.4387** | **1.9449** | CV 0.550 |

(`results.json:710,720-721` and `:15`; `:725,735-736` and `:28`; `:740,750-751` and `:41`;
`:755,765-766` and `:54`.)

**Ontario is defensible on its own terms** — a factor of 0.85465 with ratio/k between 0.9007 and
1.1007 at p10–p90, and a coefficient of variation of 0.142. That is a factor with noise, in a
province where the relationship is also proportional (§5).

**BC is not a factor with noise.** The p10–p90 span of ratio/k is 0.4387 to 1.9449: the factor
under-predicts the p10 unit by **2.2795×** and over-predicts the p90 unit by **1.9449×**, a geometric
mean error factor of **2.1056×** — wrong by a factor of 2.2 between the 10th and 90th percentile.
And BC's own ratio spread is **20.08×** (max 0.9022 ÷ min 0.0449, `results.json:45,51`). A quantity
that varies by a factor of twenty across the units it is supposed to describe is not a factor.

Quebec and Manitoba sit between the two: Quebec's ratio/k spans 0.7357 to 1.2038, Manitoba's 0.5300
to 1.6858.

---

## 7. The finding that settles it — the overlay would carry no information about harvest

Quebec is the only province in the sample that publishes **both** the solved harvest schedule and the
AAC. That makes it possible to ask the question the whole architecture turns on: does the ratio
predict how hard the forest is actually cut?

Intensity is defined as **AAC m³/yr ÷ theme-8 INC ha**, n = **42** (`results.json:1187-1188`).

| model | R² | p |
| --- | ---: | ---: |
| intensity on **ratio** | **0.0044** | **0.6747** |
| intensity on envelope | 0.0537 | 0.1398 |
| intensity on envelope **and** ratio | 0.0651 | — |

(`results.json:1203,1206,1211,1214,1219`.)

**The ratio explains 0.4 % of the variance in harvest intensity** — R² = 0.0044, p = 0.6747. The
correlation is indistinguishable from zero on both scales: **Pearson r = 0.0667**, **Spearman
ρ = 0.0275** (`results.json:1246,1248`).

**Adding the ratio to the envelope adds nothing**: **F(1,39) = 0.4742, p = 0.4951**
(`results.json:1224-1227`). The envelope alone does marginally better (**R² = 0.0537**) and still
explains nothing (`results.json:1203`).

The solved schedule tells the same story. Across the **44** units with a non-zero solved harvest, the
scheduled harvest fraction of INC per year is **not predicted by the ratio**: **R² = 0.0176,
p = 0.3901** (`results.json:1260,1282,1284`).

> **The envelope predicts where the forest is. It does not predict how hard it is cut.**

An overlay that scales the envelope into an operable area would therefore be a land-base statement
with no demonstrated relationship to the harvest that a supply model is trying to represent. This is
the strongest of the three arguments, because it is the only one that tests the quantity against an
outcome rather than against another land-base number.

---

## 8. The envelope is not a bounding land base

Two of the 54 Quebec units publish an operable area **larger than the envelope measured inside the
same unit polygon**:

| unit | model | ratio | figure (ha) | envelope (ha) |
| --- | --- | ---: | ---: | ---: |
| QC-08751 | `PC_7757_U08751_4_2018_vPF08` | **1.1151** | 359,883.9 | 322,729.7 |
| QC-09352 | `PC_3626_U09352_3FF_V09` | **1.1526** | 748,133.3 | 649,098.7 |

(`verification.txt:28-32`; `units.csv:85,87`; `envelope_bound.json:6-23`.)

In British Columbia the same failure is latent rather than observed. Three TSAs carry FAIB THLB rows
whose `thlb_fact` is null; those rows contribute **0 ha** of THLB, so the measured ratio is a lower
bound:

| TSA | measured ratio | null `thlb_fact` rows | null-row area (ha) | THLB carried by those rows (ha) | ratio if the null rows were counted in full |
| --- | ---: | ---: | ---: | ---: | ---: |
| BC-16 MacKenzie | 0.3809 | 47,655 | 1,653,151 | 0.0 | 0.8934 |
| **BC-18 Merritt** | **0.7218** | 50,016 | 248,245 | 0.0 | **1.0430** |
| **BC-23 100 Mile House** | **0.9022** | 15,901 | 149,846 | 0.0 | **1.1039** |

(`envelope_bound.json:27-63`; `units.csv:126,128,131`.)

The three TSAs carry **2,051,242 ha** of null rows contributing **0 ha** of THLB
(`envelope_bound.json:67-68`). BC-23 is the highest-ratio TSA in BC and BC-18 is the third highest;
counted at their upper bounds, both exceed their own envelope
(`envelope_bound.json:50,63,69`). BC-11 Kamloops, at 0.7853, sits between them and carries no null
rows (`units.csv:121`).

**An overlay that can exceed its own envelope is not a scaling of the envelope; it is a second,
independent land base.**

---

## 9. Definition cannot be separated from province in this data

**Definition is nested inside province for Ontario, Quebec and BC.** Each of those three provinces
contributes exactly one construct (`verification.txt:40-41,50-53`).

**Manitoba is the only province with more than one construct**, and its usable contrast is the only
unconfounded one available:

| construct family | n | median ratio |
| --- | ---: | ---: |
| wood-supply netdown | 5 | **0.6866** |
| FML 2 "Managed Area" | 12 | **0.3915** |

Mann-Whitney **U = 49, p = 0.0485**, rank-biserial **0.633** (`results.json:406-412`).

That contrast is **itself confounded with forest section**: every netdown unit is in MOUNTAIN or
PINELAND, and every FML 2 managed-area unit is in SASKATCHEWAN RIVER, a HIGHROCK zone or NELSON
RIVER. No forest section appears in both groups (`units.csv:95-111`).

The 4-level test inside Manitoba is **not significant**: **H = 4.252, df = 3, p = 0.2355**, with
cells of n = **3, 1, 1, 12** (`results.json:400-402`; `:347,360,373,386`).

**Manitoba's own documents use eight different terms for an operable construct**: *Harvestable Forest
Land Base*, *Harvestable Forest Landbase*, *Net Harvestable Forest Land Base*, *Net: Harvestable
Forest Land Base*, *Net harvestable Forest Landbase*, *Operable Forest Landbase*, *Managed Area* and
*Managed Land Base* — plus two scenario-qualified variants of the same construct on the licence-wide
aggregate rows. A province that names the same idea eight ways cannot be given a single
definition-aware factor from this data.

---

## 10. What drives the ratio — almost nothing measurable

After removing province, almost nothing measurable is left.

| predictor | pooled r | p |
| --- | ---: | ---: |
| the unit's envelope share of its gross area | **0.1718** | **0.0374** |
| unit size (log gross area) | **0.0470** | **0.5718** |

(`results.json:1009-1010,1053-1054`.) The pooled correlations before removing province are larger
(0.3925 and −0.1817, `results.json:974-975,1018-1019`) — they are province effects, not forest
properties.

**The Map of Forest Management class composition test could only be run on 56 of 147 units —
Ontario and Manitoba** (`results.json:1060-1067`). Quebec and BC per-unit envelopes do not carry
class composition, and **those are the two provinces with the most extreme ratios**. Within Ontario
and Manitoba no class holds up:

| class | pooled ON+MB | inside Ontario | inside Manitoba |
| --- | ---: | --- | --- |
| 11 | r = **0.29** (p = 0.0290) | r = **0.16** (p = **0.33**) | r = **−0.13** (p = **0.61**) |
| 12 | ρ = **−0.345** (p = 0.0092) | — | — |
| 13 | r = −0.0034 (p = 0.9804) | — | — |

(`results.json:1074-1075,1088-1089,1081-1082,1114-1115,1150-1151,1139,1145`.)

Class 11's pooled r = 0.29 is a province effect that vanishes inside each province. **Class 12's
Spearman ρ = −0.345 is driven by one outlier — MB-14 carries 87.75 % class 12**
(`results.json:1139,1145`; `units.csv:98`).

---

## 11. The sample, stated honestly

| | |
| --- | ---: |
| Units | **147**, four provinces |
| Measured units' envelopes | **111,571,615 ha** |
| National envelope | **319,834,869 ha** |
| Share of the national envelope covered by the units | **34.88 %** |

(`results.json:57,1294,1296-1297`.)

**130,924,382 ha — 40.93 % — of the national envelope sits in provinces with no operable-area
measurement at all** (`results.json:1299-1300`):

| province | envelope (ha) |
| --- | ---: |
| NT | 33,241,567 |
| AB | 27,364,081 |
| YT | 23,008,882 |
| SK | 21,820,808 |
| NL | 21,754,081 |
| NB | 2,477,509 |
| NS | 1,256,048 |
| PE | 1,406 |

(`results.json:1302-1313`.)

**Inside the four measured provinces the units are partial:**

| province | units | share of that province's envelope covered |
| --- | ---: | ---: |
| Ontario | 39 FMUs | **53.7 %** |
| Quebec | 54 units | **43.9 %** |
| Manitoba | 17 FMUs | **26.4 %** |
| BC | 37 TSAs | **complete** (100.09 %; the per-TSA sum exceeds the province total by 45,304 ha, `results.json:1303,1319`) |

(`results.json:1316-1319`.)

> **The negative result is robust to that gap — it comes from data that does exist. The reverse is
> not true: nothing here licenses any factor for the unmeasured 65 %.**

---

## 12. What would change the answer, in order of leverage

1. **Per-unit Map of Forest Management class composition for Quebec and BC.** It exists in the
   national tile results but is not aggregated per unit, and it would let the class test run on the
   two provinces with the most extreme ratios (§10).
2. **A second province with more than one construct**, so definition can be separated from geography
   — Saskatchewan or Alberta, each with both a THLB-style figure and a wood-supply netdown (§9).
3. **A re-measured BC THLB with `thlb_fact` populated**, since three TSAs carry 2,051,242 ha of null
   rows contributing 0 ha of THLB, and two of them are among the three highest-ratio TSAs — the two
   whose figure exceeds their own envelope once the null rows are counted (§8).
4. **A stated vintage tolerance**, since the sample spans **2001 to 2024** on the BC FAIB vintages
   (`units.csv:112-148`), one BC TSA's vintage is not stated, and Manitoba's FML 2 document is dated
   **2025-06-30** (`units.csv:95-111`).

---

## 13. What is committed here, and what is not

**Committed** (15 files; the 14 files other than this report total **500,858 bytes**):

| file | what it is |
| --- | --- |
| `REPORT.md` | this report |
| `units.csv` | 147 rows, one per unit, 18 columns |
| `units.json` | the same rows plus verbatim definitions, per-unit class areas and province extras |
| `results.json` | every statistic quoted above |
| `verification.txt` | the summary check against the sources, the exceeds-the-envelope list and the definitions in use |
| `citations.json` | each unit indexed to the file and line of the province artifact its record was read from |
| `envelope_bound.json` | the two Quebec units above their envelope and the three BC TSAs with null `thlb_fact` rows |
| `sources.py` | boundary parsers: four province artifacts → one trusted `Unit` record |
| `stats.py` | pure statistical helpers |
| `assemble.py` | writes `units.csv`, `units.json`, `verification.txt` |
| `analyse.py` | writes `results.json` |
| `citations.py` | writes `citations.json` |
| `envelope_bound.py` | writes `envelope_bound.json` |
| `build_manifest.py` | writes `download_manifest.txt` |
| `download_manifest.txt` | URL, size and sha256 of every payload that is **not** committed |

**All five data artifacts re-run to byte-identical output.** `assemble.py`, `analyse.py` and
`citations.py` were re-executed against the same read-only inputs in a clean directory and their
outputs compared with `cmp` against the files committed here; `units.csv`, `units.json`,
`verification.txt`, `results.json` and `citations.json` all matched byte for byte.

**The parsers fail loudly rather than guess.** `sources.py` raises when a province artifact is
missing, when Ontario is not a 39-row list, when Quebec is not a 54-row list, when Manitoba is not a
17-unit table, when BC is not a 37-TSA table, and when the assembled count is not 147
(`sources.py:88-91,100-101,144-145,210-212,254-255,296-297`). An unmapped Manitoba definition label
is a hard error, not a silent fallback (`sources.py:217-218`).

**Not committed**: the plan PDFs, the Ontario CSVs and the Quebec shapefiles (§14), and the four
province artifacts that `citations.json` points into — all recorded in `download_manifest.txt`.

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

---

## 14. Downloads — recorded, not committed

The plan PDFs, the Ontario CSVs and the Quebec shapefiles are **not** committed here. Their URLs,
sizes and digests are in `download_manifest.txt`:

| payload group | payloads | bytes |
| --- | ---: | ---: |
| Ontario forest management plan documents (Tables and Plan Text, per FMU) | 78 | 431,018,927 |
| Manitoba forest management plan and wood supply analysis documents | 35 | 199,820,955 |
| Ontario open-data CSVs | 2 | 89,576 |
| Quebec unités d'aménagement shapefiles, extracted from the MRNF diffusion bundles | 165 | 10,266,742,796 |
| Quebec unités d'aménagement boundary documentation (no number depends on these) | 4 | 15,395,840 |
| Province artifacts that `citations.json` points into | 4 | 556,397 |

(`download_manifest.txt:8-9,90-91,129-130,135-136,304-305,312-313`.)

The Quebec vector payloads total **10,266,742,796 bytes (10.27 GB)** as measured on disk at the time
of this commit. The Ontario plan PDFs total **431,018,927 bytes** and the Manitoba documents
**199,820,955 bytes**. Every fetch was a plain HTTPS GET — no credentials, no login, no approval
gate — and the URLs are recorded per payload.

`on_aha_ahv.csv` is already committed once in this repository, at
`notes/reports/ws4-non-bc-landbase-attempt/ontario_aha_ahv.csv`, with the same digest; it is
recorded here and not duplicated.
