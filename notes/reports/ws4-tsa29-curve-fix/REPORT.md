# P10 — TSA 29 curve-body fix reproduces the reference instance

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — TSA 29 (Williams Lake) reference reproduction |
| Branch | `feature/p10-national-estate-supply-grade` |
| Instance | TSA 29, built through the documented FEMIC path (`patchworks_btc` lane) |
| Status | **fixed and verified** — the rebuilt instance reproduces the reference |
| Evidence label | `model_estimate`; not a national claim, not policy grade |

## 1. The defect

The TSA 29 recipe carried **138 wrong curve bodies**. It is **not a wiring defect**: the
reference instance's `features.curve_id` and `products.curve_id` were already **byte-identical**
to a faithful build of the recipe, so no `curve idref` edit could have been the fix — and any
such edit would have moved `curve_id` values *away* from the reference.

The defect sits in the `<point>` bodies of the two total-yield curves of every analysis unit:

- `managed_total_<BEC>_<SI>_<292xxxx>` — the AU's treated/managed id, and
- `unmanaged_total_<BEC>_<SI>_<290xxxx>` — the same AU's unmanaged id,

for each of **69 AUs**. Both curves held non-bundle curves instead of the TSR bundle's **treated**
curve for that AU.

## 2. The rule

> For every curve whose id is `managed_total_*` or `unmanaged_total_*`, replace its `<point>`
> body with the body of `au_table.treated_curve_id` for the AU named in the curve id.

The AU key is the `290xxxx` form (the `managed_total_*` names carry the treated id `292xxxx`,
the `unmanaged_total_*` names carry `290xxxx`). In the bundle,
`au_table.treated_curve_id == au_table.managed_curve_id` for **all 69 rows**, which is why the
rule resolves to one curve body per AU and why the verification below shows both
`ref_matches_treated` and `ref_matches_managed` true.

**Verification — 138/138 curves, 61/61 distinct shapes, zero exceptions, zero guesses.** Every
body was recovered from the TSR model-input bundle at
`/srv/shared-data/gep/ws4/tsa-instances-consistent/tsa-29/provenance/model_input_bundle_tsr/`
(`au_table.csv`, `curve_points_table.csv`). Nothing was inferred, fitted, or interpolated.

`rule_verification.csv` (138 rows) records, per curve, whether the reference body matches each
candidate bundle curve of its AU:

| check | count |
| --- | ---: |
| reference body == bundle **treated** curve of its AU | **138 / 138** |
| reference body == bundle untreated curve of its AU | 0 / 138 |
| reference body == bundle unmanaged curve of its AU | 0 / 138 |
| reference body == bundle managed curve of its AU | 138 / 138 (treated == managed in the bundle) |
| distinct AUs covered | 69 (69 managed + 69 unmanaged) |
| distinct curve shapes among the 138 | 61 |

`t2_edits.csv` (138 rows) is the edit list actually applied: one row per rewritten curve, with
the AU, the source bundle curve id, the point counts before and after, and the first point before
and after.

| edit-list measure | value |
| --- | ---: |
| rows / distinct xml curve ids | 138 / 138 |
| distinct AUs | 69 |
| distinct TSR bundle curve ids | 69 |
| `<point>` count across the 138 curves, before → after | 4,198 → 4,968 |
| points per curve, before | 1 – 35 |
| points per curve, after | 36 (every curve) |
| `<point>` count in the whole recipe, before → after | 24,935 → 25,705 |
| `<curve id=` count, before → after | 5,353 → 5,353 |
| `<attribute ` count, before → after | 3,900 → 3,900 |
| `<curve idref=` count, before → after | 3,900 → 3,900 |
| recipe bytes, before → after | 1,724,462 → 1,748,778 |

Every other byte of the recipe is untouched: curve ids, attribute blocks, and idrefs are
identical to the original.

## 3. Before / after

| measure | before the fix | after the fix |
| --- | --- | --- |
| initial managed standing (`feature.Yield.managed.Total` at offset −1) | 0.594 × published | **170,471,939.805572 m³** vs published 170,471,939.806 — ratio **1.000000000** |
| base case | not reproduced | **feasible** |
| level rows met | — | **20 / 20** |
| achieved / minimum ratio | — | min **1.000005**, max **1.000302** |
| `curves` table | — | 25,705 rows, 5,353 ids, **0** `curve_id`s differ from the reference |

Seed and run, from the fix build:

| measure | value |
| --- | --- |
| `profile_total_m3` | 524,185,000 |
| `scheduled_total_m3` | 524,224,214.284 |
| `scheduled_blocks` | 109,043 |
| `periods` / `period_years` | 20 / 10 |
| `min_managed_standing_m3` | 136,465,478.86 |
| `final_managed_standing_m3` | 137,633,905.524 |
| `feasible` | true |

**The rebuilt `account_values.csv` is byte-identical to the reference run.**

| measure | value |
| --- | --- |
| rows | 39,372 (both) |
| max absolute difference | **0.0** |
| sha256, rebuilt | `2c42e61f65bd968b7acc09ede6587cccd0d26d304fd0c8326a2b4049a08ef38e` |
| sha256, reference | `2c42e61f65bd968b7acc09ede6587cccd0d26d304fd0c8326a2b4049a08ef38e` |

