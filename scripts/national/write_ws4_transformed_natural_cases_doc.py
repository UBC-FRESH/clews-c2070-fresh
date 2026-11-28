"""Write the corrected natural-only WS4 case documentation from the summary.

The summary is the single source of truth for the numbers.  This keeps the
documentation and the artifact consistent and makes the evidence reproducible.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_ROOT = (
    REPO_ROOT / "data/derived/national/facilities/ws4_transformed_natural_cases"
)
SUMMARY = CASES_ROOT / "summary.json"
NATURAL_METADATA = (
    REPO_ROOT / "data/derived/national/rsyc_transform_natural_v1/curve_metadata.csv"
)
LEGACY_METADATA = (
    REPO_ROOT / "data/derived/national/rsyc_transform_v1/curve_metadata.csv"
)
OUT = REPO_ROOT / "docs/ws4-transformed-natural-cases.md"

KEY_METRICS = (
    "harvest_m3",
    "solid_product_m3",
    "pulp_product_odt",
    "process_residue_pj",
    "harvest_residue_gross_pj",
    "total_residue_gross_pj",
)


def _mm3(value: float) -> str:
    return f"{float(value) / 1e6:,.4f}"


def _mha(value: float) -> str:
    return f"{float(value) / 1e6:,.3f}"


def _pct(value: float) -> str:
    return f"{float(value):+.4f}%"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _sustainable_table(summary: dict[str, Any]) -> str:
    rows = []
    for spec in ("100m", "119m", "150m"):
        case = summary["sustainable"][spec]
        schedule = case["schedule"]
        rows.append(
            [
                spec,
                f"{float(case['target']['annual_m3']) / 1e6:.6f}",
                _mm3(schedule["annual_min_m3"]),
                _mm3(schedule["annual_max_m3"]),
                _mm3(schedule["annual_mean_m3"]),
                f"{float(schedule['annual_cv']):.6f}",
                _mm3(schedule["period_shortfall_m3"]),
                str(schedule["sustained"]),
                f"{int(schedule['selected_blocks']):,}",
                _mha(schedule["selected_area_ha"]),
                f"{int(schedule['blocks_reharvested']):,}",
                f"{float(case['rotation_mean_years']):.2f}",
            ]
        )
    return _table(
        [
            "Case",
            "Target Mm3/yr",
            "Annual min",
            "Annual max",
            "Annual mean",
            "CV",
            "Period shortfall Mm3",
            "Sustained",
            "Blocks",
            "Area Mha",
            "Reharvests",
            "Mean rotation yr",
        ],
        rows,
    )


def _chain_table(summary: dict[str, Any]) -> str:
    rows = []
    for spec in ("100m", "119m", "150m"):
        chain = summary["sustainable"][spec]["chain"]
        primary = chain["basis"]["primary"]
        for metric in KEY_METRICS:
            row = next(item for item in chain["comparison"] if item["metric"] == metric)
            rows.append(
                [
                    spec,
                    metric,
                    row["unit"],
                    f"{float(row['chain_v51_value']):,.6f}",
                    f"{float(row[f'{primary}_value']):,.6f}",
                    _pct(row[f"{primary}_delta_pct"]),
                    f"{float(row['sustainable_achieved_value']):,.6f}",
                    _pct(row["sustainable_achieved_delta_pct"]),
                ]
            )
    return _table(
        [
            "Case",
            "Metric",
            "Unit",
            "v5.1",
            "Primary",
            "Delta %",
            "Achieved",
            "Delta %",
        ],
        rows,
    )


def _operable_table(summary: dict[str, Any]) -> str:
    rows = []
    for spec in ("100m", "119m", "150m"):
        case = summary["operable"][spec]
        schedule = case["schedule"]
        rows.append(
            [
                spec,
                f"{float(case['target']['annual_m3']) / 1e6:.6f}",
                _mm3(schedule["annual_min_m3"]),
                _mm3(schedule["annual_max_m3"]),
                _mm3(schedule["annual_mean_m3"]),
                _mm3(schedule["period_shortfall_m3"]),
                _mm3(schedule["province_shortfall_m3"]),
                str(schedule["sustained"]),
                str(schedule["sustained_covered_provinces"]),
                f"{int(schedule['selected_blocks']):,}",
                _mha(schedule["selected_area_ha"]),
                _mm3(case["max_sustainable"]["max_nominal_control_m3"]),
                _mm3(case["max_sustainable"]["max_operable_harvest_m3"]),
                ", ".join(schedule["shortfall_provinces"]) or "none",
            ]
        )
    return _table(
        [
            "Case",
            "Target",
            "Annual min",
            "Annual max",
            "Annual mean",
            "Period shortfall",
            "Province shortfall",
            "Sustained",
            "Covered sustained",
            "Blocks",
            "Area Mha",
            "Max nominal",
            "Max operable",
            "Shortfall provinces",
        ],
        rows,
    )


def _max_sustainability_table(summary: dict[str, Any]) -> str:
    rows = []
    for spec in ("100m", "119m", "150m"):
        max_level = summary["operable"][spec]["max_sustainable"]
        no_coverage = ", ".join(
            item["province"]
            for item in max_level.get("no_operable_coverage", [])
        ) or "none"
        pre_gap = "; ".join(
            f"{item['province']} P{item['periods'][0]}-{item['periods'][-1]} "
            f"(first P{item['first_eligible_period']}, "
            f"eligible P0 {_mm3(item['eligible_period_0_volume_m3'])})"
            for item in max_level.get("pre_eligibility_gap", [])
        ) or "none"
        binding = ", ".join(
            item["province"]
            for item in max_level.get("adequacy_shortfall_by_province", [])
        ) or "none"
        rows.append(
            [
                spec,
                _mm3(max_level["max_nominal_control_m3"]),
                _mm3(max_level["max_operable_harvest_m3"]),
                no_coverage,
                pre_gap,
                binding,
            ]
        )
    return _table(
        [
            "Case",
            "Max nominal Mm3/yr",
            "Max operable Mm3/yr",
            "No operable coverage",
            "Initial eligibility gap",
            "Nominal adequacy shortfalls",
        ],
        rows,
    )


def _osecan_text(summary: dict[str, Any]) -> str:
    parts = []
    for section in ("sustainable", "operable"):
        osecan = summary["osecan"][section]
        cases = "; ".join(
            f"{key} primary {value['primary_matches']}/7, achieved "
            f"{value['secondary_matches']}/7"
            for key, value in osecan["cases"].items()
        )
        parts.append(
            f"- {section.capitalize()}: frozen v5.1 "
            f"{osecan['frozen_matches']}/21 (`frozen_21_of_21="
            f"{str(osecan['frozen_21_of_21']).lower()}`); {cases}."
        )
    return "\n".join(parts)


def _cmai_table(summary: dict[str, Any]) -> str:
    wanted = (
        "overall",
        "area_weighted",
        "bc",
        "productive_raw",
        "productive_v100_q50",
        "productive_v100_q75",
        "ws4_model_area_weighted",
    )
    rows = []
    for row in summary["cmai_rows"]:
        if row["subset"] not in wanted:
            continue
        floor = row["expected_floor"]
        share = row["share_at_or_above_floor"]
        raw_share = row["raw_share_at_or_above_floor"]
        rows.append(
            [
                row["subset"],
                row["broad_group"],
                f"{int(row['n']):,}",
                _mha(row["area_ha"]),
                f"{float(row['cmai_median']):.3f}",
                f"{float(row['cmai_age_median']):.0f}",
                (
                    f"{float(row['cmai_raw_median']):.3f}"
                    if pd.notna(row["cmai_raw_median"])
                    else "n/a"
                ),
                f"{float(floor):.2f}" if pd.notna(floor) else "n/a",
                f"{float(share) * 100:.1f}%" if pd.notna(share) else "n/a",
                (
                    f"{float(raw_share) * 100:.1f}%"
                    if pd.notna(raw_share)
                    else "n/a"
                ),
            ]
        )
    return _table(
        [
            "Subset",
            "Group",
            "n",
            "Area Mha",
            "Natural CMAI median",
            "Natural CMAI age",
            "Raw CMAI median",
            "Expected floor",
            "Natural >= floor",
            "Raw >= floor",
        ],
        rows,
    )


def build_document(
    summary: dict[str, Any], data_commit: str | None = None
) -> str:
    legacy = pd.read_csv(LEGACY_METADATA)
    natural = pd.read_csv(NATURAL_METADATA)
    managed = legacy[legacy["transform_style"].eq("managed_extended")]
    natural_source = legacy[legacy["transform_style"].eq("natural_5param")]
    dataset = summary["dataset"]
    schedule = summary["sustainable"]
    osecan = summary["osecan"]
    dataset_mapping = dataset["mapping"]
    data_commit_text = data_commit or "(recorded in the data submodule)"
    text = f"""# WS4 sustainable and operable cases on natural-only RSYC curves

