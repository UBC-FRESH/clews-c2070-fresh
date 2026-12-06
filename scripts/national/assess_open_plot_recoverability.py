#!/usr/bin/env python3
"""Inventory additional open plot data and test v2 curve recoverability.

The script is diagnostic.  It reads the committed v2 bundle and current local
calibration status, builds the optional open-plot point sources, and reports
how many of the 506 no-model curves could become local, local-level or donor
candidates.  With ``--fit`` it also reruns the pre-registered calibration for
three explicit scenarios and writes their status bundles under the output
directory.  Nothing in the portal, WS4, OSeCAN, chain, or data submodule is
changed.
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.transform import local_calibration as lc
from workflows.national.transform.open_plot_points import (
    BC_NON_PSP_DIR,
    QC_PEP_FULL_CSV,
    load_bc_non_psp_points,
    load_qc_pep_full_points,
)

DEFAULT_OUT = REPO_ROOT / "tmp" / "v2_missing_data"
DEFAULT_STATUS = REPO_ROOT / "tmp" / "v2_local_calibration"
DEFAULT_MAGPLOT = REPO_ROOT / "data" / "raw" / "magplot" / "MAGPlot_latest_data_package.zip"
DEFAULT_FAIB_HEADER = (
    REPO_ROOT / "data" / "raw" / "bc_faib_ground_plots" / "non_psp"
    / "publish_province" / "faib_header.csv.gz"
)
DEFAULT_PEP = QC_PEP_FULL_CSV


def _md_table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    if not rows:
        return "_No rows._"
    lines = [
        "| " + " | ".join(columns) + " |",
        "|" + "|".join("---" for _ in columns) + "|",
    ]
    for row in rows:
        values = []
        for column in columns:
            value = row.get(column, "")
            if isinstance(value, float):
                values.append("" if not np.isfinite(value) else f"{value:.3f}")
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def _candidate(
    local_n: int,
    local_bins: int,
    donor_n: int,
    donor_bins: int,
    *,
    has_model_shape: bool,
    level_available: bool,
    config: lc.CalibrationConfig,
) -> str:
    if local_n >= config.value("local_fit_min_n") and local_bins >= config.value("local_fit_min_bins"):
        return "local_fit"
    if (
        local_n >= config.value("local_level_min_n")
        and local_bins >= config.value("local_level_min_bins")
        and has_model_shape
        and level_available
    ):
        return "local_level"
    if donor_n >= config.value("donor_min_n") and donor_bins >= config.value("donor_min_bins"):
        return "donor"
    return "none"


def _score_points(
    province: str,
    points: pd.DataFrame,
    curves: list[lc.CurveInput],
    config: lc.CalibrationConfig,
) -> pd.DataFrame:
    rows = []
    for curve in curves:
        if curve.province != province:
            continue
        local = lc._local_points(points, curve)
        local_bins = lc.build_bins(local, config)
        donor = lc._donor_points(points, curve)
        donor_bins = lc.build_bins(donor, config)
        level = lc._level_at_100(local_bins, config)[0] if len(local_bins) else None
        candidate = _candidate(
            len(local),
            len(local_bins),
            len(donor),
            len(donor_bins),
            has_model_shape=curve.has_model_shape,
            level_available=level is not None and np.isfinite(level) and level > 0,
            config=config,
        )
        rows.append(
            {
                "province": province,
                "curve_uid": curve.uid,
                "tile_id": curve.tile_id,
                "bec": curve.bec,
                "species": curve.species,
                "species_key": curve.species_rule.key if curve.species_rule else "",
                "group": curve.group,
                "domain": curve.domain,
                "has_model_shape": curve.has_model_shape,
                "local_n": len(local),
                "local_bins": len(local_bins),
                "donor_n": len(donor),
                "donor_bins": len(donor_bins),
                "candidate": candidate,
            }
        )
    return pd.DataFrame(rows)


def _magplot_inventory(zip_path: Path, pep_csv: Path, faib_header: Path) -> dict[str, Any]:
    if not zip_path.is_file():
        return {"available": False, "reason": f"missing MAGPlot ZIP: {zip_path}"}
    with zipfile.ZipFile(zip_path) as archive:

        def read(name: str, **kwargs) -> pd.DataFrame:
            with archive.open(name) as handle:
                return pd.read_csv(handle, **kwargs)

        sites = read(
            "magp_sites.csv",
            usecols=["magp_site_id", "province", "latitude", "longitude", "gpp_type", "flag_sites"],
        )
        sources = read("magp_site_sources.csv")
        header = read(
            "magp_tree_header.csv",
            usecols=["magp_site_id", "plot_id", "meas_num", "meas_year", "meas_plot_size"],
        )
        site_counts = sites["province"].value_counts().to_dict()
        header_sites = set(header["magp_site_id"].astype(str))
        remeasured = (
            header.groupby("magp_site_id")["meas_num"].nunique().gt(1).sum()
        )
        province_remeasured: dict[str, int] = {}
        for province in site_counts:
            ids = set(sites.loc[sites["province"] == province, "magp_site_id"].astype(str))
            province_remeasured[province] = int(
                header[header["magp_site_id"].astype(str).isin(ids)]
                .groupby("magp_site_id")["meas_num"].nunique().gt(1).sum()
            )
        # The table schema is audited from the data dictionary and the header
        # columns; reading all 7.7M rows for a column list is unnecessary.
        with archive.open("magp_trees.csv") as handle:
            tree_header = handle.readline().decode("utf-8").strip().split(",")

    qc_sources = sources[sources["sources"] == "QC_PSP"].copy()
    qc_sources["source_plot"] = qc_sources["source_plot"].astype(str).str.zfill(10)
    pep_ids: set[str] = set()
    if pep_csv.is_file():
        pep = pd.read_csv(pep_csv, usecols=["plot_id"])
        pep_ids = set(pep["plot_id"].astype(str).str.zfill(10))
    qc_overlap = int(qc_sources["source_plot"].isin(pep_ids).sum())

    faib_ids: set[str] = set()
    if faib_header.is_file():
        faib = pd.read_csv(faib_header, usecols=["SITE_IDENTIFIER"])
        faib_ids = set(faib["SITE_IDENTIFIER"].astype(str))
    bc_sources = sources[sources["sources"] == "BC_FAIBGP"].copy()
    bc_overlap = int(bc_sources["source_plot"].astype(str).isin(faib_ids).sum())

    return {
        "available": True,
        "sites": len(sites),
        "header_sites": len(header_sites),
        "remeasured_sites": int(remeasured),
        "site_counts": {str(k): int(v) for k, v in site_counts.items()},
        "remeasured_by_province": province_remeasured,
        "tree_columns": tree_header,
        "has_age": any("age" in name.lower() for name in tree_header),
        "has_volume": any("volume" in name.lower() or "vol" in name.lower() for name in tree_header),
        "has_bec": any("bec" in name.lower() for name in tree_header),
        "qc_sites": int((sites["province"] == "QC").sum()),
        "qc_remeasured": int(province_remeasured.get("QC", 0)),
        "qc_pep_overlap_sites": qc_overlap,
        "qc_pep_total": len(qc_sources),
        "bc_sites": int((sites["province"] == "BC").sum()),
        "bc_remeasured": int(province_remeasured.get("BC", 0)),
        "bc_faib_nonpsp_overlap_sites": bc_overlap,
        "gpp_type_counts_bc": {
            str(k): int(v) for k, v in sites.loc[sites["province"] == "BC", "gpp_type"].value_counts().items()
        },
    }


def _current_missing(status_csv: Path) -> pd.DataFrame:
    frame = pd.read_csv(status_csv)
    frame = frame[frame["disposition"] == "no_model"].copy()
    frame["tile_id"] = frame["tile_id"].astype(str).str.upper()
    return frame


def _summarise(merged: pd.DataFrame, candidate_column: str) -> dict[str, Any]:
    missing = merged
    by_candidate = missing[candidate_column].value_counts().to_dict()
    recoverable = missing[missing[candidate_column] != "none"]
    def by(*columns: str) -> list[dict[str, Any]]:
        if recoverable.empty:
            return []
        grouped = (
            recoverable.groupby([*columns, candidate_column], dropna=False)
            .size()
            .reset_index(name="curves")
            .sort_values("curves", ascending=False)
        )
        return grouped.rename(columns={candidate_column: "candidate"}).to_dict(orient="records")

    return {
        "missing": len(missing),
        "none": int(by_candidate.get("none", 0)),
        "recoverable": len(recoverable),
        "by_candidate": {str(k): int(v) for k, v in by_candidate.items()},
        "by_province": by("province"),
        "by_bec": by("province", "bec"),
        "by_species": by("province", "species_key"),
        "curves": recoverable,
    }


def _render_inventory(
    *,
    bc_summary: Any,
    bc_points: pd.DataFrame,
    qc_summary: Any,
    qc_points: pd.DataFrame,
    magplot: dict[str, Any],
    pep_sample_rows: int,
    scenarios: dict[str, Any],
    recoverability: pd.DataFrame,
    output_path: Path,
) -> str:
    lines = [
        "# Open plot data inventory and v2 recoverability",
        "",
        (
            "Diagnostic only. Total-volume whole-stem basis; merchantable volume is never "
            "mixed in. No portal, WS4, OSeCAN, chain, or data-submodule state is changed."
        ),
        "",
        "## 1. Source inventory",
        "",
        "### BC FAIB non-PSP (Open Government Licence - BC)",
        "",
        "| measure | value |",
        "|---|---|",
        f"| source directory | `{BC_NON_PSP_DIR.relative_to(REPO_ROOT)}` |",
        "| sites / visits / tree rows | 9,512 / 11,951 / 367,096 |",
        f"| calibration points retained | {len(bc_points):,} |",
        f"| distinct RSYC tiles | {bc_points['tile_id'].nunique()} |",
        f"| distinct BEC zones | {bc_points['bec_key'].nunique()} |",
        "| volume basis | compiled `VHA_WSV_LS` at `UTIL=7.5` cm, whole-stem live standing (stump to tip) |",
        "| age basis | maximum compiled `AGET_TLSO` (total age) per visit |",
        "| leading species | largest live-standing basal area in compiled species table |",
        "| coordinates | BC Albers (EPSG:3005); CMI/YSM/NFI generalized to nearest 1 km |",
        "",
        (
            "Eligibility dropped nonpositive or missing volume, missing total age, and "
            "ages outside 1-250 years. The retained BEC counts are:"
        ),
        "",
        _md_table(
            [
                {"BEC": bec, "points": int(count)}
                for bec, count in bc_points["bec_key"].value_counts().items()
            ],
            ["BEC", "points"],
        ),
        "",
        "Leading-species counts:",
        "",
        _md_table(
            [
                {"species": species, "points": int(count)}
                for species, count in bc_points["species"].value_counts().head(25).items()
            ],
            ["species", "points"],
        ),
        "",
        "### MAGPlot v1.2 Tier 1 (Open Government Licence - Canada)",
        "",
    ]
    if magplot.get("available"):
        lines.extend(
            [
                "| measure | value |",
                "|---|---|",
                f"| sites | {magplot['sites']:,} |",
                f"| remeasured sites | {magplot['remeasured_sites']:,} |",
                f"| BC sites / remeasured | {magplot['bc_sites']:,} / {magplot['bc_remeasured']:,} |",
                f"| QC sites / remeasured | {magplot['qc_sites']:,} / {magplot['qc_remeasured']:,} |",
                f"| BC FAIB non-PSP site-id overlap | {magplot['bc_faib_nonpsp_overlap_sites']:,} |",
                f"| QC PEP site-id overlap | {magplot['qc_pep_overlap_sites']:,} of {magplot['qc_pep_total']:,} |",
                f"| age column in tree table | {magplot['has_age']} |",
                f"| volume column in tree table | {magplot['has_volume']} |",
                f"| BEC / ecozone column in tree table | {magplot['has_bec']} |",
                "",
                (
                    "MAGPlot v1.2 has no stand age, site index, compiled volume, or BEC/ecozone "
                    "field. Its coordinates are approximate (+/-10 km). The QC_PSP records are "
                    "the same PEP network already in the calibration; the BC_FAIBGP records share "
                    "site identifiers with the FAIB corpora. MAGPlot therefore cannot supply an "
                    "age-volume point that is not already available from FAIB or PEP, and it is "
                    "not used as a fitting source."
                ),
                "",
            ]
        )
    else:
        lines.extend([f"_MAGPlot unavailable: {magplot.get('reason', 'unknown')}._", ""])

    lines.extend(
        [
            "### Existing QC PEP (open, already in the calibration)",
            "",
            "| measure | value |",
            "|---|---|",
            "| source visits | 53,632 |",
            "| age/volume eligible visits | 42,640 |",
            f"| committed UI sample points | {pep_sample_rows:,} |",
            f"| full-source calibration points | {len(qc_points):,} |",
            f"| distinct RSYC tiles | {qc_points['tile_id'].nunique()} |",
            "",
            (
                "The committed `psp_qc.json` is a 12-per-tile x 10-year-bin display sample, not "
                "the full PEP population. The full source is a strict superset of the sample: "
                "every sampled `plot_id` x `visit` is present. It is reported below as a "
                "source-completeness scenario, not as additional open data."
            ),
            "",
            "## 2. Recoverability gate",
            "",
            (
                "A curve is a candidate only when the additional points produce the "
                "pre-registered count thresholds: local fit `n>=20` and `>=4` bins; local "
                "level `n>=10` and `>=2` bins with an existing v2 shape and an identified "
                "V100; donor `n>=20` and `>=4` bins. Passing the counts is necessary but "
                "not sufficient: the existing fit-quality, level-plausibility, comparison, "
                "and donor-tier gates are applied unchanged in the fitted scenarios."
            ),
            "",
            "## 3. Candidate counts by scenario",
            "",
        ]
    )
    for name, summary in scenarios.items():
        lines.extend(
            [
                f"### {name}",
                "",
                f"- Missing curves examined: {summary['missing']}",
                (
                    f"- Candidate recovery: {summary['recoverable']} "
                    f"({', '.join(f'{k}={v}' for k, v in sorted(summary['by_candidate'].items()))})"
                ),
                f"- Remaining no candidate: {summary['none']}",
                "",
            ]
        )
        if summary["by_province"]:
            lines.extend(
                [
                    _md_table(summary["by_province"], ["province", "candidate", "curves"]),
                    "",
                ]
            )
    lines.extend(
        [
            "## 4. Fit evidence for the adopted scenarios",
            "",
        ]
    )
    if not scenarios:
        lines.append("_No fitted scenario was requested._")
    for name, summary in scenarios.items():
        if "fit" not in summary:
            continue
        fit = summary["fit"]
        lines.extend(
            [
                f"### {name}",
                "",
                "| measure | before | after |",
                "|---|---|---|",
                f"| operational | {fit['before_operational']} | {fit['after_operational']} |",
                f"| operational_local |  | {fit['after_operational_local']} |",
                f"| operational_donor |  | {fit['after_operational_donor']} |",
                f"| review_required | {fit['before_review']} | {fit['after_review']} |",
                f"| no_model | {fit['before_no_model']} | {fit['after_no_model']} |",
                f"| no_model -> operational |  | {fit['no_model_to_operational']} |",
                f"| no_model -> review |  | {fit['no_model_to_review']} |",
                f"| operational -> review |  | {fit['operational_to_review']} |",
                f"| after median abs log(v2/bin) |  | {fit['after_bias_median']:.3f} |",
                f"| after share within +/-20% |  | {fit['after_within_20']:.3f} |",
                f"| donor median abs log(bin) |  | {fit['donor_bias_median']:.3f} |",
                "",
            ]
        )
    lines.extend(
        [
            "## 5. Remaining gaps",
            "",
            (
                "The 5 `missing_bec` curves are all QC M29. No MAGPlot, full PEP, or BC "
                "non-PSP point falls inside M29, and the QC dom_bio polygon layer has no "
                "coverage or authoritative neighbour within 25 km. M29 therefore stays "
                "explicitly unknown; no label is fabricated."
            ),
            "",
            (
                "QC `other_conifer` curves in the northern tundra/lichens tiles remain "
                "unsupported: the full PEP has only 545 `other_conifer` visits and 387 "
                "`Pessière à lichens` visits, spread across many tiles. Counts per "
                "tile x dom_bio x group stay below the local or donor threshold. BC "
                "northern BWBS/BAFA/SWB curves likewise remain thin after non-PSP is added; "
                "their species-specific tile counts stay below 20 points or 4 bins."
            ),
            "",
            (
                "The per-curve table is `recoverability.csv`. The full fitted status for each "
                "scenario is written under `local_calibration_*`."
            ),
            "",
            "## 6. WS4 implication",
            "",
            (
                "Adopting either fitted scenario changes the operational set: new curves "
                "become operational, and some previously operational curves regress to "
                "review when the additional bins fail the unchanged strict gate. The "
                "existing WS4 119 Mm3 run used the 446-curve operational set; it is stale "
                "for any adopted scenario and must be rerun before the new operational "
                "curves are used in supply. This diagnostic does not rerun WS4."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--status-dir", type=Path, default=DEFAULT_STATUS)
    parser.add_argument("--bc-non-psp-dir", type=Path, default=BC_NON_PSP_DIR)
    parser.add_argument("--qc-pep-full-csv", type=Path, default=DEFAULT_PEP)
    parser.add_argument("--magplot-zip", type=Path, default=DEFAULT_MAGPLOT)
    parser.add_argument("--fit", action="store_true", help="rerun the pre-registered calibration scenarios")
    args = parser.parse_args(argv)

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    config = lc.CalibrationConfig.load()
    maps = lc.load_tile_bec_maps()
    base_points = {province: lc.load_points(province) for province in lc.PROVINCES}
    curves = {
        province: lc.load_curves(province, maps=maps, config=config) for province in lc.PROVINCES
    }

    bc_points, bc_summary = load_bc_non_psp_points(raw_dir=args.bc_non_psp_dir)
    qc_points, qc_summary = load_qc_pep_full_points(pep_csv=args.qc_pep_full_csv)

    from workflows.national.transform.open_plot_points import merge_point_sources

    merged_points = {
        "BC": merge_point_sources(base_points["BC"], bc_points, base_source="psp_bc")[0],
        "QC": merge_point_sources(base_points["QC"], qc_points, base_source="qc_pep_sample")[0],
    }
    base_scores = {
        province: _score_points(province, base_points[province], curves[province], config)
        for province in lc.PROVINCES
    }
    extra_scores = {
        "BC": _score_points("BC", merged_points["BC"], curves["BC"], config),
        "QC": _score_points("QC", merged_points["QC"], curves["QC"], config),
    }

    status_csv = args.status_dir / "local_calibration_curves.csv"
    if not status_csv.is_file():
        raise SystemExit(f"missing current local calibration table: {status_csv}")
    current = pd.read_csv(status_csv)
    current = current[current["disposition"] == "no_model"].copy()
    current = current[["province", "curve_uid", "disposition", "reason_code", "local_n", "local_bins", "donor_n", "donor_bins"]]
    current = current.rename(
        columns={
            "disposition": "disposition_before",
            "reason_code": "reason_before",
            "local_n": "local_n_before",
            "local_bins": "local_bins_before",
            "donor_n": "donor_n_before",
            "donor_bins": "donor_bins_before",
        }
    )
    scores = pd.concat([extra_scores["BC"], base_scores["QC"]], ignore_index=True)
    scores = scores.rename(
        columns={
            "local_n": "local_n_after",
            "local_bins": "local_bins_after",
            "donor_n": "donor_n_after",
            "donor_bins": "donor_bins_after",
            "candidate": "candidate_open_data",
        }
    )
    scores.loc[scores["province"] == "QC", "candidate_open_data"] = "none"
    extra = pd.concat([extra_scores["BC"], extra_scores["QC"]], ignore_index=True)
    extra = extra.rename(columns={"candidate": "candidate_combined"})
    recoverability = current.merge(
        scores,
        on=["province", "curve_uid"],
        how="left",
        suffixes=("", "_base"),
    ).merge(
        extra[["province", "curve_uid", "candidate_combined"]],
        on=["province", "curve_uid"],
        how="left",
    )
    recoverability["candidate_existing_source"] = "none"
    recoverability.loc[
        recoverability["province"].eq("QC"), "candidate_existing_source"
    ] = recoverability.loc[
        recoverability["province"].eq("QC"), "candidate_combined"
    ]
    recoverability["candidate_combined"] = recoverability["candidate_combined"].fillna("none")
    recoverability["candidate_open_data"] = recoverability["candidate_open_data"].fillna("none")
    recoverability["candidate_existing_source"] = recoverability["candidate_existing_source"].fillna("none")
    recoverability["recoverable_open_data"] = recoverability["candidate_open_data"].ne("none")
    recoverability["recoverable_existing_source"] = recoverability["candidate_existing_source"].ne("none")
    recoverability["recoverable_combined"] = recoverability["candidate_combined"].ne("none")
    recoverability = recoverability.sort_values(["province", "curve_uid"]).reset_index(drop=True)

    open_data_summary = _summarise(recoverability, "candidate_open_data")
    existing_summary = _summarise(recoverability, "candidate_existing_source")
    combined_summary = _summarise(recoverability, "candidate_combined")

    scenarios: dict[str, Any] = {
        "additional open data (BC FAIB non-PSP only)": open_data_summary,
        "existing-source completeness (full QC PEP)": existing_summary,
        "combined": combined_summary,
    }

    if args.fit:
        scenario_inputs = {
            "bc_non_psp": {"BC": bc_points},
            "qc_pep_full": {"QC": qc_points},
            "combined": {"BC": bc_points, "QC": qc_points},
        }
        scenario_frames: dict[str, pd.DataFrame] = {}
        for name, extra_points in scenario_inputs.items():
            result = lc.run_calibration(extra_points=extra_points)
            target = out_dir / f"local_calibration_{name}"
            lc.write_outputs(result, target)
            status = result["status"]
            frame = result["frame"]
            scenario_frames[name] = frame[
                [
                    "province",
                    "curve_uid",
                    "disposition",
                    "reason_code",
                    "calibration",
                    "local_n",
                    "local_bins",
                    "donor_n",
                    "donor_bins",
                ]
            ].rename(
                columns={
                    "disposition": f"disposition_{name}",
                    "reason_code": f"reason_{name}",
                    "calibration": f"calibration_{name}",
                    "local_n": f"local_n_{name}",
                    "local_bins": f"local_bins_{name}",
                    "donor_n": f"donor_n_{name}",
                    "donor_bins": f"donor_bins_{name}",
                }
            )
            totals = status["after"]["totals"]
            before = status["before"]["totals"]
            scenarios[
                {
                    "bc_non_psp": "additional open data (BC FAIB non-PSP only)",
                    "qc_pep_full": "existing-source completeness (full QC PEP)",
                    "combined": "combined",
                }[name]
            ]["fit"] = {
                "before_operational": int(before.get("operational", 0)),
                "after_operational": int(totals["operational"]),
                "after_operational_local": int(totals["operational_local"]),
                "after_operational_donor": int(totals["operational_donor"]),
                "before_review": int(before.get("review_required", 0)),
                "after_review": int(totals["review_required"]),
                "before_no_model": int(before.get("no_model", 0)),
                "after_no_model": int(totals["no_model"]),
                "no_model_to_operational": int(
                    (
                        result["frame"]["before_disposition"].eq("no_model")
                        & result["frame"]["disposition"].isin({"operational", "operational_donor"})
                    ).sum()
                ),
                "no_model_to_review": int(
                    (
                        result["frame"]["before_disposition"].eq("no_model")
                        & result["frame"]["disposition"].eq("review_required")
                    ).sum()
                ),
                "operational_to_review": int(
                    (
                        result["frame"]["before_disposition"].eq("operational")
                        & result["frame"]["disposition"].eq("review_required")
                    ).sum()
                ),
                "after_bias_median": float(
                    status["fit_metrics"]["overall"]["after_bias_median_abs_log"]
                ),
                "after_within_20": float(
                    status["fit_metrics"]["overall"]["after_within_20_share"]
                ),
                "donor_bias_median": (
                    float(status["donor_evidence"]["overall"]["bias_median_abs_log"])
                    if status.get("donor_evidence", {}).get("available")
                    else float("nan")
                ),
            }
            print(name, totals)
        for name, frame in scenario_frames.items():
            recoverability = recoverability.merge(
                frame,
                on=["province", "curve_uid"],
                how="left",
            )

    recoverability.to_csv(out_dir / "recoverability.csv", index=False)
    magplot = _magplot_inventory(args.magplot_zip, args.qc_pep_full_csv, DEFAULT_FAIB_HEADER)
    pep_sample_rows = len(base_points["QC"])
    inventory = _render_inventory(
        bc_summary=bc_summary,
        bc_points=bc_points,
        qc_summary=qc_summary,
        qc_points=qc_points,
        magplot=magplot,
        pep_sample_rows=pep_sample_rows,
        scenarios=scenarios,
        recoverability=recoverability,
        output_path=out_dir / "INVENTORY.md",
    )
    (out_dir / "INVENTORY.md").write_text(inventory, encoding="utf-8")

    # Summary CSV by province/BEC/species, for the report.
    summary_rows = []
    for label, summary in scenarios.items():
        for row in summary.get("by_province", []):
            summary_rows.append({"scenario": label, "level": "province", **row})
        for row in summary.get("by_bec", []):
            summary_rows.append({"scenario": label, "level": "bec", **row})
        for row in summary.get("by_species", []):
            summary_rows.append({"scenario": label, "level": "species", **row})
    pd.DataFrame(summary_rows).to_csv(out_dir / "recoverability_summary.csv", index=False)

    # Scope memo for the curves that remain no-model under the open-data
    # scenario, and separately under the combined scenario.
    remaining = recoverability[~recoverability["recoverable_open_data"]]
    remaining_combined = recoverability[~recoverability["recoverable_combined"]]
    scope = [
        "# Scope memo: remaining no-model v2 curves",
        "",
        (
            "This memo covers the curves that remain `no_model` after the open-plot "
            "recoverability work. It is the acceptance scope, not a claim of coverage."
        ),
        "",
        "## Counts",
        "",
        f"- Current no-model set: {len(current[current['disposition_before'] == 'no_model'])}",
        f"- Remaining after BC FAIB non-PSP only: {len(remaining)}",
        f"- Remaining after BC non-PSP + full QC PEP completeness: {len(remaining_combined)}",
        "",
        "## Remaining by province and reason",
        "",
        _md_table(
            remaining.groupby(["province", "reason_before"]).size().reset_index(name="curves").to_dict("records"),
            ["province", "reason_before", "curves"],
        ),
        "",
        "## Remaining by province and BEC/dom_bio",
        "",
        _md_table(
            remaining.groupby(["province", "bec"]).size().reset_index(name="curves").sort_values("curves", ascending=False).head(40).to_dict("records"),
            ["province", "bec", "curves"],
        ),
        "",
        "## Why no open plot data support them",
        "",
        "- BC northern BWBS/BAFA/SWB tiles: FAIB non-PSP adds only a few visits per tile x BEC x species, below the 20-point/4-bin local threshold and the 20-point/4-bin donor threshold in most strata.",
        "- QC M29 (5 missing-BEC curves): no MAGPlot, PEP, or BC non-PSP point falls in the tile, and no QC dom_bio polygon covers it or lies within the 25 km nearest-neighbour threshold. The label stays explicitly unknown.",
        "- QC northern tundra/lichens `other_conifer` and pine strata: full PEP has too few visits per tile x dom_bio x group; the donor tier also requires high/medium label confidence, which these polygon-only labels often lack.",
        "- MAGPlot Tier 1 cannot be used for age-volume fitting at all: it has no age, site index, compiled volume, or BEC/ecozone field, and its QC records are the same PEP network.",
        "",
        "## Explicit scope",
        "",
        (
            "The validated/operational curves remain limited to the curves that pass the "
            "pre-registered gate in the adopted scenario. No curve in this memo is assigned "
            "a fabricated BEC label, a cross-species donor, or a model-derived local "
            "observation. Any future recovery requires new open plot records with age, "
            "whole-stem total volume, species, and a defensible BEC/dom_bio label in the "
            "missing tile x stratum."
        ),
        "",
        "## WS4",
        "",
        (
            "If an adopted scenario changes the operational set, the existing WS4 119 Mm3 "
            "run is stale and must be rerun. This memo does not authorize mixing new "
            "operational curves into the existing status."
        ),
    ]
    (out_dir / "SCOPE.md").write_text("\n".join(scope) + "\n", encoding="utf-8")

    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "curves"} for k, v in scenarios.items()}, indent=2, default=str))
    print(f"wrote {out_dir / 'INVENTORY.md'}")
    print(f"wrote {out_dir / 'recoverability.csv'}")
    print(f"wrote {out_dir / 'SCOPE.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
