# WS4 tile rollup v1 — a diagnostic, not a supply figure

**This artifact is not a supply figure and is not a land-base number.** It is a diagnostic of what
the per-tile WS4 rollout machinery can produce on the 30 m SCANFI tiles.

## What it is

Five files, committed at `c39df37` ("P10: first per-tile WS4 rollup (3 tiles, band-gated)"):

| File | What it holds |
| --- | --- |
| `N12-NT-S31.json` | Per-tile record — `run_status: valid`, 2.261% max deviation against a 5.0% band |
| `I18-MB-S12.json` | Per-tile record — `run_status: valid`, 1.221% max deviation against a 5.0% band |
| `L11-SK-S22.json` | Per-tile record — `run_status: valid_off_band` at 88.743%, therefore **excluded** from the rollup |
| `rollup_period_account_totals.csv` | Per-period, per-account sums across the included tiles |
| `summary.json` | `tile_count: 2`, `tiles_requested: 3`, `tiles_valid: 2`, `run_status: partial` |

The arithmetic is correct and the run is band-gated. The driver applied the acceptance gates of
`planning/ws4-national-rollout-plan.md` §4 — `exact_match` true, zero non-finite target accounts,
and even-flow deviation within 5.0% — and the one tile that missed the band was excluded rather
than published. All three tiles carry `exact_match: true` and `target_account_non_finite: 0`.

## What it is not

- **Not a supply figure.** Every file records `supply_total_published: false`,
  `national_claim: false`, `policy_grade: false`, `evidence_label: model_estimate` and
  `sensitivity_only: true`.
- **Not a land-base number.** The tiles it aggregates carry an **inverted land base**: THLB = 0 ha
  under the FEMIC reading and 100% CC-harvestable under the tiles' own consumer, at the same time.
  See `planning/ws4-national-rollout-plan.md` §3.7.
- **Not a national total.** It is 2 tiles out of 3,345 — NT and MB — both in jurisdictions with no
  THLB layer of any kind.

## Why it cannot be read as a land base

No tile in the 3,345-tile corpus can carry a defensible THLB — **0 of 3,345**. There is no national
or multi-jurisdiction THLB layer on disk; 2,891 tiles (86.4%) are in jurisdictions with no THLB layer
of any kind; and the 454 BC tiles fail on four independent counts — a TSA-keyed preparation step
that fails closed, a required TSR benchmark a tile does not have, a VRI stand universe the tiles do
not carry, and a tenure scope the FAIB layer excludes.

The determination, the evidence, the per-province tile counts and the licence status are recorded
in **`planning/ws4-national-rollout-plan.md` §3.8 — "No SCANFI tile can carry a defensible THLB —
0 of 3,345"**. Its conclusion: a THLB-based national supply number from the SCANFI tiles is
**blocked**, and the working reference is the BC-only FEMIC/TSA lane.

## Provenance

Committed at `c39df37`, which replaced the artifacts from `b16d777` — those were produced by the
superseded driver (62-row targets, no `band_limit_pct`, `L11-SK-S22` recorded valid at a 94.26%
deviation). `b16d777` stays in history; the artifacts it carried are not the ones in this directory.

Run directories, seeds and targets paths referenced inside the per-tile records point at
`/tmp/opencode/ws4-rollup-v2/`, outside the repository. The five files in this directory are the
committed evidence.
