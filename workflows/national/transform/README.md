# RSYC natural transform v2 (BC/QC core)

`workflows/national/transform/` implements the BC/QC core of
`rsyc_transform_v2`: domain-specific total-volume ratio models for British
Columbia and Québec, with split coastal spruce/fir, QC boreal moss/lichen and
QC mixedwood white/yellow-birch subdomains. It is **not** a national
transform, a WS4 dataset, a portal payload, or a yield/AAC claim.
Managed-basis curves are quarantined.

## What v2 does

The v1 transform rescaled the RSYC age axis with a global BC natural donor.
The BC/QC diagnostic showed that the empirical-to-RSYC ratio is not a
province-wide constant: it varies by ecological domain, species group and age
(`tmp/transform_compare/REPORT.md` in the parent workspace). v2 keeps the raw
RSYC curve and applies a smooth ratio:

```
V_v2(age) = V_RSYC_raw(age) * R_{province, domain, group, mode}(age)
```

`V_RSYC_raw(age) = b1 * exp(-b4*age) * (1 - exp(-b2*age))**b3`

### Modes

| Mode | Shape | Use |
|---|---|---|
| `potential` | Monotone non-decreasing `R(age)` | Undisturbed/positive-growth envelope |
| `landscape` | `R_potential(age) * exp(-gamma * H(age))` | Disturbance-adjusted landscape expectation |

`H(age)` is the cumulative negative-increment share above its age-100 value:
`H(age)=0` for `age<=100`, then grows only where the observed negative share
increases. The landscape adjustment can only discount old ages; it cannot
boost young ages above the potential curve. Both modes are anchored to the
observed V100 ratio, so they differ in shape, not in level at age 100.

### Fit

* 10-year age bins from the BC PSP (`PSP_5param_vs_RSYC`) and QC PEP
  (`PEP_dom_bio_fit_vs_RSYC`) ratio tables.
* Stable fits only; unstable fits remain evidence but do not enter the model.
* Inverse-variance weighting across source strata, with between-stratum
  spread added to each bin variance.
* Penalised monotone I-spline in `log R`, constrained to pass through the
  observed V100 ratio.
* Deterministic bootstrap over source strata and age rows (`200` replicates,
  seed `20261129`); the 5-95% band is stored on ages 1-200.
* Ages outside the fitted range are held flat at the boundary and flagged
  `extrapolated_young` / `extrapolated_old` in the application output.

## Domains

`domains.json` defines thirteen domains and deterministic rules. Resolution
order is BEC zone / QC `dom_bio` first, then ecozone/ecoprovince, then
explicit `unknown`. Conflicting evidence raises `DomainError`; there is no
silent default.

| Domain | Rule |
|---|---|
| `coastal` | BC CWH/CDF/MH other groups (conifer mixed, deciduous, pine, larch) |
| `coastal_spruce` | Coastal BEC / Pacific Maritime + native group `spruce` or `PICE.*` |
| `coastal_fir` | Coastal BEC / Pacific Maritime + native group `fir` or `ABIE.*` |
| `dry_interior` | BC IDF/PP/MS/BG |
| `moist_interior` | BC ICH/ESSF |
| `boreal_spruce_fir` | BC BWBS/SBS/SBPS conifer; unlabelled boreal conifer |
| `boreal_moss` | QC Pessière à mousses |
| `boreal_lichen` | QC Pessière à lichens |
| `boreal_mixedwood` | BC BWBS/SBS deciduous; unlabelled boreal deciduous |
| `boreal_mixedwood_white` | QC Sapinière à bouleau blanc |
| `boreal_mixedwood_yellow` | QC Sapinière à bouleau jaune |
| `temperate_hardwood` | QC Érablière à bouleau jaune/tilleul/caryer; Atlantic Maritime deciduous |
| `unknown` | No defensible match (including Toundra forestière, Taiga/Hudson) |

The coastal split uses the **native** species group, not the harmonised
`spruce_fir` model group. The QC subdomain split uses the `dom_bio` name.
Deciduous curves stay inside their subdomain; they are not re-pooled into
generic `boreal_mixedwood`.

BC tiles without a PSP BEC label use a committed dominant-BEC map
(50 tiles, from `tmp/cloud_compare/tile_bec_region.csv`). QC tiles without a
PEP `dom_bio` label use a committed dominant-`dom_bio` map (56 tiles, from
`tmp/qc_pep/qc_plot_tile_match.csv`). Remaining tiles use ecozone/ecoprovince
or `unknown`.

## Model inputs

`config/` contains the committed, compact inputs and the fitted model:

| File | Contents |
|---|---|
| `ratio_observations_bc.csv` | BC 10-year ratio rows by BEC x native group (540 rows) |
| `ratio_observations_qc.csv` | QC `dom_bio` 10-year ratio rows (188 rows) |
| `ratio_observations_qc_group.csv` | QC group-level hardwood donor table (explicit donor only) |
| `disturbance_shares.csv` | Observed negative/harvest shares by province x domain x group x 20-year bin |
| `v2_models.json` | Fitted potential/landscape profiles (coefficients, anchor, gamma, bootstrap bands) |

