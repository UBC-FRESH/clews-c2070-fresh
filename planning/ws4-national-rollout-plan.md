# WS4 national rollout plan — the national estate on WS4's own optimizer

| Field | Value |
| --- | --- |
| Scope | Replace the P10 990 m schedule as the supply engine with per-tile `ws4 optimize` runs on the 30 m SCANFI tiles |
| Branch | `feature/p10-national-estate-supply-grade` |
| Status | **plan only — nothing in this note has been executed** |
| Reference projects | `/srv/shared-data/gep/ws4/fresh-tsa-portal`, `/srv/shared-data/gep/ws4/ws4-public-demo`, `/srv/shared-data/gep/ws4/fresh-woodlots`, `/srv/shared-data/gep/ws4/ws4-gpu` |
| ws4 under test | `/tmp/opencode/ws4-main-src` at `1066b8f` ("P84.6 make the resident-state solver the ws4 optimize default (#1444)"), installed editable in `/tmp/opencode/venv-ws4-main`, no GPU extra |
| Evidence label of the tiled input | `model_estimate` / `sensitivity_only` (`data/derived/ws4/tiled-30m/national_tiled_manifest.json` → `labels`) |

## 0. What this note is, and the correction it carries

This note records (a) the reference recipe exactly as the real projects run it, with source
paths and verbatim quotes, and (b) a numbered plan for moving the national estate onto that
engine.

**Correction carried by this revision.** An earlier brief described the reference workflow as a
"two-stage prime: level-only targets first, then add the flow target with `--initial-schedule`
from stage 1". **That is wrong and has been removed.** The real projects do not stage the
*targets*; they construct a seed *offline* and chain passes from each other's best schedule.
§2 records what the real workflow is, with the artifacts that prove it.

Nothing in this note is invented. Where a reference project is silent, §9 says so.

---

## 1. The reference recipe, verbatim

### 1.1 The per-unit `ws4 optimize` command and its defaults

`/srv/shared-data/gep/ws4/fresh-tsa-portal/scripts/rollout_ndy_stock.py`, lines 219–239:

```python
    cmd = [
        "ws4",
        "optimize",
        "--dataset",
        str(dataset),
        "--targets",
        str(target_path),
        "--years",
        str(periods * PERIOD),
        "--iterations",
        str(iterations),
        "--state-max-seconds",
        str(state_max_seconds),
        "--out",
        str(out),
    ]
    if seed is not None:
        cmd += ["--initial-schedule", str(seed)]
    if candidate.is_file():
        cmd += ["--candidate-index", str(candidate)]
    result = subprocess.run(cmd, capture_output=True, text=True)
```

Same file, lines 276–281 (the CLI defaults the rollout runs with):

```python
    parser.add_argument("--codes", nargs="*", default=None)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--skip", nargs="*", default=["23", "29"])
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--iterations", type=int, default=1_000_000)
    parser.add_argument("--state-max-seconds", type=float, default=600.0)
```

Note what this command does **not** pass: no `--engine` (so the installed default
`state-sa` applies), no `--constraint-strategy`, no `--lns-*`, no `--warm-cache`, no
`--flow-repair-trials`, no `--seed`. The NDY rollout lane and the max-evenflow lane (§2) are
**different lanes**; see §6.10.

### 1.2 The 37-instance NDY result table

`/srv/shared-data/gep/ws4/fresh-tsa-portal/docs/NDY_STOCK_ROLLOUT.md`, lines 34–74:

> Instances rolled out: **37** · runs completed: **37** · closing window non-declining: **36** · not evaluable (no yield curve on some tracks): **0**
>
> | TSA | Horizon (yr) | NDY window | Iterations | Objective | NDY met | Final / initial stock | Closing level (m³/yr) |
> |---|---:|---|---:|---:|---|---:|---:|
> | 01 Arrow | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 0.7909 | 680,339 |
> | 02 Boundary | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 1.2913 | 814,056 |
> | 03 Bulkley | 200 | p16–20 | 1,000,000 | 0.8024 | 5/5 | 0.888 | 881,340 |
> | 04 Cassiar | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 0.938 | 177,363 |
> | 05 Cranbrook | 200 | p16–20 | 553,297 | 0.1145 | 5/5 | 0.9975 | 818,753 |
> | 07 Golden | 200 | p16–20 | 1,000,000 | 0.5991 | 5/5 | 1.1949 | 471,298 |
> | 08 Fort Nelson | 200 | p16–20 | 471,963 | 13.3495 | 2/5 | 0.539 | 2,804,439 |
> | 09 Invermere | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 1.4401 | 447,286 |
> | 10 Kalum | 200 | p16–20 | 1,000,000 | 0.6044 | 5/5 | 0.7928 | 388,864 |
> | 11 Kamloops | 200 | p16–20 | 424,004 | 0.9929 | 5/5 | 1.0968 | 2,040,668 |
> | 12 Kispiox | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 0.7029 | 731,987 |
> | 13 Kootenay Lake | 200 | p16–20 | 780,515 | 0.3358 | 5/5 | 1.1263 | 544,049 |
> | 14 Lakes | 200 | p16–20 | 253,432 | 1.0082 | 5/5 | 0.8928 | 777,008 |
> | 15 Lillooet | 100 | p6–10 | 768,987 | 4.8629 | 5/5 | 0.6373 | 243,204 |
> | 16 Mackenzie | 200 | p16–20 | 365,407 | 0.5469 | 5/5 | 0.7183 | 2,816,497 |
> | 17 Robson Valley | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 1.027 | 355,716 |
> | 18 Merritt | 200 | p16–20 | 753,610 | 1.0181 | 5/5 | 0.8992 | 1,347,015 |
> | 20 Morice | 200 | p16–20 | 539,645 | 1.2770 | 5/5 | 0.863 | 1,805,319 |
> | 22 Okanagan | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 1.2825 | 2,470,183 |
> | 23 100 Mile House | 200 | p16–20 | 670,972 | 0.5396 | 5/5 | 1.0905 | 1,483,148 |
> | 24 Prince George | 200 | p16–20 | 160,104 | 2.4660 | 5/5 | 0.9886 | 7,767,155 |
> | 25 Haida Gwaii | 200 | p16–20 | 208,975 | 1.0548 | 5/5 | 0.7491 | 447,551 |
> | 26 Quesnel | 200 | p16–20 | 620,322 | 0.3783 | 5/5 | 1.4507 | 2,139,855 |
> | 27 Revelstoke | 200 | p16–20 | 1,000,000 | 0.1875 | 5/5 | 1.5095 | 235,811 |
> | 29 Williams Lake | 200 | p16–20 | 268,152 | 1.0076 | 5/5 | 1.0977 | 2,662,947 |
> | 30 Fraser | 200 | p16–20 | 1,000,000 | 0.1732 | 5/5 | 0.6798 | 1,216,345 |
> | 31 Soo | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 1.7011 | 615,749 |
> | 38 Arrowsmith | 200 | p16–20 | 662,597 | 1.5089 | 5/5 | 0.7877 | 359,166 |
> | 39 Sunshine Coast | 200 | p16–20 | 1,000,000 | 0.5097 | 5/5 | 0.851 | 1,345,203 |
> | 40 Fort St. John | 200 | p16–20 | 285,386 | 1.1548 | 5/5 | 0.4795 | 1,709,092 |
> | 41 Dawson Creek | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 0.9043 | 1,233,590 |
> | 43 Nass | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 0.6244 | 407,994 |
> | 44 Pacific | 200 | p16–20 | 1,000,000 | 0.9716 | 5/5 | 1.0284 | 602,557 |
> | 45 Cascadia | 200 | p16–20 | 1,000,000 | 0.0000 | 5/5 | 1.5267 | 298,283 |
> | 46 GBR North | 100 | p6–10 | 654,758 | 0.0000 | 5/5 | 0.8455 | 855,216 |
> | 47 GBR South | 100 | p6–10 | 1,000,000 | 0.0000 | 5/5 | 1.0484 | 859,318 |
> | 48 North Island | 200 | p16–20 | 682,863 | 0.0000 | 5/5 | 1.09 | 1,178,009 |

Same file, lines 77–82 (the NDY formulation is reported, not gated):

> ## Closing windows that are not fully non-declining
>
> The ending-inventory constraint is a formulation, not a gate: these results are
> reported as they stand.
>
> - **08 Fort Nelson** - `2/5` NDY rows met, objective 13.3495, final/initial stock 0.539. Note: `runtime/industrial/tsa08_setup/ndy_stock_note.md`.

### 1.3 The base-case formulation and the empty-start independence audit

`/srv/shared-data/gep/ws4/fresh-tsa-portal/docs/BASE_CASES.md`, lines 8–14:

> 200-year horizon, 20 ten-year accounting periods.
>
> Level targets are minimum-only aspirations. Flat profiles and stable profile
> segments add a dominant ±5% even-flow band. The stock column is a separate 90% diagnostic, not a
> base-case constraint. All runs are `base_case_state_seeded`: single-core state-watch refinements
> started from the constructed oldest-first seed, not empty-start optimizations.
> `objective` is the verified weighted penalty and `exact` means it replays exactly.

Same file, lines 54–65:

> ## Empty-start independence audit
>
> The seeded run is the portal default. This sample measures how much the
> result depends on the constructed seed by rerunning from an empty schedule.
> TSA 10 uses the level-only target set for this audit because its even-flow bands
> need a nonzero reference balance; the seeded base case uses the full target set.
>
> | TSA | Seeded objective | Empty-start objective | Empty-start iterations | Exact | Empty-start targets |
> |---|---:|---:|---:|---|---|
> | 7 | 0.000 | 2.805 | 699,757 | True | base_case |
> | 10 | 0.000 | 0.000 | 1,000,000 | True | base_case_levels_only |
> | 31 | 0.000 | 0.000 | 610,283 | True | base_case |

### 1.4 The exact target construction

`/srv/shared-data/gep/ws4/fresh-tsa-portal/scripts/build_base_case_targets.py`, lines 48–143:

```python
def build_targets(
    code: str, profile: dict, ndy_window: int, keep_floor: bool
) -> list[dict]:
    annual = profile["annual_m3"]
    periods = len(annual) // PERIOD
    targets: list[dict] = []
    for period in range(periods):
        total = sum(annual[period * PERIOD : (period + 1) * PERIOD])
        targets.append(
            {
                "account": ACCOUNT,
                "period": period + 1,
                "year": (period + 1) * PERIOD,
                "period_width": PERIOD,
                "flow": "",
                "minimum": round(total, 3),
                "maximum": None,
                "min_weight": 1.0,
                "max_weight": 1.0,
                "normalization": "auto",
                "priority": 1,
                "shape": "linear",
                "active": True,
                "notes": "Published base-case level aspiration; over-performance is free.",
            }
        )
    unique = len({round(v, 3) for v in annual})
    if unique == 1:
        targets.append(
            {
                "account": ACCOUNT,
                "period": 1,
                "year": PERIOD,
                "period_width": PERIOD,
                "flow": "even",
                "flow_start_period": 1,
                "flow_end_period": periods,
                "flow_reference_period": 1,
                "minimum": -5.0,
                "maximum": 5.0,
                "min_weight": 10000.0,
                "max_weight": 10000.0,
                "normalization": "none",
                "priority": 1,
                "shape": "non_linear",
                "active": True,
                "notes": "Flat published base case: dominant +/-5% even-flow band.",
            }
        )
    start = max(1, periods - ndy_window + 1)
    targets.append(
        {
            "account": STOCK,
            "period": 1,
            "year": PERIOD,
            "period_width": PERIOD,
            "flow": "ndy",
            "flow_start_period": start,
            "flow_end_period": periods,
            "minimum": 0.0,
            "maximum": None,
            "min_weight": 10.0,
            "max_weight": 1.0,
            "normalization": "auto",
            "priority": 1,
            "shape": "linear",
            "active": True,
            "notes": (
                f"Ending-inventory NDY: managed growing stock must not decline over "
                f"periods {start}-{periods} (final {periods - start + 1} periods). "
                "Mitigates deterministic end-of-horizon drawdown."
            ),
        }
    )
    if keep_floor:
        stock = initial_stock(code)
        if stock is not None:
            targets.append(
                {
                    "account": STOCK,
                    "period": periods,
                    "year": periods * PERIOD,
                    "period_width": PERIOD,
                    "flow": "",
                    "minimum": round(stock * 0.90, 3),
                    "maximum": None,
                    "min_weight": 10.0,
                    "max_weight": 1.0,
                    "normalization": "auto",
                    "priority": 1,
                    "shape": "linear",
                    "active": True,
                    "notes": "Legacy final managed growing stock floor: 90% of initial stock.",
                }
            )
    return targets
```

The module constants this function reads (same file, lines 31–33) are
`ACCOUNT = "product.HarvestedVolume.managed.Total.CC"`, `STOCK = "feature.Yield.managed.Total"`,
`PERIOD = 10`, and `--ndy-window` defaults to `5` (line 150).

**Our tiles do not carry those account names.** See §3.3.

### 1.5 The canonical two-target idiom, and the priming requirement

`/srv/shared-data/gep/ws4/ws4-public-demo/docs/reference/optimizer.rst`, lines 125–148:

```yaml
   targets:
     # pull the level up; a minimum only, so it never pins the level
     - account: product.Yield.managed.Conif
       period: 1
       minimum: 2000000
       period_width: 10
     # hold the profile flat: +-1% of the final period, and far from free outside that
     - account: product.Yield.managed.Conif
       period: 1
       flow: even
       period_width: 10
       minimum: -1
       maximum: 1
       min_weight: 10000
       max_weight: 10000
       shape: non_linear
```

> That pairing is the useful idiom: the band constrains only the *shape*, while the level target pulls the
> profile up. The level target can be deliberately higher than any achievable level; it then acts as a
> persistent pull-up aspiration rather than a promise. With a dominant flow target, the pair converges on
> the **maximum even-flow harvest** the forest can sustain, without the level ever being specified — so
> the same two targets work across scenarios.

Same file, lines 156–160:

> Because both flow kinds divide by a balance, the term is **infinite while that balance is zero** — for
> ``even`` the reference period, for ``ndy`` every period a comparison starts from. That is definitional,
> which is why a flow account is switched on only *after* the reference period is primed: run first with
> a linear volume minimum above the sustainable level so that every period carries wood, then add the
> flow target. `run_watch` takes an ``initial`` schedule for exactly that: continue from the primed run.

### 1.6 The worked two-stage prime (documentation, not the production recipe)

`/srv/shared-data/gep/ws4/ws4-public-demo/docs/howto/even-flow.rst`, lines 94–163:

> **1. Prime the balance.** A flow term divides by a balance: for ``even`` the reference period, for
> ``ndy`` the period before. While that balance is zero the term is **infinite**, which is
> definitional, not a bug. Run first with only a linear level target, so every period carries wood:
>
> ```yaml
>    # tmp/howto/level.yaml — the level target, and nothing else
>    targets:
>      - account: product.Harvested.CC
>        period: 1
>        minimum: 30000          # one target per period; here, the first
>        period_width: 10
>      # ... and the same for periods 2, 3, ... to cover the horizon
> ```
>
> ```bash
>    ws4 optimize --dataset tmp/howto/compiled --targets tmp/howto/level.yaml \
>                 --years 100 --time-limit 00:01:00 \
>                 --seed 1 --out tmp/howto/primed
> ```
>
> On a 400-block generated estate, 20,000 iterations of the level target alone leave a **ragged** profile —
> the first and last periods well above the minimum, the middle ones just above it:
>
> ```text
>    period  1      2      3      4      5      6      7      8      9     10
>    m3   67,349 34,268 31,722 40,424 32,711 36,809 30,237 30,835 30,281 59,521
> ```
>
> **2. Add the band.** Now add a flow target on the same account: zero, plus or minus one percent,
> with a weight high enough that the shape is worth more than the level.
>
> ```yaml
>    # tmp/howto/level-and-flow.yaml — the level target, plus the shape
>    targets:
>      - account: product.Harvested.CC
>        period: 1
>        minimum: 30000
>        period_width: 10
>      - account: product.Harvested.CC
>        period: 1
>        flow: even              # or: flow: ndy
>        period_width: 10
>        minimum: -1             # one percent below the reference period is free
>        maximum: 1              # one percent above it is free
>        min_weight: 10000
>        max_weight: 10000
>        shape: non_linear
> ```
>
> ```bash
>    ws4 optimize --dataset tmp/howto/compiled --targets tmp/howto/level-and-flow.yaml \
>                 --years 100 --time-limit 00:01:00 \
>                 --seed 1 --out tmp/howto/even
> ```
>
> Continuing from the primed schedule for a further 20,000 iterations flattens it, and the flow
> penalty falls to zero:
>
> ```text
>    period  1      2      3      4      5      6      7      8      9     10
>    m3   35,348 34,821 35,320 35,410 35,478 35,272 35,448 34,965 35,115 35,139
>    flow penalty  0.0
> ```
>
> Note what the band did and did not promise: the spread is 34,821 to 35,478, which is **within one
> percent of the reference period** (the last one, 35,139) — not within one percent of the mean. That
> is why the penalty is zero.

**This how-to is the source of the "two-stage prime" wording and it is a tutorial on a 400-block
generated estate. The production recipe does not do this (§2).**

### 1.7 c5 base: two stages, and the priority-1 rule

`/srv/shared-data/gep/ws4/ws4-public-demo/examples/c5_base/README.md`, lines 10–38:

