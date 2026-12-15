# P10 — the productivity-weighted allocation: implemented, measured, does not fix the sustainability bias

| field | value |
| --- | --- |
| Task | P10, national estate supply grade — replace the area-share allocation with a productivity-weighted one and measure whether it removes the sustainability bias |
| Branch | `feature/p10-national-estate-supply-grade` |
| Land base | national forest envelope + the per-TSA jurisdiction-supplied harvestable share |
| Scope | 454 BC tiles allocated over 37 TSAs; 38 lanes run end to end |
| Status | **negative result** — the weighting is implemented, measured, and does not break the correlation |
| Evidence label | `model_estimate`; a screening proxy, **not** a supply figure, **not** an AAC and **not** policy grade |

> **Citation convention.** `file:line` without a prefix is relative to **this directory**
> (`notes/reports/ws4-productivity-allocation/`). Paths that name another directory or an
> absolute scratch location are written out in full.

The envelope is **not** a THLB and **not** harvestable area. The targets are allocations of
BC's published per-TSA allowable annual cuts, not supply estimates.

---

## HEADLINE — the negative result

**The productivity-weighted allocation was implemented and measured, and the result is**
**negative: it did not break the sustainability correlation.** The correlation is
**between-TSA, not within-TSA** — the weighting only redistributes a TSA's own cut among its
tiles, so it cannot change how much that TSA was allocated.

| | area-share | productivity-weighted | citation |
| --- | ---: | ---: | --- |
| tiles meeting target | 34 | 34 | `comparison.json:6`, `comparison.json:20` |
| tiles holding the 70% floor | 16 | 17 | `comparison.json:7`, `comparison.json:21` |
| tiles satisfying the seed's `feasible` rule | 15 | 17 | `comparison.json:8`, `comparison.json:22` |
| spread of target ÷ supply (min / median / max) | 0.2138 / 0.5740 / 1.3872 | 0.2097 / 0.5953 / 1.5519 | `comparison.json:10`, `comparison.json:24` |
| tiles with target ÷ supply > 1 | 3 | 4 | `comparison.json:13`, `comparison.json:27` |
| correlation of standing-stock margin with target ÷ sustainable supply | -0.9295 | -0.9303 | `comparison.json:14`, `comparison.json:28` |
| correlation of standing-stock margin with TSA share | 0.4787 | 0.4623 | `comparison.json:15`, `comparison.json:29` |

Both columns are measured over the same 38 tiles (`comparison.json:5`), against the same supply denominator — the tile's own sustainable supply, which does not depend on how the AAC was allocated.

## 1. What was implemented

The area-share allocation gives every tile the same harvest fraction inside its TSA: the
target is proportional to the tile's harvestable area. The productivity-weighted allocation
gives every tile the same harvest fraction of what its own land can grow:

```
tile_target = sum over the tile's TSA pieces of AAC_TSA x (piece_supply / TSA_supply); piece_supply = sum over managed development types of (area_dt / rotation_dt) x V_dt(rotation_dt); rotation_dt = that curve's CMAI age floored at the declared minimum harvest age
```

(`allocation_pw.json:3`). The rotation is that curve's CMAI age floored at the declared
minimum harvest age of 40 years (`allocation_pw.json:10`); the run applies a curve scale of 1.0 (`allocation_pw.json:11`).

The jurisdiction share is applied inside the area, so within one TSA it cancels again and the
allocation is proportional to the volume each tile's land base can grow to the rotation age (`allocation_pw.json:13`). The envelope is **not** a THLB and **not**
harvestable area, and the result is **not** an AAC, **not** a published base case and **not**
a supply estimate (`allocation_pw.json:5`, `allocation_pw.json:7`, `allocation_pw.json:8`).

- tiles allocated: **454**; TSAs: **37** (`allocation_pw.json:32325`, `allocation_pw.json:32326`)
- allocated total: **44372144.00000004 m³/yr** (`allocation_pw.json:32328`)
- sum of the 37 published AACs: **44372144.0 m³/yr** (`allocation_pw.json:32327`)
- difference: **3.725290298461914e-08 m³/yr** — float summation order over 454 tile totals (`allocation_pw.json:32329`)
- BC sustainable supply over the same tiles: **77,342,017 m³/yr** (`allocation_pw.json:32331`)

**No target was tuned.** The weighting is the allocation formula above and nothing else.

## 2. What the reallocation did do

It equalises the harvest fraction inside a TSA, which is what it was designed to do. Three
tiles changed outcome across the 38-tile sample:

| tile | change | area-share | productivity-weighted | citation |
| --- | --- | --- | --- | --- |
| `G3-BC-S31` | met its target | True | False | `comparison.json:479`, `comparison.json:499` |
| `I3-BC-S13` | holds the 70% floor | False | True | `comparison.json:922`, `comparison.json:942` |
| `I3-BC-S13` | satisfies the seed's `feasible` rule | False | True | `comparison.json:924`, `comparison.json:944` |
| `O2-BC-S33` | met its target | False | True | `comparison.json:1623`, `comparison.json:1643` |
| `O2-BC-S33` | satisfies the seed's `feasible` rule | False | True | `comparison.json:1628`, `comparison.json:1648` |

The two tiles whose target ÷ supply moved across 1:

| tile | area-share target ÷ supply | productivity-weighted target ÷ supply | area-share periods met | productivity-weighted periods met | citation |
| --- | ---: | ---: | ---: | ---: | --- |
| `G3-BC-S31` | 0.9630 | 1.0092 | 20/20 | 11/20 | `comparison.json:478`, `comparison.json:498` |
| `O2-BC-S33` | 0.3773 | 0.2097 | 19/20 | 20/20 | `comparison.json:1622`, `comparison.json:1642` |

**No tile lost the floor**; `I3-BC-S13` newly holds it, with the standing-stock margin moving from -7.825 % to 6.356 % of the floor (`comparison.json:923`, `comparison.json:943`). The floor is **70% of the initial managed standing stock** and the seed's `feasible` rule is *every period >= 99% of its target and the managed standing stock never below 70% of the initial managed standing stock* — the rule the run's own seed summary states (`run_verification.json:79`, `run_verification.json:80`).

## 3. Why it did not break — the correlation is between-TSA

**Four TSAs have a published AAC larger than their entire sustainable supply.** No
within-TSA reallocation can fix that, because a TSA's tiles can only share what the TSA was
given:

| TSA | name | AAC m³/yr | TSA supply m³/yr | AAC ÷ supply | tiles with a piece | citation |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 08 | Fort Nelson | 2,582,350 | 1,664,032.4 | **1.5519** | 56 | `allocation_pw.json:127`, `allocation_pw.json:139` |
| 39 | Sunshine Coast | 1,050,000 | 1,036,271.1 | **1.0132** | 14 | `allocation_pw.json:523`, `allocation_pw.json:535` |
| 43 | Nass | 865,000 | 686,017.2 | **1.2609** | 14 | `allocation_pw.json:577`, `allocation_pw.json:589` |
| 44 | Pacific | 845,286 | 581,863.2 | **1.4527** | 26 | `allocation_pw.json:595`, `allocation_pw.json:607` |

- **64 of 454 tiles** sit above target ÷ supply = 1 under the productivity weighting (`overallocation.json:40`); **65** do under the area share (`overallocation.json:41`). The weighting moves which tiles they are, not how many there are.
- **34 of those tiles lie wholly inside one over-allocated TSA**, so their target ÷ supply equals that TSA's AAC ÷ supply exactly and is above 1 **whatever the within-TSA distribution** (`overallocation.json:78`). Every one of them is a Fort Nelson tile.
- The remaining **30** straddle more than one TSA, so their ratio depends on how their pieces blend (`overallocation.json:111`).
- **115 tiles** carry a piece in an over-allocated TSA at all (`overallocation.json:39`).

That is the whole result: the correlation the weighting was meant to break is driven by
how much each TSA was allocated, and the weighting does not touch that quantity.

## 4. The tile that got worse, and why

`M6-BC-S22` got worse: target ÷ supply **1.2574 → 1.5519**, periods met **5/20 → 3/20**, standing-stock margin **-57.865 % → -62.113 %** of the floor (`comparison.json:1578`, `comparison.json:1598`).

It lies wholly inside **Fort Nelson** (TSA 08), whose supply per managed hectare is **2.7386 m³/ha/yr** (`overallocation.json:149`). Its own is **3.2605 m³/ha/yr** (`overallocation.json:151`) — richer than the TSA, so it now takes a larger share of an over-allocated TSA.

It is **rank 4 of 34** Fort Nelson tiles by supply per managed hectare (`overallocation.json:152`), not the richest:

| rank | tile | supply per managed ha m³/ha/yr |
| ---: | --- | ---: |
| 1 | `M6-BC-S32` | 3.5598 |
| 2 | `M6-BC-S31` | 3.4562 |
| 3 | `M6-BC-S21` | 3.2726 |
| 4 | `M6-BC-S22` | 3.2605 |
| 5 | `M6-BC-S11` | 3.1422 |

(`overallocation.json:153`). It is the only sampled tile lying wholly inside an over-allocated TSA at all (`overallocation.json:132`), which is why it is the one the 38-tile sample shows.

## 5. The finding that matters more — the curves

**All 95 curve keys have their CMAI age below the 40-year minimum harvest age, and the highest CMAI over all 95 is 34 years** (`run_verification.json:15`, `run_verification.json:16`; every one of the 95 keys is cited individually in §5.1). A conifer curve culminating at age 2 is not a biological growth curve. The rotation is therefore set entirely by the floor, the yield is **not** the maximum sustained yield, and the whole sustainable-supply calculation rests on curves whose shape is not credible.

| CMAI age | curves |
| ---: | ---: |
| 2 | 26 |
| 8 | 22 |
| 12 | 14 |
| 13 | 7 |
| 24 | 18 |
| 25 | 7 |
| 34 | 1 |

(`run_verification.json:17`).

Example: `rsyc_volume_national_tile_coniferous_e6` has CMAI age **2**, MAI at that age **10.8134 m³/ha/yr**, rotation **40**, V(rotation) **278.783 m³/ha** (`cmai_38.json:31`, `cmai_38.json:33`).