**Artifact:** `{summary["artifact"]}` **Version:** {summary["artifact_version"]}

**Status:** {summary["status"]}. The managed-basis
`national-transformed-supply-ws4-v1` release is superseded and quarantined for
total-volume use. The 100/119/150 Mm3/yr sustainable and operable cases were
rerun on a natural-only dataset. All outputs are model estimates, not AACs,
policy supply, tenure plans, legal THLB determinations, official OSeCAN changes,
or national claims.

**Labels:** `model_estimate=true`, `observed=false`, `policy_grade=false`,
`national_claim=false`, `ws4_derived=true`, `sustainable_schedule=true`,
`transformed_curves=true`, `natural_5param_only=true`,
`managed_basis_quarantined=true`, `official_osecan_changed=false`,
`chain_v51_unchanged=true`.

## 1. Diagnosis and quarantine

All {len(managed):,} `managed_extended` curves in
`data/derived/national/rsyc_transform_v1/curve_metadata.csv` are basis
artifacts. The QC BFEC donor is a managed AAC-like net merchantable volume, not
a VDYP/RSYC total volume: it is flat by age 45-50, its alpha (~0.15) maps stand
age 13 to raw age ~42, and same-age volume is 2.6-3.2x the raw RSYC curve.
They are labelled, not deleted:

