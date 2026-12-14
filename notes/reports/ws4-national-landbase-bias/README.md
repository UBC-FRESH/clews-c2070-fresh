# National land-base bias — six BC TSAs

Recorded 2026-12-14. This directory is the measurement evidence behind
`planning/ws4-national-rollout-plan.md` §13, which settles the national model-building logic as
**forest envelope plus per-jurisdiction harvestable share**.

## What this measures

The **forest envelope** is a national, wall-to-wall, openly licensed area:

```
forest envelope = SCANFI treed pixel (landcover classes 5/6/7)
                  minus CPCAD protected and conserved areas
                  minus Map of Forest Management in Canada classes 20/31/32/33/40/50
```

It is **not a THLB** and it is **not harvestable area**. This directory measures, in six BC TSAs
chosen to span 1.6 %–54.2 % harvestable share of the gross land base, how far the forest envelope
overstates the **published THLB**. The measurement is the reason the harvestable share is an
**input** supplied by each jurisdiction rather than a quantity derived from national layers.

Every area is computed in **EPSG:3005** (BC Albers, equal-area). All transforms start from the tile
raster's own CRS WKT — the SCANFI tile raster is NAD83 Canada Lambert with `latitude_of_origin = 0`,
which is **not** EPSG:3978 (`lat_0 = 49`); routing a tile coordinate through EPSG:3978 lands
6,598 km off.

## Files

| path | what it is |
| --- | --- |
| `tsa6_bias/report.txt` | **The six-TSA measurement report.** Read this first. Five tasks: tile sets and coverage, the decomposition inside each TSA, the ratios and the published-THLB overlay, the distribution and structure, and the vintage / null-field audit. |
| `tsa6_bias/summary.json` | The machine-readable aggregate the report is built from: per-TSA ratios, the distribution statistics (sample and population), and the correlation block. |
| `tsa6_bias/tsa04/measurement.json` … `tsa26/measurement.json` | The six per-TSA measurements. Per-TSA aggregates plus a per-tile row — **no per-pixel detail**. Keys: `boundary`, `coverage`, `totals`, `ratios`, `overlay`, `published`, `thlb_layer`, `mf_class_ha_3005`, `mf_class_treed_ha_3005`, `mf_cell_cross_check`, `tiles`. |
| `tsa6_bias/measure.py` | The six-TSA measurement script. Reads SCANFI landcover and age, CPCAD, the Map of Forest Management 2020 raster, the 30 m tiles, the FAIB THLB geodatabases and the FADM TSA boundary; writes one `measurement.json` per TSA. Read-only against every source. |
| `tsa6_bias/measure_bl.py` | The same measurement extended with **candidate national screens** (deciduous and non-merchantable species at 30 % / 50 % crown closure, age ≥ 40, age ≥ 60, and combinations). Its output directory is a run directory and is **not committed**; `analyse_screens.py` consumes it. |
| `tsa6_bias/report.py` | Assembles `report.txt` and `summary.json` from the six per-TSA `measurement.json` files. |
| `tsa6_bias/analyse_screens.py` | Reports the proxy ÷ published-THLB spread under each candidate national screen and whether the monotone relationship with THLB share weakens. |
| `tsa13_bias/measure.py` | The earlier single-TSA measurement of **Kootenay Lake (TSA 13)** — the machinery the six-TSA run reuses unchanged. |
| `tsa13_bias/candidates.py` | Selects the BC TSAs that have both a FAIB THLB geodatabase and a clean tile set — how the six were chosen. |

## What the numbers mean

**Terms.** *Forest envelope* is the quantity the scripts call `managed_ha` (the report prints it as
"proxy managed"). *Published THLB* is the timber harvesting land base figure in the jurisdiction's own
TSR rationale. *FAIB-layer THLB* is the `thlb_area_ha` sum of that TSA's FAIB geodatabase. *GLB* is
the published gross land base, *AFLB* the published area of forest land base. *Recall* is the share of
the published THLB that falls inside the envelope; *precision* is the share of the envelope that is
published THLB.

**Headline — forest envelope ÷ published THLB:**

| TSA | envelope ÷ published THLB | published THLB ÷ GLB |
| --- | ---: | ---: |
| 23 100 Mile House | 1.108362 | 54.24 % |
| 26 Quesnel | 1.394554 | 49.09 % |
| 24 Prince George | 1.749231 (1.971067 on the FAIB-layer basis) | 34.21 % |
| 13 Kootenay Lake | 2.628379 | 13.58 % |
| 08 Fort Nelson | 10.772966 | 6.39 % |
| 04 Cassiar | 22.260798 | 1.60 % |

min 1.108362, max 22.260798, max/min **20.084407**, mean 6.652382, sd 8.476040, **CV 1.274136**.

**The relationship is structural, not noise.** Spearman between envelope ÷ published THLB and
published THLB ÷ GLB is **exactly −1.000000**. The envelope is a near-constant fraction of the land
(envelope ÷ GLB 0.357–0.689, CV 0.287) while the published THLB is not (0.016–0.542, CV 0.839).

**No national correction factor exists.** The six-TSA area-weighted aggregate (3.372475; 3.587265 on
the FAIB-layer basis) would overstate 100 Mile House by 3.0× and understate Cassiar by 6.6×.

**The envelope's permitted use.** It contains **81.6 %–92.8 %** of the published THLB in every TSA
measured — a defensible envelope for where harvesting is conceivable. It is only **4.1 %–73.4 %**
published THLB, so it is never harvestable area.

**The spread cannot be narrowed with national open data.** Adding non-merchantable species at ≥ 50 %
crown closure takes the spread 20.0844 → **19.9566**, a **0.64 %** narrowing; Spearman stays
**−1.000000** under every screen; age thresholds make it worse (27.9659 at age ≥ 40, 31.2329 at
age ≥ 60). Those figures come from `analyse_screens.py` over the screen run directory, which is not
committed; the committed per-TSA files are the baseline measurement.

**Vintage and null-field audit** (`report.txt`, TASK 5):

- Prince George's FAIB layer is **345,550 ha smaller** than the TSR-published THLB (layer
  2,724,750.629 ha against published 3,070,301 ha).
- TSA 08's `aflb_fact` is **null in all 266,147 rows** (719,534 ha); the layer's `aflb_ha` sum is 0.
- TSA 04's layer `aflb_ha` **equals its full polygon area** (3,023,269.485 ha), so it is not an AFLB.
- TSA 23's layer carries 15,901 `thlb_fact`-null rows (149,846 ha).

## Deliberately not committed

Run logs, `tiles.txt`, per-TSA `discovery.json`, the superseded `measurement_oldpath.json` duplicates,
`candidates.json`, `__pycache__`, and the screen run directory. No parquet, rasters, masks or compiled
datasets are here. Total committed size is **1,021,553 bytes** (≈ 0.97 MB) across 15 files, this
README included — no file is larger than the 243,117-byte TSA 04 measurement.

## Licence caveat

The published THLB and GLB figures are quoted from the jurisdictions' own TSR rationale documents. The
FAIB geodatabase figures are **derived from an Access Only dataset** — explicitly not the Open
Government Licence. A licence/redistribution review is required before publishing raw or derived
extracts (`/srv/shared-data/gep/ws4/spatial-thlb/SOURCE_METADATA.md:41-43`). The forest envelope
itself is built only from openly licensed layers.