Curve records read from the 38 built tiles' compiled datasets: **138** (`run_verification.json:12`); distinct curve keys: **95** (`run_verification.json:13`); curves whose CMAI age is below the floor: **95 of 95** (`run_verification.json:15`).

### 5.1 CMAI per curve — all 95 keys

| curve key | age range | volume range m³/ha | CMAI age | MAI at CMAI m³/ha/yr | floor bound | rotation | V(rotation) m³/ha | tiles |
|---|---|---|---:|---:|:--:|---:|---:|---:|
| `rsyc_volume_national_tile_broadleaf_e6` | 0–600 | 0.00–152.72 | 24 | 2.9105 | True | 40 | 107.702 | 2 |
| `rsyc_volume_national_tile_broadleaf_f4` | 0–600 | 0.00–353.60 | 24 | 6.7389 | True | 40 | 249.369 | 2 |
| `rsyc_volume_national_tile_broadleaf_f6` | 0–600 | 0.00–128.78 | 24 | 2.4543 | True | 40 | 90.821 | 2 |
| `rsyc_volume_national_tile_broadleaf_g3` | 0–600 | 0.00–174.06 | 24 | 3.3173 | True | 40 | 122.755 | 2 |
| `rsyc_volume_national_tile_broadleaf_g5` | 0–600 | 0.00–129.62 | 24 | 2.4704 | True | 40 | 91.416 | 2 |
| `rsyc_volume_national_tile_broadleaf_g6` | 0–600 | 0.00–127.80 | 24 | 2.4357 | True | 40 | 90.132 | 2 |
| `rsyc_volume_national_tile_broadleaf_h6` | 0–600 | 0.00–181.00 | 24 | 3.4496 | True | 40 | 127.650 | 1 |
| `rsyc_volume_national_tile_broadleaf_i3` | 0–600 | 0.00–169.75 | 24 | 3.2351 | True | 40 | 119.713 | 1 |
| `rsyc_volume_national_tile_broadleaf_i5` | 0–600 | 0.00–221.24 | 24 | 4.2164 | True | 40 | 156.023 | 1 |
| `rsyc_volume_national_tile_broadleaf_j3` | 0–600 | 0.00–175.71 | 24 | 3.3488 | True | 40 | 123.919 | 1 |
| `rsyc_volume_national_tile_broadleaf_j4` | 0–600 | 0.00–217.81 | 24 | 4.1511 | True | 40 | 153.607 | 2 |
| `rsyc_volume_national_tile_broadleaf_j6` | 0–600 | 0.00–188.93 | 24 | 3.6006 | True | 40 | 133.239 | 1 |
| `rsyc_volume_national_tile_broadleaf_k3` | 0–600 | 0.00–285.08 | 24 | 5.4331 | True | 40 | 201.046 | 4 |
| `rsyc_volume_national_tile_broadleaf_k5` | 0–600 | 0.00–209.20 | 24 | 3.9870 | True | 40 | 147.534 | 1 |
| `rsyc_volume_national_tile_broadleaf_l3` | 0–600 | 0.00–313.08 | 24 | 5.9668 | True | 40 | 220.798 | 1 |
| `rsyc_volume_national_tile_broadleaf_l6` | 0–600 | 0.00–199.11 | 24 | 3.7947 | True | 40 | 140.420 | 1 |
| `rsyc_volume_national_tile_broadleaf_m6` | 0–600 | 0.00–273.55 | 24 | 5.2134 | True | 40 | 192.916 | 1 |
| `rsyc_volume_national_tile_broadleaf_o3` | 0–600 | 0.00–261.77 | 24 | 4.9889 | True | 40 | 184.610 | 1 |
| `rsyc_volume_national_tile_coniferous_e6` | 0–600 | 0.00–377.32 | 2 | 10.8134 | True | 40 | 278.783 | 2 |
| `rsyc_volume_national_tile_coniferous_f2` | 0–600 | 0.00–406.25 | 2 | 11.6426 | True | 40 | 300.160 | 1 |
| `rsyc_volume_national_tile_coniferous_f4` | 0–600 | 0.00–423.28 | 2 | 12.1308 | True | 40 | 312.748 | 2 |
| `rsyc_volume_national_tile_coniferous_f5` | 0–600 | 0.00–331.18 | 2 | 9.4912 | True | 40 | 244.693 | 2 |
| `rsyc_volume_national_tile_coniferous_f6` | 0–600 | 0.00–325.31 | 2 | 9.3230 | True | 40 | 240.357 | 2 |
| `rsyc_volume_national_tile_coniferous_g3` | 0–600 | 0.00–365.78 | 2 | 10.4828 | True | 40 | 270.258 | 2 |
| `rsyc_volume_national_tile_coniferous_g4` | 0–600 | 0.00–318.71 | 2 | 9.1337 | True | 40 | 235.479 | 1 |
| `rsyc_volume_national_tile_coniferous_g5` | 0–600 | 0.00–291.12 | 2 | 8.3432 | True | 40 | 215.098 | 2 |
| `rsyc_volume_national_tile_coniferous_g6` | 0–600 | 0.00–290.27 | 2 | 8.3189 | True | 40 | 214.471 | 2 |
| `rsyc_volume_national_tile_coniferous_h2` | 0–600 | 0.00–358.67 | 2 | 10.2791 | True | 40 | 265.008 | 2 |
| `rsyc_volume_national_tile_coniferous_h6` | 0–600 | 0.00–246.97 | 2 | 7.0779 | True | 40 | 182.477 | 1 |
| `rsyc_volume_national_tile_coniferous_i2` | 0–600 | 0.00–304.67 | 2 | 8.7315 | True | 40 | 225.109 | 1 |
| `rsyc_volume_national_tile_coniferous_i3` | 0–600 | 0.00–241.35 | 2 | 6.9169 | True | 40 | 178.325 | 1 |
| `rsyc_volume_national_tile_coniferous_i5` | 0–600 | 0.00–345.44 | 2 | 9.8999 | True | 40 | 255.232 | 1 |
| `rsyc_volume_national_tile_coniferous_j2` | 0–600 | 0.00–310.06 | 2 | 8.8860 | True | 40 | 229.093 | 1 |
| `rsyc_volume_national_tile_coniferous_j3` | 0–600 | 0.00–185.58 | 2 | 5.3185 | True | 40 | 137.117 | 1 |
| `rsyc_volume_national_tile_coniferous_j4` | 0–600 | 0.00–254.11 | 2 | 7.2825 | True | 40 | 187.750 | 2 |
| `rsyc_volume_national_tile_coniferous_j6` | 0–600 | 0.00–262.21 | 2 | 7.5146 | True | 40 | 193.735 | 1 |
| `rsyc_volume_national_tile_coniferous_k1` | 0–600 | 0.00–378.74 | 2 | 10.8542 | True | 40 | 279.835 | 1 |
| `rsyc_volume_national_tile_coniferous_k3` | 0–600 | 0.00–234.11 | 2 | 6.7094 | True | 40 | 172.976 | 4 |
| `rsyc_volume_national_tile_coniferous_k5` | 0–600 | 0.00–165.65 | 2 | 4.7474 | True | 40 | 122.393 | 1 |
| `rsyc_volume_national_tile_coniferous_l3` | 0–600 | 0.00–215.36 | 2 | 6.1721 | True | 40 | 159.123 | 1 |
| `rsyc_volume_national_tile_coniferous_l6` | 0–600 | 0.00–166.50 | 2 | 4.7718 | True | 40 | 123.022 | 1 |
| `rsyc_volume_national_tile_coniferous_m6` | 0–600 | 0.00–167.22 | 2 | 4.7923 | True | 40 | 123.550 | 1 |
| `rsyc_volume_national_tile_coniferous_o2` | 0–600 | 0.00–81.58 | 2 | 2.3381 | True | 40 | 60.278 | 1 |
| `rsyc_volume_national_tile_coniferous_o3` | 0–600 | 0.00–137.65 | 2 | 3.9450 | True | 40 | 101.706 | 1 |
| `rsyc_volume_national_tile_generic_f2` | 0–600 | 0.00–488.88 | 13 | 10.4967 | True | 40 | 344.236 | 1 |
| `rsyc_volume_national_tile_generic_f5` | 0–600 | 0.00–307.63 | 13 | 6.6050 | True | 40 | 216.610 | 2 |
| `rsyc_volume_national_tile_generic_g4` | 0–600 | 0.00–263.76 | 13 | 5.6632 | True | 40 | 185.723 | 1 |
| `rsyc_volume_national_tile_generic_h2` | 0–600 | 0.00–451.84 | 13 | 9.7014 | True | 40 | 318.153 | 2 |
| `rsyc_volume_national_tile_generic_i2` | 0–600 | 0.00–329.34 | 13 | 7.0711 | True | 40 | 231.894 | 1 |
| `rsyc_volume_national_tile_generic_j2` | 0–600 | 0.00–326.86 | 13 | 7.0179 | True | 40 | 230.150 | 1 |
| `rsyc_volume_national_tile_generic_k1` | 0–600 | 0.00–380.06 | 13 | 8.1602 | True | 40 | 267.610 | 1 |
| `rsyc_volume_national_tile_pice_mar_h6` | 0–600 | 0.00–443.30 | 25 | 4.4858 | True | 40 | 169.894 | 1 |
| `rsyc_volume_national_tile_pice_mar_i5` | 0–600 | 0.00–178.03 | 25 | 1.8015 | True | 40 | 68.230 | 1 |
| `rsyc_volume_national_tile_pice_mar_j6` | 0–600 | 0.00–228.46 | 25 | 2.3118 | True | 40 | 87.559 | 1 |
| `rsyc_volume_national_tile_pice_mar_k5` | 0–600 | 0.00–128.28 | 25 | 1.2981 | True | 40 | 49.163 | 1 |
| `rsyc_volume_national_tile_pice_mar_l6` | 0–600 | 0.00–249.21 | 25 | 2.5218 | True | 40 | 95.509 | 1 |
| `rsyc_volume_national_tile_pice_mar_m6` | 0–600 | 0.00–212.93 | 25 | 2.1547 | True | 40 | 81.606 | 1 |
| `rsyc_volume_national_tile_pice_mar_o3` | 0–600 | 0.00–170.59 | 25 | 1.7263 | True | 40 | 65.381 | 1 |
| `rsyc_volume_national_tile_pinu_con_e6` | 0–600 | 0.00–388.28 | 8 | 10.1165 | True | 40 | 295.406 | 2 |
| `rsyc_volume_national_tile_pinu_con_f4` | 0–600 | 0.00–250.40 | 8 | 6.5241 | True | 40 | 190.506 | 2 |
| `rsyc_volume_national_tile_pinu_con_f5` | 0–600 | 0.00–293.56 | 8 | 7.6485 | True | 40 | 223.339 | 2 |
| `rsyc_volume_national_tile_pinu_con_f6` | 0–600 | 0.00–303.21 | 8 | 7.8999 | True | 40 | 230.682 | 2 |
| `rsyc_volume_national_tile_pinu_con_g3` | 0–600 | 0.00–145.73 | 8 | 3.7969 | True | 40 | 110.871 | 2 |
| `rsyc_volume_national_tile_pinu_con_g4` | 0–600 | 0.00–175.57 | 8 | 4.5744 | True | 40 | 133.575 | 1 |
| `rsyc_volume_national_tile_pinu_con_g5` | 0–600 | 0.00–233.88 | 8 | 6.0936 | True | 40 | 177.937 | 2 |
| `rsyc_volume_national_tile_pinu_con_g6` | 0–600 | 0.00–224.66 | 8 | 5.8534 | True | 40 | 170.923 | 2 |
| `rsyc_volume_national_tile_pinu_con_h6` | 0–600 | 0.00–225.46 | 8 | 5.8743 | True | 40 | 171.531 | 1 |
| `rsyc_volume_national_tile_pinu_con_i2` | 0–600 | 0.00–147.86 | 8 | 3.8524 | True | 40 | 112.491 | 1 |
| `rsyc_volume_national_tile_pinu_con_i3` | 0–600 | 0.00–150.61 | 8 | 3.9242 | True | 40 | 114.588 | 1 |
| `rsyc_volume_national_tile_pinu_con_i5` | 0–600 | 0.00–305.14 | 8 | 7.9503 | True | 40 | 232.154 | 1 |
| `rsyc_volume_national_tile_pinu_con_j2` | 0–600 | 0.00–216.60 | 8 | 5.6435 | True | 40 | 164.792 | 1 |
| `rsyc_volume_national_tile_pinu_con_j3` | 0–600 | 0.00–136.37 | 8 | 3.5530 | True | 40 | 103.750 | 1 |
| `rsyc_volume_national_tile_pinu_con_j4` | 0–600 | 0.00–142.74 | 8 | 3.7190 | True | 40 | 108.597 | 2 |
| `rsyc_volume_national_tile_pinu_con_j6` | 0–600 | 0.00–220.51 | 8 | 5.7454 | True | 40 | 167.767 | 1 |
| `rsyc_volume_national_tile_pinu_con_k3` | 0–600 | 0.00–214.45 | 8 | 5.5874 | True | 40 | 163.155 | 4 |
| `rsyc_volume_national_tile_pinu_con_k5` | 0–600 | 0.00–117.84 | 8 | 3.0703 | True | 40 | 89.653 | 1 |
| `rsyc_volume_national_tile_pinu_con_l3` | 0–600 | 0.00–227.99 | 8 | 5.9400 | True | 40 | 173.452 | 1 |
| `rsyc_volume_national_tile_pinu_con_l6` | 0–600 | 0.00–171.42 | 8 | 4.4663 | True | 40 | 130.417 | 1 |
| `rsyc_volume_national_tile_pinu_con_m6` | 0–600 | 0.00–209.51 | 8 | 5.4587 | True | 40 | 159.397 | 1 |
| `rsyc_volume_national_tile_pinu_con_o3` | 0–600 | 0.00–184.75 | 8 | 4.8136 | True | 40 | 140.558 | 1 |
| `rsyc_volume_national_tile_pinu_pon_g4` | 0–600 | 0.00–103.71 | 34 | 1.7123 | True | 40 | 67.695 | 1 |
| `rsyc_volume_national_tile_pseu_men_e6` | 0–600 | 0.00–363.30 | 12 | 9.5591 | True | 40 | 292.101 | 2 |
| `rsyc_volume_national_tile_pseu_men_f2` | 0–600 | 0.00–288.59 | 12 | 7.5932 | True | 40 | 232.028 | 1 |
| `rsyc_volume_national_tile_pseu_men_f4` | 0–600 | 0.00–515.48 | 12 | 13.5631 | True | 40 | 414.453 | 2 |
| `rsyc_volume_national_tile_pseu_men_f5` | 0–600 | 0.00–328.66 | 12 | 8.6475 | True | 40 | 264.246 | 2 |
| `rsyc_volume_national_tile_pseu_men_f6` | 0–600 | 0.00–318.28 | 12 | 8.3745 | True | 40 | 255.905 | 2 |
| `rsyc_volume_national_tile_pseu_men_g3` | 0–600 | 0.00–384.56 | 12 | 10.1184 | True | 40 | 309.192 | 2 |
| `rsyc_volume_national_tile_pseu_men_g4` | 0–600 | 0.00–289.01 | 12 | 7.6043 | True | 40 | 232.369 | 1 |
| `rsyc_volume_national_tile_pseu_men_g5` | 0–600 | 0.00–281.76 | 12 | 7.4135 | True | 40 | 226.539 | 2 |
| `rsyc_volume_national_tile_pseu_men_g6` | 0–600 | 0.00–355.53 | 12 | 9.3546 | True | 40 | 285.854 | 2 |
| `rsyc_volume_national_tile_pseu_men_h2` | 0–600 | 0.00–263.08 | 12 | 6.9219 | True | 40 | 211.517 | 2 |
| `rsyc_volume_national_tile_pseu_men_h6` | 0–600 | 0.00–124.61 | 12 | 3.2787 | True | 40 | 100.190 | 1 |
| `rsyc_volume_national_tile_pseu_men_i3` | 0–600 | 0.00–304.83 | 12 | 8.0206 | True | 40 | 245.090 | 1 |
| `rsyc_volume_national_tile_pseu_men_i5` | 0–600 | 0.00–381.81 | 12 | 10.0459 | True | 40 | 306.979 | 1 |
| `rsyc_volume_national_tile_pseu_men_j3` | 0–600 | 0.00–260.36 | 12 | 6.8505 | True | 40 | 209.334 | 1 |