| Field | Managed rows | Natural rows |
|---|---:|---:|
| Curves | {len(managed):,} | {len(natural_source):,} |
| `basis_mismatch` | {int(managed["basis_mismatch"].astype(bool).sum()):,} true | {int(natural_source["basis_mismatch"].astype(bool).sum()):,} true |
| `usable_total_volume` | {int(managed["usable_total_volume"].astype(bool).sum()):,} true | {int(natural_source["usable_total_volume"].astype(bool).sum()):,} true |
| `comparable_total_volume` | {int(managed["comparable_total_volume"].astype(bool).sum()):,} true | {int(natural_source["comparable_total_volume"].astype(bool).sum()):,} true |

Provenance columns (`transform_class`, `donor_class_id`, `donor_rule`,
`policy_rule`, `cmai_*`) are retained. The old transformed dataset, old
schedules, and old OSeCAN tables are retained and labelled superseded.

## 2. Corrected natural-only dataset

- Dataset: `{dataset["path"]}`.
- Curve library: `data/derived/national/rsyc_transform_natural_v1/`.
- The natural library rebuilds all {len(natural):,} RSYC cells with BC
  `natural_5param` donors and preserves raw V100. The
  {dataset_mapping["source_managed_cells_rebuilt"]:,} managed-basis source cells
  are replaced by natural donors.
- WS4 mapping: {dataset_mapping["ws4_curves_mapped"]} of
  {dataset_mapping["ws4_curves_in_dataset"]} referenced curves (curve 1 is
  unreferenced and unchanged), {dataset_mapping["models_mapped"]} model ids,
  {dataset_mapping["tracks_mapped"]:,} tracks.
- V100 maximum absolute error:
  {dataset["v100"]["max_abs_error_m3_ha"]:.6f} m3/ha (tolerance
  {dataset["v100"]["tolerance_m3_ha"]} m3/ha).
- `ws4 validate`: `{dataset["ws4_validate"].split("→")[0].strip()}`.
- Ages: 0 = 0, 1-200 = natural transformed volume, 201-600 = age-200 value held
  flat.
- Managed tracks use the same natural curve as natural tracks; there is no
  planting response.

## 3. Sustainable 100/119/150 Mm3/yr

