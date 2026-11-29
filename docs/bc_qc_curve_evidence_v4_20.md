# BC curve evidence and supported subset (v4.20)

This is a scientific-support review of the BC v2 curves, not a threshold
scorecard. A curve is in the default set only when its population, fit,
validation, and stand trajectory support it. Diagnostics (local level,
decade-to-decade change, top plateau) are evidence; they are not the product
language.

BC is **11 operational / 269 review / 205 no-model**. QC stays the live v4.16
**156 / 362 / 156**. Combined **167 / 631 / 361**. No model was refitted and no
new curve was rescued. The row-level evidence is
`tmp/p4_2/p4_2_reason_audit.csv` (1,159 rows).

## Default BC set (11)

| UID | Population | Fit / validation | Trajectory | Verdict |
|---|---|---|---|---|
| 771 | LARI.LAR, ICH, tile E5; exact; local n=74, 10 bins; BEC share 0.82 | R² 0.89; held-out older-half 0.500; level median |log| 0.103 | 350→437 m³/ha, single smooth rise to age 200 | VERIFIED benchmark; supported |
| 796 | LARI.LAR, IDF, tile E7; exact; local n=92, 10 bins; BEC share 1.00 | R² 0.93; held-out 0.269; level median |log| 0.040 | 261→293 m³/ha, monotone, no jump | Supported exact curve; diagnostic-anchor caveat does not affect payload |
| 1117 | LARI.LAR, ICH, tile F5; exact; local n=122, 12 bins; BEC share 0.97 | R² 0.88; held-out 0.149; level median |log| 0.010 | 376→469 m³/ha, peak 115, smooth | VERIFIED benchmark; supported |
| 1124 | CONIFEROUS group, ICH, tile F6; group; local n=665, 15 bins; BEC share 0.92 | R² 0.85; held-out 0.093; level median |log| 0.068 | 471 m³/ha, peak 98, broad top | Supported group curve; explicit group display |
| 1125 | LARI.LAR, ICH, tile F6; exact; local n=38, 10 bins; BEC share 0.86 | R² 0.62; held-out 0.467; level median |log| 0.123 | 586 m³/ha; 10-year change 306 m³/ha at age 86 | VERIFIED override; retained by explicit override, trajectory caveat |
| 1260 | PSEU.MEN, CWH, tile G2; exact; local n=627, 19 bins; BEC share 1.00 | R² 0.95; held-out 0.036; level median |log| 0.144 | 1004→1165 m³/ha, peak 153, smooth | Supported |
| 1364 | CONIFEROUS group, CWH, tile G3; group; local n=732, 16 bins; BEC share 0.94 | R² 0.91; held-out 0.318; level median |log| 0.071 | 971→1294 m³/ha, rising to age 200 | Supported group curve |
| 1777 | PSEU.MEN, SBS, tile H5; exact; local n=51, 13 bins; BEC share 0.61 | R² 0.81; held-out 0.590; level median |log| 0.081 | 544→741 m³/ha, rising to age 195 | Supported exact curve with BEC-share caveat; held-out weak |
| 1945 | CONIFEROUS group, CWH, tile I2; group; local n=122, 17 bins; BEC share 1.00 | R² 0.63; held-out 0.577; level median |log| 0.093 | 807→1396 m³/ha, rising to age 200 | Supported group curve with weak older-half validation |
| 2424 | PICE.GLA, BWBS, tile J6; exact; local n=28, 12 bins; BEC share 0.93 | R² 0.92; held-out 0.296; level median |log| 0.119 | 502→581 m³/ha, peak 135, top plateau 44 y | VERIFIED benchmark; retained with plateau caveat |
| 2678 | PINU.CON, BWBS, tile K6; exact; local n=106, 7 bins; BEC share 1.00 | R² 0.96; held-out 0.074; level median |log| 0.143 | 334→335 m³/ha, peak 105, flat top 23 y | Supported exact curve; diagnostic-anchor caveat |

The 4 VERIFIED curves (771, 1117, 1125, 2424) remain VERIFIED. 1125 and 2424
carry explicit trajectory caveats; they are benchmark overrides, not new
evidence and not newly promoted curves.

## Curves removed from the default set (13)