> ## Two stages
>
> Stage 1 (`targets_stage1.yaml`) pulls harvest without an even-flow term:
>
> - conifer level target: **2,000,000 per period**, weight 1, linear
> - deciduous level target: **200,000 per period**, weight 1, linear
>
> Those level targets are deliberately above the maximum achievable harvest. They are a
> pull, not a claim about a feasible even-flow ceiling.
>
> Stage 2 (`targets_stage2.yaml`) keeps the same level pull and adds:
>
> - even-flow: **±5%**, referenced to period 1, window periods 1–20
> - weight **10,000**, non-linear
> - final growing-stock target: **23,900,770.58** at period 20
>
> The stage-2 seed is `seed_stage1.csv`, the schedule produced by stage 1. Priming the
> reference period is required: an even-flow target referenced to period 1 is meaningless
> when period 1 carries no wood.
>
> ## Priority
>
> Every target row must use `priority: 1`.
>
> WS4 treats priority as a tier, not as a weight. Priority 1 is the highest tier; when
> mixed tiers exist, lower tiers are separated by a factor of `1e9`. Putting the flow
> targets at `priority: 2` makes the level targets dominate the objective by about eight
> orders of magnitude, so the flow penalty is effectively ignored even at weight 10,000.

### 1.8 The `--seed-greedy` lesson

`/srv/shared-data/gep/ws4/fresh-woodlots/docs/reports/p1-k2e.md`, lines 63–68:

> ## Lessons
>
> 1. **Use `--seed-greedy` for every CFA.** The unseeded 2-minute search missed
>    every period; the greedy seed met all ten.
> 2. **THLB changes the answer.** The pre-THLB K2E search hit ~1.9x AAC. With the
>    Proxy THLB and a 1.2x band, the same AAC is met cleanly.

This is a different project and a different scale (a 16.7k ha CFA), and it is the one place the
reference set recommends `--seed-greedy`. The TSA-23 evidence in §2.4 points the other way: the
seed that worked was an **offline deterministic schedule built on the same dataset**, not the
engine's own greedy seed. Both are recorded; neither is resolved here.

### 1.9 The state engine's measured performance and its stated limits

`/srv/shared-data/gep/ws4/ws4-gpu/notes/reports/p84-state-watch.md` (P84, 2026-10-31, issue #613).

Measured (lines 32–42):

> | Budget | Path | Wall | Search | Objective |
> |---:|---|---:|---:|---:|
> | 1,000 | baseline | 6.95 s | 3.83 s | 44.93M |
> | 1,000 | resident state | **5.04 s** | **1.74 s** | **32.31M** |
> | 20,000 | resident state | 18.29 s | 14.83 s | 14.14M |
> | 100,000 | baseline | 120.88 s | 115.90 s | **10.29M** |
> | 100,000 | resident state | **71.46 s** | **67.60 s** | 10.46M |
>
> At 100k the resident path is about 41% faster in wall time and about 1.6% higher in
> objective. At 1k it is both faster and better. The 20k row is a state-only convergence
> checkpoint.

Exactness (lines 23–25):

> The final objective is exact in every recorded run. For example, the 1k run reports
> `32,314,646.077074174` from the resident pages and `32,314,646.077071644` from the fresh
> checkpoint evaluation.

Stated limits (lines 70–79):

> ## Limits
>
> - c5 only. No TSA24/29 acceptance run in this phase.
> - The 100k objective is still slightly above the baseline; the win is wall-clock and the
>   1k/accepted-state exactness.
> - The seed-state cache is an optimization, not a new source of truth. A cache built from a
>   different seed is a caller error; the current loader validates shape and identity but not
>   schedule equivalence.
> - The live TUI path and the `--plain` benchmark share the same state projection, but only
>   the plain path is recorded here.

### 1.10 The reference TSA 29 curves table was patched post-hoc, not built

**The reference `compiled-tsr` curves table was patched after the fact; it is not the output of
its declared recipe.** Any lane that rebuilds TSA 29 from the recipe alone does not reproduce the
reference instance.

Evidence, all measured against
`/srv/shared-data/gep/ws4/tsa-instances-consistent/tsa-29/ws4/build/compiled-tsr/`:

- **Row order.** The 138 replaced `curve_id`s occupy the **contiguous tail** of the distinct-id
  order — positions 5215–5352 of 5,353 — and that tail is exactly the **first-use order of
  `features` then `products`**. No XML build produces that order: in a faithful rebuild the same
  ids sit at their natural build positions. The 138 curves were appended, not generated.
- **The manifest still claims the recipe that cannot generate them.** `manifest.json` → `sources`
  declares `forestmodel.xml` sha256 `2692af0d9a8d1c81df753f5444ce259959de95fe0cc199779104dd18e9ea087f`.
  That recipe does not contain the treated curve bodies.
- **No `forestmodel.xml` on disk contains the treated curve bodies.** All three were checked, and
  in every one of them all 138 total-family bodies differ from the reference:

  | file | curves | points |
  | --- | ---: | ---: |
  | `fresh-tsa-portal/full-builds/tsa-29/output/patchworks_btc/forestmodel.xml` (the declared recipe) | 5,353 | 24,935 |
  | `tsa-instances-consistent/tsa-29/provenance/forestmodel.xml` | 5,359 | 24,364 |
  | `fresh-tsa-portal/full-builds/tsa-29/output/patchworks/forestmodel.xml` | 5,359 | 24,364 |

**Reproducing the reference requires the 138-curve body-substitution rule**, not the declared
recipe: for every `managed_total_<BEC>_<SI>_<292xxxx>` and `unmanaged_total_<BEC>_<SI>_<290xxxx>`
curve (69 AUs × 2), substitute the body of `au_table.treated_curve_id` for that AU from
`…/tsa-29/provenance/model_input_bundle_tsr/`. It is a **body** defect, not a wiring defect — the
reference's `features.curve_id` and `products.curve_id` are already byte-identical to a faithful
build of the recipe, so no `curve idref` edit reproduces it. With the rule applied, the rebuilt
instance matches the reference: initial managed standing 170,471,939.805572 m³ against the
published 170,471,939.806 (ratio 1.000000000; 0.594 without the fix), base case feasible at 20/20
periods, `curves` 25,705 rows over 5,353 ids with **0** `curve_id`s differing, and a rebuilt
`account_values.csv` **byte-identical** to the reference run (39,372 rows, max difference 0.0).
The residual differences are non-content: `curves` and `accounts` row order, and an extra
`relative` column on `treatments` (a ws4 version difference).

Full report, the 138-edit list, the rule verification and the reproducible diff:
`notes/reports/ws4-tsa29-curve-fix/REPORT.md`.

---

## 2. What the real workflow actually is (the corrected recipe)

Verified from
`/srv/shared-data/gep/ws4/fresh-tsa-portal/runtime/industrial/tsa-23/ws4_max_evenflow_*/probe-config.json`
and the `max_flow.md` beside each.

### 2.1 The seed is built offline and deterministically, on the same dataset that will be optimized

Two constructors exist. **`fresh-tsa-portal/scripts/build_profile_schedule.py`** — profile-paced;
lines 1–11 and 22–24:

```python
"""Build a target-paced seed schedule from a base-case harvest profile.

The seed follows the dataset's own treatment transitions: a stand harvested
under CC regrows on its ``new_track`` curve (the planted/future-managed curve),
not on its original natural curve. It also fits each period to the target band
instead of picking the largest eligible block first, which could overshoot the
period target by several times.

Default accounting period is ten years; the horizon comes from the profile.
"""
```

```python
MIN_AGE = 60
MAX_AGE = 1000
PERIOD_YEARS = 10
```

`--max-overshoot` defaults to `0.05` (line 200) and is applied as a band cap
(`cap = target * (1.0 + max_overshoot)`, line 123). The transition is read from the dataset's own
treatments table (lines 77–85), so a harvested stand regrows on its `new_track` curve.

**`fresh-tsa-portal/scripts/build_greedy_schedule.py`** — bisection on a flat level; lines 1–19:

```python
"""Build a volume-paced (oldest-first) 100-year schedule from a WS4 dataset.

WS4's metaheuristic optimiser is effective on small instances but its greedy
seed becomes very expensive at TSA scale (hundreds of thousands of blocks). This
script builds a deterministic even-flow schedule directly from the compiled
dataset:

1. resolve the managed tracks and their yield curves;
2. simulate the inventory in ten-year periods;
3. in each period, harvest the oldest eligible blocks until the period target
   is reached;
4. regrow harvested blocks and continue.

It can either use an explicit target or binary-search the highest flat harvest
level that can be sustained in every decade. The resulting CSV is a valid WS4
schedule and can also seed ``ws4 optimize`` when a shorter local search is
wanted.
"""
```

`MIN_AGE = 60` (line 32); `--inventory-floor` defaults to `0.7` (lines 143–148); the bisection is
24 steps (line 169: `for _ in range(24):`). Feasibility is (lines 123–133):

```python
def _feasible(
    achieved: list[float],
    standing_after: list[float],
    target_m3: float,
    initial_standing: float,
    inventory_floor: float,
) -> bool:
    if not all(value >= target_m3 * 0.99 for value in achieved):
        return False
    floor = inventory_floor * initial_standing
    return all(value >= floor for value in standing_after)
```

### 2.2 Level floors and the even-flow band go in the **same** targets file from pass 1

There is no level-only first pass in the production recipe. The probe targets file is one file
carrying both; the runs below were produced with level + band together.

### 2.3 The multi-pass structure is **seed-chaining**, not target-staging

Each pass seeds the next from the previous pass's `best-schedule.csv`, then the horizon is
extended. Read directly off the `probe-config.json` files under
`runtime/industrial/tsa-23/`:

| run directory | `initial_schedule_path` | `years` | `iterations` |
| --- | --- | ---: | ---: |
| `ws4_max_evenflow_tsr_maxseed` | `/tmp/tsa23_tsr_greedy_max/schedule.csv` (offline seed) | 100 | 200 |
| `ws4_max_evenflow_tsr_refine` | `…/ws4_max_evenflow_tsr_maxseed/best-schedule.csv` | 100 | 300 |
| `ws4_max_evenflow_tsr_stockguard` | `…/ws4_max_evenflow_tsr_refine/best-schedule.csv` | 100 | 300 |
| `ws4_max_evenflow_tsr_200y_stock` | `/tmp/tsa23_flat1400/schedule.csv` (offline seed) | 200 | 300 |
| `ws4_max_evenflow_200y_stock_correct` | `…/ws4_max_evenflow_tsr_200y_stock/best-schedule.csv` | 200 | 250 |

Every one of these configs carries `"seed": 1`, `"threads": 1`, `"starts": 1`, `"islands": 0`,
`"time_limit": "01:00:00"`, `"patience": 0`, `"reversion": 0`, `"cooling_mode": "geometric"`,
`"constraint_strategy": "reject"`, `"lns_weight": 0.2`, `"lns_destroy": 0.1`,
`"lns_max_destroy": 64`, `"warm_cache": false`, `"flow_repair_trials": 0`,
`"flow_repair_chains": 4`, `"metaheuristic": "sa"`.

### 2.4 The controlled experiment: the seed is the lever

All four rows are 200 iterations on the same 213,750-block TSA 23 `compiled-tsr` dataset
(`runtime/industrial/tsa-23/ws4_max_evenflow_tsr_seeded/probes/probe-004/run/run_manifest.json`
→ `"blocks": 213750`). "Flow OK" is the `Flow` column of each `max_flow.md`; "worst change" and
"objective" are that file's columns.

| seed | flow OK | worst change | objective | source `max_flow.md` |
|---|---|---:|---:|---|
| `""` (empty start) | False | 109.799% | 7.8719e6 | `ws4_max_evenflow/` |
| `tsa-23/ws4/schedules/optimized.csv` (WRONG dataset) | False | 216.21% | 825.215 | `ws4_max_evenflow_seeded/` |
| same, ±5% band | False | 216.386% | 782.061 | `ws4_max_evenflow_seeded5/` |
| `/tmp/tsa23_tsr_greedy/schedule.csv` (SAME dataset) | **True** | **-0.039362%** | **0** | `ws4_max_evenflow_tsr_seeded/` |

Two further facts from the same artifacts:

- The empty-start failure also had `lns_max_destroy: 0`; every successful family had `64`
  (`ws4_max_evenflow/probe-config.json` vs the seeded families).
- Successful families used `--constraint-strategy reject`; the converging and non-converging
  pilots are distinguished by the seed, not by the constraint strategy — **every**
  `probe-config.json` read for this note, including the failing empty-start one, carries
  `"constraint_strategy": "reject"`.

### 2.5 The audit gate comes **before** the optimizer

`/srv/shared-data/gep/ws4/fresh-tsa-portal/docs/TSA_MODEL_AUDIT_GATE.md`, lines 3–4:

> Run in this order. Do not schedule, validate, or call anything infeasible until each
> step passes. Each step needs a number and a source in the audit table.

Same file, lines 40–41:

> - Pass gate: area-weighted BTC/TSR volume ratio >= 0.90 at age 100, and height
>   matches. If it is below that, stop and fix the curves before any harvest run.

Same file, lines 132–133:

> is not the cause. Do not tune the optimizer or call the TSA infeasible until the
> BTC curves and AU assignment are fixed.

**This gate is FEMIC/BatchTIPSY-specific** (steps 1–3 are THLB, TSR analysis units, and
BTC-vs-TSR curve comparison). Our tiles are SCANFI/RSYC-derived and have no TSR, no AU table and
no BTC lane, so steps 1–3 have **no direct analogue**. The analogue we do need, and must write
before any optimizer tuning: **an independent check that our RSYC curves are what we think they
are** — that the compiled `curves.parquet` in a tile reproduces the RSYC tile curve for that
tile's species group at the ages the harvest and stock accounts read, and that the
`product.HarvestedVolume.*.CC` curve and the `feature.Yield.*` curve are the curves the tile
manifest says they are. This note does not design that check; it records that it is a gate.

---

## 3. The plan

> **Steps 1–7 are a diagnostic of what the tiles can produce, not a supply figure.** No tile in this
> corpus can carry a defensible THLB — 0 of 3,345 (§3.8) — and every tile carries an inverted land
> base, THLB = 0 ha and 100% CC-harvestable at the same time (§3.7). Nothing these steps produce may
> be read as a land-base number or as harvestable-area supply.

### Step 1 — Candidate-set verification (a gate)

For each tile, build the candidate chains and record, per block, whether at least one chain
exists. **If any block returns zero candidates, stop.** This is a gate, not a warning.

Why it is a gate: `ws4/opt/engine.py` `Optimizer.candidates()` (installed `1066b8f`) selects the
**largest treatment-bearing fragment** per block and builds chains from that fragment's track and
age; a block whose fragments sit on tracks that offer no treatment gets an empty candidate list.
A seed chain the index cannot move is dropped by `_filter_seed` (`ws4/cli.py`), which is a silent
loss of scheduled blocks. The reference rollout refuses to publish a run whose target accounts
carry non-finite values for the same class of reason.

Measured on the smoke fixture `L11-SK-S22` (300 blocks): 300/300 blocks have candidates; 176
have a CC chain starting at year 0; every block has a CC chain somewhere in the 200-year horizon
(earliest-CC-year histogram: 0→176, 5→9, 10→2, 15→3, 16→1, 17→1, 18→101, 19→6, 20→1).

**The first real test is `I18-MB-S12`, not the 300-block fixture.** `I18-MB-S12` is the median
tile by block count (520,116 blocks, 1,499,094 fragments, 134,918.46 ha, 391,999 eligible blocks).
The smoke fixture is not representative for age — see §10.5 — so a pass on `L11-SK-S22` says
nothing about the median tile. Candidate-generation behaviour does transfer across tiles, because
the track and treatment topology is structurally identical (§10.5); age-driven seeding does not.

### Step 2 — Unit definition

The unit is **one tile**: a per-tile compiled WS4 dataset under
`data/derived/ws4/tiled-30m/<tile-slug>/dataset`. Solve per tile, then roll up arithmetically.

> **These tiles carry an inverted land base and are not a valid basis for a THLB-based supply
> number. The working reference is the FEMIC lane. See §3.7 before reading any tile result as
> harvestable-area supply.**

Verified from `data/derived/ws4/tiled-30m/national_tiled_manifest.json`:

- `completed_tiles` = **3,345** (the directory holds 3,345 tile directories plus three files:
  `README.md`, `national_tiled_manifest.json`, `thin_propagation.json`).
- blocks per tile: **median 520,116**, min 1, max 1,343,313, sum 1,678,150,739.
- `forest_fragments` per tile: median 1,485,687, sum 4,560,930,641.
- the datasets were built by
  `.venv/bin/python -m workflows.ws4_instances.build_scanfi_tiled_30m --all --include-zero-harvest --workers 32 --years 20 --sample-fraction 0.1`
  (`full_run.command`), with `3,562` candidates, `203` zero-harvest tiles and `14` no-forest
  slivers explicitly skipped.
- provenance labels: `evidence_label: model_estimate`, `national_claim: false`,
  `policy_grade: false`, `sensitivity_only: true`, `observed: false`,
  `official_osecan_changed: false`, `chain_v51_unchanged: true`.

**The reference projects contain no per-tile solving and no single national solve.** Their unit
is one TSA (37 instances) plus arithmetic rollup in the portal. Our per-tile unit is a
departure, not a copy; see §7 and §8.

### Step 3 — Target construction per tile

Follow `build_base_case_targets.py` (§1.4) exactly, with the tile's own account names (§3.3):

1. **Per-period minimum-only level rows** on the verified harvest account:
   `normalization: auto`, `min_weight: 1.0`, `max_weight: 1.0`, `priority: 1`,
   `shape: linear`, `maximum: null`, `period_width: 10`, one row per period 1..20.
2. **A ±5% even-flow band, in the same file**, added only when the profile is flat:
   `flow: even`, `flow_start_period: 1`, `flow_end_period: <periods>`,
   `flow_reference_period: 1`, `minimum: -5.0`, `maximum: 5.0`,
   `min_weight: 10000.0`, `max_weight: 10000.0`, `normalization: none`,
   `shape: non_linear`, `priority: 1`.
3. **An NDY row on growing stock over the final 5 periods**:
   `flow: ndy`, `flow_start_period: 16`, `flow_end_period: 20`, `minimum: 0.0`,
   `min_weight: 10.0`, `max_weight: 1.0`, `normalization: auto`, `priority: 1`,
   `shape: linear`.

The level pull is deliberately **above** what the tile can achieve; the c5 README states the rule:
"Those level targets are deliberately above the maximum achievable harvest. They are a pull, not a
claim about a feasible even-flow ceiling." §3.4 records the derivation used for the smoke tile.

### Step 4 — Offline deterministic seed on the same dataset

Build the seed **before** any `ws4 optimize` call, with a constructor that reads the same
compiled dataset that will be optimized:

- profile-paced (`build_profile_schedule.py` semantics: follow the dataset's own
  `new_track` transitions, fit each period to the band, `--max-overshoot 0.05`), or
- bisection on a flat level (`build_greedy_schedule.py` semantics: `--inventory-floor 0.7`,
  24 steps, feasibility = every period ≥ target × 0.99 **and** standing ≥ 0.7 × initial).

**Minimum age is 40, not the reference default of 60.** Both reference constructors default to
`MIN_AGE = 60`, which does not transfer to these tiles: on `L11-SK-S22` only 45 of 300 blocks and
5.31 ha (2.5% of area) qualify at min age 60. Min age 40 is the only workable setting and it
matches the tile's own `schedules/cc_10pct.csv` (176 rows, exactly the 176 blocks with
`offset >= 40`). The measured eligibility ladder is in §10.4.

