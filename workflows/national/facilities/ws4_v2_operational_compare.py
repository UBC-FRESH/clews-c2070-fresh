"""Compare the corrected v2/raw 119 Mm3 run with the raw RSYC baseline.

The experimental v1 fallback run is kept as a clearly labelled reference only.
This script writes the final diagnostic report and comparison tables under
``tmp/ws4_v2_operational/comparison`` and ``docs/ws4-v2-operational-119m.md``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from workflows.national.facilities import ws4_v2_operational_119m as runner

REPO_ROOT = runner.REPO_ROOT
TMP_ROOT = runner.TMP_ROOT
OUT = TMP_ROOT / "comparison"
DOC = REPO_ROOT / "docs/ws4-v2-operational-119m.md"

CORRECTED_ROOT = TMP_ROOT / "cases_corrected"
RAW_ROOT = TMP_ROOT / "cases_raw"
EXPERIMENTAL_ROOT = TMP_ROOT / "cases_experimental_v1_fallback"
CORRECTED_DATASET = TMP_ROOT / "dataset_corrected"
RAW_DATASET = TMP_ROOT / "dataset_raw"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _md_table(header: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _fmt(value: Any, digits: int = 6) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, str):
        return value
    return f"{float(value):,.{digits}f}"


def _pct(value: Any) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):+.4f}%"


def _schedule_rows(
    raw: Mapping[str, Any],
    corrected: Mapping[str, Any],
    section: str,
    raw_selected: Path,
    corrected_selected: Path,
) -> list[dict[str, Any]]:
    return runner._schedule_comparison(
        raw,
        corrected,
        section,
        v1_selected=raw_selected,
        v2_selected=corrected_selected,
    )


def _comparison_bundle(
    raw_root: Path, corrected_root: Path
) -> dict[str, list[dict[str, Any]]]:
    raw_s = _read_json(raw_root / "sustainable/119m/summary.json")
    cor_s = _read_json(corrected_root / "sustainable/119m/summary.json")
    raw_o = _read_json(raw_root / "operable/119m/summary.json")
    cor_o = _read_json(corrected_root / "operable/119m/summary.json")
    return {
        "schedule": _schedule_rows(
            raw_s,
            cor_s,
            "sustainable",
            raw_root / "sustainable/119m/schedule/selected_blocks.csv",
            corrected_root / "sustainable/119m/schedule/selected_blocks.csv",
        )
        + _schedule_rows(
            raw_o,
            cor_o,
            "operable",
            raw_root / "operable/119m/schedule/selected_blocks.csv",
            corrected_root / "operable/119m/schedule/selected_blocks.csv",
        ),
        "province": runner._province_comparison(
            raw_root / "sustainable/119m/sustainable_harvest_by_province.csv",
            corrected_root / "sustainable/119m/sustainable_harvest_by_province.csv",
            "sustainable",
        )
        + runner._province_comparison(
            raw_root / "operable/119m/sustainable_harvest_by_province.csv",
            corrected_root / "operable/119m/sustainable_harvest_by_province.csv",
            "operable",
        ),
        "chain": runner._chain_comparison(
            raw_root / "sustainable/119m",
            corrected_root / "sustainable/119m",
            "sustainable",
        )
        + runner._chain_comparison(
            raw_root / "operable/119m",
            corrected_root / "operable/119m",
            "operable",
        ),
        "osecan": runner._osecan_comparison(
            raw_root / "osecan/sustainable",
            corrected_root / "osecan/sustainable",
            "sustainable",
        )
        + runner._osecan_comparison(
            raw_root / "osecan/operable",
            corrected_root / "osecan/operable",
            "operable",
        ),
        "osecan_tiers": runner._osecan_tier_comparison(
            raw_root / "osecan/sustainable",
            corrected_root / "osecan/sustainable",
            "sustainable",
        )
        + runner._osecan_tier_comparison(
            raw_root / "osecan/operable",
            corrected_root / "osecan/operable",
            "operable",
        ),
    }


def _reference_rows(
    reference_root: Path,
    corrected_root: Path,
) -> list[dict[str, Any]]:
    """Corrected vs experimental v1 fallback, schedule metrics only."""
    if not (reference_root / "sustainable/119m/summary.json").is_file():
        return []
    ref_s = _read_json(reference_root / "sustainable/119m/summary.json")
    ref_o = _read_json(reference_root / "operable/119m/summary.json")
    cor_s = _read_json(corrected_root / "sustainable/119m/summary.json")
    cor_o = _read_json(corrected_root / "operable/119m/summary.json")
    rows: list[dict[str, Any]] = []
    for section, ref, cor in (
        ("sustainable", ref_s, cor_s),
        ("operable", ref_o, cor_o),
    ):
        for metric in (
            "annual_min_m3",
            "annual_max_m3",
            "annual_mean_m3",
            "period_shortfall_m3",
        ):
            rows.append(
                {
                    "section": section,
                    "metric": metric,
                    "reference_value": float(ref["schedule"][metric]),
                    "corrected_value": float(cor["schedule"][metric]),
                    "delta": float(cor["schedule"][metric])
                    - float(ref["schedule"][metric]),
                    "delta_pct": (
                        (
                            float(cor["schedule"][metric])
                            - float(ref["schedule"][metric])
                        )
                        / float(ref["schedule"][metric])
                        * 100.0
                        if float(ref["schedule"][metric])
                        else None
                    ),
                }
            )
    return rows


def _write_tables(bundle: Mapping[str, Sequence[Mapping[str, Any]]]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    specs = (
        (
            "schedule",
            "comparison_schedule_corrected_vs_raw.csv",
            ["section", "metric", "unit", "v1_value", "v2_value", "delta", "delta_pct"],
        ),
        (
            "province",
            "comparison_harvest_by_province_corrected_vs_raw.csv",
            [
                "section",
                "province",
                "metric",
                "unit",
                "v1_value",
                "v2_value",
                "delta",
                "delta_pct",
            ],
        ),
        (
            "chain",
            "comparison_chain_corrected_vs_raw.csv",
            [
                "section",
                "basis",
                "metric",
                "unit",
                "v1_value",
                "v2_value",
                "delta",
                "delta_pct",
            ],
        ),
        (
            "osecan",
            "comparison_osecan_corrected_vs_raw.csv",
            [
                "section",
                "case_key",
                "basis",
                "stream",
                "availability_case",
                "metric",
                "unit",
                "v1_value",
                "v2_value",
                "delta",
                "delta_pct",
            ],
        ),
        (
            "osecan_tiers",
            "comparison_osecan_tiers_corrected_vs_raw.csv",
            [
                "section",
                "stream",
                "availability_case",
                "metric",
                "unit",
                "v1_value",
                "v2_value",
                "delta",
                "delta_pct",
            ],
        ),
    )
    for key, name, fields in specs:
        rows = bundle[key]
        frame = pd.DataFrame(rows)
        frame = frame.reindex(columns=fields)
        frame.to_csv(OUT / name, index=False, lineterminator="\n")


def _dataset_evidence() -> tuple[dict[str, Any], dict[str, Any]]:
    corrected = _read_json(CORRECTED_DATASET / "build_summary.json")
    raw = _read_json(RAW_DATASET / "build_summary.json")
    return corrected, raw


def _report(
    *,
    corrected_dataset: Mapping[str, Any],
    raw_dataset: Mapping[str, Any],
    bundle: Mapping[str, Sequence[Mapping[str, Any]]],
    reference_rows: Sequence[Mapping[str, Any]],
    corrected_summary: Mapping[str, Any],
    raw_summary: Mapping[str, Any],
) -> str:
    mix = corrected_dataset["mix"]
    global_mix = mix["global"]
    sources = global_mix["sources"]
    v2_cells = sources["v2_core"]["curve_uids"] + sources["v2_transfer"]["curve_uids"]
    v2_area = sources["v2_core"]["area_ha"] + sources["v2_transfer"]["area_ha"]
    raw_cells = sources["raw_rsyc"]["curve_uids"]
    raw_area = sources["raw_rsyc"]["area_ha"]
    withheld_cells = sources["withheld"]["curve_uids"]
    withheld_area = sources["withheld"]["area_ha"]
    v100 = corrected_dataset["v100_delta"]
    v100_raw = v100["raw_rsyc"]
    v100_v1 = v100["v1_experimental"]
    flags = corrected_dataset["flags"]["ws4_mapped"]

    coverage_table = _md_table(
        ["Policy", "v2_core", "v2_transfer", "raw_rsyc", "withheld", "Area Mha"],
        [
            [
                "corrected v2_else_raw (cells)",
                str(sources["v2_core"]["curve_uids"]),
                str(sources["v2_transfer"]["curve_uids"]),
                str(raw_cells),
                str(withheld_cells),
                f"{global_mix['area_ha'] / 1e6:.3f}",
            ],
            [
                "corrected v2_else_raw (area share)",
                f"{sources['v2_core']['area_share'] * 100:.2f}%",
                f"{sources['v2_transfer']['area_share'] * 100:.2f}%",
                f"{raw_area / global_mix['area_ha'] * 100:.2f}%",
                f"{withheld_area / global_mix['area_ha'] * 100:.2f}%",
                f"{global_mix['area_ha'] / 1e6:.3f}",
            ],
            [
                "raw baseline (cells)",
                "0",
                "0",
                str(global_mix["curve_uids"]),
                "0",
                f"{global_mix['area_ha'] / 1e6:.3f}",
            ],
        ],
    )

    def sched_table(section: str) -> str:
        metrics = (
            "annual_min_m3",
            "annual_max_m3",
            "annual_mean_m3",
            "annual_cv",
            "period_shortfall_m3",
            "selected_blocks",
            "selected_area_ha",
        )
        if section == "operable":
            metrics += (
                "province_shortfall_m3",
                "max_nominal_control_m3",
                "max_operable_harvest_m3",
            )
        rows = [
            row
            for row in bundle["schedule"]
            if row["section"] == section and row["metric"] in metrics
        ]
        return _md_table(
            ["Metric", "Unit", "raw RSYC", "corrected v2/raw", "Delta", "Delta %"],
            [
                [
                    str(row["metric"]),
                    str(row["unit"]),
                    _fmt(row["v1_value"]),
                    _fmt(row["v2_value"]),
                    f"{float(row['delta']):+,.6f}",
                    _pct(row["delta_pct"]),
                ]
                for row in rows
            ],
        )

    province_rows = [
        row
        for row in bundle["province"]
        if row["section"] == "sustainable" and row["metric"] == "annual_119m_m3"
    ]
    province_table = _md_table(
        ["Province", "Raw Mm3/yr", "Corrected Mm3/yr", "Delta Mm3/yr", "Delta %"],
        [
            [
                str(row["province"]),
                f"{float(row['v1_value']) / 1e6:.6f}",
                f"{float(row['v2_value']) / 1e6:.6f}",
                f"{float(row['delta']) / 1e6:+.6f}",
                _pct(row["delta_pct"]),
            ]
            for row in province_rows
        ],
    )

    chain_rows = [
        row
        for row in bundle["chain"]
        if row["basis"] in ("sustainable_119m", "operable_119m")
        and row["metric"]
        in (
            "harvest_m3",
            "solid_product_m3",
            "pulp_product_odt",
            "process_residue_pj",
            "harvest_residue_gross_pj",
            "total_residue_gross_pj",
            "solid_product_share_of_harvest",
            "pulp_odt_per_m3",
        )
    ]
    chain_table = _md_table(
        [
            "Section",
            "Basis",
            "Metric",
            "Unit",
            "Raw RSYC",
            "Corrected",
            "Delta",
            "Delta %",
        ],
        [
            [
                str(row["section"]),
                str(row["basis"]),
                str(row["metric"]),
                str(row["unit"]),
                _fmt(row["v1_value"]),
                _fmt(row["v2_value"]),
                f"{float(row['delta']):+,.6f}",
                _pct(row["delta_pct"]),
            ]
            for row in chain_rows
        ],
    )

    osecan_table = _md_table(
        [
            "Section",
            "Basis",
            "Stream",
            "Availability",
            "Metric",
            "Raw RSYC",
            "Corrected",
            "Delta",
        ],
        [
            [
                str(row["section"]),
                str(row["basis"]),
                str(row["stream"]),
                str(row["availability_case"]),
                str(row["metric"]),
                _fmt(row["v1_value"]),
                _fmt(row["v2_value"]),
                f"{float(row['delta']):+,.6f}",
            ]
            for row in bundle["osecan"]
            if row["metric"] == "pj"
        ],
    )
    tier_table = _md_table(
        ["Section", "Stream", "Availability", "Metric", "Raw RSYC", "Corrected"],
        [
            [
                str(row["section"]),
                str(row["stream"]),
                str(row["availability_case"]),
                str(row["metric"]),
                str(row["v1_value"]),
                str(row["v2_value"]),
            ]
            for row in bundle["osecan_tiers"]
            if row["metric"] in ("tier_primary", "tier_secondary")
        ],
    )
    reference_table = _md_table(
        [
            "Section",
            "Metric",
            "Experimental v1 fallback",
            "Corrected",
            "Delta",
            "Delta %",
        ],
        [
            [
                str(row["section"]),
                str(row["metric"]),
                _fmt(row["reference_value"]),
                _fmt(row["corrected_value"]),
                f"{float(row['delta']):+,.6f}",
                _pct(row["delta_pct"]),
            ]
            for row in reference_rows
        ],
    )

    experimental_text = (
        "The archived experimental v1-fallback case run is retained only as "
        "`experimental_reference`; it is invalid as a v2 supply result."
        if reference_rows
        else "No experimental v1-fallback reference is retained."
    )
    validations = corrected_summary["validations"]
    return f"""# WS4 119 Mm3 on the corrected v2/raw operational curve set

