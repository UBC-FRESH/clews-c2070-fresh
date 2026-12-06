# V_sane empirical anchor curves (BC PSP / QC PEP)

**Status:** diagnostic empirical cross-section fits. **Not production yield
curves, not a managed AAC, and not a policy or supply claim.**

## What was added

- `ui/public/data/yield_curves/sane_bc.json` (`71` anchors, `c6cb13a15ccf2d3b…`)
- `ui/public/data/yield_curves/sane_qc.json` (`19` anchors, `9f24df70cf3e5324…`)
- `tmp/v_sane_anchors/v_sane_anchors.png` — 7-panel inspection plot (4 BC + 3 QC)
- A BC/QC-only **V_sane anchor** toggle in the yield-curve explorer (default OFF)

The payloads carry ages 1–200, the fitted `v_sane` array, observed 10-year
binned medians with IQR and n, V100, peak and CMAI with ages, R², n, quality,
source, age definition, volume basis, and domain-level portal mapping.

## Key anchors

| province | domain | group | model | quality | n | V100 | peak m³/ha @ yr | CMAI m³/ha/yr @ yr | R² | mapped curves |
|---|---|---|---|---:|---:|---:|---:|---|---:|---:|
| BC | IDF | conifer_mixed | rsyc5 | ok | 2,216 | 219.9 | 221.6 @ 113 | 2.70 @ 66 | 0.850 | 4 |
| BC | ICH | conifer_mixed | rsyc5 | ok | 1,972 | 442.1 | 443.3 @ 106 | 5.41 @ 66 | 0.929 | 8 |
| BC | SBS | pine | rsyc5 | ok | 1,091 | 357.5 | 358.0 @ 105 | 4.73 @ 56 | 0.961 | 19 |
| BC | CWH | conifer_mixed | rsyc5 | monotone | 5,903 | 978.9 | 1076.0 @ 200 | 11.76 @ 59 | 0.940 | 15 |
| QC | ALL | spruce_fir | rsyc4 | ok | 11,999 | 99.1 | 108.4 @ 68 | 2.14 @ 39 | 0.948 | 268 |
| QC | ALL | intolerant_hardwood | femic5 | ok | 2,669 | 168.9 | 169.6 @ 109 | 2.63 @ 40 | 0.989 | 93 |
| QC | ALL | cedar | femic5 | flagged · thin | 293 | 204.2 | 255.4 @ 200 | 3.14 @ 23 | 0.969 | 0 |

The four BC panels are the well-sampled zone × group fits; CWH
`conifer_mixed` is monotone and its peak is not identified. The QC group fits
are province-wide (domain `ALL`); cedar is thin/flagged and drawn dashed.

## Mapping

- BC anchors are **domain-level** BEC zone × group fits. A portal curve is
  matched only when its tile's dominant BEC zone (from PSP visit counts) is
  the anchor zone and its species group matches. The tile is not presented as
  the fit domain.
- QC `spruce_fir` maps to portal `spruce` + `fir`; `intolerant_hardwood` maps
  to `deciduous`; `cedar` has no matching portal group and is exposed as a
  domain-level curve only. `dom_bio` and `zone_veg` fits are domain-level and
  intentionally unmapped.
- A selected curve with no matching anchor shows `No V_sane anchor for this curve`.

## Caveats

- These are **cross-section** fits to PSP/PEP visits, not remeasured growth
  trajectories. Age scatter, species mixing, and multi-cohort stands remain.
- BC age is leading-species total age; QC age is core-height age. The two are
  not the same age definition.
- BC total is gross 7.5 cm+ whole-stem volume; QC total is under-bark taper
  volume (0.15 m stump, 0 cm tip). Do not compare the two bases as if equal.
- Individual 5-parameter coefficients are weakly identified (`b1` and shape
  terms trade off); V100 and the plateau are the stable quantities.
- `ok` means the fit converged with acceptable bin R² and no bound; it does
  **not** mean validated. `monotone`, `unstable`, `thin`, and `flagged` are
  retained and visibly flagged/dashed.
