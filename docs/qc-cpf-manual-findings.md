# Quebec CPF Manual and Forest-Evolution Findings

**Date:** 2026-11-28  
**Scope:** Quebec `Manuel de détermination des possibilités forestières` 2023-2028, chapter 2.2 `Évolution de la forêt`, plus the Natura-2014 user guide and supporting calculation/optimization fiches.  
**Purpose:** establish the volume basis of the Quebec CPF/Natura/Artémis curves, whether total volume exists, where the curve data live, and what governs CMAI/rotation and managed AAC shape.

## 1. Retrieval, integrity, and local files

The live `forestierenchef.gouv.qc.ca` PDF URLs currently return **HTTP 200 with a 2,852-byte `text/html` maintenance page** (`<title>Site en cours de maintenance</title>`), not a PDF. All files below were therefore retrieved from the Internet Archive Wayback Machine using `id_` raw captures. Each local file begins with `%PDF-` and passes `pdfinfo`.

| ID | Local file under `tmp/qc_cpf_manual/` | Bytes | Pages | SHA-256 | Wayback capture |
|---|---|---:|---:|---|---|
| Calculation manual 1.4 (2024-07-30) | `FIC-00745-Calcul-des-possibilites-forestieres-4.0.1.pdf` | 238,005 | 7 | `bf065305805255736bd16f3ce4163d9ebdf9bd8d078cae33eb86f9a5cf81d431` | `20250805070650` |
| Evolution chapter 2.2 (2024-03-22) | `fic-00482-Evolution-de-la-foret-4.0.2.pdf` | 684,918 | 17 | `3c64458deb0a8925d5d7c86d9a7ba1ba671d1a22b923d353fe8e33810d42cde2` | `20250805070700` |
| Introduction 1.0 (2023-08-29) | `FIC-00742-Introduction-4.0.0.pdf` | 212,456 | 2 | `24c8c0abd8bc1296e5ff431bff69d9d274c03763e27aa94ca644a69eb6318c19` | `20250805070641` |
| Fascicle 1.2, 2018-2023 | `1-2_calcul-et-determination-des-possibilites-forestieres.pdf` | 543,705 | 5 | `282fefdc0b59a01b6cdee451a9a0cfc6e7ae8d63baa78c1096a06efd69f62b0b` | `20250809151229` |
| Optimization 2.5 (2024-08-14) | `FIC-00747-Optimisation-et-variables-de-suivi-4.0.0.pdf` | 292,349 | 6 | `a9f1de45e2405725aaee0b49c461760605784fe2a1d5e0c51bd5b5486eaa5d79` | `20250805070726` |
| Wood production 3.9 (2024-07-30) | `FIC-00757-Production-de-bois-4.0.1.pdf` | 221,938 | 7 | `07206f40e0c6aae7123468561d2c007855dc995d5bff08476b8bc45180c12811` | `20250805070800` |
| Natura-2014 user guide (2017) | `GuideUtilisationNatura-2014.pdf` | 3,034,094 | 54 | `ec56b9489b5f4bd3aa0d9575ba7f39384e9f896ee1a271e75721e7cee5b8754b` | `20220120202637` |
| Fiche 2.2.1, fir volume correction | `FIC-2.2.1-Correction-volume-sapinieres.pdf` | 117,064 | 1 | `1a1440ba914fdf3ca82b87e608b7c4f5fc3f97dee6e5d7c082335227eb168b62` | `20250805070703` |
| Fiche 2.2.2, partial-cut volume correction | `FIC-2.2.2-Correction-volume-coupes-partielles.pdf` | 119,246 | 1 | `ede2214d3361258e78154c831e977449c98bb004f8550b353f178f1f72baa89c` | `20250805070705` |
| Fiche 2.2.3, poplar senescence | `FIC-2.2.3-Senescence-peupliers.pdf` | 124,220 | 2 | `d59458a656548e6dae43a1a2f02beca6e463d9b01384d31bf68848d678f56bc1` | `20250805070707` |