#### Citations for the per-curve figures

| curve key | citation |
|---|---|
| `rsyc_volume_national_tile_broadleaf_e6` | `cmai_38.json:7` |
| `rsyc_volume_national_tile_broadleaf_f4` | `cmai_38.json:194` |
| `rsyc_volume_national_tile_broadleaf_f6` | `cmai_38.json:466` |
| `rsyc_volume_national_tile_broadleaf_g3` | `cmai_38.json:602` |
| `rsyc_volume_national_tile_broadleaf_g5` | `cmai_38.json:823` |
| `rsyc_volume_national_tile_broadleaf_g6` | `cmai_38.json:959` |
| `rsyc_volume_national_tile_broadleaf_h6` | `cmai_38.json:1197` |
| `rsyc_volume_national_tile_broadleaf_i3` | `cmai_38.json:1333` |
| `rsyc_volume_national_tile_broadleaf_i5` | `cmai_38.json:1401` |
| `rsyc_volume_national_tile_broadleaf_j3` | `cmai_38.json:1537` |
| `rsyc_volume_national_tile_broadleaf_j4` | `cmai_38.json:1605` |
| `rsyc_volume_national_tile_broadleaf_j6` | `cmai_38.json:1707` |
| `rsyc_volume_national_tile_broadleaf_k3` | `cmai_38.json:1809` |
| `rsyc_volume_national_tile_broadleaf_k5` | `cmai_38.json:2013` |
| `rsyc_volume_national_tile_broadleaf_l3` | `cmai_38.json:2081` |
| `rsyc_volume_national_tile_broadleaf_l6` | `cmai_38.json:2132` |
| `rsyc_volume_national_tile_broadleaf_m6` | `cmai_38.json:2200` |
| `rsyc_volume_national_tile_broadleaf_o3` | `cmai_38.json:2285` |
| `rsyc_volume_national_tile_coniferous_e6` | `cmai_38.json:24` |
| `rsyc_volume_national_tile_coniferous_f2` | `cmai_38.json:143` |
| `rsyc_volume_national_tile_coniferous_f4` | `cmai_38.json:211` |
| `rsyc_volume_national_tile_coniferous_f5` | `cmai_38.json:330` |
| `rsyc_volume_national_tile_coniferous_f6` | `cmai_38.json:483` |
| `rsyc_volume_national_tile_coniferous_g3` | `cmai_38.json:619` |
| `rsyc_volume_national_tile_coniferous_g4` | `cmai_38.json:738` |
| `rsyc_volume_national_tile_coniferous_g5` | `cmai_38.json:840` |
| `rsyc_volume_national_tile_coniferous_g6` | `cmai_38.json:976` |
| `rsyc_volume_national_tile_coniferous_h2` | `cmai_38.json:1095` |
| `rsyc_volume_national_tile_coniferous_h6` | `cmai_38.json:1214` |
| `rsyc_volume_national_tile_coniferous_i2` | `cmai_38.json:1282` |
| `rsyc_volume_national_tile_coniferous_i3` | `cmai_38.json:1350` |
| `rsyc_volume_national_tile_coniferous_i5` | `cmai_38.json:1418` |
| `rsyc_volume_national_tile_coniferous_j2` | `cmai_38.json:1486` |
| `rsyc_volume_national_tile_coniferous_j3` | `cmai_38.json:1554` |
| `rsyc_volume_national_tile_coniferous_j4` | `cmai_38.json:1622` |
| `rsyc_volume_national_tile_coniferous_j6` | `cmai_38.json:1724` |
| `rsyc_volume_national_tile_coniferous_k1` | `cmai_38.json:1775` |
| `rsyc_volume_national_tile_coniferous_k3` | `cmai_38.json:1826` |
| `rsyc_volume_national_tile_coniferous_k5` | `cmai_38.json:2030` |
| `rsyc_volume_national_tile_coniferous_l3` | `cmai_38.json:2098` |
| `rsyc_volume_national_tile_coniferous_l6` | `cmai_38.json:2149` |
| `rsyc_volume_national_tile_coniferous_m6` | `cmai_38.json:2217` |
| `rsyc_volume_national_tile_coniferous_o2` | `cmai_38.json:2268` |
| `rsyc_volume_national_tile_coniferous_o3` | `cmai_38.json:2302` |
| `rsyc_volume_national_tile_generic_f2` | `cmai_38.json:160` |
| `rsyc_volume_national_tile_generic_f5` | `cmai_38.json:347` |
| `rsyc_volume_national_tile_generic_g4` | `cmai_38.json:755` |
| `rsyc_volume_national_tile_generic_h2` | `cmai_38.json:1112` |
| `rsyc_volume_national_tile_generic_i2` | `cmai_38.json:1299` |
| `rsyc_volume_national_tile_generic_j2` | `cmai_38.json:1503` |
| `rsyc_volume_national_tile_generic_k1` | `cmai_38.json:1792` |
| `rsyc_volume_national_tile_pice_mar_h6` | `cmai_38.json:1231` |
| `rsyc_volume_national_tile_pice_mar_i5` | `cmai_38.json:1435` |
| `rsyc_volume_national_tile_pice_mar_j6` | `cmai_38.json:1741` |
| `rsyc_volume_national_tile_pice_mar_k5` | `cmai_38.json:2047` |
| `rsyc_volume_national_tile_pice_mar_l6` | `cmai_38.json:2166` |
| `rsyc_volume_national_tile_pice_mar_m6` | `cmai_38.json:2234` |
| `rsyc_volume_national_tile_pice_mar_o3` | `cmai_38.json:2319` |
| `rsyc_volume_national_tile_pinu_con_e6` | `cmai_38.json:41` |
| `rsyc_volume_national_tile_pinu_con_f4` | `cmai_38.json:228` |
| `rsyc_volume_national_tile_pinu_con_f5` | `cmai_38.json:364` |
| `rsyc_volume_national_tile_pinu_con_f6` | `cmai_38.json:500` |
| `rsyc_volume_national_tile_pinu_con_g3` | `cmai_38.json:636` |
| `rsyc_volume_national_tile_pinu_con_g4` | `cmai_38.json:772` |
| `rsyc_volume_national_tile_pinu_con_g5` | `cmai_38.json:857` |
| `rsyc_volume_national_tile_pinu_con_g6` | `cmai_38.json:993` |
| `rsyc_volume_national_tile_pinu_con_h6` | `cmai_38.json:1248` |
| `rsyc_volume_national_tile_pinu_con_i2` | `cmai_38.json:1316` |
| `rsyc_volume_national_tile_pinu_con_i3` | `cmai_38.json:1367` |
| `rsyc_volume_national_tile_pinu_con_i5` | `cmai_38.json:1452` |
| `rsyc_volume_national_tile_pinu_con_j2` | `cmai_38.json:1520` |
| `rsyc_volume_national_tile_pinu_con_j3` | `cmai_38.json:1571` |
| `rsyc_volume_national_tile_pinu_con_j4` | `cmai_38.json:1639` |
| `rsyc_volume_national_tile_pinu_con_j6` | `cmai_38.json:1758` |
| `rsyc_volume_national_tile_pinu_con_k3` | `cmai_38.json:1843` |
| `rsyc_volume_national_tile_pinu_con_k5` | `cmai_38.json:2064` |
| `rsyc_volume_national_tile_pinu_con_l3` | `cmai_38.json:2115` |
| `rsyc_volume_national_tile_pinu_con_l6` | `cmai_38.json:2183` |
| `rsyc_volume_national_tile_pinu_con_m6` | `cmai_38.json:2251` |
| `rsyc_volume_national_tile_pinu_con_o3` | `cmai_38.json:2336` |
| `rsyc_volume_national_tile_pinu_pon_g4` | `cmai_38.json:789` |
| `rsyc_volume_national_tile_pseu_men_e6` | `cmai_38.json:58` |
| `rsyc_volume_national_tile_pseu_men_f2` | `cmai_38.json:177` |
| `rsyc_volume_national_tile_pseu_men_f4` | `cmai_38.json:245` |
| `rsyc_volume_national_tile_pseu_men_f5` | `cmai_38.json:381` |
| `rsyc_volume_national_tile_pseu_men_f6` | `cmai_38.json:517` |
| `rsyc_volume_national_tile_pseu_men_g3` | `cmai_38.json:653` |
| `rsyc_volume_national_tile_pseu_men_g4` | `cmai_38.json:806` |
| `rsyc_volume_national_tile_pseu_men_g5` | `cmai_38.json:874` |
| `rsyc_volume_national_tile_pseu_men_g6` | `cmai_38.json:1010` |
| `rsyc_volume_national_tile_pseu_men_h2` | `cmai_38.json:1129` |
| `rsyc_volume_national_tile_pseu_men_h6` | `cmai_38.json:1265` |
| `rsyc_volume_national_tile_pseu_men_i3` | `cmai_38.json:1384` |
| `rsyc_volume_national_tile_pseu_men_i5` | `cmai_38.json:1469` |
| `rsyc_volume_national_tile_pseu_men_j3` | `cmai_38.json:1588` |