- Domain-level anchors are not tile-specific and do not replace v2/raw/v1.

## Full anchor table

| province | level | domain | group | model | quality | thin | n | V100 | peak | peak age | CMAI | CMAI age | R2 | mapped curves |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BC | zone_group | BWBS | deciduous | rsyc5 | unstable | no | 466 | 433.9 | 537.6 | 163 | 4.38 | 88 | 0.972 | 13 |
| BC | zone_group | BWBS | pine | rsyc5 | unstable | no | 424 | 388.4 | not identified | — | 4.05 | 69 | 0.960 | 26 |
| BC | zone_group | BWBS | spruce | rsyc5 | ok · thin | yes | 181 | 460.7 | 468.6 | 113 | 5.07 | 77 | 0.938 | 26 |
| BC | zone_lifeform | BWBS | conifer | rsyc5 | unstable | no | 669 | 390.1 | 441.6 | 147 | 4.15 | 72 | 0.958 | 97 |
| BC | zone_lifeform | BWBS | deciduous | rsyc5 | unstable | no | 466 | 433.9 | 537.6 | 163 | 4.38 | 88 | 0.972 | 13 |
| BC | zone_species | BWBS | PL | rsyc5 | unstable | no | 419 | 389.2 | not identified | — | 4.06 | 69 | 0.960 | 0 |
| BC | zone_species | BWBS | AT | rsyc5 | unstable | no | 380 | 449.8 | 517.3 | 144 | 4.60 | 85 | 0.968 | 0 |
| BC | zone_species | BWBS | SW | rsyc5 | ok · thin | yes | 181 | 460.7 | 468.6 | 113 | 5.07 | 77 | 0.938 | 0 |
| BC | zone_species | BWBS | EP | rsyc5 | unstable · thin | yes | 62 | 200.3 | not identified | — | 3.24 | 50 | 0.551 | 0 |
| BC | zone_group | CWH | conifer_mixed | rsyc5 | monotone | no | 5,903 | 978.9 | not identified | — | 11.76 | 59 | 0.940 | 15 |
| BC | zone_group | CWH | deciduous | rsyc5 | monotone | no | 373 | 513.4 | not identified | — | 9.66 | 27 | 0.969 | 15 |
| BC | zone_group | CWH | fir | rsyc5 | monotone | no | 439 | 1029.8 | not identified | — | 12.64 | 65 | 0.980 | 16 |
| BC | zone_group | CWH | spruce | rsyc5 | monotone | no | 869 | 1435.5 | not identified | — | 17.89 | 46 | 0.967 | 10 |
| BC | zone_lifeform | CWH | conifer | rsyc5 | monotone | no | 7,242 | 1038.5 | not identified | — | 11.88 | 54 | 0.931 | 76 |
| BC | zone_lifeform | CWH | deciduous | rsyc5 | monotone | no | 373 | 513.4 | not identified | — | 9.66 | 27 | 0.969 | 15 |
| BC | zone_species | CWH | HW | rsyc5 | monotone | no | 3,404 | 1093.7 | not identified | — | 13.93 | 55 | 0.961 | 0 |
| BC | zone_species | CWH | FD | rsyc5 | unstable | no | 1,844 | 786.5 | not identified | — | 7.95 | 75 | 0.971 | 0 |
| BC | zone_species | CWH | SS | rsyc5 | monotone | no | 869 | 1435.5 | not identified | — | 17.89 | 46 | 0.967 | 0 |
| BC | zone_species | CWH | CW | rsyc5 | unstable | no | 652 | 932.1 | not identified | — | 10.89 | 71 | 0.956 | 0 |
| BC | zone_species | CWH | BA | rsyc5 | monotone | no | 439 | 1029.8 | not identified | — | 12.64 | 65 | 0.980 | 0 |
| BC | zone_species | CWH | DR | rsyc5 | monotone · thin | yes | 286 | 522.2 | not identified | — | 10.38 | 29 | 0.980 | 0 |
| BC | zone_group | ESSF | fir | rsyc5 | unstable | no | 472 | 254.0 | 258.1 | 132 | 3.20 | 63 | 0.409 | 0 |
| BC | zone_group | ESSF | pine | rsyc5 | unstable · thin | yes | 119 | 351.8 | 355.6 | 110 | 4.12 | 65 | 0.689 | 0 |
| BC | zone_group | ESSF | spruce | rsyc5 | ok · thin | yes | 196 | 382.6 | 412.8 | 128 | 3.90 | 90 | 0.764 | 0 |
| BC | zone_lifeform | ESSF | conifer | rsyc5 | ok | no | 801 | 294.7 | 296.9 | 113 | 3.56 | 68 | 0.824 | 0 |
| BC | zone_species | ESSF | BL | rsyc5 | unstable | no | 472 | 254.0 | 258.1 | 132 | 3.20 | 63 | 0.409 | 0 |
| BC | zone_species | ESSF | SE | rsyc5 | ok · thin | yes | 196 | 382.6 | 412.8 | 128 | 3.90 | 90 | 0.764 | 0 |
| BC | zone_species | ESSF | PL | rsyc5 | unstable · thin | yes | 119 | 351.8 | 355.6 | 110 | 4.12 | 65 | 0.689 | 0 |
| BC | zone_group | ICH | conifer_mixed | rsyc5 | ok | no | 1,972 | 442.1 | 443.3 | 106 | 5.41 | 66 | 0.929 | 8 |
| BC | zone_group | ICH | deciduous | rsyc5 | unstable · thin | yes | 159 | 275.5 | 280.3 | 90 | 3.78 | 60 | 0.884 | 8 |
| BC | zone_group | ICH | larch | rsyc5 | monotone | no | 353 | 385.1 | not identified | — | 4.30 | 62 | 0.976 | 8 |
| BC | zone_group | ICH | pine | rsyc5 | monotone | no | 787 | 361.4 | not identified | — | 5.23 | 47 | 0.988 | 17 |
| BC | zone_group | ICH | spruce | rsyc5 | unstable · thin | yes | 218 | 621.1 | 621.1 | 100 | 7.16 | 75 | 0.940 | 8 |
| BC | zone_lifeform | ICH | conifer | rsyc5 | ok | no | 3,402 | 421.0 | 427.8 | 116 | 5.08 | 62 | 0.964 | 56 |
| BC | zone_lifeform | ICH | deciduous | rsyc5 | unstable · thin | yes | 159 | 275.5 | 280.3 | 90 | 3.78 | 60 | 0.884 | 8 |
| BC | zone_species | ICH | FD | rsyc5 | unstable | no | 1,274 | 427.1 | 428.0 | 104 | 4.92 | 72 | 0.942 | 0 |
| BC | zone_species | ICH | PL | rsyc5 | monotone | no | 746 | 357.0 | not identified | — | 5.29 | 47 | 0.986 | 0 |
| BC | zone_species | ICH | HW | rsyc5 | monotone | no | 390 | 510.8 | not identified | — | 6.47 | 63 | 0.934 | 0 |
| BC | zone_species | ICH | LW | rsyc5 | monotone | no | 353 | 385.1 | not identified | — | 4.30 | 62 | 0.976 | 0 |
| BC | zone_species | ICH | CW | rsyc5 | unstable | no | 305 | 460.2 | 465.9 | 85 | 7.02 | 56 | 0.560 | 0 |
| BC | zone_species | ICH | SW | rsyc5 | unstable · thin | yes | 218 | 621.1 | 621.1 | 100 | 7.16 | 75 | 0.940 | 0 |
| BC | zone_species | ICH | AT | rsyc5 | unstable · thin | yes | 92 | 364.8 | not identified | — | 4.42 | 200 | 0.927 | 0 |
| BC | zone_group | IDF | conifer_mixed | rsyc5 | ok | no | 2,216 | 219.9 | 221.6 | 113 | 2.70 | 66 | 0.850 | 4 |
| BC | zone_group | IDF | larch | rsyc5 | unstable · thin | yes | 113 | 258.4 | not identified | — | 2.65 | 63 | 0.907 | 4 |
| BC | zone_group | IDF | pine | rsyc5 | ok | no | 472 | 198.4 | 199.2 | 84 | 3.63 | 44 | 0.566 | 9 |
| BC | zone_lifeform | IDF | conifer | rsyc5 | ok | no | 2,828 | 224.2 | 227.6 | 117 | 2.76 | 61 | 0.910 | 29 |
| BC | zone_species | IDF | FD | rsyc5 | ok | no | 2,197 | 219.3 | 220.9 | 113 | 2.70 | 66 | 0.851 | 0 |
| BC | zone_species | IDF | PL | rsyc5 | unstable | no | 412 | 206.2 | 206.8 | 84 | 3.90 | 43 | 0.454 | 0 |
| BC | zone_species | IDF | LW | rsyc5 | unstable · thin | yes | 113 | 258.4 | not identified | — | 2.65 | 63 | 0.907 | 0 |
| BC | zone_group | MS | conifer_mixed | rsyc5 | unstable · thin | yes | 238 | 178.1 | not identified | — | 61.82 | 1 | 0.118 | 1 |
| BC | zone_group | MS | pine | rsyc5 | unstable | no | 676 | 489.7 | 616.0 | 167 | 4.95 | 88 | 0.882 | 3 |
| BC | zone_group | MS | spruce | rsyc5 | unstable · thin | yes | 153 | 503.5 | 593.9 | 137 | 5.04 | 102 | 0.663 | 1 |
| BC | zone_lifeform | MS | conifer | rsyc5 | unstable | no | 1,214 | 400.9 | 432.7 | 134 | 4.37 | 69 | 0.648 | 8 |
| BC | zone_species | MS | PL | rsyc5 | unstable | no | 676 | 489.7 | 616.0 | 167 | 4.95 | 88 | 0.882 | 0 |
| BC | zone_species | MS | FD | rsyc5 | unstable · thin | yes | 234 | 178.1 | not identified | — | 61.82 | 1 | 0.118 | 0 |
| BC | zone_species | MS | SW | rsyc5 | unstable · thin | yes | 153 | 503.5 | 593.9 | 137 | 5.04 | 102 | 0.663 | 0 |
| BC | zone_group | SBPS | pine | rsyc5 | monotone | no | 317 | 391.8 | not identified | — | 4.22 | 72 | 0.987 | 2 |
| BC | zone_lifeform | SBPS | conifer | rsyc5 | monotone | no | 338 | 376.2 | not identified | — | 4.19 | 69 | 0.990 | 7 |
| BC | zone_species | SBPS | PL | rsyc5 | monotone | no | 317 | 391.8 | not identified | — | 4.22 | 72 | 0.987 | 0 |
| BC | zone_group | SBS | conifer_mixed | rsyc5 | unstable · thin | yes | 164 | 471.8 | not identified | — | 4.88 | 175 | 0.945 | 8 |
| BC | zone_group | SBS | deciduous | rsyc5 | unstable | no | 378 | 393.9 | not identified | — | 4.06 | 64 | 0.892 | 8 |
| BC | zone_group | SBS | fir | rsyc5 | monotone · thin | yes | 288 | 323.2 | not identified | — | 3.31 | 85 | 0.959 | 16 |
| BC | zone_group | SBS | pine | rsyc5 | ok | no | 1,091 | 357.5 | 358.0 | 105 | 4.73 | 56 | 0.961 | 19 |
| BC | zone_group | SBS | spruce | rsyc5 | monotone | no | 813 | 406.6 | not identified | — | 5.09 | 63 | 0.907 | 10 |
| BC | zone_lifeform | SBS | conifer | rsyc5 | monotone | no | 2,356 | 383.2 | not identified | — | 4.65 | 59 | 0.927 | 61 |
| BC | zone_lifeform | SBS | deciduous | rsyc5 | unstable | no | 378 | 393.9 | not identified | — | 4.06 | 64 | 0.892 | 8 |
| BC | zone_species | SBS | PL | rsyc5 | ok | no | 1,091 | 357.5 | 358.0 | 105 | 4.73 | 56 | 0.961 | 0 |
| BC | zone_species | SBS | SW | rsyc5 | monotone | no | 813 | 406.6 | not identified | — | 5.09 | 63 | 0.907 | 0 |
| BC | zone_species | SBS | AT | rsyc5 | unstable | no | 331 | 375.0 | not identified | — | 4.02 | 62 | 0.877 | 0 |
| BC | zone_species | SBS | BL | rsyc5 | monotone · thin | yes | 288 | 323.2 | not identified | — | 3.31 | 85 | 0.959 | 0 |
| BC | zone_species | SBS | FD | rsyc5 | unstable · thin | yes | 156 | 488.2 | not identified | — | 4.97 | 154 | 0.942 | 0 |
| QC | group | ALL | cedar | femic5 | flagged · thin | yes | 293 | 204.2 | not identified | — | 3.14 | 23 | 0.969 | 0 |
| QC | group | ALL | intolerant_hardwood | femic5 | ok | no | 2,669 | 168.9 | 169.6 | 109 | 2.63 | 40 | 0.989 | 93 |
| QC | group | ALL | spruce_fir | rsyc4 | ok | no | 11,999 | 99.1 | 108.4 | 68 | 2.14 | 39 | 0.948 | 268 |
| QC | dom_bio | Sapinière à bouleau jaune | cedar | femic5 | flagged · thin | yes | 132 | 207.0 | not identified | — | 3.02 | 43 | 0.888 | 0 |
| QC | dom_bio | Pessière à mousses | intolerant_hardwood | rsyc4 | flagged | no | 216 | 158.6 | not identified | — | 2.70 | 34 | 0.756 | 0 |
| QC | dom_bio | Sapinière à bouleau blanc | intolerant_hardwood | femic5 | ok | no | 864 | 157.9 | 161.0 | 86 | 2.59 | 45 | 0.988 | 0 |
| QC | dom_bio | Sapinière à bouleau jaune | intolerant_hardwood | femic5 | flagged | no | 1,070 | 173.1 | not identified | — | 2.72 | 36 | 0.977 | 0 |
| QC | dom_bio | Érablière à bouleau jaune | intolerant_hardwood | femic5 | flagged | no | 451 | 169.1 | not identified | — | 2.76 | 36 | 0.984 | 0 |
| QC | dom_bio | Pessière à lichens | spruce_fir | femic5 | thin · thin | yes | 294 | 39.3 | 46.3 | 131 | 0.40 | 104 | 0.641 | 0 |
| QC | dom_bio | Pessière à mousses | spruce_fir | femic5 | ok | no | 6,162 | 86.4 | 87.1 | 111 | 1.11 | 56 | 0.927 | 0 |
| QC | dom_bio | Sapinière à bouleau blanc | spruce_fir | femic5 | ok | no | 2,906 | 118.7 | 128.8 | 74 | 2.36 | 39 | 0.848 | 0 |
| QC | dom_bio | Sapinière à bouleau jaune | spruce_fir | femic5 | ok | no | 1,830 | 125.1 | 130.1 | 79 | 2.40 | 38 | 0.950 | 0 |
| QC | dom_bio | Érablière à bouleau jaune | spruce_fir | femic5 | ok | no | 677 | 152.6 | 154.2 | 117 | 2.51 | 34 | 0.956 | 0 |
| QC | dom_bio | Érablière à tilleul | spruce_fir | femic5 | flagged · thin | yes | 121 | 207.2 | not identified | — | 3.82 | 11 | 0.891 | 0 |
| QC | zone_veg | Tempérée nordique | cedar | femic5 | flagged | no | 282 | 205.2 | not identified | — | 9.03 | 1 | 0.978 | 0 |
| QC | zone_veg | Boréale | intolerant_hardwood | femic5 | ok | no | 1,082 | 165.1 | 165.1 | 101 | 2.57 | 42 | 0.971 | 0 |
| QC | zone_veg | Tempérée nordique | intolerant_hardwood | femic5 | flagged | no | 1,587 | 172.4 | not identified | — | 2.76 | 35 | 0.989 | 0 |
| QC | zone_veg | Boréale | spruce_fir | rsyc4 | ok | no | 9,365 | 91.2 | 96.8 | 71 | 1.88 | 40 | 0.927 | 0 |
| QC | zone_veg | Tempérée nordique | spruce_fir | femic5 | ok | no | 2,634 | 133.1 | 135.8 | 84 | 2.44 | 37 | 0.939 | 0 |