Requested URLs:

- `https://forestierenchef.gouv.qc.ca/wp-content/uploads/FIC-00745-Calcul-des-possibilites-forestieres-4.0.1.pdf`
- `https://forestierenchef.gouv.qc.ca/wp-content/uploads/fic-00482-Evolution-de-la-foret-4.0.2.pdf`
- `https://forestierenchef.gouv.qc.ca/wp-content/uploads/FIC-00742-Introduction-4.0.0.pdf`
- `https://forestierenchef.gouv.qc.ca/wp-content/uploads/1-2_calcul-et-determination-des-possibilites-forestieres.pdf`
- Index page: `https://forestierenchef.gouv.qc.ca/possibilites-forestieres/periode-2023-2028/manuel-determination-2023-2028/` (Wayback copy; it lists the chapter set, including 2.2.1/2.2.2/2.2.3 and 2.4.x).

The PDFs are **not committed**. All local copies and extracted text are under `tmp/qc_cpf_manual/` (gitignored), with `SHA256SUMS.txt` and `txt/`.

## 2. Exact volume definition

The CPF is a **gross merchantable volume** target, not a total-tree or total-biomass volume. Calculation manual, p. 1:

> « Les possibilités forestières sont établies en mètres cubes bruts par année et correspondent à la quantité de bois marchand que la forêt peut produire à long terme. Elles ne considèrent que les arbres vivants et matures des essences commerciales. Au Québec, les arbres ou les parties d'arbres dont le diamètre à hauteur de poitrine est supérieur à neuf centimètres sont considérés marchands. »

Evolution chapter, p. 5:

> « Les deux modèles prédisent l'évolution des caractéristiques dendrométriques des tiges marchandes, c'est-à-dire pour les tiges de plus de 9 centimètres de diamètre à hauteur de poitrine. »

Evolution chapter, p. 2, defines the forest-type input on the same basis:

> « Le type de forêt est un indicateur synthèse de la composition forestière. Au niveau des placettes, il est identifié sur la base du volume marchand brut par essence (volume des tiges ayant un diamètre à hauteur de poitrine supérieur à 9 centimètres). »

The Natura-2014 output field makes the meaning of “total” explicit. Guide, Annex 4, p. 35 (PDF p. 49):

> `TotVolm3HA` — « Volume marchand brut total en m3/ha dans une placette ou une strate »

and immediately adjacent:

> `TotNBHA` — « Nombre total de tiges marchandes à l'hectare dans la placette ou la strate »  
> `TotSTM2HA` — « Surface terrière marchande totale en m2/ha dans une placette ou une strate »

So **“volume total” in this documentation means the sum of merchantable gross volume across species/components, not total aboveground or total-tree volume**. The per-species fields are also “volume marchand brut” (e.g. `Volm3haFi`, `Volm3haFt`, `Volm3haRi`, `Volm3haRt`, `Volm3haSab`, pp. 35-36). No `volume net` definition and no deduction for defects, breakage, or non-merchantable tops was found in these documents.

Two consequences:

1. Stems below 9 cm DBH are outside the model. Natura simulates stands of **7 m height and more**, and the 0-7 m start of each curve is a linear extrapolation to zero merchantable volume, not a growth prediction (Evolution, pp. 9-10).
2. Artémis bucking is not a total-volume module. It partitions merchantable hardwood stems into sawlog classes:

> « Pour certaines espèces feuillues, un module de billonnage intégré dans le modèle Artémis-2014 prédit également le volume de bois d'œuvre selon la classification de Petro et Calvert (1976). » (Evolution, p. 5)

## 3. How Natura/Artémis curves are generated

The Evolution chapter gives the production chain explicitly. The five steps (p. 1):

