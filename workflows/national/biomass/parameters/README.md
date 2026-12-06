# NFI biomass model parameters

These are the published model coefficients used by `workflows/national/biomass/nfi_v2b.py`.
They are the small CSV tables from the National Forest Inventory (NFI) biomass
model page, not fitted values.

## Source and licence

- Source page: <https://nfi.nfis.org/en/biomass_models>
- Publisher: Canadian Forest Service, Natural Resources Canada.
- Retrieval date: **2026-11-28**.
- Licence: **Open Government Licence – Canada (OGL-Canada)**,
  <https://open.canada.ca/en/open-government-licence-canada>.
- Attribution: Contains information licensed under the Open Government
  Licence – Canada. © His Majesty the King in Right of Canada, as represented
  by the Minister of Natural Resources Canada.

The model equations and application order are from:

> Boudewyn, P., Song, X., Magnussen, S., and Gillis, M.D. 2007.
> *Model-based, volume-to-biomass conversion for forested and vegetated land
> in Canada.* Information Report BC-X-411. Canadian Forest Service, Pacific
> Forestry Centre, Victoria, BC.

## Files

| Local file | Published table | Direct source URL |
|---|---|---|
| `appendix2_table3.csv` | Appendix 2, Table 3 — stem wood, merchantable-sized trees | <https://nfi.nfis.org/resources/biomass_models/appendix2_table3.csv> |
| `appendix2_table3a.csv` | Appendix 2, Table 3a — dead-tree biomass | <https://nfi.nfis.org/resources/biomass_models/appendix2_table3a.csv> |
| `appendix2_table4.csv` | Appendix 2, Table 4 — stem wood, non-merchantable-sized trees | <https://nfi.nfis.org/resources/biomass_models/appendix2_table4.csv> |
| `appendix2_table5.csv` | Appendix 2, Table 5 — stem wood, sapling-sized trees | <https://nfi.nfis.org/resources/biomass_models/appendix2_table5.csv> |
| `appendix2_table6.csv` | Appendix 2, Table 6 — proportion models (volume-based) | <https://nfi.nfis.org/resources/biomass_models/appendix2_table6.csv> |
| `appendix2_table7.csv` | Appendix 2, Table 7 — caps on proportion models (volume-based) | <https://nfi.nfis.org/resources/biomass_models/appendix2_table7.csv> |
| `appendix6_table14.csv` | Appendix 6, Table 14 — total volume to gross merchantable volume | <https://nfi.nfis.org/resources/biomass_models/appendix6_table14.csv> |

`appendix2_table3a.csv` is retained for provenance and future dead-tree work.
The current `nfi_v2b` API models live above-ground biomass only and does not
load Table 3a.

## PSP 12.5 cm net / 7.5 cm whole-stem ratio

`psp_merchantable_12_5_ratio.csv` is a **basis conversion** from the BC
curve whole-stem 7.5 cm gross volume to the VRI 12.5 cm net merchantable
volume. It is not an NFI model table and it is not used by `nfi_v2b`.

- Source: `data/raw/bc_faib_ground_plots/psp/faib_compiled_smries.csv.gz`
  and `faib_compiled_spcsmries.csv.gz`, FAIB PSP compiler, 23,956 visits.
- Numerator: `VHA_DWB_LIV` at `UTIL = 12.5` — net merchantable live volume,
  30 cm stump, 10 cm top DIB, BEC decay/waste/breakage.
- Denominator: `VHA_WSV_LIV` at `UTIL = 7.5` — whole-stem live volume,
  stump to tip, gross.
- Grouping: leading species group and whole-stem volume bin. The ratio in
  each cell is `sum(VHA_DWB_LIV at 12.5) / sum(VHA_WSV_LIV at 7.5)`.
- Sparse cells (n < 20) are merged with the adjacent volume bin before the
  ratio is computed; this only affects larch cells.
- The table is monotone in volume within every group. `merchantable_12_5.py`
  linearly interpolates between bin midpoints and pins the ratio at zero
  for zero volume.

The data dictionary definition is in
`data/raw/bc_faib_ground_plots/metadata/PSP_data_dictionary_2026Apr20.xlsx`
(sheets `faib_compiled_smeries` and `faib_tree_detail`).

## Integrity

SHA-256 and data-row counts (header excluded):

| File | Rows | SHA-256 |
|---|---:|---|
| `appendix2_table3.csv` | 1816 | `e4caf94bf9cff06111366b1be28c4d4d802be3a98c98e2f88322c18765f0a59e` |
| `appendix2_table3a.csv` | 9060 | `639062860d58e6ef96a713fc6c1ee820fe4bbb2b15933188472ba7e373001a0b` |
| `appendix2_table4.csv` | 1816 | `dc9314f4f3d6902be5119afc9275a8215d8a3f7d7a4c77885a724dc62f9cc67d` |
| `appendix2_table5.csv` | 638 | `af7594abe21e15860d416be74973ea271b76534b92a933bd7e3dc9a30064e680` |
| `appendix2_table6.csv` | 1816 | `85d2efa1028efc7e7d850a9b45eca60a8a9376f36b08ba834dff95a6fb925e92` |
| `appendix2_table7.csv` | 1816 | `9b0f66b746c2cf79e5188102156fefef10877f347591d90128804c7863cfda6d` |
| `appendix6_table14.csv` | 2755 | `05f4edd6f311330fbe3d91a051da47e7c0627ad297295aba1bdb842a4094bcca` |

## Precision note and numerical oracle

`CanadaForestAllometry` v0.8.7 (commit
`953d980d94a61789e693d28b183cdd84bfd001d6`) was used **only as a numerical
oracle** for validation; no R source, package data, or PDF is committed here.

The current NFI `appendix2_table5.csv` download is rounded in some rows
(for example `7.99065` instead of `7.990651974`). To reproduce the published
validation values exactly, Tables 3, 4, 5, 6, 7, and 14 above preserve the
full-precision values distributed in the oracle package's `data-raw/`
directory, which are the same NFI tables at higher printed precision. Table 3a
is the NFI download because the oracle does not use it. This is why the B5 hash
above differs from the current web download; the model semantics are
unchanged.

## Regenerating / updating

1. Download each direct URL above.
2. Replace the local CSV and update this README's retrieval date, row count,
   and SHA-256.
3. Run `pytest tests/test_nfi_v2b.py -q`; the hash test is expected to fail
   until the expected manifest is updated deliberately.
4. Re-run the published examples and, if the coefficients changed, document
   the new validated values.