## Reproduction

```bash
.venv/bin/python workflows/ui/build_v_sane_anchors.py
.venv/bin/python workflows/ui/export_yield_curves_ui.py
.venv/bin/python -m pytest -q tests/test_ui_v_sane_anchors.py
```

---

## PSP cloud selection and per-curve tile-fit flag (v3.10/v3.11)

Two display-correctness fixes were added from `tmp/v2_cloud_fit/`:

### 1. PSP/PEP cloud group matching

The portal previously filtered the observed cloud by the index
`species_group`. For 38 of the 116 modelled curves with enough PSP points that
group differs from the v2 model group. The selector now uses the curve's
**v2 model group and species first**:

- exact species match (`PSEU.MEN -> FD`, `ABIE.BAL -> BA`, `PICE.GLA -> SW`,
  `PICE.MAR -> SB`, `PINU.CON -> PL`, `PINU.PON -> PY`, `PINU.BAN -> PJ`,
  `LARI.LAR -> LW`) when at least the published fallback minimum (5) points
  exist in the tile;
- otherwise the v2 group (for example `conifer_mixed` or `spruce/fir`);
- otherwise the documented index `species_group`;
- otherwise all groups in the tile.

Every fallback is labelled in the PSP/PEP note. The QC PEP cloud uses the same
v2-group filter (`spruce_fir`, `intolerant_hardwood`/`tolerant_hardwood`,
`pine`, `other_conifer`); exact QC species filtering is not available because
the PEP payload carries group labels rather than tree species.