**Status:** flagged diagnostic. This is not a validated national yield, AAC,
policy supply, legal THLB, investment case, official OSeCAN change, or chain
v5.1 revision.

## 1. Correction and source policy

The earlier v2 run used the experimental v1 transform as a fallback for cells
without a v2 operational curve. That transform is an unfitted, hand-made
experiment (`experimental_no_fit`), not a production curve and not a valid
fallback or baseline. That run is retained only as an
`experimental_reference`.

The corrected policy is `v2_else_raw`:

- `v2_core` and `v2_transfer` are used where the cell is fitted, not
  regression-flagged, and supported.
- Cells without eligible v2 coverage use **raw RSYC** (`b1 * exp(-b4*age) *
  (1 - exp(-b2*age))**b3`), not v1.
- If raw RSYC is unavailable, the cell/curve is withheld. No cell was
  withheld in this build.

The primary comparison below is corrected v2/raw versus the all-raw RSYC
baseline. The experimental v1-fallback run is a separate, clearly labelled
reference.

## 2. Coverage

{coverage_table}

The supplied diagnostic flag was 47.7% of curves / about 51% of area on v2.
The corrected build measures {v2_cells / global_mix["curve_uids"] * 100:.2f}%
of all operational cells and {v2_area / global_mix["area_ha"] * 100:.2f}% of
operational area as v2, with {raw_cells:,} raw RSYC cells and
{withheld_cells:,} withheld cells.