{_sustainable_table(summary)}

All three full-forest cases meet every 10-year period target with zero
national period shortfall. The 100 Mm3 case has an annual floor residual
(annual minimum {_mm3(schedule["100m"]["schedule"]["annual_min_m3"])} Mm3/yr,
{_mm3(schedule["100m"]["schedule"]["annual_floor_gap_m3"])} Mm3 below the
nominal annual rate) while its minimum period remains above the period target;
this is reported, not forced. Whole blocks are selected oldest-first,
volume-aware, never split, never scaled, and never harvested below rotation.

## 4. Chain versus frozen v5.1

{_chain_table(summary)}

The 100/150 primary basis is the first-period annual average; the 119 primary
basis is the 100-year achieved average scaled to the frozen 118,977,339.1
m3/yr control, matching the prior 119 Mm3 comparison. The achieved basis is
the unscaled 100-year average. Full 22-metric tables are in
`comparison_sustainable_vs_v51.csv` and each case `chain` directory.

## 5. Operable 100/119/150 Mm3/yr

{_operable_table(summary)}

The operable landbase is the unchanged `screen_core30` province-share mask:
{summary["operable_screen"]["national"]["selected_blocks"]:,} blocks,
{_mha(summary["operable_screen"]["national"]["selected_area_ha"])} Mha. It is
an area-share proxy, not a legal THLB, slope screen, or spatial road overlay.
None of the three operable cases is sustained; provincial shortfalls are
retained, the cross-province fallback is disabled, and no target is forced.

{_max_sustainability_table(summary)}

The max-sustainable rule has three parts. First, PE and NU have no operable
tenure/mask coverage and are excluded from the common-control requirement; they
are reported as `no_operable_coverage`, not as zero harvest. Second, a covered
province whose first operable block reaches rotation after period 0 is tested
from its first eligible period; earlier periods are reported as an initial
eligibility gap and do not collapse the maximum. Third, from the first eligible
period onward the unchanged per-period even-flow target remains binding,
including positive-but-insufficient volume and zero volume caused by earlier
harvest. Rotation is never relaxed.

NS is the zero-period-0 province: its operable blocks first reach rotation in
period 2, so its periods 0-1 gap is 23.88 Mm3 per period at the 119 Mm3
control and is reported rather than used to force the maximum to zero. The
remaining cap is real, not a search artifact: NB has one eligible operable
block at period 0 with 0.016 Mm3 of eligible volume against a 62.35 Mm3 period
target at the 119 Mm3 control. That single block limits the strict common
control to roughly 0.03 Mm3/yr. Treating NB's one block as zero eligibility or
relaxing its fixed share would be a different, unapproved policy change.
Per-province evidence for every case is in
`max_sustainable_by_province.csv` under each case directory and in
`operable_eligibility_by_province.csv`.

## 6. OSeCAN handoff

{_osecan_text(summary)}

The official OSeCAN tree is unchanged in both builds:
`sustainable={osecan["sustainable"]["official_unchanged"]}`,
`operable={osecan["operable"]["official_unchanged"]}`. The 21/21 checks are the
frozen v5.1 reference positions evaluated with the frozen handoff inputs; the
7/7 checks are each case's tier positions. Changed positions are findings from
the natural harvest totals, not an official OSeCAN change.

## 7. CMAI diagnostics for the corrected natural curves

{_cmai_table(summary)}

`overall` is the unweighted cell-curve median. `area_weighted` weights cells by
RSYC area. `bc` is the BC subset. `productive_raw` uses the subset whose raw
RSYC CMAI is at or above the expected floor (conifer 1.25, deciduous 1.75
m3/ha/yr). `productive_v100_q50` and `productive_v100_q75` use the upper half
and upper quartile of raw V100 within each broad group as stand-productivity
proxies. `ws4_model_area_weighted` is the 718 model curves weighted by model
area.