## 6. Sustainable supply per TSA — all 454 built BC tiles

| TSA | name | region | AAC m³/yr | TSA supply m³/yr | supply per managed ha m³/ha/yr | implied harvest fraction | tiles |
|---|---|---|---:|---:|---:|---:|---:|
| 01 | Arrow | South | 500,000 | 968,902.9 | 6.2305 | 0.5160 | 13 |
| 02 | Boundary | South | 619,746 | 1,639,655.1 | 6.1544 | 0.3780 | 8 |
| 03 | Bulkley | North | 833,268 | 1,164,422.5 | 3.8405 | 0.7156 | 8 |
| 04 | Cassiar | North | 119,791 | 571,203.9 | 2.7167 | 0.2097 | 72 |
| 05 | Cranbrook | South | 808,000 | 2,317,913.3 | 6.6350 | 0.3486 | 14 |
| 07 | Golden | South | 485,000 | 774,374.6 | 5.4856 | 0.6263 | 13 |
| 08 | Fort Nelson | North | 2,582,350 | 1,664,032.4 | 2.7386 | 1.5519 | 56 |
| 09 | Invermere | South | 424,800 | 1,126,925.1 | 5.7863 | 0.3770 | 13 |
| 10 | Kalum | North | 329,024 | 385,542.9 | 4.5514 | 0.8534 | 16 |
| 11 | Kamloops | South | 2,100,000 | 4,620,960.5 | 5.0229 | 0.4545 | 20 |
| 12 | Kispiox | North | 496,000 | 1,442,461.4 | 4.0074 | 0.3439 | 13 |
| 13 | Kootenay Lake | South | 550,000 | 1,110,915.1 | 6.6218 | 0.4951 | 13 |
| 14 | Lakes | North | 970,000 | 1,190,501.2 | 3.3086 | 0.8148 | 15 |
| 15 | Lillooet | South | 375,000 | 815,938.6 | 5.0203 | 0.4596 | 13 |
| 16 | Mackenzie | North | 2,321,476 | 3,484,496.6 | 2.8438 | 0.6662 | 41 |
| 17 | Robson Valley | North | 337,574 | 664,226.2 | 4.9136 | 0.5082 | 14 |
| 18 | Merritt | South | 1,200,000 | 3,705,769.5 | 6.7083 | 0.3238 | 11 |
| 20 | Morice | North | 1,395,081 | 2,070,514.1 | 3.2093 | 0.6738 | 13 |
| 22 | Okanagan | South | 2,462,800 | 4,447,784.0 | 5.8913 | 0.5537 | 20 |
| 23 | 100 Mile House | South | 967,805 | 3,414,704.9 | 5.2715 | 0.2834 | 13 |
| 24 | Prince George | North | 6,917,231 | 11,056,883.7 | 4.0751 | 0.6256 | 59 |
| 25 | Haida Gwaii | Coast | 272,061 | 613,820.9 | 6.9777 | 0.4432 | 12 |
| 26 | Quesnel | South | 2,537,081 | 4,594,590.4 | 4.5448 | 0.5522 | 19 |
| 27 | Revelstoke | South | 225,000 | 315,162.2 | 5.4540 | 0.7139 | 8 |
| 29 | Williams Lake | South | 2,937,509 | 7,922,838.4 | 4.4064 | 0.3708 | 33 |
| 30 | Fraser | Coast | 1,220,808 | 1,991,442.9 | 7.8976 | 0.6130 | 14 |
| 31 | Soo | Coast | 368,276 | 609,185.2 | 6.5554 | 0.6045 | 12 |
| 38 | Arrowsmith | Coast | 272,911 | 481,612.1 | 7.4504 | 0.5667 | 16 |
| 39 | Sunshine Coast | Coast | 1,050,000 | 1,036,271.1 | 6.4911 | 1.0132 | 14 |
| 40 | Fort St. John | North | 2,115,000 | 2,909,461.1 | 2.7385 | 0.7269 | 29 |
| 41 | Dawson Creek | North | 1,791,846 | 3,105,924.6 | 4.1454 | 0.5769 | 22 |
| 43 | Nass | North | 865,000 | 686,017.2 | 3.8511 | 1.2609 | 14 |
| 44 | Pacific | Coast | 845,286 | 581,863.2 | 6.0151 | 1.4527 | 26 |
| 45 | Cascadia | South | 346,920 | 387,974.2 | 5.2392 | 0.8942 | 14 |
| 46 | GBR North | Coast | 803,000 | 1,119,979.7 | 5.3968 | 0.7170 | 44 |
| 47 | GBR South | Coast | 830,500 | 1,139,749.1 | 6.3223 | 0.7287 | 18 |
| 48 | North Island | Coast | 1,096,000 | 1,207,995.6 | 7.0356 | 0.9073 | 14 |

