"""Export the QC SCANFI 2025 inverted stem-volume pixel cloud.

SCANFI v2 supplies 30 m median stand age and live aboveground biomass, not
volume.  This exporter maps the SCANFI species-top and ecozone labels onto the
published NFI Boudewyn v2b parameter keys, inverts biomass for gross
merchantable volume, and inverts Appendix 6 Table 14 for total live-tree
volume.  Total and merchantable volume stay in separate fields.

The primary payload uses ``caps=True``.  A 1,000-pixel sensitivity subset is
re-inverted with ``caps=False`` (the legacy web-servlet mode) and reported.

Validation compares merchantable volume to the 2011 NFI kNN 250 m cloud at
tile x 10-year age-bin resolution.  The primary comparison shifts the 2011
leading-species age forward by 14 years; the same-age comparison is secondary.
Total volume is compared secondarily because the kNN total includes
dead/decayed wood and trees above 1.3 m.  PSP points are compared where their
tile x age-bin sample permits, explicitly labelled as a different basis.

Usage:
    .venv/bin/python workflows/ui/export_scanfi_2025_ui.py
    .venv/bin/python workflows/ui/export_scanfi_2025_ui.py --check
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.biomass.scanfi_inversion import (
    AGE_BIN_WIDTH,
    AGE_MAX,
    AGE_MIN,
    CAPS_SENSITIVITY_SEED,
    INVERSION_BOUNDS,
    SPECIES_MAP,
    SPECIES_MAP_NOTES,
    InversionRow,
    build_inversion_rows,
    load_ecozone_lookup,
    parameter_hashes,
    read_sample_rows,
    summarise_inversions,
    validate_species_ecozone_support,
)

SCHEMA_VERSION = "yield-curves/1"
ARTIFACT = "ui_yield_curves_scanfi_2025_qc_v1"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
OUTPUT_FILE = "scanfi_2025_qc.json"
INDEX_FILE = "index.json"
MANIFEST_FILE = "manifest.json"
PROVINCE = "QC"
PROVINCE_LABEL = "Quebec"
VINTAGE = 2025
RESOLUTION_M = 30
CAPS_SENSITIVITY_N = 1000
CELL_MIN_TOTAL = 20
CELL_MIN_SCANFI = 5
CELL_MIN_REFERENCE = 5
PSP_MIN_SCANFI = 5
AGE_SHIFT_YEARS = 14

# Published v3.7 validation used the unmasked random 250 m kNN sample.  Keep
# those ratios as an explicit before/after reference; do not recompute them
# from the current payload (which is forest-masked by construction).
PREVIOUS_FRAME_RATIOS = {
    "same_age": None,
    "age_shifted": None,
}
PREVIOUS_FRAME_LABEL = (
    "not applicable: first QC forest-masked SCANFI build"
)
FOREST_FRAME_LABEL = (
    "forest-masked kNN sample (2011 VegTreed >= 25%, same strata and seed)"
)

SAMPLE_FILE = Path("tmp/scanfi_2025/scanfi_2025_qc_sample.csv")
VALIDATION_FILE = Path("tmp/scanfi_2025/validation_vs_knn_qc.csv")
PLOT_FILE = Path("tmp/scanfi_2025/scanfi_vs_knn_qc.png")
ECOSTRAT_FILE = Path("data/raw/national/rsyc/RSYC_ecostrat.gpkg")
KNN_FILE = OUTPUT_DIR / "nfi_knn_qc.json"
PSP_FILE = OUTPUT_DIR / "psp_qc.json"

BASIS_NOTE = (
    "SCANFI 2025: 30 m age + aboveground biomass, inverted to stem volume "
    "with Boudewyn et al. (2007) v2b (caps=True). Not a measured volume."
)
KNN_CAVEAT = (
    "NFI kNN 2011 is forest-masked (2011 VegTreed >= 25%); age is "
    "leading-species age; total includes dead/decayed wood."
)
PSP_BASIS_NOTE = (
    "PSP = whole-stem live total (7.5 cm+), a measured different basis; not "
    "the SCANFI inversion and not VDYP merchantable."
)
SOURCE_LABEL = (
    "SCANFI v2 2025 30 m median stand age and aboveground biomass "
    "(Canadian Forest Service)"
)

LABELS = {
    "observed": False,
    "model_estimate": True,
    "measured_volume": False,
    "policy_grade": False,
    "national_claim": False,
    "species_specific": True,
}


class ScanfiExportError(SystemExit):
    """Raised when the SCANFI sample, inversion, or payload breaks its contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ScanfiExportError("export_scanfi_2025_ui: " + message)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _dump_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ) + "\n"


def _load_json(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"missing JSON: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ScanfiExportError(
            f"export_scanfi_2025_ui: invalid JSON in {path}: {error}"
        ) from error


def _round_one(value: float) -> float:
    rounded = round(float(value), 1)
    _require(math.isfinite(rounded) and rounded >= 0.0, f"invalid value {value}")
    return 0.0 if rounded == 0 else rounded