- Corrected dataset: {v2_cells:,} of {global_mix["curve_uids"]:,} cells
  ({v2_cells / global_mix["curve_uids"] * 100:.2f}%) and
  {v2_area / global_mix["area_ha"] * 100:.2f}% of area use v2;
  {raw_cells:,} cells and {raw_area / global_mix["area_ha"] * 100:.2f}% of
  area use raw RSYC; {withheld_cells:,} cells are withheld.
- WS4-mapped cells: {mix["ws4_mapped"]["sources"]["v2_core"]["curve_uids"] + mix["ws4_mapped"]["sources"]["v2_transfer"]["curve_uids"]:,}
  of {mix["ws4_mapped"]["curve_uids"]:,} use v2
  ({(mix["ws4_mapped"]["sources"]["v2_core"]["area_ha"] + mix["ws4_mapped"]["sources"]["v2_transfer"]["area_ha"]) / mix["ws4_mapped"]["area_ha"] * 100:.2f}%
  of mapped area); {mix["ws4_mapped"]["sources"]["raw_rsyc"]["curve_uids"]:,}
  cells use raw RSYC
  ({mix["ws4_mapped"]["sources"]["raw_rsyc"]["area_ha"] / mix["ws4_mapped"]["area_ha"] * 100:.2f}%
  of mapped area); {mix["ws4_mapped"]["sources"]["withheld"]["curve_uids"]:,}
  cells are withheld.