> « 1. Caractérisation des placettes et création des groupes évolutifs  
> 2. Évolution des placettes dans les modèles de croissance  
> 3. Production des courbes moyennes par groupe évolutif  
> 4. Production des courbes actuelles en format HorizonCPF  
> 5. Validation des courbes »

### 3.1 Sample plots

Evolution, p. 6:

> « Des placettes-échantillons en provenance de diverses sources ministérielles sont utilisées :
> - Placettes échantillons permanentes et temporaires (3e, 4e et 5e inventaire écoforestier) en provenance de la Direction des inventaires forestiers.
> - Placettes-échantillons d'intervention forestière (DendroDif) en provenance de la Direction de l'aménagement et de l'environnement forestier.
> - Placettes-échantillons de suivi et de contrôle des interventions forestières du Secteur des opérations régionales.
> - Placettes de suivi d'effets réels des traitements sylvicoles en provenance de la Direction de la recherche forestière. »

Only stands **≥7 m tall** are simulated (p. 5). Natura-2014 was recalibrated with about 4,000 additional permanent-plot measurements from the 4th ecoforest inventory (Natura guide, p. 1 / PDF p. 15). Model calibration plots have at least two measurements and document up to 40 years of evolution; the model is considered reliable over 40 years (Evolution, p. 12).

### 3.2 Evolutionary groups

Groups are homogeneous units of sample plots. Criteria (p. 1):

> « La perturbation d'origine (Origine)  
> La perturbation moyenne ou l'intervention partielle (Perturbation)  
> Le sous-domaine bioclimatique (SDOM)  
> Le groupe de stations (GRSTAT)  
> Le type de forêt (TYF)  
> L'enjeu de composition (ENJ)  
> La classe de rendement (CLASSEV) »

The concatenation of SDOM, GRSTAT, TYF, ENJ and CLASSEV defines a group (p. 4). Natura groups can be GE5 (V1-V2-V3-V4-V5), GE3 (V12-V34-V5) or GE1 (no yield class); Artémis groups are GE2 (V1/V3) or GE1 (p. 5).

Natura yield classes are percentile classes of **gross merchantable volume by age class and station group** (p. 3). Artémis classes use periodic annual basal-area increment over 30 years (`AAP30`), with V1 below the 25th percentile and V3 above (p. 4). Artémis curves for 2023-2028 use only plots with initial basal area between 13 and 17 m²/ha, i.e. a medium removal level (p. 5).

### 3.3 Model assignment

Evolution, p. 5:

> « Généralement, Natura-2014 convient davantage aux types de forêt résineuse et aux feuillus intolérants. Artémis-2014 est utilisé généralement pour les feuillus tolérants, les cédrières et les prucheraies. »

Table 5 (p. 6) assigns Natura-2014 to white birch, poplar, larch, spruce, white pine, jack pine and fir types (except fir-yellow birch); all other forest types use Artémis-2014. Artémis was also used to simulate fir in the eastern balsam fir-white birch subdomain because Natura predictions were implausible there (p. 8).

### 3.4 Simulation horizon and step

Evolution, p. 6:

> « Les placettes-échantillons sont simulées dans les modèles de croissance sur une période de 150 ans pour Natura-2014 et de 100 ans pour Artémis-2014 selon un scénario d'évolution naturelle. Celui-ci ne contient pas de coupes partielles ni de perturbations naturelles durant l'horizon de simulation. Dans le cas du modèle Natura-2014, le résultat de la simulation est l'évolution par pas de 10 ans des variables dendrométriques par groupe d'essences à l'échelle de la placette-échantillon. Pour Artémis-2014, l'évolution des variables dendrométriques ainsi que les résultats du modèle de billonnage par période de 10 ans sont obtenus à l'échelle de la placette-échantillon par essence ou par groupe d'essences. »

Natura itself is a deterministic, 10-year-step stand model; it does not simulate partial cuts (Natura guide, p. 4 / PDF p. 18). Capsis is the simulation platform (Evolution, p. 5).

### 3.5 Variables and species groups

