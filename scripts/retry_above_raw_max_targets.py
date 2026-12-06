#!/usr/bin/env python3
"""Retry the 62 above-raw-max CMAI targets at ecodistrict/ecoregion strata.

The 221-row 9-TSA build matched every catalogue row to a **tile** RSYC volume
model.  For 62 rows the catalogue CMAI-age target is above the maximum CMAI age
the tile model can reach under the 485 front/J/s construction and the 2-3
inflection hard check.  This script retries more specific RSYC strata:

* ecodistrict first, then ecoregion;
* exact species before species group before lifeform;
* the model with the most observations first within each tier;
* a retry succeeds only if the chosen curve's CMAI age equals the catalogue
  target and all four hard checks pass.

A row with no such stratum is left with ``target_disposition =
cmai_target_unreachable``; its target is **not** changed and no curve is
invented.  The delivered 221 curves and the 1,647-key payload are not edited.
The retry is recorded in the plan CSV and in a side JSON so a future delivery
could adopt it explicitly.

Outputs
-------
``tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan.csv``
    The 221-row plan with ``target_disposition`` and retry columns added.
``tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan_disposition.csv``
    The 62 retried rows only.
``tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan_retry_curves.json``
    Retry stratum/curve evidence for the resolved rows and the best candidate
    summary for the unreachable rows.
``notes/reports/p4.6-missing-tsas-plan.csv``
    The same 221-row plan (report copy).
``notes/reports/p4.6-cmai-target-disposition.md``
    Human-readable disposition table.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parents[1]
MISSING_DIR = REPO / "tmp/bc_all/vri_full_join/missing_tsas"
PLAN = MISSING_DIR / "missing_tsa_plan.csv"
DISPOSITION = MISSING_DIR / "missing_tsa_plan_disposition.csv"
RETRY_CURVES = MISSING_DIR / "missing_tsa_plan_retry_curves.json"
REPORT_COPY = REPO / "notes/reports/p4.6-missing-tsas-plan.csv"
REPORT = REPO / "notes/reports/p4.6-cmai-target-disposition.md"
PILOT_PATH = REPO / "tmp/bc_all/vri_full_join/rsyc_full/pilot/10_pilot_rsyc.py"
MISSING_PATH = MISSING_DIR / "10_build_missing_tsas.py"

AGES = np.arange(1, 201, dtype=float)
EXPECTED_ROWS = 221
EXPECTED_RETRY = 62
LEVEL_ORDER = ("ecodistrict", "ecoregion")
NEW_COLUMNS = (
    "target_disposition",
    "retry_stratum_level",
    "retry_stratum_id",
    "retry_rsyc_model_id",
    "retry_match_level",
    "retry_national_or_regional",
    "retry_J",
    "retry_s",
    "retry_CMAI_age",
    "retry_max_achievable_cmai_age",
    "target_gap_years",
    "retry_note",
)


def require(condition: bool, message: str) -> None:
    """Fail loudly instead of carrying an invalid state forward."""

    if not condition:
        raise RuntimeError(message)


def utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 form."""

    return datetime.now(UTC).isoformat()