The seed must be built **on the same dataset**: the wrong-dataset seed failed the band in §2.4
while the same-dataset seed met it at objective 0. A seed whose blocks the candidate index cannot
move is dropped by `_filter_seed`, so the seed's block set must be the dataset's block set.

### Step 5 — Solve, chaining passes from each other's best schedule

Pass 1 runs the **full** targets file (level floors + band + NDY) at `--iterations 200` from the
offline seed. Pass 2 seeds from pass 1's `best-schedule.csv` at `--iterations 300`; pass 3 does the
same at `--iterations 300`; a final correction pass runs at `--iterations 250`. The horizon is
extended 100 y → 200 y by seeding the 200-year pass from the 100-year pass's best schedule.

There is **no level-only first pass** in this plan. The level-only variant exists in the reference
only as an audit artifact (`BASE_CASES.md` line 64: `base_case_levels_only`, used for TSA 10
"because its even-flow bands need a nonzero reference balance").

Reuse one `--candidate-index` across the passes of a tile: the index is fingerprinted over
`manifest.json`, `fragments.parquet`, `treatments.parquet`, `tracks.parquet` **and `years`**
(`ws4/cli.py::_index_fingerprint`), so an index built at one horizon is not reused at another.

### Step 6 — Verification

Per tile and per pass, read `exact_match`, and per-target penalties from `report_targets.csv`
(columns: `account,period,year,value,minimum,maximum,raw_penalty,penalty,scale,normalization,priority,kind,status,offset`).

**A residual penalty means target tension, not infeasibility.** The targets are weighted
goal-programming aspirations, not constraints: "Level targets are minimum-only aspirations"
(`BASE_CASES.md` line 10); "This is a weighted goal-programming target, not a hard constraint"
(`c5_base/README.md` lines 4–5). The acceptance criteria in §4 are the gates; the objective value
is not.

### Step 7 — Rollup

Arithmetic across tiles: sum each tile's per-period account values by period. Label the national
figure a **model estimate** — the input manifest already carries
`evidence_label: model_estimate`, `national_claim: false`, `policy_grade: false`,
`sensitivity_only: true`. A rollup of 3,345 independent solves is not a national simulation; see
§8.

> **This rollup is a diagnostic, not a supply figure.** It aggregates tiles whose land base is
> inverted (THLB = 0 ha under the FEMIC reading, 100% CC-harvestable under their own consumer —
> §3.7) and whose THLB cannot be established at all (§3.8). The arithmetic is correct and the run is
> band-gated; the result is still **blocked from being read as a land-base number**. The committed
> artifact at `notes/reports/ws4-tile-rollup-v1/` says the same in its own `README.md`.

---

## 3.3 Account names: the tiles do not use the reference's

The reference targets `product.HarvestedVolume.managed.Total.CC` and
`feature.Yield.managed.Total` (§1.4). The tiled datasets carry no `.Total` harvest account.
Verified on `L11-SK-S22/dataset/accounts.parquet` (15 accounts):

- harvest: `product.HarvestedVolume.unmanaged.CC`, `product.HarvestedVolume.managed.CC`,
  `product.HarvestedVolume.thinned.CC`, plus the three `*.THIN` counterparts;
- growing stock: `feature.Yield.unmanaged.Total`, `feature.Yield.managed.Total`,
  `feature.Yield.thinned.Total`.

Which harvest account a CC event writes to depends on the **track's IFM state**, not on the
treatment: `products.parquet` maps `(track 1,3,5,7; CC) → product.HarvestedVolume.unmanaged.CC`,
`(track 2,4,6,8; CC) → product.HarvestedVolume.managed.CC`,
`(track 9,10,11,12; CC) → product.HarvestedVolume.thinned.CC`. Every block in this tile starts on
an unmanaged natural track, so its **first** CC writes to the unmanaged account; after CC the block
moves to a managed planted track (`new_track`), so its **second and later** CC events write to the
managed account. A level row on one harvest account therefore prices only one rotation's worth of
events.

**Resolved by execution — this is no longer an open question.** Every CC successor is a fixed point
of its own CC transition (`1→2, 2→2, 3→4, 4→4, 5→6, 6→6, 7→2, 8→4, 9→6`), with reset age `0` and a
CC window of `[40, 1000]` on all nine tracks of `I18-MB-S12`. A block therefore re-enters at
40-year intervals and up to **5 harvest entries** fit in a 200-year horizon — **2,599,401 entries
available** against 520,116 for a single-entry schedule.

Which account each entry writes is fixed by the track the block is on at the time of the treatment:

- entry 1, from tracks 1/3/5 → `product.HarvestedVolume.unmanaged.CC`;
- entries 2–5, from the managed successors 2/4/6 → `product.HarvestedVolume.managed.CC`;
- `product.HarvestedVolume.thinned.CC` is reachable only via THIN (tracks 7/8/9, which no fragment
  starts on), so a CC-only schedule writes exactly **0** there.

Measured on `I18-MB-S12`. The rotation-priced result is **three** measurements, not one — the
offline seed, and what the search realized from it under each targets form. The 62-row form
(per-account band rows) is superseded by the 61-row band-gated form; both runs start from the same
seed:

| | single-entry | rotation-priced — **seed** | optimize run — superseded 62-row | optimize run — band-gated 61-row |
| --- | ---: | ---: | ---: | ---: |
| bisected max sustainable flat level | 238,118.58 m³/period | **507,403.42 m³/period (2.1309×)** | — | — |
| realized | 233,375 m³/period = 23,337 m³/yr = 0.1730 m³/ha/yr | 497,265.22 m³/period mean | 492,893.71 m³/period mean | **494,657.49 m³/period mean** |
| entries per block | 1.000 | 3.27520 (398,553 rows / 121,688 seed blocks) | 3.23693 (394,271 rows / 121,804 scheduled blocks) | 3.25699 (396,522 rows / 121,745 scheduled blocks) |

The bisection is the seed builder's, so it is the same number for both runs. Against that seed the
superseded 62-row search shed **1.17% of entries per block** and **0.879% of realized harvest**;
the band-gated 61-row search sheds **0.56% of entries per block** and **0.5244% of realized
harvest**. An earlier revision of this note quoted the seed pair as the rotation-priced result;
the realized figures are the lower pairs, and §3.6 records where the loss lands.

**The binding constraint is the standing-stock floor, not supply.** At a 700,000 m³/period target
the standing stock collapses to 1,400,873 m³ against the 0.7 × 3,532,222 = 2,472,556 m³ floor.

Verification: model-vs-simulator difference **1.558e-6 m³** on ~497,000 m³ periods; the rotation
builder's `unmanaged.CC` bisection reproduced the independently-produced 238,118.577994 and the
261,930.4 pull exactly.

## 3.4 The smoke-fixture level pull (derivation)

- One-shot CC envelope, engine-measured: schedule CC at offset 0 for every block with a CC
  candidate at year 0 (176 of 300), `ws4 simulate --years 200`, period-1
  `product.HarvestedVolume.unmanaged.CC` = **4,244.516679492123 m³**.
- Same figure computed analytically (Σ fragment area × CC product curve at the fragment's
  pre-treatment age) = 4,244.516679492137 m³ — agreement to ~1e-11.
- Pull used in both smoke targets files: **6,367.0 m³ per 10-year period** = 1.5 × the envelope
  (6,366.775019238185), rounded up to the next whole m³.
- Context: the tile's initial standing stock (`feature.Yield.unmanaged.Total` at offset −1) is
  6,550.961521 m³ over 209.88 ha, so a 6,367 m³ pull in each of 20 periods demands 127,340 m³
  against a 6,551 m³ standing stock — unambiguously a pull, not a claim.
- Caveat: the sum of per-block maxima over the 200-year horizon is 13,737.92 m³, but it is
  attained only by cutting the whole estate in the final year (216 of 300 blocks peak at year
  199) — the end-of-horizon drawdown the NDY row exists to prevent. It is not an achievable
  level.

## 3.5 Target construction: a band row on a zero-balance account makes the objective infinite

A band row on an account whose `flow_reference_period` balance is zero makes the objective
infinite. `ws4/opt/objective.py::flow_values` returns `[math.inf] * (len(periods) - 1)` when
`balance <= 0.0` (§6 trap 1). That is definitional, but it has a concrete consequence for a
rotation-priced targets file.

On `I18-MB-S12`, `product.HarvestedVolume.managed.CC` and `product.HarvestedVolume.thinned.CC` are
**identically zero in period 1** — no block can be on track 2/4/6 or 7/8/9 before offset 40. A
64-row targets file carrying band rows on all three accounts with `flow_reference_period: 1`
therefore yields `objective = inf`, `verified_objective = inf`, and the search cannot move (the
final row set is identical to the seed's). Removing those two rows gives the **62-row form** with a
finite objective.

**The report cannot be used to detect this.** `report_targets.csv` shows those rows as
`flow.even … met, value 0.0` while the objective is `inf`: `flow_series` maps non-finite values to
0.0 for the report while `flow_penalty` still prices them as infinite
(`ws4/opt/objective.py:474-486`). **A run must never be judged from the report alone.**

**The level pull is computed over each account's writable window.** For `managed.CC` and
`thinned.CC` the literal all-20-period bisected level is **0**, because periods 1–4 are
structurally zero for those accounts. The pull must therefore be computed over each account's
**writable window** (periods 5–20 for `managed.CC` and `thinned.CC`) and written as one number on
all 20 rows.

## 3.6 The rotation-capped search (`_MAX_ROTATIONS = 3`)

`_MAX_ROTATIONS = 3` (`ws4/opt/engine.py:171-175`) limits what the search can **propose**, not what
the seed carries. The seed's 5-entry chains survive (`seed_dropped 0`, 398,553 rows, mean 3.27520
entries/block). The optimizer can only propose ≤3-entry replacements, which is why mean
entries/block fell 3.27520 → 3.23693. That much is an observation, consistent with §10.3.

**The drop has a supply consequence, and it is not free.** The same 200-iteration search sheds
realized harvest against the seed's 497,265.22 m³/period — **0.879%** under the superseded 62-row
form (492,893.71 m³/period) and **0.5244%** under the band-gated 61-row form (494,657.49 m³/period,
§3.3) — and the loss is concentrated rather than spread. In **both** runs it lands on
`product.HarvestedVolume.unmanaged.CC` periods 5–20, where the run sits **below** that account's
261,930.4 m³/period level minimum in **16 of 20 periods** (`report_targets.csv`, `status: below` on
every one of those rows):

- superseded 62-row run: periods 1–4 clear it at 489,593.31–495,172.13 m³/period; periods 5–20 fall
  to 1,347.87–212,785.34 m³/period;
- band-gated 61-row run: periods 1–4 clear it at 494,014.50–496,752.10 m³/period; periods 5–20 fall
  to 455.43–222,162.92 m³/period.

What the cap stops the search proposing is harvest the unmanaged account does not deliver, so the
realized supply of a rotation-priced tile is **below its own seed's** — by 0.879% or 0.5244%
depending on the targets form — and the shortfall is unevenly distributed across the horizon.

## 3.7 The tiles carry an inverted land base — they are not a THLB basis

**The 3,345 tiles under `data/derived/ws4/tiled-30m/` are not a valid basis for a THLB-based
supply number. The working reference is the FEMIC lane.** This is a property of the tiles
themselves, not of any solve run on them.

**Every fragment starts on `IFM(unmanaged)`.** Under the FEMIC convention `IFM(managed)` is the
managed/THLB token, so the tiles are simultaneously:

| property | measured on `L11-SK-S22` | measured on `I18-MB-S12` |
| --- | ---: | ---: |
| fragments on `IFM(managed)` tracks (**THLB**) | **0.0 ha** | **0.0 ha** |
| area on `IFM(unmanaged)` tracks | 209.88 ha (100.0000%) | 134,918.46 ha (100.0000%) |
| CC-harvestable area | 209.88 ha (100.0000%) | 134,918.46 ha (100.0000%) |

So **THLB = 0 ha and the tiles are 100% CC-harvestable at the same time** — the two are the
inverse of each other under FEMIC, and a tile cannot be both a THLB and an unmanaged estate.

The tiles' own consumer treats `IFM(unmanaged)` as the **harvest candidate pool**, which is the
inverse of FEMIC: `workflows/national/facilities/ws4_tiled_chain_119m.py:99` builds
`NATURAL_TRACK_RE = r"^AU\(([^)]+)\)\+IFM\(unmanaged\)\+ORIGIN\(natural\)"` and the candidate pool
at lines 546–551 is `IFM(unmanaged) AND ORIGIN(natural)`, explicitly excluding THIN tracks.
Meanwhile the FEMIC-side area control would refuse these tiles outright —
`workflows/ws4_instances/area_control.py:322-324`:

```python
managed = fragment_tracks[fragment_tracks["managed"]].copy()
if managed.empty:
    raise AreaControlError(f"no fragments on tracks containing {config.managed_token!r}")
```

With the lane's own template (`workflows/ws4_instances/templates/area_control.yaml`:
`managed_token: IFM(managed)`) **any** of these tiles raises
`AreaControlError: no fragments on tracks containing 'IFM(managed)'`.

The `IFM` token in these track names is an artifact of a collinear parameter, not a land-base
statement:

- `_track_name` (`workflows/ws4_instances/build_scanfi_estate_pilot.py:1248-1254`) takes `ifm` as an
  **undocumented** keyword parameter that is **perfectly collinear with `origin`** across every
  call site: `ifm="unmanaged", origin="natural"` (twice — baseline and thinned) and
  `ifm="managed", origin="planted"` (once). No track has `IFM(managed)` with `ORIGIN(natural)` or
  `IFM(unmanaged)` with `ORIGIN(planted)`, so the token carries no information the origin does not.
- `workflows/ws4_instances/build_scanfi_tiled_30m.py` contains **zero occurrences of `IFM`** — the
  tiles get their track names by importing `build_ws4_tables` from
  `build_scanfi_estate_pilot`, which is where the token is written.
- **No document in the tiled-30 m lane mentions `IFM`**: zero occurrences in all 3,345 tile
  `README.md`s, the lane `README.md`, `national_tiled_manifest.json`, `docs/ws4-tiled-30m-national.md`
  and `docs/ws4-tiled-30m-staged-national.md`. The token appears only in the 990 m / pilot /
  thin-treatment docs, which show the track-name grammar and never its land-base meaning.
- The lane's own documents state the consequence: **"Forest area is not THLB."**
  (`docs/national-forest-estate-ws4-v1.md:284` and `docs/national-facility-chain-ws4-v1.md:159`,
  both under "No operability or economics" / "No operability, tenure, or cost"). The per-tile
  `README.md` says the same in its own words: "No operability, tenure, road, mill, or policy claim
  is made."

**Consequence for this plan.** A THLB-based supply number cannot be built on these tiles: they
declare no THLB at all, and every hectare they offer is harvestable. Per-tile solves on this
corpus remain arithmetic demonstrations and `sensitivity_only`; the **working reference for a
supply-grade instance is the FEMIC lane**, where THLB is a real subset of AFLB (TSA 29: AFLB
3,098,163.75 ha, THLB 1,660,052.09 ha, NTHLB 1,438,111.67 ha, THLB/AFLB 0.535818 — §1.10 and
`notes/reports/ws4-tsa29-curve-fix/REPORT.md`).