- WS4 mapping: {corrected_dataset["operational_curves"]["ws4_curves_mapped"]}
  of {corrected_dataset["operational_curves"]["ws4_curves_in_dataset"]} curves
  mapped, {corrected_dataset["operational_curves"]["ws4_mapped_cell_curves"]:,}
  operational cells attached.
- Flags in the corrected WS4-mapped cells: regression
  {flags["regression_rows"]:,} rows ({flags["regression_area_share"] * 100:.2f}%
  area), no-level {flags["no_level_rows"]:,} rows, SCANFI-unsupported
  {flags["unsupported_rows"]:,} rows. These use raw RSYC.
- National holdout gate: `failed`. BC core and ON fallback are present and
  flagged, not resolved.

V100 is not preserved. Corrected vs raw RSYC V100: max
{v100_raw["max_abs_delta_m3_ha"]:.6f} m3/ha, mean
{v100_raw["mean_abs_delta_m3_ha"]:.6f} m3/ha, median
{v100_raw["median_abs_delta_m3_ha"]:.6f} m3/ha;
{v100_raw["curves_over_0_01_m3_ha"]} of {v100_raw["n_curves"]} curves exceed
0.01 m3/ha. Corrected vs experimental v1 V100: max
{v100_v1["max_abs_delta_m3_ha"]:.6f} m3/ha (reference only).