def sha256(path: Path) -> str:
    """Return the SHA-256 digest of one artifact."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_module(name: str, path: Path) -> Any:
    """Load a sibling script as a module without running its main()."""

    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def candidate_models(
    row: dict[str, Any], by_level: dict[str, Any], eco: Any, pilot: Any, missing: Any
) -> list[tuple[str, str, str, Any]]:
    """Return ordered (level, strata_id, tier, model) candidates."""

    exact = missing.EXACT_RSYC.get(str(row["leading_species"]))
    group_species = pilot.GROUP_SPECIES.get(str(row["species_group"]))
    lifeform = pilot.LIFE_GROUP.get(str(row["species_group"]))
    output: list[tuple[str, str, str, Any]] = []
    seen: set[str] = set()
    for level in LEVEL_ORDER:
        strata_id = getattr(eco, level)
        rows = by_level.get(level, {}).get(strata_id, [])
        tiers: list[tuple[str, list[Any]]] = []
        if exact:
            tiers.append(("species_exact", [m for m in rows if m.species == exact]))
        if group_species:
            tiers.append(
                ("group_species", [m for m in rows if m.species in group_species])
            )
        if lifeform:
            tiers.append(("lifeform", [m for m in rows if m.species == lifeform]))
        for tier, models in tiers:
            for model in sorted(models, key=lambda m: (-m.n_obs, m.model_id)):
                model_id = str(model.model_id)
                if model_id in seen:
                    continue
                seen.add(model_id)
                output.append((level, str(strata_id), tier, model))
    return output


def try_row(
    row: dict[str, Any],
    by_level: dict[str, Any],
    eco: Any,
    pilot: Any,
    missing: Any,
) -> dict[str, Any]:
    """Return the retry disposition for one above-raw-max plan row."""

    target = int(row["cmai_age"])
    best: dict[str, Any] | None = None
    nearest: dict[str, Any] | None = None
    for level, strata_id, tier, model in candidate_models(
        row, by_level, eco, pilot, missing
    ):
        result = missing.build_result(model, float(target))
        family = "national" if "national" in str(model.model_id) else "regional"
        summary = {
            "stratum_level": level,
            "stratum_id": strata_id,
            "model_id": str(model.model_id),
            "tier": tier,
            "family": family,
            "max_achievable_cmai_age": int(result.max_achievable_cmai_age),
            "nearest_cmai_age": (
                int(result.nearest.cmai_age) if result.nearest is not None else None
            ),
            "nearest_J": int(result.nearest.J) if result.nearest is not None else None,
            "nearest_s": (
                float(result.nearest.s) if result.nearest is not None else None
            ),
        }
        if (
            result.chosen is not None
            and int(result.chosen.cmai_age) == target
            and bool(result.chosen.valid)
        ):
            return {
                **summary,
                "disposition": "resolved_specific_stratum",
                "chosen": result.chosen,
                "raw": result.raw,
            }
        if best is None or summary["max_achievable_cmai_age"] > best[
            "max_achievable_cmai_age"
        ]:
            best = summary
        if result.nearest is not None:
            gap = abs(int(result.nearest.cmai_age) - target)
            if nearest is None or gap < nearest["gap"]:
                nearest = {**summary, "gap": gap}
    require(best is not None, f"no RSYC candidate for {row['curve_id']}")
    return {
        **best,
        "disposition": "cmai_target_unreachable",
        "target_gap_years": max(0, target - int(best["max_achievable_cmai_age"])),
        "nearest": nearest,
        "chosen": None,
        "raw": None,
    }


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Render a markdown table."""

    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join("---" for _ in headers) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def build_report(plan: pd.DataFrame, retry: pd.DataFrame) -> str:
    """Render the disposition report."""

    counts = retry["target_disposition"].value_counts().to_dict()
    resolved = retry[retry["target_disposition"] == "resolved_specific_stratum"]
    unresolved = retry[retry["target_disposition"] == "cmai_target_unreachable"]
    resolved_rows = [
        [
            f"`{row.curve_id}`",
            row.tsa,
            row.bec_zone,
            row.species_group,
            int(row.cmai_age),
            row.retry_stratum_level,
            f"`{row.retry_rsyc_model_id}`",
            row.retry_match_level,
            int(row.retry_J),
            row.retry_s,
            int(row.retry_CMAI_age),
        ]
        for row in resolved.itertuples(index=False)
    ]
    unresolved_rows = [
        [
            f"`{row.curve_id}`",
            row.tsa,
            row.bec_zone,
            row.species_group,
            int(row.cmai_age),
            int(row.max_achievable_cmai_age),
            int(row.target_gap_years),
            f"`{row.retry_rsyc_model_id}`",
            row.retry_stratum_level,
        ]
        for row in unresolved.sort_values("target_gap_years", ascending=False).itertuples(
            index=False
        )
    ]
    gap_bins = Counter()
    for gap in unresolved["target_gap_years"]:
        if gap <= 2:
            gap_bins["1-2"] += 1
        elif gap <= 5:
            gap_bins["3-5"] += 1
        elif gap <= 10:
            gap_bins["6-10"] += 1
        elif gap <= 20:
            gap_bins["11-20"] += 1
        elif gap <= 50:
            gap_bins["21-50"] += 1
        else:
            gap_bins[">50"] += 1
    lines = [
        "# P4.6 above-raw-max CMAI target disposition",
        "",
        (f"Generated {utc_now()}. Scope: the {len(retry):,} 9-TSA catalogue rows "
        "whose VDYP CMAI-age target exceeds the tile RSYC model's maximum "
        "achievable CMAI age under the 485 front/J/s construction and the 2-3 "
        "inflection hard check."),
        "",
        ("**No target was changed and no delivered curve was replaced.** The "
        "retry is a diagnostic/evidence layer over the existing 221 curves; "
        "the 1,647-key payload and its 598 curves are unchanged."),
        "",
        "## Disposition counts",
        "",
        markdown_table(
            ["disposition", "rows"],
            [[name, count] for name, count in sorted(counts.items())],
        ),
        "",
        ("A resolved row has a more specific ecodistrict or ecoregion RSYC model "
        "whose chosen curve reaches the original catalogue target with all four "
        "hard checks. An unreachable row keeps the original target and records "
        "the gap in years; it is not silently moved to the nearest reachable "
        "age."),
        "",
        "## Resolved rows",
        "",
        markdown_table(
            [
                "curve",
                "TSA",
                "BEC",
                "group",
                "target CMAI",
                "retry stratum",
                "retry model",
                "match",
                "J",
                "s",
                "CMAI",
            ],
            resolved_rows,
        )
        if resolved_rows
        else "None: every retried target remains above the raw shape maximum.",
        "",
        "## Unreachable rows",
        "",
        markdown_table(
            [
                "curve",
                "TSA",
                "BEC",
                "group",
                "target CMAI",
                "best max CMAI",
                "gap years",
                "best retry model",
                "stratum",
            ],
            unresolved_rows,
        ),
        "",
        "### Gap-year distribution",
        "",
        markdown_table(
            ["gap years", "rows"],
            [
                [label, gap_bins[label]]
                for label in ("1-2", "3-5", "6-10", "11-20", "21-50", ">50")
            ],
        ),
        "",
        "## Evidence",
        "",
        ("- Plan with retry columns: "
        "`tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan.csv`"),
        ("- Disposition-only table: "
        "`tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan_disposition.csv`"),
        ("- Retry curves: "
        "`tmp/bc_all/vri_full_join/missing_tsas/missing_tsa_plan_retry_curves.json`"),
        "",
        f"Plan rows: {len(plan):,}; retried rows: {len(retry):,}.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """Run the retry and write the plan, disposition, curves, and report."""

    plan = pd.read_csv(PLAN, dtype={"tsa": str}, float_precision="round_trip")
    require(len(plan) == EXPECTED_ROWS, f"plan rows {len(plan)} != {EXPECTED_ROWS}")
    retry = plan[plan["cmai_age"] > plan["max_achievable_cmai_age"]].copy()
    require(
        len(retry) == EXPECTED_RETRY,
        f"above-raw-max rows {len(retry)} != {EXPECTED_RETRY}",
    )
    require(
        plan["cmai_age"].notna().all(),
        "a plan row has no catalogue target",
    )

    pilot = load_module("retry_pilot", PILOT_PATH)
    missing = load_module("retry_missing_build", MISSING_PATH)
    missing.pilot = pilot
    models, by_level, dropped = pilot.load_rsyc_models()
    require(len(models) == 13_561, f"RSYC usable models: {len(models)}")
    tile_eco = pilot.load_tile_eco(sorted(retry["tile"].unique()))
    require(
        set(retry["tile"]).issubset(tile_eco),
        "a retry tile is missing from the RSYC tile/eco table",
    )
    print(
        f"plan={len(plan)} retry={len(retry)} models={len(models)} "
        f"dropped={dropped} tiles={len(tile_eco)}",
        flush=True,
    )

    outcomes: list[dict[str, Any]] = []
    curves: dict[str, dict[str, Any]] = {}
    for position, row in enumerate(retry.to_dict(orient="records"), start=1):
        outcome = try_row(row, by_level, tile_eco[row["tile"]], pilot, missing)
        chosen = outcome.pop("chosen")
        raw = outcome.pop("raw")
        outcome["curve_id"] = row["curve_id"]
        outcomes.append(outcome)
        if chosen is not None:
            curves[row["curve_id"]] = {
                "curve_id": row["curve_id"],
                "tsa": row["tsa"],
                "bec": row["bec_zone"],
                "species_group": row["species_group"],
                "target_cmai_age": int(row["cmai_age"]),
                "stratum_level": outcome["stratum_level"],
                "stratum_id": outcome["stratum_id"],
                "model_id": outcome["model_id"],
                "match_level": outcome["tier"],
                "J": int(chosen.J),
                "s": float(chosen.s),
                "cmai_age": int(chosen.cmai_age),
                "cmai_value": round(float(chosen.cmai), 6),
                "raw": [round(float(value), 6) for value in raw],
                "chosen": [round(float(value), 6) for value in chosen.curve],
            }
        if position % 10 == 0 or position == len(retry):
            print(f"retried {position}/{len(retry)}", flush=True)

    outcome_frame = pd.DataFrame.from_records(outcomes)
    outcome_by_id = outcome_frame.set_index("curve_id")
    plan["target_disposition"] = "target_within_raw_max"
    for column in NEW_COLUMNS[1:]:
        plan[column] = None
    for index, row in plan.iterrows():
        curve_id = row["curve_id"]
        if curve_id not in outcome_by_id.index:
            continue
        outcome = outcome_by_id.loc[curve_id]
        plan.at[index, "target_disposition"] = outcome["disposition"]
        plan.at[index, "retry_stratum_level"] = outcome["stratum_level"]
        plan.at[index, "retry_stratum_id"] = outcome["stratum_id"]
        plan.at[index, "retry_rsyc_model_id"] = outcome["model_id"]
        plan.at[index, "retry_match_level"] = outcome["tier"]
        plan.at[index, "retry_national_or_regional"] = outcome["family"]
        plan.at[index, "retry_CMAI_age"] = outcome.get("nearest_cmai_age")
        plan.at[index, "retry_max_achievable_cmai_age"] = outcome[
            "max_achievable_cmai_age"
        ]
        plan.at[index, "retry_note"] = (
            "reaches target with four hard checks"
            if outcome["disposition"] == "resolved_specific_stratum"
            else (
                f"best max CMAI {outcome['max_achievable_cmai_age']}; "
                f"target gap {outcome.get('target_gap_years')} yr"
            )
        )
        if outcome["disposition"] == "resolved_specific_stratum":
            plan.at[index, "retry_J"] = outcome.get("nearest_J")
            plan.at[index, "retry_s"] = outcome.get("nearest_s")
            plan.at[index, "retry_CMAI_age"] = outcome.get("nearest_cmai_age")
            plan.at[index, "target_gap_years"] = 0
        else:
            plan.at[index, "target_gap_years"] = outcome.get("target_gap_years")
    # Resolved rows need the actual chosen J/s/CMAI, not the nearest fallback.
    for curve_id, curve in curves.items():
        mask = plan["curve_id"] == curve_id
        plan.loc[mask, "retry_J"] = curve["J"]
        plan.loc[mask, "retry_s"] = curve["s"]
        plan.loc[mask, "retry_CMAI_age"] = curve["cmai_age"]
        plan.loc[mask, "target_gap_years"] = 0

    plan.to_csv(PLAN, index=False)
    plan.to_csv(REPORT_COPY, index=False)
    outcome_frame = plan[plan["target_disposition"] != "target_within_raw_max"].copy()
    outcome_frame.to_csv(DISPOSITION, index=False)
    RETRY_CURVES.write_text(
        json.dumps(
            {
                "artifact": "bc_nine_tsa_cmai_target_retry",
                "schema_version": "1.0",
                "generated_utc": utc_now(),
                "inputs": {
                    str(path.relative_to(REPO)): sha256(path)
                    for path in (PLAN, PILOT_PATH, MISSING_PATH)
                },
                "target_count": len(retry),
                "disposition_counts": dict(
                    Counter(outcome_frame["target_disposition"])
                ),
                "curves": curves,
                "dispositions": outcomes,
                "note": (
                    "Diagnostic retry only. No delivered curve, target, payload, "
                    "or portal file was changed."
                ),
            },
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    REPORT.write_text(build_report(plan, outcome_frame), encoding="utf-8")

    print(f"dispositions={dict(Counter(outcome_frame['target_disposition']))}")
    print(f"wrote {PLAN}")
    print(f"wrote {DISPOSITION}")
    print(f"wrote {RETRY_CURVES}")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
