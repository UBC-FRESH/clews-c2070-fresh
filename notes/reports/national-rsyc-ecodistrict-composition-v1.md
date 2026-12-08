# National RSYC ecodistrict composition front end v1

Generated 2026-12-08T14:11:26.885979+00:00.

## Scope and status

**This layer is composition and curve-shape evidence only. It is not an
absolute control, it does not replace the tile production layer, and it must
not be used as a provincial or national volume control.** It answers "what
front-ended curve shape does the published RSYC ecological hierarchy give for
each ecodistrict x species cell the SCANFI area frame needs", and nothing more.

- Needed keys from the SCANFI ecodistrict area frame: **5800**
  cells (**5800** records written), covering
  **672** ecodistricts, **843**
  ecodistrict x province units, and **422,475,762 ha**.
- Distinct curve identities (`ecodistrict_id x species`):
  **4677**. The published RSYC ecodistrict models and the
  tile-prior target carry no province dimension, so each identity is built once
  and every province-split area cell still receives its own record.
- Built **5508** records; **292** are labelled
  `cmai_target_unreachable`; **0** failed.
- No block geometry, stand type, or age class is used or invented. This layer is
  independent of the SCANFI block frame.

## Keys needed by the area frame

Keys come from `national_area_weights_ecodistrict.csv` (level `ecodistrict`,
one row per `unit_id x rsyc_species`), not from the RSYC catalogue.

- Source rows: **5800**; positive-area rows:
  **5800**; zero-area rows excluded:
  **0** (**0 ha**).
- The ecoprovince control frame `national_area_weights.csv`
  (**272** ecoprovince x species cells) adds
  **0** residual cells above the
  1e-06 ha tolerance; maximum absolute residual
  **3.725e-09 ha**. No ecoprovince-only key is needed,
  so this layer builds ecodistrict keys only.

## Model resolution

The ladder is `ecodistrict -> ecoregion -> ecoprovince -> ecozone`, taken from the published RSYC
backbone (`workflows/national/assortments/rsyc_backbone.py`) with the tile level
removed. Exact-species curves are exhausted across those levels before any
model-group curve is considered, and the generic curve is last.
**Tile and tile-region models are never borrowed**; the catalogue holds
**2443** national tile models that this
layer refuses to use. Only published national-scale, publishable volume fits are
read, and the RSYC ecodistrict-438 spelling correction is applied to strata ids.

| Selected level | Keys | Area (ha) | Built | Unreachable | Failed |
|---|---:|---:|---:|---:|---:|
| ecodistrict | 4314 | 398,931,554 | 4245 | 69 | 0 |
| ecoregion | 558 | 11,206,687 | 510 | 48 | 0 |
| ecoprovince | 290 | 3,589,145 | 249 | 41 | 0 |
| ecozone | 638 | 8,748,376 | 504 | 134 | 0 |
| **Total** | **5800** | **422,475,762** | **5508** | **292** | **0** |

### Evidence tiers

| Evidence tier | Keys | Area (ha) |
|---|---:|---:|
| `ecodistrict_direct` | 2696 | 369,530,501 |
| `ecodistrict_label_substitution` | 1618 | 29,401,053 |
| `hierarchy_fallback_own_label` | 1486 | 23,544,208 |

### Selected model by level and source