---

## 3.8 No SCANFI tile can carry a defensible THLB — 0 of 3,345

**Determination.** No tile in the 3,345-tile corpus can be given a defensible THLB. This is not a
"not yet" — there is no input on disk from which one could be derived, and the one derivation that
exists is keyed to a legal unit the tiles do not have. **A THLB-based national supply number from
the SCANFI tiles is blocked.** The working reference remains the BC-only FEMIC/TSA lane (§3.7,
§1.10). This section records the gap; it does not propose an invented THLB and does not propose a
substitute land base.

### 3.8.1 There is no national or multi-jurisdiction THLB layer on disk

Every THLB-bearing layer under `/srv/shared-data/gep/ws4/` is BC and TSA-keyed. `spatial-thlb/`
holds exactly **37** per-TSA geodatabases (`tsa01_thlb.gdb` … `tsa48_thlb.gdb`) plus
`SOURCE_METADATA.md`, `SOURCE_REGISTRY.json` and `download_tsa_thlb.py`. The provincial archive named
in the registry (`prov_THLB_tsas.gdb.zip`, `SOURCE_REGISTRY.json` → `provincial_archive`) is **not
present on disk**. This repo's `data/` contains no THLB layer at any depth. There is no national or
multi-jurisdiction THLB anywhere.

### 3.8.2 2,891 of 3,345 tiles sit in jurisdictions with no THLB layer of any kind

`data/derived/national/facilities/ws4_tiled_chain_119m/summary.json:453-466`
(`coverage.built_tiles_by_province`):

| Province | Tiles | Province | Tiles |
| --- | ---: | --- | ---: |
| QC | 656 | YT | 229 |
| NT | 464 | SK | 210 |
| **BC** | **454** | NB | 50 |
| ON | 444 | NS | 46 |
| MB | 284 | PE | 13 |
| AB | 255 | NU | 0 |
| NL | 240 | **Total** | **3,345** |

**2,891 tiles (86.4%) are in jurisdictions with no THLB layer of any kind.** Only the 454 BC tiles
have a THLB source anywhere on disk — and those fail on four independent counts.

### 3.8.3 The 454 BC tiles fail on four independent counts

1. **The THLB preparation step is TSA-keyed and fails closed.**
   `fresh-tsa-portal/scripts/prepare_thlb_fast.py` resolves `man_unit` from
   `data/catalog/tsa_catalog.json` (`_tsa_man_unit`, line 28; `raise SystemExit(f"unknown slug in
   catalog: {slug}")`, line 33) and exits with
   `raise SystemExit(f"No THLB candidates for {man_unit} in {slug}")` (line 84) when the layer yields
   none. A 50 km tile is not in the catalog and has no `man_unit`. There is **no arbitrary-polygon
   path**.

2. **The overlay is calibrated against a published TSR benchmark a tile does not have.**
   `fresh-tsa-portal/scripts/apply_faib_thlb.py` declares `--target-aflb-ha` and `--target-thlb-ha`
   as `required=True` (lines 177–178) and computes `aflb_scale`, `thlb_scale` and `nthlb_scale`
   from them (lines 126–128). A tile has no published TSR benchmark to supply those values.
   `HANDOFF-faib-thlb-spatial-input.md:176-183`: "Use `aflb_ha` and `thlb_ha` for the TSA. **Do not
   use the layer's own totals as the target unless you are explicitly testing the uncalibrated
   source.**"

3. **The overlay requires a VRI stand universe the tiles do not carry.** The stand-level overlay
   joins on `FEATURE_ID` and reads `FEMIC_EFFECTIVE_AREA_SQM` for effective area (e.g.
   `tsa31-tsr-instance/runbooks/build_tsa31_stand_thlb_overlay.py:56,66,71,76`). A tile's fragments
   are **0.09 ha pixels** (30 m × 30 m) whose entire schema is
   `fragment_id, block_id, area_ha, age, track_id` — verified on `I18-MB-S12` (1,499,094 fragments)
   and `N12-NT-S31` (65,216 fragments), `area_ha` min = max = 0.09. Neither field is present, and
   there is no stand to join to.

4. **A tile is not a management unit, and the FAIB layer excludes most area-based tenures.** A 50 km
   tile straddles TSAs, TFLs, woodlots and private land. `spatial-thlb/SOURCE_METADATA.md:60-62`:
   "THLB data for most area-based tenures (i.e. Tree Farm Licenses, Woodlots, Community Forests
   Agreements and First Nation Woodland Licenses) are NOT included in this dataset." Overlaying it
   on a tile would understate the land base by construction.

### 3.8.4 No THLB has ever been derived from the substitutes

No reference project has ever derived a THLB proxy from harvest statistics, NFI, tenure or protected
areas. The one documented derivation is the TSR netdown ladder —
`tsaNN-tsr-instance/config/tsr/thlb_netdown.recipe.yaml` — which reads legal TSR Data Package
documents and is TSA-keyed in its own header (`tsa17`: `tsa_id: tsa_17`, `tsa_code: '17'`,
`tsa_name: Robson Valley`, `source_table: TSR_2012/Rationale_2014/17tsra14.pdf`). It cannot be
pointed at a tile.

The tenure input any tenure-based proxy would need is itself unprovenanced:
`data/derived/national/managed_landbase/manifest.json:11` records
`"licence": "unknown_public (GFW Canada compilation)"`, and line 77 of the same file adds "Tenure
polygons are a 2016 national compilation, not a legal tenure registry."

### 3.8.5 Licence: the FAIB TSR compilation is Access Only

The FAIB TSR compilation records `"licence": "Access Only"` in `spatial-thlb/SOURCE_REGISTRY.json:11`
and in **all 37** per-TSA `metadata.json` files. `spatial-thlb/SOURCE_METADATA.md:41-42`: "This is
**not** the Open Government Licence. A licence/redistribution review is required before publishing
raw or derived extracts."

**Two provenance defects (recorded here, not fixed here).**

1. `fresh-community-forests` records the BC Provincial Proxy THLB as "Open Government Licence – BC"
   in `docs/reports/provenance.md:14` and `portal/app.py:265-267`. The BC Data Catalogue record for
   that layer says **Access Only**. Any national work that inherited those records would publish a
   licence claim the source does not support.
2. `fresh-community-forests/scripts/fetch_thlb.py` records **no licence field at all**.

### 3.8.6 The repo's own policy forbids the substitute

`planning/forest-sector-evidence-v2.md:37-39`: "The operable proxy is a screening landbase assembled
from SCANFI, tenure-share, fire, road, and coarse-slope layers. It is not a legal harvest-landbase
determination and **must never be labelled `THLB`**." Same file, line 97:

| Source | What it provides | What it does not provide | v2 use |
|---|---|---|---|
| Legal THLB sources | None usable as a national legal layer | A legal THLB boundary | Explicit gap; screening proxy only |

### 3.8.7 Consequence

A THLB-based national supply number from the SCANFI tiles is **blocked**. Per-tile solves on this
corpus remain arithmetic demonstrations labelled `model_estimate` / `sensitivity_only` (§3.7), and
must not be read as harvestable-area supply. The working reference for a supply-grade instance is
the **BC-only FEMIC/TSA lane**, where THLB is a real subset of AFLB (TSA 29: AFLB 3,098,163.75 ha,
THLB 1,660,052.09 ha, NTHLB 1,438,111.67 ha, THLB/AFLB 0.535818 — §1.10 and
`notes/reports/ws4-tsa29-curve-fix/REPORT.md`).

---

## 4. Acceptance criteria (these replace any objective threshold)

From `fresh-tsa-portal/scripts/rollout_ndy_stock.py`, lines 260–262:

```python
        # A run whose exact re-evaluation disagrees, or whose target accounts carry
        # non-finite values, is not a usable scenario result.
        record["valid"] = bool(record.get("exact_match")) and record.get("target_account_nan") == 0
```

From `fresh-tsa-portal/scripts/verify_base_case_batch.py`, lines 43–77:

```python
            for target in level_targets:
                p = int(target["period"])
                width = int(target.get("period_width", 1))
                value = float(by_offset.reindex(range((p - 1) * width, p * width)).fillna(0).sum())
                if value < float(target["minimum"]) * 0.99:
                    levels_below += 1
            flow_targets = [t for t in targets if t.get("flow") and t.get("account") == ACCOUNT]
            if flow_targets:
                flow_ok = True
                flow_max_deviation = 0.0
                for target in flow_targets:
                    width = int(target.get("period_width", 1))
                    start = int(target.get("flow_start_period", 1))
                    end = int(target.get("flow_end_period", 20))
                    values = [
                        float(by_offset.reindex(range((p - 1) * width, p * width)).fillna(0).sum())
                        for p in range(start, end + 1)
                    ]
                    if target["flow"] == "even":
                        ref_period = int(target.get("flow_reference_period", end))
                        ref_value = float(
                            by_offset.reindex(
                                range((ref_period - 1) * width, ref_period * width)
                            ).fillna(0).sum()
                        )
                        if ref_value <= 0:
                            ok = False
                            deviation = float("inf")
                        else:
                            deviation = max(abs(100.0 * (v - ref_value) / ref_value) for v in values)
                            limit = max(
                                abs(float(target.get("minimum", 0.0))),
                                abs(float(target.get("maximum", 0.0) or 0.0)),
                            )
                            ok = deviation <= limit + 1e-9
```

So the gates are:

- `valid` = `exact_match == true` **and** `target_account_nan == 0`;
- per level row: achieved ≥ 0.99 × `minimum`;
- per band row: max |deviation from the reference period| ≤ 5.0 + 1e-9 (percent);
- **NDY satisfaction is reported, not gated** — TSA 08 is published with `2/5` NDY rows met
  (§1.2) and the rollout states the constraint "is a formulation, not a gate".

And two prohibitions, from `TSA_MODEL_AUDIT_GATE.md` lines 59–60 and from `build_greedy_schedule.py`
lines 196–198: **"never call a seed infeasible"**, and **"a greedy seed collapsing is not a
feasibility result"** —

> - Within model tolerance of the current AAC: schedule at the highest
>   feasible level rather than declaring the AAC infeasible.

---

## 5. Parameter values from real runs (not defaults)

| parameter | value | source |
| --- | --- | --- |
| `--iterations` | 200 (pass 1) / 300 (passes 2–3) / 250 (final correction) | `tsa-23/ws4_max_evenflow_*/probe-config.json` |
| `--iterations` (NDY rollout) | 1,000,000 with `--state-max-seconds 600` | `rollout_ndy_stock.py:280-281` |
| `--years` | 100 then 200; `--period-width 10` | probe-configs (`"years": 100` → `"years": 200`) |
| `--seed` | 1 | all probe-configs |
| `--threads` / `--starts` / `--islands` | 1 / 1 / 0 | all probe-configs |
| `--time-limit` | `01:00:00` | all probe-configs |
| `--lns-weight` / `--lns-destroy` / `--lns-max-destroy` | 0.2 / 0.1 / 64 | seeded probe-configs |
| `--constraint-strategy` | `reject` | all probe-configs read |
| `--warm-cache` | `false` everywhere | all probe-configs |
| `--flow-repair-trials` | `0` everywhere (`--flow-repair-chains 4`) | all probe-configs |
| `--patience` / `--reversion` | 0 / 0 | all probe-configs |
| `--cooling-mode` | `geometric` | all probe-configs |
| engine | `"metaheuristic": "sa"` in every probe-config read | probe-configs |
| `--jobs` | 4 (rollout parallelism) | `rollout_ndy_stock.py:279` |

Real instance sizes: TSA 23 **213,750** blocks
(`runtime/industrial/tsa23_setup/verification.json` → `"model_blocks": 213750`, and the
`run_manifest.json` of the `tsr_seeded` probes); TSA 08 **565,942**
(`docs/TSA08_SETUP.md` line 18: "1,131,884 fragment rows / 565,942 unique blocks"); TSA 29
**294,997** (`docs/INSTANCE_PROVENANCE.md` line 65).

---

## 6. Known traps

1. **Flow targets divide by a reference balance and are infinite while it is zero.**
   `ws4-public-demo/docs/reference/optimizer.rst:156-160` (§1.5). In the installed source,
   `ws4/opt/objective.py::flow_values`: for `even`, `if balance <= 0.0: return [math.inf] * (len(periods) - 1)`;
   for `ndy`, `math.inf if previous <= 0.0 else …`. Definitional, not a defect.
2. **`flow_reference_period` defaults to the final period of the window.** `ws4/opt/objective.py`
   docstring: "The first year of the flow term's reference period, or None for the final period of
   the window"; `flow_reference_end`: "It is the last period of the window by default". The
   reference verifier repeats it (`verify_base_case_batch.py:62`,
   `int(target.get("flow_reference_period", end))`), and the even-flow how-to's own worked example
   measures "within one percent of the reference period (the last one, 35,139)". **Real runs always
   set it to 1** (`build_base_case_targets.py:85`, `c5_base/README.md:22`).
3. **`priority: 2` on flow rows makes level dominate by ~1e9.** `c5_base/README.md:32-37` (§1.7);
   `ws4/opt/objective.py:275` `PRIORITY_SCALE = 1e9`.
4. **`--warm-cache` is documented as a trap.** `/srv/shared-data/gep/ws4/PERFORMANCE_BRAINSTORM.md:798`:
   "- `--warm-cache` would take ~49 s for 1.4M candidates and is a trap here." Every real
   probe-config sets `"warm_cache": false`.
5. **`--flow-repair-trials` — correction to an earlier brief.** It was described as "no longer
   exists in the current CLI". **It does exist** in the installed `1066b8f` CLI
   (`ws4 optimize --help`: "Exact flow-directed repair moves to try after the search (0 disables
   it) … [default: 0]"), and every real run sets it to `0`. What is true is narrower and matters
   more: the **state-sa engine refuses it** — `ws4/cli.py::_STATE_UNSUPPORTED_OPTIONS` lists
   `flow_repair_trials`, and `_refuse_unsupported_state_options` raises
   "the state-sa engine does not support --flow-repair-trials; run with --engine sa (or
   tabu/ils/threshold) for those options" when it differs from its default.
6. **`ws4 optimize` does not record wall time or memory; the state engine records `elapsed` and
   `exact_match`.** Verified: a real `ws4 optimize` run directory
   (`tsa-23/ws4_max_evenflow_tsr_seeded/probes/probe-007/run/summary.json`) has keys
   `blocks_scheduled, constraint_feasible, constraint_report, constraint_stats,
   constraint_strategy, data_quality, data_quality_report, dataset, ending_inventory,
   ending_inventory_report, incumbent_objective, initial_schedule_path, iterations,
   metaheuristic, operators, patience, reversion, run_manifest, seed, starts, status, threshold,
   time_limit_reached` — no `elapsed`, no `exact_match`, no memory. A real `state-watch.json`
   (`fresh-tsa-portal/full-builds/tsa-18/ws4/build/compiled/state/state-watch.json`) carries
   `"elapsed": 120.34074321598746` and `"exact_match": true` alongside `verified_objective`.
7. **`--initial-schedule` is serial-start only in the state engine.** `ws4/cli.py` sets
   `_STATE_PARALLEL_OPTIONS = {"threads": 1, "starts": 1, "islands": 0, "episodes": 1}` and refuses
   any request for parallelism on the state path; the state `optimize` path loads the schedule
   once and hands it to `run_state_watch(..., initial=initial, ...)`. (On the classic engine the
   same CSV "is shared by every start and island" — `OptimizeConfig.initial_schedule_path`.)
8. **Start-dependence.** The reference's own probes show the outcome is decided by the seed, not
   by the level: in the empty-start and wrong-seed families the per-period values are **identical
   across all eight probe levels** (800,000 → 6,250) and the band fails at every one of them,
   while the same-dataset seed passes at every level tried (§2.4). `BASE_CASES.md`'s empty-start
   audit shows the same shape at TSA scale (TSA 7: seeded 0.000 vs empty-start 2.805). No
   reference document uses the phrase "warm vs cold start is level-dependent"; what the artifacts
   show is the reverse — **level-insensitive, seed-sensitive**.
9. **Two different lanes, and they do not mix.** The max-evenflow recipe (§2) runs
   `--engine sa` with `--constraint-strategy reject`, `--lns-*`, `--patience`, `--reversion`,
   `--cooling-mode`; the NDY rollout (§1.1) runs the default `state-sa` with
   `--state-max-seconds`. The installed state engine **refuses** `constraint_strategy`,
   `patience`, `reversion`, `cooling_mode`, `cooling_window`, `flow_repair_trials`,
   `flow_repair_chains`, `warm_cache`, `seed_greedy`, `seed_account`, `starts`, `threads`,
   `islands`, `episodes`, `threshold`, `topology`, `spatial_*`, `route_config`, `sdmd_dir`,
   `patch_accounts`, `spread_accounts`, `block_coordinates`, `edge_elements`, `carbon_*`,
   `scenario_file`, `risk_validation_fraction`, `flood_screen_config`, `control_file`,
   `merge_weight`, `split_weight`, `cluster_weight`, `coalesce_weight`
   (`ws4/cli.py::_STATE_UNSUPPORTED_OPTIONS`). A plan that mixes the two lanes' flags will fail at
   the CLI, not silently.
10. **A seed built on a different dataset fails the band** (§2.4, rows 2–3): the wrong-dataset
    seed met the level floor and still failed flow at 216%.

---