Natura, Evolution p. 8:

> « Les variables dendrométriques modélisées sont : le volume (V), la surface terrière (G), le nombre de tiges (N) et la hauteur dominante (Hd). »

The groups are:

> « les feuillus intolérants, les feuillus tolérants, les résineux intolérants, les résineux tolérants auxquels s'ajoute l'essence individuelle sapin baumier. » (p. 8)

Natura guide, p. 1: five dynamic modules simulate merchantable tree density, merchantable basal area, gross merchantable volume, dominant height and Shannon diameter diversity; two static modules estimate tree height and gross merchantable tree volume.

Artémis, Evolution p. 9:

> « Les courbes des groupes évolutifs Artémis sont produites via une moyenne pondérée des variables dendrométriques par pas de simulation de 10 ans. Ces variables sont : le volume (V), la surface terrière (G), le nombre de tiges (N) et la hauteur moyenne (Hmoy). »

### 3.6 Averaging and HorizonCPF formatting

- **Natura:** each plot curve is synchronized on mean age (dominant/co-dominant trees measured at 1 m height); the group curve is a **polynomial regression** of dendrometric variables against mean age (p. 8).
- **Artémis:** weighted mean by 10-year simulation step (p. 9).
- The formatted curve must start at **age 0** and evolve in **5-year steps**, by individual species, in a standard field layout (p. 9):

> « les courbes doivent débuter à l'âge 0 et représenter l'évolution, par pas de 5 ans, des variables dendrométriques par essence individuelle. »

- Natura curve start is extrapolated linearly to **zero merchantable volume** at the age where dominant height reaches 7 m (pp. 9-10). The original age reference is 1 m height, and a mean offset by bioclimatic subdomain/station group is applied (p. 10).
- Artémis time 0 is placed at **age 60**, 10-year steps converted to 5-year steps, and variables extrapolated back to age 10 (pp. 10-11). This is a Woodstock age mechanics convention, not a biological age zero.
- Natura species-group volumes are disaggregated to species in proportion to initial species representation, held constant over the horizon (p. 11).
- Poplar-dominated curves are adjusted after senescence so the intolerant-hardwood volume reaches **zero at 135 years** (p. 11; fiche 2.2.3, p. 1).

### 3.7 Validation

- Input validation against the model calibration domain; Natura uses age, dominant height, basal area, volume and stem count (p. 7).
- Simulation validation rejects out-of-range values and compares simulated **total volume** by age class and potential vegetation to observed plot distributions, with an upper bound of p75 + 2×(p75-p25) (p. 8).
- Curve validation checks plot count, absolute rotation age, senescence age, age at maximum volume, volume at absolute rotation age, maximum volume, sawlog volume at basal-area thresholds, basal-area/volume recovery time, and possible use as a post-cut return curve (p. 11).
- Table 6 (p. 13) compares Natura-2014 vs Natura-2009 mean curve parameters by subdomain (AEA, volume at AEA, maximum CMAI, maximum volume).

## 4. Where the curve data and HorizonCPF files live

The manual **does not publish a data endpoint or file inventory** for the curves. It says:

- The calculation is supported by HorizonCPF, an internal Oracle-based application that prepares inputs and codes the optimization models (Calculation manual, p. 3).
- Curves are made compatible with HorizonCPF, which produces the Woodstock models used in the CPF calculation (Evolution, p. 9).
- Unit calculation reports are available on the Forestier en chef website (Calculation manual, p. 7):

> « Les rapports sur le calcul des possibilités forestières de chaque unité d'aménagement ayant fait l'objet d'un nouveau calcul sont disponibles sur le site Internet du Forestier en chef. »

The public curve product is distributed separately through the BFEC model diffusion site, not through the manual:

