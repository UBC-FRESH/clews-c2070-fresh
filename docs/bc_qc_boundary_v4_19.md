> **v4.20 supersession:** this page records the v4.19 boundary audit. The
> scientific-support review in `docs/bc_qc_curve_evidence_v4_20.md` is the
> current default: BC is **11 operational / 269 review / 205 no-model** and the
> combined surface is **167 / 631 / 361**. The 256/362 review tables below are
> retained as the pre-v4.20 boundary census.

# BC/QC v2 boundary and metadata contract (v4.19)

Read-only boundary audit of the published `national-portal-v4.19` BC/QC yield
surface. No grade, threshold, model, or payload curve was changed. BC remains
**24 operational / 256 review / 205 no-model**; QC remains the live v4.16
**156 operational / 362 review / 156 BFEC no-model**; total **180 / 618 / 361**.
The one-row-per-curve evidence is `tmp/p4_2/p4_2_reason_audit.csv` (1,159 rows).

## Counts and conservation

| Province | Curves | Operational | Review | No model | Operational payloads |
|---|---:|---:|---:|---:|---:|
| BC | 485 | 24 | 256 | 205 | 24 |
| QC | 674 | 156 | 362 | 156 | 156 |
| Total | 1,159 | 180 | 618 | 361 | 180 |

- BC 24 + 256 + 205 = 485; QC 156 + 362 + 156 = 674.
- `v2_status.counts` is the authoritative grade count. Payload files no longer
  use `modelled`/`no_model` for their own, different purpose.
- The 24 BC operational UIDs are unchanged: `771, 778, 783, 796, 1113, 1117,
  1124, 1125, 1128, 1257, 1260, 1364, 1596, 1601, 1777, 1945, 2107, 2421,
  2424, 2452, 2661, 2672, 2678, 2924`.

## Integrity proofs

| Check | BC | QC | Result |
|---|---:|---:|---|
| Blank `reason` on review + no-model | 0/461 | 0/518 | pass |
| Blank `reason_code` on review + no-model | 0/461 | 0/518 | pass |
| Review records with reason + code | 256/256 | 362/362 | pass |
| No-model/BFEC records with reason + code | 205/205 | 156/156 | pass |
| Operational records with potential + landscape | 24/24 | 156/156 | pass |
| Operational payloads at 200 points x 2 modes | 24/24 | 156/156 | pass |
| Non-operational records carrying a payload | 0 | 0 | pass |
| Raw reference arrays at 200 points | 485/485 | 674/674 | pass |

An operational payload means `modes == ["potential", "landscape"]` and both
`v2_potential` and `v2_landscape` are 200-point arrays. Every record also has a
200-point `raw` base curve; that is not an operational v2 payload. No review,
no-model, or BFEC record has a v2 array or a non-empty mode list.

## BC review boundary (256)

| Cause (`casebook_cause`) | Curves | Class | Examples |
|---|---:|---|---|
| `no_species_cloud` | 114 | fit-limited | 1025, 1110, 1111, 1112 |
| `donor_gate` | 46 | data-limited | 1142, 1412, 1417, 1442 |
| `quality_gate` | 37 | gate-limited | 1021, 1026, 1116, 1119 |
| `heldout_bias` | 34 | fit-limited | 1020, 1024, 1107, 1108 |
| `low_r2` | 12 | fit-limited | 1115, 1413, 1420, 2103 |
| `in_sample_bias` | 8 | fit-limited | 1764, 1769, 1775, 2244 |
| `bec_mixing` | 3 | data-limited | 794, 1696, 3090 |
| `visual_artifact` | 2 | gate-limited | 773, 800 |

The 37 `quality_gate` records are shape-gate demotions, not fit failures alone:
the gate flags are multiple peaks (15), flat plateau (15), unstable V_sane (10),
level-local median (13), CMAI age (9), BEC mixing (3), CMAI value (3), level (2),
level support (2), peak/V100 (2), evidence (2), and terminal collapse (1); flags
overlap. The two `visual_artifact` records are the v4.18 773/800 demotions.

## BC no-model boundary (205)

| Cause (`casebook_cause`) | Curves | Class | Examples |
|---|---:|---|---|
| `no_species_or_group` | 104 | data-limited | 1022, 1023, 1109, 1365 |
| `no_tile_psp` | 101 | data-limited | 1822, 1823, 1824, 1825 |