## 3. Sustainable 119 Mm3/yr

{sched_table("sustainable")}

Annual harvest by province on the chain-scaled 119 Mm3 basis:

{province_table}

## 4. Operable 119 Mm3/yr

{sched_table("operable")}

The operable landbase reuses the unchanged `screen_core30` mask. It is an
area-share proxy, not legal THLB, a slope screen, or a road/tenure overlay.
No target is forced.

## 5. Chain residues and product shares

{chain_table}

`solid_product_share_of_harvest` is solid product m3 divided by harvest m3;
`pulp_odt_per_m3` uses the same harvest denominator. The sustainable primary
basis is the achieved 100-year average scaled to the frozen 118,977,339.1
m3/yr control; the operable primary basis is the first-period annual average.

## 6. OSeCAN outputs

{osecan_table}

{tier_table}

## 7. Experimental v1-fallback reference

{experimental_text}

{reference_table}

## 8. Integrity evidence

- WS4 validate: `{validations["ws4_validate"]}`.
- v1 dataset (`experimental_no_fit`, read-only) byte-identical:
  `{validations["v1_dataset_unchanged"]}`.
- Frozen chain v5.1 unchanged: `{validations["chain_v51_unchanged"]}`
  (tree SHA-256 `{corrected_summary.get("chain_v51_state", {}).get("tree_sha256")}`).
- Official OSeCAN unchanged: `{validations["official_osecan_unchanged"]}`
  ({validations["official_osecan_file_count"]} files, SHA-256
  `{validations["official_osecan_tree_sha256"]}`).
- No unexpected deletions: `{validations["no_unexpected_deletions"]}`.
- v2 source commit: `{corrected_dataset["source_commit"]}`.

## 9. Is the diagnostic still meaningful?

Yes, but only as a bounded operational-curve sensitivity. About half of the
operational area is v2 and about half is raw RSYC; the corrected run isolates
the effect of replacing raw RSYC with the fitted v2 operational curves on the
v2-covered area. The national holdout gate failed and no national validation
is claimed. The result is not an AAC, policy supply, or investment case.

## 10. Caveats

- v1 is `experimental_no_fit` wherever it appears; it is not production and
  not a valid fallback or baseline.
- Raw RSYC is the fitted yield model, not a merchantable-volume conversion.
- The v2 operational set is fitted on a subset of the national domain; its
  coverage is reported above.
- Official OSeCAN, chain v5.1, and the v1 experimental dataset are unchanged.
"""


def main() -> None:
    corrected_dataset, raw_dataset = _dataset_evidence()
    bundle = _comparison_bundle(RAW_ROOT, CORRECTED_ROOT)
    _write_tables(bundle)
    reference_rows = _reference_rows(EXPERIMENTAL_ROOT, CORRECTED_ROOT)
    corrected_summary = _read_json(CORRECTED_ROOT / "summary.json")
    raw_summary = _read_json(RAW_ROOT / "summary.json")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(
        _report(
            corrected_dataset=corrected_dataset,
            raw_dataset=raw_dataset,
            bundle=bundle,
            reference_rows=reference_rows,
            corrected_summary=corrected_summary,
            raw_summary=raw_summary,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "doc": str(DOC),
                "corrected_sustained": corrected_summary["sustainable"]["schedule"][
                    "sustained"
                ],
                "corrected_operable_mean": corrected_summary["operable"]["schedule"][
                    "annual_mean_m3"
                ],
                "raw_operable_mean": raw_summary["operable"]["schedule"][
                    "annual_mean_m3"
                ],
                "comparison_dir": str(OUT),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