The overall medians are low because northern low-productivity curves dominate
the curve count. Area weighting raises the conifer median to
{next(row["cmai_median"] for row in summary["cmai_rows"] if row["subset"] == "area_weighted" and row["broad_group"] == "conifer"):.3f}
m3/ha/yr and the deciduous median to
{next(row["cmai_median"] for row in summary["cmai_rows"] if row["subset"] == "area_weighted" and row["broad_group"] == "deciduous"):.3f}.
BC medians are
{next(row["cmai_median"] for row in summary["cmai_rows"] if row["subset"] == "bc" and row["broad_group"] == "conifer"):.3f}
(conifer) and
{next(row["cmai_median"] for row in summary["cmai_rows"] if row["subset"] == "bc" and row["broad_group"] == "deciduous"):.3f}
(deciduous). The upper-quartile V100 productive subsets reach
{next(row["cmai_median"] for row in summary["cmai_rows"] if row["subset"] == "productive_v100_q75" and row["broad_group"] == "conifer"):.3f}
and
{next(row["cmai_median"] for row in summary["cmai_rows"] if row["subset"] == "productive_v100_q75" and row["broad_group"] == "deciduous"):.3f},
inside the expected natural ranges. The `productive_raw` subset sits lower
because raw RSYC CMAI is itself an early-age artifact; that is the defect the
transform repairs.

## 8. Correction effect versus the quarantined managed-basis feed

- Sustainable schedule deltas and operable deltas versus the old managed-basis
  transformed cases are in
  `comparison_sustainable_natural_vs_managed_basis.csv` and
  `comparison_operable_natural_vs_managed_basis.csv`.
- Comparisons versus the original RSYC curves are in
  `comparison_sustainable_natural_vs_original_curves.csv` and
  `comparison_operable_natural_vs_original_curves.csv`.
- The old managed-basis rows are retained, labelled, and never used as total
  volume.

## 9. Integrity and artifacts

| Check | Value |
|---|---|
| Frozen chain v5.1 unchanged | `{summary["frozen_integrity"]["chain_v51_unchanged"]}` |
| Official OSeCAN unchanged | `{summary["frozen_integrity"]["official_osecan_unchanged"]}` |
| Original 990 m dataset unchanged | `{summary["frozen_integrity"]["original_dataset_unchanged"]}` |
| Old transformed dataset unchanged | `{summary["frozen_integrity"]["old_transformed_dataset_unchanged"]}` |
| No unexpected deletion | `{summary["d_status"]["no_unexpected_deletions"]}` |
| No under-rotation harvest | `{summary["validation"]["no_under_rotation"]}` |
| Mask matches original | `{summary["validation"]["mask_matches_original"]}` |

Artifacts:

- Natural curve library:
  `data/derived/national/rsyc_transform_natural_v1/`.
- Corrected dataset:
  `data/derived/ws4/scanfi-national-990m-transformed-natural/`.
- Schedules and chains:
  `data/derived/national/facilities/ws4_transformed_natural_cases/`.
- OSeCAN handoffs:
  `data/derived/national/facilities/ws4_transformed_natural_cases/osecan/`.
- Data submodule commit: `{data_commit_text}`.

## 10. Reproduce

```bash
.venv/bin/python -m scripts.national.quarantine_managed_basis
.venv/bin/python -m scripts.national.build_rsyc_transform_natural_v1
.venv-ws4/bin/python -m workflows.national.facilities.ws4_transformed_natural_dataset
.venv-ws4/bin/python -m workflows.national.facilities.ws4_transformed_natural_cases
.venv/bin/python -m pytest tests/test_ws4_transformed_natural_cases.py -q
```

## 11. Limitations and non-claims

- RSYC is a total-volume curve. The natural transform repairs shape and
  preserves V100; it is not a merchantable-volume conversion.
- Natural donor shapes are matched by ecoprovince, ecozone, then BC species
  group. Eastern provinces without a local natural donor use the BC province
  fallback; provenance records the distance.
- The full-forest cases use the whole 411.25 Mha estate with no operability,
  tenure, road, slope, or mill-capacity screen. The operable cases use an
  area-share proxy with no legal THLB, national slope DEM, or spatial
  road/tenure overlay.
- These schedules are model estimates, not AACs, policy supply, or investment
  cases. No national supply claim is made.
"""
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-commit", default=None)
    args = parser.parse_args()
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    document = build_document(summary, data_commit=args.data_commit)
    OUT.write_text(document, encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