def _percentile(values: Sequence[float], fraction: float) -> float:
    if not values:
        return math.nan
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _age_bin_start(age: float) -> int:
    return AGE_MIN + int((age - AGE_MIN) // AGE_BIN_WIDTH) * AGE_BIN_WIDTH


def _age_bin_end(start: int) -> int:
    return min(start + AGE_BIN_WIDTH - 1, AGE_MAX)


def _age_bin_label(start: int) -> str:
    return f"{start}-{_age_bin_end(start)}"


def payload_row(row: InversionRow) -> dict[str, Any]:
    """Convert one inversion row to the compact JSON row."""
    return {
        "tile_id": row.tile_id,
        "age": int(row.age),
        "biomass_t_ha": _round_one(row.biomass_t_ha),
        "vol_total": _round_one(row.vol_total),
        "vol_merch": _round_one(row.vol_merch),
        "species_top": row.species_top,
        "species_code": row.species_code,
        "species_share": _round_one(row.species_share),
        "mixed": bool(row.mixed),
        "ecozone": row.ecozone,
        "ecozone_code": int(row.ecozone_code),
        "x": float(row.x),
        "y": float(row.y),
        "row": int(row.row),
        "col": int(row.col),
    }


def _tile_records(rows: Sequence[InversionRow]) -> list[dict[str, Any]]:
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        counts[row.tile_id] += 1
    return [
        {"tile_id": tile_id, "count": count}
        for tile_id, count in sorted(counts.items())
    ]


def _source_record(path: Path, rows: int | None = None) -> dict[str, Any]:
    record: dict[str, Any] = {
        "path": path.as_posix(),
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
    }
    if rows is not None:
        record["rows"] = rows
    return record


def _caps_sensitivity(
    summary_rows: Sequence[InversionRow],
) -> dict[str, Any]:
    """Re-invert a deterministic 1,000-pixel subset with caps=False."""
    if len(summary_rows) <= CAPS_SENSITIVITY_N:
        subset = list(summary_rows)
    else:
        generator = random.Random(CAPS_SENSITIVITY_SEED)
        subset = generator.sample(list(summary_rows), CAPS_SENSITIVITY_N)
    differences: list[float] = []
    percent_differences: list[float] = []
    total_differences: list[float] = []
    waived = 0
    for row in subset:
        uncapped = _invert_for_sensitivity(row)
        if not uncapped["converged"]:
            waived += 1
            continue
        difference = uncapped["vol_merch"] - row.vol_merch
        differences.append(difference)
        total_differences.append(uncapped["vol_total"] - row.vol_total)
        if row.vol_merch > 0.0:
            percent_differences.append(100.0 * difference / row.vol_merch)
    _require(differences, "no caps sensitivity rows inverted")
    return {
        "subset_size": len(subset),
        "inverted": len(differences),
        "skipped": waived,
        "seed": CAPS_SENSITIVITY_SEED,
        "caps_true": True,
        "caps_false": False,
        "median_vol_merch_difference_m3ha": statistics.median(differences),
        "mean_vol_merch_difference_m3ha": statistics.fmean(differences),
        "p05_vol_merch_difference_m3ha": _percentile(differences, 0.05),
        "p95_vol_merch_difference_m3ha": _percentile(differences, 0.95),
        "median_percent_difference": statistics.median(percent_differences)
        if percent_differences
        else math.nan,
        "median_vol_total_difference_m3ha": statistics.median(total_differences),
        "note": (
            "caps=False is the legacy web-servlet mode; the primary payload "
            "uses caps=True."
        ),
    }


def _invert_for_sensitivity(row: InversionRow) -> dict[str, Any]:
    from workflows.national.biomass.scanfi_inversion import invert_biomass

    return invert_biomass(
        row.biomass_t_ha,
        row.species_code,
        row.ecozone_code,
        caps=False,
        jurisdiction=PROVINCE,
    )


def _aggregate_cells(
    points: Iterable[Mapping[str, Any]],
    *,
    age_key: str,
    value_key: str,
    shift: int = 0,
) -> dict[tuple[str, int], list[float]]:
    cells: dict[tuple[str, int], list[float]] = defaultdict(list)
    for point in points:
        age = float(point[age_key]) + shift
        if age < AGE_MIN or age > AGE_MAX:
            continue
        tile_id = point.get("tile_id")
        value = point.get(value_key)
        if not isinstance(tile_id, str) or not tile_id:
            continue
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            continue
        cells[(tile_id, _age_bin_start(age))].append(float(value))
    return cells


def _median(values: Sequence[float]) -> float:
    return statistics.median(values)


def _compare_cell_sets(
    scanfi_cells: Mapping[tuple[str, int], list[float]],
    reference_cells: Mapping[tuple[str, int], list[float]],
    *,
    comparison: str,
    basis: str,
    min_total: int = CELL_MIN_TOTAL,
    min_scanfi: int = CELL_MIN_SCANFI,
    min_reference: int = CELL_MIN_REFERENCE,
    note: str = "",
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for key in sorted(set(scanfi_cells).intersection(reference_cells)):
        tile_id, start = key
        scanfi_values = scanfi_cells[key]
        reference_values = reference_cells[key]
        n_scanfi = len(scanfi_values)
        n_reference = len(reference_values)
        n_total = n_scanfi + n_reference
        scanfi_median = _median(scanfi_values)
        reference_median = _median(reference_values)
        bias = scanfi_median - reference_median
        ratio = (
            scanfi_median / reference_median
            if reference_median > 0.0
            else math.nan
        )
        included = (
            n_total >= min_total
            and n_scanfi >= min_scanfi
            and n_reference >= min_reference
        )
        records.append(
            {
                "comparison": comparison,
                "basis": basis,
                "tile_id": tile_id,
                "age_bin_start": start,
                "age_bin_end": _age_bin_end(start),
                "age_bin": _age_bin_label(start),
                "n_scanfi": n_scanfi,
                "n_reference": n_reference,
                "n_total": n_total,
                "median_scanfi_m3ha": scanfi_median,
                "median_reference_m3ha": reference_median,
                "bias_m3ha": bias,
                "abs_error_m3ha": abs(bias),
                "sq_error": bias * bias,
                "ratio": ratio,
                "included": included,
                "note": note,
            }
        )
    return records


def _metric_summary(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    included = [cell for cell in cells if cell["included"]]
    if not included:
        return {
            "n_cells": 0,
            "n_cells_all": len(cells),
            "n_scanfi_points": 0,
            "n_reference_points": 0,
            "median_bias_m3ha": math.nan,
            "mean_bias_m3ha": math.nan,
            "mae_m3ha": math.nan,
            "rmse_m3ha": math.nan,
            "median_abs_error_m3ha": math.nan,
            "median_ratio": math.nan,
            "p10_ratio": math.nan,
            "p90_ratio": math.nan,
            "scanfi_higher_cells": 0,
            "direction": "unavailable",
            "systematic": False,
        }
    biases = [float(cell["bias_m3ha"]) for cell in included]
    ratios = [
        float(cell["ratio"])
        for cell in included
        if math.isfinite(float(cell["ratio"]))
    ]
    median_ratio = statistics.median(ratios) if ratios else math.nan
    if not math.isfinite(median_ratio):
        direction = "unavailable"
    elif median_ratio > 1.10:
        direction = "high"
    elif median_ratio < 0.90:
        direction = "low"
    else:
        direction = "consistent"
    return {
        "n_cells": len(included),
        "n_cells_all": len(cells),
        "n_scanfi_points": sum(int(cell["n_scanfi"]) for cell in included),
        "n_reference_points": sum(int(cell["n_reference"]) for cell in included),
        "median_bias_m3ha": statistics.median(biases),
        "mean_bias_m3ha": statistics.fmean(biases),
        "mae_m3ha": statistics.fmean(abs(value) for value in biases),
        "rmse_m3ha": math.sqrt(
            statistics.fmean(float(cell["sq_error"]) for cell in included)
        ),
        "median_abs_error_m3ha": statistics.median(
            float(cell["abs_error_m3ha"]) for cell in included
        ),
        "median_ratio": median_ratio,
        "p10_ratio": _percentile(ratios, 0.10),
        "p90_ratio": _percentile(ratios, 0.90),
        "scanfi_higher_cells": sum(1 for value in biases if value > 0.0),
        "direction": direction,
        "systematic": direction in {"high", "low"},
        "note": str(included[0].get("note", "")),
    }


def build_validation(
    rows: Sequence[InversionRow],
    knn_payload: Mapping[str, Any],
    psp_payload: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build cell-level validation rows and the JSON validation summary."""
    scanfi_merch = _aggregate_cells(
        (
            {"tile_id": row.tile_id, "age": row.age, "value": row.vol_merch}
            for row in rows
        ),
        age_key="age",
        value_key="value",
    )
    scanfi_total = _aggregate_cells(
        (
            {"tile_id": row.tile_id, "age": row.age, "value": row.vol_total}
            for row in rows
        ),
        age_key="age",
        value_key="value",
    )
    knn_points = knn_payload.get("points")
    _require(isinstance(knn_points, list) and knn_points, "kNN points are missing")
    _require(
        all(point.get("forest") is True for point in knn_points),
        "kNN payload is not uniformly forest-masked",
    )
    knn_merch = _aggregate_cells(knn_points, age_key="age", value_key="vol_merch")
    knn_total = _aggregate_cells(knn_points, age_key="age", value_key="vol_total")
    knn_merch_shift = _aggregate_cells(
        knn_points, age_key="age", value_key="vol_merch", shift=AGE_SHIFT_YEARS
    )
    knn_total_shift = _aggregate_cells(
        knn_points, age_key="age", value_key="vol_total", shift=AGE_SHIFT_YEARS
    )

    cells: list[dict[str, Any]] = []
    cells.extend(
        _compare_cell_sets(
            scanfi_merch,
            knn_merch_shift,
            comparison="age_shifted",
            basis="merchantable",
            note=f"kNN 2011 age + {AGE_SHIFT_YEARS} years (primary)",
        )
    )
    cells.extend(
        _compare_cell_sets(
            scanfi_merch,
            knn_merch,
            comparison="same_age",
            basis="merchantable",
            note="SCANFI 2025 age vs kNN 2011 age (secondary)",
        )
    )
    cells.extend(
        _compare_cell_sets(
            scanfi_total,
            knn_total_shift,
            comparison="age_shifted",
            basis="total",
            note="total includes kNN dead/decayed wood; secondary",
        )
    )
    cells.extend(
        _compare_cell_sets(
            scanfi_total,
            knn_total,
            comparison="same_age",
            basis="total",
            note="total includes kNN dead/decayed wood; secondary",
        )
    )

    psp_points = psp_payload.get("points")
    _require(isinstance(psp_points, list) and psp_points, "PSP points are missing")
    psp_total = _aggregate_cells(psp_points, age_key="age", value_key="volume_wsV")
    cells.extend(
        _compare_cell_sets(
            scanfi_total,
            psp_total,
            comparison="psp_same_age",
            basis="psp_whole_stem_total",
            min_total=CELL_MIN_TOTAL,
            min_scanfi=PSP_MIN_SCANFI,
            min_reference=CELL_MIN_REFERENCE,
            note=PSP_BASIS_NOTE,
        )
    )
    # PSP is a measured whole-stem total; compare it directly with the
    # forest-masked kNN total at the same age and at kNN age + 14.
    cells.extend(
        _compare_cell_sets(
            psp_total,
            knn_total,
            comparison="psp_same_age_knn",
            basis="psp_whole_stem_total",
            min_total=CELL_MIN_TOTAL,
            min_scanfi=PSP_MIN_SCANFI,
            min_reference=CELL_MIN_REFERENCE,
            note=(
                "PSP whole-stem live total vs forest-masked kNN 2011 total; "
                "different measurement basis, same-age only as a level check"
            ),
        )
    )
    cells.extend(
        _compare_cell_sets(
            psp_total,
            knn_total_shift,
            comparison="psp_age_shifted_knn",
            basis="psp_whole_stem_total",
            min_total=CELL_MIN_TOTAL,
            min_scanfi=PSP_MIN_SCANFI,
            min_reference=CELL_MIN_REFERENCE,
            note=(
                "PSP whole-stem live total vs forest-masked kNN 2011 total "
                f"with kNN age + {AGE_SHIFT_YEARS}; different measurement basis"
            ),
        )
    )

    by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for cell in cells:
        by_key[(cell["comparison"], cell["basis"])].append(cell)
    metrics = {
        f"{comparison}_{basis}": _metric_summary(group)
        for (comparison, basis), group in sorted(by_key.items())
    }
    forest_same_age = metrics.get("same_age_merchantable", {}).get(
        "median_ratio", math.nan
    )
    forest_age_shifted = metrics.get("age_shifted_merchantable", {}).get(
        "median_ratio", math.nan
    )
    summary = {
        "primary_basis": "merchantable",
        "primary_comparison": "age_shifted",
        "age_shift_years": AGE_SHIFT_YEARS,
        "reference_frame": {
            "previous_sample": PREVIOUS_FRAME_LABEL,
            "forest_sample": FOREST_FRAME_LABEL,
            "previous_same_age_median_ratio": PREVIOUS_FRAME_RATIOS["same_age"],
            "previous_age_shifted_median_ratio": PREVIOUS_FRAME_RATIOS[
                "age_shifted"
            ],
            "forest_same_age_median_ratio": forest_same_age,
            "forest_age_shifted_median_ratio": forest_age_shifted,
            "same_age_change": None,
            "age_shifted_change": None,
            "note": (
                "First QC forest-masked build; there is no previous QC "
                "unmasked frame. The remaining ratio is the basis and "
                "age-definition difference, not the frame."
            ),
        },
        "cell_rule": {
            "tile_x_age_bin": "tile_id x 10-year age bin",
            "min_total": CELL_MIN_TOTAL,
            "min_scanfi": CELL_MIN_SCANFI,
            "min_reference": CELL_MIN_REFERENCE,
            "note": (
                "Each sampled cloud has at most 12 points per tile x 10-year "
                "bin, so n>=20 is applied to the pooled cell (SCANFI + kNN), "
                "with at least 5 points from each cloud."
            ),
        },
        "same_age": metrics.get("same_age_merchantable", {}),
        "age_shifted": metrics.get("age_shifted_merchantable", {}),
        "same_age_total": metrics.get("same_age_total", {}),
        "age_shifted_total": metrics.get("age_shifted_total", {}),
        "psp": metrics.get("psp_same_age_psp_whole_stem_total", {}),
        "psp_vs_knn_same_age": metrics.get(
            "psp_same_age_knn_psp_whole_stem_total", {}
        ),
        "psp_vs_knn_age_shifted": metrics.get(
            "psp_age_shifted_knn_psp_whole_stem_total", {}
        ),
        "flags": [
            flag
            for flag in (
                "age_shifted merchantable is "
                + metrics.get("age_shifted_merchantable", {}).get(
                    "direction", "unavailable"
                ),
                "same_age merchantable is "
                + metrics.get("same_age_merchantable", {}).get(
                    "direction", "unavailable"
                ),
            )
        ],
    }
    return cells, summary


def _validation_csv_rows(cells: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    fields = (
        "comparison",
        "basis",
        "tile_id",
        "age_bin",
        "age_bin_start",
        "age_bin_end",
        "n_scanfi",
        "n_reference",
        "n_total",
        "median_scanfi_m3ha",
        "median_reference_m3ha",
        "bias_m3ha",
        "abs_error_m3ha",
        "sq_error",
        "ratio",
        "included",
        "note",
    )
    return [{field: cell.get(field, "") for field in fields} for cell in cells]


def write_validation_csv(cells: Sequence[Mapping[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(_validation_fields()))
        writer.writeheader()
        writer.writerows(_validation_csv_rows(cells))


def _validation_fields() -> tuple[str, ...]:
    return (
        "comparison",
        "basis",
        "tile_id",
        "age_bin",
        "age_bin_start",
        "age_bin_end",
        "n_scanfi",
        "n_reference",
        "n_total",
        "median_scanfi_m3ha",
        "median_reference_m3ha",
        "bias_m3ha",
        "abs_error_m3ha",
        "sq_error",
        "ratio",
        "included",
        "note",
    )


def plot_validation(
    cells: Sequence[Mapping[str, Any]], path: Path
) -> None:
    """Write the three-panel SCANFI vs kNN validation figure."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    primary = [
        cell
        for cell in cells
        if cell["comparison"] == "age_shifted"
        and cell["basis"] == "merchantable"
        and cell["included"]
    ]
    _require(primary, "no primary validation cells to plot")
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), constrained_layout=True)

    ax = axes[0]
    reference = [float(cell["median_reference_m3ha"]) for cell in primary]
    observed = [float(cell["median_scanfi_m3ha"]) for cell in primary]
    ages = [float(cell["age_bin_start"]) for cell in primary]
    scatter = ax.scatter(reference, observed, c=ages, cmap="viridis", s=28, alpha=0.85)
    limit = max(max(reference), max(observed), 1.0) * 1.05
    ax.plot([0, limit], [0, limit], color="#8a5a22", linestyle="--", linewidth=1)
    ax.set_xlim(0, limit)
    ax.set_ylim(0, limit)
    ax.set_xlabel("kNN 2011 merchantable (age + 14) m³/ha")
    ax.set_ylabel("SCANFI 2025 inverted merchantable m³/ha")
    ax.set_title("Cell medians, age-shifted (primary)")
    fig.colorbar(scatter, ax=ax, label="Age-bin start (years)", shrink=0.82)

    ax = axes[1]
    for comparison, label, color in (
        ("age_shifted", "Age + 14", "#2f6b3f"),
        ("same_age", "Same age", "#a94f31"),
    ):
        bins: dict[int, list[float]] = defaultdict(list)
        for cell in cells:
            if (
                cell["comparison"] == comparison
                and cell["basis"] == "merchantable"
                and cell["included"]
            ):
                bins[int(cell["age_bin_start"])].append(float(cell["bias_m3ha"]))
        if not bins:
            continue
        starts = sorted(bins)
        ax.plot(
            [start + 4.5 for start in starts],
            [statistics.median(bins[start]) for start in starts],
            marker="o",
            markersize=4,
            linewidth=1.6,
            color=color,
            label=label,
        )
    ax.axhline(0.0, color="#435347", linewidth=0.9)
    ax.set_xlabel("SCANFI 10-year age bin (start)")
    ax.set_ylabel("Median bias (SCANFI − kNN), m³/ha")
    ax.set_title("Merchantable bias by age")
    ax.legend(frameon=False, fontsize=8)

    ax = axes[2]
    profile_bins: dict[int, dict[str, list[float]]] = defaultdict(
        lambda: {"scanfi": [], "knn": []}
    )
    for cell in primary:
        start = int(cell["age_bin_start"])
        profile_bins[start]["scanfi"].append(float(cell["median_scanfi_m3ha"]))
        profile_bins[start]["knn"].append(float(cell["median_reference_m3ha"]))
    starts = sorted(profile_bins)
    ax.plot(
        [start + 4.5 for start in starts],
        [statistics.median(profile_bins[start]["scanfi"]) for start in starts],
        marker="o",
        color="#2f6b3f",
        linewidth=1.8,
        label="SCANFI inverted merchantable",
    )
    ax.plot(
        [start + 4.5 for start in starts],
        [statistics.median(profile_bins[start]["knn"]) for start in starts],
        marker="s",
        linestyle="--",
        color="#b56a1f",
        linewidth=1.5,
        label="kNN 2011 merchantable (age + 14)",
    )
    psp_bins: dict[int, list[float]] = defaultdict(list)
    for cell in cells:
        if (
            cell["comparison"] == "psp_same_age"
            and cell["basis"] == "psp_whole_stem_total"
            and cell["included"]
        ):
            psp_bins[int(cell["age_bin_start"])].append(
                float(cell["median_reference_m3ha"])
            )
    if psp_bins:
        psp_starts = sorted(psp_bins)
        ax.plot(
            [start + 4.5 for start in psp_starts],
            [statistics.median(psp_bins[start]) for start in psp_starts],
            marker=".",
            linestyle=":",
            color="#66746c",
            linewidth=1.3,
            label="PSP whole-stem total (different basis)",
        )
    ax.set_xlabel("SCANFI 10-year age bin (start)")
    ax.set_ylabel("Median volume, m³/ha")
    ax.set_title("Age profile")
    ax.legend(frameon=False, fontsize=8)

    fig.suptitle(
        "SCANFI 2025 Boudewyn v2b inversion vs NFI kNN 2011 and PSP (QC)",
        fontsize=12,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=170)
    plt.close(fig)


def build_payload(
    root: Path,
    *,
    sample_path: Path | None = None,
    ecozone_path: Path | None = None,
    knn_path: Path | None = None,
    psp_path: Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Build the SCANFI payload, validation cells, and diagnostics."""
    root = root.resolve()
    sample = (root / (sample_path or SAMPLE_FILE)).resolve()
    ecozone_file = (root / (ecozone_path or ECOSTRAT_FILE)).resolve()
    knn_file = (root / (knn_path or KNN_FILE)).resolve()
    psp_file = (root / (psp_path or PSP_FILE)).resolve()

    source_rows = read_sample_rows(sample)
    lookup = load_ecozone_lookup(ecozone_file)
    sample_ecozones = {
        str(row.get("ecozone", "")).strip() for row in source_rows
    }
    mapped_ecozones = sorted(
        {
            lookup.by_name[name]
            for name in sample_ecozones
            if name in lookup.by_name
        }
    )
    _require(mapped_ecozones, "no known ecozones in the SCANFI sample")
    # The published v2b tables cover QC, but a few species/ecozone pairs in
    # the broad QC sample have no B3/B4/B6/B7 row.  The validated module
    # returns those pairs as non-converged; keep that explicit count in the
    # payload instead of silently forcing a donor model.
    summary = build_inversion_rows(
        source_rows, lookup, caps=True, strict=False, jurisdiction=PROVINCE
    )
    _require(summary.malformed == 0, f"{summary.malformed} malformed SCANFI rows")
    _require(
        summary.unmapped_species == 0,
        f"{summary.unmapped_species} unmapped species rows",
    )
    _require(summary.rows, "no SCANFI rows survived inversion")

    rows = [payload_row(row) for row in summary.rows]
    knn_payload = _load_json(knn_file)
    psp_payload = _load_json(psp_file)
    cells, validation = build_validation(summary.rows, knn_payload, psp_payload)
    _require(
        validation["age_shifted"]["n_cells"] > 0,
        "primary age-shifted validation has no cells",
    )
    _require(
        validation["age_shifted"]["median_ratio"] > 0.0,
        "primary age-shifted median ratio is unavailable",
    )

    mixed = sum(1 for row in summary.rows if row.mixed)
    ages = [row.age for row in summary.rows]
    tiles = _tile_records(summary.rows)
    caps = _caps_sensitivity(summary.rows)
    inversion_diagnostics = summarise_inversions(summary)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "province": PROVINCE,
        "province_label": PROVINCE_LABEL,
        "source": SOURCE_LABEL,
        "source_sample": sample.relative_to(root).as_posix(),
        "vintage": VINTAGE,
        "resolution_m": RESOLUTION_M,
        "model": {
            "name": "Boudewyn et al. (2007) v2b",
            "caps": True,
            "caps_false_mode": "legacy web servlet (sensitivity only)",
            "inversion": "bisection",
            "bounds_m3ha": list(INVERSION_BOUNDS),
            "merchantable": "gross merchantable volume (net merchantable in BC)",
            "total": "total live-tree volume via Appendix 6 Table 14 inverse",
            "biomass": "live aboveground tree biomass, oven-dry t/ha",
        },
        "basis": {
            "plotted": "total",
            "total": "total live-tree stem volume",
            "merchantable": "gross merchantable stem volume",
            "age_units": "years",
            "volume_units": "m3/ha",
            "biomass_units": "t/ha",
            "species_share_units": "percent",
        },
        "basis_note": BASIS_NOTE,
        "knn_caveat": KNN_CAVEAT,
        "psp_basis_note": PSP_BASIS_NOTE,
        "labels": LABELS,
        "count": len(rows),
        "tile_count": len(tiles),
        "ages": [min(ages), max(ages)],
        "tiles": tiles,
        "species_mapping": {
            name: {"code": SPECIES_MAP[name], "note": SPECIES_MAP_NOTES[name]}
            for name in sorted(SPECIES_MAP)
        },
        "ecozone_mapping": {
            "source": lookup.source,
            "by_name": dict(sorted(lookup.by_name.items())),
            "unknown_ecozones": dict(
                sorted(inversion_diagnostics["unknown_ecozone_counts"].items())
            ),
        },
        "counts": {
            "input_rows": inversion_diagnostics["input_rows"],
            "payload_rows": inversion_diagnostics["payload_rows"],
            "converged": inversion_diagnostics["converged"],
            "non_converged": inversion_diagnostics["non_converged"],
            "non_converged_by_pair": inversion_diagnostics[
                "non_converged_by_pair"
            ],
            "total_non_converged": inversion_diagnostics["total_non_converged"],
            "total_non_converged_by_pair": inversion_diagnostics[
                "total_non_converged_by_pair"
            ],
            "unknown_ecozone": inversion_diagnostics["unknown_ecozone"],
            "unmapped_species": inversion_diagnostics["unmapped_species"],
            "malformed": inversion_diagnostics["malformed"],
            "mixed": mixed,
            "species_unknown": inversion_diagnostics["unmapped_species_counts"].get(
                "species_unknown", 0
            ),
        },
        "volume_ranges_m3ha": inversion_diagnostics["volume_ranges_m3ha"],
        "round_trip_agb": inversion_diagnostics["round_trip_agb"],
        "monotonic_override": inversion_diagnostics["monotonic_override"],
        "monotonic_override_by_pair": inversion_diagnostics[
            "monotonic_override_by_pair"
        ],
        "caps_sensitivity": caps,
        "validation": validation,
        "source_hashes": {
            "sample_csv": _source_record(sample, len(source_rows)),
            "parameters": parameter_hashes(),
            "nfi_knn": {
                "path": knn_file.relative_to(root).as_posix(),
                "sha256": _sha256_file(knn_file),
                "count": knn_payload.get("count"),
            },
            "psp": {
                "path": psp_file.relative_to(root).as_posix(),
                "sha256": _sha256_file(psp_file),
                "count": psp_payload.get("count"),
            },
        },
        "generated_utc": datetime.now(UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "points": rows,
    }
    return payload, cells, inversion_diagnostics


def _scanfi_summary(payload: Mapping[str, Any], digest: str) -> dict[str, Any]:
    return {
        "province": payload["province"],
        "path": f"yield_curves/{OUTPUT_FILE}",
        "count": payload["count"],
        "tile_count": payload["tile_count"],
        "ages": payload["ages"],
        "vintage": payload["vintage"],
        "resolution_m": payload["resolution_m"],
        "model": payload["model"]["name"],
        "caps": payload["model"]["caps"],
        "basis": payload["basis"],
        "basis_note": payload["basis_note"],
        "source": payload["source"],
        "validation": {
            "primary_basis": payload["validation"]["primary_basis"],
            "primary_comparison": payload["validation"]["primary_comparison"],
            "age_shift_years": payload["validation"]["age_shift_years"],
            "same_age": payload["validation"]["same_age"],
            "age_shifted": payload["validation"]["age_shifted"],
            "psp_vs_knn_same_age": payload["validation"]["psp_vs_knn_same_age"],
            "psp_vs_knn_age_shifted": payload["validation"][
                "psp_vs_knn_age_shifted"
            ],
            "reference_frame": payload["validation"]["reference_frame"],
            "cell_rule": payload["validation"]["cell_rule"],
        },
        "sha256": digest,
    }


def write_bundle(
    root: Path,
    out_dir: Path,
    *,
    sample_path: Path | None = None,
    ecozone_path: Path | None = None,
    knn_path: Path | None = None,
    psp_path: Path | None = None,
    psp_source: Path | None = None,
) -> dict[str, Any]:
    """Write the SCANFI payload and refresh the yield-curve index/manifest."""
    root = root.resolve()
    out_dir = out_dir.resolve()
    payload, cells, _diagnostics = build_payload(
        root,
        sample_path=sample_path,
        ecozone_path=ecozone_path,
        knn_path=knn_path,
        psp_path=psp_path,
    )
    text = _dump_json(payload)
    data = text.encode("utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / OUTPUT_FILE).write_bytes(data)
    write_validation_csv(cells, root / VALIDATION_FILE)
    plot_validation(cells, root / PLOT_FILE)

    from workflows.ui import export_yield_curves_ui

    index, manifest = export_yield_curves_ui.build_bundle(
        root, out_dir, psp_source=psp_source
    )
    _require(
        index.get("scanfi_2025_qc", {}).get("sha256") == _sha256_bytes(data),
        "SCANFI payload hash did not reach the index",
    )
    _require(
        manifest.get("scanfi_2025_qc", {}).get("sha256") == _sha256_bytes(data),
        "SCANFI payload hash did not reach the manifest",
    )
    return {
        "ok": True,
        "payload": (out_dir / OUTPUT_FILE).as_posix(),
        "sha256": _sha256_bytes(data),
        "bytes": len(data),
        "count": payload["count"],
        "tiles": payload["tile_count"],
        "validation_cells": len(cells),
        "validation_csv": (root / VALIDATION_FILE).as_posix(),
        "plot": (root / PLOT_FILE).as_posix(),
        "index_sha256": _sha256_file(out_dir / INDEX_FILE),
    }


def check_bundle(
    root: Path,
    out_dir: Path,
    *,
    sample_path: Path | None = None,
    ecozone_path: Path | None = None,
    knn_path: Path | None = None,
    psp_path: Path | None = None,
    psp_source: Path | None = None,
) -> dict[str, Any]:
    """Fail unless the committed SCANFI payload and links are current."""
    root = root.resolve()
    out_dir = out_dir.resolve()
    payload_path = out_dir / OUTPUT_FILE
    _require(payload_path.is_file(), f"missing SCANFI payload: {payload_path}")
    committed = _load_json(payload_path)
    fresh, _cells, _diagnostics = build_payload(
        root,
        sample_path=sample_path,
        ecozone_path=ecozone_path,
        knn_path=knn_path,
        psp_path=psp_path,
    )
    committed_core = {key: value for key, value in committed.items() if key != "generated_utc"}
    fresh_core = {key: value for key, value in fresh.items() if key != "generated_utc"}
    _require(committed_core == fresh_core, "SCANFI payload is stale versus its sources")

    digest = _sha256_file(payload_path)
    index = _load_json(out_dir / INDEX_FILE)
    _require(index.get("scanfi_2025_qc", {}).get("sha256") == digest, "SCANFI index hash mismatch")
    _require(
        index["scanfi_2025_qc"].get("count") == committed["count"],
        "SCANFI index count mismatch",
    )
    manifest = _load_json(out_dir / MANIFEST_FILE)
    _require(
        manifest.get("scanfi_2025_qc", {}).get("sha256") == digest,
        "SCANFI manifest hash mismatch",
    )
    generated = {
        item["path"]: item for item in manifest.get("generated", [])
    }
    record = generated.get(f"yield_curves/{OUTPUT_FILE}")
    _require(record is not None, "SCANFI payload is missing from the manifest")
    _require(record["sha256"] == digest, "SCANFI manifest generated hash mismatch")
    _require(record["bytes"] == payload_path.stat().st_size, "SCANFI manifest byte count mismatch")

    from workflows.ui import export_yield_curves_ui

    result = export_yield_curves_ui.check_bundle(
        root, out_dir, psp_source=psp_source
    )
    return {
        "ok": True,
        "count": committed["count"],
        "tiles": committed["tile_count"],
        "sha256": digest,
        "index_ok": result["ok"],
        "validation_cells": len(_cells),
    }


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root, help="Repository root")
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / OUTPUT_DIR,
        help="Yield-curve export directory",
    )
    parser.add_argument(
        "--sample",
        type=Path,
        default=None,
        help=f"SCANFI sample CSV inside the repository root (default: {SAMPLE_FILE})",
    )
    parser.add_argument(
        "--ecozone-gpkg",
        type=Path,
        default=None,
        help=f"RSYC ecostrat GeoPackage (default: {ECOSTRAT_FILE})",
    )
    parser.add_argument(
        "--knn",
        type=Path,
        default=None,
        help=f"NFI kNN payload (default: {KNN_FILE})",
    )
    parser.add_argument(
        "--psp",
        type=Path,
        default=None,
        help=f"PSP payload (default: {PSP_FILE})",
    )
    parser.add_argument(
        "--psp-source",
        type=Path,
        default=None,
        help="PSP observation CSV for the yield-curve exporter",
    )
    parser.add_argument("--check", action="store_true", help="Verify the committed export")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        result = check_bundle(
            args.root,
            args.out,
            sample_path=args.sample,
            ecozone_path=args.ecozone_gpkg,
            knn_path=args.knn,
            psp_path=args.psp,
            psp_source=args.psp_source,
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    result = write_bundle(
        args.root,
        args.out,
        sample_path=args.sample,
        ecozone_path=args.ecozone_gpkg,
        knn_path=args.knn,
        psp_path=args.psp,
        psp_source=args.psp_source,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