| Selected level | Source kind | Source species | Keys | Area (ha) |
|---|---|---|---:|---:|
| ecodistrict | exact_species | `ABIE.BAL` | 151 | 13,249,861 |
| ecodistrict | exact_species | `PICE.GLA` | 293 | 25,093,659 |
| ecodistrict | exact_species | `PICE.MAR` | 763 | 153,464,778 |
| ecodistrict | exact_species | `PINU.BAN` | 351 | 36,603,541 |
| ecodistrict | exact_species | `PINU.CON` | 228 | 20,766,049 |
| ecodistrict | exact_species | `PINU.PON` | 4 | 58,018 |
| ecodistrict | exact_species | `PINU.RES` | 9 | 612,886 |
| ecodistrict | exact_species | `PINU.STR` | 24 | 741,243 |
| ecodistrict | exact_species | `PSEU.MEN` | 57 | 5,132,958 |
| ecodistrict | species_group | `broadleaf` | 652 | 79,190,688 |
| ecodistrict | species_group | `coniferous` | 1782 | 64,017,873 |
| ecoprovince | exact_species | `ABIE.BAL` | 22 | 968,830 |
| ecoprovince | exact_species | `PICE.GLA` | 58 | 995,819 |
| ecoprovince | exact_species | `PICE.MAR` | 19 | 12,338 |
| ecoprovince | exact_species | `PINU.BAN` | 49 | 388,360 |
| ecoprovince | exact_species | `PINU.CON` | 25 | 69,790 |
| ecoprovince | exact_species | `PINU.PON` | 3 | 16,822 |
| ecoprovince | exact_species | `PINU.STR` | 40 | 66,290 |
| ecoprovince | exact_species | `PSEU.MEN` | 25 | 38,305 |
| ecoprovince | species_group | `broadleaf` | 49 | 1,032,590 |
| ecoregion | exact_species | `ABIE.BAL` | 41 | 1,755,240 |
| ecoregion | exact_species | `PICE.GLA` | 151 | 5,606,813 |
| ecoregion | exact_species | `PICE.MAR` | 17 | 138,756 |
| ecoregion | exact_species | `PINU.BAN` | 96 | 1,606,788 |
| ecoregion | exact_species | `PINU.CON` | 113 | 234,200 |
| ecoregion | exact_species | `PINU.PON` | 4 | 87,036 |
| ecoregion | exact_species | `PINU.RES` | 19 | 93,172 |
| ecoregion | exact_species | `PINU.STR` | 19 | 52,622 |
| ecoregion | exact_species | `PSEU.MEN` | 8 | 117,977 |
| ecoregion | species_group | `broadleaf` | 90 | 1,514,084 |
| ecozone | exact_species | `ABIE.BAL` | 35 | 214,042 |
| ecozone | exact_species | `PICE.GLA` | 154 | 6,802,148 |
| ecozone | exact_species | `PICE.MAR` | 24 | 66,248 |
| ecozone | exact_species | `PINU.BAN` | 128 | 493,891 |
| ecozone | exact_species | `PINU.CON` | 62 | 57,871 |
| ecozone | exact_species | `PINU.PON` | 32 | 46,552 |
| ecozone | exact_species | `PINU.RES` | 68 | 52,859 |
| ecozone | exact_species | `PINU.STR` | 82 | 102,256 |
| ecozone | exact_species | `PSEU.MEN` | 2 | 9 |
| ecozone | species_group | `broadleaf` | 51 | 912,498 |