- Index: `https://diffusion.mffp.gouv.qc.ca/diffusion/fec/diffusion/`
- Per-unit bundles: `Modeles_compresses/*.zip`, with `.are`, `.con`, `.csv` yield tables and development-type crosswalks.
- Our prior extraction (`docs/qc-bfec-full-extraction-report.md`, 2026-11-18) parsed **54 public units, 2,622 yield tables, 107,502 curve rows, 9.86 M inventory polygons, 37.85 M ha**.
- The published derivative `data/derived/national/qc_bfec_full/qc_bfec_curves.csv` currently contains **107,502 rows and 2,336 distinct `table_id` values**; summing unique tables within each unit gives the report's **2,622 unit-specific yield tables** (180 table IDs are shared across units). Columns are `unit, development_type, table_id, species_group, age, volume_conifer, volume_deciduous, volume_total, height`.
- Those curves start at age 0, run to age 200 in **5-year steps**, and are therefore in the HorizonCPF/Woodstock age-step format, matching the Evolution chapter requirement. They are **formatted, aggregated public curves**, not raw Capsis Natura/Artémis output: raw output is decadal, 100/150 years, by species group, and requires disaggregation and extrapolation.

**Answer to “are the BFEC/Woodstock curves the public output of these models?”** They are the public, formatted curve product derived from Natura-2014/Artémis-2014 and used by Woodstock, but they are not the raw model output. They include the 5-year interpolation, age-0 start extrapolation, species disaggregation, treatment-effect curves (imputation, proportional, parallel, shifted), and post-model corrections (fir volume, partial cuts, poplar senescence). For reconstruction/validation they are the best public source; for reproducing the models themselves they are insufficient (no sample plots, parameters, or raw decadal trajectories).

## 5. Can total volume be reconstructed?

**Total merchantable volume: yes.** Sum the species/group `Volm3ha*` fields, or use `TotVolm3HA` directly. This is the “volume total” used in the manual and in BFEC `volume_total`.

**Total aboveground/total-tree volume: no, not from these outputs.** The models only predict merchantable stems >9 cm DBH and do not output:

- sub-merchantable stems (<9 cm DBH);
- branches, foliage, roots, stump, or non-merchantable top;
- biomass components or biomass expansion factors;
- a total-tree taper equation that would recover the full stem below 9 cm or the crown.

Artémis bucking partitions merchantable hardwood volume into sawlog classes (Petro and Calvert 1976) for some species; it does not produce total biomass. Natura has no bucking module. The first 0-7 m segment of Natura curves is a linear interpolation to zero merchantable volume, so even merchantable volume in very young stands is not a model output.

If CLEWS needs total volume/biomass, it must apply an external biomass expansion factor or allometric system (e.g. Ung, Guo and Fortin 2013; the provincial allometry notes already in `docs/`) to the merchantable volume, and must document that conversion separately. Do **not** relabel BFEC `volume_total` as total biomass: it is gross merchantable volume summed across species.

## 6. What governs CMAI, rotation, and flat/declining managed AAC

### 6.1 CMAI and rotation age

Evolution, p. 10:

> « Pour chaque courbe Natura-2014, l'âge d'exploitabilité absolue est atteint lorsque l'accroissement annuel moyen en volume marchand est maximal. »

So AEA (absolute rotation age) is a **curve-level property**: the age at which merchantable-volume CMAI peaks. It is computed per curve and is one of the validation checkpoints (p. 11). The 2018 fascicle (p. 3, footnote 9) states the assumption behind the 150-year horizon:

> « En supposant une récolte à maturité absolue, soit l'âge auquel le peuplement donne le plus grand accroissement annuel moyen en volume, de l'ordre de 75 ans au Québec (Pothier et Savard 1998). »

The 150-year CPF horizon is thus approximately **two rotations** (Calculation manual, p. 4: “deux révolutions”). But rotation is not a single fixed parameter applied everywhere: AEA varies by curve/subdomain, and the optimization chooses harvest timing subject to constraints. The “possibilité unitaire” (m³/ha/an) is often called CMAI or forest yield, but it is an **AAC per managed area**, not the stand-level CMAI that defines AEA (Wood production, p. 4).