#### Citations for the per-TSA figures

| TSA | AAC | TSA supply | harvest fraction |
|---|---|---|---|
| 01 | `allocation_pw.json:19` | `allocation_pw.json:28` | `allocation_pw.json:31` |
| 02 | `allocation_pw.json:37` | `allocation_pw.json:46` | `allocation_pw.json:49` |
| 03 | `allocation_pw.json:55` | `allocation_pw.json:64` | `allocation_pw.json:67` |
| 04 | `allocation_pw.json:73` | `allocation_pw.json:82` | `allocation_pw.json:85` |
| 05 | `allocation_pw.json:91` | `allocation_pw.json:100` | `allocation_pw.json:103` |
| 07 | `allocation_pw.json:109` | `allocation_pw.json:118` | `allocation_pw.json:121` |
| 08 | `allocation_pw.json:127` | `allocation_pw.json:136` | `allocation_pw.json:139` |
| 09 | `allocation_pw.json:145` | `allocation_pw.json:154` | `allocation_pw.json:157` |
| 10 | `allocation_pw.json:163` | `allocation_pw.json:172` | `allocation_pw.json:175` |
| 11 | `allocation_pw.json:181` | `allocation_pw.json:190` | `allocation_pw.json:193` |
| 12 | `allocation_pw.json:199` | `allocation_pw.json:208` | `allocation_pw.json:211` |
| 13 | `allocation_pw.json:217` | `allocation_pw.json:226` | `allocation_pw.json:229` |
| 14 | `allocation_pw.json:235` | `allocation_pw.json:244` | `allocation_pw.json:247` |
| 15 | `allocation_pw.json:253` | `allocation_pw.json:262` | `allocation_pw.json:265` |
| 16 | `allocation_pw.json:271` | `allocation_pw.json:280` | `allocation_pw.json:283` |
| 17 | `allocation_pw.json:289` | `allocation_pw.json:298` | `allocation_pw.json:301` |
| 18 | `allocation_pw.json:307` | `allocation_pw.json:316` | `allocation_pw.json:319` |
| 20 | `allocation_pw.json:325` | `allocation_pw.json:334` | `allocation_pw.json:337` |
| 22 | `allocation_pw.json:343` | `allocation_pw.json:352` | `allocation_pw.json:355` |
| 23 | `allocation_pw.json:361` | `allocation_pw.json:370` | `allocation_pw.json:373` |
| 24 | `allocation_pw.json:379` | `allocation_pw.json:388` | `allocation_pw.json:391` |
| 25 | `allocation_pw.json:397` | `allocation_pw.json:406` | `allocation_pw.json:409` |
| 26 | `allocation_pw.json:415` | `allocation_pw.json:424` | `allocation_pw.json:427` |
| 27 | `allocation_pw.json:433` | `allocation_pw.json:442` | `allocation_pw.json:445` |
| 29 | `allocation_pw.json:451` | `allocation_pw.json:460` | `allocation_pw.json:463` |
| 30 | `allocation_pw.json:469` | `allocation_pw.json:478` | `allocation_pw.json:481` |
| 31 | `allocation_pw.json:487` | `allocation_pw.json:496` | `allocation_pw.json:499` |
| 38 | `allocation_pw.json:505` | `allocation_pw.json:514` | `allocation_pw.json:517` |
| 39 | `allocation_pw.json:523` | `allocation_pw.json:532` | `allocation_pw.json:535` |
| 40 | `allocation_pw.json:541` | `allocation_pw.json:550` | `allocation_pw.json:553` |
| 41 | `allocation_pw.json:559` | `allocation_pw.json:568` | `allocation_pw.json:571` |
| 43 | `allocation_pw.json:577` | `allocation_pw.json:586` | `allocation_pw.json:589` |
| 44 | `allocation_pw.json:595` | `allocation_pw.json:604` | `allocation_pw.json:607` |
| 45 | `allocation_pw.json:613` | `allocation_pw.json:622` | `allocation_pw.json:625` |
| 46 | `allocation_pw.json:631` | `allocation_pw.json:640` | `allocation_pw.json:643` |
| 47 | `allocation_pw.json:649` | `allocation_pw.json:658` | `allocation_pw.json:661` |
| 48 | `allocation_pw.json:667` | `allocation_pw.json:676` | `allocation_pw.json:679` |

## 7. The scale test separates the two results

Scaling every curve's volume by a constant multiplies every supply by the same constant, so
it cancels in `piece_supply / TSA_supply` and leaves the CMAI age and the rotation untouched.
**No tile target moves at all**:

| run | curve scale | BC supply m³/yr | allocated total m³/yr | max abs target difference m³/yr | over-allocated TSAs | tiles above target ÷ supply = 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| base | 1.0 | 77,342,017 | 44372144.00000004 | 0.0 | 4 | 64 |
| scale_2.0 | 2.0 | 154,684,033 | 44372144.00000004 | 0.0 | 0 | 0 |
| scale_0.5 | 0.5 | 38,671,008 | 44372144.00000004 | 0.0 | 25 | 297 |

(`overallocation.json:181`; the invariance itself is recorded by the run in `scale_test.json:11`, over 454 tiles (`scale_test.json:13`).)

**What is robust.** The *relative* result — that productivity weighting removes the
poor-tile penalty inside a TSA — is robust to the curve problem, because a constant
multiplier cancels out of it exactly.

**What is not, and this must travel with the result.** `AAC ÷ supply` is an absolute-level
statement. At curve scale 2.0 **no** TSA is over-allocated and **0 of 454** tiles exceed 1.0;
at scale 0.5 **25 TSAs** and **297 tiles** do (`overallocation.json:218`, `overallocation.json:219`). So "Fort Nelson, Pacific, Nass and Sunshine Coast cannot carry their published AAC" is a
statement about **these curves' absolute level**, not about British Columbia.

## 8. Verification

| check | result | citation |
| --- | --- | --- |
| compiled vs committed curves | **276/276 identical** | `run_verification.json:7` |
| extracted vs compiled area per curve | **138/138 within tolerance**, worst per-curve difference **7.276e-12 ha** on `E6-BC-S23` | `run_verification.json:31`, `run_verification.json:33` |
| extracted vs compiled managed total | worst tile difference **2.910e-11 ha** on `I3-BC-S13` | `run_verification.json:36` |
| allocation-path supply vs compiled-dataset supply | **38 tiles**, worst relative difference **3.325e-16** on `I2-BC-S23` | `run_verification.json:45` |
| tile extractions | **454/454 succeeded**, **0 failures** | `run_verification.json:52`, `run_verification.json:58` |
| lanes | **38/38 lanes completed all five steps**; **37/38 full drivers exit 0** | `run_verification.json:72`, `run_verification.json:68` |

The extraction logs record 452 tiles as `ok` (`run_verification.json:53`) and 2 as `already measured` (`E5-BC-S23`, `O3-BC-S13`), which is the resume rule of the extraction script; no record is without a log line (`run_verification.json:59`).

## 9. The verdict tolerance fired again

`F5-BC-S33` exited 1 at the verdict:

```
VERDICT FAILED: /tmp/opencode/pw/tiles/F5-BC-S33/lanes/envelope_bc_productivity/20261215T054000Z/run: account_values.csv and product_values.csv disagree by 1.7024576663970947e-06 m3 in at least one period
```

(`run_verification.json:88`). The two simulator products disagree by **1.7024576663970947e-06 m³** in period 5, on a period of **3,249,602.6 m³** — a **relative difference of 5.239e-13** against the fixed verdict's **1e-06 m³ absolute** tolerance (`run_verification.json:92`, `run_verification.json:93`, `run_verification.json:95`, `run_verification.json:89`).

**It was not loosened.** The verdict's tolerance is a fixed constant and the run reports
against it. This lane's figures are therefore reported from the simulator and flagged
`verdict_verified: false` (`comparison.json:330`), and its lane is hash-recorded and complete — all five lane steps are `ok` (`run_verification.json:72`). Its two downstream driver steps were skipped because the driver stops at the first failure (`comparison.json:331`).

Both columns of the comparison carry the same flag, so `F5-BC-S33` does not move either count: it met its target under both allocations (True / True).

## 10. The honest conclusion

**The productivity weighting is the right fix for the wrong problem.** The real problem is
that the harvestable land base per TSA is a jurisdiction input taken at face value while the
growth model underneath is national and its level is unknown by a factor of two or more.
Until the curve level is pinned against something BC publishes, no allocation scheme can be
validated.

Concretely, three things follow, and only the first is settled:

1. **Settled.** Within a TSA, the weighting equalises the harvest fraction and removes the
   poor-tile penalty. That result is invariant to the curve level.
2. **Not settled.** Whether any TSA is over-allocated is a statement about the curves'
   absolute level. At curve scale 2.0 no TSA is; at 0.5 twenty-five are.
3. **Not settled, and prior.** The curves themselves. Every one of the 95 keys culminates
   below the 40-year minimum harvest age, so the rotation is the floor and the yield is not
   the maximum sustained yield.

Nothing under `data/derived/ws4/tiled-30m/` or `/srv/shared-data/gep/ws4/` was modified.

## Appendix A — sustainable supply per tile (38 sampled tiles)