No-model is an applicability outcome, not a modelled zero. These curves have no
species/group evidence or no same-tile PSP support, so no total-volume curve is
claimed.

## QC review boundary (362)

| Cause (`casebook_cause`) | Curves | Class | Examples |
|---|---:|---|---|
| `five_param_unacceptable` | 179 | fit-limited | 1000, 1001, 1002, 1005 |
| `heldout_bias` | 55 | fit-limited | 1011, 1015, 1016, 1035 |
| `hard_gate:cmai_value` | 52 | gate-limited | 1299, 1301, 1302, 1303 |
| `hard_gate:cmai_value+peak_v100` | 36 | gate-limited | 1017, 1018, 1019, 1040 |
| `hard_gate:cmai_age` | 21 | gate-limited | 120, 124, 216, 219 |
| `hard_gate:flat_plateau+terminal_collapse+peak_v100+level_support` | 19 | gate-limited | 1013, 1014, 1037, 1038 |

The eight flat tolerant-hardwood curves are included in the 362 review set with
`payload_available=false`; they were demoted in v4.17 and are not operational in
this v4.16-frozen publication. QC review is 234 fit-limited and 128 gate-limited.

## QC BFEC no-model boundary (156)

All 156 are `bfec_merchantable_prior`: a merchantable managed/AAC prior, not
total-volume truth, with no v2 payload. The prior lacks same-tile/species/BEC
points for 151 curves. Five records, `3083`-`3087` (tile M29), carry no
BEC/dom_bio label at all; all five are BFEC prior. No BEC or dom_bio was
invented for them. More broadly, 58 BFEC-prior payload records have no
`qc_dom_bio` string; this is recorded in the QC payload metadata and is not a
grade change.

## What limits the surface

- **Fit-limited:** BC 168 review (no species cloud, held-out bias, low R2,
  in-sample bias) and QC 234 review (five-parameter unacceptable, held-out
  bias). More data or a better fit could change these; no threshold was moved.
- **Gate-limited:** BC 39 review (37 hard-gate + 2 visual-artifact demotions)
  and QC 128 review (hard-gate failures). The fitted curve exists but does not
  meet the published shape/level gate.
- **Data-limited:** BC 205 no-model + 46 donor-gated review; QC 156 BFEC prior
  + 0 review. No same-tile/species evidence or only a merchantable prior is
  available. These are applicability outcomes.

The model is not reopened by this pass. No curve was promoted, demoted, or
refitted.

## Metadata contract changes (v4.19)

- `v2_bc.json` / `v2_qc.json` payload counts now use
  `with_operational_payload` / `without_operational_payload` and
  `with_ratio_model` / `without_ratio_model`. `operational_payloads` and the
  ambiguous `modelled` / `no_model` payload keys are removed. The same contract
  is mirrored in `index.json` (`*_count` fields) and enforced in `ui/app.js`.
- BC review candidate labels: the brief cited 44 review curves with a candidate
  `casebook_grade`; the artifact actually contained **39** (24 provisional +
  15 group). All 39 now use `casebook_candidate_grade` with
  `candidate_only=true`; **0 review curves retain `casebook_grade`**. The 24
  operational curves keep their authoritative `casebook_grade`.
- Verified overrides: `771` and `1125` carry `verified_override=true` and a
  short `override_reason` in `v2_bc.json` and `v2_status.json`. Their VERIFIED
  label, grade, and payload are unchanged. The status gate records the two UIDs
  and reasons.
- QC missing BEC/dom_bio: `v2_qc.json` metadata records the 58 missing
  `qc_dom_bio` labels, the five `3083`-`3087` missing BEC/dom_bio records, and
  states that no BEC was invented. No QC grade changed.

## Publication

`ui_publications/national-portal-v4.19` is built from the live app and the
frozen v4.16 QC surface with the contract above. Live `http://127.0.0.1:8131/`
returns 200, the release chip is `v4.19 · ui-national-portal-v4.19`, the yield
header reads 180 operational / 618 review / 361 broken, there are zero console
errors, and 120/120 payload files match the publication manifest. No tag,
release, merge, WS4, OSeCAN, chain, or data-submodule change is made.