### 6.2 Optimization and the non-declining constraint

Calculation manual, p. 4:

> « De plus, un niveau de récolte ne pouvant pas diminuer dans le temps est imposé, mais il est permis de croître au fil du temps pour maximiser le volume de bois produit sur l'ensemble de l'horizon. »

Optimization chapter, p. 1:

> « Aux fins du calcul des possibilités forestières 2023-2028, la valeur à maximiser est le volume de bois toutes essences récolté. »

The optimal schedule covers **30 periods × 5 years = 150 years** (Optimization, p. 2; Calculation manual, p. 4). Volume regularization applies over 150 years for broad softwood/tolerant/intolerant groups, 50 years for individual species, and 100 years for SEPM (Calculation manual, p. 4). Wood production, p. 5:

> « Le résultat de l'optimisation correspond au plus grand volume constant de récolte toutes essences sur tout l'horizon de calcul. »

Therefore, **within the 150-year constrained horizon, the intended optimal AAC is flat or rising, not declining**. A declining managed AAC is not produced by the non-declining constraint itself. Declines observed in practice can come from:

1. **Yield-curve senescence/peak**: volume peaks and then falls (e.g. poplar curves forced to zero at 135 years; Evolution p. 11; fiche 2.2.3 p. 1). If harvest is scheduled on the declining limb, realized volume per hectare falls.
2. **Terminal/horizon-end effects**: the last periods have no post-horizon inventory value, and ending-inventory constraints can force a late drop; this is a common LP artifact and is outside the “non-declining AAC” constraint if the reported series extends past the constrained periods.
3. **Inventory exhaustion / age-class structure**: a first-period harvest of overmature inventory can be followed by a fallback before regeneration reaches merchantability. The non-declining constraint should prevent this inside the model, so a reported decline usually means the series is not the constrained optimal AAC, or is measured on a different product/aggregation/area base.
4. **Curve encoding**: the public BFEC yield tables are piecewise constant after maturity in at least some tables. For example, extracted table `tbl_05e4043f5abc` (unit 01171) rises to 225.2 m³/ha at age 30 and is constant at 216.7 m³/ha from age 45 to 200. An AAC built from such tables inherits plateaus; this is a table-encoding/scheduling artifact, not evidence that stand CMAI is flat.

The manual does not publish per-unit AAC time series, so attributing a specific observed decline requires the unit calculation report and the Woodstock schedule/outputs, not the manual alone.

### 6.3 Treatment effects

Treatment-effect curves are one of three categories (Evolution, p. 13):

> « 1. Plantations  
> 2. Éclaircies précommerciales  
> 3. Autres courbes d'effets de traitement »

“Other” curves represent total or partial cuts by imputing current curves with or without modification; proportional, parallel and shifted curves simulate a return on the same curve at a different age and are produced directly in HorizonCPF (p. 16). Partial-cut volume in the inventory is corrected separately for stands cut less than 40 years ago in yellow birch, maple, oak and white pine types, because inventory volume overestimated the true post-cut state relative to Artémis-2014 (fiche 2.2.2, p. 1). This matters when comparing modeled AAC to observed post-cut curves.

## 7. Equations, coefficients, and tables usable for validation

The manual contains only two derived-variable equations (Evolution, p. 10):

- Quadratic mean diameter: `dmq = 200 × sqrt(G / (N × π))`
- Mean volume per stem: `dm3_ti = 1000 × V / N`

With `G` in m²/ha, `N` in stems/ha, `V` in m³/ha, these yield `dmq` in cm and `dm3_ti` in dm³/stem.

The growth equations and coefficients are **not** in the manual. They are in the Direction de la recherche forestière publications cited by the manual:

