# National biomass conversion

Boudewyn et al. (2007) model-based volume-to-biomass conversion for Canadian
forest stands. Coefficients are data-driven from `parameters/`.

## Units and scope

- Input volume: gross merchantable volume, m3/ha (net merchantable in BC).
- Output biomass: oven-dry tonnes/ha.
- Output is **live** above-ground biomass: stem wood, stem bark, branches, and
  foliage, including non-merchantable and sapling trees.
- Dead-tree biomass (Table 3a) is not part of this API.

## API

```python
from workflows.national.biomass.nfi_v2b import (
    v2b,
    vol_total_to_merchantable,
    invert_agb_to_volume,
    invert_total_to_merchantable,
)

biomass = v2b(350.0, "PSEU.MEN", "BC", 13)
# {'b_total': 241.36..., 'b_bark': 33.20..., ...}

merchantable = vol_total_to_merchantable(420.0, "PSEU.MEN", "BC", 13)
solved = invert_agb_to_volume(241.36, "PSEU.MEN", "BC", 13)
```

`v2b(..., caps=True)` is the default and applies the Table 7 proportion caps
plus renormalization. This matches the current R reference implementation and
the published report's recommendation to use the caps.

`v2b(..., caps=False)` returns the uncapped Table 6 proportions. This
reproduces the legacy NFI web servlet's behaviour. The difference is material:
for BC / Montane Cordillera (14), 100% lodgepole pine (`PINU.CON`), 200 m3/ha
merchantable volume, capped live biomass is **134.8428 t/ha** and uncapped is
**148.3646 t/ha**. Callers must choose explicitly; there is no silent fallback.

## Inversion

`invert_agb_to_volume()` solves live AGB for merchantable volume by bisection
on `[0, 2000]` m3/ha. `invert_total_to_merchantable()` inverts Appendix 6
Table 14 on the same bounds. Both run a monotonicity scan and return
`converged`, `monotonic`, `iterations`, `value_check`, and `error`. Out-of-range
or non-monotone targets return `converged=False` with a `nan` volume; no
extrapolated value is returned.

## Parameter provenance

See `parameters/README.md` for source URLs, OGL-Canada attribution, SHA-256
digests, retrieval date, and the numerical-oracle commit.

## National SCANFI sample and inversion

`build_national_sample.py` builds the reusable national SCANFI 2025 forest
sample and inverts it with the jurisdiction-aware wrapper in
`national_inversion.py`.

```bash
.venv/bin/python -m workflows.national.biomass.build_national_sample \
  --max-per-stratum 30 \
  --output tmp/scanfi_national/scanfi_2025_national_sample_30.csv
```

`--max-per-stratum` defaults to 8, which keeps the original comparison sample.
The draw budget scales with the cap and is capped per frame; the summary records
the budget, available-versus-selected counts per stratum, inversion convergence,
and donor/unsupported counts. `--output` controls the CSV path; summary and
report names are derived from its stem so multiple densities coexist.

Donor resolution is fail-closed. A missing requested table may use the first
complete entry in the documented `DONOR_CANDIDATES` order for the same
province/ecozone, and the row is flagged
`donor_model:<requested>-><donor>`. Ambiguous tables, unknown jurisdictions,
and cases with no supported donor stay `unsupported_model:*`. SCANFI biomass
inversion is an estimate, not a measured volume; merchantable and total volume
remain separate model stages.