## 7. Scale caveat (stated honestly)

- The reference parameter set was validated at **213,750 blocks** (TSA 23) to **565,942 blocks**
  (TSA 08).
- The **median** tile in our national set is **520,116 blocks** — inside that range but near its
  top — and the largest tile is **1,343,313 blocks**, 2.4× beyond the largest validated reference
  instance. The national total is 1,678,150,739 blocks.
- The only comparable small instances in the reference project are **72 blocks**
  (`runtime/industrial/tsa27/ws4_opt/run_manifest.json` → `"blocks": 72`; its `summary.json`:
  `iterations: 300`, `incumbent_objective: 182605720802934.06`, no initial schedule) and
  **52 blocks** (`runtime/industrial/tsa-01/ws4_opt_*/run_manifest.json` → `"blocks": 52`; e.g.
  `ws4_opt/summary.json`: `iterations: 200`, `incumbent_objective: 2950721900819166.0`; the
  `ws4_opt_50…75` family runs 200–300 iterations at objectives of 1.7e2 – 3.0e5). **No prose in
  the reference project documents these runs as non-converging** — only the artifacts exist, and
  none of them reaches objective 0. The project therefore has **no validated small-instance
  parameter set**.
- Our smoke tile `L11-SK-S22` has **300 blocks** — about **712× smaller** than the 213,750-block
  instance the parameters were validated on, and about 1,734× smaller than the median tile. A
  smoke result on this tile says nothing about the median tile.

### 7.1 The national run is not one session's work (measured arithmetic)

3,345 tiles at the measured ~22 min and ~35.5 GiB peak each. Single-threaded that is **~1,226
hours**. The host is 256 GiB with no swap, so concurrency is memory-bound to about **4 jobs**
(4 × 35.5 = 142 GiB). At 4 jobs that is **~307 hours ≈ 12.8 days**.

A full national run is therefore **not a single session's work**, and the driver must be
**resumable** and **subsettable**.

---

## 8. Open questions (recorded, not resolved — except item 5, which execution resolved; see §3.3)

1. **What should the level pull be for a tile with no published AAC?** The reference builds its
   level rows from a published base-case profile (`profile["annual_m3"]`). Our tiles carry a
   `harvest_m3` allocation per node (e.g. 20.700957 m³ for `L11|SK|S22`) that is an order of
   magnitude below anything a 200-year schedule would produce. Whether the pull should be a
   multiple of the tile's own one-shot envelope (as in §3.4), a multiple of the allocated harvest,
   or a national constant is **not decided here**.
2. **Do our tiles have the split-block candidate defect?** The defect is a block whose fragments
   sit on tracks that offer no treatment, so `candidates()` — which picks the largest
   treatment-bearing fragment — returns nothing for the block. Measured on `L11-SK-S22`: **no
   block spans more than one track** (all 300 blocks have exactly one fragment track), but **28 of
   300 blocks carry fragments with more than one age**, so the block's candidate gate is decided by
   one fragment's age while the simulator values every fragment at its own age. Whether the
   national set contains multi-track blocks is **not measured**. See §10.1 and §10.2.
3. **Is a national rollup across 3,345 independent solves defensible as a supply number?** Each
   tile is solved with its own targets and its own seed; nothing couples the tiles. The reference
   has no analogue (its unit is a TSA, and it never solves the nation as one problem).
4. **No road economics exist, so access is unpriced and the result is an upper bound.** The tile
   README states: "The managed track shares the natural RSYC curve: there is no planting
   yield-response data in this build. No operability, tenure, road, mill, or policy claim is
   made." Nothing in the tiled dataset carries a route model.
5. **Which harvest account should the level rows use, given the IFM-state split? — RESOLVED by
   execution (§3.3).** A CC on an unmanaged track writes to `product.HarvestedVolume.unmanaged.CC`;
   after the transition the next CC writes to `product.HarvestedVolume.managed.CC`. A single-account
   level row prices one rotation's events, and the reference's
   `product.HarvestedVolume.managed.Total.CC` has no counterpart here. The measured answer is in
   §3.3: every CC successor is a fixed point with reset age 0 and a `[40, 1000]` window, so up to 5
   entries per block fit a 200-year horizon (2,599,401 entries available against 520,116
   single-entry); entry 1 prices `unmanaged.CC` and entries 2–5 price `managed.CC`; the bisected max
   sustainable flat level goes 238,118.58 → 507,403.42 m³/period (2.1309×). The realized level goes
   233,375 → **497,265.22 m³/period on the seed** — that is the seed figure, not a run. The searches
   realize less: the band-gated 61-row run realizes **494,657.49 m³/period at 3.25699 entries/block**
   and the superseded 62-row run realized **492,893.71 m³/period at 3.23693** (§3.3, §3.6). The
   binding constraint is the standing-stock floor, not supply.
6. **Which growing-stock account should the NDY row use?** The tile's standing stock at t = 0 is
   entirely `feature.Yield.unmanaged.Total` (6,550.96 m³; the managed and thinned feature accounts
   are 0.0 at t = 0), and harvest moves standing stock from the unmanaged to the managed account.
   An NDY row on one account therefore measures a series that harvest moves out of.
7. **The datasets were built at `--years 20`; the plan runs `--years 200`.** The candidate-index
   fingerprint includes `years`, so every tile's index must be rebuilt at the run horizon (§5 of
   the plan). Whether the 20-year build left anything else horizon-dependent is not checked here.

---

## 9. Where the reference projects are silent

- No prose documents the 72-block TSA 27 or 52-block TSA 01 runs as non-converging; only their run
  artifacts exist (§7).
- No document states a wall-clock or memory budget for a national rollout; the only measured
  state-engine numbers are the c5 benchmarks in §1.9, which are explicitly "c5 only".
- No reference project solves per tile or solves a nation as one problem, so there is no reference
  for the unit choice, the rollup, or the candidate-index reuse across a 3,345-unit campaign.
- No reference project has a road-economics lane on these tiles, so nothing in the reference
  prices access for this estate.
- `ws4-gpu/notes/reports/p84-state-watch.md` states "No TSA24/29 acceptance run in this phase", so
  the state engine's acceptance evidence is c5-only.

---

## 10. Candidate-set diagnostic and its consequences

Measured against the installed ws4 at commit `1066b8f`
(`/tmp/opencode/ws4-main-src`, editable in `/tmp/opencode/venv-ws4-main`). Every number below was
reproduced from the tile's own parquet tables and the installed `Optimizer.candidates()`; no
`ws4 optimize` run was performed.

### 10.1 The block-level gate passes

On `data/derived/ws4/tiled-30m/L11-SK-S22` (300 blocks, 2,332 fragments):