**Test result:** 38/38 known mismatch curves select a v2-derived group. The
breakdown is 15 `fir -> conifer_mixed`, 11 `fir -> spruce_fir`, and 12
`spruce -> spruce_fir`; see `tests/test_ui_cloud_fit_flags.py`.

### 2. Tile-fit / BEC-match flag

`ui/public/data/yield_curves/cloud_fit_bc.json` is regenerated from
`tmp/v2_cloud_fit/cloud_fit.csv` and `cloud_fit_portal.csv`. It carries 116
modelled curves and does **not** change v2.

| flag | buckets | counts |
|---|---|---:|
| BEC match | high / mixed / low / not assessed | 45 / 8 / 6 / 57 |
| species match | exact / group | 87 / 29 |
| tile fit | good / mixed / poor / not assessed | 17 / 11 / 26 / 62 |
| assessed curves | primary PSP comparison | 54 |

- `BEC match` is the PSP-point-weighted share in the curve's own BEC zones:
  high >=0.8, mixed 0.5–0.8, low <0.5.
- `tile fit` uses the observed v2-vs-PSP median absolute log bias and within-IQR
  share; any mature-age bin with v2 >2x or <0.5x the tile median forces
  `poor`.
- `not assessed` is shown when the curve has no primary cloud-fit comparison
  (or no cloud-fit payload); the UI text is `tile fit: not assessed`.
- A `tile fit poor` badge and a `BEC match low` badge are shown in the
  metadata strip. These are display diagnostics, not model-fit verdicts.

The metadata strip now shows `tile fit · BEC match · species match` for every
curve, and the cloud-fit payload is hashed in `index.json` / `manifest.json`.

### Screenshots

- `tmp/v_sane_anchors/ui_desktop_sane.png`
- `tmp/v_sane_anchors/ui_desktop_tilefit_poor.png`
- `tmp/v_sane_anchors/ui_qc_pep.png`
- `tmp/v_sane_anchors/ui_mobile_sane.png`
- `tmp/v_sane_anchors/ui_v311_live.png` (live v3.11 footer badge)
