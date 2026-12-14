### primary_tsa13_aac

NOT RUN: no run was selected for this basis.

### envelope_tsa13_share

**TSA 13 (Kootenay Lake) published AAC allocated to the tile by its share of the national forest envelope; the harvestable share is a jurisdiction-supplied input and cancels in the allocation; NOT an AAC and NOT a published base case**

- run: `20261214T205350Z`
- target: `129183.613310` m3/yr
- lane statuses: build=ok, validate=ok, seed=ok, simulate=ok, report=ok
- seed feasible: `True`
- profile_total_m3: `25836722.661967`
- scheduled_total_m3: `25838042.904863`
- scheduled_blocks: `39486`
- periods met (simulator vs minimum): `20/20`
- periods met (report status): `20/20` statuses `{"met": 20}`
- periods short by simulator: `[]`
- maximum shortfall: `0.000000` m3 (period `None`; 0.0 means no period fell short)
- maximum overshoot: `388.424101` m3 (period `1`)
- smallest overshoot: `6.717703` m3 (period `3`)
- standing: initial `12381105.920483` -> min `9268521.004161` vs floor `8666774.144338` (margin `601746.859823` m3, `6.9431`% of the floor) -> standing_floor_ok=`True`
- seed vs simulator: max abs difference `0.000000472` m3 against tolerance `0.001` -> within=`True`
- non-finite values: any=`False`, columns=`[]`, all-null=`{"account_values.csv": [], "product_values.csv": [], "report_targets.csv": ["maximum"], "report_accounts.csv": []}`

| period | target minimum m3 | realized m3 | status | shortfall m3 | shortfall % |
|---:|---:|---:|:--|---:|---:|
| 1 | 1291836.133 | 1292224.557 | met | -388.424 | -0.0301 |
| 2 | 1291836.133 | 1291904.095 | met | -67.962 | -0.0053 |
| 3 | 1291836.133 | 1291842.851 | met | -6.718 | -0.0005 |
| 4 | 1291836.133 | 1291868.474 | met | -32.341 | -0.0025 |
| 5 | 1291836.133 | 1292126.761 | met | -290.628 | -0.0225 |
| 6 | 1291836.133 | 1291912.526 | met | -76.393 | -0.0059 |
| 7 | 1291836.133 | 1291849.542 | met | -13.409 | -0.0010 |
| 8 | 1291836.133 | 1291875.446 | met | -39.313 | -0.0030 |
| 9 | 1291836.133 | 1291856.987 | met | -20.853 | -0.0016 |
| 10 | 1291836.133 | 1291859.651 | met | -23.518 | -0.0018 |
| 11 | 1291836.133 | 1291883.455 | met | -47.322 | -0.0037 |
| 12 | 1291836.133 | 1291875.457 | met | -39.324 | -0.0030 |
| 13 | 1291836.133 | 1291867.331 | met | -31.197 | -0.0024 |
| 14 | 1291836.133 | 1291863.561 | met | -27.428 | -0.0021 |
| 15 | 1291836.133 | 1291866.342 | met | -30.209 | -0.0023 |
| 16 | 1291836.133 | 1291883.898 | met | -47.764 | -0.0037 |
| 17 | 1291836.133 | 1291865.814 | met | -29.680 | -0.0023 |
| 18 | 1291836.133 | 1291869.601 | met | -33.468 | -0.0026 |
| 19 | 1291836.133 | 1291876.316 | met | -40.183 | -0.0031 |
| 20 | 1291836.133 | 1291870.241 | met | -34.107 | -0.0026 |

