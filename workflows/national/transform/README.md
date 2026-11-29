# RSYC natural transform v2 (BC/QC core)

`workflows/national/transform/` implements the first milestone of
`rsyc_transform_v2`: domain-specific total-volume ratio models for British
Columbia and Québec. It is **not** a national transform, a WS4 dataset, a
portal payload, or a yield/AAC claim. Managed-basis curves are quarantined.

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

`domains.json` defines seven domains and deterministic rules. Resolution
order is BEC zone / QC `dom_bio` first, then ecozone/ecoprovince, then
explicit `unknown`. Conflicting evidence raises `DomainError`; there is no
silent default.

| Domain | Rule |
|---|---|
| `coastal` | BC CWH/CDF/MH; Pacific Maritime |
| `dry_interior` | BC IDF/PP/MS/BG |
| `moist_interior` | BC ICH/ESSF |
| `boreal_spruce_fir` | BC BWBS/SBS/SBPS conifer; QC Pessière à mousses/lichens; boreal ecozones |
| `boreal_mixedwood` | Deciduous-leading boreal curves; QC Sapinière à bouleau blanc/jaune |
| `temperate_hardwood` | QC Érablière à bouleau jaune/tilleul/caryer; Atlantic Maritime deciduous |
| `unknown` | No defensible match (including Toundra forestière, Taiga/Hudson) |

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
`validation_by_domain.csv`, `holdout_by_key.csv`, `scanfi_shape_check.csv`,
`v2_ratio_profiles.png`, `v2_curve_comparison.png`.

Verdict summary from the final run:

* **Pass:** `dry_interior`, `moist_interior`, `temperate_hardwood`.
* **Fail:** `coastal` (BC coastal spruce-fir stratum holdout), `boreal_spruce_fir`
  (QC moss/lichen spruce-fir level guardrail and holdout), `boreal_mixedwood`
  (QC Sapinière spruce-fir holdout).
* **No model:** `unknown` (explicit; northern QC and two BC tiles).

These failures are reported, not forced. The main causes are real
within-domain heterogeneity:

* Coastal CWH spruce and fir have different levels (V100 ratio ~3.85 vs
  ~2.91); pooling them into one `spruce_fir` model makes a tile-level holdout
  miss by ~0.37 log.
* QC moss and lichen spruce-fir have V100 ratios ~0.88 and ~0.46; one
  `boreal_spruce_fir` model cannot represent both.
* QC Sapinière à bouleau blanc and jaune differ enough that a stratum holdout
  misses by ~0.27 log.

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