| tile | managed area ha | supply m³/yr | supply per managed ha m³/ha/yr | area-share target m³/yr | area-share target ÷ supply |
|---|---:|---:|---:|---:|---:|
| `E6-BC-S22` | 39,334.563 | 277,734.216 | 7.0608 | 129,179.1689 | 0.4651 |
| `E6-BC-S23` | 83,703.367 | 600,226.423 | 7.1709 | 208,554.8859 | 0.3475 |
| `F2-BC-S33` | 16,215.682 | 117,472.144 | 7.2444 | 70,103.0696 | 0.5968 |
| `F4-BC-S23` | 145,020.857 | 997,086.748 | 6.8755 | 318,444.6339 | 0.3194 |
| `F4-BC-S31` | 71,362.533 | 583,065.735 | 8.1705 | 342,329.4479 | 0.5871 |
| `F5-BC-S12` | 117,228.395 | 698,724.052 | 5.9604 | 280,191.2886 | 0.4010 |
| `F5-BC-S33` | 95,071.726 | 586,828.053 | 6.1725 | 311,996.1961 | 0.5317 |
| `F6-BC-S21` | 38,571.381 | 232,388.252 | 6.0249 | 126,497.4286 | 0.5443 |
| `F6-BC-S33` | 54,221.484 | 326,085.908 | 6.0140 | 123,045.3018 | 0.3773 |
| `G3-BC-S23` | 28,572.447 | 191,868.614 | 6.7152 | 113,190.5922 | 0.5899 |
| `G3-BC-S31` | 26,030.082 | 177,246.283 | 6.8093 | 170,685.5944 | 0.9630 |
| `G4-BC-S32` | 54,485.337 | 259,788.367 | 4.7680 | 112,703.5752 | 0.4338 |
| `G5-BC-S22` | 142,066.339 | 726,392.620 | 5.1131 | 323,616.9870 | 0.4455 |
| `G5-BC-S31` | 137,391.160 | 645,893.008 | 4.7011 | 220,442.8832 | 0.3413 |
| `G6-BC-S13` | 49,508.096 | 275,789.563 | 5.5706 | 164,772.1555 | 0.5975 |
| `G6-BC-S21` | 24,055.669 | 130,177.146 | 5.4115 | 88,935.9107 | 0.6832 |
| `H2-BC-S21` | 28,213.742 | 186,978.257 | 6.6272 | 179,996.4497 | 0.9627 |
| `H2-BC-S32` | 34,224.588 | 227,037.907 | 6.6338 | 159,579.1452 | 0.7029 |
| `H6-BC-S31` | 30,206.680 | 134,417.811 | 4.4499 | 75,382.1259 | 0.5608 |
| `I2-BC-S23` | 15,548.811 | 87,526.084 | 5.6291 | 60,151.8494 | 0.6872 |
| `I3-BC-S13` | 137,644.653 | 406,203.668 | 2.9511 | 221,485.7295 | 0.5453 |
| `I5-BC-S11` | 145,008.649 | 891,077.311 | 6.1450 | 365,300.5782 | 0.4100 |
| `J2-BC-S33` | 26,383.814 | 151,090.307 | 5.7266 | 209,595.0984 | 1.3872 |
| `J3-BC-S32` | 123,223.207 | 392,353.345 | 3.1841 | 267,229.6200 | 0.6811 |
| `J4-BC-S31` | 106,723.571 | 403,944.956 | 3.7850 | 276,508.0754 | 0.6845 |
| `J4-BC-S33` | 116,948.923 | 457,875.155 | 3.9152 | 299,563.4446 | 0.6542 |
| `J6-BC-S11` | 87,936.323 | 373,780.821 | 4.2506 | 208,523.2486 | 0.5579 |
| `K1-BC-S32` | 32,433.392 | 226,842.304 | 6.9941 | 100,299.6035 | 0.4422 |
| `K3-BC-S11` | 29,445.866 | 127,499.739 | 4.3300 | 121,067.1867 | 0.9495 |
| `K3-BC-S12` | 65,063.373 | 281,029.992 | 4.3193 | 203,196.2635 | 0.7230 |
| `K3-BC-S23` | 97,331.252 | 426,635.993 | 4.3833 | 230,895.3229 | 0.5412 |
| `K3-BC-S33` | 80,433.860 | 352,660.645 | 4.3845 | 110,807.8272 | 0.3142 |
| `K5-BC-S11` | 81,528.189 | 228,435.501 | 2.8019 | 155,577.4283 | 0.6811 |
| `L3-BC-S23` | 44,754.222 | 179,579.861 | 4.0126 | 184,236.2069 | 1.0259 |
| `L6-BC-S13` | 86,620.863 | 254,566.860 | 2.9389 | 169,513.7807 | 0.6659 |
| `M6-BC-S22` | 23,305.089 | 75,986.395 | 3.2605 | 95,546.0556 | 1.2574 |
| `O2-BC-S33` | 0.056 | 0.084 | 1.5070 | 0.0316 | 0.3773 |
| `O3-BC-S13` | 9,750.730 | 25,937.483 | 2.6601 | 5,545.4361 | 0.2138 |

#### Citations for the per-tile supply figures

| tile | managed area | supply |
|---|---|---|
| `E6-BC-S22` | `supply_38.json:7` | `supply_38.json:74` |
| `E6-BC-S23` | `supply_38.json:81` | `supply_38.json:148` |
| `F2-BC-S33` | `supply_38.json:155` | `supply_38.json:206` |
| `F4-BC-S23` | `supply_38.json:213` | `supply_38.json:280` |
| `F4-BC-S31` | `supply_38.json:287` | `supply_38.json:354` |
| `F5-BC-S12` | `supply_38.json:361` | `supply_38.json:428` |
| `F5-BC-S33` | `supply_38.json:435` | `supply_38.json:502` |
| `F6-BC-S21` | `supply_38.json:509` | `supply_38.json:576` |
| `F6-BC-S33` | `supply_38.json:583` | `supply_38.json:650` |
| `G3-BC-S23` | `supply_38.json:657` | `supply_38.json:724` |
| `G3-BC-S31` | `supply_38.json:731` | `supply_38.json:798` |
| `G4-BC-S32` | `supply_38.json:805` | `supply_38.json:888` |
| `G5-BC-S22` | `supply_38.json:895` | `supply_38.json:962` |
| `G5-BC-S31` | `supply_38.json:969` | `supply_38.json:1036` |
| `G6-BC-S13` | `supply_38.json:1043` | `supply_38.json:1110` |
| `G6-BC-S21` | `supply_38.json:1117` | `supply_38.json:1184` |
| `H2-BC-S21` | `supply_38.json:1191` | `supply_38.json:1242` |
| `H2-BC-S32` | `supply_38.json:1249` | `supply_38.json:1300` |
| `H6-BC-S31` | `supply_38.json:1307` | `supply_38.json:1390` |
| `I2-BC-S23` | `supply_38.json:1397` | `supply_38.json:1448` |
| `I3-BC-S13` | `supply_38.json:1455` | `supply_38.json:1522` |
| `I5-BC-S11` | `supply_38.json:1529` | `supply_38.json:1612` |
| `J2-BC-S33` | `supply_38.json:1619` | `supply_38.json:1670` |
| `J3-BC-S32` | `supply_38.json:1677` | `supply_38.json:1744` |
| `J4-BC-S31` | `supply_38.json:1751` | `supply_38.json:1802` |
| `J4-BC-S33` | `supply_38.json:1809` | `supply_38.json:1860` |
| `J6-BC-S11` | `supply_38.json:1867` | `supply_38.json:1934` |
| `K1-BC-S32` | `supply_38.json:1941` | `supply_38.json:1976` |
| `K3-BC-S11` | `supply_38.json:1983` | `supply_38.json:2034` |
| `K3-BC-S12` | `supply_38.json:2041` | `supply_38.json:2092` |
| `K3-BC-S23` | `supply_38.json:2099` | `supply_38.json:2150` |
| `K3-BC-S33` | `supply_38.json:2157` | `supply_38.json:2208` |
| `K5-BC-S11` | `supply_38.json:2215` | `supply_38.json:2282` |
| `L3-BC-S23` | `supply_38.json:2289` | `supply_38.json:2340` |
| `L6-BC-S13` | `supply_38.json:2347` | `supply_38.json:2414` |
| `M6-BC-S22` | `supply_38.json:2421` | `supply_38.json:2488` |
| `O2-BC-S33` | `supply_38.json:2495` | `supply_38.json:2514` |
| `O3-BC-S13` | `supply_38.json:2521` | `supply_38.json:2588` |

## Appendix B — per-development-type detail