- Auger, I. 2017. *Natura-2014 : Mise à jour et évaluation du modèle de croissance forestière à l'échelle du peuplement.* Note de recherche forestière n°147.
- Power, H. 2016. *Comparaison des biais et de la précision des estimations des modèles Artémis-2009 et Artémis-2014 ...* Note de recherche forestière n°143.
- Auger, I. 2017. *Guide d'utilisation du simulateur de croissance forestière Natura-2014 sur Capsis.*
- Power, H. 2015. *Guide d'utilisation du simulateur de croissance forestière Artémis-2014 sur Capsis.*

The Natura guide (downloaded) gives module structure and output fields but not the calibrated parameter values. The models run in Capsis; the executable/parameter files are not part of the public manual.

Tables that can be used immediately for validation or reconstruction:

| Source | Content | Use |
|---|---|---|
| Evolution Table 1, p. 3 | Age-class thresholds: 10 (<20), 30 (20-40), 50 (40-60), 70 (60-80), 90 (80-105), 120 (≥105) | Reconstruct Natura yield classes |
| Evolution Table 2, p. 3 | Natura V1-V5 percentile thresholds (p25, p50, p75, p95); V12/V34/V5 groupings | Assign yield class from volume distribution |
| Evolution Table 3, p. 4 | Artémis removal classes by basal area: CR_inf8 <8, Fort 8-13, Moyen 13-17, Faible 17-21, NP1 21-25, NP2 >25 m²/ha | Assign Artémis removal level |
| Evolution Table 4, p. 4 | Artémis V1 (≤p25 AAP30) and V3 (>p25) | Artémis yield class |
| Evolution Table 5, p. 6 | Model assignment by forest type | Validate which model produced a curve |
| Evolution Table 6, p. 13 | Natura-2014 vs 2009 deltas in AEA, volume at AEA, max CMAI, max volume by subdomain | Sanity-check curve version/level |
| Evolution Table 8, p. 15 | Plantation species composition by station family/subdomain | Validate plantation curve species split |
| Wood production, p. 5 | SEPM mean stem-volume constraints: weighted mean ≥120 dm³/stem; low-stem-volume harvest limits at 85 dm³, 5%/2%/0% classes | Reconstruct management constraints |
| BFEC extracted curves | 107,502 rows, 2,336 tables, 5-year steps, age 0-200, conifer/deciduous/total volume + height | Empirical validation/backcasting |

No public coefficient table for Natura/Artémis growth equations was found. The only way to obtain the exact equations is the research notes/guides and, for the executable, a request to the Direction de la recherche forestière or BFEC.

## 8. Implications for the CLEWS curve basis

1. **The Quebec CPF curve basis is merchantable gross volume (>9 cm DBH), not total volume.** CLEWS must label it `merchantable_volume` and must not compare it directly with total biomass or total-tree volume.
2. **BFEC `volume_total` is merchantable total.** It equals conifer + deciduous merchantable volume. It is not a biomass total. Rename it in analysis to avoid ambiguity.
3. **If CLEWS needs total biomass/energy volume**, apply a separate biomass expansion factor/allometric conversion to the merchantable volume, with explicit units and assumptions. The CPF/Natura/Artémis outputs cannot supply branches, foliage, roots, or sub-merchantable stems.
4. **Raw Natura/Artémis output is not public.** The public BFEC curves are the HorizonCPF-formatted, species-disaggregated, 5-year, age-0 product used by Woodstock. They are suitable for validation and for reproducing the public curve basis, but not for recovering the underlying sample plots or model parameters.
5. **Do not infer stand CMAI or biological rotation from a flat managed AAC.** A flat AAC can be the LP non-declining constraint or a piecewise-constant yield table. Use the curve's AEA/CMAI peak (Evolution p. 10) for stand-level rotation, and use the harvest schedule for the AAC.
6. **Declining managed AAC needs a unit-level diagnosis.** Check (a) whether the series extends beyond the 150-year constrained horizon, (b) whether it is a post-senescence yield curve, (c) whether it is an ending-inventory/terminal effect, and (d) whether the underlying BFEC table is piecewise constant. The manual gives the method, not the unit series.