- Fallback keys (anything that is not an ecodistrict-level model for the
  target's own label): **3104** keys,
  **52,945,260 ha**.
- Of those, **1486** keys
  (**23,544,208 ha**) borrowed a coarser ecological
  level, and **1618** keys
  (**29,401,053 ha**) used a model-group or
  generic label instead of the target's own published label.
- **1486** keys
  (**23,544,208 ha**) took a coarser
  model for the target's own label; the backbone prefers the exact species over
  the finer level. These are exactly the keys whose `evidence_tier` is
  `hierarchy_fallback_own_label`, which is the **safe reversal predicate** for
  this layer: `evidence_tier == "hierarchy_fallback_own_label"`.
- `ecodistrict_substitute` is populated **only** for those keys, and only when
  an ecodistrict-level group or generic model actually existed and was passed
  over: **1486** keys
  (**23,544,208 ha**). It carries the
  passed-over model's `model_id` and label
  (`ecodistrict_substitute_model_id` / `ecodistrict_substitute_label` in
  `curve_metadata.csv`). For every other key, including direct ecodistrict keys
  and ecodistrict label substitutions, the field is empty.
- Keys with no model at any level: **0**.

`fallback_steps` uses the RSYC backbone encoding: `0-3` for an exact-species
model at ecodistrict/ecoregion/ecoprovince/ecozone, `5-8` for a model-group
model, and `10-13` for a generic model. `level_steps` is the plain number of
hierarchy levels walked from ecodistrict (`0-3`). Both are recorded per key. A
group target resolved at ecodistrict level is direct evidence even though the
backbone encodes every group model as depth `5+`; the fallback classification
itself is carried by `evidence_tier` and `model_fallback_reason`.

## Target construction

1. `ecodistrict_target_from_tile_prior`: median of the tile front-end
   `target_cmai_age_years` for the same **species group x ecozone** cell.
2. `fallback_species_group_ecozone_tile_prior_median`: median of the tile
   front-end `cmai_age_transformed` prior for the same cell.
3. `fallback_species_group_median`: median of the tile front-end targets for the
   species group.
4. `fallback_national_median`: median of all tile front-end targets.

Every rejected candidate is recorded with its reason (`pool_empty`,
`outside_20_200`, `excluded_age_2_20_24`, `non_finite`). No provincial target is
invented, and no target is taken from the RSYC catalogue.

### Target sources

| Target source | Keys |
|---|---:|
| `ecodistrict_target_from_tile_prior` | 5800 |

### Target distribution by source

| Target source | n | min (y) | p10 (y) | median (y) | p90 (y) | max (y) | Distinct ages |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ecodistrict_target_from_tile_prior` | 5800 | 70 | 100 | 111 | 161 | 163 | 21 |

The prior pool is the published tile front-end dataset
(**3948** cells; source mix
{'national_natural_transform_prior': 2789, 'accepted_qc_front_end': 674, 'accepted_bc_front_end': 485}). It is tile-level
evidence reused as an ecodistrict prior, not an ecodistrict observation.

## Front-end construction

`S(t)=6t^5-15t^4+10t^3` and `g(a)=1-(1-s)(1-S((a/J)^p))` for `a<J`, with
`g(a)=1` at and after `J`; `chosen(a)=g(a)*raw(a)`. `J_base=argmax(raw)+1`;
candidate `J` values are `J_base` plus the 10-year grid from the first multiple
of 10 at or above `J_base` through 200. `p` is searched over
0.20-5.00 and `s` over 0.00-0.95 with the accepted coarse/fine
search. The front math is the shared `workflows/national/rsyc_front_end`
implementation; it is not reimplemented here.

Hard checks are raw backend exact at/after `J`, C2 at `J`, total inflections 2-3
(Gaussian sigma = 5 years), and a chosen CMAI age that is not 2, 20, or 24.
Selection minimises `|chosen CMAI age - target|`; ties break on fewer
inflections, lower maximum annual `|second difference|`, and lower mature delta.
No curve is forced when the target is unreachable.

## Counts by province

| Province | Keys | Built | Unreachable | Failed |
|---|---:|---:|---:|---:|
| AB | 763 | 751 | 12 | 0 |
| BC | 732 | 656 | 76 | 0 |
| MB | 454 | 454 | 0 | 0 |
| NB | 229 | 229 | 0 | 0 |
| NL | 437 | 342 | 95 | 0 |
| NS | 215 | 215 | 0 | 0 |
| NT | 592 | 592 | 0 | 0 |
| NU | 176 | 155 | 21 | 0 |
| ON | 446 | 446 | 0 | 0 |
| PE | 40 | 40 | 0 | 0 |
| QC | 589 | 503 | 86 | 0 |
| SK | 621 | 620 | 1 | 0 |
| YT | 506 | 505 | 1 | 0 |
| **Total** | **5800** | **5508** | **292** | **0** |

## Counts by species group

| Species group | Keys | Built | Unreachable | Failed |
|---|---:|---:|---:|---:|
| conifer_mixed | 164 | 139 | 25 | 0 |
| deciduous | 842 | 842 | 0 | 0 |
| fir | 816 | 749 | 67 | 0 |
| larch | 814 | 814 | 0 | 0 |
| pine | 1662 | 1595 | 67 | 0 |
| spruce | 1502 | 1369 | 133 | 0 |
| **Total** | **5800** | **5508** | **292** | **0** |

## CMAI target error

Error is `chosen CMAI age - target CMAI age` in years. A non-integer median
target (an even-sized tile cell) cannot be attained exactly by an integer CMAI
age, so those keys are labelled `cmai_target_unreachable` rather than forced.

| Metric | All retained | Built | Unreachable |
|---|---:|---:|---:|
| n | 5800 | 5508 | 292 |
| min (y) | 0.0 | 0.0 | 0.5 |
| p10 (y) | 0.0 | 0.0 | 0.5 |
| median (y) | 0.0 | 0.0 | 0.5 |
| p90 (y) | 0.0 | 0.0 | 12.0 |
| max (y) | 12.0 | 0.0 | 12.0 |
| exact (|e| = 0) | 5508 | 5508 | 0 |
| within +/-1 y | 5733 | 5508 | 225 |
| within +/-5 y | 5733 | 5508 | 225 |
| within +/-10 y | 5733 | 5508 | 225 |
| within +/-20 y | 5800 | 5508 | 292 |

### Worst target gaps

| Cell | Province | Species | Group | Status | Target (y) | Chosen (y) | Error (y) |
|---|---|---|---|---|---:|---:|---:|
| `ecodistrict:5.2:284:NU|PINU.BAN` | NU | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:284:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:285:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:286:NU|PINU.BAN` | NU | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:286:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:287:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:288:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:289:NU|PINU.BAN` | NU | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:289:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:290:NU|PINU.BAN` | NU | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:290:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:291:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:292:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:293:NL|PINU.BAN` | NL | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:293:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:294:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:295:NL|PINU.BAN` | NL | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:295:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.2:296:QC|PINU.BAN` | QC | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |
| `ecodistrict:5.3:305:NL|PINU.BAN` | NL | PINU.BAN | pine | cmai_target_unreachable | 70.0 | 82 | 12.0 |

## Exceptions and labelled cases

### Unreachable keys by target and gap

| Species | Target (y) | Gap (y) | Keys |
|---|---:|---:|---:|
| ABIE.BAL | 95.5 | 0.5 | 67 |
| CONIFEROUS | 112.5 | 0.5 | 25 |
| PICE.GLA | 95.0 | 1.0 | 68 |
| PICE.MAR | 117.5 | 0.5 | 65 |
| PINU.BAN | 70.0 | 12.0 | 67 |

| Cell | Province | Species | Case | Target (y) | Chosen/nearest (y) | Gap (y) | Detail |
|---|---|---|---|---:|---:|---:|---|
| `ecodistrict:13.1:955:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.1:956:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.1:957:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.1:958:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.1:959:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:940:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:941:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:942:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:943:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:944:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:945:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:946:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:947:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:948:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:949:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:950:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:951:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:952:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:953:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:954:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.2:960:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.3:936:YT|CONIFEROUS` | YT | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.3:937:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.3:938:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| `ecodistrict:13.3:939:BC|CONIFEROUS` | BC | CONIFEROUS | unreachable | 112.5 | 113 | 0.5 | target not reached |
| _267 more unreachable keys_ |  |  |  |  |  |  | full list in `summary.json` (`unreachable`) and `curve_metadata.csv` |

## Hard-check failures

_Every retained curve passes all four hard checks._

## Verification

- Verification gate: **True**
  (failures: **0**). Unresolved keys or retained
  hard-check failures make the CLI exit non-zero unless `--allow-failures` is
  passed; the artifacts are still written either way.
- Every needed key has a resolved model: **True**.
- Every needed key has a target: **True**.
- Status sum matches the record count: **True**.
- Retained curves passing all hard checks:
  **5800 / 5800**.
- Raw backend exact at/after `J`: **5800 / 5800**.
- C2 join at `J`: **5800 / 5800**.
- Total inflections 2-3: **5800 / 5800**.
- Chosen CMAI age allowed (not 2/20/24):
  **5800 / 5800**.
- Model fallback keys: **3104**.
- Target fallback keys: **0**.
- Unreachable keys: **292**.
- Failed keys: **0**.
- No silent drops: unresolved, unreachable, and failed keys are listed above.

## Outputs

- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_ecodistrict_front_end_v1/curves.json`: per-key raw/chosen 200-point arrays, source,
  target, front parameters, metrics, checks, and status.
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_ecodistrict_front_end_v1/curve_metadata.csv`: one row per needed key.
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_ecodistrict_front_end_v1/summary.json`: counts, level/tier tables, target errors,
  exceptions, verification flags, and the SHA-256 and byte size of every input.
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/derived/national/rsyc_ecodistrict_front_end_v1/REPORT.md`: this provisional report.
- `/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/notes/reports/national-rsyc-ecodistrict-composition-v1.md`: this durable report.

## Runtime

- Build runtime: **99.0 s (1.7 min)**
  with **16** worker process(es). The front math is a pure function
  of the resolved model and target, so the worker count changes wall-clock time
  only.