| tile | curve key | area ha | CMAI age | rotation | V(rotation) m³/ha | supply m³/yr |
|---|---|---:|---:|---:|---:|---:|
| `E6-BC-S22` | `rsyc_volume_national_tile_coniferous_e6` | 22,091.805 | 2 | 40 | 278.783 | 153,970.616 |
| `E6-BC-S22` | `rsyc_volume_national_tile_pseu_men_e6` | 7,514.894 | 12 | 40 | 292.101 | 54,877.714 |
| `E6-BC-S22` | `rsyc_volume_national_tile_pinu_con_e6` | 9,097.992 | 8 | 40 | 295.406 | 67,189.921 |
| `E6-BC-S22` | `rsyc_volume_national_tile_broadleaf_e6` | 629.872 | 24 | 40 | 107.702 | 1,695.965 |
| `E6-BC-S23` | `rsyc_volume_national_tile_coniferous_e6` | 35,146.768 | 2 | 40 | 278.783 | 244,958.235 |
| `E6-BC-S23` | `rsyc_volume_national_tile_broadleaf_e6` | 519.339 | 24 | 40 | 107.702 | 1,398.348 |
| `E6-BC-S23` | `rsyc_volume_national_tile_pseu_men_e6` | 10,796.850 | 12 | 40 | 292.101 | 78,844.285 |
| `E6-BC-S23` | `rsyc_volume_national_tile_pinu_con_e6` | 37,240.410 | 8 | 40 | 295.406 | 275,025.555 |
| `F2-BC-S33` | `rsyc_volume_national_tile_coniferous_f2` | 13,092.228 | 2 | 40 | 300.160 | 98,244.090 |
| `F2-BC-S33` | `rsyc_volume_national_tile_pseu_men_f2` | 2,727.823 | 12 | 40 | 232.028 | 15,823.291 |
| `F2-BC-S33` | `rsyc_volume_national_tile_generic_f2` | 395.631 | 13 | 40 | 344.236 | 3,404.762 |
| `F4-BC-S23` | `rsyc_volume_national_tile_pseu_men_f4` | 46,173.933 | 12 | 40 | 414.453 | 478,423.177 |
| `F4-BC-S23` | `rsyc_volume_national_tile_coniferous_f4` | 15,461.454 | 2 | 40 | 312.748 | 120,888.313 |
| `F4-BC-S23` | `rsyc_volume_national_tile_pinu_con_f4` | 82,950.373 | 8 | 40 | 190.506 | 395,062.767 |
| `F4-BC-S23` | `rsyc_volume_national_tile_broadleaf_f4` | 435.097 | 24 | 40 | 249.369 | 2,712.491 |
| `F4-BC-S31` | `rsyc_volume_national_tile_coniferous_f4` | 55,590.611 | 2 | 40 | 312.748 | 434,645.745 |
| `F4-BC-S31` | `rsyc_volume_national_tile_pseu_men_f4` | 12,267.115 | 12 | 40 | 414.453 | 127,103.579 |
| `F4-BC-S31` | `rsyc_volume_national_tile_broadleaf_f4` | 3,142.387 | 24 | 40 | 249.369 | 19,590.332 |
| `F4-BC-S31` | `rsyc_volume_national_tile_pinu_con_f4` | 362.421 | 8 | 40 | 190.506 | 1,726.078 |
| `F5-BC-S12` | `rsyc_volume_national_tile_pinu_con_f5` | 56,153.792 | 8 | 40 | 223.339 | 313,532.972 |
| `F5-BC-S12` | `rsyc_volume_national_tile_coniferous_f5` | 34,837.642 | 2 | 40 | 244.693 | 213,113.555 |
| `F5-BC-S12` | `rsyc_volume_national_tile_pseu_men_f5` | 25,188.990 | 12 | 40 | 264.246 | 166,402.486 |
| `F5-BC-S12` | `rsyc_volume_national_tile_generic_f5` | 1,047.972 | 13 | 40 | 216.610 | 5,675.039 |
| `F5-BC-S33` | `rsyc_volume_national_tile_pseu_men_f5` | 22,788.985 | 12 | 40 | 264.246 | 150,547.669 |
| `F5-BC-S33` | `rsyc_volume_national_tile_coniferous_f5` | 61,913.458 | 2 | 40 | 244.693 | 378,745.414 |
| `F5-BC-S33` | `rsyc_volume_national_tile_pinu_con_f5` | 8,219.566 | 8 | 40 | 223.339 | 45,893.694 |
| `F5-BC-S33` | `rsyc_volume_national_tile_generic_f5` | 2,149.717 | 13 | 40 | 216.610 | 11,641.275 |
| `F6-BC-S21` | `rsyc_volume_national_tile_coniferous_f6` | 30,370.602 | 2 | 40 | 240.357 | 182,495.030 |
| `F6-BC-S21` | `rsyc_volume_national_tile_pseu_men_f6` | 6,419.159 | 12 | 40 | 255.905 | 41,067.373 |
| `F6-BC-S21` | `rsyc_volume_national_tile_broadleaf_f6` | 414.363 | 24 | 40 | 90.821 | 940.819 |
| `F6-BC-S21` | `rsyc_volume_national_tile_pinu_con_f6` | 1,367.257 | 8 | 40 | 230.682 | 7,885.031 |
| `F6-BC-S33` | `rsyc_volume_national_tile_coniferous_f6` | 33,328.578 | 2 | 40 | 240.357 | 200,269.322 |
| `F6-BC-S33` | `rsyc_volume_national_tile_pinu_con_f6` | 6,365.575 | 8 | 40 | 230.682 | 36,710.547 |
| `F6-BC-S33` | `rsyc_volume_national_tile_pseu_men_f6` | 13,598.259 | 12 | 40 | 255.905 | 86,996.568 |
| `F6-BC-S33` | `rsyc_volume_national_tile_broadleaf_f6` | 929.071 | 24 | 40 | 90.821 | 2,109.470 |
| `G3-BC-S23` | `rsyc_volume_national_tile_pseu_men_g3` | 4,232.322 | 12 | 40 | 309.192 | 32,714.963 |
| `G3-BC-S23` | `rsyc_volume_national_tile_coniferous_g3` | 22,963.825 | 2 | 40 | 270.258 | 155,154.065 |
| `G3-BC-S23` | `rsyc_volume_national_tile_pinu_con_g3` | 754.294 | 8 | 40 | 110.871 | 2,090.724 |
| `G3-BC-S23` | `rsyc_volume_national_tile_broadleaf_g3` | 622.006 | 24 | 40 | 122.755 | 1,908.862 |
| `G3-BC-S31` | `rsyc_volume_national_tile_coniferous_g3` | 18,837.689 | 2 | 40 | 270.258 | 127,276.007 |
| `G3-BC-S31` | `rsyc_volume_national_tile_pseu_men_g3` | 5,990.520 | 12 | 40 | 309.192 | 46,305.471 |
| `G3-BC-S31` | `rsyc_volume_national_tile_broadleaf_g3` | 1,122.444 | 24 | 40 | 122.755 | 3,444.644 |
| `G3-BC-S31` | `rsyc_volume_national_tile_pinu_con_g3` | 79.430 | 8 | 40 | 110.871 | 220.161 |
| `G4-BC-S32` | `rsyc_volume_national_tile_pinu_con_g4` | 22,757.877 | 8 | 40 | 133.575 | 75,997.181 |
| `G4-BC-S32` | `rsyc_volume_national_tile_coniferous_g4` | 10,084.402 | 2 | 40 | 235.479 | 59,366.572 |
| `G4-BC-S32` | `rsyc_volume_national_tile_pseu_men_g4` | 21,161.098 | 12 | 40 | 232.369 | 122,929.802 |
| `G4-BC-S32` | `rsyc_volume_national_tile_generic_g4` | 230.168 | 13 | 40 | 185.723 | 1,068.687 |
| `G4-BC-S32` | `rsyc_volume_national_tile_pinu_pon_g4` | 251.791 | 34 | 40 | 67.695 | 426.124 |
| `G5-BC-S22` | `rsyc_volume_national_tile_pinu_con_g5` | 23,230.458 | 8 | 40 | 177.937 | 103,338.877 |
| `G5-BC-S22` | `rsyc_volume_national_tile_pseu_men_g5` | 46,013.012 | 12 | 40 | 226.539 | 260,593.235 |
| `G5-BC-S22` | `rsyc_volume_national_tile_coniferous_g5` | 63,398.259 | 2 | 40 | 215.098 | 340,921.533 |
| `G5-BC-S22` | `rsyc_volume_national_tile_broadleaf_g5` | 9,424.609 | 24 | 40 | 91.416 | 21,538.975 |
| `G5-BC-S31` | `rsyc_volume_national_tile_pinu_con_g5` | 55,672.600 | 8 | 40 | 177.937 | 247,655.208 |
| `G5-BC-S31` | `rsyc_volume_national_tile_pseu_men_g5` | 30,939.812 | 12 | 40 | 226.539 | 175,226.645 |
| `G5-BC-S31` | `rsyc_volume_national_tile_coniferous_g5` | 34,592.307 | 2 | 40 | 215.098 | 186,018.709 |
| `G5-BC-S31` | `rsyc_volume_national_tile_broadleaf_g5` | 16,186.441 | 24 | 40 | 91.416 | 36,992.446 |
| `G6-BC-S13` | `rsyc_volume_national_tile_coniferous_g6` | 37,149.009 | 2 | 40 | 214.471 | 199,184.585 |
| `G6-BC-S13` | `rsyc_volume_national_tile_pseu_men_g6` | 8,898.792 | 12 | 40 | 285.854 | 63,593.818 |
| `G6-BC-S13` | `rsyc_volume_national_tile_pinu_con_g6` | 2,581.513 | 8 | 40 | 170.923 | 11,031.008 |
| `G6-BC-S13` | `rsyc_volume_national_tile_broadleaf_g6` | 878.782 | 24 | 40 | 90.132 | 1,980.152 |
| `G6-BC-S21` | `rsyc_volume_national_tile_coniferous_g6` | 22,791.564 | 2 | 40 | 214.471 | 122,203.212 |
| `G6-BC-S21` | `rsyc_volume_national_tile_pseu_men_g6` | 956.797 | 12 | 40 | 285.854 | 6,837.601 |
| `G6-BC-S21` | `rsyc_volume_national_tile_pinu_con_g6` | 219.766 | 8 | 40 | 170.923 | 939.076 |
| `G6-BC-S21` | `rsyc_volume_national_tile_broadleaf_g6` | 87.542 | 24 | 40 | 90.132 | 197.258 |
| `H2-BC-S21` | `rsyc_volume_national_tile_coniferous_h2` | 27,747.997 | 2 | 40 | 265.008 | 183,836.214 |
| `H2-BC-S21` | `rsyc_volume_national_tile_pseu_men_h2` | 210.966 | 12 | 40 | 211.517 | 1,115.570 |
| `H2-BC-S21` | `rsyc_volume_national_tile_generic_h2` | 254.780 | 13 | 40 | 318.153 | 2,026.473 |
| `H2-BC-S32` | `rsyc_volume_national_tile_coniferous_h2` | 33,775.797 | 2 | 40 | 265.008 | 223,771.634 |
| `H2-BC-S32` | `rsyc_volume_national_tile_generic_h2` | 335.008 | 13 | 40 | 318.153 | 2,664.593 |
| `H2-BC-S32` | `rsyc_volume_national_tile_pseu_men_h2` | 113.784 | 12 | 40 | 211.517 | 601.680 |
| `H6-BC-S31` | `rsyc_volume_national_tile_coniferous_h6` | 26,359.225 | 2 | 40 | 182.477 | 120,248.764 |
| `H6-BC-S31` | `rsyc_volume_national_tile_pice_mar_h6` | 32.067 | 25 | 40 | 169.894 | 136.201 |
| `H6-BC-S31` | `rsyc_volume_national_tile_broadleaf_h6` | 811.970 | 24 | 40 | 127.650 | 2,591.191 |
| `H6-BC-S31` | `rsyc_volume_national_tile_pinu_con_h6` | 2,197.246 | 8 | 40 | 171.531 | 9,422.406 |
| `H6-BC-S31` | `rsyc_volume_national_tile_pseu_men_h6` | 806.171 | 12 | 40 | 100.190 | 2,019.249 |
| `I2-BC-S23` | `rsyc_volume_national_tile_coniferous_i2` | 15,333.864 | 2 | 40 | 225.109 | 86,294.904 |
| `I2-BC-S23` | `rsyc_volume_national_tile_generic_i2` | 209.942 | 13 | 40 | 231.894 | 1,217.108 |
| `I2-BC-S23` | `rsyc_volume_national_tile_pinu_con_i2` | 5.004 | 8 | 40 | 112.491 | 14.073 |
| `I3-BC-S13` | `rsyc_volume_national_tile_pinu_con_i3` | 129,972.803 | 8 | 40 | 114.588 | 372,332.630 |
| `I3-BC-S13` | `rsyc_volume_national_tile_coniferous_i3` | 7,018.562 | 2 | 40 | 178.325 | 31,289.649 |
| `I3-BC-S13` | `rsyc_volume_national_tile_broadleaf_i3` | 453.499 | 24 | 40 | 119.713 | 1,357.240 |
| `I3-BC-S13` | `rsyc_volume_national_tile_pseu_men_i3` | 199.788 | 12 | 40 | 245.090 | 1,224.150 |
| `I5-BC-S11` | `rsyc_volume_national_tile_broadleaf_i5` | 14,910.535 | 24 | 40 | 156.023 | 58,159.837 |
| `I5-BC-S11` | `rsyc_volume_national_tile_pseu_men_i5` | 13,711.837 | 12 | 40 | 306.979 | 105,231.001 |
| `I5-BC-S11` | `rsyc_volume_national_tile_pinu_con_i5` | 22,176.291 | 8 | 40 | 232.154 | 128,707.607 |
| `I5-BC-S11` | `rsyc_volume_national_tile_coniferous_i5` | 93,748.585 | 2 | 40 | 255.232 | 598,191.831 |
| `I5-BC-S11` | `rsyc_volume_national_tile_pice_mar_i5` | 461.401 | 25 | 40 | 68.230 | 787.034 |
| `J2-BC-S33` | `rsyc_volume_national_tile_coniferous_j2` | 26,178.898 | 2 | 40 | 229.093 | 149,934.731 |
| `J2-BC-S33` | `rsyc_volume_national_tile_generic_j2` | 190.558 | 13 | 40 | 230.150 | 1,096.424 |
| `J2-BC-S33` | `rsyc_volume_national_tile_pinu_con_j2` | 14.358 | 8 | 40 | 164.792 | 59.152 |
| `J3-BC-S32` | `rsyc_volume_national_tile_coniferous_j3` | 84,175.419 | 2 | 40 | 137.117 | 288,547.829 |
| `J3-BC-S32` | `rsyc_volume_national_tile_pinu_con_j3` | 36,462.854 | 8 | 40 | 103.750 | 94,575.860 |
| `J3-BC-S32` | `rsyc_volume_national_tile_broadleaf_j3` | 2,012.872 | 24 | 40 | 123.919 | 6,235.851 |
| `J3-BC-S32` | `rsyc_volume_national_tile_pseu_men_j3` | 572.062 | 12 | 40 | 209.334 | 2,993.805 |
| `J4-BC-S31` | `rsyc_volume_national_tile_pinu_con_j4` | 45,129.251 | 8 | 40 | 108.597 | 122,522.725 |
| `J4-BC-S31` | `rsyc_volume_national_tile_coniferous_j4` | 52,589.193 | 2 | 40 | 187.750 | 246,840.866 |
| `J4-BC-S31` | `rsyc_volume_national_tile_broadleaf_j4` | 9,005.128 | 24 | 40 | 153.607 | 34,581.364 |
| `J4-BC-S33` | `rsyc_volume_national_tile_coniferous_j4` | 67,385.955 | 2 | 40 | 187.750 | 316,293.268 |
| `J4-BC-S33` | `rsyc_volume_national_tile_pinu_con_j4` | 43,322.673 | 8 | 40 | 108.597 | 117,617.994 |
| `J4-BC-S33` | `rsyc_volume_national_tile_broadleaf_j4` | 6,240.295 | 24 | 40 | 153.607 | 23,963.894 |
| `J6-BC-S11` | `rsyc_volume_national_tile_coniferous_j6` | 48,032.978 | 2 | 40 | 193.735 | 232,641.287 |
| `J6-BC-S11` | `rsyc_volume_national_tile_pinu_con_j6` | 21,952.135 | 8 | 40 | 167.767 | 92,071.295 |
| `J6-BC-S11` | `rsyc_volume_national_tile_broadleaf_j6` | 8,558.366 | 24 | 40 | 133.239 | 28,507.649 |
| `J6-BC-S11` | `rsyc_volume_national_tile_pice_mar_j6` | 9,392.844 | 25 | 40 | 87.559 | 20,560.591 |
| `K1-BC-S32` | `rsyc_volume_national_tile_coniferous_k1` | 32,244.903 | 2 | 40 | 279.835 | 225,581.265 |
| `K1-BC-S32` | `rsyc_volume_national_tile_generic_k1` | 188.489 | 13 | 40 | 267.610 | 1,261.040 |
| `K3-BC-S11` | `rsyc_volume_national_tile_coniferous_k3` | 29,073.831 | 2 | 40 | 172.976 | 125,726.529 |
| `K3-BC-S11` | `rsyc_volume_national_tile_broadleaf_k3` | 269.960 | 24 | 40 | 201.046 | 1,356.862 |
| `K3-BC-S11` | `rsyc_volume_national_tile_pinu_con_k3` | 102.074 | 8 | 40 | 163.155 | 416.348 |
| `K3-BC-S12` | `rsyc_volume_national_tile_coniferous_k3` | 60,947.922 | 2 | 40 | 172.976 | 263,562.467 |
| `K3-BC-S12` | `rsyc_volume_national_tile_pinu_con_k3` | 3,396.434 | 8 | 40 | 163.155 | 13,853.638 |
| `K3-BC-S12` | `rsyc_volume_national_tile_broadleaf_k3` | 719.017 | 24 | 40 | 201.046 | 3,613.887 |
| `K3-BC-S23` | `rsyc_volume_national_tile_broadleaf_k3` | 10,484.105 | 24 | 40 | 201.046 | 52,694.694 |
| `K3-BC-S23` | `rsyc_volume_national_tile_pinu_con_k3` | 6,596.326 | 8 | 40 | 163.155 | 26,905.608 |
| `K3-BC-S23` | `rsyc_volume_national_tile_coniferous_k3` | 80,250.820 | 2 | 40 | 172.976 | 347,035.691 |
| `K3-BC-S33` | `rsyc_volume_national_tile_coniferous_k3` | 70,378.964 | 2 | 40 | 172.976 | 304,345.953 |
| `K3-BC-S33` | `rsyc_volume_national_tile_pinu_con_k3` | 2,346.453 | 8 | 40 | 163.155 | 9,570.894 |
| `K3-BC-S33` | `rsyc_volume_national_tile_broadleaf_k3` | 7,708.443 | 24 | 40 | 201.046 | 38,743.798 |
| `K5-BC-S11` | `rsyc_volume_national_tile_coniferous_k5` | 53,518.440 | 2 | 40 | 122.393 | 163,756.951 |
| `K5-BC-S11` | `rsyc_volume_national_tile_pinu_con_k5` | 22,819.644 | 8 | 40 | 89.653 | 51,146.524 |
| `K5-BC-S11` | `rsyc_volume_national_tile_pice_mar_k5` | 2,281.541 | 25 | 40 | 49.163 | 2,804.205 |
| `K5-BC-S11` | `rsyc_volume_national_tile_broadleaf_k5` | 2,908.565 | 24 | 40 | 147.534 | 10,727.821 |
| `L3-BC-S23` | `rsyc_volume_national_tile_coniferous_l3` | 43,302.841 | 2 | 40 | 159.123 | 172,262.312 |
| `L3-BC-S23` | `rsyc_volume_national_tile_broadleaf_l3` | 865.055 | 24 | 40 | 220.798 | 4,775.062 |
| `L3-BC-S23` | `rsyc_volume_national_tile_pinu_con_l3` | 586.326 | 8 | 40 | 173.452 | 2,542.486 |
| `L6-BC-S13` | `rsyc_volume_national_tile_broadleaf_l6` | 32,260.342 | 24 | 40 | 140.420 | 113,250.243 |
| `L6-BC-S13` | `rsyc_volume_national_tile_pice_mar_l6` | 38,923.055 | 25 | 40 | 95.509 | 92,937.487 |
| `L6-BC-S13` | `rsyc_volume_national_tile_pinu_con_l6` | 4,870.965 | 8 | 40 | 130.417 | 15,881.440 |
| `L6-BC-S13` | `rsyc_volume_national_tile_coniferous_l6` | 10,566.502 | 2 | 40 | 123.022 | 32,497.689 |
| `M6-BC-S22` | `rsyc_volume_national_tile_coniferous_m6` | 3,752.484 | 2 | 40 | 123.550 | 11,590.510 |
| `M6-BC-S22` | `rsyc_volume_national_tile_broadleaf_m6` | 7,882.070 | 24 | 40 | 192.916 | 38,014.502 |
| `M6-BC-S22` | `rsyc_volume_national_tile_pice_mar_m6` | 10,348.130 | 25 | 40 | 81.606 | 21,111.686 |
| `M6-BC-S22` | `rsyc_volume_national_tile_pinu_con_m6` | 1,322.404 | 8 | 40 | 159.397 | 5,269.698 |
| `O2-BC-S33` | `rsyc_volume_national_tile_coniferous_o2` | 0.056 | 2 | 40 | 60.278 | 0.084 |
| `O3-BC-S13` | `rsyc_volume_national_tile_coniferous_o3` | 6,238.468 | 2 | 40 | 101.706 | 15,862.310 |
| `O3-BC-S13` | `rsyc_volume_national_tile_pice_mar_o3` | 1,380.587 | 25 | 40 | 65.381 | 2,256.596 |
| `O3-BC-S13` | `rsyc_volume_national_tile_pinu_con_o3` | 1,833.878 | 8 | 40 | 140.558 | 6,444.169 |
| `O3-BC-S13` | `rsyc_volume_national_tile_broadleaf_o3` | 297.797 | 24 | 40 | 184.610 | 1,374.408 |