## 9. Next data-access steps

1. **Use the existing BFEC extraction** at `data/derived/national/qc_bfec_full/` for curve validation. Filter to the units/subdomains used in CLEWS and compare the 5-year `volume_total` trajectory to the Natura/Artémis AEA and volume at AEA.
2. **Download the Natura-2014 research note 147 and Artémis note 143** if the equations themselves are needed. The Natura guide is already local; the Artémis guide URL in the manual (`Power-Hugues/Guide-Artemis-Capsis.pdf`) had no Wayback capture, so request it from the Direction de la recherche forestière or try the current MFFP/Quebec domain.
3. **Request the HorizonCPF curve files / model inputs** from BFEC or the Direction de la recherche forestière. The manual confirms HorizonCPF is internal; the public diffusion bundles are the published substitute.
4. **For a specific unit AAC decline**, download that unit's calculation report from the Forestier en chef site and compare its harvest schedule to the BFEC tables. The report, not the manual, contains the unit-level AAC series and adjustment factors.
5. **If total biomass is required**, use the existing allometry references (`docs/UngGuoFortin2013.pdf`, `docs/four-province-biomass-allometry.md`, `docs/bc-biomass-allometry.md`) and document the merchantable-to-total expansion factor. Do not silently treat CPF merchantable volume as total volume.

## 10. Key exact quotes (quick reference)

| Topic | Quote | Source/page |
|---|---|---|
| CPF definition | « volume maximum des récoltes annuelles de bois par essence ou par groupe d'essences ... » | Calculation manual, p. 1 |
| Merchantable threshold | « les arbres ou les parties d'arbres dont le diamètre à hauteur de poitrine est supérieur à neuf centimètres sont considérés marchands » | Calculation manual, p. 1 |
| Model output basis | « les tiges marchandes, c'est-à-dire pour les tiges de plus de 9 centimètres de diamètre à hauteur de poitrine » | Evolution, p. 5 |
| Natura total field | « Volume marchand brut total en m3/ha dans une placette ou une strate » | Natura guide, p. 35 |
| Simulation horizon | « 150 ans pour Natura-2014 et de 100 ans pour Artémis-2014 » | Evolution, p. 6 |
| Simulation step | « par pas de 10 ans » | Evolution, p. 6 |
| No partial cuts in natural scenario | « ne contient pas de coupes partielles ni de perturbations naturelles » | Evolution, p. 6 |
| HorizonCPF format | « débuter à l'âge 0 et représenter l'évolution, par pas de 5 ans » | Evolution, p. 9 |
| CMAI/rotation | « l'âge d'exploitabilité absolue est atteint lorsque l'accroissement annuel moyen en volume marchand est maximal » | Evolution, p. 10 |
| Non-declining harvest | « un niveau de récolte ne pouvant pas diminuer dans le temps est imposé » | Calculation manual, p. 4 |
| Optimization objective | « la valeur à maximiser est le volume de bois toutes essences récolté » | Optimization, p. 1 |
| Constant harvest result | « le plus grand volume constant de récolte toutes essences sur tout l'horizon de calcul » | Wood production, p. 5 |
| Poplar senescence | « un volume égal à zéro à 135 ans » | Evolution, p. 11; fiche 2.2.3, p. 1 |
| Partial-cut correction | « Le volume des peuplements issus d'une coupe partielle datant de moins de 40 ans a été corrigé ... » | Fiche 2.2.2, p. 1 |

## 11. Local artifacts

- PDFs: `tmp/qc_cpf_manual/*.pdf`
- Extracted text: `tmp/qc_cpf_manual/txt/*.txt`
- Hashes: `tmp/qc_cpf_manual/SHA256SUMS.txt`
- Index copy: `tmp/qc_cpf_manual/index.html`

These are intentionally outside the committed tree. Only this Markdown note is committed.