- **zero** blocks span more than one track (every block's fragments share exactly one `track_id`);
- **zero** blocks have a first fragment whose track lacks treatments;
- **zero** blocks have zero candidates (300/300 blocks return a non-empty candidate list).

The c5 split-block defect shape — a block whose fragments sit on tracks that offer no treatment —
is **not present** on this tile.

### 10.2 But the protective fix is inert on 30 m tiles

`ws4/opt/engine.py:647-665` selects the largest treatment-bearing fragment per block
(`selected = eligible.loc[eligible.groupby("block_id")["area_ha"].idxmax()]`) precisely to protect
against a block whose first fragment's track carries no treatments. On these tiles **every fragment
is exactly one 30 m pixel (0.09 ha)** — verified: all 2,332 fragment areas equal 0.09 — so
`idxmax()` ties and returns the first row. On **300 of 300 blocks** the selection equals the first
fragment in file order, i.e. the pre-fix behaviour.

Recorded as a latent risk only: a genuinely multi-track block on a 30 m tile would not be protected
by that selection. Nothing on this tile triggers it (§10.1).

### 10.3 Chain-generation constants, observed at `--years 200`

Measured values from the installed `ws4/opt/engine.py:171-175`:

```text
_MAX_ROTATIONS = 3
_MAX_CHAINS = 320
_CHAIN_STEP = 10
_FRONTIER_CAP = 80
_ROTATION_SEEDS = 12
```

Observed at `years = 200` on `L11-SK-S22`:

- rotation-1 chains are fully retained (60,125 uncapped → 60,125 capped);
- rotation-2 chains are partly retained (41,225 uncapped → 35,875 capped);
- **zero** rotation-3 chains survive the cap;
- `_MAX_CHAINS` binds on **300 of 300** blocks, dropping **195,325 of 291,325** chains (**67.0%**);
- `_ROTATION_SEEDS = 12` means only 12 of a block's first-rotation years seed rotation 2
  (measured: 200 distinct first-rotation years per block on all 300 blocks);
- `_FRONTIER_CAP = 80` keeps 80 of the ~137–138 rotation-2 chains per block
  (41,225 uncapped rotation-2 chains over 300 blocks).

This is recorded as an observation of the installed candidate generator at this horizon and tile.
No design consequence is attached to it here, and nothing in this plan is written around it.

Neither smoke targets file (`/tmp/opencode/tile-targets-level.yaml`,
`/tmp/opencode/tile-targets-flow.yaml`) contains any target, ceiling, or parameter that limits the
number of rotations or the number of harvest entries per block: the level rows are minimum-only
(`maximum: null`), the band is a ±5% shape band on the flow, and the NDY row is a shape band on
the stock series.

### 10.4 The reference seed recipe does not transfer as written — min age 40

`fresh-tsa-portal/scripts/build_greedy_schedule.py` and `build_profile_schedule.py` both default to
`MIN_AGE = 60`. That does not transfer to these tiles. Measured eligibility ladder on
`L11-SK-S22` (`blocks.parquet` `offset` against total area 209.88 ha):

| min age | blocks | area (ha) | share of area |
| ---: | ---: | ---: | ---: |
| 40 | 176 | 107.55 | 51.2% |
| 50 | 55 | 6.39 | 3.0% |
| 60 | 45 | 5.31 | 2.5% |
| 80 | 21 | 2.25 | 1.1% |

Min age **40** is the only workable setting, and it matches the tile's own
`schedules/cc_10pct.csv`: 176 rows, columns `block_id,treatment,offset`, every row `CC` at
`offset 0`, and its block set is exactly the 176 blocks with `offset >= 40`.

### 10.5 The smoke tile is not representative for age; the first real test is `I18-MB-S12`

`L11-SK-S22` block ages are bimodal at 20 and 40 with a hard floor of 20 and nothing below
(offset histogram: 20→113, 30→11, 40→121, 50→10, 60→12, 70→12, 80→10, 90→6, 100→3, 110→2).

The median tile `I18-MB-S12` — 520,116 blocks, 1,499,094 fragments, 134,918.46 ha, 391,999
eligible blocks — runs ages 0–150 with modes at 30 (279,632 fragments) and 70 (222,160), and
includes **47,813 fragments at age_class 0**:

| age_class | fragments |
| ---: | ---: |
| 0 | 47,813 |
| 10 | 629 |
| 20 | 119,556 |
| 30 | 279,632 |
| 40 | 99,898 |
| 50 | 132,066 |
| 60 | 197,290 |
| 70 | 222,160 |
| 80 | 157,804 |
| 90 | 117,636 |
| 100 | 78,672 |
| 110 | 34,269 |
| 120 | 9,400 |
| 130 | 2,056 |
| 140 | 191 |
| 150 | 22 |

**Track and treatment topology is structurally identical across tiles** — verified on both
`L11-SK-S22` and `I18-MB-S12`:

- treatments: only two distinct `(treatment, begin, end, offset, retain)` tuples,
  `('CC', 40, 1000, 0, 0)` and `('THIN', 20, 40, -1, 0)`;
- products: the same 12-label vocabulary (`product.HarvestedVolume.{managed,thinned,unmanaged}.{CC,THIN}`
  and `product.Treated.{managed,thinned,unmanaged}.{CC,THIN}`);
- features: the same 3-label vocabulary (`feature.Yield.{managed,thinned,unmanaged}.Total`);
- accounts: the same 15-row table, including `product.HarvestedVolume.unmanaged.CC`.

So **candidate-generation behaviour transfers; age-driven seeding does not.** The first real test
must be `I18-MB-S12`, not the 300-block fixture.

### 10.6 Two corpus-level traps

1. **`inventory_summary.json` is stale for all 3,345 tiles** — it reports pre-`thin_patch` counts.
   For `L11-SK-S12` it lists 8 tracks, 8 treatments and 4 curves, while the parquet holds
   **12 tracks / 24 treatments / 12 features / 48 products / 15 accounts / 12 strata**. The real
   rule is `tracks = n_prepatch_tracks + n_curves` (8 + 4 = 12 here; on `I18-MB-S12`,
   6 + 3 = 9). The inventory carries **no** features, products or accounts list at all, so those
   counts cannot be taken from it either. **Do not plan corpus-level track/treatment counts from
   the inventory.**
2. **`period_width` is a per-target YAML field, not an `OptimizeConfig` field.** `candidates()`
   reads only `cfg.years` (`ws4/opt/engine.py`), and `period_width` does not appear in
   `ws4/opt/engine.py` at all. Setting `period_width: 10` in a targets file has **zero effect on
   candidate generation**.

### 10.7 Schedule format

`ws4/schedule.py` (`schedule_offset_frame`) requires exactly `block_id,treatment,offset`:

- a `period` column with no `offset` column is rejected with
  `ValueError("schedule uses the accounting column 'period'; schedules are keyed by 'offset', …")`;
- when both are present, `offset` wins and `period` is ignored;
- negative offsets are rejected (`"schedule offsets must be non-negative"`).

`ws4/opt/engine.py:204` documents `initial_schedule_path` as a
``block_id,treatment,period`` CSV — which the loader rejects. This is a live trap that fails
loudly rather than silently, but it will stop a seed that follows the docstring.

## 11. The Map of Forest Management in Canada — classes, CPCAD cross-tab, and the exclusion-only rule

The national management-constraint layer is now on disk and inspected. This section records what
it contains, what it adds to CPCAD, and how it may be used. **It is a constraint overlay, not a
land base.**

| field | value |
| --- | --- |
| Dataset | Map of Forest Management in Canada (Managed Forest Map of Canada) |
| Publisher | Natural Resources Canada |
| Licence | Open Government Licence - Canada |
| Payloads | **4**, all sha256-verified |
| Raw payloads | `data/raw/nrcan/forest_management_canada/` |
| Extracted members | `data/interim/nrcan/forest_management_canada/` (`2020_raster/`, `2017_raster/`, `2017_vector_fgdb/`) |
| Acquisition manifest | `data/manifests/forest-management-canada-acquisition.csv` |
| Provenance | `data/raw/nrcan/forest_management_canada/provenance.json` |
| Raster grid | 21,638 × 18,061, 250 m, `uint8`, LZW, palette, 7 overview levels |
| Raster CRS | **ESRI:102001** — NAD83 / Albers Conic Equal Area, `central_meridian -96`, `standard_parallel_1 50`, `standard_parallel_2 70`, `latitude_of_origin 40` |

### 11.1 The class table

| code | class | 2020 XLSX legend | 2017 FGDB `.lyr` label |
| ---: | --- | --- | --- |
| 11 | Long-Term Tenure | Lands with long term volume- or area-based Crown timber dispositions | Long-term commerical tenures |
| 12 | Short-Term Tenure | Lands with short term volume- or area-based Crown timber dispositions | Other commercial tenures |
| 13 | Other | Lands with no current Crown timber dispositions | No current commercial tenures |
| 20 | Protected Areas | Lands legal protection status (IUCN IA, IB, II, III, IV, V or VI equivalent) | Protected forests |
| 31 | Federal Reserves | Lands held in reserve by the Federal government for military or other purposes | Federal government: military |
| 32 | Indian Reserves | Lands held in reserve by the Federal government under the Indian Act | Federal government: Indian Act |
| 33 | Restricted Areas | Lands reserved or designated restricted use by provincial or territorial government | Provincial or Territorial government |
| 40 | Treaty and Settlement Lands | Aboriginal Lands / Terres autochtones | First Nation forests |
| 50 | Private Forests | Privately-owned lands | Private forests |
| 100 | Water | — | — |
| **0** | **background / unclassified** | **absent from every legend**; the `.lyr` renderer labels it `<all other values>`, colormap entry white | — |

**Code 0 is background, not nodata.** The GeoTIFF declares **no** nodata value. Code 0 covers
**59.60 % of the grid** (232,934,151 of 390,803,918 pixels = 1,455.84 Mha) and is the largest
single value in the raster. It is not a missing-data marker and must not be treated as one: it
means "not classified by this layer", which includes the whole non-forest land mass.

Class totals over the full grid (250 m pixel = 6.25 ha):

| code | pixels | share of grid | area |
| ---: | ---: | ---: | ---: |
| 0 | 232,934,151 | 59.6038 % | 1,455.84 Mha |
| 11 | 30,636,524 | 7.8394 % | 191.48 Mha |
| 12 | 3,905,914 | 0.9995 % | 24.41 Mha |
| 13 | 69,968,450 | 17.9037 % | 437.30 Mha |
| 20 | 17,150,276 | 4.3885 % | 107.19 Mha |
| 31 | 334,568 | 0.0856 % | 2.09 Mha |
| 32 | 572,798 | 0.1466 % | 3.58 Mha |
| 33 | 2,595,010 | 0.6640 % | 16.22 Mha |
| 40 | 9,222,442 | 2.3599 % | 57.64 Mha |
| 50 | 14,350,828 | 3.6721 % | 89.69 Mha |
| 100 | 9,132,957 | 2.3370 % | 57.08 Mha |

### 11.2 Cross-tab against CPCAD

CPCAD (`data/raw/cpcad/cpcad_rest_current.gpkg`, 22,438 features) was rasterized onto the MF grid
with the pixel-centre rule and cross-tabulated against the MF classes.

| MF class | MF total | share inside CPCAD | MF-only — **invisible to CPCAD** |
| --- | ---: | ---: | ---: |
| 20 Protected Areas | 107.19 Mha | **99.56 %** | 0.47 Mha |
| 40 Treaty and Settlement Lands | 57.64 Mha | **5.26 %** | **54.61 Mha** |
| 32 Indian Reserves | 3.58 Mha | **0.12 %** | 3.58 Mha |
| 33 Restricted Areas | 16.22 Mha | **9.58 %** | 14.66 Mha |

What this means:

1. **Class 20 is a 2017 subset of CPCAD and replaces nothing.** 99.56 % of MF class 20 is already
   inside CPCAD; the MF-only remainder is 0.47 Mha. Class 20 must **not** be used as a substitute
   for CPCAD — it is a 2017 snapshot, CPCAD is current, and the two disagree on 0.47 Mha.
2. **54.61 Mha of Treaty and Settlement Lands are invisible to CPCAD.** Class 40 is only 5.26 %
   inside CPCAD, so 94.74 % of the class — 54.61 Mha — is land that a CPCAD-only exclusion mask
   cannot see at all.
3. **Indian Reserves are effectively invisible too**: class 32 is 0.12 % inside CPCAD, so 3.58 Mha
   of Indian Reserves carry no CPCAD protection signal.
4. **Restricted Areas are mostly invisible**: class 33 is 9.58 % inside CPCAD, leaving 14.66 Mha
   outside any CPCAD polygon.

### 11.3 This closes a hard-coded gap

`scripts/national/build_managed_landbase.py:616` writes into its own "Gaps and caveats" section:

> `- **Treaty/Settlement Lands**: the national forest management constraint layer was not used;
> Treaty/Settlement and Indigenous tenure signals are not represented.`

**That gap is now closable.** The layer that line says was not used is on disk, verified, and its
class 40 / 32 / 33 signals are exactly the unrepresented signals. The caveat is no longer a
statement about what is available — it is a statement about what has been wired in.

### 11.4 Recommended use: **exclusion-only**

**Keep the existing land base and subtract; do not gate on tenure.**

| rule | value |
| --- | --- |
| Keep | the existing land base (treed area outside CPCAD, per 30 m pixel) |
| Subtract | MF classes **20, 31, 32, 33, 40, 50** |
| Treat as a **flag**, not a gate | MF class **13** (no current Crown timber dispositions) |
| Do **not** gate on | MF classes **11 + 12** |

The reason for the last row is measured, not stylistic: **an 11+12 gate would zero `I18-MB-S12`
entirely.** A gate that requires long- or short-term Crown timber disposition would remove every
fragment of that tile and produce an empty instance. Gating on 11+12 turns a national screening
proxy into a tenure filter, and the tenure filter has no coverage guarantee across the corpus.

Class 13 is a flag rather than a gate for the same family of reasons: "no current Crown timber
dispositions" is a status, not a harvestability determination, and it is the largest non-background
class (437.30 Mha, 17.90 % of the grid).

### 11.5 The CRS trap — the tile raster is **not** EPSG:3978

| CRS | `latitude_of_origin` | `central_meridian` | standard parallels |
| --- | ---: | ---: | --- |
| Tile raster (SCANFI `tiled-30m`) — **NAD83 Canada Lambert** | **0** | -95 | 49, 77 |
| EPSG:3978 — NAD83 / Canada Atlas Lambert | **49** | -95 | 49, 77 |

The two differ **only** in `latitude_of_origin`, which is exactly why the trap is silent: the
projection names and the standard parallels match, so nothing errors.

**A naive `to_crs("EPSG:3978")` on SCANFI pixel coordinates lands 6,585 km south.** The
`lat_0 = 0` vs `lat_0 = 49` difference shifts the false origin by that distance in northing.

**Correct transform:** take the tile raster's **own WKT** as the source CRS and transform to
**ESRI:102001** (the MF raster CRS). Never assume EPSG:3978 from the projection name, and never
take the CRS from a `*_epsg3978` bounds field in a summary JSON and apply it to pixel
coordinates.

### 11.6 The sampling rule

| rule | value |
| --- | --- |
| Method | **nearest-cell** — transform the pixel centre into the MF CRS, apply the inverse affine, `floor` to cell indices |
| Interpolation | **none** — a 30 m pixel takes the class of the 250 m cell it falls in; no resampling, no blending |
| Density | **~69.4 SCANFI pixels per MF cell** — (250 m / 30 m)² = 69.44 |
| Coverage check | every sampled fragment was confirmed inside the MF grid before the class was read |

The 69.4:1 ratio means MF classes are a **coarse overlay on a fine land base**: one MF cell
classifies ~69 fragments identically. The overlay is therefore a constraint flag at 250 m
resolution, and it cannot resolve anything a 30 m pixel-level decision would need.

## 12. P10 tile instance — the BC tile supersedes the Manitoba reference instance

Recorded 2026-12-13, from `notes/reports/ws4-tile-k1-bc-s12/REPORT.md`.

- **The placeholder profile is retired from default use and preserved as stress-test evidence.**
  Its numerator is a model-derived allocation (`evidence_label = model_estimate`,
  `sensitivity_only = true`) spread over 62,347.15324117 ha of geometric subcell area against the
  tile's 7,584.018218 ha post-constraint modelled managed contributing area. Its failed lane run
  (`feasible: false`, 11 periods below the strict minimum, standing-floor breach of 776,125.42 m³)
  is kept as a stress test. It is **not** established as a false negative, and the new result does
  not prove the old finding wrong.
- **The derived target is a conditional scenario pending N1G tenure reconciliation.** The 272,061
  m³/yr AAC effective 2021-09-28 is post-transfer; the FAIB denominator `tsa_25_2020` v57 is a 2020
  pre-transfer surface. First Nations Woodland Licence N1G is **not on disk as a footprint**, so the
  figure is labelled: *TSA 25 adjusted-AAC allocation scenario using the 2020 FAIB contributing-area
  share; post-2021 tenure alignment unverified.* The reconciled form is `272061 x (T-r)/(D-R)`.
- **The BC tile `K1|BC|S12` supersedes the Manitoba tile as the reference instance, because it uses
  a published land base.** The FAIB `tsa_25_2020` layer is the published TSA 25 surface, the tile
  contributes 7,584.018218 ha of it, and the 272,061 m³/yr AAC is a published determination.

---

## 13. The national model-building logic — forest envelope plus per-jurisdiction harvestable share (settled)

Recorded 2026-12-14. Evidence: `notes/reports/ws4-national-landbase-bias/` (six-TSA measurement
report, per-TSA `measurement.json`, and the measurement scripts). TSR references below are under
`/srv/shared-data/gep/ws4/fresh-tsa-portal/data/tsr_reference/`.

**Determination.** The national model **estimates where forest is**. It cannot estimate how much of
that forest is harvestable, and no national layering changes that. The architecture is therefore two
independent objects, and they are never merged:

| object | who produces it | what it is |
| --- | --- | --- |
| **Forest envelope** | this repo — national, wall-to-wall, openly licensed | an area: where forest is, less what is legally removed |
| **Harvestable share** | **each jurisdiction, from that jurisdiction's own land-base determination** | an **input**, never a derived quantity |

The forest envelope is **never** harvestable area and is **never** a THLB (§13.7).

### 13.1 The forest envelope, layer by layer

```
forest envelope = SCANFI treed pixel (landcover classes 5/6/7)
                  minus CPCAD protected and conserved areas
                  minus Map of Forest Management in Canada classes 20/31/32/33/40/50
```

| layer | role | licence |
| --- | --- | --- |
| SCANFI v2 landcover, classes **5 / 6 / 7** (treed) | **base** — where forest is | Open Government Licence – Canada (`metadata/source-inventory.csv`, id `scanfi_v2`) |
| CPCAD (`data/raw/cpcad/cpcad_rest_current.gpkg`) | **subtract** — protected and conserved areas | Open Government Licence – Canada (id `cpcad`) |
| Map of Forest Management in Canada, classes **20, 31, 32, 33, 40, 50** | **subtract** — protected areas, federal reserves, Indian Reserves, restricted areas, treaty and settlement lands, private forests | Open Government Licence – Canada (id `forest_management_canada`) |
| Map of Forest Management in Canada, class **13** | **flag, not a gate** — "no current Crown timber dispositions" is a status, not a harvestability determination | same |
| Map of Forest Management in Canada, classes **11, 12** | **diagnostics only** — an 11+12 gate would zero `I18-MB-S12` entirely (§11.4) | same |

Every layer is national, wall-to-wall and openly licensed. The subtraction rule is the exclusion-only
rule of §11.4, unchanged.

### 13.2 The harvestable share is an input, never a derived quantity

**Measured.** Across six BC TSAs spanning **1.6 %–54.2 %** harvestable share of the gross land base,
the forest envelope overstates the **published THLB** by **1.108362×–22.260798×** — max/min
**20.084407**, mean 6.652382, sd 8.476040, **CV 1.274136**.

**No national correction factor exists.** The six-TSA area-weighted aggregate is **3.372475**
(**3.587265** on the FAIB-layer basis). Applying it would **overstate 100 Mile House by 3.0×** and
**understate Cassiar by 6.6×**. A single national scalar is not a correction; it is a different error
in every jurisdiction. The harvestable share is therefore supplied per jurisdiction, from that
jurisdiction's own land-base determination, and is never computed from national layers.

### 13.3 The six-TSA measurement

| TSA | forest envelope ÷ published THLB | published THLB ÷ GLB |
| --- | ---: | ---: |
| 23 100 Mile House | 1.108362 | 54.24 % |
| 26 Quesnel | 1.394554 | 49.09 % |
| 24 Prince George | 1.749231 (1.971067 on the FAIB-layer basis) | 34.21 % |
| 13 Kootenay Lake | 2.628379 | 13.58 % |
| 08 Fort Nelson | 10.772966 | 6.39 % |
| 04 Cassiar | 22.260798 | 1.60 % |

Distribution: min 1.108362, max 22.260798, max/min **20.084407**, mean 6.652382, sd 8.476040,
**CV 1.274136**. The measurement records both the published and the FAIB-layer THLB basis
(`tsa6_bias/report.txt`, `tsa6_bias/summary.json`); Prince George is the only TSA where the two differ
materially, and §13.9 records why.

### 13.4 The relationship is structural, not noise

- **Spearman between forest-envelope ÷ published THLB and published THLB ÷ GLB is exactly −1.000000.**
- Log-log fit: `log(ratio) = −0.352783 − 0.856688 · log(THLB/GLB)`, **R² 0.956861**.
- The envelope is a near-constant fraction of the land — **envelope ÷ GLB 0.357–0.689, CV 0.287** —
  while the published THLB is not — **0.016–0.542, CV 0.839**.

The overstatement is not measurement scatter around a correctable mean. It is a monotone function of
how much of its land a jurisdiction has determined to be harvestable.

### 13.5 The spread cannot be narrowed with national open data — 0.64 %, measured

| national screen | max/min spread | Spearman vs THLB share |
| --- | ---: | ---: |
| baseline (the §13.1 envelope) | 20.0844 | −1.000000 |
| non-merchantable species at ≥ 50 % crown closure | **19.9566** | −1.000000 |
| age ≥ 40 | 27.9659 | −1.000000 |
| age ≥ 60 | 31.2329 | −1.000000 |

The best available national screen narrows the spread by **0.64 %** (20.0844 → 19.9566). Spearman
stays **−1.000000 under every screen**. Age thresholds make it worse. No national screen reaches the
published THLB, and none is close.

### 13.6 Three structural reasons

1. **SCANFI treed already exceeds the published AFLB before any netdown.** Forest-envelope treed ÷
   published AFLB: **1.24×** (100 Mile House), **1.27×** (Fort Nelson), **1.32×** (Kootenay Lake),
   **1.32×** (Prince George), **1.34×** (Quesnel), **2.54×** (Cassiar). The disagreement is about what
   counts as productive forest — a BC inventory judgement (site index, stocking, BCLCS level 5), not a
   remote-sensing observable.
2. **The dominant deduction is legal and economic, not biophysical.** Cassiar's **62 %-of-CFLB**
   reduction is a district-drawn **Operable Corridor** coinciding with commercial timber harvest zones
   under the Dease-Liard SRMP and the Atlin Taku Land Use Plan
   (`tsa-04/04tsdp13.txt:1429-1443`), qualified by a sawlog-grade test (`:1448-1452`). Prince George's
   **500,054 ha** comes from "statistical analysis of historic practice"
   (`tsa-24/prince_george_tsa_rationale_2017.txt:1038-1040`). Fort Nelson's thresholds capture "95 % of
   all area harvested" (`tsa-08/08tsdp_17.txt:902-903`).
3. **The two largest quantified levers are not on disk.** Slope needs **MRDEM** — OGL Canada, recorded
   `accepted` at `metadata/source-inventory.csv:43`, but **streaming-only** (STAC API / WMS / COG VRT)
   and **never downloaded**. **Site index exists in no national dataset**; the kNN tar members carry no
   site-index field. And MRDEM would not touch operability: Cassiar's explicit slope deduction is
   **30,836 ha (1.2 %)** and Quesnel's is **8,071 ha**.

### 13.7 What the forest envelope may and may not be used for

| use | status | measurement |
| --- | --- | --- |
| An envelope for **where harvesting is conceivable** | **permitted** | it contains **81.6 %–92.8 %** of the published THLB in every TSA measured |
| A national screening land base for where forest is | **permitted** | §13.1, wall-to-wall |
| **Harvestable area** | **forbidden** | it is only **4.1 %–73.4 %** published THLB |
| A THLB, or any national substitute for one | **forbidden** | §3.8, `planning/forest-sector-evidence-v2.md:37-39` |
| An input to a supply number | **only with a jurisdiction-supplied harvestable share** | §13.2 |

### 13.8 Data gaps that no national layering closes

- **No national DEM on disk.** MRDEM is `accepted` but streaming-only and never downloaded
  (`metadata/source-inventory.csv:43`). There is no national slope screen.
- **No site index in any national dataset**; the kNN tar members carry no site-index field.
- **`data/raw/nrwn/` is the National Railway Network, not a watershed layer** (`LICENSE.txt`;
  `metadata/source-inventory.csv:29`, theme `transport`). **Riparian buffers are not derivable
  nationally from anything on disk.**
- **The operable mask lacks the roads that matter.** `data/derived/ws4/operable-mask/OPERABLE_MASK.md`
  is built on a 10 km public-NRN distance, and `:56` concedes resource/industrial roads are absent —
  exactly the roads Cassiar's Operable Corridor is drawn around.
- **Western hemlock, western redcedar and subalpine fir are not separable** from the ten SCANFI
  species-closure layers.
- **Fort Nelson's published non-merchantable deduction is 3,444,798 ha**, but black spruce + tamarack +
  broadleaf at ≥ 50 % crown closure removes only **266,600 ha** — because SCANFI classes 5/6/7 already
  absorb black spruce bog, sparse treed and low-productivity stands that BC classifies as
  non-productive.
- **Kootenay Lake's rationale lists "Inoperable and uneconomic areas, and isolated THLB", "Deciduous
  forest", "Low productivity sites" and "Under-utilized stands" with no hectare figure anywhere**
  (`tsa-13/13ts_ra_2024.txt:610-614`).
- **The FAIB geodatabase carries no netdown-reason attribute.** The layer schema is `id`, `tsa_number`,
  `tsa_number_description`, `thlb_fact`, `aflb_fact`, `area_ha`, `thlb_area_ha`, `aflb_ha`,
  `project_name`, `tsr_report_year`, `notes`, `is_active`, `retirement_date`, `thlb_version_id` —
  facts and areas only, no deduction reasons.
- **Deductions are non-additive**, and three rationales say so: `tsa-13/13ts_ra_2024.txt:440-444`,
  `tsa-23/100_mile_house_tsa_rationale.txt:652-654`, `tsa-04/04tsdp13.txt:481`.

### 13.9 Vintage caveats

- **Prince George's FAIB layer is 345,550 ha smaller than the TSR-published THLB** — layer
  `thlb_area_ha` 2,724,750.629 ha against published 3,070,301 ha
  (`tsa-24/prince_george_tsa_rationale_2017.txt:970`). This is the one TSA where the two bases of
  §13.3 disagree materially, and it is a vintage difference, not a measurement error.
- **TSA 08's `aflb_fact` is null in all 266,147 rows** (719,534 ha), so the FAIB layer supplies no
  AFLB for Fort Nelson; the layer `aflb_ha` sum is 0.000.
- **TSA 04's layer `aflb_ha` equals its full polygon area** (3,023,269.485 ha = polygon area), so it is
  **not an AFLB** and must not be read as one.

### 13.10 What the national model can and cannot deliver

**It can deliver**, nationally and wall-to-wall: where forest is; where forest is outside protected
and conserved areas and outside the Map of Forest Management exclusion classes; and an envelope inside
which harvesting is conceivable, containing 81.6 %–92.8 % of the published THLB in every TSA measured.

**It cannot deliver**: harvestable area; a THLB of any kind; a national correction factor; a national
slope, site-index, riparian or operability netdown; or any hectare figure comparable to a jurisdiction's
own land-base determination. Those come from the jurisdiction, as an input.

**The envelope is not a land base.** Anyone reading a national figure from this model must be able to
see the jurisdiction-supplied harvestable share beside it, or the number is not a supply number.

### 13.11 The national measurement across all 3,345 built tiles

Recorded 2026-12-14. Evidence: `notes/reports/ws4-national-envelope/` — `REPORT.md`, the aggregate
`report.json`, the per-tile-derived `low_envelope_summary.json`, the measurement scripts and
`run_manifest.json`. Every area is **EPSG:6931** equal-area, checked against ESRI:102001 to a maximum
relative difference of **3.08e-8** over all 3,345 tiles (`report.json:1274`).

**The national forest envelope is 319,834,869 ha out of 428,917,052 ha treed — a share of 0.746** —
measured over 706,204,316 ha of subcell ground on **all 3,345 built tiles, zero failures**, in 710 s
on 36 workers (`report.json:1269,1320,1310,1271,1543-1544`; `run_manifest.json:1`). Excluded:
**109,082,182 ha** (`report.json:1270`) — 10,690,653 ha CPCAD only, 586,344 ha MF class 20 only,
50,143,332 ha MF classes 31/32/33/40/50 only, 47,661,854 ha both. Flagged but not gated: MF class 13
on 146,428,995 ha of treed. Diagnostics: class 11 on 157,911,649 ha, class 12 on 19,763,708 ha
(`report.json:1262,1258,1260`). The measurement is validated: the exclusion partition closes to
5.8e-11 ha, the pixel-count partition is exact on every tile, the rebuilt window equals the committed
`raster_window` with 0 mismatches, and `shapely.contains_xy` disagrees on 85 of 278,104,958 sampled
centres (`notes/reports/ws4-national-envelope/REPORT.md` §7).

| | M ha | env ÷ treed |
| --- | ---: | ---: |
| QC | 61.96 | 0.750 |
| ON | 53.97 | 0.797 |
| BC | 49.05 | 0.714 |
| NT | 33.24 | 0.730 |
| AB | 27.36 | 0.688 |
| MB | 23.93 | 0.686 |
| YT | 23.01 | 0.836 |
| SK | 21.82 | 0.813 |
| NL | 21.75 | 0.906 |
| NB | 2.48 | 0.378 |
| NS | 1.26 | 0.275 |
| PE | 0.0014 | 0.005 |

**The envelope gets larger as it gets less informative.** Share by latitude band: **< 50 °N 0.649,
50–55 °N 0.761, 55–60 °N 0.790, 60–65 °N 0.824, 65–70 °N 0.631** (`report.json:319,57,125,191,251`).
Both territories sit above BC's 0.714 — YT **0.836**, NT **0.730** — and NL is highest at **0.906**.
Over the same bands the class-11 diagnostic, long-term Crown timber dispositions, falls from
**61.5 % of treed below 50 °N to 1.9 % above 65 °N** (`report.json:269,329,209,261`).

**Class 13 in the north.** In NT and YT, **69–72 % of treed is MF class 13** — "Lands with no current
Crown timber dispositions" — NT 72.25 %, YT 68.94 % (`report.json:794,806,1123,1135`). Class 13 is a
**flag, not a gate** (§13.1), so it is not subtracted, and the northern envelope is therefore mostly
forest that nobody has allocated. **The envelope is largest exactly where it is least informative as
a harvest proxy.** A large envelope in the territories says nothing about where harvesting is
conceivable, which is the same structure §13.4 found from the other direction.

**Where it collapses, it is correct.** PE at 0.005 because 85.7 % of its treed is MF class 50,
privately owned (`report.json:915,934`). 335 tiles — 10.0 % of the corpus — sit below 0.05, holding
17.65 M ha treed but 0.19 M ha of envelope, of which 8.81 M ha is MF class 20 (protected) and 6.08 M ha
is class 50 (private) (`low_envelope_summary.json:3424,3426,69,67,68`).

**Known defect, recorded not corrected — the committed tile areas are conformal, not ground areas.**
The committed `subcell_geometry_area_ha` and the tile model's "250,000 ha" are EPSG:3978 shoelace
areas (`workflows/ws4_instances/build_scanfi_tiled_30m.py:97,376-392`), and EPSG:3978 is a Lambert
**Conformal** Conic. **Nationally the equal-area total is 706,203,672 ha against the committed
683,627,130 ha — 3.3 % larger** (`report.json:1315,1263`). A nominal "50 km" subcell is 264,513 ha of
ground at 68.4 °N in YT and 240,436 ha in NS, and the extremes over the 2,111 full subcells run from
239,766 ha to 266,002 ha (`low_envelope_summary.json:3499-3514,3517-3524`). The native 0.09 ha/pixel
constant is the same defect at pixel scale: equal-area ÷ native runs from **0.967 in NS — 3.3 % low**
to **1.062 in YT — 6.2 % high** (`report.json:1371,1419`). Every area in the tile corpus that derives
from those fields inherits the conformal basis; **the committed tiles are not modified and no
committed number is silently corrected**.

The total above is a **twelve-jurisdiction** total. Nunavut is entirely unbuilt — 203 candidate nodes,
24.9 M ha, all zero-harvest skips — and is a coverage gap, not a result
(`notes/reports/ws4-national-envelope/REPORT.md` §11).

### 13.12 The first tile run on the national envelope — `E6|BC|S22`

Recorded 2026-12-14. Evidence: `notes/reports/ws4-tile-e6-bc-s22-envelope/` — `REPORT.md`, the
`forestmodel.xml` recipe, the build / derive / verdict scripts, and the small JSON reports.
Citations below are `<file>:<line>` relative to that directory unless the path is absolute.

**The national logic has now driven a real ws4 instance end to end.** Tile `E6|BC|S22`, TSA 13
(Kootenay Lake), was built and simulated on the **national forest envelope** with a
jurisdiction-supplied harvestable share — the first tile run on the national logic rather than a
BC-only layer. All five lane steps exit 0 (`lane_run.log:1-5`), every step status is `ok`
(`verdict_envelope_tsa13_share.json:16-22`), ws4 0.2.0
(`verdict_envelope_tsa13_share.json:50`). The seed is feasible
(`verdict_envelope_tsa13_share.json:65`) and **20/20 periods are met** by the simulator and by report
status, with `[]` short (`verdict_envelope_tsa13_share.json:255-260`). Realized harvest from the
simulator is 25,838,042.904863 m³ across 39,486 scheduled blocks
(`verdict_envelope_tsa13_share.json:127,69`).

**The validation against the published land base is 0.08 %.** The tile envelope is
104,024.40484130858 ha (`envelope_landbase_report.json:60`) and the TSA 13 harvestable share is
0.3804626084798882 (`derivation_envelope_tsa13_share.json:14`); the product is 39,577.39641149218 ha
(`derivation_envelope_tsa13_share.json:27`) against the FAIB-THLB managed contributing area of
39,304.627045 ha — **+0.694 %** (`derivation_envelope_tsa13_share.json:62,66`). On the fragment
universe the model's own managed contributing area is **39,336.0025246925 ha, +0.080 %** against
FAIB (`fragments_report.json:49`; `derivation_envelope_tsa13_share.json:30`).

**The two-land-base comparison exposes the uniformity weakness in the numbers.** Against the same
tile on FAIB, the managed contributing area agrees (0.08 %) and the periods met agree, but the
managed **footprint** is 2.27× (103,389.930174 ha against 45,512.55 ha), the target is 8.1 % lower
(129,183.613310 against 140,559.871005 m³/yr), standing volume per contributing hectare is 314.76
against 283.65 (`verdict_envelope_tsa13_share.json:11`), and 2.9× more blocks are scheduled (39,486
against 13,527). The cause is that the envelope discounts every pixel by the same 38 % while FAIB's
fractional `thlb_fact` concentrates harvestability in a smaller footprint. The caveat is stated in
the artifact (`derivation_envelope_tsa13_share.json:20`), in `fragments_report.json:32`, and in the
`LANDBASE_SOURCE` string on all 1,713,225 fragment rows
(`build_envelope_fragments_and_recipe.py:67-82,137`; `fragments_report.json:37,78`). FAIB-side
figures are scratch, not committed: `/tmp/opencode/tsa13-tile-bc/fragments_report.json:51,53-54`,
`/tmp/opencode/tsa13-tile-bc/verdict.stdout.json:8,69`.

**The reproducibility tolerance is recorded, not hidden.** The committed national artifact is
**not** bit-reproducible across processes: re-running the national code gives 104,024.40484130858 ha
against the committed 104,024.40485185548 ha
(`national_reproduce_probe.stdout.txt:10`; `envelope_landbase_report.json:151`). The per-pixel
four-corner shoelace is evaluated on coordinates of order 1e7 m, so its granularity is ~1.5e-3 m²
per pixel and a one-ULP corner difference moves a pixel by ~1e-2 m²
(`build_envelope_landbase.py:72-75,391-394`). The tolerance is the national run's own 1e-4 ha, which
cannot hide a 0.09 ha pixel (`envelope_landbase_report.json:163`). **The artifact is reproducible to
a tolerance, not to the bit**, while every pixel count is exact
(`envelope_landbase_report.json:164`).

**What this proves, and what it does not.** This proves the national logic can drive a ws4 instance.
It does **not** prove the envelope is a harvestable land base — the envelope is never a THLB and
never harvestable area (§13.7; `envelope_landbase_report.json:6-8`; `fragments_report.json:5-6`). It
gives **no supply number**: the target is an allocation of a published AAC, not a supply estimate
(`derivation_envelope_tsa13_share.json:8-10,71`). And the harvestable share came from BC's published
THLB (`derivation_envelope_tsa13_share.json:16-17`), which is **exactly the input that does not exist
for the other twelve jurisdictions** (`derivation_envelope_tsa13_share.json:74`;
`harvestable_share.py:19-21`). This run is the jurisdiction-supplied-share case, and it is the only
case for which a share is currently available.

### 13.13 The uniform share is bounded — value cancels, uniformity does not

Recorded 2026-12-14. Evidence: `notes/reports/ws4-uniform-share-bound/` — `REPORT.md`, `bound.py`,
`bound.json`, `partitions.py`, `partitions.json`. Citations below are `<file>:<line>` relative to that
directory unless the path is absolute. Both scripts re-run to byte-identical JSON.

**The bound.** §13.12 states that the harvestable share cancels in the allocation. That is true of the
share's **value** and incomplete as stated: **the share's uniformity does not cancel.** The
cancellation holds only because the *same* share appears in numerator and denominator
(`tile_harvestable_ha = tile_envelope_ha × share`, `TSA_harvestable_ha = TSA_envelope_ha × share`).
Replace the uniform share with each tile's own true local share and the cancellation breaks, because
the allocation becomes `AAC × tile_THLB / TSA_THLB` instead of
`AAC × tile_envelope / TSA_envelope` (`bound.py:183-190`). A correction section is appended to
`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md` §12; no number in that report is changed.

**The cancellation proof.** Re-deriving the §13.12 target with the share deliberately corrupted to
×0.5, ×0.75, ×1.25 and ×2.0 gives **129,183.61330983613 m³/yr in every case** — the target does not
move across a 4× range, because the denominator (published THLB 168,501.0 ha) **is** TSA envelope ×
share by construction (`bound.json:77-100`, `:70`).

**The per-tile share varies 8.06× across the TSA.** True share = FAIB THLB ÷ envelope, measured per
tile in EPSG:3005 and clipped to TSA 13, over the 14 Kootenay Lake tiles (`bound.json:107-332`).
Totals: treed 892,109.21 ha, envelope 442,884.52 ha, THLB 168,414.74 ha
(`bound.json:35,26,34`); the area-weighted share is **0.380268** (`bound.json:25`).

| population | count | min | max | max/min | mean | std | CV |
|---|---:|---:|---:|---:|---:|---:|---:|
| tiles with THLB > 0 | 12 | 0.099575 | 0.802922 | **8.0635** | 0.42079 | 0.25337 | 0.60214 |
| all tiles with envelope | 13 | 0.0000 | 0.8029 | — | 0.38842 | 0.26920 | 0.69306 |

`bound.json:364-377` and `bound.json:350-362`. Extrema are `F6|BC|S32` at 0.099575 and `E6|BC|S13` at
0.802922 (`bound.json:314,122`).

**Per-tile uncertainty is −53 % / +282 %.** Against the uniform 0.3804626084798882 the per-tile error
runs from **−15,300.9 ha to +9,219.5 ha**, i.e. **−52.6 % to +282.1 %** of true contributing area
(`bound.json:158,238,111,303`). The uniform share also **invents +1,143.1 ha** in `F6|BC|S33`, whose
true harvestable area is zero (`bound.json:318,327`). Net error is **+86.26 ha = +0.0512 %**
(`bound.json:29`); **gross misallocation is 50,063.65 ha = 29.73 % of the true THLB**
(`bound.json:31,27`). **8 of 14 tiles are off by more than 25 %**, carrying **36.8 %** of the envelope
and **36.0 %** of the THLB (`bound.json:334-348`).

**Aggregate misallocation is 29.7 % of the AAC.** The sum of absolute per-tile allocation errors is
**163,411.5 m³/yr — 29.7 % of the 550,000 m³/yr AAC** (`bound.json:30,68`). The total is unchanged —
550,000.0 m³/yr uniform against 549,718.4 m³/yr true, the 0.05 % shortfall being the 86.26 ha
rasterised-THLB coverage gap (`bound.json:33,32,29`). What changes is **which tile** receives the
volume. The 8.1 % target gap §13.12 reports for `E6|BC|S22` is exactly this: the tile's share ratio
0.414279 / 0.380463 = **1.0889**, whose reciprocal 0.918373 is −8.1627 %
(`bound.json:154,384,144,143`).

**No finer share can be computed nationally** (`partitions.json`, `partitions.py`):

| granularity | national? | splits these 14 tiles? | verdict |
|---|---|---|---|
| per RSYC tile | yes — 385 published-model tiles (`data/raw/national/rsyc/CONTENTS.md:21`), 454 built in BC (`partitions.json:3`) | it **is** the 14-tile unit | the natural unit, and the only one at which the share was measured |
| per ecoprovince | yes — 36 features (`partitions.json:234`) | **no — all 14 are 100 % Columbia Montane Cordillera** (`partitions.json:238-337`) | would change nothing |
| per ecoregion | yes — 138 features (`partitions.json:339`) | barely — 6 of 14 are a single ecoregion at 100 %, 2 more exceed 99 %, and only **4 distinct ecoregions** occur across all 14 (`partitions.json:343-487`) | cannot represent an 8.06× spread |
| per ecodistrict | yes — 672 features (`partitions.json:9`), already in the national pipeline | yes — **1 to 5 per tile** (`partitions.json:13-231`) | the finest national partition, but a **curve-composition frame**, and **no ecodistrict THLB exists** |
| per landscape unit | **no — BC only** | n/a | not a national partition; no landscape-unit raster exists anywhere in this repository |

Caveats: `RSYC_ecostrat.gpkg` layers "contain the **forested** ecozones used by RSYC"
(`data/raw/national/rsyc/CONTENTS.md:29-31`), so they are a partial partition; `RSYC_tiles.gpkg` holds
"the tiles with published models, not the full 649-tile source grid"
(`data/raw/national/rsyc/CONTENTS.md:28-29`). The only source of a share at any granularity is BC's
FAIB THLB, which is **Access Only, not OGL** — "A licence/redistribution review is required before
publishing raw or derived extracts"
(`/srv/shared-data/gep/ws4/spatial-thlb/SOURCE_METADATA.md:41-43`). The other twelve jurisdictions
publish no THLB at all (§13.12; `harvestable_share.py:19-21`).

**Decision — keep the uniform share, with the bound attached.** The uniform share is **fit at TSA
aggregate and unfit as a per-tile statement**. It is kept because it is the only share that exists for
thirteen of fourteen jurisdictions, and at the TSA aggregate it is correct to +0.0512 %
(`bound.json:29`). The bound travels with it: **−53 % / +282 %** per-tile uncertainty and **29.7 %**
aggregate misallocation. Two rules follow, and both are prohibitions:

1. **Any per-tile harvestable-area or per-tile allocated-volume figure from an envelope run is a TSA
   average applied locally, and must not be labelled a local harvestable area.** The envelope is never
   a THLB and never harvestable area (§13.7; `bound.py:14-15`).
2. **A per-hectare or per-block readout from an envelope run is not comparable to a THLB run.** At the
   same contributing area the envelope footprint is **2.2717×** larger (`bound.json:75`), which
   inflates standing volume per contributing hectare by **11.0 %** — **314.75** against **283.65** —
   and schedules **2.9191×** the blocks
   (`notes/reports/ws4-tile-e6-bc-s22-envelope/REPORT.md:247-253,266`).

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

### 13.14 A non-BC harvestable share is obtainable — from the plans, for four units

Recorded 2026-12-14. Evidence: `notes/reports/ws4-non-bc-harvestable-share/` — `REPORT.md`, the four
per-unit payloads in `results/`, `report.json`, the whole-polygon and coverage-gap payloads, the
measurement scripts and `download_manifest.txt`. Citations below are `<file>:<line>` relative to that
directory unless the path is absolute. The companion negative result is unchanged and is not
retracted: neither provincial FMU layer carries a land-base attribute
(`notes/reports/ws4-non-bc-landbase-attempt/REPORT.md:29,81`).

**The route exists.** A harvestable share is obtainable for a non-BC jurisdiction, for four units,
from open publicly-downloadable forest management plan documents — no login, no approval gate
(`REPORT.md:31`; `download_manifest.txt:6-7,10-17`).

| unit | land base (ha) | envelope (ha) | share |
| --- | ---: | ---: | ---: |
| Ontario Kenora (MU 644) | 503,771 | 543,357.09 | **0.927145** |
| Ontario Whiskey Jack (MU 490) | 196,134 | 767,884.55 | **0.255421** |
| Manitoba FMU 801 | 739,634 | 1,065,786.50 | **0.693980** |
| Manitoba FMU 67 | 484,167 | 1,105,803.09 | **0.437842** |

(`report.json:302,295,338`; `:196,189,234`; `:100,93,118`; `:45,38,62`.)

**The numerator is each plan's own available-for-harvest area** — the closest published analogue of
BC's THLB, in hectares, quoted with page and table: Kenora plan text printed p.27 and Table FMP-3
"Page 3 of 3"; Whiskey Jack plan text printed p.27 and Table FMP-3 "Page 5 of 20"; Manitoba FML 2
Part 2 Table 10.1 printed p.11, defined at §10.1.2.1.3 (`REPORT.md:109-204`). Broader published
figures are recorded alongside every numerator and are not used.

**The sanity constraint that validates the numerator choice.** A land base is drawn from inside the
forest envelope and cannot exceed it, so every candidate numerator is divided by the unit's own
envelope and must land at or below 1. All four chosen numerators pass (`report.json:2`), and every
figure one step broader fails: Kenora managed Crown productive 577,234 ha → **1.0623**, Kenora total
production forest 561,662.9 ha → **1.0337**, Kenora total Crown 1,137,020.3 ha → **2.0926**, FMU 801
Table 10.1 "Total Area" 1,077,704 ha → **1.0112**
(`report.json:257-261,277-281,252-256,75-79`; `REPORT.md:262-296`). Three of the four shares also sit
inside BC's measured THLB÷envelope span 0.0449–0.9022; Kenora is 0.0249 above the top, which
decomposes into the plan's inventory and the envelope disagreeing about the same managed Crown
productive area by 5.87 % — an inventory-agreement question, not a footprint error
(`REPORT.md:228-261`).

**The scale limit.** The route is reproducible as a *procedure*, not at scale without hand work.
Ontario holds 39 FMU polygons, 34 of them carrying a licence number, each unit's land base in its own
FMP tables hosted by the holder or its consultant; the Ontario Data Catalogue offers no
machine-readable substitute — its FRI summary CSV carries only `GIS_Ha` (≈ polygon area) and `CFHa`,
a Crown *forest* area that is undefined in the published file and is 3.74× the correct share for
Whiskey Jack. Manitoba holds 62 distinct FMU codes; FML 2's Table 10.1 yields 12 land-base rows from
one table (11 non-zero), FML 3 covers FMUs 10, 11 and 13 and its plan reports Crown, private and
First Nations areas rather than an operable land base (that document is not on disk in this work),
and the remaining 49 codes carry no licence value. A national table is therefore **of the order of a
hundred document extractions** (`REPORT.md:447-495`).

**The caveat that matters more than the count.** Ontario's "area of managed Crown forest available
for timber production", Manitoba's "Managed (operable) Area in the forest model" — a net down plus a
50 m³/ha minimum harvest yield — and BC's THLB are three different constructs. **A national share
table assembled this way is a patchwork unless each numerator is audited against its own plan's
definition**, which is what the exceeds-the-envelope check automates; the check is necessary and not
sufficient, because it does not catch Ontario's `CFHa` (`REPORT.md:496-513`).

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

### 13.15 No operability scaling factor is justified across four provinces

Recorded 2026-12-15. Evidence: `notes/reports/ws4-operability-synthesis/` — `REPORT.md`, the assembled
unit table `units.csv` / `units.json`, `results.json`, `verification.txt`, `citations.json`,
`envelope_bound.json`, the five scripts and `download_manifest.txt`. Citations below are
`<file>:<line>` relative to that directory unless the path is absolute.

**The architecture is unchanged.** The forest envelope is reported as an envelope and the operable
area stays a per-jurisdiction input. **No operability scaling factor is justified — not national, not
province-wise, not definition-aware** (`REPORT.md:47-55`). Nothing in §13.1–§13.14 changes.

**The sample.** **147 units across four provinces** — Ontario 39 FMUs, Quebec 54 units, Manitoba 17
FMUs, BC 37 TSAs (`verification.txt:4-26`). Each numerator is the unit's own jurisdiction-published
figure in hectares; each denominator is the national envelope inside the unit polygon. The forest
envelope is **never** harvestable area and is **never** a THLB (§13.7). `ratio = figure ÷ envelope`
is exact for all 147 rows (`verification.txt:34-36`).

**A national factor errs by tens of millions of hectares per province, in opposite directions.** With
k = Σfigure/Σenvelope = **0.59232** (`results.json:446`):

| province | actual (ha) | k × envelope (ha) | error (ha) | error (% of actual) |
| --- | ---: | ---: | ---: | ---: |
| BC | 17,398,935.3 | 29,080,095.4 | **+11,681,160.1** | **+67.1 %** |
| Ontario | 24,754,664.5 | 17,156,334.8 | **−7,598,329.7** | **−30.7 %** |
| Quebec | 20,549,128.2 | 16,101,032.4 | **−4,448,095.8** | **−21.6 %** |
| Manitoba | 3,383,167.0 | 3,748,432.4 | **+365,265.4** | **+10.8 %** |
| **four provinces** | 66,085,895.0 | 66,085,895.0 | **0.0** | **0.0 %** |

(`results.json:906-932`.) The four-province total balances only because the errors cancel. The
unweighted k = **0.42639** is worse everywhere and puts the total itself off by **−18,512,920 ha
(−28.01 %)** (`results.json:444,964-965`).

**The provinces are not the same population.** One-way ANOVA **F(3,143) = 46.447, p = 5.10e-21,
η² = 0.4935**; Welch **F(3,53.24) = 45.499, p = 1.02e-14**; Kruskal-Wallis **H = 73.226, df = 3,
p = 8.70e-16, ε² = 0.5015**; Levene **F = 10.567, p = 2.55e-06**, so the classic F is not strictly
valid and **Welch is the honest one** (`results.json:138-156`). Province alone explains **49.4 %** of
the variance in the ratio (`results.json:142,415`). On the **145** units that survived the
exceeds-the-envelope check the result is unchanged: **F(3,141) = 48.194, p = 1.68e-21**
(`results.json:159-162`).

**The relationship is not proportional.** Pooled log-log **b = 0.90846** (SE **0.04475**), 95 % CI
**[0.8200, 0.9969]**, **t = −2.045, p = 0.0426** against b = 1 (`results.json:479-491`).
Sub-proportional means a constant k over-predicts exactly the large units that dominate a national
total. Within provinces: Ontario **b = 1.0006 (p = 0.9908)** — the only genuinely proportional
province; Quebec **b = 1.0806 (p = 0.0072)**; Manitoba **b = 0.8666 (p = 0.2669)**; BC
**b = 0.8505 (p = 0.2530)** with R² of only **0.555** (`results.json:571-597`).

**A province-wise factor is better and still not good enough.** Ontario **k = 0.85465**, ratio/k
**0.9007–1.1007** at p10–p90, CV **0.142** — defensible on its own terms. Quebec **k = 0.75595**,
**0.7357–1.2038**. Manitoba **k = 0.53460**, **0.5300–1.6858**. BC **k = 0.35439**,
**0.4387–1.9449** — wrong by a factor of 2.2 between the 10th and 90th percentile, and BC's
**20.08×** ratio spread is not a factor with noise (`results.json:710,720-721,15`; `:725,735-736,28`;
`:740,750-751,41`; `:755,765-766,54`; `:45,51`).

**The finding that settles it — the overlay would carry no information about harvest.** Quebec has
the solved harvest schedule and the AAC, so intensity = AAC m³/yr ÷ theme-8 INC ha, **n = 42**
(`results.json:1187-1188`). The ratio explains **0.4 %** of its variance (**R² = 0.0044,
p = 0.6747**; Pearson **r = 0.0667**, Spearman **ρ = 0.0275**). Adding the ratio to the envelope adds
nothing: **F(1,39) = 0.4742, p = 0.4951**; the envelope alone does marginally better
(**R² = 0.0537**) and still nothing (`results.json:1203,1206,1211,1214,1219,1224-1227,1246,1248`).
The solved schedule tells the same story: scheduled harvest fraction of INC per year is not predicted
by the ratio (**R² = 0.0176, p = 0.3901**, `results.json:1260,1282,1284`). **The envelope predicts
where the forest is. It does not predict how hard it is cut.**

**The envelope is not a bounding land base.** Two of 54 Quebec units publish an operable area larger
than the envelope — QC-08751 at **1.1151** and QC-09352 at **1.1526** (`verification.txt:28-32`). In
BC, BC-18 at **0.7218** and BC-23 at **0.9022** are TSAs whose `thlb_fact` is partially null, with
upper bounds **1.043** and **1.104** (`envelope_bound.json:27-63`). An overlay that can exceed its
own envelope is not a scaling of the envelope; it is a second, independent land base.

**Definition cannot be separated from province in this data.** Definition is nested inside province
for Ontario, Quebec and BC (`verification.txt:40-53`). Manitoba is the only province with more than
one construct, and its usable contrast — wood-supply netdown (**n = 5**, median **0.6866**) against
FML 2 "Managed Area" (**n = 12**, median **0.3915**), Mann-Whitney **U = 49, p = 0.0485**,
rank-biserial **0.633** — is itself confounded with forest section; the 4-level test inside Manitoba
is not significant (**H = 4.252, df = 3, p = 0.2355**, cells of n = **3, 1, 1, 12**)
(`results.json:400-402,406-412`; `units.csv:95-111`).

**The coverage limit.** 147 units, four provinces, **34.88 %** of the national envelope: measured
units' envelopes total **111,571,615 ha** against a national **319,834,869 ha**
(`results.json:57,1294,1296-1297`). **130,924,382 ha — 40.93 % — sits in provinces with no
operable-area measurement at all**: AB 27.36 M, NT 33.24 M, YT 23.01 M, SK 21.82 M, NL 21.75 M,
NB 2.48 M, NS 1.26 M, PE 0.0014 M (`results.json:1299-1313`). Inside the four measured provinces the
units are partial — Ontario's 39 FMUs cover **53.7 %** of Ontario's envelope, Quebec's 54 units
**43.9 %**, Manitoba's 17 FMUs **26.4 %**, and only BC's 37 TSAs are complete
(`results.json:1316-1319`). **The negative result is robust to that gap — it comes from data that
does exist. The reverse is not true: nothing here licenses any factor for the unmeasured 65 %.**

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

### 13.16 The productivity-weighted allocation — implemented, measured, does not fix the bias

Recorded 2026-12-15. Evidence: `notes/reports/ws4-productivity-allocation/` — `REPORT.md`, the
per-curve CMAI table `cmai_38.json`, the per-tile supply table `supply_38.json`, the per-TSA
allocation `allocation_pw.json` with its two scaled runs, `comparison.json`, `scale_test.json`,
`overallocation.json`, `run_verification.json`, the curve and area verification artifacts
`curve_source_check.json` / `area_check.json`, the lane summary `lane_runs_20261215T054000Z.json`
and the scripts. Citations below are `<file>:<line>` relative to that directory unless the path is
absolute.

**The weighting was implemented and measured, and the result is negative: it did not break the
sustainability correlation.** Replacing the area-share allocation with one proportional to each
tile's share of its TSA's *sustainable supply* moves the correlation of standing-stock margin with
target ÷ sustainable supply from **−0.9295 to −0.9303** over the same 38 tiles and the same supply
denominator (`comparison.json:14,28`). Tiles meeting target stay at **34**; tiles holding the 70 %
floor go **16 → 17**; tiles satisfying the seed's `feasible` rule go **15 → 17**; the spread of
target ÷ supply goes **0.2138 / 0.5740 / 1.3872 → 0.2097 / 0.5953 / 1.5519**; tiles above 1 go
**3 → 4** (`comparison.json:6,20`; `:7,21`; `:8,22`; `:10,24`; `:13,27`).

**Why.** The correlation is **between-TSA, not within-TSA**. The weighting only redistributes a
TSA's own cut among its tiles; it cannot change how much that TSA was allocated. **Four TSAs have
a published AAC larger than their entire sustainable supply** — Fort Nelson **1.5519×**, Pacific
**1.4527×**, Nass **1.2609×**, Sunshine Coast **1.0132×**
(`allocation_pw.json:139,607,589,535`). **64 of 454 tiles** sit above target ÷ supply = 1 under the
weighting and **65** do under the area share (`overallocation.json:40,41`); **34** of them lie
wholly inside one over-allocated TSA, so their ratio equals that TSA's AAC ÷ supply exactly and is
above 1 **whatever the within-TSA distribution** (`overallocation.json:78`). No within-TSA
reallocation can fix that.

**The reallocation did do what it was designed to do.** It equalises the harvest fraction inside a
TSA. `M6-BC-S22` got *worse* precisely because it is richer than its TSA — **3.2605** against Fort
Nelson's **2.7386 m³/ha/yr** (`overallocation.json:151,149`), rank **4 of 34** Fort Nelson tiles, not
the richest (`overallocation.json:152`). One tile newly fails (`G3-BC-S31`, target ÷ supply
**0.9630 → 1.0092**, periods met **20/20 → 11/20**) and one newly meets its target (`O2-BC-S33`,
periods met **19/20 → 20/20**) (`comparison.json:478,498,480,500`; `:1624,1644`). One newly holds
the floor (`I3-BC-S13`, margin **−7.825 % → +6.356 %**); no tile lost it (`comparison.json:923,943`).

**The finding that matters more — the curves.** **All 95 curve keys have their CMAI age below the
40-year minimum harvest age, and the highest CMAI over all 95 is 34 years**
(`run_verification.json:15,16`). CMAI-age distribution: age 2 → 26 curves, 8 → 22, 12 → 14, 13 → 7,
24 → 18, 25 → 7, 34 → 1 (`run_verification.json:17`). A conifer curve culminating at age 2 is not a
biological growth curve, so the rotation is set entirely by the floor, the yield is **not** the
maximum sustained yield, and the whole sustainable-supply calculation rests on curves whose shape is
not credible. Example: `rsyc_volume_national_tile_coniferous_e6` — CMAI age **2**, MAI
**10.8134 m³/ha/yr**, rotation **40**, V(40) **278.783 m³/ha** (`cmai_38.json:31,33`).

**The scale test separates the two results.** Scaling every curve's volume by 2.0 and by 0.5 changes
**no tile target at all — 0.0 m³/yr across all 454 tiles** — because a constant multiplier cancels in
`piece_supply / TSA_supply` and leaves the CMAI age and the rotation untouched
(`scale_test.json:11,13`; `overallocation.json:190,203,216`). Total BC supply moves **77.34 M →
154.68 M → 38.67 M m³/yr** (`overallocation.json:188,201,214`). So the *relative* result — that
productivity weighting removes the poor-tile penalty inside a TSA — is **robust to the curve
problem**. **The over-allocation diagnosis is not, and this must travel with the result.**
`AAC ÷ supply` is an absolute-level statement: at curve scale 2.0 **no** TSA is over-allocated and
**0 of 454** tiles exceed 1.0; at scale 0.5 **25 TSAs and 297 tiles** do
(`overallocation.json:218,219`). "Fort Nelson, Pacific, Nass and Sunshine Coast cannot carry their
published AAC" is a statement about **these curves' absolute level**, not about British Columbia.

**Verification.** **276/276** compiled-vs-committed curve comparisons identical
(`run_verification.json:7`); **138/138** per-curve area comparisons within tolerance, worst
**7.276e-12 ha**, worst tile total **2.910e-11 ha** (`run_verification.json:31,33,36`);
allocation-path supply vs compiled-dataset supply over the 38 tiles, worst relative difference
**3.325e-16** (`run_verification.json:45`); **454/454** tile extractions, **0** failures
(`run_verification.json:52,58`); **38/38** lanes completed all five steps, **37/38** full drivers
exit 0 (`run_verification.json:72,68`). Allocated total **44,372,144.00000004 m³/yr** against the sum
of the 37 published AACs **44,372,144.0**, difference **3.725290298461914e-08 m³/yr** — float
summation order over 454 tile totals (`allocation_pw.json:32328,32327,32329`). **No target was
tuned.**

**The verdict tolerance fired again.** `F5-BC-S33` exited 1 at the verdict: `account_values.csv`
and `product_values.csv` disagree by **1.7024576663970947e-06 m³** on a **3,249,602.6 m³** period —
a **relative difference of 5.239e-13** against the fixed verdict's **1e-6 m³ absolute** tolerance
(`run_verification.json:88,92,93,95,89`). It was not loosened; its figures are reported from the
simulator and flagged `verdict_verified: false` (`comparison.json:330`), and its lane is
hash-recorded and complete.

**The honest conclusion.** The productivity weighting is the right fix for the wrong problem. The
real problem is that the harvestable land base per TSA is a jurisdiction input taken at face value
while the growth model underneath is national and its level is unknown by a factor of two or more.
**Until the curve level is pinned against something BC publishes, no allocation scheme can be
validated.** The forest envelope is **never** harvestable area and is **never** a THLB (§13.7).

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.
