### primary_tsa25_aac

**TSA 25 adjusted-AAC allocation scenario using the 2020 FAIB contributing-area share; post-2021 tenure alignment unverified.**

- run: `20261213T210000Z`
- target: `23420.499688` m3/yr
- lane statuses: build=ok, validate=ok, seed=ok, simulate=ok, report=ok
- seed feasible: `True`
- profile_total_m3: `4684099.937678`
- scheduled_total_m3: `4694434.477008`
- scheduled_blocks: `2134`
- periods met (simulator vs minimum): `20/20`
- periods met (report status): `20/20` statuses `{"met": 20}`
- periods short by simulator: `[]`
- maximum shortfall: `0.000000` m3 (period `None`; 0.0 means no period fell short)
- maximum overshoot: `3863.334057` m3 (period `5`)
- smallest overshoot: `10.231948` m3 (period `7`)
- standing: initial `2496555.796741` -> min `1847794.515165` vs floor `1747589.057718` (margin `100205.457447` m3, `5.7339`% of the floor) -> standing_floor_ok=`True`
- seed vs simulator: max abs difference `0.000000392` m3 against tolerance `0.001` -> within=`True`
- non-finite values: any=`False`, columns=`[]`, all-null=`{"account_values.csv": [], "product_values.csv": [], "report_targets.csv": ["maximum"], "report_accounts.csv": []}`

| period | target minimum m3 | realized m3 | status | shortfall m3 | shortfall % |
|---:|---:|---:|:--|---:|---:|
| 1 | 234204.997 | 235409.253 | met | -1204.256 | -0.5142 |
| 2 | 234204.997 | 234638.117 | met | -433.121 | -0.1849 |
| 3 | 234204.997 | 234245.208 | met | -40.211 | -0.0172 |
| 4 | 234204.997 | 234342.729 | met | -137.733 | -0.0588 |
| 5 | 234204.997 | 238068.331 | met | -3863.334 | -1.6496 |
| 6 | 234204.997 | 234252.172 | met | -47.175 | -0.0201 |
| 7 | 234204.997 | 234215.229 | met | -10.232 | -0.0044 |
| 8 | 234204.997 | 234244.094 | met | -39.098 | -0.0167 |
| 9 | 234204.997 | 235498.300 | met | -1293.303 | -0.5522 |
| 10 | 234204.997 | 234270.484 | met | -65.487 | -0.0280 |
| 11 | 234204.997 | 234230.842 | met | -25.845 | -0.0110 |
| 12 | 234204.997 | 234292.002 | met | -87.005 | -0.0371 |
| 13 | 234204.997 | 235498.300 | met | -1293.303 | -0.5522 |
| 14 | 234204.997 | 234318.636 | met | -113.639 | -0.0485 |
| 15 | 234204.997 | 234341.625 | met | -136.628 | -0.0583 |
| 16 | 234204.997 | 234254.373 | met | -49.376 | -0.0211 |
| 17 | 234204.997 | 235498.300 | met | -1293.303 | -0.5522 |
| 18 | 234204.997 | 234234.924 | met | -29.927 | -0.0128 |
| 19 | 234204.997 | 234276.772 | met | -71.776 | -0.0306 |
| 20 | 234204.997 | 234304.786 | met | -99.789 | -0.0426 |

### secondary_bc_observed

NOT RUN: no run was selected for this basis.

### sensitivity_placeholder_intensity

NOT RUN: no run was selected for this basis.