Rows are derived from the parent-workspace diagnostics; no portal data,
WS4 data, OSeCAN chain, or `data` submodule file is modified.

## Refit

```python
from workflows.national.transform import v2

observations = v2.load_observations()
shares = v2.load_shares()
models = v2.fit_models(observations, shares, n_boot=200)
v2.save_models(models)
```

`fit_models()` returns `{(province, domain, group): {"potential": ..., "landscape": ...}}`.
A key absent from the mapping has **no** ratio model; callers must flag it and
must not fall back to v1, another province, or a pooled group.

## Apply

```python
import pandas as pd
from workflows.national.transform import v2

library = pd.read_csv("data/derived/national/assortments/rsyc_tile_production/rsyc_tile_production_library.csv")
models = v2.load_models()
metadata, curves = v2.build_curves(
    library,
    models,
    province="BC",
    mode="landscape",
    weights_path="data/derived/national/assortments/rsyc_tile_production/tile_ecodistrict_weights.csv",
)
```

`build_curves()` returns one metadata row per curve and one row per curve x
age. Quality flags:

| Flag | Meaning |
|---|---|
| `ok` | Multi-stratum stable model |
| `thin` | Stable model but one source stratum (uncertainty is wider than the point estimate suggests) |
| `ok_donor` | Explicit QC group-level hardwood donor |
| `no_ratio_model` | No stable domain x group model; no v2 volume emitted |
| `merchantable_quarantined` | Non-total basis; rejected |
| `managed_quarantined` | Managed transform style; rejected |
| `source_qc_fail` | Source curve failed its QC gate |

## Validation (BC/QC core)

Validation outputs are under `tmp/rsyc_transform_v2/` in the working tree
(gitignored, analysis only): `REPORT.md`, `validation_by_key.csv`,
`validation_by_domain.csv`, `holdout_by_key.csv`, `tile_holdout.csv`,
`scanfi_shape_check.csv`, `domain_coverage.csv`, `v2_ratio_profiles.png`,
`v2_curve_comparison.png`.

Verdict summary from the final run (8 pass, 3 fail, 2 no-model):

* **Pass:** `coastal`, `coastal_spruce`, `dry_interior`, `moist_interior`,
  `boreal_spruce_fir`, `boreal_moss`, `boreal_mixedwood_yellow`,
  `temperate_hardwood`.
* **Fail:** `coastal_fir` (tile holdout 0.292), `boreal_lichen` (tile
  holdout 0.496), `boreal_mixedwood_white` (tile holdout 0.299 spruce-fir,
  0.566 deciduous).
* **No model:** `boreal_mixedwood` (31 curves) and `unknown` (216 curves).

The three original pooled failures are resolved into separate subdomains:

* Coastal CWH spruce (R100 ~3.85) and fir (~2.91) are now separate models.
  `coastal_spruce` passes tile holdout at 0.165; `coastal_fir` improves from
  the pooled 0.371 to 0.292 but remains above the 0.25 gate.
* QC moss (R100 ~0.88) and lichen (~0.46) are now separate models.
  `boreal_moss` passes tile holdout at 0.234; `boreal_lichen` fails at 0.496
  with only 8 tiles.
* QC Sapinière blanc (R100 ~0.79) and jaune (~0.71) are now separate models.
  `boreal_mixedwood_yellow` passes tile holdout at 0.224;
  `boreal_mixedwood_white` fails at 0.299 (spruce-fir) and 0.566 (deciduous).

Application coverage after the split is **BC 297/485, QC 190/674**. BC is
unchanged. QC drops from 228 to 190 because the previous mapping had assigned
35 deciduous curves from Pessière/Sapinière jaune to the generic
`boreal_mixedwood` domain and covered them with the Sapinière blanc model;
the corrected subdomain mapping makes those curves explicit
`no_ratio_model`. Three unlabelled Boreal Shield East spruce-fir curves also
lose the old pooled QC `boreal_spruce_fir` model. This corrects
over-coverage; it is not a modelling regression.

The SCANFI undisturbed-positive increment check is a shape check only. It
supports the coastal conifer-mixed, dry-interior conifer-mixed/pine and
moist-interior pine/spruce-fir shapes, and does not support several others;
it is reported separately and does not override the ratio-table validation.

## Limits

* BC/QC only; no national transfer claim. A third province needs a
  domain-matched donor plus local level calibration.
* Total volume only. Merchantable curves are rejected.
* The observed negative share is an interval-level diagnostic, not a
  survival model; `H(age)` is a transparent discount, not a disturbance
  simulator.
* The model inherits the BC PSP / QC PEP sample-design limitations and the
  BC total vs QC under-bark basis difference documented in the parent
  diagnostics.
* `thin` models rest on one source stratum. Their bootstrap bands include
  observation noise but not unobserved stratum variation.
* Split subdomains are single-stratum by construction. A leave-one-stratum
  holdout is not computable; the tile-level leave-one-tile-out check is the
  substitute. Tile-level errors include plot sampling and species-matching
  noise, so they are stricter than the fit-level holdout.
* The 0.25 tile gate is retained. Borderline subdomains (`coastal_fir` 0.292,
  `boreal_mixedwood_white` spruce-fir 0.299) are reported as failures rather
  than rounded to a pass.