| UID | Population / evidence | Why not supported |
|---|---|---|
| 778 | CONIFEROUS group, ICH, tile E6; local n=96; BEC share 0.81 | 10-year step 89 m³/ha (0.198 of V100) and a top plateau; held-out 0.981; not a plausible stand trajectory |
| 783 | PSEU.MEN exact, ICH, tile E6; local n=53; BEC share 0.71 | Curve sits above the local median (level median |log| 0.199); held-out 0.429; not a local population |
| 1113 | PSEU.MEN exact, CWH, tile F4; local n=655; BEC share 0.56 | BEC mixing: only 56% of local points match the labelled BEC; level |log| 0.170; held-out 0.287 |
| 1128 | PINU.CON exact, ICH, tile F6; local n=111; BEC share 0.61 | BEC mixing; IQR presence 0.556; 10-year change 0.239 of V100 at age 64; held-out 0.486 |
| 1257 | CONIFEROUS group, CWH, tile G2; local n=1225; BEC share 1.00 | Level |log| 0.165 and a 43-year top plateau; held-out 0.104 |
| 1596 | CONIFEROUS group, CWH, tile H2; local n=1538; BEC share 1.00 | Level |log| 0.168 and a 49-year top plateau; held-out 0.308 |
| 1601 | PSEU.MEN exact, CWH, tile H2; local n=135; BEC share 1.00 | Sits well above the local median (level |log| 0.247); held-out 0.359 |
| 2107 | PINU.CON exact, SBS, tile I5; local n=333; BEC share 1.00 | Sits above the local median (level |log| 0.201); held-out 0.223 |
| 2421 | BROADLEAF group, BWBS, tile J6; local n=62; BEC share 0.82 | Level |log| 0.165; 10-year change 0.173 of V100; held-out 0.151 |
| 2452 | CONIFEROUS group, CWH, tile K1; local n=577; BEC share 1.00 | Level |log| 0.173 above the local median; held-out 0.094 |
| 2661 | PINU.CON exact, SBS, tile K5; local n=186; BEC share 0.81 | Local level |log| 0.312; curve sits above the local median; held-out 0.227 |
| 2672 | BROADLEAF group, BWBS, tile K6; local n=98; BEC share 1.00 | 10-year step 0.371 of V100 at age 115; diagnostic-anchor curve does not represent a smooth stand trajectory |
| 2924 | BROADLEAF group, BWBS, tile L6; local n=76; BEC share 1.00 | 10-year step 0.372 of V100; 91-year top plateau; level |log| 0.155 |

All 13 are explicit review/data-gap curves, not modelled zeros. The BC no-model
205 remain `no_species_or_group` (104) and `no_tile_psp` (101); they are not
part of the default set.

## First three supported curves after demotion

1. **771** — exact LARI.LAR in ICH/E5. Local population n=74 in 10 bins, BEC
   share 0.82, level median |log| 0.103, held-out 0.500. Trajectory 350→437
   m³/ha, single smooth rise. **Verdict: supported; VERIFIED benchmark.**
2. **796** — exact LARI.LAR in IDF/E7. Local population n=92 in 10 bins, BEC
   share 1.00, level median |log| 0.040, held-out 0.269. Trajectory 261→293
   m³/ha, monotone with no jump. **Verdict: supported; payload does not use the
   unstable V_sane anchor.**
3. **1117** — exact LARI.LAR in ICH/F5. Local population n=122 in 12 bins, BEC
   share 0.97, level median |log| 0.010, held-out 0.149. Trajectory 376→469
   m³/ha, peak 115, smooth. **Verdict: supported; VERIFIED benchmark.**

## QC boundary (unchanged)

QC remains the live v4.16 **156 operational / 362 review / 156 BFEC no-model**.
The 362 review are 179 five-parameter unacceptable + 55 held-out bias + 128
hard-shape/level demotions. The 156 BFEC records are a merchantable prior only,
not total-volume truth; 3083-3087 carry no BEC/dom_bio and none was invented.
No QC grade changed.

## Display label correction

An exact VDYP curve must display `PROVISIONAL — VDYP PRIOR`; only a group
display uses `OPERATIONAL — GROUP · VDYP PRIOR`. The label is derived from the
display kind, not the operational tier. 783 is now in review, so its displayed
label is the review reason; all remaining operational exact VDYP curves (1777,
1945) are labelled by display kind.

## Publication and audit

`ui_publications/national-portal-v4.20` carries the 11-curve BC set and the
frozen v4.16 QC set. Live `http://127.0.0.1:8131/` returns 200, the release
chip is `v4.20 · ui-national-portal-v4.20`, the header reads 167 operational /
631 review / 361 broken, there are zero console errors, and 120/120 payload
files match the manifest. No tag, release, merge, WS4, OSeCAN, chain, or data
change is made.
