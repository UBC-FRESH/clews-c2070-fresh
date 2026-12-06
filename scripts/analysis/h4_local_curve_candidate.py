#!/usr/bin/env python3
"""Build the local H4 pine candidate with the frozen 485 curve logic.

The published RSYC catalogue has no BEC field.  The only local H4 pine volume
model is the tile-level ``PINU.CON`` national model; it is not SBPS-specific.
This script builds that model against every H4/SBPS PL and PLI VDYP catalogue
CMAI target with the v3.10 485 front/J/s logic, reports the stocked-subset VRI
ratio for each candidate, and applies the assembly's VRI-match ordering.  It
does not modify the final layer.

Usage:
    .venv/bin/python scripts/analysis/h4_local_curve_candidate.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
BUILD_PATH = REPO / "scripts/build_missing_tsas.py"
CATALOG = REPO / "tmp/bc_all/vdyp_tsa37/catalog.csv"
RSYC_ZIP = REPO / "data/raw/national/rsyc/RSYC_models.zip"
LAYER = REPO / "ui/public/data/yield_curves/final_bc_layer.json"
OUTPUT = REPO / "notes/reports/p4.6-h4-local-candidate.json"
KEY = "H4|SBPS|PINU.CON"
LOCAL_MODEL_ID = "rsyc_volume_national_tile_pinu_con_h4"
LOCAL_UID = 900560
AFFECTED_KEY_PATTERNS = (
    ("H4|SBPS|PINU.CON", "tile + BEC + exact species PINU.CON"),
    ("H4|SBPS|pine", "tile + BEC + species group pine"),
)
AGES = np.arange(1, 201, dtype=float)


def load_module(name: str, path: Path):
    """Import a script by path without executing its main guard."""

    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_local_model(bt):
    """Load the H4 tile PINU.CON published volume row."""

    with zipfile.ZipFile(RSYC_ZIP) as archive:
        frame = pd.read_csv(archive.open("RSYC_models.csv"))
    rows = frame[
        (frame["response"] == "volume")
        & (frame["model_id"] == LOCAL_MODEL_ID)
        & frame["publish_ok"].astype(bool)
    ]
    if len(rows) != 1:
        raise RuntimeError(f"{LOCAL_MODEL_ID} matched {len(rows)} volume rows")
    row = rows.iloc[0]
    return bt.pilot.RsycModel(
        model_id=str(row.model_id),
        strata_level=str(row.strata_level),
        strata_id=str(row.strata_id),
        strata_type=str(row.strata_type),
        scale=str(row.scale),
        species=str(row.species),
        model_group=str(row.model_group),
        n_obs=int(row.n_obs),
        b1=float(row.b1),
        b2=float(row.b2),
        b3=float(row.b3),
        b4=float(row.b4),
    )


def main() -> int:
    bt = load_module("h4_build_485", BUILD_PATH)
    bt.pilot = bt.load_pilot()

    layer = json.loads(LAYER.read_text(encoding="utf-8"))
    key = next(record for record in layer["keys"] if record["key"] == KEY)
    stocked_age = float(key["stocked_age_median"])
    stocked_volume = float(key["stocked_volume_median"])
    high_age = float(key["high_volume_age_median"])
    high_volume = float(key["high_volume_volume_median"])

    model = load_local_model(bt)
    catalog = pd.read_csv(CATALOG, dtype=str)
    rows = catalog[
        (catalog["tsa"] == "29")
        & (catalog["bec_zone"] == "SBPS")
        & (catalog["leading_species"].isin(["PL", "PLI"]))
    ].sort_values(["leading_species", "si_level"])

    candidates: list[dict[str, object]] = []
    for row in rows.itertuples(index=False):
        target_age = float(row.cmai_age)
        result = bt.build_result(model, target_age)
        if result.chosen is None:
            candidates.append(
                {
                    "au_id": str(row.au_id),
                    "stratum_code": str(row.stratum_code),
                    "si_level": str(row.si_level),
                    "leading_species": str(row.leading_species),
                    "target_cmai_age": target_age,
                    "status": result.status,
                }
            )
            continue
        chosen = result.chosen
        curve_at_vri = float(np.interp(key["vri_age_mean"], AGES, chosen.curve))
        curve_at_stocked = float(np.interp(stocked_age, AGES, chosen.curve))
        curve_at_high = float(np.interp(high_age, AGES, chosen.curve))
        candidates.append(
            {
                "au_id": str(row.au_id),
                "stratum_code": str(row.stratum_code),
                "si_level": str(row.si_level),
                "leading_species": str(row.leading_species),
                "target_cmai_age": target_age,
                "status": result.status,
                "J": chosen.J,
                "s": chosen.s,
                "cmai_age": chosen.cmai_age,
                "cmai_age_error": chosen.cmai_age_error,
                "total_infl": chosen.total_infl,
                "vri_log_gap": abs(
                    float(np.log(curve_at_vri / key["vri_volume_m3ha"]))
                ),
                "curve_at_vri_age": curve_at_vri,
                "curve_at_stocked_age": curve_at_stocked,
                "stocked_ratio": curve_at_stocked / stocked_volume,
                "high_volume_ratio": curve_at_high / high_volume,
                "v200": float(chosen.curve[-1]),
            }
        )

    valid = [candidate for candidate in candidates if candidate.get("J") is not None]
    if not valid:
        raise RuntimeError("no valid local H4 candidate")
    selected = min(
        valid,
        key=lambda candidate: (
            float(candidate["vri_log_gap"]),
            abs(int(candidate["cmai_age"]) - key["cmai_age"]),
            str(candidate["au_id"]),
        ),
    )
    selected_result = bt.build_result(model, float(selected["target_cmai_age"]))
    if selected_result.chosen is None:
        raise RuntimeError("selected H4 local target no longer has a chosen curve")
    selected_curve = selected_result.chosen

    payload = {
        "artifact": "h4_local_curve_candidate",
        "generated_for": KEY,
        "rsyc_model": {
            "model_id": model.model_id,
            "strata_level": model.strata_level,
            "strata_id": model.strata_id,
            "scale": model.scale,
            "species": model.species,
            "n_obs": model.n_obs,
            "bec_qualified": False,
            "bec_note": (
                "The RSYC catalogue has no BEC field. This is a tile-level "
                "H4 PINU.CON model, not an H4/SBPS-specific curve."
            ),
        },
        "only_eligible_rysc_curve": {
            "curve_id": key["curve_id"],
            "source_label": key["source_label"],
            "stocked_ratio": key["stocked_ratio"],
            "high_volume_ratio": key["high_volume_ratio"],
            "whole_key_ratio": key["ratio"],
        },
        "vri_reference": {
            "mean_age": key["vri_age_mean"],
            "mean_volume_m3ha": key["vri_volume_m3ha"],
            "stocked_age_median": stocked_age,
            "stocked_volume_median": stocked_volume,
            "high_volume_age_median": high_age,
            "high_volume_volume_median": high_volume,
            "stocked_pct": key["stocked_pct"],
            "sparse_share_pct": key["sparse_share_pct"],
        },
        "candidates": candidates,
        "selected": selected,
        "selected_curve": {
            "curve_id": model.model_id,
            "uid": LOCAL_UID,
            "tile": "H4",
            "bec": None,
            "species": model.species,
            "species_group": "pine",
            "source_label": "tile_exact",
            "note": "tile_model_no_bec",
            "J": selected_curve.J,
            "s": selected_curve.s,
            "cmai_age": selected_curve.cmai_age,
            "cmai_value": selected_curve.cmai,
            "raw": [round(float(value), 6) for value in selected_result.raw],
            "chosen": [round(float(value), 6) for value in selected_curve.curve],
        },
        "affected_keys": [
            {
                "key": affected_key,
                "match": match,
                "present_in_current_layer": any(
                    record["key"] == affected_key for record in layer["keys"]
                ),
            }
            for affected_key, match in AFFECTED_KEY_PATTERNS
        ],
        "stocked_ratio_range": [
            min(float(candidate["stocked_ratio"]) for candidate in valid),
            max(float(candidate["stocked_ratio"]) for candidate in valid),
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(f"wrote {OUTPUT}")
    print(
        f"local model {model.model_id}: H4 tile, PINU.CON, no BEC field "
        f"(not SBPS-qualified)"
    )
    print(
        f"current eligible curve {key['curve_id']} ({key['source_label']}): "
        f"stocked_ratio={key['stocked_ratio']}, "
        f"high_volume_ratio={key['high_volume_ratio']}, "
        f"whole_key_ratio={key['ratio']}"
    )
    print(
        f"{'au_id':>8} {'sp':<4} {'SI':<2} {'target':>6} {'J':>3} {'s':>5} "
        f"{'CMAI':>4} {'infl':>4} {'curve@VRI':>10} {'log gap':>8} "
        f"{'stocked':>8} {'high':>7}"
    )
    for candidate in sorted(valid, key=lambda item: item["vri_log_gap"]):
        print(
            f"{candidate['au_id']:>8} {candidate['leading_species']:<4} "
            f"{candidate['si_level']:<2} {candidate['target_cmai_age']:>6.0f} "
            f"{candidate['J']:>3} {candidate['s']:>5.2f} "
            f"{candidate['cmai_age']:>4} {candidate['total_infl']:>4} "
            f"{candidate['curve_at_vri_age']:>10.1f} "
            f"{candidate['vri_log_gap']:>8.4f} "
            f"{candidate['stocked_ratio']:>8.4f} "
            f"{candidate['high_volume_ratio']:>7.4f}"
        )
    print(
        f"selected by VRI match: AU {selected['au_id']} "
        f"({selected['leading_species']} SI {selected['si_level']}, "
        f"target {selected['target_cmai_age']:.0f}) "
        f"stocked_ratio={selected['stocked_ratio']:.4f}, "
        f"whole_key_ratio={selected['curve_at_vri_age'] / key['vri_volume_m3ha']:.4f}"
    )
    print(
        f"materialized local curve {model.model_id} (uid {LOCAL_UID}) for "
        f"assembly use; this script does not edit the final layer"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