## 4. Land base

Measured on the rebuilt compiled dataset (`fragments.parquet` joined to `tracks.parquet`, managed
area by the `IFM(managed)` track token):

| measure | value |
| --- | ---: |
| AFLB | 3,098,163.75 ha |
| THLB | 1,660,052.09 ha |
| NTHLB | 1,438,111.67 ha |
| THLB / AFLB | 0.535818 |

THLB is a **strict subset** of AFLB.

## 5. Residual mismatches — all non-content

| table | difference | content? |
| --- | --- | --- |
| `curves` | **row order only** (the reference was patched, not built — see §6) | no |
| `accounts` | **row order only** (231 rows, same columns, set-equal and sorted-equal) | no |
| `treatments` | an **extra `relative` column** on the rebuilt side (138 × 8 vs 138 × 7); the 7 shared columns are identical — a ws4 version difference | no |
| `features`, `products`, `tracks`, `strata` | identical, including row order | — |

No content difference remains anywhere in the compiled dataset.

## 6. Provenance defect in the reference set

**The reference `compiled-tsr` curves table was patched post-hoc; it was not built from its
declared recipe.**

Evidence:

1. **Row order.** In the reference `curves.parquet`, the 138 replaced `curve_id`s occupy the
   **contiguous tail** of the distinct-id order — positions 5215–5352 of 5,353 — and that tail is
   exactly the **first-use order of `features` then `products`**. A build from XML cannot produce
   that order: in the rebuilt dataset the same ids sit at their natural build positions
   (e.g. id 5317 at position 5316, id 2940 at position 2939). The 138 curves were **appended**,
   not generated.
2. **The manifest still claims the recipe that cannot generate them.**
   `compiled-tsr/manifest.json` → `sources` declares
   `forestmodel.xml` sha256 `2692af0d9a8d1c81df753f5444ce259959de95fe0cc199779104dd18e9ea087f`.
   That recipe does not contain the treated curve bodies.
3. **No `forestmodel.xml` on disk contains the treated curve bodies.** All three were checked —
   the 138 total-family bodies differ from the fixed recipe in **every** one of them:

   | file | curves | points | the 138 treated bodies present? |
   | --- | ---: | ---: | --- |
   | `…/full-builds/tsa-29/output/patchworks_btc/forestmodel.xml` (the recipe) | 5,353 | 24,935 | no — 138/138 differ |
   | `…/tsa-instances-consistent/tsa-29/provenance/forestmodel.xml` | 5,359 | 24,364 | no — 138/138 differ |
   | `…/full-builds/tsa-29/output/patchworks/forestmodel.xml` | 5,359 | 24,364 | no — 138/138 differ |

**Consequence.** Reproducing the reference instance requires the 138-curve body-substitution rule
of §2, not the recipe the reference manifest declares. Any lane that rebuilds TSA 29 from the
declared recipe alone will land at 0.594 × the published initial managed standing.

## 7. Artifacts committed here

| file | bytes | what it is |
| --- | ---: | --- |
| `REPORT.md` | this file | the defect, the rule, the verification, the numbers, the provenance defect |
| `t2_edits.csv` | 15,977 | the 138 curve-body edits actually applied |
| `rule_verification.csv` | 11,791 | per-curve verification of the rule against the reference |
| `forestmodel.xml` | 1,748,778 | the fixed recipe (sha256 `1eea5cff…`) |
| `forestmodel_curve_fix.diff` | 301,291 | unified diff, original → fixed |

**Reproducing the fixed recipe without it.** Apply the diff to the original recipe:

```bash
cp /srv/shared-data/gep/ws4/fresh-tsa-portal/full-builds/tsa-29/output/patchworks_btc/forestmodel.xml ./forestmodel.xml
patch -p1 -i notes/reports/ws4-tsa29-curve-fix/forestmodel_curve_fix.diff
sha256sum forestmodel.xml   # 1eea5cff11f79af17cea2597106c530ad2156b5231c08b60f80521939a47eb5d
```

Verified: the patch applies cleanly and reproduces the fixed recipe byte-for-byte.

**Not committed** (regenerable run artifacts, kept under `/tmp/opencode/`): the compiled dataset,
the run directory, the seed schedule, and `account_values.csv`.

## 8. Input and output provenance

| artifact | sha256 |
| --- | --- |
| fixed recipe `forestmodel.xml` | `1eea5cff11f79af17cea2597106c530ad2156b5231c08b60f80521939a47eb5d` |
| original recipe `forestmodel.xml` (untouched) | `2692af0d9a8d1c81df753f5444ce259959de95fe0cc199779104dd18e9ea087f` |
| `fragments_faib_thlb.parquet` | `c298d13acd7a11b18ae5265c69bb281922a8bbf51f1a4bc127fcceeaf817e187` |
| rebuilt `account_values.csv` | `2c42e61f65bd968b7acc09ede6587cccd0d26d304fd0c8326a2b4049a08ef38e` |

The rebuilt compiled dataset's `manifest.json` declares the fixed recipe sha256 `1eea5cff…` and
the fragments sha256 `c298d13a…`, with `recipe: ForestModelXML`, `model: II`, `period_length: 1`.
